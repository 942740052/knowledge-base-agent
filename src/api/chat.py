"""SSE 流式问答路由（v1.1 演进，LLD §1.10.4）。

复用业务内核 `agent.graph.build_graph` + `web.bootstrap.stream_answer`
（双通道：messages 取流式增量、values 取终态），逐块推送：
  - `event: token`（data: {delta}）——流式文本增量
  - `event: final`（data: {route, answer, score, citations}）——终态
拒答 / 工具 / 闲聊分支无 token 事件，仅发 final。SSE 协议见接口设计说明书 §8.2。
"""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from agent.graph import build_graph, cite_sources
from web.bootstrap import stream_answer

router = APIRouter()


class ChatBody(BaseModel):
    question: str
    thread_id: str | None = None


@router.post("/chat")
def chat(body: ChatBody, user: dict = Depends(get_current_user)):
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "问题不能为空")
    cfg = get_cfg()
    graph = build_graph(cfg, user)
    tid = body.thread_id or str(uuid.uuid4())
    gen, final = stream_answer(graph, question, tid)

    def event_stream():
        # 逐块推送流式增量
        for chunk in gen:
            yield f"event: token\ndata: {json.dumps({'delta': chunk}, ensure_ascii=False)}\n\n"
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
