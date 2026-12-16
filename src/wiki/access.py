"""Wiki 页面按源文档的当前发布授权可读。"""

from pathlib import Path

from auth import visible_sources
from db import list_wiki_pages


def wiki_source_key(source: str, data_dir: str) -> str:
    """旧绝对路径位于同一数据目录时，使用与索引相同的相对键。"""
    path = Path(source)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(Path(data_dir).resolve()).as_posix()
        except (OSError, ValueError):
            return source
    return source.replace("\\", "/")


def wiki_source_keys(page: dict, data_dir: str) -> list[str]:
    sources = page.get("sources")
    if not isinstance(sources, list) or not all(
        isinstance(source, str) and source.strip() for source in sources
    ):
        return []
    return list(dict.fromkeys(wiki_source_key(source, data_dir) for source in sources))


def can_read_wiki_page(page: dict, sources: list[str], visible: set[str] | None) -> bool:
    return visible is None or (
        page["status"] == "ready" and bool(sources) and visible.issuperset(sources)
    )


def wiki_visible_sources(cfg, user: dict) -> set[str] | None:
    visible = visible_sources(cfg.db_path_abs, user)
    if visible is None:
        return None
    return {wiki_source_key(source, cfg.data_dir_abs) for source in visible}


def visible_wiki_pages(cfg, user: dict) -> list[dict]:
    """列表与图谱使用同一批可见页面，返回供用户核对的来源路径。"""
    available = []
    visible = wiki_visible_sources(cfg, user)
    for page in list_wiki_pages(cfg.db_path_abs):
        sources = wiki_source_keys(page, cfg.data_dir_abs)
        if can_read_wiki_page(page, sources, visible):
            available.append({**page, "sources": sources})
    return available
