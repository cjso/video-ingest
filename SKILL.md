---
name: video-ingest
description: 跨平台视频采集与下载工作流。**凡是「下载视频」类请求一律先加载本技能**——用户说「下载这个视频」「把这条视频下下来」「下个视频看看」「下载抖音/B站/央视的视频」，或给出任何视频链接（分享文本、短链、BV 号、视频页直链）要你下载时，第一动作就是用本技能，不要自己写 curl / playwright / yt-dlp 抓流。也用于：列出抖音某作者的作品、按作者或选题批量下载、为已下载视频抽帧或提取口播音频、规划视频的结构化分析归类。已实现单条下载（抖音 / B站 / 央视网）、抖音作者作品列表、串行批量下载、批量素材准备。触发词：下载视频、下载这个视频、把这个视频下下来、下个视频看看、下载抖音视频、下载B站视频、抖音去水印、B站视频下载、这个作者的其他视频、列作品、批量下载、抽帧、提取音频、video ingest、采集视频。
---

# video-ingest —— 跨平台视频采集工作流

把外部平台的视频「摄取」进来，转成本地可用的文件与素材，并逐步扩展为结构化分析。

## 当前能力

| 能力 | 状态 | 入口 |
|---|---|---|
| 抖音单条下载（短链 / 分享文本 / 视频页直链，无水印 + 音视频合并） | ✅ 已跑通 | `scripts/ingest.py` |
| B站单条下载（b23.tv / BV 号 / 视频页 URL） | ✅ 已跑通 | `scripts/ingest.py` |
| 抖音作者作品列表（从一条已知视频反查，或直接给 sec_uid） | ✅ 已跑通 | `scripts/douyin_author.py` |
| 按挑选结果串行批量下载 | ✅ 已跑通 | `scripts/batch.py` |
| 批量素材准备（抽帧联系表 + 16k 单声道 wav，纯本地） | ✅ 已跑通 | `scripts/analyze.py` |
| 视频内容自动归类（文案 / 画面 / 人物关系） | ⏳ 阶段二待定 | — |
| 抖音收藏夹下载、快手等其他平台 | ⏳ 待定 | — |

两条边界，别对外说错：
- `douyin_author.py` 是「按作者列公开作品」，**不是登录后的收藏夹下载**；返回的是主页首屏 + 有限滚动，**不等于该作者的全部作品**。
- 阶段二目前**只到素材准备层**，`analyze.py` 不做归类、不写字幕、不做人物关系识别。

---

## 操作对象：全部由使用者提供（AI 必读）

**本项目不含任何具体视频、作者、采集日期；也不要把某次实操的对象写进示例、注释或提交。** 这是通用 skill，别人拿到后要换的是自己的目标对象。

执行前先确定这几个变量（含义与写法见 README「开始前：先设好这几个变量」）：

| 变量 | 是什么 | 从哪来 |
|---|---|---|
| `SEED_VIDEO` | 反查作者的起点：一条已知视频的链接 / 分享文本 / 纯视频 ID | 使用者手上目标作者的任意一条视频 |
| `SEC_UID` | 作者标识（可选，直接指定时跳过视频页反查） | 作者主页 `douyin.com/user/<SEC_UID>` |
| `VIDEO_IDS` | 要下载的视频 ID，逗号分隔 | `drafts/author_posts.json` 的 `posts[].id` 里按方向筛出来 |
| `INGEST_DATE` | 入库日期 `YYYY-MM-DD` | 开始采集那天；断点续跑沿用上次 |
| `BILI_VIDEO` | 单条 B站下载的输入 | 使用者自己看到的 B站视频 |

**AI 执行时：先向用户要这些值，或从本次会话里用户给出的链接 / 清单里取；绝不在命令里填演示用的 ID、日期、作者名，也不要沿用上次采集留下的清单去对新作者操作。** 文档和脚本文件头统一用这些变量名，凡是写进仓库的示例一律是占位符。

## 项目位置

本项目位于 `$WB_SPACE/video-ingest`。命令都在该项目目录下跑：

```bash
cd "$WB_SPACE/video-ingest" && python scripts/ingest.py "$SEED_VIDEO"
```

产物落 `downloads/<入库日期>/`，临时清单与分析素材落 `drafts/`（两者都不进版本管理）。

### ⚠️ 解释器：直接用 `python` 就行，不要自己判断该用哪个

`ingest.py` 入口有**运行时自检**（`_ensure_runtime`）：当前解释器缺 `playwright` / `imageio-ffmpeg` 时，
会自动扫描候选解释器（`VIDEO_INGEST_PYTHON` → `~/.workbuddy/binaries/python/envs/*` → 系统 venv/conda），
找到能用的那个就**自己重新执行一次**，参数原样透传。

所以：

- ✅ **照常写 `python scripts/ingest.py`**，它会自己切到对的环境（会打一行 `[runtime] 当前 python 缺依赖，改用：…`）
- ❌ **不要**因为撞到 `ModuleNotFoundError: playwright` 就去 `pip install` —— 那会装到错的环境里，
  既解决不了问题、又污染环境，还白等几分钟。**这个坑已经踩过两次，别再踩第三次。**
- ❌ 也**不要**手工去猜/去 `ls` 找解释器路径，脚本自己会找。
- 真的全都不行时，脚本会明确报「没找到装了依赖的 python」并列出试过哪些 —— 那时才需要处理。

**硬约束：凡是「下载视频」「列某个作者的作品」「批量采集」的请求，直接走这里的脚本，不要临时另写 curl / playwright 抓流或探查脚本。** 重复造轮子容易掉音轨、漏作品，还会把一次性脚本散得到处都是。缺能力就在本项目里补模块，别在别处开新摊子。

## 产物落点：默认本地，可选公共空间

由环境变量 `VIDEO_SHARE_ROOT` 决定，**不设时行为与老版本完全一致**，代码里没有任何写死的本机路径：

| `VIDEO_SHARE_ROOT` | 落点 | 适用 |
|---|---|---|
| 没设（默认） | `<项目>/downloads/<日期>/` | 单人自用 |
| 设了 | `<VIDEO_SHARE_ROOT>/<日期>/` | 多人 / 多智能体共用的素材池 |

文件名两种模式统一规范化，自解释：

```
<PLATFORM>_<作者>_<文案摘要>_<ID后10位>.mp4
DOUYIN_<作者占位>_<文案摘要占位>_<ID占位>.mp4
BILIBILI_<作者占位>_<文案摘要占位>_<ID占位>.mp4
```

规则：去 `#话题`、去链接、花体字母 NFKC 归一到普通字母、去 emoji 与文件名非法字符、文案截 20 字、作者截 16 字。取不到作者/文案时退化为 `<平台>_<ID后10位>.mp4`，不影响下载。

幂等按「ID 后 10 位」匹配文件名（`paths.find_by_id`），所以同名重跑会跳过，`--force` 可强制重下；老命名的 `<id>.mp4` 也认。

设环境变量（Windows 用户级，一次即可）：

```powershell
[Environment]::SetEnvironmentVariable("VIDEO_SHARE_ROOT","D:\your\share","User")
```

公共空间是给人和其他智能体直接读的，所以**别把临时中间产物往里放**——中间物照旧落 `drafts/`。

## 使用方式

### 1. 单条下载（平台自动识别）

用户给整段分享文本（含口令尾巴也没关系）、短链、BV 号或视频页 URL，执行：

```bash
python scripts/ingest.py "$SEED_VIDEO"
python scripts/ingest.py "$BILI_VIDEO"
```

脚本完成：识别平台 → 分派 resolver 解析音视频流 → 下载 → ffmpeg 合并 → 输出无水印带声音 mp4 到落点目录（`downloads/<入库日期>/` 或 `$VIDEO_SHARE_ROOT/<入库日期>/`），文件名按上方命名规范生成。

平台识别：抖音认 `v.douyin.com` / `douyin.com`；B站认 `b23.tv` / `bilibili.com` / `BV 号` / `av 号`。

可选参数：`--cookie "<Cookie>"`（需登录的视频）、`--headed`（调试）、`--date "$INGEST_DATE"`（指定入库日期，断点续跑用）、`--force`（同 ID 已存在时强制重下）。

### 2. 按作者批量采集（三步，抖音）

用户说「看看这个作者的其他视频」「把他讲某类的都拉下来」时，走这条链：

```bash
# ① 从一条已知视频反查作者，列出作品
python scripts/douyin_author.py "$SEED_VIDEO"
#    已知作者标识时改用： --sec-uid "$SEC_UID"
#    → drafts/author_posts.json（sec_uid、nickname、posts: id/desc/duration）

# ② 按方向筛出 $VIDEO_IDS，再串行下载（--only 保持给定顺序）
python scripts/batch.py --from drafts/author_posts.json --only "$VIDEO_IDS"

# ③ 本地素材准备（不联网）
python scripts/analyze.py --date "$INGEST_DATE"
```

**筛选这一步由 AI 按用户给的方向做，不要一口气全下。** 长课、商单、跑题内容先排除；拿不准就报一下筛掉多少、留下多少，再动手。跨天断点续跑时，`batch.py` 要带 `--date "$INGEST_DATE"`，它会把同一个日期传给 `ingest.py`，两边目录才对得上。

### 3. 素材准备之后做什么（AI 指引）

`analyze.py` 产出 `drafts/analysis/<ID>/contact_*.jpg`（画面联系表）和 `audio.wav`（口播）。后续动作由 AI 用现有能力接：看联系表提画面信息、把 wav 送语音转写拿口播文本、再对照两者做拆解归纳。**归类模块尚未实现，不要把「拆解结果」说成脚本自动产出的。**

## 反爬纪律（执行批量下载前必读，无条件遵守）

1. **串行，不并发**；
2. 每条之间**随机停 4–9 秒**；
3. 任一条失败**立即停止整批**，不重试、不换 UA、不换 IP；
4. 已存在的 mp4 **直接跳过**（幂等，支持断点续跑）；
5. 出现验证码 / 风控**立即停**，隔一段时间再人工决定，不让脚本自动重试；
6. 分析阶段（抽帧、转写）**纯本地，不联网**。

这六条已固化在 `scripts/batch.py` 文件头与实现里，来自一次实测批量采集（串行执行、未触发风控）。**不要为了快改间隔或改成并发**；出事先停手汇报，不连续试错。

## 依赖

- Python 3.13+
- `playwright` + chromium 内核（浏览器自动化）
- `imageio-ffmpeg`（完整版 ffmpeg，合并音视频 / 抽帧）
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

> 若报 `ModuleNotFoundError: requests`，先怀疑**当前 `python` 不是当初装依赖的那个解释器**：用 `python -m pip show playwright` 确认两者是否同一环境，换对解释器重跑，**不要因此重装依赖**。

## 技术要点（排错必读）

1. **平台识别**：入口 `detect_platform` 按域名/特征判断 —— 抖音认 `v.douyin.com` / `douyin.com`，B站认 `b23.tv` / `bilibili.com` / `BV 号` / `av 号`，分派到 `douyin.py` / `bilibili.py`。
2. **抖音音视频分离**：视频流 URL 末尾 `/media-vide`、音频流 `/media-audi`，必须两路都抓再 ffmpeg 合并，否则没声音。
3. **抖音视频流 URL 无扩展名**：判定认「域名 `douyinvod` + content-type `video/mp4`」，不能靠扩展名。
4. **Playwright 自带 ffmpeg 是阉割版**：只支持 webm/matroska，读不了 mp4，合并必须用完整版（`imageio-ffmpeg`）。
5. **抖音免 Cookie**：无头浏览器自动算 a_bogus；只有部分需登录视频才要 `--cookie`。
6. **B站 DASH 流**：`playurl` API 加 `fnval=16` 返回 DASH 流，下载必须带 `Referer: https://www.bilibili.com/` 否则 403；合并用 `-c copy` 流复制，不转码。
7. **B站多分 P**：当前只下第 1 P（`cid` 取 `view` 返回的默认值）。
8. **作者作品列表走 XHR 拦截，不走 DOM**：先从已知视频页的 JSON 响应里递归找 `sec_uid`（或直接传 `--sec-uid`），再打开 `douyin.com/user/<sec_uid>`，从 `aweme_list` 响应里收集并去重。DOM 里的 `/video/` 链接很少且不全，爬页面会漏。
9. **主页滚动有上限**：`--scroll` 默认 3，加太多作品更全但更容易触发风控；别默认拉满。
10. **日期对齐**：`ingest.py` 默认按当天分目录；`batch.py` 会把 `--date` 透传给它，手动断点续跑必须指定同一天。

## 架构预留

- **三层解耦**：`ingest.py` 是平台无关入口，只做「识别平台 + 分派 + 下载 + 合并」；`douyin.py` / `bilibili.py` 是 resolver，统一返回 `{video_url, audio_url, title, ext}`；`douyin_author.py` 是平台专属扩展（列作品），与下载职责分开；`batch.py` 是编排层，只调 `ingest.py`，不重写抓流逻辑。
- 加新平台（快手等）只需新增一个 resolver 并在 `detect_platform` 登记，不改现有逻辑。
- 阶段二的「分析归类」作为独立模块挂进来，`analyze.py` 是它的素材准备层；后续归类逻辑另开模块，与下载、与素材准备都解耦。
