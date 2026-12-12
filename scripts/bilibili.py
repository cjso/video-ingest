# -*- coding: utf-8 -*-
"""B站 resolver —— 从分享短链/视频页 URL 解析出音视频流 URL。

纯 HTTP 实现，无需无头浏览器、无需登录：
  1. b23.tv 短链 → 跟随重定向 → 抠 BV 号
  2. view API 拿元数据（标题、分P、cid）
  3. playurl API 拿 DASH 流（视频 + 音频分离）
  4. 下载需带 Referer，否则 403

注：B站本身无平台水印。
"""
import re

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REFERER = "https://www.bilibili.com/"


def is_bilibili(raw: str) -> bool:
    """判断输入是否属于 B站。"""
    return bool(
        re.search(r"b23\.tv", raw)
        or re.search(r"bilibili\.com", raw)
        or re.search(r"\bBV[0-9A-Za-z]{10}\b", raw)
        or re.search(r"\bav\d+\b", raw, re.IGNORECASE)
    )


def extract_bvid(raw: str) -> str:
    """从任意文本里抠出 BV 号；没有 BV 则尝试 av 号。"""
    m = re.search(r"\b(BV[0-9A-Za-z]{10})\b", raw)
    if m:
        return m.group(1)
    m = re.search(r"\b(av\d+)\b", raw, re.IGNORECASE)
    if m:
        return m.group(1)
    raise ValueError("没在输入里找到 B站 BV/av 号")


def expand_short(raw: str) -> str:
    """把 b23.tv 短链展开成 bilibili.com 页面地址。"""
    m = re.search(r"https?://b23\.tv/[A-Za-z0-9]+", raw)
    if not m:
        return raw
    r = requests.get(m.group(0), headers={"User-Agent": UA}, allow_redirects=True, timeout=30)
    return r.url


def resolve(raw: str, cookie: str = None, headed: bool = False) -> dict:
    """解析 B站链接，返回 {video_url, audio_url, title, ext}。"""
    expanded = expand_short(raw)
    bvid = extract_bvid(expanded)
    print(f"[bilibili] BV 号：{bvid}")

    h = {"User-Agent": UA, "Referer": REFERER}
    if cookie:
        h["Cookie"] = cookie

    # 1. 元数据
    view = requests.get(
        "https://api.bilibili.com/x/web-interface/view",
        params={"bvid": bvid},
        headers=h,
        timeout=30,
    ).json()
    if view.get("code") != 0:
        raise ValueError(f"view API 失败：{view.get('message')}")
    data = view["data"]
    title = data.get("title", bvid)
    cid = data.get("cid")
    print(f"[bilibili] 标题：{title}  (cid={cid})")

    # 2. 播放地址（DASH，fnval=16 请求 DASH 流）
    play = requests.get(
        "https://api.bilibili.com/x/player/playurl",
        params={"bvid": bvid, "cid": cid, "qn": 80, "fnval": 16, "fourk": 1},
        headers=h,
        timeout=30,
    ).json()
    if play.get("code") != 0:
        raise ValueError(f"playurl API 失败：{play.get('message')}")

    dash = play["data"].get("dash")
    video_url = audio_url = None
    if dash:
        videos = dash.get("video") or []
        audios = dash.get("audio") or []
        if videos:
            # 取质量最高的一路
            video_url = videos[0]["baseUrl"]
            print(f"[bilibili] 视频流：{video_url[:90]}...")
        if audios:
            audio_url = audios[0]["baseUrl"]
            print(f"[bilibili] 音频流：{audio_url[:90]}...")
    else:
        # 老式 durl 格式（音画合一）
        durl = play["data"].get("durl") or []
        if durl:
            video_url = durl[0]["url"]
            print(f"[bilibili] 单一流：{video_url[:90]}...")

    if not video_url:
        raise ValueError("playurl 没返回可用播放地址（可能需要登录或触发风控）")

    # 标题里的非法文件名字符清掉
    safe_title = re.sub(r'[\\/:*?"<>|\n\r\t]', "_", title).strip()

    return {
        "video_url": video_url,
        "audio_url": audio_url,
        "id": bvid,
        "title": safe_title,
        "author": ((data.get("owner") or {}).get("name") or ""),
        "desc": title,          # B站标题本身就是最好的文案摘要
        "ext": "mp4",
    }


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(resolve(sys.argv[1]), ensure_ascii=False, indent=2))
