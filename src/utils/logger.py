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
    """
    logger = logging.getLogger(name)
    if name in _configured:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter(_FORMAT))
    logger.addHandler(console)

    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(file_handler)

    _configured.add(name)
    return logger
