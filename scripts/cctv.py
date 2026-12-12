# -*- coding: utf-8 -*-
"""央视网 resolver —— 从 tv.cctv.com 视频页解析出 HLS 流。

纯 HTTP 实现，无需无头浏览器、无需登录：
  1. 视频页 → 抠 guid（页面内 `guid = "..."`）
  2. vdn.apps.cntv.cn 的 getHttpVideoInfo 接口 → 拿 hls 入口与标题
  3. 走 h5e 路径的 master m3u8（该路径带多档清晰度，常规 hls 入口只有 480x270）
  4. 选最高码率那一路，交给 ffmpeg 拉流合并（音画同一路，无需分离）

注：央视网流是 HLS（m3u8 + ts 分片），与抖音/B站的直链 mp4 不同，
    ingest.py 检测到 `hls=True` 会改用 ffmpeg 拉流。
"""
import re
from urllib.parse import urljoin

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REFERER = "https://tv.cctv.com/"
INFO_API = "https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do"


def is_cctv(raw: str) -> bool:
    """判断输入是否属于央视网。"""
    return bool(re.search(r"cctv\.com|cntv\.cn", raw, re.IGNORECASE))


def _headers(cookie: str = None) -> dict:
    h = {"User-Agent": UA, "Referer": REFERER}
    if cookie:
        h["Cookie"] = cookie
    return h


def extract_page_url(raw: str) -> str:
    """从任意文本里抠出央视视频页地址。"""
    m = re.search(r"https?://(?:tv|v)\.cctv\.com/[^\s\"'<>]+", raw)
    if not m:
        raise ValueError("没在输入里找到央视网视频页链接")
    return m.group(0)


def extract_guid(html: str) -> str:
    """从视频页 HTML 里抠出 guid。"""
    m = re.search(r'guid\s*[:=]\s*["\']([0-9a-fA-F]{16,})["\']', html)
    if not m:
        raise ValueError("页面里没找到 guid（可能不是视频页，或页面结构变了）")
    return m.group(1)


def _parse_master(m3u8_text: str, base_url: str):
    """解析 master m3u8，返回 [(bandwidth, resolution, absolute_url)]，按码率降序。"""
    out = []
    lines = [ln.strip() for ln in m3u8_text.splitlines()]
    bw = res = None
    for ln in lines:
        if ln.startswith("#EXT-X-STREAM-INF"):
            m = re.search(r"BANDWIDTH=(\d+)", ln)
            bw = int(m.group(1)) if m else 0
            m = re.search(r"RESOLUTION=(\d+x\d+)", ln)
            res = m.group(1) if m else ""
        elif ln and not ln.startswith("#"):
            if bw is not None:
                out.append((bw, res, urljoin(base_url, ln)))
            bw = res = None
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def resolve(raw: str, cookie: str = None, headed: bool = False) -> dict:
    """解析央视网链接，返回 {video_url, audio_url, id, title, author, desc, ext, hls}。

    清晰度取舍（实测）：
      - `manifest.hls_h5e_url`（h5e 路径）能列出 2000 档 1280x720，但该路是加密流，
        ffmpeg 直接拉会解码花屏，不可用。
      - `hls_url`（普通 hls 路径）的 master 只列 450 档，但同前缀下的 850 档
        是干净的 640x360 —— 这是能正常解码的最高档，优先选它。
    """
    page_url = extract_page_url(raw)
    h = _headers(cookie)

    html = requests.get(page_url, headers=h, timeout=30).text
    guid = extract_guid(html)
    print(f"[cctv] guid：{guid}")

    info = requests.get(INFO_API, params={"pid": guid}, headers=h, timeout=30).json()
    title = (info.get("title") or guid).strip()
    print(f"[cctv] 标题：{title}")

    # 1) 拿普通 hls 路径的 master，解析出真实前缀（形如 .../asp/hls/main/0303000a/3/default/<guid>/）
    hls_master = info.get("hls_url")
    if not hls_master:
        raise ValueError("接口没返回 hls_url（该视频可能受版权限制或接口变更）")

    r = requests.get(hls_master, headers=h, timeout=30)
    if r.status_code != 200:
        raise ValueError(f"hls master 取不到：HTTP {r.status_code}")

    streams = _parse_master(r.text, hls_master)
    if not streams:
        raise ValueError("hls master 里没解析出可用流")

    # master 里的档位路径形如 /asp/hls/450/<rest>/450.m3u8
    # 同一前缀下把档位号换成 850 即干净的高一档；850 取不到就退回 master 给的那路
    m = re.search(r"/asp/hls/(\d+)/(.+?)/\1\.m3u8", streams[0][2])
    chosen = streams[0][2]
    if m:
        upgraded = re.sub(
            r"/asp/hls/(\d+)/(.+?)/\1\.m3u8",
            lambda _m: f"/asp/hls/850/{m.group(2)}/850.m3u8",
            chosen,
        )
        if upgraded != chosen:
            probe = requests.get(upgraded, headers=h, timeout=20)
            if probe.status_code == 200 and "#EXTINF" in probe.text:
                chosen = upgraded
                print("[cctv] 选用 850 档（640x360，普通 hls 路径下可正常解码的最高档）")
    if chosen == streams[0][2]:
        print(f"[cctv] 选用 master 默认档：{streams[0][1] or streams[0][0]}")

    column = (info.get("column") or {}).get("column_name") if isinstance(info.get("column"), dict) else None
    safe_title = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", title).strip()

    return {
        "video_url": chosen,
        "audio_url": None,          # HLS 音画同路
        "hls": True,
        "id": guid,
        "title": safe_title,
        "author": "CCTV",
        "desc": safe_title,
        "ext": "mp4",
    }


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(resolve(sys.argv[1]), ensure_ascii=False, indent=2))
