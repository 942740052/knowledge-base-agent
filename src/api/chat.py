"""SSE 流式问答路由（v1.1 演进，LLD §1.10.4）。

复用业务内核 `agent.graph.build_graph`，流式辅助 `stream_answer` 自 v1.2 起
内聚于本模块（原 web.bootstrap 实现，纯 LangGraph 双通道、零框架依赖）：
messages 取流式增量、values 取终态，逐块推送：
  - `event: token`（data: {delta}）——流式文本增量
  - `event: stage`（data: {stage, status}）——RAG 管线阶段进度（v1.7）
  - `event: final`（data: {route, answer, score, citations}）——终态
拒答分支不调模型、无 token 事件仅发 final；kb / 闲聊 / 兜底闲聊（v1.4）/ 工具
分支由模型流式产出 token。SSE 协议见接口设计说明书 §8.2。

阶段进度（v1.7，对齐 WeKnora RAG pipeline progress）：updates 通道在节点
完成后产出事件，映射为前端步骤条——rewrite（理解问题）→ retrieve（检索
知识库）→ generate（生成回答），粒度=图节点粒度（不为召回/重排单独插桩）。
"""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from agent.graph import build_graph, cite_sources

router = APIRouter()

# 节点完成 → 阶段进度映射（v1.7）：updates 通道在节点完成后触发，
# (完成阶段, 开启阶段) 二元组；None 表示无后续阶段。
# 最终回答节点（kb/casual/fallback/tools/refuse）完成即 generate done。
_NODE_STAGES = {
    "rewrite_node": ("rewrite", "retrieve"),
    "classify_node": ("retrieve", "generate"),
    "kb_node": ("generate", None),
    "casual_node": ("generate", None),
    "fallback_node": ("generate", None),
    "tools_node": ("generate", None),
    "refuse_node": ("generate", None),
}


def stream_answer(graph, question, thread_id):
    """三通道流式（v1.7 扩展）：messages 取流式增量、updates 取阶段进度、
    values 取终态。

    Returns:
        (gen, final)：gen 为事件生成器，产出 ("token", 文本) /
        ("stage", 阶段, 状态) 元组（供手动消费），final 为 dict
        （消费完 gen 后写入终态：route / answer / context 等）。
    """
    final: dict = {}
    invoke_cfg = {"configurable": {"thread_id": thread_id}}

    def gen():
        from langchain_core.messages import AIMessageChunk
        yield ("stage", "rewrite", "running")
        for mode_key, payload in graph.stream(
            {"question": question}, invoke_cfg,
            stream_mode=["messages", "values", "updates"],
        ):
            if mode_key == "messages":
                chunk, _ = payload
                if isinstance(chunk, AIMessageChunk) and chunk.content:
                    yield ("token", chunk.content)
            elif mode_key == "updates":
                for node in payload:
                    step = _NODE_STAGES.get(node)
                    if not step:
                        continue
                    done_stage, next_stage = step
                    yield ("stage", done_stage, "done")
                    if next_stage:
                        yield ("stage", next_stage, "running")
            else:
                final.clear()
                final.update(payload)

    return gen(), final


class ChatBody(BaseModel):
    question: str
    thread_id: str | None = None
    model_id: int | None = None          # v1.8 StageA：指定对话模型配置（None=默认行或 .env）
    agent_id: int | None = None          # v1.8 StageB：指定智能体
    mention_sources: list[str] | None = None   # v1.8 StageC：@ 文档限定检索
    attachments: list[dict] | None = None      # v1.8 StageD：附件（{id, name}）


def _resolve_agent(cfg, agent_id: int | None) -> dict | None:
    """agent_id → 智能体行（v1.8 StageB）；非法 id 400，None = 不用智能体。"""
    if agent_id is None:
        return None
    from db import get_agent
    agent = get_agent(cfg.db_path_abs, agent_id)
    if agent is None:
        raise HTTPException(400, "智能体不存在")
    return agent


@router.post("/chat")
def chat(body: ChatBody, user: dict = Depends(get_current_user)):
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "问题不能为空")
    cfg = get_cfg()
    # v1.8 StageA 模型选择：显式 model_id 优先（非法 400），其次默认行，
    # 都没有则回落 .env 全局配置（build_graph 内部构建）
    chat_model = None
    if body.model_id is not None:
        from db import get_model_config
        row = get_model_config(cfg.db_path_abs, body.model_id)
        if row is None:
            raise HTTPException(400, "模型配置不存在")
        from config import build_chat_model_from_config
        chat_model = build_chat_model_from_config(cfg, row)
    elif not cfg.offline:
        from db import get_default_model_config
        default_row = get_default_model_config(cfg.db_path_abs)
        if default_row:
            from config import build_chat_model_from_config
            chat_model = build_chat_model_from_config(cfg, default_row)
    graph = build_graph(cfg, user, chat_model=chat_model,
                        agent=_resolve_agent(cfg, body.agent_id),
                        mentions=body.mention_sources or None)
    tid = body.thread_id or str(uuid.uuid4())
    gen, final = stream_answer(graph, question, tid)

    def event_stream():
        # 阶段进度 + 流式增量
        for item in gen:
            if item[0] == "stage":
                yield (f"event: stage\ndata: "
                       f"{json.dumps({'stage': item[1], 'status': item[2]}, ensure_ascii=False)}\n\n")
            else:
                yield f"event: token\ndata: {json.dumps({'delta': item[1]}, ensure_ascii=False)}\n\n"
        # 终态（route / answer / score / citations）
        context = final.get("context") or []
        score = max((s for _, s in context), default=None) if context else None
        citations = cite_sources(final) if final.get("route") == "kb" else []
        final_event = {
            "route": final.get("route", ""),
            "answer": final.get("answer", ""),
            "score": score,
            "citations": citations,
        }
        yield f"event: final\ndata: {json.dumps(final_event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
