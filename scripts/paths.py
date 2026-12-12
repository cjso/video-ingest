# -*- coding: utf-8 -*-
"""产物落点与命名规范（全项目共用）。

两条路径，由环境变量 VIDEO_SHARE_ROOT 决定：

  ① 没设（默认，保持原有行为）
        <项目>/downloads/<YYYY-MM-DD>/<文件名>.mp4

  ② 设了（公共空间，多人 / 多智能体共用）
        <VIDEO_SHARE_ROOT>/<YYYY-MM-DD>/<PLATFORM>_<作者>_<文案摘要>_<ID后10位>.mp4

文件名规范对两种模式都生效：自解释，人和别的智能体都能直接看懂是谁的什么片子。
换机器 / 换人不需要改代码，设一个环境变量即可。
"""
import os
import re
import unicodedata

_SCRIPT = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.abspath(os.path.join(_SCRIPT, ".."))

# 默认落点：项目内 downloads（不设环境变量时的原有行为）
_LOCAL = os.path.join(_PROJ, "downloads")

ID_TAIL = 10          # 文件名里保留 ID 末几位
DESC_MAX = 20         # 文案摘要最多保留几个字


def root() -> str:
    """产物根目录：设了 VIDEO_SHARE_ROOT 就用它，否则用项目 downloads。"""
    env = os.environ.get("VIDEO_SHARE_ROOT", "").strip()
    if env:
        return os.path.abspath(env)
    return _LOCAL


def is_shared() -> bool:
    return bool(os.environ.get("VIDEO_SHARE_ROOT", "").strip())


def day_dir(save_date: str = None) -> str:
    """<root>/<日期>/，不存在则创建。"""
    from datetime import date as _d
    d = os.path.join(root(), save_date or _d.today().strftime("%Y-%m-%d"))
    os.makedirs(d, exist_ok=True)
    return d


def slug(s: str, n: int = DESC_MAX) -> str:
    """把任意文案压成可上文件名的短串：去话题、去 emoji、去非法字符、截断。"""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)          # 花体字母 → 普通字母
    s = re.sub(r"#\s*[^\s#]+", " ", s)             # 去 #话题（含「# 话题」写法）
    s = re.sub(r"https?://\S+", " ", s)            # 去链接
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", s)      # Windows 文件名非法字符
    s = "".join(ch for ch in s if ch.isalnum() or ch in " -_")
    s = re.sub(r"[\s\-_]+", "", s).strip(" .")
    return s[:n]


def video_name(platform: str, vid: str, author: str = "", desc: str = "") -> str:
    """拼产物文件名：<平台>_<作者>_<文案>_<ID后10位>.mp4"""
    parts = [platform.upper()]
    a, d = slug(author, 16), slug(desc, DESC_MAX)
    if a:
        parts.append(a)
    if d:
        parts.append(d)
    parts.append((vid or "")[-ID_TAIL:])
    return "_".join(p for p in parts if p) + ".mp4"


def find_by_id(dirpath: str, vid: str):
    """在目录里按 ID 找已有产物（兼容旧命名 <id>.mp4），命中返回完整路径。"""
    if not os.path.isdir(dirpath):
        return None
    legacy = os.path.join(dirpath, f"{vid}.mp4")
    if os.path.exists(legacy):
        return legacy
    tail = "_" + (vid or "")[-ID_TAIL:] + ".mp4"
    for name in os.listdir(dirpath):
        if name.endswith(tail):
            return os.path.join(dirpath, name)
    return None
