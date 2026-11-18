# video-ingest

把外部平台的视频「摄取」进来，转成本地可复用的文件与素材。

> 三层能力：**单条下载**（抖音 / B站）→ **按作者批量采集**（列作品、挑选、串行下载）→ **批量素材准备**（抽帧联系表 + 口播音频）。
> 尚未实现：视频内容的自动归类（文案 / 画面 / 人物关系）、抖音收藏夹下载、快手等其他平台。

**本项目不含任何具体视频、作者或采集日期。** 所有要操作的对象都由使用者自己提供，下文示例统一用 shell 变量表示。

## 能做什么

| 层 | 能力 | 入口 |
|---|---|---|
| 单条 | 抖音 / B站视频下载（无水印 + 音视频合并） | `scripts/ingest.py` |
| 批量 | 从任意一条已知视频反查作者，列出其作品（ID / 标题 / 时长） | `scripts/douyin_author.py` |
| 批量 | 按挑选后的 ID 串行下载 | `scripts/batch.py` |
| 分析 | 批量抽帧联系表 + 16k 单声道音频（纯本地，不联网） | `scripts/analyze.py` |

| 平台 | 支持的输入 | 取流方式 |
|---|---|---|
| 抖音 | `v.douyin.com` 短链 / 整段分享文本 / `douyin.com/video/<id>` 直链 / 纯视频 ID | 无头浏览器抓音视频两路流 |
| B站 | `b23.tv` 短链 / BV 号 / 视频页 URL | 纯 HTTP 调官方 API |

> 「按作者批量采集」目前只支持抖音；它是从**一条已知视频**反查作者主页，不是登录后的「收藏夹」下载。

## 开始前：先设好这几个变量

下面这段拷进终端，把等号右边换成你自己的目标对象。示例里没有任何真实 ID，全是占位。

```bash
SEED_VIDEO="一条该作者的已知视频：链接 / 整段分享文本 / 纯视频 ID"
SEC_UID=""                        # 可选：已知作者 sec_uid 时填，可跳过视频页反查
BILI_VIDEO="B站视频 BV 号 / b23.tv 短链 / 视频页 URL"
VIDEO_IDS="ID1,ID2,ID3"          # 逗号分隔，从 author_posts.json 里按你的方向挑
INGEST_DATE="$(date +%F)"        # 也可直接写 "YYYY-MM-DD"；断点续跑沿用上次那天
```

| 变量 | 是什么 | 从哪来 | 你要换成 |
|---|---|---|---|
| `SEED_VIDEO` | 反查作者的起点，一条已知视频 | 你自己在抖音看到的那条 | 你的目标作者任意一条视频 |
| `SEC_UID` | 作者标识（可选） | 作者主页 `douyin.com/user/<SEC_UID>` | 你要采集的作者 |
| `BILI_VIDEO` | 单条 B站下载的输入 | 你自己在 B站看到的那个视频 | 你要下的 B站视频 |
| `VIDEO_IDS` | 要下载的视频 ID 清单 | `drafts/author_posts.json` 的 `posts[].id` | 你筛出来要下的那些 ID |
| `INGEST_DATE` | 产物目录日期 | 开始采集那天 | 你自己那次采集的日期 |

> 变量只在当前 shell 生效，换终端要重设。`ID1,ID2,ID3` 是占位写法，不是真实 ID；`--only` 和 `--ids` 都吃逗号分隔串。

## 用户怎么用

### 方式一：手动跑脚本

```bash
# 1. 装依赖（详见下方「依赖与安装」）
pip install playwright imageio-ffmpeg requests
python -m playwright install chromium

# 2. 单条下载（脚本自动识别平台）
python scripts/ingest.py "$SEED_VIDEO"
python scripts/ingest.py "$BILI_VIDEO"

# 3. 按作者批量：列作品 → 挑着下 → 抽帧提音频
python scripts/douyin_author.py "$SEED_VIDEO"          # 或 --sec-uid "$SEC_UID"
python scripts/batch.py --from drafts/author_posts.json --only "$VIDEO_IDS"
python scripts/analyze.py --date "$INGEST_DATE"
```

`ingest.py` 接受 App「复制链接」得到的**整段分享文本**（含口令尾巴也没关系）、短链、BV 号或视频页 URL。

产物落点（`downloads/` 与 `drafts/` 都不进版本管理）：

| 路径 | 内容 |
|---|---|
| `downloads/<入库日期>/<视频ID>.mp4` | 原片，按日期分目录 |
| `drafts/author_posts.json` | 作者作品清单（含 ID / 标题 / 时长） |
| `drafts/batch_result.json` | 下载汇总（ok / skipped / failed） |
| `drafts/analysis/<视频ID>/contact_*.jpg` + `audio.wav` | 分析素材：画面联系表 + 口播音频 |

### 方式二：作为 skill 装进 AI 工具（推荐）

把这个仓库作为 skill 装进你的 AI 工具（WorkBuddy / codex / 豆包 / deepseek harness 等）。之后你只需对 AI 说一句「下载这个抖音视频」或「把这个作者的相关视频都拉下来」，AI 会按 `SKILL.md` 的指引自动跑对应脚本。

安装依赖前，AI 会先问你要装到**默认位置**还是**指定路径**（详见 `SKILL.md` 的「安装引导」一节）。

### 可选参数

```bash
python scripts/ingest.py "$SEED_VIDEO" --cookie "你的Cookie"     # 需登录才能看的视频
python scripts/ingest.py "$SEED_VIDEO" --headed                   # 显示浏览器窗口（调试用）
python scripts/ingest.py "$SEED_VIDEO" --date "$INGEST_DATE"      # 指定入库日期（断点续跑用）

python scripts/douyin_author.py "$SEED_VIDEO" --scroll 5 --out drafts/author_posts.json
python scripts/douyin_author.py --sec-uid "$SEC_UID"
python scripts/batch.py --from drafts/author_posts.json --date "$INGEST_DATE"
python scripts/analyze.py --date "$INGEST_DATE" --step 3 --tile 4x5
```

> `batch.py` 与 `ingest.py` 的 `--date` 会自动对齐；手动断点续跑时记得沿用上次那天的日期，否则会去当天的目录里找。

## 反爬纪律（批量下载必须遵守）

1. **串行，不并发**；
2. 每条之间**随机停 4–9 秒**；
3. 任一条失败**立即停止整批**，不重试、不换 UA、不换 IP；
4. 已存在的 mp4 **直接跳过**（幂等，支持断点续跑）；
5. 出现验证码 / 风控**立即停**，隔一段时间再人工决定，不让脚本自动重试。

这套做法来自一次实测批量采集（串行执行、未触发风控），固化在 `scripts/batch.py` 文件头，别图快改掉。

## 依赖与安装

- Python 3.13+
- `playwright` + chromium 内核（无头浏览器，抓取音视频流）
- `imageio-ffmpeg`（完整版 ffmpeg，合并音视频 / 抽帧）
- `requests`（HTTP 下载与短链解析）

```bash
pip install playwright imageio-ffmpeg requests
python -m playwright install chromium
```

> 安装位置的引导（默认 or 指定路径）见 `SKILL.md`。

## 目录结构

```
video-ingest/
├── SKILL.md                 # skill 定义（供 AI 工具加载）
├── README.md                # 本文件
├── scripts/
│   ├── ingest.py            # 平台无关入口：识别平台 + 分派 + 下载 + 合并
│   ├── douyin.py            # 抖音 resolver
│   ├── bilibili.py          # B站 resolver
│   ├── douyin_author.py     # 抖音作者作品列表（平台专属，与下载解耦）
│   ├── batch.py             # 串行批量下载编排层
│   └── analyze.py           # 阶段二 · 素材准备层（抽帧 + 提音频）
├── downloads/               # 下载产物，按日期分子目录（不提交）
└── drafts/                  # 探查脚本、清单 JSON、分析素材（不提交）
```

## 技术要点（排错）

1. **平台识别**：入口按域名/特征判断平台 —— 抖音认 `v.douyin.com` / `douyin.com`，B站认 `b23.tv` / `bilibili.com` / `BV 号` / `av 号`，分派到对应 resolver。
2. **抖音音视频分离**：web 端把音视频分成两个独立流（URL 末尾 `/media-vide` / `/media-audi`），脚本两路都抓下来再合并，所以带声音。免登录（自动算 a_bogus），只有部分需登录视频才要 `--cookie`。
3. **视频流 URL 无扩展名**：认「域名 `douyinvod` + content-type `video/mp4`」，不能靠扩展名判断。
4. **Playwright 自带 ffmpeg 是阉割版**：只支持 webm/matroska，读不了 mp4，合并必须用完整版（`imageio-ffmpeg`）。
5. **B站 DASH 流**：`playurl` API 的 `fnval=16` 返回 DASH 流（视频 `.m4s` + 音频 `.m4s` 分离），下载时必须带 `Referer: https://www.bilibili.com/`，否则 403；合并用 `-c copy` 流复制即可（不转码）。
6. **B站多分 P**：当前只下第 1 P（`cid` 取 `view` 返回的默认值）。
7. **作者作品列表走 XHR 拦截，不走 DOM**：从已知视频页的 JSON 响应里递归找 `sec_uid`（或直接传 `--sec-uid`），再打开 `douyin.com/user/<sec_uid>`，从 `aweme_list` 响应里收集作品并去重。DOM 里的 `/video/` 链接很少且不全，靠爬页面会漏。一次给到的是主页首屏 + 有限滚动的结果，**不等于该作者的全部作品**。
8. **Python 解释器别搞错**：若报 `ModuleNotFoundError: requests`，多半是当前 `python` 不是当初装依赖的那个解释器。用 `python -m pip show playwright` 确认两者是否同一环境，换对解释器重跑，**不要因此重装依赖**。
9. **阶段二只到素材准备**：`analyze.py` 产出联系表和 wav 供人工 / ASR 分析，「文案 / 画面 / 人物关系归类」尚未实现。

## 许可

MIT
