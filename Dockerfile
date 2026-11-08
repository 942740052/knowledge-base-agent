# 企业知识库 Agent —— 后端镜像（v1.31.0）
# 安全约定：镜像内不含任何密钥；密钥在 docker compose 运行时通过环境变量注入。
FROM python:3.11-slim

ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 系统依赖：chromadb / onnxruntime 运行期需要的 libgomp 等
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt -i "${PIP_INDEX_URL}"

COPY src ./src
COPY data ./data

# 运行期目录（compose 会挂载宿主数据；此处保证目录存在）
RUN mkdir -p logs chroma_db

EXPOSE 8000

# 启动即做配置校验（src/api/app.py lifespan → validate_config）
CMD ["uvicorn", "api.app:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
