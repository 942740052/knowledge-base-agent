"""程序入口（CLI 七模式，LLD §1.12）。

模式：
- build：文档加载 → 切分 → 向量化 → 入库（离线索引，FR-001~005）
- chat：交互式问答（agent 编排：路由 → 混合检索/拒答 → 流式生成，FR-009~012/016~023）
- eval：评测集跑分（FR-038 离线自检 / FR-040 检索效果报告）
- experiment：幻觉治理对比实验（FR-041：无 RAG 裸调 vs RAG + 拒答闸 + 引用约束）
- sessions：会话历史查询（FR-033 会话列表 / FR-014 单会话明细，消费 FR-021 审计落库）
- user：用户与权限管理（FR-027 注册 / FR-028 角色 / FR-029 文档可见性授权）
- cleanup-sessions：问号占位（乱码）会话标题清洗（v1.20.2，默认 dry-run）

用法（项目 venv 解释器运行）：
- python src/main.py build [--rebuild] [--offline] [--user 用户名]
- python src/main.py chat [--offline] [--thread-id 会话ID] [--user 用户名]
- python src/main.py eval [--offline] [--dataset data/eval_dataset.json]
- python src/main.py experiment [--dataset data/hallucination_dataset.json]
- python src/main.py sessions [--thread-id 会话ID] [--user 用户名]
- python src/main.py user --register 用户名 [--role 角色]（getpass 两次输入确认）
- python src/main.py user --list-users
- python src/main.py user --grant 来源 --role employee（授权可见）/ --revoke 来源 --role（收回）
- python src/main.py cleanup-sessions [--apply]（默认 dry-run 只打印候选，--apply 才写库）

--offline（FR-038）：假 embedding + 假模型跑通全链路，不依赖外部 API（TC-016）；
experiment 依赖真实 LLM（组 A 裸调 + LLM 裁判），不支持 --offline。
--user（v0.4.6，FR-027）：登录态注入，chat/sessions/build 会话归属该用户 +
检索按其可见性过滤；缺省保持免登录（cli_user 归属 + 全库可见，向后兼容）。
--collection（v0.4.7，FR-036）：指定目标知识库空间（默认 kb_collection），
build/chat/eval 生效；不同空间数据完全隔离，显式指定优先于 --config JSON。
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
    """日志先行：全模块统一写同一文件（FR-037，v0.4.7 收口）。

    名单 = src 下实际使用的全部 logger 名（模块级 get_logger 在 import 时
    无 log_file 只挂控制台，此处统一补挂文件 handler，幂等不重复）。
    """
    for name in ("main", "agent.graph", "agent.tools", "qa.generator",
                 "qa.rewrite", "retrieval.hybrid", "eval.hallucination",
                 "utils.retry"):
        get_logger(name, cfg.log_file_abs)


def _publish_after_build(cfg, chunks, args) -> None:
    """入库后统一发布（v1.41.0）：默认发布到员工共享池，`--draft` 本次不发布。

    发布策略清单（data/visibility-policy.json）中的个人材料 / 草稿即使
    全量重建也不会被重新公开。
    """
    from db import init_db
    from document.visibility import publish_sources

    init_db(cfg.db_path_abs)  # 发布授权写 doc_visibility，老库/新库都先幂等补表
    sources = sorted({str((c.metadata or {}).get("source") or "") for c in chunks})
    sources = [s for s in sources if s]
    if not sources:
        return
    result = publish_sources(cfg.db_path_abs, sources, cfg.data_dir_abs,
                             published=False if args.draft else None)
    n = sum(1 for v in result.values() if v)
    print(f"[build] 发布授权：{n}/{len(sources)} 份进入员工共享池"
          f"（其余按发布策略清单保持未发布）")


def _revoke_removed_auth(cfg, before: set[str], chunks) -> None:
    """v1.42.1：全量重建后撤销「已从 data/ 消失」来源的发布授权。

    `--rebuild` 会整库删向量再按磁盘文件重建，磁盘上已删除的文档不会回来；
    `doc_visibility` 无外键级联，不主动撤销就会留下孤儿授权行（与
    `DELETE /api/docs/{source}` 同口径）。
    """
    if not before:
        return
    after = {str((c.metadata or {}).get("source") or "") for c in chunks}
    gone = sorted(s for s in before - after if s)
    if not gone:
        return
    from db import init_db
    from document.visibility import apply_visibility

    init_db(cfg.db_path_abs)  # 授权写 doc_visibility，老库先幂等补表
    for src in gone:
        apply_visibility(cfg.db_path_abs, src, False)
    print(f"[build] 已撤销 {len(gone)} 份已移除文档的发布授权")


def cmd_build(cfg, args, user: dict | None = None) -> None:
    """build 模式：文档入库与管理（FR-005 全量 / FR-006 增量 / FR-007 删除 / FR-008 列表）。

    - 默认（--rebuild 可选）：全量入库（幂等拦截）
    - --add：增量入库（同 source 先删后入 = 更新，新 source 追加）
    - --remove <来源>：删除指定来源全部片段（支持文件名或完整 source 匹配）
    - --list-sources：列出已入库文档（来源 / 块数 / 节标题）
    user（v0.4.6，FR-028）：管理动作（--add/--remove/--rebuild）仅 admin 可执行。
    """
    from document.indexer import build_index, reset_collection
    from document.loader import load_directory
    from document.splitter import build_splitter, split_documents
    from document.structured_splitter import (
        split_documents_structured,
        structured_params,
    )

    logger = get_logger("main", cfg.log_file_abs)
    embedder = get_embedder(cfg)

    # FR-028 权限校验（v0.4.6）：管理动作仅 admin（--list-sources 只读放行）
    if args.add or args.remove is not None or args.rebuild:
        from auth import has_permission
        action = "delete" if args.remove is not None else "upload"
        if not has_permission(user, action):
            sys.exit(f"[权限不足] 当前用户无 {action} 权限（FR-028：仅 admin 可管理文档）")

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
        from db import init_db
        from document.indexer import delete_by_source, list_sources
        from document.visibility import apply_visibility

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
        # v1.42.1：先撤授权再删向量——doc_visibility 无外键级联，反序会留孤儿行
        init_db(cfg.db_path_abs)
        apply_visibility(cfg.db_path_abs, matches[0], False)
        removed = delete_by_source(matches[0], cfg.collection_name, cfg.persist_dir_abs, embedder)
        print(f"[build] 已删除「{Path(matches[0]).name}」{removed} 块")
        return

    # ---- FR-006 增量 / FR-005 全量：加载 → 切分 → 入库 ----
    removed_before: set[str] = set()
    if args.rebuild:
        from document.indexer import list_sources
        logger.info("rebuild：清空 collection「%s」", cfg.collection_name)
        # v1.42.1：先记下重建前来源，重建后仍缺席者 = 磁盘上已删除的文档
        removed_before = {r["source"] for r in list_sources(
            cfg.collection_name, cfg.persist_dir_abs, embedder)}
        reset_collection(cfg.collection_name, cfg.persist_dir_abs)

    docs = load_directory(cfg.data_dir_abs)
    logger.info("加载文档 %d 份（data/=%s）", len(docs), cfg.data_dir_abs)
    if cfg.structured_split_enabled:
        chunks = split_documents_structured(
            docs,
            target_chars=cfg.split_child_target_chars,
            max_chars=cfg.split_child_max_chars,
            overlap_chars=cfg.split_child_overlap_chars,
            min_child_chars=cfg.split_min_child_chars,
            table_as_text=cfg.split_table_as_text,
        )
        logger.info("切分完成：%d 块（结构化切分 %s）", len(chunks), structured_params(cfg))
    else:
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
        _publish_after_build(cfg, chunks, args)
        _revoke_removed_auth(cfg, removed_before, chunks)
        return
    build_index(chunks, embedder, cfg.collection_name, cfg.persist_dir_abs)
    mode = "离线自检（哈希向量器）" if cfg.offline else "bge-m3（1024 维）"
    print(f"[build] 入库完成：{len(chunks)} 块 | 向量化：{mode}")
    _publish_after_build(cfg, chunks, args)
    _revoke_removed_auth(cfg, removed_before, chunks)


def cmd_chat(cfg, thread_id: str, user: dict | None = None) -> None:
    """chat 模式：agent 编排交互问答（流式输出 TC-008 / 多轮 TC-009）。

    user（v0.4.6，FR-027/029）：--user 登录用户——会话归属该用户 +
    检索按其可见性过滤（employee 未授权内容恒拒答）；None 保持免登录现状。
    """
    from agent.graph import build_graph, cite_sources

    graph = build_graph(cfg, user)
    invoke_cfg = {"configurable": {"thread_id": thread_id}}
    mode = "离线自检" if cfg.offline else "在线（deepseek-chat）"
    who = f" | 用户 {user['username']}（{user['role']}）" if user else ""
    print(f"[chat] 会话 {thread_id}{who} | {mode} | 输入 exit 退出")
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


def cmd_sessions(cfg, args, user: dict | None = None) -> None:
    """sessions 模式：会话历史查询（FR-033 列表 / FR-014 明细）。

    - 不带 --thread-id：列出会话（ID 前 8 位 / 标题 / 轮数 / 最近活跃）
    - --thread-id：打印该会话逐轮问答（问题 / 回答 / 拒答标记 / 引用出处）
    数据来源：audit_node 每轮写入的 qa_record / session 表（FR-021）。
    user（v0.4.6，FR-028）：--user 非 admin 仅见本人会话（user_id 过滤）；
    None / admin 不过滤。
    """
    from db import get_history, list_sessions

    if not args.thread_id:
        user_id = user["id"] if user and user["role"] != "admin" else None
        rows = list_sessions(cfg.db_path_abs, user_id=user_id)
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


def _login_user(cfg, username: str) -> dict:
    """--user 登录（FR-027）：getpass 输密码，校验失败直接退出。"""
    import getpass

    from auth import login
    from db import init_db

    init_db(cfg.db_path_abs)  # 幂等建表兜底：CLI 登录不走 build_graph（v0.4.6）
    password = getpass.getpass(f"用户「{username}」密码：")
    user = login(cfg.db_path_abs, username, password)
    if user is None:
        sys.exit(f"[登录失败] 用户「{username}」不存在或密码错误（FR-027）")
    print(f"[登录成功] {user['username']}（{user['role']}，ID={user['id']}）")
    return user


def _resolve_source(cfg, key: str) -> str:
    """把「文件名 / 完整 source」解析为库内唯一 source（FR-029 授权用）。"""
    from config import get_embedder
    from document.indexer import list_sources

    rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    key = key.replace("\\", "/")
    exact = [r["source"] for r in rows if r["source"] == key]
    by_name = [r["source"] for r in rows
               if r["source"].replace("\\", "/").endswith("/" + key)
               or Path(r["source"]).name == key]
    matches = exact or by_name
    if not matches:
        sys.exit(f"[授权失败] 库中不存在来源「{key}」（先 build --list-sources 查看）")
    if len(matches) > 1:
        sys.exit(f"[授权失败] 「{key}」匹配多个来源，请用完整 source 指定：\n  "
                 + "\n  ".join(matches))
    return matches[0]


def cmd_user(cfg, args) -> None:
    """user 模式：用户与权限管理（FR-027 注册 / FR-028 角色 / FR-029 授权）。

    管理动作（--grant / --revoke）以种子 cli_user（admin）身份执行——
    避免「尚无真实用户时无人能授权」的引导死锁（LLD §1.9 兼容约定）。
    """
    import getpass

    from auth import has_permission, register
    from db import init_db, list_users, remove_visibility, set_visibility

    init_db(cfg.db_path_abs)  # 幂等建表兜底

    if args.list_users:
        rows = list_users(cfg.db_path_abs)
        print(f"[user] 共 {len(rows)} 个用户：")
        for u in rows:
            print(f"  - {u['username']} | {u['role']} | ID={u['id']}"
                  f" | 注册 {u['created_at']}")
        return

    if args.register:
        pwd = getpass.getpass(f"设置「{args.register}」密码：")
        confirm = getpass.getpass("再次输入确认：")
        try:
            if pwd != confirm:
                raise ValueError("两次输入的密码不一致")
            u = register(cfg.db_path_abs, args.register, pwd, role=args.role)
            print(f"[user] 注册成功：{u['username']}（{u['role']}，ID={u['id']}）")
        except ValueError as e:
            sys.exit(f"[注册失败] {e}")
        return

    if args.grant or args.revoke:
        admin = {"id": 1, "username": "cli_user", "role": "admin"}
        if not has_permission(admin, "config"):
            sys.exit("[权限不足] 仅 admin 可执行授权管理（FR-028）")
        if args.grant:
            src = _resolve_source(cfg, args.grant)
            ok = set_visibility(cfg.db_path_abs, src, args.role)
            print(f"[user] 授权：{Path(src).name} → {args.role}"
                  f"（{'新增' if ok else '已存在，幂等跳过'}）")
        if args.revoke:
            src = _resolve_source(cfg, args.revoke)
            n = remove_visibility(cfg.db_path_abs, src, args.role)
            print(f"[user] 收回：{Path(src).name} × {args.role}（删除 {n} 条）")
        return

    print("[user] 用法：--register 用户名 [--role admin|employee] | --list-users"
          " | --grant 来源 --role 角色 | --revoke 来源 --role 角色")


def cmd_cleanup_sessions(cfg, args) -> None:
    """cleanup-sessions 模式：问号占位（乱码）会话标题清洗（v1.20.2）。

    默认 dry-run：只打印候选（id / owner / 旧标题 / 消息数 / 拟改标题），
    不动库；加 --apply 才写。无消息的空壳只列出并提示人工确认，不自动删。
    """
    from db import cleanup_garbled_sessions, init_db

    init_db(cfg.db_path_abs)  # 幂等建表兜底（库文件不存在时也不报错）
    res = cleanup_garbled_sessions(cfg.db_path_abs, apply=args.apply)
    items = res["candidates"]
    mode = "apply（已写库）" if args.apply else "dry-run（只打印，不写库）"
    print(f"[cleanup-sessions] 库：{res['db']} | 模式：{mode}")
    if not items:
        print("[cleanup-sessions] 未发现问号占位标题的会话（0 条待处理）")
        return

    print(f"[cleanup-sessions] 待处理 {len(items)} 个会话：")
    for it in items:
        if it["action"] == "rename":
            print(f"  - {it['id']} | owner={it['owner']} | 消息 {it['messages']} 条"
                  f" | 旧标题「{it['old_title']}」 | 拟改标题「{it['new_title']}」")
        else:
            print(f"  - {it['id']} | owner={it['owner']} | 消息 0 条"
                  f" | 旧标题「{it['old_title']}」 | 空壳：需人工确认，不自动删除")

    if args.apply:
        print(f"[cleanup-sessions] 已更新 {res['updated']} 个会话标题（按 id 精确更新）")
        manual = [it["id"] for it in items if it["action"] == "manual"]
        if manual:
            print(f"[cleanup-sessions] 未处理 {len(manual)} 个空壳会话（需人工确认）："
                  + "、".join(manual))
    else:
        print("[cleanup-sessions] dry-run 结束：未写库（确认无误后加 --apply 执行）")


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
    parser = argparse.ArgumentParser(description="企业知识库 Agent（CLI 七模式）")
    parser.add_argument("mode",
                        choices=["build", "chat", "sessions", "eval", "experiment",
                                 "user", "cleanup-sessions"],
                        help="运行模式")
    parser.add_argument("--offline", action="store_true",
                        help="离线自检模式（FR-038）：假 embedding，无外部 API")
    parser.add_argument("--user", default=None, metavar="用户名",
                        help="登录态注入（FR-027，v0.4.6）：chat/sessions/build 用指定用户"
                             "（getpass 输密码）；缺省保持免登录（cli_user 归属 + 全库可见）")
    parser.add_argument("--rebuild", action="store_true",
                        help="build 模式：清空 collection 后重建（绕过幂等拦截）")
    parser.add_argument("--add", action="store_true",
                        help="build 模式：增量入库——同来源先删后入（更新），新来源追加（FR-006）")
    parser.add_argument("--remove", default=None, metavar="来源",
                        help="build 模式：删除指定来源的全部片段（文件名或完整 source，FR-007）")
    parser.add_argument("--list-sources", action="store_true",
                        help="build 模式：列出已入库文档（来源/块数/节标题，FR-008）")
    parser.add_argument("--draft", action="store_true",
                        help="build 模式：本次入库不发布到员工共享池（仅管理员可见；"
                             "缺省入库即发布，v1.41.0）")
    parser.add_argument("--thread-id", default=None,
                        help="chat 模式会话 ID（FR-023 隔离；复用 ID 可续聊/恢复会话，"
                             "缺省随机生成）；sessions 模式指定则查该会话明细")
    parser.add_argument("--dataset", default=None,
                        help="eval/experiment 模式评测集路径")
    parser.add_argument("--config", default=None, help="JSON 配置文件（FR-035）")
    parser.add_argument("--collection", default=None, metavar="名称",
                        help="知识库空间（FR-036）：本次操作的目标 collection，"
                             "默认 kb_collection；不同空间数据完全隔离。"
                             "build/chat/eval 生效，显式指定时优先于 --config JSON 的 collection_name")
    parser.add_argument("--register", default=None, metavar="用户名",
                        help="user 模式：注册用户（默认 employee，--role 可指定 admin）")
    parser.add_argument("--list-users", action="store_true",
                        help="user 模式：列出全部用户")
    parser.add_argument("--grant", default=None, metavar="来源",
                        help="user 模式：授权某来源对 --role 角色可见（FR-029）")
    parser.add_argument("--revoke", default=None, metavar="来源",
                        help="user 模式：收回某来源对 --role 角色的可见性（FR-029）")
    parser.add_argument("--role", default="employee", choices=["admin", "employee"],
                        help="user 模式：目标角色（--register / --grant / --revoke 用）")
    parser.add_argument("--apply", action="store_true",
                        help="cleanup-sessions 模式：实际写库（缺省为 dry-run，只打印候选）")
    args = parser.parse_args()

    cfg = load_config(path=args.config, offline=args.offline)
    # FR-036 知识库空间：CLI 显式 --collection 优先于 --config JSON（LLD §1.11 优先级口径）
    if args.collection:
        cfg.collection_name = args.collection
    _init_logs(cfg)
    logger = get_logger("main", cfg.log_file_abs)
    logger.info("启动 mode=%s offline=%s", args.mode, args.offline)

    # 启动前检查（FR-026 降级链路第 8 项，LLD §1.12；v1.28.0 升级为统一校验）：
    # 在线模式密钥缺失 / 关键参数非法 → 启动即报错，避免跑到外部调用中途才失败。
    # user / cleanup-sessions 模式纯 db 操作，不依赖 API 密钥，跳过密钥校验。
    from config import ConfigError, validate_config
    need_keys = args.mode not in ("user", "cleanup-sessions") and not cfg.offline
    try:
        validate_config(cfg, require_keys=need_keys)
    except ConfigError as exc:
        sys.exit(
            f"[启动检查] {exc}\n"
            "请配置 .env 或环境变量（FR-034）；无密钥 / 断网时可加 --offline "
            "使用离线自检模式（FR-038）跑通全链路。"
        )

    # 登录态注入（FR-027，v0.4.6）：--user 解析为登录用户，chat/sessions/build 消费
    user = _login_user(cfg, args.user) if args.user else None

    if args.mode == "build":
        cmd_build(cfg, args, user)
    elif args.mode == "chat":
        cmd_chat(cfg, args.thread_id or str(uuid.uuid4()), user)
    elif args.mode == "sessions":
        cmd_sessions(cfg, args, user)
    elif args.mode == "user":
        cmd_user(cfg, args)
    elif args.mode == "cleanup-sessions":
        cmd_cleanup_sessions(cfg, args)
    elif args.mode == "experiment":
        dataset = args.dataset or str(Path(cfg.data_dir_abs) / "hallucination_dataset.json")
        cmd_experiment(cfg, dataset)
    else:
        dataset = args.dataset or str(Path(cfg.data_dir_abs) / "eval_dataset.json")
        cmd_eval(cfg, dataset)


if __name__ == "__main__":
    main()
