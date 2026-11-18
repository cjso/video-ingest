# -*- coding: utf-8 -*-
"""抖音作者作品列表解析（平台专属模块，与下载入口解耦）。

流程：已知视频页 → 拦截 XHR 拿作者 sec_uid → 打开作者主页 → 从 aweme_list 响应里收集作品。
关键：作品列表来自 XHR 响应拦截，不是 DOM 抓取（DOM 里的 /video/ 链接很少且不全）。

操作对象：本文件不含任何示例账号 / 视频，两个入口都由使用者自己填 ——
    SEED_VIDEO  该作者的一条已知视频（链接 / 分享文本 / 纯视频 ID），用于反查作者
    SEC_UID     若已知作者 sec_uid（主页 URL 里 /user/<SEC_UID> 那串），可直接传 --sec-uid

用法（变量含义见 README「开始前：先设好这几个变量」）：
    SEED_VIDEO="换成你自己的一条视频链接"
    python scripts/douyin_author.py "$SEED_VIDEO"
    python scripts/douyin_author.py "$SEED_VIDEO" --out drafts/author_posts.json --headed

    SEC_UID="换成你自己的作者 sec_uid"
    python scripts/douyin_author.py --sec-uid "$SEC_UID" --scroll 5
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import douyin  # noqa: E402  复用短链解析与 UA

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
UA = douyin.UA


def to_video_url(raw: str) -> str:
    """把各种输入统一成 douyin.com/video/<id>。"""
    m = re.search(r"https?://(?:www\.)?douyin\.com/video/(\d+)", raw)
    if m:
        return f"https://www.douyin.com/video/{m.group(1)}"
    if re.fullmatch(r"\d{15,}", raw.strip()):
        return f"https://www.douyin.com/video/{raw.strip()}"
    return douyin.resolve_final_url(douyin.extract_short_url(raw))


def walk_find(obj, key, found):
    """在任意嵌套的 dict/list 里找出所有同名键的值。"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and v is not None:
                found.append(v)
            walk_find(v, key, found)
    elif isinstance(obj, list):
        for x in obj:
            walk_find(x, key, found)


def collect_posts(data, posts):
    found = []
    walk_find(data, "aweme_list", found)
    for lst in found:
        if not isinstance(lst, list):
            continue
        for a in lst:
            if isinstance(a, dict) and a.get("aweme_id"):
                posts.append({
                    "id": str(a["aweme_id"]),
                    "desc": a.get("desc") or "",
                    "duration": (a.get("video") or {}).get("duration"),
                })


def parse_cookie(cookie: str):
    cookies = []
    for pair in cookie.split(";"):
        pair = pair.strip()
        if "=" in pair:
            k, v = pair.split("=", 1)
            cookies.append({"name": k, "value": v, "domain": ".douyin.com", "path": "/"})
    return cookies


def main():
    ap = argparse.ArgumentParser(description="列出抖音某位作者的作品（从任意一条已知视频反查，或直接给 sec_uid）")
    ap.add_argument("source", nargs="?", help="视频页 URL / 短链 / 整段分享文本 / 纯视频 ID；给 --sec-uid 时可省略")
    ap.add_argument("--sec-uid", default=None, help="已知作者 sec_uid 时直接指定，跳过视频页反查")
    ap.add_argument("--out", default=os.path.join(ROOT, "drafts", "author_posts.json"),
                    help="结果 JSON 落点，默认 drafts/author_posts.json")
    ap.add_argument("--scroll", type=int, default=3, help="主页滚动次数，默认 3（越多作品越全，也越容易触发风控）")
    ap.add_argument("--cookie", default=None, help="遇到登录墙时带上 Cookie")
    ap.add_argument("--headed", action="store_true", help="显示浏览器窗口（调试用）")
    args = ap.parse_args()

    if not args.sec_uid and not args.source:
        ap.error("需要给一条已知视频（source），或用 --sec-uid 直接指定作者")

    from playwright.sync_api import sync_playwright

    responses = []
    video_url = None
    sec_uid = args.sec_uid
    nickname = None

    def on_response(resp):
        u = resp.url
        if not any(k in u for k in ("/aweme/", "/user/", "aweme/v1")):
            return
        if "json" not in resp.headers.get("content-type", ""):
            return
        try:
            responses.append(resp.json())
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        ctx = browser.new_context(user_agent=UA, viewport={"width": 1440, "height": 900})
        if args.cookie:
            ctx.add_cookies(parse_cookie(args.cookie))

        if not sec_uid:
            video_url = to_video_url(args.source)
            print(f"[author] 已知视频：{video_url}")
            page = ctx.new_page()
            page.on("response", on_response)
            print("[author] 打开视频页，反查作者…")
            page.goto(video_url, timeout=45000)
            page.wait_for_timeout(8000)

            for data in responses:
                f = []
                walk_find(data, "sec_uid", f)
                if f:
                    sec_uid = str(f[0])
                    n = []
                    walk_find(data, "nickname", n)
                    nickname = str(n[0]) if n else None
                    break
            if not sec_uid:
                print("❌ 没拿到 sec_uid。可能触发了验证码/登录墙，停止，不要重试。", file=sys.stderr)
                sys.exit(1)
            responses.clear()

        print(f"[author] 作者：{nickname or '(直接指定)'} | sec_uid：{sec_uid}")
        page2 = ctx.new_page()
        page2.on("response", on_response)
        print("[author] 打开作者主页，收集作品…")
        page2.goto("https://www.douyin.com/user/" + sec_uid, timeout=45000)
        page2.wait_for_timeout(9000)
        for _ in range(args.scroll):
            page2.mouse.wheel(0, 1800)
            page2.wait_for_timeout(2500)

        posts = []
        for data in responses:
            collect_posts(data, posts)
        seen, uniq = set(), []
        for x in posts:
            if x["id"] not in seen:
                seen.add(x["id"])
                uniq.append(x)
        browser.close()

    result = {
        "source_video": video_url,
        "sec_uid": sec_uid,
        "nickname": nickname,
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(uniq),
        "posts": uniq,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"[author] 拿到 {len(uniq)} 条作品")
    for x in uniq[:5]:
        print("   ", x["id"], (x["desc"] or "")[:50])
    print("已写：", args.out)


if __name__ == "__main__":
    main()
