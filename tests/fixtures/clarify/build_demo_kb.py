"""构建 / 清理 FR-013 追问澄清演示库（构造样本·非真实业务数据）。

放置位置
--------
演示文档固定放在本目录（`tests/fixtures/clarify/`），不进入 `data/`
生产目录；演示库使用独立 collection `kb_clarify_demo`，默认库
`kb_collection`（28 片段）与 FAQ 库 `kb_FAQ_hezk`（2 片段）一律不动。

用法
----
    .venv\\Scripts\\python.exe tests\\fixtures\\clarify\\build_demo_kb.py
    .venv\\Scripts\\python.exe tests\\fixtures\\clarify\\build_demo_kb.py --cleanup

构建后可启用（脚本会置 enabled=1），在问答页选中「演示库-FR013澄清（构造样本）」
即可复现多值冲突；清理时会删除演示库注册行与独立 collection。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from config import get_embedder, load_config  # noqa: E402
from db import DEFAULT_USER_ID, create_kb, get_conn, list_kbs  # noqa: E402
from document.indexer import _chroma_class, add_documents, reset_collection  # noqa: E402
from document.loader import load_document  # noqa: E402
from document.splitter import build_splitter, split_documents  # noqa: E402
from document.structured_splitter import split_documents_structured  # noqa: E402

DEMO_KB_NAME = "演示库-FR013澄清（构造样本）"
DEMO_COLLECTION = "kb_clarify_demo"
FIXTURE_DIR = Path(__file__).resolve().parent


def _demo_row(db_path: str) -> dict | None:
    return next((k for k in list_kbs(db_path) if k["name"] == DEMO_KB_NAME), None)


def build() -> dict:
    """幂等构建演示库：复用/创建注册行，重建独立 collection。"""
    cfg = load_config()
    if cfg.offline:
        raise SystemExit("演示库需要真实向量模型，离线模式（--offline）不可用")

    kb = _demo_row(cfg.db_path_abs)
    if not kb:
        kb = create_kb(
            cfg.db_path_abs,
            DEMO_KB_NAME,
            "FR-013 追问澄清演示库；全部文档为构造样本·非真实业务数据，仅用于测试。",
            "document",
            DEMO_COLLECTION,
            cfg.chunk_size,
            cfg.chunk_overlap,
            DEFAULT_USER_ID,
        )
    conn = get_conn(cfg.db_path_abs)
    try:
        with conn:
            conn.execute(
                "UPDATE knowledge_base SET enabled = 1 WHERE id = ?", (kb["id"],)
            )
    finally:
        conn.close()

    # 只重建独立演示 collection（不影响默认库 / FAQ 库）
    try:
        reset_collection(DEMO_COLLECTION, cfg.persist_dir_abs)
    except Exception:  # noqa: BLE001 —— 首次构建时 collection 不存在
        pass

    embedder = get_embedder(cfg)
    # 先按 cosine 空间建 collection（与 build_index 一致），否则 Chroma
    # 默认 L2 会让 distance_to_similarity 口径失真。
    _chroma_class()(
        collection_name=DEMO_COLLECTION,
        persist_directory=cfg.persist_dir_abs,
        embedding_function=embedder,
        collection_metadata={"hnsw:space": "cosine"},
    )._collection.count()

    docs = []
    for path in sorted(FIXTURE_DIR.glob("*.md")):
        # v1.31.0：source 存相对项目根的 posix 路径，容器/宿主机口径一致
        docs.extend(load_document(str(path), rel_base=str(ROOT)))
    if cfg.structured_split_enabled:
        chunks = split_documents_structured(
            docs,
            target_chars=cfg.split_child_target_chars,
            max_chars=cfg.split_child_max_chars,
            overlap_chars=cfg.split_child_overlap_chars,
            min_child_chars=cfg.split_min_child_chars,
            table_as_text=cfg.split_table_as_text,
        )
    else:
        chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    result = add_documents(
        chunks, embedder, DEMO_COLLECTION, cfg.persist_dir_abs
    )
    return {
        "kb_id": kb["id"],
        "kb_name": DEMO_KB_NAME,
        "collection": DEMO_COLLECTION,
        "chunks": result["added"],
        "created_sources": result["created"],
        "updated_sources": result["updated"],
    }


def cleanup() -> dict:
    """清理演示库：删除独立 collection 与注册行（默认库不受影响）。"""
    cfg = load_config()
    try:
        reset_collection(DEMO_COLLECTION, cfg.persist_dir_abs)
    except Exception:  # noqa: BLE001 —— 已不存在视为清理成功
        pass
    row = _demo_row(cfg.db_path_abs)
    if row:
        conn = get_conn(cfg.db_path_abs)
        try:
            with conn:
                conn.execute("DELETE FROM knowledge_base WHERE id = ?", (row["id"],))
        finally:
            conn.close()
    return {"cleaned_kb_id": row["id"] if row else None,
            "collection": DEMO_COLLECTION}


if __name__ == "__main__":
    if "--cleanup" in sys.argv:
        print(cleanup())
    else:
        print(build())
