# -*- coding: utf-8 -*-
"""
HTML 转图片 - 插件服务（Playwright 本地渲染版，0 成本自托管）

供商道 / Coze 等「填插件 URL」模式的平台使用：
  - GET  /ai-plugin.json  : 插件元信息（平台抓取识别）
  - GET  /openapi.yaml    : OpenAPI 3.0 接口描述（平台抓取识别）
  - POST /render          : HTML + CSS → PNG（Playwright 渲染）
  - GET  /img/{id}.png    : 取已渲染的图片
  - GET  /health          : 健康检查（供 Render/UptimeRobot 保活）

渲染完全在本地进行，不依赖任何境外付费 API。
"""
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# ------------------------------------------------------------------ 配置
BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
IMG_DIR = Path(os.environ.get("IMG_DIR", str(BASE_DIR / "imgs")))
IMG_DIR.mkdir(parents=True, exist_ok=True)

# 对外根地址：部署后用环境变量 PUBLIC_BASE_URL 注入你的 Render 域名
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

# 简单鉴权：商道调用 /render 时在 Header 带 Authorization: Bearer <token>
# 留空 = 不校验（仅建议调试时留空）
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "")

# Playwright 浏览器启动选项（容器里必须用 --no-sandbox）
CHROMIUM_ARGS = ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"]

# ------------------------------------------------------------------ 数据模型
class RenderRequest(BaseModel):
    html: str = Field(..., description="待渲染的 HTML 片段或完整文档，必填")
    css: Optional[str] = Field(None, description="可选 CSS，注入到 <style> 中")
    width: Optional[int] = Field(None, description="视口宽度像素，默认 1024", ge=1, le=4096)
    height: Optional[int] = Field(None, description="视口高度像素，留空自适应", ge=1, le=8192)
    device_scale: Optional[float] = Field(1, description="设备缩放倍数 1~3", ge=1, le=3)
    full_page: Optional[bool] = Field(True, description="是否截取整页（高度自适应）")
    wait_ms: Optional[int] = Field(300, description="渲染前等待毫秒数，给字体/动画留时间", ge=0, le=10000)


class RenderResponse(BaseModel):
    url: str = Field(..., description="可直接访问的 PNG 图片地址")
    message: str = Field("生成成功", description="处理结果说明")


# ------------------------------------------------------------------ 服务
app = FastAPI(title="HTML 转图片插件", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _check_auth(authorization: Optional[str]) -> None:
    if not ACCESS_TOKEN:
        return
    if authorization != f"Bearer {ACCESS_TOKEN}":
        raise HTTPException(status_code=401, detail="鉴权失败，请在 Header 携带 Authorization: Bearer <token>")


@app.get("/", include_in_schema=False)
def root():
    return {"service": "HTML 转图片插件", "docs": "/docs", "health": "/health"}


@app.get("/ai-plugin.json", include_in_schema=False)
def ai_plugin():
    """插件元信息，动态注入公网地址。"""
    import json
    data = json.loads((STATIC_DIR / "ai-plugin.json").read_text(encoding="utf-8"))
    data["api"]["url"] = f"{PUBLIC_BASE_URL}/openapi.yaml"
    return JSONResponse(data)


@app.get("/openapi.yaml", include_in_schema=False, response_class=PlainTextResponse)
def openapi_yaml():
    """OpenAPI 3.0，把占位符替换为真实域名。"""
    text = (STATIC_DIR / "openapi.yaml").read_text(encoding="utf-8")
    return text.replace("{{PUBLIC_BASE_URL}}", PUBLIC_BASE_URL)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "time": int(time.time())}


@app.post("/render", response_model=RenderResponse)
def render(
    req: RenderRequest,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
):
    """HTML + CSS → PNG，用 Playwright 本地渲染。"""
    _check_auth(authorization)
    html = (req.html or "").strip()
    if not html:
        raise HTTPException(status_code=400, detail="参数 html 不能为空")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise HTTPException(status_code=500, detail="服务端未安装 playwright，请联系管理员")

    img_id = f"{uuid.uuid4().hex}.png"
    img_path = IMG_DIR / img_id
    width = req.width or 1024
    height = req.height or 800

    is_url = html.startswith(("http://", "https://"))
    is_full_doc = "<html" in html.lower() or "<body" in html.lower()
    css = req.css or ""

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=CHROMIUM_ARGS)
            context = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=req.device_scale,
            )
            page = context.new_page()
            if is_url:
                page.goto(html, wait_until="networkidle", timeout=30000)
            elif is_full_doc:
                page.set_content(html, wait_until="networkidle")
            else:
                page.set_content(
                    f"<!doctype html><html><head><meta charset='utf-8'>"
                    f"<style>*{{box-sizing:border-box;margin:0}}{css}</style></head>"
                    f"<body>{html}</body></html>",
                    wait_until="networkidle",
                )
            if req.wait_ms:
                page.wait_for_timeout(req.wait_ms)
            page.screenshot(
                path=str(img_path),
                full_page=bool(req.full_page),
                clip=None if req.full_page else {"x": 0, "y": 0, "width": width, "height": height},
            )
            context.close()
            browser.close()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"渲染失败: {e}")

    return RenderResponse(url=f"{PUBLIC_BASE_URL}/img/{img_id}", message="生成成功")


@app.get("/img/{img_id}", include_in_schema=False)
def get_img(img_id: str):
    if "/" in img_id or "\\" in img_id or ".." in img_id:
        raise HTTPException(status_code=400, detail="非法文件名")
    p = IMG_DIR / img_id
    if not p.exists():
        raise HTTPException(status_code=404, detail="图片不存在或已过期")
    return FileResponse(p, media_type="image/png", filename=img_id)


# ------------------------------------------------------------------ 免费层保活
# Render/HF 免费层会在 ~15 分钟无请求后休眠，导致商道首次调用超时。
# 起一个后台线程每 10 分钟自 ping /health，保持常驻。
# 如不需要，把环境变量 KEEPALIVE 置为 0。
def _keepalive_loop():
    interval = int(os.environ.get("KEEPALIVE_INTERVAL", "600"))  # 默认 10 分钟
    while True:
        time.sleep(interval)
        try:
            import urllib.request
            urllib.request.urlopen(f"{PUBLIC_BASE_URL}/health", timeout=15)
        except Exception:
            pass


if os.environ.get("KEEPALIVE", "1") == "1" and PUBLIC_BASE_URL != "http://localhost:8000":
    threading.Thread(target=_keepalive_loop, daemon=True).start()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
