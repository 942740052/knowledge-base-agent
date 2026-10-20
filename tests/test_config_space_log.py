"""FR-035 配置管理 / FR-036 知识库空间 / FR-037 日志管理收口测试（v0.4.7，TC-032~034）。

全离线可跑：FR-035/037 无外部依赖；FR-036 用哈希向量器在临时目录建双空间验证隔离。
覆盖测试用例说明书 §1.7（TC-032~034）。

- TC-032 配置管理：JSON 覆盖默认值 / 密钥不可注入 / 未知键忽略 / BOM 兼容
- TC-033 知识库空间：双空间互不可见 / 重建隔离 / 删除隔离
- TC-034 日志管理：文件可查（格式统一）/ 补挂幂等 / chat 路由留痕可追踪
"""

import json
import logging
import uuid
from pathlib import Path

from config import get_embedder, load_config
from document.indexer import (
    build_index,
    delete_by_source,
    list_sources,
    reset_collection,
)
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from utils.logger import get_logger


def _chunks(offline_cfg, sample_data_dir):
    """加载样例文档并切分（离线链路口径）。"""
    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    return split_documents(
        docs, build_splitter(offline_cfg.chunk_size, offline_cfg.chunk_overlap)
    )


def _build_space(offline_cfg, name, sample_data_dir):
    """把样例文档建入指定空间（FR-036：空间 = collection 名）。"""
    build_index(
        _chunks(offline_cfg, sample_data_dir), get_embedder(offline_cfg),
        name, offline_cfg.persist_dir,
    )


# ---------- TC-032：FR-035 配置管理 ----------

class TestConfigManagement:

    def test_json_override_params(self, tmp_path):
        """JSON 配置集中覆盖默认值（FR-035 验收：参数可集中修改）。"""
        f = tmp_path / "cfg.json"
        f.write_text(json.dumps({
            "chunk_size": 800,
            "top_k": 6,
            "collection_name": "space_json",
            "tools_enabled": False,
        }), encoding="utf-8")
        cfg = load_config(path=str(f))
        assert cfg.chunk_size == 800
        assert cfg.top_k == 6
        assert cfg.collection_name == "space_json"
        assert cfg.tools_enabled is False

    def test_json_cannot_override_keys(self, tmp_path, monkeypatch):
        """密钥不可 JSON 注入：JSON 中的密钥字段一律忽略（FR-034/035 安全口径）。"""
        monkeypatch.setenv("DEEPSEEK_API_KEY", "")
        monkeypatch.setenv("SILICONFLOW_API_KEY", "")
        f = tmp_path / "cfg.json"
        f.write_text(json.dumps({
            "deepseek_api_key": "hacked",
            "siliconflow_api_key": "hacked",
        }), encoding="utf-8")
        cfg = load_config(path=str(f))
        assert cfg.deepseek_api_key == ""
        assert cfg.siliconflow_api_key == ""

    def test_json_unknown_key_ignored(self, tmp_path):
        """未知参数静默忽略：不报错、不产生属性、不影响其他覆盖项。"""
        f = tmp_path / "cfg.json"
        f.write_text(json.dumps({"no_such_param": 1, "top_k": 7}), encoding="utf-8")
        cfg = load_config(path=str(f))
        assert cfg.top_k == 7
        assert not hasattr(cfg, "no_such_param")

    def test_bom_json_loadable(self, tmp_path):
        """带 BOM 的 JSON 可读（PS5.1 Set-Content UTF8 必带 BOM，utf-8-sig 通吃）。"""
        f = tmp_path / "bom.json"
        f.write_bytes(b"\xef\xbb\xbf" + json.dumps({"top_k": 5}).encode("utf-8"))
        cfg = load_config(path=str(f))
        assert cfg.top_k == 5


# ---------- TC-033：FR-036 知识库空间 ----------

class TestKbSpaceIsolation:

    def test_space_b_empty_until_built(self, offline_cfg, sample_data_dir):
        """空间 A 建库后，未建库的空间 B 为空（空间互不可见）。"""
        _build_space(offline_cfg, "space_a", sample_data_dir)
        embedder = get_embedder(offline_cfg)
        assert list_sources("space_a", offline_cfg.persist_dir, embedder), \
            "空间 A 应有已入库文档"
        assert list_sources("space_b", offline_cfg.persist_dir, embedder) == [], \
            "未建库的空间 B 应为空"

    def test_rebuild_a_keeps_b(self, offline_cfg, sample_data_dir):
        """空间 A 重建（清空）不影响空间 B（FR-036 验收：多空间互不影响）。"""
        _build_space(offline_cfg, "space_a", sample_data_dir)
        _build_space(offline_cfg, "space_b", sample_data_dir)
        embedder = get_embedder(offline_cfg)
        before = len(list_sources("space_b", offline_cfg.persist_dir, embedder))
        reset_collection("space_a", offline_cfg.persist_dir)
        assert list_sources("space_a", offline_cfg.persist_dir, embedder) == [], \
            "空间 A 重建后应为空"
        after = len(list_sources("space_b", offline_cfg.persist_dir, embedder))
        assert after == before and before > 0, "空间 B 不应受空间 A 重建影响"

    def test_delete_in_a_keeps_b(self, offline_cfg, sample_data_dir):
        """空间 A 删除来源，空间 B 同名来源不受影响。"""
        _build_space(offline_cfg, "space_a", sample_data_dir)
        _build_space(offline_cfg, "space_b", sample_data_dir)
        embedder = get_embedder(offline_cfg)
        target = list_sources("space_a", offline_cfg.persist_dir, embedder)[0]["source"]
        delete_by_source(target, "space_a", offline_cfg.persist_dir, embedder)
        assert all(r["source"] != target
                   for r in list_sources("space_a", offline_cfg.persist_dir, embedder)), \
            "空间 A 中该来源应已删除"
        assert any(r["source"] == target
                   for r in list_sources("space_b", offline_cfg.persist_dir, embedder)), \
            "空间 B 中同名来源应保留"


# ---------- TC-034：FR-037 日志管理 ----------

class TestLogManagement:

    def test_file_written_and_format(self, tmp_path):
        """可查：双输出落文件，格式统一（时间/级别/模块），UTF-8 可检索。"""
        log_file = str(tmp_path / "logs" / "run.log")
        name = f"test.fr037.{uuid.uuid4().hex[:8]}"  # 独立名防 _configured 跨测试干扰
        logger = get_logger(name, log_file)
        logger.info("入库完成：%d 块", 42)
        logger.warning("检索失败，降级为拒答：%s", "mock")
        content = Path(log_file).read_text(encoding="utf-8")
        assert "入库完成：42 块" in content
        assert "检索失败，降级为拒答：mock" in content
        assert "INFO" in content and "WARN" in content
        assert name in content, "模块名须进日志行（按模块过滤可追踪）"

    def test_file_handler_backfill_idempotent(self, tmp_path):
        """补挂幂等（v0.4.7 修复核心）：首次无文件，后续同路径不重复、异路径可补挂。"""
        name = f"test.fr037.{uuid.uuid4().hex[:8]}"
        logger = get_logger(name)  # 模拟模块级 import 时调用：无 log_file 只挂控制台
        assert [h for h in logger.handlers if isinstance(h, logging.FileHandler)] == []

        f1 = str(tmp_path / "logs" / "one.log")
        get_logger(name, f1)
        get_logger(name, f1)  # 同路径再挂：幂等跳过
        files = {Path(h.baseFilename)
                 for h in logger.handlers if isinstance(h, logging.FileHandler)}
        assert files == {Path(f1).resolve()}

        f2 = str(tmp_path / "logs" / "two.log")
        get_logger(name, f2)  # 不同路径：可补挂
        files = {Path(h.baseFilename)
                 for h in logger.handlers if isinstance(h, logging.FileHandler)}
        assert files == {Path(f1).resolve(), Path(f2).resolve()}

    def test_chat_route_traced_to_file(self, offline_cfg, sample_data_dir):
        """可追踪：离线 chat 一轮，agent.graph 路由 INFO 留痕落文件（补挂后）。"""
        _build_space(offline_cfg, offline_cfg.collection_name, sample_data_dir)
        # 模拟 main._init_logs：给模块级已建的 agent.graph logger 补挂文件 handler
        get_logger("agent.graph", offline_cfg.log_file_abs)

        from agent.graph import build_graph
        graph = build_graph(offline_cfg)
        graph.invoke(
            {"question": "你好"},
            {"configurable": {"thread_id": "t-fr037"}},
        )
        content = Path(offline_cfg.log_file_abs).read_text(encoding="utf-8")
        assert "意图路由" in content, "路由决策 INFO 应落日志文件（FR-037 可追踪）"
