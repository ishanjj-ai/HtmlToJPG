# HTML 转图片 · 插件服务（免费自托管版）

把 HTML/CSS 渲染成 PNG 图片，供**商道 / 扣子**等「填插件 URL」模式的平台调用。
**完全免费、0 境外依赖、代码归你**：Playwright 本地渲染 + Render 免费层部署 + 代码存你的 GitHub。

## 整体链路

```
你的 GitHub 仓库 ──导入──→ Render 免费层(自动构建+部署)
                              │  得到公网地址 https://xxx.onrender.com
                              ▼
商道平台 ←─填插件URL─← https://xxx.onrender.com/ai-plugin.json
            │
            └─→ 调用 POST /render → Playwright 渲染 → 返回图片地址
```

## 目录结构

```
.
├── main.py              # FastAPI 服务（渲染 + 描述文件 + 保活）
├── Dockerfile           # 用官方 Playwright 镜像，自带 chromium + 中文字体
├── requirements.txt
├── render.yaml          # Render 一键部署配置
├── .env.example         # 本地调试环境变量
└── static/
    ├── ai-plugin.json   # 插件元信息（商道抓取）
    └── openapi.yaml     # OpenAPI 3.0 接口描述（商道抓取）
```

---

## 第一步：上传到你的 GitHub

1. 登录 GitHub → 新建仓库（**私有**也可，Render 能拉私有仓库），如 `html-to-image`。
2. 把本目录所有文件推上去：
   ```bash
   cd html-to-image
   git init
   git add .
   git commit -m "HTML to image plugin service"
   git branch -M main
   git remote add origin https://github.com/你的用户名/html-to-image.git
   git push -u origin main
   ```
   > 不会用命令行？在 GitHub 网页点 **New repository → uploading an existing file**，把本目录文件拖进去即可。

---

## 第二步：部署到 Render（免费）

1. 注册/登录 https://render.com （用 GitHub 账号登录最方便）。
2. **New + → Web Service → Build and deploy from a Git repository**。
3. 选刚才那个 GitHub 仓库（首次会要求授权 Render 访问该仓库）。
4. 配置页面：
   - **Name**：`html-to-image`（这个名字会决定你的域名）
   - **Region**：`Singapore`（离国内近）
   - **Runtime**：会自动识别为 **Docker**（因为有 Dockerfile + render.yaml）
   - **Instance Type**：`Free`
   - **Environment Variables**（关键，点 *Add Environment Variable*）：
     | Key | Value |
     |-----|-------|
     | `PUBLIC_BASE_URL` | `https://html-to-image-xxxx.onrender.com`（**部署后**拿到真实域名再回来填） |
     | `ACCESS_TOKEN` | （可选）设一个随机字符串，如 `mySecret123` |
     | `KEEPALIVE` | `1`（开启自保活） |
5. 点 **Create Web Service**，等 3~5 分钟构建完成。
6. 构建完成后会得到一个域名，例如 `https://html-to-image-abcd.onrender.com`。
   - **回到第 4 步把 `PUBLIC_BASE_URL` 改成这个真实域名**，触发一次重新部署。

### 验证部署成功
浏览器打开：
```
https://html-to-image-abcd.onrender.com/health      → {"status":"ok",...}
https://html-to-image-abcd.onrender.com/ai-plugin.json  → 返回 JSON
https://html-to-image-abcd.onrender.com/docs        → FastAPI 交互文档
```
在 `/docs` 页面找到 `POST /render`，点 *Try it out*，body 填：
```json
{"html": "<div style='padding:40px;background:#667eea;color:#fff;border-radius:12px'>Hello 商道</div>", "width": 800, "device_scale": 2}
```
点 Execute，返回的 `url` 能打开看到图片就成功了。

---

## 第三步：配置 Render 免费层保活（重要）

Render 免费层 **15 分钟无流量会休眠**，下次首请求要冷启动 30~60s，商道可能超时。
两种保活方式（**都做**更稳）：

1. **内置自保活**（已默认开启）：服务后台每 10 分钟自 ping `/health`，环境变量 `KEEPALIVE=1` 即可。
2. **外部保活**（双保险）：注册 https://uptimerobot.com （免费），添加 HTTP 监控：
   - URL：`https://你的域名/health`
   - 间隔：5 分钟

---

## 第四步：在商道平台创建插件

按你的截图表单：

| 表单字段 | 填什么 |
|---------|--------|
| **插件 URL** | `https://你的域名/ai-plugin.json` |
| **Header 列表** | 如果设了 `ACCESS_TOKEN`：加 `Authorization` = `Bearer 你的token`；没设就留空 |
| **授权方式** | 没设 token → 「不需要授权」；设了 → 「Service/自定义」，按 Header 传 |

保存后商道会抓 `ai-plugin.json` 和它指向的 `openapi.yaml`，自动识别出 `POST /render` 工具及入参。

> 若商道要求直接填 OpenAPI 地址，就用 `https://你的域名/openapi.yaml`。

---

## 常见问题

**Q1：商道报「无法访问插件 URL」**
- 浏览器直接打开 `https://你的域名/ai-plugin.json`，看是否返回 JSON；
- 若超时，多半是 Render 服务在休眠/冷启动，等 1 分钟或配置保活（第三步）。

**Q2：渲染中文显示成方框 □□□**
- 本方案用的官方 Playwright 镜像已带常见中文字体，一般不会出问题；
- 若仍异常，HTML 里显式指定字体：`font-family: "Noto Sans CJK SC", "Microsoft YaHei", sans-serif`。

**Q3：复杂页面渲染失败/超时**
- 适当调大 `wait_ms`（给图片/字体加载留时间）；
- Render 免费层内存 512M，极复杂页面（大量高清图）可能 OOM，可升级 starter（约 $7/月）。

**Q4：图片会一直占用 Render 存储吗？**
- Render 免费层磁盘是临时的，重新部署会清空 `imgs/`（旧的图片 URL 会失效）。
- 长期方案：把渲染好的图传到对象存储（七牛/阿里 OSS），返回 CDN 链接。`main.py` 的 `render()` 函数最后替换存储逻辑即可。

**Q5：能不能不暴露在公网，只在内网用？**
- 可以，把代码部署到公司内网服务器（`python main.py` + nginx 反代），`PUBLIC_BASE_URL` 填内网地址即可，其余不变。

---

## 本地调试

```bash
python -m venv venv
venv\Scripts\activate                # Windows
pip install -r requirements.txt
playwright install chromium          # 本地需手动装浏览器内核（Docker 镜像里已自带）
copy .env.example .env               # Windows
# 编辑 .env：本地调试把 KEEPALIVE 设 0
python main.py                       # 访问 http://localhost:8000/docs
```

---

## 安全提醒

- 生产环境**务必设 `ACCESS_TOKEN`**，避免 `/render` 被滥用；
- `imgs/` 里的图片任何人凭 URL 可访问，敏感场景需加鉴权或时效签名；
- Render 免费层有 CPU/带宽限制，高频大量调用请升级付费层或自建。

## 成本

- GitHub 私有仓库：免费
- Render 免费层：免费（有休眠限制，配合保活可用）
- Playwright 渲染：本地完成，0 外部 API 费用
- **合计：0 元**（正式高频商用建议升级 Render starter 或自建）
