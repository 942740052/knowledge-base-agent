"""文档管理路由（v1.1 演进，LLD §1.10.4；v1.7 知识库管理深化；v1.11 入库增强）。

文档：`GET /api/docs` 来源列表（合并 doc_meta 状态，按可见性过滤）；
`POST /api/docs` 上传入库（admin，切片双写 SQLite + 问题增强嵌入 + 后台
摘要标签）；`DELETE /api/docs/{source}` 按来源删除（admin，先撤销发布授权，
再同步清理向量 / 元数据 / 源文件）；
`POST /api/docs/reindex` 批量重新入库（admin，BackgroundTasks 后台执行）；
`GET /api/docs/{source}/chunks` 切片真身列表；`POST /api/docs/preview-split`
切分预览（v1.11，不入库）；`POST /api/docs/{source}/refresh-meta` 重新生成
摘要标签（v1.11）。

切片：`GET /api/docs/chunk` 按 (source, chunk_index) 取原文（v1.7 引用 popover）；
`PUT /api/chunks/{id}`（chunk_router）切片编辑——SQLite 更新 → 重嵌入 → Chroma
同 chroma_id 覆盖。

文件夹：`GET/POST /api/docs/folders`、`PATCH/DELETE /api/docs/folders/{id}`。
任务：`GET /api/tasks` 入库任务时间线。业务内核复用 document 模块。
"""

import hashlib
import json
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langchain_core.documents import Document
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from config import get_embedder
from db import (
    clear_doc_enrich,
    create_folder,
    create_task,
    delete_doc_meta,
    delete_folder,
    finish_task,
    folder_exists,
    get_chunk,
    get_chunks,
    get_visibility,
    init_db,
    list_doc_meta,
    list_folders,
    list_tasks,
    rename_folder,
    replace_chunks,
    set_doc_enrich,
    set_doc_folder,
    set_folder_rules,
    update_chunk_content,
    upsert_doc_meta,
)
from document.enrich import (
    augmented_vectors,
    generate_chunk_questions,
    generate_doc_enrichment,
    resolve_ingest_model,
)
from document.indexer import (
    add_documents,
    delete_by_source,
    get_chunk_by_index,
    get_collection,
    list_sources,
)
from document.loader import is_supported, load_document, resolve_source
from document.splitter import build_splitter, split_documents
from document.structured_splitter import (
    split_documents_structured,
    structured_params,
)
from document.visibility import apply_visibility, is_published, publish_on_ingest
from retrieval.hybrid import invalidate_bm25_cache
from utils.logger import get_logger

logger = get_logger("api.docs")

router = APIRouter()
# 切片编辑挂独立前缀 /api/chunks（与计划 API 设计一致，见 app.py 装配）
chunk_router = APIRouter()
# 入库任务中心挂独立前缀 /api/tasks
task_router = APIRouter()

# 切分预览（v1.11）单切片摘要长度与返回上限
PREVIEW_SNIPPET_LEN = 160
PREVIEW_MAX_CHUNKS = 50


@task_router.get("")
def tasks(user: dict = Depends(require_admin)):
    """入库任务列表（v1.7）：最近优先，含阶段时间线与失败原因。"""
    return list_tasks(get_cfg().db_path_abs)


class DeleteBody(BaseModel):
    source: str


class FolderBody(BaseModel):
    name: str
    parent_id: int | None = None
    rules: str | None = None  # v1.48.0：分类规则（逗号分隔关键词；None = 不改/新建无规则）


class ReindexBody(BaseModel):
    sources: list[str]
    kb_id: int | None = None  # v1.17：重索引目标库（None = 维持原归属/默认库）


class ChunkBody(BaseModel):
    content: str


class MoveBody(BaseModel):
    source: str
    folder_id: int | None = None


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _source_key(cfg, path: Path) -> str:
    """文件 → 索引 source 键（v1.31.0：相对 data/ 的 posix 路径）。

    与 loader.load_document(rel_base=data_dir) 的口径一致，保证 Chroma
    元数据、SQLite chunk/doc_meta、任务记录用同一个键；不在 data/ 内的
    外部路径保持绝对（不伪造相对键）。
    """
    try:
        return path.resolve().relative_to(Path(cfg.data_dir_abs).resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _parse_tags(raw) -> list[str]:
    """doc_meta.tags（JSON 字符串）→ list[str]；NULL / 损坏 → []。"""
    try:
        return json.loads(raw) if raw else []
    except (json.JSONDecodeError, TypeError):
        return []


def _visible_source_or_404(cfg, user: dict, source: str) -> None:
    """可见性闸（FR-029）：employee 仅可见已授权来源，否则按不存在处理
    （不泄露存在性，与检索口径一致）。"""
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        if source not in visible:
            raise HTTPException(404, "文档不存在")


def _chunk_rows(chunks: list[Document]) -> dict[str, list[dict]]:
    """Document 切片 → SQLite 真身行（按 source 分组，v1.7 双写用）。

    chunk_index 由 add_documents 的 _with_chunk_index 注入 metadata，
    chroma_id 与其稳定 ID 规则一致（f"{source}::{index}"）。
    v1.11.0：metadata.questions（JSON 字符串，问题增强）随行落 SQLite。
    """
    grouped: dict[str, list[dict]] = {}
    for c in chunks:
        src = c.metadata.get("source", "")
        idx = c.metadata.get("chunk_index")
        content = c.page_content
        raw_q = c.metadata.get("questions")
        try:
            questions = json.loads(raw_q) if raw_q else None
        except (json.JSONDecodeError, TypeError):
            questions = None
        grouped.setdefault(src, []).append(
            {
                "chunk_index": idx,
                "content": content,
                "section": c.metadata.get("section", ""),
                "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "chroma_id": f"{src}::{idx}",
                "questions": questions,
            }
        )
    return grouped


def _sync_chunks(cfg, chunks: list[Document]) -> None:
    """切片真身双写（v1.7）：按 source 整文档替换 SQLite chunk 表。"""
    for src, rows in _chunk_rows(chunks).items():
        replace_chunks(cfg.db_path_abs, src, rows)


def _split_and_add(cfg, source: str, stages: list, kb: dict | None = None) -> list[Document]:
    """加载 → 切分 → 向量入库（上传与重索引共用），记录阶段时间线。

    v1.11.0 问题增强（在线 + chunk_questions 开启）：为切片生成「可能的
    问题」→「原文 + 问题」联合向量化（存储内容保持原文）→ 问题随
    metadata 双写 SQLite。任何一步失败降级普通嵌入，不阻塞入库。
    """
    docs = load_document(source, rel_base=cfg.data_dir_abs)
    # v1.17.0 多知识库：kb 行非空时使用该库的 collection_name 与分块参数
    chunk_size = kb["chunk_size"] if kb else cfg.chunk_size
    chunk_overlap = kb["chunk_overlap"] if kb else cfg.chunk_overlap
    collection_name = kb["collection_name"] if kb else cfg.collection_name
    if cfg.structured_split_enabled:
        chunks = split_documents_structured(
            docs,
            target_chars=cfg.split_child_target_chars,
            max_chars=cfg.split_child_max_chars,
            overlap_chars=cfg.split_child_overlap_chars,
            min_child_chars=cfg.split_min_child_chars,
            table_as_text=cfg.split_table_as_text,
        )
    else:
        chunks = split_documents(docs, build_splitter(chunk_size, chunk_overlap))
    stages.append({"stage": "split", "at": _now(), "chunks": len(chunks),
                   "params": structured_params(cfg)})
    if kb:
        stages[-1]["kb"] = kb["name"]
    embeddings = None
    if not cfg.offline and cfg.chunk_questions:
        model = resolve_ingest_model(cfg)
        if model is not None:
            questions = generate_chunk_questions(
                chunks, model, count=max(1, min(cfg.chunk_question_count, 5))
            )
            if questions:
                embeddings = augmented_vectors(chunks, questions, get_embedder(cfg))
                if embeddings is not None:
                    for doc, qs in zip(chunks, questions):
                        # Chroma metadata 只收标量：序列化为 JSON 字符串，
                        # _chunk_rows 落 SQLite 时还原为 list
                        doc.metadata["questions"] = json.dumps(qs, ensure_ascii=False)
        stages.append({"stage": "questions", "at": _now(),
                       "enhanced": embeddings is not None})
    # v1.50.0（上线前评审修复）：入库前先删该 source 的旧向量切片——向量库
    # 为追加写，同名重传/重索引若不清理会残留过期切片并污染检索结果
    # （SQLite 侧 replace_chunks 本就幂等，仅需处理向量库）
    try:
        from document.indexer import delete_by_source
        delete_by_source(_source_key(cfg, Path(source)), collection_name,
                         cfg.persist_dir_abs, get_embedder(cfg))
    except Exception as e:  # noqa: BLE001 —— 旧库无对应 collection 时降级继续
        logger.warning("清理旧向量切片失败（降级继续）：%s", e)
    add_documents(chunks, get_embedder(cfg), collection_name, cfg.persist_dir_abs,
                  embeddings=embeddings)
    stages.append({"stage": "embed", "at": _now()})
    return chunks


def _list_sources_all(cfg) -> list[dict]:
    """跨全部启用知识库聚合文档列表（v1.17.0 多库）。

    逐库 list_sources 按 source 合并（同 source 理论上只在一个库——
    上传按 kb 归属写库；老数据在默认库）。
    """
    from db import list_kbs
    seen: dict[str, dict] = {}
    kbs = list_kbs(cfg.db_path_abs, enabled_only=True)
    names = [k["collection_name"] for k in kbs] or [cfg.collection_name]
    for coll_name in dict.fromkeys(names):  # 保序去重
        try:
            for row in list_sources(coll_name, cfg.persist_dir_abs, get_embedder(cfg)):
                seen.setdefault(row["source"], row)
        except Exception as e:  # noqa: BLE001 —— 单库不可达跳过（FR-026）
            logger.warning("知识库 collection「%s」不可达，跳过列示：%s", coll_name, e)
    return sorted(seen.values(), key=lambda r: r["source"])


def _resolve_collection_name(cfg, source: str) -> str:
    """按文档归属解析 collection（v1.17）：doc_meta.kb_id → 该库；缺失回默认。"""
    from db import get_kb
    meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
    kb = get_kb(cfg.db_path_abs, meta.get("kb_id") or 1)
    return kb["collection_name"] if kb else cfg.collection_name


def _notify_admins(cfg, title: str, body: str | None = None) -> None:
    """给全部管理员落站内通知（v1.12.0 通知中心生产方：任务收口）。"""
    try:
        from db import create_notification, list_admin_ids
        for uid in list_admin_ids(cfg.db_path_abs):
            create_notification(cfg.db_path_abs, uid, "task", title, body)
    except Exception as e:  # noqa: BLE001 —— 通知是旁路，不影响任务
        logger.warning("管理员通知落库失败（降级跳过）：%s", e)


def _enrich_doc_meta(cfg, source: str) -> None:
    """后台生成文档摘要与标签（v1.11.0，对齐 WeKnora auto_tag）。

    文本取切片真身前 4000 字（无真身的旧索引回退原文件解析）；离线 /
    无模型 / 生成失败只 WARN——摘要标签是增益数据，重索引或
    refresh-meta 可再生。
    """
    try:
        init_db(cfg.db_path_abs)  # 老库兼容：增强列幂等补齐
        rows = get_chunks(cfg.db_path_abs, source)
        text = "\n".join(r["content"] for r in rows[:8])[:4000]
        if not text.strip():
            return
        model = resolve_ingest_model(cfg)
        result = generate_doc_enrichment(text, model)
        if result is None:
            return
        ok = set_doc_enrich(cfg.db_path_abs, source,
                            result["summary"], result["tags"])
        if ok:
            logger.info("文档摘要标签生成完成：%s（%d 个标签）",
                        Path(source).name, len(result["tags"]))
    except Exception as e:  # noqa: BLE001 —— 后台增强失败不影响入库
        logger.warning("文档摘要标签生成失败（降级跳过）：%s", e)


def _reindex_one(cfg, req_source: str, task_id: int, kb: dict | None = None) -> None:
    """单文档重索引（BackgroundTasks 线程池执行，v1.7）。

    优先按 source 键解析（相对 data/ 的 posix 路径，v1.31.0；老数据为绝对
    路径），不存在时回退 data_dir/<文件名>；source 键保持不漂移。
    """
    stages = [{"stage": "load", "at": _now()}]
    path = resolve_source(req_source, cfg.data_dir_abs)
    if not path.exists():
        path = Path(cfg.data_dir_abs) / Path(req_source).name
    key = _source_key(cfg, path)
    # v1.41.0：重索引不改发布状态——沿用重索引前的可见性（老绝对路径键也认）
    was_published = is_published(cfg.db_path_abs, key) or is_published(cfg.db_path_abs, req_source)
    try:
        if not path.exists():
            raise FileNotFoundError(f"源文件不存在：{path}")
        chunks = _split_and_add(cfg, str(path), stages, kb=kb)
        _sync_chunks(cfg, chunks)
        upsert_doc_meta(cfg.db_path_abs, key, "indexed", chunk_count=len(chunks))
        apply_visibility(cfg.db_path_abs, key, was_published)
        if kb:
            from db import set_doc_kb
            set_doc_kb(cfg.db_path_abs, key, kb["id"])
        finish_task(cfg.db_path_abs, task_id, "done", stages)
        # v1.12.0：任务收口通知（管理员）
        _notify_admins(cfg, f"重索引完成：{path.name}", f"共 {len(chunks)} 个切片")
        # v1.11.0：重索引成功后同步生成摘要标签（本就在后台线程，可承受
        # 一次 LLM 调用；失败内部只 WARN，不影响任务状态）
        if not cfg.offline and cfg.doc_meta_enrich:
            _enrich_doc_meta(cfg, key)
    except Exception as e:  # noqa: BLE001 —— 后台任务失败落任务与元数据，不炸进程
        upsert_doc_meta(cfg.db_path_abs, key, "failed", error=str(e))
        finish_task(cfg.db_path_abs, task_id, "failed", stages, error=str(e))
        _notify_admins(cfg, f"重索引失败：{path.name}", str(e)[:200])


@router.get("")
def list_docs(kb_id: int | None = None, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    rows = _list_sources_all(cfg)
    if kb_id:
        # v1.17：按知识库过滤（doc_meta.kb_id，缺失视为默认库 1）
        metas0 = list_doc_meta(cfg.db_path_abs)
        rows = [r for r in rows
                if (metas0.get(r["source"]) or {}).get("kb_id") == kb_id
                or (kb_id == 1 and (metas0.get(r["source"]) or {}).get("kb_id") is None)]
    # 可见性过滤（FR-029）：admin 全量；employee 仅可见已授权来源
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        rows = [r for r in rows if r["source"] in visible]
    # 合并 doc_meta（v1.7）：入库状态 / 归属文件夹 / 失败原因；旧索引无元数据按 indexed 展示
    # v1.11.0：附带摘要标签（后台生成，未生成为 NULL → [] / None）
    metas = list_doc_meta(cfg.db_path_abs)
    for r in rows:
        m = metas.get(r["source"]) or {}
        r["status"] = m.get("status", "indexed")
        r["folder_id"] = m.get("folder_id")
        r["error"] = m.get("error")
        r["indexed_at"] = m.get("indexed_at")
        r["summary"] = m.get("summary")
        r["tags"] = _parse_tags(m.get("tags"))
    return rows


@router.post("")
def upload(file: UploadFile, background: BackgroundTasks,
           kb_id: int = Form(default=0),
           published: str | None = Form(default=None),
           user: dict = Depends(require_admin)):
    """上传入库（admin）。

    v1.41.0：入库后经统一发布点写授权——默认发布到员工共享池
    （published 缺省 = 跟随 data/visibility-policy.json），管理员可显式
    `published=false` 暂不公开。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：chunk.questions / doc_meta.summary 等列幂等补齐
    from db import get_kb, set_doc_kb
    kb = None
    if kb_id:
        kb = get_kb(cfg.db_path_abs, kb_id)
        if kb is None or not kb.get("enabled"):
            raise HTTPException(400, "目标知识库不存在或已停用")
    name = Path(file.filename or "").name or "unnamed"
    # v1.50.0（上线前评审修复）：上传大小上限 50MB——file.read() 全量进内存，
    # 不设限会被超大文件拖垮服务
    if (file.size or 0) > 50 * 1024 * 1024:
        raise HTTPException(400, "文件过大（上限 50MB）")
    # 阶段3 生产化（上传安全）：扩展名白名单 + 魔数校验（防伪装扩展名上传）
    data = file.file.read()
    ext = Path(name).suffix.lower()
    if ext not in {".pdf", ".md", ".docx", ".txt"}:
        raise HTTPException(400, "不支持的文件类型：仅允许 pdf / md / docx / txt")
    if ext == ".pdf":
        content_ok = data[:4] == b"%PDF"
    elif ext == ".docx":
        content_ok = data[:4] == b"PK\x03\x04"  # docx 实为 zip 包
    else:  # md / txt：须为可解码 UTF-8 文本
        try:
            data.decode("utf-8")
            content_ok = True
        except UnicodeDecodeError:
            content_ok = False
    if not content_ok:
        raise HTTPException(400, "文件内容校验失败：内容与扩展名不符或已损坏")
    dest = Path(cfg.data_dir_abs) / name
    dest.write_bytes(data)
    key = _source_key(cfg, dest)  # v1.31.0：全局统一相对 data/ 的 source 键
    task_id = create_task(cfg.db_path_abs, key, "upload")
    stages = [{"stage": "load", "at": _now()}]
    try:
        chunks = _split_and_add(cfg, str(dest), stages, kb=kb)
        _sync_chunks(cfg, chunks)
        upsert_doc_meta(cfg.db_path_abs, key, "indexed", chunk_count=len(chunks))
        # v1.48.0：入库后按文件夹规则自动归类（未命中保持未分类，不阻塞）
        try:
            _auto_classify_source(cfg, key)
        except Exception as e:  # noqa: BLE001
            logger.warning("上传自动归类失败（降级跳过）：%s", e)
        if kb:
            set_doc_kb(cfg.db_path_abs, key, kb["id"])
        finish_task(cfg.db_path_abs, task_id, "done", stages)
        # v1.12.0：任务收口通知（管理员）
        _notify_admins(cfg, f"文档入库完成：{name}", f"共 {len(chunks)} 个切片")
    except Exception as e:
        upsert_doc_meta(cfg.db_path_abs, key, "failed", error=str(e))
        finish_task(cfg.db_path_abs, task_id, "failed", stages, error=str(e))
        _notify_admins(cfg, f"文档入库失败：{name}", str(e)[:200])
        raise
    # v1.11.0：摘要标签后台生成（不阻塞上传响应；TestClient 同步执行
    # BackgroundTasks，响应返回时已收口）
    if not cfg.offline and cfg.doc_meta_enrich:
        background.add_task(_enrich_doc_meta, cfg, key)
    # v1.41.0 统一发布点：默认发布到员工共享池（published=false 为显式草稿）
    flag = None if published is None else published.strip().lower() not in ("false", "0", "no", "off")
    visible = publish_on_ingest(cfg.db_path_abs, key, cfg.data_dir_abs, flag)
    return {"added": len(chunks), "chunks": len(chunks), "visible": visible}


@router.post("/preview-split")
async def preview_split(file: UploadFile, user: dict = Depends(require_admin)):
    """切分预览（v1.11.0，对齐 WeKnora chunker/preview）：上传前看切分效果。

    用当前 chunk_size/overlap 实际切分但**不入库、不向量化、不落任何
    存储**（临时目录用毕即删）；返回切片数与每切片节标题 + 前 160 字
    摘要（最多 50 片，超出部分只计数）。
    """
    cfg = get_cfg()
    name = Path(file.filename or "").name or "unnamed"
    if not is_supported(name):
        raise HTTPException(400, "不支持的文档格式（支持：.md/.txt/.pdf/.docx）")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / name
        tmp.write_bytes(await file.read())
        try:
            docs = load_document(str(tmp))
            if cfg.structured_split_enabled:
                chunks = split_documents_structured(
                    docs,
                    target_chars=cfg.split_child_target_chars,
                    max_chars=cfg.split_child_max_chars,
                    overlap_chars=cfg.split_child_overlap_chars,
                    min_child_chars=cfg.split_min_child_chars,
                    table_as_text=cfg.split_table_as_text,
                )
            else:
                chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
        except Exception as e:
            raise HTTPException(400, f"文档解析失败：{e}") from e
    return {
        "count": len(chunks),
        "params": {
            "chunk_size": cfg.chunk_size,
            "chunk_overlap": cfg.chunk_overlap,
            "question_enhanced": bool(not cfg.offline and cfg.chunk_questions),
            **structured_params(cfg),
        },
        "chunks": [
            {
                "chunk_index": c.metadata.get("chunk_index", i),
                "section": c.metadata.get("section", ""),
                "preview": c.page_content[:PREVIEW_SNIPPET_LEN],
            }
            for i, c in enumerate(chunks[:PREVIEW_MAX_CHUNKS])
        ],
        "truncated": len(chunks) > PREVIEW_MAX_CHUNKS,
    }


@router.post("/{source:path}/refresh-meta")
def refresh_meta(source: str, user: dict = Depends(require_admin)):
    """重新生成文档摘要标签（v1.11.0）：同步执行，模型可用即出结果。

    离线模式无对话模型 → 400；doc_meta 无此行（CLI 老文档未重索引）→ 404。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：doc_meta.summary/tags 幂等补齐
    if cfg.offline:
        raise HTTPException(400, "离线模式不支持摘要标签生成")
    metas = list_doc_meta(cfg.db_path_abs)
    if source not in metas:
        raise HTTPException(404, "文档元数据不存在（请先重新入库）")
    clear_doc_enrich(cfg.db_path_abs, source)
    _enrich_doc_meta(cfg, source)
    meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
    return {
        "summary": meta.get("summary"),
        "tags": _parse_tags(meta.get("tags")),
    }


@router.post("/reindex")
def reindex(body: ReindexBody, background: BackgroundTasks,
            user: dict = Depends(require_admin)):
    """批量重新入库（v1.7）：BackgroundTasks 逐文档后台执行，立即返回任务数。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容（v1.11 增强列幂等补齐）
    from db import get_kb as _get_kb
    kb = None
    if body.kb_id:
        kb = _get_kb(cfg.db_path_abs, body.kb_id)
        if kb is None or not kb.get("enabled"):
            raise HTTPException(400, "目标知识库不存在或已停用")
    task_ids = []
    for src in body.sources:
        tid = create_task(cfg.db_path_abs, src, "reindex")
        background.add_task(_reindex_one, cfg, src, tid, kb)
        task_ids.append(tid)
    return {"queued": len(task_ids), "task_ids": task_ids}


@router.get("/folders")
def folders(user: dict = Depends(get_current_user)):
    return list_folders(get_cfg().db_path_abs)


@router.post("/folders")
def add_folder(body: FolderBody, user: dict = Depends(require_admin)):
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "文件夹名不能为空")
    rules = (body.rules or "").strip() or None  # v1.48.0
    return create_folder(get_cfg().db_path_abs, name, body.parent_id, rules=rules)


@router.patch("/folders/{folder_id}")
def patch_folder(folder_id: int, body: FolderBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    if not rename_folder(cfg.db_path_abs, folder_id, body.name):
        raise HTTPException(404, "文件夹不存在或名称为空")
    # v1.48.0：rules 传 None = 保持不变；显式字符串（含空串）= 更新/清除规则
    if body.rules is not None:
        set_folder_rules(cfg.db_path_abs, folder_id, body.rules.strip() or None)
    return {"updated": True}


@router.delete("/folders/{folder_id}")
def remove_folder(folder_id: int, user: dict = Depends(require_admin)):
    if not delete_folder(get_cfg().db_path_abs, folder_id):
        raise HTTPException(404, "文件夹不存在")
    return {"deleted": True}


def _folder_rules_list(rules: str | None) -> list[str]:
    """folder.rules（逗号/中文逗号分隔关键词）→ 去空关键词列表。"""
    return [k.strip() for k in (rules or "").replace("，", ",").split(",") if k.strip()]


def _auto_classify_source(cfg, source: str, rule_folders: list[dict],
                          meta: dict | None = None) -> dict | None:
    """单文档按规则自动归类（v1.48.0）：命中首个规则文件夹即落位。

    匹配域 = 完整路径 + 文件名 + 摘要 + 标签（大小写不敏感的包含匹配）；
    v1.48.0 补：hay 加入完整 source 路径——历史文档（tests/fixtures、
    经验仓库子目录等）靠路径段命中规则关键词（如 'sop-workflow'）；
    未命中或已归类返回 None。
    """
    if meta is None:
        meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
    if meta.get("folder_id"):
        return None
    name = Path(source).name
    hay = " ".join([
        source.replace("\\", "/"),
        name,
        meta.get("summary") or "",
        " ".join(_parse_tags(meta.get("tags"))),
    ]).lower()
    for f in rule_folders:
        kws = _folder_rules_list(f.get("rules"))
        if kws and any(k.lower() in hay for k in kws):
            if set_doc_folder(cfg.db_path_abs, source, f["id"]):
                return {"source": source, "name": name, "folder_id": f["id"],
                        "folder_name": f["name"]}
            return None
    return None


@router.post("/auto-classify")
def auto_classify(user: dict = Depends(require_admin)):
    """一键按规则归类（v1.48.0）：未分类文档逐个匹配文件夹规则关键词。

    v1.48.0 补：遍历范围从 doc_meta 扩到全量索引来源（_list_sources_all）
    ——历史入库的文档（老版本未写 doc_meta）先 upsert_doc_meta 补建
    indexed 记录再参与匹配，确保「未分类 122 篇」这类存量数据可被归类。
    匹配优先级 = 文件夹创建顺序（list_folders 排序）；已归类的文档不动。
    返回移动明细与剩余未分类数。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：folder.rules 列幂等补齐
    rule_folders = [f for f in list_folders(cfg.db_path_abs)
                    if _folder_rules_list(f.get("rules"))]
    metas = list_doc_meta(cfg.db_path_abs)
    moved: list[dict] = []
    unsorted_total = 0
    # 全量来源遍历（doc_meta 缺失的历史文档补建后再归类）
    for row in _list_sources_all(cfg):
        source = row["source"]
        meta = metas.get(source)
        if meta is None:
            upsert_doc_meta(cfg.db_path_abs, source, "indexed")
            meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
        if not meta.get("folder_id"):
            unsorted_total += 1
        got = _auto_classify_source(cfg, source, rule_folders, meta)
        if got:
            moved.append(got)
            unsorted_total -= 1
    return {"moved": moved, "classified": len(moved),
            "unsorted_before": unsorted_total + len(moved),
            "unsorted_after": unsorted_total}


@router.get("/chunk")
def chunk(source: str, chunk_index: int, user: dict = Depends(get_current_user)):
    """切片原文（v1.7）：按 (source, chunk_index) 定位，引用 popover 预览。

    旧版索引（v1.7 前入库）无 chunk_index 元数据 → 404，前端提示重新入库。
    """
    cfg = get_cfg()
    _visible_source_or_404(cfg, user, source)
    got = get_chunk_by_index(
        cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg), source, chunk_index
    )
    if got is None:
        raise HTTPException(404, "切片不存在或为旧版索引，请重新入库")
    return got


@router.get("/{source}/detail")
def doc_detail(source: str, user: dict = Depends(get_current_user)):
    """文档详情（v1.9，知识库空间详情面板）：元数据 + 节标题清单 + 索引状态。

    可见性闸复用 `_visible_source_or_404`（员工越权按不存在 404）；
    section_titles 供前端渲染「内容节」chips。
    """
    cfg = get_cfg()
    _visible_source_or_404(cfg, user, source)
    rows = _list_sources_all(cfg)
    row = next((r for r in rows if r["source"] == source), None)
    if row is None:
        raise HTTPException(404, "文档不在索引中")
    meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
    path = resolve_source(source, cfg.data_dir_abs)
    if not path.is_file():
        fallback = Path(cfg.data_dir_abs) / path.name
        path = fallback if fallback.is_file() else path
    visible = source in set(get_visibility(cfg.db_path_abs, "employee"))
    if user["role"] != "admin":
        visible = True  # 员工只看得到已授权文档，口径统一为可见
    indexed_at = meta.get("indexed_at")
    if not indexed_at and path.is_file():  # CLI 旧文档无元数据 → 文件 mtime 兜底
        indexed_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    return {
        "source": source,
        "name": path.name,
        "ext": path.suffix.lstrip(".").lower(),
        "size": path.stat().st_size if path.is_file() else None,
        "chunks": row["chunks"],
        "section_count": len(row["sections"]),
        "section_titles": row["sections"],
        "visible": visible,
        "status": meta.get("status", "indexed"),
        "folder_id": meta.get("folder_id"),
        "indexed_at": indexed_at,
        "error": meta.get("error"),
        # v1.11.0：摘要与标签（后台生成，未生成为 None / []）
        "summary": meta.get("summary"),
        "tags": _parse_tags(meta.get("tags")),
    }


@router.get("/{source}/file")
def doc_file(source: str, user: dict = Depends(require_admin)):
    """原文下载（v1.9）：仅 `data_dir` 内文件，防任意路径读取。

    source 键通常为相对 data/ 的路径（v1.31.0，老数据为绝对路径）；
    文件已移动/删除时回退 `data_dir/<文件名>`。
    """
    cfg = get_cfg()
    path = resolve_source(source, cfg.data_dir_abs)
    if not path.is_file():
        path = Path(cfg.data_dir_abs) / path.name
    data_dir = Path(cfg.data_dir_abs).resolve()
    try:
        resolved = path.resolve()
    except OSError:
        raise HTTPException(404, "源文件不存在")
    if not resolved.is_file() or data_dir not in resolved.parents:
        raise HTTPException(404, "源文件不存在")
    return FileResponse(str(resolved), filename=resolved.name)


@router.get("/{source}/chunks")
def doc_chunks(source: str, user: dict = Depends(get_current_user)):
    """切片真身列表（v1.7）：SQLite chunk 表按序输出，供切片抽屉浏览。

    origin=legacy 表示该文档尚无切片真身（v1.7 前入库未重索引），
    前端提示「重新入库后可浏览与编辑切片」。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：chunk.questions 幂等补齐
    _visible_source_or_404(cfg, user, source)
    rows = get_chunks(cfg.db_path_abs, source)
    return {"origin": "sqlite" if rows else "legacy", "chunks": rows}


@router.delete("/{source}")
def delete(source: str, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    task_id = create_task(cfg.db_path_abs, source, "delete")
    # v1.42.1：先撤销发布授权，再删向量 / 元数据 / 源文件——doc_visibility
    # 无外键级联，反序会在中途失败时留下「文档已删、授权仍在」的孤儿行
    apply_visibility(cfg.db_path_abs, source, False)
    # v1.17：按文档归属库删向量（跨库文档不在默认 collection）
    deleted = delete_by_source(
        source, _resolve_collection_name(cfg, source),
        cfg.persist_dir_abs, get_embedder(cfg))
    delete_doc_meta(cfg.db_path_abs, source)
    # 源文件同步清理（仅 data/ 内，避免误删外部目录文件）：否则删除后
    # 残留文件会被 CLI 批量入库重新扫回，且占用磁盘（E2E 实测发现）
    try:
        src = resolve_source(source, cfg.data_dir_abs).resolve()
        data_dir = Path(cfg.data_dir_abs).resolve()
        if src.is_file() and data_dir in src.parents:
            src.unlink()
    except OSError:
        pass
    finish_task(cfg.db_path_abs, task_id, "done",
                [{"stage": "delete", "at": _now(), "chunks": deleted}])
    return {"deleted": deleted}


@router.post("/move")
def move_doc(body: MoveBody, user: dict = Depends(require_admin)):
    """文档归类（v1.7）：设置 / 清除所属文件夹（folder_id=None 移出）。

    v1.9.7：目标文件夹必须存在，否则 400——此前任意 id 都写入成功，
    库里会留下悬空 folder_id（前端显示为未归类但数据脏）。
    """
    if body.folder_id is not None and not folder_exists(
            get_cfg().db_path_abs, body.folder_id):
        raise HTTPException(400, "目标文件夹不存在")
    ok = set_doc_folder(get_cfg().db_path_abs, body.source, body.folder_id)
    if not ok:
        raise HTTPException(404, "文档不存在（请先重新入库生成元数据）")
    return {"moved": True}


# ===== 切片编辑（独立挂载 /api/chunks，见 app.py）=====


@chunk_router.put("/{chunk_id}")
def update_chunk(chunk_id: int, body: ChunkBody, user: dict = Depends(require_admin)):
    """切片编辑（v1.7）：SQLite 更新 → 重嵌入 → Chroma 同 chroma_id 覆盖。

    内容未变化时跳过重嵌入（changed=false）。
    """
    cfg = get_cfg()
    row = get_chunk(cfg.db_path_abs, chunk_id)
    if row is None:
        raise HTTPException(404, "切片不存在")
    if row["content"] == body.content:
        return {"updated": True, "changed": False}
    new_hash = hashlib.sha256(body.content.encode("utf-8")).hexdigest()
    loc = update_chunk_content(cfg.db_path_abs, chunk_id, body.content, new_hash)
    if loc is None:
        raise HTTPException(404, "切片不存在")
    collection = get_collection(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    if loc["chroma_id"]:
        collection.delete(ids=[loc["chroma_id"]])
        collection.add_documents(
            [Document(
                page_content=body.content,
                metadata={
                    "source": loc["doc_source"],
                    "section": loc["section"] or "",
                    "chunk_index": loc["chunk_index"],
                },
            )],
            ids=[loc["chroma_id"]],
        )
        invalidate_bm25_cache("update_chunk")  # v1.33.0：切片编辑后失效
    return {"updated": True, "changed": True}
