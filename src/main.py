"""程序入口（CLI 五模式，LLD §1.12）。

模式：
- build：文档加载 → 切分 → 向量化 → 入库（离线索引，FR-001~005）
- chat：交互式问答（agent 编排：路由 → 混合检索/拒答 → 流式生成，FR-009~012/016~023）
- eval：评测集跑分（FR-038 离线自检 / FR-040 检索效果报告）
- experiment：幻觉治理对比实验（FR-041：无 RAG 裸调 vs RAG + 拒答闸 + 引用约束）
- sessions：会话历史查询（FR-033 会话列表 / FR-014 单会话明细，消费 FR-021 审计落库）

用法（项目 venv 解释器运行）：
- python src/main.py build [--rebuild] [--offline]
- python src/main.py chat [--offline] [--thread-id 会话ID]
- python src/main.py eval [--offline] [--dataset data/eval_dataset.json]
- python src/main.py experiment [--dataset data/hallucination_dataset.json]
- python src/main.py sessions [--thread-id 会话ID]

--offline（FR-038）：假 embedding + 假模型跑通全链路，不依赖外部 API（TC-016）；
experiment 依赖真实 LLM（组 A 裸调 + LLM 裁判），不支持 --offline。
"""

import argparse
import sys
import uuid
from pathlib import Path

# 保证「python src/main.py」运行时，src 下各包可按顶层名导入
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import get_embedder, load_config  # noqa: E402
from utils.logger import get_logger  # noqa: E402


def _init_logs(cfg) -> None:
    """日志先行：所有模块共享同一文件（FR-037）。"""
    for name in ("document", "retrieval", "qa", "guard", "agent", "eval", "main"):
        get_logger(name, cfg.log_file_abs)


def cmd_build(cfg, args) -> None:
    """build 模式：文档入库与管理（FR-005 全量 / FR-006 增量 / FR-007 删除 / FR-008 列表）。

    - 默认（--rebuild 可选）：全量入库（幂等拦截）
    - --add：增量入库（同 source 先删后入 = 更新，新 source 追加）
    - --remove <来源>：删除指定来源全部片段（支持文件名或完整 source 匹配）
    - --list-sources：列出已入库文档（来源 / 块数 / 节标题）
    """
    from document.indexer import build_index, reset_collection
    from document.loader import load_directory
    from document.splitter import build_splitter, split_documents

    logger = get_logger("main", cfg.log_file_abs)
    embedder = get_embedder(cfg)

    # ---- FR-008 列表：不加载切分，直接查库 ----
    if args.list_sources:
        from document.indexer import list_sources
        rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, embedder)
        print(f"[build] 已入库文档 {len(rows)} 份：")
        for r in rows:
            name = Path(r["source"]).name if r["source"] else "未知来源"
            sections = "、".join(r["sections"]) if r["sections"] else "（无节标题）"
            print(f"  - {name} | {r['chunks']} 块 | 节：{sections}")
        return

    # ---- FR-007 删除：支持文件名模糊定位到唯一 source ----
    if args.remove is not None:
        from document.indexer import delete_by_source, list_sources
        rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, embedder)
        key = args.remove.replace("\\", "/")
        exact = [r["source"] for r in rows if r["source"] == key]
        by_name = [r["source"] for r in rows
                   if r["source"].replace("\\", "/").endswith("/" + key) or Path(r["source"]).name == key]
        matches = exact or by_name
        if not matches:
            sys.exit(f"[删除失败] 库中不存在来源「{args.remove}」（可先 --list-sources 查看）")
        if len(matches) > 1:
            sys.exit(f"[删除失败] 「{args.remove}」匹配到多个来源，请用完整 source 指定：\n  " + "\n  ".join(matches))
        removed = delete_by_source(matches[0], cfg.collection_name, cfg.persist_dir_abs, embedder)
        print(f"[build] 已删除「{Path(matches[0]).name}」{removed} 块")
        return

    # ---- FR-006 增量 / FR-005 全量：加载 → 切分 → 入库 ----
    if args.rebuild:
        logger.info("rebuild：清空 collection「%s」", cfg.collection_name)
        reset_collection(cfg.collection_name, cfg.persist_dir_abs)

    docs = load_directory(cfg.data_dir_abs)
    logger.info("加载文档 %d 份（data/=%s）", len(docs), cfg.data_dir_abs)
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    logger.info(
        "切分完成：%d 块（chunk_size=%d, overlap=%d）",
        len(chunks), cfg.chunk_size, cfg.chunk_overlap,
    )
    if args.add:
        from document.indexer import add_documents
        result = add_documents(chunks, embedder, cfg.collection_name, cfg.persist_dir_abs)
        mode = "离线自检（哈希向量器）" if cfg.offline else "bge-m3（1024 维）"
        print(
            f"[build] 增量入库完成：新增 {result['added']} 块"
            f"（更新 {len(result['updated'])} 份：{', '.join(Path(s).name for s in result['updated']) or '无'}；"
            f"新文档 {len(result['created'])} 份：{', '.join(Path(s).name for s in result['created']) or '无'}）"
            f" | 向量化：{mode}"
        )
        return
    build_index(chunks, embedder, cfg.collection_name, cfg.persist_dir_abs)
    mode = "离线自检（哈希向量器）" if cfg.offline else "bge-m3（1024 维）"
    print(f"[build] 入库完成：{len(chunks)} 块 | 向量化：{mode}")


def cmd_chat(cfg, thread_id: str) -> None:
    """chat 模式：agent 编排交互问答（流式输出 TC-008 / 多轮 TC-009）。"""
    from agent.graph import build_graph, cite_sources

    graph = build_graph(cfg)
    invoke_cfg = {"configurable": {"thread_id": thread_id}}
    mode = "离线自检" if cfg.offline else "在线（deepseek-chat）"
    print(f"[chat] 会话 {thread_id} | {mode} | 输入 exit 退出")
    while True:
        try:
            question = input("\n你> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question or question.lower() in ("exit", "quit", "退出"):
            break
        try:
            final_state = {}
            printed_stream = False
            # stream_mode 双通道：messages 拿流式增量，values 拿节点后状态
            # messages 通道除 LLM token（AIMessageChunk）外还会回放 state 更新
            # 的 HumanMessage / AIMessage（多轮记忆写入），须过滤避免重复输出
            from langchain_core.messages import AIMessageChunk

            for mode_key, payload in graph.stream(
                {"question": question}, invoke_cfg, stream_mode=["messages", "values"]
            ):
                if mode_key == "messages":
                    chunk, _ = payload
                    if isinstance(chunk, AIMessageChunk) and chunk.content:
                        printed_stream = True
                        print(chunk.content, end="", flush=True)
                else:
                    final_state = payload
            # 拒答分支不经模型（无流式 chunk），从终态补打答案
            if not printed_stream and final_state.get("answer"):
                print(final_state["answer"], end="")
            print()  # 本轮回答结束换行
            # 出处展示（FR-020）：知识库回答附引用来源（文件名#节标题，可核对）
            if final_state.get("route") == "kb":
                for c in cite_sources(final_state):
                    src_name = Path(c["source"]).name if c["source"] else "未知来源"
                    print(f"  [{c['no']}] {src_name} # {c['section'] or '（无节标题）'}")
        except Exception as e:  # noqa: BLE001 —— 顶层兜底，避免交互循环崩溃
            print(f"[错误] {e}")
            get_logger("main", cfg.log_file_abs).warning("chat 异常：%s", e)


def cmd_sessions(cfg, args) -> None:
    """sessions 模式：会话历史查询（FR-033 列表 / FR-014 明细）。

    - 不带 --thread-id：列出全部会话（ID 前 8 位 / 标题 / 轮数 / 最近活跃）
    - --thread-id：打印该会话逐轮问答（问题 / 回答 / 拒答标记 / 引用出处）
    数据来源：audit_node 每轮写入的 qa_record / session 表（FR-021）。
    """
    from db import get_history, list_sessions

    if not args.thread_id:
        rows = list_sessions(cfg.db_path_abs)
        if not rows:
            print("[sessions] 暂无会话记录（先运行 chat 产生问答）")
            return
        print(f"[sessions] 共 {len(rows)} 个会话（按最近活跃倒序）：")
        for r in rows:
            print(f"  - {r['id'][:8]} | {r['title'] or '（无标题）'}"
                  f" | {r['turns']} 轮 | 活跃 {r['updated_at']}")
        return

    history = get_history(cfg.db_path_abs, args.thread_id)
    if not history:
        sys.exit(f"[sessions] 会话 {args.thread_id} 不存在或无问答记录"
                 "（不带 --thread-id 可先查看会话列表）")
    print(f"[sessions] 会话 {args.thread_id}（共 {len(history)} 轮）：")
    for i, h in enumerate(history, 1):
        mark = " [拒答]" if h["refused"] else ""
        print(f"\n—— 第 {i} 轮{mark} {h['created_at']} ——")
        print(f"问：{h['question']}")
        print(f"答：{h['answer']}")
        for c in h["citations"]:
            src_name = Path(c["source"]).name if c["source"] else "未知来源"
            print(f"  [{c['no']}] {src_name} # {c['section'] or '（无节标题）'}")


def cmd_eval(cfg, dataset_path: str) -> None:
    """eval 模式：评测集跑分（FR-038 自检 / FR-040 报告，TC-016）。"""
    from document.indexer import get_collection
    from eval.dataset import load_dataset
    from eval.metrics import print_report, run_eval

    items = load_dataset(dataset_path)
    collection = get_collection(
        cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg)
    )
    report = run_eval(items, collection, cfg)
    mode = "离线自检" if cfg.offline else (
        "在线·混合检索" if cfg.retrieval_mode == "hybrid" else "在线·纯向量"
    )
    print(f"[eval] 评测集：{dataset_path} | 模式：{mode}")
    print_report(report)


def cmd_experiment(cfg, dataset_path: str) -> None:
    """experiment 模式：幻觉治理对比实验（FR-041，TC-019）。"""
    from eval.hallucination import (
        load_hallucination_dataset,
        print_hallucination_report,
        run_hallucination_experiment,
    )

    if cfg.offline:
        sys.exit("[experiment] 幻觉对比实验依赖真实 LLM（组 A 裸调 + LLM 裁判），不支持 --offline")
    items = load_hallucination_dataset(dataset_path)
    report = run_hallucination_experiment(cfg, items)
    print(f"[experiment] 诱导幻觉评测集：{dataset_path}（{report.total} 题）")
    print_hallucination_report(report)


def main() -> None:
    parser = argparse.ArgumentParser(description="企业知识库 Agent（CLI 五模式）")
    parser.add_argument("mode", choices=["build", "chat", "sessions", "eval", "experiment"],
                        help="运行模式")
    parser.add_argument("--offline", action="store_true",
                        help="离线自检模式（FR-038）：假 embedding，无外部 API")
    parser.add_argument("--rebuild", action="store_true",
                        help="build 模式：清空 collection 后重建（绕过幂等拦截）")
    parser.add_argument("--add", action="store_true",
                        help="build 模式：增量入库——同来源先删后入（更新），新来源追加（FR-006）")
    parser.add_argument("--remove", default=None, metavar="来源",
                        help="build 模式：删除指定来源的全部片段（文件名或完整 source，FR-007）")
    parser.add_argument("--list-sources", action="store_true",
                        help="build 模式：列出已入库文档（来源/块数/节标题，FR-008）")
    parser.add_argument("--thread-id", default=None,
                        help="chat 模式会话 ID（FR-023 隔离；复用 ID 可续聊/恢复会话，"
                             "缺省随机生成）；sessions 模式指定则查该会话明细")
    parser.add_argument("--dataset", default=None,
                        help="eval/experiment 模式评测集路径")
    parser.add_argument("--config", default=None, help="JSON 配置文件（FR-035）")
    args = parser.parse_args()

    cfg = load_config(path=args.config, offline=args.offline)
    _init_logs(cfg)
    logger = get_logger("main", cfg.log_file_abs)
    logger.info("启动 mode=%s offline=%s", args.mode, args.offline)

    # 启动前检查（FR-026 降级链路第 8 项，LLD §1.12）：在线模式密钥缺失 →
    # 引导离线自检，避免链路跑到外部调用中途才失败（接口设计说明书 §4.2）
    if not cfg.offline and (not cfg.deepseek_api_key or not cfg.siliconflow_api_key):
        missing = [k for k, v in (("DEEPSEEK_API_KEY", cfg.deepseek_api_key),
                                  ("SILICONFLOW_API_KEY", cfg.siliconflow_api_key)) if not v]
        sys.exit(
            f"[启动检查] 未检测到 API 密钥：{', '.join(missing)}"
            "（请配置 .env 或环境变量，FR-034）。\n"
            "无密钥 / 断网时可加 --offline 使用离线自检模式（FR-038）跑通全链路。"
        )

    if args.mode == "build":
        cmd_build(cfg, args)
    elif args.mode == "chat":
        cmd_chat(cfg, args.thread_id or str(uuid.uuid4()))
    elif args.mode == "sessions":
        cmd_sessions(cfg, args)
    elif args.mode == "experiment":
        dataset = args.dataset or str(Path(cfg.data_dir_abs) / "hallucination_dataset.json")
        cmd_experiment(cfg, dataset)
    else:
        dataset = args.dataset or str(Path(cfg.data_dir_abs) / "eval_dataset.json")
        cmd_eval(cfg, dataset)


if __name__ == "__main__":
    main()
