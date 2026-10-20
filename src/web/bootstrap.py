"""Web 表示层共享基础设施（FR-030~033，v0.5.0，LLD §1.10）。

职责：配置加载 / 应用初始化 / 登录态 / 页面守卫 / Trae 主题注入 /
图缓存 / 流式问答工具 / 引用角标渲染。页面脚本据此复用，避免重复。
"""

import re
import sys
from pathlib import Path

# 保证从任意工作目录 / Streamlit 页面脚本运行都能 import src 顶层模块
# （auth / db / config / agent 等）。bootstrap.py 位于 src/web/，其父的父即 src/。
SRC = Path(__file__).resolve().parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from config import load_config as _config_load_config  # noqa: E402
from db import init_db  # noqa: E402

# Trae 智能绿（前端 UI 方案-demo-trae.html 设计令牌）
TRAE_GREEN = "#00D68F"
_MONO = '"Cascadia Code", "JetBrains Mono", Consolas, "Courier New", monospace'

# Trae 风格 CSS：聚焦本应用自定义内容（引用角标 / 引用卡），应用级主题由
# .streamlit/config.toml 承担（避免对 Streamlit 原生 chrome 做脆弱覆写）。
_TRAE_CSS = f"""
<style>
.cite {{
  font-family: {_MONO};
  font-size: 0.78em;
  color: {TRAE_GREEN};
  font-weight: 600;
  vertical-align: 1px;
}}
.cite a {{
  color: {TRAE_GREEN};
  text-decoration: none;
  border-bottom: 1px dotted {TRAE_GREEN};
  padding: 0 1px;
}}
.cite a:hover {{ background: rgba(0, 214, 143, .14); }}
.refcard {{
  border: 1px solid rgba(255, 255, 255, .08);
  border-left: 3px solid {TRAE_GREEN};
  border-radius: 8px;
  padding: 10px 14px;
  margin: 6px 0;
  background: rgba(0, 214, 143, .05);
}}
.refcard .n {{
  display: inline-flex; align-items: center; justify-content: center;
  width: 17px; height: 17px; border-radius: 4px; margin-right: 8px;
  background: {TRAE_GREEN}; color: #052018; font-size: .7em; font-weight: 700;
  font-family: {_MONO};
}}
.refcard .src {{ font-weight: 600; }}
.refcard .loc {{ color: #9AA1A8; font-family: {_MONO}; font-size: .85em; }}
</style>
"""


def load_config():
    """Web 配置加载（测试注入点，LLD §1.10）。

    密钥齐 → 在线（deepseek + 硅基流动）；缺任一密钥 → 自动降级离线
    （FR-038 自检可跑，与 CLI 缺密钥引导语义一致）。AppTest 通过 monkeypatch
    覆盖本函数注入「离线 + 临时 db/chroma」cfg，隔离项目真实数据。
    """
    online = _config_load_config(offline=False)
    if online.deepseek_api_key and online.siliconflow_api_key:
        return online
    return _config_load_config(offline=True)


def inject_theme() -> None:
    """注入 Trae 风格 CSS（LLD §1.10）。"""
    st.markdown(_TRAE_CSS, unsafe_allow_html=True)


def ensure_app():
    """幂等初始化：建表 + 配置缓存 + 主题注入；返回 cfg（LLD §1.10）。"""
    if "app_cfg" not in st.session_state:
        st.session_state["app_cfg"] = load_config()
    cfg = st.session_state["app_cfg"]
    init_db(cfg.db_path_abs)
    inject_theme()
    return cfg


def current_user():
    """当前登录用户（None = 未登录）。"""
    return st.session_state.get("user")


def switch_or_stop(page: str) -> None:
    """容错跳页（经验仓库 StreamlitAppTest 三坑之坑 2）：正常跳页，
    AppTest/单页直跑无 navigation 注册表时兜底 stop。"""
    try:
        st.switch_page(page)
    except Exception:
        st.stop()


def require_login():
    """登录守卫：未登录跳登录页，已登录返回 user。"""
    user = current_user()
    if user is None:
        switch_or_stop("login")
    return user


def require_admin(user) -> bool:
    """权限守卫（FR-028）：upload/delete/config 仅 admin。"""
    from auth import has_permission
    return has_permission(user, "upload")


def get_graph(cfg, user):
    """图缓存（LLD §1.10）：按 user.id 键缓存，避免每次提问重建 BM25/collection。"""
    key = f"graph_{user['id'] if user else 'anon'}"
    if key not in st.session_state:
        from agent.graph import build_graph
        st.session_state[key] = build_graph(cfg, user)
    return st.session_state[key]


def clear_graph_cache() -> None:
    """文档增删后清 graph 缓存（BM25 语料重建，向量通道实时可见）。"""
    for key in [k for k in st.session_state if k.startswith("graph_")]:
        del st.session_state[key]


def stream_answer(graph, question, thread_id):
    """双通道流式（LLD §1.10）：messages 取流式增量、values 取终态。

    Returns:
        (gen, final)：gen 为文本增量生成器（供手动消费），final 为 dict
        （消费完 gen 后写入终态：route / answer / context 等）。
    """
    final: dict = {}
    invoke_cfg = {"configurable": {"thread_id": thread_id}}

    def gen():
        from langchain_core.messages import AIMessageChunk
        for mode_key, payload in graph.stream(
            {"question": question}, invoke_cfg, stream_mode=["messages", "values"]
        ):
            if mode_key == "messages":
                chunk, _ = payload
                if isinstance(chunk, AIMessageChunk) and chunk.content:
                    yield chunk.content
            else:
                final.clear()
                final.update(payload)

    return gen(), final


def citeify(answer: str) -> str:
    """把 [n] 转为可点击 Trae 绿角标（FR-032 引用跳转，锚点 #ref-n）。"""
    return re.sub(
        r"\[(\d+)\]",
        r'<sup class="cite"><a href="#ref-\1">[\1]</a></sup>',
        answer,
    )


def refcard_html(citation: dict) -> str:
    """引用卡 HTML（FR-032）：source # section + 锚点 id=ref-n。"""
    src = Path(citation.get("source", "")).name or "未知来源"
    section = citation.get("section") or "（无节标题）"
    n = citation.get("no", 0)
    return (
        f'<div class="refcard" id="ref-{n}">'
        f'<span class="n">{n}</span>'
        f'<span class="src">{src}</span>'
        f'<span class="loc"># {section}</span>'
        f'</div>'
    )
