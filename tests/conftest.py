"""pytest 公共夹具：src 路径注册 + 离线测试环境。

测试均走 FR-038 离线自检（假 embedding / 假模型），不依赖外部 API，
与测试用例说明书 TC-016 的离线验证口径一致。
"""

import os
import sys
from pathlib import Path

# v1.28.0：测试统一走离线自检，显式声明「允许离线启动」，
# 以免启动期配置校验（缺密钥即失败）误伤离线用例。
os.environ.setdefault("KB_ALLOW_OFFLINE", "1")

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from config import load_config  # noqa: E402


@pytest.fixture()
def offline_cfg(tmp_path):
    """离线配置：chroma 库 / sqlite 均指向临时目录，测试互相隔离。"""
    cfg = load_config(offline=True)
    cfg.persist_dir = str(tmp_path / "chroma_db")
    cfg.db_path = str(tmp_path / "app.db")
    cfg.log_file = str(tmp_path / "logs" / "run.log")
    return cfg


@pytest.fixture(scope="session")
def sample_data_dir(tmp_path_factory):
    """演示知识库目录：复制项目 data/ 下的样例文档。"""
    src = Path(SRC).parent / "data"
    target = tmp_path_factory.mktemp("data")
    for fp in src.glob("*.md"):
        (target / fp.name).write_text(fp.read_text(encoding="utf-8"), encoding="utf-8")
    return str(target)
