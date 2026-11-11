"""文档发布授权统一写入点（v1.41.0，FR-029）。

v1.9 引入「空间」后，只有 `api/spaces.py` 的上传/移入移出会写
`doc_visibility`；`/api/docs` 上传、CLI `build`、重索引三条入库链路都不
写授权 → 新文档默认落进未发布区，员工永远检索不到（v1.40 取证确认）。

v1.41.0 起所有入库路径统一经过本模块，语义收敛为「发布 / 未发布」：

- 默认发布：入库即写入 employee 授权，员工侧立刻可检索；
- 显式草稿：`published=False` 时不写 `doc_visibility`（仅管理员可见）；
- 发布策略清单 `data/visibility-policy.json` 的 `unpublished` 列表声明
  长期不发布的个人材料 / 草稿，使 `build --rebuild` 重建后仍然不发布，
  避免重建把草稿重新公开。

`doc_visibility` 仍是唯一事实来源：本模块只做「employee 授权行」的读写
收口，不新增表、不复制状态。
"""

from __future__ import annotations

import json
from pathlib import Path

from db import get_visibility, remove_visibility, set_visibility

ROLE = "employee"
POLICY_FILENAME = "visibility-policy.json"


def _norm(source: str) -> str:
    return (source or "").replace("\\", "/").strip()


def load_policy(data_dir: str | Path | None) -> list[str]:
    """读取发布策略清单的 `unpublished` 条目（缺失/损坏 → 空列表 = 全部发布）。"""
    if not data_dir:
        return []
    fp = Path(data_dir) / POLICY_FILENAME
    if not fp.is_file():
        return []
    try:
        raw = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = raw.get("unpublished") if isinstance(raw, dict) else raw
    return [str(i) for i in items] if isinstance(items, list) else []


def should_publish(source: str, data_dir: str | Path | None) -> bool:
    """按策略清单判断来源是否发布：精确 source 或 `目录/` 前缀命中 → 不发布。"""
    src = _norm(source)
    for rule in load_policy(data_dir):
        rule = _norm(rule)
        if not rule:
            continue
        if rule.endswith("/"):
            if src.startswith(rule):
                return False
        elif src == rule:
            return False
    return True


def apply_visibility(db_path: str, source: str, published: bool = True,
                     role: str = ROLE) -> bool:
    """唯一写入点：published=True 写授权，False 删授权。返回最终可见性。"""
    if published:
        set_visibility(db_path, source, role)
        return True
    remove_visibility(db_path, source, role)
    return False


def is_published(db_path: str, source: str, role: str = ROLE) -> bool:
    return source in set(get_visibility(db_path, role))


def publish_on_ingest(db_path: str, source: str, data_dir: str | Path | None = None,
                      published: bool | None = None) -> bool:
    """入库后的统一授权动作。

    published=None（默认）→ 跟随发布策略清单：未列入清单即发布；
    published=True/False → 管理员显式指定，优先于清单。
    """
    if published is None:
        published = should_publish(source, data_dir)
    return apply_visibility(db_path, source, published)


def publish_sources(db_path: str, sources: list[str], data_dir: str | Path | None = None,
                    published: bool | None = None) -> dict[str, bool]:
    """批量入库授权（CLI build 用）：返回 {source: 是否发布}。"""
    return {src: publish_on_ingest(db_path, src, data_dir, published) for src in sources}
