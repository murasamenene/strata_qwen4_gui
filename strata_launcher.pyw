# -*- coding: utf-8 -*-
"""Strata 启动器 —— 零依赖的 tkinter 原生界面。

只用 Python 标准库：tkinter / subprocess / threading / urllib / json。
不依赖浏览器，不改 Strata 的安装配置，自己读写 config/config.json，
按和 'strata serve' 相同的命令拉起引擎。

双击 start.bat，或用带 tkinter 的 pythonw 运行本文件。
"""
import json
import math
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk


# ---------------------------------------------------------------- HiDPI
# The launcher draws its pixel geometry by hand (cards, icons, scrollbars and
# every padx/pady).  To stay crisp on scaled Windows desktops we must become
# DPI-aware *before* Tk creates its first window, then multiply those logical
# pixels by the system DPI factor.  Font point sizes stay untouched: Tk scales
# them itself, and we pin "tk scaling" to the same factor in App.__init__ so
# text metrics and our pixel layout agree (150% -> 1.5 -> 9pt = 27px line).
def _enable_dpi_awareness():
    """Opt into native per-monitor rendering before any Tk window exists."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        try:
            fn = user32.SetProcessDpiAwarenessContext
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = wintypes.BOOL
            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (HANDLE)-4
            if fn(ctypes.c_void_p(-4)):
                return True
        except Exception:
            pass
        try:
            if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
                return True
        except Exception:
            pass
        try:
            if user32.SetProcessDPIAware():
                return True
        except Exception:
            pass
    except Exception:
        pass
    return False


def _system_dpi():
    """Effective system DPI (96 = 100%). Falls back to 96 on any failure."""
    if sys.platform != "win32":
        return 96.0
    try:
        import ctypes
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
            if dpi and dpi > 0:
                return float(dpi)
        except Exception:
            pass
        hdc = ctypes.windll.user32.GetDC(0)
        if hdc:
            try:
                dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
                if dpi and dpi > 0:
                    return float(dpi)
            finally:
                ctypes.windll.user32.ReleaseDC(0, hdc)
    except Exception:
        pass
    return 96.0


DPI_AWARE = _enable_dpi_awareness()
_SYSTEM_DPI = _system_dpi()
try:
    # Optional override, mainly for checking 100/125/200% layouts on one box.
    UI_SCALE = float(os.environ.get("STRATA_UI_SCALE") or (_SYSTEM_DPI / 96.0))
except (TypeError, ValueError):
    UI_SCALE = _SYSTEM_DPI / 96.0
UI_SCALE = max(1.0, min(3.0, UI_SCALE))


def S(value):
    """Scale a logical pixel length (padding, radius, canvas coord) to device px."""
    return int(round(float(value) * UI_SCALE))


def SF(value):
    """Like S() but keeps sub-pixel precision (icon strokes, text baselines)."""
    return round(float(value) * UI_SCALE, 2)


APP_DIR = Path(__file__).resolve().parent
CONFIG_DIR = APP_DIR / "config"
CONFIG_PATH = CONFIG_DIR / "config.json"
PRESET_DIR = CONFIG_DIR / "presets"
LOG_DIR = CONFIG_DIR / "logs"
RUN_CONFIG_PATH = CONFIG_DIR / "run-config.json"
STATE_PATH = CONFIG_DIR / "state.json"

LOCALAPPDATA = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
STRATA_HOME = Path(os.environ.get("STRATA_HOME") or (LOCALAPPDATA / "Strata"))
TERM = STRATA_HOME / "terminal" / "current"
STRATA_PY = TERM / "python" / "python.exe"
SERVER_PY = TERM / "serve" / "server.py"

# Model files are picked by the user and saved in config/config.json.  No
# machine-specific path is built in.  Setting STRATA_MODEL_DIR is optional: it
# only pre-fills the model fields on a first run when no config exists yet.
_MODEL_ROOT_ENV = os.environ.get("STRATA_MODEL_DIR", "").strip()
MODEL_ROOT = Path(_MODEL_ROOT_ENV).expanduser() if _MODEL_ROOT_ENV else None
MODEL_DIR = (MODEL_ROOT / "models" / "qwen4-35b-a3b") if MODEL_ROOT else None
PACKS_DIR = (MODEL_ROOT / "packs") if MODEL_ROOT else None

FILLER = "The quick brown fox jumps over the lazy dog near the quiet river bank at dawn. "
TOKENS_PER_REP = 17.2

# ---------------------------------------------------------------- 外观
# 主题：纸白 / 雾蓝（明亮、克制的本地工具界面）。所有颜色集中在这里，
# 正文与弱化文字在各自底色上的对比度均按 WCAG AA（正文 ≥ 4.5:1）挑选。
BG = "#F3F6FB"              # 页面画布：柔和的浅灰蓝
SIDEBAR = "#FFFFFF"         # 左侧导航
CARD = "#FFFFFF"            # 内容卡片
FIELD = "#F8FAFD"           # 输入框底色
FIELD_BORDER = "#CBD6E5"    # 输入框描边
LINE = "#E4EAF2"            # 卡片描边 / 分隔
DIVIDER = "#EDF1F7"         # 卡片内部细分隔
TEXT = "#152238"            # 主文字：深石板
TEXT_SOFT = "#34445C"       # 表单标签
MUTED = "#586980"           # 说明 / 次要文字（白底 5.6:1，BG 上 5.2:1）
SUBTLE = "#66758C"          # 更轻的辅助说明（白底 4.8:1）
ACCENT = "#2F5BE0"          # 主强调色：靛蓝（白字 5.7:1）
ACCENT_HOVER = "#2448C2"
ACCENT_PRESS = "#1C3BA6"
ACCENT_DARK = "#2145B0"     # 浅底上的强调文字
ACCENT_SOFT = "#EDF3FF"
ACCENT_SOFT_HOVER = "#E3ECFF"
ACCENT_RING = "#B9CCFF"
OK = "#0E7C55"
OK_BG = "#E7F7EF"
WARN = "#98620A"
WARN_BG = "#FFF4DF"
BAD = "#C0362C"
BAD_BG = "#FEEDEC"
INFO = "#2B5BD7"
INFO_BG = "#EEF3FF"
SHADOW = "#E4EAF3"          # 卡片下沿的轻投影
SUBTLE_BG = "#F7F9FC"       # 软底提示 / 空状态
SUBTLE_LINE = "#E7ECF4"
FOOTER_BG = "#FBFCFE"
NAV_HOVER = "#F4F7FC"
NAV_FG = "#43536B"
NAV_ICON = "#76869D"
NAV_HOVER_ICON = "#3D5FC2"
CODE_BG = "#F7F9FC"
CODE_FG = "#26364F"
CODE_BORDER = "#DEE6F1"
CONSOLE_BG = "#101827"      # 控制台专用深墨蓝面板，作为浅色界面的对比
CONSOLE_BORDER = "#223149"
CONSOLE_TEXT = "#D7E1F0"
CONSOLE_MUTED = "#93A5BD"
CONSOLE_DIM = "#8092AA"
CONSOLE_BAD = "#FF9B9B"
CONSOLE_WARN = "#F6CB79"
CONSOLE_OK = "#7CE3BC"

# 组件语义色（所有内联样式也从这里取色，不在方法里散落硬编码色值）
WHITE = "#FFFFFF"
SELECT_BG = "#DCE8FF"
DISABLED_BG = "#F1F4F9"
DISABLED_FG = "#52617A"
DISABLED_BORDER = "#E2E8F1"
BTN_BG = WHITE
BTN_BORDER = "#D3DCE9"
BTN_HOVER_BG = "#F0F4FB"
BTN_PRESSED_BG = "#E7EDF7"
BTN_HOVER_BORDER = "#BFCBE0"
BTN_FOCUS = "#DCE8FF"
ACCENT_DISABLED_BG = "#E8EDF7"
ACCENT_DISABLED_FG = "#52637E"
ACCENT_DISABLED_BORDER = "#D6E0F0"
DANGER_BG = "#FEF2F2"
DANGER_FG = "#B42318"
DANGER_BORDER = "#F5C9C6"
DANGER_FOCUS = "#FEE2E2"
DANGER_HOVER_BG = "#FDE8E7"
DANGER_PRESSED_BG = "#FBDCDC"
DANGER_HOVER_FG = "#912018"
DANGER_HOVER_BORDER = "#EFA9A4"
GHOST_BG = BG
GHOST_FG = "#3D4C64"
GHOST_BORDER = "#E4EAF3"
GHOST_HOVER_BG = "#EAF1FB"
GHOST_PRESSED_BG = "#DFE9F8"
GHOST_HOVER_BORDER = "#C6D6EE"
GHOST_DISABLED_BG = "#F5F7FA"
GHOST_DISABLED_BORDER = "#ECF0F5"
COMBO_BG = "#F1F5FB"
COMBO_ARROW = "#65748C"
RADIO_BORDER = "#BCC9DC"
RADIO_HOVER_BG = "#F3F7FF"
CHECK_OFF_BORDER = "#B9C6D8"
CHECK_HOVER_BORDER = "#8EA2BD"
EMPTY_DOT = "#C3CEDE"
IDLE_PILL_BG = "#EEF2F7"
IDLE_DOT = "#7C8A9F"
IDLE_FG = "#4C5A70"
LOAD_PILL_BG = "#FFF4DF"
LOAD_DOT = "#E09515"
LOAD_FG = "#8A5A08"
RUN_PILL_BG = "#E7F7EF"
RUN_DOT = "#12A56A"
RUN_FG = "#0A6B45"
TONE_BAD_FG = "#7A231D"
TONE_WARN_FG = "#6B4508"
TONE_INFO_FG = "#253F84"
OK_NOTE_BG = "#F0FAF5"
OK_NOTE_DOT = "#D3F2E2"
OK_NOTE_FG = "#215A45"
TRACK_LIGHT = "#E9EEF6"
SCROLL_THUMB_LIGHT = "#C4CFDF"
SCROLL_HOVER_LIGHT = "#AEBDD1"
SCROLL_ACTIVE_LIGHT = "#94A7C0"
SCROLL_TRACK_DARK = "#1A273B"
SCROLL_THUMB_DARK = "#3A4D69"
SCROLL_HOVER_DARK = "#4E6686"
SCROLL_ACTIVE_DARK = "#607B9F"
CONSOLE_DOT = "#5EEAD4"
CONSOLE_SELECT = "#2E4B79"
LOGO_SHADOW = "#D8E2F5"
LOGO_MID = "#D5E2FF"
LOGO_LOW = "#AEC6FF"

FONT_FAMILY = "Microsoft YaHei UI"
FONT = (FONT_FAMILY, 10)
FONT_S = (FONT_FAMILY, 9)
FONT_B = (FONT_FAMILY, 10, "bold")
FONT_S_BOLD = (FONT_FAMILY, 9, "bold")
FONT_CARD = (FONT_FAMILY, 11, "bold")
FONT_NAV = (FONT_FAMILY, 10)
FONT_NAV_BOLD = (FONT_FAMILY, 10, "bold")
FONT_H = (FONT_FAMILY, 20, "bold")
FONT_SUB = (FONT_FAMILY, 9)
FONT_BRAND = ("Segoe UI", 21, "bold")
MONO = ("Cascadia Mono", 10)
MONO_S = ("Cascadia Mono", 9)

# Layout tokens are logical pixels; S() converts them to device pixels for the
# current DPI (see HiDPI block above).  Column/character widths (Entry,
# Combobox, Text height) are *not* pixel values and stay untouched.
SIDEBAR_W = S(214)
PAGE_PAD = S(26)
FORM_LABEL_W = S(152)
FORM_HINT_INDENT = FORM_LABEL_W + S(14)
CARD_PADX = S(22)
CARD_PADY = S(16)
CARD_RADIUS = S(14)
CARD_GAP = S(12)

NAV_GROUPS = (
    ("配置", (
        ("model", "模型"),
        ("vram", "显存与硬件"),
        ("ctx", "上下文与 KV"),
        ("mtp", "MTP 与投机"),
        ("server", "服务器"),
    )),
    ("工具", (
        ("console", "控制台"),
        ("bench", "测速"),
        ("preset", "预设"),
    )),
)
NAV_LABELS = {key: label for _, items in NAV_GROUPS for key, label in items}
NAV_ORDER = [key for _, items in NAV_GROUPS for key, _ in items]
PAGE_META = {
    "model": ("模型", "选择引擎使用的主模型与配套文件；文件存在性和大小会在下方即时校验。"),
    "vram": ("显存与硬件", "为引擎规划显存与内存余量，运行后可在这里查看真实的显存放置。"),
    "ctx": ("上下文与 KV", "在上下文长度与显存占用之间取平衡，选择合适的 KV 缓存精度。"),
    "mtp": ("MTP 与投机", "选择草稿器（关闭 / MTP / DFlash2），配置草稿包、Loop 与并行请求。"),
    "server": ("服务器", "设置本地服务、思考强度、采样默认值与运行选项，并核对引擎参数。"),
    "console": ("控制台", "实时查看服务输出与引擎日志，支持暂停、过滤、复制和导出。"),
    "bench": ("测速", "向运行中的引擎发送一次真实请求，测量预填充与生成速度。"),
    "preset": ("预设", "保存和复用常见参数组合，在速度、显存占用与质量之间快速切换。"),
}

MODEL_SIZES = {
    11489329152: "Compact v2",
    15262613504: "Compact v3",
    22636199936: "Balanced v2",
    24869666816: "Balanced v3",
    28078309376: "Ultra",
}
MTP_HASHES = {
    "a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2": "旧版 MTP",
    "33251c4b0d37c7f1daae070c85d27636310a097a7353f5595f6e9114a4632248": "新版 MTP（ptq）",
}
KV_INFO = {
    "fp16": (0.0, 20480, "基准，最占显存"),
    "int8": (0.0070, 10560, "质量等同 fp16"),
    "fp8": (0.0080, 10560, "仅 NVIDIA"),
    "k8v4": (0.0101, 8160, "K 用 int8、V 用 4 位"),
    "q4_0": (0.0113, 5760, "最省，长上下文才兑现"),
}
KV_ORDER = ["fp16", "int8", "fp8", "k8v4", "q4_0"]

DEFAULTS = {
    "model": str(MODEL_DIR / "Qwen4-35B-A3B-Compact.strata") if MODEL_DIR else "",
    "ple": str(MODEL_DIR / "Qwen4-35B-A3B-PLE-Q4.gguf") if MODEL_DIR else "",
    "tokenizer": str(PACKS_DIR / "qwen4-35b-a3b-compact" / "tokenizer") if PACKS_DIR else "",
    "mtp_file": str(MODEL_DIR / "Qwen4-35B-A3B-MTP.strata") if MODEL_DIR else "",
    "max_ctx": "131072",
    "kv": "q4_0",
    "vram_reserve": "640",
    "ram_reserve": "",
    "device": "0",
    "mtp": False,
    "drafting": "off",
    "spec": "2",
    "vision": False,
    "vision_file": str(MODEL_DIR / "Qwen4-35B-A3B-Vision.strata") if MODEL_DIR else "",
    "vision_device": "cpu",
    "vision_max_pixels": "",
    "loop_file": "",
    "parallel": "",
    "port": "8080",
    "effort": "high",
    "thinking": True,
    "reasoning_budget_tokens": "",
    "temperature": "",
    "top_p": "",
    "top_k": "",
    "min_p": "",
    "idle_unload_s": "",
    "lazy_load": False,
    "engine_silence_s": "",
    "api_monitor": False,
    "open_browser": False,
}

BUILTIN_PRESETS = [
    ("均衡（128K）", "128K + 显存预留 640 MB + q4_0 + 草稿器关；显存较紧时可从此处微调",
     {"max_ctx": "131072", "kv": "q4_0", "vram_reserve": "640", "mtp": False}),
    ("短上下文（16K）", "16K + 显存预留 1536 MB + int8 + 草稿器关；为驱动留出更多余量",
     {"max_ctx": "16384", "kv": "int8", "vram_reserve": "1536", "mtp": False}),
    ("官方默认（MTP）", "128K + 显存预留 1536 MB + int8 + MTP K=2（对齐 Strata 的 WDDM 默认）",
     {"max_ctx": "131072", "kv": "int8", "vram_reserve": "1536", "mtp": True, "spec": "2"}),
    ("给别的程序留显存", "32K + 显存预留 1536 MB + int8 + 草稿器关；适合边跑模型边用其他程序",
     {"max_ctx": "32768", "kv": "int8", "vram_reserve": "1536", "mtp": False}),
]

EFFORTS = ("off", "low", "high", "xhigh")
DRAFT_MODES = ("off", "mtp", "dflash2")
VISION_DEVICES = ("auto", "cpu", "gpu")
DFLASH2_PACK_NAMES = (
    "qwen4-35b-a3b-dflash2.q4_0-selq4.pack",
    "qwen4-35b-a3b-dflash2.q4_0.pack",
)
BOOL_FIELDS = ("mtp", "thinking", "vision", "lazy_load", "api_monitor", "open_browser")
PRESET_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
PRESET_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}


# ---------------------------------------------------------------- 工具
def atomic_write(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def coerce_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value != 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off"):
            return False
    return bool(default)


def _sync_effort(out):
    """Keep effort and the legacy thinking switch consistent.

    Qwen4's real control is ``effort`` (off/low/high/xhigh); ``thinking`` is
    its on/off shadow.  The old GUI could save ``thinking: off`` beside
    ``effort: high`` with ``ui_thinking_written`` matching the off switch, so
    Strata ignored the switch and still thought at high effort.  The checkbox
    now wins when it is off; when effort is off the checkbox is cleared too.
    """
    effort = str(out.get("effort") or "").strip().lower()
    if effort not in EFFORTS:
        effort = DEFAULTS["effort"]
    thinking = coerce_bool(out.get("thinking"), DEFAULTS["thinking"])
    if not thinking:
        effort = "off"
    elif effort == "off":
        thinking = False
    out["effort"] = effort
    out["thinking"] = thinking
    return out


def normalize_settings(raw, base=None):
    """Return a complete, well-typed settings dict, ignoring unknown keys."""
    out = dict(DEFAULTS if base is None else base)
    if not isinstance(raw, dict):
        raw = {}
    raw_has_drafting = "drafting" in raw
    raw_has_mtp = "mtp" in raw
    for key in DEFAULTS:
        if key not in raw:
            continue
        value = raw[key]
        if key in BOOL_FIELDS:
            out[key] = coerce_bool(value, bool(DEFAULTS[key]))
        else:
            out[key] = "" if value is None else str(value)
    # "drafting" is the real selector (off / mtp / dflash2).  Keep the old
    # "mtp" boolean in sync for old configs/presets and as DFlash2's fallback.
    draft = str(out.get("drafting") or "").strip().lower()
    if draft not in DRAFT_MODES:
        draft = "off"
    if raw_has_drafting:
        out["drafting"] = draft
        out["mtp"] = draft != "off"
    elif raw_has_mtp:
        draft = "mtp" if coerce_bool(out.get("mtp"), False) else "off"
        out["drafting"] = draft
        out["mtp"] = draft != "off"
    else:
        out["drafting"] = draft
        out["mtp"] = draft != "off"
    if out.get("vision_device") not in VISION_DEVICES:
        out["vision_device"] = DEFAULTS["vision_device"]
    return _sync_effort(out)


def sanitize_preset(raw):
    """Keep only known preset keys with safe scalar values (partial is fine)."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for key in DEFAULTS:
        if key not in raw:
            continue
        value = raw[key]
        if key in BOOL_FIELDS:
            if isinstance(value, str) and value.strip().lower() not in (
                    "1", "0", "true", "false", "yes", "no", "on", "off"):
                continue
            out[key] = coerce_bool(value, bool(DEFAULTS[key]))
        elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
            out[key] = "" if value is None else str(value)
    if not out:
        return None
    if "effort" in out and out["effort"] not in EFFORTS:
        out["effort"] = DEFAULTS["effort"]
    if "effort" in out and "thinking" in out:
        if not out["thinking"]:
            out["effort"] = "off"
        elif out["effort"] == "off":
            out["thinking"] = False
    return out


def normalize_state(raw):
    """Tolerate a missing, stale or hand-edited state.json."""
    out = {"bench": [], "hashes": {}}
    if not isinstance(raw, dict):
        return out
    bench = raw.get("bench")
    if isinstance(bench, list):
        out["bench"] = [row for row in bench if isinstance(row, dict)][-40:]
    hashes = raw.get("hashes")
    if isinstance(hashes, dict):
        out["hashes"] = {str(k): str(v) for k, v in hashes.items()
                         if isinstance(v, str)}
    return out


def preset_filename(name):
    """Validate a user-supplied preset name and return its .json file name."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("先给预设起个名字。")
    if len(name) > 80:
        raise ValueError("预设名最多 80 个字符。")
    if PRESET_BAD_CHARS.search(name) or name.endswith((".", " ")):
        raise ValueError('预设名不能包含 \\ / : * ? " < > | 或以点/空格结尾。')
    if name.split(".", 1)[0].upper() in PRESET_RESERVED:
        raise ValueError("这个名称是 Windows 保留名，请换一个。")
    return name + ".json"


def text_value(s, key):
    value = s.get(key)
    return "" if value is None else str(value).strip()


def to_int(value, default=None):
    text = "" if value is None else str(value).strip()
    if text == "":
        return default
    if not re.fullmatch(r"[+-]?\d+", text):
        raise ValueError("不是整数：%r" % text)
    return int(text)


def to_float(value, default=None):
    text = "" if value is None else str(value).strip()
    if text == "":
        return default
    try:
        number = float(text)
    except ValueError:
        raise ValueError("不是数字：%r" % text)
    if not math.isfinite(number):
        raise ValueError("数字必须是有限值：%r" % text)
    return number


def parse_gpu_list(value):
    """Parse nvidia-smi indices; an empty value means the default (0)."""
    raw = "" if value is None else str(value).strip().replace("，", ",")
    if not raw:
        return []
    out = []
    for part in raw.split(","):
        part = part.strip()
        if not part or not re.fullmatch(r"\d+", part):
            raise ValueError("GPU 设备应为 nvidia-smi 编号，多个用英文逗号分隔（如 0 或 0,1）。")
        number = int(part)
        if number > 1024:
            raise ValueError("GPU 编号 %d 过大。" % number)
        if number in out:
            raise ValueError("GPU 编号 %d 重复。" % number)
        out.append(number)
    return out


def gpu_config_value(s):
    """The run config's "gpu": one int, or a list for a layer split."""
    gpus = parse_gpu_list(s.get("device"))
    if not gpus:
        return 0
    return gpus[0] if len(gpus) == 1 else gpus


def model_name_for_path(path):
    """Map the selected .strata tier to Strata's run-config model_name."""
    name = Path(str(path or "")).name.lower()
    for build in ("compact", "balanced", "ultra"):
        if build in name:
            return "qwen4-35b-a3b-" + build
    return "qwen4-35b-a3b-compact"


def dflash2_data_dir(model_path):
    """Strata's model data dir: the parent of the "models" directory.

    With a standard layout ``<data>/models/<tier>/<model>.strata`` this is
    ``<data>``.  For a model chosen from some other folder, prefer
    ``STRATA_MODEL_DIR`` when set, otherwise look for ``dflash2`` beside the
    model file.  Nothing is tied to a particular machine.
    """
    fallback = MODEL_ROOT or Path.home()
    raw = str(model_path or "").strip()
    if not raw:
        return fallback
    try:
        p = Path(raw).expanduser()
    except (OSError, RuntimeError):
        return fallback
    for parent in p.parents:
        if parent.name.lower() == "models" and parent.parent != parent:
            return parent.parent
    return MODEL_ROOT or p.parent


def dflash2_pack_info(model_path):
    """(detected, expected-or-found path) for the Qwen4 DFlash2 pack.

    This only answers "is a plausible pack file there"; Strata itself verifies
    the exact size/SHA-256 before the start and falls back to MTP if it is bad.
    """
    folder = dflash2_data_dir(model_path) / "dflash2"
    for name in DFLASH2_PACK_NAMES:
        p = folder / name
        try:
            if p.is_file() and p.stat().st_size > (20 << 20):
                return True, p
        except OSError:
            pass
    return False, folder / DFLASH2_PACK_NAMES[0]


def dflash2_fetch_command(model_path=None):
    """Concrete copy-pasteable command for fetching the optional DFlash2 pack.

    Prefer Strata's own install config for the selected model tier; if it is
    not there, fall back to the run config this launcher writes.
    """
    name = model_name_for_path(model_path or DEFAULTS.get("model"))
    installed = STRATA_HOME / "install" / ("strata-" + name + ".json")
    cfg = installed if installed.is_file() else RUN_CONFIG_PATH
    return 'strata drafting fetch --config "{}" --mode dflash2'.format(cfg)


def port_in_use(port, host="127.0.0.1", timeout=0.35):
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def file_info(path, want_dir=False):
    raw = "" if path is None else str(path).strip()
    out = {"path": raw, "exists": False,
           "size": None, "label": ""}
    if not raw:
        return out
    p = Path(raw)
    out["exists"] = p.is_dir() if want_dir else p.is_file()
    if not out["exists"]:
        return out
    if want_dir:
        try:
            out["size"] = sum(f.stat().st_size for f in p.iterdir() if f.is_file())
        except OSError:
            pass
        out["label"] = "目录"
        return out
    try:
        out["size"] = p.stat().st_size
    except OSError:
        return out
    if p.suffix.lower() == ".strata":
        out["label"] = MODEL_SIZES.get(out["size"], "未知的 .strata 包")
    return out


def sha256_of(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 22)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def human_bytes(n):
    if not n:
        return "—"
    v, i = float(n), 0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if v < 1024 or i == 4:
            return ("%.1f" % v if v < 10 and i > 1 else "%.0f" % v) + " " + unit
        v /= 1024
        i += 1
    return "—"


def parse_engine_log(text):
    """从最近一次引擎启动的日志块里提取实测放置数据（旧的启动记录不算）。"""
    if not isinstance(text, str):
        return {}
    out = {}
    at = text.rfind("engine started:")
    if at != -1:
        text = text[at:]
    def g(pat, keys, cast=float):
        m = re.search(pat, text)
        if m:
            vals = [cast(x) for x in m.groups()]
            for k, v in zip(keys, vals):
                out[k] = v
    g(r"q4lite: trunk ([\d.]+) GiB, experts ([\d.]+) GiB", ["trunk", "experts_total"])
    g(r"mixers state arena ([\d.]+) MiB", ["arena"])
    g(r"experts: (\d+) in VRAM \(([\d.]+) GiB\), (\d+) in pinned host memory \(([\d.]+) GiB\)",
      ["vram_n", "vram_gib", "ram_n", "ram_gib"], lambda x: float(x))
    g(r"(\d+) of (\d+) MiB of experts on the card \(([\d.]+) % of the experts\).*?floor (\d+) MiB",
      ["card_mib", "all_mib", "card_pct", "floor"], lambda x: float(x))
    g(r"kv: ([\d.]+) of ([\d.]+) GiB mapped under (\d+) pools",
      ["kv_now", "kv_max", "kv_pools"], lambda x: float(x))
    g(r"card free before ([\d.]+) GiB", ["card_free_before"])
    g(r"PLE table: stays on the drive \(([\d.]+) GiB needs more than the ([\d.]+) GiB",
      ["ple_need", "ple_have"])
    g(r"MTP: weights ([\d.]+) MiB \(fp32\), experts ([\d.]+) MiB, scratch \+ KV ([\d.]+) MiB",
      ["mtp_w", "mtp_e", "mtp_s"])
    m = re.search(r"engine started: (.+)", text)
    if m:
        out["argv"] = m.group(1).strip()
    return out


def build_args(s):
    """只发送显式设置过、且当前引擎实际接受的参数。

    针对 Qwen4 / strata-q4-lite 0.1.79：
    * GPU 由运行配置的 "gpu" 字段选择（服务器设置 CUDA_VISIBLE_DEVICES，引擎从 0
      数可见卡）；再把 nvidia-smi 编号当 --device 传会给 GPU 1+ / 多卡造成错位。
    * --prefill、--ple-io、--spec-min-p 会被 0.1.79 服务器丢弃或忽略，不再发送。
    * Loop 除了参数还必须写运行配置的 "qwen4_loop"；否则服务器会剥掉这两个参数。
    """
    args = ["--model", text_value(s, "model"), "--ple-gguf", text_value(s, "ple")]
    if text_value(s, "max_ctx"):
        args += ["--max-ctx", text_value(s, "max_ctx")]
    if text_value(s, "kv"):
        args += ["--kv", text_value(s, "kv")]
    if text_value(s, "vram_reserve"):
        args += ["--vram-reserve", text_value(s, "vram_reserve")]
    if text_value(s, "ram_reserve"):
        args += ["--ram-reserve-mib", text_value(s, "ram_reserve")]
    drafting = str(s.get("drafting") or ("mtp" if coerce_bool(s.get("mtp")) else "off")).strip().lower()
    if drafting == "mtp":
        args += ["--mtp", text_value(s, "mtp_file")]
        # The official mtp_engine_args() for a .strata build always includes
        # --spec 2 (STRATA_SPEC_ARGS), so a blank K does not mean "omit it".
        args += ["--spec", text_value(s, "spec") or "2"]
    # DFlash2 is chosen by run config "drafting": "dflash2"; Strata generates
    # the --draft* flags from its pinned pack and falls back to MTP if absent.
    # Do not send raw --mtp/--spec here: that would duplicate --spec.
    if coerce_bool(s.get("vision")):
        args += ["--vision", text_value(s, "vision_file")]
        device = text_value(s, "vision_device")
        if device in ("cpu", "gpu"):
            args += ["--vision-device", device]
        if text_value(s, "vision_max_pixels"):
            args += ["--vision-max-pixels", text_value(s, "vision_max_pixels")]
    if text_value(s, "loop_file"):
        args += ["--loop-adapter", text_value(s, "loop_file"), "--loop-passes", "2"]
    if text_value(s, "parallel"):
        args += ["--parallel", text_value(s, "parallel")]
    return args


def build_run_config(s):
    s = normalize_settings(s)
    think = "on" if s["thinking"] else "off"
    cfg = {
        "exe": "component:strata-q4-lite/strata-q4-lite",
        "args": build_args(s),
        "cwd": str(TERM),
        "tokenizer": s["tokenizer"],
        "model_name": model_name_for_path(s.get("model")),
        "arch": "qwen4exp_q4_lite",
        "log": str(LOG_DIR / "engine.log"),
        "lib_dirs": [],
        "port": to_int(s.get("port"), 8080),
        "drafting": s["drafting"],
        "effort": s["effort"],
        "thinking": think,
        "ui_thinking_written": think,
        "gpu": gpu_config_value(s),
        "gpus_asked": True,
        "shape_title": "Qwen Qwen4-35B-A3B",
        "mtp": bool(s["mtp"]),
    }
    if s.get("lazy_load"):
        cfg["lazy_load"] = True
    if text_value(s, "engine_silence_s"):
        cfg["engine_silence_s"] = to_int(s["engine_silence_s"])
    if s.get("api_monitor"):
        cfg["api_monitor"] = True
    if s.get("open_browser"):
        cfg["open_browser"] = True
    if s["mtp"]:
        cfg["qwen4_mtp"] = text_value(s, "mtp_file")
        cfg["qwen4_mtp_mode"] = "on"
    if text_value(s, "loop_file"):
        cfg["qwen4_loop"] = text_value(s, "loop_file")
    if text_value(s, "reasoning_budget_tokens"):
        cfg["reasoning_budget_tokens"] = to_int(s["reasoning_budget_tokens"])
    if text_value(s, "idle_unload_s"):
        cfg["idle_unload_s"] = to_float(s["idle_unload_s"])
    sampling = {}
    if text_value(s, "temperature"):
        sampling["temperature"] = to_float(s["temperature"])
    if text_value(s, "top_p"):
        sampling["top_p"] = to_float(s["top_p"])
    if text_value(s, "top_k"):
        sampling["top_k"] = to_int(s["top_k"])
    if text_value(s, "min_p"):
        sampling["min_p"] = to_float(s["min_p"])
    if sampling:
        cfg["sampling"] = sampling
    return cfg


def build_server_command(s, config_path=RUN_CONFIG_PATH):
    """服务器命令行。真正触发打开浏览器的是命令行 --open；运行配置里的
    open_browser:true 只能否决已有的 --open，单独写它不会打开浏览器。"""
    port = to_int(s.get("port"), 8080)
    cmd = [str(STRATA_PY), "-u", str(SERVER_PY), "--engine", "strata",
           "--config", str(config_path), "--port", str(port)]
    if coerce_bool(s.get("open_browser")):
        cmd.append("--open")
    return cmd


def warnings_for(s):
    s = normalize_settings(s)
    w = []
    def add(level, text):
        w.append((level, text))
    def field_int(key, label, lo=None, hi=None):
        raw = text_value(s, key)
        if raw == "":
            return None
        try:
            value = to_int(raw)
        except ValueError:
            add("bad", "{}必须是整数，当前值“{}”无效。".format(label, raw))
            return None
        if lo is not None and value < lo:
            add("bad", "{}不能小于 {}（当前 {}）。".format(label, lo, value))
            return None
        if hi is not None and value > hi:
            add("bad", "{}不能大于 {}（当前 {}）。".format(label, hi, value))
            return None
        return value

    def field_float(key, label, lo=None, hi=None, lo_open=False):
        raw = text_value(s, key)
        if raw == "":
            return None
        try:
            value = to_float(raw)
        except ValueError:
            add("bad", "{}必须是数字，当前值“{}”无效。".format(label, raw))
            return None
        if lo is not None and (value <= lo if lo_open else value < lo):
            add("bad", "{}必须{} {}（当前 {}）。".format(label, "大于" if lo_open else "不小于", lo, value))
            return None
        if hi is not None and value > hi:
            add("bad", "{}不能大于 {}（当前 {}）。".format(label, hi, value))
            return None
        return value

    ctx = field_int("max_ctx", "上下文 token 数", 1, 1048576)
    if ctx is not None and ctx > 131072:
        add("warn", "上下文 {:,} 超过默认的 128K；长上下文会占用更多 KV 显存，请确认显存余量充足，"
                    "可配合 q4_0 与更小的显存预留。".format(ctx))
    vr = field_int("vram_reserve", "显存预留（MB）", 0)
    if vr is not None and vr < 640:
        add("warn", "显存预留 {} MB 偏小：服务器会原样保留你写的数值，不会自动抬高；"
                    "预留过低时显示驱动可能把显存换页到内存。".format(vr))
    if text_value(s, "vram_reserve") == "":
        add("info", "显存预留留空：服务器会按 Windows 显示卡规则自动补足（WDDM 下通常为 1536 MB）；"
                    "可按显卡、驱动与实测结果调整。")
    ram = field_int("ram_reserve", "内存预留（MiB）", 0)
    if text_value(s, "ram_reserve") == "":
        add("info", "内存预留留空：服务器按物理内存的 20% 自动保留（随总内存变化，不是固定值）。")
    elif ram == 0:
        add("info", "内存预留填 0 会原样发送 --ram-reserve-mib 0（关闭预留），不是自动值；要自动请留空。")

    kv = text_value(s, "kv")
    if kv == "":
        add("info", "KV 精度留空：引擎使用 fp16，最占显存。")
    elif kv not in KV_INFO:
        add("bad", "KV 精度“{}”无效；可选：{}。".format(kv, "、".join(KV_ORDER)))
    elif kv == "q4_0":
        add("info", "q4_0 的收益只在长上下文兑现（128K 时 KV 从 int8 的 1.29 GiB 降到 0.70 GiB）；短提示下只是生成略快。")

    field_int("reasoning_budget_tokens", "思考预算（tokens）", 0)
    field_float("idle_unload_s", "空闲卸载时间（秒）", 0)
    field_float("temperature", "采样 temperature", 0)
    field_float("top_p", "采样 top_p", 0, 1, lo_open=True)
    field_int("top_k", "采样 top_k", 1, 64)
    field_float("min_p", "采样 min_p", 0, 1)

    effort = s["effort"]

    drafting = s["drafting"]
    loop_raw = text_value(s, "loop_file")
    parallel = field_int("parallel", "并行请求数", 1, 64)
    dflash_ready, dflash_path = dflash2_pack_info(s.get("model"))
    spec = None
    if drafting == "mtp":
        spec = field_int("spec", "草稿数 K", 1)
        if not loop_raw:
            add("warn", "MTP 会占用额外显存，并可能抬高显存预留底线；是否更快取决于模型与显卡，"
                        "建议在测速页对比开关前后的生成速度。")
        if spec is not None and spec > 8:
            add("bad", "草稿数 {} 超过引擎支持的 8。".format(spec))
        elif spec is not None and spec > 2:
            add("warn", "草稿数 K={}：合法，但更大的 K 通常更耗显存、收益不稳定；"
                        "建议从默认 2 开始并对比测速。".format(spec))
        elif spec == 1:
            add("info", "草稿数 1 是 MTP 的合法取值；是否比 K=2 更快请以测速为准。")
    elif drafting == "dflash2":
        if dflash_ready:
            add("info", "已检测到 DFlash2 草稿包：{}（启动时由 Strata 校验；DFlash2 默认 K=5、置信 0.5）。".format(dflash_path))
        else:
            add("warn", "DFlash2 草稿包尚未找到（{}）。可在终端运行：{}（约 0.79 GB）；下载前启动会由服务器回退 MTP/普通解码。".format(
                dflash_path, dflash2_fetch_command(s.get("model"))))
        if not loop_raw and parallel is not None and parallel > 1:
            add("warn", "DFlash2 不支持多请求，--parallel {} 时服务器会回退 MTP（若可用），DFlash2 不生效。".format(parallel))
    for key, name, is_dir in (("model", "模型文件", False), ("ple", "PLE 表", False),
                              ("tokenizer", "分词器目录", True)):
        raw = text_value(s, key)
        if not raw:
            add("bad", "{}未设置。".format(name))
            continue
        p = Path(raw)
        if not (p.is_dir() if is_dir else p.is_file()):
            add("bad", "{}不存在：{}".format(name, p))
        elif key == "model" and p.suffix.lower() == ".strata":
            fname = p.name.lower()
            if not any(build in fname for build in ("compact", "balanced", "ultra")):
                add("warn", "模型文件名不能识别 Compact/Balanced/Ultra 档位，将按 Compact 处理；Loop/MTP 等判断可能不准。")
            try:
                model_size = p.stat().st_size
            except OSError:
                model_size = None
            if model_size in (15262613504, 24869666816, 28078309376):
                add("warn", "这是 v3 / 大档位模型：官方在放不进显卡且内存足够时默认改走 main `strata` 引擎；"
                            "本启动器固定以 strata-q4-lite 启动，显存不足时可能明显变慢或启动失败。")
    if drafting == "mtp":
        mtp_path = text_value(s, "mtp_file")
        if not mtp_path:
            add("bad", "已启用 MTP，但未设置 MTP 文件。")
        elif not Path(mtp_path).is_file():
            add("bad", "MTP 文件不存在：{}".format(mtp_path))
    elif drafting == "dflash2":
        mtp_path = text_value(s, "mtp_file")
        if not dflash_ready and (not mtp_path or not Path(mtp_path).is_file()):
            add("info", "DFlash2 草稿包与 MTP 回退文件都不可用；下载完成前会以普通解码运行。")

    field_int("port", "端口", 1, 65535)
    field_int("engine_silence_s", "静默超时（秒）", 0)

    dev_raw = text_value(s, "device")
    if dev_raw:
        try:
            parse_gpu_list(dev_raw)
        except ValueError as e:
            add("bad", str(e))

    if loop_raw:
        loop_path = Path(loop_raw)
        if not loop_path.is_file():
            add("bad", "Loop 文件不存在：{}".format(loop_raw))
        else:
            try:
                loop_size = loop_path.stat().st_size
            except OSError:
                loop_size = None
            if (loop_path.name.lower() != "qwen4-35b-a3b-loop.safetensors"
                    or loop_size != 147355424):
                add("warn", "Loop 文件应是官方 Qwen4-35B-A3B-Loop.safetensors（147,355,424 字节，strata_dual_coda_loop_v1）；名字或大小不符时引擎可能在启动阶段拒绝。")
            if drafting != "off":
                add("info", "Loop 开启时，Strata 会关闭 MTP/DFlash2 草稿层（不会同时运行）。")
            if parallel is not None and parallel > 1:
                add("warn", "Loop 开启时服务器强制单请求，--parallel {} 会被忽略。".format(parallel))
            if effort == "off":
                add("warn", "Effort 为 off 时 Loop 会被绕过，不会生效。")
    if drafting == "mtp" and not loop_raw and parallel is not None and parallel > 1:
        add("info", "MTP 只在单槽活跃时启用；--parallel {} 时多槽可能不触发草稿。".format(parallel))

    if coerce_bool(s.get("vision")):
        vision_path = text_value(s, "vision_file")
        if not vision_path:
            add("bad", "已启用图片阅读，但未设置 Vision 文件。")
        elif not Path(vision_path).is_file():
            add("bad", "Vision 文件不存在：{}".format(vision_path))
        field_int("vision_max_pixels", "图片最大像素", 1)
        if text_value(s, "vision_device") == "gpu":
            add("warn", "图片阅读使用 GPU 会挤占专家 / KV 的显存；显存紧张时建议改用 CPU。")
        elif text_value(s, "vision_device") == "auto":
            add("info", "图片阅读设备为自动：首张图片时若显存放不下会改用 CPU；显存紧张时可直接选 CPU。")
        add("info", "已知上游 0.1.79 问题：服务器的 /health 与 /v1/models 仍把 q4-lite 图片能力报为 false；"
                    "实际 /v1/chat/completions 读图路径可用，但只按该字段判断的客户端可能不显示图片入口。")
    return w


# ---------------------------------------------------------------- 引擎
class Engine:
    def __init__(self, on_log):
        self.proc = None
        self.on_log = on_log
        self.port = 8080
        self.started_at = None
        self.reader = None
        self.log_offset = 0

    def probe(self, timeout=1.5):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/v1/models" % self.port, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return None

    def alive(self):
        proc = self.proc
        return proc is not None and proc.poll() is None

    def log_text(self):
        """This start's part of engine.log (after the offset recorded at start)."""
        log = LOG_DIR / "engine.log"
        try:
            size = log.stat().st_size
            start = self.log_offset if size >= self.log_offset else 0
            start = max(start, size - (16 << 20))
            with open(log, "rb") as f:
                f.seek(start)
                data = f.read()
            return data.decode("utf-8", "replace")
        except OSError:
            return ""

    def start(self, settings):
        if self.alive():
            raise RuntimeError("引擎已在运行；先停止当前引擎。")
        settings = normalize_settings(settings)
        if not STRATA_PY.is_file():
            raise RuntimeError("找不到 Strata 自带的 Python：{}".format(STRATA_PY))
        if not SERVER_PY.is_file():
            raise RuntimeError("找不到 serve/server.py：{}".format(SERVER_PY))
        cfg = build_run_config(settings)
        atomic_write(RUN_CONFIG_PATH, cfg)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self.log_offset = (LOG_DIR / "engine.log").stat().st_size
        except OSError:
            self.log_offset = 0
        self.port = int(cfg["port"])
        cmd = build_server_command(settings, RUN_CONFIG_PATH)
        kwargs = {
            "cwd": str(TERM),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(cmd, **kwargs)
        except Exception:
            self.proc = None
            self.started_at = None
            raise
        self.proc = proc
        self.started_at = time.time()
        self.reader = threading.Thread(target=self._pump, args=(proc,), daemon=True)
        self.reader.start()

    def _pump(self, proc):
        try:
            for line in proc.stdout:
                self.on_log(line.rstrip("\n"))
        except Exception:
            pass

    def stop(self):
        """Stop the whole process tree.

        Windows: taskkill /T must run while the server process is still alive;
        terminating the parent first loses the tree and leaves the engine
        holding the graphics card.  Only fall back to terminate/kill when the
        process is still present.
        """
        p = self.proc
        self.proc = None
        self.started_at = None
        if not p:
            return
        try:
            if p.poll() is None:
                if os.name == "nt":
                    try:
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(p.pid)],
                            capture_output=True, timeout=15,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    except Exception:
                        pass
                else:
                    try:
                        import signal
                        os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                    except Exception:
                        try:
                            p.terminate()
                        except OSError:
                            pass
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    pass
                if p.poll() is None:
                    try:
                        p.kill()
                    except OSError:
                        pass
                    try:
                        p.wait(5)
                    except subprocess.TimeoutExpired:
                        pass
        except Exception:
            pass
        finally:
            try:
                if p.stdout is not None:
                    p.stdout.close()
            except Exception:
                pass

    def bench(self, prompt_tokens=1024, max_tokens=64):
        info = self.probe()
        if not info:
            raise RuntimeError("引擎没有在运行或尚未就绪")
        data = info.get("data") if isinstance(info, dict) else None
        if not isinstance(data, list) or not data or not isinstance(data[0], dict) or not data[0].get("id"):
            raise RuntimeError("引擎的 /v1/models 响应里没有模型 id，无法测速。")
        model = data[0]["id"]
        n = max(1, int((prompt_tokens - 20) / TOKENS_PER_REP))
        body = {"model": model,
                "messages": [{"role": "user", "content": FILLER * n + "Summarise the sentence above in one short line."}],
                "max_tokens": max_tokens, "temperature": 0.7}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % self.port,
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                out = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                raw = e.read().decode("utf-8", "replace")
                try:
                    parsed = json.loads(raw)
                    err = parsed.get("error") if isinstance(parsed, dict) else None
                    detail = err.get("message", str(err)) if isinstance(err, dict) else str(err or raw)
                except ValueError:
                    detail = raw
            except Exception:
                pass
            raise RuntimeError("测速请求被拒绝（HTTP {}）：{}".format(e.code, (detail or e.reason or "")[:500]))
        except urllib.error.URLError as e:
            raise RuntimeError("无法连接引擎：{}".format(e.reason))
        tm = out.get("timings") or {}
        us = out.get("usage") or {}
        return {"at": time.strftime("%H:%M:%S"),
                "prompt_tokens": us.get("prompt_tokens"),
                "completion_tokens": us.get("completion_tokens"),
                "prefill_tps": tm.get("prompt_per_second"),
                "decode_tps": tm.get("predicted_per_second"),
                "draft_n": tm.get("draft_n"),
                "draft_accepted": tm.get("draft_n_accepted"),
                "wall_s": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- 界面基元
def _round_rect_points(x1, y1, x2, y2, r, steps=8):
    # Eight segments per corner keeps arcs smooth at 150-200% DPI (the extra
    # vertices are rounded to 2 decimals so edges stay crisp on device pixels).
    r = max(0.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = []
    for cx, cy, start in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                          (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(start + 90.0 * i / steps)
            pts.extend((round(cx + r * math.cos(a), 2), round(cy + r * math.sin(a), 2)))
    return pts


def _round_rect(canvas, x1, y1, x2, y2, r, **kw):
    return canvas.create_polygon(_round_rect_points(x1, y1, x2, y2, r), **kw)


def _responsive_wrap(label, container, reserved=0):
    """Keep a wrapped label's width in sync with its container."""
    def _apply(event=None):
        try:
            width = container.winfo_width()
            if width > 1:
                label.configure(wraplength=max(S(140), width - reserved))
        except tk.TclError:
            pass
    container.bind("<Configure>", _apply, add="+")
    return label


def _nav_icon(canvas, key, ox, oy, color, lw=1.7):
    """Small hand-drawn line icons for the sidebar (20 x 20 logical px).

    ``ox``/``oy`` are device-pixel offsets; every icon coordinate below is
    logical and converted through SF() so strokes land on the HiDPI grid.
    """
    lw = SF(lw)

    def line(x1, y1, x2, y2):
        canvas.create_line(ox + SF(x1), oy + SF(y1), ox + SF(x2), oy + SF(y2), fill=color,
                           width=lw, capstyle="round")

    def box(x1, y1, x2, y2, r=2.5, fill=""):
        _round_rect(canvas, ox + SF(x1), oy + SF(y1), ox + SF(x2), oy + SF(y2), SF(r), fill=fill,
                    outline=color, width=lw)

    def poly(*pts, fill="", close=True):
        coords = []
        for i in range(0, len(pts), 2):
            coords.extend((ox + SF(pts[i]), oy + SF(pts[i + 1])))
        if close:
            return canvas.create_polygon(coords, fill=fill, outline=color, width=lw,
                                         joinstyle="round")
        return canvas.create_line(coords, fill=color, width=lw, capstyle="round",
                                  joinstyle="round")

    if key == "model":
        poly(10, 2, 18, 6.5, 18, 13.5, 10, 18, 2, 13.5, 2, 6.5)
        poly(2, 6.5, 10, 11, 18, 6.5, close=False)
        line(10, 11, 10, 18)
    elif key == "vram":
        box(5, 5, 15, 15, 3)
        for a, b, c, d in ((8, 2, 8, 5), (12, 2, 12, 5), (8, 15, 8, 18), (12, 15, 12, 18),
                           (2, 8, 5, 8), (2, 12, 5, 12), (15, 8, 18, 8), (15, 12, 18, 12)):
            line(a, b, c, d)
        box(8.2, 8.2, 11.8, 11.8, 1.2, fill=color)
    elif key == "ctx":
        box(2, 3, 18, 15, 3.2)
        poly(5, 15, 5, 18, 9, 15, close=False)
        line(5.5, 7, 14.5, 7)
        line(5.5, 10, 11.5, 10)
    elif key == "mtp":
        poly(11, 2, 4, 11, 9, 11, 8, 18, 16, 8, 11, 8, fill=color)
    elif key == "server":
        box(2, 3, 18, 9, 2.2)
        box(2, 11, 18, 17, 2.2)
        for cy in (6, 14):
            canvas.create_oval(ox + SF(4.5), oy + SF(cy - 1.3),
                               ox + SF(7.1), oy + SF(cy + 1.3),
                               fill=color, outline="")
            line(9, cy, 14, cy)
    elif key == "console":
        box(2, 3, 18, 17, 3)
        poly(6, 7, 9.2, 10, 6, 13, close=False)
        line(11.2, 13, 14.2, 13)
    elif key == "bench":
        box(3.8, 11.2, 7.6, 17, 1.6, fill=color)
        box(8.1, 7.4, 11.9, 17, 1.6, fill=color)
        box(12.4, 3.2, 16.2, 17, 1.6, fill=color)
    elif key == "preset":
        poly(5, 3, 15, 3, 15, 17, 10, 14, 5, 17)
        line(8, 7.2, 12, 7.2)


class RoundedCard(tk.Canvas):
    """White card with a soft 1px border, rounded corners and a light shadow.

    Content lives in ``self.body``. The card sizes itself to the content; it can
    also be stretched taller by a grid cell (used for side-by-side cards).
    """
    def __init__(self, parent, *, bg=BG, fill=CARD, outline=LINE, radius=CARD_RADIUS,
                 padx=CARD_PADX, pady=CARD_PADY, shadow=S(4)):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, height=S(80))
        self._bg = bg
        self._fill = fill
        self._outline = outline
        self._radius = radius
        self._padx = padx
        self._pady = pady
        self._shadow = shadow
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(padx, pady, window=self.body, anchor="nw")
        self._win_w = 0
        self._wanted_h = 0
        self._size = (0, 0)
        self.bind("<Configure>", self._on_configure)
        self.body.bind("<Configure>", self._on_body)

    def _on_configure(self, event):
        self._size = (event.width, event.height)
        inner_w = max(S(80), event.width - 2 * self._padx)
        if inner_w != self._win_w:
            self._win_w = inner_w
            self.itemconfigure(self._win, width=inner_w)
        self._redraw()

    def _on_body(self, event=None):
        try:
            need = max(S(40), self.body.winfo_reqheight() + 2 * self._pady + self._shadow)
        except tk.TclError:
            return
        if abs(need - self._wanted_h) >= 1:
            self._wanted_h = need
            self.configure(height=need)
            self._redraw()

    def _redraw(self):
        w, h = self._size
        if w <= 4 or h <= 4:
            return
        try:
            self.delete("deco")
            card_h = h - self._shadow
            if self._shadow:
                _round_rect(self, S(1), self._shadow + S(1), w - S(1), h - S(1), self._radius,
                            fill=SHADOW, outline="", tags="deco")
            _round_rect(self, S(1), S(1), w - S(1), card_h, self._radius, fill=self._fill,
                        outline=self._outline, width=max(1, S(1)), tags="deco")
            self.tag_lower("deco")
        except tk.TclError:
            pass


class RoundedPanel(tk.Canvas):
    """Expandable rounded dark panel (used for the console)."""
    def __init__(self, parent, *, bg=BG, fill=CONSOLE_BG, outline=CONSOLE_BORDER,
                 radius=CARD_RADIUS, inset=S(10), shadow=S(4)):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, width=S(200), height=S(160))
        self._fill = fill
        self._outline = outline
        self._radius = radius
        self._inset = inset
        self._shadow = shadow
        self._size = (0, 0)
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(inset, inset, window=self.body, anchor="nw")
        self.bind("<Configure>", self._on_configure)

    def _on_configure(self, event):
        w, h = event.width, event.height
        self._size = (w, h)
        self.itemconfigure(self._win, width=max(S(10), w - 2 * self._inset),
                           height=max(S(10), h - self._shadow - 2 * self._inset))
        self._redraw()

    def _redraw(self):
        w, h = self._size
        if w <= 4 or h <= 4:
            return
        try:
            self.delete("deco")
            card_h = h - self._shadow
            if self._shadow:
                _round_rect(self, S(1), self._shadow + S(1), w - S(1), h - S(1), self._radius,
                            fill=SHADOW, outline="", tags="deco")
            _round_rect(self, S(1), S(1), w - S(1), card_h, self._radius, fill=self._fill,
                        outline=self._outline, width=max(1, S(1)), tags="deco")
            self.tag_lower("deco")
        except tk.TclError:
            pass


class StatusBadge(tk.Canvas):
    """Rounded status pill with a coloured dot + dark, readable label."""
    TONES = {
        "idle": (IDLE_PILL_BG, IDLE_DOT, IDLE_FG),
        "load": (LOAD_PILL_BG, LOAD_DOT, LOAD_FG),
        "run": (RUN_PILL_BG, RUN_DOT, RUN_FG),
    }

    def __init__(self, parent, *, bg=BG, text="未运行", tone="idle"):
        super().__init__(parent, width=S(84), height=S(30), bg=bg, highlightthickness=0, bd=0)
        self._bg = bg
        self._text = text
        self._tone = tone
        self.bind("<Configure>", lambda e: self._draw())
        self._draw()

    def set_state(self, tone, text):
        self._tone = tone if tone in self.TONES else "idle"
        self._text = text
        self._draw()

    def _draw(self):
        try:
            w = self.winfo_width()
            h = self.winfo_height()
        except tk.TclError:
            return
        if w <= 1:
            w = S(84)
        if h <= 1:
            h = S(30)
        fill, dot, fg = self.TONES.get(self._tone, self.TONES["idle"])
        self.delete("all")
        _round_rect(self, 0, 0, w, h, h / 2.0, fill=fill, outline="")
        cy = h / 2.0
        self.create_oval(S(13), cy - SF(3.5), S(20), cy + SF(3.5), fill=dot, outline="")
        self.create_text(S(27), cy + SF(0.5), text=self._text, anchor="w", fill=fg,
                         font=FONT_S_BOLD)


class CheckField(tk.Canvas):
    """Rounded checkbox with a real check mark and an explicit on/off caption."""
    def __init__(self, parent, variable, command=None, *, bg=CARD, width=S(88), height=S(30)):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0,
                         bd=0, cursor="hand2", takefocus=1)
        self._var = variable
        self._command = command
        self._hover = False
        self._focused = False
        self._trace = variable.trace_add("write", lambda *a: self._draw())
        self.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self._draw()

    def _on_enter(self, event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, event=None):
        self._hover = False
        self._draw()

    def _on_focus_in(self, event=None):
        self._focused = True
        self._draw()

    def _on_focus_out(self, event=None):
        self._focused = False
        self._draw()

    def _toggle(self, event=None):
        try:
            self._var.set(not bool(self._var.get()))
        except tk.TclError:
            return "break"
        if self._command is not None:
            self._command()
        return "break"

    def _draw(self):
        try:
            if not self.winfo_exists():
                return
            on = bool(self._var.get())
            self.delete("all")
            if self._focused:
                _round_rect(self, 0, S(4), S(24), S(28), S(7), fill="", outline=ACCENT_RING,
                            width=S(2))
            fill = ACCENT if on else WHITE
            outline = ACCENT if on else (CHECK_HOVER_BORDER if self._hover else CHECK_OFF_BORDER)
            _round_rect(self, S(3), S(7), S(21), S(25), S(5), fill=fill, outline=outline,
                        width=max(1, SF(1.3)))
            if on:
                self.create_line(SF(7.2), SF(16.4), SF(10.8), SF(19.8), SF(16.8), SF(12.4),
                                 fill=WHITE, width=SF(2.3), capstyle="round",
                                 joinstyle="round")
            self.create_text(S(30), SF(16.5), text="已开启" if on else "未开启", anchor="w",
                             fill=ACCENT_DARK if on else MUTED, font=FONT_S)
        except tk.TclError:
            pass


class Pill(tk.Canvas):
    """Small rounded tag (e.g. the recommendation marker on a preset tile)."""
    def __init__(self, parent, text, *, bg=CARD, fill=ACCENT_SOFT, fg=ACCENT_DARK,
                 font=FONT_S_BOLD, padx=S(8), height=S(20)):
        measured = tkfont.Font(font=font).measure(text) + 2 * padx + S(2)
        super().__init__(parent, width=measured, height=height, bg=bg, highlightthickness=0, bd=0)
        _round_rect(self, 0, 0, measured, height, height / 2.0, fill=fill, outline="")
        self.create_text(measured / 2.0, height / 2.0 + SF(0.5), text=text, fill=fg, font=font)


class SlimScrollbar(tk.Canvas):
    """Minimal rounded scrollbar (no native arrows) for pages and the console."""
    def __init__(self, parent, *, orient="vertical", command=None, bg=BG,
                 track=TRACK_LIGHT, thumb=SCROLL_THUMB_LIGHT, hover=SCROLL_HOVER_LIGHT, active=SCROLL_ACTIVE_LIGHT,
                 thickness=S(6), pad=S(3)):
        self._orient = orient
        self._command = command
        self._track = track
        self._thumb = thumb
        self._hover_color = hover
        self._active_color = active
        self._thickness = thickness
        self._pad = pad
        self._first = 0.0
        self._last = 1.0
        self._hovering = False
        self._dragging = False
        self._offset = None
        if orient == "vertical":
            super().__init__(parent, width=thickness + 2 * pad, height=S(80), bg=bg,
                             highlightthickness=0, bd=0, cursor="hand2")
        else:
            super().__init__(parent, width=S(80), height=thickness + 2 * pad, bg=bg,
                             highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, first, last):
        try:
            self._first = max(0.0, min(1.0, float(first)))
            self._last = max(0.0, min(1.0, float(last)))
        except (TypeError, ValueError):
            return
        self._draw()

    def _total(self):
        return self.winfo_height() if self._orient == "vertical" else self.winfo_width()

    def _metrics(self):
        total = self._total()
        span = max(1.0, float(total) - 2.0 * self._pad)
        frac = max(0.02, min(1.0, self._last - self._first))
        thumb_len = min(span, max(float(S(22)), span * frac))
        max_pos = max(0.0, span - thumb_len)
        if frac >= 0.999:
            pos = 0.0
        else:
            pos = (self._first / max(1e-9, 1.0 - frac)) * max_pos
            pos = max(0.0, min(max_pos, pos))
        return total, span, thumb_len, pos

    def _draw(self):
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w <= 1 or h <= 1:
            return
        total, span, thumb_len, pos = self._metrics()
        p, t = self._pad, self._thickness
        vertical = self._orient == "vertical"
        color = self._active_color if self._dragging else (
            self._hover_color if self._hovering else self._thumb)
        try:
            self.delete("all")
            if vertical:
                _round_rect(self, p, p, p + t, h - p, t / 2.0, fill=self._track, outline="")
                _round_rect(self, p, p + pos, p + t, p + pos + thumb_len, t / 2.0,
                            fill=color, outline="")
            else:
                _round_rect(self, p, p, w - p, p + t, t / 2.0, fill=self._track, outline="")
                _round_rect(self, p + pos, p, p + pos + thumb_len, p + t, t / 2.0,
                            fill=color, outline="")
        except tk.TclError:
            pass

    def _coord(self, event):
        return event.y if self._orient == "vertical" else event.x

    def _enter(self, event=None):
        self._hovering = True
        self._draw()

    def _leave(self, event=None):
        self._hovering = False
        if not self._dragging:
            self._draw()

    def _press(self, event):
        total, span, thumb_len, pos = self._metrics()
        c = self._coord(event)
        start = self._pad + pos
        if start <= c <= start + thumb_len:
            self._offset = c - start
        else:
            self._offset = thumb_len / 2.0
            self._drag_to(c - self._offset)
        self._dragging = True
        self._draw()

    def _drag(self, event):
        if self._offset is None:
            return
        self._drag_to(self._coord(event) - self._offset)

    def _release(self, event=None):
        self._dragging = False
        self._offset = None
        self._draw()

    def _drag_to(self, pos):
        total, span, thumb_len, _old = self._metrics()
        max_pos = span - thumb_len
        if max_pos <= 0 or self._command is None:
            return
        frac = max(0.0, min(1.0, (pos - self._pad) / max_pos))
        visible = max(0.0, min(1.0, self._last - self._first))
        try:
            self._command("moveto", frac * (1.0 - visible))
        except tk.TclError:
            pass


class ScrollPage(tk.Frame):
    """A page whose content scrolls only when it cannot fit the viewport."""
    def __init__(self, parent, *, bg=BG, padx=PAGE_PAD):
        super().__init__(parent, bg=bg)
        self._bg = bg
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0,
                                yscrollincrement=S(22))
        self.vbar = SlimScrollbar(self, orient="vertical", command=self.canvas.yview,
                                  bg=bg, track=TRACK_LIGHT, thumb=SCROLL_THUMB_LIGHT,
                                  hover=SCROLL_HOVER_LIGHT, active=SCROLL_ACTIVE_LIGHT)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg, padx=padx)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self._sb = False
        self.canvas.bind("<Configure>", self._on_canvas)
        self.body.bind("<Configure>", self._on_body)

    @property
    def scrollable(self):
        return self._sb

    def _on_scroll(self, first, last):
        try:
            self.vbar.set(first, last)
        except tk.TclError:
            pass

    def _on_canvas(self, event):
        try:
            self.canvas.itemconfigure(self._win, width=max(1, event.width))
        except tk.TclError:
            return
        self._update_scrollbar()

    def _on_body(self, event=None):
        try:
            height = self.body.winfo_reqheight() + S(4)
            width = max(1, self.canvas.winfo_width())
            self.canvas.configure(scrollregion=(0, 0, width, max(1, height)))
        except tk.TclError:
            return
        self._update_scrollbar()

    def _update_scrollbar(self):
        try:
            avail = self.canvas.winfo_height()
            content = self.body.winfo_reqheight()
        except tk.TclError:
            return
        if avail <= 1:
            return
        need = content > avail + S(2)
        if need != self._sb:
            self._sb = need
            try:
                if need:
                    self.vbar.pack(side="right", fill="y", padx=(0, S(10)), pady=(S(6), S(10)))
                else:
                    self.vbar.pack_forget()
            except tk.TclError:
                pass

    def refresh_scroll(self):
        try:
            width = self.canvas.winfo_width()
            if width > 1:
                self.canvas.itemconfigure(self._win, width=width)
            self._on_body()
        except tk.TclError:
            pass

    def scroll_by(self, delta):
        if not self._sb or not delta:
            return
        steps = int(round(delta / 120.0)) or (1 if delta > 0 else -1)
        try:
            self.canvas.yview_scroll(-steps * 3, "units")
        except tk.TclError:
            pass


# ---------------------------------------------------------------- 界面
class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.settings = normalize_settings(load_json(CONFIG_PATH, {}))
        self.state = normalize_state(load_json(STATE_PATH, {}))
        self.engine = Engine(self._log)
        try:
            self.engine.port = to_int(self.settings.get("port"), 8080)
        except ValueError:
            self.engine.port = 8080
        self.busy = False
        self.paused = False
        self.filter_text = ""
        self.log_lines = []
        self.run_state = "idle"
        self.run_token = 0
        self.running_argv = None
        self.lifecycle_thread = None
        self.closing = False
        self._poll_inflight = False
        self._filling = False
        self._engine_log_sig = None
        self._engine_log_offset = 0
        self._vram_pct = None
        self._hash_inflight = set()
        self._hash_failed = set()
        self._had_bad = False
        self._drain_after = None
        self._poll_after = None
        self._preview_text = ""
        self.vars = {}
        self.pages = {}
        self.nav = {}
        self._fullscreen = False
        # Font point sizes are auto-scaled by Tk; pin its scaling to our layout
        # factor so 150% gives 2.0 px/pt and text metrics match S()'d geometry.
        try:
            self.root.tk.call("tk", "scaling", UI_SCALE * 96.0 / 72.0)
        except Exception:
            pass
        self._style()
        self._build()
        self._fill()
        self._render_bench()
        self._refresh_derived()
        self._drain_after = self.root.after(120, self._drain)
        self._poll_after = self.root.after(1500, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    # ---------- 样式
    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(".", background=BG, foreground=TEXT, font=FONT, borderwidth=0, focuscolor=BG)
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=TEXT)

        # ---- 按钮：主 / 次 / 危险 / 幽灵 / 小标签
        st.configure("TButton", background=WHITE, foreground=TEXT_SOFT,
                     bordercolor=BTN_BORDER, lightcolor=WHITE, darkcolor=WHITE,
                     focuscolor=SELECT_BG, font=FONT, padding=(S(14), S(7)), relief="flat",
                     borderwidth=1, width=0)
        st.map("TButton",
               background=[("disabled", DISABLED_BG), ("pressed", BTN_PRESSED_BG), ("active", BTN_HOVER_BG)],
               foreground=[("disabled", DISABLED_FG), ("active", TEXT)],
               bordercolor=[("disabled", DISABLED_BORDER), ("active", BTN_HOVER_BORDER)],
               lightcolor=[("disabled", DISABLED_BG), ("pressed", BTN_PRESSED_BG), ("active", BTN_HOVER_BG)],
               darkcolor=[("disabled", DISABLED_BG), ("pressed", BTN_PRESSED_BG), ("active", BTN_HOVER_BG)])
        st.configure("Accent.TButton", background=ACCENT, foreground=WHITE,
                     bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT,
                     focuscolor=WHITE, font=FONT_B, padding=(S(18), S(8)), relief="flat",
                     borderwidth=1, width=0)
        st.map("Accent.TButton",
               background=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               foreground=[("disabled", ACCENT_DISABLED_FG), ("pressed", WHITE), ("active", WHITE)],
               bordercolor=[("disabled", ACCENT_DISABLED_BORDER), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               lightcolor=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               darkcolor=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)])
        st.configure("SmallAccent.TButton", background=ACCENT, foreground=WHITE,
                     bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT,
                     focuscolor=WHITE, font=FONT_S_BOLD, padding=(S(12), S(5)),
                     relief="flat", borderwidth=1, width=0)
        st.map("SmallAccent.TButton",
               background=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               foreground=[("disabled", ACCENT_DISABLED_FG), ("pressed", WHITE), ("active", WHITE)],
               bordercolor=[("disabled", ACCENT_DISABLED_BORDER), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               lightcolor=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
               darkcolor=[("disabled", ACCENT_DISABLED_BG), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)])
        st.configure("Danger.TButton", background=DANGER_BG, foreground=DANGER_FG,
                     bordercolor=DANGER_BORDER, lightcolor=DANGER_BG, darkcolor=DANGER_BG,
                     focuscolor=DANGER_FOCUS, font=FONT, padding=(S(14), S(7)), relief="flat",
                     borderwidth=1, width=0)
        st.map("Danger.TButton",
               background=[("disabled", DISABLED_BG), ("pressed", DANGER_PRESSED_BG), ("active", DANGER_HOVER_BG)],
               foreground=[("disabled", DISABLED_FG), ("active", DANGER_HOVER_FG)],
               bordercolor=[("disabled", DISABLED_BORDER), ("active", DANGER_HOVER_BORDER)],
               lightcolor=[("disabled", DISABLED_BG), ("pressed", DANGER_PRESSED_BG), ("active", DANGER_HOVER_BG)],
               darkcolor=[("disabled", DISABLED_BG), ("pressed", DANGER_PRESSED_BG), ("active", DANGER_HOVER_BG)])
        st.configure("Ghost.TButton", background=BG, foreground=GHOST_FG,
                     bordercolor=GHOST_BORDER, lightcolor=BG, darkcolor=BG,
                     focuscolor=SELECT_BG, font=FONT, padding=(S(11), S(5)), relief="flat",
                     borderwidth=1, width=0)
        st.map("Ghost.TButton",
               background=[("disabled", GHOST_DISABLED_BG), ("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)],
               foreground=[("disabled", DISABLED_FG), ("active", ACCENT_DARK)],
               bordercolor=[("disabled", GHOST_DISABLED_BORDER), ("active", GHOST_HOVER_BORDER)],
               lightcolor=[("disabled", GHOST_DISABLED_BG), ("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)],
               darkcolor=[("disabled", GHOST_DISABLED_BG), ("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)])
        st.configure("Chip.TButton", background=BG, foreground=GHOST_FG,
                     bordercolor=GHOST_BORDER, lightcolor=BG, darkcolor=BG,
                     focuscolor=SELECT_BG, font=FONT_S, padding=(S(11), S(4)), relief="flat",
                     borderwidth=1, width=0)
        st.map("Chip.TButton",
               background=[("disabled", GHOST_DISABLED_BG), ("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)],
               foreground=[("disabled", DISABLED_FG), ("active", ACCENT_DARK)],
               bordercolor=[("active", GHOST_HOVER_BORDER)],
               lightcolor=[("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)],
               darkcolor=[("pressed", GHOST_PRESSED_BG), ("active", GHOST_HOVER_BG)])

        # ---- 输入控件
        st.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, bordercolor=FIELD_BORDER,
                     lightcolor=FIELD, darkcolor=FIELD, insertcolor=ACCENT,
                     padding=(S(10), S(7)),
                     selectbackground=SELECT_BG, selectforeground=TEXT)
        st.map("TEntry",
               fieldbackground=[("disabled", DISABLED_BG), ("focus", WHITE)],
               bordercolor=[("disabled", DISABLED_BORDER), ("focus", ACCENT)],
               lightcolor=[("disabled", DISABLED_BG), ("focus", ACCENT)],
               darkcolor=[("disabled", DISABLED_BG), ("focus", ACCENT)])
        st.configure("TCombobox", fieldbackground=FIELD, background=COMBO_BG, foreground=TEXT,
                     bordercolor=FIELD_BORDER, lightcolor=FIELD, darkcolor=FIELD,
                     arrowcolor=COMBO_ARROW, padding=(S(10), S(6)), selectbackground=SELECT_BG,
                     selectforeground=TEXT)
        st.map("TCombobox",
               fieldbackground=[("disabled", DISABLED_BG), ("readonly", FIELD), ("focus", WHITE)],
               foreground=[("disabled", MUTED)],
               bordercolor=[("disabled", DISABLED_BORDER), ("focus", ACCENT)],
               lightcolor=[("focus", ACCENT)], darkcolor=[("focus", ACCENT)],
               selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])
        st.configure("TSpinbox", fieldbackground=FIELD, foreground=TEXT, bordercolor=FIELD_BORDER,
                     lightcolor=FIELD, darkcolor=FIELD, arrowcolor=MUTED,
                     padding=(S(10), S(6)))
        st.configure("TRadiobutton", background=CARD, foreground=TEXT_SOFT, font=FONT_S,
                     focuscolor=CARD, indicatorbackground=WHITE, indicatorforeground=ACCENT,
                     upperbordercolor=RADIO_BORDER, lowerbordercolor=RADIO_BORDER,
                     indicatorsize=S(14), indicatormargin=(0, 0, S(6), 0),
                     padding=(S(2), S(3)))
        st.map("TRadiobutton",
               background=[("active", CARD)], foreground=[("disabled", MUTED), ("active", TEXT)],
               indicatorbackground=[("selected", WHITE), ("active", RADIO_HOVER_BG)],
               indicatorforeground=[("selected", ACCENT)],
               upperbordercolor=[("selected", ACCENT), ("active", ACCENT)],
               lowerbordercolor=[("selected", ACCENT), ("active", ACCENT)])
        st.configure("TCheckbutton", background=CARD, foreground=TEXT_SOFT, font=FONT,
                     focuscolor=CARD)
        st.map("TCheckbutton", background=[("active", CARD), ("disabled", CARD)],
               foreground=[("disabled", MUTED)])

        # 下拉列表（Combobox popdown）也使用浅色主题
        self.root.option_add("*TCombobox*Listbox.background", WHITE)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_SOFT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", ACCENT_DARK)
        self.root.option_add("*TCombobox*Listbox.font", "{Microsoft YaHei UI} 10")

    # ---------- 骨架
    def _build(self):
        root = self.root
        root.title("Strata 启动器")
        root.configure(bg=BG)
        # Device-pixel geometry: the 1180x780 logical window becomes 1770x1170
        # at 150%.  Centre it on the current screen and only shrink if the
        # desktop is physically smaller than the wanted window.
        scr_w, scr_h = root.winfo_screenwidth(), root.winfo_screenheight()
        win_w = min(S(1180), max(S(640), scr_w - S(80)))
        win_h = min(S(780), max(S(520), scr_h - S(100)))
        pos_x = max(0, (scr_w - win_w) // 2)
        pos_y = max(0, (scr_h - win_h) // 2 - S(20))
        root.geometry("%dx%d+%d+%d" % (win_w, win_h, pos_x, pos_y))
        # The minimum may never exceed the initial window (or the desktop), so
        # a small physical screen at 200% can still shrink instead of clipping.
        root.minsize(min(S(980), win_w, max(S(640), scr_w - S(40))),
                     min(S(640), win_h, max(S(480), scr_h - S(60))))
        root.bind("<F11>", self._toggle_fullscreen)
        root.bind("<Escape>", self._escape_fullscreen)
        self.current = None
        self._hover_key = None
        self._kv_rows = {}

        side = tk.Frame(root, bg=SIDEBAR, width=SIDEBAR_W)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(root, bg=LINE, width=max(1, S(1))).pack(side="left", fill="y")

        main = tk.Frame(root, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        # 品牌区：三层层叠山形 + Strata 字标
        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=S(20), pady=(S(22), S(12)))
        logo = tk.Canvas(brand, width=S(42), height=S(42), bg=SIDEBAR, highlightthickness=0)
        logo.pack(side="left")
        self._draw_logo(logo)
        brand_text = tk.Frame(brand, bg=SIDEBAR)
        brand_text.pack(side="left", padx=(S(10), 0))
        tk.Label(brand_text, text="Strata", bg=SIDEBAR, fg=TEXT, font=FONT_BRAND,
                 anchor="w").pack(anchor="w")
        tk.Label(brand_text, text="模型启动器", bg=SIDEBAR, fg=MUTED,
                 font=(FONT_FAMILY, 9), anchor="w").pack(anchor="w", pady=(S(1), 0))

        # 侧栏底部提示卡（始终贴底）
        tip = RoundedCard(side, bg=SIDEBAR, fill=SUBTLE_BG, outline=SUBTLE_LINE, radius=S(12),
                          padx=S(13), pady=S(11), shadow=0)
        tip.pack(side="bottom", fill="x", padx=S(14), pady=(0, S(16)))
        tb = tip.body
        th = tk.Frame(tb, bg=SUBTLE_BG)
        th.pack(fill="x")
        dot = tk.Canvas(th, width=S(8), height=S(8), bg=SUBTLE_BG, highlightthickness=0)
        dot.pack(side="left", padx=(0, S(6)), pady=(S(4), 0))
        dot.create_oval(S(1), S(1), S(7), S(7), fill=ACCENT, outline="")
        tk.Label(th, text="小提示", bg=SUBTLE_BG, fg=TEXT_SOFT, font=FONT_S_BOLD,
                 anchor="w").pack(side="left")
        tip_label = tk.Label(tb, text="修改即时保存。\n“服务器”页可预览参数。",
                             bg=SUBTLE_BG, fg=MUTED, font=FONT_S, anchor="w", justify="left")
        tip_label.pack(fill="x", pady=(S(6), 0))
        _responsive_wrap(tip_label, tb)

        # 导航分组与导航项
        for gi, (group, items) in enumerate(NAV_GROUPS):
            tk.Label(side, text=group, bg=SIDEBAR, fg=MUTED, font=FONT_S_BOLD,
                     anchor="w").pack(fill="x", padx=S(26),
                                      pady=(S(4) if gi == 0 else S(16), S(6)))
            for key, label in items:
                self._nav_item(side, key, label)

        # 顶部：页面标题/说明 + 状态徽章 + 操作按钮
        header = tk.Frame(main, bg=BG)
        header.pack(side="top", fill="x", padx=PAGE_PAD, pady=(S(14), S(10)))
        right = tk.Frame(header, bg=BG)
        right.pack(side="right", anchor="n", padx=(S(18), 0))
        self.badge = StatusBadge(right, text="未运行", tone="idle")
        self.badge.pack(side="left", padx=(0, S(12)), pady=(S(3), 0))
        self.btn_bench = ttk.Button(right, text="测速", command=self._bench)
        self.btn_stop = ttk.Button(right, text="停止", style="Danger.TButton", command=self._stop)
        self.btn_start = ttk.Button(right, text="启动", style="Accent.TButton", command=self._start)
        self.btn_bench.pack(side="left", padx=(0, S(8)))
        self.btn_stop.pack(side="left", padx=(0, S(8)))
        self.btn_start.pack(side="left")

        left = tk.Frame(header, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        title_row = tk.Frame(left, bg=BG)
        title_row.pack(fill="x")
        mark = tk.Canvas(title_row, width=S(4), height=S(20), bg=BG, highlightthickness=0)
        mark.pack(side="left", padx=(0, S(10)), pady=(S(6), 0))
        _round_rect(mark, 0, 0, S(4), S(20), S(2), fill=ACCENT, outline="")
        self.page_title = tk.Label(title_row, text="", bg=BG, fg=TEXT, font=FONT_H, anchor="w")
        self.page_title.pack(side="left")
        self.page_sub = tk.Label(left, text="", bg=BG, fg=MUTED, font=FONT_SUB,
                                 anchor="w", justify="left")
        self.page_sub.pack(fill="x", pady=(S(5), 0))
        _responsive_wrap(self.page_sub, left)
        self.head_info = tk.Label(left, text="", bg=BG, fg=ACCENT_DARK, font=FONT_S,
                                  anchor="w", justify="left")
        _responsive_wrap(self.head_info, left)

        # 底部状态栏
        bar = tk.Frame(main, bg=FOOTER_BG, height=S(34))
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        tk.Frame(bar, bg=LINE, height=max(1, S(1))).pack(side="top", fill="x")
        foot = tk.Frame(bar, bg=FOOTER_BG)
        foot.pack(fill="both", expand=True)
        self.status = tk.Label(foot, text="就绪", bg=FOOTER_BG, fg=MUTED, font=FONT_S,
                               anchor="w", padx=PAGE_PAD)
        self.status.pack(side="left", fill="y")
        self.status_r = tk.Label(foot, text="", bg=FOOTER_BG, fg=MUTED, font=FONT_S,
                                 anchor="e", padx=PAGE_PAD)
        self.status_r.pack(side="right", fill="y")

        # 页面内容
        self.content = tk.Frame(main, bg=BG)
        self.content.pack(side="top", fill="both", expand=True)
        for key in NAV_ORDER:
            if key == "console":
                page = tk.Frame(self.content, bg=BG)
                page.place(relx=0, rely=0, relwidth=1, relheight=1)
                padded = tk.Frame(page, bg=BG)
                padded.pack(fill="both", expand=True, padx=PAGE_PAD, pady=(0, S(14)))
                self.pages[key] = page
                self._page_console(padded)
            else:
                page = ScrollPage(self.content, bg=BG, padx=PAGE_PAD)
                page.place(relx=0, rely=0, relwidth=1, relheight=1)
                self.pages[key] = page
                getattr(self, "_page_" + key)(page.body)
        self._show("model")
        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _draw_logo(self, c):
        c.delete("all")
        _round_rect(c, S(1), S(4), S(41), S(42), S(11), fill=LOGO_SHADOW, outline="")
        _round_rect(c, S(1), S(1), S(41), S(39), S(11), fill=ACCENT, outline="")
        c.create_polygon(S(21), S(9), S(32), S(15), S(21), S(21), S(10), S(15),
                         fill=WHITE, outline="")
        c.create_line(S(10), S(21), S(21), S(27), S(32), S(21), fill=LOGO_MID, width=SF(2.4),
                      capstyle="round", joinstyle="round")
        c.create_line(S(10), S(27), S(21), S(33), S(32), S(27), fill=LOGO_LOW, width=SF(2.4),
                      capstyle="round", joinstyle="round")

    def _nav_item(self, parent, key, label):
        c = tk.Canvas(parent, height=S(40), bg=SIDEBAR, highlightthickness=0, bd=0,
                      cursor="hand2")
        c.pack(fill="x", padx=S(12), pady=S(1))
        self.nav[key] = c
        c.bind("<Button-1>", lambda e, k=key: self._show(k))
        c.bind("<Enter>", lambda e, k=key: self._hover(k, True))
        c.bind("<Leave>", lambda e, k=key: self._hover(k, False))
        c.bind("<Configure>", lambda e, k=key: self._draw_nav(k))
        self._draw_nav(key)

    def _draw_nav(self, key):
        c = self.nav.get(key)
        if c is None:
            return
        try:
            w = c.winfo_width()
            h = c.winfo_height()
        except tk.TclError:
            return
        if w <= 1:
            w = SIDEBAR_W - S(24)
        if h <= 1:
            h = S(40)
        try:
            c.delete("all")
            active = getattr(self, "current", None) == key
            hover = getattr(self, "_hover_key", None) == key
            if active:
                _round_rect(c, 0, S(1), w, h - S(1), S(10), fill=ACCENT_SOFT, outline="")
                _round_rect(c, 0, h / 2.0 - S(8), SF(3.5), h / 2.0 + S(8), S(1.7),
                            fill=ACCENT, outline="")
                fg, ico = ACCENT_DARK, ACCENT
            elif hover:
                _round_rect(c, 0, S(1), w, h - S(1), S(10), fill=NAV_HOVER, outline="")
                fg, ico = TEXT, NAV_HOVER_ICON
            else:
                fg, ico = NAV_FG, NAV_ICON
            _nav_icon(c, key, S(20), (h - S(20)) / 2.0, ico)
            c.create_text(S(48), h / 2.0 + SF(0.5), text=NAV_LABELS.get(key, key), anchor="w",
                          fill=fg, font=FONT_NAV_BOLD if active else FONT_NAV)
        except tk.TclError:
            pass

    def _hover(self, key, on):
        if getattr(self, "current", None) == key:
            return
        prev = getattr(self, "_hover_key", None)
        if on:
            self._hover_key = key
            if prev and prev != key:
                self._draw_nav(prev)
        elif prev == key:
            self._hover_key = None
        self._draw_nav(key)

    def _show(self, key):
        if key not in self.pages:
            return
        self.current = key
        self._hover_key = None
        for k in self.nav:
            self._draw_nav(k)
        title, sub = PAGE_META.get(key, (NAV_LABELS.get(key, key), ""))
        self.page_title.configure(text=title)
        self.page_sub.configure(text=sub)
        page = self.pages[key]
        page.tkraise()
        if hasattr(page, "refresh_scroll"):
            page.refresh_scroll()
        if key == "mtp":
            self._refresh_derived()

    def _on_mousewheel(self, event):
        page = self.pages.get(getattr(self, "current", ""))
        if isinstance(page, ScrollPage) and page.scrollable:
            if isinstance(event.widget, tk.Text) and self.current == "console":
                return None
            page.scroll_by(event.delta)
            return "break"
        return None

    # ---------- 窗口模式（全屏仅影响窗口，不改变任何设置）
    def _toggle_fullscreen(self, event=None):
        self._fullscreen = not self._fullscreen
        try:
            self.root.attributes("-fullscreen", self._fullscreen)
        except tk.TclError:
            self._fullscreen = False
        return "break"

    def _escape_fullscreen(self, event=None):
        if self._fullscreen:
            self._fullscreen = False
            try:
                self.root.attributes("-fullscreen", False)
            except tk.TclError:
                pass
            return "break"
        return None

    def _set_head_info(self, text):
        text = text or ""
        if text:
            self.head_info.configure(text=text)
            if not self.head_info.winfo_manager():
                self.head_info.pack(fill="x", pady=(S(6), 0))
        else:
            self.head_info.configure(text="")
            self.head_info.pack_forget()

    # ---------- 组件
    def _make_card(self, parent, title, sub=None, **opts):
        opts.setdefault("bg", BG)
        card = RoundedCard(parent, **opts)
        inner = card.body
        head = tk.Frame(inner, bg=CARD)
        head.pack(fill="x")
        mark = tk.Canvas(head, width=S(4), height=S(14), bg=CARD, highlightthickness=0)
        mark.pack(side="left", padx=(0, S(8)), pady=(S(4), 0))
        _round_rect(mark, 0, 0, S(4), S(14), S(2), fill=ACCENT, outline="")
        tk.Label(head, text=title, bg=CARD, fg=TEXT, font=FONT_CARD, anchor="w").pack(side="left")
        if sub:
            lbl = tk.Label(inner, text=sub, bg=CARD, fg=MUTED, font=FONT_S, anchor="w",
                           justify="left")
            lbl.pack(fill="x", pady=(S(5), 0))
            _responsive_wrap(lbl, inner)
        body = tk.Frame(inner, bg=CARD)
        body.pack(fill="x", pady=(S(12), 0))
        return card, body, inner

    def _card(self, parent, title, sub=None, **opts):
        card, body, _ = self._make_card(parent, title, sub, **opts)
        card.pack(fill="x", pady=(0, CARD_GAP))
        return body

    def _row(self, parent, label, key, kind="entry", values=None, hint=None, browse=None,
             width=None, label_w=None, hint_indent=True):
        # label_w is a logical pixel width (126 on the server page).
        lw = S(label_w) if label_w else FORM_LABEL_W
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", pady=(0, S(7)))
        holder = tk.Frame(row, bg=CARD, width=lw, height=S(32))
        holder.pack(side="left")
        holder.pack_propagate(False)
        tk.Label(holder, text=label, bg=CARD, fg=TEXT_SOFT, font=FONT,
                 anchor="w").pack(fill="both", expand=True)
        if kind == "check":
            v = tk.BooleanVar(value=bool(self.settings.get(key)))
            cmd = self._on_thinking_toggle if key == "thinking" else self._changed
            w = CheckField(row, v, command=cmd, bg=CARD)
            w.pack(side="left")
        elif kind == "combo":
            v = tk.StringVar(value=str(self.settings.get(key) or ""))
            w = ttk.Combobox(row, textvariable=v, values=values or [], state="readonly",
                             width=width or 16)
            w.pack(side="left")
            cmd = self._on_effort_change if key == "effort" else (lambda e: self._changed())
            w.bind("<<ComboboxSelected>>", cmd)
        else:
            v = tk.StringVar(value=str(self.settings.get(key) or ""))
            if width:
                w = ttk.Entry(row, textvariable=v, width=width)
                w.pack(side="left")
            else:
                w = ttk.Entry(row, textvariable=v, width=46)
                w.pack(side="left", fill="x", expand=True)
            v.trace_add("write", lambda *a: self._changed())
            if browse:
                ttk.Button(row, text="浏览", style="Ghost.TButton",
                           command=lambda k=key, b=browse: self._browse(k, b)).pack(
                               side="left", padx=(S(8), 0))
        self.vars[key] = v
        if hint:
            h = tk.Label(parent, text=hint, bg=CARD, fg=MUTED, font=FONT_S, anchor="w",
                         justify="left")
            if hint_indent:
                h.pack(fill="x", padx=(lw + S(14), 0), pady=(0, S(8)))
                _responsive_wrap(h, parent, reserved=lw + S(14))
            else:
                h.pack(fill="x", pady=(0, S(8)))
                _responsive_wrap(h, parent, reserved=0)
        return v

    def _browse(self, key, kind):
        cur = self.vars[key].get()
        if kind == "dir":
            p = filedialog.askdirectory(initialdir=str(Path(cur).parent) if cur else str(MODEL_DIR or Path.home()))
        else:
            p = filedialog.askopenfilename(initialdir=str(Path(cur).parent) if cur else str(MODEL_DIR or Path.home()))
        if p:
            self.vars[key].set(p.replace("/", "\\"))

    def _meta_label(self, parent, last=False):
        lbl = tk.Label(parent, text="", bg=CARD, fg=MUTED, font=FONT_S, anchor="w")
        lbl.pack(fill="x", padx=(FORM_HINT_INDENT, 0), pady=(0, 0 if last else S(10)))
        return lbl

    def _empty_note(self, parent, text):
        box = tk.Frame(parent, bg=SUBTLE_BG)
        box.pack(fill="x")
        outer = tk.Frame(box, bg=SUBTLE_BG)
        outer.pack(fill="x", padx=S(14), pady=S(12))
        dot = tk.Canvas(outer, width=S(14), height=S(14), bg=SUBTLE_BG, highlightthickness=0)
        dot.pack(side="left", padx=(0, S(8)), pady=(S(2), 0))
        dot.create_oval(S(3), S(3), S(11), S(11), fill=EMPTY_DOT, outline="")
        lbl = tk.Label(outer, text=text, bg=SUBTLE_BG, fg=MUTED, font=FONT_S, anchor="w",
                       justify="left")
        lbl.pack(side="left", fill="x", expand=True)
        _responsive_wrap(lbl, outer, reserved=S(32))
        return box

    def _cell(self, parent, text, width, *, fg=MUTED, bg=CARD, font=FONT_S, height=22):
        # width/height arrive as logical pixels; table column widths stay logical.
        holder = tk.Frame(parent, bg=bg, width=S(width), height=S(height))
        holder.pack(side="left")
        holder.pack_propagate(False)
        lbl = tk.Label(holder, text=text, bg=bg, fg=fg, font=font, anchor="w")
        lbl.pack(fill="both", expand=True)
        return holder, lbl

    def _sync_kv_selection(self):
        current = str(self.settings.get("kv") or "")
        for k, (rowf, cells) in getattr(self, "_kv_rows", {}).items():
            selected = k == current
            bg = ACCENT_SOFT if selected else CARD
            try:
                rowf.configure(bg=bg)
                for holder, lbl in cells:
                    holder.configure(bg=bg)
                    lbl.configure(bg=bg)
                if cells:
                    cells[0][1].configure(fg=ACCENT_DARK if selected else TEXT)
                    for holder, lbl in cells[1:]:
                        lbl.configure(fg=TEXT_SOFT if selected else MUTED)
            except tk.TclError:
                pass

    def _kv(self, parent, pairs):
        for i, (k, v) in enumerate(pairs):
            r = tk.Frame(parent, bg=CARD)
            r.pack(fill="x")
            r.columnconfigure(0, minsize=S(146))
            r.columnconfigure(1, weight=1)
            tk.Label(r, text=k, bg=CARD, fg=MUTED, font=FONT_S, anchor="w",
                     justify="left").grid(row=0, column=0, sticky="w", pady=S(6),
                                          padx=(0, S(10)))
            val = tk.Label(r, text=v, bg=CARD, fg=TEXT, font=FONT, anchor="w", justify="left")
            val.grid(row=0, column=1, sticky="w", pady=S(6))
            _responsive_wrap(val, r, reserved=S(158))
            if i < len(pairs) - 1:
                tk.Frame(parent, bg=DIVIDER, height=max(1, S(1))).pack(fill="x")

    # ---------- 各页
    def _page_model(self, p):
        c = self._card(p, "模型文件", "引擎用 --model 读主包，用 --ple-gguf 读 n-gram 表；这两个是必需的。")
        self._row(c, "模型文件", "model", browse="file")
        self.lbl_model = self._meta_label(c)
        self._row(c, "PLE 表", "ple", browse="file")
        self.lbl_ple = self._meta_label(c)
        self._row(c, "分词器目录", "tokenizer", browse="dir")
        self.lbl_tok = self._meta_label(c, last=True)
        c2 = self._card(p, "MTP 草稿层文件", "只在草稿器选择 MTP（或作为 DFlash2 的回退）时才会用到。")
        self._row(c2, "MTP 文件", "mtp_file", browse="file")
        self.lbl_mtp = self._meta_label(c2, last=True)
        c3 = self._card(p, "图片阅读（Vision）",
                        "如果模型目录附带了 Qwen4-35B-A3B-Vision.strata，可在这里启用图片阅读（供连接本服务的 API / 聊天客户端使用）。"
                        "q4-lite 只通过 --vision <文件> 启用，不使用运行配置的 vision 段。")
        self._row(c3, "启用图片阅读", "vision", kind="check",
                  hint="关闭 = 不发送 --vision；开启时把 Vision.strata 的路径传给引擎。")
        self._row(c3, "Vision 文件", "vision_file", browse="file")
        self.lbl_vision = self._meta_label(c3)
        self._row(c3, "阅读设备", "vision_device", kind="combo",
                  values=list(VISION_DEVICES), width=10,
                  hint="auto = 引擎自动（首图尝试 GPU，放不下再 CPU）；cpu 最省显存；gpu 会占用专家/KV 的显存。")
        self._row(c3, "最大像素", "vision_max_pixels", width=10,
                  hint="可选：--vision-max-pixels N；留空 = 引擎默认。值越小图片 token 越少、编码越快，细节也越少。")

    def _page_vram(self, p):
        c = self._card(p, "显存与内存预留",
                       "留空 = 不发送该参数，由服务器决定。显存预留留空时，服务器会按 Windows 显示卡规则补 1536 MB。")
        self._row(c, "显存预留", "vram_reserve", width=12,
                  hint="单位 MB（--vram-reserve）。给显示驱动和其他程序留的显存；显存较紧时可从 640 MB 起试。填写后服务器会原样保留，不再自动抬高。")
        self._row(c, "内存预留", "ram_reserve", width=12,
                  hint="单位 MiB（--ram-reserve-mib）。留空时服务器按物理内存的 20% 自动保留（随总内存变化，不是固定值）；填 0 表示显式关闭预留，不是自动。")
        self._row(c, "GPU 设备", "device", width=10,
                  hint="nvidia-smi 里的编号；多卡用英文逗号分隔（如 0 或 0,1）。它写入运行配置的 gpu，由服务器通过 CUDA_VISIBLE_DEVICES 传入，不再作为 --device 发给引擎。")
        row = tk.Frame(p, bg=BG)
        row.pack(fill="x", pady=(0, CARD_GAP))
        row.columnconfigure(0, weight=4, uniform="vram")
        row.columnconfigure(1, weight=5, uniform="vram")
        row.rowconfigure(0, weight=1)
        c2, b2, _ = self._make_card(row, "显存实测", "从引擎日志里读出的真实分配，引擎启动后才有内容。")
        c2.grid(row=0, column=0, sticky="nsew", padx=(0, S(7)))
        c3, b3, _ = self._make_card(row, "提示", "启动检查与参数提醒。")
        c3.grid(row=0, column=1, sticky="nsew", padx=(S(7), 0))
        self.vram_box = tk.Frame(b2, bg=CARD)
        self.vram_box.pack(fill="x")
        self.bar = tk.Canvas(b2, height=S(10), bg=CARD, highlightthickness=0)
        self.bar.pack(fill="x", pady=(S(10), 0))
        self.bar.pack_forget()
        self.bar.bind("<Configure>", lambda e: self._draw_vram_bar())
        self.warn_box = tk.Frame(b3, bg=CARD)
        self.warn_box.pack(fill="x")
        self._render_vram(None)

    def _page_ctx(self, p):
        c = self._card(p, "上下文", "留空 = 交给引擎决定。")
        self._row(c, "上下文", "max_ctx", width=14,
                  hint="单位 token。Qwen4 原生支持到 1,048,576（1M）；长上下文会占用更多 KV 显存，建议配合 q4_0 与更小的显存预留，并用测速确认稳定。")
        chips = tk.Frame(c, bg=CARD)
        chips.pack(fill="x", padx=(FORM_HINT_INDENT, 0), pady=(0, S(4)))
        for v, label in ((8192, "8K"), (16384, "16K"), (32768, "32K"), (65536, "64K"),
                         (131072, "128K"), (262144, "256K"), (524288, "512K"), (1048576, "1M")):
            ttk.Button(chips, text=label, style="Chip.TButton",
                       command=lambda v=v: self.vars["max_ctx"].set(str(v))).pack(
                           side="left", padx=(0, S(6)))
        c2 = self._card(p, "KV 精度", "KL 是相对 fp16 的实测漂移（官方在 UD-Q4_K_XL + A6000 上测的）。")
        self._row(c2, "KV 精度", "kv", kind="combo", values=KV_ORDER)
        tbl = tk.Frame(c2, bg=CARD)
        tbl.pack(fill="x", pady=(S(8), S(2)))
        widths = (58, 108, 98, 86, 236)
        head = tk.Frame(tbl, bg=SUBTLE_BG, padx=S(10), pady=S(6))
        head.pack(fill="x")
        for text, w in zip(("格式", "KL（对 fp16）", "字节/token", "32K 占用", "说明"), widths):
            self._cell(head, text, w, fg=MUTED, bg=SUBTLE_BG, font=FONT_S_BOLD, height=22)
        for r, k in enumerate(KV_ORDER, start=1):
            kl, by, note = KV_INFO[k]
            rowf = tk.Frame(tbl, bg=CARD, padx=S(10), pady=S(5))
            rowf.pack(fill="x")
            cells = []
            for i, val in enumerate((k, "%.4f" % kl, "{:,}".format(by),
                                     "%.2f GB" % (by * 32768 / 1e9), note)):
                cells.append(self._cell(rowf, val, widths[i],
                                        fg=TEXT if i == 0 else MUTED, bg=CARD,
                                        font=MONO_S if i == 0 else FONT_S, height=22))
            self._kv_rows[k] = (rowf, cells)
            if r < len(KV_ORDER):
                tk.Frame(tbl, bg=DIVIDER, height=max(1, S(1))).pack(fill="x")

    def _page_mtp(self, p):
        c = self._card(p, "草稿器",
                       "三选一：关闭 / MTP / DFlash2。MTP 使用模型自带的草稿层，是否更快取决于模型与显卡；"
                       "DFlash2 是可选功能，默认 K=5、置信 0.5，需要单独的草稿包。")
        self._row(c, "草稿器", "drafting", kind="combo", values=list(DRAFT_MODES), width=14,
                  hint="off = 关闭；mtp = 模型自带 MTP 草稿层；dflash2 = DFlash2 草稿（需先下载官方草稿包；缺失时服务器会回退 MTP/普通解码）。")
        self._row(c, "MTP 草稿数 K", "spec", width=8,
                  hint="用于 MTP，或 DFlash2 回退到 MTP 时：合法 1–8，.strata 默认 2。更大的 K 更耗显存、收益不稳定，建议从默认值开始对比测速。DFlash2 本身使用官方默认 K=5。")
        drow = tk.Frame(c, bg=CARD)
        drow.pack(fill="x", pady=(0, S(2)))
        self.lbl_dflash = tk.Label(drow, text="", bg=CARD, fg=MUTED, font=FONT_S,
                                   anchor="w", justify="left")
        self.lbl_dflash.pack(side="left", fill="x", expand=True)
        ttk.Button(drow, text="重新检测", style="Ghost.TButton",
                   command=self._refresh_derived).pack(side="right", padx=(S(8), 0))
        self.btn_dflash_copy = ttk.Button(drow, text="复制命令", style="Ghost.TButton",
                                          command=self._copy_dflash_command)
        self.btn_dflash_copy.pack(side="right", padx=(S(8), 0))
        _responsive_wrap(self.lbl_dflash, c, reserved=S(196))
        c2 = self._card(p, "Loop（可选）", "让模型每个词想两遍：更慢，质量略高。需要 Qwen4-35B-A3B-Loop.safetensors。Loop 开启时 MTP / DFlash2 都会被关闭，且只支持单请求。")
        self._row(c2, "Loop 文件", "loop_file", browse="file",
                  hint="留空 = 不启用。文件同时写入运行配置 qwen4_loop；没有它服务器会剥掉 Loop 参数。Effort=off 时 Loop 被引擎绕过。")
        c3 = self._card(p, "并行", "官方 0.1.79 支持 --parallel 1–64；留空 = 由服务器按显卡与上下文自动决定。MTP 只在单槽活跃时触发；DFlash2 在 parallel>1 时回退 MTP；Loop 开启时强制单请求。")
        self._row(c3, "并行请求数", "parallel", width=8)

    def _page_server(self, p):
        row = tk.Frame(p, bg=BG)
        row.pack(fill="x", pady=(0, CARD_GAP))
        row.columnconfigure(0, weight=1, uniform="server")
        row.columnconfigure(1, weight=1, uniform="server")
        row.rowconfigure(0, weight=1)
        c1, b1, _ = self._make_card(row, "服务", "本地服务的监听端口、思考强度与开关。")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, S(7)))
        self._row(b1, "端口", "port", width=10, label_w=126, hint_indent=False)
        self._row(b1, "思考强度", "effort", kind="combo", values=list(EFFORTS),
                  label_w=126, hint_indent=False,
                  hint="官方 effort：off / low / high / xhigh（官方默认 high）。这是 Qwen4 真正生效的档位。")
        self._row(b1, "思考", "thinking", kind="check", label_w=126, hint_indent=False,
                  hint="兼容旧配置的开关：取消勾选会把思考强度设为 off；设成 low/high/xhigh 会自动勾选。")
        self._row(b1, "思考预算", "reasoning_budget_tokens", width=10, label_w=126, hint_indent=False,
                  hint="限制每个请求的思考 token；留空或 0 = 不限制（请求可覆盖），可防止思考占满输出预算。")
        c2, b2, _ = self._make_card(row, "运行选项", "对应 Strata 运行配置里的键。")
        c2.grid(row=0, column=1, sticky="nsew", padx=(S(7), 0))
        self._row(b2, "懒加载", "lazy_load", kind="check", label_w=126, hint_indent=False,
                  hint="启动时不加载模型，第一个请求才加载（仅文本）。")
        self._row(b2, "静默超时", "engine_silence_s", width=10, label_w=126, hint_indent=False,
                  hint="引擎多久没出声就结束这次请求（秒）。留空 = 300。")
        self._row(b2, "API 监视", "api_monitor", kind="check", label_w=126, hint_indent=False,
                  hint="在内存里保留最近 100 次请求的提示和回答，供 /api-monitor 查看。")
        self._row(b2, "启动后开浏览器", "open_browser", kind="check", label_w=126, hint_indent=False,
                  hint="启动服务器时传入 --open；只在配置里写 open_browser:true 不会打开浏览器。")
        self._row(b2, "空闲卸载", "idle_unload_s", width=10, label_w=126, hint_indent=False,
                  hint="空闲多少秒后卸载模型，下个请求重新加载；留空或 0 = 永不卸载。需要给其他程序让出显存时有用，重载需等待。")
        samp = self._card(p, "采样默认值（可选）",
                          "只影响没有显式传采样参数的请求，请求自己的值优先。留空 = 使用 Qwen4 模型卡默认"
                          "（thinking 1.0 / 0.95 / 20，non-thinking 0.7 / 0.8 / 20，min_p=0）。")
        grid = tk.Frame(samp, bg=CARD)
        grid.pack(fill="x", pady=(0, S(6)))
        for i, (key, label) in enumerate((("temperature", "temperature"), ("top_p", "top_p"),
                                          ("top_k", "top_k"), ("min_p", "min_p"))):
            grid.columnconfigure(i, weight=1)
            col = tk.Frame(grid, bg=CARD)
            col.grid(row=0, column=i, sticky="ew", padx=(0, S(16) if i < 3 else 0))
            tk.Label(col, text=label, bg=CARD, fg=TEXT_SOFT, font=FONT_S,
                     anchor="w").pack(fill="x", pady=(0, S(4)))
            var = tk.StringVar(value=str(self.settings.get(key) or ""))
            ttk.Entry(col, textvariable=var, width=12).pack(fill="x")
            var.trace_add("write", lambda *a: self._changed())
            self.vars[key] = var
        tk.Label(samp, text="范围：temperature ≥0；top_p (0, 1]；top_k 1–64；min_p [0, 1]。修改后对新请求生效。",
                 bg=CARD, fg=MUTED, font=FONT_S, anchor="w", justify="left").pack(fill="x")
        c3 = self._card(p, "将要发送的引擎参数",
                        "未运行时只列显式设置且被 0.1.79 引擎接受的项；运行中显示服务器实际追加后的 argv。GPU 通过运行配置 gpu / CUDA_VISIBLE_DEVICES 选择，不在 argv 里；服务器还会自动补全显存/内存预留与并行默认值。")
        self.preview = tk.Text(c3, height=3, bg=CODE_BG, fg=CODE_FG, font=MONO_S, wrap="word",
                               relief="flat", borderwidth=0, highlightthickness=1,
                               highlightbackground=CODE_BORDER, highlightcolor=ACCENT,
                               padx=S(14), pady=S(11), insertbackground=TEXT,
                               selectbackground=SELECT_BG, selectforeground=TEXT,
                               spacing1=S(2), spacing3=S(2))
        self.preview.pack(fill="x")
        self.preview.configure(state="disabled")
        self.preview.bind("<Configure>", lambda e: self.root.after_idle(self._fit_preview))

    def _page_console(self, p):
        bar_card = RoundedCard(p, bg=BG, fill=CARD, outline=LINE, radius=S(12),
                               padx=S(14), pady=S(10), shadow=S(3))
        bar_card.pack(fill="x", pady=(0, S(12)))
        bar = bar_card.body
        self.btn_pause = ttk.Button(bar, text="暂停", style="Ghost.TButton", command=self._toggle_pause)
        self.btn_pause.pack(side="left")
        ttk.Button(bar, text="清空", style="Ghost.TButton", command=self._clear_log).pack(
            side="left", padx=(S(6), 0))
        ttk.Button(bar, text="复制", style="Ghost.TButton", command=self._copy_log).pack(
            side="left", padx=(S(6), 0))
        ttk.Button(bar, text="导出", style="Ghost.TButton", command=self._export_log).pack(
            side="left", padx=(S(6), 0))
        right = tk.Frame(bar, bg=CARD)
        right.pack(side="right")
        tk.Label(right, text="过滤", bg=CARD, fg=MUTED, font=FONT_S).pack(
            side="left", padx=(0, S(6)))
        self.filter_var = tk.StringVar()
        e = ttk.Entry(right, textvariable=self.filter_var, width=18)
        e.pack(side="left")
        self.filter_var.trace_add("write", lambda *a: self._refilter())
        tk.Frame(right, bg=LINE, width=max(1, S(1)), height=S(18)).pack(
            side="left", padx=(S(12), S(10)))
        self.src = tk.StringVar(value="server")
        for val, label in (("server", "服务输出"), ("engine", "引擎日志")):
            ttk.Radiobutton(right, text=label, value=val, variable=self.src,
                            command=self._refilter).pack(side="left",
                                                         padx=(0 if val == "server" else S(10), 0))

        panel = RoundedPanel(p, bg=BG, fill=CONSOLE_BG, outline=CONSOLE_BORDER,
                             radius=S(14), inset=S(10), shadow=S(4))
        panel.pack(fill="both", expand=True)
        inner = panel.body
        top = tk.Frame(inner, bg=CONSOLE_BG)
        top.pack(fill="x", padx=S(14), pady=(S(9), S(7)))
        dot = tk.Canvas(top, width=S(8), height=S(8), bg=CONSOLE_BG, highlightthickness=0)
        dot.pack(side="left", padx=(0, S(8)), pady=(S(4), 0))
        dot.create_oval(S(1), S(1), S(7), S(7), fill=CONSOLE_DOT, outline="")
        tk.Label(top, text="实时输出", bg=CONSOLE_BG, fg=CONSOLE_MUTED, font=MONO_S).pack(side="left")
        tk.Label(top, text="只读 · 自动滚动", bg=CONSOLE_BG, fg=CONSOLE_DIM,
                 font=(FONT_FAMILY, 9)).pack(side="right")
        tk.Frame(inner, bg=CONSOLE_BORDER, height=max(1, S(1))).pack(fill="x", padx=S(14))
        term = tk.Frame(inner, bg=CONSOLE_BG)
        term.pack(fill="both", expand=True)
        term.rowconfigure(0, weight=1)
        term.columnconfigure(0, weight=1)
        self.console = tk.Text(term, bg=CONSOLE_BG, fg=CONSOLE_TEXT, font=MONO, wrap="none",
                               relief="flat", borderwidth=0, highlightthickness=0,
                               padx=S(14), pady=S(10), state="disabled",
                               insertbackground=CONSOLE_TEXT,
                               selectbackground=CONSOLE_SELECT, selectforeground=WHITE,
                               spacing1=S(2), spacing3=S(2))
        vs = SlimScrollbar(term, orient="vertical", command=self.console.yview,
                           bg=CONSOLE_BG, track=SCROLL_TRACK_DARK, thumb=SCROLL_THUMB_DARK,
                           hover=SCROLL_HOVER_DARK, active=SCROLL_ACTIVE_DARK)
        hs = SlimScrollbar(term, orient="horizontal", command=self.console.xview,
                           bg=CONSOLE_BG, track=SCROLL_TRACK_DARK, thumb=SCROLL_THUMB_DARK,
                           hover=SCROLL_HOVER_DARK, active=SCROLL_ACTIVE_DARK)
        self.console.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.console.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.console.tag_configure("err", foreground=CONSOLE_BAD)
        self.console.tag_configure("warn", foreground=CONSOLE_WARN)
        self.console.tag_configure("ok", foreground=CONSOLE_OK)
        self.console.tag_configure("dim", foreground=CONSOLE_DIM)
        self.console_hint = tk.Label(term, text="暂无日志输出\n启动引擎或切换到“引擎日志”后，这里会实时显示内容。",
                                     bg=CONSOLE_BG, fg=CONSOLE_DIM, font=FONT_S, justify="center")
        self.console_hint.place(relx=0.5, rely=0.42, anchor="center")
        self._sync_console_hint()

    def _page_bench(self, p):
        c = self._card(p, "测速参数", "发一条提示、生成一段 token，直接读引擎返回的实测速度。")
        r = tk.Frame(c, bg=CARD)
        r.pack(fill="x")

        def field(label, var, width, padx=0):
            box = tk.Frame(r, bg=CARD)
            box.pack(side="left", padx=(S(padx), 0))
            tk.Label(box, text=label, bg=CARD, fg=TEXT_SOFT, font=FONT_S,
                     anchor="w").pack(fill="x", pady=(0, S(6)))
            ttk.Entry(box, textvariable=var, width=width).pack()

        self.bench_prompt = tk.StringVar(value="1024")
        field("提示长度（tokens）", self.bench_prompt, 12)
        self.bench_out = tk.StringVar(value="64")
        field("生成 token", self.bench_out, 9, padx=18)
        self.btn_bench_page = ttk.Button(r, text="测速", style="Accent.TButton", command=self._bench)
        self.btn_bench_page.pack(side="left", anchor="s", padx=(S(18), 0))
        hint = tk.Label(c, text="提示长度范围 1–1,048,576 token，生成 token 范围 1–131,072；发起前请确保引擎已运行。",
                        bg=CARD, fg=MUTED, font=FONT_S, anchor="w", justify="left")
        hint.pack(fill="x", pady=(S(12), 0))
        _responsive_wrap(hint, c)
        c2 = self._card(p, "结果", "每次测速都会追加一行。")
        self.bench_box = tk.Frame(c2, bg=CARD)
        self.bench_box.pack(fill="x")
        self._card(p, "读数说明",
                   "预填充对应提示处理速度，生成对应逐 token 解码速度；“草稿接受”显示实际接受的草稿数 / 草稿总数，未启用 MTP 时显示“未打草稿”。表格展示最近 12 条记录。")

    def _page_preset(self, p):
        c = self._card(p, "内置预设", "点一下就套用；套用后仍然可以继续改单个参数。")
        grid = tk.Frame(c, bg=CARD)
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="preset")
        grid.columnconfigure(1, weight=1, uniform="preset")
        tile_bg = FIELD
        for i, (name, desc, values) in enumerate(BUILTIN_PRESETS):
            row_i, col_i = divmod(i, 2)
            tile = RoundedCard(grid, bg=CARD, fill=tile_bg, outline=SUBTLE_LINE, radius=S(12),
                               padx=S(16), pady=S(10), shadow=0)
            tile.grid(row=row_i, column=col_i, sticky="nsew",
                      padx=(0, S(6)) if col_i == 0 else (S(6), 0), pady=(0, S(8)))
            tb = tile.body
            top = tk.Frame(tb, bg=tile_bg)
            top.pack(fill="x")
            ttk.Button(top, text="套用", style="Ghost.TButton",
                       command=lambda v=values, n=name: self._apply_preset(v, n)).pack(side="right")
            tk.Label(top, text=name, bg=tile_bg, fg=TEXT, font=FONT_B,
                     anchor="w").pack(side="left")
            if i == 0:
                Pill(top, "推荐", bg=tile_bg).pack(side="left", padx=(S(8), 0))
            desc_lbl = tk.Label(tb, text=desc, bg=tile_bg, fg=MUTED, font=FONT_S,
                                anchor="nw", justify="left", height=2)
            desc_lbl.pack(fill="x", pady=(S(5), 0))
            _responsive_wrap(desc_lbl, tb)
        c2 = self._card(p, "我的预设", "保存在 config/presets/，可以导出到别的机器。")
        self.preset_box = tk.Frame(c2, bg=CARD)
        self.preset_box.pack(fill="x")
        r = tk.Frame(c2, bg=CARD)
        r.pack(fill="x", pady=(S(10), 0))
        self.preset_name = tk.StringVar()
        ttk.Entry(r, textvariable=self.preset_name, width=24).pack(side="left")
        ttk.Button(r, text="保存当前设置为预设", style="Accent.TButton",
                   command=self._save_preset).pack(side="left", padx=(S(8), 0))
        ttk.Button(r, text="导入预设文件", style="Ghost.TButton",
                   command=self._import_preset).pack(side="left", padx=(S(8), 0))
        self._render_presets()

    # ---------- 数据
    def _fill(self):
        self._filling = True
        try:
            for k, v in self.vars.items():
                try:
                    if isinstance(v, tk.BooleanVar):
                        v.set(bool(self.settings.get(k)))
                    else:
                        value = self.settings.get(k, "")
                        v.set("" if value is None else str(value))
                except Exception:
                    pass
        finally:
            self._filling = False

    def _collect(self):
        s = {}
        for k, v in self.vars.items():
            s[k] = v.get()
        return s

    def _on_effort_change(self, event=None):
        effort = self.vars["effort"].get()
        self.vars["thinking"].set(effort != "off")
        self._changed()

    def _on_thinking_toggle(self):
        if not self.vars["thinking"].get():
            self.vars["effort"].set("off")
        elif self.vars["effort"].get() == "off":
            self.vars["effort"].set("high")
        self._changed()

    def _changed(self):
        if self._filling:
            return
        self.settings = normalize_settings(self._collect(), base=self.settings)
        if not self.engine.alive():
            try:
                self.engine.port = to_int(self.settings.get("port"), 8080)
            except ValueError:
                pass
        try:
            atomic_write(CONFIG_PATH, self.settings)
        except Exception as e:
            self._toast("保存配置失败：{}".format(e), True)
        self._refresh_derived()

    def _set_preview(self, text):
        try:
            if self.preview.get("1.0", "end-1c") == text:
                return
            self._preview_text = text
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", text)
            self.preview.configure(state="disabled")
            self._fit_preview()
        except tk.TclError:
            pass

    def _fit_preview(self):
        """Show all wrapped preview lines (height is in text lines, not pixels).

        The argv text grew with the Vision / sampling features and no longer
        fits the old fixed 3-line box at 150% DPI or at the minimum window
        width.  Count the wrapped display lines and grow the read-only box,
        capped so a very long running argv cannot push the page apart.
        """
        try:
            if not hasattr(self, "preview") or not self.preview.winfo_exists():
                return
            if self.preview.winfo_width() <= 1:
                return
            got = self.preview.count("1.0", "end-1c", "displaylines")
            if isinstance(got, tuple):
                got = got[0] if got else 0
            lines = max(1, min(14, int(got or 0) + 1))
            if int(str(self.preview.cget("height"))) != lines:
                self.preview.configure(height=lines)
        except (tk.TclError, ValueError):
            pass

    def _refresh_derived(self):
        s = self.settings
        m = file_info(s.get("model", ""))
        self.lbl_model.configure(
            text=(human_bytes(m["size"]) + (" · " + m["label"] if m["label"] else "")) if m["exists"] else "文件不存在",
            fg=MUTED if m["exists"] else BAD)
        pl = file_info(s.get("ple", ""))
        self.lbl_ple.configure(text=human_bytes(pl["size"]) if pl["exists"] else "文件不存在",
                               fg=MUTED if pl["exists"] else BAD)
        tk = file_info(s.get("tokenizer", ""), want_dir=True)
        self.lbl_tok.configure(text=(human_bytes(tk["size"]) + " · 目录") if tk["exists"] else "目录不存在",
                               fg=MUTED if tk["exists"] else BAD)
        vi = file_info(s.get("vision_file", ""))
        self.lbl_vision.configure(text=(human_bytes(vi["size"]) + " · Vision 文件") if vi["exists"] else "文件不存在",
                                  fg=MUTED if vi["exists"] else BAD)
        self._mtp_label()
        self._dflash_label()
        if self.run_state == "run" and self.running_argv:
            self._set_preview(self.running_argv)
        else:
            self._set_preview(" ".join(build_args(s)))
        warns = warnings_for(s)
        self._render_warnings(warns)
        self._sync_kv_selection()
        bads = [t for lv, t in warns if lv == "bad"]
        if bads:
            self._had_bad = True
            self._toast("有 {} 个设置错误：{}".format(len(bads), bads[0]), True)
        elif self._had_bad:
            self._had_bad = False
            self._toast("设置已可启动")

    def _mtp_label(self):
        p = text_value(self.settings, "mtp_file")
        info = file_info(p)
        if not info["exists"]:
            self.lbl_mtp.configure(text="文件不存在", fg=BAD)
            return
        key = "%s|%s" % (p, info["size"])
        if key in self._hash_failed:
            self.lbl_mtp.configure(text=human_bytes(info["size"]) + " · SHA-256 读取失败", fg=WARN)
            return
        digest = self.state.setdefault("hashes", {}).get(key)
        if digest is None:
            self.lbl_mtp.configure(text="正在计算 SHA-256…", fg=MUTED)
            if key in self._hash_inflight:
                return
            self._hash_inflight.add(key)
            def work():
                try:
                    d = sha256_of(p)
                except Exception:
                    d = ""
                self.q.put(("hash", (key, d)))
            threading.Thread(target=work, daemon=True).start()
            return
        self.lbl_mtp.configure(text=human_bytes(info["size"]) + " · " + MTP_HASHES.get(digest, "未知的 MTP 文件"),
                               fg=MUTED)

    def _dflash_label(self):
        ready, path = dflash2_pack_info(self.settings.get("model"))
        cmd = dflash2_fetch_command(self.settings.get("model"))
        self._dflash_cmd = cmd
        if ready:
            self.lbl_dflash.configure(
                text="DFlash2 草稿包：已检测到 — {}".format(path), fg=OK)
        else:
            fg = WARN if self.settings.get("drafting") == "dflash2" else MUTED
            self.lbl_dflash.configure(
                text="DFlash2 草稿包：尚未下载（期望 {}）。\n"
                     "下载命令（在终端运行，约 0.79 GB；完成后点“重新检测”）：\n"
                     "{}".format(path, cmd)
                     + "\n未就绪时启动会回退 MTP/普通解码。",
                fg=fg)

    def _copy_dflash_command(self):
        cmd = getattr(self, "_dflash_cmd", "") or dflash2_fetch_command(
            self.settings.get("model"))
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(cmd)
        except tk.TclError:
            return
        self._toast("已复制 DFlash2 下载命令")

    def _render_warnings(self, warns):
        for w in self.warn_box.winfo_children():
            w.destroy()
        if not warns:
            box = tk.Frame(self.warn_box, bg=OK_NOTE_BG)
            box.pack(fill="x")
            inner = tk.Frame(box, bg=OK_NOTE_BG)
            inner.pack(fill="x", padx=S(12), pady=S(10))
            mark = tk.Canvas(inner, width=S(16), height=S(16), bg=OK_NOTE_BG,
                             highlightthickness=0)
            mark.pack(side="left", padx=(0, S(7)), pady=(S(1), 0))
            mark.create_oval(S(1), S(1), S(15), S(15), fill=OK_NOTE_DOT, outline="")
            mark.create_line(S(5), S(8), SF(7.3), SF(10.5), SF(11.2), SF(5.8), fill=OK,
                             width=SF(1.8),
                             capstyle="round", joinstyle="round")
            lbl = tk.Label(inner, text="当前设置没有已知问题。", bg=OK_NOTE_BG, fg=OK_NOTE_FG,
                           font=FONT_S, anchor="w", justify="left")
            lbl.pack(side="left", fill="x", expand=True)
            _responsive_wrap(lbl, inner, reserved=S(32))
            return
        tones = {
            "bad": (BAD_BG, BAD, TONE_BAD_FG, "错误"),
            "warn": (WARN_BG, WARN, TONE_WARN_FG, "注意"),
            "info": (INFO_BG, INFO, TONE_INFO_FG, "提示"),
        }
        for level, text in warns:
            tint, bar_color, fg, label = tones.get(level, tones["info"])
            r = tk.Frame(self.warn_box, bg=tint)
            r.pack(fill="x", pady=(0, S(6)))
            tk.Frame(r, bg=bar_color, width=S(3)).pack(side="left", fill="y")
            lbl = tk.Label(r, text=label + " · " + text, bg=tint, fg=fg, font=FONT_S,
                           anchor="w", justify="left")
            lbl.pack(side="left", fill="x", expand=True, padx=(S(10), S(10)), pady=S(9))
            _responsive_wrap(lbl, r, reserved=S(24))

    # ---------- 日志
    def _log(self, line):
        self.q.put(("log", line))

    def _append_log(self, line):
        self.log_lines.append(line)
        if len(self.log_lines) > 4000:
            self.log_lines = self.log_lines[-3000:]
        if self.paused or self.src.get() != "server":
            return
        if self.filter_text and self.filter_text.lower() not in line.lower():
            return
        self._insert_line(line)

    def _sync_console_hint(self):
        try:
            empty = not self.console.get("1.0", "end-1c").strip()
            if empty:
                self.console_hint.place(relx=0.5, rely=0.42, anchor="center")
            else:
                self.console_hint.place_forget()
        except (tk.TclError, AttributeError):
            pass

    def _insert_line(self, line):
        low = line.lower()
        tag = None
        if "error" in low or "fail" in low or "cannot" in low or "400 " in low or "503 " in low:
            tag = "err"
        elif "warning" in low or "warn" in low:
            tag = "warn"
        elif line.startswith("ready:") or "[ok]" in low or "done:" in low:
            tag = "ok"
        elif line.startswith("[strata]"):
            tag = "dim"
        self.console.configure(state="normal")
        self.console.insert("end", line + "\n", tag or "")
        self.console.see("end")
        self.console.configure(state="disabled")
        self._sync_console_hint()

    def _refilter(self):
        if self.paused:
            return
        self.filter_text = self.filter_var.get().strip()
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")
        if self.src.get() == "engine":
            try:
                st = (LOG_DIR / "engine.log").stat()
                self._engine_log_sig = (st.st_mtime_ns, st.st_size)
                size = st.st_size
            except OSError:
                self._engine_log_sig = None
                size = 0
            if size < self._engine_log_offset:
                self._engine_log_offset = 0
            try:
                with open(LOG_DIR / "engine.log", "rb") as f:
                    f.seek(self._engine_log_offset)
                    txt = f.read().decode("utf-8", "replace")
            except Exception:
                txt = ""
            for line in txt.splitlines()[-1500:]:
                if not self.filter_text or self.filter_text.lower() in line.lower():
                    self._insert_line(line)
        else:
            for line in self.log_lines:
                if not self.filter_text or self.filter_text.lower() in line.lower():
                    self._insert_line(line)
        self._sync_console_hint()

    def _toggle_pause(self):
        self.paused = not self.paused
        try:
            self.btn_pause.configure(text="继续" if self.paused else "暂停")
        except Exception:
            pass
        if not self.paused:
            self._refilter()

    def _sync_engine_log(self):
        """Refresh the engine log view when the file changed (poll runs every 1.5 s)."""
        if self.paused or self.src.get() != "engine":
            return
        try:
            st = (LOG_DIR / "engine.log").stat()
            sig = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = None
        if sig != self._engine_log_sig:
            self._refilter()

    def _clear_log(self):
        self.log_lines = []
        if self.src.get() == "engine":
            try:
                st = (LOG_DIR / "engine.log").stat()
                self._engine_log_offset = st.st_size
                self._engine_log_sig = (st.st_mtime_ns, st.st_size)
            except OSError:
                self._engine_log_offset = 0
                self._engine_log_sig = None
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")
        self._sync_console_hint()

    def _copy_log(self):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.console.get("1.0", "end"))
            self._toast("已复制当前日志")
        except tk.TclError as e:
            self._toast("复制失败：{}".format(e), True)

    def _export_log(self):
        p = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="strata-log.txt")
        if p:
            try:
                Path(p).write_text(self.console.get("1.0", "end"), encoding="utf-8")
                self._toast("日志已导出")
            except OSError as e:
                messagebox.showerror("导出失败", str(e))

    # ---------- 动作
    def _apply_preset(self, values, name):
        clean = sanitize_preset(values)
        if clean is None:
            messagebox.showerror("预设", "这个预设里没有可识别的设置（文件可能已损坏）。")
            return
        # Old presets only know "mtp" (on/off): translate it to the selector.
        if "mtp" in clean and "drafting" not in clean:
            clean["drafting"] = "mtp" if clean["mtp"] else "off"
        if "drafting" in clean and "mtp" not in clean:
            clean["mtp"] = clean["drafting"] != "off"
        merged = dict(self.settings)
        merged.update(clean)
        self.settings = normalize_settings(merged)
        self._fill()
        self._changed()
        self._toast("已套用预设：" + name)

    def _save_preset(self):
        name = self.preset_name.get().strip()
        try:
            fname = preset_filename(name)
        except ValueError as e:
            messagebox.showwarning("预设", str(e))
            return
        path = PRESET_DIR / fname
        if path.exists() and not messagebox.askyesno("预设", "预设“{}”已存在，要覆盖吗？".format(name)):
            return
        try:
            PRESET_DIR.mkdir(parents=True, exist_ok=True)
            atomic_write(path, normalize_settings(self._collect()))
        except OSError as e:
            messagebox.showerror("预设", "保存失败：{}".format(e))
            return
        self.preset_name.set("")
        self._render_presets()
        self._toast("已保存预设：" + name)

    def _import_preset(self):
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not p:
            return
        data = load_json(p, None)
        preset = sanitize_preset(data)
        if preset is None:
            messagebox.showerror("预设", "这个文件不是有效的预设，或没有可识别的设置。")
            return
        try:
            fname = preset_filename(Path(p).stem)
        except ValueError:
            fname = "imported-preset.json"
        target = PRESET_DIR / fname
        if target.exists() and not messagebox.askyesno("预设", "预设“{}”已存在，要覆盖吗？".format(target.stem)):
            return
        try:
            PRESET_DIR.mkdir(parents=True, exist_ok=True)
            atomic_write(target, preset)
        except OSError as e:
            messagebox.showerror("预设", "导入失败：{}".format(e))
            return
        self._render_presets()
        self._toast("已导入预设：" + target.stem)

    def _render_presets(self):
        for w in self.preset_box.winfo_children():
            w.destroy()
        files = sorted(PRESET_DIR.glob("*.json")) if PRESET_DIR.is_dir() else []
        if not files:
            self._empty_note(self.preset_box,
                             "还没有保存过预设。输入名称保存当前设置，或导入已有的 JSON 预设。")
            return
        row_bg = FIELD
        for f in files:
            r = tk.Frame(self.preset_box, bg=row_bg, padx=S(12), pady=S(5))
            r.pack(fill="x", pady=(0, S(5)))
            ttk.Button(r, text="删除", style="Ghost.TButton",
                       command=lambda f=f: self._delete_preset(f)).pack(side="right")
            ttk.Button(r, text="导出", style="Ghost.TButton",
                       command=lambda f=f: self._export_preset(f)).pack(side="right",
                                                                     padx=(0, S(6)))
            ttk.Button(r, text="套用", style="SmallAccent.TButton",
                       command=lambda f=f: self._apply_saved_preset(f)).pack(
                           side="right", padx=(0, S(6)))
            tk.Label(r, text=f.stem, bg=row_bg, fg=TEXT, font=FONT_B, anchor="w").pack(
                side="left", fill="x", expand=True, padx=(0, S(10)))

    def _apply_saved_preset(self, f):
        data = load_json(f, None)
        if not isinstance(data, dict):
            messagebox.showerror("预设", "预设文件已损坏，无法读取：{}".format(f.name))
            return
        self._apply_preset(data, f.stem)

    def _delete_preset(self, f):
        if not messagebox.askyesno("预设", "删除预设“{}”吗？".format(f.stem)):
            return
        try:
            f.unlink()
        except OSError as e:
            messagebox.showerror("预设", "删除失败：{}".format(e))
            return
        self._render_presets()
        self._toast("已删除预设：" + f.stem)

    def _export_preset(self, f):
        p = filedialog.asksaveasfilename(defaultextension=".json", initialfile=f.name)
        if p:
            try:
                Path(p).write_text(f.read_text(encoding="utf-8-sig"), encoding="utf-8")
                self._toast("预设已导出")
            except OSError as e:
                messagebox.showerror("导出失败", str(e))

    def _toast(self, msg, err=False):
        self.status.configure(text=msg, fg=BAD if err else OK)

    def _set_run_state(self, state):
        self.run_state = state
        if state == "run":
            self.badge.set_state("run", "运行中")
        elif state == "load":
            self.running_argv = None
            self.badge.set_state("load", "加载中")
        else:
            self.run_state = "idle"
            self.running_argv = None
            self.badge.set_state("idle", "未运行")

    def _start(self):
        if self.busy or self.closing:
            return
        if self.engine.alive() or self.run_state != "idle":
            self._toast("引擎已在运行，先停止当前引擎", True)
            return
        s = normalize_settings(self._collect(), base=self.settings)
        self.settings = s
        self._fill()
        bad = [t for lv, t in warnings_for(s) if lv == "bad"]
        if bad:
            messagebox.showerror("不能启动", bad[0])
            self._toast(bad[0], True)
            return
        try:
            port = to_int(s.get("port"), 8080)
        except ValueError:
            messagebox.showerror("不能启动", "端口必须是整数。")
            return
        if port_in_use(port):
            msg = "端口 {} 已被其他程序占用。请停止占用它的程序，或在“服务器”页换一个端口。".format(port)
            messagebox.showerror("端口已被占用", msg)
            self._toast(msg, True)
            return
        try:
            atomic_write(CONFIG_PATH, s)
        except OSError as e:
            messagebox.showerror("不能启动", "保存配置失败：{}".format(e))
            return
        self.run_token += 1
        token = self.run_token
        self.busy = True
        self.running_argv = None
        self._set_run_state("load")
        self._buttons()
        self._toast("正在启动引擎…")
        def work():
            try:
                self.engine.start(s)
                self.q.put(("started", token))
            except Exception as e:
                self.q.put(("error", (token, str(e))))
        th = threading.Thread(target=work, daemon=True)
        self.lifecycle_thread = th
        th.start()

    def _stop(self):
        if self.busy or self.closing:
            return
        if self.run_state == "idle" and not self.engine.alive():
            return
        self.run_token += 1
        token = self.run_token
        self.busy = True
        self.running_argv = None
        self._buttons()
        self._toast("正在停止引擎（含引擎子进程）…")
        def work():
            try:
                self.engine.stop()
            finally:
                self.q.put(("stopped", token))
        th = threading.Thread(target=work, daemon=True)
        self.lifecycle_thread = th
        th.start()

    def _bench(self):
        if self.busy or self.closing:
            return
        try:
            pt = to_int(self.bench_prompt.get(), 1024)
            mt = to_int(self.bench_out.get(), 64)
        except ValueError as e:
            messagebox.showerror("测速", "提示长度和生成 token 必须是整数：{}".format(e))
            return
        if pt < 1 or pt > 1048576:
            messagebox.showerror("测速", "提示长度应在 1–1,048,576 token 之间。")
            return
        if mt < 1 or mt > 131072:
            messagebox.showerror("测速", "生成 token 应在 1–131,072 之间。")
            return
        if not self.engine.alive():
            self._toast("引擎没有在运行", True)
            return
        self.busy = True
        self._buttons()
        self._toast("测速中…")
        token = self.run_token
        def work():
            try:
                row = self.engine.bench(pt, mt)
                self.q.put(("bench", (token, row)))
            except Exception as e:
                self.q.put(("error", (token, str(e))))
        threading.Thread(target=work, daemon=True).start()

    def _buttons(self):
        st = getattr(self, "run_state", "idle")
        self.btn_start.configure(state="disabled" if (self.busy or st != "idle" or self.closing) else "normal")
        self.btn_stop.configure(state="disabled" if (self.busy or st == "idle" or self.closing) else "normal")
        self.btn_bench.configure(state="disabled" if (self.busy or st != "run" or self.closing) else "normal")
        try:
            self.btn_bench_page.configure(state="disabled" if (self.busy or st != "run" or self.closing) else "normal")
        except (AttributeError, tk.TclError):
            pass

    def _render_bench(self):
        for w in self.bench_box.winfo_children():
            w.destroy()
        rows = self.state.get("bench") or []
        if not rows:
            self._empty_note(self.bench_box, "还没有测过。运行引擎后，在这里发起一次测速。")
            return
        heads = ("时间", "预填充", "生成", "提示", "输出", "草稿接受")
        widths = (100, 124, 124, 70, 70, 124)
        head = tk.Frame(self.bench_box, bg=SUBTLE_BG, padx=S(10), pady=S(6))
        head.pack(fill="x")
        for i, h in enumerate(heads):
            self._cell(head, h, widths[i], fg=MUTED, bg=SUBTLE_BG, font=FONT_S_BOLD, height=22)

        def rate(value):
            try:
                return "%.1f tok/s" % float(value)
            except (TypeError, ValueError):
                return "—"

        data = list(reversed(rows[-12:]))
        for r, b in enumerate(data):
            vals = (str(b.get("at") or "—"),
                    rate(b.get("prefill_tps")),
                    rate(b.get("decode_tps")),
                    str(b.get("prompt_tokens") or "—"), str(b.get("completion_tokens") or "—"),
                    ("%s / %s" % (b.get("draft_accepted"), b.get("draft_n"))) if b.get("draft_n") else "未打草稿")
            rowf = tk.Frame(self.bench_box, bg=CARD, padx=S(10), pady=S(5))
            rowf.pack(fill="x")
            for i, v in enumerate(vals):
                if i in (1, 2):
                    fg, font = ACCENT_DARK, FONT_S_BOLD
                elif i in (0, 5):
                    fg, font = MUTED, FONT_S
                else:
                    fg, font = TEXT_SOFT, FONT_S
                self._cell(rowf, v, widths[i], fg=fg, bg=CARD, font=font, height=22)
            if r < len(data) - 1:
                tk.Frame(self.bench_box, bg=DIVIDER, height=max(1, S(1))).pack(fill="x")

    def _draw_vram_bar(self):
        try:
            width = self.bar.winfo_width()
            height = self.bar.winfo_height()
        except tk.TclError:
            return
        if width <= 1 or self._vram_pct is None:
            return
        h = max(S(6), height if height > 1 else S(10))
        self.bar.delete("all")
        _round_rect(self.bar, 0, 0, width, h, h / 2.0, fill=TRACK_LIGHT, outline="")
        pct = max(0.0, min(100.0, float(self._vram_pct)))
        fill_w = int(width * pct / 100.0)
        if fill_w > 0:
            fill_w = max(fill_w, h)
            _round_rect(self.bar, 0, 0, min(width, fill_w), h, h / 2.0,
                        fill=ACCENT, outline="")

    def _render_vram(self, info):
        for w in self.vram_box.winfo_children():
            w.destroy()
        self._vram_pct = None
        self.bar.pack_forget()
        if not info:
            self._empty_note(self.vram_box, "引擎未运行。启动后这里显示真实的放置数据。")
            return
        rows = []
        if "trunk" in info:
            rows.append(("主干 trunk", "%.2f GiB" % info["trunk"]))
        if "arena" in info:
            rows.append(("状态区 mixers", "%.0f MiB" % info["arena"]))
        if "vram_gib" in info:
            rows.append(("专家（在显存）", "%.2f GiB · %d 个" % (info["vram_gib"], info["vram_n"])))
        if "ram_gib" in info:
            rows.append(("专家（在内存）", "%.2f GiB · %d 个" % (info["ram_gib"], info["ram_n"])))
        if "card_pct" in info:
            rows.append(("专家上卡比例", "%.1f%%" % info["card_pct"]))
        if "kv_max" in info:
            rows.append(("KV 缓存", "%.2f / %.2f GiB（%d 个池，按需增长）" %
                         (info.get("kv_now", 0), info["kv_max"], info.get("kv_pools", 0))))
        if "floor" in info:
            rows.append(("显存底线", "%d MiB" % info["floor"]))
        if "ple_need" in info:
            rows.append(("PLE 表", "留在硬盘（要 %.1f GiB，只剩 %.1f GiB）" % (info["ple_need"], info["ple_have"])))
        if "mtp_w" in info:
            rows.append(("MTP 占用", "%.0f + %.0f + %.0f MiB" % (info["mtp_w"], info["mtp_e"], info["mtp_s"])))
        if not rows:
            self._empty_note(self.vram_box, "正在等待引擎输出放置信息…")
            return
        self._kv(self.vram_box, rows)
        pct = info.get("card_pct")
        if pct:
            self._vram_pct = pct
            self.bar.pack(fill="x", pady=(S(10), 0))
            self.root.after_idle(self._draw_vram_bar)

    # ---------- 事件循环
    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                try:
                    self._handle_message(kind, payload)
                except Exception as e:
                    # One malformed event must never stop the queue loop.
                    try:
                        self._toast("处理界面消息失败：{}".format(e), True)
                    except Exception:
                        pass
        except queue.Empty:
            pass
        finally:
            try:
                self._buttons()
            except Exception:
                pass
            if not self.closing:
                try:
                    self._drain_after = self.root.after(120, self._drain)
                except tk.TclError:
                    pass

    def _handle_message(self, kind, payload):
        if kind == "log":
            self._append_log(payload)
        elif kind == "hash":
            key, digest = payload
            self._hash_inflight.discard(key)
            if digest:
                if not isinstance(self.state.get("hashes"), dict):
                    self.state["hashes"] = {}
                hashes = self.state["hashes"]
                hashes[key] = digest
                if len(hashes) > 32:
                    self.state["hashes"] = dict(list(hashes.items())[-32:])
                self._hash_failed.discard(key)
                try:
                    atomic_write(STATE_PATH, self.state)
                except OSError:
                    pass
            else:
                self._hash_failed.add(key)
            self._mtp_label()
        elif kind == "started":
            token = payload
            if token != self.run_token:
                return
            self.busy = False
            self._set_run_state("load")
            self._toast("引擎进程已启动，正在加载模型…")
        elif kind == "stopped":
            token = payload
            if token != self.run_token:
                return
            self.busy = False
            self._set_run_state("idle")
            self._set_head_info("")
            self._render_vram(None)
            self._refresh_derived()
            self._toast("已停止")
        elif kind == "bench":
            token, row = payload
            if token != self.run_token:
                return
            self.busy = False
            if not isinstance(self.state.get("bench"), list):
                self.state["bench"] = []
            self.state["bench"].append(row)
            self.state["bench"] = self.state["bench"][-40:]
            try:
                atomic_write(STATE_PATH, self.state)
            except OSError:
                pass
            self._render_bench()
            try:
                self._toast("测速完成：预填充 %.1f / 生成 %.1f tok/s" %
                            (float(row.get("prefill_tps") or 0),
                             float(row.get("decode_tps") or 0)))
            except (TypeError, ValueError):
                self._toast("测速完成")
        elif kind == "error":
            token, msg = payload
            if token != self.run_token:
                return
            self.busy = False
            if not self.engine.alive() and self.run_state != "run":
                self._set_run_state("idle")
                self._set_head_info("")
                self._render_vram(None)
                self._refresh_derived()
            self._toast(msg, True)
            messagebox.showerror("出错了", msg)
        elif kind == "state":
            token, st = payload
            if token != self.run_token:
                return
            self._apply_state(st)

    def _apply_state(self, st):
        state = st.get("state") if isinstance(st, dict) else "idle"
        if state not in ("run", "load"):
            state = "idle"
        self._set_run_state(state)
        if state == "run":
            self.running_argv = st.get("argv")
        parts = []
        if st.get("model"):
            parts.append(str(st["model"]))
        if st.get("context"):
            try:
                parts.append("上下文 {:,}".format(int(st["context"])))
            except (TypeError, ValueError):
                pass
        if st.get("uptime"):
            parts.append("已运行 " + str(st["uptime"]))
        self._set_head_info(" · ".join(parts))
        b = self.state.get("bench") or []
        last = b[-1] if b else None
        if last:
            try:
                self.status_r.configure(
                    text="上次测速 %.1f / %.1f tok/s" %
                         (float(last.get("prefill_tps") or 0), float(last.get("decode_tps") or 0)))
            except (TypeError, ValueError):
                self.status_r.configure(text="")
        else:
            self.status_r.configure(text="")
        if state == "run" and self.running_argv:
            self._set_preview(self.running_argv)
        else:
            self._set_preview(" ".join(build_args(self.settings)))
        self._render_vram(st.get("vram") if state != "idle" else None)
        self._sync_engine_log()

    def _poll(self):
        if self.closing:
            return
        self._poll_after = self.root.after(1500, self._poll)
        if self._poll_inflight or self.busy:
            return
        self._poll_inflight = True
        token = self.run_token
        def work():
            try:
                alive = self.engine.alive()
                info = self.engine.probe() if alive else None
                state = "run" if info else ("load" if alive else "idle")
                st = {"state": state, "model": None, "context": None,
                      "uptime": None, "argv": None, "vram": None}
                if info:
                    try:
                        data = info.get("data") if isinstance(info, dict) else None
                        first = data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else {}
                        st["model"] = first.get("id")
                        st["context"] = first.get("context_length") or first.get("max_model_len")
                    except Exception:
                        pass
                if alive and self.engine.started_at:
                    d = int(time.time() - self.engine.started_at)
                    st["uptime"] = "%d 分 %d 秒" % (d // 60, d % 60)
                if alive:
                    parsed = parse_engine_log(self.engine.log_text())
                    st["argv"] = parsed.get("argv")
                    st["vram"] = parsed or None
                self.q.put(("state", (token, st)))
            except Exception:
                pass
            finally:
                self._poll_inflight = False
        threading.Thread(target=work, daemon=True).start()

    def _close(self):
        if self.closing:
            return
        self.closing = True
        try:
            atomic_write(CONFIG_PATH, normalize_settings(self._collect(), base=self.settings))
        except Exception:
            pass
        # Let an in-flight start/stop finish first, then make sure the managed
        # server and its engine child are gone.  Closing the window must not
        # leave a detached 35B engine holding the GPU.
        th = self.lifecycle_thread
        if th is not None and th.is_alive():
            try:
                th.join(timeout=15)
            except Exception:
                pass
        try:
            if self.engine.alive():
                self.engine.stop()
        except Exception:
            pass
        for attr in ("_drain_after", "_poll_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    root = tk.Tk()
    try:
        root.iconify()
        root.update()
        root.deiconify()
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
