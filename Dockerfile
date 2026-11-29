# 企业知识库 Agent 容器镜像（Kiri / Docker 兼容运行时）
# 构建上下文 = 项目根；数据种子（app.db + chroma_db）打进镜像 .seed/，
# 首次启动由 entrypoint 播种到命名卷 /varlib/kb，之后数据全部落卷。
FROM docker.m.daocloud.io/library/python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 依赖先行（利用层缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
      -i https://pypi.tuna.tsinghua.edu.cn/simple

# 代码与静态资源
COPY src ./src
COPY data ./data
COPY frontend/dist ./frontend/dist
COPY scripts ./scripts
COPY tests ./tests
COPY mcp_demo_server.py ./

# 数据种子（不直接放默认路径，默认路径是指向卷的符号链接）
COPY app.db ./.seed/app.db
COPY chroma_db ./.seed/chroma_db

# 运行目录：SQLite 与 Chroma 统一落到命名卷
COPY docker/entrypoint.sh /entrypoint.sh
RUN sed -i 's/\r$//' /entrypoint.sh \
 && chmod +x /entrypoint.sh \
 && mkdir -p /varlib/kb \
 && ln -s /varlib/kb/app.db /app/app.db \
 && ln -s /varlib/kb/chroma_db /app/chroma_db

EXPOSE 8000

ENTRYPOINT ["/entrypoint.sh"]
# 单 worker 起步（README 已知边界 #9：加 worker 前先在目标机重跑压测）
CMD ["python", "-m", "uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
