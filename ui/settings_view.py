"""
LowCore Built-In Settings View — Classic Horizontal Icon-Tab Bar on Modern LowCore UI (PyQt6)

Features:
- Classic LowCore horizontal icon-tab bar with smooth sliding active pill & glowing bottom indicator.
- Full ThemeManager palette propagation + live instant theme switching (persists both theme_name & theme).
- Sleek AnimatedToggleSwitch (sliding circular thumb pill switches) & AnimatedDropdown everywhere.
- Unsaved-changes tracking with header indicator badge & save/discard helpers for leave confirmation.
- Modern Account Cards showing real Minecraft 2D skin heads via AvatarService.
- Zero Premium clutter inside Settings (Premium, Horizon, Console, and Donations are dedicated top-level tabs).
"""

from __future__ import annotations

from functools import lru_cache
import os
import re
from typing import Any, Callable, Dict, List, Optional

from PyQt6.QtCore import QEasingCurve, QRectF, QRegularExpression, QSize, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.avatar_service import AvatarService
try:
    from core.i18n import I18n, LANGUAGE_META
except Exception:
    I18n = None
    LANGUAGE_META = [
        ("en", "English", "Default interface language"),
        ("es", "Español (Spanish)", "Interfaz completa en español"),
        ("ru", "Русский (Russian)", "Полный интерфейс на русском языке"),
        ("lt", "Lietuvių (Lithuanian)", "Pilna lietuviška sąsaja"),
        ("de", "Deutsch (German)", "Vollständige deutsche Benutzeroberfläche"),
        ("fr", "Français (French)", "Interface complète en français"),
        ("pt", "Português (Portuguese)", "Interface completa em português"),
        ("pl", "Polski (Polish)", "Pełny polski interfejs"),
        ("uk", "Українська (Ukrainian)", "Повний інтерфейс українською мовою"),
        ("ar", "العربية (Arabic)", "الواجهة الكاملة باللغة العربية"),
    ]
from core.theme_manager import ThemeManager
from core.version import APP_VERSION
from ui.shell_overlays import AnimatedDropdown, AnimatedToggleSwitch

try:
    from core.license import LicenseManager
except Exception:
    LicenseManager = None


def _st(key: str, fallback: str) -> str:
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

RAM_PRESETS = [
    ("Auto-Detect (Recommended)", 0),
    ("2048 MB  (2 GB — Light)", 2048),
    ("4096 MB  (4 GB — Recommended)", 4096),
    ("6144 MB  (6 GB — Modded)", 6144),
    ("8192 MB  (8 GB — High-End)", 8192),
    ("12288 MB  (12 GB — Ultra)", 12288),
    ("16384 MB  (16 GB — Extreme)", 16384),
]

MEM_MODES = [
    ("Ask Before Entering Low-RAM Idle Mode (Recommended)", "ask"),
    ("Keep Launcher Open", "keep"),
    ("Minimize to System Tray & Trim RAM", "tray"),
    ("Minimize to Taskbar & Trim RAM", "minimize"),
    ("Close Launcher & Relaunch After Exit", "close"),
]

CLOSE_MODES = [
    ("Minimize to System Tray & Run in Background (Recommended)", "tray"),
    ("Exit LowCore Completely", "exit"),
]

LANG_OPTIONS = [(label, code) for code, label, _desc in LANGUAGE_META]


@lru_cache(maxsize=64)
def _sfont(pt: int, wt: int = 500) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Plus Jakarta Sans", "Inter", "Arial", "Noto Sans"])
    f.setStyleHint(QFont.StyleHint.SansSerif)
    f.setPointSize(pt)
    f.setWeight(QFont.Weight(wt))
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def _col(h: str, a: int = 255) -> QColor:
    c = QColor(h)
    if not c.isValid():
        c = QColor("#10B981")
    c.setAlpha(max(0, min(255, a)))
    return c


def _rgba(h: str, a: float) -> str:
    c = _col(h)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a:.3f})"


def _ink(h: str) -> str:
    c = _col(h)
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


class _ClassicSettingsTabBtn(QPushButton):
    """Horizontal icon+label tab button inside _AnimatedSettingsTabBar (indicator glides underneath)."""

    def __init__(
        self,
        key: str,
        label: str,
        icon_kind: str,
        icon_fn: Callable[[str, str, int], QPixmap],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(label.replace("&", "&&"), parent)
        self.key = key
        self._icon_kind = icon_kind
        self._icon_fn = icon_fn
        self._active = False
        self._theme = _merge_theme(None)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self.setFont(_sfont(9, 700))
        self.setIconSize(QSize(16, 16))

    def set_state(self, active: bool, theme: Dict[str, Any]) -> None:
        self._active = active
        self._theme = _merge_theme(theme)
        t = self._theme
        ac = t["accent"]
        ic_col = ac if active else t["text_sub"]
        self.setIcon(QIcon(self._icon_fn(self._icon_kind, ic_col, 16)))
        if active:
            self.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {t['text']}; "
                f"border: none; border-radius: 10px; padding: 0 15px; font-weight: 800; }}"
            )
        else:
            self.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {t['text_sub']}; "
                f"border: none; border-radius: 10px; padding: 0 15px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {_rgba(t['text'], 0.05)}; color: {t['text']}; }}"
            )
        self.update()


class _AnimatedSettingsTabBar(QFrame):
    """Classic Settings tab bar with a smoothly gliding active highlight pill + glowing underline."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("settingsTabBar")
        self._theme = _merge_theme(None)
        self._active_btn: Optional[QPushButton] = None
        self._ind_x = 0.0
        self._ind_w = 0.0
        self._has_ind = False

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(230)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self._start_x = 0.0
        self._start_w = 0.0
        self._end_x = 0.0
        self._end_w = 0.0

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)
        self.update()

    def set_active_button(self, btn: QPushButton, animate: bool = True) -> None:
        self._active_btn = btn
        if not self.isVisible() or btn.width() <= 2:
            self._anim.stop()
            self._has_ind = False
            QTimer.singleShot(0, self._snap_to_active)
            return
        tx = float(btn.x())
        tw = float(btn.width())
        if not self._has_ind or not animate:
            self._anim.stop()
            self._ind_x = tx
            self._ind_w = tw
            self._has_ind = True
            self.update()
            return
        self._start_x = self._ind_x
        self._start_w = self._ind_w
        self._end_x = tx
        self._end_w = tw
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _snap_to_active(self) -> None:
        self._anim.stop()
        if self._active_btn is not None and self._active_btn.width() > 2:
            self._ind_x = float(self._active_btn.x())
            self._ind_w = float(self._active_btn.width())
            self._has_ind = True
            self.update()

    def _on_anim(self, val: Any) -> None:
        t = float(val)
        self._ind_x = self._start_x + (self._end_x - self._start_x) * t
        self._ind_w = self._start_w + (self._end_w - self._start_w) * t
        self._has_ind = True
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._snap_to_active()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._snap_to_active()
        QTimer.singleShot(0, self._snap_to_active)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._active_btn is not None and not self._has_ind and self._active_btn.width() > 2:
            self._ind_x = float(self._active_btn.x())
            self._ind_w = float(self._active_btn.width())
            self._has_ind = True
        if not self._has_ind or self._ind_w <= 2 or self._ind_w > max(120.0, self.width() * 0.65):
            if self._active_btn is not None and 2 < self._active_btn.width() < self.width() * 0.65:
                self._ind_x = float(self._active_btn.x())
                self._ind_w = float(self._active_btn.width())
            else:
                return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ac = self._theme["accent"]
        y = float(self._active_btn.y()) if self._active_btn else 6.0
        h = float(self._active_btn.height()) if self._active_btn else (self.height() - 12.0)

        # Gliding tinted pill behind active tab
        pill = QRectF(self._ind_x + 0.5, y + 0.5, self._ind_w - 1.0, h - 1.0)
        p.setBrush(_col(ac, 36))
        p.setPen(QPen(_col(ac, 140), 1.0))
        p.drawRoundedRect(pill, 10.0, 10.0)

        # Gliding glowing bottom accent underline bar
        bar_w = max(26.0, self._ind_w - 28.0)
        bar_x = self._ind_x + (self._ind_w - bar_w) / 2.0
        bar_y = y + h - 4.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_col(ac, 75))
        p.drawRoundedRect(QRectF(bar_x - 3.0, bar_y - 1.5, bar_w + 6.0, 6.0), 3.0, 3.0)
        p.setBrush(_col(ac, 255))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, 3.0), 1.5, 1.5)
        p.end()


class BuiltInSettingsView(QWidget):
    """Built-in Settings page styled with Classic LowCore horizontal icon tabs & full theme support."""

    back_requested = pyqtSignal()
    settings_saved = pyqtSignal()
    accounts_changed = pyqtSignal()
    scan_risky_requested = pyqtSignal()
    toast_requested = pyqtSignal(str)
    theme_preview_requested = pyqtSignal(str)
    language_preview_requested = pyqtSignal(str)
    open_premium_requested = pyqtSignal()
    check_updates_requested = pyqtSignal()
    apply_update_requested = pyqtSignal()
    review_tos_requested = pyqtSignal()
    disable_lowcore_warn_requested = pyqtSignal()
    dirty_changed = pyqtSignal(bool)
    _avatar_ready_sig = pyqtSignal()

    def __init__(
        self,
        cfg_mgr: Any,
        base_dir: str,
        theme: Dict[str, Any],
        changelog_text: str,
        icon_fn: Callable[[str, str, int], QPixmap],
        helpers: Dict[str, Callable],
        worker_classes: Dict[str, Any],
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.cfg = cfg_mgr
        self.base_dir = base_dir
        self._theme = _merge_theme(theme)
        self._changelog = changelog_text
        self._icon_fn = icon_fn
        self._helpers = helpers
        self._workers = worker_classes
        self._current_section = "general"
        self._dropdowns: List[AnimatedDropdown] = []
        self._toggles: List[AnimatedToggleSwitch] = []
        self._login_worker: Any = None
        self._upd_worker: Any = None
        self._apply_worker: Any = None
        self._syncing = False
        self._dirty = False
        self._saved_theme_name = "Dark Mode"
        self._saved_lang = "en"
        self._applied_theme_sig = None
        self._avatar_ready_sig.connect(lambda: self._refresh_accounts_ui(force=True))

        self.setObjectName("settingsRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 20, 32, 22)
        root.setSpacing(14)

        # ---- Top Header Row ----
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        self.btn_back = QPushButton("  Back")
        self.btn_back.setObjectName("ghostBtn")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setFixedHeight(34)
        self.btn_back.setFont(_sfont(9, 700))
        self.btn_back.clicked.connect(self.back_requested.emit)
        hdr.addWidget(self.btn_back)

        self._title_lbl = QLabel("Settings")
        self._title_lbl.setFont(_sfont(22, 800))
        hdr.addWidget(self._title_lbl)

        self._ver_pill = QLabel(f"v{APP_VERSION}")
        self._ver_pill.setFont(_sfont(8, 800))
        hdr.addWidget(self._ver_pill)

        self._unsaved_pill = QLabel("Unsaved Changes")
        self._unsaved_pill.setFont(_sfont(8, 800))
        self._unsaved_pill.hide()
        hdr.addWidget(self._unsaved_pill)

        hdr.addStretch(1)

        self.btn_save = QPushButton("Save Settings")
        self.btn_save.setObjectName("settingsPrimaryBtn")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setFixedHeight(36)
        self.btn_save.clicked.connect(self._save_all)
        hdr.addWidget(self.btn_save)
        root.addLayout(hdr)

        # ---- Classic LowCore Horizontal Icon-Tab Bar with Smooth Gliding Pill ----
        self.tab_bar_card = _AnimatedSettingsTabBar()
        tb_l = QHBoxLayout(self.tab_bar_card)
        tb_l.setContentsMargins(8, 6, 8, 6)
        tb_l.setSpacing(6)

        self._nav_btns: Dict[str, _ClassicSettingsTabBtn] = {}
        self._lang_cards: Dict[str, QPushButton] = {}
        self._selected_lang: str = "en"
        self._section_order = [
            ("general", "General", "gear"),
            ("language", "Language", "globe"),
            ("performance", "Performance", "sliders"),
            ("accounts", "Accounts", "user"),
            ("discord", "Discord & Privacy", "bell"),
            ("proxy", "Proxy", "shield"),
            ("updates", "Updates & Safety", "refresh"),
        ]
        for key, lbl, ico in self._section_order:
            btn = _ClassicSettingsTabBtn(key, lbl, ico, self._icon_fn)
            btn.clicked.connect(lambda _c=False, k=key: self.select_section(k, animate=True))
            self._nav_btns[key] = btn
            tb_l.addWidget(btn)
        tb_l.addStretch(1)
        root.addWidget(self.tab_bar_card)

        # ---- Content Stack ----
        self.stack = QStackedWidget()
        self.stack.addWidget(self._wrap_scroll(self._build_general_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_language_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_performance_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_accounts_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_discord_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_proxy_page()))
        self.stack.addWidget(self._wrap_scroll(self._build_updates_page()))
        root.addWidget(self.stack, 1)

        self._connect_dirty_signals()
        self.set_theme(self._theme)
        self.sync_from_config()
        self.apply_language()
        self.select_section("general", animate=False)

    def _wrap_scroll(self, widget: QWidget) -> QScrollArea:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        sc.viewport().setAutoFillBackground(False)
        widget.setObjectName("settingsScrollPage")
        widget.setStyleSheet("QWidget#settingsScrollPage { background: transparent; }")
        sc.setWidget(widget)
        return sc

    def _make_card(self, title: str, subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("settingsCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        t_lbl = QLabel(title)
        t_lbl.setFont(_sfont(13, 800))
        t_lbl.setObjectName("cardTitle")
        lay.addWidget(t_lbl)
        s_lbl = None
        if subtitle:
            s_lbl = QLabel(subtitle)
            s_lbl.setFont(_sfont(9, 500))
            s_lbl.setObjectName("cardSub")
            s_lbl.setWordWrap(True)
            lay.addWidget(s_lbl)
        card._title_lbl = t_lbl
        card._sub_lbl = s_lbl
        return card, lay

    def _make_dropdown(self) -> AnimatedDropdown:
        dd = AnimatedDropdown(self._theme)
        self._dropdowns.append(dd)
        return dd

    def _make_toggle(self, text: str, pt: int = 9, wt: int = 700) -> AnimatedToggleSwitch:
        tg = AnimatedToggleSwitch(text, self._theme)
        tg.setFont(_sfont(pt, wt))
        self._toggles.append(tg)
        return tg

    def _field_lbl(self, text: str) -> QLabel:
        l = QLabel(text)
        l.setFont(_sfont(9, 700))
        l.setObjectName("cardSub")
        return l

    def _connect_dirty_signals(self) -> None:
        self.theme_cb.currentIndexChanged.connect(self._on_theme_picked)
        self.mem_cb.currentIndexChanged.connect(lambda _i=0: self._mark_dirty())
        self.close_cb.currentIndexChanged.connect(lambda _i=0: self._mark_dirty())
        self.lang_cb.currentIndexChanged.connect(self._on_lang_combo_changed)
        self.dir_in.textChanged.connect(lambda _s="": self._mark_dirty())

        self.ram_cb.currentIndexChanged.connect(lambda _i=0: self._mark_dirty())
        self.chk_multicore.toggled.connect(lambda _c=False: self._mark_dirty())
        self.gc_cb.currentIndexChanged.connect(lambda _i=0: self._mark_dirty())
        self.cores_spin.valueChanged.connect(lambda _v=0: self._mark_dirty())
        self.chk_res.toggled.connect(lambda _c=False: self._mark_dirty())
        self.res_w.valueChanged.connect(lambda _v=0: self._mark_dirty())
        self.res_h.valueChanged.connect(lambda _v=0: self._mark_dirty())
        self.custom_jvm_in.textChanged.connect(lambda: self._mark_dirty())

        self.chk_rpc.toggled.connect(self._on_rpc_master_toggled)
        for _tg in (
            self.chk_rpc_skin,
            self.chk_rpc_username,
            self.chk_rpc_version,
            self.chk_rpc_inst,
            self.chk_rpc_timer,
            self.chk_rpc_spotify,
        ):
            _tg.toggled.connect(self._on_rpc_option_changed)
        self.rpc_custom_in.textChanged.connect(lambda _s="": self._on_rpc_option_changed())
        self.chk_spotify_bar.toggled.connect(lambda _c=False: self._mark_dirty())
        self.chk_auto_console.toggled.connect(lambda _c=False: self._mark_dirty())

        self.chk_proxy.toggled.connect(lambda _c=False: self._mark_dirty())
        self.proxy_type.currentIndexChanged.connect(lambda _i=0: self._mark_dirty())
        self.proxy_host.textChanged.connect(lambda _s="": self._mark_dirty())
        self.proxy_port.valueChanged.connect(lambda _v=0: self._mark_dirty())

    def _on_theme_picked(self, _idx: int = 0) -> None:
        if self._syncing:
            return
        self._mark_dirty()
        picked = self.theme_cb.currentText()
        if picked:
            self.theme_preview_requested.emit(picked)

    def _mark_dirty(self) -> None:
        if self._syncing:
            return
        if not self._dirty:
            self._dirty = True
            self._unsaved_pill.show()
            self.dirty_changed.emit(True)

    def _clear_dirty(self) -> None:
        was_dirty = self._dirty
        self._dirty = False
        self._unsaved_pill.hide()
        if was_dirty:
            self.dirty_changed.emit(False)

    def has_unsaved_changes(self) -> bool:
        return bool(self._dirty)

    def discard_changes(self) -> None:
        self.sync_from_config()
        if self._saved_theme_name:
            self.theme_preview_requested.emit(self._saved_theme_name)
        if self._saved_lang:
            self.language_preview_requested.emit(self._saved_lang)

    def save_all(self) -> None:
        self._save_all()

    # ---- 0. General ----
    def _build_general_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._gen_card, cl = self._make_card(
            "General Preferences",
            "Choose your theme, memory behavior, language, and Minecraft data directory.",
        )

        self._lbl_color_theme = self._field_lbl("Color Theme")
        cl.addWidget(self._lbl_color_theme)
        self.theme_cb = self._make_dropdown()
        for name in ThemeManager.THEMES.keys():
            if name == "LowCore Obsidian":
                continue
            self.theme_cb.addItem(name, name)
        cl.addWidget(self.theme_cb)

        self._lbl_mem_release = self._field_lbl("Memory Release on Game Launch")
        cl.addWidget(self._lbl_mem_release)
        self.mem_cb = self._make_dropdown()
        for lbl, key in MEM_MODES:
            self.mem_cb.addItem(lbl, key)
        cl.addWidget(self.mem_cb)

        self._lbl_close_mode = self._field_lbl("Close Button (X) Behavior")
        cl.addWidget(self._lbl_close_mode)
        self.close_cb = self._make_dropdown()
        for lbl, key in CLOSE_MODES:
            self.close_cb.addItem(lbl, key)
        cl.addWidget(self.close_cb)

        cl.addSpacing(2)
        self.chk_auto_console = self._make_toggle(
            "Auto-redirect to Console tab when game assets finish loading", 9, 600
        )
        cl.addWidget(self.chk_auto_console)

        self._lbl_language = self._field_lbl("Language")
        cl.addWidget(self._lbl_language)
        self.lang_cb = self._make_dropdown()
        for lbl, code in LANG_OPTIONS:
            self.lang_cb.addItem(lbl, code)
        cl.addWidget(self.lang_cb)

        self._lbl_game_dir = self._field_lbl("Minecraft Game Directory")
        cl.addWidget(self._lbl_game_dir)
        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.dir_in = QLineEdit()
        self.dir_in.setFixedHeight(38)
        dir_row.addWidget(self.dir_in, 1)
        self._btn_browse_dir = QPushButton("Browse...")
        self._btn_browse_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_browse_dir.setFixedHeight(38)
        self._btn_browse_dir.clicked.connect(self._browse_dir)
        dir_row.addWidget(self._btn_browse_dir)
        cl.addLayout(dir_row)

        lay.addWidget(self._gen_card)
        lay.addStretch(1)
        return w

    # ---- 0b. Language (Dedicated Full 10-Language Selector) ----
    def _build_language_page(self) -> QWidget:
        from PyQt6.QtWidgets import QGridLayout

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._lang_card, cl = self._make_card(
            "Interface Language",
            "Choose your preferred language for LowCore Client. Click any language below and press Save Settings to apply.",
        )

        grid_box = QWidget()
        grid_box.setObjectName("langGridBox")
        grid_box.setStyleSheet("QWidget#langGridBox { background: transparent; }")
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 4, 0, 4)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        self._lang_cards.clear()
        for idx, (code, label, desc) in enumerate(LANGUAGE_META):
            btn = QPushButton()
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(64)
            btn.setObjectName("langCardBtn")
            bl = QHBoxLayout(btn)
            bl.setContentsMargins(14, 10, 14, 10)
            bl.setSpacing(12)

            badge = QLabel(code.upper())
            badge.setFixedSize(36, 36)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFont(_sfont(9, 800))
            badge.setObjectName("langCodeBadge")
            bl.addWidget(badge)

            col = QVBoxLayout()
            col.setSpacing(2)
            name_l = QLabel(label)
            name_l.setFont(_sfont(10, 800))
            name_l.setObjectName("cardTitle")
            col.addWidget(name_l)
            desc_l = QLabel(desc)
            desc_l.setFont(_sfont(8, 500))
            desc_l.setObjectName("cardSub")
            col.addWidget(desc_l)
            bl.addLayout(col, 1)

            status_l = QLabel("ACTIVE")
            status_l.setFont(_sfont(7, 800))
            status_l.setObjectName("langActivePill")
            status_l.hide()
            bl.addWidget(status_l)

            btn._badge_lbl = badge
            btn._status_lbl = status_l
            btn.clicked.connect(lambda _c=False, c=code: self._select_language_code(c))
            self._lang_cards[code] = btn
            grid.addWidget(btn, idx // 2, idx % 2)

        cl.addWidget(grid_box)
        lay.addWidget(self._lang_card)
        lay.addStretch(1)
        return w

    def _on_lang_combo_changed(self, _idx: int = 0) -> None:
        if self._syncing:
            return
        code = str(self.lang_cb.currentData() or "en")
        self._selected_lang = code
        self._refresh_language_cards()
        self._mark_dirty()
        self.language_preview_requested.emit(code)

    def _select_language_code(self, code: str) -> None:
        self._selected_lang = code
        self._syncing = True
        try:
            li = self.lang_cb.findData(code)
            if li >= 0:
                self.lang_cb.setCurrentIndex(li)
        finally:
            self._syncing = False
        self._refresh_language_cards()
        self._mark_dirty()
        self.language_preview_requested.emit(code)

    def _refresh_language_cards(self) -> None:
        t = self._theme
        ac = t["accent"]
        lang = str(getattr(I18n, "_current_lang", "en")) if I18n is not None else "en"
        sig = (self._selected_lang, ac, t["border"], t["pill_hover"], t["input_bg"], lang)
        if getattr(self, "_last_lang_cards_sig", None) == sig:
            return
        self._last_lang_cards_sig = sig
        for code, btn in self._lang_cards.items():
            active = (code == self._selected_lang)
            if active:
                btn.setStyleSheet(
                    f"QPushButton#langCardBtn {{ background: {_rgba(ac, 0.14)}; border: 1.5px solid {_rgba(ac, 0.72)}; border-radius: 12px; text-align: left; }}"
                    f"QPushButton#langCardBtn:hover {{ background: {_rgba(ac, 0.19)}; }}"
                )
                btn._badge_lbl.setStyleSheet(
                    f"background: {_rgba(ac, 0.24)}; color: {ac}; border: 1px solid {_rgba(ac, 0.55)}; border-radius: 9px;"
                )
                btn._status_lbl.setStyleSheet(
                    f"background: {_rgba(ac, 0.22)}; color: {ac}; border: 1px solid {_rgba(ac, 0.55)}; border-radius: 6px; padding: 2px 8px;"
                )
                btn._status_lbl.show()
            else:
                btn.setStyleSheet(
                    f"QPushButton#langCardBtn {{ background: {_rgba(t['input_bg'], 0.80)}; border: 1px solid {t['border']}; border-radius: 12px; text-align: left; }}"
                    f"QPushButton#langCardBtn:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.45)}; }}"
                )
                btn._badge_lbl.setStyleSheet(
                    f"background: {t['pill_bg']}; color: {t['text_sub']}; border: 1px solid {t['border']}; border-radius: 9px;"
                )
                btn._status_lbl.hide()

    # ---- 1. Performance (Clean, RAM Preset Dropdown — NO Premium Auto-Join!) ----
    def _build_performance_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._perf_card, cl = self._make_card(
            "Performance & JVM Tuning",
            "Configure allocated RAM presets, garbage collector, CPU threads, and launch resolution.",
        )

        self._lbl_alloc_ram = self._field_lbl("Allocated Memory (RAM)")
        cl.addWidget(self._lbl_alloc_ram)
        self.ram_cb = self._make_dropdown()
        for lbl, mb in RAM_PRESETS:
            self.ram_cb.addItem(lbl, mb)
        cl.addWidget(self.ram_cb)

        self.chk_multicore = self._make_toggle("Enable Multicore CPU Optimization", 9, 700)
        cl.addWidget(self.chk_multicore)

        gc_row = QHBoxLayout()
        gc_row.setSpacing(14)
        gc_col = QVBoxLayout()
        gc_col.setSpacing(6)
        self._lbl_gc_mode = self._field_lbl("Garbage Collector (GC Mode)")
        gc_col.addWidget(self._lbl_gc_mode)
        self.gc_cb = self._make_dropdown()
        for lbl, val in (
            ("Auto (Best for Java Version)", "auto"),
            ("G1GC (Balanced Low Pause)", "g1gc"),
            ("ZGC (Ultra-Low Latency — Java 21+)", "zgc"),
            ("Shenandoah (Low Pause)", "shenandoah"),
        ):
            self.gc_cb.addItem(lbl, val)
        gc_col.addWidget(self.gc_cb)
        gc_row.addLayout(gc_col, 2)

        core_col = QVBoxLayout()
        core_col.setSpacing(6)
        self._lbl_cpu_threads = self._field_lbl("CPU Threads (0 = Auto)")
        core_col.addWidget(self._lbl_cpu_threads)
        self.cores_spin = QSpinBox()
        self.cores_spin.setRange(0, 64)
        self.cores_spin.setFixedHeight(38)
        core_col.addWidget(self.cores_spin)
        gc_row.addLayout(core_col, 1)
        cl.addLayout(gc_row)

        self._lbl_custom_res = self._field_lbl("Custom Game Resolution")
        cl.addWidget(self._lbl_custom_res)
        res_row = QHBoxLayout()
        res_row.setSpacing(12)
        self.chk_res = self._make_toggle("Override Window Size", 9, 600)
        res_row.addWidget(self.chk_res)
        self.res_w = QSpinBox()
        self.res_w.setRange(640, 7680)
        self.res_w.setFixedHeight(36)
        self.res_w.setFixedWidth(110)
        res_row.addWidget(self.res_w)
        x_lbl = QLabel("×")
        x_lbl.setFont(_sfont(11, 700))
        res_row.addWidget(x_lbl)
        self.res_h = QSpinBox()
        self.res_h.setRange(480, 4320)
        self.res_h.setFixedHeight(36)
        self.res_h.setFixedWidth(110)
        res_row.addWidget(self.res_h)
        res_row.addStretch(1)
        cl.addLayout(res_row)

        jvm_hdr = QHBoxLayout()
        jvm_hdr.setSpacing(8)
        self._lbl_custom_jvm = self._field_lbl("Custom Java (JVM) Arguments")
        jvm_hdr.addWidget(self._lbl_custom_jvm)
        jvm_hdr.addStretch(1)
        self._btn_clear_jvm = QPushButton("Clear")
        self._btn_clear_jvm.setObjectName("ghostBtn")
        self._btn_clear_jvm.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_clear_jvm.setFixedHeight(26)
        self._btn_clear_jvm.clicked.connect(lambda: self.custom_jvm_in.clear())
        jvm_hdr.addWidget(self._btn_clear_jvm)
        cl.addLayout(jvm_hdr)

        self.custom_jvm_in = QPlainTextEdit()
        self.custom_jvm_in.setPlaceholderText(
            "-Xms512M -Xmx2G -XX:+UseG1GC -XX:+ParallelRefProcEnabled ... (Leave blank to use LowCore auto-tuning)"
        )
        _jvm_font = QFont()
        _jvm_font.setFamilies(["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "Segoe UI"])
        _jvm_font.setPointSize(9)
        self.custom_jvm_in.setFont(_jvm_font)
        self.custom_jvm_in.setTabChangesFocus(True)
        self.custom_jvm_in.setFixedHeight(78)
        cl.addWidget(self.custom_jvm_in)

        self._lbl_custom_jvm_hint = QLabel(
            "Optional. Paste space-separated Java flags here; custom -Xms, -Xmx, and GC flags safely override LowCore's auto-tuned defaults."
        )
        self._lbl_custom_jvm_hint.setFont(_sfont(8, 500))
        self._lbl_custom_jvm_hint.setObjectName("cardSub")
        self._lbl_custom_jvm_hint.setWordWrap(True)
        cl.addWidget(self._lbl_custom_jvm_hint)

        lay.addWidget(self._perf_card)

        # ---- Bundled lowcore.jar Mod Control & Warnings ----
        self._lowcore_mod_card, lcl = self._make_card(
            "LowCore In-Game Client Mod (lowcore.jar)",
            "Controls whether LowCore injects its bundled lowcore.jar mod on launch for FPS optimizations and the R-Shift Mod Menu.",
        )
        self.chk_disable_lowcore = self._make_toggle("Disable bundled lowcore.jar mod on launch", 9, 700)
        self.chk_disable_lowcore.toggled.connect(self._on_disable_lowcore_toggled)
        lcl.addWidget(self.chk_disable_lowcore)

        self._lowcore_warn_frame = QFrame()
        self._lowcore_warn_frame.setObjectName("lowcoreWarnBox")
        wfl = QVBoxLayout(self._lowcore_warn_frame)
        wfl.setContentsMargins(14, 10, 14, 10)
        wfl.setSpacing(4)
        self._lowcore_warn_lbl = QLabel(
            "Warning: Disabling lowcore.jar will decrease your FPS/render optimizations and remove the "
            "in-game R-Shift Mod Menu, R-Ctrl HUD Editor, Totem/Crystal HUDs, and LowCore modules."
        )
        self._lowcore_warn_lbl.setFont(_sfont(9, 600))
        self._lowcore_warn_lbl.setWordWrap(True)
        wfl.addWidget(self._lowcore_warn_lbl)
        lcl.addWidget(self._lowcore_warn_frame)

        lay.addWidget(self._lowcore_mod_card)
        lay.addStretch(1)
        return w

    def _on_disable_lowcore_toggled(self, checked: bool) -> None:
        self._refresh_lowcore_warn_style(checked)
        if self._syncing:
            return
        self._mark_dirty()
        if checked:
            self.disable_lowcore_warn_requested.emit()

    def revert_disable_lowcore(self) -> None:
        self._syncing = True
        try:
            self.chk_disable_lowcore.setChecked(False)
            self._refresh_lowcore_warn_style(False)
        finally:
            self._syncing = False
        if bool(self.cfg.get("disable_lowcore_mod", False)):
            self._mark_dirty()

    def _refresh_lowcore_warn_style(self, disabled_on: bool) -> None:
        if not hasattr(self, "_lowcore_warn_frame"):
            return
        if disabled_on:
            self._lowcore_warn_frame.setStyleSheet(
                "QFrame#lowcoreWarnBox { background: rgba(239, 68, 68, 0.14); "
                "border: 1.2px solid rgba(239, 68, 68, 0.55); border-radius: 10px; }"
            )
            self._lowcore_warn_lbl.setStyleSheet("color: #FCA5A5; background: transparent;")
        else:
            self._lowcore_warn_frame.setStyleSheet(
                "QFrame#lowcoreWarnBox { background: rgba(245, 158, 11, 0.11); "
                "border: 1px solid rgba(245, 158, 11, 0.42); border-radius: 10px; }"
            )
            self._lowcore_warn_lbl.setStyleSheet(
                f"color: {'#B45309' if self._theme.get('is_light') else '#FCD34D'}; background: transparent;"
            )

    # ---- 2. Accounts (Modern Cards with Real Minecraft 2D Skin Heads!) ----
    def _build_accounts_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._acc_card, acl = self._make_card(
            "Player Accounts",
            "Switch between Microsoft & Cracked Minecraft accounts with live 2D skin avatars.",
        )
        self.acc_cards_box = QWidget()
        self.acc_cards_box.setObjectName("accCardsBox")
        self.acc_cards_box.setStyleSheet("QWidget#accCardsBox { background: transparent; }")
        self.acc_cards_lay = QVBoxLayout(self.acc_cards_box)
        self.acc_cards_lay.setContentsMargins(0, 0, 0, 0)
        self.acc_cards_lay.setSpacing(8)
        acl.addWidget(self.acc_cards_box)
        lay.addWidget(self._acc_card)

        add_row = QHBoxLayout()
        add_row.setSpacing(14)

        self._ms_card, msl = self._make_card(
            "Sign in with Microsoft",
            "Official Microsoft OAuth Device Code sign-in — code copies to clipboard automatically.",
        )
        self.btn_ms_login = QPushButton("Sign in with Microsoft")
        self.btn_ms_login.setObjectName("settingsPrimaryBtn")
        self.btn_ms_login.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ms_login.setFixedHeight(40)
        self.btn_ms_login.clicked.connect(self._start_ms_login)
        msl.addWidget(self.btn_ms_login)

        self.ms_code_row = QFrame()
        self.ms_code_row.setObjectName("codePillBox")
        mcr = QHBoxLayout(self.ms_code_row)
        mcr.setContentsMargins(12, 8, 10, 8)
        self.ms_code_lbl = QLabel("")
        self.ms_code_lbl.setFont(_sfont(11, 800))
        self.ms_code_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mcr.addWidget(self.ms_code_lbl, 1)
        self._btn_copy_code = QPushButton("Copy Code")
        self._btn_copy_code.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_copy_code.setFixedHeight(28)
        self._btn_copy_code.clicked.connect(lambda: (QApplication.clipboard().setText(self._last_ms_code), self.toast_requested.emit("Device code copied!")))
        mcr.addWidget(self._btn_copy_code)
        self.ms_code_row.hide()
        msl.addWidget(self.ms_code_row)

        self._last_ms_code = ""
        self.ms_status = QLabel("Ready to sign in.")
        self.ms_status.setFont(_sfont(8, 600))
        self.ms_status.setObjectName("cardSub")
        self.ms_status.setWordWrap(True)
        msl.addWidget(self.ms_status)
        msl.addStretch(1)
        add_row.addWidget(self._ms_card, 1)

        self._off_card, ofl = self._make_card(
            "Add Cracked Profile",
            "Play singleplayer or cracked / LAN servers without a Microsoft account.",
        )
        self.off_input = QLineEdit()
        self.off_input.setPlaceholderText("Cracked username (3–16: letters, numbers, _)...")
        self.off_input.setMaxLength(16)
        self.off_input.setValidator(
            QRegularExpressionValidator(QRegularExpression(r"^[A-Za-z0-9_]{0,16}$"), self.off_input)
        )
        self.off_input.setFixedHeight(38)
        self.off_input.returnPressed.connect(self._add_offline)
        ofl.addWidget(self.off_input)
        self._btn_add_cracked = QPushButton("Add Cracked Account")
        self._btn_add_cracked.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_add_cracked.setFixedHeight(38)
        self._btn_add_cracked.clicked.connect(self._add_offline)
        ofl.addWidget(self._btn_add_cracked)
        ofl.addStretch(1)
        add_row.addWidget(self._off_card, 1)

        lay.addLayout(add_row)
        lay.addStretch(1)
        return w

    # ---- 3. Discord & Privacy (Full Classic LowCore RPC Controls + Spotify Integration) ----
    def _build_discord_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._rpc_card, cl = self._make_card(
            "Discord Rich Presence & Privacy",
            "Display your live Minecraft activity on your Discord profile. Normal Discord Rich Presence is free for every LowCore user.",
        )

        self.chk_rpc = self._make_toggle("Enable Discord Rich Presence", 10, 700)
        cl.addWidget(self.chk_rpc)

        self.chk_rpc_skin = self._make_toggle("Show Minecraft skin head icon", 9, 600)
        self.chk_rpc_username = self._make_toggle("Show Minecraft username", 9, 600)
        self.chk_rpc_version = self._make_toggle("Show Minecraft version & mod loader", 9, 600)
        self.chk_rpc_inst = self._make_toggle("Show active instance name", 9, 600)
        self.chk_rpc_timer = self._make_toggle("Show elapsed play session timer", 9, 600)
        self._rpc_free_sub_widgets = [
            self.chk_rpc_skin,
            self.chk_rpc_username,
            self.chk_rpc_version,
            self.chk_rpc_inst,
            self.chk_rpc_timer,
        ]
        for tg in self._rpc_free_sub_widgets:
            cl.addWidget(tg)

        # Live Discord Activity Preview Card (Available for all users!)
        cl.addSpacing(4)
        self.rpc_preview_card = QFrame()
        self.rpc_preview_card.setObjectName("codePillBox")
        pv_l = QVBoxLayout(self.rpc_preview_card)
        pv_l.setContentsMargins(14, 12, 14, 12)
        pv_l.setSpacing(4)
        self._pv_hdr = QLabel("LIVE DISCORD ACTIVITY PREVIEW")
        self._pv_hdr.setFont(_sfont(7, 800))
        self._pv_hdr.setObjectName("cardSub")
        pv_l.addWidget(self._pv_hdr)
        self.rpc_preview_title = QLabel("LowCore Client")
        self.rpc_preview_title.setFont(_sfont(10, 800))
        self.rpc_preview_title.setObjectName("cardTitle")
        pv_l.addWidget(self.rpc_preview_title)
        self.rpc_preview_details = QLabel("")
        self.rpc_preview_details.setFont(_sfont(9, 600))
        self.rpc_preview_details.setObjectName("cardSub")
        self.rpc_preview_details.setWordWrap(True)
        pv_l.addWidget(self.rpc_preview_details)
        self.rpc_preview_meta = QLabel("")
        self.rpc_preview_meta.setFont(_sfont(8, 500))
        self.rpc_preview_meta.setObjectName("cardSub")
        self.rpc_preview_meta.setWordWrap(True)
        pv_l.addWidget(self.rpc_preview_meta)
        cl.addWidget(self.rpc_preview_card)
        lay.addWidget(self._rpc_card)

        # Card 2: Custom Discord Status & Spotify RPC (Premium Only)
        self._sp_card, spl = self._make_card(
            "Custom Discord Status & Spotify RPC (Premium)",
            "Exclusive to LowCore Premium: set a custom Discord status line, display the spinning Spotify vinyl card on Home, and sync your Spotify track to Discord.",
        )

        # Premium-only gate banner (shown automatically when user does not have LowCore Premium)
        self.rpc_premium_banner = QFrame()
        self.rpc_premium_banner.setObjectName("codePillBox")
        pb_l = QHBoxLayout(self.rpc_premium_banner)
        pb_l.setContentsMargins(14, 10, 12, 10)
        pb_l.setSpacing(12)
        self._pb_badge = QLabel("PREMIUM ONLY")
        self._pb_badge.setFont(_sfont(7, 800))
        self._pb_badge.setStyleSheet(
            "background: rgba(245, 158, 11, 0.22); color: #FBBF24; "
            "border: 1px solid rgba(245, 158, 11, 0.55); border-radius: 6px; padding: 3px 8px;"
        )
        pb_l.addWidget(self._pb_badge)
        self._pb_txt = QLabel("Custom Discord Status & Spotify RPC are exclusive to LowCore Premium users. Normal Discord Rich Presence above is free for everyone.")
        self._pb_txt.setFont(_sfont(9, 600))
        self._pb_txt.setWordWrap(True)
        self._pb_txt.setObjectName("cardTitle")
        pb_l.addWidget(self._pb_txt, 1)
        self.btn_unlock_rpc_pro = QPushButton("Unlock Premium")
        self.btn_unlock_rpc_pro.setObjectName("settingsPrimaryBtn")
        self.btn_unlock_rpc_pro.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_unlock_rpc_pro.setFixedHeight(32)
        self.btn_unlock_rpc_pro.clicked.connect(self.open_premium_requested.emit)
        pb_l.addWidget(self.btn_unlock_rpc_pro)
        spl.addWidget(self.rpc_premium_banner)

        self._lbl_rpc_custom = self._field_lbl("Custom Discord Status Text (Premium)")
        spl.addWidget(self._lbl_rpc_custom)
        self.rpc_custom_in = QLineEdit()
        self.rpc_custom_in.setPlaceholderText("e.g. Grinding BedWars on LowCore Client...")
        self.rpc_custom_in.setMaxLength(120)
        self.rpc_custom_in.setFixedHeight(38)
        spl.addWidget(self.rpc_custom_in)

        spl.addSpacing(4)
        self.chk_spotify_bar = self._make_toggle("Show Spotify Spinning Vinyl Card on Home launch screen (Premium)", 9, 700)
        spl.addWidget(self.chk_spotify_bar)
        self.chk_rpc_spotify = self._make_toggle("Show current Spotify track in Discord Rich Presence (Premium)", 9, 600)
        spl.addWidget(self.chk_rpc_spotify)
        self._rpc_sub_widgets = list(self._rpc_free_sub_widgets) + [self.chk_rpc_spotify]
        lay.addWidget(self._sp_card)

        lay.addStretch(1)
        return w

    def _is_premium_user(self) -> bool:
        try:
            return bool(LicenseManager(self.cfg).is_unlocked()) if LicenseManager else False
        except Exception:
            return False

    def _on_rpc_master_toggled(self, checked: bool) -> None:
        self._sync_rpc_sub_enabled(checked)
        self._refresh_rpc_preview()
        self._mark_dirty()

    def _on_rpc_option_changed(self, _v: Any = None) -> None:
        self._refresh_rpc_preview()
        self._mark_dirty()

    def _sync_rpc_sub_enabled(self, enabled: bool) -> None:
        is_pro = self._is_premium_user()
        if hasattr(self, "rpc_premium_banner"):
            self.rpc_premium_banner.setVisible(not is_pro)
        if hasattr(self, "chk_rpc"):
            self.chk_rpc.setEnabled(True)
        for w in getattr(self, "_rpc_free_sub_widgets", []):
            w.setEnabled(bool(enabled))
        if hasattr(self, "chk_spotify_bar"):
            self.chk_spotify_bar.setEnabled(is_pro)
        pro_rpc_eff = bool(is_pro and enabled)
        if hasattr(self, "chk_rpc_spotify"):
            self.chk_rpc_spotify.setEnabled(pro_rpc_eff)
        if hasattr(self, "rpc_custom_in"):
            self.rpc_custom_in.setEnabled(pro_rpc_eff)

    def _refresh_rpc_preview(self) -> None:
        if not hasattr(self, "rpc_preview_details"):
            return
        if not self.chk_rpc.isChecked():
            self.rpc_preview_title.setText("Discord Rich Presence Disabled")
            self.rpc_preview_details.setText("LowCore will not display your activity on Discord.")
            self.rpc_preview_meta.setText("Toggle Enable Discord Rich Presence above to share your status.")
            return
        is_pro = self._is_premium_user()
        active = self._helpers["get_active"](self.cfg) or {}
        uname = str(active.get("name") or "Player")
        custom = self.rpc_custom_in.text().strip() if is_pro else ""
        show_ver = self.chk_rpc_version.isChecked()
        show_inst = self.chk_rpc_inst.isChecked()
        show_skin = self.chk_rpc_skin.isChecked()
        show_user = self.chk_rpc_username.isChecked()
        show_timer = self.chk_rpc_timer.isChecked()
        show_spot = self.chk_rpc_spotify.isChecked() if is_pro else False

        ver_txt = "Minecraft 1.21.11 (Fabric)" if show_ver else "Playing Minecraft"
        if show_spot:
            state_txt = "Listening to Spotify track (when playing) / " + (custom or ("Playing Active Instance" if show_inst else "In Game"))
        elif custom:
            state_txt = custom
        elif show_inst:
            state_txt = "Playing Active Instance"
        else:
            state_txt = "In Game"

        self.rpc_preview_title.setText("Playing LowCore Client PRO" if is_pro else "Playing LowCore Client")
        self.rpc_preview_details.setText(f"{ver_txt}  •  {state_txt}")
        meta_parts = []
        if show_skin and show_user:
            meta_parts.append(f"Small icon: {uname}'s MC head")
        elif show_skin:
            meta_parts.append("Small icon: MC head (username hidden)")
        elif show_user:
            meta_parts.append(f"Username: {uname}")
        else:
            meta_parts.append("Identity hidden")
        meta_parts.append("Timer: 00:14 elapsed" if show_timer else "Timer hidden")
        self.rpc_preview_meta.setText("  •  ".join(meta_parts))

    # ---- 4. Proxy ----
    def _build_proxy_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._proxy_card, cl = self._make_card(
            "Network Proxy",
            "Optional HTTP or SOCKS5 proxy for Modrinth downloads, skin sync, and Minecraft auth.",
        )
        self.chk_proxy = self._make_toggle("Enable Custom Network Proxy", 10, 700)
        cl.addWidget(self.chk_proxy)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.proxy_type = self._make_dropdown()
        for pt in ("HTTP", "HTTPS", "SOCKS5"):
            self.proxy_type.addItem(pt, pt)
        self.proxy_type.setFixedWidth(130)
        row.addWidget(self.proxy_type)

        self.proxy_host = QLineEdit()
        self.proxy_host.setPlaceholderText("Proxy host (e.g. 127.0.0.1)")
        self.proxy_host.setFixedHeight(38)
        row.addWidget(self.proxy_host, 1)

        self.proxy_port = QSpinBox()
        self.proxy_port.setRange(1, 65535)
        self.proxy_port.setValue(8080)
        self.proxy_port.setFixedHeight(38)
        self.proxy_port.setFixedWidth(100)
        row.addWidget(self.proxy_port)
        cl.addLayout(row)

        lay.addWidget(self._proxy_card)
        lay.addStretch(1)
        return w

    # ---- 5. Updates & Safety ----
    def _build_updates_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 4, 16)
        lay.setSpacing(14)

        self._upd_card, ucl = self._make_card(
            f"LowCore Updates (Current: v{APP_VERSION})",
            "LowCore automatically checks for new releases on every launch and in the background.",
        )
        self.upd_status = QLabel("Automatic update checks are active. Click Check for Updates to check right now.")
        self.upd_status.setFont(_sfont(9, 600))
        self.upd_status.setObjectName("cardSub")
        self.upd_status.setWordWrap(True)
        ucl.addWidget(self.upd_status)

        u_btns = QHBoxLayout()
        u_btns.setSpacing(10)
        self.btn_chk_upd = QPushButton("Check for Updates")
        self.btn_chk_upd.setObjectName("settingsPrimaryBtn")
        self.btn_chk_upd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_chk_upd.setFixedHeight(38)
        self.btn_chk_upd.clicked.connect(self._check_updates)
        u_btns.addWidget(self.btn_chk_upd)

        self.btn_apply_upd = QPushButton("Download && Install Update")
        self.btn_apply_upd.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_upd.setFixedHeight(38)
        self.btn_apply_upd.hide()
        self.btn_apply_upd.clicked.connect(self._apply_update)
        u_btns.addWidget(self.btn_apply_upd)

        u_btns.addStretch(1)
        ucl.addLayout(u_btns)

        self.upd_progress_bar = QProgressBar()
        self.upd_progress_bar.setFixedHeight(8)
        self.upd_progress_bar.setTextVisible(False)
        self.upd_progress_bar.setRange(0, 100)
        self.upd_progress_bar.setValue(0)
        self.upd_progress_bar.hide()
        ucl.addWidget(self.upd_progress_bar)

        cl_lbl = QLabel(self._changelog.strip())
        cl_lbl.setWordWrap(True)
        cl_lbl.setFont(_sfont(9, 500))
        cl_lbl.setObjectName("codePillBox")
        ucl.addWidget(cl_lbl)
        lay.addWidget(self._upd_card)

        self._safe_card, scl = self._make_card(
            "Multiplayer Ban-Risk Mod Scanner",
            "Scan all LowCore instances for optimization mods (BadOptimizations, Debugify, Krypton, etc.) that strict anticheats may flag.",
        )
        self._btn_scan_risky = QPushButton("Scan Instances for Risky Mods")
        self._btn_scan_risky.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_scan_risky.setFixedHeight(38)
        self._btn_scan_risky.clicked.connect(self.scan_risky_requested.emit)
        scl.addWidget(self._btn_scan_risky, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self._safe_card)

        self._tos_card, tcl = self._make_card(
            "TERMS OF SERVICE & LOWCORE.JAR DISCLAIMER",
            "Bundled lowcore.jar mods require official LowCore Client verification on launch. Supported versions: 1.21.1 – 26.3 (Fabric).",
        )
        self._tos_status_lbl = QLabel("Terms of Service v1.2: Accepted")
        self._tos_status_lbl.setFont(_sfont(9, 700))
        self._tos_status_lbl.setObjectName("cardSub")
        tcl.addWidget(self._tos_status_lbl)

        self._btn_review_tos = QPushButton("Terms & Disclaimer")
        self._btn_review_tos.setObjectName("settingsPrimaryBtn")
        self._btn_review_tos.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_review_tos.setFixedHeight(38)
        self._btn_review_tos.clicked.connect(self.review_tos_requested.emit)
        tcl.addWidget(self._btn_review_tos, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(self._tos_card)
        lay.addStretch(1)
        return w

    def refresh_tos_status(self) -> None:
        if not hasattr(self, "_tos_status_lbl"):
            return
        ver = "1.2"
        accepted = bool(self.cfg.get("tos_accepted", False)) and (self.cfg.get("tos_version", "") == ver)
        if accepted:
            txt = _st("tos_accepted", f"Terms of Service v{ver}: Accepted").format(ver=ver)
            col = self._theme.get("accent", "#10B981")
        else:
            txt = _st("tos_pending", "Terms of Service: Pending acceptance")
            col = "#FBBF24"
        self._tos_status_lbl.setText(txt)
        self._tos_status_lbl.setStyleSheet(f"color: {col}; background: transparent;")

    # ---- Navigation & Theming ----
    def select_section(self, key: str, animate: bool = True) -> None:
        idx_map = {k: i for i, (k, _, _) in enumerate(self._section_order)}
        if key not in idx_map:
            key = "general"
        self._current_section = key
        self.stack.setCurrentIndex(idx_map[key])
        for k, btn in self._nav_btns.items():
            btn.set_state(k == key, self._theme)
        active_btn = self._nav_btns.get(key)
        if active_btn is not None:
            self.tab_bar_card.set_active_button(active_btn, animate=animate)
        if key == "accounts":
            self._refresh_accounts_ui()

    def apply_language(self) -> None:
        self.btn_back.setText("  " + _bt(_st("ui_back", "Back")))
        self._title_lbl.setText(_st("ui_settings_title", "Settings"))
        self._unsaved_pill.setText(_st("ui_unsaved_changes", "Unsaved Changes"))
        self.btn_save.setText(_bt(_st("ui_save_settings", "Save Settings")))

        sec_keys = {
            "general": ("ui_sec_general", "General"),
            "language": ("ui_sec_language", "Language"),
            "performance": ("ui_sec_performance", "Performance"),
            "accounts": ("ui_sec_accounts", "Accounts"),
            "discord": ("ui_sec_discord", "Discord & Privacy"),
            "proxy": ("ui_sec_proxy", "Proxy"),
            "updates": ("ui_sec_updates", "Updates & Safety"),
        }
        for k, (tkey, fb) in sec_keys.items():
            if k in self._nav_btns:
                self._nav_btns[k].setText(_bt(_st(tkey, fb)))
        QTimer.singleShot(0, self.tab_bar_card._snap_to_active)

        # General
        self._gen_card._title_lbl.setText(_st("ui_gen_title", "General Preferences"))
        self._gen_card._sub_lbl.setText(_st("ui_gen_sub", "Choose your theme, memory behavior, language, and Minecraft data directory."))
        self._lbl_color_theme.setText(_st("ui_color_theme", "Color Theme"))
        self._lbl_mem_release.setText(_st("ui_mem_release", "Memory Release on Game Launch"))
        self._lbl_close_mode.setText(_st("ui_close_behavior", "Close Button (X) Behavior"))
        self.chk_auto_console.setText(_st("ui_auto_console", "Auto-redirect to Console tab when game assets finish loading"))
        self._lbl_language.setText(_st("ui_language", "Language"))
        self._lbl_game_dir.setText(_st("ui_game_dir", "Minecraft Game Directory"))
        self._btn_browse_dir.setText(_bt(_st("ui_browse", "Browse...")))

        # Language
        self._lang_card._title_lbl.setText(_st("ui_lang_title", "Interface Language"))
        self._lang_card._sub_lbl.setText(_st("ui_lang_sub", "Choose your preferred language for LowCore Client. Click any language below and press Save Settings to apply."))
        active_txt = _st("ui_active", "ACTIVE")
        for btn in self._lang_cards.values():
            btn._status_lbl.setText(active_txt)

        # Performance
        self._perf_card._title_lbl.setText(_st("ui_perf_title", "Performance & JVM Tuning"))
        self._perf_card._sub_lbl.setText(_st("ui_perf_sub", "Configure allocated RAM presets, garbage collector, CPU threads, and launch resolution."))
        self._lbl_alloc_ram.setText(_st("ui_alloc_ram", "Allocated Memory (RAM)"))
        self.chk_multicore.setText(_st("ui_multicore", "Enable Multicore CPU Optimization"))
        self._lbl_gc_mode.setText(_st("ui_gc_mode", "Garbage Collector (GC Mode)"))
        self._lbl_cpu_threads.setText(_st("ui_cpu_threads", "CPU Threads (0 = Auto)"))
        self._lbl_custom_res.setText(_st("ui_custom_res", "Custom Game Resolution"))
        self.chk_res.setText(_st("ui_override_res", "Override Window Size"))
        self._lbl_custom_jvm.setText(_st("ui_custom_jvm", "Custom Java (JVM) Arguments"))
        self._btn_clear_jvm.setText(_bt(_st("ui_clear", "Clear")))
        self.custom_jvm_in.setPlaceholderText(
            _st(
                "ui_custom_jvm_ph",
                "-Xms512M -Xmx2G -XX:+UseG1GC -XX:+ParallelRefProcEnabled ... (Leave blank to use LowCore auto-tuning)",
            )
        )
        self._lbl_custom_jvm_hint.setText(
            _st(
                "ui_custom_jvm_hint",
                "Optional. Paste space-separated Java flags here; custom -Xms, -Xmx, and GC flags safely override LowCore's auto-tuned defaults.",
            )
        )
        self._lowcore_mod_card._title_lbl.setText(_st("ui_disable_lowcore_title", "LowCore In-Game Client Mod (lowcore.jar)"))
        self._lowcore_mod_card._sub_lbl.setText(_st("ui_disable_lowcore_sub", "Controls whether LowCore injects its bundled lowcore.jar mod on launch for FPS optimizations and the R-Shift Mod Menu."))
        self.chk_disable_lowcore.setText(_st("ui_disable_lowcore_toggle", "Disable bundled lowcore.jar mod on launch"))
        self._lowcore_warn_lbl.setText(_st("ui_disable_lowcore_warn", "Warning: Disabling lowcore.jar will decrease your FPS/render optimizations and remove the in-game R-Shift Mod Menu, R-Ctrl HUD Editor, Totem/Crystal HUDs, and LowCore modules."))

        # Accounts
        self._acc_card._title_lbl.setText(_st("ui_acc_title", "Player Accounts"))
        self._acc_card._sub_lbl.setText(_st("ui_acc_sub", "Switch between Microsoft & Cracked Minecraft accounts with live 2D skin avatars."))
        self._ms_card._title_lbl.setText(_st("ui_ms_signin_title", "Sign in with Microsoft"))
        self._ms_card._sub_lbl.setText(_st("ui_ms_signin_sub", "Official Microsoft OAuth Device Code sign-in — code copies to clipboard automatically."))
        self.btn_ms_login.setText(_bt(_st("ui_ms_signin_btn", "Sign in with Microsoft")))
        self._btn_copy_code.setText(_bt(_st("ui_copy_code", "Copy Code")))
        self._off_card._title_lbl.setText(_st("ui_cracked_title", "Add Cracked Profile"))
        self._off_card._sub_lbl.setText(_st("ui_cracked_sub", "Play singleplayer or cracked / LAN servers without a Microsoft account."))
        self.off_input.setPlaceholderText(_st("ui_cracked_ph", "Cracked username (3–16: letters, numbers, _)..."))
        self._btn_add_cracked.setText(_bt(_st("ui_add_cracked_btn", "Add Cracked Account")))

        # Discord & Privacy
        self._rpc_card._title_lbl.setText(_st("ui_rpc_title", "Discord Rich Presence & Privacy"))
        self._rpc_card._sub_lbl.setText(_st("ui_rpc_sub", "Display your live Minecraft activity on your Discord profile. Normal Discord Rich Presence is free for every LowCore user."))
        self.chk_rpc.setText(_st("ui_rpc_enable", "Enable Discord Rich Presence"))
        self.chk_rpc_skin.setText(_st("ui_rpc_skin", "Show Minecraft skin head icon"))
        self.chk_rpc_username.setText(_st("ui_rpc_user", "Show Minecraft username"))
        self.chk_rpc_version.setText(_st("ui_rpc_ver", "Show Minecraft version & mod loader"))
        self.chk_rpc_inst.setText(_st("ui_rpc_inst", "Show active instance name"))
        self.chk_rpc_timer.setText(_st("ui_rpc_timer", "Show elapsed play session timer"))
        self._pv_hdr.setText(_st("ui_rpc_preview_hdr", "LIVE DISCORD ACTIVITY PREVIEW"))
        self._sp_card._title_lbl.setText(_st("ui_rpc_pro_title", "Custom Discord Status & Spotify RPC (Premium)"))
        self._sp_card._sub_lbl.setText(_st("ui_rpc_pro_sub", "Exclusive to LowCore Premium: set a custom Discord status line, display the spinning Spotify vinyl card on Home, and sync your Spotify track to Discord."))
        self._pb_badge.setText(_st("ui_prem_only", "PREMIUM ONLY"))
        self._pb_txt.setText(_st("ui_rpc_pro_banner", "Custom Discord Status & Spotify RPC are exclusive to LowCore Premium users. Normal Discord Rich Presence above is free for everyone."))
        self.btn_unlock_rpc_pro.setText(_bt(_st("ui_unlock_premium", "Unlock Premium")))
        self._lbl_rpc_custom.setText(_st("ui_rpc_custom_lbl", "Custom Discord Status Text (Premium)"))
        self.rpc_custom_in.setPlaceholderText(_st("ui_prorpc_ph", "Custom Discord Status (e.g. Grinding BedWars on LowCore Client...)"))
        self.chk_spotify_bar.setText(_st("ui_spotify_bar_toggle", "Show Spotify Spinning Vinyl Card on Home screen"))
        self.chk_rpc_spotify.setText(_st("ui_spotify_rpc_toggle", "Show current Spotify track in Discord Rich Presence"))

        # Proxy
        self._proxy_card._title_lbl.setText(_st("ui_proxy_title", "Network Proxy"))
        self._proxy_card._sub_lbl.setText(_st("ui_proxy_sub", "Optional HTTP or SOCKS5 proxy for Modrinth downloads, skin sync, and Minecraft auth."))
        self.chk_proxy.setText(_st("ui_proxy_enable", "Enable Custom Network Proxy"))
        self.proxy_host.setPlaceholderText(_st("ui_proxy_host_ph", "Proxy host (e.g. 127.0.0.1)"))

        # Updates & Safety
        upd_tpl = _st("ui_upd_title", "LowCore Updates (Current: v{ver})")
        try:
            self._upd_card._title_lbl.setText(upd_tpl.format(ver=APP_VERSION))
        except Exception:
            self._upd_card._title_lbl.setText(f"LowCore Updates (Current: v{APP_VERSION})")
        self._upd_card._sub_lbl.setText(_st("ui_upd_sub", "LowCore automatically checks for new releases on every launch and in the background."))
        self.btn_chk_upd.setText(_bt(_st("ui_chk_upd_btn", "Check for Updates")))
        staged = getattr(self, "_staged_update", None)
        if staged:
            self.btn_apply_upd.setText(str(staged[1]).replace("&", "&&"))
        else:
            self.btn_apply_upd.setText(_bt(_st("ui_dl_upd_btn", "Download & Install Update")))
        self._safe_card._title_lbl.setText(_st("ui_safe_title", "Multiplayer Ban-Risk Mod Scanner"))
        self._safe_card._sub_lbl.setText(_st("ui_safe_sub", "Scan all LowCore instances for optimization mods (BadOptimizations, Debugify, Krypton, etc.) that strict anticheats may flag."))
        self._btn_scan_risky.setText(_bt(_st("ui_scan_risky_btn", "Scan Instances for Risky Mods")))
        self._tos_card._title_lbl.setText(_st("tos_card_header", "TERMS OF SERVICE & LOWCORE.JAR DISCLAIMER"))
        tos_note_tpl = _st(
            "tos_card_note",
            "Bundled lowcore.jar mods require official LowCore Client verification on launch. Supported versions: {versions} (Fabric).",
        )
        try:
            self._tos_card._sub_lbl.setText(tos_note_tpl.format(versions="1.21.1 – 26.3"))
        except Exception:
            self._tos_card._sub_lbl.setText(tos_note_tpl)
        self._btn_review_tos.setText(_bt(_st("tos_disclaimer_btn", "Terms & Disclaimer")))
        self.refresh_tos_status()
        self._refresh_accounts_ui()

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

        self._title_lbl.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self._ver_pill.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; color: {ac}; border: 1px solid {_rgba(ac, 0.45)}; "
            f"border-radius: 10px; padding: 3px 10px;"
        )
        self._unsaved_pill.setStyleSheet(
            f"background: rgba(245, 158, 11, 0.18); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.55); "
            f"border-radius: 10px; padding: 3px 11px;"
        )
        self.btn_back.setIcon(QIcon(self._icon_fn("back", t["text_sub"], 15)))
        self.tab_bar_card.set_theme(t)
        for dd in self._dropdowns:
            dd.set_theme(t)
        for tg in self._toggles:
            tg.set_theme(t)
        for k, btn in self._nav_btns.items():
            btn.set_state(k == self._current_section, t)

        btn_outline = "rgba(15, 23, 42, 0.28)" if t.get("is_light") else "rgba(255, 255, 255, 0.34)"
        self.setStyleSheet(
            f"QWidget#settingsRoot {{ background: transparent; }}"
            f"QFrame#settingsTabBar {{ background: {_rgba(t['card_bg'], 0.84)}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            f"QFrame#settingsCard {{ background: {_rgba(t['card_bg'], 0.84)}; border: 1px solid {t['border']}; border-radius: 14px; }}"
            f"QFrame#accRowCard {{ background: {_rgba(t['input_bg'], 0.84)}; border: 1px solid {t['border']}; border-radius: 12px; }}"
            f"QFrame#accRowCardActive {{ background: {_rgba(ac, 0.12)}; border: 1px solid {_rgba(ac, 0.55)}; border-radius: 12px; }}"
            f"QFrame#codePillBox, QLabel#codePillBox {{ background: {_rgba(t['input_bg'], 0.84)}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 10px 12px; }}"
            f"QLabel#cardTitle {{ color: {t['text']}; background: transparent; }}"
            f"QLabel#cardSub {{ color: {t['text_sub']}; background: transparent; }}"
            f"QLineEdit, QPlainTextEdit, QSpinBox {{ background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 6px 12px; }}"
            f"QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {{ border-color: {ac}; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 0 15px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.45)}; }}"
            f"QPushButton#ghostBtn {{ background: transparent; color: {t['text_sub']}; border: 1px solid {_rgba(t['text_sub'], 0.22)}; padding: 0 10px; }}"
            f"QPushButton#ghostBtn:hover {{ color: {t['text']}; border-color: {_rgba(ac, 0.50)}; }}"
            f"QPushButton#settingsPrimaryBtn {{ background: {ac}; color: {ink}; border: 1.5px solid {btn_outline}; font-weight: 800; padding: 0 18px; }}"
            f"QPushButton#settingsPrimaryBtn:hover {{ background: {t['accent_hover']}; border-color: {ink}; }}"
            f"QPushButton#dangerBtn {{ background: rgba(239,68,68,0.14); color: #FCA5A5; border: 1px solid rgba(239,68,68,0.42); font-weight: 700; padding: 0 12px; }}"
            f"QPushButton#dangerBtn:hover {{ background: rgba(239,68,68,0.26); color: #FFFFFF; }}"
        )
        self._refresh_lowcore_warn_style(self.chk_disable_lowcore.isChecked() if hasattr(self, "chk_disable_lowcore") else False)
        self.refresh_tos_status()
        self._refresh_language_cards()
        self._refresh_accounts_ui()

    def set_accent(self, accent: str) -> None:
        self._theme["accent"] = accent
        self._theme["accent_text"] = _ink(accent)
        self.set_theme(self._theme)

    # ---- Sync & Save ----
    def sync_from_config(self) -> None:
        self._syncing = True
        try:
            cur_theme = str(self.cfg.get("theme_name") or self.cfg.get("theme") or "Dark Mode")
            if cur_theme == "LowCore Obsidian" or self.theme_cb.findText(cur_theme) < 0:
                cur_theme = "Dark Mode"
            self._saved_theme_name = cur_theme
            if self.theme_cb.findText(cur_theme) >= 0:
                self.theme_cb.setCurrentText(cur_theme)

            mem_mode = str(self.cfg.get("launcher_behavior", "ask"))
            mi = self.mem_cb.findData(mem_mode)
            self.mem_cb.setCurrentIndex(mi if mi >= 0 else 0)
            close_mode = str(self.cfg.get("close_button_behavior", "tray"))
            ci = self.close_cb.findData(close_mode)
            self.close_cb.setCurrentIndex(ci if ci >= 0 else 0)
            self.chk_auto_console.setChecked(bool(self.cfg.get("auto_open_console_on_launch", True)))

            lang = str(self.cfg.get("language", "en"))
            self._saved_lang = lang
            self._selected_lang = lang
            li = self.lang_cb.findData(lang)
            self.lang_cb.setCurrentIndex(li if li >= 0 else 0)
            self._refresh_language_cards()

            self.dir_in.setText(str(self.cfg.get("game_dir") or self.base_dir))

            ram_val = int(self.cfg.get("allocated_ram_mb", 0) or 0)
            ri = self.ram_cb.findData(ram_val)
            if ri < 0:
                nearest_i = min(range(len(RAM_PRESETS)), key=lambda i: abs(RAM_PRESETS[i][1] - ram_val))
                ri = nearest_i
            self.ram_cb.setCurrentIndex(ri)

            self.chk_multicore.setChecked(bool(self.cfg.get("multicore_optimization", True)))
            gc_val = str(self.cfg.get("gc_mode", "auto")).lower()
            gi = self.gc_cb.findData(gc_val)
            self.gc_cb.setCurrentIndex(gi if gi >= 0 else 0)
            self.cores_spin.setValue(int(self.cfg.get("cpu_cores", 0) or 0))

            self.chk_res.setChecked(bool(self.cfg.get("custom_resolution_enabled", False)))
            self.res_w.setValue(int(self.cfg.get("custom_res_width", 1280) or 1280))
            self.res_h.setValue(int(self.cfg.get("custom_res_height", 720) or 720))
            self.custom_jvm_in.setPlainText(str(self.cfg.get("custom_jvm_args", "") or ""))

            dis_lc = bool(self.cfg.get("disable_lowcore_mod", False))
            self.chk_disable_lowcore.setChecked(dis_lc)
            self._refresh_lowcore_warn_style(dis_lc)
            self.refresh_tos_status()

            priv = self.cfg.get("rpc_privacy") or {}
            rpc_on = bool(self.cfg.get("rpc_enabled", self.cfg.get("discord_rpc_enabled", True)))
            self.chk_rpc.setChecked(rpc_on)
            self.chk_rpc_skin.setChecked(bool(self.cfg.get("rpc_show_skin", priv.get("show_skin", True))))
            self.chk_rpc_username.setChecked(bool(self.cfg.get("rpc_show_username", priv.get("show_username", True))))
            self.chk_rpc_version.setChecked(bool(self.cfg.get("rpc_show_version", priv.get("show_version", True))))
            self.chk_rpc_inst.setChecked(bool(self.cfg.get("rpc_show_instance", self.cfg.get("discord_rpc_show_instance", priv.get("show_instance", True)))))
            self.chk_rpc_timer.setChecked(bool(self.cfg.get("rpc_show_timer", priv.get("show_timer", True))))
            self.rpc_custom_in.setText(str(self.cfg.get("custom_rpc_status") or self.cfg.get("pro_rpc_text") or ""))
            self.chk_spotify_bar.setChecked(bool(self.cfg.get("show_spotify_bar", True)))
            self.chk_rpc_spotify.setChecked(bool(self.cfg.get("pro_spotify_rpc_enabled", self.cfg.get("pro_spotify_enabled", True))))
            self._sync_rpc_sub_enabled(rpc_on)
            self._refresh_rpc_preview()

            self.chk_proxy.setChecked(bool(self.cfg.get("proxy_enabled", False)))
            pt = str(self.cfg.get("proxy_type", "HTTP")).upper()
            pi = self.proxy_type.findData(pt)
            self.proxy_type.setCurrentIndex(pi if pi >= 0 else 0)
            self.proxy_host.setText(str(self.cfg.get("proxy_host", "")))
            self.proxy_port.setValue(int(self.cfg.get("proxy_port", 8080) or 8080))
        finally:
            self._syncing = False

        self._clear_dirty()
        self._refresh_accounts_ui()

    def _browse_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Minecraft Directory", self.dir_in.text() or self.base_dir)
        if d:
            self.dir_in.setText(d)

    def _save_all(self) -> None:
        chosen_theme = self.theme_cb.currentText() or "Dark Mode"
        self.cfg.set("theme_name", chosen_theme)
        self.cfg.set("theme", chosen_theme)
        self._saved_theme_name = chosen_theme
        chosen_behavior = self.mem_cb.currentData() or "ask"
        self.cfg.set("launcher_behavior", chosen_behavior)
        self.cfg.set("on_launch_behavior", chosen_behavior)
        self.cfg.set("close_button_behavior", str(self.close_cb.currentData() or "tray"))
        self.cfg.set("auto_open_console_on_launch", self.chk_auto_console.isChecked())
        chosen_lang = str(self._selected_lang or self.lang_cb.currentData() or "en")
        self._saved_lang = chosen_lang
        self.cfg.set("language", chosen_lang)
        if I18n is not None:
            try:
                I18n.set_language(chosen_lang)
            except Exception:
                pass
        if self.dir_in.text().strip():
            self.cfg.set("game_dir", self.dir_in.text().strip())

        self.cfg.set("allocated_ram_mb", int(self.ram_cb.currentData() or 0))
        self.cfg.set("multicore_optimization", self.chk_multicore.isChecked())
        self.cfg.set("gc_mode", self.gc_cb.currentData() or "auto")
        self.cfg.set("cpu_cores", int(self.cores_spin.value()))

        self.cfg.set("custom_resolution_enabled", self.chk_res.isChecked())
        self.cfg.set("custom_res_width", int(self.res_w.value()))
        self.cfg.set("custom_res_height", int(self.res_h.value()))
        self.cfg.set("custom_jvm_args", self.custom_jvm_in.toPlainText().strip())
        self.cfg.set("disable_lowcore_mod", self.chk_disable_lowcore.isChecked())

        rpc_on = self.chk_rpc.isChecked()
        show_skin = self.chk_rpc_skin.isChecked()
        show_user = self.chk_rpc_username.isChecked()
        show_ver = self.chk_rpc_version.isChecked()
        show_inst = self.chk_rpc_inst.isChecked()
        show_timer = self.chk_rpc_timer.isChecked()
        custom_txt = self.rpc_custom_in.text().strip()
        spot_rpc = self.chk_rpc_spotify.isChecked()

        self.cfg.set("rpc_enabled", rpc_on)
        self.cfg.set("discord_rpc_enabled", rpc_on)
        self.cfg.set("rpc_show_skin", show_skin)
        self.cfg.set("rpc_show_username", show_user)
        self.cfg.set("rpc_show_version", show_ver)
        self.cfg.set("rpc_show_instance", show_inst)
        self.cfg.set("discord_rpc_show_instance", show_inst)
        self.cfg.set("rpc_show_timer", show_timer)
        self.cfg.set("rpc_privacy", {
            "show_skin": show_skin,
            "show_username": show_user,
            "show_version": show_ver,
            "show_instance": show_inst,
            "show_timer": show_timer,
        })
        self.cfg.set("custom_rpc_status", custom_txt)
        self.cfg.set("pro_rpc_text", custom_txt)
        self.cfg.set("pro_rpc_enabled", bool(custom_txt))
        self.cfg.set("show_spotify_bar", self.chk_spotify_bar.isChecked())
        self.cfg.set("pro_spotify_rpc_enabled", spot_rpc)
        self.cfg.set("pro_spotify_enabled", spot_rpc)

        self.cfg.set("proxy_enabled", self.chk_proxy.isChecked())
        self.cfg.set("proxy_type", self.proxy_type.currentData() or "HTTP")
        self.cfg.set("proxy_host", self.proxy_host.text().strip())
        self.cfg.set("proxy_port", int(self.proxy_port.value()))

        self._helpers["save_cfg"](self.cfg)
        self._helpers["apply_proxy"](self.cfg)
        self._clear_dirty()
        self.toast_requested.emit("Settings saved!")
        self.settings_saved.emit()

    # ---- Accounts Cards (With Live Minecraft 2D Skin Heads!) ----
    def _refresh_accounts_ui(self, force: bool = False) -> None:
        t = self._theme
        ac = t["accent"]
        accounts = self._helpers["get_accounts"](self.cfg)
        active = self._helpers["get_active"](self.cfg)
        active_name = (active or {}).get("name", "")
        lang = str(getattr(I18n, "_current_lang", "en")) if I18n is not None else "en"
        acc_sig = (
            tuple((str(k), str(v.get("name", "")), str(v.get("type", ""))) for k, v in accounts.items()),
            active_name,
            ac,
            t["border"],
            t["pill_bg"],
            t["text"],
            lang,
        )
        if not force and getattr(self, "_last_accounts_sig", None) == acc_sig:
            return
        self._last_accounts_sig = acc_sig

        while self.acc_cards_lay.count():
            it = self.acc_cards_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not accounts:
            empty = QLabel("No accounts added yet. Sign in with Microsoft or add a Cracked profile below.")
            empty.setFont(_sfont(9, 600))
            empty.setObjectName("cardSub")
            self.acc_cards_lay.addWidget(empty)
            return

        for key, acc in accounts.items():
            name = str(acc.get("name", key))
            atype = "Microsoft" if acc.get("type") in ("ms", "microsoft") else "Cracked"
            is_act = (name == active_name)

            row = QFrame()
            row.setObjectName("accRowCardActive" if is_act else "accRowCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.setSpacing(12)

            head_lbl = QLabel()
            head_lbl.setFixedSize(36, 36)
            head_lbl.setStyleSheet(f"border-radius: 8px; background: {t['pill_bg']};")
            pix = AvatarService.get_avatar(
                acc,
                size=36,
                blocking=False,
                on_ready=lambda: self._avatar_ready_sig.emit(),
            )
            if pix and not pix.isNull():
                head_lbl.setPixmap(pix)
            rl.addWidget(head_lbl)

            info = QVBoxLayout()
            info.setSpacing(2)
            name_row = QHBoxLayout()
            name_row.setSpacing(8)
            n_lbl = QLabel(name)
            n_lbl.setFont(_sfont(11, 800))
            n_lbl.setStyleSheet(f"color: {t['text']}; background: transparent;")
            name_row.addWidget(n_lbl)

            type_pill = QLabel(atype)
            type_pill.setFont(_sfont(8, 700))
            type_pill.setStyleSheet(
                f"background: {t['pill_bg']}; color: {t['text_sub']}; border: 1px solid {t['border']}; "
                f"border-radius: 6px; padding: 1px 8px;"
            )
            name_row.addWidget(type_pill)

            if is_act:
                act_pill = QLabel("ACTIVE")
                act_pill.setFont(_sfont(7, 800))
                act_pill.setStyleSheet(
                    f"background: {_rgba(ac, 0.2)}; color: {ac}; border: 1px solid {_rgba(ac, 0.5)}; "
                    f"border-radius: 6px; padding: 1px 8px;"
                )
                name_row.addWidget(act_pill)
            name_row.addStretch(1)
            info.addLayout(name_row)

            sub_lbl = QLabel("Authenticated Mojang / Xbox Live Profile" if atype == "Microsoft" else "Cracked Local Minecraft Profile")
            sub_lbl.setFont(_sfont(8, 500))
            sub_lbl.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
            info.addWidget(sub_lbl)
            rl.addLayout(info, 1)

            if not is_act:
                btn_use = QPushButton(_bt(_st("ui_use_account", "Use Account")))
                btn_use.setObjectName("settingsPrimaryBtn")
                btn_use.setCursor(Qt.CursorShape.PointingHandCursor)
                btn_use.setFixedHeight(32)
                btn_use.clicked.connect(lambda _c=False, k=key: self._set_active_account(k))
                rl.addWidget(btn_use)

            btn_rm = QPushButton(_bt(_st("ui_remove", "Remove")))
            btn_rm.setObjectName("dangerBtn")
            btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_rm.setFixedHeight(32)
            btn_rm.clicked.connect(lambda _c=False, k=key: self._remove_account(k))
            rl.addWidget(btn_rm)

            self.acc_cards_lay.addWidget(row)

    def _set_active_account(self, key: str) -> None:
        self.cfg.set("active_account", key)
        self._helpers["save_cfg"](self.cfg)
        self._refresh_accounts_ui(force=True)
        self.accounts_changed.emit()
        self.toast_requested.emit(f"Switched active account to {key}.")

    def _remove_account(self, key: str) -> None:
        self._helpers["remove_account"](self.cfg, key)
        self._refresh_accounts_ui(force=True)
        self.accounts_changed.emit()
        self.toast_requested.emit(f"Removed account {key}.")

    def _add_offline(self) -> None:
        name = self.off_input.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
            self.toast_requested.emit("Username must be 3–16 characters (letters, numbers, or _ only).")
            return
        try:
            from core.auth_service import AuthService
            acc = AuthService.create_offline_account(name)
        except Exception:
            import hashlib, uuid
            acc = {
                "name": name,
                "type": "offline",
                "id": str(uuid.UUID(bytes=hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest()[:16], version=3)),
                "access_token": "0",
                "refresh_token": "",
            }
        self._helpers["put_account"](self.cfg, acc, set_active=True)
        self.off_input.clear()
        self._refresh_accounts_ui(force=True)
        self.accounts_changed.emit()
        self.toast_requested.emit(f"Added cracked account {name}.")

    def _start_ms_login(self) -> None:
        w_cls = self._workers.get("device_login")
        if not w_cls:
            self.ms_status.setText("Microsoft sign-in worker is unavailable.")
            return
        if self._login_worker is not None:
            try:
                if self._login_worker.isRunning():
                    return
            except RuntimeError:
                self._login_worker = None
        self.btn_ms_login.setEnabled(False)
        self.ms_code_row.hide()
        self.ms_status.setText("Contacting Microsoft OAuth...")
        w = w_cls(self)
        self._login_worker = w
        self._ms_login_terminal = False

        def _cleanup(worker=w) -> None:
            if not getattr(self, "_ms_login_terminal", True):
                self.btn_ms_login.setEnabled(True)
            if self._login_worker is worker:
                self._login_worker = None
            worker.deleteLater()

        try:
            w.code_ready.connect(self._on_ms_code)
            sig_status = getattr(w, "status", None) or getattr(w, "status_update", None)
            if sig_status is not None:
                sig_status.connect(lambda m: self.ms_status.setText(str(m)))
            sig_done = getattr(w, "succeeded", None) or getattr(w, "finished_login", None)
            if sig_done is not None:
                sig_done.connect(self._on_ms_done)
            w.failed.connect(self._on_ms_fail)
            w.finished.connect(_cleanup)
            w.start()
        except Exception as exc:
            self._ms_login_terminal = True
            self.btn_ms_login.setEnabled(True)
            if self._login_worker is w:
                self._login_worker = None
            self.ms_status.setText(f"Sign-in failed to start: {exc}")
            self.toast_requested.emit("Microsoft sign-in failed to start.")

    def _on_ms_code(self, code: str, url: str) -> None:
        self._last_ms_code = code
        try:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(code)
        except Exception:
            pass
        self.ms_code_lbl.setText(f"Code:  {code}")
        self.ms_code_row.show()
        self.ms_status.setText(f"Copied code {code} to clipboard! Paste it at {url} in your browser.")
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass

    def _on_ms_done(self, acc: dict) -> None:
        self._ms_login_terminal = True
        self.btn_ms_login.setEnabled(True)
        self.ms_code_row.hide()
        self._helpers["put_account"](self.cfg, acc, set_active=True)
        self.ms_status.setText(f"Signed in as {acc.get('name', 'Player')}!")
        self._refresh_accounts_ui(force=True)
        self.accounts_changed.emit()
        self.toast_requested.emit(f"Signed in as {acc.get('name', 'Player')}!")

    def _on_ms_fail(self, err: str) -> None:
        self._ms_login_terminal = True
        self.btn_ms_login.setEnabled(True)
        self.ms_code_row.hide()
        self.ms_status.setText(f"Sign-in failed: {err}")
        self.toast_requested.emit("Microsoft sign-in failed.")

    # ---- Updates ----
    def _check_updates(self) -> None:
        self.set_update_checking()
        self.check_updates_requested.emit()

    def set_update_checking(self) -> None:
        self._staged_update = None
        self.btn_chk_upd.setEnabled(False)
        self.upd_progress_bar.hide()
        self.upd_status.setText("Checking GitHub releases for the latest LowCore update...")

    def set_update_result(self, info: Optional[dict], error: str = "") -> None:
        self.btn_chk_upd.setEnabled(True)
        self.upd_progress_bar.hide()
        if error:
            self.upd_status.setText(f"Update check failed: {error}")
            if not getattr(self, "_staged_update", None):
                self.btn_apply_upd.hide()
            return
        info = info or {}
        self._pending_update = info
        if getattr(self, "_staged_update", None):
            ver_s, lbl_s = self._staged_update
            self.set_update_staged(ver_s, lbl_s)
            return
        is_avail = bool(info.get("available") or info.get("update_available"))
        if is_avail:
            ver = info.get("latest") or info.get("latest_version") or "New"
            self.upd_status.setText(f"Update available: LowCore v{ver} is ready to install!")
            self.btn_apply_upd.setText("Download && Install Update")
            self.btn_apply_upd.setEnabled(True)
            self.btn_apply_upd.show()
        else:
            self.upd_status.setText(f"You are on the latest release (LowCore v{APP_VERSION}).")
            self.btn_apply_upd.hide()

    def set_update_progress(self, msg: str, pct: int = -1) -> None:
        self.upd_status.setText(str(msg))
        self.upd_progress_bar.show()
        if pct < 0:
            self.upd_progress_bar.setRange(0, 0)
        else:
            if self.upd_progress_bar.maximum() == 0:
                self.upd_progress_bar.setRange(0, 100)
            self.upd_progress_bar.setValue(max(0, min(100, pct)))

    def set_update_staged(self, ver: str, btn_label: str = "Restart Now to Apply") -> None:
        self._staged_update = (str(ver), str(btn_label))
        self.upd_progress_bar.setRange(0, 100)
        self.upd_progress_bar.setValue(100)
        self.upd_progress_bar.show()
        self.upd_status.setText(f"LowCore v{ver} is ready! Click '{btn_label}' to finish updating.")
        self.btn_apply_upd.setText(str(btn_label).replace("&", "&&"))
        self.btn_apply_upd.setEnabled(True)
        self.btn_apply_upd.show()

    def set_update_error(self, err: str) -> None:
        self._staged_update = None
        self.upd_progress_bar.hide()
        self.upd_status.setText(f"Update failed: {err}")
        self.btn_apply_upd.setText("Download && Install Update")
        self.btn_apply_upd.setEnabled(True)
        self.btn_apply_upd.show()

    def _apply_update(self) -> None:
        self.btn_apply_upd.setEnabled(False)
        staged = getattr(self, "_staged_update", None)
        if staged:
            self.upd_status.setText("Restarting LowCore to finish update...")
        else:
            self.upd_status.setText("Preparing LowCore update...")
        self.apply_update_requested.emit()

    def shutdown_workers(self) -> None:
        w = getattr(self, "_login_worker", None)
        if w is not None:
            try:
                if hasattr(w, "cancel"):
                    w.cancel()
                w.requestInterruption()
                w.quit()
                if w.isRunning():
                    w.wait(600)
            except RuntimeError:
                pass
            self._login_worker = None
