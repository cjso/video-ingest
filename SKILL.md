---
name: video-ingest
description: 跨平台视频采集与下载工作流。当用户需要下载抖音或 B站视频（分享链接、短链、BV 号或收藏夹）、解析视频地址、或规划视频的结构化分析归类时使用。当前已实现抖音与 B站分享视频的无水印下载（含音视频合并）。触发词：下载抖音视频、下载B站视频、抖音去水印、B站视频下载、下载这个视频、video ingest、采集视频。
---

# video-ingest —— 跨平台视频采集工作流

把外部平台的视频「摄取」进来，转成本地可用的文件，并逐步扩展为结构化分析。

## 当前能力（阶段一）

| 能力 | 状态 |
|---|---|
| 抖音分享视频下载（无水印 + 音视频合并） | ✅ 已跑通 |
| B站视频下载（b23.tv / BV 号 / 视频页 URL，无水印 + 音视频合并） | ✅ 已跑通 |
| 抖音收藏夹下载 | ⏳ 规划中 |

## 规划中（阶段二，待定）

下载视频的结构化分析归类：视频文案、对白、画面、故事情节、风景信息、动作信息、人物关系等。

## 规划中（平台扩展，待定）

快手 等其他平台。

---

## 项目位置

本项目位于 `$WB_SPACE/video-ingest`（本机即 `E:\workbuddy_space\video-ingest`）。命令都在该项目目录下跑：

```bash
cd "$WB_SPACE/video-ingest" && python scripts/ingest.py "抖音/B站分享文本、短链或 BV 号"
```

产物落 `downloads/<入库日期>/`。**凡是「下载视频」的请求，直接走这里，不要临时另写 curl / playwright 抓流**（重复造轮子，且容易掉音轨）。

## 使用方式

### 下载视频（抖音 / B站 通用，入口自动识别平台）

用户给一段「手机 App 分享的文本」（含短链和口令尾巴）或直接给短链 / BV 号 / 视频页 URL，执行：

```bash
python scripts/ingest.py "用户给的整段分享文本或短链"
```

脚本自动完成：识别平台 → 分派到对应 resolver 解析音视频流 → 下载 → ffmpeg 合并 → 输出无水印带声音 mp4 到 `downloads/<入库日期>/`（如 `downloads/2026-11-15/`，按日期分目录便于查找）。

平台识别规则：
- 抖音：`v.douyin.com` 短链 → 无头浏览器抓音视频两路流
- B站：`b23.tv` / `bilibili.com` / `BV 号` / `av 号` → 纯 HTTP 调官方 API

可选参数：
- `--cookie "<Cookie>"`：遇到需登录才能看的视频时带上，提高成功率
- `--headed`：显示浏览器窗口（调试用）

## 依赖

- Python 3.13+
- `playwright` + chromium 内核（浏览器自动化）
- `imageio-ffmpeg`（完整版 ffmpeg，合并音视频）
- `requests`（HTTP 下载与短链解析）

## 安装引导（供 AI 执行，必读）

执行安装前，**先询问用户工具安装位置**，不要闷头默认装：

> 需要安装以下依赖：`playwright`（含 chromium 内核）、`imageio-ffmpeg`、`requests`。
> 你希望装到默认位置，还是指定路径？

- **用户选「默认」**：直接执行
  ```bash
  pip install playwright imageio-ffmpeg requests
  python -m playwright install chromium
  ```
- **用户选「指定路径」**：按用户给的目录安装，浏览器内核用环境变量指定落点，例如：
  ```bash
  pip install playwright imageio-ffmpeg requests --target <用户指定目录>
  PLAYWRIGHT_BROWSERS_PATH=<用户指定目录> python -m playwright install chromium
  ```
  并把 `PLAYWRIGHT_BROWSERS_PATH` 持久化到该用户的 shell 配置，确保后续运行能找到内核。

安装完成后，跑一次冒烟验证（下载一个测试视频）再交付。

## 技术要点（排错必读）

1. **平台识别**：入口 `detect_platform` 按域名/特征判断 —— 抖音认 `v.douyin.com`，B站认 `b23.tv` / `bilibili.com` / `BV 号` / `av 号`，分派到 `douyin.py` / `bilibili.py`。
2. **抖音音视频分离**：web 端视频流 URL 末尾是 `/media-vide`，音频流是 `/media-audi`，必须两路都抓再 ffmpeg 合并，否则没声音。
3. **抖音视频流 URL 无扩展名**：真正视频本体 URL 是纯路径（无 `.mp4`），判定认「域名 `douyinvod` + content-type `video/mp4`」，不能靠扩展名。
4. **Playwright 自带 ffmpeg 是阉割版**：只支持 webm/matroska，读不了 mp4，合并必须用完整版（`imageio-ffmpeg`）。
5. **抖音免 Cookie**：无头浏览器自动算 a_bogus；只有部分需登录视频才要 `--cookie`。
6. **B站 DASH 流**：`playurl` API 加 `fnval=16` 返回 DASH 流（视频 `.m4s` + 音频 `.m4s` 分离），下载必须带 `Referer: https://www.bilibili.com/` 否则 403；合并用 `-c copy` 流复制，不转码。
7. **B站多分 P**：当前只下第 1 P（`cid` 取 `view` 返回的默认值）。分 P 视频后续可按需扩展（`playurl` 传对应 `cid`）。

## 架构预留

- `scripts/ingest.py` 是平台无关入口，只做「识别平台 + 分派 + 下载 + 合并」；每个平台一个 resolver（`douyin.py` / `bilibili.py`），统一返回 `{video_url, audio_url, title, ext}`。加新平台（快手等）只需新增一个 resolver 并在 `detect_platform` 登记，不改现有逻辑。
- 阶段二的「分析归类」将作为独立模块挂进来，与「下载」解耦。
