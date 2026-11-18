# -*- coding: utf-8 -*-
"""
video-ingest —— 跨平台视频采集工作流（入口）

识别输入属于哪个平台，分派到对应 resolver 拿到 {video_url, audio_url, title, ext}，
再统一执行「下载 + ffmpeg 合并」，输出到 downloads/。

已支持平台：
  - 抖音（douyin）  ：v.douyin.com 短链 / 整段分享文本 / douyin.com/video/<id> 视频页直链
  - B站（bilibili） ：b23.tv 短链 / BV 号 / 视频页 URL，纯 HTTP 调官方 API

用法：
    python ingest.py "手机分享文本或链接" [--cookie "..."] [--headed] [--date YYYY-MM-DD]
"""
import os
import re
import sys
import subprocess
from datetime import date

SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "downloads")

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
    """判断输入属于哪个平台，返回 'douyin' / 'bilibili'。"""
    if re.search(r"v\.douyin\.com|iesdouyin\.com|douyin\.com", raw):
        return "douyin"
    if re.search(r"b23\.tv|bilibili\.com|\bBV[0-9A-Za-z]{10}\b|\bav\d+\b", raw, re.IGNORECASE):
        return "bilibili"
    raise ValueError(
        "识别不出平台。目前支持：抖音（v.douyin.com 短链 / douyin.com/video/<id> 直链）、"
        "B站（b23.tv / BV 号 / 视频页 URL）"
    )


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
        else:
            raw = a
            i += 1

    if not raw:
        print("用法：python ingest.py \"<分享文本或链接>\" [--cookie \"...\"] [--headed] [--date YYYY-MM-DD]")
        sys.exit(1)

    platform = detect_platform(raw)
    print(f"识别平台：{platform}")

    if platform == "douyin":
        import douyin
        info = douyin.resolve(raw, cookie=cookie, headed=headed)
        referer = "https://www.douyin.com/"
    else:  # bilibili
        import bilibili
        info = bilibili.resolve(raw, cookie=cookie, headed=headed)
        referer = "https://www.bilibili.com/"

    # 按入库日期分目录，避免所有产物堆在一起
    # --date 供批量下载 / 断点续跑对齐目录，不传就用当天。
    save_dir = os.path.join(SAVE_DIR, save_date or date.today().strftime("%Y-%m-%d"))
    os.makedirs(save_dir, exist_ok=True)
    video_url = info["video_url"]
    audio_url = info.get("audio_url")
    title = info.get("title") or "video"

    video_path = os.path.join(save_dir, f"{title}_video.mp4")
    print("下载视频流…")
    download(video_url, video_path, referer=referer)

    if audio_url:
        audio_path = os.path.join(save_dir, f"{title}_audio.mp4")
        print("下载音频流…")
        download(audio_url, audio_path, referer=referer)

        final_path = os.path.join(save_dir, f"{title}.mp4")
        print("合并音视频…")
        merge_av(video_path, audio_path, final_path)
        os.remove(video_path)
        os.remove(audio_path)
        size = os.path.getsize(final_path) / 1024 / 1024
        print(f"✅ 下载完成（含声音）：{final_path}（{size:.1f} MB）")
    else:
        final_path = os.path.join(save_dir, f"{title}.mp4")
        os.replace(video_path, final_path)
        size = os.path.getsize(final_path) / 1024 / 1024
        print(f"✅ 下载完成（单一流）：{final_path}（{size:.1f} MB）")


if __name__ == "__main__":
    main()
