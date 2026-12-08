"""
LowCore Dedicated Main Tabs — Console, Premium (+ Horizon & Pro Tools), and Donations (PyQt6)

All three live directly in the main top navigation bar:
- ConsoleTabView: Live Minecraft output log with All/Errors/Warnings filters, Copy/Save/Clear, Kill Minecraft.
- PremiumTabView: All 6 classic LowCore Premium perks, LCX key activation, AND all Premium-exclusive features
  (1-Click Server Quick-Play Auto-Join + Ping, Hardware Auto-Tune, Horizon Rust Engine, Pro URL Capes).
- DonationsTabView: Classic LowCore Support & Donations hub (Discord #paid-donations + Instant Patreon + Redeem shortcut).
"""

from __future__ import annotations

from functools import lru_cache
import os
import socket
import time
import webbrowser
from typing import Any, Callable, Dict, List, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.license import LicenseManager
from core.optimization import OptimizationEngine
from ui.shell_overlays import AnimatedDropdown, AnimatedToggleSwitch

try:
    from core.i18n import I18n
except Exception:
    I18n = None

try:
    from core import horizon_bridge as hb
except Exception:
    hb = None


def _mt(key: str, fallback: str) -> str:
    if I18n is not None:
        try:
            val = I18n.t(key)
            if val and val != key:
                return val
        except Exception:
            pass
    return fallback


def _bt(text: str) -> str:
    return str(text).replace("&", "&&")


DISCORD_INVITE_URL = "https://discord.gg/VK8eZZY8T7"
PATREON_DONATE_URL = (
    "https://www.patreon.com/LowCoreLauncher/posts/support-my-work-174078024"
    "?utm_medium=clipboard_copy&utm_source=copyLink&utm_campaign=postshare_creator&utm_content=join_link"
)

PRO_PERKS = [
    ("globe", "ui_perk1_t", "ui_perk1_d", "Interactive 3D Minecraft Villages", "Explore live 3D Plains, Snowy, Desert, Taiga, Savanna & Cherry Grove villages with your standing 3D Minecraft character on Home."),
    ("sparkles", "ui_perk2_t", "ui_perk2_d", "In-Game Cosmetics Studio & .GIF Capes", "Unlock Animated Elytra Cape Sync, 3D Halo/Crown/Wings, Kill & Totem Pop FX, Hit Tint, Chroma Glint & .GIF capes (Replay Mod stays Free!)."),
    ("sliders", "ui_perk3_t", "ui_perk3_d", "Totem, Crystal HUDs & LC1 Codes", "Built-in Totem Pop Counter, Crystal Supply HUD & shareable LC1 Profile Codes."),
    ("play", "ui_perk4_t", "ui_perk4_d", "1-Click Server Quick-Launch", "Skip the title screen and connect straight into your favorite multiplayer server."),
    ("bolt", "ui_perk5_t", "ui_perk5_d", "Hardware Auto-Tune & Pro Kits", "Smart automatic RAM, GC, and CPU thread tuning matched to your PC hardware."),
    ("crown", "ui_perk6_t", "ui_perk6_d", "Custom Discord Status, Spotify RPC & Horizon", "Set a custom Discord status, show live Spotify tracks & vinyl card, and launch Horizon (Rust)."),
]

BADGE_ICON_STYLES: List[str] = [
    "Auto (Gold PRO)",
    "Classic White",
    "Crimson",
    "Chroma [PRO]",
    "Text Tag",
]

STORE_PACKS: List[Dict[str, Any]] = [
    {
        "id": "pro_lifetime",
        "icon": "crown",
        "eyebrow": "FLAGSHIP PASS  •  1-USE LCX KEY",
        "title": "LowCore PRO Lifetime Pass",
        "subtitle": "Unlocks every client perk, In-Game Cosmetics Studio, PRO themes, 3D villages, and Horizon permanently on 1 PC.",
        "accent": "#F59E0B",
        "included_in_pro": True,
        "cta_label": "Order PRO Key (Discord)",
        "order_text": "[LowCore Store] Request: LowCore PRO Lifetime Pass (1x LCX Access Key) — Please share #paid-donations checkout details.",
    },
    {
        "id": "cloak_drop",
        "icon": "sparkles",
        "eyebrow": "COSMETICS STUDIO  •  INCLUDED WITH PRO",
        "title": "In-Game Cosmetics Studio + .GIF Capes",
        "subtitle": "Unlock Animated Elytra Cape Sync, 3D Halo/Crown/Wings/Companion, Kill & Totem Pop FX, Custom Hit Tint, Chroma Glint & .GIF Capes (Zero-Lag Replay & static .PNG capes stay Free!).",
        "accent": "#EC4899",
        "included_in_pro": True,
        "pro_action": "wardrobe",
        "pro_cta": "Open Cosmetics Studio",
        "cta_label": "Get Cosmetics Unlock (Discord)",
        "order_text": "[LowCore Store] Request: LowCore PRO Key for In-Game Cosmetics Studio & Animated .GIF Capes — #paid-donations.",
    },
    {
        "id": "sovereign_badge",
        "icon": "shield",
        "eyebrow": "MULTIPLAYER FLAIR  •  INCLUDED WITH PRO",
        "title": "Sovereign In-Game Badge & [★ TAG]",
        "subtitle": "Display a custom [★ TAG], Golden Nameplate, Star Crown, or Chroma Glow beside your nametag & Tab list in-game.",
        "accent": "#10B981",
        "included_in_pro": True,
        "pro_action": "badge_studio",
        "pro_cta": "Customize Badge Below",
        "cta_label": "Get Badge Unlock (Discord)",
        "order_text": "[LowCore Store] Request: LowCore PRO Key for Sovereign In-Game Badge & Custom [TAG] — #paid-donations.",
    },
    {
        "id": "duo_bundle",
        "icon": "heart",
        "eyebrow": "SQUAD GIFT BUNDLE  •  2× LCX KEYS",
        "title": "PRO Duo Gift Bundle (2× Keys)",
        "subtitle": "Order 2 single-use LCX keys together for you and a teammate — works on Cracked & Microsoft profiles across Windows & Linux.",
        "accent": "#06B6D4",
        "included_in_pro": False,
        "cta_label": "Gift Bundle (Discord)",
        "order_text": "[LowCore Store] Request: PRO Duo Gift Bundle (2x LCX Access Keys for me + friend) — #paid-donations.",
    },
]


@lru_cache(maxsize=64)
def _mfont(pt: int, wt: int = 500) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Plus Jakarta Sans", "Inter", "Arial", "Noto Sans"])
    f.setStyleHint(QFont.StyleHint.SansSerif)
    f.setPointSize(pt)
    f.setWeight(QFont.Weight(wt))
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def _col(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    if not c.isValid():
        c = QColor("#10B981")
    c.setAlpha(max(0, min(255, alpha)))
    return c


def _rgba(hex_str: str, a: float) -> str:
    c = _col(hex_str)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a:.3f})"


def _ink(hex_str: str) -> str:
    c = _col(hex_str)
    return "#06110E" if (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) >= 148 else "#F8FAFC"


def _merge_theme(theme: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = {
        "bg": "#090C10",
        "card_bg": "#121721",
        "border": "#1F2937",
        "text": "#F8FAFC",
        "text_sub": "#94A3B8",
        "accent": "#10B981",
        "accent_hover": "#059669",
        "pill_bg": "#161D29",
        "pill_hover": "#1E293B",
        "input_bg": "#0D1117",
        "dropdown_popup_bg": "#121721",
        "item_hover": "#1B2433",
        "accent_text": "#04130D",
        "is_light": False,
    }
    if isinstance(theme, dict):
        out.update(theme)
    if not out.get("accent_text"):
        out["accent_text"] = _ink(out["accent"])
    return out


class _ServerPingWorker(QThread):
    done = pyqtSignal(str)

    def __init__(self, addr: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.addr = addr.strip()

    def run(self) -> None:
        if not self.addr:
            self.done.emit("Enter a server address first (e.g. play.hypixel.net).")
            return
        host, port = self.addr, 25565
        if ":" in host:
            h, p = host.rsplit(":", 1)
            host = h.strip()
            try:
                port = int(p.strip())
            except Exception:
                port = 25565
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=3.5):
                ms = int((time.perf_counter() - t0) * 1000)
                self.done.emit(f"Online — {host}:{port} responded in {ms} ms")
        except Exception as exc:
            self.done.emit(f"Unreachable — {host}:{port} ({exc})")


# ---------------------------------------------------------------------------
# 1. Dedicated Console Main Tab
# ---------------------------------------------------------------------------

class ConsoleTabView(QWidget):
    kill_game_requested = pyqtSignal()
    toast_requested = pyqtSignal(str)

    def __init__(
        self,
        theme: Dict[str, Any],
        icon_fn: Callable[[str, str, int], QPixmap],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._theme = _merge_theme(theme)
        self._icon_fn = icon_fn
        self._lines: List[str] = []
        self._filter = "all"
        self.setObjectName("consoleTabRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        self._title = QLabel("Live Game Console")
        self._title.setFont(_mfont(22, 800))
        t_col.addWidget(self._title)
        self._sub = QLabel("Real-time Minecraft stdout/stderr log with severity filters & emergency stop.")
        self._sub.setFont(_mfont(9, 500))
        t_col.addWidget(self._sub)
        hdr.addLayout(t_col, 1)

        self._btn_kill = QPushButton("Kill Minecraft")
        self._btn_kill.setObjectName("dangerBtn")
        self._btn_kill.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_kill.setFixedHeight(38)
        self._btn_kill.clicked.connect(self.kill_game_requested.emit)
        hdr.addWidget(self._btn_kill)
        root.addLayout(hdr)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self._filter_btns: Dict[str, QPushButton] = {}
        for key, lbl in (("all", "All Output"), ("error", "Errors Only"), ("warn", "Warnings")):
            b = QPushButton(lbl)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(32)
            b.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self._filter_btns[key] = b
            bar.addWidget(b)
        bar.addStretch(1)

        self._btn_copy = QPushButton("Copy Log")
        self._btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_copy.setFixedHeight(32)
        self._btn_copy.clicked.connect(self._copy)
        bar.addWidget(self._btn_copy)

        self._btn_save = QPushButton("Save .txt")
        self._btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_save.setFixedHeight(32)
        self._btn_save.clicked.connect(self._save)
        bar.addWidget(self._btn_save)

        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_clear.setFixedHeight(32)
        self._btn_clear.clicked.connect(self.clear_console)
        bar.addWidget(self._btn_clear)
        root.addLayout(bar)

        self._edit = QPlainTextEdit()
        self._edit.setReadOnly(True)
        self._edit.setObjectName("consoleLogBox")
        self._edit.setPlaceholderText("Launch any Minecraft instance to stream live logs here...")
        root.addWidget(self._edit, 1)

        self._applied_theme_sig = None
        self.set_theme(self._theme)
        self.apply_language()

    def apply_language(self) -> None:
        self._title.setText(_mt("ui_console_title", "Live Game Console"))
        self._sub.setText(_mt("ui_console_sub", "Real-time Minecraft stdout/stderr log with severity filters & emergency stop."))
        self._btn_kill.setText(_bt(_mt("ui_kill_mc", "Kill Minecraft")))
        self._filter_btns["all"].setText(_bt(_mt("ui_filter_all", "All Output")))
        self._filter_btns["error"].setText(_bt(_mt("ui_filter_err", "Errors Only")))
        self._filter_btns["warn"].setText(_bt(_mt("ui_filter_warn", "Warnings")))
        self._btn_copy.setText(_bt(_mt("ui_copy_log", "Copy Log")))
        self._btn_save.setText(_bt(_mt("ui_save_txt", "Save .txt")))
        self._btn_clear.setText(_bt(_mt("ui_clear", "Clear")))
        self._edit.setPlaceholderText(_mt("ui_console_ph", "Launch any Minecraft instance to stream live logs here..."))

    def set_theme(self, theme: Dict[str, Any]) -> None:
        merged = _merge_theme(theme)
        sig = (
            merged["accent"], merged["bg"], merged["card_bg"], merged["border"],
            merged["text"], merged["text_sub"], merged["input_bg"], merged["pill_bg"],
        )
        if sig == self._applied_theme_sig:
            return
        self._applied_theme_sig = sig
        self._theme = merged
        t = self._theme
        ac = t["accent"]
        self._title.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self._sub.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        self.setStyleSheet(
            f"QWidget#consoleTabRoot {{ background: transparent; }}"
            f"QPlainTextEdit#consoleLogBox {{ background: {t['input_bg']}; color: {t['text']}; "
            f"border: 1px solid {t['border']}; border-radius: 14px; padding: 14px; "
            f"font-family: 'Cascadia Code', 'JetBrains Mono', Consolas, monospace; font-size: 11px; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; "
            f"border-radius: 9px; padding: 0 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.45)}; }}"
            f"QPushButton#dangerBtn {{ background: rgba(239,68,68,0.16); color: #FCA5A5; "
            f"border: 1px solid rgba(239,68,68,0.45); font-weight: 800; padding: 0 18px; }}"
            f"QPushButton#dangerBtn:hover {{ background: rgba(239,68,68,0.28); color: #FFFFFF; }}"
        )
        self._style_filters()

    def _style_filters(self) -> None:
        t = self._theme
        ac = t["accent"]
        for k, b in self._filter_btns.items():
            if k == self._filter:
                b.setStyleSheet(
                    f"QPushButton {{ background: {_rgba(ac, 0.18)}; color: {ac}; "
                    f"border: 1px solid {_rgba(ac, 0.48)}; border-radius: 9px; padding: 0 14px; font-weight: 700; }}"
                )
            else:
                b.setStyleSheet("")

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._style_filters()
        self._rebuild()

    def _matches(self, line: str) -> bool:
        if self._filter == "all":
            return True
        low = line.lower()
        if self._filter == "error":
            return any(tok in low for tok in ("error", "exception", "fatal", "crash", "traceback"))
        if self._filter == "warn":
            return "warn" in low
        return True

    def append_line(self, line: str) -> None:
        self._lines.append(line)
        if len(self._lines) > 2500:
            self._lines = self._lines[-2000:]
        if self._matches(line):
            self._edit.appendPlainText(line)

    def _rebuild(self) -> None:
        self._edit.setPlainText("\n".join(l for l in self._lines if self._matches(l)))

    def clear_console(self) -> None:
        self._lines.clear()
        self._edit.clear()

    def _copy(self) -> None:
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(self._edit.toPlainText())
        self.toast_requested.emit("Console log copied to clipboard.")

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save Console Log", "lowcore_console.txt", "Text Files (*.txt)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self._edit.toPlainText())
                self.toast_requested.emit("Console log saved.")
            except Exception as exc:
                self.toast_requested.emit(f"Save failed: {exc}")


# ---------------------------------------------------------------------------
# 2. Dedicated Premium Main Tab (All 6 Perks + ALL Premium Features + Horizon)
# ---------------------------------------------------------------------------

class PremiumTabView(QWidget):
    settings_saved = pyqtSignal()
    toast_requested = pyqtSignal(str)
    open_wardrobe_requested = pyqtSignal()
    open_donations_requested = pyqtSignal()

    def __init__(
        self,
        cfg_mgr: Any,
        theme: Dict[str, Any],
        icon_fn: Callable[[str, str, int], QPixmap],
        save_cfg_fn: Callable[[Any], None],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.cfg = cfg_mgr
        self._theme = _merge_theme(theme)
        self._icon_fn = icon_fn
        self._save_cfg = save_cfg_fn
        self._ping_worker: Optional[_ServerPingWorker] = None
        self.setObjectName("premiumTabRoot")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setAutoFillBackground(False)

        inner = QWidget()
        inner.setObjectName("premScrollInner")
        inner.setStyleSheet("QWidget#premScrollInner { background: transparent; }")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(32, 22, 32, 28)
        lay.setSpacing(16)
        self._scroll.setWidget(inner)
        outer.addWidget(self._scroll)

        # ---- Hero Header Card ----
        hero = QFrame()
        hero.setObjectName("premHeroCard")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(22, 20, 22, 20)
        hl.setSpacing(16)

        self._crown_badge = QLabel()
        self._crown_badge.setFixedSize(46, 46)
        self._crown_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self._crown_badge)

        ht_col = QVBoxLayout()
        ht_col.setSpacing(4)
        self._hero_title = QLabel("LowCore Premium & Donations")
        self._hero_title.setFont(_mfont(20, 800))
        ht_col.addWidget(self._hero_title)
        self._hero_sub = QLabel(
            "Unlock exclusive Pro perks, 1-click Quick-Play, Hardware Auto-Tune, Horizon (Rust), and support LowCore development right here."
        )
        self._hero_sub.setFont(_mfont(9, 500))
        self._hero_sub.setWordWrap(True)
        ht_col.addWidget(self._hero_sub)
        hl.addLayout(ht_col, 1)

        self._status_pill = QLabel("STANDARD")
        self._status_pill.setFont(_mfont(9, 800))
        self._status_pill.setFixedHeight(32)
        hl.addWidget(self._status_pill)
        lay.addWidget(hero)

        # ---- LowCore Store: Buyable Packs & Upgrades ----
        store_hdr = QHBoxLayout()
        store_hdr.setSpacing(10)
        self._store_title = QLabel("LowCore Store  —  Featured Packs & Upgrades")
        self._store_title.setFont(_mfont(13, 800))
        self._store_title.setObjectName("cardTitle")
        store_hdr.addWidget(self._store_title, 1)
        self._store_sub_pill = QLabel("Supporter Packs via #paid-donations & Patreon -> 1-Use LCX Key")
        self._store_sub_pill.setFont(_mfont(8, 600))
        self._store_sub_pill.setObjectName("cardSub")
        store_hdr.addWidget(self._store_sub_pill)
        lay.addLayout(store_hdr)

        store_grid = QGridLayout()
        store_grid.setSpacing(12)
        self._store_cards: List[Dict[str, Any]] = []
        for idx, pack in enumerate(STORE_PACKS):
            sc = QFrame()
            sc.setObjectName("premCard")
            sl = QVBoxLayout(sc)
            sl.setContentsMargins(18, 15, 18, 15)
            sl.setSpacing(9)

            top_r = QHBoxLayout()
            top_r.setSpacing(10)
            s_ico = QLabel()
            s_ico.setFixedSize(34, 34)
            s_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top_r.addWidget(s_ico)

            eye_col = QVBoxLayout()
            eye_col.setSpacing(1)
            eye_lbl = QLabel(pack["eyebrow"])
            eye_lbl.setFont(_mfont(7, 800))
            eye_col.addWidget(eye_lbl)
            title_lbl = QLabel(pack["title"])
            title_lbl.setFont(_mfont(11, 800))
            title_lbl.setObjectName("cardTitle")
            eye_col.addWidget(title_lbl)
            top_r.addLayout(eye_col, 1)

            state_lbl = QLabel("AVAILABLE")
            state_lbl.setFont(_mfont(7, 800))
            top_r.addWidget(state_lbl, 0, Qt.AlignmentFlag.AlignTop)
            sl.addLayout(top_r)

            desc_lbl = QLabel(pack["subtitle"])
            desc_lbl.setWordWrap(True)
            desc_lbl.setFont(_mfont(8, 500))
            desc_lbl.setObjectName("cardSub")
            sl.addWidget(desc_lbl)

            btn_r = QHBoxLayout()
            btn_r.setSpacing(8)
            btn_primary = QPushButton(_bt(pack["cta_label"]))
            btn_primary.setObjectName("premPrimaryBtn")
            btn_primary.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_primary.setFixedHeight(34)
            btn_primary.clicked.connect(lambda _c=False, p=pack: self._on_store_primary(p))
            btn_r.addWidget(btn_primary)

            btn_pat = QPushButton("Patreon")
            btn_pat.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_pat.setFixedHeight(34)
            btn_pat.clicked.connect(lambda: webbrowser.open(PATREON_DONATE_URL))
            btn_r.addWidget(btn_pat)
            btn_r.addStretch(1)
            sl.addLayout(btn_r)

            self._store_cards.append({
                "pack": pack,
                "frame": sc,
                "ico": s_ico,
                "eye": eye_lbl,
                "state": state_lbl,
                "btn_primary": btn_primary,
                "btn_patreon": btn_pat,
            })
            store_grid.addWidget(sc, idx // 2, idx % 2)
        lay.addLayout(store_grid)

        # ---- 6 Classic Premium Perks Grid ----
        perks_grid = QGridLayout()
        perks_grid.setSpacing(12)
        self._perk_icons: List[tuple] = []
        self._perk_labels: List[tuple] = []
        for idx, (ico, t_key, d_key, t_fb, d_fb) in enumerate(PRO_PERKS):
            pc = QFrame()
            pc.setObjectName("premCard")
            pl = QHBoxLayout(pc)
            pl.setContentsMargins(16, 14, 16, 14)
            pl.setSpacing(12)
            ic_lbl = QLabel()
            ic_lbl.setFixedSize(34, 34)
            ic_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pl.addWidget(ic_lbl)
            self._perk_icons.append((ic_lbl, ico))

            tc = QVBoxLayout()
            tc.setSpacing(3)
            tl = QLabel(t_fb)
            tl.setFont(_mfont(10, 800))
            tl.setObjectName("cardTitle")
            tc.addWidget(tl)
            dl = QLabel(d_fb)
            dl.setWordWrap(True)
            dl.setFont(_mfont(8, 500))
            dl.setObjectName("cardSub")
            tc.addWidget(dl)
            pl.addLayout(tc, 1)
            self._perk_labels.append((tl, t_key, t_fb, dl, d_key, d_fb))
            perks_grid.addWidget(pc, idx // 2, idx % 2)
        lay.addLayout(perks_grid)

        # ---- Activate Premium Key Card ----
        act_card = QFrame()
        act_card.setObjectName("premCard")
        al = QVBoxLayout(act_card)
        al.setContentsMargins(20, 16, 20, 16)
        al.setSpacing(10)
        act_hdr = QHBoxLayout()
        self._act_title = QLabel("Activate LowCore Premium Code")
        self._act_title.setFont(_mfont(12, 800))
        self._act_title.setObjectName("cardTitle")
        act_hdr.addWidget(self._act_title, 1)
        self._btn_get_code = QPushButton("Support && Get a Code")
        self._btn_get_code.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_get_code.setFixedHeight(32)
        self._btn_get_code.clicked.connect(self._scroll_to_donations)
        act_hdr.addWidget(self._btn_get_code)
        al.addLayout(act_hdr)

        key_row = QHBoxLayout()
        key_row.setSpacing(10)
        self.key_input = QLineEdit()
        self.key_input.setPlaceholderText("LCX-XXXXX-XXXXX-XXXXX")
        self.key_input.setFixedHeight(38)
        key_row.addWidget(self.key_input, 1)
        self.btn_redeem = QPushButton("Redeem Code")
        self.btn_redeem.setObjectName("premPrimaryBtn")
        self.btn_redeem.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_redeem.setFixedHeight(38)
        self.btn_redeem.clicked.connect(self._redeem_key)
        key_row.addWidget(self.btn_redeem)
        al.addLayout(key_row)

        self.key_status = QLabel("")
        self.key_status.setFont(_mfont(9, 600))
        self.key_status.setObjectName("cardSub")
        al.addWidget(self.key_status)
        lay.addWidget(act_card)

        # ---- Premium Tools Row (Quick-Play Server Auto-Join + Hardware Auto-Tune) ----
        tools_row = QHBoxLayout()
        tools_row.setSpacing(14)

        # 1. Quick-Play Multiplayer Auto-Join (Moved OUT of Performance!)
        qp_card = QFrame()
        qp_card.setObjectName("premCard")
        qpl = QVBoxLayout(qp_card)
        qpl.setContentsMargins(20, 16, 20, 16)
        qpl.setSpacing(10)
        self._qp_title = QLabel("1-Click Quick-Play Server Auto-Join")
        self._qp_title.setFont(_mfont(12, 800))
        self._qp_title.setObjectName("cardTitle")
        qpl.addWidget(self._qp_title)
        self._qp_sub = QLabel("Automatically connect directly into a multiplayer server on game launch.")
        self._qp_sub.setFont(_mfont(9, 500))
        self._qp_sub.setObjectName("cardSub")
        self._qp_sub.setWordWrap(True)
        qpl.addWidget(self._qp_sub)

        self.chk_quickplay = AnimatedToggleSwitch("Enable Direct Quick-Play on Launch", self._theme)
        self.chk_quickplay.setFont(_mfont(9, 700))
        qpl.addWidget(self.chk_quickplay)

        srv_row = QHBoxLayout()
        srv_row.setSpacing(8)
        self.quickplay_in = QLineEdit()
        self.quickplay_in.setPlaceholderText("play.hypixel.net")
        self.quickplay_in.setFixedHeight(36)
        srv_row.addWidget(self.quickplay_in, 1)
        self.btn_ping = QPushButton("Ping Server")
        self.btn_ping.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ping.setFixedHeight(36)
        self.btn_ping.clicked.connect(self._ping_server)
        srv_row.addWidget(self.btn_ping)
        self.btn_save_qp = QPushButton("Save")
        self.btn_save_qp.setObjectName("premPrimaryBtn")
        self.btn_save_qp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_qp.setFixedHeight(36)
        self.btn_save_qp.clicked.connect(self._save_quickplay)
        srv_row.addWidget(self.btn_save_qp)
        qpl.addLayout(srv_row)

        self.ping_status = QLabel("")
        self.ping_status.setFont(_mfont(8, 600))
        self.ping_status.setObjectName("cardSub")
        qpl.addWidget(self.ping_status)
        qpl.addStretch(1)
        tools_row.addWidget(qp_card, 1)

        # 2. Hardware Auto-Tune & Pro Kits
        at_card = QFrame()
        at_card.setObjectName("premCard")
        atl = QVBoxLayout(at_card)
        atl.setContentsMargins(20, 16, 20, 16)
        atl.setSpacing(10)
        self._at_title = QLabel("Hardware Auto-Tune & Pro Kits")
        self._at_title.setFont(_mfont(12, 800))
        self._at_title.setObjectName("cardTitle")
        atl.addWidget(self._at_title)
        self._at_sub = QLabel("Detect your exact PC RAM & CPU cores to auto-configure optimal JVM settings for maximum FPS.")
        self._at_sub.setFont(_mfont(9, 500))
        self._at_sub.setObjectName("cardSub")
        self._at_sub.setWordWrap(True)
        atl.addWidget(self._at_sub)

        self.hw_summary_lbl = QLabel("")
        self.hw_summary_lbl.setFont(_mfont(9, 700))
        self.hw_summary_lbl.setObjectName("cardSub")
        atl.addWidget(self.hw_summary_lbl)

        at_btns = QHBoxLayout()
        at_btns.setSpacing(8)
        self.btn_autotune = QPushButton("Auto-Tune for This PC")
        self.btn_autotune.setObjectName("premPrimaryBtn")
        self.btn_autotune.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_autotune.setFixedHeight(36)
        self.btn_autotune.clicked.connect(self._run_autotune)
        at_btns.addWidget(self.btn_autotune)

        self.btn_open_capes = QPushButton("Open Wardrobe")
        self.btn_open_capes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_capes.setFixedHeight(36)
        self.btn_open_capes.clicked.connect(self.open_wardrobe_requested.emit)
        at_btns.addWidget(self.btn_open_capes)
        at_btns.addStretch(1)
        atl.addLayout(at_btns)
        atl.addStretch(1)
        tools_row.addWidget(at_card, 1)
        lay.addLayout(tools_row)

        # ---- Sovereign In-Game Badge & Custom [★ TAG] Studio (Premium Only!) ----
        self._badge_anchor = QFrame()
        self._badge_anchor.setObjectName("premCard")
        bl = QVBoxLayout(self._badge_anchor)
        bl.setContentsMargins(20, 18, 20, 18)
        bl.setSpacing(10)

        b_hdr = QHBoxLayout()
        self._badge_title = QLabel("Sovereign In-Game Badge & Custom [★ TAG] Studio")
        self._badge_title.setFont(_mfont(13, 800))
        self._badge_title.setObjectName("cardTitle")
        b_hdr.addWidget(self._badge_title, 1)
        self.pro_badge_pill = QLabel("PREMIUM ONLY")
        self.pro_badge_pill.setFont(_mfont(8, 800))
        b_hdr.addWidget(self.pro_badge_pill)
        bl.addLayout(b_hdr)

        self._badge_sub = QLabel(
            "Customize your live LowCore nametag prefix, [★ TAG] badge text, Golden Nameplate, and Chroma Halo — syncs directly into Minecraft for every launch."
        )
        self._badge_sub.setFont(_mfont(9, 500))
        self._badge_sub.setObjectName("cardSub")
        self._badge_sub.setWordWrap(True)
        bl.addWidget(self._badge_sub)

        b_ctrl_row = QHBoxLayout()
        b_ctrl_row.setSpacing(10)
        self.badge_style_cb = AnimatedDropdown(self._theme)
        self.badge_style_cb.addItems(BADGE_ICON_STYLES)
        self.badge_style_cb.setFixedHeight(36)
        self.badge_style_cb.currentTextChanged.connect(lambda _t: self._update_badge_preview())
        b_ctrl_row.addWidget(self.badge_style_cb, 1)

        self.badge_tag_in = QLineEdit()
        self.badge_tag_in.setPlaceholderText("Custom Tag (max 10 chars, e.g. PRO / VIP)")
        self.badge_tag_in.setMaxLength(10)
        self.badge_tag_in.setFixedHeight(36)
        self.badge_tag_in.textChanged.connect(lambda _t: self._update_badge_preview())
        b_ctrl_row.addWidget(self.badge_tag_in, 1)

        self.btn_save_badge = QPushButton("Save && Sync Badge")
        self.btn_save_badge.setObjectName("premPrimaryBtn")
        self.btn_save_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_badge.setFixedHeight(36)
        self.btn_save_badge.clicked.connect(lambda: self._save_sovereign_badge(False))
        b_ctrl_row.addWidget(self.btn_save_badge)
        bl.addLayout(b_ctrl_row)

        self.badge_preview_box = QLabel("Preview: ★ [PRO] LowCorePlayer")
        self.badge_preview_box.setFont(_mfont(10, 800))
        self.badge_preview_box.setObjectName("premStepBox")
        bl.addWidget(self.badge_preview_box)

        b_tog_grid = QGridLayout()
        b_tog_grid.setSpacing(8)
        self.chk_badge_text = AnimatedToggleSwitch("Show custom [TAG] text beside name", self._theme)
        self.chk_badge_text.setFont(_mfont(9, 600))
        self.chk_badge_text.toggled.connect(lambda _c: self._update_badge_preview())
        b_tog_grid.addWidget(self.chk_badge_text, 0, 0)

        self.chk_badge_crown = AnimatedToggleSwitch("Pro Star Prefix (★) emblem", self._theme)
        self.chk_badge_crown.setFont(_mfont(9, 600))
        self.chk_badge_crown.toggled.connect(lambda _c: self._update_badge_preview())
        b_tog_grid.addWidget(self.chk_badge_crown, 0, 1)

        self.chk_badge_gold = AnimatedToggleSwitch("Golden Nameplate highlight", self._theme)
        self.chk_badge_gold.setFont(_mfont(9, 600))
        self.chk_badge_gold.toggled.connect(lambda _c: self._update_badge_preview())
        b_tog_grid.addWidget(self.chk_badge_gold, 1, 0)

        self.chk_badge_chroma = AnimatedToggleSwitch("Animated Chroma Halo glow", self._theme)
        self.chk_badge_chroma.setFont(_mfont(9, 600))
        self.chk_badge_chroma.toggled.connect(lambda _c: self._update_badge_preview())
        b_tog_grid.addWidget(self.chk_badge_chroma, 1, 1)
        bl.addLayout(b_tog_grid)
        lay.addWidget(self._badge_anchor)

        # ---- Custom Discord Status & Spotify RPC Card (Premium Only!) ----
        rpc_card = QFrame()
        rpc_card.setObjectName("premCard")
        rpcl = QVBoxLayout(rpc_card)
        rpcl.setContentsMargins(20, 18, 20, 18)
        rpcl.setSpacing(10)

        rpc_hdr = QHBoxLayout()
        self._rpc_title = QLabel("Custom Discord Status & Spotify RPC")
        self._rpc_title.setFont(_mfont(13, 800))
        self._rpc_title.setObjectName("cardTitle")
        rpc_hdr.addWidget(self._rpc_title, 1)
        self.pro_rpc_badge = QLabel("PREMIUM ONLY")
        self.pro_rpc_badge.setFont(_mfont(8, 800))
        rpc_hdr.addWidget(self.pro_rpc_badge)
        rpcl.addLayout(rpc_hdr)

        self._rpc_sub = QLabel(
            "Personalize your Discord Rich Presence status line and show your live Spotify track on the Home vinyl card & Discord. "
            "(Standard Discord Rich Presence stays free for everyone in Settings.)"
        )
        self._rpc_sub.setFont(_mfont(9, 500))
        self._rpc_sub.setObjectName("cardSub")
        self._rpc_sub.setWordWrap(True)
        rpcl.addWidget(self._rpc_sub)

        rpc_row = QHBoxLayout()
        rpc_row.setSpacing(8)
        self.pro_rpc_status_in = QLineEdit()
        self.pro_rpc_status_in.setPlaceholderText("Custom Discord Status (e.g. Grinding BedWars on LowCore Client...)")
        self.pro_rpc_status_in.setMaxLength(120)
        self.pro_rpc_status_in.setFixedHeight(36)
        rpc_row.addWidget(self.pro_rpc_status_in, 1)
        self.btn_save_pro_rpc = QPushButton("Save Status")
        self.btn_save_pro_rpc.setObjectName("premPrimaryBtn")
        self.btn_save_pro_rpc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_pro_rpc.setFixedHeight(36)
        self.btn_save_pro_rpc.clicked.connect(self._save_pro_rpc_spotify)
        rpc_row.addWidget(self.btn_save_pro_rpc)
        rpcl.addLayout(rpc_row)

        self.chk_pro_spotify_bar = AnimatedToggleSwitch("Show Spotify Spinning Vinyl Card on Home screen", self._theme)
        self.chk_pro_spotify_bar.setFont(_mfont(9, 700))
        self.chk_pro_spotify_bar.toggled.connect(self._on_pro_spotify_toggled)
        rpcl.addWidget(self.chk_pro_spotify_bar)

        self.chk_pro_spotify_rpc = AnimatedToggleSwitch("Show current Spotify track in Discord Rich Presence", self._theme)
        self.chk_pro_spotify_rpc.setFont(_mfont(9, 600))
        self.chk_pro_spotify_rpc.toggled.connect(self._on_pro_spotify_toggled)
        rpcl.addWidget(self.chk_pro_spotify_rpc)
        lay.addWidget(rpc_card)

        # ---- Horizon (Rust) Engine Card (Inside Premium Tab!) ----
        hz_card = QFrame()
        hz_card.setObjectName("premCard")
        hzl = QVBoxLayout(hz_card)
        hzl.setContentsMargins(20, 18, 20, 18)
        hzl.setSpacing(10)

        hz_hdr = QHBoxLayout()
        self._hz_title = QLabel("Horizon (Rust) Engine Integration")
        self._hz_title.setFont(_mfont(13, 800))
        self._hz_title.setObjectName("cardTitle")
        hz_hdr.addWidget(self._hz_title, 1)
        self.hz_badge = QLabel("CHECKING")
        self.hz_badge.setFont(_mfont(8, 800))
        hz_hdr.addWidget(self.hz_badge)
        hzl.addLayout(hz_hdr)

        self._hz_sub = QLabel("Native Rust Minecraft runtime managed cleanly inside LowCore Premium.")
        self._hz_sub.setFont(_mfont(9, 500))
        self._hz_sub.setObjectName("cardSub")
        hzl.addWidget(self._hz_sub)

        self.hz_status_lbl = QLabel("")
        self.hz_status_lbl.setFont(_mfont(9, 600))
        self.hz_status_lbl.setObjectName("cardSub")
        self.hz_status_lbl.setWordWrap(True)
        hzl.addWidget(self.hz_status_lbl)

        hz_inst_row = QHBoxLayout()
        hz_inst_row.setSpacing(10)
        self._hz_inst_lbl = QLabel("Horizon Instance Name:")
        self._hz_inst_lbl.setFont(_mfont(9, 700))
        self._hz_inst_lbl.setObjectName("cardSub")
        hz_inst_row.addWidget(self._hz_inst_lbl)
        self.hz_inst_in = QLineEdit()
        self.hz_inst_in.setPlaceholderText("e.g. Horizon 26.3")
        self.hz_inst_in.setFixedHeight(36)
        hz_inst_row.addWidget(self.hz_inst_in, 1)
        hzl.addLayout(hz_inst_row)

        hz_btns = QHBoxLayout()
        hz_btns.setSpacing(10)
        self.btn_hz_setup = QPushButton("Setup && Install Horizon")
        self.btn_hz_setup.setObjectName("premPrimaryBtn")
        self.btn_hz_setup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hz_setup.setFixedHeight(38)
        self.btn_hz_setup.clicked.connect(self._horizon_setup)
        hz_btns.addWidget(self.btn_hz_setup)

        self.btn_hz_locate = QPushButton("Locate Custom Binary...")
        self.btn_hz_locate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hz_locate.setFixedHeight(38)
        self.btn_hz_locate.clicked.connect(self._horizon_locate)
        hz_btns.addWidget(self.btn_hz_locate)

        self.btn_hz_launch = QPushButton("Launch Horizon")
        self.btn_hz_launch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hz_launch.setFixedHeight(38)
        self.btn_hz_launch.clicked.connect(self._horizon_launch)
        hz_btns.addWidget(self.btn_hz_launch)
        hz_btns.addStretch(1)
        hzl.addLayout(hz_btns)
        lay.addWidget(hz_card)

        # ---- Unified Support & Donations Section (Merged into Premium & Donations!) ----
        self._don_anchor = QFrame()
        self._don_anchor.setObjectName("premHeroCard")
        dhl = QHBoxLayout(self._don_anchor)
        dhl.setContentsMargins(20, 16, 20, 16)
        dhl.setSpacing(14)

        self._heart_badge = QLabel()
        self._heart_badge.setFixedSize(42, 42)
        self._heart_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dhl.addWidget(self._heart_badge)

        dht = QVBoxLayout()
        dht.setSpacing(3)
        self._don_title = QLabel("Support LowCore & Get Premium")
        self._don_title.setFont(_mfont(15, 800))
        self._don_title.setObjectName("cardTitle")
        dht.addWidget(self._don_title)
        self._don_sub = QLabel(
            "Support LowCore development via Discord #paid-donations or jump straight to Patreon to receive your 1-use LCX Premium key."
        )
        self._don_sub.setFont(_mfont(9, 500))
        self._don_sub.setObjectName("cardSub")
        self._don_sub.setWordWrap(True)
        dht.addWidget(self._don_sub)
        dhl.addLayout(dht, 1)
        lay.addWidget(self._don_anchor)

        don_row = QHBoxLayout()
        don_row.setSpacing(14)

        dc1 = QFrame()
        dc1.setObjectName("premCard")
        dl1 = QVBoxLayout(dc1)
        dl1.setContentsMargins(20, 16, 20, 16)
        dl1.setSpacing(10)
        self._don_opt1 = QLabel("OPTION 1  •  DISCORD & TICKET SUPPORT")
        self._don_opt1.setFont(_mfont(9, 800))
        self._don_opt1.setObjectName("premAccentLbl")
        dl1.addWidget(self._don_opt1)
        self._don_opt1_steps = QLabel(
            "1. Join the official LowCore Discord community.\n"
            "2. Head to #paid-donations and follow the instructions.\n"
            "3. Receive your unique LCX-XXXXX-XXXXX-XXXXX key.\n"
            "4. Paste it in the activation box above to unlock all Pro features."
        )
        self._don_opt1_steps.setWordWrap(True)
        self._don_opt1_steps.setFont(_mfont(9, 500))
        self._don_opt1_steps.setObjectName("premStepBox")
        dl1.addWidget(self._don_opt1_steps)
        self._btn_disc = QPushButton("Join Official Discord")
        self._btn_disc.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_disc.setFixedHeight(38)
        self._btn_disc.clicked.connect(lambda: webbrowser.open(DISCORD_INVITE_URL))
        dl1.addWidget(self._btn_disc, 0, Qt.AlignmentFlag.AlignLeft)
        dl1.addStretch(1)
        don_row.addWidget(dc1, 1)

        dc2 = QFrame()
        dc2.setObjectName("premCard")
        dl2 = QVBoxLayout(dc2)
        dl2.setContentsMargins(20, 16, 20, 16)
        dl2.setSpacing(10)
        self._don_opt2 = QLabel("OPTION 2  •  INSTANT PATREON SUPPORT")
        self._don_opt2.setFont(_mfont(9, 800))
        self._don_opt2.setObjectName("premAccentLbl")
        dl2.addWidget(self._don_opt2)
        self._don_opt2_desc = QLabel(
            "Prefer to skip Discord? Support LowCore development directly on Patreon to fund hosting, faster updates, "
            "new performance profiles, and receive your LowCore Premium access code."
        )
        self._don_opt2_desc.setWordWrap(True)
        self._don_opt2_desc.setFont(_mfont(9, 500))
        self._don_opt2_desc.setObjectName("cardSub")
        dl2.addWidget(self._don_opt2_desc)
        self._btn_pat = QPushButton("Open Patreon Support Page")
        self._btn_pat.setObjectName("premPrimaryBtn")
        self._btn_pat.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pat.setFixedHeight(40)
        self._btn_pat.clicked.connect(lambda: webbrowser.open(PATREON_DONATE_URL))
        dl2.addWidget(self._btn_pat)
        dl2.addStretch(1)
        don_row.addWidget(dc2, 1)
        lay.addLayout(don_row)

        lay.addStretch(1)
        self._applied_theme_sig = None
        self.set_theme(self._theme)
        self.sync_from_config()
        self.apply_language()

    def apply_language(self) -> None:
        self._hero_title.setText(_mt("ui_prem_title", "LowCore Premium & Donations"))
        self._hero_sub.setText(_mt("ui_prem_sub", "Unlock exclusive Pro perks, 3D Minecraft Villages, 1-click Quick-Play, Hardware Auto-Tune, Horizon (Rust), and support LowCore development right here."))
        for tl, t_key, t_fb, dl, d_key, d_fb in self._perk_labels:
            tl.setText(_mt(t_key, t_fb))
            dl.setText(_mt(d_key, d_fb))
        self._act_title.setText(_mt("ui_activate_code_hdr", "Activate LowCore Premium Code"))
        self._btn_get_code.setText(_bt(_mt("ui_support_get_code", "Support & Get a Code")))
        self.btn_redeem.setText(_bt(_mt("ui_redeem_code", "Redeem Code")))
        self._qp_title.setText(_mt("ui_qp_title", "1-Click Quick-Play Server Auto-Join"))
        self._qp_sub.setText(_mt("ui_qp_sub", "Automatically connect directly into a multiplayer server on game launch."))
        self.chk_quickplay.setText(_mt("ui_qp_toggle", "Enable Direct Quick-Play on Launch"))
        self.btn_ping.setText(_bt(_mt("ui_ping_server", "Ping Server")))
        self.btn_save_qp.setText(_bt(_mt("ui_save", "Save")))
        self._at_title.setText(_mt("ui_at_title", "Hardware Auto-Tune & Pro Kits"))
        self._at_sub.setText(_mt("ui_at_sub", "Detect your exact PC RAM & CPU cores to auto-configure optimal JVM settings for maximum FPS."))
        self.btn_autotune.setText(_bt(_mt("ui_autotune_btn", "Auto-Tune for This PC")))
        self.btn_open_capes.setText(_bt(_mt("ui_open_wardrobe", "Open Wardrobe")))
        self._rpc_title.setText(_mt("ui_prorpc_title", "Custom Discord Status & Spotify RPC"))
        self._rpc_sub.setText(_mt("ui_prorpc_sub", "Personalize your Discord Rich Presence status line and show your live Spotify track on the Home vinyl card & Discord. (Standard Discord Rich Presence stays free for everyone in Settings.)"))
        self.pro_rpc_status_in.setPlaceholderText(_mt("ui_prorpc_ph", "Custom Discord Status (e.g. Grinding BedWars on LowCore Client...)"))
        self.btn_save_pro_rpc.setText(_bt(_mt("ui_save_status", "Save Status")))
        self.chk_pro_spotify_bar.setText(_mt("ui_spotify_bar_toggle", "Show Spotify Spinning Vinyl Card on Home screen"))
        self.chk_pro_spotify_rpc.setText(_mt("ui_spotify_rpc_toggle", "Show current Spotify track in Discord Rich Presence"))
        self._hz_title.setText(_mt("ui_hz_title", "Horizon (Rust) Engine Integration"))
        self._hz_sub.setText(_mt("ui_hz_sub", "Native Rust Minecraft runtime managed cleanly inside LowCore Premium."))
        self._hz_inst_lbl.setText(_mt("ui_hz_inst_lbl", "Horizon Instance Name:"))
        self.btn_hz_setup.setText(_bt(_mt("ui_hz_setup", "Setup & Install Horizon")))
        self.btn_hz_locate.setText(_bt(_mt("ui_hz_locate", "Locate Custom Binary...")))
        self.btn_hz_launch.setText(_bt(_mt("ui_hz_launch", "Launch Horizon")))
        self._don_title.setText(_mt("ui_don_title", "Support LowCore & Get Premium"))
        self._don_sub.setText(_mt("ui_don_sub", "Support LowCore development via Discord #paid-donations or jump straight to Patreon to receive your 1-use LCX Premium key."))
        self._don_opt1.setText(_mt("ui_don_opt1", "OPTION 1  •  DISCORD & TICKET SUPPORT"))
        self._don_opt1_steps.setText(_mt("ui_don_opt1_steps", "1. Join the official LowCore Discord community.\n2. Head to #paid-donations and follow the instructions.\n3. Receive your unique LCX-XXXXX-XXXXX-XXXXX key.\n4. Paste it in the activation box above to unlock all Pro features."))
        self._btn_disc.setText(_bt(_mt("ui_join_discord", "Join Official Discord")))
        self._don_opt2.setText(_mt("ui_don_opt2", "OPTION 2  •  INSTANT PATREON SUPPORT"))
        self._don_opt2_desc.setText(_mt("ui_don_opt2_desc", "Prefer to skip Discord? Support LowCore development directly on Patreon to fund hosting, faster updates, new performance profiles, and receive your LowCore Premium access code."))
        self._btn_pat.setText(_bt(_mt("ui_open_patreon", "Open Patreon Support Page")))
        self._refresh_status_pills()

    def _scroll_to_donations(self) -> None:
        self._scroll.ensureWidgetVisible(self._don_anchor, 0, 40)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        merged = _merge_theme(theme)
        sig = (
            merged["accent"], merged["bg"], merged["card_bg"], merged["border"],
            merged["text"], merged["text_sub"], merged["input_bg"], merged["pill_bg"],
        )
        if sig == self._applied_theme_sig:
            return
        self._applied_theme_sig = sig
        self._theme = merged
        t = self._theme
        ac = t["accent"]
        ink = t["accent_text"]
        self._crown_badge.setPixmap(self._icon_fn("crown", ac, 24))
        self._crown_badge.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 12px;"
        )
        self._heart_badge.setPixmap(self._icon_fn("heart", ac, 22))
        self._heart_badge.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 11px;"
        )
        self._hero_title.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self._hero_sub.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        for ic_lbl, ico in self._perk_icons:
            ic_lbl.setPixmap(self._icon_fn(ico, ac, 17))
            ic_lbl.setStyleSheet(
                f"background: {_rgba(ac, 0.14)}; border: 1px solid {_rgba(ac, 0.35)}; border-radius: 9px;"
            )
        self.chk_quickplay.set_theme(t)
        self.chk_pro_spotify_bar.set_theme(t)
        self.chk_pro_spotify_rpc.set_theme(t)
        self.badge_style_cb.set_theme(t)
        self.chk_badge_text.set_theme(t)
        self.chk_badge_crown.set_theme(t)
        self.chk_badge_gold.set_theme(t)
        self.chk_badge_chroma.set_theme(t)
        for item in self._store_cards:
            p = item["pack"]
            pac = p.get("accent", ac)
            item["ico"].setPixmap(self._icon_fn(p["icon"], pac, 17))
            item["ico"].setStyleSheet(
                f"background: {_rgba(pac, 0.14)}; border: 1px solid {_rgba(pac, 0.42)}; border-radius: 9px;"
            )
            item["eye"].setStyleSheet(f"color: {pac}; background: transparent; letter-spacing: 0.6px;")
        prem_outline = "rgba(15, 23, 42, 0.28)" if t.get("is_light") else "rgba(255, 255, 255, 0.34)"
        self.setStyleSheet(
            f"QWidget#premiumTabRoot {{ background: transparent; }}"
            f"QFrame#premHeroCard {{ background: {t['card_bg']}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 16px; }}"
            f"QFrame#premCard {{ background: {t['card_bg']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            f"QLabel#cardTitle {{ color: {t['text']}; background: transparent; }}"
            f"QLabel#cardSub {{ color: {t['text_sub']}; background: transparent; }}"
            f"QLabel#premAccentLbl {{ color: {ac}; background: transparent; letter-spacing: 0.7px; }}"
            f"QLabel#premStepBox {{ color: {t['text']}; background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 12px 14px; }}"
            f"QLineEdit {{ background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 0 12px; }}"
            f"QLineEdit:focus {{ border-color: {ac}; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 0 15px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.48)}; }}"
            f"QPushButton#premPrimaryBtn {{ background: {ac}; color: {ink}; border: 1.5px solid {prem_outline}; font-weight: 800; padding: 0 18px; }}"
            f"QPushButton#premPrimaryBtn:hover {{ background: {t['accent_hover']}; border-color: {ink}; }}"
        )
        self._refresh_status_pills()

    def _refresh_status_pills(self) -> None:
        t = self._theme
        ac = t["accent"]
        is_pro = bool(LicenseManager(self.cfg).is_unlocked())
        if is_pro:
            self._status_pill.setText(_mt("ui_pro_unlocked", "LOWCORE PRO UNLOCKED"))
            self._status_pill.setStyleSheet(
                f"background: {_rgba(ac, 0.18)}; color: {ac}; border: 1px solid {_rgba(ac, 0.55)}; "
                f"border-radius: 10px; padding: 0 14px;"
            )
            self.key_status.setText("Premium is active on this machine — all Pro perks & Horizon are unlocked.")
        else:
            self._status_pill.setText(_mt("ui_free_tier", "FREE TIER"))
            self._status_pill.setStyleSheet(
                f"background: {t['pill_bg']}; color: {t['text_sub']}; border: 1px solid {t['border']}; "
                f"border-radius: 10px; padding: 0 14px;"
            )
            self.key_status.setText("Redeem an LCX-XXXXX-XXXXX-XXXXX access code to unlock all 6 Premium perks.")

        if hasattr(self, "pro_rpc_badge"):
            self.pro_rpc_badge.setText(_mt("ui_unlocked", "UNLOCKED") if is_pro else _mt("ui_prem_only", "PREMIUM ONLY"))
            self.pro_rpc_badge.setStyleSheet(
                f"background: {_rgba(ac if is_pro else '#F59E0B', 0.18)}; "
                f"color: {ac if is_pro else '#FBBF24'}; border: 1px solid {_rgba(ac if is_pro else '#F59E0B', 0.50)}; "
                f"border-radius: 8px; padding: 3px 10px;"
            )
            self.pro_rpc_status_in.setEnabled(is_pro)
            self.btn_save_pro_rpc.setEnabled(is_pro)
            self.chk_pro_spotify_bar.setEnabled(is_pro)
            self.chk_pro_spotify_rpc.setEnabled(is_pro)

        if hasattr(self, "pro_badge_pill"):
            self.pro_badge_pill.setText(_mt("ui_unlocked", "UNLOCKED") if is_pro else _mt("ui_prem_only", "PREMIUM ONLY"))
            self.pro_badge_pill.setStyleSheet(
                f"background: {_rgba(ac if is_pro else '#F59E0B', 0.18)}; "
                f"color: {ac if is_pro else '#FBBF24'}; border: 1px solid {_rgba(ac if is_pro else '#F59E0B', 0.50)}; "
                f"border-radius: 8px; padding: 3px 10px;"
            )
            self.badge_style_cb.setEnabled(is_pro)
            self.badge_tag_in.setEnabled(is_pro)
            self.btn_save_badge.setEnabled(is_pro)
            self.chk_badge_text.setEnabled(is_pro)
            self.chk_badge_crown.setEnabled(is_pro)
            self.chk_badge_gold.setEnabled(is_pro)
            self.chk_badge_chroma.setEnabled(is_pro)

        for item in getattr(self, "_store_cards", []):
            pack = item["pack"]
            pac = pack.get("accent", ac)
            owned = bool(is_pro and pack.get("included_in_pro", False))
            if owned:
                item["state"].setText("UNLOCKED")
                item["state"].setStyleSheet(
                    f"color: {ac}; background: {_rgba(ac, 0.14)}; border: 1px solid {_rgba(ac, 0.42)}; border-radius: 6px; padding: 2px 7px;"
                )
                if pack.get("pro_cta"):
                    item["btn_primary"].setText(_bt(pack["pro_cta"]))
                else:
                    item["btn_primary"].setText("Active on This PC")
            else:
                item["state"].setText("GIFT / 2× KEYS" if pack["id"] == "duo_bundle" else "1-USE LCX")
                item["state"].setStyleSheet(
                    f"color: {pac}; background: {_rgba(pac, 0.14)}; border: 1px solid {_rgba(pac, 0.40)}; border-radius: 6px; padding: 2px 7px;"
                )
                item["btn_primary"].setText(_bt(pack["cta_label"]))
        self._update_badge_preview()

        if hb is not None:
            try:
                saved_p = str(self.cfg.get(getattr(hb, "CONFIG_LAUNCHER_PATH_KEY", "horizon_launcher_path"), "") or "")
                cache_key = getattr(self, "_hz_bin_cache_key", None)
                if cache_key != saved_p:
                    self._hz_bin_cache_val = hb.find_launcher(saved_p)
                    self._hz_bin_cache_key = saved_p
                lbin = getattr(self, "_hz_bin_cache_val", "")
                ready = bool(lbin)
                self.hz_badge.setText("READY" if ready else "NOT FOUND")
                self.hz_badge.setStyleSheet(
                    f"background: {_rgba(ac if ready else t['text_sub'], 0.16)}; "
                    f"color: {ac if ready else t['text_sub']}; border: 1px solid {_rgba(ac if ready else t['border'], 0.45)}; "
                    f"border-radius: 8px; padding: 3px 10px;"
                )
                self.hz_status_lbl.setText(f"Horizon Binary: {lbin or 'Not detected — click Locate Custom Binary or Setup'}")
            except Exception:
                self.hz_badge.setText("AVAILABLE")
                self.hz_status_lbl.setText("Click Setup & Install Horizon or locate an existing Horizon binary.")
        else:
            self.hz_badge.setText("UNAVAILABLE")
            self.hz_status_lbl.setText("Horizon bridge module is not bundled in this build.")

    def sync_from_config(self) -> None:
        self._syncing_pro = True
        try:
            self.chk_quickplay.setChecked(bool(self.cfg.get("quick_play_enabled", False)))
            self.quickplay_in.setText(str(self.cfg.get("quick_play_server", "")))
            self.pro_rpc_status_in.setText(str(self.cfg.get("custom_rpc_status") or self.cfg.get("pro_rpc_text") or ""))
            self.chk_pro_spotify_bar.setChecked(bool(self.cfg.get("show_spotify_bar", True)))
            self.chk_pro_spotify_rpc.setChecked(bool(self.cfg.get("pro_spotify_rpc_enabled", self.cfg.get("pro_spotify_enabled", True))))
            nt_style = str(self.cfg.get("pro_nametag_style", "Auto (Gold PRO)") or "Auto (Gold PRO)")
            if self.badge_style_cb.findText(nt_style) >= 0:
                self.badge_style_cb.setCurrentText(nt_style)
            self.badge_tag_in.setText(str(self.cfg.get("pro_nametag_tag", "PRO") or "PRO"))
            self.chk_badge_text.setChecked(bool(self.cfg.get("pro_nametag_show_text", True)))
            self.chk_badge_crown.setChecked(bool(self.cfg.get("pro_nametag_crown", True)))
            self.chk_badge_gold.setChecked(bool(self.cfg.get("pro_nametag_gold_name", True)))
            self.chk_badge_chroma.setChecked(bool(self.cfg.get("pro_nametag_chroma", False)))
            if hb is not None:
                self.hz_inst_in.setText(str(self.cfg.get(getattr(hb, "CONFIG_INSTANCE_KEY", "horizon_instance"), "")))
            try:
                hw = getattr(self, "_cached_hw_profile", None)
                if hw is None:
                    hw = OptimizationEngine.recommend_hardware_profile()
                    self._cached_hw_profile = hw
                self.hw_summary_lbl.setText(
                    f"Detected Hardware: {hw.get('total_ram_mb', 8192)} MB RAM  •  {hw.get('cpu_cores', 4)} CPU Threads  •  Recommended: {hw.get('recommended_ram_mb', 4096)} MB"
                )
            except Exception:
                self.hw_summary_lbl.setText("Click Auto-Tune to detect optimal RAM, GC & CPU threads.")
            self._refresh_status_pills()
        finally:
            self._syncing_pro = False

    def _redeem_key(self) -> None:
        code = self.key_input.text().strip()
        if not code:
            self.toast_requested.emit("Enter your LCX access code first.")
            return
        ok, msg = LicenseManager(self.cfg).redeem(code)
        self.key_status.setText(msg)
        self.toast_requested.emit(msg)
        if ok:
            self._save_cfg(self.cfg)
            self._refresh_status_pills()
            self.settings_saved.emit()

    def _ping_server(self) -> None:
        addr = self.quickplay_in.text().strip()
        self.ping_status.setText("Pinging server...")
        w = _ServerPingWorker(addr, self)
        self._ping_worker = w
        w.done.connect(lambda m: self.ping_status.setText(m))
        w.finished.connect(w.deleteLater)
        w.start()

    def _save_quickplay(self) -> None:
        self.cfg.set("quick_play_enabled", self.chk_quickplay.isChecked())
        self.cfg.set("quick_play_server", self.quickplay_in.text().strip())
        self._save_cfg(self.cfg)
        self.toast_requested.emit("Quick-Play server settings saved.")
        self.settings_saved.emit()

    def _run_autotune(self) -> None:
        try:
            hw = OptimizationEngine.recommend_hardware_profile()
            rec_ram = int(hw.get("recommended_ram_mb", 4096))
            cores = int(hw.get("cpu_cores", 0))
            self.cfg.set("allocated_ram_mb", rec_ram)
            self.cfg.set("cpu_cores", cores)
            self.cfg.set("multicore_optimization", True)
            self._save_cfg(self.cfg)
            self.toast_requested.emit(f"Auto-Tuned: {rec_ram} MB RAM, {cores} threads, Multicore ON.")
            self.settings_saved.emit()
        except Exception as exc:
            self.toast_requested.emit(f"Auto-Tune failed: {exc}")

    def _on_pro_spotify_toggled(self, _checked: bool = False) -> None:
        if getattr(self, "_syncing_pro", False):
            return
        self._save_pro_rpc_spotify(silent_toast=False)

    def _save_pro_rpc_spotify(self, silent_toast: bool = False) -> None:
        if not bool(LicenseManager(self.cfg).is_unlocked()):
            self.toast_requested.emit("Unlock LowCore Premium to use Custom Discord Status & Spotify RPC.")
            return
        custom_txt = self.pro_rpc_status_in.text().strip()
        show_bar = self.chk_pro_spotify_bar.isChecked()
        spot_rpc = self.chk_pro_spotify_rpc.isChecked()
        self.cfg.set("custom_rpc_status", custom_txt)
        self.cfg.set("pro_rpc_text", custom_txt)
        self.cfg.set("pro_rpc_enabled", bool(custom_txt))
        self.cfg.set("show_spotify_bar", show_bar)
        self.cfg.set("pro_spotify_rpc_enabled", spot_rpc)
        self.cfg.set("pro_spotify_enabled", spot_rpc)
        self._save_cfg(self.cfg)
        if not silent_toast:
            self.toast_requested.emit("Custom Discord Status & Spotify RPC settings saved!")
        self.settings_saved.emit()

    def _on_store_primary(self, pack: Dict[str, Any]) -> None:
        is_pro = bool(LicenseManager(self.cfg).is_unlocked())
        if is_pro and pack.get("included_in_pro", False):
            act = pack.get("pro_action", "")
            if act == "wardrobe":
                self.open_wardrobe_requested.emit()
                return
            if act == "badge_studio":
                self._scroll.ensureWidgetVisible(self._badge_anchor, 0, 40)
                return
            self.toast_requested.emit(f"{pack['title']} is already unlocked on this PC!")
            return
        try:
            QApplication.clipboard().setText(str(pack.get("order_text") or pack["title"]))
            self.toast_requested.emit("Order message copied! Paste it in Discord #paid-donations.")
        except Exception:
            self.toast_requested.emit("Opening Discord #paid-donations...")
        webbrowser.open(DISCORD_INVITE_URL)

    def _update_badge_preview(self) -> None:
        if not hasattr(self, "badge_preview_box"):
            return
        t = self._theme
        style = self.badge_style_cb.currentText() or "Auto (Gold PRO)"
        raw_tag = self.badge_tag_in.text().strip()
        tag = "".join(c for c in raw_tag if c.isalnum() or c in "_+-★ ").strip()[:10] or "PRO"
        star = "★ " if self.chk_badge_crown.isChecked() else ""
        tag_part = f"[{tag}] " if (self.chk_badge_text.isChecked() or style == "Text Tag") else ""
        acc = ""
        try:
            active_id = str(self.cfg.get("active_account") or "")
            accts = self.cfg.get("accounts") or {}
            if isinstance(accts, dict) and active_id in accts and isinstance(accts[active_id], dict):
                acc = str(accts[active_id].get("name") or "")
        except Exception:
            acc = ""
        pname = acc or "LowCorePlayer"

        col = "#FBBF24"
        if style == "Classic White":
            col = t["text"]
        elif style == "Crimson":
            col = "#FB7185"
        elif style == "Chroma [PRO]" or self.chk_badge_chroma.isChecked():
            col = "#C084FC"
        elif self.chk_badge_gold.isChecked():
            col = "#FBBF24"
        else:
            col = t["accent"]
        name_col = "#FBBF24" if self.chk_badge_gold.isChecked() else t["text"]
        self.badge_preview_box.setText(
            f"<span style='color:{t['text_sub']};'>In-Game Nametag Preview:</span>  "
            f"<span style='color:{col};'>{star}{tag_part}</span>"
            f"<span style='color:{name_col};'>{pname}</span>"
        )

    def _save_sovereign_badge(self, silent_toast: bool = False) -> None:
        if not bool(LicenseManager(self.cfg).is_unlocked()):
            self.toast_requested.emit("Unlock LowCore PRO to customize & sync your Sovereign In-Game Badge.")
            return
        style = self.badge_style_cb.currentText() or "Auto (Gold PRO)"
        raw_tag = self.badge_tag_in.text().strip()
        nt_tag = "".join(c for c in raw_tag if c.isalnum() or c in "_+-★ ").strip()[:10] or "PRO"
        self.badge_tag_in.setText(nt_tag)
        self.cfg.set("pro_nametag_customized", True)
        self.cfg.set("pro_nametag_style", style)
        self.cfg.set("pro_nametag_tag", nt_tag)
        self.cfg.set("pro_nametag_show_text", self.chk_badge_text.isChecked())
        self.cfg.set("pro_nametag_crown", self.chk_badge_crown.isChecked())
        self.cfg.set("pro_nametag_gold_name", self.chk_badge_gold.isChecked())
        self.cfg.set("pro_nametag_chroma", self.chk_badge_chroma.isChecked())
        self._save_cfg(self.cfg)

        # Immediately sync updated badge settings into all existing LowCore instances
        try:
            from core.instance_manager import InstanceManager
            from core.game_launcher import sync_cosmetics_to_instance
            gdir = str(self.cfg.get("game_dir") or os.path.join(os.path.expanduser("~"), ".lowcoreclient"))
            accts = self.cfg.get("accounts") or {}
            act_id = str(self.cfg.get("active_account") or "")
            act_acc = accts.get(act_id) if isinstance(accts, dict) else None
            for inst in InstanceManager(gdir).list_instances():
                ip = inst.get("path", "") if isinstance(inst, dict) else ""
                if ip and os.path.isdir(ip):
                    sync_cosmetics_to_instance(ip, account=act_acc, cfg_data=getattr(self.cfg, "data", None))
        except Exception:
            pass

        self._update_badge_preview()
        if not silent_toast:
            self.toast_requested.emit(f"Sovereign Badge [{nt_tag}] saved & synced to Minecraft!")
        self.settings_saved.emit()

    def _horizon_setup(self) -> None:
        if hb is None:
            self.toast_requested.emit("Horizon bridge is unavailable.")
            return
        try:
            if self.hz_inst_in.text().strip():
                self.cfg.set(getattr(hb, "CONFIG_INSTANCE_KEY", "horizon_instance"), self.hz_inst_in.text().strip())
                self._save_cfg(self.cfg)
            lbin = hb.find_launcher(self.cfg.get(getattr(hb, "CONFIG_LAUNCHER_PATH_KEY", "horizon_launcher_path"), ""))
            if not lbin:
                self.toast_requested.emit("Locate your Horizon launcher binary first.")
                return
            code, out = hb.install_latest(lbin)
            self.toast_requested.emit("Horizon setup completed!" if code == 0 else f"Horizon setup exited ({code}).")
            self._refresh_status_pills()
        except Exception as exc:
            self.toast_requested.emit(f"Horizon setup error: {exc}")

    def _horizon_locate(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Horizon Binary", os.path.expanduser("~"))
        if path and hb is not None:
            self.cfg.set(getattr(hb, "CONFIG_LAUNCHER_PATH_KEY", "horizon_launcher_path"), path)
            self._save_cfg(self.cfg)
            self._hz_bin_cache_key = None
            self._refresh_status_pills()
            self.toast_requested.emit("Horizon binary path saved.")

    def _horizon_launch(self) -> None:
        if hb is None:
            self.toast_requested.emit("Horizon bridge is unavailable.")
            return
        try:
            lbin = hb.find_launcher(self.cfg.get(getattr(hb, "CONFIG_LAUNCHER_PATH_KEY", "horizon_launcher_path"), ""))
            if not lbin:
                self.toast_requested.emit("Locate your Horizon binary first.")
                return
            inst_nm = self.hz_inst_in.text().strip() or None
            hb.start_play(lbin, instance_name=inst_nm)
            self.toast_requested.emit("Launching Horizon (Rust)...")
        except Exception as exc:
            self.toast_requested.emit(f"Horizon launch failed: {exc}")


# ---------------------------------------------------------------------------
# 3. Dedicated Donations Main Tab (Faithful Classic LowCore Support Hub)
# ---------------------------------------------------------------------------

class DonationsTabView(QWidget):
    open_premium_requested = pyqtSignal()

    def __init__(
        self,
        theme: Dict[str, Any],
        icon_fn: Callable[[str, str, int], QPixmap],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._theme = _merge_theme(theme)
        self._icon_fn = icon_fn
        self.setObjectName("donationsTabRoot")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setAutoFillBackground(False)

        inner = QWidget()
        inner.setObjectName("donScrollInner")
        inner.setStyleSheet("QWidget#donScrollInner { background: transparent; }")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(32, 24, 32, 28)
        lay.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        # Hero Card
        hero = QFrame()
        hero.setObjectName("donHeroCard")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(22, 20, 22, 20)
        hl.setSpacing(16)
        self._heart_badge = QLabel()
        self._heart_badge.setFixedSize(46, 46)
        self._heart_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self._heart_badge)

        ht = QVBoxLayout()
        ht.setSpacing(4)
        self._title = QLabel("SUPPORT LOWCORE & GET PREMIUM")
        self._title.setFont(_mfont(18, 800))
        ht.addWidget(self._title)
        self._sub = QLabel(
            "Follow the steps below to unlock LowCore Premium with a 1-use access code, or jump straight to Patreon without joining Discord."
        )
        self._sub.setFont(_mfont(9, 500))
        self._sub.setWordWrap(True)
        ht.addWidget(self._sub)
        hl.addLayout(ht, 1)
        lay.addWidget(hero)

        # Two-column Options Row
        opt_row = QHBoxLayout()
        opt_row.setSpacing(14)

        # Option 1: Discord -> #paid-donations
        c1 = QFrame()
        c1.setObjectName("donCard")
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(20, 18, 20, 18)
        l1.setSpacing(12)
        h1 = QLabel("OPTION 1  •  DISCORD & TICKET SUPPORT")
        h1.setFont(_mfont(9, 800))
        h1.setObjectName("donAccentLbl")
        l1.addWidget(h1)

        s1 = QLabel(
            "1. Join the official LowCore Discord community.\n"
            "2. Head to #paid-donations and follow the instructions.\n"
            "3. Receive your unique LCX-XXXXX-XXXXX-XXXXX key.\n"
            "4. Paste it in the Premium tab to unlock all Pro features instantly."
        )
        s1.setWordWrap(True)
        s1.setFont(_mfont(9, 500))
        s1.setObjectName("donStepBox")
        l1.addWidget(s1)

        b1_row = QHBoxLayout()
        b1_row.setSpacing(10)
        btn_disc = QPushButton("Join Official Discord")
        btn_disc.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_disc.setFixedHeight(38)
        btn_disc.clicked.connect(lambda: webbrowser.open(DISCORD_INVITE_URL))
        b1_row.addWidget(btn_disc)

        btn_redeem = QPushButton("Redeem Premium Code")
        btn_redeem.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_redeem.setFixedHeight(38)
        btn_redeem.clicked.connect(self.open_premium_requested.emit)
        b1_row.addWidget(btn_redeem)
        b1_row.addStretch(1)
        l1.addLayout(b1_row)
        l1.addStretch(1)
        opt_row.addWidget(c1, 1)

        # Option 2: Instant Patreon
        c2 = QFrame()
        c2.setObjectName("donCard")
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(20, 18, 20, 18)
        l2.setSpacing(12)
        h2 = QLabel("OPTION 2  •  INSTANT PATREON SUPPORT")
        h2.setFont(_mfont(9, 800))
        h2.setObjectName("donAccentLbl")
        l2.addWidget(h2)

        s2 = QLabel(
            "Prefer to skip Discord? Support LowCore development directly on Patreon to fund hosting, faster updates, "
            "new performance profiles, and receive your LowCore Premium access code."
        )
        s2.setWordWrap(True)
        s2.setFont(_mfont(9, 500))
        s2.setObjectName("donSub")
        l2.addWidget(s2)

        btn_pat = QPushButton("Open Patreon Support Page")
        btn_pat.setObjectName("donPrimaryBtn")
        btn_pat.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_pat.setFixedHeight(40)
        btn_pat.clicked.connect(lambda: webbrowser.open(PATREON_DONATE_URL))
        l2.addWidget(btn_pat)
        l2.addStretch(1)
        opt_row.addWidget(c2, 1)

        lay.addLayout(opt_row)
        lay.addStretch(1)
        self._applied_theme_sig = None
        self.set_theme(self._theme)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        merged = _merge_theme(theme)
        sig = (
            merged["accent"], merged["bg"], merged["card_bg"], merged["border"],
            merged["text"], merged["text_sub"], merged["input_bg"], merged["pill_bg"],
        )
        if sig == self._applied_theme_sig:
            return
        self._applied_theme_sig = sig
        self._theme = merged
        t = self._theme
        ac = t["accent"]
        ink = t["accent_text"]
        self._heart_badge.setPixmap(self._icon_fn("heart", ac, 24))
        self._heart_badge.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 12px;"
        )
        self._title.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self._sub.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        don_outline = "rgba(15, 23, 42, 0.28)" if t.get("is_light") else "rgba(255, 255, 255, 0.34)"
        self.setStyleSheet(
            f"QWidget#donationsTabRoot {{ background: transparent; }}"
            f"QFrame#donHeroCard {{ background: {t['card_bg']}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 16px; }}"
            f"QFrame#donCard {{ background: {t['card_bg']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            f"QLabel#donAccentLbl {{ color: {ac}; background: transparent; letter-spacing: 0.7px; }}"
            f"QLabel#donSub {{ color: {t['text_sub']}; background: transparent; }}"
            f"QLabel#donStepBox {{ color: {t['text']}; background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 12px 14px; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 0 16px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.48)}; }}"
            f"QPushButton#donPrimaryBtn {{ background: {ac}; color: {ink}; border: 1.5px solid {don_outline}; font-weight: 800; padding: 0 20px; }}"
            f"QPushButton#donPrimaryBtn:hover {{ background: {t['accent_hover']}; border-color: {ink}; }}"
        )
