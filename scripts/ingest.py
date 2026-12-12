# -*- coding: utf-8 -*-
"""
video-ingest —— 跨平台视频采集工作流（入口）

识别输入属于哪个平台，分派到对应 resolver 拿到 {video_url, audio_url, title, ext}，
再统一执行「下载 + ffmpeg 合并」，输出到 downloads/。

已支持平台：
  - 抖音（douyin）  ：v.douyin.com 短链 / 整段分享文本 / douyin.com/video/<id> 视频页直链
  - B站（bilibili） ：b23.tv 短链 / BV 号 / 视频页 URL，纯 HTTP 调官方 API
  - 央视网（cctv）  ：tv.cctv.com 视频页 URL，纯 HTTP 取 HLS 流，ffmpeg 拉流

用法：
    python ingest.py "手机分享文本或链接" [--cookie "..."] [--headed] [--date YYYY-MM-DD]
"""
import os
import re
import sys
import subprocess
from datetime import date


def _ensure_runtime():
    """解释器自检：依赖装在哪个 python，就用哪个 python 跑本脚本。

    背景：WorkBuddy 默认 `python`（binaries/python/versions/x.y）通常**没有**装
    playwright / imageio-ffmpeg，依赖往往在 `binaries/python/envs/default` 里。
    没有这段自检的话，每次都会先撞 ModuleNotFoundError，然后被误当成"缺依赖"去
    pip install —— 装到错的环境里，既没解决问题又污染环境。

    做法：先在本解释器试 import，缺了就按候选列表找一个能 import 的，用它重新
    执行本脚本（参数原样透传），退出码透传。都用不了才报错并提示装依赖。
    """
    if os.environ.get("VIDEO_INGEST_REEXEC") == "1":
        return  # 已经是重入的那一次，别再跳，避免死循环
    try:
        import playwright  # noqa: F401
        import imageio_ffmpeg  # noqa: F401
        return  # 当前解释器就够用
    except ImportError:
        pass

    from glob import glob
    home = os.path.expanduser("~")
    cands = []
    # ① 显式指定优先
    for env in ("VIDEO_INGEST_PYTHON", "WB_PYTHON"):
        if os.environ.get(env):
            cands.append(os.environ[env])
    # ② WorkBuddy 自带 python 的 default 环境（最常见落点）
    cands += sorted(glob(os.path.join(home, ".workbuddy", "binaries", "python", "envs", "*", "Scripts", "python.exe")))
    cands += sorted(glob(os.path.join(home, ".workbuddy", "binaries", "python", "envs", "*", "bin", "python")))
    # ③ 系统里其它装了 playwright 的 python（venv / conda）
    for root in ("%LOCALAPPDATA%\\Programs\\Python", "%USERPROFILE%\\anaconda3", "%USERPROFILE%\\miniconda3"):
        cands += sorted(glob(os.path.expandvars(os.path.join(root, "*", "python.exe"))))

    seen, tried = set(), []
    for exe in cands:
        key = os.path.normcase(os.path.abspath(exe))
        if key in seen or not os.path.isfile(exe):
            continue
        seen.add(key)
        probe = subprocess.run(
            [exe, "-c", "import playwright, imageio_ffmpeg"],
            capture_output=True,
        )
        if probe.returncode == 0:
            print(f"[runtime] 当前 python 缺依赖，改用：{exe}", flush=True)
            env = dict(os.environ, VIDEO_INGEST_REEXEC="1")
            sys.exit(subprocess.run([exe, os.path.abspath(__file__)] + sys.argv[1:], env=env).returncode)
        tried.append(exe)

    sys.stderr.write(
        "❌ 没找到装了 playwright + imageio-ffmpeg 的 python。\n"
        "   已试过：\n" + "".join(f"     - {t}\n" for t in tried) +
        "   解决：给能用的解释器装依赖，或用环境变量 VIDEO_INGEST_PYTHON 指定解释器路径。\n"
        "   ⚠️ 别在当前 python 上直接 pip install —— 那不是这个项目用的环境。\n"
    )
    sys.exit(2)


_ensure_runtime()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def find_ffmpeg() -> str:
    """找完整版 ffmpeg：优先 imageio_ffmpeg 自带的（支持 mp4），其次系统 PATH。"""
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.exists(p):
            return p
    except Exception:
        pass
    return "ffmpeg"


FFMPEG = find_ffmpeg()


def detect_platform(raw: str) -> str:
    """判断输入属于哪个平台，返回 'douyin' / 'bilibili' / 'cctv'。"""
    if re.search(r"v\.douyin\.com|iesdouyin\.com|douyin\.com", raw):
        return "douyin"
    if re.search(r"b23\.tv|bilibili\.com|\bBV[0-9A-Za-z]{10}\b|\bav\d+\b", raw, re.IGNORECASE):
        return "bilibili"
    if re.search(r"cctv\.com|cntv\.cn", raw, re.IGNORECASE):
        return "cctv"
    raise ValueError(
        "识别不出平台。目前支持：抖音（v.douyin.com 短链 / douyin.com/video/<id> 直链）、"
        "B站（b23.tv / BV 号 / 视频页 URL）、央视网（tv.cctv.com 视频页 URL）"
    )


def download_hls(url: str, path: str, referer: str = "https://tv.cctv.com/"):
    """用 ffmpeg 拉 HLS 流（m3u8 + ts 分片）并封装成 mp4。"""
    cmd = [
        FFMPEG, "-y",
        "-headers", f"User-Agent: {UA}\r\nReferer: {referer}\r\n",
        "-i", url,
        "-c", "copy",
        "-bsf:a", "aac_adtstoasc",
        path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(path):
        raise RuntimeError(f"ffmpeg 拉流失败：{r.stderr[-500:]}")


def download(url: str, path: str, referer: str = "https://www.douyin.com/"):
    """流式下载。B站流需要 Referer 才能下载，默认给抖音的，B站 resolver 结果里会带。"""
    import requests
    h = {
        "User-Agent": UA,
        "Referer": referer,
        "Range": "bytes=0-",
    }
    r = requests.get(url, headers=h, stream=True, timeout=60)
    r.raise_for_status()
    with open(path, "wb") as f:
        for chunk in r.iter_content(chunk_size=1024 * 256):
            f.write(chunk)


def merge_av(video_path: str, audio_path: str, out_path: str):
    """用 ffmpeg 把纯视频和纯音频合并。"""
    cmd = [
        FFMPEG, "-y",
        "-i", video_path,
        "-i", audio_path,
        "-c", "copy",
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 合并失败：{r.stderr[-500:]}")


def main():
    args = [a for a in sys.argv[1:]]
    cookie = None
    headed = False
    raw = None
    save_date = None
    force = False

    i = 0
    while i < len(args):
        a = args[i]
        if a == "--cookie":
            cookie = args[i + 1]
            i += 2
        elif a == "--headed":
            headed = True
            i += 1
        elif a == "--date":
            save_date = args[i + 1]
            i += 2
        elif a == "--force":
            force = True
            i += 1
        else:
            raw = a
            i += 1

    if not raw:
        print("用法：python ingest.py \"<分享文本或链接>\" [--cookie \"...\"] [--headed] "
              "[--date YYYY-MM-DD] [--force]")
        sys.exit(1)

    platform = detect_platform(raw)
    print(f"识别平台：{platform}")

    if platform == "douyin":
        import douyin
        info = douyin.resolve(raw, cookie=cookie, headed=headed)
        referer = "https://www.douyin.com/"
    elif platform == "cctv":
        import cctv
        info = cctv.resolve(raw, cookie=cookie, headed=headed)
        referer = "https://tv.cctv.com/"
    else:  # bilibili
        import bilibili
        info = bilibili.resolve(raw, cookie=cookie, headed=headed)
        referer = "https://www.bilibili.com/"

    # 公共空间：<VIDEO_SHARE_ROOT>/<入库日期>/，--date 供批量/断点续跑对齐目录
    save_dir = paths.day_dir(save_date)
    vid = str(info.get("id") or info.get("title") or "video")
    video_url = info["video_url"]
    audio_url = info.get("audio_url")

    # 幂等：同 ID 已有产物直接复用，不重复抓流（--force 可强制重下）
    if not force:
        old = paths.find_by_id(save_dir, vid)
        if old:
            print(f"✅ 已存在，跳过下载：{old}（{os.path.getsize(old) / 1024 / 1024:.1f} MB）")
            print(f"   {os.path.dirname(old)}")
            return

    final_name = paths.video_name(platform, vid, info.get("author"), info.get("desc"))
    final_path = os.path.join(save_dir, final_name)
    stem = os.path.splitext(final_path)[0]

    video_path = stem + "_video.mp4"
    if info.get("hls"):
        print("拉取 HLS 流…")
        download_hls(video_url, video_path, referer=referer)
        os.replace(video_path, final_path)
        size = os.path.getsize(final_path) / 1024 / 1024
        print(f"✅ 下载完成（HLS）：{final_path}（{size:.1f} MB）")
        return

    print(f"下载视频流…")
    download(video_url, video_path, referer=referer)

    if audio_url:
        audio_path = stem + "_audio.mp4"
        print("下载音频流…")
        download(audio_url, audio_path, referer=referer)

        print("合并音视频…")
        merge_av(video_path, audio_path, final_path)
        os.remove(video_path)
        os.remove(audio_path)
        size = os.path.getsize(final_path) / 1024 / 1024
        print(f"✅ 下载完成（含声音）：{final_path}（{size:.1f} MB）")
    else:
        os.replace(video_path, final_path)
        size = os.path.getsize(final_path) / 1024 / 1024
        print(f"✅ 下载完成（单一流）：{final_path}（{size:.1f} MB）")


if __name__ == "__main__":
    main()
