# -*- coding: utf-8 -*-
"""抖音 resolver —— 从分享短链/文本解析出音视频流 URL。

原理：抖音 web 端把音视频分成两个独立流，URL 末尾分别带 /media-vide（视频）
和 /media-audi（音频）。开无头浏览器打开视频页，监听网络请求把两路流截下。
免 Cookie（自动算 a_bogus 签名），只有部分需登录的视频才要 --cookie。
"""
import re
import sys

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def extract_short_url(text: str) -> str:
    """从任意文本里抠出 v.douyin.com 短链。"""
    m = re.search(r"https?://v\.douyin\.com/[A-Za-z0-9]+/", text)
    if not m:
        m = re.search(r"https?://v\.douyin\.com/[A-Za-z0-9_-]+", text)
    if not m:
        raise ValueError("没在输入里找到 v.douyin.com 短链")
    return m.group(0)


def resolve_final_url(short_url: str) -> str:
    """跟随重定向，拿到 douyin.com/video/<id> 最终地址。"""
    r = requests.get(short_url, headers={"User-Agent": UA}, allow_redirects=True, timeout=30)
    return r.url


def get_aweme_id(url: str) -> str:
    m = re.search(r"/video/(\d+)", url)
    if m:
        return m.group(1)
    m = re.search(r"(?:modal_id|aweme_id|item_ids?)=(\d+)", url)
    if m:
        return m.group(1)
    raise ValueError(f"没能解析出视频 ID：{url}")


def classify_stream(url: str, content_type: str) -> str:
    """判断一个 douyinvod 请求是 video 流还是 audio 流，返回 'video'/'audio'/None。"""
    if not url or "douyinvod" not in url.lower():
        return None
    if content_type and "video" not in content_type:
        return None
    low = url.lower()
    if "/media-audi" in low or low.endswith("audi"):
        return "audio"
    if "/media-vide" in low or low.endswith("vide"):
        return "video"
    if "video" in low:
        return "video"
    return None


def resolve(raw: str, cookie: str = None, headed: bool = False) -> dict:
    """解析抖音分享短链或视频页直链，返回 {video_url, audio_url, title, ext}。"""
    direct = re.search(r"https?://(?:www\.)?douyin\.com/video/(\d+)", raw)
    if direct:
        final_url = f"https://www.douyin.com/video/{direct.group(1)}"
        print(f"[douyin] 视频页直链：{final_url}")
    else:
        short = extract_short_url(raw)
        print(f"[douyin] 短链：{short}")
        final_url = resolve_final_url(short)
        print(f"[douyin] 重定向后：{final_url}")
    aweme_id = get_aweme_id(final_url)
    print(f"[douyin] 视频 ID：{aweme_id}")

    from playwright.sync_api import sync_playwright

    video_url = None
    audio_url = None
    meta = {}
    print("[douyin] 打开无头浏览器监听音视频流…")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        ctx = browser.new_context(user_agent=UA)
        if cookie:
            cookies = []
            for pair in cookie.split(";"):
                pair = pair.strip()
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    cookies.append({"name": k, "value": v, "domain": ".douyin.com", "path": "/"})
            ctx.add_cookies(cookies)

        page = ctx.new_page()

        def on_response(resp):
            nonlocal video_url, audio_url
            kind = classify_stream(resp.url, resp.headers.get("content-type", ""))
            if kind == "video" and video_url is None:
                video_url = resp.url
                print(f"      捕获视频流：{resp.url[:90]}...")
            elif kind == "audio" and audio_url is None:
                audio_url = resp.url
                print(f"      捕获音频流：{resp.url[:90]}...")

            # 顺手取作者与文案（仅用于文件名，取不到不影响下载）
            if not meta and "aweme" in resp.url and "json" in resp.headers.get("content-type", ""):
                try:
                    d = resp.json()
                    node = d.get("aweme_detail") or (d.get("aweme_list") or [None])[0]
                    if isinstance(node, dict) and str(node.get("aweme_id")) == str(aweme_id):
                        meta["desc"] = node.get("desc") or ""
                        meta["author"] = ((node.get("author") or {}).get("nickname") or "")
                except Exception:
                    pass

        page.on("response", on_response)

        try:
            page.goto(final_url, timeout=40000)
            page.wait_for_timeout(9000)
        except Exception as e:
            print(f"      页面加载异常：{e}")

        if not meta:
            # 兜底：页面标题一般是「文案 - 抖音」
            try:
                t = page.title() or ""
                t = re.sub(r"\s*[-–]\s*抖音\s*$", "", t).strip()
                if t:
                    meta["desc"] = t
            except Exception:
                pass

        browser.close()

    if not video_url:
        print("❌ 没捕获到视频流。可能原因：")
        print("        1. 需要登录才能看 → 加 --cookie 重试")
        print("        2. 触发了验证码/风控 → 稍后再试")
        sys.exit(1)

    return {
        "video_url": video_url,
        "audio_url": audio_url,
        "id": aweme_id,
        "title": aweme_id,          # 旧字段，保留兼容
        "author": meta.get("author", ""),
        "desc": meta.get("desc", ""),
        "ext": "mp4",
    }


if __name__ == "__main__":
    import json
    print(json.dumps(resolve(sys.argv[1]), ensure_ascii=False, indent=2))
