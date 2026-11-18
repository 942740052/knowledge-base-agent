#!/bin/sh
# 首次启动播种：把镜像内 .seed/ 的 app.db + chroma_db 拷入命名卷（成套迁移，缺一不可）。
# 之后重启/升级镜像不会覆盖卷内数据。
set -e

mkdir -p /varlib/kb

if [ ! -f /varlib/kb/app.db ]; then
    echo "[entrypoint] 检测到空数据卷，播种 app.db + chroma_db ..."
    cp /app/.seed/app.db /varlib/kb/app.db
    cp -r /app/.seed/chroma_db /varlib/kb/chroma_db
    echo "[entrypoint] 播种完成"
else
    echo "[entrypoint] 数据卷已有 app.db，跳过播种"
fi

exec "$@"
