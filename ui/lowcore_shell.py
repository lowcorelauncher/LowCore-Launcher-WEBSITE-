"""
LowCore Launcher — Redesigned Ultra-Lightweight Desktop Shell (PyQt6)

Complete feature parity with LowCore Client + modern Obsidian UI:
- Official LowCore logo + crisp anti-aliased QPainter vector icons (zero bland text buttons).
- Full-bleed artwork hero & rounded instance cards with gorgeous procedural voxel fallback.
- Smooth finite 140–220ms hover/crossfade animations (zero idle CPU, zero offscreen blur framebuffers).
- Strictly bounded LeanPixmapCache + OS working-set trim (targets < 60–80 MB idle RAM).
- Full feature set: Microsoft Device-Code & Offline accounts + live 2D Minecraft skin avatar,
  all Mojang Minecraft versions fetched live, Import Instances (Prism/MultiMC/Modrinth/CurseForge/Lunar/Vanilla),
  1-Click Full FPS Optimizer with Safe Multiplayer Mode, v1.3.4 Risky Mod Scanner & Cleanup,
  Mod Hub (Mods / Shaders / Resource Packs) with Ban-Risk Warning, Kill Running Process,
  Multicore/GC/Hardware Auto-Tune, Quick-Play Server + Live Ping, Discord Rich Presence + Privacy,
  Horizon (Rust) bridge, LowCore Pro / Experimental license redemption, Proxy settings, and In-Place Auto-Updater.
"""

from __future__ import annotations

import ctypes
from functools import lru_cache
import gc
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import zipfile
from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPixmapCache,
    QPolygonF,
    QRadialGradient,
    QRegion,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ui.shell_overlays import (
    AnimatedDropdown,
    InAppModalOverlay,
    InAppToast,
    NotificationsDrawer,
    RoundedShellFrame,
    SmoothAnimatedStack,
)

DISCORD_INVITE_URL = "https://discord.gg/VK8eZZY8T7"

BIOME_OPTIONS: List[Tuple[str, str]] = [
    ("Plains Village (3D)", "plains"),
    ("Snowy Village (3D)", "snowy"),
    ("Desert Village (3D)", "desert"),
    ("Taiga Village (3D)", "taiga"),
    ("Savanna Village (3D)", "savanna"),
    ("Cherry Grove Village (3D)", "cherry"),
    ("Instance Cover Art", "instance_art"),
]

RAM_PRESETS = [
    ("Auto-Detect (Recommended)", 0),
    ("2048 MB  (2 GB — Light)", 2048),
    ("4096 MB  (4 GB — Recommended)", 4096),
    ("6144 MB  (6 GB — Modded)", 6144),
    ("8192 MB  (8 GB — High-End)", 8192),
    ("12288 MB  (12 GB — Ultra)", 12288),
    ("16384 MB  (16 GB — Extreme)", 16384),
]

from core.config import ConfigManager
from core.instance_manager import InstanceManager
from core.stats_tracker import StatsTracker
from core.theme_manager import ThemeManager
from core.version import APP_VERSION, UPDATE_MANIFEST_URL

THEMES = {k: v for k, v in ThemeManager.THEMES.items() if k != "LowCore Obsidian"}

TOS_VERSION = "1.2"
LOWCORE_JAR_DISCLAIMER_TEXT = (
    "IMPORTANT DISCLAIMER FOR LOWCORE.JAR USERS\n"
    "• Exclusive Launcher Binding (LauncherGuard): Bundled lowcore.jar (lowcore-mc*.jar) builds contain "
    "runtime verification and will ONLY run when launched from official LowCore Client. Dropping lowcore.jar "
    "into Prism, Modrinth App, CurseForge, or the Official Minecraft Launcher will intentionally close Minecraft.\n"
    "• Available Minecraft Versions: 1.21.1, 1.21.4, 1.21.5, 1.21.8, 1.21.11, 26.1.2, 26.2, and 26.3 (Fabric).\n"
    "• Fair-Play & Server Rules: LowCore provides client-side FPS optimization, HUD elements, and cosmetic capes. "
    "You are responsible for following the rules of every multiplayer server you join.\n"
    "• World Safety: Modded clients are provided 'as-is' without warranty. Always back up important worlds."
)
LOWCORE_TOS_TEXT = (
    "LOWCORE CLIENT — TERMS OF SERVICE (Version 1.2)\n\n"
    "By installing, opening, or using LowCore Client and its bundled lowcore.jar mod builds, you agree to the following terms:\n\n"
    "1. Authorized Use & Integrity\n"
    "   LowCore Mod (.jar) packages are built specifically to run inside LowCore Client. You agree not to strip, forge, "
    "or bypass LauncherGuard verification tokens or redistribute modified/tampered LowCore binaries.\n\n"
    "2. Multiplayer Compliance\n"
    "   You are solely responsible for how you configure modules in multiplayer environments. LowCore is not liable for "
    "server kicks, bans, or third-party moderation actions resulting from your mod configuration.\n\n"
    "3. Accounts, Privacy & Local Data\n"
    "   Microsoft sign-in uses Microsoft's official OAuth device flow. Account tokens, instances, settings, and capes "
    "remain stored locally on your machine; LowCore Client never sells credentials or personal data.\n\n"
    "4. Third-Party Software & Mods\n"
    "   Content downloaded via Modrinth (such as Fabric API, Sodium, shaders, or resource packs) and optional external "
    "tools (such as Horizon) are subject to their respective authors' terms and licenses.\n\n"
    "5. Disclaimer of Warranty\n"
    "   LowCore Client and lowcore.jar are provided 'AS IS' without warranties of any kind. Maintain regular backups of "
    "your worlds and saves before updating Minecraft versions or installing new mods."
)

try:
    from core.license import LicenseManager
except Exception:
    LicenseManager = None

# ---------------------------------------------------------------------------
# Lazy Module Loaders (keeps startup <1.5s and idle RAM ultra-low!)
# ---------------------------------------------------------------------------

_LAZY_MODS: Dict[str, Any] = {}


def _lazy_import(name: str) -> Any:
    if name not in _LAZY_MODS:
        try:
            import importlib
            _LAZY_MODS[name] = importlib.import_module(name)
        except Exception:
            _LAZY_MODS[name] = None
    return _LAZY_MODS[name]


def _get_requests() -> Any:
    return _lazy_import("requests")


def _get_village_mod() -> Any:
    return _lazy_import("ui.village_scene_3d")


def _get_horizon_bridge() -> Any:
    return _lazy_import("core.horizon_bridge")


def _get_importer() -> Any:
    return _lazy_import("core.importer")


def _get_updater() -> Any:
    return _lazy_import("core.updater")


def _get_discord_rpc_cls() -> Any:
    mod = _lazy_import("core.discord_rpc")
    return getattr(mod, "DiscordRPCManager", None) if mod is not None else None


def _get_i18n_mod() -> Any:
    return _lazy_import("core.i18n")


def _get_spotify_mod() -> Any:
    return _lazy_import("core.spotify_presence")


_DETACHED_THREADS: List[QThread] = []

V134_CHANGELOG = (
    f"LowCore Client v{APP_VERSION} — Full Changelog\n"
    "• Zero-Lag Replay Mod (Free) & PRO In-Game Cosmetics Studio: Lock-free binary .lcr replay capture + launcher Replay Vault is free for everyone, plus PRO Animated Elytra Cape Sync, 3D Halo/Crown/Wings/Shoulder Pet, Kill & Totem Pop FX, Hit Tint & Chroma Glint.\n"
    "• Windows Startup & Shutdown Stability: Fixed 'QThread: Destroyed while thread is still running' crashes when closing the launcher during background tasks or active sessions, and resolved Windows DirectWrite legacy .FON font warnings.\n"
    "• Ultra-Low RAM & Lag-Free Engine: Reduced idle memory under ~40 MB, lazy-mounted secondary tabs, eliminated 1-minute lag spikes, and sped up boot time.\n"
    "• Smooth Resizing & Wardrobe: Throttled window resize and Wardrobe repaints so dragging or resizing the client stays buttery smooth.\n"
    "• Old PC & Linux Compatibility: Built Linux on Ubuntu 22.04 (GLIBC 2.35) with strict x86-64-v1 baseline + PyQt6 6.7.1, Intel HD 2000 Qt GUI safeguards, and full Qt6 XCB installer + crash dialog.\n"
    "• Reliable Auto-Updater: Always checks for updates on launch & in the background, always prompts when a newer release is available, and automatically applies Windows/Linux updates with clean relaunch.\n"
    "• Mod Hub, Home Scene & Launcher Polish: Added Read More project details, Installed badges, 3D Villages + Instance Cover Art, Free Discord RPC & PRO Spotify vinyl bar, custom instance images, Language selector, Safe Multiplayer Mode, and 1-Click Risky Mod Scanner."
)
V133_CHANGELOG = V134_CHANGELOG


# ---------------------------------------------------------------------------
# OS Memory Trim & Asset Path Resolution
# ---------------------------------------------------------------------------

_WIN_TRIM_FUNCS = None


def _get_win_trim_funcs():
    global _WIN_TRIM_FUNCS
    if _WIN_TRIM_FUNCS is not None:
        return _WIN_TRIM_FUNCS
    if sys.platform != "win32":
        _WIN_TRIM_FUNCS = False
        return False
    try:
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=False)
        k32.GetCurrentProcess.argtypes = []
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetProcessWorkingSetSize.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        k32.SetProcessWorkingSetSize.restype = wintypes.BOOL
        empty_ws = getattr(k32, "K32EmptyWorkingSet", None)
        if empty_ws is None:
            try:
                psapi = ctypes.WinDLL("psapi", use_last_error=False)
                empty_ws = getattr(psapi, "EmptyWorkingSet", None)
            except Exception:
                empty_ws = None
        if empty_ws is not None:
            empty_ws.argtypes = [wintypes.HANDLE]
            empty_ws.restype = wintypes.BOOL
        _WIN_TRIM_FUNCS = (k32, empty_ws)
    except Exception:
        _WIN_TRIM_FUNCS = False
    return _WIN_TRIM_FUNCS


def trim_process_memory(empty_working_set: bool = True) -> None:
    """Release freed Python/Qt memory back to the OS using properly typed 64-bit Win32 handles."""
    try:
        QPixmapCache.clear()
    except Exception:
        pass
    gc.collect()
    try:
        if sys.platform == "win32":
            funcs = _get_win_trim_funcs()
            if funcs:
                k32, empty_ws = funcs
                handle = k32.GetCurrentProcess()
                k32.SetProcessWorkingSetSize(handle, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
                if empty_working_set and empty_ws is not None:
                    empty_ws(handle)
        elif sys.platform.startswith("linux"):
            libc = ctypes.CDLL("libc.so.6")
            if hasattr(libc, "malloc_trim"):
                libc.malloc_trim(0)
    except Exception:
        pass


def _candidate_asset_roots() -> List[str]:
    here = os.path.dirname(os.path.abspath(__file__))
    launcher_root = os.path.dirname(here)
    raw = [
        getattr(sys, "_MEIPASS", None),
        os.path.dirname(os.path.realpath(sys.executable)),
        os.path.dirname(os.path.realpath(sys.argv[0])) if sys.argv else None,
        os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv else None,
        launcher_root,
        os.path.join(launcher_root, "launcher"),
        os.getcwd(),
    ]
    out: List[str] = []
    for d in raw:
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def find_asset_file(*rel_parts: str) -> Optional[str]:
    for root in _candidate_asset_roots():
        cand = os.path.join(root, *rel_parts)
        if os.path.isfile(cand):
            return cand
    return None


ART_FILENAMES = [
    "hero_1214.jpg",
    "world_trial.jpg",
    "world_cherry.jpg",
    "world_warped.jpg",
]


# ---------------------------------------------------------------------------
# Config Account Compatibility Helpers (Dict Schema in ConfigManager)
# ---------------------------------------------------------------------------

def _cfg_get_accounts_dict(cfg: ConfigManager) -> Dict[str, dict]:
    raw = cfg.data.get("accounts")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        converted: Dict[str, dict] = {}
        for acc in raw:
            if isinstance(acc, dict):
                aid = str(acc.get("id") or acc.get("name") or "")
                if aid:
                    converted[aid] = acc
        cfg.data["accounts"] = converted
        return converted
    cfg.data["accounts"] = {}
    return cfg.data["accounts"]


def _cfg_get_active_account(cfg: ConfigManager) -> Optional[dict]:
    accounts = _cfg_get_accounts_dict(cfg)
    active_raw = cfg.data.get("active_account")
    if isinstance(active_raw, dict):
        aid = str(active_raw.get("id") or active_raw.get("name") or "")
        if aid and aid in accounts:
            return accounts[aid]
        return active_raw
    if isinstance(active_raw, str) and active_raw:
        if active_raw in accounts:
            return accounts[active_raw]
        for acc in accounts.values():
            if acc.get("name") == active_raw:
                return acc
    if accounts:
        first_id = next(iter(accounts))
        cfg.data["active_account"] = first_id
        return accounts[first_id]
    return None


def _cfg_save(cfg: ConfigManager) -> None:
    if hasattr(cfg, "_save"):
        cfg._save(cfg.data)
    elif hasattr(cfg, "save"):
        cfg.save()


def _cfg_put_account(cfg: ConfigManager, acc: dict, set_active: bool = True, **kwargs) -> None:
    if "make_active" in kwargs and kwargs["make_active"] is not None:
        set_active = bool(kwargs["make_active"])
    accounts = _cfg_get_accounts_dict(cfg)
    acc_copy = dict(acc)
    if acc_copy.get("type") == "microsoft":
        acc_copy["type"] = "ms"
    aid = str(acc_copy.get("id") or acc_copy.get("name") or "")
    if not aid:
        return
    acc_copy["id"] = aid
    if acc_copy.get("type") == "offline" and not acc_copy.get("access_token"):
        acc_copy["access_token"] = "0"
    accounts[aid] = acc_copy
    cfg.data["accounts"] = accounts
    if set_active:
        cfg.data["active_account"] = aid
    _cfg_save(cfg)


def _cfg_remove_account(cfg: ConfigManager, acc_id: str) -> None:
    accounts = _cfg_get_accounts_dict(cfg)
    accounts.pop(acc_id, None)
    cfg.data["accounts"] = accounts
    if cfg.data.get("active_account") == acc_id:
        cfg.data["active_account"] = next(iter(accounts), "")
    _cfg_save(cfg)


def _apply_proxy_env(cfg: ConfigManager) -> None:
    mode = str(cfg.data.get("proxy_mode", "none") or "none").lower()
    host = str(cfg.data.get("proxy_host", "") or "").strip()
    port = str(cfg.data.get("proxy_port", "") or "").strip()
    if mode in ("http", "socks5") and host and port:
        scheme = "socks5h" if mode == "socks5" else "http"
        url = f"{scheme}://{host}:{port}"
        os.environ["HTTP_PROXY"] = url
        os.environ["HTTPS_PROXY"] = url
    else:
        os.environ.pop("HTTP_PROXY", None)
        os.environ.pop("HTTPS_PROXY", None)


# ---------------------------------------------------------------------------
# Color & Typography Utilities
# ---------------------------------------------------------------------------

def _hex_to_qcolor(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if not c.isValid():
        c = QColor("#10B981")
    c.setAlpha(max(0, min(255, alpha)))
    return c


def _rgba_css(hex_str: str, alpha_float: float) -> str:
    c = _hex_to_qcolor(hex_str)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha_float:.3f})"


def _resolve_companion_accent(theme: Dict[str, Any]) -> str:
    explicit = theme.get("accent_secondary")
    if isinstance(explicit, str) and explicit.startswith("#"):
        return explicit
    base = QColor(theme.get("accent", "#10B981"))
    if not base.isValid():
        return "#06B6D4"
    h, s, v, _ = base.getHsv()
    if h < 0:
        return "#CBD5E1"
    h2 = (h + 18) % 360
    s2 = max(35, min(255, int(s * 0.88)))
    v2 = min(255, int(v * 1.16) + 12)
    return QColor.fromHsv(h2, s2, v2).name()


def _contrast_ink(hex_str: str) -> str:
    c = _hex_to_qcolor(hex_str)
    luma = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#06110E" if luma >= 148 else "#F8FAFC"


@lru_cache(maxsize=64)
def _make_font(size_pt: int, weight: int = 500, letter_spacing: float = 0.0) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Plus Jakarta Sans", "Inter", "Arial", "Noto Sans"])
    f.setStyleHint(QFont.StyleHint.SansSerif)
    f.setPointSize(size_pt)
    f.setWeight(QFont.Weight(weight))
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    if letter_spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    return f


def _format_duration_compact(seconds: int) -> str:
    s = max(0, int(seconds))
    if s < 60:
        return f"{s}s"
    mins = s // 60
    if mins < 60:
        return f"{mins}m"
    hrs = mins // 60
    rem_m = mins % 60
    return f"{hrs}h {rem_m}m" if rem_m else f"{hrs}h"


def _format_downloads(n: int) -> str:
    val = int(n or 0)
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if val >= 1_000:
        return f"{val / 1_000:.1f}K"
    return str(val)


# ---------------------------------------------------------------------------
# Crisp Anti-Aliased Vector Icon Factory
# ---------------------------------------------------------------------------

_VECTOR_PIXMAP_CACHE: OrderedDict[Tuple[str, str, int], QPixmap] = OrderedDict()


def _repolish(widget: Optional[QWidget]) -> None:
    """Instant single-widget QSS refresh without re-parsing the global window stylesheet."""
    if widget is None:
        return
    try:
        st = widget.style()
        if st is not None:
            st.unpolish(widget)
            st.polish(widget)
        widget.update()
    except RuntimeError:
        pass


def make_vector_pixmap(kind: str, color: str = "#E2E8F0", size: int = 18) -> QPixmap:
    cache_key = (kind, str(color).lower(), int(size))
    cached = _VECTOR_PIXMAP_CACHE.get(cache_key)
    if cached is not None and not cached.isNull():
        _VECTOR_PIXMAP_CACHE.move_to_end(cache_key)
        return cached

    dpr = 2
    px = size * dpr
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(dpr, dpr)

    c = QColor(color)
    m = float(size) / 18.0
    pen = QPen(c, max(1.1, 1.48 * m), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if kind == "bell":
        path = QPainterPath()
        path.moveTo(4.4 * m, 12.6 * m)
        path.lineTo(13.6 * m, 12.6 * m)
        path.lineTo(12.6 * m, 10.4 * m)
        path.lineTo(12.6 * m, 7.6 * m)
        path.cubicTo(12.6 * m, 5.1 * m, 11.1 * m, 3.5 * m, 9.0 * m, 3.5 * m)
        path.cubicTo(6.9 * m, 3.5 * m, 5.4 * m, 5.1 * m, 5.4 * m, 7.6 * m)
        path.lineTo(5.4 * m, 10.4 * m)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(7.4 * m, 12.8 * m, 3.2 * m, 2.5 * m), 200 * 16, 140 * 16)

    elif kind == "gear":
        # Ultra-clean minimalist 6-tooth precision mechanical gear (spacious & crisp at 15-20px)
        cx, cy = 9.0 * m, 9.0 * m
        p.drawEllipse(QPointF(cx, cy), 4.25 * m, 4.25 * m)
        p.drawEllipse(QPointF(cx, cy), 1.85 * m, 1.85 * m)
        tooth_pen = QPen(c, 2.05 * m, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(tooth_pen)
        for i in range(6):
            ang = math.radians(i * 60.0 - 90.0)
            p.drawLine(
                QPointF(cx + math.cos(ang) * 4.7 * m, cy + math.sin(ang) * 4.7 * m),
                QPointF(cx + math.cos(ang) * 6.5 * m, cy + math.sin(ang) * 6.5 * m),
            )
        p.setPen(pen)

    elif kind == "sliders":
        # Crisp modern horizontal tuning sliders with clean open-ring knobs
        track_pen = QPen(c, 1.5 * m, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        for y, kx in ((4.8, 6.4), (9.0, 12.0), (13.2, 7.6)):
            r_k = 1.65 * m
            if kx - r_k > 2.8:
                p.drawLine(QPointF(2.8 * m, y * m), QPointF((kx - 1.9) * m, y * m))
            if kx + r_k < 15.2:
                p.drawLine(QPointF((kx + 1.9) * m, y * m), QPointF(15.2 * m, y * m))
            p.drawEllipse(QPointF(kx * m, y * m), r_k, r_k)
        p.setPen(pen)

    elif kind == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(5.4 * m, 3.8 * m), QPointF(14.4 * m, 9.0 * m), QPointF(5.4 * m, 14.2 * m)]))

    elif kind == "stop":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(4.6 * m, 4.6 * m, 8.8 * m, 8.8 * m), 1.8 * m, 1.8 * m)

    elif kind == "grid":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for gy in (4.5, 9.0, 13.5):
            for gx in (4.5, 9.0, 13.5):
                p.drawEllipse(QPointF(gx * m, gy * m), 1.45 * m, 1.45 * m)

    elif kind == "cards":
        for x, y in ((3.2, 3.2), (10.0, 3.2), (3.2, 10.0), (10.0, 10.0)):
            p.drawRoundedRect(QRectF(x * m, y * m, 4.8 * m, 4.8 * m), 1.2 * m, 1.2 * m)

    elif kind == "list":
        for y in (5.0, 9.0, 13.0):
            p.drawLine(QPointF(6.5 * m, y * m), QPointF(14.8 * m, y * m))
            p.setBrush(c)
            p.drawEllipse(QPointF(3.8 * m, y * m), 1.0 * m, 1.0 * m)
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif kind == "folder":
        path = QPainterPath()
        path.moveTo(2.8 * m, 5.2 * m)
        path.lineTo(7.2 * m, 5.2 * m)
        path.lineTo(8.7 * m, 6.8 * m)
        path.lineTo(15.2 * m, 6.8 * m)
        path.lineTo(15.2 * m, 13.8 * m)
        path.lineTo(2.8 * m, 13.8 * m)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "import":
        p.drawLine(QPointF(9.0 * m, 3.2 * m), QPointF(9.0 * m, 11.4 * m))
        p.drawLine(QPointF(5.8 * m, 8.4 * m), QPointF(9.0 * m, 11.4 * m))
        p.drawLine(QPointF(12.2 * m, 8.4 * m), QPointF(9.0 * m, 11.4 * m))
        p.drawLine(QPointF(3.6 * m, 14.4 * m), QPointF(14.4 * m, 14.4 * m))

    elif kind == "back":
        p.drawLine(QPointF(14.0 * m, 9.0 * m), QPointF(4.2 * m, 9.0 * m))
        p.drawLine(QPointF(8.2 * m, 5.0 * m), QPointF(4.2 * m, 9.0 * m))
        p.drawLine(QPointF(8.2 * m, 13.0 * m), QPointF(4.2 * m, 9.0 * m))

    elif kind == "search":
        p.drawEllipse(QPointF(8.0 * m, 8.0 * m), 4.4 * m, 4.4 * m)
        p.drawLine(QPointF(11.3 * m, 11.3 * m), QPointF(14.8 * m, 14.8 * m))

    elif kind == "plus":
        p.drawLine(QPointF(9.0 * m, 4.0 * m), QPointF(9.0 * m, 14.0 * m))
        p.drawLine(QPointF(4.0 * m, 9.0 * m), QPointF(14.0 * m, 9.0 * m))

    elif kind == "trash":
        p.drawLine(QPointF(3.6 * m, 5.2 * m), QPointF(14.4 * m, 5.2 * m))
        p.drawLine(QPointF(7.0 * m, 3.4 * m), QPointF(11.0 * m, 3.4 * m))
        p.drawRoundedRect(QRectF(5.0 * m, 5.2 * m, 8.0 * m, 9.4 * m), 1.2 * m, 1.2 * m)
        p.drawLine(QPointF(7.5 * m, 7.8 * m), QPointF(7.5 * m, 12.2 * m))
        p.drawLine(QPointF(10.5 * m, 7.8 * m), QPointF(10.5 * m, 12.2 * m))

    elif kind == "shield":
        poly = QPolygonF([
            QPointF(9.0 * m, 2.8 * m),
            QPointF(14.4 * m, 5.0 * m),
            QPointF(13.8 * m, 11.4 * m),
            QPointF(9.0 * m, 15.2 * m),
            QPointF(4.2 * m, 11.4 * m),
            QPointF(3.6 * m, 5.0 * m),
        ])
        p.drawPolygon(poly)

    elif kind == "clock":
        p.drawEllipse(QPointF(9.0 * m, 9.0 * m), 5.8 * m, 5.8 * m)
        p.drawLine(QPointF(9.0 * m, 5.6 * m), QPointF(9.0 * m, 9.2 * m))
        p.drawLine(QPointF(9.0 * m, 9.2 * m), QPointF(11.8 * m, 10.8 * m))

    elif kind == "calendar":
        p.drawRoundedRect(QRectF(3.4 * m, 4.4 * m, 11.2 * m, 10.4 * m), 1.6 * m, 1.6 * m)
        p.drawLine(QPointF(3.4 * m, 7.8 * m), QPointF(14.6 * m, 7.8 * m))
        p.drawLine(QPointF(6.5 * m, 2.8 * m), QPointF(6.5 * m, 5.2 * m))
        p.drawLine(QPointF(11.5 * m, 2.8 * m), QPointF(11.5 * m, 5.2 * m))

    elif kind == "globe":
        g_pen = QPen(c, max(1.05, 1.32 * m), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(g_pen)
        p.drawEllipse(QPointF(9.0 * m, 9.0 * m), 6.3 * m, 6.3 * m)
        p.drawEllipse(QPointF(9.0 * m, 9.0 * m), 2.9 * m, 6.3 * m)
        p.drawLine(QPointF(2.8 * m, 9.0 * m), QPointF(15.2 * m, 9.0 * m))
        p.drawArc(QRectF(4.1 * m, 3.3 * m, 9.8 * m, 4.2 * m), 205 * 16, 130 * 16)
        p.drawArc(QRectF(4.1 * m, 10.5 * m, 9.8 * m, 4.2 * m), 25 * 16, 130 * 16)
        p.setPen(pen)

    elif kind == "bolt":
        bolt_pen = QPen(c, 1.55 * m, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.MiterJoin)
        p.setPen(bolt_pen)
        p.drawPolygon(QPolygonF([
            QPointF(10.3 * m, 2.3 * m),
            QPointF(4.3 * m, 9.9 * m),
            QPointF(8.7 * m, 9.9 * m),
            QPointF(7.7 * m, 15.7 * m),
            QPointF(13.7 * m, 8.1 * m),
            QPointF(9.3 * m, 8.1 * m),
        ]))
        p.setPen(pen)

    elif kind == "win_min":
        p.drawLine(QPointF(4.0 * m, 9.5 * m), QPointF(14.0 * m, 9.5 * m))

    elif kind == "win_max":
        p.drawRoundedRect(QRectF(4.4 * m, 4.4 * m, 9.2 * m, 9.2 * m), 1.6 * m, 1.6 * m)

    elif kind == "win_close":
        p.drawLine(QPointF(4.8 * m, 4.8 * m), QPointF(13.2 * m, 13.2 * m))
        p.drawLine(QPointF(13.2 * m, 4.8 * m), QPointF(4.8 * m, 13.2 * m))

    elif kind == "crown":
        path = QPainterPath()
        path.moveTo(2.8 * m, 13.5 * m)
        path.lineTo(3.6 * m, 6.0 * m)
        path.lineTo(6.8 * m, 9.2 * m)
        path.lineTo(9.0 * m, 4.4 * m)
        path.lineTo(11.2 * m, 9.2 * m)
        path.lineTo(14.4 * m, 6.0 * m)
        path.lineTo(15.2 * m, 13.5 * m)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "heart":
        path = QPainterPath()
        path.moveTo(9.0 * m, 14.8 * m)
        path.cubicTo(3.2 * m, 11.2 * m, 2.4 * m, 6.2 * m, 5.4 * m, 4.4 * m)
        path.cubicTo(7.2 * m, 3.4 * m, 8.6 * m, 4.7 * m, 9.0 * m, 5.8 * m)
        path.cubicTo(9.4 * m, 4.7 * m, 10.8 * m, 3.4 * m, 12.6 * m, 4.4 * m)
        path.cubicTo(15.6 * m, 6.2 * m, 14.8 * m, 11.2 * m, 9.0 * m, 14.8 * m)
        p.drawPath(path)

    elif kind == "user":
        p.drawEllipse(QPointF(9.0 * m, 6.0 * m), 2.8 * m, 2.8 * m)
        path = QPainterPath()
        path.moveTo(3.6 * m, 14.8 * m)
        path.cubicTo(3.6 * m, 11.6 * m, 6.0 * m, 10.4 * m, 9.0 * m, 10.4 * m)
        path.cubicTo(12.0 * m, 10.4 * m, 14.4 * m, 11.6 * m, 14.4 * m, 14.8 * m)
        p.drawPath(path)

    elif kind == "refresh":
        p.drawArc(QRectF(3.5 * m, 3.5 * m, 11.0 * m, 11.0 * m), 35 * 16, 290 * 16)
        p.drawLine(QPointF(13.8 * m, 4.0 * m), QPointF(14.4 * m, 7.2 * m))
        p.drawLine(QPointF(11.2 * m, 6.6 * m), QPointF(14.4 * m, 7.2 * m))

    elif kind == "sparkles":
        path = QPainterPath()
        path.moveTo(9.0 * m, 2.5 * m)
        path.quadTo(9.4 * m, 8.6 * m, 15.5 * m, 9.0 * m)
        path.quadTo(9.4 * m, 9.4 * m, 9.0 * m, 15.5 * m)
        path.quadTo(8.6 * m, 9.4 * m, 2.5 * m, 9.0 * m)
        path.quadTo(8.6 * m, 8.6 * m, 9.0 * m, 2.5 * m)
        p.drawPath(path)

    elif kind == "cape":
        path = QPainterPath()
        path.moveTo(5.2 * m, 3.0 * m)
        path.lineTo(12.8 * m, 3.0 * m)
        path.lineTo(14.2 * m, 15.0 * m)
        path.lineTo(9.0 * m, 12.8 * m)
        path.lineTo(3.8 * m, 15.0 * m)
        path.closeSubpath()
        p.drawPath(path)

    elif kind == "image":
        p.drawRoundedRect(QRectF(2.8 * m, 3.4 * m, 12.4 * m, 11.2 * m), 2.0 * m, 2.0 * m)
        p.drawEllipse(QPointF(6.5 * m, 6.8 * m), 1.2 * m, 1.2 * m)
        p.drawLine(QPointF(3.4 * m, 13.4 * m), QPointF(7.8 * m, 9.4 * m))
        p.drawLine(QPointF(7.8 * m, 9.4 * m), QPointF(11.0 * m, 12.0 * m))
        p.drawLine(QPointF(10.0 * m, 11.2 * m), QPointF(12.4 * m, 8.8 * m))
        p.drawLine(QPointF(12.4 * m, 8.8 * m), QPointF(14.8 * m, 13.4 * m))

    elif kind == "terminal":
        p.drawRoundedRect(QRectF(2.6 * m, 3.6 * m, 12.8 * m, 10.8 * m), 2.0 * m, 2.0 * m)
        p.drawLine(QPointF(5.2 * m, 7.2 * m), QPointF(7.6 * m, 9.2 * m))
        p.drawLine(QPointF(7.6 * m, 9.2 * m), QPointF(5.2 * m, 11.2 * m))
        p.drawLine(QPointF(9.2 * m, 11.2 * m), QPointF(12.8 * m, 11.2 * m))

    elif kind == "home":
        roof = QPainterPath()
        roof.moveTo(2.6 * m, 8.8 * m)
        roof.lineTo(9.0 * m, 3.0 * m)
        roof.lineTo(15.4 * m, 8.8 * m)
        p.drawPath(roof)
        walls = QPainterPath()
        walls.moveTo(4.6 * m, 7.8 * m)
        walls.lineTo(4.6 * m, 14.8 * m)
        walls.lineTo(13.4 * m, 14.8 * m)
        walls.lineTo(13.4 * m, 7.8 * m)
        p.drawPath(walls)
        door = QPainterPath()
        door.moveTo(7.4 * m, 14.8 * m)
        door.lineTo(7.4 * m, 10.8 * m)
        door.lineTo(10.6 * m, 10.8 * m)
        door.lineTo(10.6 * m, 14.8 * m)
        p.drawPath(door)

    elif kind == "instances":
        # Crisp 3D isometric Minecraft block cube
        cube = QPolygonF([
            QPointF(9.0 * m, 2.5 * m),
            QPointF(14.8 * m, 5.6 * m),
            QPointF(14.8 * m, 12.4 * m),
            QPointF(9.0 * m, 15.5 * m),
            QPointF(3.2 * m, 12.4 * m),
            QPointF(3.2 * m, 5.6 * m),
        ])
        p.drawPolygon(cube)
        p.drawLine(QPointF(3.2 * m, 5.6 * m), QPointF(9.0 * m, 8.8 * m))
        p.drawLine(QPointF(14.8 * m, 5.6 * m), QPointF(9.0 * m, 8.8 * m))
        p.drawLine(QPointF(9.0 * m, 8.8 * m), QPointF(9.0 * m, 15.5 * m))

    elif kind == "modhub":
        # Modular blocks with a lifted diamond add-on module
        p.drawRoundedRect(QRectF(2.8 * m, 3.4 * m, 4.9 * m, 4.9 * m), 1.2 * m, 1.2 * m)
        p.drawRoundedRect(QRectF(2.8 * m, 9.8 * m, 4.9 * m, 4.9 * m), 1.2 * m, 1.2 * m)
        p.drawRoundedRect(QRectF(9.4 * m, 9.8 * m, 4.9 * m, 4.9 * m), 1.2 * m, 1.2 * m)
        diamond = QPolygonF([
            QPointF(12.3 * m, 2.5 * m),
            QPointF(15.4 * m, 5.6 * m),
            QPointF(12.3 * m, 8.7 * m),
            QPointF(9.2 * m, 5.6 * m),
        ])
        p.drawPolygon(diamond)

    elif kind == "wardrobe":
        # Crisp player tunic / skin silhouette
        shirt = QPainterPath()
        shirt.moveTo(6.4 * m, 3.3 * m)
        shirt.quadTo(9.0 * m, 5.3 * m, 11.6 * m, 3.3 * m)
        shirt.lineTo(14.0 * m, 4.5 * m)
        shirt.lineTo(15.6 * m, 7.6 * m)
        shirt.lineTo(13.4 * m, 8.8 * m)
        shirt.lineTo(12.5 * m, 7.4 * m)
        shirt.lineTo(12.5 * m, 14.8 * m)
        shirt.lineTo(5.5 * m, 14.8 * m)
        shirt.lineTo(5.5 * m, 7.4 * m)
        shirt.lineTo(4.6 * m, 8.8 * m)
        shirt.lineTo(2.4 * m, 7.6 * m)
        shirt.lineTo(4.0 * m, 4.5 * m)
        shirt.closeSubpath()
        p.drawPath(shirt)

    elif kind == "stats":
        # Crisp rising 3-bar analytics chart
        p.drawLine(QPointF(2.8 * m, 14.8 * m), QPointF(15.2 * m, 14.8 * m))
        p.drawRoundedRect(QRectF(3.6 * m, 10.2 * m, 2.6 * m, 4.6 * m), 0.8 * m, 0.8 * m)
        p.drawRoundedRect(QRectF(7.7 * m, 7.0 * m, 2.6 * m, 7.8 * m), 0.8 * m, 0.8 * m)
        p.drawRoundedRect(QRectF(11.8 * m, 3.8 * m, 2.6 * m, 11.0 * m), 0.8 * m, 0.8 * m)

    elif kind == "replays":
        # Film reel / replay camera icon with play triangle
        p.drawRoundedRect(QRectF(2.5 * m, 3.6 * m, 13.0 * m, 10.8 * m), 2.0 * m, 2.0 * m)
        p.drawLine(QPointF(5.5 * m, 3.6 * m), QPointF(5.5 * m, 14.4 * m))
        p.drawLine(QPointF(12.5 * m, 3.6 * m), QPointF(12.5 * m, 14.4 * m))
        tri = QPolygonF([
            QPointF(7.6 * m, 6.8 * m),
            QPointF(11.1 * m, 9.0 * m),
            QPointF(7.6 * m, 11.2 * m),
        ])
        p.drawPolygon(tri)

    elif kind == "discord":
        # Authentic Discord Clyde silhouette with crisp eye cutouts
        clyde = QPainterPath()
        clyde.setFillRule(Qt.FillRule.OddEvenFill)
        clyde.moveTo(6.3 * m, 4.3 * m)
        clyde.quadTo(9.0 * m, 4.9 * m, 11.7 * m, 4.3 * m)
        clyde.cubicTo(13.6 * m, 4.5 * m, 14.9 * m, 5.4 * m, 15.4 * m, 6.7 * m)
        clyde.cubicTo(16.2 * m, 8.9 * m, 16.2 * m, 11.2 * m, 15.4 * m, 12.7 * m)
        clyde.cubicTo(14.5 * m, 13.7 * m, 13.3 * m, 14.2 * m, 12.1 * m, 14.1 * m)
        clyde.lineTo(11.3 * m, 12.8 * m)
        clyde.quadTo(9.0 * m, 13.3 * m, 6.7 * m, 12.8 * m)
        clyde.lineTo(5.9 * m, 14.1 * m)
        clyde.cubicTo(4.7 * m, 14.2 * m, 3.5 * m, 13.7 * m, 2.6 * m, 12.7 * m)
        clyde.cubicTo(1.8 * m, 11.2 * m, 1.8 * m, 8.9 * m, 2.6 * m, 6.7 * m)
        clyde.cubicTo(3.1 * m, 5.4 * m, 4.4 * m, 4.5 * m, 6.3 * m, 4.3 * m)
        clyde.closeSubpath()
        clyde.addEllipse(QPointF(6.55 * m, 9.2 * m), 1.35 * m, 1.55 * m)
        clyde.addEllipse(QPointF(11.45 * m, 9.2 * m), 1.35 * m, 1.55 * m)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPath(clyde)

    elif kind == "logo_fallback":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#D14D52"))
        p.drawPolygon(QPolygonF([
            QPointF(9.0 * m, 1.5 * m), QPointF(15.6 * m, 4.8 * m), QPointF(14.6 * m, 12.6 * m),
            QPointF(9.0 * m, 16.5 * m), QPointF(3.4 * m, 12.6 * m), QPointF(2.4 * m, 4.8 * m),
        ]))
        p.setBrush(QColor("#090C10"))
        p.drawPolygon(QPolygonF([
            QPointF(9.0 * m, 3.4 * m), QPointF(13.7 * m, 5.8 * m), QPointF(12.9 * m, 11.6 * m),
            QPointF(9.0 * m, 14.3 * m), QPointF(5.1 * m, 11.6 * m), QPointF(4.3 * m, 5.8 * m),
        ]))
        p.setBrush(QColor("#992930"))
        p.drawPolygon(QPolygonF([
            QPointF(5.6 * m, 6.2 * m), QPointF(8.2 * m, 8.0 * m), QPointF(9.0 * m, 11.4 * m),
            QPointF(9.8 * m, 8.0 * m), QPointF(12.4 * m, 6.2 * m), QPointF(10.2 * m, 12.2 * m),
            QPointF(7.8 * m, 12.2 * m),
        ]))

    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    _VECTOR_PIXMAP_CACHE[cache_key] = pm
    while len(_VECTOR_PIXMAP_CACHE) > 48:
        _VECTOR_PIXMAP_CACHE.popitem(last=False)
    return pm


def make_vector_icon(kind: str, color: str = "#E2E8F0", size: int = 18) -> QIcon:
    return QIcon(make_vector_pixmap(kind, color, size))


def load_lowcore_logo(size: int = 28) -> QPixmap:
    path = find_asset_file("assets", "logo.png")
    if path:
        pm = QPixmap(path)
        if not pm.isNull():
            dpr = 2
            scaled = pm.scaled(
                size * dpr,
                size * dpr,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(dpr)
            return scaled
    return make_vector_pixmap("logo_fallback", "#D14D52", size)


# ---------------------------------------------------------------------------
# Procedural Voxel Landscape Generator (Guarantees Zero Blank Cards)
# ---------------------------------------------------------------------------

_PROCEDURAL_PALETTES = [
    ("#07131B", "#0E2D38", "#10B981", "#06B6D4", "#0C212A", "#09151C"),
    ("#160E10", "#38211C", "#F59E0B", "#E07A3A", "#22171B", "#140E13"),
    ("#130E21", "#2F1D44", "#F472B6", "#38BDF8", "#1D1631", "#100D1E"),
    ("#08161A", "#123A3B", "#14B8A6", "#34D399", "#0D2428", "#071418"),
]


def render_procedural_backdrop(variant_idx: int, width: int, height: int) -> QPixmap:
    w = max(64, int(width))
    h = max(48, int(height))
    sky_top, sky_mid, glow_a, glow_b, hill_far, hill_near = _PROCEDURAL_PALETTES[
        variant_idx % len(_PROCEDURAL_PALETTES)
    ]

    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    sky = QLinearGradient(0, 0, w * 0.25, h)
    sky.setColorAt(0.0, QColor(sky_top))
    sky.setColorAt(0.55, QColor(sky_mid))
    sky.setColorAt(1.0, QColor("#090C10"))
    p.fillRect(0, 0, w, h, sky)

    sun_x = w * (0.68 if variant_idx % 2 == 0 else 0.74)
    sun_y = h * 0.34
    rad = QRadialGradient(QPointF(sun_x, sun_y), max(w, h) * 0.56)
    c_a = QColor(glow_a)
    c_a.setAlpha(135)
    c_b = QColor(glow_b)
    c_b.setAlpha(60)
    c_0 = QColor(glow_b)
    c_0.setAlpha(0)
    rad.setColorAt(0.0, c_a)
    rad.setColorAt(0.45, c_b)
    rad.setColorAt(1.0, c_0)
    p.fillRect(0, 0, w, h, rad)

    p.setPen(Qt.PenStyle.NoPen)
    for idx_beam in range(3):
        beam_grad = QLinearGradient(w * (0.42 + idx_beam * 0.14), 0, w * (0.62 + idx_beam * 0.12), h * 0.78)
        bc = QColor(glow_b if idx_beam % 2 == 0 else glow_a)
        bc.setAlpha(32)
        bc_end = QColor(glow_a)
        bc_end.setAlpha(0)
        beam_grad.setColorAt(0.0, bc)
        beam_grad.setColorAt(1.0, bc_end)
        p.setBrush(beam_grad)
        p.drawPolygon(QPolygonF([
            QPointF(w * (0.36 + idx_beam * 0.15), 0),
            QPointF(w * (0.48 + idx_beam * 0.15), 0),
            QPointF(w * (0.76 + idx_beam * 0.12), h * 0.85),
            QPointF(w * (0.60 + idx_beam * 0.12), h * 0.85),
        ]))

    block = max(6, int(min(w, h) / 22))
    cloud_col = QColor("#E2F5F8")
    cloud_col.setAlpha(28)
    p.setBrush(cloud_col)
    for cx_f, cy_f, cw_b in ((0.18, 0.16, 4), (0.56, 0.12, 5), (0.78, 0.22, 3), (0.38, 0.25, 3)):
        p.drawRect(int(w * cx_f), int(h * cy_f), cw_b * block, int(block * 0.75))

    far_pts: List[QPointF] = [QPointF(0, h)]
    steps = 16
    seed = (variant_idx + 1) * 7
    for i in range(steps + 1):
        x = (w * i) / steps
        wave = 0.50 + 0.15 * math.sin((i + seed) * 0.65) + 0.08 * math.cos((i * 1.4) + variant_idx)
        y = h * max(0.28, min(0.76, wave))
        if i > 0:
            far_pts.append(QPointF(x, far_pts[-1].y()))
        far_pts.append(QPointF(x, y))
    far_pts.append(QPointF(w, h))
    far_c = QColor(hill_far)
    far_c.setAlpha(225)
    p.setBrush(far_c)
    p.drawPolygon(QPolygonF(far_pts))

    spire_x = int(w * (0.64 if variant_idx % 2 == 0 else 0.58))
    spire_w = max(block * 4, int(w * 0.14))
    spire_y = int(h * 0.34)
    p.setBrush(QColor(hill_near))
    p.drawRect(spire_x, spire_y, spire_w, h - spire_y)
    p.drawRect(spire_x - int(spire_w * 0.42), spire_y + block * 2, int(spire_w * 0.45), h - spire_y)
    p.drawRect(spire_x + spire_w - 2, spire_y + block * 3, int(spire_w * 0.55), h - spire_y)

    win_c = QColor(glow_a)
    win_c.setAlpha(215)
    p.setBrush(win_c)
    for wy in range(spire_y + block, int(h * 0.72), block * 2):
        p.drawRect(spire_x + block, wy, max(4, block // 2), max(4, block // 2))
        if spire_w >= block * 4:
            p.drawRect(spire_x + block * 2 + 2, wy + block // 2, max(4, block // 2), max(4, block // 2))

    near_pts: List[QPointF] = [QPointF(0, h)]
    steps_n = 12
    for i in range(steps_n + 1):
        x = (w * i) / steps_n
        wave = 0.72 + 0.10 * math.cos((i + variant_idx * 3) * 0.85)
        y = h * max(0.58, min(0.88, wave))
        if i > 0:
            near_pts.append(QPointF(x, near_pts[-1].y()))
        near_pts.append(QPointF(x, y))
    near_pts.append(QPointF(w, h))
    p.setBrush(QColor("#0B1119"))
    p.drawPolygon(QPolygonF(near_pts))

    p.setBrush(QColor(glow_b))
    for k in range(10):
        px_f = ((k * 37 + variant_idx * 19) % 88 + 6) / 100.0
        py_f = ((k * 23 + variant_idx * 13) % 52 + 18) / 100.0
        r = max(1.5, block * 0.16)
        p.drawEllipse(QPointF(w * px_f, h * py_f), r, r)

    p.end()
    return QPixmap.fromImage(img)


# ---------------------------------------------------------------------------
# Bounded Lean Pixmap Cache
# ---------------------------------------------------------------------------

MOJANG_PATCH_NOTES_URL = "https://launchercontent.mojang.com/v2/javaPatchNotes.json"


OFFICIAL_KEY_ART_URLS: Dict[str, str] = {
    "chaos_cubed": "https://minecraft.wiki/images/thumb/Chaos_Cubed_Key_Art.png/1600px-Chaos_Cubed_Key_Art.png",
    "tiny_takeover": "https://minecraft.wiki/images/thumb/Tiny_Takeover_Key_Art.jpg/1600px-Tiny_Takeover_Key_Art.jpg",
    "mounts_of_mayhem": "https://minecraft.wiki/images/thumb/Mounts_of_Mayhem_Key_Art.png/1600px-Mounts_of_Mayhem_Key_Art.png",
    "copper_age": "https://minecraft.wiki/images/thumb/The_Copper_Age_Key_Art.png/1600px-The_Copper_Age_Key_Art.png",
    "chase_the_skies": "https://minecraft.wiki/images/thumb/Chase_the_Skies_Pre-Release_Key_Art.png/1600px-Chase_the_Skies_Pre-Release_Key_Art.png",
    "spring_to_life": "https://minecraft.wiki/images/thumb/Spring_to_Life_Key_Art.jpg/1600px-Spring_to_Life_Key_Art.jpg",
    "garden_awakens": "https://minecraft.wiki/images/thumb/The_Garden_Awakens_Key_Art.png/1600px-The_Garden_Awakens_Key_Art.png",
    "tricky_trials": "https://minecraft.wiki/images/thumb/Tricky_Trials_Key_Art.png/1600px-Tricky_Trials_Key_Art.png",
    "trails_and_tales": "https://minecraft.wiki/images/thumb/Trails_%26_Tales_key_art.png/1600px-Trails_%26_Tales_key_art.png",
    "wild_update": "https://minecraft.wiki/images/thumb/Wild_key_art.png/1600px-Wild_key_art.png",
    "caves_cliffs": "https://minecraft.wiki/images/thumb/Caves_%26_Cliffs_%28Part_II%29_Artwork.jpg/1600px-Caves_%26_Cliffs_%28Part_II%29_Artwork.jpg",
    "classic_overworld": "https://minecraft.wiki/images/thumb/Chromebook_Release.png/1600px-Chromebook_Release.png",
}


def _version_art_cache_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "version_keyart")
    os.makedirs(d, exist_ok=True)
    return d


def _normalize_ver_key(ver: str) -> str:
    v = re.sub(r"[^0-9A-Za-z._-]", "", str(ver or "").strip())
    return v


def _version_to_keyart_key(mc_version: str) -> str:
    """Map any Minecraft version string to its official animated Mojang Key Art drop key."""
    v = _normalize_ver_key(mc_version)
    if not v:
        return "classic_overworld"
    m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", v)
    if not m:
        return "classic_overworld"
    maj = int(m.group(1))
    minor = int(m.group(2))
    patch = int(m.group(3)) if m.group(3) is not None else 0

    if maj >= 26:
        if minor >= 2:
            return "chaos_cubed"
        return "tiny_takeover"
    if maj == 1:
        if minor >= 22:
            return "mounts_of_mayhem"
        if minor == 21:
            if patch >= 11:
                return "mounts_of_mayhem"
            if patch >= 9:
                return "copper_age"
            if patch >= 6:
                return "chase_the_skies"
            if patch == 5:
                return "spring_to_life"
            if patch == 4:
                return "garden_awakens"
            return "tricky_trials"
        if minor == 20:
            return "trails_and_tales"
        if minor == 19:
            return "wild_update"
        if minor in (17, 18):
            return "caves_cliffs"
    return "classic_overworld"


def _find_version_art_path(mc_version: str) -> Optional[str]:
    art_key = _version_to_keyart_key(mc_version)
    cache_dir = _version_art_cache_dir()
    for ext in (".png", ".jpg", ".webp"):
        p = os.path.join(cache_dir, f"{art_key}{ext}")
        if os.path.isfile(p) and os.path.getsize(p) > 8192:
            return p
    v = _normalize_ver_key(mc_version)
    if v:
        safe = v.replace(".", "_")
        for ext in (".png", ".jpg"):
            bundled = find_asset_file("assets", "art", f"ver_{safe}{ext}")
            if bundled:
                return bundled
    return None


class MojangVersionArtWorker(QThread):
    """Fetches crisp 1600px HD official animated Mojang Key Art for installed Minecraft versions."""

    art_updated = pyqtSignal(str)

    def __init__(self, versions: List[str], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.versions = list(dict.fromkeys(_normalize_ver_key(v) for v in versions if v))

    def run(self) -> None:
        if not self.versions:
            return
        cache_dir = _version_art_cache_dir()
        keys_needed: List[str] = []
        for v in self.versions:
            k = _version_to_keyart_key(v)
            if k not in keys_needed and not _find_version_art_path(v):
                keys_needed.append(k)
        if not keys_needed:
            return
        req = _get_requests()
        if req is None:
            return
        hdrs = {"User-Agent": f"LowCoreLauncher/{APP_VERSION} (Minecraft Key Art Cache)"}
        for k in keys_needed:
            if self.isInterruptionRequested():
                return
            url = OFFICIAL_KEY_ART_URLS.get(k) or OFFICIAL_KEY_ART_URLS["classic_overworld"]
            try:
                ir = req.get(url, headers=hdrs, timeout=14)
                if self.isInterruptionRequested():
                    return
                if ir.status_code == 200 and len(ir.content) > 8192:
                    ext = ".png" if ir.content.startswith(b"\x89PNG") else ".jpg"
                    dst = os.path.join(cache_dir, f"{k}{ext}")
                    tmp = dst + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(ir.content)
                    os.replace(tmp, dst)
                    if not self.isInterruptionRequested():
                        self.art_updated.emit(k)
            except Exception:
                continue


def _trim_process_memory(empty_working_set: bool = True) -> None:
    """Returns freed Qt bitmap/Python memory back to the OS cleanly when idle or backgrounded."""
    trim_process_memory(empty_working_set=empty_working_set)


class LeanPixmapCache:
    def __init__(self, max_entries: int = 10):
        self._max = max_entries
        self._store: "OrderedDict[Tuple[str, str, int, int], QPixmap]" = OrderedDict()

    def get(self, scope: str, key: str, w: int, h: int) -> Optional[QPixmap]:
        ck = (scope, key, w, h)
        pm = self._store.get(ck)
        if pm is not None:
            self._store.move_to_end(ck)
        return pm

    def put(self, scope: str, key: str, w: int, h: int, pm: QPixmap) -> None:
        ck = (scope, key, w, h)
        self._store[ck] = pm
        self._store.move_to_end(ck)
        while len(self._store) > self._max:
            self._store.popitem(last=False)

    def load_artwork(
        self,
        scope: str,
        variant_idx: int,
        w: int,
        h: int,
        custom_path: str = "",
        mc_version: str = "",
        dpr: float = 1.0,
    ) -> QPixmap:
        dpr = max(1.0, min(1.25, float(dpr)))
        w = max(64, int(w))
        h = max(48, int(h))
        # Quantize sizes to 16px buckets so window resize never thrashes cache keys!
        pw = max(64, ((int(round(w * dpr)) + 15) // 16) * 16)
        ph = max(48, ((int(round(h * dpr)) + 15) // 16) * 16)

        disk_path: Optional[str] = None
        cache_key = ""
        if custom_path and os.path.isfile(custom_path):
            disk_path = custom_path
            try:
                mt = int(os.path.getmtime(custom_path))
            except OSError:
                mt = 0
            cache_key = f"custom:{custom_path}:{mt}"
        if disk_path is None and mc_version:
            vp = _find_version_art_path(mc_version)
            if vp:
                disk_path = vp
                cache_key = f"ver:{vp}"
        if disk_path is None:
            fname = ART_FILENAMES[variant_idx % len(ART_FILENAMES)]
            disk_path = find_asset_file("assets", "art", fname)
            cache_key = f"art:{fname}"

        cached = self.get(scope, cache_key, pw, ph)
        if cached is not None and not cached.isNull():
            return cached

        pm: Optional[QPixmap] = None
        if disk_path:
            # Decode directly at target size via QImageReader -> 10x less peak RAM than loading full 4K/1600px PNGs!
            try:
                reader = QImageReader(disk_path)
                reader.setAutoTransform(True)
                orig_sz = reader.size()
                if orig_sz.isValid() and orig_sz.width() > 0 and orig_sz.height() > 0:
                    scaled_sz = orig_sz.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
                    if scaled_sz.width() < orig_sz.width() or scaled_sz.height() < orig_sz.height():
                        reader.setScaledSize(scaled_sz)
                img = reader.read()
                if not img.isNull():
                    if img.width() != pw or img.height() != ph:
                        img = img.scaled(
                            pw,
                            ph,
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                        if img.width() > pw or img.height() > ph:
                            cx = max(0, (img.width() - pw) // 2)
                            cy = max(0, (img.height() - ph) // 2)
                            img = img.copy(cx, cy, pw, ph)
                    pm = QPixmap.fromImage(img)
                    pm.setDevicePixelRatio(dpr)
            except Exception:
                pm = None

        if pm is None or pm.isNull():
            pm = render_procedural_backdrop(variant_idx, pw, ph)
            pm.setDevicePixelRatio(dpr)

        self.put(scope, cache_key, pw, ph, pm)
        return pm

    def purge_scope(self, scope: str) -> None:
        for k in [k for k in self._store if k[0] == scope]:
            self._store.pop(k, None)

    def clear_all(self) -> None:
        self._store.clear()


# ---------------------------------------------------------------------------
# Background Workers (All Garbage-Collected on Finish)
# ---------------------------------------------------------------------------

class LaunchWorker(QThread):
    progress = pyqtSignal(str, int)
    log_line = pyqtSignal(str)
    launched = pyqtSignal(object, float)
    refreshed_account = pyqtSignal(dict)
    finished_session = pyqtSignal(str, int)
    error = pyqtSignal(str)

    def __init__(
        self,
        base_dir: str,
        instance: Dict[str, Any],
        account: Dict[str, Any],
        config: Dict[str, Any],
        is_premium: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.base_dir = base_dir
        self.instance = dict(instance)
        self.account = dict(account)
        self.config = dict(config)
        self.is_premium = is_premium
        self._proc: Any = None

    def kill_game(self) -> bool:
        try:
            if self._proc is not None and hasattr(self._proc, "terminate"):
                self._proc.terminate()
                return True
        except Exception:
            pass
        return False

    def run(self) -> None:
        inst_name = self.instance.get("name", "Instance")
        inst_path = self.instance.get("path", "")
        mc_version = str(self.instance.get("version", "1.21.4"))
        loader = str(self.instance.get("loader", "Fabric"))

        try:
            # 1. Horizon (Rust) instance bridge
            hb = _get_horizon_bridge()
            if hb and hb.is_horizon_instance(self.instance):
                self.progress.emit("Locating Horizon runtime...", 25)
                launcher_bin = hb.find_launcher(self.config.get("horizon_launcher_path", ""))
                if not launcher_bin:
                    raise RuntimeError(
                        "Horizon launcher executable was not found. Configure its path in Settings → Horizon & Pro."
                    )
                self.progress.emit(f"Starting Horizon ({inst_name})...", 75)
                t0 = time.time()
                proc = hb.start_play(
                    launcher_bin,
                    inst_name,
                    log_cb=lambda msg: self.log_line.emit(str(msg)),
                )
                self._proc = proc
                self.progress.emit("Running Horizon", 100)
                self.launched.emit(proc, t0)
                while proc is not None and hasattr(proc, "poll") and proc.poll() is None:
                    if self.isInterruptionRequested():
                        return
                    self.msleep(200)
                if not self.isInterruptionRequested():
                    self.finished_session.emit(inst_name, max(1, int(time.time() - t0)))
                return

            # 2. Refresh Microsoft token if needed
            acct = dict(self.account)
            if acct.get("type") in ("ms", "microsoft") and acct.get("refresh_token"):
                try:
                    self.progress.emit("Refreshing Microsoft session...", 10)
                    from core.auth_service import AuthService
                    refreshed = AuthService.refresh_microsoft_token(acct["refresh_token"])
                    if refreshed and refreshed.get("access_token"):
                        acct.update(refreshed)
                        self.refreshed_account.emit(acct)
                except Exception as exc:
                    self.log_line.emit(f"[AUTH] Token refresh note: {exc}")

            # 3. Ensure Java runtime
            self.progress.emit(f"Checking Java runtime for MC {mc_version}...", 22)
            from core.java_manager import JavaManager
            java_bin = JavaManager.ensure_java_runtime(
                mc_version,
                self.base_dir,
                status_cb=lambda msg, cur=0, tot=100: self.progress.emit(
                    str(msg), max(22, min(42, 22 + int((cur / max(1, tot)) * 20)))
                ),
            )

            # 4. Prepare loader profile
            self.progress.emit(f"Preparing {loader} for {mc_version}...", 45)
            im = InstanceManager(self.base_dir)
            version_id = im.prepare_instance_loader(
                inst_path,
                mc_version,
                loader,
                status_cb=lambda msg, cur=0, tot=100: self.progress.emit(
                    str(msg), max(45, min(62, 45 + int((cur / max(1, tot)) * 17)))
                ),
                java_bin=java_bin,
            )

            # 5. Verify/download Minecraft assets & libraries
            self.progress.emit(f"Verifying game files ({version_id})...", 64)
            from core.version_downloader import VersionDownloader
            downloader = VersionDownloader(
                self.base_dir,
                progress_callback=lambda msg, cur, tot: self.progress.emit(
                    str(msg), max(64, min(88, 64 + int((cur / max(1, tot)) * 24)))
                ),
            )
            downloader.install_version(version_id)

            # 6. Build tuned JVM args
            self.progress.emit("Applying LowCore JVM optimization flags...", 90)
            from core.optimization import OptimizationEngine
            ram_mb = int(
                self.instance.get("ram_mb")
                or self.config.get("allocated_ram_mb")
                or self.config.get("ram_mb")
                or 4096
            )
            multicore = bool(self.config.get("multicore_enabled", True))
            cpu_threads = int(self.config.get("cpu_threads", 0) or 0)
            cpu_cores = int(self.config.get("cpu_cores", 0) or 0)
            gc_mode = str(self.config.get("gc_mode", "auto") or "auto")
            custom_jvm_args = str(
                self.instance.get("custom_jvm_args")
                or self.config.get("custom_jvm_args")
                or ""
            ).strip()
            jvm_args = OptimizationEngine.build_high_tier_jvm_args(
                ram_mb=ram_mb,
                multicore_enabled=multicore,
                cpu_threads=cpu_threads,
                cpu_cores=cpu_cores,
                gc_mode=gc_mode,
                java_bin=java_bin,
                custom_args=custom_jvm_args,
            )
            if custom_jvm_args:
                parsed_cnt = len(OptimizationEngine.parse_custom_jvm_args(custom_jvm_args))
                if parsed_cnt:
                    self.log_line.emit(f"[OPT] Applied {parsed_cnt} custom Java (JVM) argument(s)")

            # Custom resolution & Quick-Play server
            custom_res = None
            if self.config.get("custom_res_enabled"):
                custom_res = {
                    "width": int(self.config.get("res_width", 1280) or 1280),
                    "height": int(self.config.get("res_height", 720) or 720),
                }
            qp_server = None
            if self.config.get("quickplay_enabled") and self.config.get("quickplay_server"):
                qp_server = str(self.config.get("quickplay_server")).strip()

            # 7. Launch game process
            self.progress.emit(f"Launching {inst_name}...", 96)
            from core.game_launcher import GameLauncher
            launcher = GameLauncher(self.base_dir, log_callback=lambda line: self.log_line.emit(str(line)))
            t0 = time.time()
            proc = launcher.launch(
                version_id=version_id,
                account=acct,
                jvm_args=jvm_args,
                instance_dir=inst_path,
                java_bin=java_bin,
                custom_res=custom_res,
                multicore_enabled=multicore,
                cpu_cores=cpu_cores,
                is_premium=self.is_premium,
                quickplay_server=qp_server,
                disable_lowcore_mod=bool(self.config.get("disable_lowcore_mod", False)),
            )
            self._proc = proc
            self.progress.emit("Game Running", 100)
            self.launched.emit(proc, t0)
            while proc is not None and hasattr(proc, "poll") and proc.poll() is None:
                if self.isInterruptionRequested():
                    return
                self.msleep(200)
            if not self.isInterruptionRequested():
                self.finished_session.emit(inst_name, max(1, int(time.time() - t0)))
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error.emit(str(exc))


class VersionsFetchWorker(QThread):
    """Fetches ALL Mojang Minecraft versions from version_manifest_v2.json."""

    ready = pyqtSignal(list, list)  # (releases, all_versions)

    def run(self) -> None:
        try:
            req = _get_requests()
            from core.version_downloader import MANIFEST_URL
            r = req.get(MANIFEST_URL, timeout=10)
            r.raise_for_status()
            vers = r.json().get("versions") or []
            releases = [v["id"] for v in vers if v.get("type") == "release" and v.get("id")]
            all_v = [v["id"] for v in vers if v.get("id")]
            self.ready.emit(releases, all_v)
        except Exception:
            fallback = ["1.21.11", "1.21.8", "1.21.5", "1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.8.9"]
            self.ready.emit(fallback, fallback)


class FullOptimizeWorker(QThread):
    """Runs LowCore 1-Click Full FPS Optimization on an instance."""

    progress = pyqtSignal(str, int)
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(
        self,
        base_dir: str,
        instance: dict,
        include_risky: bool = False,
        disable_lowcore_mod: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.base_dir = base_dir
        self.instance = dict(instance)
        self.include_risky = include_risky
        self.disable_lowcore_mod = bool(disable_lowcore_mod)

    def run(self) -> None:
        try:
            from core.full_optimizer import apply_full_optimization
            im = InstanceManager(self.base_dir)
            res = apply_full_optimization(
                root_dir=self.base_dir,
                instance_dir=self.instance.get("path", ""),
                mc_version=str(self.instance.get("version", "1.21.4")),
                loader=str(self.instance.get("loader", "Fabric")),
                inst_mgr=im,
                upgrade_vanilla_to_fabric=True,
                include_risky_mods=self.include_risky,
                progress_cb=lambda msg, cur, tot: self.progress.emit(
                    str(msg), int((cur / max(1, tot)) * 100)
                ),
                disable_lowcore_mod=self.disable_lowcore_mod,
            )
            self.done.emit(res or {})
        except Exception as exc:
            self.failed.emit(str(exc))


class ModHubFetchWorker(QThread):
    results_ready = pyqtSignal(list, int, bool)
    failed = pyqtSignal(str)

    def __init__(
        self,
        query: str,
        category: str,
        mc_version: str,
        loader: str,
        project_type: str = "mod",
        offset: int = 0,
        limit: int = 12,
        append: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.query = query.strip()
        self.category = category
        self.mc_version = mc_version
        self.loader = (loader or "fabric").lower()
        self.project_type = project_type
        self.offset = offset
        self.limit = limit
        self.append = append

    def run(self) -> None:
        try:
            facets: List[List[str]] = [[f"project_type:{self.project_type}"]]
            if self.mc_version:
                facets.append([f"versions:{self.mc_version}"])
            if self.project_type == "mod" and self.loader and self.loader not in ("vanilla", "horizon"):
                facets.append([f"categories:{self.loader}"])
            cat_map = {
                "Optimization": "optimization",
                "Library": "library",
                "PvP": "combat",
                "Visuals": "decoration",
                "Utility": "utility",
                "World Gen": "worldgen",
            }
            cat_slug = cat_map.get(self.category) if self.project_type == "mod" else None
            if cat_slug:
                facets.append([f"categories:{cat_slug}"])

            params = {
                "query": self.query,
                "limit": self.limit,
                "offset": self.offset,
                "index": "relevance" if self.query else "downloads",
                "facets": json.dumps(facets),
            }
            req = _get_requests()
            from core.modrinth_service import MODRINTH_API, ModrinthService
            resp = req.get(
                f"{MODRINTH_API}/search",
                params=params,
                headers=ModrinthService._headers(),
                timeout=10,
            )
            resp.raise_for_status()
            payload = resp.json()
            lean_hits = [
                {
                    "project_id": h.get("project_id", ""),
                    "slug": h.get("slug", ""),
                    "title": h.get("title", "Untitled"),
                    "author": h.get("author", "Community"),
                    "description": h.get("description", ""),
                    "downloads": int(h.get("downloads", 0) or 0),
                    "icon_url": h.get("icon_url", "") or "",
                    "project_type": h.get("project_type", self.project_type),
                }
                for h in (payload.get("hits") or [])
            ]
            self.results_ready.emit(lean_hits, int(payload.get("total_hits", len(lean_hits))), self.append)
        except Exception as exc:
            self.failed.emit(str(exc))


class ModInstallWorker(QThread):
    status = pyqtSignal(str)
    done = pyqtSignal(str, list)
    failed = pyqtSignal(str, str)

    def __init__(
        self,
        project_id: str,
        mc_version: str,
        loader: str,
        target_dir: str,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.project_id = project_id
        self.mc_version = mc_version
        self.loader = loader
        self.target_dir = target_dir

    def run(self) -> None:
        try:
            from core.modrinth_service import ModrinthService
            files = ModrinthService.download_with_dependencies(
                self.project_id,
                self.mc_version,
                self.loader,
                self.target_dir,
                progress_cb=lambda msg: self.status.emit(str(msg)),
            )
            self.done.emit(self.project_id, files)
        except Exception as exc:
            self.failed.emit(self.project_id, str(exc))


class IconDownloadWorker(QThread):
    ready = pyqtSignal(str, QImage)

    def __init__(self, key: str, url: str, target_px: int = 42, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.key = key
        self.url = url
        self.target_px = target_px

    def run(self) -> None:
        try:
            req = _get_requests()
            from core.modrinth_service import ModrinthService
            r = req.get(self.url, headers=ModrinthService._headers(), timeout=7)
            if r.status_code == 200 and r.content:
                img = QImage.fromData(r.content)
                if not img.isNull():
                    scaled = img.scaled(
                        self.target_px,
                        self.target_px,
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self.ready.emit(self.key, scaled)
        except Exception:
            pass


class ModIconBatchWorker(QThread):
    """Single pooled background downloader for Mod Hub icons + off-thread blurred card backdrops."""

    icon_ready = pyqtSignal(int, str, QImage, QImage)

    def __init__(
        self,
        batch_seq: int,
        items: List[Tuple[str, str]],
        target_px: int = 46,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._batch_seq = int(batch_seq)
        self._items = list(items)
        self._target_px = int(target_px)
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        if not self._items or self._cancel.is_set():
            return
        req = _get_requests()
        from core.modrinth_service import ModrinthService
        headers = ModrinthService._headers()
        session = req.Session()
        session.headers.update(headers)

        def _fetch_one(pair: Tuple[str, str]) -> Optional[Tuple[str, QImage, QImage]]:
            if self._cancel.is_set():
                return None
            pid, url = pair
            try:
                r = session.get(url, timeout=6)
                if self._cancel.is_set() or r.status_code != 200 or not r.content:
                    return None
                img = QImage.fromData(r.content)
                if img.isNull() or self._cancel.is_set():
                    return None
                scaled = img.scaled(
                    self._target_px,
                    self._target_px,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                tiny = scaled.scaled(
                    12, 12,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                blurred = tiny.scaled(
                    32, 20,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                return (pid, scaled, blurred)
            except Exception:
                return None

        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for res in pool.map(_fetch_one, self._items):
                    if self._cancel.is_set() or self.isInterruptionRequested():
                        self._cancel.set()
                        break
                    if res is not None:
                        pid, scaled, blurred = res
                        self.icon_ready.emit(self._batch_seq, pid, scaled, blurred)
        except Exception:
            pass
        finally:
            try:
                session.close()
            except Exception:
                pass


def _clean_mod_markdown(md: str) -> str:
    """Converts Modrinth Markdown / HTML project README into clean readable plain text."""
    if not md:
        return ""
    text = str(md)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"<img[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.I)
    text = re.sub(r"</?(?:h[1-6]|div|ul|ol|li|tr|blockquote|details|summary)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^\s*[-*+]\s+", "• ", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    if len(text) > 3600:
        text = text[:3600].rstrip() + "\n\n… (Open on Modrinth to read the complete page)"
    return text


class ModProjectDetailWorker(QThread):
    """Fetches full Modrinth project description/README, versions, tags, and icon (if needed) asynchronously."""

    ready = pyqtSignal(int, str, str, str, QImage)

    def __init__(
        self,
        req_seq: int,
        slug_or_id: str,
        fallback_desc: str = "",
        icon_url: str = "",
        need_icon: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._seq = int(req_seq)
        self._key = str(slug_or_id or "").strip()
        self._fallback = str(fallback_desc or "")
        self._icon_url = str(icon_url or "").strip()
        self._need_icon = bool(need_icon)

    def run(self) -> None:
        empty_img = QImage()
        if not self._key:
            self.ready.emit(self._seq, self._fallback or "No additional description available.", "", "", empty_img)
            return
        try:
            req = _get_requests()
            from core.modrinth_service import MODRINTH_API, ModrinthService
            r = req.get(
                f"{MODRINTH_API}/project/{self._key}",
                headers=ModrinthService._headers(),
                timeout=8,
            )
            if r.status_code != 200:
                self.ready.emit(self._seq, self._fallback or "Could not load full details from Modrinth.", "", "", empty_img)
                return
            data = r.json() or {}
            body_clean = _clean_mod_markdown(data.get("body") or "")
            summary = str(data.get("description") or self._fallback or "").strip()
            full_text = body_clean if len(body_clean) > len(summary) else (summary or "No description provided.")

            cats = [str(c).replace("-", " ").title() for c in (data.get("categories") or [])[:6]]
            loaders = [str(l).title() for l in (data.get("loaders") or [])[:4]]
            vers = [str(v) for v in (data.get("game_versions") or [])]
            ver_badge = f"MC {vers[-1]}" if vers else ""
            if len(vers) > 1:
                ver_badge = f"MC {vers[0]}–{vers[-1]}"
            tags_parts = cats + [l for l in loaders if l not in cats]
            if ver_badge:
                tags_parts.append(ver_badge)
            lic = (data.get("license") or {}).get("id") or ""
            if lic and lic.lower() != "unknown":
                tags_parts.append(f"License: {lic}")

            meta_bits = []
            if data.get("client_side"):
                meta_bits.append(f"Client: {data['client_side']}")
            if data.get("server_side"):
                meta_bits.append(f"Server: {data['server_side']}")

            icon_img = empty_img
            if self._need_icon:
                iurl = self._icon_url or str(data.get("icon_url") or "").strip()
                if iurl:
                    try:
                        ir = req.get(iurl, headers=ModrinthService._headers(), timeout=6)
                        if ir.status_code == 200 and ir.content:
                            loaded = QImage.fromData(ir.content)
                            if not loaded.isNull():
                                icon_img = loaded.scaled(
                                    52, 52,
                                    Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation,
                                )
                    except Exception:
                        pass

            self.ready.emit(self._seq, full_text, "  •  ".join(tags_parts), "  ·  ".join(meta_bits), icon_img)
        except Exception:
            self.ready.emit(self._seq, self._fallback or "Could not load full details right now.", "", "", empty_img)


class DeviceCodeLoginWorker(QThread):
    code_ready = pyqtSignal(str, str)
    status = pyqtSignal(str)
    status_update = pyqtSignal(str)
    succeeded = pyqtSignal(dict)
    finished_login = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def _emit_status(self, msg: str) -> None:
        text = str(msg)
        self.status.emit(text)
        self.status_update.emit(text)

    def run(self) -> None:
        try:
            from core.auth_service import AuthService
            self._emit_status("Requesting Microsoft sign-in code...")
            flow = AuthService.start_device_code_flow()
            self.code_ready.emit(flow.get("user_code", ""), flow.get("verification_uri", "https://www.microsoft.com/link"))
            account = AuthService.poll_for_login(
                flow["device_code"],
                int(flow.get("interval", 5)),
                int(flow.get("expires_in", 900)),
                status_cb=self._emit_status,
                cancel_event=self._cancel,
            )
            if account:
                self.succeeded.emit(account)
                self.finished_login.emit(account)
        except Exception as exc:
            if not self._cancel.is_set():
                self.failed.emit(str(exc))


class UpdateCheckWorker(QThread):
    ready = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def run(self) -> None:
        try:
            upd = _get_updater()
            if not upd or not UPDATE_MANIFEST_URL:
                self.ready.emit({
                    "available": False,
                    "update_available": False,
                    "latest": APP_VERSION,
                    "latest_version": APP_VERSION,
                })
                return
            info = upd.check_for_update(UPDATE_MANIFEST_URL, APP_VERSION) or {}
            avail = bool(info.get("available") or info.get("update_available"))
            latest = str(info.get("latest") or info.get("latest_version") or APP_VERSION).lstrip("vV")
            info["available"] = avail
            info["update_available"] = avail
            info["latest"] = latest
            info["latest_version"] = latest
            self.ready.emit(info)
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateApplyWorker(QThread):
    progress = pyqtSignal(str, int)
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, info: dict, app_dir: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.info = dict(info)
        self.app_dir = app_dir

    def run(self) -> None:
        try:
            upd = _get_updater()
            if not upd:
                raise RuntimeError("Updater module unavailable.")
            res = upd.apply_in_place_update(
                self.info,
                self.app_dir,
                progress_cb=lambda msg, cur, tot: self.progress.emit(
                    str(msg), int((cur / tot) * 100) if tot and tot > 0 else -1
                ),
            )
            self.done.emit(res or {})
        except Exception as exc:
            self.failed.emit(str(exc))


# ---------------------------------------------------------------------------
# Smooth Custom Widgets (Finite Hover/Crossfade Animations Only)
# ---------------------------------------------------------------------------

class SmoothNavTab(QPushButton):
    def __init__(
        self,
        text: str,
        accent: str,
        icon_kind: str = "",
        hover_accent: Optional[str] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(text, parent)
        self._accent = accent
        self._hover_accent = hover_accent
        self._icon_kind = icon_kind
        self._icon_px = 13
        self._text_col = "#F8FAFC"
        self._sub_col = "#8B98A9"
        self._active = False
        self._underline = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(_make_font(9, 600))
        self.setFixedHeight(38)
        self.setFlat(True)
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(_make_font(9, 700))
        tw = fm.horizontalAdvance(self.text())
        if self._icon_kind:
            w = self._icon_px + 5 + tw + 14
        else:
            w = tw + 18
        return QSize(max(48, w), 38)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def set_theme_accent(self, accent: str, text_col: str = "#F8FAFC", sub_col: str = "#8B98A9") -> None:
        self._accent = accent
        self._text_col = text_col
        self._sub_col = sub_col
        self.update()

    def set_active(self, active: bool) -> None:
        if self._active == active:
            return
        self._active = active
        self._anim.stop()
        self._anim.setStartValue(self._underline)
        self._anim.setEndValue(1.0 if active else 0.0)
        self._anim.start()
        self.update()

    def _on_anim(self, val: Any) -> None:
        self._underline = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = self.rect()
        hovered = self.underMouse()
        if hovered and not self._active:
            p.setPen(Qt.PenStyle.NoPen)
            if self._hover_accent:
                p.setBrush(_hex_to_qcolor(self._hover_accent, 36))
            else:
                p.setBrush(_hex_to_qcolor(self._text_col, 16))
            p.drawRoundedRect(r.adjusted(1, 5, -1, -5), 8, 8)

        if self._active:
            txt_col_str = self._text_col
            ico_col_str = self._accent
        elif hovered:
            txt_col_str = self._text_col
            ico_col_str = self._hover_accent or self._text_col
        else:
            txt_col_str = self._sub_col
            ico_col_str = self._hover_accent if (self._hover_accent and self._icon_kind == "discord") else self._sub_col

        font = _make_font(9, 700 if self._active else 600)
        p.setFont(font)
        p.setPen(QColor(txt_col_str))

        if self._icon_kind:
            fm = QFontMetrics(font)
            tw = fm.horizontalAdvance(self.text())
            gap = 5
            total_w = self._icon_px + gap + tw
            start_x = (r.width() - total_w) / 2.0
            ico_y = (r.height() - self._icon_px) / 2.0
            pm = make_vector_pixmap(self._icon_kind, ico_col_str, self._icon_px)
            p.drawPixmap(QRectF(start_x, ico_y, self._icon_px, self._icon_px), pm, QRectF(pm.rect()))
            txt_rect = QRectF(start_x + self._icon_px + gap, 0.0, tw + 2.0, float(r.height()))
            p.drawText(txt_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        else:
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())

        if self._underline > 0.01:
            bar_w = max(12.0, (r.width() - 14) * self._underline)
            x0 = (r.width() - bar_w) / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_hex_to_qcolor(self._accent))
            p.drawRoundedRect(QRectF(x0, r.height() - 3.2, bar_w, 2.6), 1.3, 1.3)
        p.end()


class IconTileButton(QPushButton):
    def __init__(
        self,
        icon_kind: str,
        tooltip: str = "",
        size: int = 34,
        icon_px: int = 16,
        danger_hover: bool = False,
        frosted: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._kind = icon_kind
        self._icon_px = icon_px
        self._danger = danger_hover
        self._frosted = frosted
        self._accent = "#10B981"
        self._hover_t = 0.0
        self._dot = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)
        self.setStyleSheet("background: transparent; border: none;")

    def set_accent(self, accent: str) -> None:
        self._accent = accent
        self.update()

    def set_dot(self, show: bool) -> None:
        self._dot = show
        self.update()

    def _on_anim(self, val: Any) -> None:
        self._hover_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = self.rect().adjusted(1, 1, -1, -1)
        if self._frosted:
            if self._danger and self._hover_t > 0.05:
                bg = QColor(220, 48, 48, int(180 + 48 * self._hover_t))
                bd = QColor(248, 113, 113, int(190 + 55 * self._hover_t))
            else:
                bg = QColor(14, 18, 28, int(172 + 44 * self._hover_t))
                bd = QColor(255, 255, 255, int(48 + 70 * self._hover_t))
            p.setBrush(bg)
            p.setPen(QPen(bd, 1.0))
            p.drawRoundedRect(QRectF(r), 10.0, 10.0)
        elif self._hover_t > 0.01:
            if self._danger:
                bg = QColor(239, 68, 68, int(210 * self._hover_t))
                bd = QColor(248, 113, 113, int(230 * self._hover_t))
            else:
                bg = QColor(255, 255, 255, int(22 * self._hover_t))
                bd = QColor(255, 255, 255, int(42 * self._hover_t))
            p.setBrush(bg)
            p.setPen(QPen(bd, 1.0))
            p.drawRoundedRect(QRectF(r), 8.0, 8.0)

        col = "#FFFFFF" if (self._frosted or self._hover_t > 0.4 or (self._danger and self._hover_t > 0.1)) else "#C4CFDD"
        pm = make_vector_pixmap(self._kind, col, self._icon_px)
        ix = (self.width() - self._icon_px) // 2
        iy = (self.height() - self._icon_px) // 2
        p.drawPixmap(QRect(ix, iy, self._icon_px, self._icon_px), pm)
        if self._dot:
            p.setPen(QPen(QColor("#090C10"), 1.5))
            p.setBrush(_hex_to_qcolor(self._accent))
            p.drawEllipse(QPointF(self.width() - 8.5, 8.5), 3.4, 3.4)
        p.end()


class HeroLaunchButton(QPushButton):
    def __init__(self, text: str = "Launch", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self._accent = "#10B981"
        self._companion = "#06B6D4"
        self._idle_label = text
        self._hover_t = 0.0
        self._pressed = False
        self._busy = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(165)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(48)
        self.setMinimumWidth(158)
        self.setStyleSheet("background: transparent; border: none;")

    def set_colors(self, accent: str, companion: str) -> None:
        self._accent = accent
        self._companion = companion
        self.update()

    def set_idle_label(self, label: str) -> None:
        self._idle_label = label or "Launch"
        if not self._busy:
            self.setText(self._idle_label)
            self.update()

    def set_busy(self, busy: bool, label: str = "Launching...") -> None:
        self._busy = busy
        self.setEnabled(not busy)
        self.setText(label if busy else self._idle_label)
        self.update()

    def _on_anim(self, val: Any) -> None:
        self._hover_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._pressed = False
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        press_dy = 1.5 if self._pressed else 0.0
        r = QRectF(self.rect()).adjusted(3.0, 3.0 + press_dy, -3.0, -3.0 + press_dy)

        # Painted soft outer ambient halo on hover
        if self.isEnabled():
            halo_alpha = int(38 + 68 * self._hover_t)
            p.setPen(QPen(_hex_to_qcolor(self._accent, halo_alpha), 4.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), 11.0, 11.0)

        c1 = _hex_to_qcolor(self._accent)
        c2 = _hex_to_qcolor(self._companion)
        if self._hover_t > 0.01 and self.isEnabled():
            c1 = c1.lighter(100 + int(15 * self._hover_t))
            c2 = c2.lighter(100 + int(15 * self._hover_t))
        if not self.isEnabled():
            c1.setAlpha(155)
            c2.setAlpha(155)

        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        p.setPen(QPen(QColor(255, 255, 255, int(52 + 45 * self._hover_t)), 1.0))
        p.setBrush(grad)
        p.drawRoundedRect(r, 10.0, 10.0)

        sheen = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.55))
        sheen.setColorAt(0.0, QColor(255, 255, 255, int(58 + 26 * self._hover_t)))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sheen)
        p.drawRoundedRect(r.adjusted(1, 1, -1, -r.height() * 0.42), 9.0, 9.0)

        ink = _contrast_ink(self._accent)
        p.setPen(QColor(ink))
        p.setFont(_make_font(11, 700))
        txt = self.text()
        txt_w = p.fontMetrics().horizontalAdvance(txt)
        icon_sz = 14 if not self._busy else 0
        gap = 7 if icon_sz else 0
        start_x = (self.width() - (icon_sz + gap + txt_w)) / 2.0
        if icon_sz:
            p.drawPixmap(int(start_x), int((self.height() - icon_sz) / 2.0 + press_dy), make_vector_pixmap("play", ink, icon_sz))
        p.drawText(
            QRectF(start_x + icon_sz + gap, press_dy, txt_w + 4, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            txt,
        )
        p.end()


class LowCoreLoadingBar(QWidget):
    """Classic LowCore glowing gradient + specular shimmer loading bar with inline stage caption & % badge."""

    def __init__(self, theme_dict: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme: Dict[str, Any] = {}
        self._rgb_qcolors: List[QColor] = []
        self._min = 0
        self._max = 100
        self._val = 0
        self._target_frac = 0.0
        self._display_frac = 0.0
        self._phase = 0.0
        self._phase_ms = 0
        self._stage_text = ""
        self._active = False
        self._clip_cache: Optional[QPainterPath] = None
        self._clip_cache_key: Optional[Tuple[int, int]] = None
        self.setMinimumHeight(0)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(30)
        self._anim_timer.timeout.connect(self._tick)
        self.set_theme_colors(theme_dict)

    def set_theme_colors(self, theme_dict: Optional[Dict[str, Any]], rgb_stops: Optional[List[str]] = None) -> None:
        self._theme = dict(theme_dict or {})
        stops = rgb_stops if rgb_stops is not None else (self._theme.get("rgb_stops") or [])
        self._rgb_qcolors = [QColor(c) for c in stops] if stops else []
        self.update()

    def setActive(self, active: bool) -> None:
        self._active = bool(active)
        if self._active and self.isVisible() and self.height() >= 4:
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        elif not self._active and abs(self._display_frac - self._target_frac) < 0.002:
            self._anim_timer.stop()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if (self._active or abs(self._display_frac - self._target_frac) >= 0.002) and self.height() >= 4:
            if not self._anim_timer.isActive():
                self._anim_timer.start()

    def hideEvent(self, event) -> None:
        self._anim_timer.stop()
        super().hideEvent(event)

    def reset_for_run(self, stage_text: str = "Preparing...") -> None:
        self._min = 0
        self._max = 100
        self._val = 0
        self._target_frac = 0.0
        self._display_frac = 0.0
        self._stage_text = str(stage_text or "")
        self._active = True
        if self.isVisible() and not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def setRange(self, minimum: int, maximum: int) -> None:
        self._min = int(minimum)
        self._max = int(maximum)
        self._recompute_target()
        self.update()

    def setMaximum(self, maximum: int) -> None:
        self._max = int(maximum)
        self._recompute_target()
        if self._max <= 0 and self._active and self.isVisible() and not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def value(self) -> int:
        return self._val

    def setValue(self, value: int) -> None:
        self._val = int(value)
        self._active = True
        self._recompute_target()
        if self.isVisible() and not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def setStageText(self, text: str) -> None:
        self._stage_text = str(text or "")
        self.update()

    def _recompute_target(self) -> None:
        span = self._max - self._min
        if self._max <= 0 or span <= 0:
            return
        self._target_frac = max(0.0, min(1.0, (self._val - self._min) / float(span)))

    def _tick(self) -> None:
        if self.height() < 4 or not self.isVisible():
            self._anim_timer.stop()
            return
        self._phase_ms = (self._phase_ms + 36) % 1000
        self._phase = self._phase_ms * 0.001
        diff = self._target_frac - self._display_frac
        if -0.002 < diff < 0.002:
            self._display_frac = self._target_frac
            if not self._active:
                self._anim_timer.stop()
        else:
            self._display_frac = self._display_frac + (diff * 0.28)
        self.update()

    def paintEvent(self, event) -> None:
        h = self.height()
        w = self.width()
        if h < 4 or w < 12:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        t = self._theme or {}
        track_bg = QColor(t.get("input_bg", "#13151B"))
        track_bg.setAlpha(232)
        border_col = QColor(t.get("border", "#2B3040"))
        accent = QColor(t.get("accent", "#E85A52"))
        accent_hi = accent.lighter(132)
        text_col = QColor(t.get("text", "#F8FAFC"))
        muted_col = QColor(t.get("text_sub", "#CBD5E1"))

        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = min(h / 2.0, 12.0)

        key = (w, h)
        if self._clip_cache is None or self._clip_cache_key != key:
            clip = QPainterPath()
            clip.addRoundedRect(rect, radius, radius)
            self._clip_cache = clip
            self._clip_cache_key = key
        else:
            clip = self._clip_cache

        p.setPen(QPen(border_col, 1.15))
        p.setBrush(track_bg)
        p.drawPath(clip)

        p.save()
        p.setClipPath(clip)

        is_indet = (self._max <= 0)
        if is_indet:
            seg_w = max(56.0, w * 0.34)
            t_wave = self._phase * 2.0
            u = t_wave if t_wave <= 1.0 else (2.0 - t_wave)
            pos = u * u * (3.0 - 2.0 * u)
            start_x = pos * (w - seg_w)
            if self._rgb_qcolors:
                n = len(self._rgb_qcolors)
                grad = QLinearGradient(start_x, 0, start_x + seg_w, 0)
                for i, qc in enumerate(self._rgb_qcolors):
                    c_tmp = QColor(qc)
                    c_tmp.setAlpha(185 if (i == 0 or i == n - 1) else 245)
                    grad.setColorAt(i / float(max(1, n - 1)), c_tmp)
            else:
                grad = QLinearGradient(start_x, 0, start_x + seg_w, 0)
                c0 = QColor(accent)
                c0.setAlpha(48)
                c1 = QColor(accent_hi)
                c1.setAlpha(242)
                grad.setColorAt(0.0, c0)
                grad.setColorAt(0.5, c1)
                grad.setColorAt(1.0, c0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(QRectF(start_x, 1.0, seg_w, h - 2.0), radius - 1.0, radius - 1.0)
            pct_txt = "LOADING"
        else:
            fill_w = max(0.0, w * self._display_frac)
            if fill_w > 2.0:
                if self._rgb_qcolors:
                    qcols = self._rgb_qcolors
                    n = len(qcols)
                    span = max(80.0, float(w))
                    shift = (self._phase % 1.0) * span
                    grad = QLinearGradient(shift - span, 0, shift, 0)
                    grad.setSpread(QLinearGradient.Spread.RepeatSpread)
                    for i, qc in enumerate(qcols):
                        grad.setColorAt(i / float(n), qc)
                    grad.setColorAt(1.0, qcols[0])
                else:
                    grad = QLinearGradient(0, 0, max(fill_w, 12.0), 0)
                    grad.setColorAt(0.0, QColor(accent).darker(115))
                    grad.setColorAt(0.74, QColor(accent))
                    grad.setColorAt(1.0, QColor(accent_hi))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(grad))
                p.drawRect(QRectF(0.0, 0.0, fill_w, h))

                # Specular shimmer wave sweeping across filled bar
                if self._display_frac < 0.995 or self._active:
                    sweep_w = max(38.0, w * 0.18)
                    sx = -sweep_w + self._phase * (fill_w + sweep_w * 2.0)
                    shimmer = QLinearGradient(sx, 0, sx + sweep_w, 0)
                    shimmer.setColorAt(0.0, QColor(255, 255, 255, 0))
                    shimmer.setColorAt(0.5, QColor(255, 255, 255, 76))
                    shimmer.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.setBrush(QBrush(shimmer))
                    p.drawRect(QRectF(0.0, 0.0, fill_w, h))

                # Crisp glowing leading tip
                p.setBrush(QColor(255, 255, 255, 145))
                p.drawRect(QRectF(max(0.0, fill_w - 2.5), 1.0, 2.5, h - 2.0))

            pct = int(round(self._display_frac * 100))
            pct_txt = f"{pct}%"

        p.restore()

        # Render inline stage caption on left + bold % badge on right
        if h >= 18:
            font = _make_font(9, 700)
            p.setFont(font)
            fm = QFontMetrics(font)
            pct_w = fm.horizontalAdvance(pct_txt) + 14

            p.setPen(QColor(0, 0, 0, 145))
            p.drawText(QRectF(w - pct_w - 7, 1, pct_w, h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_txt)
            p.setPen(text_col if self._display_frac > 0.85 else muted_col)
            p.drawText(QRectF(w - pct_w - 8, 0, pct_w, h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_txt)

            if self._stage_text:
                avail_w = max(24, w - pct_w - 24)
                elided = fm.elidedText(self._stage_text, Qt.TextElideMode.ElideRight, avail_w)
                p.setPen(QColor(0, 0, 0, 155))
                p.drawText(QRectF(13, 1, avail_w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)
                p.setPen(text_col)
                p.drawText(QRectF(12, 0, avail_w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)

        p.end()


class SpotifyPollWorker(QThread):
    """Lightweight off-UI-thread Spotify track detector (zero frame drops)."""

    detected = pyqtSignal(object)

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        track = None
        sp = _get_spotify_mod()
        fn = getattr(sp, "get_spotify_now_playing", None) if sp is not None else None
        if fn is not None:
            try:
                track = fn()
            except Exception:
                track = None
        if not self.isInterruptionRequested():
            self.detected.emit(track)


class _SpotifyBadgeWidget(QWidget):
    """Crisp vector Spotify emblem + subtle animated 3-bar EQ when actively playing."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._playing = False
        self._phase = 0.0
        self.setFixedSize(36, 20)

    def set_playing(self, playing: bool) -> None:
        if self._playing != playing:
            self._playing = playing
            self.update()

    def step_eq(self) -> None:
        self._phase = (self._phase + 0.55) % (math.tau * 2.0)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Authentic Spotify green circle (#1DB954) with 3 curved white soundwave arcs
        cx, cy, rad = 10.0, 10.0, 8.5
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1DB954" if self._playing else "#334155"))
        p.drawEllipse(QPointF(cx, cy), rad, rad)

        wave_col = QColor("#07150C" if self._playing else "#94A3B8")
        for idx, (y_off, span_x, bend, pen_w) in enumerate((
            (-2.6, 4.9, 1.35, 1.55),
            (0.2, 4.1, 1.15, 1.40),
            (2.8, 3.2, 0.90, 1.25),
        )):
            path = QPainterPath()
            path.moveTo(cx - span_x, cy + y_off + 0.6)
            path.quadTo(cx, cy + y_off - bend, cx + span_x, cy + y_off + 1.0)
            p.setPen(QPen(wave_col, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

        # 3 mini live equalizer bars beside icon
        bar_col = QColor("#1DB954" if self._playing else "#475569")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bar_col)
        for i in range(3):
            if self._playing:
                bh = 4.0 + (math.sin(self._phase + i * 1.65) * 0.5 + 0.5) * 8.5
            else:
                bh = 3.2 + (i % 2) * 1.4
            bx = 22.5 + i * 4.0
            p.drawRoundedRect(QRectF(bx, 16.0 - bh, 2.4, bh), 1.1, 1.1)
        p.end()


class SpotifyArtWorker(QThread):
    """Off-UI-thread square album cover fetcher + dominant accent extractor."""

    ready = pyqtSignal(str, QImage, str)

    def __init__(self, track_key: str, artist: str, title: str, art_url: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._key = track_key
        self._artist = artist
        self._title = title
        self._art_url = art_url

    def run(self) -> None:
        img = QImage()
        tint = "#1DB954"
        sp = _get_spotify_mod()
        fn = getattr(sp, "fetch_spotify_artwork_bytes", None) if sp is not None else None
        if fn is not None:
            try:
                raw = fn(self._artist, self._title, self._art_url)
                if raw:
                    loaded = QImage()
                    if loaded.loadFromData(raw) and not loaded.isNull():
                        side = min(loaded.width(), loaded.height())
                        if side > 0:
                            sx = (loaded.width() - side) // 2
                            sy = (loaded.height() - side) // 2
                            sq = loaded.copy(sx, sy, side, side)
                            img = sq.scaled(
                                128,
                                128,
                                Qt.AspectRatioMode.IgnoreAspectRatio,
                                Qt.TransformationMode.SmoothTransformation,
                            )
                            # Sample vibrant dominant color for ambient card glow
                            tiny = img.scaled(8, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
                            best_score = -1.0
                            for py in range(8):
                                for px in range(8):
                                    c = tiny.pixelColor(px, py)
                                    h, s, v, _ = c.getHsvF()
                                    if h >= 0.0 and v > 0.28:
                                        sc = s * 1.4 + v * 0.5
                                        if sc > best_score:
                                            best_score = sc
                                            boost = QColor.fromHsvF(h, max(0.52, min(0.92, s)), max(0.55, min(0.88, v)))
                                            tint = boost.name()
            except Exception:
                img = QImage()
        self.ready.emit(self._key, img, tint)


class _SpinningVinylDisc(QWidget):
    """Big 82x82 animated spinning vinyl ('movie disc') with circular song album art, grooves, sheen & tonearm."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(84, 84)
        self._playing = False
        self._angle = 0.0
        self._arm_t = 0.0  # 0.0 = lifted off record, 1.0 = needle resting on spinning disc
        self._accent = "#1DB954"
        self._cover_pm: Optional[QPixmap] = None
        self._cover_key: str = ""
        self._static_base_pm: Optional[QPixmap] = None
        self._static_top_pm: Optional[QPixmap] = None
        self._static_key: Optional[Tuple[bool, str]] = None

    def _ensure_static_layers(self) -> None:
        key = (self._playing, self._accent)
        if self._static_base_pm is not None and self._static_top_pm is not None and self._static_key == key:
            return
        self._static_key = key
        cx, cy = 41.0, 42.0
        outer_r = 35.5
        glow_col = _hex_to_qcolor(self._accent if self._playing else "#1DB954")

        base = QPixmap(84, 84)
        base.fill(Qt.GlobalColor.transparent)
        pb = QPainter(base)
        pb.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        halo = QRadialGradient(QPointF(cx, cy), 41.5)
        halo.setColorAt(0.42, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 108 if self._playing else 36))
        halo.setColorAt(0.78, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 42 if self._playing else 12))
        halo.setColorAt(1.0, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 0))
        pb.setPen(Qt.PenStyle.NoPen)
        pb.setBrush(halo)
        pb.drawEllipse(QPointF(cx, cy), 41.5, 41.5)

        vinyl_grad = QRadialGradient(QPointF(cx - 8.0, cy - 10.0), outer_r * 1.45)
        vinyl_grad.setColorAt(0.0, QColor("#252B36"))
        vinyl_grad.setColorAt(0.55, QColor("#11141B"))
        vinyl_grad.setColorAt(1.0, QColor("#06080C"))
        pb.setBrush(vinyl_grad)
        pb.setPen(QPen(QColor(255, 255, 255, 46 if self._playing else 26), 1.25))
        pb.drawEllipse(QPointF(cx, cy), outer_r, outer_r)

        pb.setBrush(Qt.BrushStyle.NoBrush)
        for gr_r, alpha in ((32.6, 26), (30.1, 20), (27.6, 24)):
            pb.setPen(QPen(QColor(255, 255, 255, alpha), 0.75))
            pb.drawEllipse(QPointF(cx, cy), gr_r, gr_r)
        pb.end()
        self._static_base_pm = base

        top = QPixmap(84, 84)
        top.fill(Qt.GlobalColor.transparent)
        pt = QPainter(top)
        pt.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        sheen = QLinearGradient(cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 42))
        sheen.setColorAt(0.32, QColor(255, 255, 255, 8))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.84, QColor(255, 255, 255, 18))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        pt.setPen(Qt.PenStyle.NoPen)
        pt.setBrush(sheen)
        pt.drawEllipse(QPointF(cx, cy), outer_r - 0.6, outer_r - 0.6)

        pt.setBrush(QColor(15, 18, 26, 225))
        pt.setPen(QPen(QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 220 if self._playing else 120), 1.8))
        pt.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
        pt.setPen(Qt.PenStyle.NoPen)
        pt.setBrush(QColor("#07090E"))
        pt.drawEllipse(QPointF(cx, cy), 2.8, 2.8)
        pt.end()
        self._static_top_pm = top

    def set_playing(self, playing: bool) -> None:
        if self._playing != playing:
            self._playing = playing
            self.update()

    def set_accent(self, hex_col: str) -> None:
        if hex_col and hex_col != self._accent:
            self._accent = hex_col
            self.update()

    def set_cover_image(self, img: Optional[QImage], key: str = "") -> None:
        self._cover_key = key
        if img is None or img.isNull():
            self._cover_pm = None
        else:
            sz = 96
            pm = QPixmap(sz, sz)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            path = QPainterPath()
            path.addEllipse(QRectF(0.0, 0.0, float(sz), float(sz)))
            p.setClipPath(path)
            p.drawImage(QRectF(0.0, 0.0, float(sz), float(sz)), img)
            p.end()
            self._cover_pm = pm
        self.update()

    def step_spin(self) -> bool:
        changed = False
        if self._playing:
            self._angle = (self._angle + 3.0) % 360.0
            if self._arm_t < 1.0:
                self._arm_t = min(1.0, self._arm_t + 0.18)
            changed = True
        elif self._arm_t > 0.0:
            self._arm_t = max(0.0, self._arm_t - 0.18)
            changed = True
        if changed:
            self.update()
        return changed

    def paintEvent(self, event) -> None:
        self._ensure_static_layers()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        cx, cy = 41.0, 42.0
        art_r = 24.5

        if self._static_base_pm is not None:
            p.drawPixmap(0, 0, self._static_base_pm)

        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle)
        if self._cover_pm is not None and not self._cover_pm.isNull():
            p.drawPixmap(
                QRectF(-art_r, -art_r, art_r * 2.0, art_r * 2.0),
                self._cover_pm,
                QRectF(self._cover_pm.rect()),
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 145), 1.4))
            p.drawEllipse(QPointF(0.0, 0.0), art_r, art_r)
        else:
            lbl_grad = QLinearGradient(-art_r, -art_r, art_r, art_r)
            if self._playing:
                lbl_grad.setColorAt(0.0, QColor("#22D366"))
                lbl_grad.setColorAt(1.0, QColor("#15803D"))
            else:
                lbl_grad.setColorAt(0.0, QColor("#1E293B"))
                lbl_grad.setColorAt(1.0, QColor("#0F172A"))
            p.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
            p.setBrush(lbl_grad)
            p.drawEllipse(QPointF(0.0, 0.0), art_r, art_r)

            wc = QColor("#06170C" if self._playing else "#1DB954")
            for y_off, span_x, bend, pw in ((-6.8, 10.5, 2.8, 2.3), (-0.8, 8.6, 2.2, 2.0), (5.0, 6.6, 1.7, 1.8)):
                sp = QPainterPath()
                sp.moveTo(-span_x, y_off + 1.4)
                sp.quadTo(0.0, y_off - bend, span_x, y_off + 2.0)
                p.setPen(QPen(wc, pw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(sp)
        p.restore()

        if self._static_top_pm is not None:
            p.drawPixmap(0, 0, self._static_top_pm)

        pivot_x, pivot_y = 75.0, 12.5
        arm_angle = -8.0 + self._arm_t * 24.0
        p.save()
        p.translate(pivot_x, pivot_y)
        p.rotate(arm_angle)
        p.setPen(QPen(QColor(226, 232, 240, 200 if self._playing else 125), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0.0, 0.0), QPointF(-4.5, 21.0))
        p.drawLine(QPointF(-4.5, 21.0), QPointF(-9.5, 26.5))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1DB954" if self._playing else "#64748B"))
        p.drawRoundedRect(QRectF(-12.2, 24.8, 5.2, 3.6), 1.2, 1.2)
        p.setBrush(QColor("#1E293B"))
        p.setPen(QPen(QColor(255, 255, 255, 95), 1.0))
        p.drawEllipse(QPointF(0.0, 0.0), 4.0, 4.0)
        p.restore()
        p.end()


class _SpotifyMediaBtn(QPushButton):
    """Crisp custom-painted Prev / Play-Pause / Next button for the Launch Spotify vinyl card."""

    def __init__(self, kind: str, tooltip: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._kind = kind
        self._playing = False
        self._hovered = False
        self.setFixedSize(28, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setFlat(True)

    def set_playing(self, playing: bool) -> None:
        if self._playing != playing:
            self._playing = playing
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        is_main = self._kind == "play_pause"
        if is_main:
            bg = QColor("#22C55E" if self._hovered else "#1DB954") if self._playing else QColor(255, 255, 255, 42 if self._hovered else 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r, 8.0, 8.0)
        elif self._hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 28))
            p.drawRoundedRect(r, 7.0, 7.0)

        ink = QColor("#05140A" if (is_main and self._playing) else ("#FFFFFF" if self._hovered else "#CBD5E1"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        cx, cy = r.center().x(), r.center().y()
        if self._kind == "prev":
            p.drawRoundedRect(QRectF(cx - 5.2, cy - 4.2, 1.8, 8.4), 0.7, 0.7)
            tri = QPolygonF([QPointF(cx + 4.8, cy - 4.4), QPointF(cx - 2.6, cy), QPointF(cx + 4.8, cy + 4.4)])
            p.drawPolygon(tri)
        elif self._kind == "next":
            p.drawRoundedRect(QRectF(cx + 3.4, cy - 4.2, 1.8, 8.4), 0.7, 0.7)
            tri = QPolygonF([QPointF(cx - 4.8, cy - 4.4), QPointF(cx + 2.6, cy), QPointF(cx - 4.8, cy + 4.4)])
            p.drawPolygon(tri)
        else:
            if self._playing:
                p.drawRoundedRect(QRectF(cx - 3.6, cy - 4.4, 2.5, 8.8), 0.9, 0.9)
                p.drawRoundedRect(QRectF(cx + 1.1, cy - 4.4, 2.5, 8.8), 0.9, 0.9)
            else:
                tri = QPolygonF([QPointF(cx - 3.2, cy - 4.8), QPointF(cx + 5.0, cy), QPointF(cx - 3.2, cy + 4.8)])
                p.drawPolygon(tri)
        p.end()


class SpotifyNowPlayingBar(QFrame):
    """Big floating Launch-screen Spotify Vinyl Disc Card with spinning album artwork & media controls."""

    def __init__(self, theme: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("spotifyHeroCard")
        self.setFixedSize(356, 108)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._theme = theme
        self._playing = False
        self._paused = False
        self._resizing = False
        self._window_active = True
        self._rpc_enabled = False
        self._art_tint = "#1DB954"
        self._track_key = ""
        self._last_track: Optional[Dict[str, str]] = None
        self._ready_title = "Spotify Ready"
        self._ready_hint = "Play a song on Spotify"
        self._poll_worker: Optional[SpotifyPollWorker] = None
        self._art_worker: Optional[SpotifyArtWorker] = None
        self._art_workers: List[QThread] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 14, 10)
        lay.setSpacing(12)

        # Left centerpiece: Big spinning vinyl ("movie disc") with song album cover thumbnail!
        self._disc = _SpinningVinylDisc()
        self._disc.setCursor(Qt.CursorShape.PointingHandCursor)
        self._disc.setToolTip("Click to refresh Spotify track")
        lay.addWidget(self._disc, 0, Qt.AlignmentFlag.AlignVCenter)

        # Right column: Spotify header + EQ, big song title, artist, and media controls
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 1, 0, 1)
        info_col.setSpacing(2)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self._badge = _SpotifyBadgeWidget()
        top_row.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self._live_pill = QLabel("SPOTIFY")
        self._live_pill.setFont(_make_font(6, 800, letter_spacing=0.9))
        top_row.addWidget(self._live_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        top_row.addStretch(1)
        info_col.addLayout(top_row)

        self._title_lbl = QLabel(self._ready_title)
        self._title_lbl.setFont(_make_font(11, 800))
        self._title_lbl.setFixedHeight(22)
        info_col.addWidget(self._title_lbl)

        self._artist_lbl = QLabel(self._ready_hint)
        self._artist_lbl.setFont(_make_font(9, 500))
        self._artist_lbl.setFixedHeight(18)
        info_col.addWidget(self._artist_lbl)

        ctrl_row = QHBoxLayout()
        ctrl_row.setContentsMargins(0, 3, 0, 0)
        ctrl_row.setSpacing(6)

        self._btn_prev = _SpotifyMediaBtn("prev", "Previous Track")
        self._btn_play = _SpotifyMediaBtn("play_pause", "Play / Pause")
        self._btn_next = _SpotifyMediaBtn("next", "Next Track")
        self._btn_prev.clicked.connect(lambda: self._send_media("prev"))
        self._btn_play.clicked.connect(lambda: self._send_media("play_pause"))
        self._btn_next.clicked.connect(lambda: self._send_media("next"))
        ctrl_row.addWidget(self._btn_prev)
        ctrl_row.addWidget(self._btn_play)
        ctrl_row.addWidget(self._btn_next)
        ctrl_row.addStretch(1)

        self._status_hint = QLabel("LIVE")
        self._status_hint.setFont(_make_font(7, 800, letter_spacing=0.7))
        self._status_hint.hide()
        ctrl_row.addWidget(self._status_hint, 0, Qt.AlignmentFlag.AlignVCenter)

        info_col.addLayout(ctrl_row)
        lay.addLayout(info_col, 1)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Spotify Now Playing (click to refresh)")

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(6000)
        self._poll_timer.timeout.connect(self.refresh_now)

        # ~18 FPS ultra-lightweight disc rotation + EQ animation (pauses when hidden/inactive/resizing/idle!)
        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(55)
        self._spin_timer.timeout.connect(self._on_anim_tick)
        self._eq_div = 0

        self.set_theme(theme)
        QTimer.singleShot(950, self._start_polling)

    def _start_polling(self) -> None:
        if self.isVisible() and self._window_active:
            self.refresh_now()
            if not self._poll_timer.isActive():
                self._poll_timer.start()

    def _on_anim_tick(self) -> None:
        if not self.isVisible() or not self._window_active:
            self._spin_timer.stop()
            return
        moving = self._disc.step_spin()
        self._eq_div = (self._eq_div + 1) % 3
        if self._eq_div == 0 and self._playing:
            self._badge.step_eq()
        if not self._playing and not moving:
            self._spin_timer.stop()

    def _send_media(self, action: str) -> None:
        sp = _get_spotify_mod()
        fn = getattr(sp, "send_spotify_media_key", None) if sp is not None else None
        if fn is not None:
            fn(action)
            QTimer.singleShot(550, self.refresh_now)
            QTimer.singleShot(1400, self.refresh_now)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.refresh_now()
        super().mousePressEvent(event)

    def refresh_now(self) -> None:
        if not self.isVisible() or not self._window_active:
            return
        if self._poll_worker is not None:
            try:
                if self._poll_worker.isRunning():
                    return
            except RuntimeError:
                self._poll_worker = None
        w = SpotifyPollWorker(self)
        self._poll_worker = w

        def _on_done(track: Any) -> None:
            self._apply_track(track if isinstance(track, dict) else None)

        def _on_fin() -> None:
            if self._poll_worker is w:
                self._poll_worker = None
            w.deleteLater()

        w.detected.connect(_on_done)
        w.finished.connect(_on_fin)
        w.start()

    def _fetch_artwork(self, track_key: str, artist: str, title: str, art_url: str) -> None:
        if self._art_worker is not None:
            try:
                self._art_worker.ready.disconnect()
            except Exception:
                pass
        w = SpotifyArtWorker(track_key, artist, title, art_url, self)
        self._art_worker = w
        self._art_workers.append(w)

        def _on_art(key: str, img: QImage, tint: str) -> None:
            if key != self._track_key:
                return
            self._disc.set_cover_image(img if not img.isNull() else None, key)
            self._art_tint = tint or "#1DB954"
            self._disc.set_accent(self._art_tint)
            self.update()

        def _on_fin() -> None:
            if self._art_worker is w:
                self._art_worker = None
            try:
                if w in self._art_workers:
                    self._art_workers.remove(w)
            except Exception:
                pass
            w.deleteLater()

        w.ready.connect(_on_art)
        w.finished.connect(_on_fin)
        w.start()

    def _apply_track(self, track: Optional[Dict[str, Any]]) -> None:
        has_song = bool(track and (track.get("title") or track.get("song")))
        is_paused_resp = bool(track and track.get("paused"))

        if has_song and not is_paused_resp:
            raw_title = str(track.get("title") or track.get("song") or "").strip()
            raw_artist = str(track.get("artist") or "").strip()
            art_url = str(track.get("art_url") or "").strip()
            self._last_track = {"title": raw_title, "artist": raw_artist, "art_url": art_url}
            tkey = f"{raw_artist.lower()}|{raw_title.lower()}"

            disp_title = raw_title if len(raw_title) <= 26 else (raw_title[:25].rstrip() + "…")
            disp_artist = raw_artist if len(raw_artist) <= 30 else (raw_artist[:29].rstrip() + "…")

            self._title_lbl.setText(disp_title)
            self._artist_lbl.setText(disp_artist or "Spotify")
            self._live_pill.setText("NOW PLAYING")
            self._status_hint.show()
            self._playing = True
            self._paused = False
            if tkey != self._track_key:
                self._track_key = tkey
                self._fetch_artwork(tkey, raw_artist, raw_title, art_url)
        elif has_song or self._last_track is not None:
            # Song was paused or stopped — keep the last played song title, artist & vinyl album art visible!
            src = track if has_song else self._last_track
            raw_title = str((src or {}).get("title") or (src or {}).get("song") or "").strip()
            raw_artist = str((src or {}).get("artist") or "").strip()
            art_url = str((src or {}).get("art_url") or "").strip()
            if has_song:
                self._last_track = {"title": raw_title, "artist": raw_artist, "art_url": art_url}
            tkey = f"{raw_artist.lower()}|{raw_title.lower()}"

            disp_title = raw_title if len(raw_title) <= 26 else (raw_title[:25].rstrip() + "…")
            disp_artist = raw_artist if len(raw_artist) <= 30 else (raw_artist[:29].rstrip() + "…")

            self._title_lbl.setText(disp_title)
            self._artist_lbl.setText(disp_artist or "Spotify")
            self._live_pill.setText("PAUSED")
            self._status_hint.hide()
            self._playing = False
            self._paused = True
            if tkey and tkey != self._track_key:
                self._track_key = tkey
                self._fetch_artwork(tkey, raw_artist, raw_title, art_url)
        else:
            self._title_lbl.setText(self._ready_title)
            self._artist_lbl.setText(self._ready_hint)
            self._live_pill.setText("SPOTIFY")
            self._status_hint.hide()
            self._playing = False
            self._paused = False
            if self._track_key:
                self._track_key = ""
                self._art_tint = "#1DB954"
                self._disc.set_cover_image(None, "")
                self._disc.set_accent("#1DB954")

        self._badge.set_playing(self._playing)
        self._disc.set_playing(self._playing)
        self._btn_play.set_playing(self._playing)
        self._style_pills()
        self._sync_timers()
        self.update()

    def apply_language(self, tr_fn: Any) -> None:
        self._ready_title = tr_fn("ui_spotify_ready", "Spotify Ready")
        self._ready_hint = tr_fn("ui_spotify_hint", "Play a song on Spotify")
        if not self._playing and not self._paused:
            self._title_lbl.setText(self._ready_title)
            self._artist_lbl.setText(self._ready_hint)

    def _sync_timers(self) -> None:
        can_run = self.isVisible() and self._window_active and not self._resizing
        if can_run and not self._poll_timer.isActive():
            self._poll_timer.start()
        elif not can_run and self._poll_timer.isActive():
            self._poll_timer.stop()

        want_spin = can_run and (self._playing or self._disc._arm_t > 0.0)
        if want_spin and not self._spin_timer.isActive():
            self._spin_timer.start()
        elif not want_spin and self._spin_timer.isActive():
            self._spin_timer.stop()

    def set_resizing(self, active: bool) -> None:
        self._resizing = bool(active)
        self._sync_timers()

    def set_window_active(self, active: bool) -> None:
        self._window_active = bool(active)
        self._sync_timers()

    def set_rpc_enabled(self, enabled: bool) -> None:
        self._rpc_enabled = bool(enabled)

    def _style_pills(self) -> None:
        if self._playing:
            self._live_pill.setStyleSheet(
                "background: rgba(29, 185, 84, 0.20); color: #4ADE80; "
                "border: 1px solid rgba(29, 185, 84, 0.52); border-radius: 6px; padding: 1px 7px;"
            )
            self._status_hint.setStyleSheet("color: #4ADE80; background: transparent;")
        elif self._paused:
            self._live_pill.setStyleSheet(
                "background: rgba(245, 158, 11, 0.18); color: #FBBF24; "
                "border: 1px solid rgba(245, 158, 11, 0.48); border-radius: 6px; padding: 1px 7px;"
            )
        else:
            self._live_pill.setStyleSheet(
                "background: rgba(148, 163, 184, 0.14); color: #94A3B8; "
                "border: 1px solid rgba(148, 163, 184, 0.28); border-radius: 6px; padding: 1px 7px;"
            )

    def set_theme(self, theme: Dict[str, Any], radius: int = 16) -> None:
        self._theme = theme
        text = theme.get("text", "#F8FAFC")
        sub = theme.get("text_sub", "#94A3B8")
        self.setStyleSheet("QFrame#spotifyHeroCard { background: transparent; border: none; }")
        self._title_lbl.setStyleSheet(f"color: {text}; background: transparent;")
        self._artist_lbl.setStyleSheet(f"color: {sub}; background: transparent;")
        self._style_pills()
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        card_path = QPainterPath()
        card_path.addRoundedRect(r, 18.0, 18.0)

        # Translucent frosted Obsidian glass base
        bg = _hex_to_qcolor(self._theme.get("card_bg", "#11151E"))
        p.fillPath(card_path, QColor(bg.red(), bg.green(), bg.blue(), 218))

        # Dynamic ambient album-cover / Spotify-emerald corner glow inside the card!
        glow = _hex_to_qcolor(
            self._art_tint if (self._playing or self._paused) else self._theme.get("accent", "#1DB954")
        )
        p.save()
        p.setClipPath(card_path)
        rad_g = QRadialGradient(QPointF(54.0, r.height() * 0.5), 175.0)
        rad_g.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(), 72 if self._playing else (42 if self._paused else 26)))
        rad_g.setColorAt(0.55, QColor(glow.red(), glow.green(), glow.blue(), 24 if self._playing else (14 if self._paused else 8)))
        rad_g.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
        p.fillRect(r, rad_g)

        # Crisp top subtle glass highlight edge
        top_hi = QLinearGradient(0.0, r.top(), 0.0, r.top() + 26.0)
        top_hi.setColorAt(0.0, QColor(255, 255, 255, 24))
        top_hi.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(r.left(), r.top(), r.width(), 26.0), top_hi)
        p.restore()

        # Glowing emerald/theme border
        border_col = (
            QColor(glow.red(), glow.green(), glow.blue(), 145)
            if self._playing
            else (QColor(glow.red(), glow.green(), glow.blue(), 78) if self._paused else QColor(255, 255, 255, 34))
        )
        p.setPen(QPen(border_col, 1.25))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(card_path)
        p.end()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_timers()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_timers()

    def shutdown(self) -> None:
        self._poll_timer.stop()
        self._spin_timer.stop()
        workers: List[QThread] = []
        if self._poll_worker is not None:
            workers.append(self._poll_worker)
        if self._art_worker is not None and self._art_worker not in workers:
            workers.append(self._art_worker)
        for aw in list(self._art_workers):
            if aw is not None and aw not in workers:
                workers.append(aw)
        for w in workers:
            try:
                w.requestInterruption()
                w.quit()
                if w.isRunning():
                    w.wait(450)
            except RuntimeError:
                pass
        self._poll_worker = None
        self._art_worker = None
        self._art_workers.clear()


class _VillageBakeWorker(QThread):
    """Off-thread 3D voxel village baker so launcher startup & biome switches never block the GUI thread."""

    ready = pyqtSignal(int, tuple, QImage, bool)

    def __init__(
        self,
        seq: int,
        ckey: Tuple[str, int, int, str],
        biome: str,
        w: int,
        h: int,
        bg_hex: str,
        dpr: float,
        animate: bool,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._seq = seq
        self._ckey = ckey
        self._biome = biome
        self._w = w
        self._h = h
        self._bg_hex = bg_hex
        self._dpr = dpr
        self._animate = animate

    def run(self) -> None:
        try:
            if self.isInterruptionRequested():
                return
            vmod = _get_village_mod()
            if vmod is None or self.isInterruptionRequested():
                return
            img = vmod.bake_village_image(self._biome, self._w, self._h, self._bg_hex, dpr=self._dpr)
            if not self.isInterruptionRequested():
                self.ready.emit(self._seq, self._ckey, img, self._animate)
        except Exception:
            pass


class HeroBackdropCanvas(QWidget):
    """3D Voxel Minecraft Village Diorama (Premium) + Instance Cover Art (Free & Premium)."""

    def __init__(self, cache: LeanPixmapCache, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._cache = cache
        self._variant = 0
        self._custom_image = ""
        self._mc_version = ""
        self._biome_mode = "instance_art"
        self._accent = "#E85A52"
        self._companion = "#B91C1C"
        self._bg_hex = "#121316"
        self._player_name = "Player"
        self._corner_radius = 0.0
        self._prev_pm: Optional[QPixmap] = None
        self._curr_pm: Optional[QPixmap] = None
        self._fade = 1.0
        self._ambient_active = True
        self._is_resizing = False
        self._rgb_stops: List[str] = []
        self._rgb_overlay_frames: List[QPixmap] = []
        self._rgb_frame_idx: int = 0

        # Lazy 3D character renderer — NEVER allocated or imported on Free tier / Instance Cover Art!
        self._char_renderer: Any = None
        self._pending_skin: Optional[QImage] = None
        self._pending_cape: Optional[QImage] = None
        self._pending_skin_variant: str = "classic"
        self._pending_cosmetic_3d: str = "None"
        self._pending_cosmetic_color: int = 0xFFF59E0B
        self._pending_elytra_sync: bool = False
        self._entrance_walk_done: bool = False
        self._pending_entrance_walk: bool = False
        self._prev_char_dirty: QRect = QRect()
        self._idle_tick_n: int = 0
        self._overlay_widgets: List[Tuple[QWidget, int]] = []
        self._dragging_char = False
        self._last_drag_x = 0.0
        self._village_cache: OrderedDict[Tuple[str, int, int, str], QPixmap] = OrderedDict()

        # Async village bake state (zero GUI blocking on startup!)
        self._bake_seq = 0
        self._inflight_key: Optional[Tuple[str, int, int, str]] = None
        self._bake_workers: List[_VillageBakeWorker] = []

        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(150)
        self._resize_timer.timeout.connect(self._on_resize_debounced)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(55)  # ~18 FPS silky tiny dirty-rect character idle + mouse look!
        self._idle_timer.timeout.connect(self._on_idle_tick)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_fade)
        self._anim.finished.connect(self._on_fade_done)

    def _ensure_char_renderer(self) -> Any:
        if self._char_renderer is None:
            vmod = _get_village_mod()
            if vmod is None:
                return None
            cr = vmod.HomeStandingCharacterRenderer()
            cr.set_biome(self._biome_mode)
            cr.set_player_identity(self._player_name, self._accent)
            if self._pending_skin is not None and not self._pending_skin.isNull():
                cr.set_skin(self._pending_skin, variant=self._pending_skin_variant)
            if self._pending_cape is not None and not self._pending_cape.isNull():
                cr.set_cape(self._pending_cape)
            if hasattr(cr, "set_pro_cosmetics"):
                cr.set_pro_cosmetics(
                    self._pending_cosmetic_3d,
                    self._pending_cosmetic_color,
                    self._pending_elytra_sync,
                )
            self._char_renderer = cr
        return self._char_renderer

    def _char_rect(self) -> QRectF:
        w = float(self.width() or 1260)
        h = float(self.height() or 704)
        if self._char_renderer is not None and hasattr(self._char_renderer, "get_dynamic_stage_rect"):
            return self._char_renderer.get_dynamic_stage_rect(w, h)
        vmod = _get_village_mod()
        if vmod is not None:
            return vmod.get_player_stage_rect(w, h)
        return QRectF(w * 0.35, h * 0.55, 160.0, 200.0)

    def _char_dirty_rect(self) -> QRect:
        return self._char_rect().toAlignedRect().adjusted(-125, -70, 125, 56).intersected(self.rect())

    def set_overlay_widgets(self, *widgets_with_inset: Tuple[QWidget, int]) -> None:
        self._overlay_widgets = [
            (w, max(0, int(ins))) for (w, ins) in widgets_with_inset if w is not None
        ]

    def release_buffers(self) -> None:
        """Frees cached village/hero pixmaps while hidden in background tray to minimize idle RAM."""
        self._village_cache.clear()
        self._prev_pm = None
        if not self.isVisible():
            self._curr_pm = None

    def set_resizing(self, active: bool) -> None:
        was = self._is_resizing
        self._is_resizing = bool(active)
        if self._is_resizing:
            if self._idle_timer.isActive():
                self._idle_timer.stop()
            if self._resize_timer.isActive():
                self._resize_timer.stop()
        elif was:
            self._sync_idle_timer()
            if self.isVisible():
                self.update()
                self._resize_timer.start()

    def _sync_idle_timer(self) -> None:
        should_run = (
            self._ambient_active
            and not self._is_resizing
            and self.isVisible()
            and self._biome_mode != "instance_art"
        )
        if should_run and not self._idle_timer.isActive():
            self._idle_timer.start()
        elif not should_run and self._idle_timer.isActive():
            self._idle_timer.stop()

    def _on_idle_tick(self) -> None:
        if self._is_resizing or not self._ambient_active or not self.isVisible() or self._biome_mode == "instance_art":
            self._idle_timer.stop()
            return
        if self._curr_pm is None or self._pending_entrance_walk:
            return
        cr = self._ensure_char_renderer()
        if cr is None:
            self._idle_timer.stop()
            return
        # Track cursor smoothly across the launcher window for natural head follow
        w = float(self.width() or 1260)
        h = float(self.height() or 704)
        win = self.window()
        if win is not None and win.isActiveWindow():
            local_pt = self.mapFromGlobal(QCursor.pos())
            if -60 <= local_pt.x() <= w + 60 and -80 <= local_pt.y() <= h + 60:
                head_pt = cr.get_head_screen_pos(w, h)
                nx = (float(local_pt.x()) - head_pt.x()) / max(175.0, w * 0.30)
                ny = (float(local_pt.y()) - head_pt.y()) / max(150.0, h * 0.34)
                cr.set_look_target(nx, ny)
            else:
                cr.set_look_target(None, None)
        else:
            cr.set_look_target(None, None)

        self._idle_tick_n += 1
        active_anim = cr.is_actively_animating() if hasattr(cr, "is_actively_animating") else True
        # Throttle gentle settled breathing to ~6 FPS (near 0% CPU!) while keeping walk-in, wave & mouse-look at ~18 FPS
        if not active_anim and (self._idle_tick_n % 3 != 0):
            return

        prev_r = self._prev_char_dirty
        cr.step_idle(0.045 if active_anim else 0.135)
        cur_r = self._char_dirty_rect()
        self._prev_char_dirty = cur_r

        char_u = prev_r.united(cur_r) if not prev_r.isEmpty() else cur_r
        if not char_u.isEmpty():
            reg = QRegion(char_u)
            for ov, inset in self._overlay_widgets:
                if ov is not None and ov.isVisible() and ov.width() > inset * 2 + 8 and ov.height() > inset * 2 + 8:
                    tl = ov.mapTo(self, QPoint(0, 0))
                    ov_r = QRect(tl.x() + inset, tl.y() + inset, ov.width() - inset * 2, ov.height() - inset * 2)
                    if ov_r.isValid() and ov_r.intersects(char_u):
                        reg = reg.subtracted(QRegion(ov_r))
            if not reg.isEmpty():
                self.update(reg)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_idle_timer()
        if self._biome_mode != "instance_art" and not self._entrance_walk_done:
            if self._curr_pm is not None:
                self._entrance_walk_done = True
                self._pending_entrance_walk = False
                cr = self._ensure_char_renderer()
                if cr is not None and hasattr(cr, "start_entrance_walk"):
                    cr.start_entrance_walk()
            else:
                self._pending_entrance_walk = True
        if self._curr_pm is None:
            QTimer.singleShot(15, lambda: self._reload_pixmap(animate=True))

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._idle_timer.isActive():
            self._idle_timer.stop()

    def shutdown(self) -> None:
        self._idle_timer.stop()
        self._resize_timer.stop()
        self._anim.stop()
        self._bake_seq += 1
        for w in list(self._bake_workers):
            try:
                w.ready.disconnect()
            except Exception:
                pass
            try:
                w.requestInterruption()
                w.quit()
                if w.isRunning():
                    w.wait(600)
            except RuntimeError:
                pass
        self._bake_workers.clear()

    def set_biome(self, biome: str, animate: bool = True) -> None:
        b = str(biome or "instance_art").strip().lower()
        was_different = (b != self._biome_mode)
        if b == self._biome_mode and self._curr_pm is not None:
            return
        self._biome_mode = b
        if b != "instance_art":
            cr = self._ensure_char_renderer()
            if cr is not None:
                cr.set_biome(b)
                if animate or was_different or not self._entrance_walk_done:
                    self._entrance_walk_done = False
                    self._pending_entrance_walk = True
        else:
            # Free any cached 3D village pixmap when switching to lightweight Instance Cover Art
            self._village_cache.clear()
            self._entrance_walk_done = False
            self._pending_entrance_walk = False
        self._sync_idle_timer()
        if not self.isVisible():
            # Defer baking until the window is actually shown -> instant startup!
            self._curr_pm = None
            return
        self._reload_pixmap(animate=animate)

    def set_player_identity(self, name: str) -> None:
        self._player_name = (name or "Player").strip()[:20]
        if self._char_renderer is not None:
            self._char_renderer.set_player_identity(self._player_name, self._accent)
        if self.isVisible() and self._biome_mode != "instance_art":
            self.update()

    def set_character_visuals(self, skin: Optional[QImage], cape: Optional[QImage], variant: str = "classic") -> None:
        if skin is not None and not skin.isNull():
            self._pending_skin = skin
            self._pending_skin_variant = variant or "classic"
        self._pending_cape = cape if (cape is not None and not cape.isNull()) else None
        if self._char_renderer is not None:
            if skin is not None and not skin.isNull():
                self._char_renderer.set_skin(skin, variant=variant)
            self._char_renderer.set_cape(self._pending_cape)
        if self.isVisible() and self._biome_mode != "instance_art":
            self.update()

    def set_pro_cosmetics(self, cosmetic_3d: str, color_argb: int = 0xFFF59E0B, elytra_sync: bool = False) -> None:
        self._pending_cosmetic_3d = str(cosmetic_3d or "None")
        self._pending_cosmetic_color = int(color_argb or 0xFFF59E0B) & 0xFFFFFFFF
        self._pending_elytra_sync = bool(elytra_sync)
        if self._char_renderer is not None and hasattr(self._char_renderer, "set_pro_cosmetics"):
            self._char_renderer.set_pro_cosmetics(
                self._pending_cosmetic_3d,
                self._pending_cosmetic_color,
                self._pending_elytra_sync,
            )
        if self.isVisible() and self._biome_mode != "instance_art":
            self.update()

    def set_ambient_colors(self, accent: str, companion: str, bg_hex: str = "#121316") -> None:
        bg_changed = bg_hex != self._bg_hex
        art_changed = (accent != self._accent or companion != self._companion or bg_changed)
        self._accent = accent
        self._companion = companion
        self._bg_hex = bg_hex
        if self._char_renderer is not None:
            self._char_renderer.set_player_identity(self._player_name, accent)
        if self._biome_mode == "instance_art":
            if art_changed and self.isVisible():
                self._reload_pixmap(animate=False)
                self.update()
        else:
            # 3D village does NOT depend on theme accent -> zero re-bake on theme switch!
            if bg_changed:
                self._village_cache.clear()
                if self.isVisible():
                    self._reload_pixmap(animate=False)
            if self.isVisible():
                self.update(self._char_dirty_rect())

    @staticmethod
    def _sample_rgb_stops(stops: List[str], t: float) -> QColor:
        n = len(stops)
        if n == 0:
            return QColor("#E85A52")
        if n == 1:
            return _hex_to_qcolor(stops[0])
        u = (t % 1.0) * n
        i0 = int(u) % n
        i1 = (i0 + 1) % n
        f = u - int(u)
        c0 = _hex_to_qcolor(stops[i0])
        c1 = _hex_to_qcolor(stops[i1])
        return QColor(
            int(c0.red() + (c1.red() - c0.red()) * f),
            int(c0.green() + (c1.green() - c0.green()) * f),
            int(c0.blue() + (c1.blue() - c0.blue()) * f),
        )

    def _rebuild_rgb_overlays(self) -> None:
        """Pre-bakes 8 tiny 120x68 translucent RGB aurora overlays (~260 KB total RAM) for the Home stage."""
        self._rgb_overlay_frames.clear()
        if not self._rgb_stops:
            return
        w, h = 120, 68
        n_frames = 8
        for idx in range(n_frames):
            phase = idx / float(n_frames)
            ang = phase * math.tau
            pm = QPixmap(w, h)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            # Rotating diagonal RGB aurora wash
            cx, cy = w * 0.5, h * 0.5
            dx = math.cos(ang) * w * 0.60
            dy = math.sin(ang) * h * 0.60
            lg = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
            for k in range(5):
                c = self._sample_rgb_stops(self._rgb_stops, phase + k * 0.22)
                c.setAlpha(62)
                lg.setColorAt(k / 4.0, c)
            p.fillRect(0, 0, w, h, lg)

            # Vibrant orbiting corner RGB glows (bright around top/edges while preserving village center clarity)
            c1 = self._sample_rgb_stops(self._rgb_stops, phase)
            c2 = self._sample_rgb_stops(self._rgb_stops, phase + 0.35)
            c3 = self._sample_rgb_stops(self._rgb_stops, phase + 0.70)

            g1 = QRadialGradient(QPointF(w * (0.14 + 0.14 * math.cos(ang)), h * (0.16 + 0.14 * math.sin(ang))), w * 0.54)
            g1.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), 138))
            g1.setColorAt(0.55, QColor(c1.red(), c1.green(), c1.blue(), 46))
            g1.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
            p.fillRect(0, 0, w, h, g1)

            g2 = QRadialGradient(QPointF(w * (0.86 - 0.14 * math.cos(ang + 0.7)), h * (0.84 - 0.14 * math.sin(ang + 0.7))), w * 0.56)
            g2.setColorAt(0.0, QColor(c2.red(), c2.green(), c2.blue(), 126))
            g2.setColorAt(0.55, QColor(c2.red(), c2.green(), c2.blue(), 42))
            g2.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
            p.fillRect(0, 0, w, h, g2)

            g3 = QRadialGradient(QPointF(w * (0.50 + 0.24 * math.sin(ang)), h * 0.08), w * 0.48)
            g3.setColorAt(0.0, QColor(c3.red(), c3.green(), c3.blue(), 108))
            g3.setColorAt(1.0, QColor(c3.red(), c3.green(), c3.blue(), 0))
            p.fillRect(0, 0, w, h, g3)

            p.end()
            self._rgb_overlay_frames.append(pm)

    def set_rgb_stops(self, stops: Optional[List[str]]) -> None:
        new_stops = list(stops) if stops else []
        if new_stops == self._rgb_stops:
            return
        self._rgb_stops = new_stops
        self._rgb_frame_idx = 0
        self._rebuild_rgb_overlays()
        if self.isVisible():
            self.update()

    def set_rgb_phase(self, phase: float) -> None:
        if not self._rgb_overlay_frames or self._is_resizing or not self.isVisible():
            return
        new_idx = int(round((float(phase) % 1.0) * len(self._rgb_overlay_frames))) % len(self._rgb_overlay_frames)
        if new_idx != self._rgb_frame_idx:
            self._rgb_frame_idx = new_idx
            self.update()

    def set_rgb_live_colors(self, _c1: str, _c2: str) -> None:
        pass

    def set_corner_radius(self, radius: float) -> None:
        self._corner_radius = float(radius)
        self.update()

    def set_ambient_active(self, active: bool) -> None:
        self._ambient_active = bool(active)
        self._sync_idle_timer()

    def set_instance(self, variant_idx: int, custom_image: str = "", mc_version: str = "", animate: bool = True) -> None:
        if (
            variant_idx == self._variant
            and custom_image == self._custom_image
            and mc_version == self._mc_version
            and self._curr_pm is not None
        ):
            return
        self._variant = variant_idx
        self._custom_image = custom_image or ""
        self._mc_version = mc_version or ""
        if self._biome_mode != "instance_art":
            # 3D Village biome background stays steady across instance switches — zero lag!
            return
        if not self.isVisible():
            self._curr_pm = None
            return
        self._reload_pixmap(animate=animate)

    def set_variant(self, variant_idx: int, animate: bool = True) -> None:
        self.set_instance(variant_idx, self._custom_image, self._mc_version, animate=animate)

    def _apply_new_pixmap(self, pm: QPixmap, animate: bool) -> None:
        if animate and self._curr_pm is not None:
            self._prev_pm = self._curr_pm
            self._curr_pm = pm
            if self._pending_entrance_walk and self._biome_mode != "instance_art":
                self._pending_entrance_walk = False
                self._entrance_walk_done = True
                cr = self._ensure_char_renderer()
                if cr is not None and hasattr(cr, "start_entrance_walk"):
                    cr.start_entrance_walk()
            self._anim.stop()
            self._fade = 0.0
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._prev_pm = None
            self._curr_pm = pm
            self._fade = 1.0
            if self._pending_entrance_walk and self._biome_mode != "instance_art":
                self._pending_entrance_walk = False
                self._entrance_walk_done = True
                cr = self._ensure_char_renderer()
                if cr is not None and hasattr(cr, "start_entrance_walk"):
                    cr.start_entrance_walk()
            self.update()

    def _bake_hero_pixmap(self, base_pm: QPixmap, w: int, h: int, dpr: float = 1.5) -> QPixmap:
        """Pre-bakes crisp HiDPI cinematic scrim + layered ambient light blooms ONCE into a single QPixmap."""
        pw = max(640, int(round(w * dpr)))
        ph = max(360, int(round(h * dpr)))
        baked = QPixmap(pw, ph)
        baked.setDevicePixelRatio(dpr)
        bg = _hex_to_qcolor(self._bg_hex)
        baked.fill(bg)
        p = QPainter(baked)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(QRectF(0.0, 0.0, float(w), float(h)), base_pm, QRectF(base_pm.rect()))

        # Right dock support scrim + balanced center readability radial vignette
        right_scrim = QLinearGradient(w * 0.56, 0, w, 0)
        right_scrim.setColorAt(0.0, QColor(bg.red(), bg.green(), bg.blue(), 24))
        right_scrim.setColorAt(0.45, QColor(bg.red(), bg.green(), bg.blue(), 110))
        right_scrim.setColorAt(1.0, QColor(bg.red(), bg.green(), bg.blue(), 220))
        p.fillRect(0, 0, w, h, right_scrim)

        center_scrim = QRadialGradient(QPointF(w * 0.42, h * 0.50), max(w, h) * 0.44)
        center_scrim.setColorAt(0.0, QColor(bg.red(), bg.green(), bg.blue(), 145))
        center_scrim.setColorAt(0.55, QColor(bg.red(), bg.green(), bg.blue(), 75))
        center_scrim.setColorAt(1.0, QColor(bg.red(), bg.green(), bg.blue(), 18))
        p.fillRect(0, 0, w, h, center_scrim)

        vert_scrim = QLinearGradient(0, 0, 0, h)
        vert_scrim.setColorAt(0.0, QColor(bg.red(), bg.green(), bg.blue(), 120))
        vert_scrim.setColorAt(0.28, QColor(bg.red(), bg.green(), bg.blue(), 18))
        vert_scrim.setColorAt(0.75, QColor(bg.red(), bg.green(), bg.blue(), 100))
        vert_scrim.setColorAt(1.0, QColor(bg.red(), bg.green(), bg.blue(), 215))
        p.fillRect(0, 0, w, h, vert_scrim)

        # Authentic pre-baked ambient light blooms (zero lag!)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
        b1 = QRadialGradient(QPointF(w * 0.42, h * 0.48), max(w, h) * 0.40)
        b1.setColorAt(0.0, _hex_to_qcolor(self._accent, 74))
        b1.setColorAt(0.45, _hex_to_qcolor(self._accent, 26))
        b1.setColorAt(1.0, _hex_to_qcolor(self._accent, 0))
        p.fillRect(0, 0, w, h, b1)

        b2 = QRadialGradient(QPointF(w * 0.16, h * 0.22), max(w, h) * 0.34)
        b2.setColorAt(0.0, _hex_to_qcolor(self._companion, 58))
        b2.setColorAt(0.5, _hex_to_qcolor(self._companion, 18))
        b2.setColorAt(1.0, _hex_to_qcolor(self._companion, 0))
        p.fillRect(0, 0, w, h, b2)
        p.end()
        return baked

    def _reload_pixmap(self, animate: bool = False) -> None:
        raw_w = max(640, min(1920, self.width() or 1260))
        raw_h = max(360, min(1080, self.height() or 704))
        dpr = 1.0

        if self._biome_mode != "instance_art":
            # Snap dimensions to 32px increments so minor layout adjustments always hit cache!
            rw = max(640, min(1920, ((raw_w + 15) // 32) * 32))
            rh = max(360, min(1080, ((raw_h + 15) // 32) * 32))
            ckey = (self._biome_mode, rw, rh, self._bg_hex)
            cached = self._village_cache.get(ckey)
            if cached is not None:
                self._village_cache.move_to_end(ckey)
                self._apply_new_pixmap(cached, animate=animate)
                return
            if self._inflight_key == ckey:
                return
            self._bake_seq += 1
            seq = self._bake_seq
            self._inflight_key = ckey
            worker = _VillageBakeWorker(seq, ckey, self._biome_mode, rw, rh, self._bg_hex, dpr, animate, self)
            worker.ready.connect(self._on_village_baked)
            worker.finished.connect(lambda w=worker: self._cleanup_bake_worker(w))
            self._bake_workers.append(worker)
            worker.start()
            return

        raw = self._cache.load_artwork(
            "hero",
            self._variant,
            raw_w,
            raw_h,
            custom_path=self._custom_image,
            mc_version=self._mc_version,
            dpr=dpr,
        )
        pm = self._bake_hero_pixmap(raw, raw_w, raw_h, dpr=dpr)
        self._apply_new_pixmap(pm, animate=animate)

    def _on_village_baked(self, seq: int, ckey: tuple, img: QImage, animate: bool) -> None:
        if self._inflight_key == ckey:
            self._inflight_key = None
        if img.isNull():
            return
        pm = QPixmap.fromImage(img)
        self._village_cache.clear()
        self._village_cache[ckey] = pm
        if seq != self._bake_seq or self._biome_mode == "instance_art":
            return
        self._apply_new_pixmap(pm, animate=animate)

    def _cleanup_bake_worker(self, worker: _VillageBakeWorker) -> None:
        try:
            self._bake_workers.remove(worker)
        except ValueError:
            pass
        worker.deleteLater()

    def _on_resize_debounced(self) -> None:
        if self.isVisible():
            self._reload_pixmap(animate=False)

    def _on_fade(self, val: Any) -> None:
        self._fade = float(val)
        self.update()

    def _on_fade_done(self) -> None:
        self._prev_pm = None
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible() and not self._is_resizing:
            self._resize_timer.start()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        r = self.rect()
        ev_r = event.rect().intersected(r)
        if ev_r.isEmpty():
            return
        p = QPainter(self)

        if self._corner_radius > 0.5:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            rad = self._corner_radius
            clip = QPainterPath()
            clip.moveTo(0, 0)
            clip.lineTo(r.width(), 0)
            clip.lineTo(r.width(), r.height() - rad)
            clip.quadTo(r.width(), r.height(), r.width() - rad, r.height())
            clip.lineTo(rad, r.height())
            clip.quadTo(0, r.height(), 0, r.height() - rad)
            clip.closeSubpath()
            p.setClipPath(clip)
        elif ev_r != r:
            p.setClipRect(ev_r)

        if self._curr_pm is None:
            # Ultra-fast sky gradient placeholder while async QThread finishes (~100ms) -> zero startup freeze!
            ph_sky = QLinearGradient(0, 0, 0, r.height())
            ph_sky.setColorAt(0.0, QColor("#283E5E"))
            ph_sky.setColorAt(0.55, QColor("#1D2E42"))
            ph_sky.setColorAt(1.0, _hex_to_qcolor(self._bg_hex))
            p.fillRect(ev_r, ph_sky)
        else:
            same_size = (self._curr_pm.size() == r.size())
            crossfading = (self._prev_pm is not None and self._fade < 0.99 and not self._is_resizing)
            if not self._is_resizing and (not same_size or crossfading):
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            else:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

            if same_size and not crossfading:
                p.drawPixmap(ev_r, self._curr_pm, ev_r)
            else:
                p.fillRect(ev_r, _hex_to_qcolor(self._bg_hex))
                if crossfading:
                    p.drawPixmap(r, self._prev_pm, self._prev_pm.rect())
                    p.setOpacity(self._fade)
                p.drawPixmap(r, self._curr_pm, self._curr_pm.rect())
                p.setOpacity(1.0)

        # Flowing pre-baked RGB aurora wash over Home backdrop when an RGB theme is active (zero lag!)
        if self._rgb_overlay_frames and not self._is_resizing:
            rgb_pm = self._rgb_overlay_frames[self._rgb_frame_idx % len(self._rgb_overlay_frames)]
            p.save()
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
            p.drawPixmap(r, rgb_pm, rgb_pm.rect())
            p.restore()

        # Draw standing 3D player character BUILT DIRECTLY IN THE 3D VILLAGE WORLD (Premium only)
        if (
            self._biome_mode != "instance_art"
            and not self._is_resizing
            and self._curr_pm is not None
            and not self._pending_entrance_walk
        ):
            dirty_char = self._char_dirty_rect()
            if dirty_char.isEmpty() or ev_r.intersects(dirty_char):
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                cr = self._ensure_char_renderer()
                if cr is not None:
                    cr.paint_in_world(p, float(r.width()), float(r.height()), self._biome_mode)

        p.end()


class ArtworkInstanceCard(QWidget):
    clicked = pyqtSignal(int)
    double_clicked = pyqtSignal(int)
    custom_image_requested = pyqtSignal(int)
    reset_image_requested = pyqtSignal(int)

    def __init__(
        self,
        index: int,
        title: str,
        subtitle: str,
        loader: str,
        variant_idx: int,
        cache: LeanPixmapCache,
        cache_scope: str = "dock",
        accent: str = "#10B981",
        selected: bool = False,
        height: int = 122,
        custom_image: str = "",
        mc_version: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.index = index
        self.title = title
        self.subtitle = subtitle
        self.loader = loader
        self.variant_idx = variant_idx
        self._custom_image = custom_image or ""
        self._mc_version = mc_version or ""
        self._cache = cache
        self._scope = cache_scope
        self._accent = accent
        self._selected = selected
        self._hover_t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(175)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

        self.setFixedHeight(height + 6)
        self.setMinimumWidth(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_live_accent(self, accent: str) -> None:
        if accent != self._accent:
            self._accent = accent
            if self._selected or self._hover_t > 0.01:
                self.update()

    def update_card(
        self,
        index: int,
        title: str,
        subtitle: str,
        loader: str,
        accent: str,
        selected: bool,
        custom_image: str = "",
        mc_version: str = "",
    ) -> None:
        changed = (
            self.index != index
            or self.title != title
            or self.subtitle != subtitle
            or self.loader != loader
            or self._accent != accent
            or self._selected != selected
            or self._custom_image != (custom_image or "")
            or self._mc_version != (mc_version or "")
        )
        self.index = index
        self.variant_idx = index
        self.title = title
        self.subtitle = subtitle
        self.loader = loader
        self._accent = accent
        self._selected = selected
        self._custom_image = custom_image or ""
        self._mc_version = mc_version or ""
        if changed:
            self.update()

    def _on_anim(self, val: Any) -> None:
        self._hover_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.index)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #121721; color: #F8FAFC; border: 1px solid #2A3548; border-radius: 10px; padding: 6px; }"
            "QMenu::item { padding: 7px 14px; border-radius: 6px; }"
            f"QMenu::item:selected {{ background: {_rgba_css(self._accent, 0.22)}; color: #FFFFFF; }}"
        )
        act_set = menu.addAction("Set Custom Image...")
        act_reset = None
        if self._custom_image and os.path.isfile(self._custom_image):
            act_reset = menu.addAction("Reset to Default Art")
        chosen = menu.exec(event.globalPos())
        if chosen == act_set:
            self.custom_image_requested.emit(self.index)
        elif act_reset is not None and chosen == act_reset:
            self.reset_image_requested.emit(self.index)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        lift = 3.5 * self._hover_t
        rect = QRectF(self.rect()).adjusted(2.0, 4.5 - lift, -2.0, -2.5 - lift)
        radius = 13.0

        # Subtle painted glow rim when selected or hovered
        if self._selected or self._hover_t > 0.05:
            g_alpha = int(75 if self._selected else 55 * self._hover_t)
            p.setPen(QPen(_hex_to_qcolor(self._accent, g_alpha), 3.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), radius + 0.5, radius + 0.5)

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.save()
        p.setClipPath(clip)

        art_w = 256 if self._scope == "dock" else max(240, int(rect.width()))
        art_h = 112 if self._scope == "dock" else max(120, int(rect.height()))
        pm = self._cache.load_artwork(
            self._scope,
            self.variant_idx,
            art_w,
            art_h,
            custom_path=self._custom_image,
            mc_version=self._mc_version,
        )
        zoom = 1.0 + 0.06 * self._hover_t
        zw = rect.width() * zoom
        zh = rect.height() * zoom
        p.drawPixmap(
            QRectF(rect.left() - (zw - rect.width()) / 2.0, rect.top() - (zh - rect.height()) / 2.0, zw, zh),
            pm,
            QRectF(pm.rect()),
        )

        scrim = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
        scrim.setColorAt(0.0, QColor(9, 12, 16, 18))
        scrim.setColorAt(0.45, QColor(9, 12, 16, 72))
        scrim.setColorAt(1.0, QColor(9, 12, 16, 232))
        p.fillRect(rect, scrim)

        # Diagonal glass sheen sweep on hover
        if self._hover_t > 0.04:
            sheen_x = rect.left() + rect.width() * (0.15 + 0.65 * self._hover_t)
            sheen = QRadialGradient(QPointF(sheen_x, rect.top() + 10), rect.width() * 0.45)
            sheen.setColorAt(0.0, QColor(255, 255, 255, int(36 * self._hover_t)))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(rect, sheen)

        if self._selected:
            glow = QLinearGradient(rect.left(), rect.bottom() - 40, rect.left(), rect.bottom())
            glow.setColorAt(0.0, _hex_to_qcolor(self._accent, 0))
            glow.setColorAt(1.0, _hex_to_qcolor(self._accent, 66))
            p.fillRect(QRectF(rect.left(), rect.bottom() - 40, rect.width(), 40), glow)

        loader_txt = self.loader.strip() or "Fabric"
        p.setFont(_make_font(8, 700))
        bw = p.fontMetrics().horizontalAdvance(loader_txt) + 18
        bh = 22
        bx = rect.right() - bw - 12
        by = rect.bottom() - bh - 12
        badge_rect = QRectF(bx, by, bw, bh)
        p.setPen(QPen(_hex_to_qcolor(self._accent, 155 if self._selected else 80), 1.0))
        p.setBrush(QColor(12, 18, 29, 215))
        p.drawRoundedRect(badge_rect, 7.0, 7.0)
        p.setPen(_hex_to_qcolor(self._accent) if self._selected else QColor("#CBD5E1"))
        p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, loader_txt)

        text_right = bx - 10
        p.setFont(_make_font(12, 700))
        elided_title = p.fontMetrics().elidedText(
            self.title, Qt.TextElideMode.ElideRight, max(40, int(text_right - rect.left() - 14))
        )
        p.setPen(QColor("#F8FAFC"))
        p.drawText(
            QRectF(rect.left() + 14, rect.bottom() - 48, text_right - rect.left() - 14, 24),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            elided_title,
        )

        p.setFont(_make_font(9, 500))
        p.setPen(_hex_to_qcolor(self._accent) if self._selected else QColor("#94A3B8"))
        p.drawText(
            QRectF(rect.left() + 14, rect.bottom() - 26, text_right - rect.left() - 14, 18),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.subtitle,
        )
        p.restore()

        if self._selected:
            pen = QPen(_hex_to_qcolor(self._accent), 2.0)
        elif self._hover_t > 0.05:
            pen = QPen(_hex_to_qcolor(self._accent, int(95 + 125 * self._hover_t)), 1.5)
        else:
            pen = QPen(QColor(255, 255, 255, 36), 1.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, radius, radius)
        p.end()


class AllInstancesTile(QWidget):
    clicked = pyqtSignal()

    def __init__(self, accent: str = "#10B981", height: int = 122, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._accent = accent
        self._hover_t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.setFixedSize(88, height + 6)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("All Instances")

    def _on_anim(self, val: Any) -> None:
        self._hover_t = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_t)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lift = 6.0 - 3.5 * self._hover_t
        r = QRectF(1.5, lift + 1.0, self.width() - 3.0, self.height() - 6.0 - 2.0)
        bg = QColor(20, 26, 37, int(195 + 45 * self._hover_t))
        bd = _hex_to_qcolor(self._accent, int(185 * self._hover_t)) if self._hover_t > 0.1 else QColor(255, 255, 255, 34)
        p.setBrush(bg)
        p.setPen(QPen(bd, 1.35 if self._hover_t > 0.1 else 1.0))
        p.drawRoundedRect(r, 13.0, 13.0)
        col = "#FFFFFF" if self._hover_t > 0.35 else "#CBD5E1"
        icon_y = int(r.center().y() - 12)
        p.drawPixmap((self.width() - 24) // 2, icon_y, make_vector_pixmap("grid", col, 24))
        p.end()


class ArtworkBannerPreview(QWidget):
    clicked = pyqtSignal()

    def __init__(
        self,
        cache: LeanPixmapCache,
        clickable: bool = False,
        flexible: bool = False,
        min_h: int = 72,
        max_h: int = 152,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._cache = cache
        self._variant = 0
        self._custom_image = ""
        self._mc_version = ""
        self._clickable = bool(clickable)
        self._flexible = bool(flexible)
        self._min_h = int(min_h)
        self._max_h = int(max_h)
        self._hovered = False
        self._change_img_txt = "Change Image..."
        if self._flexible:
            self.setMinimumHeight(self._min_h)
            self.setMaximumHeight(self._max_h)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        else:
            self.setFixedHeight(144)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if self._clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("Click to choose a custom image for this instance")

    def sizeHint(self) -> QSize:
        return QSize(360, min(self._max_h, 176) if self._flexible else 144)

    def set_change_label(self, txt: str) -> None:
        if txt:
            self._change_img_txt = txt
            if self._clickable:
                self.setToolTip(txt)

    def set_instance(self, variant_idx: int, custom_image: str = "", mc_version: str = "") -> None:
        self._variant = variant_idx
        self._custom_image = custom_image or ""
        self._mc_version = mc_version or ""
        self.update()

    def set_variant(self, variant_idx: int) -> None:
        self._variant = variant_idx
        self.update()

    def enterEvent(self, event) -> None:
        if self._clickable:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._clickable:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(r, 11.0, 11.0)
        p.save()
        p.setClipPath(clip)
        pm = self._cache.load_artwork(
            "inspector",
            self._variant,
            max(280, int(r.width())),
            max(64, int(r.height())),
            custom_path=self._custom_image,
            mc_version=self._mc_version,
        )
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        scrim = QLinearGradient(r.left(), r.top(), r.left(), r.bottom())
        scrim.setColorAt(0.0, QColor(9, 12, 16, 15))
        scrim.setColorAt(1.0, QColor(9, 12, 16, 155))
        p.fillRect(r, scrim)
        if self._clickable and self._hovered:
            p.fillRect(r, QColor(9, 12, 16, 105))
            pill_w, pill_h = 156.0, 28.0
            pill_r = QRectF(r.center().x() - pill_w / 2.0, r.center().y() - pill_h / 2.0, pill_w, pill_h)
            p.setBrush(QColor(15, 23, 42, 220))
            p.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
            p.drawRoundedRect(pill_r, 8.0, 8.0)
            p.setPen(QColor("#F8FAFC"))
            p.setFont(_make_font(9, 700))
            p.drawText(pill_r, Qt.AlignmentFlag.AlignCenter, self._change_img_txt)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 48 if self._hovered else 26), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 11.0, 11.0)
        p.end()


class ModHubCard(QFrame):
    """Fixed-height Mod Hub card with an authentic blurred mod-icon full-bleed backdrop & hover glow."""

    def __init__(self, theme: Dict[str, Any], list_mode: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = dict(theme)
        self._list_mode = list_mode
        self._blur_pm: Optional[QPixmap] = None
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(175)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_hover)
        self.setObjectName("modHubCard")
        self.setFixedHeight(104 if list_mode else 182)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("QFrame#modHubCard { background: transparent; border: none; }")

    def _on_hover(self, v: Any) -> None:
        self._hover = float(v)
        self.update()

    def set_icon_image(self, img: QImage) -> None:
        """Creates a smooth, fast, zero-QGraphicsEffect blurred ambient backdrop from the mod's icon."""
        if img.isNull():
            return
        # Tiny 32x20 frosted-glass blur saves 9x bitmap RAM with identical smooth look
        tiny = img.scaled(12, 12, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        mid = tiny.scaled(32, 20, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self._blur_pm = QPixmap.fromImage(mid)
        self.update()

    def set_blurred_pixmap(self, pm: QPixmap) -> None:
        """Applies a pre-blurred backdrop pixmap with zero main-thread scaling."""
        if not pm.isNull():
            self._blur_pm = pm
            self.update()

    def set_icon_pixmap(self, pm: QPixmap) -> None:
        if not pm.isNull():
            self.set_icon_image(pm.toImage())

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        clip = QPainterPath()
        clip.addRoundedRect(r, 14.0, 14.0)

        card_bg = _hex_to_qcolor(str(self._theme.get("card_bg", "#121721")))
        accent = str(self._theme.get("accent", "#10B981"))
        border = _hex_to_qcolor(str(self._theme.get("border", "#1F2937")))

        p.save()
        p.setClipPath(clip)
        p.fillRect(r, card_bg)

        if self._blur_pm is not None and not self._blur_pm.isNull():
            # Draw blurred mod icon zoomed slightly so edges never show artifacts
            p.setOpacity(0.42 + 0.14 * self._hover)
            p.drawPixmap(r.adjusted(-16, -16, 16, 16), self._blur_pm, QRectF(self._blur_pm.rect()))
            p.setOpacity(1.0)
            # Rich frosted glass vignette so text & badges stay effortlessly legible
            scrim = QLinearGradient(r.topLeft(), r.bottomRight())
            scrim.setColorAt(0.0, QColor(card_bg.red(), card_bg.green(), card_bg.blue(), 168))
            scrim.setColorAt(0.55, QColor(card_bg.red(), card_bg.green(), card_bg.blue(), 202))
            scrim.setColorAt(1.0, QColor(card_bg.red(), card_bg.green(), card_bg.blue(), 228))
            p.fillRect(r, scrim)
        else:
            # Subtle theme-tinted fallback ambient glow before icon arrives
            amb = QRadialGradient(QPointF(r.left() + 44, r.top() + 36), r.width() * 0.65)
            amb.setColorAt(0.0, _hex_to_qcolor(accent, 34))
            amb.setColorAt(1.0, _hex_to_qcolor(accent, 0))
            p.fillRect(r, amb)

        # Subtle top glass edge sheen on hover
        if self._hover > 0.02:
            sheen = QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + 36))
            sheen.setColorAt(0.0, QColor(255, 255, 255, int(24 * self._hover)))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(r, sheen)

        p.restore()

        bd_col = _hex_to_qcolor(accent, int(115 + 95 * self._hover)) if self._hover > 0.05 else border
        p.setPen(QPen(bd_col, 1.2 if self._hover > 0.05 else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 14.0, 14.0)
        p.end()


class MiniBarChart(QWidget):
    def __init__(self, accent: str = "#10B981", companion: str = "#06B6D4", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._accent = accent
        self._companion = companion
        self._labels: List[str] = []
        self._values: List[int] = []
        self._hover_idx: int = -1
        self._grow_t: float = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_grow)
        self.setMinimumHeight(175)
        self.setMouseTracking(True)

    def _on_grow(self, val: Any) -> None:
        self._grow_t = float(val)
        self.update()

    def set_colors(self, accent: str, companion: str) -> None:
        self._accent = accent
        self._companion = companion
        self.update()

    def set_series(self, labels: List[str], values: List[int]) -> None:
        self._labels = list(labels)
        self._values = [max(0, int(v)) for v in values]
        self._hover_idx = -1
        self._anim.stop()
        self._grow_t = 0.0
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def mouseMoveEvent(self, event) -> None:
        if not self._values:
            return
        plot_l, plot_r = 44, self.width() - 14
        span = max(1, plot_r - plot_l)
        rel_x = event.position().x() - plot_l
        idx = int((rel_x / span) * len(self._values))
        if 0 <= idx < len(self._values) and rel_x >= 0:
            if idx != self._hover_idx:
                self._hover_idx = idx
                self.update()
        elif self._hover_idx != -1:
            self._hover_idx = -1
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        pl, pt, pr, pb = 42, 24, 12, 26
        pw = max(20, w - pl - pr)
        ph = max(20, h - pt - pb)
        scale_max = max(60, max(self._values) if self._values else 0)

        p.setFont(_make_font(8, 500))
        for step in (0, 0.5, 1.0):
            y = pt + ph - int(ph * step)
            p.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
            p.drawLine(pl, y, pl + pw, y)
            p.setPen(QColor("#64748B"))
            p.drawText(
                QRect(0, y - 8, pl - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _format_duration_compact(int(scale_max * step)),
            )

        n = len(self._values)
        if n == 0:
            p.setPen(QColor("#64748B"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Play a session to populate analytics")
            p.end()
            return

        slot_w = pw / float(n)
        bar_w = max(8.0, min(32.0, slot_w * 0.56))
        peak_val = max(self._values)

        for i, val in enumerate(self._values):
            cx = pl + slot_w * (i + 0.5)
            bh = max(3.0, (val / float(scale_max)) * ph * self._grow_t) if val > 0 else 2.5
            bx = cx - bar_w / 2.0
            by = pt + ph - bh

            is_hi = (i == self._hover_idx) or (self._hover_idx == -1 and val > 0 and val == peak_val)
            if val <= 0:
                p.setBrush(QColor(30, 41, 59, 150))
            elif is_hi:
                grad = QLinearGradient(bx, by, bx, pt + ph)
                grad.setColorAt(0.0, _hex_to_qcolor(self._companion))
                grad.setColorAt(1.0, _hex_to_qcolor(self._accent))
                p.setBrush(grad)
            else:
                p.setBrush(_hex_to_qcolor(self._accent, 115))

            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(bx, by, bar_w, bh), 5.0, 5.0)

            stride = 1 if n <= 10 else max(2, n // 7)
            if i % stride == 0 or i == n - 1:
                p.setPen(QColor("#94A3B8") if is_hi else QColor("#64748B"))
                p.setFont(_make_font(8, 600 if is_hi else 500))
                p.drawText(
                    QRectF(cx - 24, pt + ph + 5, 48, 18),
                    Qt.AlignmentFlag.AlignCenter,
                    self._labels[i] if i < len(self._labels) else "",
                )

        if 0 <= self._hover_idx < n:
            tip = f"{self._labels[self._hover_idx]}  ·  {_format_duration_compact(self._values[self._hover_idx])}"
            p.setFont(_make_font(8, 700))
            tw = p.fontMetrics().horizontalAdvance(tip) + 22
            cx = pl + slot_w * (self._hover_idx + 0.5)
            tx = max(pl, min(w - tw - 6, cx - tw / 2.0))
            tip_rect = QRectF(tx, 2, tw, 22)
            p.setPen(QPen(_hex_to_qcolor(self._accent, 155), 1.0))
            p.setBrush(QColor(15, 23, 36, 240))
            p.drawRoundedRect(tip_rect, 8.0, 8.0)
            p.setPen(QColor("#F8FAFC"))
            p.drawText(tip_rect, Qt.AlignmentFlag.AlignCenter, tip)
        p.end()


# Old sharp-edged QDialog popups have been replaced by BuiltInSettingsView,
# WardrobeView, InAppModalOverlay, NotificationsDrawer, and InAppToast.


# ---------------------------------------------------------------------------
# Main Redesigned LowCore Shell Window
# ---------------------------------------------------------------------------

class LowCoreShellWindow(QMainWindow):
    _profile_avatar_ready = pyqtSignal()

    def __init__(self, config_mgr: Optional[ConfigManager] = None):
        super().__init__()
        self._profile_avatar_ready.connect(self._refresh_profile_chip)
        self.cfg = config_mgr or ConfigManager()
        _apply_proxy_env(self.cfg)
        self.base_dir = self.cfg.get("game_dir") or os.path.join(os.path.expanduser("~"), ".lowcoreclient")
        os.makedirs(self.base_dir, exist_ok=True)
        self.instance_mgr = InstanceManager(self.base_dir)
        self.stats = StatsTracker(self.base_dir)
        self.pix_cache = LeanPixmapCache(max_entries=32)
        self._dir_count_cache: Dict[Tuple[str, str, bool], Tuple[float, int]] = {}
        self._inst_grid_cards: List[ArtworkInstanceCard] = []
        self._insp_tag_labels: List[QLabel] = []
        self._mod_last_render_sig: Optional[Tuple[Any, ...]] = None
        self._applied_shell_theme_sig: Optional[Tuple[Any, ...]] = None
        self._home_dirty: bool = True
        self._preview_lang_override: Optional[str] = None
        self._mod_detail_seq: int = 0
        self._mod_detail_worker: Optional[ModProjectDetailWorker] = None
        self._mod_detail_refs: Optional[Dict[str, Any]] = None
        self._mod_detail_pid: str = ""
        self.instances_page: Any = None
        self.modhub_page: Any = None
        self.detail_page: Any = None
        self.console_page: Any = None
        self.wardrobe_page: Any = None
        self.replay_page: Any = None
        self.premium_page: Any = None
        self.settings_page: Any = None
        self.onboarding: Any = None

        self._drag_pos: Optional[QPoint] = None
        self._instances: List[Dict[str, Any]] = []
        self._selected_idx: int = 0
        self._detail_inst_idx: int = 0
        self._modhub_inst_id: str = ""
        self._mod_installed_cache: Dict[str, Tuple[float, set, set, set]] = {}
        self._force_quit: bool = False
        self._has_shown_close_tray_notice: bool = bool(self.cfg.data.get("close_tray_notified", False))
        self._launch_worker: Optional[LaunchWorker] = None
        self._opt_worker: Optional[FullOptimizeWorker] = None
        self._log_lines: List[str] = []
        self._notifications: List[str] = [
            f"LowCore Launcher v{APP_VERSION} active — ultra-lightweight Obsidian shell.",
            "Safe Multiplayer Mode is enabled: risky optimization mods require confirmation.",
        ]

        # Mod Hub state
        self._mod_worker: Optional[ModHubFetchWorker] = None
        self._mod_request_seq: int = 0
        self._mod_query_cache: OrderedDict[Tuple[str, str, str, str, str], Tuple[List[Dict[str, Any]], int]] = OrderedDict()
        self._mod_install_workers: List[ModInstallWorker] = []
        self._icon_workers: List[IconDownloadWorker] = []
        self._icon_batch_worker: Optional[ModIconBatchWorker] = None
        self._icon_batch_seq: int = 0
        self._mod_hits: List[Dict[str, Any]] = []
        self._mod_total_hits: int = 0
        self._mod_offset: int = 0
        self._mod_category: str = "Optimization"
        self._mod_source: str = "Modrinth"
        self._mod_type: str = "mod"
        self._mod_view_mode: str = "grid"
        self._mod_icon_labels: Dict[str, QLabel] = {}
        self._mod_cards: Dict[str, ModHubCard] = {}
        self._mod_loaded_once: bool = False
        self._art_worker: Optional[MojangVersionArtWorker] = None
        self._wardrobe_prewarm: Any = None
        self._threads_shut_down: bool = False
        self._pending_update_info: Optional[dict] = None
        self._pending_manual_update_check: bool = False
        self._update_check_worker: Optional[UpdateCheckWorker] = None
        self._update_apply_worker: Optional[UpdateApplyWorker] = None
        self._pending_relaunch_script: str = ""
        self._pending_installer_path: str = ""
        self._pending_staged_ver: str = ""
        self._pending_staged_btn_label: str = ""
        self._update_prompted_ver: str = ""
        self._periodic_update_timer = QTimer(self)
        self._periodic_update_timer.setInterval(20 * 60 * 1000)  # Re-check every 20 minutes
        self._periodic_update_timer.timeout.connect(lambda: self._run_update_check(manual=False))
        self._opt_launch_after: bool = False
        self._home_dock_cards: List[ArtworkInstanceCard] = []

        # Ultra-Optimized RGB Theme Engine (pre-quantized 24-step palette, 180ms tick, auto-paused when unfocused)
        self._active_theme_name: str = ""
        self._rgb_phase: float = 0.0
        self._rgb_stops: List[str] = []
        self._rgb_palette: List[Tuple[str, str]] = []
        self._rgb_step: int = 0
        self._rgb_timer = QTimer(self)
        self._rgb_timer.setInterval(180)
        self._rgb_timer.timeout.connect(self._on_rgb_tick)

        # Analytics toggle state
        self._activity_mode: str = "Day"
        self._trend_range: str = "2W"

        self._theme = self._resolve_theme()
        self._accent = self._theme.get("accent", "#E85A52")
        self._companion = _resolve_companion_accent(self._theme)

        self._setup_window()
        self._load_instances()
        self._build_ui()
        self._setup_tray()
        self._apply_theme_styles()
        self._apply_language_texts()
        self._refresh_home(animate_hero=False)

        # Defer non-critical startup work so the window renders instantly!
        QTimer.singleShot(60, self._refresh_profile_chip)
        QTimer.singleShot(260, self._maybe_start_first_run_onboarding)
        QTimer.singleShot(650, self._sync_discord_menu_rpc)
        QTimer.singleShot(1800, self._post_startup_checks)

        # Trim OS working set ONLY after window loses focus/minimizes (NEVER while foreground active -> zero lag after 1 min!)
        self._idle_trim_timer = QTimer(self)
        self._idle_trim_timer.setSingleShot(True)
        self._idle_trim_timer.setInterval(2500)
        self._idle_trim_timer.timeout.connect(self._on_background_idle_trim)

    def _on_background_idle_trim(self) -> None:
        if not self.isActiveWindow() or self.isMinimized() or not self.isVisible():
            _trim_process_memory(empty_working_set=True)

    # ------------------------------------------------------------------ Public Single-Instance API

    def show_from_tray(self) -> None:
        """Called by main.py QLocalServer when a second launcher instance is invoked."""
        self._restore_from_tray()

    # ------------------------------------------------------------------ Setup

    def _resolve_theme(self, override_name: Optional[str] = None) -> Dict[str, Any]:
        name = (
            override_name
            or self.cfg.data.get("theme_name")
            or self.cfg.data.get("theme")
            or "Dark Mode"
        )
        if name == "LowCore Obsidian" or name not in THEMES:
            name = "Dark Mode" if "Dark Mode" in THEMES else next(iter(THEMES.keys()))
            if not override_name and (
                self.cfg.data.get("theme_name") == "LowCore Obsidian"
                or self.cfg.data.get("theme") == "LowCore Obsidian"
            ):
                self.cfg.data["theme_name"] = name
                self.cfg.data["theme"] = name
                _cfg_save(self.cfg)
        self._active_theme_name = name
        return THEMES.get(name) or THEMES.get("Dark Mode") or next(iter(THEMES.values()))

    @staticmethod
    def _supports_translucent_shell() -> bool:
        if os.environ.get("LOWCORE_SAFE_WINDOW") == "1":
            return False
        if sys.platform == "win32":
            try:
                dwm = ctypes.WinDLL("dwmapi", use_last_error=False)
                enabled = ctypes.c_int(1)
                dwm.DwmIsCompositionEnabled.argtypes = [ctypes.POINTER(ctypes.c_int)]
                dwm.DwmIsCompositionEnabled.restype = ctypes.c_long
                if dwm.DwmIsCompositionEnabled(ctypes.byref(enabled)) == 0 and not enabled.value:
                    return False
            except Exception:
                return False
        return True

    def _setup_window(self) -> None:
        self.setWindowTitle(f"LowCore Launcher v{APP_VERSION}")
        self._supports_translucent = self._supports_translucent_shell()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        if self._supports_translucent:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        # Old-PC & 720p/768p/150-200% DPI laptop-safe minimum & initial window dimensions
        min_w, min_h = 940, 560
        init_w, init_h = 1340, 780
        avail = None
        try:
            screen = QApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                if avail.width() > 0 and avail.height() > 0:
                    min_w = min(min_w, max(640, avail.width() - 24))
                    min_h = min(min_h, max(420, avail.height() - 24))
                    init_w = max(min_w, min(init_w, avail.width() - 48))
                    init_h = max(min_h, min(init_h, avail.height() - 48))
        except Exception:
            avail = None
        self.setMinimumSize(min_w, min_h)
        self.resize(init_w, init_h)
        if avail is not None and avail.width() > 0 and avail.height() > 0:
            self.move(
                avail.x() + max(0, (avail.width() - init_w) // 2),
                avail.y() + max(0, (avail.height() - init_h) // 2),
            )
        self.setFont(_make_font(10, 500))
        logo_pm = load_lowcore_logo(32)
        if not logo_pm.isNull():
            self.setWindowIcon(QIcon(logo_pm))
        self._resize_margin = 9
        self._resize_edges = Qt.Edge(0)
        self._last_cursor_edges = Qt.Edge(0)
        self._resize_start_pos: Optional[QPoint] = None
        self._resize_start_geom: Optional[QRect] = None
        self._is_resizing: bool = False
        self._last_manual_resize_ts: float = 0.0
        self._resize_settle_timer = QTimer(self)
        self._resize_settle_timer.setSingleShot(True)
        self._resize_settle_timer.setInterval(160)
        self._resize_settle_timer.timeout.connect(self._on_resize_settled)
        self._prev_tab_before_settings: int = 0
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _setup_tray(self) -> None:
        self.tray: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("LowCore Launcher")
        menu = QMenu(self)
        act_show = QAction("Open LowCore", self)
        act_show.triggered.connect(self._restore_from_tray)
        act_quit = QAction("Quit LowCore", self)
        act_quit.triggered.connect(self._quit_application)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self._restore_from_tray()
            if reason in (
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
            )
            else None
        )
        self.tray.show()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()
        if hasattr(self, "hero_canvas"):
            self.hero_canvas.set_ambient_active(self.stack.currentIndex() == 0)
            if self.stack.currentIndex() == 0 and self.hero_canvas._curr_pm is None:
                self.hero_canvas._reload_pixmap(animate=False)
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_window_active(True)
        if self._rgb_stops and not self._rgb_timer.isActive():
            self._rgb_timer.start()

    def _enter_background_idle_tray(self) -> None:
        """Minimizes LowCore cleanly to the System Tray in ultra-low-RAM background idle mode."""
        if self._rgb_timer.isActive():
            self._rgb_timer.stop()
        if hasattr(self, "hero_canvas"):
            self.hero_canvas.set_ambient_active(False)
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_window_active(False)
        self.hide()
        if hasattr(self, "hero_canvas"):
            self.hero_canvas.release_buffers()
        self.pix_cache.clear_all()
        _trim_process_memory()
        if self.tray is not None and not self._has_shown_close_tray_notice:
            self._has_shown_close_tray_notice = True
            self.cfg.data["close_tray_notified"] = True
            _cfg_save(self.cfg)
            try:
                self.tray.showMessage(
                    "LowCore is Running in the Background",
                    "Minimized to the system tray in Low-RAM Idle Mode. Click the tray icon to reopen or right-click → Quit LowCore to exit.",
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            except Exception:
                pass

    def _release_single_instance_socket(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        srv = getattr(app, "_lowcore_instance_server", None)
        key = getattr(app, "_lowcore_instance_key", "")
        if srv is not None:
            try:
                srv.close()
            except Exception:
                pass
            try:
                app._lowcore_instance_server = None  # type: ignore[attr-defined]
            except Exception:
                pass
        if key:
            try:
                from PyQt6.QtNetwork import QLocalServer
                QLocalServer.removeServer(key)
            except Exception:
                pass

    def _quit_application(self) -> None:
        """Fully shuts down LowCore (invoked from Tray → Quit LowCore, Exit close mode, or Auto-Updater)."""
        self._force_quit = True
        self._release_single_instance_socket()
        if self._pending_relaunch_script:
            script = self._pending_relaunch_script
            self._pending_relaunch_script = ""
            try:
                upd = _get_updater()
                if upd:
                    upd.spawn_relaunch(script, no_relaunch=True)
            except Exception:
                pass
        if self.tray is not None:
            try:
                self.tray.hide()
            except Exception:
                pass
        self.close()
        self._shutdown_all_threads()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _save_selected_instance(self) -> None:
        if not self._instances:
            return
        idx = max(0, min(self._selected_idx, len(self._instances) - 1))
        inst = self._instances[idx]
        self.cfg.data["selected_instance_path"] = str(inst.get("path") or "")
        self.cfg.data["selected_instance_name"] = str(inst.get("name") or "")
        _cfg_save(self.cfg)

    def _restore_selected_instance(self) -> None:
        if not self._instances:
            self._selected_idx = 0
            return
        saved_path = str(self.cfg.data.get("selected_instance_path") or "").strip()
        saved_name = str(self.cfg.data.get("selected_instance_name") or "").strip()
        if saved_path:
            norm_saved = os.path.normcase(os.path.normpath(saved_path))
            for i, inst in enumerate(self._instances):
                p = str(inst.get("path") or "").strip()
                if p and os.path.normcase(os.path.normpath(p)) == norm_saved:
                    self._selected_idx = i
                    return
        if saved_name:
            low_saved = saved_name.lower()
            for i, inst in enumerate(self._instances):
                if str(inst.get("name") or "").strip().lower() == low_saved:
                    self._selected_idx = i
                    return
        self._selected_idx = max(0, min(self._selected_idx, len(self._instances) - 1))

    def _load_instances(self) -> None:
        self._instances = self.instance_mgr.list_instances()
        if not self._instances:
            default_inst = self.instance_mgr.create_instance("1.21.11 Fabric", "1.21.11", "Fabric")
            self._instances = [default_inst]
        self._restore_selected_instance()

    def _current_instance(self) -> Dict[str, Any]:
        if not self._instances:
            self._load_instances()
        return self._instances[max(0, min(self._selected_idx, len(self._instances) - 1))]

    def _current_lang_code(self) -> str:
        return str(self._preview_lang_override or self.cfg.get("language", "en") or "en")

    def _tr(self, key: str, default: str = "", **fmt: Any) -> str:
        res = ""
        i18n_mod = _get_i18n_mod()
        if i18n_mod is not None:
            try:
                val = i18n_mod.I18n.t(key, **fmt)
                if isinstance(val, str) and val and val != key:
                    res = val
            except Exception:
                res = ""
        if not res:
            res = default or key
        if fmt:
            try:
                res = res.format(**fmt)
            except Exception:
                for fk, fv in fmt.items():
                    res = res.replace("{" + str(fk) + "}", str(fv))
        return res

    @staticmethod
    def _clean_installed_label(txt: str) -> str:
        s = str(txt or "").strip()
        if not s:
            return "✓ Installed"
        # Prevent double checkmarks like "✓ ✓ Installed"
        s = re.sub(r"^(?:[✓✔☑]\s*)+", "", s).strip()
        return f"✓ {s}" if s else "✓ Installed"

    def _count_entries_cached(self, base_dir: str, sub: str = "", *, suffix: str = "", dirs_only: bool = False) -> int:
        fp = os.path.join(base_dir, sub) if (base_dir and sub) else base_dir
        if not fp or not os.path.isdir(fp):
            return 0
        try:
            mtime = os.path.getmtime(fp)
        except OSError:
            return 0
        ck = (fp, suffix.lower(), bool(dirs_only))
        hit = self._dir_count_cache.get(ck)
        if hit is not None and hit[0] == mtime:
            return hit[1]
        cnt = 0
        try:
            with os.scandir(fp) as it:
                for entry in it:
                    nm = entry.name
                    if nm.startswith("."):
                        continue
                    if dirs_only:
                        if entry.is_dir():
                            cnt += 1
                    elif suffix:
                        if nm.lower().endswith(ck[1]):
                            cnt += 1
                    else:
                        cnt += 1
        except OSError:
            return 0
        self._dir_count_cache[ck] = (mtime, cnt)
        return cnt

    def _count_mods(self, inst: Dict[str, Any]) -> int:
        return self._count_entries_cached(str(inst.get("path", "") or ""), "mods", suffix=".jar")

    def _is_premium_user(self) -> bool:
        if LicenseManager is None:
            return False
        try:
            return bool(LicenseManager(self.cfg).is_unlocked())
        except Exception:
            return False

    def _get_rpc_privacy_options(self) -> Dict[str, bool]:
        d = self.cfg.data
        priv = d.get("rpc_privacy") or {}
        return {
            "rpc_enabled": bool(d.get("rpc_enabled", d.get("discord_rpc_enabled", True))),
            "rpc_show_skin": bool(d.get("rpc_show_skin", priv.get("show_skin", True))),
            "rpc_show_username": bool(d.get("rpc_show_username", priv.get("show_username", True))),
            "rpc_show_version": bool(d.get("rpc_show_version", priv.get("show_version", True))),
            "rpc_show_instance": bool(d.get("rpc_show_instance", d.get("discord_rpc_show_instance", priv.get("show_instance", True)))),
            "rpc_show_timer": bool(d.get("rpc_show_timer", priv.get("show_timer", True))),
        }

    def _sync_discord_menu_rpc(self) -> None:
        rpc_priv = self._get_rpc_privacy_options()
        is_pro = self._is_premium_user()
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_rpc_enabled(is_pro and rpc_priv["rpc_enabled"])
        rpc_cls = _get_discord_rpc_cls()
        if not rpc_cls:
            return
        try:
            # Standard Discord Rich Presence is free for everyone; Custom Status & Spotify RPC are Premium-only
            if not rpc_priv["rpc_enabled"]:
                rpc_cls.shutdown()
                return
            rpc = rpc_cls.get_instance()
            acc = _cfg_get_active_account(self.cfg) or {}
            custom_txt = str(self.cfg.data.get("custom_rpc_status") or self.cfg.data.get("pro_rpc_text") or "").strip() if is_pro else ""
            spotify_on = bool(self.cfg.data.get("pro_spotify_rpc_enabled", self.cfg.data.get("pro_spotify_enabled", True))) if is_pro else False
            rpc.set_menu_presence(
                custom_state=custom_txt,
                is_premium=is_pro,
                spotify_enabled=spotify_on,
                player_name=acc.get("name", ""),
                player_uuid=acc.get("id", ""),
                account_type=acc.get("type", "offline"),
                privacy=rpc_priv,
            )
        except Exception:
            pass

    def _load_cached_home_skin(self, account: Optional[Dict[str, Any]]) -> Tuple[Optional[QImage], Optional[QImage], str]:
        """Ultra-fast zero-import disk reader for the Home 3D character skin & cape (no WardrobeView startup cost)."""
        skin_img: Optional[QImage] = None
        cape_img: Optional[QImage] = None
        variant = "classic"
        if not isinstance(account, dict):
            return (skin_img, cape_img, variant)
        try:
            raw_id = str(account.get("id") or account.get("name") or "default").strip()
            safe = re.sub(r"[^A-Za-z0-9._-]", "_", raw_id) or "default"
            cdir = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe_cache", safe)
            skin_fp = os.path.join(cdir, "skin.png")
            if not os.path.isfile(skin_fp) and account.get("type") not in ("ms", "microsoft"):
                off_map = self.cfg.data.get("offline_skins") if isinstance(getattr(self.cfg, "data", None), dict) else None
                entry = off_map.get(raw_id) if isinstance(off_map, dict) else None
                cand_fp = str((entry or {}).get("path") or self.cfg.data.get("offline_skin_path") or "")
                if cand_fp and os.path.isfile(cand_fp):
                    skin_fp = cand_fp
                    variant = str((entry or {}).get("variant") or variant).lower()
            if os.path.isfile(skin_fp):
                img = QImage(skin_fp)
                if not img.isNull():
                    skin_img = img
            if isinstance(getattr(self.cfg, "data", None), dict) and self.cfg.data.get("custom_cape_enabled", False):
                cp = str(self.cfg.data.get("custom_cape_path") or "").strip()
                if not cp or not os.path.isfile(cp):
                    wdir = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe")
                    for cand_name in ("custom_cape.png", "custom_cape.gif"):
                        cand_fp = os.path.join(wdir, cand_name)
                        if os.path.isfile(cand_fp):
                            cp = cand_fp
                            break
                if cp and os.path.isfile(cp):
                    if not (cp.lower().endswith(".gif") and not self._is_premium_user()):
                        cimg = QImage(cp)
                        if not cimg.isNull():
                            cape_img = cimg
            meta_fp = os.path.join(cdir, "meta.json")
            if os.path.isfile(meta_fp):
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                variant = str(meta.get("variant") or "classic").lower()
                if cape_img is None:
                    for cape in (meta.get("capes") or []):
                        if cape.get("state") == "ACTIVE":
                            cid = str(cape.get("id") or "")
                            if cid:
                                cfp = os.path.join(cdir, f"cape_{re.sub(r'[^A-Za-z0-9_-]', '_', cid)}.png")
                                if os.path.isfile(cfp):
                                    cimg = QImage(cfp)
                                    if not cimg.isNull():
                                        cape_img = cimg
                                        break
        except Exception:
            pass
        return (skin_img, cape_img, variant)

    def _hydrate_home_character_from_cache(self) -> None:
        acc = _cfg_get_active_account(self.cfg) or {}
        if self.wardrobe_page is not None:
            sk_img, cp_img, sk_var = self.wardrobe_page.get_current_visuals()
        else:
            sk_img, cp_img, sk_var = self._load_cached_home_skin(acc)
        self.hero_canvas.set_character_visuals(sk_img, cp_img, sk_var)
        self.hero_canvas.set_player_identity(acc.get("name", "Player"))
        if self._is_premium_user() and isinstance(getattr(self.cfg, "data", None), dict):
            cos_3d = str(self.cfg.data.get("pro_cosmetic_3d") or "None")
            cos_col = int(self.cfg.data.get("pro_cosmetic_color", 0xFFF59E0B)) & 0xFFFFFFFF
            ely_sync = bool(self.cfg.data.get("pro_elytra_sync", True))
            self.hero_canvas.set_pro_cosmetics(cos_3d, cos_col, ely_sync)
        else:
            self.hero_canvas.set_pro_cosmetics("None", 0xFFF59E0B, False)

    def _post_startup_checks(self) -> None:
        # 1. One-time v1.3.4 risky-mod migration prompt if user hasn't dismissed it yet (after ToS & onboarding)
        if self._is_tos_accepted() and not (self.onboarding is not None and self.onboarding.isVisible()):
            self._maybe_run_risky_mod_startup_check()

        # 2. ALWAYS check for updates on every launch & keep checking periodically while open
        self._run_update_check(manual=False)
        if not self._periodic_update_timer.isActive():
            self._periodic_update_timer.start()

        # 3. Background fetch of official HD animated Mojang Key Art for installed versions
        self._fetch_version_art_for_instances()

        # 4. Pre-warm Wardrobe skin/capes cache ONLY when Premium 3D Village is active (saves RAM & boot I/O for Free tier!)
        acc = _cfg_get_active_account(self.cfg)
        if acc and self._is_premium_user() and self.hero_canvas._biome_mode != "instance_art":
            try:
                from ui.wardrobe_view import prewarm_wardrobe_cache
                pw = prewarm_wardrobe_cache(acc, self)
                self._wardrobe_prewarm = pw
                if pw is not None:
                    def _on_pw_loaded(d: Any) -> None:
                        if isinstance(d, dict) and d.get("skin_bytes"):
                            try:
                                from core.avatar_service import AvatarService
                                AvatarService.invalidate_avatar(acc)
                            except Exception:
                                pass
                            self._refresh_profile_chip()
                            if self.settings_page is not None:
                                self.settings_page._refresh_accounts_ui(force=True)
                        if self.wardrobe_page is not None:
                            self.wardrobe_page._hydrate_from_disk_cache()
                        self._hydrate_home_character_from_cache()
                    pw.loaded.connect(_on_pw_loaded)
            except Exception:
                pass

    def _fetch_version_art_for_instances(self, extra_versions: Optional[List[str]] = None) -> None:
        vers = {str(it.get("version") or "").strip() for it in self._instances if it.get("version")}
        if extra_versions:
            vers.update(str(v).strip() for v in extra_versions if v)
        needed = sorted(v for v in vers if v and not _find_version_art_path(v))
        if not needed:
            return
        if self._is_worker_running(self._art_worker):
            return
        w = MojangVersionArtWorker(needed, self)
        self._art_worker = w
        w.art_updated.connect(self._on_mojang_art_updated)

        def _cleanup_art(worker=w) -> None:
            if self._art_worker is worker:
                self._art_worker = None
            worker.deleteLater()

        w.finished.connect(_cleanup_art)
        w.start()

    def _on_mojang_art_updated(self, _mc_version: str = "") -> None:
        for sc in ("hero", "dock", "grid", "inspector"):
            self.pix_cache.purge_scope(sc)
        self.hero_canvas._curr_pm = None
        self._refresh_home(animate_hero=False)
        if self.stack.currentIndex() == 1:
            self._refresh_instances_view()
        elif self.stack.currentIndex() == 4:
            self._refresh_detail_view()

    def _run_update_check(self, manual: bool = False) -> None:
        if not UPDATE_MANIFEST_URL or not _get_updater():
            if manual and self.settings_page is not None:
                self.settings_page.set_update_result(None, "Updater service is unavailable.")
            return
        if self._is_worker_running(self._update_check_worker):
            if manual:
                self._pending_manual_update_check = True
                if self.settings_page is not None:
                    self.settings_page.set_update_checking()
            return
        if manual:
            self._pending_manual_update_check = False
            if self.settings_page is not None:
                self.settings_page.set_update_checking()

        w = UpdateCheckWorker(self)
        self._update_check_worker = w

        def _on_ready(info: dict, is_manual: bool = manual) -> None:
            eff_manual = bool(is_manual or self._pending_manual_update_check)
            self._pending_manual_update_check = False
            if self.settings_page is not None:
                self.settings_page.set_update_result(info)
            is_avail = bool(info and (info.get("available") or info.get("update_available")))
            if is_avail:
                self._on_silent_update_found(info, force_prompt=eff_manual)
            elif eff_manual:
                self._show_toast(f"You are on the latest release (LowCore v{APP_VERSION}).")

        def _on_fail(err: str, is_manual: bool = manual) -> None:
            eff_manual = bool(is_manual or self._pending_manual_update_check)
            self._pending_manual_update_check = False
            if self.settings_page is not None:
                self.settings_page.set_update_result(None, err)
            if eff_manual:
                self._show_toast(f"Update check failed: {err}")

        def _cleanup(worker=w) -> None:
            if self._update_check_worker is worker:
                self._update_check_worker = None
            worker.deleteLater()

        w.ready.connect(_on_ready)
        w.failed.connect(_on_fail)
        w.finished.connect(_cleanup)
        w.start()

    def _on_silent_update_found(self, info: dict, *, force_prompt: bool = False) -> None:
        is_avail = bool(info and (info.get("available") or info.get("update_available")))
        if not is_avail:
            return
        self._pending_update_info = dict(info)
        ver = str(info.get("latest") or info.get("latest_version") or "new").lstrip("vV")
        notif_line = f"Update available: LowCore v{ver} — click Update Now to install."
        if not self._notifications or self._notifications[0] != notif_line:
            self._notifications.insert(0, notif_line)
        self.btn_alerts.set_dot(True)

        # Always show the persistent slim top update banner so the user never misses an update
        self._show_update_banner(ver)

        # Defer modal until Terms of Service & onboarding finish
        if not self._is_tos_accepted():
            return
        if self.onboarding is not None and self.onboarding.isVisible():
            return

        # Always prompt on launch (and on manual checks or when a newer version drops while running)
        if force_prompt or self._update_prompted_ver != ver:
            self._update_prompted_ver = ver
            self._show_update_available_modal(info)

    def _show_update_banner(self, latest_ver: str) -> None:
        if hasattr(self, "update_banner_lbl"):
            self.update_banner_lbl.setText(
                f"A new version of LowCore (v{latest_ver}) is available — click Update Now to install"
            )
        if hasattr(self, "update_banner"):
            self.update_banner.show()

    def _format_update_notes(self, info: dict) -> str:
        raw_notes = info.get("notes")
        if isinstance(raw_notes, list):
            cleaned = [str(x).strip() for x in raw_notes if str(x).strip()]
            return "\n".join(f"• {ln}" for ln in cleaned[:8])
        text = str(info.get("changelog") or raw_notes or "").strip()
        return text

    def _show_update_available_modal(self, info: dict) -> None:
        ver = str(info.get("latest") or info.get("latest_version") or "new").lstrip("vV")
        curr = str(info.get("current") or APP_VERSION).lstrip("vV")
        notes = self._format_update_notes(info)
        body = (
            f"LowCore v{ver} is ready to install (you are currently on v{curr}).\n\n"
            "Update now to receive the latest features, performance improvements, and bug fixes."
        )
        if notes:
            short_notes = notes[:380] + ("..." if len(notes) > 380 else "")
            body += f"\n\nWhat's New:\n{short_notes}"

        def _remind_later() -> None:
            # Always keep the slim top update bar visible & prompt again next launch
            self._show_update_banner(ver)

        self.modal.show_message(
            title=f"Update Available — LowCore v{ver}",
            body=body,
            icon_kind="refresh",
            tone="accent",
            width=540,
            buttons=[
                ("Remind Me Later", "secondary", _remind_later),
                ("Update Now", "primary", self._start_update_now),
            ],
        )

    def _apply_staged_update(self) -> None:
        upd = _get_updater()
        installer_path = str(self._pending_installer_path or "")
        relaunch_script = str(self._pending_relaunch_script or "")
        if installer_path and os.path.isfile(installer_path) and upd:
            try:
                self._pending_installer_path = ""
                self._pending_relaunch_script = ""
                self._release_single_instance_socket()
                upd.launch_installer(installer_path)
            except Exception as exc:
                self._pending_installer_path = installer_path
                self.modal.show_message("Installer Launch Failed", str(exc), icon_kind="shield", tone="danger")
                return
            self._quit_application()
            return
        if upd:
            try:
                self._pending_relaunch_script = ""
                self._release_single_instance_socket()
                upd.spawn_relaunch(relaunch_script, no_relaunch=False)
            except Exception as exc:
                self._pending_relaunch_script = relaunch_script
                self.modal.show_message("Relaunch Failed", str(exc), icon_kind="shield", tone="danger")
                return
        self._quit_application()

    def _start_update_now(self) -> None:
        if self._pending_relaunch_script or (
            self._pending_installer_path and os.path.isfile(self._pending_installer_path)
        ):
            self._apply_staged_update()
            return

        info = self._pending_update_info
        upd = _get_updater()
        if not info or not upd:
            self._open_settings("updates")
            self._run_update_check(manual=True)
            return

        ver = str(info.get("latest") or info.get("latest_version") or "").lstrip("vV")
        mode = str(info.get("mode") or "browser")
        if mode == "browser":
            rel_url = str(info.get("url") or "").strip()
            if rel_url:
                import webbrowser
                webbrowser.open(rel_url)
            if self.settings_page is not None:
                self.settings_page.set_update_result(info)
            self.modal.show_message(
                f"Download LowCore v{ver}",
                "Your install folder requires manual download. We opened the GitHub Releases page in your browser so you can install the latest version.",
                icon_kind="refresh",
                tone="accent",
            )
            return

        if self._is_worker_running(self._update_apply_worker):
            return

        app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.launch_progress_wrap.show()
        self.launch_bar.reset_for_run(f"Downloading LowCore v{ver}...")
        self.launch_bar.setValue(8)
        self.launch_status_lbl.setText(f"Downloading LowCore v{ver}...")
        self._show_toast(f"Downloading LowCore v{ver}...")
        if self.settings_page is not None:
            self.settings_page.btn_apply_upd.setEnabled(False)
            self.settings_page.set_update_progress(f"Downloading LowCore v{ver}...", 8)

        w = UpdateApplyWorker(info, app_dir, parent=self)
        self._update_apply_worker = w

        def _on_prog(m: str, pct: int) -> None:
            self.launch_status_lbl.setText(m)
            self.launch_bar.setStageText(m)
            if pct >= 0:
                self.launch_bar.setValue(max(0, min(100, pct)))
            else:
                cur_val = self.launch_bar.value() if hasattr(self.launch_bar, "value") else 25
                self.launch_bar.setValue(min(88, max(12, cur_val + 2)))
            if self.settings_page is not None:
                self.settings_page.set_update_progress(m, pct)

        w.progress.connect(_on_prog)

        def _on_upd_done(res: dict) -> None:
            self.launch_progress_wrap.hide()
            res = res or {}
            res_mode = str(res.get("mode") or mode)
            installer_path = str(res.get("installer_path") or "")
            relaunch_script = str(res.get("relaunch_script") or "")
            updated_files = res.get("updated_files") or []

            if not updated_files and not (installer_path and os.path.isfile(installer_path)):
                if ver and upd.is_newer(ver, APP_VERSION):
                    dl_url = str(info.get("installer_url") or info.get("url") or "").strip()
                    if self.settings_page is not None:
                        self.settings_page.set_update_error(
                            f"LowCore v{ver} requires the full installer (currently on v{APP_VERSION})."
                        )
                    buttons = [("Close", "secondary", lambda: None)]
                    if dl_url.lower().startswith("https://"):
                        buttons.append(("Open Download Page", "primary", lambda u=dl_url: webbrowser.open(u)))
                    self.modal.show_message(
                        f"Installer Required — LowCore v{ver}",
                        (
                            f"No changed patch files were needed, or this release requires the full installer "
                            f"(you are still on v{APP_VERSION}).\n\nDownload v{ver} from GitHub Releases to upgrade."
                        ),
                        icon_kind="refresh",
                        tone="accent",
                        buttons=buttons,
                    )
                    return
                if hasattr(self, "update_banner"):
                    self.update_banner.hide()
                if self.settings_page is not None:
                    self.settings_page.set_update_result({
                        "available": False,
                        "update_available": False,
                        "latest": APP_VERSION,
                    })
                self._show_toast("All local launcher files already match the latest release.")
                return

            if hasattr(self, "update_banner"):
                self.update_banner.hide()
            self._pending_relaunch_script = relaunch_script
            self._pending_installer_path = installer_path

            btn_label = "Run Installer & Restart" if res_mode == "installer_exec" else "Restart Now"
            self._pending_staged_ver = ver or "latest"
            self._pending_staged_btn_label = btn_label
            if self.settings_page is not None:
                self.settings_page.set_update_staged(self._pending_staged_ver, btn_label)

            body_msg = (
                f"LowCore v{ver} installer has been downloaded. Click '{btn_label}' to install and relaunch LowCore."
                if res_mode == "installer_exec"
                else f"LowCore v{ver} has been downloaded and staged ({len(updated_files)} file(s)). Restart LowCore now to finish applying the update."
            )
            self.modal.show_message(
                "LowCore Update Ready!",
                body_msg,
                icon_kind="check",
                tone="accent",
                buttons=[
                    ("Later", "secondary", lambda: None),
                    (btn_label, "primary", self._apply_staged_update),
                ],
            )

        def _on_upd_err(err: str) -> None:
            self.launch_progress_wrap.hide()
            if self.settings_page is not None:
                self.settings_page.set_update_error(str(err))
            self.modal.show_message("Update Failed", str(err), icon_kind="shield", tone="danger")

        def _cleanup_u(worker=w) -> None:
            if self._update_apply_worker is worker:
                self._update_apply_worker = None
            worker.deleteLater()

        w.done.connect(_on_upd_done)
        w.failed.connect(_on_upd_err)
        w.finished.connect(_cleanup_u)
        w.start()

    # ------------------------------------------------------------------ UI Shell

    def _build_ui(self) -> None:
        self.shell_frame = RoundedShellFrame()
        self.setCentralWidget(self.shell_frame)

        outer = QVBoxLayout(self.shell_frame)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.title_bar = self._build_title_bar()
        outer.addWidget(self.title_bar)

        # Persistent slim update banner (shown when user clicks "Do Not Notify Me Again")
        self.update_banner = QFrame()
        self.update_banner.setObjectName("updateBannerBar")
        self.update_banner.setFixedHeight(36)
        ub_l = QHBoxLayout(self.update_banner)
        ub_l.setContentsMargins(18, 0, 14, 0)
        ub_l.setSpacing(10)
        self.update_banner_ico = QLabel()
        self.update_banner_ico.setFixedSize(16, 16)
        ub_l.addWidget(self.update_banner_ico)
        self.update_banner_lbl = QLabel("A new version of LowCore is available")
        self.update_banner_lbl.setFont(_make_font(9, 700))
        ub_l.addWidget(self.update_banner_lbl)
        ub_l.addStretch(1)
        self.update_banner_notes_btn = QPushButton("Details")
        self.update_banner_notes_btn.setObjectName("bannerGhostBtn")
        self.update_banner_notes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_banner_notes_btn.setFixedHeight(24)
        self.update_banner_notes_btn.clicked.connect(lambda: self._open_settings("updates"))
        ub_l.addWidget(self.update_banner_notes_btn)
        self.update_banner_btn = QPushButton("Update Now")
        self.update_banner_btn.setObjectName("bannerActionBtn")
        self.update_banner_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_banner_btn.setFixedHeight(24)
        self.update_banner_btn.clicked.connect(self._start_update_now)
        ub_l.addWidget(self.update_banner_btn)
        self.update_banner.hide()
        outer.addWidget(self.update_banner)

        self.stack = SmoothAnimatedStack()
        self.home_page = self._build_home_view()

        # Lightweight lazy-mount slot containers for EVERY secondary tab -> instant startup (<1.5s) & ultra-low RAM!
        self._instances_slot = self._make_lazy_slot()
        self._modhub_slot = self._make_lazy_slot()
        self._wardrobe_slot = self._make_lazy_slot()
        self._detail_slot = self._make_lazy_slot()
        self._console_slot = self._make_lazy_slot()
        self._premium_slot = self._make_lazy_slot()
        self._settings_slot = self._make_lazy_slot()
        self._replay_slot = self._make_lazy_slot()

        # Indices: 0=Home, 1=Instances, 2=Mod Hub, 3=Wardrobe, 4=Stats, 5=Console, 6=Premium & Donations, 7=Settings, 8=Replays
        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self._instances_slot)
        self.stack.addWidget(self._modhub_slot)
        self.stack.addWidget(self._wardrobe_slot)
        self.stack.addWidget(self._detail_slot)
        self.stack.addWidget(self._console_slot)
        self.stack.addWidget(self._premium_slot)
        self.stack.addWidget(self._settings_slot)
        self.stack.addWidget(self._replay_slot)
        outer.addWidget(self.stack, 1)

        # Configure floating Launch-screen Spotify Spinning Vinyl Card visibility & RPC state (Premium-only!)
        self._sync_spotify_visibility()

        # Hydrate Home standing 3D character from lightweight disk cache ONLY when Premium 3D Village is active!
        if self._is_premium_user() and self.hero_canvas._biome_mode != "instance_art":
            self._hydrate_home_character_from_cache()

        # Built-in Rounded Overlays (NO separate OS popups! Onboarding lazy-loaded only when needed)
        self.modal = InAppModalOverlay(self.shell_frame, make_vector_pixmap)
        self.notif_drawer = NotificationsDrawer(self.shell_frame, make_vector_pixmap)
        self.notif_drawer.scan_risky_clicked.connect(self._scan_and_clean_risky_mods)
        self.notif_drawer.open_updates_clicked.connect(lambda: self._open_settings("updates"))
        self.toast = InAppToast(self.shell_frame)

        for i, tab in enumerate(self.nav_tabs):
            tab.set_active(i == 0)
        self.stack.setCurrentIndex(0, animate=False)

    @staticmethod
    def _make_lazy_slot() -> QWidget:
        slot = QWidget()
        slot.setObjectName("lazySlot")
        slot.setStyleSheet("QWidget#lazySlot { background: transparent; border: none; }")
        lay = QVBoxLayout(slot)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        return slot

    def _ensure_instances_page(self) -> Any:
        if self.instances_page is None:
            page = self._build_instances_view()
            self._instances_slot.layout().addWidget(page)
            self.instances_page = page
            self._apply_theme_to_instances_page()
            self._apply_language_to_instances_page()
        return self.instances_page

    def _ensure_modhub_page(self) -> Any:
        if self.modhub_page is None:
            page = self._build_modhub_view()
            self._modhub_slot.layout().addWidget(page)
            self.modhub_page = page
            self._apply_theme_to_modhub_page()
            self._apply_language_to_modhub_page()
            self._sync_modhub_instance_dropdown()
        return self.modhub_page

    def _ensure_detail_page(self) -> Any:
        if self.detail_page is None:
            page = self._build_detail_view()
            self._detail_slot.layout().addWidget(page)
            self.detail_page = page
            self._apply_theme_to_detail_page()
            self._apply_language_to_detail_page()
            if self._log_lines and hasattr(self, "logs_view"):
                self.logs_view.setPlainText("\n".join(self._log_lines[-350:]))
        return self.detail_page

    def _ensure_console_page(self) -> Any:
        if self.console_page is None:
            from ui.main_tabs_views import ConsoleTabView
            page = ConsoleTabView(theme=self._theme, icon_fn=make_vector_pixmap)
            page.kill_game_requested.connect(self._kill_running_game)
            page.toast_requested.connect(self._show_toast)
            if self._log_lines:
                for ln in self._log_lines[-350:]:
                    page.append_line(ln)
            self._console_slot.layout().addWidget(page)
            self.console_page = page
            page.apply_language()
        return self.console_page

    def _ensure_wardrobe_page(self) -> Any:
        if self.wardrobe_page is None:
            from ui.wardrobe_view import WardrobeView
            page = WardrobeView(
                get_active_account=lambda: _cfg_get_active_account(self.cfg),
                get_active_instance=self._current_instance,
                cfg_mgr=self.cfg,
                save_cfg_cb=lambda: _cfg_save(self.cfg),
                accent=self._accent,
            )
            page.toast_requested.connect(self._show_toast)
            page.account_refreshed.connect(lambda acc: _cfg_put_account(self.cfg, acc, set_active=True))
            page.character_visual_changed.connect(self._on_character_visual_changed)
            if hasattr(page, "cosmetics_changed"):
                page.cosmetics_changed.connect(self._on_cosmetics_changed)
            if hasattr(page, "skin_changed"):
                page.skin_changed.connect(self._on_wardrobe_skin_changed)
            page.set_theme(self._theme)
            self._wardrobe_slot.layout().addWidget(page)
            self.wardrobe_page = page
            page.apply_language()
            if self._is_premium_user() and self.hero_canvas._biome_mode != "instance_art":
                self._hydrate_home_character_from_cache()
        return self.wardrobe_page

    def _ensure_replay_page(self) -> Any:
        if self.replay_page is None:
            from ui.replay_vault_view import ReplayVaultView
            page = ReplayVaultView(
                get_instances=lambda: self._instances,
                get_active_instance=self._current_instance,
                theme=self._theme,
                icon_fn=make_vector_pixmap,
                cfg_mgr=self.cfg,
                save_cfg_fn=_cfg_save,
            )
            page.toast_requested.connect(self._show_toast)
            self._replay_slot.layout().addWidget(page)
            self.replay_page = page
            page.apply_language()
        return self.replay_page

    def _ensure_premium_page(self) -> Any:
        if self.premium_page is None:
            from ui.main_tabs_views import PremiumTabView
            page = PremiumTabView(
                cfg_mgr=self.cfg,
                theme=self._theme,
                icon_fn=make_vector_pixmap,
                save_cfg_fn=_cfg_save,
            )
            page.settings_saved.connect(self._on_settings_saved)
            page.toast_requested.connect(self._show_toast)
            page.open_wardrobe_requested.connect(lambda: self._switch_tab(3))
            self._premium_slot.layout().addWidget(page)
            self.premium_page = page
            page.apply_language()
        return self.premium_page

    def _ensure_settings_page(self) -> Any:
        if self.settings_page is None:
            from ui.settings_view import BuiltInSettingsView
            page = BuiltInSettingsView(
                cfg_mgr=self.cfg,
                base_dir=self.base_dir,
                theme=self._theme,
                changelog_text=V134_CHANGELOG,
                icon_fn=make_vector_pixmap,
                helpers={
                    "get_accounts": _cfg_get_accounts_dict,
                    "get_active": _cfg_get_active_account,
                    "save_cfg": _cfg_save,
                    "put_account": _cfg_put_account,
                    "remove_account": _cfg_remove_account,
                    "apply_proxy": _apply_proxy_env,
                },
                worker_classes={
                    "device_login": DeviceCodeLoginWorker,
                    "update_check": UpdateCheckWorker,
                    "update_apply": UpdateApplyWorker,
                },
            )
            page.back_requested.connect(lambda: self._switch_tab(self._prev_tab_before_settings))
            page.settings_saved.connect(self._on_settings_saved)
            page.accounts_changed.connect(self._on_accounts_updated)
            page.scan_risky_requested.connect(self._scan_and_clean_risky_mods)
            page.toast_requested.connect(self._show_toast)
            page.theme_preview_requested.connect(self._preview_theme)
            page.language_preview_requested.connect(self._preview_language)
            page.open_premium_requested.connect(lambda: self._switch_tab(6))
            page.check_updates_requested.connect(lambda: self._run_update_check(manual=True))
            page.apply_update_requested.connect(self._start_update_now)
            page.review_tos_requested.connect(lambda: self._open_tos_modal(require_acceptance=False))
            page.disable_lowcore_warn_requested.connect(self._confirm_disable_lowcore_warning)
            if getattr(self, "_pending_staged_ver", ""):
                page.set_update_staged(self._pending_staged_ver, self._pending_staged_btn_label or "Restart Now")
            elif self._pending_update_info:
                page.set_update_result(self._pending_update_info)
            self._settings_slot.layout().addWidget(page)
            self.settings_page = page
            page.apply_language()
        return self.settings_page

    def _ensure_onboarding(self) -> Any:
        if self.onboarding is None:
            from ui.onboarding_overlay import FirstRunOnboardingOverlay
            ov = FirstRunOnboardingOverlay(
                self.shell_frame,
                icon_fn=make_vector_pixmap,
                logo_fn=load_lowcore_logo,
                device_login_worker_cls=DeviceCodeLoginWorker,
                versions_worker_cls=VersionsFetchWorker,
                core_importer_mod=_get_importer(),
                instance_mgr_getter=lambda: self.instance_mgr,
            )
            ov.account_created.connect(self._on_onboarding_account)
            ov.instance_created.connect(self._on_onboarding_create_instance)
            ov.instances_imported.connect(self._on_onboarding_imported)
            ov.onboarding_finished.connect(self._on_onboarding_finished)
            ov.toast_requested.connect(self._show_toast)
            ov.set_radius(0 if (self.isMaximized() or not getattr(self, "_supports_translucent", True)) else 16)
            self.onboarding = ov
        return self.onboarding

    def _build_title_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("titleBar")
        bar.setFixedHeight(60)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 12, 0)
        lay.setSpacing(6)

        brand_wrap = QWidget()
        brand_l = QHBoxLayout(brand_wrap)
        brand_l.setContentsMargins(0, 0, 0, 0)
        brand_l.setSpacing(9)

        self.logo_lbl = QLabel()
        self.logo_lbl.setFixedSize(30, 30)
        self.logo_lbl.setPixmap(load_lowcore_logo(30))
        brand_l.addWidget(self.logo_lbl)

        self.wordmark_lbl = QLabel("LOWCORE")
        self.wordmark_lbl.setFont(_make_font(15, 800, letter_spacing=2.4))
        self.wordmark_lbl.setStyleSheet("color: #F8FAFC; background: transparent;")
        brand_l.addWidget(self.wordmark_lbl)

        lay.addWidget(brand_wrap)

        lay.addStretch(1)

        nav_wrap = QWidget()
        nav_wrap.setObjectName("navWrap")
        nav_wrap.setStyleSheet("QWidget#navWrap { background: transparent; }")
        nav_l = QHBoxLayout(nav_wrap)
        nav_l.setContentsMargins(0, 0, 0, 0)
        nav_l.setSpacing(2)

        self.nav_tabs: List[SmoothNavTab] = []
        nav_items = (
            ("Home", "home"),
            ("Instances", "instances"),
            ("Mod Hub", "modhub"),
            ("Wardrobe", "wardrobe"),
            ("Stats", "stats"),
            ("Replays", "replays"),
            ("Console", "terminal"),
            ("Premium & Donations", "crown"),
        )
        self._nav_stack_indices = [0, 1, 2, 3, 4, 8, 5, 6]
        for idx, (label, icon_kind) in enumerate(nav_items):
            stack_idx = self._nav_stack_indices[idx]
            tab = SmoothNavTab(label, self._accent, icon_kind=icon_kind)
            tab.clicked.connect(lambda _chk=False, i=stack_idx: self._switch_tab(i))
            self.nav_tabs.append(tab)
            nav_l.addWidget(tab)

        self.discord_nav_btn = SmoothNavTab(
            "Discord",
            "#5865F2",
            icon_kind="discord",
            hover_accent="#5865F2",
        )
        self.discord_nav_btn.setToolTip("Join the official LowCore Discord community")
        self.discord_nav_btn.clicked.connect(self._open_discord_community)
        nav_l.addWidget(self.discord_nav_btn)

        lay.addWidget(nav_wrap)

        lay.addStretch(1)

        self.btn_alerts = IconTileButton("bell", "Notifications & Changelog", size=34, icon_px=16)
        self.btn_alerts.set_dot(True)
        self.btn_alerts.clicked.connect(self._show_notifications)
        lay.addWidget(self.btn_alerts)

        self.btn_settings = IconTileButton("gear", "Settings", size=34, icon_px=16)
        self.btn_settings.clicked.connect(lambda: self._open_settings("general"))
        lay.addWidget(self.btn_settings)

        self.profile_chip = QFrame()
        self.profile_chip.setObjectName("profileChip")
        self.profile_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.profile_chip.setFixedHeight(34)
        self.profile_chip.mousePressEvent = lambda _e: self._open_accounts()
        pc_l = QHBoxLayout(self.profile_chip)
        pc_l.setContentsMargins(6, 3, 12, 3)
        pc_l.setSpacing(8)

        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(24, 24)
        self.avatar_lbl.setStyleSheet("border-radius: 5px; background: #1E293B;")
        pc_l.addWidget(self.avatar_lbl)

        self.profile_name_lbl = QLabel("Sign In")
        self.profile_name_lbl.setFont(_make_font(9, 700))
        self.profile_name_lbl.setStyleSheet("color: #F8FAFC; background: transparent;")
        pc_l.addWidget(self.profile_name_lbl)

        self.profile_badge_lbl = QLabel("")
        self.profile_badge_lbl.setFont(_make_font(8, 600))
        self.profile_badge_lbl.setStyleSheet("color: #94A3B8; background: transparent;")
        pc_l.addWidget(self.profile_badge_lbl)
        lay.addWidget(self.profile_chip)

        sep = QFrame()
        sep.setFixedSize(1, 20)
        sep.setStyleSheet("background: rgba(255,255,255,0.12);")
        lay.addWidget(sep)

        self.btn_min = IconTileButton("win_min", "Minimize", size=30, icon_px=14)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max = IconTileButton("win_max", "Maximize / Restore", size=30, icon_px=13)
        self.btn_max.clicked.connect(self._toggle_maximize)
        self.btn_close = IconTileButton("win_close", "Close", size=30, icon_px=14, danger_hover=True)
        self.btn_close.clicked.connect(self.close)
        lay.addWidget(self.btn_min)
        lay.addWidget(self.btn_max)
        lay.addWidget(self.btn_close)
        return bar

    # ------------------------------------------------------------------ A. Home View

    def _build_home_view(self) -> QWidget:
        self.hero_canvas = HeroBackdropCanvas(self.pix_cache)
        is_pro = self._is_premium_user()
        saved_biome = str(self.cfg.data.get("home_biome") or ("plains" if is_pro else "instance_art")).strip().lower()
        if not is_pro:
            saved_biome = "instance_art"
        self.hero_canvas.set_biome(saved_biome, animate=False)

        split = QHBoxLayout(self.hero_canvas)
        split.setContentsMargins(24, 18, 24, 20)
        split.setSpacing(20)

        # ---- LEFT + CENTER STAGE: Biome Picker + Upper Launch Controls + Open Village Courtyard Below ----
        left_stage = QWidget()
        left_stage.setObjectName("homeCenterStage")
        left_stage.setStyleSheet("QWidget#homeCenterStage { background: transparent; }")
        ls_lay = QVBoxLayout(left_stage)
        ls_lay.setContentsMargins(0, 0, 0, 0)
        ls_lay.setSpacing(0)

        # Top-left frosted Village Biome Switcher Pill (strictly fixed height so it NEVER stretches on cover art!)
        biome_bar = QHBoxLayout()
        biome_bar.setContentsMargins(0, 0, 0, 0)
        biome_bar.setSpacing(8)
        self.biome_pill_frame = QFrame()
        self.biome_pill_frame.setObjectName("biomePickerPill")
        self.biome_pill_frame.setFixedHeight(40)
        self.biome_pill_frame.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        bp_l = QHBoxLayout(self.biome_pill_frame)
        bp_l.setContentsMargins(10, 4, 8, 4)
        bp_l.setSpacing(8)

        self.biome_ico_lbl = QLabel()
        self.biome_ico_lbl.setFixedSize(16, 16)
        self.biome_ico_lbl.setPixmap(make_vector_pixmap("globe", self._accent, 15))
        bp_l.addWidget(self.biome_ico_lbl)

        self.biome_tag_lbl = QLabel("BACKDROP")
        self.biome_tag_lbl.setFont(_make_font(7, 800, letter_spacing=1.0))
        bp_l.addWidget(self.biome_tag_lbl)

        self._syncing_biome_cb = False
        self.home_biome_cb = AnimatedDropdown(self._theme)
        self.home_biome_cb.setFixedWidth(214)
        self.home_biome_cb.setFixedHeight(30)
        self._populate_home_biome_options(saved_biome)
        self.home_biome_cb.currentIndexChanged.connect(self._on_home_biome_changed)
        bp_l.addWidget(self.home_biome_cb)
        biome_bar.addWidget(self.biome_pill_frame, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        biome_bar.addStretch(1)
        ls_lay.addLayout(biome_bar)

        # Upper-center Launch Controls (cleanly positioned ABOVE the player standing in the village courtyard!)
        center_stage = QWidget()
        center_stage.setObjectName("homeHeroControls")
        center_stage.setStyleSheet("QWidget#homeHeroControls { background: transparent; }")
        center_stage.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        lay = QVBoxLayout(center_stage)
        lay.setContentsMargins(12, 12, 12, 6)
        lay.setSpacing(0)

        self._hero_top_spacer = QWidget()
        self._hero_top_spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._hero_top_spacer.setFixedHeight(14 if saved_biome != "instance_art" else 76)
        lay.addWidget(self._hero_top_spacer)

        pill_row = QHBoxLayout()
        pill_row.addStretch(1)
        self.hero_pill = QLabel("LowCore Engine  •  Fabric 1.21.4")
        self.hero_pill.setObjectName("heroPill")
        self.hero_pill.setFont(_make_font(9, 700))
        pill_row.addWidget(self.hero_pill)
        pill_row.addStretch(1)
        lay.addLayout(pill_row)

        lay.addSpacing(10)

        self.hero_title = QLabel("1.21.4 Fabric")
        self.hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hero_title.setFont(_make_font(34, 800, letter_spacing=-0.6))
        self.hero_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        lay.addWidget(self.hero_title)

        lay.addSpacing(6)

        self.hero_sub = QLabel("4096 MB RAM  •  0 Mods  •  Safe Multiplayer Mode")
        self.hero_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hero_sub.setFont(_make_font(10, 500))
        self.hero_sub.setStyleSheet("color: #CBD5E1; background: transparent;")
        lay.addWidget(self.hero_sub)

        lay.addSpacing(18)

        cta_row = QHBoxLayout()
        cta_row.setSpacing(10)
        cta_row.addStretch(1)

        self.hero_launch_btn = HeroLaunchButton("Launch")
        self.hero_launch_btn.clicked.connect(self._launch_selected)
        cta_row.addWidget(self.hero_launch_btn)

        self.hero_kill_btn = IconTileButton("stop", "Kill Running Minecraft Process", size=44, icon_px=17, danger_hover=True, frosted=True)
        self.hero_kill_btn.hide()
        self.hero_kill_btn.clicked.connect(self._kill_running_game)
        cta_row.addWidget(self.hero_kill_btn)

        self.hero_opt_btn = IconTileButton("bolt", "1-Click Full FPS Optimizer (Safe Multiplayer Mode)", size=44, icon_px=19, frosted=True)
        self.hero_opt_btn.clicked.connect(self._optimize_selected_instance)
        cta_row.addWidget(self.hero_opt_btn)

        self.hero_cfg_btn = IconTileButton("sliders", "Configure Instance", size=44, icon_px=19, frosted=True)
        self.hero_cfg_btn.clicked.connect(lambda: self._open_instance_detail(self._selected_idx))
        cta_row.addWidget(self.hero_cfg_btn)

        self.hero_import_icon_btn = IconTileButton("import", "Import External Instance", size=44, icon_px=19, frosted=True)
        self.hero_import_icon_btn.clicked.connect(self._open_importer)
        cta_row.addWidget(self.hero_import_icon_btn)

        cta_row.addStretch(1)
        lay.addLayout(cta_row)

        lay.addSpacing(10)
        self.launch_progress_wrap = QWidget()
        self.launch_progress_wrap.setObjectName("launchProgWrap")
        self.launch_progress_wrap.setStyleSheet("QWidget#launchProgWrap { background: transparent; }")
        lp_l = QVBoxLayout(self.launch_progress_wrap)
        lp_l.setContentsMargins(0, 2, 0, 0)
        lp_l.setSpacing(4)
        lp_l.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.launch_status_lbl = QLabel("")
        self.launch_status_lbl.hide()  # Rendered directly inside the classic glowing LowCoreLoadingBar!
        self.launch_bar = LowCoreLoadingBar(self._theme)
        self.launch_bar.setFixedHeight(28)
        self.launch_bar.setFixedWidth(440)
        lp_l.addWidget(self.launch_bar, 0, Qt.AlignmentFlag.AlignHCenter)
        self.launch_progress_wrap.hide()
        lay.addWidget(self.launch_progress_wrap)

        ls_lay.addWidget(center_stage, 0)

        # Open transparent courtyard zone below Launch CTA (ALWAYS visible so layout never stretches on cover art!)
        self._char_spacer = QWidget()
        self._char_spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._char_spacer.setMinimumHeight(140 if saved_biome != "instance_art" else 36)
        ls_lay.addWidget(self._char_spacer, 1)

        # Bottom-left Big Floating Spotify Spinning Vinyl Disc Card right inside the Launch Hero!
        spotify_row = QHBoxLayout()
        spotify_row.setContentsMargins(0, 0, 0, 0)
        spotify_row.setSpacing(0)
        self.spotify_bar = SpotifyNowPlayingBar(self._theme)
        spotify_row.addWidget(self.spotify_bar, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        spotify_row.addStretch(1)
        ls_lay.addLayout(spotify_row)

        split.addWidget(left_stage, 1)

        # ---- RIGHT: Vertical Instances Dock with Same Instance Artwork Card Backgrounds ----
        self.home_inst_dock = QFrame()
        self.home_inst_dock.setObjectName("homeInstancesDock")
        self.home_inst_dock.setFixedWidth(274)
        dock_outer = QVBoxLayout(self.home_inst_dock)
        dock_outer.setContentsMargins(14, 14, 14, 14)
        dock_outer.setSpacing(10)

        dock_hdr = QHBoxLayout()
        dock_hdr.setSpacing(6)
        self.home_dock_title = QLabel("INSTANCES")
        self.home_dock_title.setFont(_make_font(8, 800, letter_spacing=1.2))
        dock_hdr.addWidget(self.home_dock_title)
        dock_hdr.addStretch(1)
        self.home_inst_count = QLabel("0")
        self.home_inst_count.setObjectName("homeCountPill")
        self.home_inst_count.setFont(_make_font(8, 700))
        dock_hdr.addWidget(self.home_inst_count)
        dock_outer.addLayout(dock_hdr)

        dock_actions = QHBoxLayout()
        dock_actions.setSpacing(8)
        self.home_new_btn = QPushButton(" New")
        self.home_new_btn.setObjectName("accentBtn")
        self.home_new_btn.setFixedHeight(32)
        self.home_new_btn.setMinimumWidth(88)
        self.home_new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_new_btn.setIcon(make_vector_icon("plus", _contrast_ink(self._accent), 13))
        self.home_new_btn.clicked.connect(self._create_new_instance)
        dock_actions.addWidget(self.home_new_btn, 1)

        self.home_import_btn = QPushButton(" Import")
        self.home_import_btn.setObjectName("secondaryBtn")
        self.home_import_btn.setFixedHeight(32)
        self.home_import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_import_btn.setIcon(make_vector_icon("import", "#E2E8F0", 13))
        self.home_import_btn.clicked.connect(self._open_importer)
        dock_actions.addWidget(self.home_import_btn, 1)
        dock_outer.addLayout(dock_actions)

        dock_scroll = QScrollArea()
        dock_scroll.setWidgetResizable(True)
        dock_scroll.setFrameShape(QFrame.Shape.NoFrame)
        dock_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        dock_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        dock_scroll.viewport().setAutoFillBackground(False)
        self.home_dock_host = QWidget()
        self.home_dock_host.setObjectName("homeDockHostInner")
        self.home_dock_host.setStyleSheet("QWidget#homeDockHostInner { background: transparent; }")
        self.dock_col = QVBoxLayout(self.home_dock_host)
        self.dock_col.setContentsMargins(0, 2, 4, 2)
        self.dock_col.setSpacing(10)
        dock_scroll.setWidget(self.home_dock_host)
        dock_outer.addWidget(dock_scroll, 1)

        split.addWidget(self.home_inst_dock)
        self.hero_canvas.set_overlay_widgets(
            (self.home_inst_dock, 6),
            (self.spotify_bar, 4),
            (self.biome_pill_frame, 4),
        )

        return self.hero_canvas

    def _biome_display_label(self, key: str, fallback: str) -> str:
        kmap = {
            "instance_art": "ui_instance_cover_art",
            "plains": "ui_biome_plains",
            "snowy": "ui_biome_snowy",
            "desert": "ui_biome_desert",
            "taiga": "ui_biome_taiga",
            "savanna": "ui_biome_savanna",
            "cherry": "ui_biome_cherry",
        }
        return self._tr(kmap.get(key, ""), fallback)

    def _populate_home_biome_options(self, selected_key: str) -> None:
        is_pro = self._is_premium_user()
        self._syncing_biome_cb = True
        try:
            self.home_biome_cb.clear()
            prem_lbl = self._tr("nav_experimental", "Premium")
            if is_pro:
                for lbl, key in BIOME_OPTIONS:
                    self.home_biome_cb.addItem(self._biome_display_label(key, lbl), key)
                target = selected_key
            else:
                self.home_biome_cb.addItem(self._biome_display_label("instance_art", "Instance Cover Art"), "instance_art")
                for lbl, key in BIOME_OPTIONS:
                    if key != "instance_art":
                        dlbl = self._biome_display_label(key, lbl)
                        self.home_biome_cb.addItem(f"{dlbl}  ★ {prem_lbl}", key)
                target = "instance_art"
            bi = self.home_biome_cb.findData(target)
            self.home_biome_cb.setCurrentIndex(bi if bi >= 0 else 0)
        finally:
            self._syncing_biome_cb = False

    def _sync_home_biome_for_tier(self) -> None:
        """Enforces 3D Village backdrops as Premium-only and unlocks them immediately when Premium is redeemed."""
        if not hasattr(self, "home_biome_cb"):
            return
        is_pro = self._is_premium_user()
        saved = str(self.cfg.data.get("home_biome") or ("plains" if is_pro else "instance_art")).strip().lower()
        eff = saved if is_pro else "instance_art"
        self._populate_home_biome_options(eff)
        is_village = (eff != "instance_art")
        self._char_spacer.setMinimumHeight(140 if is_village else 36)
        if hasattr(self, "_hero_top_spacer"):
            self._hero_top_spacer.setFixedHeight(14 if is_village else 76)
        self.hero_canvas.set_biome(eff, animate=False)
        if is_pro and is_village:
            self._hydrate_home_character_from_cache()

    def _on_home_biome_changed(self, _idx: int = 0) -> None:
        if getattr(self, "_syncing_biome_cb", False):
            return
        key = str(self.home_biome_cb.currentData() or "instance_art")
        if key != "instance_art" and not self._is_premium_user():
            # 3D Minecraft Village backdrops are strictly Premium-only
            self._syncing_biome_cb = True
            try:
                ci = self.home_biome_cb.findData("instance_art")
                self.home_biome_cb.setCurrentIndex(ci if ci >= 0 else 0)
            finally:
                self._syncing_biome_cb = False
            self.modal.show_message(
                title="3D Village Backdrops — LowCore Premium",
                body=(
                    "Interactive 3D Minecraft Village backdrops (Plains, Snowy, Desert, Taiga, Savanna, "
                    "and Cherry Grove) with your live standing 3D character are exclusive to LowCore Premium.\n\n"
                    "Free users get crisp official Instance Cover Art. Unlock LowCore Premium in the "
                    "Premium & Donations tab to enable all 3D villages!"
                ),
                icon_kind="crown",
                tone="accent",
                width=500,
                buttons=[
                    ("Stay on Cover Art", "secondary", lambda: None),
                    ("View Premium", "primary", lambda: self._switch_tab(6)),
                ],
            )
            return
        self.cfg.data["home_biome"] = key
        _cfg_save(self.cfg)
        is_village = (key != "instance_art")
        # Keep _char_spacer visible with stretch=1 so biome pill NEVER stretches when switching to Instance Cover Art!
        self._char_spacer.setMinimumHeight(140 if is_village else 36)
        if hasattr(self, "_hero_top_spacer"):
            self._hero_top_spacer.setFixedHeight(14 if is_village else 76)
        self.hero_canvas.set_biome(key, animate=True)
        if is_village:
            self._hydrate_home_character_from_cache()

    def _on_character_visual_changed(self, skin: Any, cape: Any, variant: str) -> None:
        self.hero_canvas.set_character_visuals(
            skin if isinstance(skin, QImage) else None,
            cape if isinstance(cape, QImage) else None,
            variant or "classic",
        )

    def _on_cosmetics_changed(self, cosmetic_3d: Any, color_argb: Any, elytra_sync: Any) -> None:
        if self._is_premium_user():
            self.hero_canvas.set_pro_cosmetics(
                str(cosmetic_3d or "None"),
                int(color_argb or 0xFFF59E0B) & 0xFFFFFFFF,
                bool(elytra_sync),
            )
        else:
            self.hero_canvas.set_pro_cosmetics("None", 0xFFF59E0B, False)

    def _on_wardrobe_skin_changed(self) -> None:
        self._refresh_profile_chip()
        if self.settings_page is not None:
            self.settings_page._refresh_accounts_ui(force=True)

    # ------------------------------------------------------------------ B. Instances View

    def _build_instances_view(self) -> QWidget:
        page = QWidget()
        page.setObjectName("pageBg")
        root = QVBoxLayout(page)
        root.setContentsMargins(28, 12, 28, 14)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.inst_back_btn = QPushButton(" Back to Home")
        self.inst_back_btn.setObjectName("ghostBtn")
        self.inst_back_btn.setFixedHeight(34)
        self.inst_back_btn.setIcon(make_vector_icon("back", "#94A3B8", 14))
        self.inst_back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.inst_back_btn.clicked.connect(lambda: self._switch_tab(0))
        top.addWidget(self.inst_back_btn)
        top.addStretch()

        self.inst_imp_btn = QPushButton(" Import")
        self.inst_imp_btn.setObjectName("secondaryBtn")
        self.inst_imp_btn.setFixedHeight(34)
        self.inst_imp_btn.setIcon(make_vector_icon("import", "#E2E8F0", 14))
        self.inst_imp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.inst_imp_btn.clicked.connect(self._open_importer)
        top.addWidget(self.inst_imp_btn)

        self.new_inst_btn = QPushButton(" New Instance")
        self.new_inst_btn.setObjectName("accentBtn")
        self.new_inst_btn.setFixedHeight(34)
        self.new_inst_btn.setMinimumWidth(134)
        self.new_inst_btn.setIcon(make_vector_icon("plus", _contrast_ink(self._accent), 14))
        self.new_inst_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_inst_btn.clicked.connect(self._create_new_instance)
        top.addWidget(self.new_inst_btn)
        root.addLayout(top)

        self.inst_hdr = QLabel("Instances")
        self.inst_hdr.setFont(_make_font(20, 800))
        self.inst_hdr.setStyleSheet(f"color: {self._theme.get('text', '#F8FAFC')}; background: transparent;")
        root.addWidget(self.inst_hdr)

        split = QHBoxLayout()
        split.setSpacing(18)

        scroll = QScrollArea()
        scroll.setObjectName("instGridScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea#instGridScroll { background: transparent; border: none; }")
        self.inst_grid_host = QWidget()
        self.inst_grid_host.setObjectName("instGridHost")
        self.inst_grid_host.setStyleSheet("QWidget#instGridHost { background: transparent; }")
        self.inst_grid = QGridLayout(self.inst_grid_host)
        self.inst_grid.setContentsMargins(0, 0, 8, 0)
        self.inst_grid.setSpacing(14)
        scroll.setWidget(self.inst_grid_host)
        split.addWidget(scroll, 7)

        inspector = QFrame()
        inspector.setObjectName("glassCard")
        inspector.setFixedWidth(388)
        ins_outer = QVBoxLayout(inspector)
        ins_outer.setContentsMargins(12, 9, 12, 9)
        ins_outer.setSpacing(4)

        self.insp_banner = ArtworkBannerPreview(
            self.pix_cache,
            clickable=True,
            flexible=True,
            min_h=112,
            max_h=196,
        )
        self.insp_banner.clicked.connect(lambda: self._pick_instance_cover_image(self._selected_idx))
        ins_outer.addWidget(self.insp_banner, 2)

        img_row = QHBoxLayout()
        img_row.setSpacing(6)
        self.insp_set_img_btn = QPushButton(" Custom Image")
        self.insp_set_img_btn.setObjectName("secondaryBtn")
        self.insp_set_img_btn.setIcon(make_vector_icon("image", "#E2E8F0", 13))
        self.insp_set_img_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insp_set_img_btn.setFixedHeight(24)
        self.insp_set_img_btn.clicked.connect(lambda: self._pick_instance_cover_image(self._selected_idx))
        img_row.addWidget(self.insp_set_img_btn, 1)

        self.insp_reset_img_btn = QPushButton("Reset Art")
        self.insp_reset_img_btn.setObjectName("secondaryBtn")
        self.insp_reset_img_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insp_reset_img_btn.setFixedHeight(24)
        self.insp_reset_img_btn.clicked.connect(lambda: self._reset_instance_cover_image(self._selected_idx))
        self.insp_reset_img_btn.hide()
        img_row.addWidget(self.insp_reset_img_btn)
        ins_outer.addLayout(img_row)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.insp_title = QLabel("Instance Name")
        self.insp_title.setFont(_make_font(13, 800))
        self.insp_title.setStyleSheet("color: #F8FAFC; background: transparent;")
        title_row.addWidget(self.insp_title, 1)

        self.insp_ver_pill = QLabel("1.21.4 · Fabric")
        self.insp_ver_pill.setObjectName("subCard")
        self.insp_ver_pill.setFont(_make_font(8, 700))
        self.insp_ver_pill.setStyleSheet("color: #F8FAFC; padding: 2px 8px; border-radius: 7px;")
        title_row.addWidget(self.insp_ver_pill)
        ins_outer.addLayout(title_row)

        self.insp_tags_row = QHBoxLayout()
        self.insp_tags_row.setSpacing(6)
        self._insp_tag_labels = []
        for _t_i in range(3):
            tlbl = QLabel("")
            tlbl.setFont(_make_font(8, 700))
            self._insp_tag_labels.append(tlbl)
            self.insp_tags_row.addWidget(tlbl)
        self.insp_tags_row.addStretch()
        ins_outer.addLayout(self.insp_tags_row)

        self.insp_desc = QLabel(
            "Isolated profile tuned for low-end PCs with fast startup, Safe Multiplayer optimization, and clean memory limits."
        )
        self.insp_desc.setWordWrap(True)
        self.insp_desc.setFont(_make_font(8, 500))
        self.insp_desc.setStyleSheet("color: #94A3B8; background: transparent;")
        ins_outer.addWidget(self.insp_desc)

        spec_frame = QFrame()
        spec_frame.setObjectName("subCard")
        sf_l = QHBoxLayout(spec_frame)
        sf_l.setContentsMargins(10, 4, 10, 4)
        self.insp_ram_lbl = QLabel("4096 MB")
        self.insp_java_lbl = QLabel("Java 21")
        self.insp_mods_lbl = QLabel("0 Mods")
        for lbl in (self.insp_ram_lbl, self.insp_java_lbl, self.insp_mods_lbl):
            lbl.setFont(_make_font(8, 700))
            lbl.setStyleSheet("color: #E2E8F0; background: transparent;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sf_l.addWidget(lbl)
        ins_outer.addWidget(spec_frame)

        tool_row = QHBoxLayout()
        tool_row.setSpacing(6)
        self.insp_opt_btn = QPushButton(" Optimize FPS")
        self.insp_opt_btn.setObjectName("secondaryBtn")
        self.insp_opt_btn.setIcon(make_vector_icon("bolt", "#E2E8F0", 13))
        self.insp_opt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insp_opt_btn.setFixedHeight(26)
        self.insp_opt_btn.clicked.connect(self._optimize_selected_instance)
        self.insp_edit_btn = QPushButton("Edit")
        self.insp_edit_btn.setObjectName("secondaryBtn")
        self.insp_edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insp_edit_btn.setFixedHeight(26)
        self.insp_edit_btn.clicked.connect(self._edit_selected_instance)
        tool_row.addWidget(self.insp_opt_btn, 1)
        tool_row.addWidget(self.insp_edit_btn)
        ins_outer.addLayout(tool_row)

        self.insp_info_hdr = QLabel("INSTANCE INFO")
        self.insp_info_hdr.setFont(_make_font(7, 800))
        self.insp_info_hdr.setStyleSheet("color: #94A3B8; letter-spacing: 0.6px; background: transparent;")
        ins_outer.addWidget(self.insp_info_hdr)

        info_card = QFrame()
        info_card.setObjectName("subCard")
        info_g = QGridLayout(info_card)
        info_g.setContentsMargins(10, 5, 10, 5)
        info_g.setHorizontalSpacing(8)
        info_g.setVerticalSpacing(2)
        self._insp_info_keys: List[Tuple[QLabel, str, str]] = []
        self._insp_info_vals: Dict[str, QLabel] = {}

        # Row 0: Playtime & Sessions compact pair; Row 1: Content; Row 2: Directory
        pair_specs = [
            ("playtime", "ui_playtime", "Playtime", "0m", 0),
            ("sessions", "ui_sessions", "Sessions", "0 runs", 2),
        ]
        for k, ikey, ititle, dval, col0 in pair_specs:
            kl = QLabel(ititle)
            kl.setFont(_make_font(8, 600))
            kl.setStyleSheet("color: #94A3B8; background: transparent;")
            vl = QLabel(dval)
            vl.setFont(_make_font(8, 700))
            vl.setStyleSheet("color: #F8FAFC; background: transparent;")
            vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            info_g.addWidget(kl, 0, col0)
            info_g.addWidget(vl, 0, col0 + 1)
            self._insp_info_keys.append((kl, ikey, ititle))
            self._insp_info_vals[k] = vl

        for r_idx, (k, ikey, ititle, dval) in enumerate([
            ("content", "ui_content", "Content", "0 Worlds · 0 Packs"),
            ("folder", "ui_directory", "Directory", "instances/..."),
        ], start=1):
            kl = QLabel(ititle)
            kl.setFont(_make_font(8, 600))
            kl.setStyleSheet("color: #94A3B8; background: transparent;")
            vl = QLabel(dval)
            vl.setFont(_make_font(8, 700))
            vl.setStyleSheet("color: #F8FAFC; background: transparent;")
            vl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            info_g.addWidget(kl, r_idx, 0)
            info_g.addWidget(vl, r_idx, 1, 1, 3)
            self._insp_info_keys.append((kl, ikey, ititle))
            self._insp_info_vals[k] = vl
        info_g.setColumnStretch(1, 1)
        info_g.setColumnStretch(3, 1)
        ins_outer.addWidget(info_card)

        self.insp_folders_hdr = QLabel("QUICK FOLDERS")
        self.insp_folders_hdr.setFont(_make_font(7, 800))
        self.insp_folders_hdr.setStyleSheet("color: #94A3B8; letter-spacing: 0.6px; background: transparent;")
        ins_outer.addWidget(self.insp_folders_hdr)

        folders_grid = QGridLayout()
        folders_grid.setContentsMargins(0, 0, 0, 0)
        folders_grid.setSpacing(4)
        self._insp_folder_btns: List[Tuple[QPushButton, str, str, str]] = []
        folder_specs = [
            ("ui_folder_instance", "Instance Folder", "", "folder", "Open root folder for this instance"),
            ("ui_folder_mods", "Mods", "mods", "modhub", "Open this instance's mods folder"),
            ("ui_folder_worlds", "Worlds (Saves)", "saves", "globe", "Open singleplayer worlds & saves folder"),
            ("ui_folder_rpacks", "Resource Packs", "resourcepacks", "cards", "Open resourcepacks folder"),
            ("ui_folder_shaders", "Shader Packs", "shaderpacks", "sparkles", "Open shaderpacks folder"),
            ("ui_folder_screens", "Screenshots", "screenshots", "image", "Open screenshots folder"),
            ("ui_folder_config", "Config", "config", "sliders", "Open mod config folder"),
            ("ui_folder_logs", "Logs", "logs", "terminal", "Open Minecraft logs folder"),
        ]
        for f_idx, (ikey, flbl, fsub, fico, ftip) in enumerate(folder_specs):
            fb = QPushButton(" " + flbl)
            fb.setObjectName("folderBtn")
            fb.setIcon(make_vector_icon(fico, "#E2E8F0", 12))
            fb.setCursor(Qt.CursorShape.PointingHandCursor)
            fb.setFixedHeight(24)
            fb.setToolTip(ftip)
            fb.clicked.connect(lambda _=False, s=fsub: self._open_selected_instance_folder(s))
            folders_grid.addWidget(fb, f_idx // 2, f_idx % 2)
            self._insp_folder_btns.append((fb, fico, ikey, flbl))
        ins_outer.addLayout(folders_grid)

        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 2, 0, 0)
        act_row.setSpacing(8)
        self.insp_launch_btn = HeroLaunchButton("Launch")
        self.insp_launch_btn.setFixedHeight(35)
        self.insp_launch_btn.setMinimumWidth(130)
        self.insp_launch_btn.clicked.connect(self._launch_selected)

        self.insp_cfg_btn = QPushButton("Configure →")
        self.insp_cfg_btn.setObjectName("secondaryBtn")
        self.insp_cfg_btn.setFixedHeight(35)
        self.insp_cfg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.insp_cfg_btn.clicked.connect(lambda: self._open_instance_detail(self._selected_idx))

        act_row.addWidget(self.insp_launch_btn, 1)
        act_row.addWidget(self.insp_cfg_btn, 1)
        ins_outer.addLayout(act_row)

        split.addWidget(inspector, 3)
        root.addLayout(split, 1)
        return page

    # ------------------------------------------------------------------ C. Mod Hub View

    def _build_modhub_view(self) -> QWidget:
        page = QWidget()
        page.setObjectName("pageBg")
        root = QVBoxLayout(page)
        root.setContentsMargins(32, 18, 32, 22)
        root.setSpacing(14)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)

        title = QLabel("Mod Hub")
        title.setFont(_make_font(20, 800))
        title.setStyleSheet("color: #F8FAFC;")
        self.modhub_title_lbl = title
        ctrl.addWidget(title)

        # Independent Mod Hub Instance Switcher (NEVER alters the Home / Play menu's selected instance!)
        self._syncing_mod_inst_cb = False
        self.mod_inst_wrap = QFrame()
        self.mod_inst_wrap.setObjectName("biomePickerPill")
        self.mod_inst_wrap.setFixedHeight(36)
        miw_l = QHBoxLayout(self.mod_inst_wrap)
        miw_l.setContentsMargins(10, 3, 6, 3)
        miw_l.setSpacing(6)
        self.mod_inst_tag = QLabel("INSTANCE")
        self.mod_inst_tag.setFont(_make_font(7, 800, letter_spacing=0.9))
        self.mod_inst_tag.setStyleSheet("color: #94A3B8; background: transparent;")
        miw_l.addWidget(self.mod_inst_tag)

        self.mod_inst_cb = AnimatedDropdown(self._theme)
        self.mod_inst_cb.setFixedWidth(212)
        self.mod_inst_cb.setFixedHeight(28)
        self.mod_inst_cb.setToolTip(
            "Check installed mods & install into this instance without changing your Play menu instance"
        )
        self.mod_inst_cb.currentIndexChanged.connect(self._on_modhub_instance_changed)
        miw_l.addWidget(self.mod_inst_cb)
        ctrl.addWidget(self.mod_inst_wrap)

        # Content type selector (Mods / Shaders / Resource Packs)
        self._type_btns: Dict[str, QPushButton] = {}
        for ptype, label in (("mod", "Mods"), ("shader", "Shaders"), ("resourcepack", "Packs")):
            b = QPushButton(label)
            b.setObjectName("segBtnActive" if ptype == self._mod_type else "segBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, pt=ptype: self._set_mod_type(pt))
            self._type_btns[ptype] = b
            ctrl.addWidget(b)

        ctrl.addStretch()

        self.mod_search_in = QLineEdit()
        self.mod_search_in.setPlaceholderText("Search optimization, PvP, shaders...")
        self.mod_search_in.setFixedWidth(230)
        self.mod_search_in.returnPressed.connect(lambda: self._fetch_mods(reset=True))
        ctrl.addWidget(self.mod_search_in)

        btn_go = IconTileButton("search", "Search Modrinth", size=34, icon_px=16)
        btn_go.clicked.connect(lambda: self._fetch_mods(reset=True))
        self.btn_mod_search = btn_go
        ctrl.addWidget(btn_go)

        self.btn_src_modrinth = QPushButton("Modrinth")
        self.btn_src_modrinth.setObjectName("segBtnActive")
        self.btn_src_modrinth.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_src_modrinth.clicked.connect(lambda: self._set_mod_source("Modrinth"))

        self.btn_src_cf = QPushButton("CurseForge")
        self.btn_src_cf.setObjectName("segBtn")
        self.btn_src_cf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_src_cf.clicked.connect(lambda: self._set_mod_source("CurseForge"))
        ctrl.addWidget(self.btn_src_modrinth)
        ctrl.addWidget(self.btn_src_cf)

        self.btn_view_grid = IconTileButton("cards", "Grid View", size=34, icon_px=15)
        self.btn_view_grid.clicked.connect(lambda: self._set_mod_view("grid"))
        self.btn_view_list = IconTileButton("list", "List View", size=34, icon_px=15)
        self.btn_view_list.clicked.connect(lambda: self._set_mod_view("list"))
        ctrl.addWidget(self.btn_view_grid)
        ctrl.addWidget(self.btn_view_list)
        root.addLayout(ctrl)

        body = QHBoxLayout()
        body.setSpacing(18)

        cat_box = QFrame()
        cat_box.setObjectName("glassCard")
        cat_box.setFixedWidth(182)
        cat_l = QVBoxLayout(cat_box)
        cat_l.setContentsMargins(10, 12, 10, 12)
        cat_l.setSpacing(4)

        cat_hdr = QLabel("CATEGORIES")
        cat_hdr.setFont(_make_font(8, 700, letter_spacing=1.2))
        cat_hdr.setStyleSheet("color: #64748B; padding: 4px 8px;")
        self.modhub_cat_hdr = cat_hdr
        cat_l.addWidget(cat_hdr)

        self._cat_buttons: Dict[str, QPushButton] = {}
        for cat in ("All", "Optimization", "Library", "PvP", "Visuals", "Utility", "World Gen"):
            b = QPushButton(cat)
            b.setObjectName("catBtnActive" if cat == self._mod_category else "catBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _chk=False, c=cat: self._select_mod_category(c))
            self._cat_buttons[cat] = b
            cat_l.addWidget(b)
        cat_l.addStretch()
        body.addWidget(cat_box)

        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        self.mod_status_lbl = QLabel("Loading curated Modrinth catalog...")
        self.mod_status_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        right_col.addWidget(self.mod_status_lbl)

        self.mod_scroll = QScrollArea()
        self.mod_scroll.setObjectName("modHubScroll")
        self.mod_scroll.setWidgetResizable(True)
        self.mod_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.mod_scroll.setStyleSheet("QScrollArea#modHubScroll { background: transparent; border: none; }")
        self.mod_grid_host = QWidget()
        self.mod_grid_host.setObjectName("modHubGridHost")
        self.mod_grid_host.setStyleSheet("QWidget#modHubGridHost { background: transparent; }")
        self.mod_grid = QGridLayout(self.mod_grid_host)
        self.mod_grid.setContentsMargins(0, 0, 8, 12)
        self.mod_grid.setSpacing(12)
        self.mod_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.mod_scroll.setWidget(self.mod_grid_host)
        right_col.addWidget(self.mod_scroll, 1)

        load_row = QHBoxLayout()
        load_row.addStretch()
        self.btn_load_more = QPushButton("Load More")
        self.btn_load_more.setObjectName("secondaryBtn")
        self.btn_load_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_load_more.clicked.connect(lambda: self._fetch_mods(reset=False))
        self.btn_load_more.hide()
        load_row.addWidget(self.btn_load_more)
        load_row.addStretch()
        right_col.addLayout(load_row)

        body.addLayout(right_col, 1)
        root.addLayout(body, 1)
        return page

    # ------------------------------------------------------------------ D. Instance Detail & Analytics View

    def _build_detail_view(self) -> QWidget:
        page = QWidget()
        page.setObjectName("pageBg")
        root = QVBoxLayout(page)
        root.setContentsMargins(32, 16, 32, 22)
        root.setSpacing(14)

        top = QHBoxLayout()
        back_btn = QPushButton(" Back")
        back_btn.setObjectName("ghostBtn")
        back_btn.setIcon(make_vector_icon("back", "#94A3B8", 14))
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.clicked.connect(lambda: self._switch_tab(1))
        self.det_back_btn = back_btn
        top.addWidget(back_btn)
        top.addStretch()
        root.addLayout(top)

        head = QHBoxLayout()
        head.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        self.det_title = QLabel("1.21.4 Fabric")
        self.det_title.setFont(_make_font(22, 800))
        self.det_title.setStyleSheet("color: #F8FAFC;")
        self.det_sub = QLabel("Play history, installed mods, and isolated settings")
        self.det_sub.setFont(_make_font(10, 500))
        self.det_sub.setStyleSheet("color: #94A3B8;")
        title_col.addWidget(self.det_title)
        title_col.addWidget(self.det_sub)
        head.addLayout(title_col, 1)

        self.det_opt_btn = IconTileButton("bolt", "1-Click Full FPS Optimizer", size=40, icon_px=18)
        self.det_opt_btn.clicked.connect(self._optimize_selected_instance)
        head.addWidget(self.det_opt_btn)

        self.det_folder_btn = IconTileButton("folder", "Open Instance Folder", size=40, icon_px=18)
        self.det_folder_btn.clicked.connect(self._open_detail_folder)
        head.addWidget(self.det_folder_btn)

        self.det_launch_btn = HeroLaunchButton("Launch")
        self.det_launch_btn.setFixedHeight(40)
        self.det_launch_btn.setMinimumWidth(136)
        self.det_launch_btn.clicked.connect(self._launch_selected)
        head.addWidget(self.det_launch_btn)
        root.addLayout(head)

        sub_bar = QFrame()
        sub_bar.setObjectName("subCard")
        sb_l = QHBoxLayout(sub_bar)
        sb_l.setContentsMargins(8, 4, 8, 4)
        sb_l.setSpacing(4)
        self.detail_sub_tabs: List[SmoothNavTab] = []
        for idx, name in enumerate(("Overview", "Mods", "Shaders", "Resource Packs", "Logs", "Settings")):
            t = SmoothNavTab(name, self._accent)
            t.setFixedHeight(34)
            t.clicked.connect(lambda _c=False, i=idx: self._switch_detail_subtab(i))
            self.detail_sub_tabs.append(t)
            sb_l.addWidget(t)
        sb_l.addStretch()
        root.addWidget(sub_bar)

        self.detail_stack = QStackedWidget()
        self.detail_stack.addWidget(self._build_overview_subtab())
        self.detail_stack.addWidget(self._build_folder_list_subtab("mods"))
        self.detail_stack.addWidget(self._build_folder_list_subtab("shaderpacks"))
        self.detail_stack.addWidget(self._build_folder_list_subtab("resourcepacks"))
        self.detail_stack.addWidget(self._build_logs_subtab())
        self.detail_stack.addWidget(self._build_inst_settings_subtab())
        root.addWidget(self.detail_stack, 1)

        self._switch_detail_subtab(0)
        return page

    def _build_overview_subtab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(14)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_values: Dict[str, QLabel] = {}
        self._kpi_title_labels: Dict[str, QLabel] = {}
        specs = [
            ("playtime", "Total Playtime", "clock"),
            ("sessions", "Sessions", "play"),
            ("avg", "Avg / Session", "bolt"),
            ("days", "Active Days", "calendar"),
            ("servers", "Servers Joined", "globe"),
        ]
        for key, label, icon_kind in specs:
            card = QFrame()
            card.setObjectName("glassCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(8)
            top_r = QHBoxLayout()
            top_r.setSpacing(6)
            ic = QLabel()
            ic.setPixmap(make_vector_pixmap(icon_kind, "#94A3B8", 14))
            lbl = QLabel(label)
            lbl.setFont(_make_font(9, 600))
            lbl.setStyleSheet("color: #94A3B8;")
            self._kpi_title_labels[key] = lbl
            top_r.addWidget(ic)
            top_r.addWidget(lbl)
            top_r.addStretch()
            cl.addLayout(top_r)

            val = QLabel("0m")
            val.setFont(_make_font(18, 800))
            val.setStyleSheet("color: #F8FAFC;")
            self._kpi_values[key] = val
            cl.addWidget(val)
            kpi_row.addWidget(card, 1)
        lay.addLayout(kpi_row)

        charts = QHBoxLayout()
        charts.setSpacing(14)

        c_left = QFrame()
        c_left.setObjectName("glassCard")
        cl_l = QVBoxLayout(c_left)
        cl_l.setContentsMargins(18, 16, 18, 14)
        cl_l.setSpacing(10)
        lh = QHBoxLayout()
        lt = QLabel("Activity by Day / Hour")
        lt.setFont(_make_font(12, 700))
        lt.setStyleSheet("color: #F8FAFC;")
        self.det_act_title = lt
        lh.addWidget(lt)
        lh.addStretch()
        self.btn_act_day = QPushButton("Day")
        self.btn_act_day.setObjectName("segBtnActive")
        self.btn_act_day.clicked.connect(lambda: self._set_activity_mode("Day"))
        self.btn_act_hr = QPushButton("Hour")
        self.btn_act_hr.setObjectName("segBtn")
        self.btn_act_hr.clicked.connect(lambda: self._set_activity_mode("Hour"))
        lh.addWidget(self.btn_act_day)
        lh.addWidget(self.btn_act_hr)
        cl_l.addLayout(lh)
        self.chart_activity = MiniBarChart(self._accent, self._companion)
        cl_l.addWidget(self.chart_activity, 1)
        charts.addWidget(c_left, 1)

        c_right = QFrame()
        c_right.setObjectName("glassCard")
        cr_l = QVBoxLayout(c_right)
        cr_l.setContentsMargins(18, 16, 18, 14)
        cr_l.setSpacing(10)
        rh = QHBoxLayout()
        rt = QLabel("Playtime Trend")
        rt.setFont(_make_font(12, 700))
        rt.setStyleSheet("color: #F8FAFC;")
        self.det_trend_title = rt
        rh.addWidget(rt)
        rh.addStretch()
        self._range_btns: Dict[str, QPushButton] = {}
        for rng in ("2W", "1M", "3M"):
            b = QPushButton(rng)
            b.setObjectName("segBtnActive" if rng == self._trend_range else "segBtn")
            b.clicked.connect(lambda _c=False, r=rng: self._set_trend_range(r))
            self._range_btns[rng] = b
            rh.addWidget(b)
        cr_l.addLayout(rh)
        self.chart_trend = MiniBarChart(self._accent, self._companion)
        cr_l.addWidget(self.chart_trend, 1)
        charts.addWidget(c_right, 1)

        lay.addLayout(charts, 1)
        return w

    def _build_folder_list_subtab(self, folder_name: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(10)

        top = QHBoxLayout()
        info = QLabel(f"Installed files in /{folder_name}")
        info.setStyleSheet("color: #94A3B8; font-size: 12px;")
        if not hasattr(self, "_folder_info_labels"):
            self._folder_info_labels: Dict[str, QLabel] = {}
        self._folder_info_labels[folder_name] = info
        top.addWidget(info)
        top.addStretch()

        if folder_name == "mods":
            btn_scan = QPushButton(" Clean Risky Mods")
            btn_scan.setObjectName("secondaryBtn")
            btn_scan.setIcon(make_vector_icon("shield", "#FBBF24", 14))
            btn_scan.clicked.connect(self._scan_and_clean_risky_mods)
            self.det_btn_scan = btn_scan
            top.addWidget(btn_scan)

            btn_add = QPushButton(" Browse Mod Hub")
            btn_add.setObjectName("accentBtn")
            btn_add.setIcon(make_vector_icon("plus", _contrast_ink(self._accent), 14))
            btn_add.clicked.connect(lambda: self._switch_tab(2))
            self.det_btn_browse = btn_add
            top.addWidget(btn_add)

        btn_open = QPushButton(" Open Folder")
        btn_open.setObjectName("secondaryBtn")
        btn_open.setIcon(make_vector_icon("folder", "#E2E8F0", 14))
        btn_open.clicked.connect(lambda: self._open_detail_folder(folder_name))
        if not hasattr(self, "_folder_open_btns"):
            self._folder_open_btns: Dict[str, QPushButton] = {}
        self._folder_open_btns[folder_name] = btn_open
        top.addWidget(btn_open)
        lay.addLayout(top)

        scroll = QScrollArea()
        scroll.setObjectName(f"detFolderScroll_{folder_name}")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(f"QScrollArea#detFolderScroll_{folder_name} {{ background: transparent; border: none; }}")
        host = QWidget()
        host.setObjectName(f"detFolderHost_{folder_name}")
        host.setStyleSheet(f"QWidget#detFolderHost_{folder_name} {{ background: transparent; }}")
        v = QVBoxLayout(host)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(8)
        scroll.setWidget(host)
        lay.addWidget(scroll, 1)

        if not hasattr(self, "_folder_lists"):
            self._folder_lists: Dict[str, QVBoxLayout] = {}
        self._folder_lists[folder_name] = v
        return w

    def _build_logs_subtab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        bar.addStretch()
        btn_copy = QPushButton("Copy Log")
        btn_copy.setObjectName("secondaryBtn")
        btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(self.logs_view.toPlainText()))
        self.det_btn_copy = btn_copy
        btn_save = QPushButton("Save Log...")
        btn_save.setObjectName("secondaryBtn")
        btn_save.clicked.connect(self._save_logs_file)
        self.det_btn_save = btn_save
        bar.addWidget(btn_copy)
        bar.addWidget(btn_save)
        lay.addLayout(bar)

        self.logs_view = QPlainTextEdit()
        self.logs_view.setReadOnly(True)
        self.logs_view.setMaximumBlockCount(500)
        self.logs_view.setPlaceholderText("Launch this instance to stream live game logs here...")
        self.logs_view.setStyleSheet(
            "background: #0D121C; border: 1px solid #1F2937; border-radius: 10px; "
            "color: #CBD5E1; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px; padding: 10px;"
        )
        lay.addWidget(self.logs_view, 1)
        return w

    def _build_inst_settings_subtab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("detSettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea#detSettingsScroll { background: transparent; border: none; }")

        w = QWidget()
        w.setObjectName("detSettingsHost")
        w.setStyleSheet("QWidget#detSettingsHost { background: transparent; }")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 6, 12)
        lay.setSpacing(14)

        # Card 1: Instance RAM Override (AnimatedDropdown Presets) & Profile Actions
        card = QFrame()
        card.setObjectName("glassCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(12)

        self.inst_ram_lbl = QLabel("Instance Memory Allocation (RAM Override)")
        self.inst_ram_lbl.setFont(_make_font(11, 700))
        cl.addWidget(self.inst_ram_lbl)

        ram_row = QHBoxLayout()
        ram_row.setSpacing(10)
        self.inst_ram_cb = AnimatedDropdown(self._theme)
        self.inst_ram_cb.addItem("Use Global Launcher Default", 0)
        for label, mb in RAM_PRESETS:
            if mb > 0:
                self.inst_ram_cb.addItem(label, mb)
        self.inst_ram_cb.setMinimumWidth(300)
        ram_row.addWidget(self.inst_ram_cb, 1)

        btn_save_ram = QPushButton("Save Instance RAM")
        btn_save_ram.setObjectName("accentBtn")
        btn_save_ram.setFixedHeight(36)
        btn_save_ram.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save_ram.clicked.connect(self._save_instance_ram)
        self.det_btn_save_ram = btn_save_ram
        ram_row.addWidget(btn_save_ram)
        cl.addLayout(ram_row)

        jvm_hdr = QHBoxLayout()
        jvm_hdr.setSpacing(8)
        self.inst_jvm_lbl = QLabel("Java (JVM) Arguments Override")
        self.inst_jvm_lbl.setFont(_make_font(10, 700))
        jvm_hdr.addWidget(self.inst_jvm_lbl)
        jvm_hdr.addStretch(1)
        btn_clear_inst_jvm = QPushButton("Clear")
        btn_clear_inst_jvm.setObjectName("ghostBtn")
        btn_clear_inst_jvm.setFixedHeight(26)
        btn_clear_inst_jvm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_inst_jvm.clicked.connect(lambda: self.inst_jvm_in.clear())
        self.det_btn_clear_jvm = btn_clear_inst_jvm
        jvm_hdr.addWidget(btn_clear_inst_jvm)
        btn_save_jvm = QPushButton("Save Java Args")
        btn_save_jvm.setObjectName("accentBtn")
        btn_save_jvm.setFixedHeight(28)
        btn_save_jvm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save_jvm.clicked.connect(self._save_instance_jvm_args)
        self.det_btn_save_jvm = btn_save_jvm
        jvm_hdr.addWidget(btn_save_jvm)
        cl.addLayout(jvm_hdr)

        self.inst_jvm_in = QPlainTextEdit()
        self.inst_jvm_in.setPlaceholderText(
            "Optional per-instance Java flags (e.g. -Xms512M -Xmx2G -XX:+UseG1GC ...) — leave blank to use Global Settings"
        )
        _inst_jvm_font = QFont()
        _inst_jvm_font.setFamilies(["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "Segoe UI"])
        _inst_jvm_font.setPointSize(9)
        self.inst_jvm_in.setFont(_inst_jvm_font)
        self.inst_jvm_in.setTabChangesFocus(True)
        self.inst_jvm_in.setFixedHeight(72)
        cl.addWidget(self.inst_jvm_in)

        row = QHBoxLayout()
        row.setSpacing(10)
        btn_edit = QPushButton("Rename / Change Version")
        btn_edit.setObjectName("secondaryBtn")
        btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_edit.clicked.connect(self._edit_selected_instance)
        self.det_btn_rename = btn_edit

        btn_delete = QPushButton(" Delete Instance")
        btn_delete.setObjectName("dangerBtn")
        btn_delete.setIcon(make_vector_icon("trash", "#FCA5A5", 14))
        btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_delete.clicked.connect(self._delete_detail_instance)
        self.det_btn_delete = btn_delete

        row.addWidget(btn_edit)
        row.addStretch()
        row.addWidget(btn_delete)
        cl.addLayout(row)
        lay.addWidget(card)

        # Card 2: Instance Cover Artwork (Official Mojang Version Art + Custom Image Upload)
        art_card = QFrame()
        art_card.setObjectName("glassCard")
        al = QVBoxLayout(art_card)
        al.setContentsMargins(20, 18, 20, 18)
        al.setSpacing(12)

        art_title = QLabel("Instance Cover Artwork")
        art_title.setFont(_make_font(11, 700))
        self.det_art_title = art_title
        al.addWidget(art_title)

        art_sub = QLabel(
            "By default, LowCore displays the official Mojang release artwork for this Minecraft version "
            "(such as 1.21.11 Mounts of Mayhem). You can also upload any custom PNG, JPG, or WEBP banner."
        )
        art_sub.setWordWrap(True)
        art_sub.setFont(_make_font(9, 500))
        self.det_art_sub = art_sub
        al.addWidget(art_sub)

        art_body = QHBoxLayout()
        art_body.setSpacing(16)
        self.det_cover_preview = ArtworkBannerPreview(self.pix_cache)
        self.det_cover_preview.setFixedSize(290, 146)
        art_body.addWidget(self.det_cover_preview)

        art_btns = QVBoxLayout()
        art_btns.setSpacing(10)
        self.det_cover_status = QLabel("Source: Official Mojang Release Artwork")
        self.det_cover_status.setFont(_make_font(9, 600))
        art_btns.addWidget(self.det_cover_status)

        btn_pick_art = QPushButton(" Choose Custom Image...")
        btn_pick_art.setObjectName("accentBtn")
        btn_pick_art.setFixedHeight(36)
        btn_pick_art.setIcon(make_vector_icon("image", _contrast_ink(self._accent), 14))
        btn_pick_art.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_pick_art.clicked.connect(lambda: self._pick_instance_cover_image(self._detail_inst_idx))
        self.btn_pick_cover_art = btn_pick_art
        art_btns.addWidget(btn_pick_art)

        btn_reset_art = QPushButton("Reset to Mojang Default")
        btn_reset_art.setObjectName("secondaryBtn")
        btn_reset_art.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset_art.clicked.connect(lambda: self._reset_instance_cover_image(self._detail_inst_idx))
        self.det_btn_reset_art = btn_reset_art
        art_btns.addWidget(btn_reset_art)
        art_btns.addStretch()
        art_body.addLayout(art_btns, 1)
        al.addLayout(art_body)
        lay.addWidget(art_card)

        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    # ------------------------------------------------------------------ Theme & Styling

    def _preview_theme(self, theme_name: str) -> None:
        self._apply_theme_styles(theme_override=theme_name)
        if self.stack.currentIndex() == 0:
            self._refresh_home(animate_hero=False)
        else:
            self._home_dirty = True

    def _apply_theme_styles(self, theme_override: Optional[str] = None) -> None:
        self._theme = self._resolve_theme(override_name=theme_override)
        t = self._theme
        self._accent = t.get("accent", "#10B981")
        self._companion = _resolve_companion_accent(t)
        bg = t.get("bg", "#090C10")
        card_bg = t.get("card_bg", "#121721")
        border = t.get("border", "#1F2937")
        text = t.get("text", "#F8FAFC")
        text_sub = t.get("text_sub", "#94A3B8")
        pill_bg = t.get("pill_bg", "#161D29")
        pill_hover = t.get("pill_hover", "#1E293B")
        input_bg = t.get("input_bg", "#0D1117")
        accent_hover = t.get("accent_hover", _hex_to_qcolor(self._accent).lighter(112).name())
        ink = t.get("accent_text") or _contrast_ink(self._accent)
        rad = 0 if (self.isMaximized() or not getattr(self, "_supports_translucent", True)) else 16

        self.shell_frame.set_radius(rad)
        t_shell = dict(t)
        t_shell["companion"] = self._companion
        self.shell_frame.set_theme(t_shell)
        self.hero_canvas.set_ambient_colors(self._accent, self._companion, bg)
        self.hero_canvas.set_corner_radius(rad)
        if self.onboarding is not None:
            self.onboarding.set_radius(rad)

        # Configure live RGB theme animation engine
        self._sync_rgb_engine()

        if self.wardrobe_page is not None:
            self.wardrobe_page.set_theme(t)
        if self.replay_page is not None:
            self.replay_page.set_theme(t)
        if self.console_page is not None:
            self.console_page.set_theme(t)
        if self.premium_page is not None:
            self.premium_page.set_theme(t)
        if self.settings_page is not None:
            self.settings_page.set_theme(t)
        if hasattr(self, "launch_bar"):
            self.launch_bar.set_theme_colors(t, rgb_stops=self._rgb_stops)
        self.modal.set_theme(t)
        self.notif_drawer.set_theme(t)
        self.toast.set_theme(t)
        if hasattr(self, "home_biome_cb"):
            self.home_biome_cb.set_theme(t)
        if hasattr(self, "biome_ico_lbl"):
            self.biome_ico_lbl.setPixmap(make_vector_pixmap("globe", self._accent, 15))
        if hasattr(self, "biome_tag_lbl"):
            self.biome_tag_lbl.setStyleSheet(f"color: {text_sub}; background: transparent;")
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_theme(t, radius=max(0, rad - 1))

        for tab in self.nav_tabs:
            tab.set_theme_accent(self._accent, text, text_sub)
        if hasattr(self, "discord_nav_btn"):
            self.discord_nav_btn.set_theme_accent("#5865F2", text, text_sub)
        for btn in (
            self.btn_alerts,
            self.btn_settings,
            self.hero_cfg_btn,
            self.hero_opt_btn,
            self.hero_import_icon_btn,
        ):
            btn.set_accent(self._accent)
        self.hero_launch_btn.set_colors(self._accent, self._companion)
        if hasattr(self, "home_new_btn"):
            self.home_new_btn.setIcon(make_vector_icon("plus", ink, 13))
            self.home_new_btn.setVisible(True)
        if hasattr(self, "home_import_btn"):
            self.home_import_btn.setIcon(make_vector_icon("import", text, 13))
        if hasattr(self, "home_dock_title"):
            self.home_dock_title.setStyleSheet(f"color: {text_sub}; background: transparent;")
        if hasattr(self, "update_banner_ico"):
            self.update_banner_ico.setPixmap(make_vector_pixmap("refresh", self._accent, 14))
        if hasattr(self, "update_banner_lbl"):
            self.update_banner_lbl.setStyleSheet(f"color: {text}; background: transparent;")

        # Sync dynamic labels with active theme palette
        self.wordmark_lbl.setStyleSheet(f"color: {text}; background: transparent;")
        self.profile_name_lbl.setStyleSheet(f"color: {text}; background: transparent;")
        self.profile_badge_lbl.setStyleSheet(f"color: {text_sub}; background: transparent;")
        self.avatar_lbl.setStyleSheet(f"border-radius: 5px; background: {pill_bg};")

        # Sync lazily-mounted tabs if they have already been created
        self._apply_theme_to_instances_page()
        self._apply_theme_to_modhub_page()
        self._apply_theme_to_detail_page()

        theme_sig = (
            theme_override or self._active_theme_name,
            rad,
            bool(self._rgb_stops),
            text,
            bg,
            card_bg,
            border,
            self._accent,
            accent_hover,
            ink,
        )
        if theme_sig == self._applied_shell_theme_sig:
            return
        self._applied_shell_theme_sig = theme_sig

        is_rgb_now = bool(self._rgb_stops)
        is_light = bool(t.get("is_light", False))
        title_bg = _rgba_css(bg, 0.74 if is_rgb_now else 0.96)
        dock_bg = _rgba_css(bg, 0.62 if is_rgb_now else 0.72)
        card_glass_bg = _rgba_css(card_bg, 0.72 if is_rgb_now else 0.84)
        sub_glass_bg = _rgba_css(input_bg, 0.72 if is_rgb_now else 0.84)
        card_border = "rgba(15, 23, 42, 0.14)" if is_light else "rgba(255, 255, 255, 0.14)"
        sub_border = "rgba(15, 23, 42, 0.16)" if is_light else "rgba(255, 255, 255, 0.15)"
        btn_border = "rgba(15, 23, 42, 0.24)" if is_light else "rgba(255, 255, 255, 0.24)"
        ghost_border = "rgba(15, 23, 42, 0.18)" if is_light else "rgba(255, 255, 255, 0.16)"
        accent_outline = "rgba(15, 23, 42, 0.30)" if is_light else "rgba(255, 255, 255, 0.34)"
        btn_bg = (
            "rgba(255, 255, 255, 0.065)"
            if (not is_light and _hex_to_qcolor(pill_bg).lightness() < 34)
            else pill_bg
        )
        btn_hover_bg = _rgba_css(self._accent, 0.14) if not is_light else _rgba_css(self._accent, 0.10)
        self.setStyleSheet(f"""
            QWidget#lowcoreRoot {{ background-color: transparent; color: {text}; }}
            QWidget#pageBg {{
                background-color: transparent;
                border-bottom-left-radius: {rad}px;
                border-bottom-right-radius: {rad}px;
            }}
            QFrame#titleBar {{
                background-color: {title_bg};
                border-bottom: 1px solid {border};
                border-top-left-radius: {rad}px;
                border-top-right-radius: {rad}px;
            }}
            QFrame#updateBannerBar {{
                background-color: {_rgba_css(self._accent, 0.16)};
                border-bottom: 1px solid {_rgba_css(self._accent, 0.45)};
            }}
            QPushButton#bannerActionBtn {{
                background-color: {self._accent};
                color: {ink};
                border: 1.5px solid {accent_outline};
                border-radius: 7px;
                padding: 0 12px;
                font-weight: 800;
                font-size: 8pt;
            }}
            QPushButton#bannerActionBtn:hover {{ background-color: {accent_hover}; border-color: {ink}; }}
            QPushButton#bannerGhostBtn {{
                background-color: transparent;
                color: {text_sub};
                border: 1px solid {_rgba_css(self._accent, 0.35)};
                border-radius: 7px;
                padding: 0 10px;
                font-weight: 600;
                font-size: 8pt;
            }}
            QPushButton#bannerGhostBtn:hover {{ color: {text}; border-color: {self._accent}; }}
            QFrame#homeInstancesDock {{
                background-color: {dock_bg};
                border: 1px solid {card_border};
                border-radius: 16px;
            }}
            QFrame#biomePickerPill {{
                background-color: {_rgba_css(bg, 0.76)};
                border: 1px solid {btn_border};
                border-radius: 12px;
            }}
            QLabel#homeCountPill {{
                background-color: {_rgba_css(self._accent, 0.18)};
                color: {self._accent};
                border: 1px solid {_rgba_css(self._accent, 0.45)};
                border-radius: 8px;
                padding: 1px 8px;
            }}
            QFrame#profileChip {{ background-color: {btn_bg}; border: 1px solid {btn_border}; border-radius: 9px; }}
            QFrame#profileChip:hover {{ background-color: {pill_hover}; border-color: {self._accent}; }}
            QLabel {{ color: {text}; }}
            QLabel#heroPill {{
                background-color: {_rgba_css(card_bg, 0.86)};
                border: 1px solid {_rgba_css(self._accent, 0.55)};
                border-radius: 14px;
                padding: 5px 14px;
                color: {self._accent};
            }}
            QFrame#glassCard {{ background-color: {card_glass_bg}; border: 1px solid {card_border}; border-radius: 14px; }}
            QFrame#subCard {{ background-color: {sub_glass_bg}; border: 1px solid {sub_border}; border-radius: 10px; }}
            QPushButton#accentBtn {{
                background-color: {self._accent};
                color: {ink};
                border: 1.5px solid {accent_outline};
                border-radius: 9px;
                padding: 5px 14px;
                font-weight: 700;
            }}
            QPushButton#accentBtn:hover {{ background-color: {accent_hover}; border-color: {ink}; }}
            QPushButton#secondaryBtn {{ background-color: {btn_bg}; color: {text}; border: 1px solid {btn_border}; border-radius: 9px; padding: 6px 12px; font-weight: 600; }}
            QPushButton#secondaryBtn:hover {{ background-color: {btn_hover_bg}; border-color: {self._accent}; }}
            QPushButton#folderBtn {{ background-color: {btn_bg}; color: {text}; border: 1px solid {btn_border}; border-radius: 8px; padding: 4px 8px; font-weight: 600; font-size: 8.5pt; text-align: left; }}
            QPushButton#folderBtn:hover {{ background-color: {btn_hover_bg}; border-color: {self._accent}; }}
            QPushButton#ghostBtn {{ background-color: transparent; color: {text_sub}; border: 1px solid {ghost_border}; border-radius: 8px; padding: 6px 10px; font-weight: 600; }}
            QPushButton#ghostBtn:hover {{ color: {text}; border-color: {self._accent}; background-color: {btn_hover_bg}; }}
            QPushButton#dangerBtn {{ background-color: rgba(239, 68, 68, 0.14); color: #FCA5A5; border: 1px solid rgba(239, 68, 68, 0.42); border-radius: 9px; padding: 8px 16px; font-weight: 700; }}
            QPushButton#dangerBtn:hover {{ background-color: rgba(239, 68, 68, 0.28); }}
            QPushButton#segBtn {{ background-color: {btn_bg}; color: {text_sub}; border: 1px solid {btn_border}; border-radius: 8px; padding: 6px 12px; font-weight: 600; }}
            QPushButton#segBtn:hover {{ color: {text}; border-color: {self._accent}; }}
            QPushButton#segBtnActive {{ background-color: {_rgba_css(self._accent, 0.22)}; color: {self._accent}; border: 1px solid {_rgba_css(self._accent, 0.65)}; border-radius: 8px; padding: 6px 12px; font-weight: 700; }}
            QPushButton#catBtn {{ background: transparent; color: {text_sub}; border: 1px solid transparent; border-radius: 9px; padding: 9px 12px; text-align: left; font-weight: 600; }}
            QPushButton#catBtn:hover {{ background-color: {pill_hover}; color: {text}; border-color: {ghost_border}; }}
            QPushButton#catBtnActive {{ background-color: {_rgba_css(self._accent, 0.18)}; color: {self._accent}; border: 1px solid {_rgba_css(self._accent, 0.45)}; border-radius: 9px; padding: 9px 12px; text-align: left; font-weight: 700; }}
            QLineEdit, QSpinBox {{ background-color: {input_bg}; border: 1px solid {btn_border}; border-radius: 9px; padding: 7px 12px; color: {text}; }}
            QLineEdit:focus, QSpinBox:focus {{ border-color: {self._accent}; }}
            QCheckBox {{ color: {text}; spacing: 8px; }}
            QProgressBar {{ background-color: {_rgba_css(border, 0.7)}; border: none; border-radius: 3px; }}
            QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {self._accent}, stop:1 {self._companion}); border-radius: 3px; }}
            QScrollBar:vertical {{ background: transparent; width: 7px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {btn_border}; border-radius: 3px; min-height: 28px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)
        for _acc_btn_attr in ("home_new_btn", "new_inst_btn", "det_btn_browse", "det_btn_save_ram", "btn_pick_cover_art"):
            _b = getattr(self, _acc_btn_attr, None)
            if _b is not None:
                _repolish(_b)
                if _acc_btn_attr == "new_inst_btn":
                    _b.setVisible(True)
                _b.update()

    def _apply_theme_to_instances_page(self) -> None:
        if self.instances_page is None:
            return
        t = self._theme
        text = t.get("text", "#F8FAFC")
        text_sub = t.get("text_sub", "#94A3B8")
        is_light = bool(t.get("is_light", False))
        sub_border = "rgba(15, 23, 42, 0.18)" if is_light else "rgba(255, 255, 255, 0.20)"
        input_bg = t.get("input_bg", "#0D1117")
        ink = t.get("accent_text") or _contrast_ink(self._accent)
        self.insp_launch_btn.set_colors(self._accent, self._companion)
        if hasattr(self, "inst_hdr"):
            self.inst_hdr.setStyleSheet(f"color: {text}; background: transparent;")
        if hasattr(self, "inst_back_btn"):
            self.inst_back_btn.setIcon(make_vector_icon("back", text_sub, 14))
        if hasattr(self, "inst_imp_btn"):
            self.inst_imp_btn.setIcon(make_vector_icon("import", text, 14))
        if hasattr(self, "new_inst_btn"):
            self.new_inst_btn.setIcon(make_vector_icon("plus", ink, 14))
            _repolish(self.new_inst_btn)
            self.new_inst_btn.setVisible(True)
            self.new_inst_btn.update()
        if hasattr(self, "insp_set_img_btn"):
            self.insp_set_img_btn.setIcon(make_vector_icon("image", text, 13))
        if hasattr(self, "insp_opt_btn"):
            self.insp_opt_btn.setIcon(make_vector_icon("bolt", text, 14))
        for fb, fico, _ikey, _flbl in getattr(self, "_insp_folder_btns", []):
            fb.setIcon(make_vector_icon(fico, self._accent, 12))
        self.insp_title.setStyleSheet(f"color: {text}; background: transparent;")
        self.insp_desc.setStyleSheet(f"color: {text_sub}; background: transparent;")
        for hdr_attr in ("insp_ver_key_lbl", "insp_info_hdr", "insp_folders_hdr"):
            if hasattr(self, hdr_attr):
                getattr(self, hdr_attr).setStyleSheet(f"color: {text_sub}; background: transparent; letter-spacing: 0.6px;")
        for kl, _ikey, _ititle in getattr(self, "_insp_info_keys", []):
            kl.setStyleSheet(f"color: {text_sub}; background: transparent;")
        for vl in getattr(self, "_insp_info_vals", {}).values():
            vl.setStyleSheet(f"color: {text}; background: transparent;")
        for lbl in (self.insp_ram_lbl, self.insp_java_lbl, self.insp_mods_lbl):
            lbl.setStyleSheet(f"color: {text}; background: transparent;")
        tag_css = (
            f"background: {_rgba_css(self._accent, 0.14)}; color: {self._accent}; "
            f"border: 1px solid {_rgba_css(self._accent, 0.35)}; border-radius: 6px; padding: 2px 7px;"
        )
        for tlbl in getattr(self, "_insp_tag_labels", []):
            tlbl.setStyleSheet(tag_css)
        self.insp_ver_pill.setStyleSheet(
            f"background: {input_bg}; border: 1px solid {sub_border}; color: {text}; padding: 3px 9px; border-radius: 7px;"
        )
        for card in getattr(self, "_inst_grid_cards", []):
            try:
                card.set_live_accent(self._accent)
            except RuntimeError:
                pass

    def _apply_theme_to_modhub_page(self) -> None:
        if self.modhub_page is None:
            return
        t = self._theme
        text = t.get("text", "#F8FAFC")
        text_sub = t.get("text_sub", "#94A3B8")
        if hasattr(self, "modhub_title_lbl"):
            self.modhub_title_lbl.setStyleSheet(f"color: {text}; background: transparent;")
        if hasattr(self, "modhub_cat_hdr"):
            self.modhub_cat_hdr.setStyleSheet(f"color: {text_sub}; padding: 4px 8px; background: transparent;")
        if hasattr(self, "mod_status_lbl"):
            self.mod_status_lbl.setStyleSheet(f"color: {text_sub}; font-size: 12px; background: transparent;")
        if hasattr(self, "mod_inst_cb"):
            self.mod_inst_cb.set_theme(t)
        if hasattr(self, "mod_inst_tag"):
            self.mod_inst_tag.setStyleSheet(f"color: {text_sub}; background: transparent;")

    def _apply_theme_to_detail_page(self) -> None:
        if self.detail_page is None:
            return
        t = self._theme
        text = t.get("text", "#F8FAFC")
        text_sub = t.get("text_sub", "#94A3B8")
        border = t.get("border", "#1F2937")
        input_bg = t.get("input_bg", "#0D1117")
        ink = t.get("accent_text") or _contrast_ink(self._accent)
        if hasattr(self, "inst_ram_cb"):
            self.inst_ram_cb.set_theme(t)
        for tab in self.detail_sub_tabs:
            tab.set_theme_accent(self._accent, text, text_sub)
        for btn in (self.det_opt_btn, self.det_folder_btn):
            btn.set_accent(self._accent)
        self.det_launch_btn.set_colors(self._accent, self._companion)
        self.chart_activity.set_colors(self._accent, self._companion)
        self.chart_trend.set_colors(self._accent, self._companion)
        if hasattr(self, "btn_pick_cover_art"):
            self.btn_pick_cover_art.setIcon(make_vector_icon("image", ink, 14))
            _repolish(self.btn_pick_cover_art)
        if hasattr(self, "det_btn_browse"):
            self.det_btn_browse.setIcon(make_vector_icon("plus", ink, 14))
            _repolish(self.det_btn_browse)
        if hasattr(self, "det_btn_save_ram"):
            _repolish(self.det_btn_save_ram)
        if hasattr(self, "det_btn_save_jvm"):
            _repolish(self.det_btn_save_jvm)
        if hasattr(self, "inst_jvm_in"):
            self.inst_jvm_in.setStyleSheet(
                f"QPlainTextEdit {{ background: {input_bg}; border: 1px solid {border}; border-radius: 10px; "
                f"color: {text}; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px; padding: 8px 10px; }}"
                f"QPlainTextEdit:focus {{ border-color: {self._accent}; }}"
            )
        self.det_title.setStyleSheet(f"color: {text}; background: transparent;")
        self.det_sub.setStyleSheet(f"color: {text_sub}; background: transparent;")
        self.logs_view.setStyleSheet(
            f"background: {input_bg}; border: 1px solid {border}; border-radius: 10px; "
            f"color: {text}; font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px; padding: 10px;"
        )
        if hasattr(self, "det_cover_status"):
            self.det_cover_status.setStyleSheet(f"color: {text_sub}; background: transparent;")

    # ------------------------------------------------------------------ Navigation & Memory Hygiene

    def _show_toast(self, msg: str) -> None:
        self.toast.show_toast(msg, accent=self._accent)

    def _open_discord_community(self) -> None:
        webbrowser.open(DISCORD_INVITE_URL)
        self._show_toast("Opened LowCore Discord Community!")

    def _switch_tab(self, index: int, animate: bool = True, _force_leave_settings: bool = False) -> None:
        self.notif_drawer.close_drawer()
        prev = self.stack.currentIndex()

        # Issue 9: Prompt confirmation if leaving Settings with unsaved changes
        if (
            prev == 7
            and index != 7
            and not _force_leave_settings
            and self.settings_page is not None
            and self.settings_page.has_unsaved_changes()
        ):
            def _save_and_leave() -> None:
                self.settings_page.save_all()
                self._switch_tab(index, animate=animate, _force_leave_settings=True)

            def _discard_and_leave() -> None:
                self.settings_page.discard_changes()
                if self._preview_lang_override is not None:
                    self._preview_lang_override = None
                    self._apply_language_texts()
                self._switch_tab(index, animate=animate, _force_leave_settings=True)

            self.modal.show_message(
                title=self._tr("ui_unsaved_changes", "Unsaved Settings"),
                body=self._tr(
                    "ui_unsaved_settings_body",
                    "You made changes in Settings that haven't been saved yet. Would you like to save them before leaving?",
                ),
                icon_kind="gear",
                tone="warn",
                buttons=[
                    (self._tr("ui_stay", "Stay"), "secondary", lambda: None),
                    (self._tr("ui_discard_changes", "Discard Changes"), "danger", _discard_and_leave),
                    (self._tr("ui_save_and_leave", "Save & Leave"), "primary", _save_and_leave),
                ],
            )
            return

        # Lazily mount secondary tabs right before displaying them (keeps boot instant & RAM ultra-low)
        if index == 1:
            self._ensure_instances_page()
        elif index == 2:
            self._ensure_modhub_page()
        elif index == 3:
            self._ensure_wardrobe_page()
        elif index == 4:
            self._ensure_detail_page()
        elif index == 5:
            self._ensure_console_page()
        elif index == 6:
            self._ensure_premium_page()
        elif index == 7:
            self._ensure_settings_page()
        elif index == 8:
            self._ensure_replay_page()

        nav_map = getattr(self, "_nav_stack_indices", list(range(len(self.nav_tabs))))
        if index in nav_map:
            self._prev_tab_before_settings = index
        for i, tab in enumerate(self.nav_tabs):
            tab_stack_idx = nav_map[i] if i < len(nav_map) else i
            tab.set_active(tab_stack_idx == index)

        self.stack.setCurrentIndex(index, animate=animate)
        self.hero_canvas.set_ambient_active(index == 0 and self.isActiveWindow() and not self.isMinimized())

        if index == 0:
            if self._home_dirty:
                self._refresh_home(animate_hero=False)
            if self._is_premium_user() and self.hero_canvas._biome_mode != "instance_art":
                self._hydrate_home_character_from_cache()
        elif index == 1:
            self._refresh_instances_view()
        elif index == 2:
            self._sync_modhub_instance_dropdown()
            if not self._mod_loaded_once:
                self._mod_loaded_once = True
                QTimer.singleShot(15, lambda: self._fetch_mods(reset=True))
            elif self._mod_hits:
                inst = self._modhub_instance()
                sub_dir = os.path.join(inst.get("path", ""), self._target_subfolder_for_type())
                try:
                    sub_mtime = os.path.getmtime(sub_dir) if os.path.isdir(sub_dir) else -1.0
                except OSError:
                    sub_mtime = -1.0
                sig = (
                    self._modhub_instance_key(inst),
                    sub_mtime,
                    self._active_theme_name,
                    self._accent,
                    self._mod_type,
                    self._mod_view_mode,
                    self._current_lang_code(),
                )
                if sig != self._mod_last_render_sig:
                    self._mod_installed_cache.clear()
                    self._render_mod_hits()
        elif index == 3:
            self._ensure_wardrobe_page().refresh_profile(force=False)
        elif index == 4:
            self._detail_inst_idx = self._selected_idx
            self._refresh_detail_view()
        elif index == 6:
            self._ensure_premium_page().sync_from_config()
        elif index == 7:
            self._ensure_settings_page().sync_from_config()
        elif index == 8:
            self._ensure_replay_page().refresh(reload_instances=True)

    def _open_instance_detail(self, idx: int) -> None:
        self._selected_idx = max(0, min(idx, len(self._instances) - 1))
        self._detail_inst_idx = self._selected_idx
        self._save_selected_instance()
        self._switch_tab(4)

    def _switch_detail_subtab(self, idx: int) -> None:
        if self.detail_page is None:
            return
        for i, t in enumerate(self.detail_sub_tabs):
            t.set_active(i == idx)
        self.detail_stack.setCurrentIndex(idx)
        if idx == 1:
            self._populate_folder_list("mods")
        elif idx == 2:
            self._populate_folder_list("shaderpacks")
        elif idx == 3:
            self._populate_folder_list("resourcepacks")

    # ------------------------------------------------------------------ Refresh Views

    def _refresh_all_views(self, animate_hero: bool = True) -> None:
        self._refresh_profile_chip()
        self._refresh_home(animate_hero=animate_hero)
        if self.modhub_page is not None:
            self._sync_modhub_instance_dropdown()
        cur = self.stack.currentIndex()
        if cur == 1:
            self._refresh_instances_view()
        elif cur == 2 and self.modhub_page is not None and self._mod_hits:
            self._mod_installed_cache.clear()
            self._render_mod_hits()
        elif cur == 4:
            self._refresh_detail_view()
        elif cur == 8 and self.replay_page is not None:
            self.replay_page.refresh(reload_instances=True)
        self._sync_discord_menu_rpc()

    def _refresh_profile_chip(self) -> None:
        acc = _cfg_get_active_account(self.cfg)
        if not acc:
            self.profile_name_lbl.setText(self._tr("ui_sign_in", "Sign In"))
            self.profile_badge_lbl.setText(self._tr("ui_add_account", "Add Account"))
            self.avatar_lbl.setPixmap(load_lowcore_logo(22))
            return

        name = acc.get("name", "Player")
        atype = (
            self._tr("ui_microsoft", "Microsoft")
            if acc.get("type") in ("ms", "microsoft")
            else self._tr("ui_cracked", "Cracked")
        )
        self.profile_name_lbl.setText(name)
        self.profile_badge_lbl.setText(f"· {atype}")
        if hasattr(self, "hero_canvas"):
            self.hero_canvas.set_player_identity(name)

        def _on_avatar(pm: QPixmap) -> None:
            if pm and not pm.isNull():
                self.avatar_lbl.setPixmap(
                    pm.scaled(24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
                )

        try:
            from core.avatar_service import AvatarService
            pm = AvatarService.get_avatar(
                acc,
                size=24,
                on_ready=self._profile_avatar_ready.emit,
                blocking=False,
            )
            if pm and not pm.isNull():
                _on_avatar(pm)
        except Exception:
            pass

    def _sync_rgb_engine(self) -> None:
        """Starts or stops the ultra-optimized RGB animation engine whenever the active theme changes."""
        is_rgb = bool(ThemeManager.is_rgb(self._active_theme_name))
        if is_rgb:
            self._rgb_stops = list(ThemeManager.get_rgb_stops(self._active_theme_name))
            # Pre-quantize 24 discrete RGB pairs once so icon caches hit 100% and zero math runs per tick
            steps = 24
            self._rgb_palette = [
                (
                    ThemeManager.sample_rgb_color(self._active_theme_name, i / float(steps)),
                    ThemeManager.sample_rgb_color(self._active_theme_name, ((i / float(steps)) + 0.28) % 1.0),
                )
                for i in range(steps)
            ]
            self._rgb_step = self._rgb_step % steps
            self.shell_frame.set_rgb_stops(self._rgb_stops)
            self.hero_canvas.set_rgb_stops(self._rgb_stops)
            if not self._rgb_timer.isActive() and not self.isMinimized() and self.isActiveWindow():
                self._rgb_timer.start()
            self._on_rgb_tick()
        else:
            self._rgb_stops = []
            self._rgb_palette = []
            if self._rgb_timer.isActive():
                self._rgb_timer.stop()
            self.shell_frame.set_rgb_stops(None)
            self.hero_canvas.set_rgb_stops(None)

    def _on_rgb_tick(self) -> None:
        if not self._rgb_stops or not self._rgb_palette or self.isMinimized() or not self.isVisible():
            return
        # Pause completely while unfocused so background CPU is literally 0%
        if not self.isActiveWindow():
            return
        n = len(self._rgb_palette)
        self._rgb_step = (self._rgb_step + 1) % n
        self._rgb_phase = self._rgb_step / float(n)
        c1, c2 = self._rgb_palette[self._rgb_step]

        # Updates pre-baked RGB aurora background + glowing 4-edge perimeter border (zero lag!)
        self.shell_frame.set_rgb_phase(self._rgb_phase)

        cur = self.stack.currentIndex()
        # Update ONLY the currently visible launch CTA + active nav tab + selected home card + Home RGB wash
        if cur == 0:
            self.hero_canvas.set_rgb_phase(self._rgb_phase)
            self.hero_launch_btn.set_colors(c1, c2)
            if 0 <= self._selected_idx < len(self._home_dock_cards):
                try:
                    self._home_dock_cards[self._selected_idx].set_live_accent(c1)
                except RuntimeError:
                    pass
        elif cur == 1 and self.instances_page is not None:
            self.insp_launch_btn.set_colors(c1, c2)
        elif cur == 4 and self.detail_page is not None:
            self.det_launch_btn.set_colors(c1, c2)

        nav_map = getattr(self, "_nav_stack_indices", list(range(len(self.nav_tabs))))
        if cur in nav_map:
            nav_i = nav_map.index(cur)
            if 0 <= nav_i < len(self.nav_tabs):
                t = self._theme
                self.nav_tabs[nav_i].set_theme_accent(c1, t.get("text", "#F8FAFC"), t.get("text_sub", "#94A3B8"))

    def _refresh_home(self, animate_hero: bool = True) -> None:
        inst = self._current_instance()
        name = inst.get("name", "Instance")
        ver = str(inst.get("version", "1.21.4"))
        loader = inst.get("loader", "Fabric")
        custom_img = str(inst.get("custom_image") or "")
        ram_mb = int(inst.get("ram_mb") or self.cfg.data.get("allocated_ram_mb") or self.cfg.data.get("ram_mb") or 4096)
        mods_cnt = self._count_mods(inst)

        self.hero_canvas.set_instance(self._selected_idx, custom_image=custom_img, mc_version=ver, animate=animate_hero)
        self.hero_pill.setText(f"LowCore Engine  •  {loader} {ver}")
        self.hero_title.setText(name)
        mods_str = self._tr("ui_mods_count", "{count} Mods", count=mods_cnt)
        mp_str = self._tr("ui_safe_mp_mode", "Safe Multiplayer Mode")
        self.hero_sub.setText(f"{ram_mb} MB RAM  •  {mods_str}  •  {mp_str}")
        if hasattr(self, "home_inst_count"):
            self.home_inst_count.setText(str(len(self._instances)))

        live_accent = (
            ThemeManager.sample_rgb_color(self._active_theme_name, self._rgb_phase)
            if self._rgb_stops
            else self._accent
        )

        # Reuse existing dock cards in-place whenever the instance count is unchanged (eliminates tab-switch lag!)
        if len(self._home_dock_cards) == len(self._instances):
            for idx, (card, it) in enumerate(zip(self._home_dock_cards, self._instances)):
                c_mods = self._tr("ui_mods_count", "{count} Mods", count=self._count_mods(it))
                card.update_card(
                    index=idx,
                    title=it.get("name", "Instance"),
                    subtitle=f"{it.get('version', '1.21.4')} · {c_mods}",
                    loader=it.get("loader", "Fabric"),
                    accent=live_accent,
                    selected=(idx == self._selected_idx),
                    custom_image=str(it.get("custom_image") or ""),
                    mc_version=str(it.get("version") or ""),
                )
        else:
            self._home_dock_cards.clear()
            while self.dock_col.count():
                item = self.dock_col.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for idx, it in enumerate(self._instances):
                c_mods = self._tr("ui_mods_count", "{count} Mods", count=self._count_mods(it))
                card = ArtworkInstanceCard(
                    index=idx,
                    title=it.get("name", "Instance"),
                    subtitle=f"{it.get('version', '1.21.4')} · {c_mods}",
                    loader=it.get("loader", "Fabric"),
                    variant_idx=idx,
                    cache=self.pix_cache,
                    cache_scope="dock",
                    accent=live_accent,
                    selected=(idx == self._selected_idx),
                    height=92,
                    custom_image=str(it.get("custom_image") or ""),
                    mc_version=str(it.get("version") or ""),
                )
                card.clicked.connect(self._on_dock_select)
                card.double_clicked.connect(self._open_instance_detail)
                card.custom_image_requested.connect(self._pick_instance_cover_image)
                card.reset_image_requested.connect(self._reset_instance_cover_image)
                self.dock_col.addWidget(card)
                self._home_dock_cards.append(card)

            self.dock_col.addStretch(1)
        self._home_dirty = False

    def _on_dock_select(self, idx: int) -> None:
        self._selected_idx = max(0, min(idx, len(self._instances) - 1))
        self._save_selected_instance()
        self._refresh_home(animate_hero=True)
        self._sync_discord_menu_rpc()

    def _refresh_instances_view(self) -> None:
        if self.instances_page is None:
            return
        # Reuse existing grid cards in-place when count is unchanged -> 0 allocation, instant tab open!
        if len(self._inst_grid_cards) == len(self._instances):
            self.inst_grid_host.setUpdatesEnabled(False)
            try:
                for idx, (card, inst) in enumerate(zip(self._inst_grid_cards, self._instances)):
                    c_mods = self._tr("ui_mods_count", "{count} Mods", count=self._count_mods(inst))
                    card.update_card(
                        index=idx,
                        title=inst.get("name", "Instance"),
                        subtitle=f"Minecraft {inst.get('version', '1.21.4')} · {c_mods}",
                        loader=inst.get("loader", "Fabric"),
                        accent=self._accent,
                        selected=(idx == self._selected_idx),
                        custom_image=str(inst.get("custom_image") or ""),
                        mc_version=str(inst.get("version") or ""),
                    )
            finally:
                self.inst_grid_host.setUpdatesEnabled(True)
            self._refresh_inspector()
            return

        self.inst_grid_host.setUpdatesEnabled(False)
        try:
            self._inst_grid_cards.clear()
            while self.inst_grid.count():
                item = self.inst_grid.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for idx, inst in enumerate(self._instances):
                c_mods = self._tr("ui_mods_count", "{count} Mods", count=self._count_mods(inst))
                card = ArtworkInstanceCard(
                    index=idx,
                    title=inst.get("name", "Instance"),
                    subtitle=f"Minecraft {inst.get('version', '1.21.4')} · {c_mods}",
                    loader=inst.get("loader", "Fabric"),
                    variant_idx=idx,
                    cache=self.pix_cache,
                    cache_scope="grid",
                    accent=self._accent,
                    selected=(idx == self._selected_idx),
                    height=148,
                    custom_image=str(inst.get("custom_image") or ""),
                    mc_version=str(inst.get("version") or ""),
                )
                card.clicked.connect(self._on_grid_select)
                card.double_clicked.connect(self._open_instance_detail)
                card.custom_image_requested.connect(self._pick_instance_cover_image)
                card.reset_image_requested.connect(self._reset_instance_cover_image)
                self.inst_grid.addWidget(card, idx // 2, idx % 2)
                self._inst_grid_cards.append(card)

            self.inst_grid.setRowStretch((len(self._instances) + 1) // 2 + 1, 1)
        finally:
            self.inst_grid_host.setUpdatesEnabled(True)
        self._refresh_inspector()

    def _on_grid_select(self, idx: int) -> None:
        self._selected_idx = max(0, min(idx, len(self._instances) - 1))
        self._save_selected_instance()
        self._home_dirty = True
        self._refresh_instances_view()

    def _refresh_inspector(self) -> None:
        if self.instances_page is None:
            return
        inst = self._current_instance()
        ver = str(inst.get("version", "1.21.4"))
        loader = inst.get("loader", "Fabric")
        custom_img = str(inst.get("custom_image") or "")
        ram_mb = int(inst.get("ram_mb") or self.cfg.data.get("allocated_ram_mb") or self.cfg.data.get("ram_mb") or 4096)
        mods_cnt = self._count_mods(inst)

        self.insp_banner.set_instance(self._selected_idx, custom_image=custom_img, mc_version=ver)
        if hasattr(self, "insp_reset_img_btn"):
            self.insp_reset_img_btn.setVisible(bool(custom_img and os.path.isfile(custom_img)))
        inst_name = str(inst.get("name", "Instance"))
        inst_path = str(inst.get("path", "") or "")
        self.insp_title.setText(inst_name)
        self.insp_ram_lbl.setText(f"{ram_mb} MB")
        self.insp_java_lbl.setText("Java 21" if ver >= "1.20.5" else "Java 17")
        self.insp_mods_lbl.setText(self._tr("ui_mods_count", "{count} Mods", count=mods_cnt))
        self.insp_ver_pill.setText(f"{ver}  ·  {loader}")

        # Populate live Instance Info metrics using cached folder entry counts (fast, zero UI hitch)
        info_vals = getattr(self, "_insp_info_vals", {})
        if info_vals:
            try:
                summary = self.stats.summarize(inst_name)
                play_sec = int(summary.get("total_seconds", 0))
                sess_cnt = int(summary.get("sessions", 0))
            except Exception:
                play_sec, sess_cnt = 0, 0

            worlds_cnt = self._count_entries_cached(inst_path, "saves", dirs_only=True)
            packs_cnt = self._count_entries_cached(inst_path, "resourcepacks")
            shaders_cnt = self._count_entries_cached(inst_path, "shaderpacks")
            folder_disp = os.path.basename(inst_path) if inst_path else "—"
            if len(folder_disp) > 22:
                folder_disp = folder_disp[:19] + "..."

            run_lbl = self._tr("ui_run", "run") if sess_cnt == 1 else self._tr("ui_runs", "runs")
            w_lbl = self._tr("ui_worlds", "Worlds")
            p_lbl = self._tr("ui_packs", "Packs")
            s_lbl = self._tr("ui_shaders", "Shaders")
            info_vals["playtime"].setText(_format_duration_compact(play_sec))
            info_vals["sessions"].setText(f"{sess_cnt} {run_lbl}")
            info_vals["content"].setText(f"{worlds_cnt} {w_lbl} · {packs_cnt} {p_lbl} · {shaders_cnt} {s_lbl}")
            info_vals["folder"].setText(f"instances/{folder_disp}")
            info_vals["folder"].setToolTip(inst_path)

        tag_texts = (
            self._tr("ui_low_end_boost", "Low-End Boost"),
            str(loader or "Fabric"),
            self._tr("ui_isolated", "Isolated"),
        )
        tag_css = (
            f"background: {_rgba_css(self._accent, 0.14)}; color: {self._accent}; "
            f"border: 1px solid {_rgba_css(self._accent, 0.35)}; border-radius: 6px; padding: 2px 7px;"
        )
        for lbl, ttxt in zip(getattr(self, "_insp_tag_labels", []), tag_texts):
            lbl.setText(ttxt)
            lbl.setStyleSheet(tag_css)

    def _refresh_detail_view(self) -> None:
        if self.detail_page is None:
            return
        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]
        name = inst.get("name", "Instance")
        ver = str(inst.get("version", "1.21.4"))
        loader = inst.get("loader", "Fabric")
        custom_img = str(inst.get("custom_image") or "")

        self.det_title.setText(name)
        det_sub_tpl = self._tr(
            "ui_detail_sub",
            "{loader} {ver}  •  Isolated instance telemetry, mods, and runtime tuning",
            loader=loader,
            ver=ver,
        )
        self.det_sub.setText(det_sub_tpl)

        summary = self.stats.summarize(name)
        self._kpi_values["playtime"].setText(_format_duration_compact(int(summary.get("total_seconds", 0))))
        self._kpi_values["sessions"].setText(str(summary.get("sessions", 0)))
        self._kpi_values["avg"].setText(_format_duration_compact(int(summary.get("avg_seconds", 0))))
        self._kpi_values["days"].setText(str(summary.get("active_days", 0)))
        self._kpi_values["servers"].setText(str(summary.get("servers_joined", 0)))

        if self._activity_mode == "Day":
            by_day = list(summary.get("by_day") or [0] * 7)
            day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            self.chart_activity.set_series(day_labels, [int(m) * 60 for m in by_day[:7]])
        else:
            hrs_data = list(summary.get("by_hour") or [0] * 24)
            b_labels = ["12a", "3a", "6a", "9a", "12p", "3p", "6p", "9p"]
            b_vals = [int(sum(hrs_data[i * 3 : (i + 1) * 3])) * 60 for i in range(8)]
            self.chart_activity.set_series(b_labels, b_vals)

        days_map = {"2W": 14, "1M": 30, "3M": 90}
        trend = self.stats.daily_series(instance_name=name, days=days_map.get(self._trend_range, 14))
        self.chart_trend.set_series([t[0] for t in trend], [int(t[1]) * 60 for t in trend])

        inst_ram = int(inst.get("ram_mb") or 0)
        matched_idx = self.inst_ram_cb.findData(inst_ram)
        if matched_idx < 0 and inst_ram > 0:
            # Snap to closest preset
            best_i, best_diff = 0, 10**9
            for i in range(self.inst_ram_cb.count()):
                v = int(self.inst_ram_cb.itemData(i) or 0)
                if v > 0 and abs(v - inst_ram) < best_diff:
                    best_diff = abs(v - inst_ram)
                    best_i = i
            matched_idx = best_i
        self.inst_ram_cb.setCurrentIndex(max(0, matched_idx))
        if hasattr(self, "inst_jvm_in"):
            self.inst_jvm_in.setPlainText(str(inst.get("custom_jvm_args") or ""))

        self.det_cover_preview.set_instance(self._detail_inst_idx, custom_image=custom_img, mc_version=ver)
        if custom_img and os.path.isfile(custom_img):
            self.det_cover_status.setText(f"Source: Custom Image ({os.path.basename(custom_img)})")
        else:
            self.det_cover_status.setText(f"Source: Official Mojang Artwork (MC {ver})")

        cur_sub = self.detail_stack.currentIndex()
        if cur_sub == 1:
            self._populate_folder_list("mods")
        elif cur_sub == 2:
            self._populate_folder_list("shaderpacks")
        elif cur_sub == 3:
            self._populate_folder_list("resourcepacks")

    def _set_activity_mode(self, mode: str) -> None:
        self._activity_mode = mode
        self.btn_act_day.setObjectName("segBtnActive" if mode == "Day" else "segBtn")
        self.btn_act_hr.setObjectName("segBtnActive" if mode == "Hour" else "segBtn")
        _repolish(self.btn_act_day)
        _repolish(self.btn_act_hr)
        self._refresh_detail_view()

    def _set_trend_range(self, rng: str) -> None:
        self._trend_range = rng
        for k, b in self._range_btns.items():
            b.setObjectName("segBtnActive" if k == rng else "segBtn")
            _repolish(b)
        self._refresh_detail_view()

    def _populate_folder_list(self, folder_name: str) -> None:
        lay = self._folder_lists.get(folder_name)
        if lay is None:
            return
        while lay.count():
            item = lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]
        target_dir = os.path.join(inst.get("path", ""), folder_name)
        os.makedirs(target_dir, exist_ok=True)
        files = sorted(
            f for f in os.listdir(target_dir)
            if os.path.isfile(os.path.join(target_dir, f)) and not f.startswith(".")
        )

        if not files:
            empty = QLabel(f"No files in /{folder_name} yet.")
            empty.setStyleSheet("color: #64748B; padding: 24px;")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(empty)
            lay.addStretch()
            return

        for fname in files:
            row_card = QFrame()
            row_card.setObjectName("glassCard")
            rl = QHBoxLayout(row_card)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.setSpacing(10)

            is_disabled = fname.lower().endswith(".disabled")
            clean_name = fname[:-9] if is_disabled else fname

            name_lbl = QLabel(clean_name)
            name_lbl.setFont(_make_font(10, 600))
            name_lbl.setStyleSheet("color: #64748B;" if is_disabled else "color: #F1F5F9;")
            rl.addWidget(name_lbl, 1)

            if folder_name == "mods":
                from core.full_optimizer import get_server_risk_warning
                risk = get_server_risk_warning(clean_name, clean_name)
                if risk:
                    warn = QLabel("Server Risk")
                    warn.setToolTip(risk)
                    warn.setFont(_make_font(8, 700))
                    warn.setStyleSheet(
                        "background: rgba(245,158,11,0.18); color: #FBBF24; "
                        "border: 1px solid rgba(245,158,11,0.45); border-radius: 6px; padding: 2px 8px;"
                    )
                    rl.addWidget(warn)

                tog = QPushButton("Disabled" if is_disabled else "Enabled")
                tog.setObjectName("segBtn" if is_disabled else "segBtnActive")
                tog.setCursor(Qt.CursorShape.PointingHandCursor)
                tog.clicked.connect(lambda _c=False, fn=fname, td=target_dir: self._toggle_mod_file(td, fn))
                rl.addWidget(tog)

            rm = IconTileButton("trash", "Remove File", size=30, icon_px=14, danger_hover=True)
            rm.clicked.connect(lambda _c=False, fn=fname, td=target_dir, fld=folder_name: self._delete_folder_file(td, fn, fld))
            rl.addWidget(rm)
            lay.addWidget(row_card)

        lay.addStretch()

    def _toggle_mod_file(self, folder: str, fname: str) -> None:
        src = os.path.join(folder, fname)
        dst = src[:-9] if fname.lower().endswith(".disabled") else src + ".disabled"
        try:
            os.replace(src, dst)
        except Exception as exc:
            self.modal.show_message("Toggle Failed", str(exc), icon_kind="shield", tone="danger")
        self._mod_installed_cache.clear()
        self._populate_folder_list("mods")
        self._refresh_home(animate_hero=False)

    def _delete_folder_file(self, folder: str, fname: str, folder_name: str) -> None:
        try:
            os.remove(os.path.join(folder, fname))
            self._show_toast(f"Removed {fname}")
        except Exception as exc:
            self.modal.show_message("Delete Failed", str(exc), icon_kind="trash", tone="danger")
        self._mod_installed_cache.clear()
        self._populate_folder_list(folder_name)
        self._refresh_home(animate_hero=False)

    # ------------------------------------------------------------------ Real Mod Hub (Mods / Shaders / Packs)

    def _set_mod_type(self, ptype: str) -> None:
        if self._mod_type == ptype and self._mod_hits:
            return
        self._mod_type = ptype
        for k, b in self._type_btns.items():
            b.setObjectName("segBtnActive" if k == ptype else "segBtn")
            _repolish(b)
        self._fetch_mods(reset=True)

    def _select_mod_category(self, cat: str) -> None:
        if self._mod_category == cat and self._mod_hits:
            return
        self._mod_category = cat
        for k, b in self._cat_buttons.items():
            b.setObjectName("catBtnActive" if k == cat else "catBtn")
            _repolish(b)
        self._fetch_mods(reset=True)

    def _set_mod_source(self, src: str) -> None:
        self._mod_source = src
        self.btn_src_modrinth.setObjectName("segBtnActive" if src == "Modrinth" else "segBtn")
        self.btn_src_cf.setObjectName("segBtnActive" if src == "CurseForge" else "segBtn")
        _repolish(self.btn_src_modrinth)
        _repolish(self.btn_src_cf)
        if src == "CurseForge":
            self.mod_status_lbl.setText("CurseForge requires an external API key — switch to Modrinth for instant 1-click installs.")
            self._clear_mod_grid()
            self.btn_load_more.hide()
        else:
            self._fetch_mods(reset=True)

    def _set_mod_view(self, mode: str) -> None:
        self._mod_view_mode = mode
        self._render_mod_hits()

    def _cancel_icon_batch_worker(self) -> None:
        self._icon_batch_seq += 1
        w = self._icon_batch_worker
        if w is not None:
            try:
                w.cancel()
            except RuntimeError:
                pass
            self._icon_batch_worker = None

    def _clear_mod_grid(self) -> None:
        self._cancel_icon_batch_worker()
        self._mod_icon_labels.clear()
        self._mod_cards.clear()
        self.mod_grid_host.setUpdatesEnabled(False)
        try:
            while self.mod_grid.count():
                item = self.mod_grid.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
        finally:
            self.mod_grid_host.setUpdatesEnabled(True)

    @staticmethod
    def _is_worker_running(worker: Any) -> bool:
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except RuntimeError:
            return False

    @staticmethod
    def _modhub_instance_key(inst: Dict[str, Any]) -> str:
        return str(inst.get("path") or inst.get("name") or "")

    def _modhub_instance(self) -> Dict[str, Any]:
        """Returns the Mod Hub's independent target instance without ever touching the Home/Play selection."""
        if self._modhub_inst_id:
            for it in self._instances:
                if self._modhub_instance_key(it) == self._modhub_inst_id:
                    return it
        cur = self._current_instance()
        self._modhub_inst_id = self._modhub_instance_key(cur)
        return cur

    def _sync_modhub_instance_dropdown(self) -> None:
        if self.modhub_page is None or not hasattr(self, "mod_inst_cb"):
            return
        self._syncing_mod_inst_cb = True
        try:
            target_key = self._modhub_inst_id or self._modhub_instance_key(self._current_instance())
            self.mod_inst_cb.clear()
            selected_row = 0
            for idx, it in enumerate(self._instances):
                key = self._modhub_instance_key(it)
                nm = str(it.get("name", "Instance"))
                ver = str(it.get("version", "1.21.4"))
                ldr = str(it.get("loader", "Fabric"))
                label = f"{nm}  ({ver} {ldr})"
                self.mod_inst_cb.addItem(label, key)
                if key == target_key:
                    selected_row = idx
            if self._instances:
                self._modhub_inst_id = self._modhub_instance_key(self._instances[selected_row])
                self.mod_inst_cb.setCurrentIndex(selected_row)
        finally:
            self._syncing_mod_inst_cb = False

    def _on_modhub_instance_changed(self, _idx: int = 0) -> None:
        if getattr(self, "_syncing_mod_inst_cb", False) or not hasattr(self, "mod_inst_cb"):
            return
        new_key = str(self.mod_inst_cb.currentData() or "")
        if not new_key or new_key == self._modhub_inst_id:
            return
        self._modhub_inst_id = new_key
        self._mod_installed_cache.clear()
        if self._mod_loaded_once:
            self._fetch_mods(reset=True)

    @staticmethod
    def _normalize_mod_token(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", str(text or "").lower())

    def _get_installed_mod_signatures(self, sub_dir: str) -> Tuple[set, set, set, int]:
        """Scans an instance's mods/shaders/packs folder for accurate installed detection.
        Returns (project_ids, exact_tokens, compact_names, total_files_count).
        """
        if not sub_dir or not os.path.isdir(sub_dir):
            return set(), set(), set(), 0
        try:
            dir_mtime = os.path.getmtime(sub_dir)
            entries = [
                f for f in os.listdir(sub_dir)
                if os.path.isfile(os.path.join(sub_dir, f)) and not f.startswith(".")
            ]
        except Exception:
            return set(), set(), set(), 0

        cache_sig = f"{dir_mtime}:{len(entries)}"
        cached = self._mod_installed_cache.get(sub_dir)
        if cached and cached[0] == cache_sig:
            return cached[1], cached[2], cached[3], len(entries)

        project_ids: set = set()
        exact_tokens: set = set()
        compact_names: set = set()

        # 1. Read LowCore's own mod index if present (exact Modrinth project_id + slug mapping)
        idx_path = os.path.join(sub_dir, ".lowcore_mod_index.json")
        if os.path.isfile(idx_path):
            try:
                with open(idx_path, "r", encoding="utf-8") as f:
                    idx_data = json.load(f)
                if isinstance(idx_data, dict):
                    present_lower = {fn.lower() for fn in entries}
                    for pid_k, rec in idx_data.items():
                        if not isinstance(rec, dict):
                            continue
                        rec_files = [str(rf).lower() for rf in (rec.get("files") or [])]
                        if not rec_files or any(rf in present_lower for rf in rec_files):
                            if pid_k:
                                project_ids.add(str(pid_k).lower())
                            sl = str(rec.get("slug") or "").lower()
                            if sl:
                                exact_tokens.add(sl)
                                exact_tokens.add(self._normalize_mod_token(sl))
            except Exception:
                pass

        # 2. Scan filenames + fast zip header read of fabric.mod.json / quilt.mod.json for .jar files
        for fname in entries:
            fl = fname.lower()
            if fl.endswith(".disabled"):
                continue
            stem = fl
            for ext in (".jar", ".zip"):
                if stem.endswith(ext):
                    stem = stem[: -len(ext)]
            compact_fn = self._normalize_mod_token(stem)
            if compact_fn:
                compact_names.add(compact_fn)
            # Also add the leading base token before version digits (e.g. "iris-fabric-1.8.8" -> "iris")
            base_part = re.split(r"[-_+](?:fabric|forge|neoforge|quilt|mc|v?\d)", stem, maxsplit=1)[0]
            base_tok = self._normalize_mod_token(base_part)
            if len(base_tok) >= 3:
                exact_tokens.add(base_tok)

            if fl.endswith(".jar"):
                fpath = os.path.join(sub_dir, fname)
                try:
                    with zipfile.ZipFile(fpath, "r") as zf:
                        znames = set(zf.namelist())
                        if "fabric.mod.json" in znames:
                            meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                            mid = str(meta.get("id") or "").strip().lower()
                            mname = str(meta.get("name") or "").strip().lower()
                            if mid:
                                exact_tokens.add(mid)
                                exact_tokens.add(self._normalize_mod_token(mid))
                            if mname:
                                exact_tokens.add(self._normalize_mod_token(mname))
                        elif "quilt.mod.json" in znames:
                            meta = json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="ignore"))
                            ql = meta.get("quilt_loader") or {}
                            mid = str(ql.get("id") or "").strip().lower()
                            mname = str((ql.get("metadata") or {}).get("name") or "").strip().lower()
                            if mid:
                                exact_tokens.add(mid)
                                exact_tokens.add(self._normalize_mod_token(mid))
                            if mname:
                                exact_tokens.add(self._normalize_mod_token(mname))
                except Exception:
                    pass

        self._mod_installed_cache[sub_dir] = (cache_sig, project_ids, exact_tokens, compact_names)
        return project_ids, exact_tokens, compact_names, len(entries)

    def _is_hit_installed(self, hit: Dict[str, Any], sigs: Tuple[set, set, set, int]) -> bool:
        project_ids, exact_tokens, compact_names, _cnt = sigs
        pid = str(hit.get("project_id") or "").strip().lower()
        if pid and pid in project_ids:
            return True
        slug = str(hit.get("slug") or "").strip().lower()
        title = str(hit.get("title") or "").strip().lower()
        slug_c = self._normalize_mod_token(slug)
        title_c = self._normalize_mod_token(title)

        # Exact match against fabric.mod.json IDs, names, or recorded slugs
        if slug and slug in exact_tokens:
            return True
        if slug_c and slug_c in exact_tokens:
            return True
        if title_c and title_c in exact_tokens:
            return True

        # Common Modrinth slug aliases (e.g. "iris" vs "iris-shaders", "ferrite-core" vs "ferritecore")
        for cand in (slug_c, title_c):
            if not cand or len(cand) < 4:
                continue
            for fn_c in compact_names:
                if fn_c.startswith(cand) or (len(cand) >= 6 and cand in fn_c):
                    return True
            # Handle "<name>shaders" / "<name>mod" suffixes (e.g. "irisshaders" -> "iris")
            for suf in ("shaders", "mod", "fabric"):
                if cand.endswith(suf) and len(cand) - len(suf) >= 4:
                    trimmed = cand[: -len(suf)]
                    if trimmed in exact_tokens or any(fn_c.startswith(trimmed) for fn_c in compact_names):
                        return True
        return False

    @staticmethod
    def _record_installed_mod_index(target_dir: str, pid: str, slug: str, files: list) -> None:
        if not target_dir or not pid:
            return
        idx_path = os.path.join(target_dir, ".lowcore_mod_index.json")
        data: Dict[str, Any] = {}
        try:
            if os.path.isfile(idx_path):
                with open(idx_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
            data[str(pid)] = {
                "slug": str(slug or ""),
                "files": [os.path.basename(str(fp)) for fp in (files or [])],
            }
            os.makedirs(target_dir, exist_ok=True)
            with open(idx_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _fetch_mods(self, reset: bool = True) -> None:
        if self._mod_source != "Modrinth":
            return
        inst = self._modhub_instance()
        mc_ver = str(inst.get("version", "1.21.4"))
        loader = str(inst.get("loader", "Fabric"))
        query = self.mod_search_in.text().strip()
        cache_key = (self._mod_type, self._mod_category, query.lower(), mc_ver, loader)

        self._mod_request_seq += 1
        req_seq = self._mod_request_seq

        if reset:
            self._mod_offset = 0
            cached = self._mod_query_cache.get(cache_key)
            if cached is not None:
                self._mod_query_cache.move_to_end(cache_key)
                c_hits, c_total = cached
                self._mod_hits = list(c_hits)
                self._mod_total_hits = int(c_total)
                self._mod_offset = len(self._mod_hits)
                self.btn_load_more.setVisible(self._mod_offset < c_total)
                self._render_mod_hits()
                return
            self._mod_hits = []
            self._clear_mod_grid()
            self.mod_status_lbl.setText(f"Searching Modrinth for {inst.get('name', 'Instance')} ({mc_ver} {loader})...")
            self.btn_load_more.hide()

        w = ModHubFetchWorker(
            query=query,
            category=self._mod_category,
            mc_version=mc_ver,
            loader=loader,
            project_type=self._mod_type,
            offset=self._mod_offset,
            limit=12,
            append=(not reset),
            parent=self,
        )
        self._mod_worker = w
        w.results_ready.connect(
            lambda hits, total, append, s=req_seq, ck=cache_key: self._on_mods_ready(hits, total, append, s, ck)
        )
        w.failed.connect(
            lambda err, s=req_seq: self.mod_status_lbl.setText(f"Modrinth search failed: {err}")
            if s == self._mod_request_seq else None
        )

        def _cleanup_mod_worker(worker=w) -> None:
            if self._mod_worker is worker:
                self._mod_worker = None
            worker.deleteLater()

        w.finished.connect(_cleanup_mod_worker)
        w.start()

    def _on_mods_ready(
        self,
        hits: List[Dict[str, Any]],
        total: int,
        append: bool,
        req_seq: int = 0,
        cache_key: Optional[Tuple[str, str, str, str, str]] = None,
    ) -> None:
        if req_seq and req_seq != self._mod_request_seq:
            return
        if append:
            self._mod_hits.extend(hits)
        else:
            self._mod_hits = list(hits)
        self._mod_total_hits = total
        self._mod_offset = len(self._mod_hits)
        if cache_key is not None and not append:
            self._mod_query_cache[cache_key] = (list(self._mod_hits), int(total))
            self._mod_query_cache.move_to_end(cache_key)
            while len(self._mod_query_cache) > 24:
                self._mod_query_cache.popitem(last=False)
        self.btn_load_more.setVisible(self._mod_offset < total)
        self._render_mod_hits()

    def _target_subfolder_for_type(self) -> str:
        return {"mod": "mods", "shader": "shaderpacks", "resourcepack": "resourcepacks"}.get(self._mod_type, "mods")

    def _render_mod_hits(self) -> None:
        self._cancel_icon_batch_worker()
        self._mod_icon_labels.clear()
        self._mod_cards.clear()

        inst = self._modhub_instance()
        inst_name = str(inst.get("name", "Instance"))
        sub_dir = os.path.join(inst.get("path", ""), self._target_subfolder_for_type())
        sigs = self._get_installed_mod_signatures(sub_dir)
        installed_folder_cnt = sigs[3]

        t = self._theme
        ac = self._accent
        ink = t.get("accent_text") or _contrast_ink(ac)
        ac_hov = t.get("accent_hover") or _hex_to_qcolor(ac).lighter(112).name()
        is_light = bool(t.get("is_light", False))
        btn_outline = "rgba(15, 23, 42, 0.30)" if is_light else "rgba(255, 255, 255, 0.34)"
        is_list = (self._mod_view_mode == "list")
        cols = 1 if is_list else 3
        pending_icons: List[Tuple[str, str]] = []
        matched_installed = 0

        installed_txt = self._clean_installed_label(self._tr("ui_installed", "✓ Installed"))
        install_txt = self._tr("ui_install", "+ Install")
        read_more_txt = self._tr("ui_read_more", "Read more")
        downloads_word = self._tr("ui_downloads", "downloads")
        by_word = self._tr("ui_by", "by")
        open_modrinth_tip = self._tr("ui_open_modrinth", "Open on Modrinth")

        self.mod_grid_host.setUpdatesEnabled(False)
        try:
            while self.mod_grid.count():
                item = self.mod_grid.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for c_i in range(3):
                self.mod_grid.setColumnStretch(c_i, 1 if c_i < cols else 0)

            bolt_fallback = make_vector_pixmap("bolt", ac, 20)
            icon_box_css = (
                f"background: {t.get('input_bg', '#0D1117')}; "
                f"border: 1px solid {t.get('border', '#1F2937')}; border-radius: 10px;"
            )
            title_css = f"color: {t.get('text', '#F8FAFC')}; background: transparent;"
            sub_css = f"color: {t.get('text_sub', '#94A3B8')}; background: transparent;"
            desc_css = f"color: {t.get('text_sub', '#CBD5E1')}; background: transparent;"
            installed_btn_css = (
                "QPushButton { background: rgba(16, 185, 129, 0.18); color: #34D399; "
                "border: 1.5px solid rgba(16, 185, 129, 0.62); border-radius: 8px; padding: 0 12px; font-weight: 800; }"
            )
            install_btn_css = (
                f"QPushButton {{ background: {ac}; color: {ink}; border: 1.5px solid {btn_outline}; "
                f"border-radius: 8px; padding: 0 14px; font-weight: 800; }}"
                f"QPushButton:hover {{ background: {ac_hov}; border-color: {ink}; }}"
            )

            for idx, hit in enumerate(self._mod_hits):
                slug = hit.get("slug", "")
                pid = hit.get("project_id", "")
                title = hit.get("title", "Item")
                author = hit.get("author", "Author")
                desc = hit.get("description", "")
                dls = _format_downloads(hit.get("downloads", 0))
                is_installed = self._is_hit_installed(hit, sigs)
                if is_installed:
                    matched_installed += 1

                card = ModHubCard(t, list_mode=is_list)
                self._mod_cards[pid] = card

                icon_lbl = QLabel()
                icon_lbl.setFixedSize(46, 46)
                icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                icon_lbl.setStyleSheet(icon_box_css)
                icon_lbl.setPixmap(bolt_fallback)
                icon_lbl._has_real_icon = False

                icon_url = hit.get("icon_url", "")
                if icon_url:
                    cached = self.pix_cache.get("modhub", pid, 46, 46)
                    if cached:
                        icon_lbl.setPixmap(cached)
                        icon_lbl._has_real_icon = True
                        cached_blur = self.pix_cache.get("modhub_blur", pid, 32, 20)
                        if cached_blur:
                            card.set_blurred_pixmap(cached_blur)
                        else:
                            card.set_icon_pixmap(cached)
                    else:
                        self._mod_icon_labels[pid] = icon_lbl
                        pending_icons.append((pid, icon_url))

                t_lbl = QLabel(title)
                t_lbl.setFont(_make_font(11, 800))
                t_lbl.setStyleSheet(title_css)
                a_lbl = QLabel(f"{by_word} {author}")
                a_lbl.setFont(_make_font(8, 600))
                a_lbl.setStyleSheet(sub_css)

                d_lbl = QLabel(desc[:108] + ("…" if len(desc) > 108 else ""))
                d_lbl.setWordWrap(True)
                d_lbl.setFont(_make_font(9, 500))
                d_lbl.setStyleSheet(desc_css)

                dl_lbl = QLabel(f"{dls} {downloads_word}")
                dl_lbl.setFont(_make_font(8, 700))
                dl_lbl.setStyleSheet(sub_css)

                act = QPushButton(installed_txt if is_installed else install_txt)
                act.setEnabled(not is_installed)
                act.setCursor(Qt.CursorShape.ArrowCursor if is_installed else Qt.CursorShape.PointingHandCursor)
                act.setFixedHeight(32)
                act.setStyleSheet(installed_btn_css if is_installed else install_btn_css)
                act.clicked.connect(lambda _c=False, h=hit, btn=act: self._install_mod(h, btn))

                read_btn = QPushButton(read_more_txt)
                read_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                read_btn.setFixedHeight(32)
                read_btn.setFont(_make_font(8, 700))
                read_btn.setStyleSheet(
                    f"QPushButton {{ background: {_rgba_css(t.get('pill_bg', '#161D29'), 0.85)}; "
                    f"color: {t.get('text', '#F8FAFC')}; border: 1px solid {t.get('border', '#1F2937')}; "
                    f"border-radius: 8px; padding: 0 10px; }}"
                    f"QPushButton:hover {{ border-color: {self._accent}; color: {self._accent}; }}"
                )
                read_btn.clicked.connect(
                    lambda _c=False, h=hit, btn=act, inst_flag=is_installed, ilbl=icon_lbl: self._open_mod_details(h, btn, inst_flag, ilbl)
                )

                if is_list:
                    rl = QHBoxLayout(card)
                    rl.setContentsMargins(14, 12, 14, 12)
                    rl.setSpacing(12)
                    rl.addWidget(icon_lbl)
                    info = QVBoxLayout()
                    info.setSpacing(3)
                    hdr_r = QHBoxLayout()
                    hdr_r.setSpacing(8)
                    hdr_r.addWidget(t_lbl)
                    hdr_r.addWidget(a_lbl)
                    hdr_r.addStretch(1)
                    info.addLayout(hdr_r)
                    info.addWidget(d_lbl)
                    info.addWidget(dl_lbl)
                    rl.addLayout(info, 1)
                    rl.addWidget(read_btn)
                    if slug:
                        web_btn = IconTileButton("globe", open_modrinth_tip, size=32, icon_px=16, frosted=True)
                        web_btn.set_accent(self._accent)
                        ptype_url = self._mod_type
                        web_btn.clicked.connect(lambda _c=False, s=slug, pt=ptype_url: webbrowser.open(f"https://modrinth.com/{pt}/{s}"))
                        rl.addWidget(web_btn)
                    rl.addWidget(act)
                else:
                    cl = QVBoxLayout(card)
                    cl.setContentsMargins(14, 14, 14, 14)
                    cl.setSpacing(8)
                    top = QHBoxLayout()
                    top.setSpacing(10)
                    top.addWidget(icon_lbl)
                    meta = QVBoxLayout()
                    meta.setSpacing(2)
                    meta.addWidget(t_lbl)
                    meta.addWidget(a_lbl)
                    top.addLayout(meta, 1)
                    cl.addLayout(top)
                    d_lbl.setMaximumHeight(42)
                    cl.addWidget(d_lbl)
                    cl.addStretch(1)
                    foot = QHBoxLayout()
                    foot.setSpacing(6)
                    foot.addWidget(dl_lbl)
                    foot.addStretch(1)
                    foot.addWidget(read_btn)
                    if slug:
                        web_btn = IconTileButton("globe", open_modrinth_tip, size=32, icon_px=16, frosted=True)
                        web_btn.set_accent(self._accent)
                        ptype_url = self._mod_type
                        web_btn.clicked.connect(lambda _c=False, s=slug, pt=ptype_url: webbrowser.open(f"https://modrinth.com/{pt}/{s}"))
                        foot.addWidget(web_btn)
                    foot.addWidget(act)
                    cl.addLayout(foot)

                self.mod_grid.addWidget(card, idx // cols, idx % cols)
        finally:
            self.mod_grid_host.setUpdatesEnabled(True)

        folder_label = {
            "mod": self._tr("ui_mods", "Mods").lower(),
            "shader": self._tr("ui_shaders", "Shaders").lower(),
            "resourcepack": self._tr("ui_packs", "Packs").lower(),
        }.get(self._mod_type, "items")
        showing_txt = self._tr(
            "ui_mod_showing",
            "Showing {shown} of {total} compatible items",
            shown=len(self._mod_hits),
            total=_format_downloads(self._mod_total_hits),
        )
        in_inst_txt = self._tr(
            "ui_mod_installed_in",
            "{count} {kind} installed in {inst}",
            count=installed_folder_cnt,
            kind=folder_label,
            inst=inst_name,
        )
        self.mod_status_lbl.setText(
            f"{showing_txt}  •  {in_inst_txt}"
            + (f" ({matched_installed})" if matched_installed else "")
        )
        try:
            sub_mtime = os.path.getmtime(sub_dir) if os.path.isdir(sub_dir) else -1.0
        except OSError:
            sub_mtime = -1.0
        self._mod_last_render_sig = (
            self._modhub_instance_key(inst),
            sub_mtime,
            self._active_theme_name,
            self._accent,
            self._mod_type,
            self._mod_view_mode,
            self._current_lang_code(),
        )

        if pending_icons:
            batch_seq = self._icon_batch_seq
            bw = ModIconBatchWorker(batch_seq, pending_icons, target_px=46, parent=self)
            bw.icon_ready.connect(self._on_mod_icon_batch_ready)

            def _cleanup_bw(worker=bw) -> None:
                if self._icon_batch_worker is worker:
                    self._icon_batch_worker = None
                worker.deleteLater()

            bw.finished.connect(_cleanup_bw)
            self._icon_batch_worker = bw
            bw.start()

    def _on_mod_icon_batch_ready(self, batch_seq: int, pid: str, img: QImage, blur_img: QImage) -> None:
        pm = QPixmap.fromImage(img)
        blur_pm = QPixmap.fromImage(blur_img)
        self.pix_cache.put("modhub", pid, 46, 46, pm)
        self.pix_cache.put("modhub_blur", pid, 32, 20, blur_pm)
        if batch_seq != self._icon_batch_seq:
            return
        lbl = self._mod_icon_labels.get(pid)
        if lbl is not None:
            try:
                lbl.setPixmap(pm)
                lbl._has_real_icon = True
            except RuntimeError:
                pass
        if pid and pid == self._mod_detail_pid and self._mod_detail_refs and "icon" in self._mod_detail_refs:
            try:
                self._mod_detail_refs["icon"].setPixmap(
                    pm.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
            except RuntimeError:
                pass
        card = self._mod_cards.get(pid)
        if card is not None:
            try:
                card.set_blurred_pixmap(blur_pm)
            except RuntimeError:
                pass

    def _open_mod_details(
        self,
        hit: Dict[str, Any],
        install_btn: QPushButton,
        is_installed: bool,
        icon_lbl: Optional[QLabel] = None,
    ) -> None:
        pid = hit.get("project_id", "")
        slug = hit.get("slug", "") or pid
        title = hit.get("title", "Item")
        author = hit.get("author", "Author")
        summary = hit.get("description", "")
        dls = _format_downloads(hit.get("downloads", 0))
        cats = [str(c).replace("-", " ").title() for c in (hit.get("categories") or [])[:5]]
        icon_pm = self.pix_cache.get("modhub", pid, 46, 46)
        if (icon_pm is None or icon_pm.isNull()) and icon_lbl is not None and getattr(icon_lbl, "_has_real_icon", False):
            try:
                lbl_pm = icon_lbl.pixmap()
                if lbl_pm is not None and not lbl_pm.isNull():
                    icon_pm = lbl_pm
            except RuntimeError:
                pass
        ptype_url = self._mod_type

        self._mod_detail_seq += 1
        seq = self._mod_detail_seq
        self._mod_detail_pid = pid
        refs = self.modal.show_mod_detail(
            title=title,
            author=author,
            summary=summary or "Loading full project details from Modrinth…",
            downloads=dls,
            icon_pm=icon_pm,
            categories=cats,
            is_installed=is_installed or (not install_btn.isEnabled()),
            on_install=lambda h=hit, b=install_btn: self._install_mod(h, b),
            on_open_web=lambda s=slug, pt=ptype_url: webbrowser.open(f"https://modrinth.com/{pt}/{s}"),
        )
        self._mod_detail_refs = refs

        need_icon = icon_pm is None or icon_pm.isNull()
        w = ModProjectDetailWorker(
            seq,
            slug,
            fallback_desc=summary,
            icon_url=hit.get("icon_url", ""),
            need_icon=need_icon,
            parent=self,
        )
        w.ready.connect(self._on_mod_detail_loaded)
        w.finished.connect(w.deleteLater)
        self._mod_detail_worker = w
        w.start()

    def _on_mod_detail_loaded(self, seq: int, body: str, tags: str, meta: str, icon_img: QImage) -> None:
        if seq != self._mod_detail_seq or not self._mod_detail_refs:
            return
        refs = self._mod_detail_refs
        try:
            if body and "body" in refs:
                refs["body"].setText(body)
            if tags and "tags" in refs:
                refs["tags"].setText(tags)
                refs["tags"].show()
            if meta and "sub" in refs:
                cur_sub = refs["sub"].text()
                if meta not in cur_sub:
                    refs["sub"].setText(f"{cur_sub}  ·  {meta}")
            if not icon_img.isNull() and "icon" in refs:
                refs["icon"].setPixmap(QPixmap.fromImage(icon_img))
        except RuntimeError:
            pass

    def _on_mod_icon_ready(self, pid: str, img: QImage) -> None:
        pm = QPixmap.fromImage(img)
        self.pix_cache.put("modhub", pid, 46, 46, pm)
        lbl = self._mod_icon_labels.get(pid)
        if lbl is not None:
            try:
                lbl.setPixmap(pm)
            except RuntimeError:
                pass
        card = self._mod_cards.get(pid)
        if card is not None:
            try:
                card.set_icon_image(img)
            except RuntimeError:
                pass

    def _install_mod(self, hit: Dict[str, Any], btn: QPushButton) -> None:
        slug = hit.get("slug", "")
        title = hit.get("title", "Item")
        if self._mod_type == "mod":
            from core.full_optimizer import get_server_risk_warning
            risk = get_server_risk_warning(slug, title)
            if risk:
                self.modal.show_message(
                    title="Multiplayer Ban-Risk Advisory",
                    body=(
                        f"{title} may be disallowed or flagged by anticheats on some multiplayer servers:\n\n"
                        f"• {risk}\n\nWould you still like to install this mod?"
                    ),
                    icon_kind="shield",
                    tone="warn",
                    buttons=[
                        ("Cancel", "secondary", lambda: None),
                        ("Install Anyway", "danger", lambda: self._begin_mod_install(hit, btn)),
                    ],
                )
                return
        self._begin_mod_install(hit, btn)

    def _begin_mod_install(self, hit: Dict[str, Any], btn: QPushButton) -> None:
        title = hit.get("title", "Item")
        pid = hit.get("project_id", "")
        slug = hit.get("slug", "")
        inst = self._modhub_instance()
        inst_name = str(inst.get("name", "Instance"))
        target_dir = os.path.join(inst.get("path", ""), self._target_subfolder_for_type())
        try:
            btn.setEnabled(False)
            btn.setText("Installing...")
        except RuntimeError:
            return

        w = ModInstallWorker(
            project_id=pid,
            mc_version=str(inst.get("version", "1.21.4")),
            loader=str(inst.get("loader", "Fabric")),
            target_dir=target_dir,
            parent=self,
        )
        w.status.connect(lambda m: self.mod_status_lbl.setText(m))
        w.done.connect(
            lambda _pid, files, b=btn, td=target_dir, p=pid, sl=slug, iname=inst_name: self._on_mod_installed(
                b, title, files, td, p, sl, iname
            )
        )
        w.failed.connect(lambda _pid, err, b=btn: self._on_mod_install_err(b, title, err))

        def _cleanup_install_w(worker=w) -> None:
            if worker in self._mod_install_workers:
                self._mod_install_workers.remove(worker)
            worker.deleteLater()

        w.finished.connect(_cleanup_install_w)
        self._mod_install_workers.append(w)
        w.start()

    def _on_mod_installed(
        self,
        btn: QPushButton,
        title: str,
        files: list,
        target_dir: str = "",
        pid: str = "",
        slug: str = "",
        inst_name: str = "",
    ) -> None:
        self._record_installed_mod_index(target_dir, pid, slug, files)
        self._mod_installed_cache.clear()
        self._dir_count_cache.clear()
        self._mod_last_render_sig = None
        self._home_dirty = True
        try:
            btn.setText(self._clean_installed_label(self._tr("ui_installed", "✓ Installed")))
            btn.setEnabled(False)
            btn.setStyleSheet(
                "QPushButton { background: rgba(16, 185, 129, 0.18); color: #34D399; "
                "border: 1.5px solid rgba(16, 185, 129, 0.62); border-radius: 8px; padding: 0 12px; font-weight: 800; }"
            )
        except RuntimeError:
            pass
        where = f" ({inst_name})" if inst_name else ""
        self.mod_status_lbl.setText(f"{self._tr('ui_installed', 'Installed')} {title}{where} ({len(files)}).")
        self._show_toast(f"{title}{where}")
        if self.stack.currentIndex() == 0:
            self._refresh_home(animate_hero=False)

    def _on_mod_install_err(self, btn: QPushButton, title: str, err: str) -> None:
        try:
            btn.setText(self._tr("ui_install", "+ Install"))
            btn.setEnabled(True)
        except RuntimeError:
            pass
        self.mod_status_lbl.setText(f"Failed to install {title}: {err}")

    # ------------------------------------------------------------------ Full Optimizer & Risky Mod Cleanup

    def _optimize_selected_instance(self) -> None:
        if self._is_worker_running(self._opt_worker):
            return
        self._opt_worker = None
        inst = self._current_instance()
        hb = _get_horizon_bridge()
        if hb and hb.is_horizon_instance(inst):
            self.modal.show_message(
                "Horizon Native Runtime",
                "Horizon (Rust) runs natively and does not use Java FPS optimization mods.",
                icon_kind="bolt",
                tone="info",
            )
            return

        self.modal.show_message(
            title="LowCore 1-Click FPS Optimizer",
            body=(
                f"Install LowCore's curated optimization suite into '{inst.get('name', 'Instance')}' "
                f"(MC {inst.get('version', '1.21.4')} {inst.get('loader', 'Fabric')})?\n\n"
                "Safe Multiplayer Mode (Recommended) skips mods like Debugify & BadOptimizations "
                "that can trigger strict server anticheats."
            ),
            icon_kind="bolt",
            tone="accent",
            width=520,
            buttons=[
                ("Cancel", "secondary", lambda: None),
                ("Include Singleplayer Mods", "danger", lambda: self._start_full_optimize(inst, True)),
                ("Safe Multiplayer Boost", "primary", lambda: self._start_full_optimize(inst, False)),
            ],
        )

    def _start_full_optimize(self, inst: dict, include_risky: bool, launch_after: bool = False) -> None:
        self._opt_launch_after = bool(launch_after)
        self.launch_progress_wrap.show()
        self.launch_bar.reset_for_run("Running LowCore FPS Optimizer...")
        self.launch_bar.setValue(5)
        self.launch_status_lbl.setText("Running LowCore FPS Optimizer...")

        w = FullOptimizeWorker(
            self.base_dir,
            inst,
            include_risky=include_risky,
            disable_lowcore_mod=bool(self.cfg.data.get("disable_lowcore_mod", False)),
            parent=self,
        )
        self._opt_worker = w
        w.progress.connect(lambda m, pct: (self.launch_status_lbl.setText(m), self.launch_bar.setStageText(m), self.launch_bar.setValue(pct)))
        w.done.connect(self._on_opt_done)
        w.failed.connect(self._on_opt_err)

        def _cleanup_opt_w(worker=w) -> None:
            if self._opt_worker is worker:
                self._opt_worker = None
            worker.deleteLater()

        w.finished.connect(_cleanup_opt_w)
        w.start()

    def _on_opt_done(self, res: dict) -> None:
        launch_now = self._opt_launch_after
        self._opt_launch_after = False
        self.launch_progress_wrap.hide()
        added = len(res.get("installed") or [])
        skipped = len(res.get("already_present") or [])
        self._load_instances()
        self._refresh_all_views(animate_hero=False)
        if launch_now:
            self._show_toast(f"Installed {added} FPS optimization mod(s) — launching Minecraft!")
            QTimer.singleShot(120, lambda: self._launch_selected(skip_first_opt=True))
            return
        self.modal.show_message(
            "Optimization Complete",
            f"Installed {added} new optimization mod(s) ({skipped} already installed, zero duplicates).",
            icon_kind="bolt",
            tone="accent",
        )

    def _on_opt_err(self, err: str) -> None:
        self._opt_launch_after = False
        self.launch_progress_wrap.hide()
        self.modal.show_message("Optimization Failed", err, icon_kind="shield", tone="danger")

    def _scan_and_clean_risky_mods(self) -> None:
        from core.full_optimizer import scan_instances_for_risky_mods
        hits = scan_instances_for_risky_mods(self._instances)
        if not hits:
            self._show_toast("All clear — no anticheat-risky mods found!")
            return
        self._prompt_risky_mod_cleanup(hits)

    def _prompt_risky_mod_cleanup(self, hits: List[dict]) -> None:
        lines: List[str] = []
        for h in hits[:12]:
            inst_nm = h.get("instance_name") or "Instance"
            mod_nm = h.get("mod_name") or h.get("slug") or ""
            file_nm = h.get("file_name") or h.get("filename") or ""
            if mod_nm and file_nm and mod_nm.lower() not in file_nm.lower():
                label = f"{mod_nm} ({file_nm})"
            else:
                label = mod_nm or file_nm or "Unknown Mod"
            reason = h.get("reason") or "May trigger strict multiplayer anticheats."
            lines.append(f"• {inst_nm}: {label} — {reason}")
        if len(hits) > 12:
            lines.append(f"...and {len(hits) - 12} more.")

        def _do_remove() -> None:
            from core.full_optimizer import remove_risky_mods_from_instances
            removed = remove_risky_mods_from_instances(hits)
            self._mod_installed_cache.clear()
            self._refresh_all_views(animate_hero=False)
            self._show_toast(f"Safely removed {removed} risky mod file(s)!")

        self.modal.show_message(
            title="Multiplayer Ban-Risk Mod Cleanup (v1.3.4)",
            body=(
                "Some older LowCore updates installed optimization mods that may trigger "
                "anticheats on certain multiplayer servers:\n\n"
                + "\n".join(lines)
                + "\n\nWould you like LowCore to safely remove these mods now?"
            ),
            icon_kind="shield",
            tone="warn",
            width=540,
            buttons=[
                ("Keep Mods", "secondary", lambda: None),
                ("Remove Safely", "primary", _do_remove),
            ],
        )

    # ------------------------------------------------------------------ Launching & Instance Actions

    def _mark_instance_first_opt_asked(self, inst: dict) -> None:
        inst["first_launch_opt_asked"] = True
        inst_path = inst.get("path", "")
        if inst_path:
            prompted = self.cfg.data.setdefault("opt_prompted_instances", {})
            if isinstance(prompted, dict):
                prompted[os.path.normcase(os.path.abspath(inst_path))] = True
            _cfg_save(self.cfg)
            cfg_file = os.path.join(inst_path, "instance.json")
            try:
                if os.path.isfile(cfg_file):
                    with open(cfg_file, "w", encoding="utf-8") as f:
                        json.dump(inst, f, indent=4)
            except Exception:
                pass

    def _launch_selected(self, _checked: bool = False, *, skip_first_opt: bool = False) -> None:
        if self._is_worker_running(self._launch_worker) or self._is_worker_running(self._opt_worker):
            return
        if not self._is_tos_accepted():
            self._open_tos_modal(
                require_acceptance=True,
                after_accept=lambda: self._launch_selected(skip_first_opt=skip_first_opt),
            )
            return
        self._launch_worker = None
        account = _cfg_get_active_account(self.cfg)
        if not account:
            self.modal.show_message(
                "Account Required",
                "Sign in with Microsoft or add a Cracked profile before launching Minecraft.",
                icon_kind="shield",
                tone="info",
                buttons=[
                    ("Later", "secondary", lambda: None),
                    ("Open Accounts", "primary", self._open_accounts),
                ],
            )
            return

        inst = self._current_instance()

        # Issue 3: Ask optimization question on first-ever launch of a Java instance
        hb = _get_horizon_bridge()
        is_horizon = bool(hb and hb.is_horizon_instance(inst))
        if not skip_first_opt and not is_horizon:
            inst_path = inst.get("path", "")
            norm_key = os.path.normcase(os.path.abspath(inst_path)) if inst_path else ""
            prompted_map = self.cfg.data.get("opt_prompted_instances") or {}
            already_asked = bool(inst.get("first_launch_opt_asked")) or (
                isinstance(prompted_map, dict) and bool(prompted_map.get(norm_key))
            )
            if not already_asked:
                self._mark_instance_first_opt_asked(inst)
                self.modal.show_message(
                    title="Optimize Instance Before First Launch?",
                    body=(
                        f"This is your first time launching '{inst.get('name', 'Instance')}' "
                        f"(MC {inst.get('version', '1.21.4')} {inst.get('loader', 'Fabric')}).\n\n"
                        "Would you like LowCore to install its Safe Multiplayer FPS Optimization suite "
                        "before launching for smoother frames? (Skips anticheat-risky mods.)"
                    ),
                    icon_kind="bolt",
                    tone="accent",
                    width=540,
                    buttons=[
                        ("Launch Without Optimizing", "secondary", lambda: self._launch_selected(skip_first_opt=True)),
                        ("Include Singleplayer Mods", "danger", lambda: self._start_full_optimize(inst, True, launch_after=True)),
                        ("Safe Boost & Play", "primary", lambda: self._start_full_optimize(inst, False, launch_after=True)),
                    ],
                )
                return

        is_pro = self._is_premium_user()
        starting_txt = self._tr("ui_launching", "Launching...")
        self.hero_launch_btn.set_busy(True, starting_txt)
        if self.instances_page is not None:
            self.insp_launch_btn.set_busy(True, starting_txt)
        if self.detail_page is not None:
            self.det_launch_btn.set_busy(True, starting_txt)
        self.launch_progress_wrap.show()
        self.launch_bar.reset_for_run(f"Preparing {inst.get('name', 'Instance')}...")
        self.launch_bar.setValue(6)
        self.launch_status_lbl.setText(f"Preparing {inst.get('name', 'Instance')}...")

        w = LaunchWorker(self.base_dir, inst, account, self.cfg.data, is_premium=is_pro, parent=self)
        self._launch_worker = w
        w.progress.connect(self._on_launch_progress)
        w.log_line.connect(self._on_log_line)
        w.refreshed_account.connect(lambda acc: _cfg_put_account(self.cfg, acc, set_active=True))
        w.launched.connect(self._on_game_started)
        w.finished_session.connect(self._on_game_exited)
        w.error.connect(self._on_launch_error)

        def _cleanup_launch_w(worker=w) -> None:
            if self._launch_worker is worker:
                self._launch_worker = None
            worker.deleteLater()

        w.finished.connect(_cleanup_launch_w)
        w.start()

    def _kill_running_game(self) -> None:
        if self._launch_worker is None:
            return
        try:
            if self._launch_worker.kill_game():
                self.launch_status_lbl.setText("Terminating game process...")
                self.launch_bar.setStageText("Terminating game process...")
                self._show_toast("Terminating running Minecraft process...")
        except RuntimeError:
            self._launch_worker = None

    def _on_launch_progress(self, msg: str, pct: int) -> None:
        self.launch_status_lbl.setText(msg)
        self.launch_bar.setStageText(msg)
        self.launch_bar.setValue(max(0, min(100, pct)))

    def _on_log_line(self, line: str) -> None:
        self._log_lines.append(line)
        if len(self._log_lines) > 500:
            self._log_lines = self._log_lines[-350:]
        if self.detail_page is not None and hasattr(self, "logs_view"):
            self.logs_view.appendPlainText(line)
        if self.console_page is not None:
            self.console_page.append_line(line)

    def _enter_low_ram_idle_mode(self) -> None:
        """User-approved Low-RAM Idle Mode: pauses animations, releases GPU/RAM buffers, and minimizes cleanly."""
        self.hero_canvas.set_ambient_active(False)
        if self._rgb_timer.isActive():
            self._rgb_timer.stop()
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_window_active(False)
        self.hero_canvas.release_buffers()
        self.pix_cache.clear_all()
        _trim_process_memory()
        behavior = str(self.cfg.data.get("launcher_behavior") or self.cfg.data.get("on_launch_behavior") or "ask").lower()
        if behavior == "close":
            QTimer.singleShot(250, self._quit_application)
        elif behavior in ("tray", "minimize_to_tray", "ask") and self.tray:
            self.hide()
        else:
            self.showMinimized()

    def _prompt_launch_idle_mode(self) -> None:
        if not self.isVisible():
            return
        self.modal.show_message(
            title="Enter Low-RAM Idle Mode?",
            body=(
                "Minecraft assets finished loading and the game is starting now.\n\n"
                "Would you like LowCore to enter Low-RAM Idle Mode (minimizes cleanly and pauses "
                "background animations to free up RAM for Minecraft), or keep LowCore open?"
            ),
            icon_kind="bolt",
            tone="accent",
            width=520,
            buttons=[
                ("Keep Launcher Open", "secondary", lambda: None),
                ("Enter Low-RAM Idle Mode", "primary", self._enter_low_ram_idle_mode),
            ],
        )

    def _on_game_started(self, _proc: Any, _t0: float) -> None:
        running_txt = self._tr("ui_running", "Running")
        self.hero_launch_btn.set_busy(True, running_txt)
        if self.instances_page is not None:
            self.insp_launch_btn.set_busy(True, running_txt)
        if self.detail_page is not None:
            self.det_launch_btn.set_busy(True, running_txt)
        self.hero_kill_btn.show()
        self.launch_bar.setStageText("Minecraft is running!")
        self.launch_bar.setValue(100)
        self.launch_bar.setActive(False)

        rpc_priv = self._get_rpc_privacy_options()
        is_pro = self._is_premium_user()
        rpc_cls = _get_discord_rpc_cls()
        if rpc_cls:
            if rpc_priv["rpc_enabled"]:
                try:
                    inst = self._current_instance()
                    acc = _cfg_get_active_account(self.cfg) or {}
                    custom_txt = str(self.cfg.data.get("custom_rpc_status") or self.cfg.data.get("pro_rpc_text") or "").strip() if is_pro else ""
                    spotify_on = bool(self.cfg.data.get("pro_spotify_rpc_enabled", self.cfg.data.get("pro_spotify_enabled", True))) if is_pro else False
                    rpc_cls.get_instance().set_game_presence(
                        version=inst.get("version", ""),
                        loader=inst.get("loader", ""),
                        instance_name=inst.get("name", ""),
                        custom_state=custom_txt,
                        is_premium=is_pro,
                        spotify_enabled=spotify_on,
                        player_name=acc.get("name", ""),
                        player_uuid=acc.get("id", ""),
                        account_type=acc.get("type", "offline"),
                        privacy=rpc_priv,
                    )
                except Exception:
                    pass
            else:
                try:
                    rpc_cls.shutdown()
                except Exception:
                    pass

        # Auto-redirect to Console tab once assets finish loading & game starts (default True; configurable in Settings)
        if bool(self.cfg.data.get("auto_open_console_on_launch", True)):
            self._switch_tab(5, animate=True)

        # NEVER force LowCore into idle mode — ask the user first (unless explicitly set to Keep Open)
        behavior = str(self.cfg.data.get("launcher_behavior") or self.cfg.data.get("on_launch_behavior") or "ask").lower()
        if behavior == "keep":
            self._show_toast("Minecraft launched! LowCore will stay open.")
        else:
            QTimer.singleShot(260, self._prompt_launch_idle_mode)

    def _on_game_exited(self, inst_name: str, elapsed_sec: int) -> None:
        self.stats.record_session(inst_name, elapsed_sec)
        self.hero_launch_btn.set_busy(False)
        if self.instances_page is not None:
            self.insp_launch_btn.set_busy(False)
        if self.detail_page is not None:
            self.det_launch_btn.set_busy(False)
        self.hero_kill_btn.hide()
        self.launch_progress_wrap.hide()
        if not self.isVisible():
            self._restore_from_tray()
        self._refresh_detail_view()
        self._sync_discord_menu_rpc()

    def _on_launch_error(self, err: str) -> None:
        self.hero_launch_btn.set_busy(False)
        if self.instances_page is not None:
            self.insp_launch_btn.set_busy(False)
        if self.detail_page is not None:
            self.det_launch_btn.set_busy(False)
        self.hero_kill_btn.hide()
        self.launch_progress_wrap.hide()
        self.modal.show_message("Launch Failed", err, icon_kind="shield", tone="danger")

    def _select_instance_by_path(self, target_path: str) -> None:
        if not target_path or not self._instances:
            return
        norm_t = os.path.normcase(os.path.normpath(target_path))
        for i, item in enumerate(self._instances):
            p = str(item.get("path") or "").strip()
            if p and os.path.normcase(os.path.normpath(p)) == norm_t:
                self._selected_idx = i
                self._detail_inst_idx = i
                self._save_selected_instance()
                return

    def _apply_instance_custom_image(self, inst_path: str, src_path: Optional[str]) -> bool:
        """Copies a chosen custom cover image into the instance folder (or removes it when src_path == '')."""
        if src_path is None or not inst_path or not os.path.isdir(inst_path):
            return False
        cfg_file = os.path.join(inst_path, "instance.json")
        meta: Dict[str, Any] = {}
        if os.path.isfile(cfg_file):
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    meta = json.load(f) or {}
            except Exception:
                meta = {}

        # Remove older copied cover files inside the instance directory
        try:
            for fn in os.listdir(inst_path):
                if fn.startswith("lowcore_cover"):
                    old_fp = os.path.join(inst_path, fn)
                    if os.path.isfile(old_fp) and (not src_path or os.path.abspath(old_fp) != os.path.abspath(src_path)):
                        try:
                            os.remove(old_fp)
                        except OSError:
                            pass
        except OSError:
            pass

        if src_path and os.path.isfile(src_path):
            ext = os.path.splitext(src_path)[1].lower() or ".png"
            dest = os.path.join(inst_path, f"lowcore_cover_{int(time.time() * 1000)}{ext}")
            shutil.copy2(src_path, dest)
            meta["custom_image"] = dest
        else:
            meta.pop("custom_image", None)

        meta["path"] = inst_path
        tmp_file = cfg_file + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=4)
        os.replace(tmp_file, cfg_file)
        for sc in ("hero", "dock", "grid", "inspector"):
            self.pix_cache.purge_scope(sc)
        return True

    def _create_new_instance(self) -> None:
        def _on_create(name: str, ver: str, loader: str, custom_img: Optional[str] = None) -> None:
            created = self.instance_mgr.create_instance(name, ver, loader)
            cpath = str(created.get("path") or "")
            if custom_img:
                try:
                    self._apply_instance_custom_image(cpath, custom_img)
                except Exception:
                    pass
            self._load_instances()
            self._select_instance_by_path(cpath)
            self._fetch_version_art_for_instances([ver])
            self._refresh_all_views(animate_hero=True)
            self._show_toast(f"Created instance '{name}'")

        self.modal.show_instance_editor(None, VersionsFetchWorker, _on_create)

    def _edit_selected_instance(self) -> None:
        inst = self._current_instance()

        def _on_save(name: str, ver: str, loader: str, custom_img: Optional[str] = None) -> None:
            try:
                updated = self.instance_mgr.update_instance(inst.get("path", ""), name, ver, loader)
                new_path = str(updated.get("path") or inst.get("path", ""))
                if custom_img is not None:
                    self._apply_instance_custom_image(new_path, custom_img)
                self._load_instances()
                self._select_instance_by_path(new_path)
                self._fetch_version_art_for_instances([ver])
                self._refresh_all_views(animate_hero=False)
                self._show_toast(f"Updated '{name}'")
            except Exception as exc:
                self.modal.show_message("Edit Failed", str(exc), icon_kind="shield", tone="danger")

        self.modal.show_instance_editor(inst, VersionsFetchWorker, _on_save)

    def _open_importer(self) -> None:
        imp = _get_importer()
        self.modal.show_importer(self.instance_mgr, imp, self._on_imported_instances)

    def _on_imported_instances(self, created: list) -> None:
        self._load_instances()
        self._fetch_version_art_for_instances()
        self._refresh_all_views(animate_hero=False)
        self._show_toast(f"Imported {len(created)} instance(s) into LowCore!")

    def _save_instance_ram(self) -> None:
        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]
        val = int(self.inst_ram_cb.currentData() or 0)
        if val <= 0:
            inst.pop("ram_mb", None)
            toast_msg = "Instance RAM reset to Global Launcher Default"
        else:
            inst["ram_mb"] = val
            toast_msg = f"Instance RAM set to {val} MB"
        cfg_file = os.path.join(inst.get("path", ""), "instance.json")
        try:
            with open(cfg_file, "w", encoding="utf-8") as f:
                json.dump(inst, f, indent=4)
            self._show_toast(toast_msg)
            self._refresh_all_views(animate_hero=False)
        except Exception as exc:
            self.modal.show_message("Save Failed", str(exc), icon_kind="shield", tone="danger")

    def _save_instance_jvm_args(self) -> None:
        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]
        raw = self.inst_jvm_in.toPlainText().strip() if hasattr(self, "inst_jvm_in") else ""
        if not raw:
            inst.pop("custom_jvm_args", None)
            toast_msg = "Instance Java arguments reset to Global Launcher Default"
        else:
            inst["custom_jvm_args"] = raw
            toast_msg = "Saved custom Java arguments for this instance"
        cfg_file = os.path.join(inst.get("path", ""), "instance.json")
        try:
            with open(cfg_file, "w", encoding="utf-8") as f:
                json.dump(inst, f, indent=4)
            self._show_toast(toast_msg)
            self._refresh_all_views(animate_hero=False)
        except Exception as exc:
            self.modal.show_message("Save Failed", str(exc), icon_kind="shield", tone="danger")

    def _pick_instance_cover_image(self, idx: Optional[int] = None) -> None:
        if not self._instances:
            return
        target_idx = self._selected_idx if idx is None else int(idx)
        target_idx = max(0, min(target_idx, len(self._instances) - 1))
        inst = self._instances[target_idx]
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Choose Custom Image for '{inst.get('name', 'Instance')}'",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if not path or not os.path.isfile(path):
            return
        try:
            inst_path = str(inst.get("path") or "")
            self._apply_instance_custom_image(inst_path, path)
            self._load_instances()
            self._refresh_all_views(animate_hero=False)
            self._show_toast(f"Custom image saved for '{inst.get('name', 'Instance')}'!")
        except Exception as exc:
            self.modal.show_message("Cover Image Error", str(exc), icon_kind="shield", tone="danger")

    def _reset_instance_cover_image(self, idx: Optional[int] = None) -> None:
        if not self._instances:
            return
        target_idx = self._selected_idx if idx is None else int(idx)
        target_idx = max(0, min(target_idx, len(self._instances) - 1))
        inst = self._instances[target_idx]
        try:
            inst_path = str(inst.get("path") or "")
            self._apply_instance_custom_image(inst_path, "")
            self._load_instances()
            self._refresh_all_views(animate_hero=False)
            self._show_toast("Reset instance image to official Mojang default.")
        except Exception as exc:
            self.modal.show_message("Reset Failed", str(exc), icon_kind="shield", tone="danger")

    def _delete_detail_instance(self) -> None:
        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]

        def _confirm_del() -> None:
            self.instance_mgr.delete_instance(inst.get("path", ""))
            self._selected_idx = 0
            self.cfg.data["selected_instance_path"] = ""
            self.cfg.data["selected_instance_name"] = ""
            self._load_instances()
            self._save_selected_instance()
            self._switch_tab(1)
            self._refresh_all_views(animate_hero=False)
            self._show_toast("Instance deleted.")

        self.modal.show_message(
            title="Delete Instance",
            body=f"Permanently delete '{inst.get('name', 'Instance')}' along with its mods, configs, and worlds?",
            icon_kind="trash",
            tone="danger",
            buttons=[
                ("Cancel", "secondary", lambda: None),
                ("Delete Permanently", "danger", _confirm_del),
            ],
        )

    def _open_folder_path(self, base_path: str, sub: str = "") -> None:
        if not base_path:
            return
        path = os.path.join(base_path, sub) if sub else base_path
        os.makedirs(path, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                from core.optimization import OptimizationEngine
                subprocess.Popen(["xdg-open", path], env=OptimizationEngine.clean_subprocess_env())
        except Exception as exc:
            self._show_toast(f"Could not open folder: {exc}")

    def _open_selected_instance_folder(self, sub: str = "") -> None:
        inst = self._current_instance()
        self._open_folder_path(str(inst.get("path", "") or ""), sub)

    def _open_detail_folder(self, sub: str = "") -> None:
        inst = self._instances[max(0, min(self._detail_inst_idx, len(self._instances) - 1))]
        self._open_folder_path(str(inst.get("path", "") or ""), sub)

    def _save_logs_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save Launch Log", "lowcore_log.txt", "Text Files (*.txt)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.logs_view.toPlainText())
                self._show_toast("Launch log saved!")
            except Exception as exc:
                self.modal.show_message("Save Failed", str(exc), icon_kind="shield", tone="danger")

    def _open_accounts(self) -> None:
        self._open_settings("accounts")

    def _open_settings(self, section: str = "general") -> None:
        if self.stack.currentIndex() == 7 and section == "general":
            self._switch_tab(self._prev_tab_before_settings)
            return
        self._ensure_settings_page().select_section(section)
        self._switch_tab(7)

    def _on_accounts_updated(self) -> None:
        if self.wardrobe_page is not None:
            self.wardrobe_page.refresh_profile(force=True)
        self._refresh_profile_chip()
        self._hydrate_home_character_from_cache()
        if self.settings_page is not None:
            self.settings_page._refresh_accounts_ui(force=True)
        self._sync_discord_menu_rpc()

    def _preview_language(self, lang_code: str) -> None:
        self._preview_lang_override = str(lang_code or "en").strip() or "en"
        self._apply_language_texts()

    def _apply_language_to_instances_page(self) -> None:
        if self.instances_page is None:
            return
        if hasattr(self, "inst_back_btn"):
            self.inst_back_btn.setText(" " + self._tr("ui_back_home", "Back to Home"))
        if hasattr(self, "inst_imp_btn"):
            self.inst_imp_btn.setText(" " + self._tr("ui_import", "Import"))
        if hasattr(self, "new_inst_btn"):
            self.new_inst_btn.setText(" " + self._tr("ui_new_instance", "New Instance"))
            self.new_inst_btn.setVisible(True)
        if hasattr(self, "inst_hdr"):
            self.inst_hdr.setText(self._tr("ui_nav_instances", "Instances"))
        if hasattr(self, "insp_banner"):
            self.insp_banner.set_change_label(self._tr("ui_change_image", "Change Image"))
        if hasattr(self, "insp_set_img_btn"):
            self.insp_set_img_btn.setText(" " + self._tr("ui_custom_image", "Custom Image"))
        if hasattr(self, "insp_reset_img_btn"):
            self.insp_reset_img_btn.setText(self._tr("ui_reset_art", "Reset Art"))
        if hasattr(self, "insp_desc"):
            self.insp_desc.setText(
                self._tr(
                    "ui_insp_desc",
                    "Isolated profile tuned for low-end PCs with fast startup, Safe Multiplayer optimization, and clean memory limits.",
                )
            )
        if hasattr(self, "insp_ver_key_lbl"):
            self.insp_ver_key_lbl.setText(self._tr("ui_version", "Version"))
        if hasattr(self, "insp_opt_btn"):
            self.insp_opt_btn.setText(" " + self._tr("ui_optimize_fps", "Optimize FPS"))
        if hasattr(self, "insp_edit_btn"):
            self.insp_edit_btn.setText(self._tr("ui_edit", "Edit"))
        if hasattr(self, "insp_info_hdr"):
            self.insp_info_hdr.setText(self._tr("ui_instance_info", "INSTANCE INFO"))
        if hasattr(self, "insp_folders_hdr"):
            self.insp_folders_hdr.setText(self._tr("ui_quick_folders", "QUICK FOLDERS"))
        for kl, ikey, ititle in getattr(self, "_insp_info_keys", []):
            kl.setText(self._tr(ikey, ititle))
        for fb, _fico, ikey, flbl in getattr(self, "_insp_folder_btns", []):
            fb.setText(" " + self._tr(ikey, flbl))
        if hasattr(self, "insp_launch_btn"):
            self.insp_launch_btn.set_idle_label(self._tr("ui_launch", "Launch"))
        if hasattr(self, "insp_cfg_btn"):
            self.insp_cfg_btn.setText(self._tr("ui_configure_arrow", "Configure →"))
        self._refresh_instances_view()

    def _apply_language_to_modhub_page(self) -> None:
        if self.modhub_page is None:
            return
        if hasattr(self, "modhub_title_lbl"):
            self.modhub_title_lbl.setText(self._tr("ui_nav_modhub", "Mod Hub"))
        if hasattr(self, "mod_inst_tag"):
            self.mod_inst_tag.setText(self._tr("ui_instance_caps", "INSTANCE"))
        if hasattr(self, "mod_search_in"):
            self.mod_search_in.setPlaceholderText(self._tr("ui_search_ph", "Search optimization, PvP, shaders..."))
        type_map = {
            "mod": self._tr("ui_mods", "Mods"),
            "shader": self._tr("ui_shaders", "Shaders"),
            "resourcepack": self._tr("ui_packs", "Packs"),
        }
        for k, b in getattr(self, "_type_btns", {}).items():
            if k in type_map:
                b.setText(type_map[k])
        if hasattr(self, "modhub_cat_hdr"):
            self.modhub_cat_hdr.setText(self._tr("ui_categories_caps", "CATEGORIES"))
        cat_map = {
            "All": ("ui_cat_all", "All"),
            "Optimization": ("ui_cat_opt", "Optimization"),
            "Library": ("ui_cat_lib", "Library"),
            "PvP": ("ui_cat_pvp", "PvP"),
            "Visuals": ("ui_cat_vis", "Visuals"),
            "Utility": ("ui_cat_util", "Utility"),
            "World Gen": ("ui_cat_world", "World Gen"),
        }
        for ck, cb in getattr(self, "_cat_buttons", {}).items():
            tkey, tdef = cat_map.get(ck, ("", ck))
            cb.setText(self._tr(tkey, tdef))
        if hasattr(self, "btn_load_more"):
            self.btn_load_more.setText(self._tr("ui_load_more", "Load More"))
        if self._mod_hits and self.stack.currentIndex() == 2:
            self._render_mod_hits()

    def _apply_language_to_detail_page(self) -> None:
        if self.detail_page is None:
            return
        if hasattr(self, "det_back_btn"):
            self.det_back_btn.setText(" " + self._tr("ui_back", "Back"))
        if hasattr(self, "det_launch_btn"):
            self.det_launch_btn.set_idle_label(self._tr("ui_launch", "Launch"))
        sub_specs = [
            ("ui_subtab_overview", "Overview"),
            ("ui_mods", "Mods"),
            ("ui_folder_shaders", "Shader Packs"),
            ("ui_folder_rpacks", "Resource Packs"),
            ("ui_subtab_logs", "Logs"),
            ("ui_subtab_settings", "Settings"),
        ]
        for idx, (skey, sdef) in enumerate(sub_specs):
            if idx < len(self.detail_sub_tabs):
                self.detail_sub_tabs[idx].setText(self._tr(skey, sdef))
                self.detail_sub_tabs[idx].updateGeometry()
        kpi_map = {
            "playtime": ("ui_kpi_playtime", "Total Playtime"),
            "sessions": ("ui_kpi_sessions", "Sessions"),
            "avg": ("ui_kpi_avg", "Avg / Session"),
            "days": ("ui_kpi_days", "Active Days"),
            "servers": ("ui_kpi_servers", "Servers Joined"),
        }
        for k, kl in getattr(self, "_kpi_title_labels", {}).items():
            tkey, tdef = kpi_map.get(k, ("", k))
            kl.setText(self._tr(tkey, tdef))
        if hasattr(self, "det_act_title"):
            self.det_act_title.setText(self._tr("ui_chart_activity", "Activity by Day / Hour"))
        if hasattr(self, "btn_act_day"):
            self.btn_act_day.setText(self._tr("ui_day", "Day"))
        if hasattr(self, "btn_act_hr"):
            self.btn_act_hr.setText(self._tr("ui_hour", "Hour"))
        if hasattr(self, "det_trend_title"):
            self.det_trend_title.setText(self._tr("ui_chart_trend", "Playtime Trend"))
        for fname, ilbl in getattr(self, "_folder_info_labels", {}).items():
            ilbl.setText(self._tr("ui_installed_files_in", "Installed files in /{folder}", folder=fname))
        if hasattr(self, "det_btn_scan"):
            self.det_btn_scan.setText(" " + self._tr("ui_clean_risky", "Clean Risky Mods"))
        if hasattr(self, "det_btn_browse"):
            self.det_btn_browse.setText(" " + self._tr("ui_browse_modhub", "Browse Mod Hub"))
        for b in getattr(self, "_folder_open_btns", {}).values():
            b.setText(" " + self._tr("ui_open_folder", "Open Folder"))
        if hasattr(self, "det_btn_copy"):
            self.det_btn_copy.setText(self._tr("ui_copy_log", "Copy Log"))
        if hasattr(self, "det_btn_save"):
            self.det_btn_save.setText(self._tr("ui_save_log", "Save Log..."))
        if hasattr(self, "inst_ram_lbl"):
            self.inst_ram_lbl.setText(self._tr("ui_inst_ram_title", "Instance Memory Allocation (RAM Override)"))
        if hasattr(self, "det_btn_save_ram"):
            self.det_btn_save_ram.setText(self._tr("ui_save_inst_ram", "Save Instance RAM"))
        if hasattr(self, "inst_jvm_lbl"):
            self.inst_jvm_lbl.setText(self._tr("ui_inst_jvm_title", "Java (JVM) Arguments Override"))
        if hasattr(self, "det_btn_clear_jvm"):
            self.det_btn_clear_jvm.setText(self._tr("ui_clear", "Clear"))
        if hasattr(self, "det_btn_save_jvm"):
            self.det_btn_save_jvm.setText(self._tr("ui_save_inst_jvm", "Save Java Args"))
        if hasattr(self, "inst_jvm_in"):
            self.inst_jvm_in.setPlaceholderText(
                self._tr(
                    "ui_inst_jvm_ph",
                    "Optional per-instance Java flags (e.g. -Xms512M -Xmx2G -XX:+UseG1GC ...) — leave blank to use Global Settings",
                )
            )
        if hasattr(self, "det_btn_rename"):
            self.det_btn_rename.setText(self._tr("ui_rename_ver", "Rename / Change Version"))
        if hasattr(self, "det_btn_delete"):
            self.det_btn_delete.setText(" " + self._tr("ui_delete_inst", "Delete Instance"))
        if hasattr(self, "det_art_title"):
            self.det_art_title.setText(self._tr("ui_cover_art_title", "Instance Cover Artwork"))
        if hasattr(self, "det_art_sub"):
            self.det_art_sub.setText(
                self._tr(
                    "ui_cover_art_sub",
                    "By default, LowCore displays the official Mojang release artwork for this Minecraft version. You can also upload any custom PNG, JPG, or WEBP banner.",
                )
            )
        if hasattr(self, "btn_pick_cover_art"):
            self.btn_pick_cover_art.setText(" " + self._tr("ui_choose_custom_img", "Choose Custom Image..."))
        if hasattr(self, "det_btn_reset_art"):
            self.det_btn_reset_art.setText(self._tr("ui_reset_mojang_art", "Reset to Mojang Default"))

    def _apply_language_texts(self) -> None:
        i18n_mod = _get_i18n_mod()
        if i18n_mod is None:
            return
        try:
            lang = self._current_lang_code()
            i18n_mod.I18n.set_language(lang)
            tab_labels = [
                self._tr("ui_nav_home", "Home"),
                self._tr("ui_nav_instances", "Instances"),
                self._tr("ui_nav_modhub", "Mod Hub"),
                self._tr("ui_nav_wardrobe", "Wardrobe"),
                self._tr("ui_nav_stats", "Stats"),
                self._tr("ui_nav_replays", "Replays"),
                self._tr("ui_nav_console", "Console"),
                self._tr("ui_nav_premium", "Premium & Donations"),
            ]
            for i, lbl in enumerate(tab_labels):
                if i < len(self.nav_tabs) and lbl:
                    self.nav_tabs[i].setText(lbl)
                    self.nav_tabs[i].updateGeometry()
            if hasattr(self, "discord_nav_btn"):
                self.discord_nav_btn.setText(self._tr("ui_nav_discord", "Discord"))
                self.discord_nav_btn.setToolTip(self._tr("ui_tip_discord", "Join the official LowCore Discord community"))
                self.discord_nav_btn.updateGeometry()
            if hasattr(self, "btn_alerts"):
                self.btn_alerts.setToolTip(self._tr("ui_tip_notifications", "Notifications & Changelog"))
            if hasattr(self, "btn_settings"):
                self.btn_settings.setToolTip(self._tr("ui_tip_settings", "Settings"))

            # Home View Translations
            if hasattr(self, "biome_tag_lbl"):
                self.biome_tag_lbl.setText(self._tr("ui_backdrop", "BACKDROP"))
            if hasattr(self, "home_biome_cb"):
                cur_b = str(self.home_biome_cb.currentData() or self.cfg.data.get("home_biome") or "instance_art")
                self._populate_home_biome_options(cur_b)
            if hasattr(self, "hero_launch_btn"):
                self.hero_launch_btn.set_idle_label(self._tr("ui_launch", "Launch"))
            if hasattr(self, "hero_opt_btn"):
                self.hero_opt_btn.setToolTip(self._tr("ui_tip_optimize", "1-Click Full FPS Optimizer (Safe Multiplayer Mode)"))
            if hasattr(self, "hero_cfg_btn"):
                self.hero_cfg_btn.setToolTip(self._tr("ui_tip_configure", "Configure Instance"))
            if hasattr(self, "hero_import_icon_btn"):
                self.hero_import_icon_btn.setToolTip(self._tr("ui_tip_import", "Import External Instance"))
            if hasattr(self, "home_dock_title"):
                self.home_dock_title.setText(self._tr("ui_instances_caps", "INSTANCES"))
            if hasattr(self, "home_new_btn"):
                self.home_new_btn.setText(" " + self._tr("ui_new", "New"))
            if hasattr(self, "home_import_btn"):
                self.home_import_btn.setText(" " + self._tr("ui_import", "Import"))
            if hasattr(self, "spotify_bar"):
                self.spotify_bar.apply_language(self._tr)
            if hasattr(self, "update_banner_notes_btn"):
                self.update_banner_notes_btn.setText(self._tr("ui_details", "Details"))
            if hasattr(self, "update_banner_btn"):
                self.update_banner_btn.setText(self._tr("ui_update_now", "Update Now"))

            self._mod_last_render_sig = None
            self._refresh_profile_chip()
            self._refresh_home(animate_hero=False)
            self._apply_language_to_instances_page()
            self._apply_language_to_modhub_page()
            self._apply_language_to_detail_page()
            if self.console_page is not None:
                self.console_page.apply_language()
            if self.wardrobe_page is not None:
                self.wardrobe_page.apply_language()
            if self.replay_page is not None:
                self.replay_page.apply_language()
            if self.premium_page is not None:
                self.premium_page.apply_language()
            if self.settings_page is not None:
                self.settings_page.apply_language()
        except Exception:
            pass

    def _sync_spotify_visibility(self) -> None:
        """Spotify Spinning Vinyl Card & Spotify RPC are strictly Premium-only."""
        if not hasattr(self, "spotify_bar"):
            return
        is_pro = self._is_premium_user()
        show_bar = is_pro and bool(self.cfg.data.get("show_spotify_bar", True))
        self.spotify_bar.setVisible(show_bar)
        self.spotify_bar.set_rpc_enabled(is_pro and self._get_rpc_privacy_options()["rpc_enabled"])

    def _on_settings_saved(self) -> None:
        self._preview_lang_override = None
        self.base_dir = self.cfg.get("game_dir") or self.base_dir
        self.instance_mgr = InstanceManager(self.base_dir)
        self._load_instances()
        self._apply_theme_styles()
        self._apply_language_texts()
        self._sync_home_biome_for_tier()
        self._refresh_all_views(animate_hero=False)
        self._sync_spotify_visibility()
        self._sync_discord_menu_rpc()
        # Keep Settings & Premium RPC/Spotify controls synced with each other
        cur_tab = self.stack.currentIndex() if hasattr(self, "stack") else -1
        if self.settings_page is not None and cur_tab != 7:
            self.settings_page.sync_from_config()
        if self.premium_page is not None and cur_tab != 6:
            self.premium_page.sync_from_config()
        if self.wardrobe_page is not None:
            if hasattr(self.wardrobe_page, "_reload_cape_presets"):
                self.wardrobe_page._reload_cape_presets()
            if hasattr(self.wardrobe_page, "_reload_pro_cosmetics_ui"):
                self.wardrobe_page._reload_pro_cosmetics_ui()
        _trim_process_memory()

    def _show_notifications(self) -> None:
        self.btn_alerts.set_dot(False)
        anchor_x = self.btn_alerts.mapTo(self.shell_frame, QPoint(self.btn_alerts.width(), 0)).x()
        self.notif_drawer.toggle(self._notifications, V134_CHANGELOG, anchor_x)

    # ------------------------------------------------------------------ Frameless Rounded Resizable Window & Lifecycle

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _detect_resize_edges(self, local_pos: QPoint) -> Qt.Edge:
        if self.isMaximized():
            return Qt.Edge(0)
        m = self._resize_margin
        x, y, w, h = local_pos.x(), local_pos.y(), self.width(), self.height()
        edges = Qt.Edge(0)
        if x <= m:
            edges |= Qt.Edge.LeftEdge
        elif x >= w - m:
            edges |= Qt.Edge.RightEdge
        if y <= m:
            edges |= Qt.Edge.TopEdge
        elif y >= h - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _cursor_for_edges(self, edges: Qt.Edge) -> Qt.CursorShape:
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def eventFilter(self, watched: Any, event: Any) -> bool:
        # Ultra-fast exit for >99% of Qt events so long sessions stay 100% lag-free
        et = event.type()
        if et != QEvent.Type.MouseMove and et != QEvent.Type.MouseButtonPress:
            return False
        try:
            if not self.isVisible() or self.isMaximized():
                return False
            if isinstance(watched, QWidget) and watched.window() is self:
                if et == QEvent.Type.MouseMove:
                    if self._resize_edges == Qt.Edge(0) and not (event.buttons() & Qt.MouseButton.LeftButton):
                        gpos = event.globalPosition().toPoint()
                        lpos = self.mapFromGlobal(gpos)
                        edges = self._detect_resize_edges(lpos)
                        if edges != self._last_cursor_edges:
                            self._last_cursor_edges = edges
                            if edges != Qt.Edge(0):
                                self.setCursor(self._cursor_for_edges(edges))
                            else:
                                self.unsetCursor()
                else:
                    if event.button() == Qt.MouseButton.LeftButton:
                        gpos = event.globalPosition().toPoint()
                        lpos = self.mapFromGlobal(gpos)
                        edges = self._detect_resize_edges(lpos)
                        if edges != Qt.Edge(0):
                            self._drag_pos = None
                            self._begin_resize_guard()
                            wh = self.windowHandle()
                            if wh is not None and wh.startSystemResize(edges):
                                return True
                            self._resize_edges = edges
                            self._resize_start_pos = gpos
                            self._resize_start_geom = self.geometry()
                            return True
        except Exception:
            pass
        return False

    def _begin_resize_guard(self) -> None:
        """Pauses ALL animated 3D/Wardrobe/vinyl/RGB timers while dragging window edges for zero-lag resizing."""
        if not self._is_resizing:
            self._is_resizing = True
            if self._rgb_timer.isActive():
                self._rgb_timer.stop()
            if hasattr(self, "hero_canvas"):
                self.hero_canvas.set_resizing(True)
            if hasattr(self, "spotify_bar"):
                self.spotify_bar.set_resizing(True)
            if self.wardrobe_page is not None:
                self.wardrobe_page.set_resizing(True)
        self._resize_settle_timer.start()

    def _on_resize_settled(self) -> None:
        self._is_resizing = False
        if hasattr(self, "hero_canvas"):
            self.hero_canvas.set_resizing(False)
        if hasattr(self, "spotify_bar"):
            self.spotify_bar.set_resizing(False)
        if self.wardrobe_page is not None:
            self.wardrobe_page.set_resizing(False)
        if self._rgb_stops and self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            if not self._rgb_timer.isActive():
                self._rgb_timer.start()
        if hasattr(self, "modal") and self.modal.isVisible():
            self.modal.sync_bounds()
        if self.onboarding is not None and self.onboarding.isVisible():
            self.onboarding.sync_bounds()

    # ------------------------------------------------------------------ Terms of Service, Warnings & First-Time Onboarding

    def _is_tos_accepted(self) -> bool:
        return bool(self.cfg.data.get("tos_accepted", False)) and (
            str(self.cfg.data.get("tos_version", "")) == TOS_VERSION
        )

    def _open_tos_modal(
        self,
        require_acceptance: bool = False,
        after_accept: Optional[Any] = None,
    ) -> None:
        already = self._is_tos_accepted()

        def _on_accept() -> None:
            self.cfg.data["tos_accepted"] = True
            self.cfg.data["tos_version"] = TOS_VERSION
            self.cfg.data["tos_accepted_at"] = int(time.time())
            _cfg_save(self.cfg)
            if self.settings_page is not None:
                self.settings_page.refresh_tos_status()
            if callable(after_accept):
                after_accept()

        def _on_decline() -> None:
            if require_acceptance:
                self._quit_application()

        self.modal.show_tos_dialog(
            disclaimer_text=LOWCORE_JAR_DISCLAIMER_TEXT,
            tos_text=LOWCORE_TOS_TEXT,
            already_accepted=already and not require_acceptance,
            require_acceptance=require_acceptance,
            tr_fn=self._tr,
            on_accept=_on_accept,
            on_decline=_on_decline,
        )

    def _confirm_disable_lowcore_warning(self) -> None:
        def _keep_enabled() -> None:
            if self.settings_page is not None:
                self.settings_page.revert_disable_lowcore()

        self.modal.show_message(
            title=self._tr("ui_disable_lowcore_modal_title", "Disable Bundled lowcore.jar?"),
            body=self._tr(
                "ui_disable_lowcore_modal_body",
                "Disabling lowcore.jar will:\n\n"
                "• Significantly decrease FPS and render/chunk optimizations\n"
                "• Remove the in-game R-Shift Mod Menu and R-Ctrl HUD Editor\n"
                "• Turn off built-in HUDs, custom font, and LowCore client tweaks\n\n"
                "Any bundled lowcore.jar in your instance /mods folder will be removed on next launch. "
                "You can re-enable this anytime in Settings.",
            ),
            icon_kind="shield",
            tone="warn",
            width=520,
            buttons=[
                (self._tr("ui_disable_lowcore_keep", "Keep Enabled"), "secondary", _keep_enabled),
                (self._tr("ui_disable_lowcore_confirm", "Disable lowcore.jar"), "danger", lambda: None),
            ],
        )

    def _maybe_run_risky_mod_startup_check(self) -> None:
        if self.cfg.data.get("v133_risk_checked") == APP_VERSION:
            return
        self.cfg.data["v133_risk_checked"] = APP_VERSION
        _cfg_save(self.cfg)
        try:
            from core.full_optimizer import scan_instances_for_risky_mods
            hits = scan_instances_for_risky_mods(self._instances)
        except Exception:
            hits = []
        if hits:
            self._prompt_risky_mod_cleanup(hits)

    def _maybe_start_first_run_onboarding(self) -> None:
        if not self._is_tos_accepted():
            self._open_tos_modal(
                require_acceptance=True,
                after_accept=self._continue_after_tos,
            )
            return
        if self.cfg.data.get("onboarding_completed"):
            return
        accounts = _cfg_get_accounts_dict(self.cfg)
        if accounts:
            # Existing returning player — mark completed silently so we don't interrupt them
            self.cfg.data["onboarding_completed"] = True
            _cfg_save(self.cfg)
            return
        # Brand-new clean download: set original LowCore Red & Black theme and open onboarding!
        self.cfg.data["theme_name"] = "Dark Mode"
        self.cfg.data["theme"] = "Dark Mode"
        _cfg_save(self.cfg)
        self._apply_theme_styles(theme_override="Dark Mode")
        self._ensure_onboarding().open_onboarding()

    def _continue_after_tos(self) -> None:
        self._maybe_start_first_run_onboarding()
        if self.onboarding is not None and self.onboarding.isVisible():
            return
        self._maybe_run_risky_mod_startup_check()
        if self._pending_update_info and (self._pending_update_info.get("available") or self._pending_update_info.get("update_available")):
            self._on_silent_update_found(self._pending_update_info, force_prompt=True)

    def _on_onboarding_account(self, acc: dict) -> None:
        _cfg_put_account(self.cfg, acc, set_active=True)
        self._on_accounts_updated()

    def _on_onboarding_create_instance(self, name: str, ver: str, loader: str) -> None:
        created = self.instance_mgr.create_instance(name, ver, loader)
        self._load_instances()
        self._select_instance_by_path(str(created.get("path") or ""))
        self._fetch_version_art_for_instances([ver])
        self._refresh_all_views(animate_hero=True)
        self._show_toast(f"Welcome to LowCore! Created '{name}'")

    def _on_onboarding_imported(self, created: list) -> None:
        self._load_instances()
        if created and isinstance(created[-1], dict) and created[-1].get("path"):
            self._select_instance_by_path(str(created[-1]["path"]))
        else:
            self._selected_idx = max(0, len(self._instances) - 1)
            self._save_selected_instance()
        self._fetch_version_art_for_instances()
        self._refresh_all_views(animate_hero=True)
        self._show_toast(f"Imported {len(created)} instance(s) into LowCore!")

    def _on_onboarding_finished(self) -> None:
        self.cfg.data["onboarding_completed"] = True
        _cfg_save(self.cfg)
        self._refresh_all_views(animate_hero=False)
        # If an update check finished while onboarding was open, show it now
        if self._pending_update_info and (self._pending_update_info.get("available") or self._pending_update_info.get("update_available")):
            self._on_silent_update_found(self._pending_update_info, force_prompt=True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._begin_resize_guard()
        if hasattr(self, "modal") and self.modal.isVisible():
            self.modal.sync_bounds()
        if self.onboarding is not None and self.onboarding.isVisible():
            self.onboarding.sync_bounds()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        et = event.type()
        if et == QEvent.Type.WindowStateChange:
            # Lightweight corner-radius sync ONLY — NEVER re-run full QSS/theme rebuild on minimize/maximize!
            rad = 0 if (self.isMaximized() or not getattr(self, "_supports_translucent", True)) else 16
            if hasattr(self, "shell_frame"):
                self.shell_frame.set_radius(rad)
            if hasattr(self, "hero_canvas"):
                self.hero_canvas.set_corner_radius(rad)
            if self.onboarding is not None:
                self.onboarding.set_radius(rad)
            win_live = not self.isMinimized() and self.isActiveWindow() and self.isVisible()
            active_now = self.stack.currentIndex() == 0 and win_live
            self.hero_canvas.set_ambient_active(active_now)
            if hasattr(self, "spotify_bar"):
                self.spotify_bar.set_window_active(win_live)
            if self.wardrobe_page is not None:
                self.wardrobe_page.set_window_active(win_live)
            if not win_live:
                if self._rgb_timer.isActive():
                    self._rgb_timer.stop()
                if hasattr(self, "_idle_trim_timer"):
                    self._idle_trim_timer.start()
            else:
                if hasattr(self, "_idle_trim_timer") and self._idle_trim_timer.isActive():
                    self._idle_trim_timer.stop()
                if self._rgb_stops and not self._rgb_timer.isActive():
                    self._rgb_timer.start()
        elif et == QEvent.Type.ActivationChange:
            win_live = self.isActiveWindow() and self.isVisible() and not self.isMinimized()
            active_now = self.stack.currentIndex() == 0 and win_live
            self.hero_canvas.set_ambient_active(active_now)
            if hasattr(self, "spotify_bar"):
                self.spotify_bar.set_window_active(win_live)
            if self.wardrobe_page is not None:
                self.wardrobe_page.set_window_active(win_live)
            if not win_live:
                if self._rgb_timer.isActive():
                    self._rgb_timer.stop()
                if hasattr(self, "_idle_trim_timer"):
                    self._idle_trim_timer.start()
            else:
                if hasattr(self, "_idle_trim_timer") and self._idle_trim_timer.isActive():
                    self._idle_trim_timer.stop()
                if self._rgb_stops and not self._rgb_timer.isActive():
                    self._rgb_timer.start()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edges = self._detect_resize_edges(pos)
            if edges != Qt.Edge(0):
                self._drag_pos = None
                self._begin_resize_guard()
                wh = self.windowHandle()
                if wh is not None and wh.startSystemResize(edges):
                    return
                self._resize_edges = edges
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                return
            if pos.y() <= 60:
                wh = self.windowHandle()
                if not self.isMaximized() and wh is not None and wh.startSystemMove():
                    return
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resize_edges != Qt.Edge(0) and self._resize_start_pos is not None and self._resize_start_geom is not None:
            now = time.monotonic()
            if (now - self._last_manual_resize_ts) < 0.014:
                return
            self._last_manual_resize_ts = now
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            g = QRect(self._resize_start_geom)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if self._resize_edges & Qt.Edge.LeftEdge:
                new_l = min(g.right() - min_w, g.left() + delta.x())
                g.setLeft(new_l)
            if self._resize_edges & Qt.Edge.RightEdge:
                g.setRight(max(g.left() + min_w, g.right() + delta.x()))
            if self._resize_edges & Qt.Edge.TopEdge:
                new_t = min(g.bottom() - min_h, g.top() + delta.y())
                g.setTop(new_t)
            if self._resize_edges & Qt.Edge.BottomEdge:
                g.setBottom(max(g.top() + min_h, g.bottom() + delta.y()))
            self.setGeometry(g)
            return

        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if self.isMaximized():
                ratio = event.position().x() / max(1, self.width())
                self.showNormal()
                self._drag_pos = QPoint(int(self.width() * ratio), 24)
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        if self._resize_edges != Qt.Edge(0):
            self._resize_edges = Qt.Edge(0)
            self._resize_start_pos = None
            self._resize_start_geom = None
            self._resize_settle_timer.start()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.position().y() <= 60:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)

    def _shutdown_all_threads(self) -> None:
        """Stop timers and gracefully cancel/wait on every QThread so Qt never aborts on exit."""
        if getattr(self, "_threads_shut_down", False):
            return
        self._threads_shut_down = True

        self._cancel_icon_batch_worker()
        for tmr_name in ("_idle_trim_timer", "_periodic_update_timer", "_rgb_timer"):
            tmr = getattr(self, tmr_name, None)
            if tmr is not None:
                try:
                    if tmr.isActive():
                        tmr.stop()
                except Exception:
                    pass

        for widget, method in (
            (getattr(self, "hero_canvas", None), "set_ambient_active"),
            (getattr(self, "hero_canvas", None), "shutdown"),
            (getattr(self, "spotify_bar", None), "shutdown"),
            (getattr(self, "wardrobe_page", None), "shutdown_workers"),
            (getattr(self, "replay_page", None), "shutdown_workers"),
            (getattr(self, "settings_page", None), "shutdown_workers"),
            (getattr(self, "onboarding", None), "shutdown_workers"),
            (getattr(self, "modal", None), "shutdown_workers"),
        ):
            if widget is not None and hasattr(widget, method):
                try:
                    if method == "set_ambient_active":
                        getattr(widget, method)(False)
                    else:
                        getattr(widget, method)()
                except Exception:
                    pass

        seen: set[int] = set()
        threads: List[QThread] = []

        def _add_thread(obj: Any) -> None:
            if isinstance(obj, QThread) and id(obj) not in seen:
                seen.add(id(obj))
                threads.append(obj)

        for attr in (
            "_launch_worker",
            "_opt_worker",
            "_mod_worker",
            "_icon_batch_worker",
            "_art_worker",
            "_wardrobe_prewarm",
            "_update_check_worker",
            "_update_apply_worker",
        ):
            _add_thread(getattr(self, attr, None))

        for lst_attr in ("_mod_install_workers", "_icon_workers"):
            for item in list(getattr(self, lst_attr, []) or []):
                _add_thread(item)

        try:
            for child_t in self.findChildren(QThread):
                _add_thread(child_t)
        except Exception:
            pass

        for t in threads:
            try:
                if hasattr(t, "cancel"):
                    t.cancel()
            except Exception:
                pass
            try:
                t.requestInterruption()
                t.quit()
            except RuntimeError:
                pass

        for t in threads:
            try:
                if not t.isRunning():
                    continue
                if t.wait(650):
                    continue
                # If a network socket call in a worker is still blocked past shutdown timeout,
                # detach it from the QWidget tree so ~QObject never destroys a running QThread.
                try:
                    t.terminate()
                    t.wait(200)
                except Exception:
                    pass
                if t.isRunning():
                    try:
                        t.setParent(None)
                        _DETACHED_THREADS.append(t)
                    except Exception:
                        pass
            except RuntimeError:
                pass

    def closeEvent(self, event) -> None:
        # Clicking ( X ) hides LowCore into ultra-low-RAM background idle tray mode by default
        close_mode = str(self.cfg.data.get("close_button_behavior") or "tray").lower()
        if (
            not self._force_quit
            and close_mode != "exit"
            and self.tray is not None
            and self.tray.isVisible()
        ):
            event.ignore()
            self._enter_background_idle_tray()
            return

        self._shutdown_all_threads()
        self._release_single_instance_socket()
        if self.tray is not None:
            try:
                self.tray.hide()
            except Exception:
                pass
        app = QApplication.instance()
        if app is not None:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass
        rpc_cls = _get_discord_rpc_cls()
        if rpc_cls:
            try:
                rpc_cls.shutdown()
            except Exception:
                pass
        super().closeEvent(event)
        if app is not None:
            app.quit()
