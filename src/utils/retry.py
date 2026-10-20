"""外部调用容错（FR-026 降级策略，第三阶段落实重试基础件）。

设计依据：详细设计说明书 §1.7 / 接口设计说明书 §4.1。
- 429 / 5xx / 网络错误：指数退避重试 ≤ 2 次（2s / 4s）
- 4xx（除 429）：业务错误不重试，直抛由调用方降级
- 重试用尽仍失败：抛出，调用方按接口设计说明书 §4.2 降级（留痕 WARN 日志）
"""

import time
from functools import wraps
from typing import Any, Callable, TypeVar

from utils.logger import get_logger

T = TypeVar("T")
# 统一 get_logger（v0.4.7，FR-037）：_init_logs 补挂文件 handler 后
# 重试降级 WARN 落 logs/run.log 可追踪（原生 getLogger 只进控制台）
logger = get_logger("utils.retry")


class RetryableError(Exception):
    """可重试错误（429 / 5xx / 网络超时）。"""


def with_retry(
    fn: Callable[..., T],
    retries: int = 2,
    backoff: tuple[float, float] = (2, 4),
) -> Callable[..., T]:
    """给函数包一层退避重试。

    Args:
        fn: 要包裹的函数（通常是 LLM / embedding 的调用 lambda）。
        retries: 最大重试次数（不含首次）。
        backoff: 每次重试前的等待秒数。
    """

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> T:
        attempt = 0
        while True:
            try:
                return fn(*args, **kwargs)
            except Exception as e:  # noqa: BLE001 —— 是否可重试逐类判定
                if not _is_retryable(e) or attempt >= retries:
                    raise
                wait = backoff[min(attempt, len(backoff) - 1)]
                logger.warning(
                    "外部调用失败（%s），第 %d 次重试（等待 %.0fs）",
                    type(e).__name__, attempt + 1, wait,
                )
                time.sleep(wait)
                attempt += 1

    return wrapper


def _is_retryable(e: Exception) -> bool:
    """按接口设计说明书 §4.1 判定：429 / 5xx / 网络错误才重试。"""
    name = type(e).__name__.lower()
    msg = str(e).lower()
    if isinstance(e, RetryableError):
        return True
    # 网络类错误（requests/openai 客户端的超时、连接失败）
    if "timeout" in name or "connection" in name or "network" in name:
        return True
    # 限流与服务器错误：httpx/http 标准异常名 + 状态码特征
    if "429" in msg or "rate limit" in msg:
        return True
    if any(code in msg for code in ("500", "502", "503", "504", "internal server")):
        return True
    # 其余 4xx（鉴权失败、参数错误等）不重试
    return False
