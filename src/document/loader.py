"""文档加载解析（FR-001 文档上传 / FR-002 文档加载解析）。

职责：按格式解析文档正文，支持 PDF / MD / TXT / Word（验收：4 种格式，TC-001/002）。
技术要点：TextLoader(md/txt) / PyPDFLoader(pdf) / Docx2txtLoader(docx)。
所有 Loader 均来自 langchain-community，统一产出 LangChain Document 对象
（page_content = 正文，metadata.source = 文件路径）。
"""

import fnmatch
from pathlib import Path

from langchain_core.documents import Document

# 支持格式 → Loader 映射（其余后缀视为不支持，FR-001 校验）
SUPPORTED_SUFFIXES = {".md", ".txt", ".pdf", ".docx"}


def is_supported(path: str) -> bool:
    """格式校验（FR-001）：支持的格式放行，其余提示不支持。"""
    return Path(path).suffix.lower() in SUPPORTED_SUFFIXES


def load_document(path: str, rel_base: str | None = None) -> list[Document]:
    """加载单个文档（FR-002）。

    按后缀分发 Loader：
    - .pdf → PyPDFLoader（pypdf）
    - .docx → Docx2txtLoader（docx2txt）
    - .md / .txt → TextLoader

    Args:
        rel_base: 索引元数据基准目录（v1.31.0）。传入时 metadata.source 存
            相对该目录的 posix 路径（容器 /app/data 与宿主机 data 解析同一
            逻辑路径）；不传（单文件上传/预览等外部路径）仍存绝对路径。
    Returns:
        Document 列表，metadata.source 为出处键（相对 data/ 或绝对路径）。
    Raises:
        ValueError: 格式不支持或文件不存在。
    """
    p = Path(path)
    if not p.exists():
        raise ValueError(f"文件不存在：{path}")
    suffix = p.suffix.lower()
    if not is_supported(path):
        raise ValueError(
            f"不支持的文档格式：{suffix}（支持：{'/'.join(sorted(SUPPORTED_SUFFIXES))}）"
        )

    # Loader 惰性导入：不依赖这些包的调用路径不受安装问题影响
    from langchain_community.document_loaders import (
        Docx2txtLoader,
        PyPDFLoader,
        TextLoader,
    )

    if suffix == ".pdf":
        loader = PyPDFLoader(str(p))
    elif suffix == ".docx":
        loader = Docx2txtLoader(str(p))
    else:  # .md / .txt
        loader = TextLoader(str(p), encoding="utf-8")

    docs = loader.load()
    # 统一 source 键（v1.31.0）：优先相对 data/ 的 posix 路径，出处展示与
    # FR-007 按源删除都以它为键；不在基准目录内时退回绝对路径。
    src = str(p.resolve())
    if rel_base:
        try:
            src = p.resolve().relative_to(Path(rel_base).resolve()).as_posix()
        except ValueError:
            pass
    for doc in docs:
        doc.metadata["source"] = src
    return docs


def resolve_source(source: str, data_dir: str) -> Path:
    """source 元数据 → 实际文件路径（v1.31.0）。

    新索引存相对 data/ 的 posix 路径，需拼 data_dir 才能落到文件；
    旧索引 / 外部重索引仍可能是绝对路径，原样返回。
    """
    p = Path(source)
    return p if p.is_absolute() else Path(data_dir) / p


def load_directory(data_dir: str) -> list[Document]:
    """批量加载目录（build 模式入口，FR-001）。

    递归扫描目录下全部支持格式的文档并逐个加载，非文档文件自动跳过
    （如 data/ 下的评测集 eval_dataset.json）。

    支持根目录 `.kbignore`（每行一个 glob，`#` 注释）：用于把测试夹具、
    其他知识库专用源排除在默认库之外，保证 rebuild 语料可复现。
    """
    root = Path(data_dir)
    if not root.exists():
        raise ValueError(f"数据目录不存在：{data_dir}")
    patterns = _read_kbignore(root)
    all_docs: list[Document] = []
    for fp in sorted(root.rglob("*")):
        if not (fp.is_file() and is_supported(str(fp))):
            continue
        rel = fp.relative_to(root).as_posix()
        if any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(fp.name, p) for p in patterns):
            continue
        all_docs.extend(load_document(str(fp), rel_base=str(root)))
    return all_docs


def _read_kbignore(root: Path) -> list[str]:
    """读取 `.kbignore`；不存在或为空则返回空列表（不影响既有调用）。"""
    path = root / ".kbignore"
    if not path.exists():
        return []
    patterns = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(line)
    return patterns
