# -*- coding: utf-8 -*-
"""阶段二 · 素材准备层：为已下载视频批量生成画面联系表 + 单声道音频。

纯本地 ffmpeg，不联网。只做素材准备——抽帧联系表供看画面、16k 单声道 wav 供口播转写；
「文案 / 画面 / 人物关系归类」尚未实现，别把本模块当成阶段二全部。

操作对象：本文件不含任何示例视频 ID ——
    INGEST_DATE  要处理的下载目录日期（YYYY-MM-DD），不填默认今天
    VIDEO_IDS    只处理这些视频时填逗号分隔的 ID；不填则处理该目录全部 mp4

用法（变量含义见 README「开始前：先设好这几个变量」）：
    INGEST_DATE="换成你那次采集的日期"
    VIDEO_IDS="换成你要分析的 ID,逗号分隔"
    python scripts/analyze.py
    python scripts/analyze.py --date "$INGEST_DATE"
    python scripts/analyze.py --date "$INGEST_DATE" --ids "$VIDEO_IDS"
    python scripts/analyze.py --date "$INGEST_DATE" --step 3 --tile 4x5
"""
import argparse
import os
import subprocess
import sys
from datetime import date

from imageio_ffmpeg import get_ffmpeg_exe

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
FF = get_ffmpeg_exe()


def main():
    ap = argparse.ArgumentParser(description="批量抽帧联系表 + 提取口播音频（纯本地）")
    ap.add_argument("--date", default=date.today().strftime("%Y-%m-%d"), help="下载目录日期，默认今天")
    ap.add_argument("--ids", default=None, help="逗号分隔的视频 ID，只处理这些；不填则处理该目录全部 mp4")
    ap.add_argument("--step", type=int, default=6, help="每隔几秒取 1 帧，默认 6")
    ap.add_argument("--tile", default="5x5", help="联系表拼版格式，默认 5x5")
    ap.add_argument("--out", default=os.path.join(ROOT, "drafts", "analysis"), help="产物根目录")
    args = ap.parse_args()

    src_dir = os.path.join(paths.root(), args.date)
    if not os.path.isdir(src_dir):
        print("目录不存在：", src_dir, file=sys.stderr)
        return

    if args.ids:
        pairs = []
        for vid in [x.strip() for x in args.ids.split(",") if x.strip()]:
            p = paths.find_by_id(src_dir, vid)
            if p:
                pairs.append((os.path.splitext(os.path.basename(p))[0], p))
            else:
                print("  缺文件，跳过:", vid)
    else:
        pairs = [(os.path.splitext(n)[0], os.path.join(src_dir, n))
                 for n in sorted(os.listdir(src_dir)) if n.lower().endswith(".mp4")]

    os.makedirs(args.out, exist_ok=True)
    print(f"[analyze] {len(pairs)} 条视频｜每 {args.step}s 取 1 帧、拼版 {args.tile}｜输出 {args.out}")

    for label, src in pairs:
        d = os.path.join(args.out, label)
        os.makedirs(d, exist_ok=True)
        contact = os.path.join(d, "contact_%02d.jpg")
        wav = os.path.join(d, "audio.wav")
        if os.path.exists(wav):
            print(f"  {label} 已处理，跳过")
            continue

        subprocess.run(
            [FF, "-hide_banner", "-loglevel", "error", "-i", src,
             "-vf", f"fps=1/{args.step},scale=480:270,tile={args.tile}", "-q:v", "2", "-y", contact],
            check=False,
        )
        subprocess.run(
            [FF, "-hide_banner", "-loglevel", "error", "-i", src,
             "-vn", "-ac", "1", "-ar", "16000", "-y", wav],
            check=False,
        )
        shots = len([x for x in os.listdir(d) if x.startswith("contact_")])
        size = os.path.getsize(wav) / 1024 / 1024 if os.path.exists(wav) else 0
        print(f"  {label}: 联系表 {shots} 张, 音频 {size:.1f} MB")
    print("[analyze] 完成。产物目录:", args.out)


if __name__ == "__main__":
    main()
