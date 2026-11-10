"""P1 冷启动 chromadb 初始化竞态回归测试（v1.39.1）。

背景（v1.39.0 实测 4/4 复现）：
chromadb 1.5.9 的 `SharedSystemClient._create_system_if_not_exists`
（`chromadb/api/shared_system_client.py:29-49`）是
「查 dict → 新建 System → 写入 dict → system.start()」的**无锁 check-then-act**。
同一 persist_directory 的首次并发构造会出现：
1. 多个线程同时判空、各自新建 System，后者覆盖前者；
2. 先写者 `system.start()` 尚未把 `self.bindings` 赋好（`rust.py:122`），
   另一线程已取用 → `'RustBindingsAPI' object has no attribute 'bindings'`
   或 `Could not connect to tenant default_tenant`；
3. 失败方 `Client.__init__` 会 `_release_system()`（`client.py:113-114`）把共享
   System 从 dict 里 pop，后续调用变成 `KeyError('<persist_dir>')`。

修复：`document.indexer.chroma_init_guard` 对每个 persist_dir 的**首次**构造加
进程内锁串行化（不是重试；失败不标记 ready，异常原样上抛）。

本文件两个用例：
- `test_concurrent_first_init_is_serialized`：修复后并发首次构造 0 异常；
- `test_without_serialization_race_reproduces`：注入「去掉串行化」后必须复现
  异常——证明上一个用例不是摆设，也证明原 bug 在无锁时确实会红。
"""

import threading
import time
import uuid
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chromadb.api.shared_system_client import SharedSystemClient
from chromadb.config import System
from langchain_core.documents import Document

from config import get_embedder
from db import create_kb, init_db
from document import indexer
from document.indexer import build_index
from document.loader import load_document
from document.splitter import build_splitter, split_documents


def _slow_system_init(monkeypatch, delay: float = 0.4) -> None:
    """拉宽竞态窗口，让「写者仍在 start()、读者已取用」可稳定复现。

    chromadb 先把新 System 写进 `_identifier_to_system`（
    shared_system_client.py:34），再调 `new_system.start()`（:39）——
    RustBindingsAPI 的 `self.bindings` 要等 start() 末尾（rust.py:122）才赋值。
    延迟放进 start() 内部，才能让第二个线程在 bindings 就绪前拿到同一个
    System；若延迟放进 _create_system_if_not_exists 的入口，所有线程会被
    同等推迟、仍被 GIL 串行，复现不出来。
    """
    orig = System.start

    def slow(self):
        time.sleep(delay)
        return orig(self)

    monkeypatch.setattr(System, "start", slow)


def _concurrent_first_open(cfg, persist_dir: str, n: int = 8):
    """n 个线程在同一 barrier 后同时首次打开同一 persist_dir。"""
    embedder = get_embedder(cfg)
    barrier = threading.Barrier(n)
    errors: list[str] = []
    counts: list[int] = []

    def one(i: int):
        barrier.wait()
        try:
            coll = indexer.get_collection(f"race_{i}", persist_dir, embedder)
            counts.append(coll._collection.count())
        except Exception as exc:  # noqa: BLE001 —— 收集后统一断言
            errors.append(f"{type(exc).__name__}: {exc}")

    with ThreadPoolExecutor(max_workers=n) as pool:
        list(pool.map(one, range(n)))
    return errors, counts


def test_concurrent_first_init_is_serialized(offline_cfg, tmp_path, monkeypatch):
    """修复后：8 线程冷启动并发构造，全部成功，主库连接不降级。"""
    persist_dir = str(tmp_path / "fresh_chroma")
    _slow_system_init(monkeypatch)

    errors, counts = _concurrent_first_open(offline_cfg, persist_dir)

    assert errors == []
    assert counts == [0] * 8
    assert persist_dir in indexer._CHROMA_READY_DIRS


def test_without_serialization_race_reproduces(offline_cfg, tmp_path, monkeypatch):
    """注入回退：去掉 chroma_init_guard 后，同一并发场景必须报错。

    这条用例的「通过」= 复现了原 bug，用来证明修复前该场景会红；
    若某天 chromadb 自己加了锁，本用例会失败并提醒移除此注入。
    """
    persist_dir = str(tmp_path / "fresh_chroma_no_guard")

    @contextmanager
    def _no_guard(_persist_dir):
        yield

    monkeypatch.setattr(indexer, "chroma_init_guard", _no_guard)
    _slow_system_init(monkeypatch)

    errors, _ = _concurrent_first_open(offline_cfg, persist_dir)

    assert errors, "去掉串行化后未复现竞态，无法证明修复有效"
    assert any(
        "bindings" in e or "tenant" in e or "KeyError" in e for e in errors
    ), f"异常类型与 v1.39.0 实测不符：{errors}"


# ── 端到端回归：「启动后立即提问不降级」（v1.39.1 P1 验收口径）──
# 上面两个用例证明的是 chromadb 层并发构造；这两个用例把同一竞态放回
# 真实问答入口（build_graph → graph.invoke），断言首问必须 route=kb。

QUESTION = "什么是大模型幻觉？"
SIDE_COLLECTION = "kb_side_race_v1391"


def _prepare_kbs(cfg, sample_data_dir) -> None:
    """备好磁盘上的两个库（主库有答案 + 旁路库），然后清空进程内 System。"""
    embedder = get_embedder(cfg)
    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    build_index(chunks, embedder, cfg.collection_name, cfg.persist_dir)
    build_index(
        [Document(page_content="旁路库占位内容，与首问无关。",
                  metadata={"source": "side.md", "section": "其他"})],
        embedder, SIDE_COLLECTION, cfg.persist_dir,
    )

    init_db(cfg.db_path_abs)  # 播种默认知识库（collection=cfg.collection_name）
    create_kb(cfg.db_path_abs, "旁路库", "", "document",
              SIDE_COLLECTION, cfg.chunk_size, cfg.chunk_overlap, 1)

    # 模拟进程冷启动：磁盘库都在，但本进程尚未初始化任何 chromadb System。
    SharedSystemClient.clear_system_cache()
    indexer._CHROMA_READY_DIRS.clear()


def _cold_start_graphs(cfg, n: int = 4):
    """n 个线程在启动瞬间同时 build_graph（真实冷启动首屏并发），返回图与异常。"""
    from agent.graph import build_graph

    barrier = threading.Barrier(n)
    graphs: list = []
    errors: list[str] = []
    lock = threading.Lock()

    def one(_i: int):
        barrier.wait()
        try:
            g = build_graph(cfg)
            with lock:
                graphs.append(g)
        except Exception as exc:  # noqa: BLE001 —— 收集后统一断言
            with lock:
                errors.append(f"{type(exc).__name__}: {exc}")

    with ThreadPoolExecutor(max_workers=n) as pool:
        list(pool.map(one, range(n)))
    return graphs, errors


def _ask(graphs):
    """对冷启动构建出的图逐个提问，返回 route 列表。"""
    routes = []
    for g in graphs:
        state = g.invoke(
            {"question": QUESTION},
            {"configurable": {"thread_id": str(uuid.uuid4())}},
        )
        routes.append(state.get("route"))
    return routes


def test_first_question_after_cold_start_is_not_degraded(
    offline_cfg, sample_data_dir
):
    """修复后：冷启动首屏并发建图，首问 100% route=kb，主库块数正常。"""
    _prepare_kbs(offline_cfg, sample_data_dir)

    graphs, errors = _cold_start_graphs(offline_cfg)
    assert errors == [], f"冷启动建图异常（降级/崩溃）：{errors}"

    routes = _ask(graphs)
    assert routes == ["kb"] * len(graphs), f"首问未全部命中知识库：{routes}"

    coll = indexer.get_collection(
        offline_cfg.collection_name, offline_cfg.persist_dir,
        get_embedder(offline_cfg),
    )
    assert coll._collection.count() > 0, "主库块数为 0"


def test_first_question_degrades_without_serialization(
    offline_cfg, sample_data_dir, monkeypatch
):
    """注入回退：去掉串行化后，同一冷启动场景必然降级/报错（证明上一条会红）。"""

    @contextmanager
    def _no_guard(_persist_dir):
        yield

    monkeypatch.setattr(indexer, "chroma_init_guard", _no_guard)
    _slow_system_init(monkeypatch, delay=0.6)
    _prepare_kbs(offline_cfg, sample_data_dir)

    graphs, errors = _cold_start_graphs(offline_cfg)
    routes = _ask(graphs) if graphs else []

    assert errors or any(r != "kb" for r in routes), (
        "去掉串行化后首问仍全部 route=kb，无法证明修复前该用例会红："
        f"errors={errors} routes={routes}"
    )
