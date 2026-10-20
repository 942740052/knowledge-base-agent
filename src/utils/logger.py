"""日志管理（FR-037 日志管理 / FR-021 溯源审计 / FR-026 降级留痕）。

职责：控制台 + 文件双输出，统一格式（时间 / 级别 / 模块）。
设计依据：详细设计说明书 §1.7、接口设计说明书 §4.3。
所有降级事件以 WARN 级别记录（时间/模块/错误摘要），供审计与排障共用。
"""

import logging
import sys
from pathlib import Path

_FORMAT = "%(asctime)s | %(levelname)-5s | %(name)s | %(message)s"
_configured: set[str] = set()  # 已完成 handler 配置的日志名，防重复添加


def get_logger(name: str, log_file: str | None = None) -> logging.Logger:
    """获取统一格式的 Logger。

    Args:
        name: 日志名，通常传 __name__（模块名）。
        log_file: 日志文件路径；目录自动创建。None 则仅控制台输出。

    v0.4.7（FR-037 收口）：支持**补挂**文件 handler——模块级调用
    `get_logger("agent.graph")`（import 时无 log_file）只挂控制台；
    main 启动时 `_init_logs` 再带 log_file 调用同名即可补挂文件，
    按 baseFilename 幂等（同路径不重复挂）。修复此前「首次无文件、
    后续带文件调用被 _configured 短路 → 路由/降级日志只进控制台
    不落 run.log」的缺口。
    """
    logger = logging.getLogger(name)
    if name not in _configured:
        logger.setLevel(logging.INFO)
        logger.propagate = False

        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(console)
        _configured.add(name)

    if log_file:
        already = any(
            isinstance(h, logging.FileHandler)
            and Path(h.baseFilename) == Path(log_file).resolve()
            for h in logger.handlers
        )
        if not already:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(file_handler)
    return logger
