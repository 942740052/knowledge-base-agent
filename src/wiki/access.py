"""Wiki 页面按源文档的当前发布授权可读。"""

from pathlib import Path, PureWindowsPath

from auth import visible_sources
from config import Config
from db import list_wiki_pages


def wiki_source_key(source: str, data_dir: str, legacy_windows_data_dir: str = "") -> str:
    """将属于当前数据根或部署方登记的旧 Windows 根的路径转换成索引键。"""
    if legacy_windows_data_dir:
        legacy = PureWindowsPath(legacy_windows_data_dir)
        old_source = PureWindowsPath(source)
        if (legacy.is_absolute() and len(legacy.parts) > 1 and ".." not in legacy.parts
                and old_source.is_relative_to(legacy) and ".." not in old_source.parts):
            relative = old_source.relative_to(legacy)
            if relative.parts:
                return relative.as_posix()
    path = Path(source)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(Path(data_dir).resolve()).as_posix()
        except (OSError, ValueError):
            return source
    return source.replace("\\", "/")


def wiki_source_keys(page: dict, cfg: Config) -> list[str]:
    sources = page.get("sources")
    if not isinstance(sources, list) or not all(
        isinstance(source, str) and source.strip() for source in sources
    ):
        return []
    return list(dict.fromkeys(
        wiki_source_key(source, cfg.data_dir_abs, cfg.wiki_legacy_windows_data_dir)
        for source in sources
    ))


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
        sources = wiki_source_keys(page, cfg)
        if can_read_wiki_page(page, sources, visible):
            available.append({**page, "sources": sources})
    return available
