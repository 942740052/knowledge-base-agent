"""v1.51.0 — 接入层 nginx 网关回归测试（全离线：仅解析配置文件，不启容器、不联网）。

覆盖点：
1. docker/nginx.conf 网关职责齐备：限流两级、SSE 免缓冲、转发头、反代目标、日志/探活
2. docker-compose.yml 双服务编排：gateway 8080 对外、app 仅内网、nginx.conf 挂载
3. Dockerfile 透传真实客户端 IP（--proxy-headers）
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------- docker/nginx.conf ----------

def test_gateway_sse_location_no_buffering():
    """SSE 端点 /api/chat 必须免缓冲 + 拉长读超时，否则流式回答被 nginx 缓冲成整块。"""
    conf = _read("docker/nginx.conf")
    m = re.search(r"location\s*=\s*/api/chat\s*\{(.*?)\n        \}", conf, re.S)
    assert m, "nginx.conf 缺少 /api/chat 专用 location"
    body = m.group(1)
    assert "proxy_buffering off" in body
    assert "proxy_cache off" in body
    assert "proxy_read_timeout 300s" in body
    assert "proxy_http_version 1.1" in body
    assert 'proxy_set_header Connection ""' in body


def test_gateway_two_level_rate_limit():
    """两级限流区：auth（登录/注册，防爆破）+ api（常规接口），超限 429。"""
    conf = _read("docker/nginx.conf")
    assert "limit_req_zone" in conf
    assert re.search(r"zone=auth:\d+m\s+rate=5r/m", conf)
    assert re.search(r"zone=api:\d+m\s+rate=20r/s", conf)
    assert "limit_req_status 429" in conf
    assert "location = /api/auth/login" in conf and "zone=auth" in conf
    assert "location = /api/auth/register" in conf and "zone=auth" in conf


def test_gateway_upstream_and_forward_headers():
    """反代目标为 compose 服务名 app:8000，转发头四件套齐备。"""
    conf = _read("docker/nginx.conf")
    assert "server app:8000" in conf
    for header in ("X-Real-IP", "X-Forwarded-For", "X-Forwarded-Proto"):
        assert f"proxy_set_header {header}" in conf
    assert "proxy_set_header Host" in conf


def test_gateway_baseline_hardening():
    """基础安全与运维项：隐藏版本、上传体积、gzip、访问日志、独立探活端点。"""
    conf = _read("docker/nginx.conf")
    assert "server_tokens off" in conf
    assert "client_max_body_size 50m" in conf
    assert "gzip on" in conf
    assert "access_log" in conf and "error_log" in conf
    assert "location = /nginx-health" in conf
    # TLS 终结位保留（注释即可，上云时启用）
    assert "listen 443 ssl" in conf


# ---------- docker-compose.yml ----------

def test_compose_two_services():
    """双服务编排：app + gateway，gateway 才是唯一对外入口（8080）。"""
    compose = _read("docker-compose.yml")
    assert "app:" in compose and "gateway:" in compose
    # gateway 对宿主暴露 8080，且用的是 nginx 镜像
    assert re.search(r'"8080:80"', compose)
    assert "nginx" in compose
    # app 不直接对宿主暴露 8000（ports 里不允许出现 8000）
    assert re.search(r"ports:[\s\S]*?8000", compose) is None
    # app 健康检查用 python 标准库（slim 镜像无 curl）
    assert "/api/health" in compose and "python" in compose


def test_compose_mounts_nginx_conf():
    """nginx.conf 以只读方式挂进网关容器。"""
    compose = _read("docker-compose.yml")
    assert "./docker/nginx.conf:/etc/nginx/nginx.conf:ro" in compose


# ---------- Dockerfile ----------

def test_dockerfile_forwards_client_ip():
    """uvicorn 须启用 --proxy-headers，否则应用层拿到的是网关容器 IP 而非真实客户端。"""
    dockerfile = _read("Dockerfile")
    assert "--proxy-headers" in dockerfile
    assert "--forwarded-allow-ips" in dockerfile
