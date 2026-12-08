from __future__ import annotations

import os
import re
import webbrowser
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    QRegularExpression,
    Qt,
    QThread,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegularExpressionValidator,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.shell_overlays import AnimatedDropdown, AnimatedToggleSwitch, SmoothAnimatedStack


def _ofont(size_pt: int, weight: int = 500, letter_spacing: float = 0.0) -> QFont:
    f = QFont("Segoe UI", size_pt)
    if weight >= 800:
        f.setWeight(QFont.Weight.ExtraBold)
    elif weight >= 700:
        f.setWeight(QFont.Weight.Bold)
    elif weight >= 600:
        f.setWeight(QFont.Weight.DemiBold)
    else:
        f.setWeight(QFont.Weight.Normal)
    if letter_spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


# Original LowCore Red & Black Signature Palette
RED_BLACK_THEME: Dict[str, Any] = {
    "bg": "#121316",
    "card_bg": "#191B20",
    "border": "#2B2D35",
    "text": "#F8FAFC",
    "text_sub": "#9A9FA8",
    "accent": "#E85A52",
    "accent_hover": "#F06E67",
    "accent_text": "#FFFFFF",
    "pill_bg": "#21232A",
    "pill_hover": "#2A2D36",
    "input_bg": "#141519",
    "dropdown_popup_bg": "#191B20",
    "item_hover": "#24262E",
    "is_light": False,
}


class _OnboardingScanWorker(QThread):
    ready = pyqtSignal(list)

    def __init__(self, importer_mod: Any, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._importer = importer_mod

    def run(self) -> None:
        try:
            if self._importer is None:
                self.ready.emit([])
                return
            entries = list(self._importer.scan_default(with_sizes=False) or [])
            self.ready.emit(entries)
        except Exception:
            self.ready.emit([])


class FirstRunOnboardingOverlay(QWidget):
    """Full-shell animated 2-step onboarding overlay in LowCore Original Red & Black."""

    onboarding_finished = pyqtSignal()
    account_created = pyqtSignal(dict)
    instance_created = pyqtSignal(str, str, str)  # name, version, loader
    instances_imported = pyqtSignal(list)
    toast_requested = pyqtSignal(str)

    def __init__(
        self,
        parent: QWidget,
        icon_fn: Callable[[str, str, int], QPixmap],
        logo_fn: Callable[[int], QPixmap],
        device_login_worker_cls: Any,
        versions_worker_cls: Any,
        core_importer_mod: Any,
        instance_mgr_getter: Callable[[], Any],
    ):
        super().__init__(parent)
        self._icon_fn = icon_fn
        self._logo_fn = logo_fn
        self._device_login_cls = device_login_worker_cls
        self._versions_worker_cls = versions_worker_cls
        self._core_importer = core_importer_mod
        self._get_instance_mgr = instance_mgr_getter

        self._radius = 16
        self._fade = 0.0
        self._step = 0
        self._account_ready_name: str = ""
        self._account_ready_type: str = ""
        self._ms_worker: Any = None
        self._ver_worker: Any = None
        self._scan_worker: Any = None
        self._import_checks: List[Tuple[AnimatedToggleSwitch, dict]] = []
        self._ms_verify_url: str = "https://www.microsoft.com/link"
        self._ms_code_val: str = ""

        self._fade_anim = QVariantAnimation(self)
        self._fade_anim.setDuration(220)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.valueChanged.connect(self._on_fade_val)

        self.hide()
        self._build_ui()
        self._apply_red_black_styles()

    def set_radius(self, radius: int) -> None:
        self._radius = max(0, int(radius))
        self.update()

    def sync_bounds(self) -> None:
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())

    def _on_fade_val(self, val: Any) -> None:
        self._fade = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())

        if self._radius > 0:
            clip = QPainterPath()
            clip.addRoundedRect(r, float(self._radius), float(self._radius))
            p.setClipPath(clip)

        # Deep original LowCore black-charcoal base
        bg = QColor("#121316")
        bg.setAlpha(int(255 * max(0.0, min(1.0, self._fade))))
        p.fillRect(r, bg)

        # Subtle signature LowCore crimson ambient blooms (zero QGraphicsEffect!)
        if self._fade > 0.05:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
            g1 = QRadialGradient(QPointF(r.width() * 0.16, r.height() * 0.18), max(r.width(), r.height()) * 0.48)
            g1.setColorAt(0.0, QColor(232, 90, 82, int(68 * self._fade)))
            g1.setColorAt(0.5, QColor(232, 90, 82, int(20 * self._fade)))
            g1.setColorAt(1.0, QColor(232, 90, 82, 0))
            p.fillRect(r, g1)

            g2 = QRadialGradient(QPointF(r.width() * 0.86, r.height() * 0.84), max(r.width(), r.height()) * 0.46)
            g2.setColorAt(0.0, QColor(185, 28, 28, int(56 * self._fade)))
            g2.setColorAt(0.55, QColor(232, 90, 82, int(16 * self._fade)))
            g2.setColorAt(1.0, QColor(232, 90, 82, 0))
            p.fillRect(r, g2)

        p.end()

    # ------------------------------------------------------------------ UI Construction

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 22, 36, 26)
        root.setSpacing(16)

        # Top header bar inside onboarding
        top = QHBoxLayout()
        top.setSpacing(12)

        logo_lbl = QLabel()
        logo_lbl.setFixedSize(30, 30)
        logo_lbl.setPixmap(self._logo_fn(30))
        top.addWidget(logo_lbl)

        brand = QLabel("LOWCORE")
        brand.setFont(_ofont(12, 800, letter_spacing=2.4))
        brand.setStyleSheet("color: #FFFFFF; background: transparent;")
        top.addWidget(brand)

        theme_tag = QLabel("Original Red & Black")
        theme_tag.setFont(_ofont(8, 700))
        theme_tag.setStyleSheet(
            "background: rgba(232, 90, 82, 0.16); color: #F87171; "
            "border: 1px solid rgba(232, 90, 82, 0.42); border-radius: 9px; padding: 3px 10px;"
        )
        top.addWidget(theme_tag)

        top.addStretch(1)

        # Step indicator pills
        self.step1_pill = QLabel("1  Create Account")
        self.step1_pill.setFont(_ofont(8, 700))
        top.addWidget(self.step1_pill)

        arrow_lbl = QLabel("›")
        arrow_lbl.setFont(_ofont(11, 700))
        arrow_lbl.setStyleSheet("color: #525866; background: transparent;")
        top.addWidget(arrow_lbl)

        self.step2_pill = QLabel("2  Add or Import Instance")
        self.step2_pill.setFont(_ofont(8, 700))
        top.addWidget(self.step2_pill)

        top.addStretch(1)

        root.addLayout(top)

        # Animated step stack
        self.pages = SmoothAnimatedStack()
        self.page_account = self._build_account_step()
        self.page_instance = self._build_instance_step()
        self.pages.addWidget(self.page_account)
        self.pages.addWidget(self.page_instance)
        root.addWidget(self.pages, 1)

    def _build_account_step(self) -> QWidget:
        page = QWidget()
        page.setObjectName("obPage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 8, 0, 4)
        outer.setSpacing(18)

        outer.addStretch(1)

        # Welcome Hero Copy
        badge_row = QHBoxLayout()
        badge_row.addStretch()
        welcome_pill = QLabel("GET STARTED WITH LOWCORE")
        welcome_pill.setFont(_ofont(8, 800, letter_spacing=1.2))
        welcome_pill.setStyleSheet(
            "background: rgba(232, 90, 82, 0.16); color: #F87171; "
            "border: 1px solid rgba(232, 90, 82, 0.45); border-radius: 12px; padding: 5px 14px;"
        )
        badge_row.addWidget(welcome_pill)
        badge_row.addStretch()
        outer.addLayout(badge_row)

        title = QLabel("Welcome to LowCore")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(_ofont(28, 800, letter_spacing=-0.4))
        title.setStyleSheet("color: #FFFFFF; background: transparent;")
        outer.addWidget(title)

        sub = QLabel(
            "First, connect your Minecraft account or create a Cracked profile so LowCore can launch your game and load your skin."
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        sub.setFont(_ofont(10, 500))
        sub.setStyleSheet("color: #9A9FA8; background: transparent;")
        outer.addWidget(sub)

        # Account cards row
        cards_row = QHBoxLayout()
        cards_row.setSpacing(18)
        cards_row.addStretch(1)

        # Card A: Microsoft Account
        ms_card = QFrame()
        ms_card.setObjectName("obCard")
        ms_card.setFixedWidth(430)
        ms_l = QVBoxLayout(ms_card)
        ms_l.setContentsMargins(24, 22, 24, 22)
        ms_l.setSpacing(12)

        ms_hdr = QHBoxLayout()
        ms_ico = QLabel()
        ms_ico.setFixedSize(36, 36)
        ms_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ms_ico.setPixmap(self._icon_fn("shield", "#E85A52", 18))
        ms_ico.setStyleSheet(
            "background: rgba(232, 90, 82, 0.15); border: 1px solid rgba(232, 90, 82, 0.4); border-radius: 10px;"
        )
        ms_hdr.addWidget(ms_ico)
        ms_t_col = QVBoxLayout()
        ms_t_col.setSpacing(2)
        ms_ttl = QLabel("Microsoft Account")
        ms_ttl.setFont(_ofont(13, 800))
        ms_ttl.setStyleSheet("color: #FFFFFF; background: transparent;")
        ms_sub = QLabel("Play multiplayer servers, Realms, and sync your official skin")
        ms_sub.setWordWrap(True)
        ms_sub.setFont(_ofont(8, 500))
        ms_sub.setStyleSheet("color: #9A9FA8; background: transparent;")
        ms_t_col.addWidget(ms_ttl)
        ms_t_col.addWidget(ms_sub)
        ms_hdr.addLayout(ms_t_col, 1)
        ms_l.addLayout(ms_hdr)

        self.btn_ms_signin = QPushButton("  Sign in with Microsoft")
        self.btn_ms_signin.setObjectName("obPrimaryBtn")
        self.btn_ms_signin.setIcon(QIcon(self._icon_fn("user", "#FFFFFF", 15)))
        self.btn_ms_signin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ms_signin.setFixedHeight(42)
        self.btn_ms_signin.clicked.connect(self._start_ms_signin)
        ms_l.addWidget(self.btn_ms_signin)

        # Device-code box (revealed during login)
        self.ms_code_wrap = QFrame()
        self.ms_code_wrap.setObjectName("obSubBox")
        mc_l = QVBoxLayout(self.ms_code_wrap)
        mc_l.setContentsMargins(12, 10, 12, 10)
        mc_l.setSpacing(6)
        self.ms_status_lbl = QLabel("Waiting for Microsoft sign-in...")
        self.ms_status_lbl.setWordWrap(True)
        self.ms_status_lbl.setFont(_ofont(8, 600))
        self.ms_status_lbl.setStyleSheet("color: #E2E8F0; background: transparent;")
        mc_l.addWidget(self.ms_status_lbl)

        code_row = QHBoxLayout()
        self.ms_code_lbl = QLabel("------")
        self.ms_code_lbl.setFont(_ofont(15, 800, letter_spacing=2.6))
        self.ms_code_lbl.setStyleSheet("color: #F87171; background: transparent;")
        code_row.addWidget(self.ms_code_lbl)
        code_row.addStretch(1)

        btn_copy_code = QPushButton("Copy && Open Link")
        btn_copy_code.setObjectName("obSecondaryBtn")
        btn_copy_code.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_code.setFixedHeight(30)
        btn_copy_code.clicked.connect(self._copy_and_open_ms)
        code_row.addWidget(btn_copy_code)
        mc_l.addLayout(code_row)
        self.ms_code_wrap.hide()
        ms_l.addWidget(self.ms_code_wrap)

        ms_l.addStretch(1)
        cards_row.addWidget(ms_card)

        # Card B: Offline Account
        off_card = QFrame()
        off_card.setObjectName("obCard")
        off_card.setFixedWidth(430)
        off_l = QVBoxLayout(off_card)
        off_l.setContentsMargins(24, 22, 24, 22)
        off_l.setSpacing(12)

        off_hdr = QHBoxLayout()
        off_ico = QLabel()
        off_ico.setFixedSize(36, 36)
        off_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        off_ico.setPixmap(self._icon_fn("user", "#E2E8F0", 18))
        off_ico.setStyleSheet(
            "background: rgba(255, 255, 255, 0.06); border: 1px solid #2B2D35; border-radius: 10px;"
        )
        off_hdr.addWidget(off_ico)
        off_t_col = QVBoxLayout()
        off_t_col.setSpacing(2)
        off_ttl = QLabel("Cracked Profile")
        off_ttl.setFont(_ofont(13, 800))
        off_ttl.setStyleSheet("color: #FFFFFF; background: transparent;")
        off_sub = QLabel("Jump straight into singleplayer or cracked / LAN worlds with a custom username")
        off_sub.setWordWrap(True)
        off_sub.setFont(_ofont(8, 500))
        off_sub.setStyleSheet("color: #9A9FA8; background: transparent;")
        off_t_col.addWidget(off_ttl)
        off_t_col.addWidget(off_sub)
        off_hdr.addLayout(off_t_col, 1)
        off_l.addLayout(off_hdr)

        self.offline_input = QLineEdit()
        self.offline_input.setObjectName("obInput")
        self.offline_input.setPlaceholderText("Cracked username (3–16: letters, numbers, _)")
        self.offline_input.setMaxLength(16)
        self.offline_input.setValidator(
            QRegularExpressionValidator(QRegularExpression(r"^[A-Za-z0-9_]{0,16}$"), self.offline_input)
        )
        self.offline_input.setFixedHeight(40)
        self.offline_input.returnPressed.connect(self._create_offline_account)
        off_l.addWidget(self.offline_input)

        self.btn_create_offline = QPushButton("Create Cracked Account")
        self.btn_create_offline.setObjectName("obSecondaryBtn")
        self.btn_create_offline.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_create_offline.setFixedHeight(42)
        self.btn_create_offline.clicked.connect(self._create_offline_account)
        off_l.addWidget(self.btn_create_offline)

        self.offline_err_lbl = QLabel("")
        self.offline_err_lbl.setFont(_ofont(8, 600))
        self.offline_err_lbl.setStyleSheet("color: #F87171; background: transparent;")
        self.offline_err_lbl.hide()
        off_l.addWidget(self.offline_err_lbl)

        off_l.addStretch(1)
        cards_row.addWidget(off_card)
        cards_row.addStretch(1)
        outer.addLayout(cards_row)

        # Confirmation banner + Next step button
        self.acc_ready_bar = QFrame()
        self.acc_ready_bar.setObjectName("obReadyBar")
        self.acc_ready_bar.setMaximumWidth(878)
        ar_l = QHBoxLayout(self.acc_ready_bar)
        ar_l.setContentsMargins(18, 12, 18, 12)
        ar_l.setSpacing(12)
        chk_ico = QLabel()
        chk_ico.setFixedSize(26, 26)
        chk_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chk_ico.setPixmap(self._icon_fn("check", "#E85A52", 15))
        ar_l.addWidget(chk_ico)
        self.acc_ready_lbl = QLabel("Signed in!")
        self.acc_ready_lbl.setFont(_ofont(10, 700))
        self.acc_ready_lbl.setStyleSheet("color: #FFFFFF; background: transparent;")
        ar_l.addWidget(self.acc_ready_lbl, 1)

        btn_next_step = QPushButton("Continue to Instances  →")
        btn_next_step.setObjectName("obPrimaryBtn")
        btn_next_step.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_next_step.setFixedHeight(38)
        btn_next_step.clicked.connect(self._go_to_step2)
        ar_l.addWidget(btn_next_step)

        ready_wrap = QHBoxLayout()
        ready_wrap.addStretch(1)
        ready_wrap.addWidget(self.acc_ready_bar, 1)
        ready_wrap.addStretch(1)
        self.acc_ready_bar.hide()
        outer.addLayout(ready_wrap)

        outer.addStretch(1)
        return page

    def _build_instance_step(self) -> QWidget:
        page = QWidget()
        page.setObjectName("obPage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 6, 0, 4)
        outer.setSpacing(14)

        title = QLabel("Add or Import Your First Instance")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(_ofont(24, 800, letter_spacing=-0.4))
        title.setStyleSheet("color: #FFFFFF; background: transparent;")
        outer.addWidget(title)

        sub = QLabel(
            "Create a brand-new optimized Minecraft instance or import your existing profiles from other launchers."
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setFont(_ofont(10, 500))
        sub.setStyleSheet("color: #9A9FA8; background: transparent;")
        outer.addWidget(sub)

        split = QHBoxLayout()
        split.setSpacing(18)
        split.addStretch(1)

        # Left card: Create New Instance
        create_card = QFrame()
        create_card.setObjectName("obCard")
        create_card.setFixedWidth(440)
        cl = QVBoxLayout(create_card)
        cl.setContentsMargins(24, 20, 24, 20)
        cl.setSpacing(10)

        chdr = QHBoxLayout()
        cico = QLabel()
        cico.setFixedSize(34, 34)
        cico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cico.setPixmap(self._icon_fn("plus", "#E85A52", 16))
        cico.setStyleSheet(
            "background: rgba(232, 90, 82, 0.15); border: 1px solid rgba(232, 90, 82, 0.4); border-radius: 9px;"
        )
        chdr.addWidget(cico)
        cttl = QLabel("Create a New Instance")
        cttl.setFont(_ofont(13, 800))
        cttl.setStyleSheet("color: #FFFFFF; background: transparent;")
        chdr.addWidget(cttl, 1)
        cl.addLayout(chdr)

        lbl_nm = QLabel("Instance Name")
        lbl_nm.setFont(_ofont(8, 700))
        lbl_nm.setStyleSheet("color: #CBD5E1; background: transparent;")
        cl.addWidget(lbl_nm)

        self.inst_name_in = QLineEdit()
        self.inst_name_in.setObjectName("obInput")
        self.inst_name_in.setPlaceholderText("Enter instance name (e.g. My Survival World)")
        self.inst_name_in.setFixedHeight(38)
        cl.addWidget(self.inst_name_in)

        lbl_ver = QLabel("Minecraft Version")
        lbl_ver.setFont(_ofont(8, 700))
        lbl_ver.setStyleSheet("color: #CBD5E1; background: transparent;")
        cl.addWidget(lbl_ver)

        self.inst_ver_cb = AnimatedDropdown(RED_BLACK_THEME)
        self.inst_ver_cb.setFixedHeight(38)
        for v in ("1.21.11", "1.21.8", "1.21.5", "1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.8.9"):
            self.inst_ver_cb.addItem(v, v)
        cl.addWidget(self.inst_ver_cb)

        lbl_ldr = QLabel("Mod Loader")
        lbl_ldr.setFont(_ofont(8, 700))
        lbl_ldr.setStyleSheet("color: #CBD5E1; background: transparent;")
        cl.addWidget(lbl_ldr)

        self.inst_ldr_cb = AnimatedDropdown(RED_BLACK_THEME)
        self.inst_ldr_cb.setFixedHeight(38)
        for ldr in ("Fabric", "Vanilla", "Forge", "NeoForge", "Quilt"):
            self.inst_ldr_cb.addItem(ldr, ldr)
        cl.addWidget(self.inst_ldr_cb)

        cl.addStretch(1)

        self.btn_create_inst = QPushButton("Create Instance && Start LowCore")
        self.btn_create_inst.setObjectName("obPrimaryBtn")
        self.btn_create_inst.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_create_inst.setFixedHeight(42)
        self.btn_create_inst.clicked.connect(self._create_first_instance)
        cl.addWidget(self.btn_create_inst)

        split.addWidget(create_card)

        # Right card: Import Existing Instances
        imp_card = QFrame()
        imp_card.setObjectName("obCard")
        imp_card.setFixedWidth(440)
        il = QVBoxLayout(imp_card)
        il.setContentsMargins(24, 20, 24, 20)
        il.setSpacing(10)

        ihdr = QHBoxLayout()
        iico = QLabel()
        iico.setFixedSize(34, 34)
        iico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        iico.setPixmap(self._icon_fn("import", "#E85A52", 16))
        iico.setStyleSheet(
            "background: rgba(232, 90, 82, 0.15); border: 1px solid rgba(232, 90, 82, 0.4); border-radius: 9px;"
        )
        ihdr.addWidget(iico)
        ittl = QLabel("Import from Another Launcher")
        ittl.setFont(_ofont(13, 800))
        ittl.setStyleSheet("color: #FFFFFF; background: transparent;")
        ihdr.addWidget(ittl, 1)
        il.addLayout(ihdr)

        self.imp_status_lbl = QLabel("Scanning Modrinth, CurseForge, Prism, MultiMC, Lunar & Official MC...")
        self.imp_status_lbl.setWordWrap(True)
        self.imp_status_lbl.setFont(_ofont(8, 600))
        self.imp_status_lbl.setStyleSheet("color: #9A9FA8; background: transparent;")
        il.addWidget(self.imp_status_lbl)

        imp_scroll = QScrollArea()
        imp_scroll.setWidgetResizable(True)
        imp_scroll.setFrameShape(QFrame.Shape.NoFrame)
        imp_scroll.setMinimumHeight(175)
        imp_scroll.setStyleSheet(
            "QScrollArea { background: #141519; border: 1px solid #2B2D35; border-radius: 10px; }"
        )
        self.imp_list_host = QWidget()
        self.imp_list_host.setObjectName("obPage")
        self.imp_list_lay = QVBoxLayout(self.imp_list_host)
        self.imp_list_lay.setContentsMargins(12, 10, 12, 10)
        self.imp_list_lay.setSpacing(8)
        imp_scroll.setWidget(self.imp_list_host)
        il.addWidget(imp_scroll, 1)

        self.btn_import_inst = QPushButton("Import Selected && Start LowCore")
        self.btn_import_inst.setObjectName("obSecondaryBtn")
        self.btn_import_inst.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_import_inst.setFixedHeight(42)
        self.btn_import_inst.setEnabled(False)
        self.btn_import_inst.clicked.connect(self._import_selected_instances)
        il.addWidget(self.btn_import_inst)

        split.addWidget(imp_card)
        split.addStretch(1)
        outer.addLayout(split, 1)

        # Bottom navigation row
        nav_row = QHBoxLayout()
        nav_row.addStretch(1)
        btn_back = QPushButton("←  Back to Account")
        btn_back.setObjectName("obGhostBtn")
        btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_back.setFixedHeight(34)
        btn_back.clicked.connect(self._go_to_step1)
        nav_row.addWidget(btn_back)

        nav_row.addSpacing(12)

        btn_skip = QPushButton("Skip for now && Enter LowCore")
        btn_skip.setObjectName("obGhostBtn")
        btn_skip.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_skip.setFixedHeight(34)
        btn_skip.clicked.connect(self._close_and_finish)
        nav_row.addWidget(btn_skip)
        nav_row.addStretch(1)
        outer.addLayout(nav_row)
        return page

    def _apply_red_black_styles(self) -> None:
        self.setStyleSheet(
            """
            QWidget#obPage {
                background: transparent;
            }
            QFrame#obCard {
                background-color: #191B20;
                border: 1px solid #2B2D35;
                border-radius: 16px;
            }
            QFrame#obSubBox {
                background-color: #141519;
                border: 1px solid #2B2D35;
                border-radius: 10px;
            }
            QFrame#obReadyBar {
                background-color: rgba(232, 90, 82, 0.12);
                border: 1px solid rgba(232, 90, 82, 0.55);
                border-radius: 14px;
            }
            QLineEdit#obInput {
                background-color: #141519;
                color: #F8FAFC;
                border: 1px solid #2E313B;
                border-radius: 10px;
                padding: 0 12px;
                font-size: 10pt;
            }
            QLineEdit#obInput:focus {
                border-color: #E85A52;
            }
            QPushButton#obPrimaryBtn {
                background-color: #E85A52;
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                padding: 0 18px;
                font-weight: 800;
                font-size: 10pt;
            }
            QPushButton#obPrimaryBtn:hover {
                background-color: #F26B63;
            }
            QPushButton#obPrimaryBtn:disabled {
                background-color: #4A2829;
                color: #9A9FA8;
            }
            QPushButton#obSecondaryBtn {
                background-color: #22242C;
                color: #F8FAFC;
                border: 1px solid #323540;
                border-radius: 10px;
                padding: 0 16px;
                font-weight: 700;
                font-size: 9pt;
            }
            QPushButton#obSecondaryBtn:hover {
                background-color: #2B2E38;
                border-color: #E85A52;
            }
            QPushButton#obSecondaryBtn:disabled {
                color: #646B78;
                border-color: #262830;
            }
            QPushButton#obGhostRedBtn {
                background-color: rgba(232, 90, 82, 0.12);
                color: #FCA5A5;
                border: 1px solid rgba(232, 90, 82, 0.38);
                border-radius: 9px;
                padding: 0 12px;
                font-weight: 700;
                font-size: 8pt;
            }
            QPushButton#obGhostRedBtn:hover {
                background-color: rgba(232, 90, 82, 0.24);
                color: #FFFFFF;
            }
            QPushButton#obGhostBtn {
                background-color: transparent;
                color: #9A9FA8;
                border: none;
                padding: 4px 12px;
                font-weight: 600;
                font-size: 9pt;
            }
            QPushButton#obGhostBtn:hover {
                color: #FFFFFF;
            }
            """
        )

    def _update_step_pills(self) -> None:
        active_css = (
            "background: rgba(232, 90, 82, 0.2); color: #FFFFFF; "
            "border: 1px solid rgba(232, 90, 82, 0.65); border-radius: 10px; padding: 4px 12px;"
        )
        idle_css = (
            "background: #1B1D24; color: #8A909E; "
            "border: 1px solid #2B2D35; border-radius: 10px; padding: 4px 12px;"
        )
        self.step1_pill.setStyleSheet(active_css if self._step == 0 else idle_css)
        self.step2_pill.setStyleSheet(active_css if self._step == 1 else idle_css)

    # ------------------------------------------------------------------ Open / Step Flow

    def open_onboarding(self) -> None:
        self._step = 0
        self._account_ready_name = ""
        self._account_ready_type = ""
        self.ms_code_wrap.hide()
        self.acc_ready_bar.hide()
        self.offline_err_lbl.hide()
        self.offline_input.clear()
        self.inst_name_in.clear()
        self.btn_ms_signin.setEnabled(True)

        self._update_step_pills()
        self.pages.setCurrentIndex(0, animate=False)

        self.sync_bounds()
        self.show()
        self.raise_()

        self._fade_anim.stop()
        self._fade = 0.0
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()

        self._fetch_versions_async()

    def _go_to_step1(self) -> None:
        self._step = 0
        self._update_step_pills()
        self.pages.setCurrentIndex(0, animate=True)

    def _go_to_step2(self) -> None:
        self._step = 1
        self._update_step_pills()
        self.pages.setCurrentIndex(1, animate=True)
        self._scan_external_instances_async()

    def _mark_account_ready(self, name: str, atype: str) -> None:
        self._account_ready_name = name
        self._account_ready_type = atype
        self.acc_ready_lbl.setText(f"Account ready: {name} ({atype})")
        self.acc_ready_bar.show()

    # ------------------------------------------------------------------ Step 1: Account Actions

    def _start_ms_signin(self) -> None:
        if self._ms_worker is not None:
            try:
                if self._ms_worker.isRunning():
                    return
            except RuntimeError:
                self._ms_worker = None
        if self._device_login_cls is None:
            return
        self.btn_ms_signin.setEnabled(False)
        self.ms_code_wrap.show()
        self.ms_code_lbl.setText("...")
        self.ms_status_lbl.setText("Requesting Microsoft sign-in code...")

        w = self._device_login_cls(self)
        self._ms_worker = w

        def _on_code(code: str, uri: str) -> None:
            self._ms_code_val = code
            self._ms_verify_url = uri or "https://www.microsoft.com/link"
            self.ms_code_lbl.setText(code)
            self.ms_status_lbl.setText("Code copied! Enter it in your browser to finish signing in.")
            try:
                QApplication.clipboard().setText(code)
                webbrowser.open(self._ms_verify_url)
            except Exception:
                pass

        def _on_ok(acc: dict) -> None:
            self.btn_ms_signin.setEnabled(True)
            self.ms_status_lbl.setText(f"Signed in as {acc.get('name', 'Player')}!")
            self.account_created.emit(acc)
            self._mark_account_ready(acc.get("name", "Player"), "Microsoft")

        def _on_fail(err: str) -> None:
            self.btn_ms_signin.setEnabled(True)
            self.ms_status_lbl.setText(f"Sign-in failed: {err}")

        def _cleanup(worker=w) -> None:
            if self._ms_worker is worker:
                self._ms_worker = None
            worker.deleteLater()

        w.code_ready.connect(_on_code)
        w.status.connect(lambda m: self.ms_status_lbl.setText(str(m)))
        w.succeeded.connect(_on_ok)
        w.failed.connect(_on_fail)
        w.finished.connect(_cleanup)
        w.start()

    def _copy_and_open_ms(self) -> None:
        if self._ms_code_val:
            try:
                QApplication.clipboard().setText(self._ms_code_val)
            except Exception:
                pass
        try:
            webbrowser.open(self._ms_verify_url)
        except Exception:
            pass
        self.toast_requested.emit("Copied Microsoft code & opened sign-in page")

    def _create_offline_account(self) -> None:
        raw = self.offline_input.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", raw):
            self.offline_err_lbl.setText("Username must be 3–16 characters (letters, numbers, or _ only).")
            self.offline_err_lbl.show()
            return
        self.offline_err_lbl.hide()
        try:
            from core.auth_service import AuthService
            acc = AuthService.create_offline_account(raw)
        except Exception:
            import hashlib, uuid
            acc = {
                "name": raw,
                "type": "offline",
                "id": str(uuid.UUID(bytes=hashlib.md5(f"OfflinePlayer:{raw}".encode("utf-8")).digest()[:16], version=3)),
                "access_token": "0",
                "refresh_token": "",
            }
        self.account_created.emit(acc)
        self._mark_account_ready(raw, "Cracked")

    # ------------------------------------------------------------------ Step 2: Instance Actions

    def _fetch_versions_async(self) -> None:
        if self._versions_worker_cls is None:
            return
        try:
            if self._ver_worker is not None and self._ver_worker.isRunning():
                return
        except RuntimeError:
            self._ver_worker = None

        w = self._versions_worker_cls(self)
        self._ver_worker = w

        def _on_vers(releases: list, _all_v: list = None) -> None:
            vers = list(releases or [])
            if not vers:
                return
            self.inst_ver_cb.clear()
            for v in vers[:60]:
                self.inst_ver_cb.addItem(str(v), str(v))
            self.inst_ver_cb.setCurrentIndex(0)

        def _cleanup(worker=w) -> None:
            if self._ver_worker is worker:
                self._ver_worker = None
            worker.deleteLater()

        if hasattr(w, "ready"):
            w.ready.connect(_on_vers)
        elif hasattr(w, "versions_ready"):
            w.versions_ready.connect(_on_vers)
        w.finished.connect(_cleanup)
        w.start()

    def _scan_external_instances_async(self) -> None:
        while self.imp_list_lay.count():
            it = self.imp_list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._import_checks.clear()
        self.btn_import_inst.setEnabled(False)
        self.imp_status_lbl.setText("Scanning Modrinth, CurseForge, Prism, MultiMC, Lunar & Official MC...")

        try:
            if self._scan_worker is not None and self._scan_worker.isRunning():
                return
        except RuntimeError:
            self._scan_worker = None

        w = _OnboardingScanWorker(self._core_importer, self)
        self._scan_worker = w

        def _on_ready(entries: list) -> None:
            if not entries:
                self.imp_status_lbl.setText("No external launcher instances found on this PC. Create a fresh one on the left!")
                empty = QLabel("No external instances detected.")
                empty.setFont(_ofont(9, 600))
                empty.setStyleSheet("color: #6E7482; background: transparent;")
                self.imp_list_lay.addWidget(empty)
                self.imp_list_lay.addStretch(1)
                return
            self.imp_status_lbl.setText(f"Found {len(entries)} instance(s). Toggle the ones you want to import:")
            for e in entries:
                src = e.get("source", "External")
                nm = e.get("name", "Instance")
                ver = e.get("version", "?")
                ldr = e.get("loader", "Fabric")
                sw = AnimatedToggleSwitch(f"{nm}  ({ldr} {ver}) — {src}", RED_BLACK_THEME)
                sw.setFont(_ofont(8, 600))
                self.imp_list_lay.addWidget(sw)
                self._import_checks.append((sw, e))
            self.imp_list_lay.addStretch(1)
            self.btn_import_inst.setEnabled(True)

        def _cleanup(worker=w) -> None:
            if self._scan_worker is worker:
                self._scan_worker = None
            worker.deleteLater()

        w.ready.connect(_on_ready)
        w.finished.connect(_cleanup)
        w.start()

    def _create_first_instance(self) -> None:
        ver = self.inst_ver_cb.currentText().strip() or "1.21.11"
        ldr = self.inst_ldr_cb.currentText().strip() or "Fabric"
        name = self.inst_name_in.text().strip() or f"{ldr} {ver}"
        self.instance_created.emit(name, ver, ldr)
        self._close_and_finish()

    def _import_selected_instances(self) -> None:
        chosen = [e for sw, e in self._import_checks if sw.isChecked()]
        if not chosen:
            self.toast_requested.emit("Select at least one instance to import first.")
            return
        mgr = self._get_instance_mgr()
        created: List[Any] = []
        if self._core_importer is not None and mgr is not None:
            for e in chosen:
                try:
                    created.append(self._core_importer.import_entry(e, mgr))
                except Exception:
                    pass
        if created:
            self.instances_imported.emit(created)
        self._close_and_finish()

    def shutdown_workers(self) -> None:
        for attr in ("_ms_worker", "_ver_worker", "_scan_worker"):
            w = getattr(self, attr, None)
            if w is None:
                continue
            try:
                if hasattr(w, "cancel"):
                    w.cancel()
                w.requestInterruption()
                w.quit()
                if w.isRunning():
                    w.wait(550)
            except RuntimeError:
                pass
            setattr(self, attr, None)

    def _close_and_finish(self) -> None:
        self.shutdown_workers()
        self.hide()
        self.onboarding_finished.emit()
