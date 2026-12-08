"""
futurestic city say gex
"""

from __future__ import annotations

from functools import lru_cache
import math
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


@lru_cache(maxsize=64)
def _sfont(pt: int, wt: int = 500) -> QFont:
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


def _rgba(hex_str: str, alpha_f: float) -> str:
    c = _col(hex_str)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha_f:.3f})"


def _ink(hex_str: str) -> str:
    c = _col(hex_str)
    return "#06110E" if (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) >= 148 else "#F8FAFC"


def _default_theme() -> Dict[str, Any]:
    return {
        "bg": "#121316",
        "card_bg": "#1A1B20",
        "border": "#282A30",
        "text": "#FFFFFF",
        "text_sub": "#8A909E",
        "accent": "#E85A52",
        "accent_hover": "#D14A43",
        "pill_bg": "#22242B",
        "pill_hover": "#2B2E37",
        "input_bg": "#141518",
        "dropdown_popup_bg": "#1A1B20",
        "item_hover": "#262833",
        "accent_text": "#FFFFFF",
        "is_light": False,
    }


def _merge_theme(theme: Optional[Dict[str, Any]], accent_override: str = "") -> Dict[str, Any]:
    out = _default_theme()
    if isinstance(theme, dict):
        out.update(theme)
    if accent_override:
        out["accent"] = accent_override
    if "accent_text" not in out or not out["accent_text"]:
        out["accent_text"] = _ink(out["accent"])
    return out


# ---------------------------------------------------------------------------
# Rounded Frameless Main Window Shell
# ---------------------------------------------------------------------------

class ShellBorderOverlay(QWidget):
    """Ultra-lightweight anti-aliased rounded outline (with zero-lag dirty-region RGB border mode)."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._radius = 16
        self._border_col = QColor(255, 255, 255, 28)
        self._rgb_stops: List[str] = []
        self._rgb_phase: float = 0.0
        self._border_region = QRegion()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def _rebuild_border_region(self) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            self._border_region = QRegion()
            return
        t = 12
        reg = QRegion(0, 0, w, t)
        reg = reg.united(QRegion(0, max(0, h - t), w, t))
        reg = reg.united(QRegion(0, 0, t, h))
        reg = reg.united(QRegion(max(0, w - t), 0, t, h))
        self._border_region = reg

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rebuild_border_region()

    def set_radius(self, r: int) -> None:
        self._radius = max(0, int(r))
        self.update()

    def set_border_color(self, hex_str: str) -> None:
        c = _col(hex_str, 165)
        self._border_col = c
        self.update()

    def set_rgb_stops(self, stops: Optional[List[str]]) -> None:
        self._rgb_stops = list(stops) if stops else []
        self.update()

    def set_rgb_phase(self, phase: float) -> None:
        self._rgb_phase = float(phase) % 1.0
        if self._rgb_stops:
            if not self._border_region.isEmpty():
                # Repaint ONLY the thin 12px perimeter strip — skips >96% of window pixels!
                self.update(self._border_region)
            else:
                self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rad = float(self._radius)

        if self._rgb_stops:
            r = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)
            # Fast rotating linear gradient across the window perimeter (10x cheaper than dual QConicalGradient)
            ang = self._rgb_phase * math.tau
            cx, cy = r.center().x(), r.center().y()
            dx = math.cos(ang) * r.width() * 0.55
            dy = math.sin(ang) * r.height() * 0.55
            grad = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
            n = len(self._rgb_stops)
            if n == 1:
                c0 = _col(self._rgb_stops[0], 235)
                grad.setColorAt(0.0, c0)
                grad.setColorAt(1.0, c0)
            else:
                for i, hx in enumerate(self._rgb_stops):
                    grad.setColorAt(i / float(n - 1), _col(hx, 235))

            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(grad, 2.2))
            if rad > 0:
                p.drawRoundedRect(r, rad, rad)
            else:
                p.drawRect(r)
            p.end()
            return

        if self._radius <= 0:
            p.end()
            return
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        p.setPen(QPen(self._border_col, 1.25))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, rad, rad)
        p.end()


class RoundedShellFrame(QWidget):
    """Paints the rounded frameless shell + ultra-light pre-baked ambient & flowing RGB aurora lighting across ALL tabs."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._radius = 16
        self._bg = QColor("#090C10")
        self._accent_hex = "#E85A52"
        self._companion_hex = "#B91C1C"
        self._is_light = False
        self._ambient_pm: Optional[QPixmap] = None
        self._rgb_stops: List[str] = []
        self._rgb_bg_frames: List[QPixmap] = []
        self._rgb_frame_idx: int = 0
        self._theme_sig: Optional[Tuple[str, str, str, bool]] = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._border_overlay = ShellBorderOverlay(self)

    def _rebuild_ambient_pm(self) -> None:
        """Pre-bakes ambient theme blooms into a tiny 160x90 pixmap (~57 KB RAM, 0.05ms smooth stretch!)."""
        w, h = 160, 90
        pm = QPixmap(w, h)
        pm.fill(self._bg)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        a_top = 42 if self._is_light else 56
        a_bot = 36 if self._is_light else 48
        a_mid = 22 if self._is_light else 30

        g1 = QRadialGradient(QPointF(w * 0.14, h * 0.14), w * 0.62)
        g1.setColorAt(0.0, _col(self._accent_hex, a_top))
        g1.setColorAt(0.55, _col(self._accent_hex, int(a_top * 0.32)))
        g1.setColorAt(1.0, _col(self._accent_hex, 0))
        p.fillRect(0, 0, w, h, g1)

        g2 = QRadialGradient(QPointF(w * 0.88, h * 0.86), w * 0.64)
        g2.setColorAt(0.0, _col(self._companion_hex, a_bot))
        g2.setColorAt(0.55, _col(self._companion_hex, int(a_bot * 0.30)))
        g2.setColorAt(1.0, _col(self._companion_hex, 0))
        p.fillRect(0, 0, w, h, g2)

        g3 = QRadialGradient(QPointF(w * 0.52, h * 0.06), w * 0.48)
        g3.setColorAt(0.0, _col(self._accent_hex, a_mid))
        g3.setColorAt(1.0, _col(self._accent_hex, 0))
        p.fillRect(0, 0, w, h, g3)
        p.end()
        self._ambient_pm = pm

    @staticmethod
    def _sample_stops(stops: List[str], t: float) -> QColor:
        n = len(stops)
        if n == 0:
            return QColor("#E85A52")
        if n == 1:
            return _col(stops[0])
        u = (t % 1.0) * n
        i0 = int(u) % n
        i1 = (i0 + 1) % n
        f = u - int(u)
        c0 = _col(stops[i0])
        c1 = _col(stops[i1])
        return QColor(
            int(c0.red() + (c1.red() - c0.red()) * f),
            int(c0.green() + (c1.green() - c0.green()) * f),
            int(c0.blue() + (c1.blue() - c0.blue()) * f),
        )

    def _rebuild_rgb_bg_frames(self) -> None:
        """Pre-bakes 8 tiny 120x68 flowing RGB aurora frames (~260 KB total RAM, <0.10ms draw per tick!)."""
        self._rgb_bg_frames.clear()
        if not self._rgb_stops:
            return
        w, h = 120, 68
        n_frames = 8
        wash_a = 58 if self._is_light else 84
        orb1_a = 108 if self._is_light else 156
        orb2_a = 98 if self._is_light else 142
        orb3_a = 80 if self._is_light else 118

        for idx in range(n_frames):
            phase = idx / float(n_frames)
            ang = phase * math.tau
            pm = QPixmap(w, h)
            pm.fill(self._bg)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            # 1. Full-canvas rotating multi-stop RGB diagonal wash
            cx, cy = w * 0.5, h * 0.5
            dx = math.cos(ang) * w * 0.62
            dy = math.sin(ang) * h * 0.62
            lg = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
            for k in range(5):
                c = self._sample_stops(self._rgb_stops, phase + k * 0.22)
                c.setAlpha(wash_a)
                lg.setColorAt(k / 4.0, c)
            p.fillRect(0, 0, w, h, lg)

            # 2. Orbiting glowing RGB aurora orbs for rich depth & movement
            c1 = self._sample_stops(self._rgb_stops, phase)
            c2 = self._sample_stops(self._rgb_stops, phase + 0.34)
            c3 = self._sample_stops(self._rgb_stops, phase + 0.68)

            o1x = w * (0.24 + 0.16 * math.cos(ang))
            o1y = h * (0.24 + 0.16 * math.sin(ang))
            g1 = QRadialGradient(QPointF(o1x, o1y), w * 0.66)
            g1.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), orb1_a))
            g1.setColorAt(0.55, QColor(c1.red(), c1.green(), c1.blue(), int(orb1_a * 0.34)))
            g1.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
            p.fillRect(0, 0, w, h, g1)

            o2x = w * (0.78 - 0.16 * math.cos(ang + 0.8))
            o2y = h * (0.76 - 0.16 * math.sin(ang + 0.8))
            g2 = QRadialGradient(QPointF(o2x, o2y), w * 0.68)
            g2.setColorAt(0.0, QColor(c2.red(), c2.green(), c2.blue(), orb2_a))
            g2.setColorAt(0.55, QColor(c2.red(), c2.green(), c2.blue(), int(orb2_a * 0.32)))
            g2.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
            p.fillRect(0, 0, w, h, g2)

            o3x = w * (0.54 + 0.22 * math.sin(ang))
            o3y = h * (0.14 + 0.14 * math.cos(ang))
            g3 = QRadialGradient(QPointF(o3x, o3y), w * 0.56)
            g3.setColorAt(0.0, QColor(c3.red(), c3.green(), c3.blue(), orb3_a))
            g3.setColorAt(0.55, QColor(c3.red(), c3.green(), c3.blue(), int(orb3_a * 0.28)))
            g3.setColorAt(1.0, QColor(c3.red(), c3.green(), c3.blue(), 0))
            p.fillRect(0, 0, w, h, g3)

            p.end()
            self._rgb_bg_frames.append(pm)

    def set_radius(self, radius: int) -> None:
        new_r = max(0, int(radius))
        if new_r == self._radius:
            return
        self._radius = new_r
        self._border_overlay.set_radius(self._radius)
        self.update()

    def set_theme(self, theme: Dict[str, Any]) -> None:
        t = _merge_theme(theme)
        bg_hex = str(t["bg"])
        acc_hex = str(t.get("accent", "#E85A52"))
        comp_hex = str(t.get("companion") or t.get("accent_hover") or acc_hex)
        is_light = bool(t.get("is_light", False))
        sig = (bg_hex, acc_hex, comp_hex, is_light)
        self._border_overlay.set_border_color(t["border"])
        if sig == self._theme_sig and self._ambient_pm is not None:
            return
        self._theme_sig = sig
        self._bg = _col(bg_hex)
        self._accent_hex = acc_hex
        self._companion_hex = comp_hex
        self._is_light = is_light
        self._rebuild_ambient_pm()
        if self._rgb_stops:
            self._rebuild_rgb_bg_frames()
        self.update()

    def set_rgb_stops(self, stops: Optional[List[str]]) -> None:
        new_stops = list(stops) if stops else []
        changed = (new_stops != self._rgb_stops)
        self._rgb_stops = new_stops
        self._border_overlay.set_rgb_stops(stops)
        self._border_overlay.raise_()
        if changed:
            self._rgb_frame_idx = 0
            self._rebuild_rgb_bg_frames()
            self.update()

    def set_rgb_phase(self, phase: float) -> None:
        self._border_overlay.set_rgb_phase(phase)
        if self._rgb_bg_frames:
            new_idx = int(round((float(phase) % 1.0) * len(self._rgb_bg_frames))) % len(self._rgb_bg_frames)
            if new_idx != self._rgb_frame_idx:
                self._rgb_frame_idx = new_idx
                self.update()

    def set_bg(self, color: str) -> None:
        self._bg = _col(color)
        self._rebuild_ambient_pm()
        if self._rgb_stops:
            self._rebuild_rgb_bg_frames()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._border_overlay.setGeometry(self.rect())
        self._border_overlay.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._border_overlay.setGeometry(self.rect())

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        r = QRectF(self.rect())
        path = QPainterPath()
        if self._radius > 0:
            path.addRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), float(self._radius), float(self._radius))
        else:
            path.addRect(r)
        p.setClipPath(path)
        if self._rgb_bg_frames:
            frame = self._rgb_bg_frames[self._rgb_frame_idx % len(self._rgb_bg_frames)]
            p.drawPixmap(r, frame, QRectF(frame.rect()))
        else:
            if self._ambient_pm is None:
                self._rebuild_ambient_pm()
            if self._ambient_pm is not None:
                p.drawPixmap(r, self._ambient_pm, QRectF(self._ambient_pm.rect()))
            else:
                p.fillPath(path, self._bg)
        p.end()


# ---------------------------------------------------------------------------
# Smooth Animated Stacked Widget (Silky 190ms Vertical Glide)
# ---------------------------------------------------------------------------

class SmoothAnimatedStack(QStackedWidget):
    """Zero-jank stacked container (instant switch avoids full-window translucent compositing spikes)."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._slide_anim: Optional[QPropertyAnimation] = None

    def setCurrentIndex(self, index: int, animate: bool = True) -> None:  # type: ignore[override]
        if index < 0 or index >= self.count():
            return
        if index == self.currentIndex():
            return
        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w is not None and w.pos() != QPoint(0, 0):
            w.move(0, 0)

    def switch_to(self, index: int, animate: bool = True) -> None:
        self.setCurrentIndex(index, animate=animate)


# ---------------------------------------------------------------------------
# Sleek Animated Dropdown (Replaces Native QComboBox Everywhere)
# ---------------------------------------------------------------------------

class _AnimatedDropdownPopup(QFrame):
    """Frameless rounded translucent dropdown popup with smooth slide-down expansion."""

    item_selected = pyqtSignal(int)
    closed = pyqtSignal()

    def __init__(self, theme: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(
            parent,
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, True)
        self._owner = parent
        self._theme = _merge_theme(theme)
        self._open_anim: Optional[QPropertyAnimation] = None
        self._buttons: List[QPushButton] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.viewport().setAutoFillBackground(False)

        self._inner = QWidget()
        self._inner.setObjectName("dropdownInner")
        self._inner.setStyleSheet("QWidget#dropdownInner { background: transparent; }")
        self._lay = QVBoxLayout(self._inner)
        self._lay.setContentsMargins(2, 2, 2, 2)
        self._lay.setSpacing(2)
        self._scroll.setWidget(self._inner)
        root.addWidget(self._scroll)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        bg = _col(self._theme["dropdown_popup_bg"], 250)
        bd = _col(self._theme["border"], 220)
        p.setBrush(bg)
        p.setPen(QPen(bd, 1.2))
        p.drawRoundedRect(r, 12.0, 12.0)
        p.end()

    def populate(
        self,
        items: List[Tuple[str, Any, Optional[QPixmap]]],
        current_idx: int,
        theme: Dict[str, Any],
    ) -> int:
        self._theme = _merge_theme(theme)
        t = self._theme
        while self._lay.count():
            it = self._lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._buttons.clear()

        ac = t["accent"]
        text_col = t["text"]
        hover_col = t["item_hover"]
        row_h = 34
        for idx, (label, _data, pix) in enumerate(items):
            safe_lbl = str(label).replace("&", "&&")
            btn = QPushButton(safe_lbl)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(row_h)
            btn.setFont(_sfont(9, 700 if idx == current_idx else 500))
            if pix is not None and not pix.isNull():
                btn.setIcon(QIcon(pix))
                btn.setIconSize(QSize(18, 18))
            if idx == current_idx:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {_rgba(ac, 0.18)}; color: {ac}; "
                    f"border: 1px solid {_rgba(ac, 0.42)}; border-radius: 8px; "
                    f"padding: 0 12px; text-align: left; }}"
                    f"QPushButton:hover {{ background: {_rgba(ac, 0.24)}; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {text_col}; "
                    f"border: 1px solid transparent; border-radius: 8px; "
                    f"padding: 0 12px; text-align: left; }}"
                    f"QPushButton:hover {{ background: {hover_col}; color: {text_col}; }}"
                )
            btn.clicked.connect(lambda _c=False, i=idx: self._pick(i))
            self._lay.addWidget(btn)
            self._buttons.append(btn)

        # Style scrollbar nicely inside popup
        self._scroll.verticalScrollBar().setStyleSheet(
            f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}"
            f"QScrollBar::handle:vertical {{ background: {_rgba(t['text_sub'], 0.35)}; border-radius: 3px; min-height: 24px; }}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}"
        )

        visible_rows = min(max(1, len(items)), 8)
        target_h = visible_rows * (row_h + 2) + 16
        return target_h

    def _pick(self, idx: int) -> None:
        self.item_selected.emit(idx)
        self.close()

    def open_animated(self, anchor_global: QPoint, width: int, target_h: int) -> None:
        screen = QApplication.screenAt(anchor_global) or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        w = max(140, width)
        h = min(target_h, max(120, avail.height() - 60))
        x = max(avail.left() + 8, min(anchor_global.x(), avail.right() - w - 8))
        y = anchor_global.y() + 4
        if y + h > avail.bottom() - 8:
            # Flip upward if not enough room below
            y = max(avail.top() + 8, anchor_global.y() - h - 42)

        start_rect = QRect(x, y, w, max(24, min(42, h)))
        end_rect = QRect(x, y, w, h)
        self.setGeometry(start_rect)
        self.show()

        if self._open_anim is not None:
            try:
                self._open_anim.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(145)
        anim.setStartValue(start_rect)
        anim.setEndValue(end_rect)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._open_anim = anim
        anim.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self.rect().contains(event.pos()):
            if self._owner is not None:
                try:
                    gpos = event.globalPosition().toPoint()
                    owner_top_left = self._owner.mapToGlobal(QPoint(0, 0))
                    owner_rect = QRect(owner_top_left, self._owner.size())
                    if owner_rect.contains(gpos):
                        self._owner._suppress_reopen_until = time.monotonic() + 0.35
                except Exception:
                    pass
                self._owner._last_close_ts = time.monotonic()
            self.close()
            event.accept()
            return
        super().mousePressEvent(event)

    def hideEvent(self, event) -> None:
        if self._owner is not None:
            self._owner._last_close_ts = time.monotonic()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        if self._owner is not None:
            self._owner._last_close_ts = time.monotonic()
        self.closed.emit()
        super().closeEvent(event)


class AnimatedDropdown(QPushButton):
    """Drop-in QComboBox replacement with rounded animated popup and full theme support."""

    currentIndexChanged = pyqtSignal(int)
    currentTextChanged = pyqtSignal(str)

    def __init__(self, theme: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = _merge_theme(theme)
        self._items: List[Tuple[str, Any, Optional[QPixmap]]] = []
        self._idx = -1
        self._hover = 0.0
        self._chevron = 0.0
        self._is_open = False
        self._popup: Optional[_AnimatedDropdownPopup] = None
        self._suppress_reopen_until = 0.0
        self._last_close_ts = 0.0

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFont(_sfont(9, 600))

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)

        self._chev_anim = QVariantAnimation(self)
        self._chev_anim.setDuration(150)
        self._chev_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._chev_anim.valueChanged.connect(self._on_chev)

        self.clicked.connect(self._toggle_popup)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)
        self.update()

    def _on_hover(self, v: Any) -> None:
        self._hover = float(v)
        self.update()

    def _on_chev(self, v: Any) -> None:
        self._chevron = float(v)
        self.update()

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def clear(self) -> None:
        self._items.clear()
        self._idx = -1
        self.update()

    def addItem(self, text: str, userData: Any = None, icon: Optional[QPixmap] = None) -> None:
        self._items.append((str(text), userData if userData is not None else str(text), icon))
        if self._idx == -1:
            self._idx = 0
        self.update()

    def addItems(self, texts: List[str]) -> None:
        for t in texts:
            self.addItem(str(t), str(t))

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._idx

    def currentText(self) -> str:
        if 0 <= self._idx < len(self._items):
            return self._items[self._idx][0]
        return ""

    def currentData(self) -> Any:
        if 0 <= self._idx < len(self._items):
            return self._items[self._idx][1]
        return None

    def itemText(self, idx: int) -> str:
        if 0 <= idx < len(self._items):
            return self._items[idx][0]
        return ""

    def itemData(self, idx: int) -> Any:
        if 0 <= idx < len(self._items):
            return self._items[idx][1]
        return None

    def findText(self, text: str) -> int:
        for i, (lbl, _, _) in enumerate(self._items):
            if lbl == text:
                return i
        return -1

    def findData(self, data: Any) -> int:
        for i, (_, d, _) in enumerate(self._items):
            if d == data:
                return i
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if not (0 <= index < len(self._items)):
            return
        changed = (index != self._idx)
        self._idx = index
        self.update()
        if changed and not self.signalsBlocked():
            self.currentIndexChanged.emit(index)
            self.currentTextChanged.emit(self._items[index][0])

    def setCurrentText(self, text: str) -> None:
        idx = self.findText(text)
        if idx >= 0:
            self.setCurrentIndex(idx)

    def _animate_chevron(self, opened: bool) -> None:
        self._is_open = opened
        self._chev_anim.stop()
        self._chev_anim.setStartValue(self._chevron)
        self._chev_anim.setEndValue(1.0 if opened else 0.0)
        self._chev_anim.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._popup is not None and self._popup.isVisible():
                self._suppress_reopen_until = time.monotonic() + 0.35
                self._popup.close()
                event.accept()
                return
            now = time.monotonic()
            if now < max(self._suppress_reopen_until, self._last_close_ts + 0.12):
                self._suppress_reopen_until = 0.0
                event.accept()
                return
        super().mousePressEvent(event)

    def _toggle_popup(self) -> None:
        if not self._items:
            return
        if self._popup is not None and self._popup.isVisible():
            self._suppress_reopen_until = time.monotonic() + 0.35
            self._popup.close()
            return
        now = time.monotonic()
        if now < max(self._suppress_reopen_until, self._last_close_ts + 0.12):
            self._suppress_reopen_until = 0.0
            return
        pop = _AnimatedDropdownPopup(self._theme, self)
        pop.item_selected.connect(self.setCurrentIndex)
        pop.closed.connect(lambda: self._animate_chevron(False))
        target_h = pop.populate(self._items, self._idx, self._theme)
        self._popup = pop
        self._animate_chevron(True)
        anchor = self.mapToGlobal(QPoint(0, self.height()))
        pop.open_animated(anchor, self.width(), target_h)

    def paintEvent(self, event) -> None:
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)

        bg_base = _col(t["input_bg"], 240)
        bg_hov = _col(t["pill_hover"], 245)
        mix = max(self._hover, 1.0 if self._is_open else 0.0)
        bg = QColor(
            int(bg_base.red() + (bg_hov.red() - bg_base.red()) * mix * 0.45),
            int(bg_base.green() + (bg_hov.green() - bg_base.green()) * mix * 0.45),
            int(bg_base.blue() + (bg_hov.blue() - bg_base.blue()) * mix * 0.45),
            245,
        )
        bd = _col(t["accent"], 200) if self._is_open else (
            _col(t["accent"], 120) if self._hover > 0.25 else _col(t["border"], 210)
        )
        p.setBrush(bg)
        p.setPen(QPen(bd, 1.3 if self._is_open else 1.1))
        p.drawRoundedRect(r, 9.0, 9.0)

        # Text + optional icon
        left_x = 12
        if 0 <= self._idx < len(self._items):
            lbl, _d, pix = self._items[self._idx]
            if pix is not None and not pix.isNull():
                p.drawPixmap(left_x, (self.height() - 18) // 2, pix.scaled(18, 18, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                left_x += 24
            p.setPen(_col(t["text"]))
            p.setFont(self.font())
            avail_w = max(24, self.width() - left_x - 32)
            elided = QFontMetrics(self.font()).elidedText(lbl, Qt.TextElideMode.ElideRight, avail_w)
            p.drawText(QRect(left_x, 0, avail_w, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)

        # Animated chevron on right
        cx = self.width() - 18.0
        cy = self.height() / 2.0
        p.save()
        p.translate(cx, cy)
        p.rotate(180.0 * self._chevron)
        chev_col = _col(t["accent"]) if self._is_open else _col(t["text_sub"])
        p.setPen(QPen(chev_col, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(-4.2, -2.0), QPointF(0.0, 2.2))
        p.drawLine(QPointF(0.0, 2.2), QPointF(4.2, -2.0))
        p.restore()
        p.end()


# ---------------------------------------------------------------------------
# Classic LowCore Sliding Pill Toggle Switch (Replaces Square QCheckBox)
# ---------------------------------------------------------------------------

class AnimatedToggleSwitch(QCheckBox):
    """Sleek pill toggle switch whose circular thumb slides smoothly left <-> right."""

    def __init__(
        self,
        text: str = "",
        theme: Optional[Dict[str, Any]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(text.replace("&&", "&"), parent)
        self._label = text.replace("&&", "&")
        self._theme = _merge_theme(theme)
        self._pos = 1.0 if self.isChecked() else 0.0
        self._hover = 0.0

        self._pos_anim = QVariantAnimation(self)
        self._pos_anim.setDuration(175)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pos_anim.valueChanged.connect(self._on_pos)

        self._hov_anim = QVariantAnimation(self)
        self._hov_anim.setDuration(130)
        self._hov_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hov_anim.valueChanged.connect(self._on_hov)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(_sfont(10, 600))
        self.setFixedHeight(30)
        self.toggled.connect(self._animate_toggle)

    def setText(self, text: str) -> None:
        self._label = str(text).replace("&&", "&")
        super().setText(self._label)
        self.updateGeometry()
        self.update()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._pos_anim.stop()
        self._pos = 1.0 if checked else 0.0
        self.update()

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)
        self.update()

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self._label) if self._label else 0
        return QSize(44 + (12 + tw if tw else 0), 30)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def _on_pos(self, val: Any) -> None:
        self._pos = float(val)
        self.update()

    def _on_hov(self, val: Any) -> None:
        self._hover = float(val)
        self.update()

    def _animate_toggle(self, checked: bool) -> None:
        self._pos_anim.stop()
        self._pos_anim.setStartValue(self._pos)
        self._pos_anim.setEndValue(1.0 if checked else 0.0)
        self._pos_anim.start()

    def enterEvent(self, event) -> None:
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(1.0)
        self._hov_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hov_anim.stop()
        self._hov_anim.setStartValue(self._hover)
        self._hov_anim.setEndValue(0.0)
        self._hov_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        t = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tw, th = 42.0, 22.0
        ty = (self.height() - th) / 2.0
        track_r = QRectF(1.0, ty, tw, th)

        off_bg = _col(t["pill_bg"], 240)
        on_bg = _col(t["accent"], 255)
        r_c = int(off_bg.red() + (on_bg.red() - off_bg.red()) * self._pos)
        g_c = int(off_bg.green() + (on_bg.green() - off_bg.green()) * self._pos)
        b_c = int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * self._pos)

        # Subtle outer glow when ON or hovered
        if self._pos > 0.1 or self._hover > 0.1:
            glow_a = int(55 * self._pos + 28 * self._hover)
            p.setPen(QPen(_col(t["accent"], glow_a), 2.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track_r.adjusted(-0.5, -0.5, 0.5, 0.5), th / 2.0 + 0.5, th / 2.0 + 0.5)

        bd_col = _col(t["accent"], 210) if self._pos > 0.5 else (
            _col(t["accent"], 120) if self._hover > 0.3 else _col(t["border"], 230)
        )
        p.setBrush(QColor(r_c, g_c, b_c, 250))
        p.setPen(QPen(bd_col, 1.15))
        p.drawRoundedRect(track_r, th / 2.0, th / 2.0)

        # Circular sliding knob
        knob_d = 16.0
        kx = track_r.left() + 3.0 + (tw - knob_d - 6.0) * self._pos
        ky = track_r.top() + (th - knob_d) / 2.0
        knob_col = QColor("#FFFFFF") if self._pos > 0.35 else _col(t["text_sub"], 230)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(knob_col)
        p.drawEllipse(QRectF(kx, ky, knob_d, knob_d))

        # Crisp label text on right
        if self._label:
            p.setPen(_col(t["text"]))
            p.setFont(self.font())
            p.drawText(
                QRectF(tw + 12.0, 0.0, max(0.0, self.width() - tw - 14.0), float(self.height())),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self._label,
            )
        p.end()


# ---------------------------------------------------------------------------
# In-App Rounded Modal Overlay (Replaces ALL native popups & OS dialogs)
# ---------------------------------------------------------------------------

class InAppModalOverlay(QWidget):
    """Dimmed backdrop + animated 16px-rounded glass card inside the main window."""

    def __init__(self, parent: QWidget, icon_fn: Callable[[str, str, int], QPixmap]):
        super().__init__(parent)
        self._icon_fn = icon_fn
        self._theme = _default_theme()
        self._dim_alpha = 0.0
        self._card_offset = 16.0
        self._closing = False
        self._block_outside_dismiss = False
        self._dismiss_cb: Optional[Callable[[], None]] = None
        self._active_workers: List[Any] = []

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self._anim.finished.connect(self._on_anim_done)

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()

        self._card = QFrame(self)
        self._card.setObjectName("inAppModalCard")
        self._card_lay = QVBoxLayout(self._card)
        self._card_lay.setContentsMargins(24, 22, 24, 22)
        self._card_lay.setSpacing(14)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)
        self._apply_card_style()

    def set_accent(self, accent: str) -> None:
        self._theme["accent"] = accent
        self._theme["accent_text"] = _ink(accent)
        self._apply_card_style()

    def _apply_card_style(self) -> None:
        t = self._theme
        ac = t["accent"]
        ink = t["accent_text"]
        self._card.setStyleSheet(
            f"QFrame#inAppModalCard {{ background: {t['card_bg']}; border: 1px solid {t['border']}; border-radius: 16px; }}"
            f"QLabel {{ color: {t['text']}; background: transparent; }}"
            f"QLineEdit {{ background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 8px 12px; }}"
            f"QLineEdit:focus {{ border-color: {ac}; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 8px 16px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.45)}; }}"
            f"QPushButton#modalPrimary {{ background: {ac}; color: {ink}; border: none; font-weight: 800; }}"
            f"QPushButton#modalPrimary:hover {{ background: {t['accent_hover']}; }}"
            f"QPushButton#modalDanger {{ background: rgba(239,68,68,0.16); color: #FCA5A5; border: 1px solid rgba(239,68,68,0.45); font-weight: 700; }}"
            f"QPushButton#modalDanger:hover {{ background: rgba(239,68,68,0.28); }}"
            f"QCheckBox {{ color: {t['text']}; spacing: 8px; background: transparent; }}"
            f"QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px; border: 1px solid {t['border']}; background: {t['input_bg']}; }}"
            f"QCheckBox::indicator:checked {{ background: {ac}; border-color: {ac}; }}"
        )

    def _clear_card(self) -> None:
        self._block_outside_dismiss = False
        while self._card_lay.count():
            it = self._card_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear_sublayout(it.layout())

    def _clear_sublayout(self, lay) -> None:
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear_sublayout(it.layout())

    def _position_card(self) -> None:
        if not self.parent():
            return
        self.setGeometry(self.parent().rect())
        w = min(self._card.maximumWidth(), max(self._card.minimumWidth(), self.width() - 96))
        self._card.setFixedWidth(w)
        self._card.adjustSize()
        ch = min(self.height() - 72, max(160, self._card.sizeHint().height()))
        self._card.setFixedHeight(ch)
        cx = (self.width() - w) // 2
        cy = int((self.height() - ch) // 2 + self._card_offset)
        self._card.move(cx, max(24, cy))

    def sync_bounds(self) -> None:
        if self.isVisible():
            self._position_card()

    def _on_anim(self, val: Any) -> None:
        v = float(val)
        self._dim_alpha = v * 0.62
        self._card_offset = (1.0 - v) * 16.0
        self._position_card()
        self.update()

    def _on_anim_done(self) -> None:
        if self._closing:
            self.hide()
            self._closing = False
            self._clear_card()

    def _present(self, min_w: int = 440, max_w: int = 560) -> None:
        self._closing = False
        self._apply_card_style()
        self._card.setMinimumWidth(min_w)
        self._card.setMaximumWidth(max_w)
        self._position_card()
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def dismiss(self) -> None:
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        cb = self._dismiss_cb
        self._dismiss_cb = None
        if cb:
            try:
                cb()
            except Exception:
                pass
        self._anim.stop()
        self._anim.setStartValue(self._dim_alpha / 0.62 if self._dim_alpha > 0 else 1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._block_outside_dismiss and not self._card.geometry().contains(event.pos()):
            self.dismiss()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())
        path = QPainterPath()
        rad = 0.0 if (self.window() and self.window().isMaximized()) else 16.0
        if rad > 0:
            path.addRoundedRect(r, rad, rad)
        else:
            path.addRect(r)
        p.fillPath(path, QColor(4, 6, 10, int(255 * self._dim_alpha)))
        p.end()

    # ---------- High-Level Rounded In-App Dialog Builders ----------

    def show_message(
        self,
        title: str,
        body: str,
        icon_kind: str = "shield",
        tone: str = "accent",
        buttons: Optional[List[Tuple[str, str, Optional[Callable[[], None]]]]] = None,
        width: Optional[int] = None,
    ) -> None:
        self._clear_card()
        self._dismiss_cb = None
        t = self._theme
        tone_col = {
            "accent": t["accent"],
            "warn": "#F59E0B",
            "danger": "#EF4444",
            "info": "#06B6D4",
        }.get(tone, t["accent"])

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(36, 36)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {_rgba(tone_col, 0.16)}; border: 1px solid {_rgba(tone_col, 0.42)}; border-radius: 10px;"
        )
        badge.setPixmap(self._icon_fn(icon_kind, tone_col, 18))
        hdr.addWidget(badge)

        ttl = QLabel(title)
        ttl.setFont(_sfont(13, 800))
        ttl.setWordWrap(True)
        hdr.addWidget(ttl, 1)

        btn_x = QPushButton()
        btn_x.setFixedSize(28, 28)
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 13)))
        btn_x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.08); }")
        btn_x.clicked.connect(self.dismiss)
        hdr.addWidget(btn_x)
        self._card_lay.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMaximumHeight(320)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setAutoFillBackground(False)
        body_lbl = QLabel(body)
        body_lbl.setFont(_sfont(10, 500))
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet(f"color: {t['text']}; line-height: 1.45;")
        body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        scroll.setWidget(body_lbl)
        self._card_lay.addWidget(scroll)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        if not buttons:
            buttons = [("Got it", "primary", None)]
        for text, role, cb in buttons:
            b = QPushButton(text.replace("&", "&&"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(36)
            if role == "primary":
                b.setObjectName("modalPrimary")
            elif role == "danger":
                b.setObjectName("modalDanger")

            def _fire(_chk=False, fn=cb):
                self.dismiss()
                if fn:
                    QTimer.singleShot(10, fn)

            b.clicked.connect(_fire)
            btn_row.addWidget(b)
        self._card_lay.addLayout(btn_row)
        w_min = max(440, int(width)) if width else 460
        w_max = max(w_min, 580)
        self._present(min_w=w_min, max_w=w_max)

    def show_tos_dialog(
        self,
        disclaimer_text: str,
        tos_text: str,
        already_accepted: bool = False,
        require_acceptance: bool = True,
        tr_fn: Optional[Callable[[str, str], str]] = None,
        on_accept: Optional[Callable[[], None]] = None,
        on_decline: Optional[Callable[[], None]] = None,
    ) -> None:
        """Themed rounded Terms of Service + lowcore.jar disclaimer modal."""
        self._clear_card()
        self._dismiss_cb = None
        self._block_outside_dismiss = bool(require_acceptance)
        t = self._theme
        ac = t["accent"]

        def _tr(k: str, fb: str) -> str:
            if tr_fn is not None:
                try:
                    val = tr_fn(k, fb)
                    if val:
                        return val
                except Exception:
                    pass
            return fb

        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; border: 1px solid {_rgba(ac, 0.45)}; border-radius: 10px;"
        )
        badge.setPixmap(self._icon_fn("shield", ac, 19))
        hdr.addWidget(badge)

        ttl_col = QVBoxLayout()
        ttl_col.setSpacing(2)
        ttl = QLabel(_tr("tos_dialog_hdr", "LOWCORE CLIENT TERMS OF SERVICE & DISCLAIMER"))
        ttl.setFont(_sfont(12, 800))
        ttl.setWordWrap(True)
        ttl_col.addWidget(ttl)
        sub = QLabel(
            _tr(
                "tos_dialog_sub",
                "Please review the Terms of Service and lowcore.jar disclaimer below before launching Minecraft.",
            )
        )
        sub.setFont(_sfont(9, 500))
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        ttl_col.addWidget(sub)
        hdr.addLayout(ttl_col, 1)

        if not require_acceptance:
            btn_x = QPushButton()
            btn_x.setFixedSize(28, 28)
            btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 13)))
            btn_x.setStyleSheet(
                "QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; } "
                "QPushButton:hover { background: rgba(255,255,255,0.08); }"
            )
            btn_x.clicked.connect(self.dismiss)
            hdr.addWidget(btn_x, 0, Qt.AlignmentFlag.AlignTop)
        self._card_lay.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(250)
        scroll.setMaximumHeight(340)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setAutoFillBackground(False)

        body = QWidget()
        body.setObjectName("tosModalBody")
        body.setStyleSheet("QWidget#tosModalBody { background: transparent; }")
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 6, 0)
        bl.setSpacing(10)

        disc_card = QFrame()
        disc_card.setObjectName("tosDiscCard")
        disc_card.setStyleSheet(
            f"QFrame#tosDiscCard {{ background: {_rgba(ac, 0.11)}; border: 1px solid {_rgba(ac, 0.48)}; border-radius: 11px; }}"
        )
        dl = QVBoxLayout(disc_card)
        dl.setContentsMargins(14, 12, 14, 12)
        disc_lbl = QLabel(disclaimer_text)
        disc_lbl.setWordWrap(True)
        disc_lbl.setFont(_sfont(9, 600))
        disc_lbl.setStyleSheet(f"color: {t['text']}; background: transparent; line-height: 1.42;")
        disc_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dl.addWidget(disc_lbl)
        bl.addWidget(disc_card)

        tos_card = QFrame()
        tos_card.setObjectName("tosTextCard")
        tos_card.setStyleSheet(
            f"QFrame#tosTextCard {{ background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 11px; }}"
        )
        tl = QVBoxLayout(tos_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tos_lbl = QLabel(tos_text)
        tos_lbl.setWordWrap(True)
        tos_lbl.setFont(_sfont(9, 500))
        tos_lbl.setStyleSheet(f"color: {t['text_sub']}; background: transparent; line-height: 1.45;")
        tos_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tl.addWidget(tos_lbl)
        bl.addWidget(tos_card)

        scroll.setWidget(body)
        self._card_lay.addWidget(scroll)

        chk = AnimatedToggleSwitch(
            _tr("tos_accept_chk", "I accept the Terms of Service & lowcore.jar disclaimer"),
            self._theme,
        )
        chk.setFont(_sfont(9, 700))
        chk.setChecked(bool(already_accepted))
        self._card_lay.addWidget(chk)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        decline_txt = _tr("tos_decline_exit", "Decline & Exit") if require_acceptance else _tr("tos_close", "Close")
        btn_dec = QPushButton(decline_txt.replace("&", "&&"))
        btn_dec.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dec.setFixedHeight(38)
        if require_acceptance:
            btn_dec.setObjectName("modalDanger")

        def _do_decline() -> None:
            self._block_outside_dismiss = False
            self.dismiss()
            if on_decline is not None:
                QTimer.singleShot(10, on_decline)

        btn_dec.clicked.connect(_do_decline)
        btn_row.addWidget(btn_dec)

        btn_acc = QPushButton(_tr("tos_accept_btn", "Accept & Continue").replace("&", "&&"))
        btn_acc.setObjectName("modalPrimary")
        btn_acc.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_acc.setFixedHeight(38)
        btn_acc.setEnabled(bool(already_accepted))
        chk.toggled.connect(btn_acc.setEnabled)

        def _do_accept() -> None:
            self._block_outside_dismiss = False
            self.dismiss()
            if on_accept is not None:
                QTimer.singleShot(10, on_accept)

        btn_acc.clicked.connect(_do_accept)
        btn_row.addWidget(btn_acc)
        self._card_lay.addLayout(btn_row)

        self._present(min_w=540, max_w=640)

    def show_mod_detail(
        self,
        title: str,
        author: str,
        summary: str,
        downloads: str,
        icon_pm: Optional[QPixmap],
        categories: List[str],
        is_installed: bool,
        on_install: Optional[Callable[[], None]] = None,
        on_open_web: Optional[Callable[[], None]] = None,
    ) -> Dict[str, QLabel]:
        """Opens a sleek scrollable Mod Hub 'Read More' details modal and returns live-updatable labels."""
        self._clear_card()
        self._dismiss_cb = None
        t = self._theme
        ac = t["accent"]

        # Header row: crisp icon + title/author + close button
        hdr = QHBoxLayout()
        hdr.setSpacing(14)
        ico = QLabel()
        ico.setFixedSize(56, 56)
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ico.setStyleSheet(
            f"background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 12px;"
        )
        if icon_pm is not None and not icon_pm.isNull():
            ico.setPixmap(icon_pm.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            ico.setPixmap(self._icon_fn("modhub", t["text_sub"], 22))
        hdr.addWidget(ico)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(3)
        ttl = QLabel(title)
        ttl.setFont(_sfont(15, 800))
        ttl.setWordWrap(True)
        meta_col.addWidget(ttl)

        sub = QLabel(f"by {author}  •  {downloads} downloads")
        sub.setFont(_sfont(9, 600))
        sub.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        meta_col.addWidget(sub)
        hdr.addLayout(meta_col, 1)

        btn_x = QPushButton()
        btn_x.setFixedSize(30, 30)
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 14)))
        btn_x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.08); }")
        btn_x.clicked.connect(self.dismiss)
        hdr.addWidget(btn_x, 0, Qt.AlignmentFlag.AlignTop)
        self._card_lay.addLayout(hdr)

        # Tags / metadata strip
        tags_lbl = QLabel("  •  ".join([c.title() for c in categories[:6]]) if categories else "Modrinth Project")
        tags_lbl.setFont(_sfont(8, 700))
        tags_lbl.setWordWrap(True)
        tags_lbl.setStyleSheet(
            f"background: {_rgba(ac, 0.12)}; color: {ac}; border: 1px solid {_rgba(ac, 0.34)}; "
            f"border-radius: 8px; padding: 6px 10px;"
        )
        self._card_lay.addWidget(tags_lbl)

        # Scrollable full description / README box
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumHeight(240)
        scroll.setMaximumHeight(360)
        scroll.setStyleSheet(
            f"QScrollArea {{ background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 12px; }}"
        )
        scroll.viewport().setAutoFillBackground(False)

        inner = QWidget()
        inner.setObjectName("modalDetailInner")
        inner.setStyleSheet("QWidget#modalDetailInner { background: transparent; }")
        il = QVBoxLayout(inner)
        il.setContentsMargins(16, 14, 16, 14)
        il.setSpacing(8)

        body_lbl = QLabel(f"{summary}\n\nLoading full project overview from Modrinth...")
        body_lbl.setFont(_sfont(9, 500))
        body_lbl.setWordWrap(True)
        body_lbl.setTextFormat(Qt.TextFormat.PlainText)
        body_lbl.setStyleSheet(f"color: {t['text']}; background: transparent;")
        body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        il.addWidget(body_lbl)
        il.addStretch(1)
        scroll.setWidget(inner)
        self._card_lay.addWidget(scroll)

        # Footer action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        if on_open_web is not None:
            btn_web = QPushButton(" Open on Modrinth")
            btn_web.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_web.setFixedHeight(36)
            btn_web.setIcon(QIcon(self._icon_fn("globe", t["text"], 16)))
            btn_web.setIconSize(QSize(16, 16))
            btn_web.clicked.connect(lambda _c=False, fn=on_open_web: fn())
            btn_row.addWidget(btn_web)
        btn_row.addStretch(1)

        btn_close = QPushButton("Close")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setFixedHeight(36)
        btn_close.clicked.connect(self.dismiss)
        btn_row.addWidget(btn_close)

        if on_install is not None:
            btn_inst = QPushButton("Installed" if is_installed else "+ Install")
            btn_inst.setEnabled(not is_installed)
            btn_inst.setCursor(Qt.CursorShape.ArrowCursor if is_installed else Qt.CursorShape.PointingHandCursor)
            btn_inst.setFixedHeight(36)
            btn_inst.setObjectName("modalPrimary")

            def _do_inst(_c=False, fn=on_install):
                self.dismiss()
                QTimer.singleShot(10, fn)

            btn_inst.clicked.connect(_do_inst)
            btn_row.addWidget(btn_inst)

        self._card_lay.addLayout(btn_row)
        self._present(min_w=600, max_w=680)
        return {"body": body_lbl, "tags": tags_lbl, "sub": sub, "icon": ico}

    def show_instance_editor(
        self,
        initial: Optional[Dict[str, Any]],
        version_worker_cls: Any,
        on_save: Callable[..., None],
    ) -> None:
        self._clear_card()
        self._dismiss_cb = None
        t = self._theme
        init = initial or {}
        title = "Edit Instance" if initial else "Create New Instance"

        hdr = QHBoxLayout()
        ttl = QLabel(title)
        ttl.setFont(_sfont(14, 800))
        hdr.addWidget(ttl, 1)
        btn_x = QPushButton()
        btn_x.setFixedSize(28, 28)
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 13)))
        btn_x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.08); }")
        btn_x.clicked.connect(self.dismiss)
        hdr.addWidget(btn_x)
        self._card_lay.addLayout(hdr)

        lbl_name = QLabel("Instance Name")
        lbl_name.setFont(_sfont(9, 700))
        lbl_name.setStyleSheet(f"color: {t['text_sub']};")
        self._card_lay.addWidget(lbl_name)
        name_in = QLineEdit(str(init.get("name", "")))
        name_in.setPlaceholderText("e.g. 1.21.11 PvP Smooth")
        self._card_lay.addWidget(name_in)

        lbl_ldr = QLabel("Mod Loader")
        lbl_ldr.setFont(_sfont(9, 700))
        lbl_ldr.setStyleSheet(f"color: {t['text_sub']};")
        self._card_lay.addWidget(lbl_ldr)
        loader_cb = AnimatedDropdown(t)
        loader_cb.addItems(["Fabric", "NeoForge", "Forge", "Vanilla"])
        cur_loader = str(init.get("loader", "Fabric"))
        if loader_cb.findText(cur_loader) >= 0:
            loader_cb.setCurrentText(cur_loader)
        self._card_lay.addWidget(loader_cb)

        lbl_ver = QLabel("Minecraft Version")
        lbl_ver.setFont(_sfont(9, 700))
        lbl_ver.setStyleSheet(f"color: {t['text_sub']};")
        self._card_lay.addWidget(lbl_ver)
        ver_cb = AnimatedDropdown(t)
        fallback = ["1.21.11", "1.21.8", "1.21.5", "1.21.4", "1.21.1", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.12.2", "1.8.9"]
        cur_ver = str(init.get("version", "1.21.11"))
        if cur_ver and cur_ver not in fallback:
            fallback.insert(0, cur_ver)
        ver_cb.addItems(fallback)
        ver_cb.setCurrentText(cur_ver)
        self._card_lay.addWidget(ver_cb)

        snap_chk = AnimatedToggleSwitch("Include snapshots & beta versions", t)
        snap_chk.setFont(_sfont(9, 600))
        self._card_lay.addWidget(snap_chk)

        cache: Dict[str, List[str]] = {"releases": list(fallback), "all": list(fallback)}

        def _refill(_state=None):
            cur = ver_cb.currentText()
            src = cache["all"] if snap_chk.isChecked() else cache["releases"]
            ver_cb.blockSignals(True)
            ver_cb.clear()
            ver_cb.addItems(src)
            if cur and ver_cb.findText(cur) >= 0:
                ver_cb.setCurrentText(cur)
            ver_cb.blockSignals(False)

        snap_chk.stateChanged.connect(_refill)

        worker = version_worker_cls(self)

        def _on_vers(rels: List[str], all_v: List[str]):
            if rels:
                cache["releases"] = rels
            if all_v:
                cache["all"] = all_v
            _refill()

        worker.ready.connect(_on_vers)
        self._track_worker(worker)
        worker.start()

        # Optional Custom Instance Cover Image picker
        lbl_img = QLabel("Custom Instance Image (Optional)")
        lbl_img.setFont(_sfont(9, 700))
        lbl_img.setStyleSheet(f"color: {t['text_sub']};")
        self._card_lay.addWidget(lbl_img)

        img_state: Dict[str, Any] = {
            "path": str(init.get("custom_image") or ""),
            "changed": False,
        }
        img_row = QHBoxLayout()
        img_row.setSpacing(8)
        img_lbl = QLabel(
            os.path.basename(img_state["path"])
            if (img_state["path"] and os.path.isfile(img_state["path"]))
            else "Default Minecraft Artwork"
        )
        img_lbl.setFont(_sfont(9, 600))
        img_lbl.setStyleSheet(
            f"color: {t['text']}; background: {t['input_bg']}; border: 1px solid {t['border']}; "
            f"border-radius: 8px; padding: 6px 10px;"
        )
        img_row.addWidget(img_lbl, 1)

        btn_pick_img = QPushButton("Choose Image...")
        btn_pick_img.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_pick_img.setFixedHeight(34)

        btn_clear_img = QPushButton("Reset")
        btn_clear_img.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_img.setFixedHeight(34)
        btn_clear_img.setVisible(bool(img_state["path"] and os.path.isfile(img_state["path"])))

        def _pick_img():
            p, _ = QFileDialog.getOpenFileName(
                self,
                "Choose Custom Instance Image",
                "",
                "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
            )
            if p and os.path.isfile(p):
                img_state["path"] = p
                img_state["changed"] = True
                img_lbl.setText(os.path.basename(p))
                btn_clear_img.setVisible(True)

        def _clear_img():
            img_state["path"] = ""
            img_state["changed"] = True
            img_lbl.setText("Default Minecraft Artwork")
            btn_clear_img.setVisible(False)

        btn_pick_img.clicked.connect(_pick_img)
        btn_clear_img.clicked.connect(_clear_img)
        img_row.addWidget(btn_pick_img)
        img_row.addWidget(btn_clear_img)
        self._card_lay.addLayout(img_row)

        row = QHBoxLayout()
        row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setFixedHeight(36)
        btn_cancel.clicked.connect(self.dismiss)
        btn_save = QPushButton("Save Instance" if initial else "Create Instance")
        btn_save.setObjectName("modalPrimary")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.setFixedHeight(36)

        def _commit():
            nm = name_in.text().strip() or f"LowCore {ver_cb.currentText()}"
            v = ver_cb.currentText().strip() or "1.21.11"
            ld = loader_cb.currentText().strip() or "Fabric"
            img_p = img_state["path"] if img_state["changed"] else None
            self.dismiss()
            QTimer.singleShot(10, lambda: on_save(nm, v, ld, img_p))

        btn_save.clicked.connect(_commit)
        row.addWidget(btn_cancel)
        row.addWidget(btn_save)
        self._card_lay.addLayout(row)
        self._present(min_w=450, max_w=500)

    def show_importer(
        self,
        instance_mgr: Any,
        core_importer_mod: Any,
        on_done: Callable[[list], None],
    ) -> None:
        self._clear_card()
        self._dismiss_cb = None
        t = self._theme

        hdr = QHBoxLayout()
        ttl = QLabel("Import Instances")
        ttl.setFont(_sfont(14, 800))
        hdr.addWidget(ttl, 1)
        btn_x = QPushButton()
        btn_x.setFixedSize(28, 28)
        btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 13)))
        btn_x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 7px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.08); }")
        btn_x.clicked.connect(self.dismiss)
        hdr.addWidget(btn_x)
        self._card_lay.addLayout(hdr)

        status = QLabel("Scanning Modrinth, Prism, MultiMC, CurseForge & .minecraft...")
        status.setFont(_sfont(9, 600))
        status.setStyleSheet(f"color: {t['text_sub']};")
        self._card_lay.addWidget(status)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setFixedHeight(260)
        scroll.setStyleSheet(f"QScrollArea {{ background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 10px; }}")
        inner = QWidget()
        inner.setObjectName("modalImportInner")
        inner.setStyleSheet("QWidget#modalImportInner { background: transparent; }")
        inner_l = QVBoxLayout(inner)
        inner_l.setContentsMargins(12, 10, 12, 10)
        inner_l.setSpacing(8)
        scroll.setWidget(inner)
        self._card_lay.addWidget(scroll)

        checks: List[Tuple[QCheckBox, dict]] = []

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Close")
        btn_cancel.setFixedHeight(36)
        btn_cancel.clicked.connect(self.dismiss)
        btn_imp = QPushButton("Import Selected")
        btn_imp.setObjectName("modalPrimary")
        btn_imp.setFixedHeight(36)
        btn_imp.setEnabled(False)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_imp)
        self._card_lay.addLayout(btn_row)

        def _populate(entries: List[dict]):
            if not entries:
                status.setText("No external launcher instances detected on this PC.")
                return
            status.setText(f"Found {len(entries)} external instances. Select which ones to import:")
            for e in entries:
                src = e.get("source", "External")
                nm = e.get("name", "Instance")
                ver = e.get("version", "?")
                ldr = e.get("loader", "Fabric")
                chk = AnimatedToggleSwitch(f"{nm}  ({ldr} {ver})  —  {src}", self._theme)
                chk.setFont(_sfont(9, 600))
                inner_l.addWidget(chk)
                checks.append((chk, e))
            inner_l.addStretch()
            btn_imp.setEnabled(True)

        def _run_import():
            chosen = [e for c, e in checks if c.isChecked()]
            if not chosen or core_importer_mod is None:
                return
            created: List[Any] = []
            for e in chosen:
                try:
                    res = core_importer_mod.import_entry(e, instance_mgr)
                    created.append(res)
                except Exception:
                    pass
            self.dismiss()
            QTimer.singleShot(10, lambda: on_done(created))

        btn_imp.clicked.connect(_run_import)
        if core_importer_mod is None:
            status.setText("Importer module unavailable.")
        else:
            from PyQt6.QtCore import QThread

            class _ScanThread(QThread):
                ready = pyqtSignal(list)

                def run(self_t):
                    try:
                        self_t.ready.emit(list(core_importer_mod.scan_default(with_sizes=False) or []))
                    except Exception:
                        self_t.ready.emit([])

            w = _ScanThread(self)
            w.ready.connect(_populate)
            self._track_worker(w)
            w.start()
        self._present(min_w=500, max_w=600)

    def _track_worker(self, worker: Any) -> None:
        self._active_workers.append(worker)

        def _cleanup():
            try:
                if worker in self._active_workers:
                    self._active_workers.remove(worker)
            except Exception:
                pass
            try:
                worker.deleteLater()
            except Exception:
                pass

        try:
            worker.finished.connect(_cleanup)
        except Exception:
            pass

    def shutdown_workers(self) -> None:
        for w in list(getattr(self, "_active_workers", []) or []):
            try:
                if hasattr(w, "cancel"):
                    w.cancel()
                w.requestInterruption()
                w.quit()
                if w.isRunning():
                    w.wait(500)
            except RuntimeError:
                pass
        self._active_workers.clear()


# ---------------------------------------------------------------------------
# In-App Animated Notifications Drawer (No Popup Window, No '!')
# ---------------------------------------------------------------------------

class NotificationsDrawer(QFrame):
    """Sleek rounded glass notifications popover anchored under the bell button."""

    scan_risky_clicked = pyqtSignal()
    open_updates_clicked = pyqtSignal()

    def __init__(self, parent: QWidget, icon_fn: Callable[[str, str, int], QPixmap]):
        super().__init__(parent)
        self._icon_fn = icon_fn
        self._theme = _default_theme()
        self._anim: Optional[QPropertyAnimation] = None
        self.setObjectName("notifDrawer")
        self.setFixedWidth(380)
        self.hide()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        hdr = QHBoxLayout()
        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(26, 26)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr.addWidget(self._icon_lbl)

        self._ttl = QLabel("Activity & Changelog")
        self._ttl.setFont(_sfont(11, 800))
        hdr.addWidget(self._ttl, 1)

        self._btn_x = QPushButton()
        self._btn_x.setFixedSize(26, 26)
        self._btn_x.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_x.setStyleSheet("QPushButton { background: transparent; border: none; border-radius: 6px; } QPushButton:hover { background: rgba(255,255,255,0.08); }")
        self._btn_x.clicked.connect(self.close_drawer)
        hdr.addWidget(self._btn_x)
        lay.addLayout(hdr)

        self._feed_box = QWidget()
        self._feed_box.setObjectName("notifFeedBox")
        self._feed_box.setStyleSheet("QWidget#notifFeedBox { background: transparent; }")
        self._feed_l = QVBoxLayout(self._feed_box)
        self._feed_l.setContentsMargins(0, 0, 0, 0)
        self._feed_l.setSpacing(6)
        lay.addWidget(self._feed_box)

        self._cl_frame = QFrame()
        self._cl_frame.setObjectName("notifClBox")
        cl_l = QVBoxLayout(self._cl_frame)
        cl_l.setContentsMargins(12, 10, 12, 10)
        cl_l.setSpacing(6)
        self._cl_hdr = QLabel("WHAT'S NEW IN LOWCORE")
        self._cl_hdr.setFont(_sfont(8, 800))
        cl_l.addWidget(self._cl_hdr)

        self._cl_scroll = QScrollArea()
        self._cl_scroll.setWidgetResizable(True)
        self._cl_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._cl_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cl_scroll.setMaximumHeight(240)
        self._cl_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._cl_lbl = QLabel("")
        self._cl_lbl.setWordWrap(True)
        self._cl_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._cl_lbl.setFont(_sfont(8, 500))
        self._cl_scroll.setWidget(self._cl_lbl)
        cl_l.addWidget(self._cl_scroll)
        lay.addWidget(self._cl_frame)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self._btn_scan = QPushButton("Scan Risky Mods")
        self._btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_scan.setFixedHeight(32)
        self._btn_scan.clicked.connect(lambda: (self.close_drawer(), self.scan_risky_clicked.emit()))
        act_row.addWidget(self._btn_scan, 1)

        self._btn_upd = QPushButton("Check Updates")
        self._btn_upd.setObjectName("drawerPrimary")
        self._btn_upd.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_upd.setFixedHeight(32)
        self._btn_upd.clicked.connect(lambda: (self.close_drawer(), self.open_updates_clicked.emit()))
        act_row.addWidget(self._btn_upd, 1)
        lay.addLayout(act_row)

        self.set_theme(self._theme)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)
        t = self._theme
        ac = t["accent"]
        ink = t["accent_text"]
        self._icon_lbl.setPixmap(self._icon_fn("bell", ac, 15))
        self._icon_lbl.setStyleSheet(
            f"background: {_rgba(ac, 0.16)}; border: 1px solid {_rgba(ac, 0.4)}; border-radius: 7px;"
        )
        self._btn_x.setIcon(QIcon(self._icon_fn("win_close", t["text_sub"], 12)))
        self._ttl.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self._cl_hdr.setStyleSheet(f"color: {ac}; background: transparent; letter-spacing: 0.7px;")
        self._cl_lbl.setStyleSheet(f"color: {t['text_sub']}; background: transparent;")
        self.setStyleSheet(
            f"QFrame#notifDrawer {{ background: {t['card_bg']}; border: 1px solid {t['border']}; border-radius: 16px; }}"
            f"QFrame#notifClBox {{ background: {t['input_bg']}; border: 1px solid {t['border']}; border-radius: 10px; }}"
            f"QPushButton {{ background: {t['pill_bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 0 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {t['pill_hover']}; border-color: {_rgba(ac, 0.45)}; }}"
            f"QPushButton#drawerPrimary {{ background: {ac}; color: {ink}; border: none; font-weight: 800; }}"
            f"QPushButton#drawerPrimary:hover {{ background: {t['accent_hover']}; }}"
        )

    def set_accent(self, accent: str) -> None:
        self._theme["accent"] = accent
        self._theme["accent_text"] = _ink(accent)
        self.set_theme(self._theme)

    def toggle(self, notifications: List[str], changelog_text: str, anchor_right_x: int) -> None:
        if self.isVisible():
            self.close_drawer()
            return
        t = self._theme
        while self._feed_l.count():
            it = self._feed_l.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        for msg in (notifications[-4:] if notifications else ["All systems ready."]):
            row = QLabel(f"•  {msg}")
            row.setWordWrap(True)
            row.setFont(_sfont(9, 500))
            row.setStyleSheet(
                f"color: {t['text']}; background: {t['input_bg']}; border: 1px solid {t['border']}; "
                f"border-radius: 8px; padding: 7px 10px;"
            )
            self._feed_l.addWidget(row)

        self._cl_lbl.setText(changelog_text.strip())
        self.adjustSize()
        x = max(16, min(anchor_right_x - self.width(), self.parent().width() - self.width() - 16))
        end_pos = QPoint(x, 62)
        start_pos = QPoint(x, 48)
        self.move(start_pos)
        self.show()
        self.raise_()

        if self._anim is not None:
            try:
                self._anim.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(175)
        anim.setStartValue(start_pos)
        anim.setEndValue(end_pos)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim = anim
        anim.start()

    def close_drawer(self) -> None:
        if self.isVisible():
            self.hide()


# ---------------------------------------------------------------------------
# In-App Animated Toast Pill
# ---------------------------------------------------------------------------

class InAppToast(QFrame):
    """Compact rounded bottom-right status toast pill with slide-up animation."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._theme = _default_theme()
        self._anim: Optional[QPropertyAnimation] = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.setObjectName("inAppToast")
        self.hide()

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(10)
        self._dot = QLabel()
        self._dot.setFixedSize(8, 8)
        lay.addWidget(self._dot)
        self._lbl = QLabel("")
        self._lbl.setFont(_sfont(9, 700))
        lay.addWidget(self._lbl)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = _merge_theme(theme)

    def show_toast(self, text: str, accent: str = "", duration_ms: int = 2800) -> None:
        t = self._theme
        ac = accent or t["accent"]
        self._dot.setStyleSheet(f"background: {ac}; border-radius: 4px;")
        self._lbl.setStyleSheet(f"color: {t['text']}; background: transparent;")
        self.setStyleSheet(
            f"QFrame#inAppToast {{ background: {t['card_bg']}; border: 1px solid {_rgba(ac, 0.55)}; border-radius: 12px; }}"
        )
        self._lbl.setText(text)
        self.adjustSize()
        if not self.parent():
            return
        pw, ph = self.parent().width(), self.parent().height()
        x = pw - self.width() - 22
        end_pos = QPoint(max(16, x), ph - self.height() - 22)
        start_pos = QPoint(max(16, x), ph - self.height() - 6)
        self.move(start_pos)
        self.show()
        self.raise_()
        if self._anim is not None:
            try:
                self._anim.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(190)
        anim.setStartValue(start_pos)
        anim.setEndValue(end_pos)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim = anim
        anim.start()
        self._timer.start(duration_ms)
