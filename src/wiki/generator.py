"""Wiki 页面生成器（v1.7 Stage4，对齐 WeKnora Wiki 自动生成）。

复用 qa.generator.generate_answer 非流式生成：选定文档的切片内容 →
LLM 输出 Markdown 百科页面，其中 [[页面标题]] 语法关联既有页面 →
解析建边（wiki_edge）。手动触发（admin 选文档），BackgroundTasks 执行，
单页失败落 failed 可重试——不引入后台 worker（简化决策见迭代计划 §七）。
"""

import re
from pathlib import Path

from db import complete_wiki_page, list_kbs, list_wiki_pages, update_wiki_page
from document.indexer import get_collection
from qa.generator import generate_answer
from utils.logger import get_logger
from wiki.access import wiki_source_key, wiki_source_keys, wiki_visible_sources
from wiki.prompt import build_wiki_messages

logger = get_logger("wiki.generator")

# 单文档切片注入上限：每文档最多 4000 字、总量 8000 字（防 prompt 爆炸）
_PER_DOC_CHARS = 4000
_TOTAL_CHARS = 8000
WIKI_LINK = re.compile(r"\[\[([^\]\r\n]+)\]\]")


class WikiSourceError(ValueError):
    """可通过调整源文档或重新入库修复的错误。"""


def collect_docs_text(collections: list, sources: list[str], data_dir: str,
                      legacy_windows_data_dir: str = "") -> str:
    """在全部启用库中读取每个指定来源，平分摘录预算。"""
    if not sources:
        raise WikiSourceError("请选择至少一个已入库文档")
    limit = min(_PER_DOC_CHARS, max(1, _TOTAL_CHARS // len(sources)))
    parts = []
    for source in sources:
        key = wiki_source_key(source, data_dir, legacy_windows_data_dir)
        name = key.replace("\\", "/").rsplit("/", 1)[-1]
        legacy_path = str(Path(data_dir) / key)
        candidates = list(dict.fromkeys((key, source, legacy_path)))
        for collection in collections:
            found = collection.get(
                where={"source": {"$in": candidates}},
                include=["documents", "metadatas"],
            )
            documents = found.get("documents") or []
            if not documents:
                continue
            indexed = sorted(zip(found["metadatas"], documents, strict=True),
                             key=lambda row: (row[0] or {}).get("chunk_index") or 0)
            text = "\n".join(text for _, text in indexed if text).strip()
            if text:
                parts.append(f"【文档：{name}】\n{text[:limit]}")
                break
        else:
            raise WikiSourceError(f"文档「{name}」暂无可用切片，请重新选择或入库")
    return "\n\n".join(parts)


def parse_wiki_links(content_md: str) -> list[str]:
    """解析 [[页面标题]] 出链标题（去重保序）。"""
    return list(dict.fromkeys(
        match.group(1).strip() for match in WIKI_LINK.finditer(content_md)
        if match.group(1).strip()
    ))


def generate_page_task(cfg, page_id: int, title: str, sources: list[str]) -> None:
    """单页生成（BackgroundTasks 线程池执行）：

    切片内容 → build_wiki_messages → 非流式生成 → [[链接]] 匹配既有页面
    建边 → ready / failed 收口。失败可重试（同任务函数复用）。
    """
    try:
        collections = [
            get_collection(kb["collection_name"], cfg.persist_dir_abs, None)
            for kb in list_kbs(cfg.db_path_abs, enabled_only=True)
        ]
        corpus = collect_docs_text(collections, sources, cfg.data_dir_abs,
                                  cfg.wiki_legacy_windows_data_dir)
        edges = []
        if cfg.offline:
            mode = "offline"
            content_md = f"# {title}\n\n离线摘录自选定文档的索引片段。\n\n{corpus}"
        else:
            from config import get_chat_model

            mode = "online"
            published = wiki_visible_sources(cfg, {"role": "employee"}) or set()
            same_sources = set(wiki_source_keys({"sources": sources}, cfg))
            page_titles = {}
            for page in list_wiki_pages(cfg.db_path_abs):
                related = set(wiki_source_keys(page, cfg))
                if (page["status"] == "ready" and page["title"] != title and related
                        and (related.issubset(published) or related.issubset(same_sources))):
                    page_titles.setdefault(page["title"], page["id"])
            messages = build_wiki_messages(title, corpus, list(page_titles))
            content_md = generate_answer(get_chat_model(cfg), messages).strip()
            if not content_md:
                raise WikiSourceError("模型未产出内容，请重试生成")
            edges = [(page_titles[name], None) for name in parse_wiki_links(content_md)
                     if name in page_titles]
            content_md = WIKI_LINK.sub(
                lambda match: match.group(0) if match.group(1).strip() in page_titles else match.group(1),
                content_md,
            )
        if complete_wiki_page(cfg.db_path_abs, page_id, content_md, mode, edges):
            logger.info("Wiki 页生成完成：%s（出链 %d 条）", title, len(edges))
    except WikiSourceError as exc:
        update_wiki_page(cfg.db_path_abs, page_id, "failed", error=str(exc))
    except Exception:
        logger.exception("Wiki 页生成失败：%s", title)
        update_wiki_page(cfg.db_path_abs, page_id, "failed", error="生成失败，请检查源文档或模型连接后重试")
