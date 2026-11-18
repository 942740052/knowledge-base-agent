"""入库增强（v1.11.0，对齐 WeKnora generate_questions / knowledge_profiles）。

职责：
- 切片问题生成：入库时为每个切片生成「用户会怎么问」的问题（WeKnora
  generate_questions.yaml 口径），与原文一起向量化——向量空间对齐用户的
  问法，措辞差异大的问题也能召回正确切片；
- 文档摘要与标签：入库成功后生成 ≤120 字摘要 + 3–5 个标签，落 doc_meta
  （文档列表/详情/知识库空间展示，对齐 WeKnora auto_tag）。

设计红线：
- **检索内核零改动**：只改「入库时嵌入的文本」，存储 page_content 保持
  原文干净（引用 / 切片抽屉 / BM25 语料不受污染）；
- **降级不阻塞**：模型缺失 / 调用失败 / 解析失败一律返回 None，入库
  回落普通嵌入（FR-026 精神：增强是增益不是依赖）；
- 离线模式（FR-038）跳过一切 LLM 增强，行为与 v1.10 完全一致。
"""

import json
import re

from langchain_core.documents import Document

from utils.logger import get_logger

logger = get_logger("document.enrich")

# 嵌入增强文本的衔接语（与原文一并向量化；不进存储与展示）
_QUESTION_HEADER = "\n\n该内容可以回答的问题：\n"

# 切片问题生成提示词（移植 WeKnora prompt_templates/generate_questions.yaml）
_QUESTIONS_SYSTEM = """你是检索优化助手，目标是为知识库切片生成「用户真正会搜索的问题」。

规则：
- 只生成该内容能【完整或实质性回答】的问题，不生成顺带提及的细节
- 问题必须自包含：不用「它 / 这个 / 该文档」等指代，使用具体名称
- 模拟真实搜索意图：「如何…」「什么是…」「为什么…」「…的标准是什么」
- 每个问题 ≤30 字，一行一个，不带编号或任何前缀
- 只输出问题本身，不要解释"""

# 摘要与标签提示词（WeKnora auto_tag / summary 口径）
_ENRICH_SYSTEM = """你是企业知识库文档编目助手。根据文档内容输出 JSON：
{"summary": "一句话摘要，不超过120字，说清文档主题与用途", "tags": ["标签1", "标签2", "标签3"]}
要求：
- tags 为 3-5 个短标签（2-6 字），覆盖文档主题 / 部门 / 类型维度
- 只输出 JSON，不要 Markdown 代码围栏，不要解释"""


def resolve_ingest_model(cfg):
    """入库侧对话模型解析：DB 默认行 → env 全局；离线返回 None。

    与对话链路四级优先级的简化版（入库无请求级 / 智能体上下文）：
    显式 model_id 无来源，取 DB 默认行（is_default=1）优先。
    """
    if cfg.offline:
        return None
    try:
        from db import get_default_model_config
        row = get_default_model_config(cfg.db_path_abs)
        if row:
            from config import build_chat_model_from_config
            return build_chat_model_from_config(cfg, row, {})
    except Exception as e:  # noqa: BLE001 —— DB 读取失败回落 env 模型
        logger.warning("读取默认模型配置失败，回落 env 模型：%s", e)
    from config import get_chat_model
    return get_chat_model(cfg, {})


def generate_chunk_questions(
    chunks: list[Document], model, count: int = 3,
) -> list[list[str]] | None:
    """逐切片生成「可能的问题」（WeKnora generate_questions 口径）。

    Args:
        chunks: 切片 Document 列表（page_content 为切片原文）。
        model: 对话模型（调用方经 resolve_ingest_model 解析，离线不调用）。
        count: 每切片问题数（调用方钳制 1–5）。

    Returns:
        与 chunks 等长的 list[list[str]]；**任一切片失败返回 None**
        （调用方整批降级为普通嵌入——半增强的向量空间不一致，比不增强
        更不可控）。
    """
    if model is None or not chunks:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    out: list[list[str]] = []
    try:
        for doc in chunks:
            resp = model.invoke([
                SystemMessage(content=_QUESTIONS_SYSTEM),
                HumanMessage(content=(
                    f"为以下内容生成 {count} 个问题：\n\n{doc.page_content[:2000]}"
                )),
            ])
            content = resp.content
            if isinstance(content, list):
                content = "".join(
                    c.get("text", "") for c in content if isinstance(c, dict)
                )
            lines = [
                ln.strip().lstrip("0123456789.、） )-–—")
                for ln in (content or "").strip().splitlines()
            ]
            qs = [ln for ln in lines if ln][:max(1, min(count, 5))]
            if not qs:
                raise ValueError(f"切片未产出问题：{doc.page_content[:50]}…")
            out.append(qs)
    except Exception as e:  # noqa: BLE001 —— 整批降级（半增强不可控）
        logger.warning("切片问题生成失败，本批降级普通嵌入（FR-026）：%s", e)
        return None
    return out


def augmented_vectors(
    chunks: list[Document], questions: list[list[str]], embedder,
) -> list[list[float]] | None:
    """「原文 + 问题」联合向量化：向量空间对齐用户问法。

    仅生成嵌入向量（调用方经 add_documents(embeddings=…) 显式传入），
    存储的 page_content 不变——引用 / 切片抽屉 / BM25 语料保持原文。
    失败返回 None（调用方降级普通嵌入）。
    """
    if embedder is None or not chunks or len(chunks) != len(questions):
        return None
    try:
        texts = [
            doc.page_content + _QUESTION_HEADER + "\n".join(qs)
            for doc, qs in zip(chunks, questions)
        ]
        return embedder.embed_documents(texts)
    except Exception as e:  # noqa: BLE001
        logger.warning("增强向量化失败，本批降级普通嵌入（FR-026）：%s", e)
        return None


def generate_doc_enrichment(text: str, model) -> dict | None:
    """文档摘要与标签生成（WeKnora auto_tag / knowledge_profiles 口径）。

    Returns:
        {"summary": str, "tags": [str]}；模型缺失 / 输出非法 / 解析失败
        返回 None（调用方保留 NULL，重索引或 refresh-meta 可再生）。
    """
    if model is None or not (text or "").strip():
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    try:
        resp = model.invoke([
            SystemMessage(content=_ENRICH_SYSTEM),
            HumanMessage(content=text[:4000]),
        ])
        content = resp.content
        if isinstance(content, list):
            content = "".join(
                c.get("text", "") for c in content if isinstance(c, dict)
            )
        # 剥代码围栏与前后杂文，取首个 {...} JSON 块
        m = re.search(r"\{.*\}", (content or "").replace("```", ""), re.DOTALL)
        if not m:
            raise ValueError(f"无 JSON 输出：{(content or '')[:80]}")
        data = json.loads(m.group(0))
        summary = str(data.get("summary") or "").strip()[:200]
        tags = [str(t).strip() for t in (data.get("tags") or []) if str(t).strip()][:5]
        if not summary or not tags:
            raise ValueError("摘要或标签为空")
        return {"summary": summary, "tags": tags}
    except Exception as e:  # noqa: BLE001
        logger.warning("文档摘要标签生成失败（FR-026 降级）：%s", e)
        return None
