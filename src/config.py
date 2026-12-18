"""配置管理（FR-034 密钥管理 / FR-035 配置管理）。

职责：集中管理模型名、API 密钥、base_url、chunk 参数、topK、拒答阈值等。
设计依据：详细设计说明书 §1.11 / §4 参数清单。
安全约定：API 密钥仅从环境变量 / .env 读取，不落库、不进 Git（FR-034）。

离线自检（FR-038）：offline=True 时，向量化与对话生成替换为内置
假实现（utils.offline 的哈希向量器 / 模板模型），全链路不依赖外部 API。
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

# 项目根目录：所有相对路径（data/、chroma_db/、logs/、app.db）以它为基准，
# 保证从任意工作目录启动程序路径都正确。
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 支持 .env 双保险：即使环境变量未配置，项目根的 .env 也能提供密钥
_ENV_FILE = PROJECT_ROOT / ".env"


@dataclass
class Config:
    """全局配置（详细设计说明书 §4 参数清单）。

    路径类字段存相对 PROJECT_ROOT 的相对形式，用 abs_* 方法取绝对路径。
    """

    # --- 文档切分（FR-003） ---
    chunk_size: int = 600            # 切分块字符数（800→600：主题更聚焦，见 FR-042 调优）
    chunk_overlap: int = 100          # 块间重叠，防语义切断

    # --- 结构化切分与父子块（v1.23.0，FR-043/044） ---
    structured_split_enabled: bool = True   # 关闭回退旧递归切分（测试 / 回滚用）
    # 语料依据：AI 知识库 9 个多主题段落 225–289 字，其余段落 ≤179 字；
    # 上限 200 恰好只切多主题段落，目标 150 保证「问题句 + 定义句」同块。
    split_child_target_chars: int = 150     # 段落装箱目标长度
    split_child_max_chars: int = 200        # 段落超过此值才语义细切
    split_child_overlap_chars: int = 0      # 子块重叠字符数（默认 0，避免二次稀释）
    split_min_child_chars: int = 100        # 小于此值的相邻段落可合并（表格/列表/代码不参与）
    split_table_as_text: bool = True        # 表格转结构化文本；False 保留 Markdown 表
    parent_expansion_enabled: bool = True   # 生成时用父块正文替换子块正文

    # --- 入库增强（v1.11.0，对齐 WeKnora chunker/preview + generate_questions）---
    chunk_questions: bool = True      # 入库时为切片生成「可能的问题」并参与向量化（仅在线；离线自动跳过）
    chunk_question_count: int = 3     # 每切片生成问题数（1–5）
    doc_meta_enrich: bool = True      # 入库成功后后台生成文档摘要与标签（仅在线）

    # --- FAQ 优先（v1.18.0，对齐 WeKnora faq_priority）---
    faq_priority_enabled: bool = True     # FAQ 库块分数加权 + 直答总开关
    faq_direct_answer_threshold: float = 0.9  # FAQ 直答阈值（加权分 ≥ 此值直接 kb）
    faq_score_boost: float = 1.2          # FAQ 块 cosine 分加权（封顶 1.0）

    # --- 自动化任务（v1.12.0，对齐 WeKnora automations）---
    automations_enabled: bool = True  # 调度器总开关（离线模式自动不启动）
    automation_check_seconds: int = 60  # 调度器检查间隔（秒）

    # --- 检索与拒答（FR-009 / FR-018） ---
    top_k: int = 4                    # 检索返回片段数
    refuse_threshold: float = 0.39    # 余弦相似度拒答阈值（bge-m3 评测分隔带中点，LLD §4 范围内），低于则拒答
    # 离线自检（FR-038）专用阈值：哈希向量器的分数分布与真模型不同
    # （词频重叠的绝对值天然偏低），按正/负分隔带独立校准，保证
    # 离线链路验证时正向题能走到生成分支、无关题仍被拒答。
    offline_refuse_threshold: float = 0.10

    # --- 混合检索与重排（FR-016 / FR-017，v0.4.0，LLD §2.4/§2.5） ---
    retrieval_mode: str = "hybrid"     # hybrid = BM25+向量 RRF 融合 + 重排；vector = 纯向量对照链路
    hybrid_candidate_k: int = 16      # 混合检索单通道召回数（RRF 融合后取前 2 倍进重排，v1.9.6 由 8 上调）
    rrf_k: int = 60                   # RRF 融合常数（业界标准值）
    rerank_model: str = "BAAI/bge-reranker-v2-m3"  # Cross-Encoder 重排模型（硅基流动 /v1/rerank）
    # v1.24.0：表格块重排输入拼接 section_path（如「简历写作规范 > 格式规范」）。
    # 依据：表格转结构化文本后缺少上下文词，47 号 0.2764→0.8362、
    # 62 号 0.4356→0.9061；仅作用于 block_type=table，段落/列表块不动，
    # 避免 77 号负样本被抬过阈值。关闭即回退旧行为（回滚用）。
    rerank_section_prefix_enabled: bool = True
    # v1.24.0 多信号拒答：基础阈值只处理远域负例；近域「能力维度未收录」
    # （如 81 号「知识库支持哪些语言的文档」）用规则合议拒答。
    # 合议条件：阈值 ≤ Top1 < refuse_scope_max_score，且命中能力维度问法，
    # 且该维度词不在检索证据中，且其余问题词在证据中的覆盖 ≥ 下限。
    refuse_multi_signal_enabled: bool = True
    refuse_scope_max_score: float = 0.95       # 高置信带不做规则拒答
    refuse_scope_grounding_min: float = 0.5    # 非维度词的证据覆盖下限
    # 能力维度词表（从 22 道负向题的能力维度取证；逗号分隔，可配置）
    refuse_scope_attributes: str = (
        "语言,语种,租户,多租户,安全认证,认证,移动端,app,qps,并发,"
        "私有化,国产化,插件,sdk,价格,费用,计费"
    )
    # v1.23.0 重新标定：结构化切分后按 89 题实测分布取值。
    # 负样本主体上界 0.3335（77 号 QPS 上限），正样本低尾 0.4356（62 号），
    # 取两者中点 ≈0.385 → 0.39；区间 (0.3335, 0.4356) 内结果等价，
    # 0.50 与 0.39 的拒答正确率相同（均为 21/22，仅 81 号 0.7924 无法靠
    # 阈值拒掉），但 0.50 多误伤 28/62 两道正向题，故下调。
    rerank_refuse_threshold: float = 0.39
    # v1.20.3（V-04）：引用过滤下限 = 当前口径拒答阈值 × 该比例；<=0 关闭过滤。
    # 默认 1.0 复用既有校准阈值，不引入新的魔法数字；过滤后至少保留最高分 1 条。
    citation_min_score_ratio: float = 1.0

    # --- 追问澄清（v1.21.0，FR-013 方案 B） ---
    # 条件触发为主：多值冲突 / 极窄缺参数白名单命中才反问；宁窄勿宽。
    clarify_enabled: bool = True
    clarify_mode: str = "blocking"          # blocking = 阻断当前轮只发反问；note = 正常作答 + 末尾附注
    clarify_min_score_ratio: float = 0.9    # 参与判定的片段下限 = 当前口径拒答阈值 × 该比例
    clarify_min_chunks: int = 2             # 多值冲突所需最少达标片段数
    clarify_tier_ratio: float = 0.9         # 同档判定：次高分 ≥ 最高分 × 该比例
    clarify_slot_whitelist: str = "标准,额度,上限,目标,比例,期限"  # 缺参数白名单（逗号分隔）
    clarify_llm_polish: bool = False        # 反问话术 LLM 润色（默认关：纯模板，零延迟零 token）

    # --- 知识库查询改写（v1.26.0，FR-048）---
    # 只作用于「即将拒答的兜底带」：基础检索最高分 < 阈值、且已通过 V-01
    # 内部问题 / 严格库 / mixed 转 web / 检索恒空 / clarify 判定之后。
    # @ 限定与附件在场显式豁免（用户已指定范围，不扩写）。关闭即完全回退现状。
    query_expand_enabled: bool = True
    query_expand_timeout_s: float = 8.0   # 改写 LLM 超时（秒）：失败即降级原链路
    query_expand_max_chars: int = 120     # 改写结果长度上限（超长视为异常输出，弃用）
    # v1.28.0 延迟治理：改写只输出一行（≤120 字），限制输出 token 并复用
    # 模型实例（避免每次重建 httpx 客户端 / 重新 TLS 握手）。
    query_expand_max_tokens: int = 128   # 略高于 max_chars=120 字的安全余量，不会截断

    # --- 可答性判定（v1.27.0，FR-050）---
    # 只对「已有检索结果、准备作答」的 kb 请求执行，位置在 V-01 / clarify /
    # 拒答合议 / 查询改写之后；附件分支豁免（用户已指定答案来源），
    # @mention 不豁免（只限定范围，不保证范围内有答案）。
    # 判据：证据是否显式陈述问题所问的答案槽（不看词覆盖/分数）。
    # 失败（关闭/离线/超时/异常/解析失败）一律降级为「不拒」——回退既有行为，
    # 不能把一次模型抖动放大成全站拒答。关闭开关即完全回退 v1.26.0 现状。
    answerability_enabled: bool = True
    # 小模型 + 小输出：判定是二分类 + 缺失项抽取，不需要强推理。
    # 带 "/" 视为 SiliconFlow 模型 id（复用已有 embedding/rerank 凭据，
    # 不新增供应商）；不带 "/" 走 get_chat_model（deepseek-* 对照用）。
    answerability_model: str = "Qwen/Qwen2.5-14B-Instruct"
    answerability_timeout_s: float = 3.0   # 单次判定超时（秒），超时按「不拒」降级
    answerability_max_tokens: int = 48     # 只输出一行 JSON
    answerability_evidence_k: int = 3      # 判定最多看前 3 条片段（控制输入 token；实测 3 条已覆盖全部正向答案）
    answerability_evidence_chars: int = 650  # 单条片段截断（覆盖父块 600 字，避免截断答案）

    # 高置信 B 类跳过（v1.32.0，TTFT 优化 1）：只对「解释/归纳型 + 无具体事实槽 +
    # top1 ≥ 阈值 + 实体锚点出现在证据」的请求跳过判定调用，直接按可答继续生成。
    # 判据口径不变——只是「何时调用判定」变了；A/C 类事实题（多少/哪里/谁/哪些
    # 名单…）与所有负向题仍走原判定。误判风险与实测见 v1.32.0-ttft 报告。
    answerability_skip_high_confidence: bool = True
    answerability_skip_min_score: float = 0.80  # 跳过的 top1 分数下限
    answerability_skip_max_chars: int = 40      # 超过此长度的复合问题不跳过（保守）

    # v1.34.1（判据窄规则，默认开启）：只在判定提示词里追加三条窄规则——
    # ① 文档字数「总量」题必须有明确总量陈述，文件大小/分块数/条目数不算；
    # ② 「依据的指标」题必须显式写出具体指标名称，过程描述/机制解释不算；
    # ③ 问某指标/数量的具体取值必须给出明确数值，只出现名称不算。
    # 关闭方式：环境变量 ANSWERABILITY_NARROW_RULES=0（关闭时提示词与 v1.33.2
    # 逐字节等价）。实验与默认开启的证据见
    # docs/审查-review/v1.34.0-answerability-narrow/report.md 与
    # docs/审查-review/v1.34.1-default-on/report.md。
    answerability_narrow_rules: bool = True

    # --- 全链路分段计时（v1.28.0，观测） ---
    timing_enabled: bool = True             # 关闭后埋点全为空操作，行为完全一致
    timing_log_path: str = "logs/timing.jsonl"  # 结构化落盘（一行一请求）

    # --- 评测异步任务（v1.28.0） ---
    eval_task_max_workers: int = 2          # 同时运行的异步评测任务上限
    eval_task_ttl_hours: int = 24           # 任务记录保留时长（内存态）

    # --- 评测集管理（v1.22.0，FR-039） ---
    eval_set_max_items: int = 200           # 单个评测集条目上限
    eval_set_name_max_len: int = 64         # 评测集名称长度上限（1–64）
    eval_question_max_len: int = 500        # 单题问题长度上限
    eval_import_max_bytes: int = 1048576    # 导入评测集文件大小上限（1 MiB）

    # --- 联网来源洁净（v1.20.4，D3 错误页取证） ---
    # 默认开启静态过滤（错误页标题/正文特征 + 域名黑名单），在提示词组装前
    # 剔除不可用来源，保证正文 [n]、web_sources 与引用卡编号连续一致。
    web_source_filter_enabled: bool = True
    web_source_blocked_domains: str = ""   # 逗号分隔；example.com 同时匹配其子域
    # 在线状态校验默认关闭：Tavily 不返回 HTTP 状态码；实测对有效来源做 HEAD
    # 会出现 403（Yahoo 反爬）与超时（维基），而本轮的 fao.org 错误页本身是
    # HTTP 200 软 404——开了既救不了它又可能误杀。需要时显式开启，异常一律放行。
    web_url_check_enabled: bool = False
    web_url_check_timeout: float = 2.0
    web_url_check_workers: int = 6
    # 判定为死链的状态码（仅在线校验开启时生效；可配置，不写死）
    web_dead_status_codes: str = "404,410,500,502,503,504"

    # --- 联网兜底总开关（v1.37.0） ---
    # True（默认）：保持 v1.36.0 行为——混合智能体且知识库最高分低于拒答
    # 阈值时自动转全网搜索（route=web）。False：该分支直接跳过，继续按
    # 既定优先级往下走（检索恒空拒答 / clarify / 查询改写 / fallback），
    # 不调用 web_search。注意：显式选择「联网」智能体（agent_type=web）
    # 不受此开关影响；V-01 内部组织问题拒答在该分支之前，两态均优先。
    web_fallback_enabled: bool = True

    # --- 工具调用与 MCP（FR-024 / FR-025，v0.4.5，LLD §2.8） ---
    tools_enabled: bool = True        # 工具调用总开关：false 时不进工具分支，问题走闲聊/知识库/拒答链路
    mcp_command: str = ""             # MCP Server stdio 启动命令（shlex 切分，如 "python mcp_demo_server.py"）；空 = 仅本地演示工具

    # --- 模型（FR-004 / FR-010） ---
    chat_model: str = "deepseek-chat"
    chat_temperature: float = 0.1     # 低温度保答案忠实检索内容
    embed_model: str = "BAAI/bge-m3"  # 硅基流动端点，1024 维
    # 连接测试 token 预算（v1.19.5）：推理型模型会先耗 reasoning token，
    # 旧值 32 会让正文为空；下限 512，可用 MODEL_TEST_MAX_TOKENS 覆盖
    model_test_max_tokens: int = 512

    # --- 向量库（FR-005） ---
    collection_name: str = "kb_collection"
    persist_dir: str = "chroma_db"

    # --- 路径 ---
    data_dir: str = "data"            # 原始文档目录（FR-001）
    log_file: str = "logs/run.log"    # 运行日志（FR-037）
    db_path: str = "app.db"           # SQLite（会话/审计/检查点，FR-023）
    wiki_legacy_windows_data_dir: str = ""  # 部署迁移前的可信 Wiki 数据根

    # --- app.db 增长治理（v1.40.0，F-05；冻结期例外，用户授权） ---
    # 默认只裁「图执行态」旧检查点（用户不可见）；业务历史保留策略默认关闭。
    db_checkpoint_keep: int = 2       # 每 thread 保留的 LangGraph 检查点数（0=关闭裁剪）
    db_retention_days: int = 0        # 问答审计/用量/未确认记忆保留天数（0=不清理）
    db_retention_max_rows: int = 0    # qa_record/message_usage 最多保留行数（0=不限）
    db_retention_batch: int = 500     # 清理单事务行数（分批，避免长事务锁库）
    db_optimize_on_startup: bool = True   # 启动 PRAGMA optimize（毫秒级）
    db_vacuum_on_startup: bool = False    # 启动 VACUUM（锁库 + 约 1× 库大小临时空间）

    # --- 外部接口（接口设计说明书 §1） ---
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    chat_provider: str = "deepseek"  # 应用入口 load_config 默认选择免费服务

    # --- 密钥（FR-034：仅从环境变量取，默认空字符串占位） ---
    deepseek_api_key: str = ""
    siliconflow_api_key: str = ""
    openrouter_api_key: str = ""
    modelscope_api_key: str = ""

    # --- 运行模式（FR-038） ---
    offline: bool = False

    @property
    def free_chat(self) -> bool:
        return self.chat_provider in ("modelscope-free", "openrouter-free")

    @property
    def chat_endpoint(self) -> str:
        if self.chat_provider == "modelscope-free":
            return "https://api-inference.modelscope.cn/v1"
        if self.chat_provider == "openrouter-free":
            return "https://openrouter.ai/api/v1"
        return self.deepseek_base_url

    @property
    def chat_credential(self) -> str:
        if self.chat_provider == "modelscope-free":
            return self.modelscope_api_key
        if self.chat_provider == "openrouter-free":
            return self.openrouter_api_key
        return self.deepseek_api_key

    @property
    def chat_key_env(self) -> str:
        return {"modelscope-free": "MODELSCOPE_API_KEY", "openrouter-free": "OPENROUTER_API_KEY"}.get(
            self.chat_provider, "DEEPSEEK_API_KEY")

    # ---- 路径解析 -------------------------------------------------------
    def abs_path(self, relative: str) -> str:
        """相对项目根解析为绝对路径（已存在的绝对路径原样返回）。"""
        p = Path(relative)
        return str(p) if p.is_absolute() else str(PROJECT_ROOT / p)

    @property
    def persist_dir_abs(self) -> str:
        return self.abs_path(self.persist_dir)

    @property
    def data_dir_abs(self) -> str:
        return self.abs_path(self.data_dir)

    @property
    def log_file_abs(self) -> str:
        return self.abs_path(self.log_file)

    @property
    def db_path_abs(self) -> str:
        return self.abs_path(self.db_path)

    @property
    def effective_refuse_threshold(self) -> float:
        """拒答判定实际使用阈值：离线自检用哈希向量器校准值（FR-038）。"""
        return self.offline_refuse_threshold if self.offline else self.refuse_threshold


def load_config(path: str | None = None, offline: bool = False) -> Config:
    """加载配置（FR-035）。

    优先级：JSON 配置文件（可选） > 代码默认值；密钥仅从环境变量取。
    Args:
        path: 可选 JSON 配置文件路径，内容为参数名 → 值，覆盖默认值。
        offline: FR-038 离线自检模式开关。
    """
    # .env 存在则加载（python-dotenv 不覆盖已存在的环境变量）
    if _ENV_FILE.exists():
        try:
            from dotenv import load_dotenv
            load_dotenv(_ENV_FILE)
        except ImportError:
            pass  # 环境变量方案仍可用，仅失去 .env 文件支持

    overrides: dict = {}
    if path:
        # utf-8-sig：兼容带 BOM 的配置文件（Windows PowerShell 5.1 的
        # Set-Content -Encoding UTF8 一定写 BOM，纯 utf-8 读取会 JSONDecodeError）
        with open(path, "r", encoding="utf-8-sig") as f:
            overrides = json.load(f)

    cfg = Config(
        deepseek_api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
        siliconflow_api_key=os.environ.get("SILICONFLOW_API_KEY", ""),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        modelscope_api_key=os.environ.get("MODELSCOPE_API_KEY", "").strip(),
        offline=offline,
    )
    secret_fields = {"deepseek_api_key", "siliconflow_api_key", "openrouter_api_key", "modelscope_api_key"}
    for key, value in overrides.items():
        if key in Config.__dataclass_fields__ and key not in secret_fields | {"chat_provider"}:
            setattr(cfg, key, value)

    if not cfg.offline:
        provider = str(os.getenv("KB_CHAT_PROVIDER") or overrides.get("chat_provider") or "free").strip().lower()
        if provider not in ("free", "deepseek"):
            raise ConfigError("KB_CHAT_PROVIDER 仅支持 free 或 deepseek")
        cfg.chat_provider = provider
        if provider == "free":
            use_openrouter = not cfg.modelscope_api_key and bool(cfg.openrouter_api_key)
            cfg.chat_provider = "openrouter-free" if use_openrouter else "modelscope-free"
            cfg.chat_model = "openrouter/free" if use_openrouter else "deepseek-ai/DeepSeek-V4.1-Flash-1017"
            cfg.embed_model = "BAAI/bge-m3"
            cfg.rerank_model = "BAAI/bge-reranker-v2-m3"
            cfg.siliconflow_base_url = "https://api.siliconflow.cn/v1"
        elif provider == "deepseek" and "chat_model" not in overrides:
            cfg.chat_model = "deepseek-flash"

    # 连接测试 token 预算（v1.19.5）：环境变量 / 配置文件均可覆盖，
    # 但统一夹紧到 ≥512，避免再次出现「推理模型预算耗尽 → 空正文」
    raw_test_tokens = os.environ.get("MODEL_TEST_MAX_TOKENS", "").strip()
    if raw_test_tokens:
        try:
            cfg.model_test_max_tokens = int(raw_test_tokens)
        except ValueError:
            pass  # 非法值回落配置文件/默认 512
    try:
        cfg.model_test_max_tokens = max(512, int(cfg.model_test_max_tokens))
    except (TypeError, ValueError):
        cfg.model_test_max_tokens = 512

    # 联网来源洁净（v1.20.4）：域名黑名单与在线状态校验支持环境变量覆盖
    raw_blocked = os.environ.get("WEB_SOURCE_BLOCKED_DOMAINS", "").strip()
    if raw_blocked:
        cfg.web_source_blocked_domains = raw_blocked
    raw_check = os.environ.get("WEB_URL_CHECK_ENABLED", "").strip().lower()
    if raw_check in ("1", "true", "yes", "on"):
        cfg.web_url_check_enabled = True
    elif raw_check in ("0", "false", "no", "off"):
        cfg.web_url_check_enabled = False

    # 联网兜底总开关（v1.37.0）：环境变量 WEB_FALLBACK_ENABLED 覆盖默认值；
    # 设 0/false/no/off 关闭「知识库未命中 → 转全网搜索」的兜底分支。
    raw_fallback = os.environ.get("WEB_FALLBACK_ENABLED", "").strip().lower()
    if raw_fallback in ("1", "true", "yes", "on"):
        cfg.web_fallback_enabled = True
    elif raw_fallback in ("0", "false", "no", "off"):
        cfg.web_fallback_enabled = False

    # 判据窄规则开关（v1.34.1 起默认开启）：环境变量 ANSWERABILITY_NARROW_RULES
    # 覆盖默认值；设 0/false/no/off 可完全回退到 v1.33.2 的判定提示词。
    raw_narrow = os.environ.get("ANSWERABILITY_NARROW_RULES", "").strip().lower()
    if raw_narrow in ("1", "true", "yes", "on"):
        cfg.answerability_narrow_rules = True
    elif raw_narrow in ("0", "false", "no", "off"):
        cfg.answerability_narrow_rules = False

    # v1.40.0：业务库路径可显式覆盖（压测/诊断/多实例部署用）。
    # 默认仍为 app.db；相对路径按项目根解析（同 abs_path 口径）。
    raw_db = os.environ.get("KB_DB_PATH", "").strip()
    if raw_db:
        cfg.db_path = raw_db
    cfg.wiki_legacy_windows_data_dir = os.environ.get(
        "KB_WIKI_LEGACY_WINDOWS_DATA_DIR", cfg.wiki_legacy_windows_data_dir
    ).strip()

    # v1.40.0 app.db 增长治理（F-05）：全部有默认值，环境变量仅在显式设置时覆盖。
    # 业务历史保留默认 0=关闭——上线不会自动删任何用户数据。
    for env_name, attr, minimum in (
        ("DB_CHECKPOINT_KEEP", "db_checkpoint_keep", 0),
        ("DB_RETENTION_DAYS", "db_retention_days", 0),
        ("DB_RETENTION_MAX_ROWS", "db_retention_max_rows", 0),
        ("DB_RETENTION_BATCH", "db_retention_batch", 1),
    ):
        raw_num = os.environ.get(env_name, "").strip()
        if raw_num:
            try:
                setattr(cfg, attr, max(minimum, int(raw_num)))
            except ValueError:
                pass
    for env_name, attr in (("DB_OPTIMIZE_ON_STARTUP", "db_optimize_on_startup"),
                           ("DB_VACUUM_ON_STARTUP", "db_vacuum_on_startup")):
        raw_flag = os.environ.get(env_name, "").strip().lower()
        if raw_flag in ("1", "true", "yes", "on"):
            setattr(cfg, attr, True)
        elif raw_flag in ("0", "false", "no", "off"):
            setattr(cfg, attr, False)

    # 离线自检（FR-038）空间隔离：假 embedding 的向量空间与真 bge-m3
    # 不兼容，混用同一库会导致检索分数失真。离线模式自动切换到独立的
    # 向量库目录与会话检查点库，与真实库互不污染；显式指定的路径不覆盖。
    if cfg.offline:
        if cfg.persist_dir == "chroma_db":
            cfg.persist_dir = "chroma_db_offline"
        if cfg.db_path == "app.db":
            cfg.db_path = "app_offline.db"
        # 混合检索依赖 rerank 真实 API，离线自检强制纯向量对照链路
        # （LLD §4：retrieval_mode 离线强制 vector）
        cfg.retrieval_mode = "vector"
    return cfg


class ConfigError(RuntimeError):
    """启动期配置校验失败（v1.28.0）：缺失/非法配置在启动即暴露。"""


def validate_config(cfg: Config, require_keys: bool = True) -> None:
    """启动期配置校验（v1.28.0，工程完备性）。

    原则：只校验「配置本身是否可用」，不触碰任何检索/判定参数与判据。
    - 在线模式（require_keys=True 且非 offline）必须有模型密钥；
    - 数值参数必须在合法区间，避免运行到一半才炸。

    校验失败抛 ConfigError，由调用方决定退出码（API 进程 / CLI）。
    """
    errors: list[str] = []

    if not cfg.offline and cfg.chat_provider != "deepseek" and not cfg.free_chat:
        errors.append("KB_CHAT_PROVIDER 仅支持 free 或 deepseek")
    if require_keys and not cfg.offline:
        if not (cfg.chat_credential or "").strip():
            errors.append(f"{cfg.chat_key_env} 未配置（默认对话模型需要服务商密钥）")
        if not (cfg.siliconflow_api_key or "").strip():
            errors.append("SILICONFLOW_API_KEY 未配置（在线模式向量化/重排必需）")
        # v1.50.1（上线前安全专项，高危）：在线模式强制独立 JWT_SECRET——
        # 缺省回退到源码内开发默认值时，任何拿到源码者可伪造 admin JWT，
        # 属接管级风险；离线自检（offline=True）不受影响。
        if not (os.getenv("JWT_SECRET") or "").strip():
            errors.append("JWT_SECRET 未配置（在线模式登录令牌签名必需，禁止使用默认密钥）")

    if cfg.retrieval_mode not in ("hybrid", "vector"):
        errors.append(
            f"retrieval_mode 非法：{cfg.retrieval_mode!r}（仅支持 hybrid / vector）")
    if not isinstance(cfg.top_k, int) or cfg.top_k < 1:
        errors.append(f"top_k 必须为 ≥1 的整数（当前 {cfg.top_k!r}）")
    if not isinstance(cfg.chunk_size, int) or cfg.chunk_size < 1:
        errors.append(f"chunk_size 必须为 ≥1 的整数（当前 {cfg.chunk_size!r}）")
    if not isinstance(cfg.chunk_overlap, int) or not (0 <= cfg.chunk_overlap < cfg.chunk_size):
        errors.append(
            f"chunk_overlap 必须在 [0, chunk_size) 内（当前 {cfg.chunk_overlap!r}）")
    if not (0.0 <= float(cfg.refuse_threshold) <= 1.0):
        errors.append(f"refuse_threshold 必须在 [0,1] 内（当前 {cfg.refuse_threshold!r}）")
    if not (0.0 <= float(cfg.rerank_refuse_threshold) <= 1.0):
        errors.append(
            f"rerank_refuse_threshold 必须在 [0,1] 内（当前 {cfg.rerank_refuse_threshold!r}）")
    if not isinstance(cfg.hybrid_candidate_k, int) or cfg.hybrid_candidate_k < 1:
        errors.append(
            f"hybrid_candidate_k 必须为 ≥1 的整数（当前 {cfg.hybrid_candidate_k!r}）")
    if not isinstance(cfg.rrf_k, int) or cfg.rrf_k < 1:
        errors.append(f"rrf_k 必须为 ≥1 的整数（当前 {cfg.rrf_k!r}）")
    if not (float(cfg.query_expand_timeout_s) > 0):
        errors.append(
            f"query_expand_timeout_s 必须 >0（当前 {cfg.query_expand_timeout_s!r}）")
    if not isinstance(cfg.query_expand_max_tokens, int) or cfg.query_expand_max_tokens < 16:
        errors.append(
            f"query_expand_max_tokens 必须为 ≥16 的整数（当前 {cfg.query_expand_max_tokens!r}）")
    if not isinstance(cfg.eval_task_max_workers, int) or cfg.eval_task_max_workers < 1:
        errors.append(
            f"eval_task_max_workers 必须为 ≥1 的整数（当前 {cfg.eval_task_max_workers!r}）")
    if not isinstance(cfg.eval_task_ttl_hours, int) or cfg.eval_task_ttl_hours < 1:
        errors.append(
            f"eval_task_ttl_hours 必须为 ≥1 的整数（当前 {cfg.eval_task_ttl_hours!r}）")
    for name in ("persist_dir", "db_path", "timing_log_path", "collection_name"):
        if not str(getattr(cfg, name) or "").strip():
            errors.append(f"{name} 不能为空")

    if errors:
        raise ConfigError("配置校验失败：\n- " + "\n- ".join(errors))


def get_embedder(cfg: Config):
    """向量化器工厂（FR-004 / FR-038）。

    离线模式返回内置哈希向量器（1024 维，与 bge-m3 同维度，
    保证评测口径一致——详细设计说明书 §4）。
    """
    if cfg.offline:
        from utils.offline import HashEmbeddings
        return HashEmbeddings(dim=1024)
    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(
        model=cfg.embed_model,
        api_key=cfg.siliconflow_api_key,
        base_url=cfg.siliconflow_base_url,
    )


def _sampling_kwargs(temperature=None, top_p=None, max_tokens=None) -> dict:
    """采样参数规整（v1.8.2）：None 不传，交给供应商默认，避免空值报错。"""
    kw: dict = {}
    if temperature is not None:
        kw["temperature"] = float(temperature)
    if top_p is not None:
        kw["top_p"] = float(top_p)
    if max_tokens is not None:
        kw["max_tokens"] = int(max_tokens)
    return kw


def get_chat_model(cfg: Config, overrides: dict | None = None):
    """对话模型工厂（FR-010 / FR-038）。

    离线模式返回模板式假模型，支持 stream 流式接口，全链路无 API。
    overrides（v1.8.2）：智能体级采样参数（temperature / top_p /
    max_tokens），覆盖 .env 全局值；None 键保持全局默认。
    v1.26.0：overrides 支持 timeout（秒）——查询改写属兜底增强路径，
    必须有短超时，避免慢接口把知识库检索拖成分钟级。
    """
    if cfg.offline:
        from utils.offline import OfflineChatModel
        return OfflineChatModel()
    from langchain_openai import ChatOpenAI
    ov = overrides or {}
    extra = {}
    if ov.get("timeout"):
        extra["timeout"] = float(ov["timeout"])
    if cfg.chat_provider == "openrouter-free":
        extra.update(max_retries=0, stream_usage=True, extra_body={
            "provider": {"max_price": {"prompt": 0, "completion": 0, "request": 0}},
        })
    elif cfg.chat_provider == "modelscope-free":
        extra.update(max_retries=0, stream_usage=True)
    return ChatOpenAI(
        model=cfg.chat_model,
        api_key=cfg.chat_credential,
        base_url=cfg.chat_endpoint,
        streaming=True,
        **_sampling_kwargs(
            ov.get("temperature", cfg.chat_temperature),
            ov.get("top_p"), ov.get("max_tokens"),
        ),
        **extra,
    )


def build_chat_model_from_config(cfg: Config, row: dict,
                                 overrides: dict | None = None):
    """按 model_config 行构建对话模型（v1.8 StageA）。

    row：db.get_model_config 返回的完整行（含 api_key，服务端内部使用）。
    离线模式下忽略行配置返回离线假模型（自检链路不受第三方配置影响）。
    overrides（v1.8.2）：智能体级采样参数优先于行内 temperature。

    v1.47.0 协议分发（与 /model-configs/test 同口径）：
    - openai-chat（默认）：OpenAI Chat Completions —— ChatOpenAI；
    - openai-responses：OpenAI Responses API —— ChatOpenAI + use_responses_api；
    - anthropic：Anthropic Messages —— ChatAnthropic（base_url 归一去 /v1）。
    未知 / 缺失 api_format 回落 openai-chat（老数据兼容）。
    """
    if cfg.offline:
        from utils.offline import OfflineChatModel
        return OfflineChatModel()
    ov = overrides or {}
    row_temp = row["temperature"] if row.get("temperature") is not None \
        else cfg.chat_temperature
    sampling = _sampling_kwargs(
        ov.get("temperature", row_temp),
        ov.get("top_p"), ov.get("max_tokens"),
    )
    api_format = (row.get("api_format") or "openai-chat").strip()
    if api_format == "openai-responses":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=row["model_name"],
            api_key=row.get("api_key") or "EMPTY",
            base_url=row["base_url"],
            streaming=True,
            use_responses_api=True,
            **sampling,
        )
    if api_format == "anthropic":
        from langchain_anthropic import ChatAnthropic
        base = (row["base_url"] or "").rstrip("/")
        # SDK 自动拼 /v1/messages，用户填到 /v1 时去掉
        base = base.removesuffix("/v1")
        return ChatAnthropic(
            model=row["model_name"],
            api_key=row.get("api_key") or "EMPTY",
            base_url=base,
            streaming=True,
            max_tokens=sampling.pop("max_tokens", None) or 2048,
            **sampling,
        )
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=row["model_name"],
        api_key=row.get("api_key") or "EMPTY",
        base_url=row["base_url"],
        streaming=True,
        **sampling,
    )
