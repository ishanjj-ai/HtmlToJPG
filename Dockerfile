# 用 mcr.microsoft.com 官方 Playwright 镜像，自带 chromium + 依赖 + 中文字体
# 省去手动装系统依赖和字体的麻烦，Render/HF/本地 Docker 通用
FROM mcr.microsoft.com/playwright/python:v1.47.0-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 图片输出目录
ENV IMG_DIR=/app/imgs
RUN mkdir -p $IMG_DIR

# Render 默认注入 PORT 环境变量；HF Spaces 用 7860；本地用 8000
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
