"""联网来源洁净（v1.20.4）。

背景（D3 真实取证）：Tavily 会把错误页当作正常结果返回——
`url=https://www.fao.org/faostat/en`、`title="404 Error Page"`、
`score=0.98557`，且该 URL 的 HTTP 状态是 200（软 404，重定向到 `/faostat/en/`）。
web_search 此前把 Tavily 结果原样拼进提示词，模型据此写出 `[1]` 引用，
前端引用卡指向错误页。一个「可溯源」功能指向不存在的页面，比没有引用更伤。

本模块只做「来源可用性」过滤，不改检索相关性：
1) 域名黑名单（config.web_source_blocked_domains，逗号分隔，支持子域）；
2) 错误页特征（标题优先、正文前缀兜底；排除教程类标题防误杀）；
3) 可选在线状态校验（默认关闭，理由见 config 注释；任何异常一律放行）；
4) 同 URL 去重（Tavily 偶发重复返回同一篇）。

过滤发生在提示词组装之前，因此保留结果的编号是连续的，
正文 `[n]` ↔ web_sources 序号 ↔ 引用卡三者不会错位。
"""

import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# 全部候选被过滤时的统一文案：web_node 据此降级为「无来源说明」，
# 不生成没有可核对依据的答案。
WEB_NO_SOURCE_MESSAGE = (
    "联网检索未返回可核验的来源：候选结果均被判定为失效页或错误页，已全部过滤。"
)

# 全部候选被过滤时给用户的答复：降级为「无来源说明」，不生成没有可核对
# 依据的结论（口径见 v1.20.4 交接 §48）。
WEB_NO_SOURCE_ANSWER = (
    "联网检索到的候选来源均为失效页或错误页，已全部过滤；"
    "未找到可核对的来源，因此不给出结论。建议换个问法，或稍后重试。"
)

# 明确的错误页特征（标题）。刻意不匹配裸「404」，避免把
# 《深入理解 HTTP 404》这类教程文章当错误页。
_ERROR_TITLE_RE = re.compile(
    r"(404\s*(error|not\s*found|page)?|410\s*gone|page\s+not\s+found|"
    r"error\s+page|"
    r"页面不存在|页面未找到|找不到(该)?页面|网页不存在|访问的页面不存在|"
    r"错误页|页面走丢|エラーページ)",
    re.IGNORECASE,
)
# 教程/科普类标题即使含 404 也不应被当成错误页
_TUTORIAL_HINTS = re.compile(
    r"(教程|详解|原理|指南|排查|如何处理|状态码|how\s+to|guide|tutorial|"
    r"explain|troubleshoot|understand)",
    re.IGNORECASE,
)
# 正文兜底：仅看前 200 字符，且要求完整错误短语
_ERROR_CONTENT_RE = re.compile(
    r"(404\s+not\s+found|page\s+not\s+found|页面不存在|页面未找到|找不到该页面)",
    re.IGNORECASE,
)

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def _host(url: str) -> str:
    try:
        return (urllib.parse.urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def is_blocked_domain(url: str, blocked_domains: str) -> bool:
    """域名黑名单匹配（逗号分隔；`example.com` 同时匹配其子域）。"""
    domains = [d.strip().lower().lstrip(".") for d in (blocked_domains or "").split(",")]
    domains = [d for d in domains if d]
    if not domains:
        return False
    host = _host(url)
    if not host:
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


_STRONG_ERROR_RE = re.compile(
    r"(not\s*found|gone|页面不存在|页面未找到|找不到(该)?页面|网页不存在|"
    r"访问的页面不存在|错误页|页面走丢)",
    re.IGNORECASE,
)


def looks_like_error_page(title: str, content: str = "") -> bool:
    """错误页特征识别（标题优先，正文前缀兜底）。

    仅命中裸数字（如「Section 404 of ...」）不判死，要求强错误短语，
    或标题很短（错误页标题通常很短，如「404 Error Page」）。
    """
    t = (title or "").strip()
    if (t and _ERROR_TITLE_RE.search(t) and not _TUTORIAL_HINTS.search(t)
            and (_STRONG_ERROR_RE.search(t) or re.match(
                r"[\W_]*(404|410|error|页面|网页|访问)", t, re.IGNORECASE))):
        return True
    head = (content or "")[:200]
    return bool(head and _ERROR_CONTENT_RE.search(head)
                and not _TUTORIAL_HINTS.search(head[:80]))


def check_url_status(url: str, timeout: float = 2.0) -> int | None:
    """探测 URL 状态码；无法判定返回 None（调用方一律放行）。

    HEAD 被 405/501 拒绝时回退 GET。403/超时等「不等于页面不存在」的结果
    不返回具体死链判定，避免反爬把有效来源误杀（实测 Yahoo 403、
    维基百科超时）。
    """
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": _UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return int(getattr(resp, "status", 200))
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (405, 501):
                continue
            return int(e.code)
        except Exception:  # noqa: BLE001 —— 超时/网络不可达 → 无法判定
            return None
    return None


def _parse_codes(raw: str) -> set[int]:
    codes: set[int] = set()
    for part in (raw or "").split(","):
        try:
            codes.add(int(part.strip()))
        except (TypeError, ValueError):
            continue
    return codes


def filter_web_results(
    results: list[dict],
    *,
    blocked_domains: str = "",
    check_urls: bool = False,
    timeout: float = 2.0,
    workers: int = 6,
    dead_status_codes: str = "404,410,500,502,503,504",
    status_lookup=None,
) -> tuple[list[dict], list[tuple[str, str]]]:
    """过滤不可用来源。

    Args:
        results: Tavily results（含 url/title/content）。
        blocked_domains: 逗号分隔域名黑名单（config）。
        check_urls: 是否做在线状态校验（默认关，见 config 注释）。
        dead_status_codes: 判定为死链的状态码集合（可配置）。
        status_lookup: 状态探测函数（测试注入，默认 check_url_status）。
    Returns:
        (kept, rejected)；rejected 为 [(url, reason)]，供日志留痕。
    """
    kept: list[dict] = []
    rejected: list[tuple[str, str]] = []
    seen: set[str] = set()
    candidates: list[dict] = []

    for r in results or []:
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            rejected.append((url, "invalid_url"))
            continue
        if is_blocked_domain(url, blocked_domains):
            rejected.append((url, "blocked_domain"))
            continue
        if looks_like_error_page(r.get("title") or "", r.get("content") or ""):
            rejected.append((url, "error_page"))
            continue
        key = url.lower()
        if key in seen:
            rejected.append((url, "duplicate"))
            continue
        seen.add(key)
        candidates.append(r)

    if not check_urls or not candidates:
        return candidates, rejected

    lookup = status_lookup or check_url_status
    dead = _parse_codes(dead_status_codes)
    with ThreadPoolExecutor(max_workers=max(1, int(workers))) as ex:
        statuses = list(ex.map(lambda item: lookup(item["url"], timeout), candidates))
    for r, status in zip(candidates, statuses):
        if status in dead:
            rejected.append((r["url"], f"http_{status}"))
        else:
            kept.append(r)
    return kept, rejected
