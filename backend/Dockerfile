# syntax=docker/dockerfile:1
#
# 单镜像部署：阶段 1 构建 Vue 前端；阶段 2 运行 FastAPI 并由后端托管前端 dist
# （与项目既有 `FRONTEND_DIST` 单端口方案一致：只暴露 8000 一个端口，无需 CORS）。
# 构建上下文是仓库根目录：
#   docker build -f backend/Dockerfile -t kgqa-web:latest .

# ---- 阶段 1：构建前端 ----
FROM node:22-alpine AS frontend-build
WORKDIR /build
COPY frontend-vue/package.json frontend-vue/package-lock.json ./
RUN npm ci
COPY frontend-vue/ ./
RUN npm run build

# ---- 阶段 2：后端运行时 ----
FROM python:3.12-slim AS backend
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./
COPY --from=frontend-build /build/dist /app/frontend_dist

# 非 root 运行；数据目录提前建好并授权（Compose 挂载卷后沿用该用户）
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /app/logs /app/backup \
    && chown -R appuser:appuser /app
USER appuser

# 默认路径全部指向容器内数据目录（Compose 以命名卷挂载 /app/data、/app/backup、/app/logs）
ENV FRONTEND_DIST=/app/frontend_dist \
    SQLITE_DB_PATH=/app/data/app.db \
    UPLOAD_DIR=/app/data/uploads \
    BACKUP_DIR=/app/backup \
    LOG_DIR=/app/logs \
    LOG_TO_FILE=1

EXPOSE 8000

# 存活检查走 /health（不查库，避免图库慢时误判容器不健康）
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"]

# --proxy-headers：让 FastAPI 在反向代理/内网穿透后能读到真实客户端 IP
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
