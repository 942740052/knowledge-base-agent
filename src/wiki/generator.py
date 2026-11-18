"""Wiki 页面生成器（v1.7 Stage4，对齐 WeKnora Wiki 自动生成）。

复用 qa.generator.generate_answer 非流式生成：选定文档的切片内容 →
LLM 输出 Markdown 百科页面，其中 [[页面标题]] 语法关联既有页面 →
解析建边（wiki_edge）。手动触发（admin 选文档），BackgroundTasks 执行，
单页失败落 failed 可重试——不引入后台 worker（简化决策见迭代计划 §七）。
"""

from qa.generator import generate_answer
from utils.logger import get_logger
from wiki.prompt import build_wiki_messages

logger = get_logger("wiki.generator")

# 单文档切片注入上限：每文档最多 4000 字、总量 8000 字（防 prompt 爆炸）
_PER_DOC_CHARS = 4000
_TOTAL_CHARS = 8000


def collect_docs_text(collection, sources: list[str]) -> str:
    """从向量库按 source 取切片原文并拼接（无嵌入调用，纯 get）。"""
    parts: list[str] = []
    total = 0
    for src in sources:
        got = collection.get(where={"source": src}, include=["documents"])
        docs = got.get("documents") or []
        text = "\n".join(docs)[:_PER_DOC_CHARS]
        if not text:
            continue
        parts.append(f"【文档：{src}】\n{text}")
        total += len(text)
        if total >= _TOTAL_CHARS:
            break
    return "\n\n".join(parts)[:_TOTAL_CHARS]


def parse_wiki_links(content_md: str) -> list[str]:
    """解析 [[页面标题]] 出链标题（去重保序）。"""
    titles: list[str] = []
    for token in content_md.split("[[")[1:]:
        head = token.split("]]")[0].strip()
        if head and head not in titles:
            titles.append(head)
    return titles


def generate_page_task(cfg, page_id: int, title: str, sources: list[str]) -> None:
    """单页生成（BackgroundTasks 线程池执行）：

    切片内容 → build_wiki_messages → 非流式生成 → [[链接]] 匹配既有页面
    建边 → ready / failed 收口。失败可重试（同任务函数复用）。
    """
    from db import list_wiki_pages, replace_wiki_edges, update_wiki_page

    try:
        from document.indexer import get_collection

        collection = get_collection(
            cfg.collection_name, cfg.persist_dir_abs, None  # get 不需要嵌入函数
        )
        corpus = collect_docs_text(collection, sources)
        if not corpus:
            raise ValueError("所选文档暂无可用切片内容，请先入库")
        # 既有页面标题提前注入 prompt（v1.7.1）：[[关联]] 只从真实标题中选择，
        # 否则模型瞎猜的标题在建边时匹配不上 → 图谱 0 边
        page_titles = {p["title"]: p["id"] for p in list_wiki_pages(cfg.db_path_abs)}
        existing_titles = [t for t in page_titles if t != title]
        messages = build_wiki_messages(title, corpus, existing_titles)
        from config import get_chat_model

        content_md = generate_answer(get_chat_model(cfg), messages)
        if not (content_md or "").strip():
            raise ValueError("模型未产出内容")
        # [[标题]] → 既有页面建边（排除自身与未匹配标题）
        edges = [
            (page_titles[t], None)
            for t in parse_wiki_links(content_md)
            if t != title and t in page_titles
        ]
        replace_wiki_edges(cfg.db_path_abs, page_id, edges)
        update_wiki_page(cfg.db_path_abs, page_id, "ready", content_md=content_md)
        logger.info("Wiki 页生成完成：%s（出链 %d 条）", title, len(edges))
    except Exception as e:  # noqa: BLE001 —— 后台任务失败落 failed，可重试
        logger.warning("Wiki 页生成失败：%s（%s）", title, e)
        update_wiki_page(cfg.db_path_abs, page_id, "failed", error=str(e))
