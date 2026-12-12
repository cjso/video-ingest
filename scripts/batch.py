# -*- coding: utf-8 -*-
"""串行批量下载（编排层）：逐条复用 ingest.py，不另写抓流逻辑。

反爬纪律（硬约束，勿改勿绕）：
  1. 串行，绝不并发；
  2. 每条之间随机停 4–9 秒；
  3. 任一条失败立即停止整批，不重试、不换 UA、不换 IP；
  4. 已存在的 mp4 直接跳过（幂等，支持断点续跑）；
  5. 出现验证码/风控立即停，隔一段时间再人工决定，不要脚本自动重试。

操作对象：本文件不含任何示例视频 ID，两个变量都由使用者自己填 ——
    VIDEO_IDS    逗号分隔的视频 ID，来自 douyin_author.py 产出清单里你挑中的那些
    INGEST_DATE  入库日期（YYYY-MM-DD）；与你开始采集那天的目录一致，断点续跑沿用上次的

用法（变量含义见 README「开始前：先设好这几个变量」）：
    VIDEO_IDS="换成你自己挑中的 ID,逗号分隔"
    INGEST_DATE="换成你开始采集那天的日期"
    python scripts/batch.py "$VIDEO_IDS"
    python scripts/batch.py --from drafts/author_posts.json --only "$VIDEO_IDS"
    python scripts/batch.py --from drafts/author_posts.json --date "$INGEST_DATE"
"""
import argparse
import json
import os
import random
import subprocess
import sys
import time
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
INGEST = os.path.join(ROOT, "scripts", "ingest.py")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths

MIN_DELAY = 4.0
MAX_DELAY = 9.0


def load_ids(args):
    ids = []
    for x in args.ids:
        ids.extend(p.strip() for p in x.split(",") if p.strip())
    if args.src:
        with open(args.src, "r", encoding="utf-8") as f:
            data = json.load(f)
        posts = data.get("posts", data if isinstance(data, list) else [])
        base = [str(x["id"]) if isinstance(x, dict) else str(x) for x in posts]
        if args.only:
            wanted = [x.strip() for x in args.only.split(",") if x.strip()]
            base_set = set(base)
            base = [x for x in wanted if x in base_set]
        ids.extend(base)
    elif args.only:
        ids.extend([x.strip() for x in args.only.split(",") if x.strip()])

    seen, uniq = set(), []
    for x in ids:
        if x and x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def main():
    ap = argparse.ArgumentParser(description="串行批量下载抖音视频，遵守反爬纪律")
    ap.add_argument("ids", nargs="*", help="直接指定视频 ID")
    ap.add_argument("--from", dest="src", help="douyin_author.py 产出的 JSON，取其中全部作品 ID")
    ap.add_argument("--only", help="逗号分隔的 ID：与 --from 同用时按给定顺序筛选；单独用时直接指定")
    ap.add_argument("--date", default=date.today().strftime("%Y-%m-%d"),
                    help="下载目录日期，默认今天；断点续跑时填上次那天的日期")
    ap.add_argument("--out", default=os.path.join(ROOT, "drafts", "batch_result.json"),
                    help="汇总 JSON 落点")
    args = ap.parse_args()

    ids = load_ids(args)
    if not ids:
        print("没给任何视频 ID。用法见文件头注释。", file=sys.stderr)
        sys.exit(1)

    save_dir = paths.day_dir(args.date)
    os.makedirs(save_dir, exist_ok=True)
    print(f"[batch] 目标 {len(ids)} 条 → {save_dir}｜串行、间隔 {MIN_DELAY:.0f}–{MAX_DELAY:.0f}s、失败即停")

    results = []
    for i, vid in enumerate(ids, 1):
        hit = paths.find_by_id(save_dir, vid)
        if hit:
            print(f"[{i}/{len(ids)}] {vid} 已存在，跳过 → {os.path.basename(hit)}", flush=True)
            results.append({"id": vid, "status": "skipped", "file": os.path.basename(hit)})
            continue

        print(f"[{i}/{len(ids)}] 下载 {vid}", flush=True)
        url = f"https://www.douyin.com/video/{vid}"
        try:
            r = subprocess.run(
                [sys.executable, INGEST, url, "--date", args.date],
                capture_output=True, text=True, timeout=180,
                encoding="utf-8", errors="replace",
            )
            print((r.stdout or "")[-500:], flush=True)
            target = paths.find_by_id(save_dir, vid)
            ok = r.returncode == 0 and bool(target)
            if not ok:
                print("❌ 失败，停止整批（不重试）。stderr:", (r.stderr or "")[-400:], flush=True)
                results.append({"id": vid, "status": "failed"})
                break
            results.append({"id": vid, "status": "ok", "file": os.path.basename(target),
                            "size": os.path.getsize(target)})
        except Exception as e:
            print("❌ 异常，停止整批:", e, flush=True)
            results.append({"id": vid, "status": "error"})
            break
        time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    summary = {s: sum(1 for x in results if x["status"] == s) for s in ("ok", "skipped", "failed", "error")}
    print("[batch] 汇总:", json.dumps({k: v for k, v in summary.items() if v}, ensure_ascii=False), flush=True)
    print("已写:", args.out, flush=True)


if __name__ == "__main__":
    main()
