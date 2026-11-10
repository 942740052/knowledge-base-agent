"""app.db 增长治理维护脚本（v1.40.0，F-05）。

用途：查看库构成、执行保留策略清理、裁剪历史 LangGraph 检查点、VACUUM 回收空间。
所有操作都按「显式参数」执行，默认只打印统计，不改任何数据。

示例：
  python scripts/db_maintenance.py --stats
  python scripts/db_maintenance.py --prune-checkpoints --keep 2
  python scripts/db_maintenance.py --cleanup --days 180
  python scripts/db_maintenance.py --vacuum
  python scripts/db_maintenance.py --enable-auto-vacuum   # 一次性切换，需完整 VACUUM

注意（VACUUM 代价）：执行期间持写锁（其他写入阻塞），需要约 1× 库大小的临时
磁盘空间；建议在停机维护窗口执行。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from db import cleanup_old_records, prune_thread_checkpoints, vacuum_db  # noqa: E402


def stats(db: Path) -> None:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    page_size = conn.execute("PRAGMA page_size").fetchone()[0]
    page_count = conn.execute("PRAGMA page_count").fetchone()[0]
    freelist = conn.execute("PRAGMA freelist_count").fetchone()[0]
    print(f"db={db}  file={db.stat().st_size} B  "
          f"page_size={page_size}  page_count={page_count}  "
          f"freelist={freelist} ({freelist * page_size} B)")
    wal = Path(str(db) + "-wal")
    print(f"wal={wal.stat().st_size if wal.exists() else 0} B")
    print("\n表行数：")
    tabs = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for t in tabs:
        n = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        if n:
            print(f"  {t:<24}{n:>10}")
    if "checkpoints" in tabs:
        rows = conn.execute(
            "SELECT thread_id, COUNT(*) c FROM checkpoints "
            "GROUP BY thread_id ORDER BY c DESC LIMIT 5").fetchall()
        total = conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]
        print(f"\n检查点：{total} 行；单会话 Top5 = "
              + ", ".join(f"{t[:8]}…:{c}" for t, c in rows))
    conn.close()


def prune_all(db: Path, keep: int) -> None:
    conn = sqlite3.connect(str(db), timeout=10)
    conn.execute("PRAGMA busy_timeout=5000")
    threads = [r[0] for r in conn.execute(
        "SELECT DISTINCT thread_id FROM checkpoints")]
    conn.close()
    deleted = sum(prune_thread_checkpoints(str(db), t, keep) for t in threads)
    print(f"已处理 {len(threads)} 个会话，删除 {deleted} 个旧检查点（keep={keep}）")


def enable_auto_vacuum(db: Path) -> None:
    import time
    before = db.stat().st_size
    conn = sqlite3.connect(str(db), timeout=10)
    try:
        # 只有写进 header 的标志，必须紧跟一次整库 VACUUM 才真正生效
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        t0 = time.perf_counter()
        conn.execute("VACUUM")
        # VACUUM 结果先落 WAL，再 checkpoint 一次主库文件才会真正缩小
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        seconds = time.perf_counter() - t0
        mode = conn.execute("PRAGMA auto_vacuum").fetchone()[0]
    finally:
        conn.close()
    names = {0: "NONE", 1: "FULL", 2: "INCREMENTAL"}
    print(f"auto_vacuum={mode}（{names.get(mode, '?')}）；"
          f"VACUUM 耗时 {seconds:.2f} s，文件 {before} → {db.stat().st_size} B")
    print("注意：INCREMENTAL 模式下需显式执行 PRAGMA incremental_vacuum 才会"
          "回收空闲页；不做定时触发就不会自动缩文件")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "app.db"))
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--cleanup", action="store_true")
    ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--max-rows", type=int, default=0)
    ap.add_argument("--batch", type=int, default=500)
    ap.add_argument("--prune-checkpoints", action="store_true")
    ap.add_argument("--keep", type=int, default=2)
    ap.add_argument("--vacuum", action="store_true")
    ap.add_argument("--enable-auto-vacuum", action="store_true")
    args = ap.parse_args()

    db = Path(args.db)
    if not db.exists():
        raise SystemExit(f"库不存在：{db}")

    if args.stats or not any((args.cleanup, args.prune_checkpoints,
                              args.vacuum, args.enable_auto_vacuum)):
        stats(db)
    if args.prune_checkpoints:
        prune_all(db, args.keep)
    if args.cleanup:
        print("清理结果：", cleanup_old_records(
            str(db), days=args.days, max_rows=args.max_rows, batch=args.batch))
    if args.enable_auto_vacuum:
        enable_auto_vacuum(db)
    if args.vacuum:
        print("VACUUM：", vacuum_db(str(db)))


if __name__ == "__main__":
    main()
