# video-ingest

把外部平台的视频「摄取」进来，转成本地可用的文件。

> 目前支持**抖音**和 **B站**分享视频下载。收藏夹下载、结构化分析、快手等其他平台后续再补充。

## 这个 skill 能做什么

**下载抖音 / B站视频（无水印 + 带声音）。**

你只要把 App 里「复制链接」得到的那段文字贴过来，脚本会自动识别平台、下载出带声音的 mp4 文件。

| 平台 | 支持的输入 | 取流方式 |
|---|---|---|
| 抖音 | `v.douyin.com` 短链 / 整段分享文本 | 无头浏览器抓音视频两路流 |
| B站 | `b23.tv` 短链 / BV 号 / 视频页 URL | 纯 HTTP 调官方 API |

> 后续会扩展：抖音收藏夹下载、下载视频的结构化分析归类（文案/对白/画面/人物关系等）、以及快手等其他平台。

## 用户怎么用

### 方式一：手动跑脚本

```bash
# 1. 装依赖（详见下方「依赖与安装」）
pip install playwright imageio-ffmpeg requests
python -m playwright install chromium

# 2. 下载视频（抖音 / B站 通用，脚本自动识别平台）
python scripts/ingest.py "复制打开抖音，看看... https://v.douyin.com/xxxx/ ..."
python scripts/ingest.py "BV17x411w7KC"              # B站 BV 号
python scripts/ingest.py "https://b23.tv/xxxx"       # B站短链
```

第 2 步贴进去的，可以是 App「复制链接」得到的**整段分享文本**（含口令尾巴也没关系），也可以是短链、BV 号或视频页 URL。脚本会自动识别平台。

下载好的视频输出到 `downloads/<入库日期>/` 目录（按日期分目录，如 `downloads/2026-11-15/`）。

### 方式二：作为 skill 装进 AI 工具（推荐）

把这个仓库作为 skill 装进你的 AI 工具（WorkBuddy / codex / 豆包 / deepseek harness 等）。之后你只需对 AI 说一句「下载这个抖音视频」，AI 会按 `SKILL.md` 的指引自动装依赖、跑脚本、下载视频。

安装依赖前，AI 会先问你要装到**默认位置**还是**指定路径**（详见 `SKILL.md` 的「安装引导」一节）。

### 可选参数

```bash
python scripts/ingest.py "链接" --cookie "你的Cookie"   # 遇到需登录才能看的视频时带上
python scripts/ingest.py "链接" --headed               # 显示浏览器窗口（调试用）
```

## 依赖与安装

- Python 3.13+
- `playwright` + chromium 内核（无头浏览器，抓取音视频流）
- `imageio-ffmpeg`（完整版 ffmpeg，合并音视频）
- `requests`（HTTP 下载与短链解析）

```bash
pip install playwright imageio-ffmpeg requests
python -m playwright install chromium
```

> 安装位置的引导（默认 or 指定路径）见 `SKILL.md`。

## 目录结构

```
video-ingest/
├── SKILL.md          # skill 定义（供 AI 工具加载）
├── README.md         # 本文件
├── scripts/
│   ├── ingest.py     # 入口（平台分派 + 下载 + 合并）
│   ├── douyin.py     # 抖音 resolver
│   └── bilibili.py   # B站 resolver
└── downloads/        # 下载产物，按日期分子目录（不提交）
```

## 技术要点（排错）

1. **平台识别**：入口按域名/特征判断平台 —— 抖音认 `v.douyin.com`，B站认 `b23.tv` / `bilibili.com` / `BV 号` / `av 号`，分派到对应 resolver。
2. **抖音音视频分离**：web 端把音视频分成两个独立流（URL 末尾 `/media-vide` / `/media-audi`），脚本两路都抓下来再合并，所以带声音。免登录（自动算 a_bogus），只有部分需登录视频才要 `--cookie`。
3. **B站 DASH 流**：`playurl` API 的 `fnval=16` 返回 DASH 流（视频 `.m4s` + 音频 `.m4s` 分离），下载时必须带 `Referer: https://www.bilibili.com/`，否则 403；合并用 `-c copy` 流复制即可（不转码）。

## 许可

MIT
