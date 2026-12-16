"""Agent 编排图（FR-022 意图分类路由 / FR-023 多轮记忆 / FR-012 多轮对话）。

职责：用 LangGraph 组织 Agent 流程——查询改写 → 意图分类 → 条件边路由 →
生成/兜底/拒答 → 审计落库。
设计依据：详细设计说明书 §1.5、§2.7，接口设计说明书 §4.2。

图结构：
START → rewrite_node（FR-015 指代消解，首轮/离线透传）
      → classify_node → route_decision → {kb / casual / fallback / refuse / tools / clarify}
      → audit_node（FR-014/021 会话登记 + 问答审计落库）→ END

路由策略（FR-022，离线可测，无额外 LLM 开销）：
1. 工具意图命中（时间/天气/员工关键词，tools_enabled 且工具集非空，匹配
   rewritten_question——多轮追问「那上海呢」经改写后可正确路由）→ tools（FR-024）
2. 闲聊规则命中（问候 / 身份 / 元能力问句，匹配原始问题）→ casual
   （工具判定先于闲聊：「你能帮我查天气吗」会被「你能帮我」闲聊正则误吞）
3. 混合检索（hybrid_retrieve 统一入口，FR-016/017）最高分 ≥ 阈值 → kb（引用生成）
   - hybrid 模式：RRF 融合 + Cross-Encoder 重排分数 vs rerank_refuse_threshold
   - 降级/对照/离线：余弦相似度口径 vs effective_refuse_threshold（v0.3.0 行为）
4. 检索有结果但低于阈值 → fallback（兜底闲聊 v1.4：声明知识库未命中 →
   通用知识流式回答 → 标注不来自知识库，防幻觉与体验的折中）
   检索恒空（权限不可见 / 空库，FR-029）→ refuse（统一拒答，不泄露存在性）
   检索异常 → 降级拒答 + degraded 标记 → 「知识库暂不可用」文案（FR-026）

多轮记忆（FR-023）：SqliteSaver 检查点持久化到 app.db（checkpoints 表，
数据库设计说明书 §3.3），thread_id 隔离会话，重启可恢复；
State.messages 经 add_messages reducer 增量累积历史（FR-012 消费，
亦为 FR-015 查询改写提供指代上下文）。
"""

import re
import sqlite3
import threading
import time
from functools import cache
from typing import Annotated, TypedDict

from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from agent.intent import ASSISTANT_INTRO, assistant_intent
from agent.skills import build_skill_prompt
from agent.tools import (
    bind_tools,
    format_doc_list,
    get_local_tools,
    get_tools_by_ids,
    invoke_tool,
    is_tool_intent,
    load_mcp_servers,
    load_mcp_tools,
    run_tool_calls,
    select_tool_by_rule,
    web_search,
)
from config import Config
from db import (
    DEFAULT_USER_ID,
    SESSION_TITLE_LEN,
    create_memory,
    create_session,
    init_db,
    list_memories,
    save_qa_record,
)
from document.indexer import get_collection, list_collection_sources
from document.structured_splitter import expand_to_parent
from guard.citation import (
    citation_details,
    extract_source,
    number_docs,
    prune_low_score,
    web_citations,
)
from guard.clarify import (
    CLARIFY_ROUTE,
    append_clarify_note,
    build_clarify_question,
    detect_clarify,
    is_instruction_question,
    parse_slot_whitelist,
    polish_clarify_question,
)
from guard.refuse import (
    ANSWERABILITY_MESSAGE,
    INTERNAL_ORG_MESSAGE,
    REFUSAL_MESSAGE,
    STRICT_KB_MESSAGE,
    UNAVAILABLE_MESSAGE,
    is_internal_org_question,
    should_refuse,
    should_refuse_multi,
)
from guard.web_sources import WEB_NO_SOURCE_ANSWER, WEB_NO_SOURCE_MESSAGE
from obs import timing as obs_timing
from qa.answerability import is_high_confidence_answerable, judge_answerability
from qa.generator import message_text, stream_answer_safe
from qa.prompt import ATTACHMENT_SECTION, build_prompt, format_docs
from qa.query_expand import expand_and_retrieve
from qa.rewrite import rewrite_query
from retrieval.hybrid import build_hybrid_ctx, build_hybrid_ctx_multi, hybrid_retrieve
from utils.logger import get_logger

logger = get_logger("agent.graph")

# v1.50.0：SqliteSaver 连接进程内复用缓存（key = db_path）
_SAVERS: dict[str, SqliteSaver] = {}
_SAVER_LOCK = threading.Lock()

# 闲聊关键词（意图分类第二优先级，工具意图之后；命中即走 casual）
_CASUAL_PATTERNS = [
    re.compile(p)
    for p in (
        r"^(你好|您好|hi|hello|嗨|哈喽)[,，。！!～~\s]*$",
        r"^(再见|拜拜|bye)[,，。！!\s]*$",
        r"^(谢谢(?:你)?|感谢(?:你)?|多谢)[,，。！!～~\s]*$",
    )
]

# 兜底闲聊 system 提示词（v1.4，FR-018 体验演进）：诚实声明未命中 +
# 通用知识回答 + 标注来源，三段式结构防「假装来自知识库」的混淆
_FALLBACK_SYSTEM = (
    "你是企业知识库智能问答助手「知库」。用户的问题未在企业知识库中检索到相关内容。"
    "请严格按以下结构回答："
    "1. 第一句简短说明「知识库中暂无相关内容」；"
    "2. 随后基于你的通用知识尽力简要回答用户的问题；"
    "3. 结尾用一句提醒：以上内容不来自企业知识库，仅供参考，"
    "企业相关问题建议换一种问法，或联系管理员补充相关资料。"
    "保持简短友好，总长度不超过 150 字。"
)

# v1.8.3 运行模式差异化（用户实测：深度推理与快速问答回答毫无差别）。
# 此前 mode=reasoning 只多一次查询改写，用户感知不到任何深度差异；
# 现在 reasoning 模式在每个作答节点追加推理脚手架，行为差异肉眼可见。
_REASONING_DIRECTIVE = (
    "\n\n【深度推理要求（必须遵循）】\n"
    "1. 先拆解问题：列出关键要素、约束条件与需要回答的子问题；\n"
    "2. 再分步推理：每一步写出依据（来自资料 / 常识 / 假设），不要直接跳到结论；\n"
    "3. 最后给出结构化结论：分点陈述，必要时用表格或对比；\n"
    "4. 信息不足时明确标注假设与不确定性；比分、胜负、名次、金额等具体数据"
    "只能照抄资料原文，资料未给出的直接写「资料未给出」，禁止补全或推算。\n"
    "本要求优先于「保持简短」类限制，回答可充分展开（建议 400~800 字）。"
)

# 兜底闲聊的 reasoning 版本：仍声明知识库未命中，但按深度推理展开，
# 不再套用「总长度不超过 150 字」的简答口径（修复用户截图中的浅答问题）
_FALLBACK_SYSTEM_REASONING = (
    "你是企业知识库智能问答助手「知库」。用户的问题未在企业知识库中检索到相关内容。"
    "请按以下要求基于通用知识回答：\n"
    "1. 第一句简短说明「知识库中暂无相关内容」；\n"
    "2. 把问题拆成若干子问题，分步骤分析，每一步说明依据；\n"
    "3. 给出结构化结论（分点 / 表格），必要时说明适用条件与风险；\n"
    "4. 结尾用一句提醒：以上内容不来自企业知识库，仅供参考。\n"
    "允许充分展开，不要为了简短牺牲分析过程。"
)

# 工具调用 system 提示词（FR-024 在线循环，LLD §2.8）
_TOOLS_SYSTEM_PROMPT = (
    "你是企业知识库智能问答助手，可调用工具获取实时信息"
    "（当前时间、城市天气、员工信息、公司公告等）。"
    "如需这些信息请调用对应工具并依据结果回答；无需工具时直接简洁回答。"
)

# 网络搜索回答提示词（v1.8.2，「全网搜索」类型智能体 / 混合检索兜底）
_WEB_SYSTEM = (
    "你是企业智能助手，下面是联网检索得到的最新资料。"
    "请依据这些资料简洁作答，并在结尾标注信息来源编号（如 [1][2]）；"
    "资料不足时明确说明未检索到，不要编造。"
    # v1.9.2：实测深度推理会把「赛程表」补成「四队全败 0:1」——笼统的
    # 「不要编造」约束不住，改为可执行的数据口径：具体数据只能照抄。
    "【数据口径（必须遵循）】比分、胜负、名次、金额、日期等具体数据只能照抄资料原文；"
    "资料未给出的，一律写「资料未给出」，禁止凭常识、往届经验或赛制推算补全。"
    # v1.9.3：摘要段是多来源整合结果，信息密度最高（逐场比分常只出现在这里）
    "【优先级】资料开头的「联网搜索摘要」已整合多来源，请优先采信；"
    "摘要与下方条目冲突时以摘要为准，条目用于补充细节。"
)

# 纯对话提示词（v1.8.2：智能体关闭知识库检索且未启用网络搜索时）
_DIRECT_SYSTEM = (
    "你是企业智能助手。当前未启用知识库检索，请基于你的通用知识与用户对话，"
    "回答简洁准确；涉及企业内部资料的问题，提示用户开启知识库检索或联系管理员。"
)


# 记忆抽取 system 提示词（v1.7 对齐 WeKnora 记忆确认流）：单次小 prompt，
# 仅 kb/casual 路由触发；产出 pending 记忆，用户确认后注入后续问答
_MEMORY_SYSTEM = (
    "你是记忆提炼助手。从企业问答记录中提炼一条值得长期记住的用户偏好或事实"
    "（如称呼、部门、职责、关注的领域、习惯的输出格式等）。"
    "若没有值得记住的内容，只输出：无。"
    "直接输出记忆内容本身，不超过 50 字，不要任何解释或引号。"
)
_MEMORY_MAX_LEN = 80  # 超长视为模型跑偏，丢弃


class State(TypedDict):
    """编排状态（LLD §1.5）。

    context 存 [(Document, 余弦距离)]，由 classify_node 检索产出，
    kb_node 直接消费（避免二次检索）；rewritten_question 为
    rewrite_node 产出的检索通道问题（FR-015）；degraded 为检索
    降级标记（FR-026：True 时拒答分支用「暂不可用」文案）。
    """

    question: str                                   # 当前轮问题（原始）
    rewritten_question: str                          # 改写后检索问题（FR-015；首轮/离线等于原问题）
    route: str                                       # 意图路由：kb / casual / fallback / refuse / tools / clarify
    clarify: dict                                    # 追问判定结果（FR-013；空 = 未触发；note 模式下用于追加附注）
    context: list                                    # 检索片段（带距离）
    answer: str                                      # 当前轮回答
    degraded: bool                                   # 检索降级标记（FR-026）
    strict_refuse: bool                              # 严格库模式拒答（v1.8.3，专用文案）
    internal_refuse: bool                            # 内部组织问题无依据拒答（v1.20.3，V-01）
    scope_refuse: bool                               # 近域能力维度未收录拒答（v1.24.0）
    answerability_refuse: bool                       # 可答性判定拒答（v1.27.0）
    scoped_refuse: bool                              # 用户明确限定了知识范围
    local_answer: bool                               # 无模型作答的助手说明或目录
    mentions: list                                   # @ 限定检索的文档 source 列表（v1.8 StageC，空=不限定）
    web_sources: list                                # 联网检索来源 [{source:url, section:title}]（v1.19.4，产物归档用）
    messages: Annotated[list, add_messages]        # 多轮历史（FR-012/023）


def _is_casual(question: str) -> bool:
    return any(p.search(question) for p in _CASUAL_PATTERNS)


def _react_with_tools(bound_model, msgs: list, tool_set: list,
                      max_rounds: int = 3):
    """有界多轮 ReAct（v1.9.5）：工具结果回填后允许模型继续决策。

    单轮 ReAct 无法完成「先查表清单、再逐表计数」这类两步取数（Text2SQL
    典型场景）。此处最多 max_rounds 轮，超限即停，避免无限循环。

    Returns:
        (最后一条 AI 消息, 实际执行的工具名列表)
    """
    called: list[str] = []
    ai = bound_model.invoke(msgs)
    rounds = 0
    while getattr(ai, "tool_calls", None) and rounds < max_rounds:
        calls = list(ai.tool_calls)
        called.extend(c.get("name", "?") for c in calls)
        msgs = msgs + [ai] + run_tool_calls(calls, tool_set)
        ai = bound_model.invoke(msgs)
        rounds += 1
    return ai, called


def extract_memory(db_path, user_id: int, chat_model, question: str,
                   answer: str, thread_id: str) -> str | None:
    """记忆抽取（v1.7；v1.28.1 从节点内提为模块函数）。

    单次小 prompt 提炼一条 pending 记忆；任何异常只记日志、返回 None，
    不影响问答主流程。API 侧在 `final` 之后调用（defer_memory），
    使这段耗时不再阻塞终态事件；CLI/图内调用路径保持原位置。
    """
    try:
        resp = chat_model.invoke([
            SystemMessage(content=_MEMORY_SYSTEM),
            HumanMessage(content=(
                f"问题：{question}\n回答：{answer[:500]}"
            )),
        ])
        content = (resp.content or "").strip().strip('"「」')
        if content and content != "无" and len(content) <= _MEMORY_MAX_LEN:
            create_memory(db_path, user_id=user_id, content=content,
                          source_session_id=thread_id)
            logger.info("记忆抽取入库（pending）：%s", content)
            return content
    except Exception as e:  # noqa: BLE001 —— 抽取失败不影响问答主流程
        logger.warning("记忆抽取失败（降级跳过）：%s", e)
    return None


def build_graph(config: Config, user: dict | None = None,
                chat_model=None, agent: dict | None = None,
                mentions: list[str] | None = None,
                attachments: list[dict] | None = None,
                kb_ids: list[int] | None = None,
                defer_memory: bool = False):
    """组装编排图（接口设计说明书 §2）：构建后可 invoke / stream。

    依赖（collection / 模型 / checkpointer）在此集中构造，
    节点以闭包持有，调用方只需传 Config。
    user（v0.4.6，FR-027/029，LLD §2.9）：登录用户 dict（含 id / role）；
    None 保持 CLI 免登录现状（cli_user 归属 + 全库可见，向后兼容
    eval 与既有测试）。
    chat_model（v1.8 StageA）：外部构建好的对话模型实例（对话内
    模型选择器按 model_config 行构建传入）；None 时按 Config 构建
    （原行为）。
    agent（v1.8 StageB）：智能体行 dict（db.get_agent 产出，含
    prompt / bindings）——prompt 注入各回答节点 system；bindings
    非空时检索 scope 限定为绑定文档（与用户可见性取交集）；
    None 表示不使用智能体（原行为）。图每请求重建，agent 以闭包
    注入节点，无需进 State。
    mentions（v1.8 StageC）：@ 文档限定检索——文档 source 列表，
    与用户可见性（及智能体 bindings）取交集后作为检索 $in 白名单；
    None / 空列表 = 未限定（原行为）。
    attachments（v1.8 StageD）：对话附件 [{name, text}]（api/chat.py
    上传端点解析的临时全文，不入库）——编入编号资料（source=附件名，
    引用照常标注），检索未命中/低分时仍强制走 kb 以附件作答；
    None / 空 = 无附件（原行为）。
    kb_ids（v1.17.0 多知识库）：启用知识库 id 列表——None / 空 =
    全部启用库；非空时按注册表过滤。多库时向量通道逐库检索跨库
    归并、BM25 语料跨库拼接（hybrid.py multi 系列）；仅一个库时
    行为与单库完全一致。
    """
    from auth import visible_sources
    from config import get_chat_model, get_embedder
    from db import init_db as _init_db
    from db import list_kbs

    # v1.17：注册表读取前幂等建表（老测试临时库未先 init_db——时序兜底）
    _init_db(config.db_path_abs)
    embedder = get_embedder(config)
    chat_model = chat_model or get_chat_model(config)
    # 按注册表解析目标 collections。仅未登记任何知识库时兼容旧的默认单库。
    registered_kbs = list_kbs(config.db_path_abs)
    kb_rows = [kb for kb in registered_kbs if kb["enabled"]]
    if kb_ids:
        wanted = set(kb_ids)
        kb_rows = [k for k in kb_rows if k["id"] in wanted]
    elif not registered_kbs:
        kb_rows = [{"id": 0, "name": "默认知识库", "collection_name": config.collection_name}]
    kb_collections = []
    for kb in kb_rows:
        try:
            kb_collections.append((kb, get_collection(
                kb["collection_name"], config.persist_dir_abs, embedder)))
        except Exception:
            # v1.39.1：不再静默降级——ERROR + 堆栈留痕，便于发现初始化失败
            # 被误当成「库不存在」。首次构造已由 indexer.chroma_init_guard 串行化。
            logger.exception("知识库「%s」向量库不可达，跳过（FR-026 降级）", kb["name"])
    collections = [coll for _, coll in kb_collections]
    collection = collections[0] if collections else None

    @cache
    def retrieval_context():
        if len(collections) > 1:
            return build_hybrid_ctx_multi(collections, config)
        return build_hybrid_ctx(collection, config)
    # v1.18.0 FAQ 优先：faq 库全部 source（doc_meta.kb_id → kb_type），
    # classify_node 对这些块的 cosine 分加权并支持直答；空集零开销
    faq_sources: set[str] = set()
    if config.faq_priority_enabled:
        try:
            from db import list_doc_meta as _ldm
            _metas = _ldm(config.db_path_abs)
            _faq_kb_ids = {k["id"] for k in kb_rows if k.get("kb_type") == "faq"}
            if _faq_kb_ids:
                faq_sources = {
                    src for src, m in _metas.items()
                    if (m or {}).get("kb_id") in _faq_kb_ids
                }
        except Exception as e:  # noqa: BLE001 —— 注册表读失败按无 FAQ 处理
            logger.warning("FAQ 优先源表读取失败（跳过加权）：%s", e)
    # v1.50.0（上线前评审修复，高危）：SqliteSaver 连接按 db_path 进程内
    # 复用——原实现每请求新建 sqlite3.connect 且从不关闭，长期运行会句柄/
    # 内存泄漏。SqliteSaver 内部以 threading.Lock 串行化检查点读写，
    # 单连接跨请求复用安全；测试用临时库各自独立 key，互不影响。
    with _SAVER_LOCK:
        checkpointer = _SAVERS.get(config.db_path_abs)
        if checkpointer is None:
            checkpointer = SqliteSaver(
                sqlite3.connect(config.db_path_abs, check_same_thread=False)
            )
            _SAVERS[config.db_path_abs] = checkpointer
    # 业务表（session / qa_record 等）首次构建时幂等建表（LLD §1.8）
    # db_path 预先取好：audit_node 参数名须为 config（LangGraph 按参数名
    # 注入 RunnableConfig），会遮蔽外层 Config 对象，故节点内只可用 db_path
    db_path = config.db_path_abs
    init_db(db_path)

    # 文档可见性（v0.4.6，FR-029，LLD §2.9）：图构建时算一次，
    # classify_node 检索三通道消费；admin/None → None（不过滤 = 全可见）
    visible = visible_sources(db_path, user)
    # 智能体绑定 scope（v1.8 StageB）：bindings 非空时把检索范围收窄到
    # 绑定文档——与用户可见性取交集（None=全可见 → 直接用绑定集），
    # 交集为空则检索恒空 → refuse（权限口径与 FR-029 一致）
    # v1.8.2 企业级配置（agent 行字典字段全量生效）：
    #   mode             fast（跳过查询改写，秒级直答）/ reasoning（改写+推理）
    #   agent_type       rag（仅知识库）/ web（全网搜索）/ hybrid（先库后网）
    #   history_rounds   多轮历史窗口（轮数，0=不带历史）
    #   kb_enabled       知识库检索开关（关闭后不再检索，走纯对话/全网）
    #   web_search       网络搜索开关（并入工具集，并提供 web_node 兜底）
    #   tools            勾选的本地工具 id 列表（未勾选不路由、不绑定）
    #   mcp_servers      该智能体专属 MCP 服务列表
    #   skills           技能 id 列表（拼入 system 提示词）
    #   long_term_memory 长期记忆注入/抽取开关
    # agent 为 None 时全部走原行为（向后兼容既有调用与测试）
    agent = agent or {}
    has_agent = bool(agent)
    agent_prompt = (agent.get("prompt") or "").strip() or None
    skill_prompt = build_skill_prompt(agent.get("skills"), db_path=config.db_path_abs)
    if skill_prompt:
        agent_prompt = "\n".join(p for p in (agent_prompt, skill_prompt) if p)
    mode = (agent.get("mode") or "fast") if has_agent else "reasoning"
    # v1.9.2：「默认（不用智能体）」也具备联网能力（先库后网）——用户实测
    # 期望「知识库没有就上网查」，不再只做兜底闲聊。离线模式无真实网络，
    # 仍按 rag 处理（未命中走兜底），保证离线演示与既有测试口径不变。
    agent_type = (
        (agent.get("agent_type") or "rag") if has_agent
        else ("rag" if config.offline else "hybrid")
    )
    kb_enabled = bool(agent.get("kb_enabled", True)) if has_agent else True
    strict_kb = bool(agent.get("strict_kb", False)) if has_agent else False
    # v1.8.4：agent_type 是唯一事实来源——web/hybrid 隐含联网能力。
    # 老库若存在「类型选了混合但开关关闭」的脏数据（v1.8.4 前可保存），
    # 运行时也按启用处理，避免「选了 hybrid 却是 rag」「选了 web 却不联网」。
    web_enabled = bool(agent.get("web_search", False)) or agent_type in ("web", "hybrid")
    use_memory = bool(agent.get("long_term_memory", True)) if has_agent else True
    history_rounds = int(agent.get("history_rounds") or 0) if has_agent else -1
    # 推理脚手架只对显式 reasoning 智能体生效：无智能体（CLI/旧前端）
    # 保持原行为，避免改变既有默认口径
    reasoning = has_agent and mode == "reasoning"

    def _sys(text: str) -> str:
        """按运行模式拼 system 提示词：reasoning 追加推理脚手架。"""
        return text + _REASONING_DIRECTIVE if reasoning else text

    def _history(state: State) -> list:
        """多轮历史裁剪：智能体配置窗口（轮数×2 条），无智能体不裁剪。"""
        msgs = list(state.get("messages", []))
        if history_rounds < 0:
            return msgs
        return msgs[-history_rounds * 2:] if history_rounds else []

    bound = set(agent.get("bindings") or [])
    if bound:
        visible = (
            [s for s in visible if s in bound]
            if visible is not None else sorted(bound)
        )
    # @ 文档限定 scope（v1.8 StageC）：mentions 非空时把检索范围进一步
    # 收窄到所选文档——与可见性（及智能体 bindings）取交集；越权 source
    # 在此静默过滤（不泄露存在性），交集为空 → 检索恒空 → refuse
    if mentions:
        mset = set(mentions)
        visible = (
            [s for s in visible if s in mset]
            if visible is not None else sorted(mset)
        )
    # 附件伪文档（v1.8 StageD）：把上传附件转成 Document 编入编号资料——
    # source=附件名（引用照常标注）、section=用户附件（v1.9.8 起与
    # format_docs / citation_details 共用 ATTACHMENT_SECTION 常量，
    # 资料编号带「（用户附件）」标记、引用明细带 attachment 标志）；
    # 图每请求重建，以闭包注入各节点，无需进 State
    attachment_docs = [
        Document(page_content=a["text"],
                 metadata={"source": a["name"],
                           "section": ATTACHMENT_SECTION})
        for a in (attachments or []) if a.get("text")
    ]
    # 会话归属（v0.4.6，FR-027）：登录用户归属本人；免登录回退 cli_user
    user_id = user["id"] if user else DEFAULT_USER_ID
    # 离线标记（v1.7）：闭包快照供 memory_node 使用——audit_node 的经验表明
    # 节点参数名 config 会遮蔽外层 Config，故提前取标量
    is_offline = config.offline
    scoped_request = bool(mentions or kb_ids or bound)

    @cache
    def load_tools():
        """先判断本地说明和限定范围，再按需加载工具。"""
        if not config.tools_enabled:
            return []
        if has_agent:
            # 智能体配置的勾选工具（未勾选不装载）；网络搜索开关并入；
            # 离线不装载 web_search（避免测试触网，web_node 走演示文案）
            tool_set = get_tools_by_ids(
                agent.get("tools") or [],
                with_web=web_enabled and not config.offline,
            )
            if agent.get("mcp_servers"):
                # v1.13.0：先展开集成中心注册表引用（service_id → 内联配置，
                # 停用/不存在的服务丢弃），旧内联配置原样透传（v1.8.2 兼容）
                from agent.tools import expand_mcp_services
                mcp_cfg = expand_mcp_services(db_path, agent["mcp_servers"])
                if mcp_cfg:
                    tool_set = tool_set + load_mcp_servers(mcp_cfg)
        else:
            tool_set = get_local_tools()
            if config.mcp_command:
                import shlex
                tool_set = tool_set + load_mcp_tools(shlex.split(config.mcp_command))

        # v1.20.1：list_docs 需要权限与库范围——把注册表版本替换为按本次请求
        # （visible + 当前可用知识库）构造的受限实例，工具本身不再有全量视野
        if tool_set and any(t.name == "list_docs" for t in tool_set):
            from agent.tools import build_list_docs_tool
            scoped = build_list_docs_tool(kb_rows, visible, cfg=config)
            tool_set = [scoped if t.name == "list_docs" else t for t in tool_set]
        return tool_set

    def tools_for(question: str):
        tool_set = load_tools()
        if is_internal_org_question(question):
            return [tool for tool in tool_set if tool.name != "web_search"]
        return tool_set

    # ---------------- 节点 ----------------

    def rewrite_node(state: State) -> dict:
        """查询改写（FR-015，LLD §2.7）：多轮指代消解，首轮/离线透传。

        改写结果仅供检索通道；生成仍用原始问题（历史已在 prompt 中）。
        """
        if not mentions and not attachment_docs and assistant_intent(state["question"]):
            return {"rewritten_question": state["question"]}
        _t = time.perf_counter()
        rewritten = rewrite_query(
            state["question"], state.get("messages", []), chat_model, config.offline
        )
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.add("rewrite", (time.perf_counter() - _t) * 1000)
        return {"rewritten_question": rewritten}

    clarify_slots = parse_slot_whitelist(config.clarify_slot_whitelist)

    def _clarify_action(question: str, scored: list, threshold: float) -> dict | None:
        """FR-013 追问判定（严格门禁）。

        返回 classify 的附加字段：blocking 模式返回 route=clarify，
        note / 离线模式只返回 clarify 判定结果（由回答节点追加附注）。
        门禁优先级高于判定器：@mention、附件、严格库、内部组织问题、
        指令型提问一律不介入。判定器异常降级为 degraded 附注，不阻断。
        """
        if not config.clarify_enabled or mentions or attachment_docs:
            return None
        if strict_kb or is_internal_org_question(question):
            return None
        if is_instruction_question(question):
            return None
        degraded = False
        try:
            detected = detect_clarify(
                question, scored, threshold,
                min_score_ratio=config.clarify_min_score_ratio,
                min_chunks=config.clarify_min_chunks,
                tier_ratio=config.clarify_tier_ratio,
                slot_whitelist=clarify_slots,
            )
        except Exception as e:  # noqa: BLE001 —— 判定异常不得阻断作答（FR-013 降级）
            logger.warning("追问判定异常，降级为正常作答 + 附注：%s", e)
            detected = {"kind": "degraded", "slot": "", "matched_slot": "",
                        "values": [], "sources": []}
            degraded = True
        if not detected:
            return None
        # 降级/附注模式一律不阻断：degraded 必须在任何 mode 下走附注分支
        if degraded or config.offline or config.clarify_mode == "note":
            logger.info("追问判定命中，降级为非阻断附注（mode=%s offline=%s）：%s",
                        config.clarify_mode, config.offline, detected.get("kind"))
            return {"clarify": detected}
        logger.info("意图路由 → 追问澄清（%s / %s）", detected.get("kind"),
                    detected.get("slot") or detected.get("matched_slot"))
        return {"route": CLARIFY_ROUTE, "context": [], "clarify": detected}

    def classify_node(state: State) -> dict:
        """临时字段属于本轮，检查点只延续对话历史。"""
        if has_agent and mode == "fast":
            state = {**state, "rewritten_question": state["question"]}
        return {
            "rewritten_question": state.get("rewritten_question") or state["question"],
            "context": [], "web_sources": [], "clarify": {},
            "degraded": False, "strict_refuse": False, "internal_refuse": False,
            "scope_refuse": False, "answerability_refuse": False,
            "scoped_refuse": False, "local_answer": False,
            **classify_question(state),
        }

    def classify_question(state: State) -> dict:
        """意图分类（FR-022/024）：工具意图 → 闲聊 → 检索分数路由。

        工具意图匹配 rewritten_question（多轮追问「那上海呢」经改写后可正确
        路由，LLD §2.8），闲聊规则匹配原始问题；工具判定先于闲聊——
        「你能帮我查天气吗」会被泛化的「你能帮我」闲聊正则误吞。
        分数走 hybrid_retrieve 统一入口（FR-016/017）：口径由返回值
        指示（"rerank" / "cosine"），阈值随口径切换（LLD §2.5）。
        低于阈值拆两种（v1.4）：检索恒空（权限/空库）→ refuse（不泄露
        存在性）；有结果但低分 → fallback 兜底闲聊（声明未命中 + 通用
        知识回答 + 标注来源）。
        降级（FR-026）：检索失败 → refuse + degraded 标记（暂不可用文案）；
        分类器整体异常 → 默认走知识库链路（宁检索勿闲聊，空 context 由
        kb_node 兜底）。
        """
        try:
            question = state["question"]
            query = state.get("rewritten_question") or question
            local_intent = assistant_intent(question) if not mentions and not attachment_docs else ""
            if local_intent:
                return {"route": "casual" if local_intent == "identity" else "catalog",
                        "local_answer": True}
            internal_question = is_internal_org_question(question)
            tool_set = tools_for(question) if not scoped_request and not attachment_docs else []
            if tool_set and is_tool_intent(query, tool_set):
                logger.info("意图路由 → 工具调用：%s", question)
                return {"route": "tools"}
            if not scoped_request and not attachment_docs and _is_casual(question):
                logger.info("意图路由 → 闲聊：%s", question)
                return {"route": "casual", "context": []}
            # v1.8.2 智能体配置分流：全网搜索类型跳过知识库直连检索；
            # 知识库检索关闭且未启用网络搜索 → 纯对话
            if (agent_type == "web" or not kb_enabled) and not scoped_request:
                if attachment_docs:
                    return {"route": "kb"}
                if internal_question:
                    return {"route": "refuse", "internal_refuse": True}
                return {"route": "web" if web_enabled else "direct"}
            if collection is None:
                return {"route": "kb"} if attachment_docs else {
                    "route": "refuse", "degraded": bool(kb_rows), "scoped_refuse": scoped_request,
                }
            try:
                hybrid_ctx = retrieval_context()
                scored, metric = hybrid_retrieve(
                    query, collection, config, *hybrid_ctx, visible=visible,
                    collections=collections if len(collections) > 1 else None,
                )
            except Exception as e:  # noqa: BLE001 —— 检索失败降级拒答（§4.2）
                logger.warning("检索失败，降级为拒答（暂不可用文案）：%s", e)
                return {"route": "refuse", "context": [], "degraded": True}
            # v1.18.0 FAQ 优先：cosine 口径对 FAQ 库块加权并按新分重排；
            # rerank 口径不加权（Cross-Encoder 分已足够可判，对齐 WeKnora
            # faq_score_boost 主要作用于召回相似度的语义）
            top_is_faq_direct = False
            if faq_sources and metric == "cosine" and config.faq_priority_enabled:
                boosted: list[tuple] = []
                for doc, sc in scored:
                    if doc.metadata.get("source") in faq_sources:
                        boosted.append((doc, min(sc * config.faq_score_boost, 1.0)))
                    else:
                        boosted.append((doc, sc))
                boosted.sort(key=lambda p: -p[1])
                scored = boosted
            if faq_sources and config.faq_priority_enabled:
                top_doc = scored[0][0] if scored else None
                if top_doc is not None and top_doc.metadata.get("source") in faq_sources                         and scored[0][1] >= config.faq_direct_answer_threshold:
                    top_is_faq_direct = True
            max_score = max((s for _, s in scored), default=0.0)
            if top_is_faq_direct:
                logger.info("FAQ 直答（加权分 %.4f ≥ %.2f）→ kb",
                            scored[0][1], config.faq_direct_answer_threshold)
                return {"route": "kb", "context": prune_low_score(
                    scored, config.faq_direct_answer_threshold,
                    config.citation_min_score_ratio)}
            if metric == "rerank":
                threshold = config.rerank_refuse_threshold
            else:
                threshold = config.effective_refuse_threshold
            # v1.19.4 严谨性修复：多轮改写可能被历史语境带偏（话题切换时把
            # 新问题改写进旧话题——实测「知识库的切分策略」在电竞会话里被
            # 改写后检索未命中而转了全网）。改写检索未命中 ≠ 用户原话未命中：
            # 未达阈值且改写词 ≠ 原话时，用原话再检索一次，两轮取优；
            # 命中路径零额外开销（仅在未命中分支多一次检索）。
            if (should_refuse(max_score, threshold) or not scored) and query != question:
                try:
                    scored2, metric2 = hybrid_retrieve(
                        question, collection, config, *hybrid_ctx, visible=visible,
                        collections=collections if len(collections) > 1 else None,
                    )
                    max2 = max((s for _, s in scored2), default=0.0)
                    thr2 = (config.rerank_refuse_threshold if metric2 == "rerank"
                            else config.effective_refuse_threshold)
                    if scored2 and not should_refuse(max2, thr2):
                        logger.info("意图路由 → 知识库（改写检索未命中 %.4f，原话复检命中 %.4f）",
                                    max_score, max2)
                        scored, metric, max_score, threshold = scored2, metric2, max2, thr2
                except Exception as e:  # noqa: BLE001 —— 复检失败沿用改写检索判定
                    logger.warning("原话复检失败（沿用改写检索判定）：%s", e)
            if not scored or should_refuse(max_score, threshold):
                # 附件在场（v1.8 StageD）：检索未命中/低分仍走 kb——附件
                # 内容已编入编号资料，以附件作答而非兜底闲聊/拒答。
                # v1.9.9：context 传 [] 丢弃低于阈值的检索片段——用户显式
                # 提供附件即答案来源，低分片段属噪声（阈值语义 = 低于此即
                # 知识库无相关内容），编号进提示词会稀释注意力、污染引用
                # 卡，离线摘录模型还会错摘噪声片段；显式圈定（@）保留、
                # 隐式检索低分丢弃
                if attachment_docs:
                    logger.info("意图路由 → 知识库（附件在场，检索 %s 低分 %.4f——"
                                "低分片段不编号，引用仅附件）", metric, max_score)
                    return {"route": "kb", "context": []}
                # @ 限定在场（v1.8 收口实测）：用户显式圈定范围即明确意图，
                # 「总结一下」等指令型提问与切片的语义相似度天然偏低，按
                # 阈值拒答违背预期——@ 文档检索得到内容即强制 kb 作答
                if mentions and scored:
                    logger.info("意图路由 → 知识库（@ 限定在场，低分 %.4f 信任用户意图）",
                                max_score)
                    return {"route": "kb", "context": scored}
                # v1.20.3（V-01）：第一人称组织问题（我们公司/本公司/我司/
                # 本部门…）且知识库无依据时，不得把外部公开信息当作本组织
                # 内部事实（全网搜索会把别家公司数据答成「我们公司目标」）。
                # 选择「明确拒答」落地：先不联网，说明内部资料缺失边界。
                if internal_question:
                    logger.info("意图路由 → 拒答（内部组织问题，知识库未命中 %.4f）",
                                max_score)
                    return {"route": "refuse", "context": [],
                            "internal_refuse": True}
                # 严格库模式（v1.8.3）：未达阈值即拒答，不做通用知识兜底、
                # 也不转全网搜索——这是该智能体与「深度推理」最直观的差异
                if strict_kb:
                    logger.info("意图路由 → 严格库拒答（strict_kb，最高分 %.4f < 阈值 %.4f）",
                                max_score, threshold)
                    return {"route": "refuse", "context": [], "strict_refuse": True}
                if scoped_request:
                    return {"route": "refuse", "scoped_refuse": True}
                # 混合检索类型（v1.8.2）：知识库未命中转全网搜索兜底
                # v1.37.0：总开关 web_fallback_enabled 关闭时不进此分支，
                # 继续按既定优先级往下走（检索恒空拒答 / clarify / 查询改写 /
                # fallback），全程不调用 web_search。
                if agent_type == "hybrid" and web_enabled and config.web_fallback_enabled:
                    logger.info("意图路由 → 全网搜索（混合类型，知识库未命中）")
                    return {"route": "web", "context": []}
                if not scored:
                    # 检索恒空（FR-029 权限不可见 / 空库）：保持拒答——
                    # 兜底闲聊会用通用知识「答出来」，且统一文案不泄露
                    # 未授权文档的存在性（retriever 契约，LLD §2.9）
                    logger.info("意图路由 → 拒答（检索恒空：权限不可见或空库）")
                    return {"route": "refuse", "context": scored}
                # 有检索结果但不达阈值（v1.4）：不再冷拒答，走兜底闲聊——
                # 声明未命中 + 通用知识回答 + 标注不来自知识库（防幻觉折中）
                # v1.21.0（FR-013）：低分带内先做追问判定；插在 V-01 内部问题
                # 拒答、严格库、mixed 转 web、检索恒空之后，既保证 D5 仍拒答，
                # 也不抢占赛事比分的 web 分支。命中则阻断/附注。
                clarify = _clarify_action(question, scored, threshold)
                if clarify and clarify.get("route") == CLARIFY_ROUTE:
                    return clarify
                # v1.26.0（FR-048）：查询改写兜底——把措辞换成文档式问法再检索一次。
                # 插入位置：V-01 内部问题、严格库、mixed 转 web、检索恒空、clarify
                # 判定之后，只服务「本该拒答但可能只是问法不对」的兜底带；
                # @ 限定与附件是用户显式指定的答案来源，显式豁免、不扩写。
                # 改写只影响检索请求，返回的仍是库内真实块（引用不失真）；
                # 失败/超时/输出异常一律沿用原链路（增强路径不得拉低可用性）。
                if (config.query_expand_enabled
                        and not attachment_docs and not mentions):
                    _t_exp = time.perf_counter()
                    _tr = obs_timing.current()
                    if _tr is not None:
                        _tr.count("expand")
                    try:
                        hit_x = expand_and_retrieve(
                            question,
                            lambda q: hybrid_retrieve(
                                q, collection, config, *hybrid_ctx,
                                visible=visible,
                                collections=(collections
                                             if len(collections) > 1 else None),
                            ),
                            config,
                        )
                        if hit_x:
                            expanded, scored_x, metric_x = hit_x
                            max_x = max((s for _, s in scored_x), default=0.0)
                            thr_x = (config.rerank_refuse_threshold
                                     if metric_x == "rerank"
                                     else config.effective_refuse_threshold)
                            refused_x, signal_x = should_refuse_multi(
                                question, scored_x, thr_x, config)
                            if not refused_x:
                                logger.info(
                                    "意图路由 → 知识库（查询改写命中 %s：原 %.4f → "
                                    "改写 %.4f｜%s）", metric_x, max_score, max_x,
                                    expanded)
                                return {"route": "kb", "context": prune_low_score(
                                    scored_x, thr_x,
                                    config.citation_min_score_ratio)}
                            logger.info(
                                "查询改写未跨阈（原 %.4f → 改写 %.4f，%s），沿用拒答判定",
                                max_score, max_x, signal_x.get("by"))
                    except Exception as e:  # noqa: BLE001 —— 失败降级原链路
                        logger.warning("查询改写检索失败（降级原链路）：%s", e)
                    finally:
                        if _tr is not None:
                            _tr.add("expand", (time.perf_counter() - _t_exp) * 1000)
                logger.info("意图路由 → 兜底闲聊（口径 %s，最高分 %.4f < 阈值 %.4f）",
                            metric, max_score, threshold)
                result = {"route": "fallback", "context": scored}
                if clarify:
                    result.update(clarify)
                return result
            logger.info("意图路由 → 知识库（口径 %s，最高分 %.4f）", metric, max_score)
            # v1.24.0 多信号拒答：基础阈值已放行，但问题问的是能力维度、
            # 该维度词不在任何检索证据中（如「知识库支持哪些语言的文档」），
            # 且其余问题词在证据中有依据 → 属近域未收录，拒答而非硬答。
            # 附件 / @ 限定是用户显式指定的答案来源，不适用该规则。
            if not attachment_docs and not mentions:
                scope_refused, scope_signal = should_refuse_multi(
                    question, scored, threshold, config)
                if scope_refused:
                    logger.info(
                        "意图路由 → 拒答（多信号 %s，维度 %s 未收录，Top1 %.4f，"
                        "grounding %s）", scope_signal.get("by"),
                        scope_signal.get("attribute"), max_score,
                        scope_signal.get("grounding"))
                    return {"route": "refuse", "context": [],
                            "scope_refuse": True}
            # v1.20.3（V-04）：剔除低于阈值比例下限的同批噪声片段，
            # 避免引用卡混入 score≈1e-4 的无关内容（至少保留最高分 1 条）
            kept = prune_low_score(scored, threshold,
                                   config.citation_min_score_ratio)
            if len(kept) < len(scored):
                logger.info("引用过滤：%d → %d 个片段（下限=阈值 %.2f × 比例 %.2f）",
                            len(scored), len(kept), threshold,
                            config.citation_min_score_ratio)
            # v1.21.0（FR-013）：高置信路径只在「多值冲突」时介入；缺参数
            # 需要低置信同档场景，不在此处判定。@mention/附件/内部问题/
            # 指令型提问由 _clarify_action 统一豁免。
            clarify = _clarify_action(question, scored, threshold)
            if clarify and clarify.get("route") == CLARIFY_ROUTE:
                return clarify
            result = {"route": "kb", "context": kept}
            if clarify:
                result.update(clarify)
            return result
        except Exception as e:  # noqa: BLE001 —— 分类失败默认走知识库链路（§4.2）
            logger.warning("意图分类失败，默认走知识库链路（宁检索勿闲聊）：%s", e)
            return {"route": "kb", "context": []}

    def answerability_node(state: State) -> dict:
        """可答性判定（v1.27.0，FR-050）：证据是否陈述了问题所问的答案槽。

        位置：classify_node 判定 kb 之后、kb_node 生成之前——V-01 / 严格库 /
        clarify / 拒答合议 / 查询改写都已完成，只对「已准备作答」的请求执行。
        附件分支豁免（用户显式提供答案来源）；@mention 不豁免（只限定范围，
        不保证范围内有答案）。
        降级（FR-026）：关闭开关 / 离线 / 无证据 / 判定不可用 → 返回 {} 继续
        kb_node，维持 v1.26.0 行为（失败不得拉低可用性）。
        """
        if not config.answerability_enabled or is_offline:
            return {}
        if attachment_docs:
            logger.info("可答性判定豁免（附件在场，用户已指定答案来源）")
            return {}
        scored = list(state.get("context") or [])
        if not scored:
            return {}
        # 用改写后问题（多轮指代已消解）判定，与检索所用 query 同源；
        # 单轮场景 rewritten_question 等于原问题。
        query = state.get("rewritten_question") or state["question"]
        # v1.32.0（TTFT 优化 1）：高置信 B 类题跳过判定调用——只改「何时调用」，
        # 不改判定判据；A/C 类事实题与负向题仍走原判定（见 answerability.py 注释）。
        if is_high_confidence_answerable(query, scored, config):
            logger.info(
                "可答性判定跳过（高置信 B 类：top1=%.4f）", float(scored[0][1])
            )
            return {}
        _t = time.perf_counter()
        verdict = judge_answerability(query, scored, config)
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.add("answerability", (time.perf_counter() - _t) * 1000)
        if verdict is None or verdict.get("answerable"):
            return {}
        logger.info("可答性判定 → 拒答（缺失：%s）", verdict.get("missing") or "-")
        return {"route": "refuse", "context": [],
                "answerability_refuse": True}

    def kb_node(state: State) -> dict:
        """知识库问答（FR-009~012）：检索片段 → 编号 → 提示词 → 流式生成。

        降级（FR-026）：空 context（分类降级进入）→ 「暂不可用」兜底；
        生成中断 → stream_answer_safe 保留已生成部分 + 中断标记。
        """
        # v1.23.0（FR-044）：子块用于检索，喂模型前按顺序扩展为父块正文；
        # 条数与顺序不变，引用编号仍与 state["context"] 一一对应。
        docs = [
            expand_to_parent(doc, config.parent_expansion_enabled)
            for doc, _ in state["context"]
        ]
        if not docs and not attachment_docs:
            logger.warning("知识库分支无检索结果（分类降级兜底：暂不可用提示）")
            return {"answer": UNAVAILABLE_MESSAGE, "degraded": True,
                    "messages": [HumanMessage(content=state["question"]),
                                 AIMessage(content=UNAVAILABLE_MESSAGE)]}
        # 附件伪文档（v1.8 StageD）：编入编号资料一起送入提示词——
        # 引用编号连续，OfflineChatModel 摘录 / 联机模型引用均自然标注附件名
        context_str = format_docs(docs + attachment_docs)
        # 已确认长期记忆注入（v1.7）：最多取最近 8 条，供个性化参考；
        # 智能体 long_term_memory=False 时不注入（v1.8.2 配置生效）
        memories = [
            m["content"] for m in list_memories(db_path, user_id, status="confirmed")
        ][:8] if use_memory else []
        # 智能体设定注入（v1.8 StageB）：追加到 system 条款（build_prompt 内）；
        # 附件在场（v1.9.8）：追加「（用户附件）」来源辨析条款，模型能正确
        # 声明内容来自用户附件，不再答对内容却否认「并非来自附件」
        messages = build_prompt(context_str, state["question"],
                                memories=memories, agent_prompt=agent_prompt,
                                has_attachment=bool(attachment_docs))
        # 深度推理模式（v1.8.3）：在 system 末尾追加推理脚手架，
        # 让「先拆解 → 分步推理 → 结构化结论」真正进入生成
        if reasoning:
            messages[0] = SystemMessage(
                content=f"{messages[0].content}{_REASONING_DIRECTIVE}"
            )
        # 多轮（FR-012）：历史消息插在 system 与当轮 human 之间（增量消息原则）；
        # v1.8.2 按智能体 history_rounds 裁剪窗口
        history = _history(state)
        if history:
            messages = [messages[0]] + list(history) + [messages[1]]
        _t_gen = time.perf_counter()
        answer = stream_answer_safe(chat_model, messages)
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.add("generate", (time.perf_counter() - _t_gen) * 1000)
        # v1.21.0（FR-013 降级）：判定器命中但处于 note/离线模式时，
        # 正常答案末尾追加附注；未命中时 clarify 为空，answer 原样返回。
        if state.get("clarify"):
            answer = append_clarify_note(answer, state["clarify"])
        logger.info(
            "回答完成 | 引用出处：%s",
            "; ".join(extract_source(d) for _, d in number_docs(docs)),
        )
        return {
            "answer": answer,
            # 附件伪文档回填 context（v1.8 StageD）：cite_sources 引用明细
            # 需包含附件名（distance 0.0 仅占位，引用展示不用距离）
            "context": list(state["context"]) + [(d, 0.0) for d in attachment_docs],
            "messages": [HumanMessage(content=state["question"]),
                         AIMessage(content=answer)],
        }

    def casual_node(state: State) -> dict:
        """闲聊回应（FR-022 casual 分支）：不走检索，直接生成。"""
        if state.get("local_answer"):
            return {"answer": ASSISTANT_INTRO,
                    "messages": [HumanMessage(content=state["question"]),
                                 AIMessage(content=ASSISTANT_INTRO)]}
        messages = [SystemMessage(content="你是企业知识库智能问答助手，请简短友好地回应闲聊。")]
        # 智能体设定注入（v1.8 StageB）：紧跟主 system，先于 human
        if agent_prompt:
            messages.append(SystemMessage(content=f"【智能体设定】{agent_prompt}"))
        # 附件注入（v1.8 StageD）：闲聊分支不走检索，附件全文以 system
        # 补充给模型，回答「结合附件打个招呼」这类诉求时可参考
        if attachment_docs:
            attach_text = "\n\n".join(
                f"【附件：{d.metadata['source']}】\n{d.page_content}"
                for d in attachment_docs
            )
            messages.append(SystemMessage(
                content=f"用户随消息附带了以下附件内容，回答时可参考：\n\n{attach_text}"
            ))
        messages.append(HumanMessage(content=state["question"]))
        answer = stream_answer_safe(chat_model, messages)
        return {"answer": answer,
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=answer)]}

    def catalog_node(state: State) -> dict:
        """直接展示索引清单，按本轮可见范围取样。"""
        rows = []
        unavailable = len(kb_collections) != len(kb_rows)
        allowed = set(visible) if visible is not None else None
        for kb, coll in kb_collections:
            try:
                sources = list_collection_sources(coll)
            except Exception:
                logger.exception("知识库目录读取失败：%s", kb["name"])
                unavailable = True
                continue
            rows.extend(
                {"kb_id": kb["id"], "kb_name": kb["name"], "chunks": row["chunks"],
                 "source": row["source"].replace("\\", "/").rsplit("/", 1)[-1]}
                for row in sources if allowed is None or row["source"] in allowed
            )
        answer = format_doc_list(rows, [] if visible is not None and not rows else None, limit=8)
        if unavailable:
            answer = ("部分知识库暂时无法读取，以下是当前可查的文档。\n\n" + answer
                      if rows else UNAVAILABLE_MESSAGE)
        elif rows:
            answer += "\n\n你可以直接提问，也可以到「知识库」查看完整清单。"
        return {"answer": answer,
                "route": "refuse" if scoped_request and not rows else "catalog",
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=answer)]}

    def fallback_node(state: State) -> dict:
        """兜底闲聊（v1.4，FR-018 体验演进）：知识库未命中 → 通用知识流式回答。

        与 refuse 的边界：检索恒空（权限不可见/空库）和检索降级仍走
        refuse；仅「有检索结果但不达阈值」进入本节点。三段式输出
        （声明未命中 → 通用知识回答 → 标注不来自知识库）由 system
        提示词约束；多轮历史同样注入（FR-012）。离线模式由
        OfflineChatModel 的闲聊模板兜底（FR-038 链路不断）。
        """
        messages = [
            SystemMessage(content=_FALLBACK_SYSTEM_REASONING if reasoning
                          else _FALLBACK_SYSTEM)
        ]
        # 智能体设定注入（v1.8 StageB）
        if agent_prompt:
            messages.append(SystemMessage(content=f"【智能体设定】{agent_prompt}"))
        history = _history(state)
        if history:
            messages = messages + list(history)
        messages.append(HumanMessage(content=state["question"]))
        answer = stream_answer_safe(chat_model, messages)
        # v1.21.0（FR-013 降级）：note/离线模式命中澄清时追加末尾附注
        if state.get("clarify"):
            answer = append_clarify_note(answer, state["clarify"])
        logger.info("兜底闲聊完成（未命中 → 通用知识回答）")
        return {"answer": answer,
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=answer)]}

    def _rule_tool_answer(question: str, tool_set: list) -> str:
        """离线/降级工具回答（FR-026/038）：规则选工具 → 执行 → 模板组织。"""
        fn, kwargs = select_tool_by_rule(question, tool_set)
        if fn is None:
            return ("抱歉，我没有找到可处理该问题的工具，"
                    "请换个问法或提问知识库相关问题。")
        result = invoke_tool(fn, kwargs)
        logger.info("规则工具执行：%s(%s)", fn.name, kwargs)
        return f"根据工具 {fn.name} 的查询结果：{result}"

    def tools_node(state: State) -> dict:
        """工具调用（FR-024/025，LLD §2.8）：在线单轮 ReAct / 离线规则降级。

        在线：bind_tools 绑定 → 模型决策 tool_calls → run_tool_calls 执行
        （异常回填不中断）→ ToolMessage 回填 → 二次 invoke 终答。
        离线/绑定失败：select_tool_by_rule 规则选工具（FR-026 降级）。
        中间 tool_calls / ToolMessage 不入 State.messages（只追加原问题 +
        终答，保持多轮历史干净）；节点整体异常 → 「暂不可用」提示。
        """
        question = state["question"]
        tool_set = tools_for(question)
        try:
            bound_model, bound = (None, False)
            if not config.offline and tool_set:
                bound_model, bound = bind_tools(chat_model, tool_set)
            if bound:
                msgs = [SystemMessage(content=_sys(_TOOLS_SYSTEM_PROMPT))]
                # 智能体设定注入（v1.8 StageB）
                if agent_prompt:
                    msgs.append(SystemMessage(content=f"【智能体设定】{agent_prompt}"))
                history = _history(state)
                if history:
                    msgs = msgs + list(history)
                msgs.append(HumanMessage(content=question))
                ai, called = _react_with_tools(bound_model, msgs, tool_set)
                answer = message_text(ai.content).strip()
                if not answer:
                    answer = (
                        "已执行工具查询，但模型未给出文字结论；"
                        "请缩小问题范围（例如先问单张表）后重试。"
                    )
                if called:
                    logger.info("工具调用完成：%s（%d 次调用）",
                                ", ".join(called), len(called))
                else:
                    logger.info("模型未发起工具调用，直接回答")
            else:
                answer = _rule_tool_answer(question, tool_set)
        except Exception as e:  # noqa: BLE001 —— 工具链路异常降级，不崩溃
            logger.warning("工具调用链路异常（降级：暂不可用提示）：%s", e)
            answer = UNAVAILABLE_MESSAGE
        return {"answer": answer,
                "messages": [HumanMessage(content=question),
                             AIMessage(content=answer)]}

    def web_node(state: State) -> dict:
        """全网搜索（v1.8.2，对齐 WeKnora「全网搜索 / 混合检索」类型）。

        调 web_search 工具取最新资料 → 结果编入 system → 模型依据资料作答。
        离线模式不触网（固定演示文案，FR-038 口径）；未配置 TAVILY_API_KEY
        时工具返回明确提示，仍由模型组织成友好答复（不假装搜到）。
        """
        query = state.get("rewritten_question") or state["question"]
        if config.offline:
            result = (f"【离线演示】已模拟联网检索「{query}」，"
                      "离线模式不发起真实网络请求。")
        else:
            result = invoke_tool(web_search, {"query": query})
        # v1.20.4：全部候选被过滤 → 不给结论，避免生成「有引用但点开是死链」
        if not config.offline and result.strip() == WEB_NO_SOURCE_MESSAGE:
            logger.info("联网来源全部被过滤（无可用来源），降级为无来源说明")
            return {"answer": WEB_NO_SOURCE_ANSWER,
                    "web_sources": [],
                    "messages": [HumanMessage(content=state["question"]),
                                 AIMessage(content=WEB_NO_SOURCE_ANSWER)]}
        # v1.19.4：从检索结果解析结构化来源（标题 + URL），供审计落库 →
        # 产物聚合（网页类）。web_search 输出格式："N. 标题（URL）\n   内容"
        web_sources: list[dict] = []
        for m in re.finditer(r"^\s*\d+\.\s*(.+?)（(https?://[^）]+)）", result, re.MULTILINE):
            web_sources.append({"source": m.group(2).strip(), "section": m.group(1).strip()[:80]})
        if not config.offline and not web_sources:
            if result.startswith("网络搜索未启用"):
                message = "当前未配置联网搜索。可以换一个知识库内的问题，或联系管理员启用联网搜索。"
            elif result.startswith("网络搜索请求失败"):
                message = "联网搜索暂时不可用，请稍后重试。"
            else:
                message = WEB_NO_SOURCE_ANSWER
            return {"answer": message, "web_sources": [],
                    "messages": [HumanMessage(content=state["question"]), AIMessage(content=message)]}
        messages = [SystemMessage(content=_sys(_WEB_SYSTEM))]
        if agent_prompt:
            messages.append(SystemMessage(content=f"【智能体设定】{agent_prompt}"))
        messages.append(SystemMessage(content=f"联网检索结果：\n\n{result}"))
        history = _history(state)
        if history:
            messages = messages + list(history)
        messages.append(HumanMessage(content=state["question"]))
        answer = stream_answer_safe(chat_model, messages)
        logger.info("全网搜索完成（%d 字检索结果，%d 个来源）", len(result), len(web_sources))
        return {"answer": answer,
                "web_sources": web_sources,
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=answer)]}

    def direct_node(state: State) -> dict:
        """纯对话（v1.8.2）：知识库检索关闭且未启用网络搜索时的通用问答。"""
        messages = [SystemMessage(content=_sys(_DIRECT_SYSTEM))]
        if agent_prompt:
            messages.append(SystemMessage(content=f"【智能体设定】{agent_prompt}"))
        history = _history(state)
        if history:
            messages = messages + list(history)
        messages.append(HumanMessage(content=state["question"]))
        answer = stream_answer_safe(chat_model, messages)
        logger.info("纯对话完成（知识库检索关闭）")
        return {"answer": answer,
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=answer)]}

    def refuse_node(state: State) -> dict:
        """拒答（FR-018/026，v1.4 收窄）：检索恒空 → 统一拒答文案（不泄露
        存在性）；降级 → 暂不可用；严格库模式（v1.8.3）→ 说明设计边界。"""
        if state.get("degraded"):
            msg = UNAVAILABLE_MESSAGE
        elif state.get("internal_refuse"):
            msg = INTERNAL_ORG_MESSAGE
        elif state.get("scoped_refuse"):
            msg = "所选知识库或文档中暂无足够依据。可以调整检索范围，或补充相关资料后再问。"
        elif state.get("strict_refuse"):
            msg = STRICT_KB_MESSAGE
        elif state.get("answerability_refuse"):
            msg = ANSWERABILITY_MESSAGE
        else:
            msg = REFUSAL_MESSAGE
        return {"answer": msg,
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=msg)]}

    def clarify_node(state: State) -> dict:
        """追问澄清（v1.21.0，FR-013）：只发一条模板反问，不调模型。

        context 恒为空 → 引用明细为空；answer 由判定结果生成。可选 LLM
        润色默认关闭（config.clarify_llm_polish），失败回落模板。
        """
        detected = state.get("clarify") or {}
        question = build_clarify_question(detected)
        if config.clarify_llm_polish and not config.offline:
            question = polish_clarify_question(chat_model, question)
        logger.info("追问澄清完成（不调模型、零引用）：%s", question)
        return {"answer": question, "context": [],
                "messages": [HumanMessage(content=state["question"]),
                             AIMessage(content=question)]}

    def route_decision(state: State) -> str:
        """条件边（FR-022/024）：按 route 分流到对应节点（八分支）。

        v1.8.2 新增 web（全网搜索）/ direct（纯对话）；
        v1.21.0 新增 clarify（FR-013 追问澄清）；
        v1.27.0 kb 先经 answerability_node 做可答性判定（FR-050），
        判定通过后再进 kb_node 生成。
        """
        return {"kb": "answerability_node", "casual": "casual_node",
                "catalog": "catalog_node",
                "fallback": "fallback_node",
                "refuse": "refuse_node", "tools": "tools_node",
                "web": "web_node", "direct": "direct_node",
                CLARIFY_ROUTE: "clarify_node"}[state["route"]]

    def audit_node(state: State, config: RunnableConfig) -> dict:
        """审计落库（FR-014/021）：三分支公共汇聚点，每轮问答一条记录。

        参数名必须是 config 且类型注解必须是 RunnableConfig：LangGraph
        按签名检查，二者缺一都不注入（改名断流；注解为 dict 仅告警不注入）。
        thread_id 从 config.configurable 取——与 SqliteSaver 检查点同源，
        session.id 即 thread_id（数据库设计说明书 §3.3）；缺失（未按会话
        调用）时跳过落库。db 异常只记日志，不影响已产出的回答（FR-026）。
        注意：本参数遮蔽外层 Config 对象，节点内改用闭包变量 db_path。
        """
        tid = (config.get("configurable") or {}).get("thread_id")
        if not tid:
            logger.debug("未配置 thread_id，跳过审计落库")
            return {}
        _t = time.perf_counter()
        _tr = obs_timing.current()
        try:
            create_session(
                db_path, tid, user_id=user_id,
                title=state["question"][:SESSION_TITLE_LEN],
            )
            save_qa_record(
                db_path, tid,
                question=state["question"], answer=state["answer"],
                # refused 口径（v1.4）：知识库未覆盖 = refuse（权限/空库/
                # 降级）+ fallback（低分兜底）——兜底回答不经知识库，审计
                # 与幻觉实验（FR-041）均按「未命中」归档
                refused=state["route"] in ("refuse", "fallback"),
                # v1.19.4：联网检索来源也落引用（URL → 产物聚合「网页」类）
                # v1.20.3（V-03）：统一经 export_citations 产出结构化引用
                # （知识库/网页均带 kind 与 no，历史回放可区分来源类型）
                citations=export_citations(state) or None,
                # v1.38.0：持久化意图路由原值，供历史回放还原真实来源徽标
                # （此前 fallback 与 refuse 都是 refused=1 且零引用，前端无法区分）
                route=state["route"],
            )
        except Exception as e:  # noqa: BLE001 —— 落库失败不影响主流程
            logger.warning("审计落库失败（降级跳过）：%s", e)
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.phase("audit", (time.perf_counter() - _t) * 1000)
        return {}

    def memory_node(state: State, config: RunnableConfig) -> dict:
        """记忆抽取（v1.7 对齐 WeKnora 记忆确认流）：audit 后单次小 prompt。

        仅 kb / casual 路由触发（检索/工具问答才有稳定用户意图信号；
        拒答与兜底无记忆价值）；离线模式跳过（OfflineChatModel 产出无意义）。
        抽取产出 pending 记忆，用户在个人中心确认后注入 build_prompt。
        参数名 config 须为 RunnableConfig（thread_id 注入，同 audit_node）。
        db / 模型异常只记日志，不影响问答主流程。
        """
        if (is_offline or not use_memory or state.get("local_answer")
                or state["route"] not in ("kb", "casual")):
            return {}
        if defer_memory:
            # v1.28.1：API 侧把记忆抽取挪到 final 之后（deferred_memory），
            # 图内直接跳过，终态事件不再等待这段 LLM 耗时。
            return {}
        tid = (config.get("configurable") or {}).get("thread_id")
        if not tid:
            return {}
        _t = time.perf_counter()
        extract_memory(db_path, user_id, chat_model, state["question"],
                       state.get("answer", ""), tid)
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.phase("memory", (time.perf_counter() - _t) * 1000)
        return {}

    # ---------------- 组装 ----------------
    graph = StateGraph(State)
    graph.add_node("rewrite_node", rewrite_node)
    graph.add_node("classify_node", classify_node)
    graph.add_node("answerability_node", answerability_node)
    graph.add_node("kb_node", kb_node)
    graph.add_node("casual_node", casual_node)
    graph.add_node("catalog_node", catalog_node)
    graph.add_node("fallback_node", fallback_node)
    graph.add_node("tools_node", tools_node)
    graph.add_node("web_node", web_node)
    graph.add_node("direct_node", direct_node)
    graph.add_node("refuse_node", refuse_node)
    graph.add_node("clarify_node", clarify_node)
    graph.add_node("audit_node", audit_node)
    graph.add_node("memory_node", memory_node)
    # v1.8.2 运行模式：fast（快速问答）跳过查询改写节点，秒级直答；
    # reasoning（智能推理）保留改写（多轮指代消解）+ 分步推理提示
    if has_agent and mode == "fast":
        graph.add_edge(START, "classify_node")
    else:
        graph.add_edge(START, "rewrite_node")
        graph.add_edge("rewrite_node", "classify_node")
    graph.add_conditional_edges("classify_node", route_decision)
    # v1.27.0：可答性判定通过 → kb 生成；判为不可答 → 专用拒答文案
    graph.add_conditional_edges(
        "answerability_node",
        lambda s: "refuse_node" if s.get("route") == "refuse" else "kb_node")
    for node in ("kb_node", "casual_node", "catalog_node", "fallback_node", "tools_node",
                 "web_node", "direct_node", "refuse_node", "clarify_node"):
        graph.add_edge(node, "audit_node")
    graph.add_edge("audit_node", "memory_node")
    graph.add_edge("memory_node", END)
    compiled = graph.compile(checkpointer=checkpointer)
    if defer_memory:
        # v1.28.1：供 API 在 final 事件之后调用（记忆抽取挪出关键路径）。
        # 判定条件与 memory_node 完全一致（离线/开关/路由），保证落库语义不变。
        def _deferred_memory(question: str, answer: str, thread_id: str,
                             route: str) -> None:
            if is_offline or not use_memory or route not in ("kb", "casual"):
                return
            if not thread_id:
                return
            extract_memory(db_path, user_id, chat_model, question, answer,
                           thread_id)

        compiled.deferred_memory = _deferred_memory
    return compiled


def cite_sources(state: State) -> list[dict]:
    """终态引用明细（FR-020/021）：供表示层展示出处 / 落库审计。

    v1.18.3：透传 context 原始 (doc, score) 供 citation_details 带
    相似度（前端片段卡徽章）。
    v1.20.3（V-04）：context 已在 classify_node 按阈值比例过滤，
    编号与提示词 format_docs 严格对应。
    """
    scored = list(state.get("context", []))
    docs = [doc for doc, _ in scored]
    return citation_details(number_docs(docs), scored=scored)


def export_citations(state: State) -> list[dict]:
    """按路由产出结构化引用明细（v1.20.3，V-03）。

    kb → 知识库片段（kind="kb"）；web → 网页来源（kind="web"，编号与
    检索结果序号一致）；其余路由无引用。接口层与审计落库共用本函数，
    保证「正文 [n] ↔ citations 索引 ↔ 历史回放」三处口径一致。
    """
    route = state.get("route")
    if route == "kb":
        return cite_sources(state)
    if route == "web":
        return web_citations(state.get("web_sources") or [],
                             state.get("answer") or "")
    return []
