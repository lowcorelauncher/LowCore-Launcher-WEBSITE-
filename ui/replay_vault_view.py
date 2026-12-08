"""
LowCore Screen Replay Vault & Zero-Lag Screen Video Recorder (PyQt6)

100% FREE for all LowCore users (never license-gated).
- Async non-blocking clip scanning, chunk parsing, and background frame prefetching -> zero UI lag.
- Off-thread screen capture encoding (scaling + JPEG compression off the GUI thread).
- Customizable OBS-style recording presets (FPS, Resolution, Quality, Background Mode).
- Floating always-on-top Recording Indicator with OS-level capture exclusion (WDA_EXCLUDEFROMCAPTURE on Windows)
  so you see live REC status, timer, FPS, and size while keeping the recorded video completely clean.
- Syncs shared recorder preferences to each instance's config/lowcore_recorder.json for the in-game mod.
"""

from __future__ import annotations

import datetime
import json
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave
from collections import OrderedDict
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import (
    QBuffer,
    QIODevice,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QThread,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QCursor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    HAS_QT_MEDIA = True
except Exception:
    QMediaPlayer = None  # type: ignore
    QAudioOutput = None  # type: ignore
    HAS_QT_MEDIA = False

from ui.shell_overlays import AnimatedDropdown, AnimatedToggleSwitch

NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

VIDEO_EXTS = (".avi", ".mp4", ".mkv", ".webm")
ALL_REPLAY_EXTS = VIDEO_EXTS + (".lcr",)

EV_LABELS = {
    1: "HIT",
    2: "TOTEM_POP",
    3: "KILL",
    4: "DEATH",
    5: "BOOKMARK",
}

EV_COLORS = {
    1: "#F97316",
    2: "#FACC15",
    3: "#EF4444",
    4: "#DC2626",
    5: "#38BDF8",
}

DEFAULT_RECORDER_SETTINGS: Dict[str, Any] = {
    "fps": 20,                  # 15, 20, 30, 60
    "resolution": 720,          # 480, 720, 1080, 0 (Native)
    "quality": 78,              # 65 (Light), 78 (Balanced), 88 (High), 95 (Ultra)
    "video_format": "mp4",      # mp4, avi, mkv
    "export_mp4": True,         # Derived compatibility flag (True when format != avi)
    "audio_enabled": True,      # Capture audio track alongside screen/gameplay video
    "audio_source": "mic",      # mic, system, both, none
    "audio_bitrate": 192,       # 128, 192, 256, 320 kbps
    "capture_cursor": True,     # Draw mouse cursor on desktop screen captures
    "background_rec": True,     # Keep recording if switching tabs / minimizing
    "live_preview": True,       # Throttled live preview inside Replay Vault
    "auto_record": False,       # In-game auto-record on world join
    "show_indicator": True,     # Show unrecorded live REC indicator
    "indicator_pos": "top_right",   # top_right, top_left, bottom_right, bottom_left
    "indicator_style": "pill",      # pill, compact, detailed
    "show_timer": True,
    "show_fps": True,
    "show_size": True,
    "show_stats": False,
}


def normalize_recorder_settings(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    s = dict(DEFAULT_RECORDER_SETTINGS)
    has_explicit_fmt = False
    if isinstance(raw, dict):
        has_explicit_fmt = "video_format" in raw
        for k in DEFAULT_RECORDER_SETTINGS:
            if k in raw:
                s[k] = raw[k]
    try:
        fps = int(s["fps"])
    except Exception:
        fps = 20
    s["fps"] = min((15, 20, 30, 60), key=lambda x: abs(x - fps))
    try:
        res = int(s["resolution"])
    except Exception:
        res = 720
    s["resolution"] = res if res in (0, 480, 720, 1080) else 720
    try:
        qual = int(s["quality"])
    except Exception:
        qual = 78
    s["quality"] = min((65, 78, 88, 95), key=lambda x: abs(x - qual))

    fmt = str(s.get("video_format") or "").strip().lower()
    if not has_explicit_fmt and isinstance(raw, dict) and "export_mp4" in raw:
        fmt = "mp4" if bool(raw.get("export_mp4", True)) else "avi"
    if fmt not in ("mp4", "avi", "mkv"):
        fmt = "mp4" if bool(s.get("export_mp4", True)) else "avi"
    s["video_format"] = fmt
    s["export_mp4"] = (fmt != "avi")

    audio_src = str(s.get("audio_source") or "mic").strip().lower()
    if audio_src not in ("mic", "system", "both", "none"):
        audio_src = "mic"
    s["audio_source"] = audio_src
    s["audio_enabled"] = bool(s.get("audio_enabled", True)) and (audio_src != "none")
    try:
        abit = int(s.get("audio_bitrate", 192))
    except Exception:
        abit = 192
    s["audio_bitrate"] = min((128, 192, 256, 320), key=lambda x: abs(x - abit))
    s["capture_cursor"] = bool(s.get("capture_cursor", True))

    s["background_rec"] = bool(s.get("background_rec", True))
    s["live_preview"] = bool(s.get("live_preview", True))
    s["auto_record"] = bool(s.get("auto_record", False))
    s["show_indicator"] = bool(s.get("show_indicator", True))
    pos = str(s.get("indicator_pos") or "top_right").lower()
    s["indicator_pos"] = pos if pos in ("top_right", "top_left", "bottom_right", "bottom_left") else "top_right"
    style = str(s.get("indicator_style") or "pill").lower()
    s["indicator_style"] = style if style in ("pill", "compact", "detailed") else "pill"
    s["show_timer"] = bool(s.get("show_timer", True))
    s["show_fps"] = bool(s.get("show_fps", True))
    s["show_size"] = bool(s.get("show_size", True))
    s["show_stats"] = bool(s.get("show_stats", False))
    return s


def sync_recorder_settings_to_instances(settings: Dict[str, Any], instances: List[Dict[str, Any]]) -> None:
    """Persist shared recorder preferences into every LowCore instance's config/lowcore_recorder.json."""
    clean = normalize_recorder_settings(settings)
    payload = {
        "fps": clean["fps"],
        "maxHeight": clean["resolution"],
        "quality": clean["quality"],
        "videoFormat": clean["video_format"].upper(),
        "recordAudio": clean["audio_enabled"],
        "audioSource": clean["audio_source"] if clean["audio_enabled"] else "none",
        "audioBitrate": clean["audio_bitrate"],
        "captureCursor": clean["capture_cursor"],
        "autoRecord": clean["auto_record"],
        "showIndicator": clean["show_indicator"],
        "indicatorPos": clean["indicator_pos"],
        "indicatorStyle": clean["indicator_style"],
        "showTimer": clean["show_timer"],
        "showFps": clean["show_fps"],
        "showSize": clean["show_size"],
        "showStats": clean["show_stats"],
    }
    raw_json = json.dumps(payload, indent=2)
    seen_dirs = set()
    for inst in instances or []:
        ip = str((inst or {}).get("path") or "").strip()
        if not ip or ip in seen_dirs or not os.path.isdir(ip):
            continue
        seen_dirs.add(ip)
        try:
            cfg_dir = os.path.join(ip, "config")
            os.makedirs(cfg_dir, exist_ok=True)
            dst = os.path.join(cfg_dir, "lowcore_recorder.json")
            tmp = dst + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(raw_json)
            os.replace(tmp, dst)
        except OSError:
            pass


@lru_cache(maxsize=48)
def _rfont(pt: int, wt: int = 500) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display", "Segoe UI", "Plus Jakarta Sans", "Inter", "Arial", "Noto Sans"])
    f.setStyleHint(QFont.StyleHint.SansSerif)
    f.setPointSize(pt)
    f.setWeight(QFont.Weight(wt))
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def _hcol(h: str, a: int = 255) -> QColor:
    c = QColor(h)
    if not c.isValid():
        c = QColor("#10B981")
    c.setAlpha(max(0, min(255, a)))
    return c


def _rgba_css(h: str, a: float) -> str:
    c = _hcol(h)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a:.3f})"


def _fmt_dur(ms: int) -> str:
    s = max(0, int(ms) // 1000)
    return f"{s // 60:02d}:{s % 60:02d}"


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024.0:.1f} KB"
    return f"{n / (1024.0 * 1024.0):.2f} MB"


def _find_ffmpeg() -> str:
    """Locate ffmpeg binary in PATH, local launcher bin, imageio-ffmpeg, or common Windows paths."""
    found = shutil.which("ffmpeg")
    if found and os.path.isfile(found):
        return found
    try:
        import imageio_ffmpeg  # type: ignore
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    candidates = [
        os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "bin", exe_name),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", exe_name),
        os.path.join(os.path.dirname(sys.executable), exe_name),
    ]
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates.extend([
            r"C:\ffmpeg\bin\ffmpeg.exe",
            os.path.join(prog_files, "ffmpeg", "bin", "ffmpeg.exe"),
            os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
        ])
    for cand in candidates:
        cand = os.path.normpath(cand)
        if cand and os.path.isfile(cand):
            return cand
    return ""


def _find_ffprobe() -> str:
    found = shutil.which("ffprobe")
    if found and os.path.isfile(found):
        return found
    ffm = _find_ffmpeg()
    if ffm:
        name = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
        sib = os.path.join(os.path.dirname(ffm), name)
        if os.path.isfile(sib):
            return sib
    return ""


def _build_avi_header(
    width: int,
    height: int,
    fps: int,
    has_audio: bool = False,
    sample_rate: int = 44100,
    channels: int = 2,
) -> bytes:
    """Build single-stream (video) or two-stream (MJPEG video + PCM audio) RIFF/AVI header.
    Fixed chunk offsets match _patch_avi_header()."""
    us_per_frame = max(16_667, 1_000_000 // max(1, fps))
    streams = 2 if has_audio else 1
    avih = struct.pack(
        "<IIIIIIIIIIIIII",
        us_per_frame,
        fps * 120_000,
        0,
        0x00000810,
        0,
        0,
        streams,
        1_048_576,
        width,
        height,
        0, 0, 0, 0,
    )
    strh_v = struct.pack(
        "<4s4sIHHIIIIIIIIhhhh",
        b"vids",
        b"MJPG",
        0,
        0,
        0,
        0,
        1000,
        fps * 1000,
        0,
        0,
        1_048_576,
        0xFFFFFFFF,
        0,
        0, 0, width, height,
    )
    strf_v = struct.pack(
        "<IiiHH4sIiiii",
        40,
        width,
        height,
        1,
        24,
        b"MJPG",
        width * height * 3,
        0, 0, 0, 0,
    )
    strl_v_payload = b"strl" + b"strh" + struct.pack("<I", len(strh_v)) + strh_v + b"strf" + struct.pack("<I", len(strf_v)) + strf_v
    strl_v_list = b"LIST" + struct.pack("<I", len(strl_v_payload)) + strl_v_payload

    strl_a_list = b""
    if has_audio:
        block_align = channels * 2
        byte_rate = sample_rate * block_align
        strh_a = struct.pack(
            "<4s4sIHHIIIIIIIIhhhh",
            b"auds",
            b"\x01\x00\x00\x00",
            0,
            0,
            0,
            0,
            block_align,
            byte_rate,
            0,
            0,
            65_536,
            0xFFFFFFFF,
            block_align,
            0, 0, 0, 0,
        )
        # WAVEFORMATEX (18 bytes)
        strf_a = struct.pack("<HHIIHHH", 1, channels, sample_rate, byte_rate, block_align, 16, 0)
        strl_a_payload = b"strl" + b"strh" + struct.pack("<I", len(strh_a)) + strh_a + b"strf" + struct.pack("<I", len(strf_a)) + strf_a
        strl_a_list = b"LIST" + struct.pack("<I", len(strl_a_payload)) + strl_a_payload

    hdrl_payload = b"hdrl" + b"avih" + struct.pack("<I", len(avih)) + avih + strl_v_list + strl_a_list
    hdrl_list = b"LIST" + struct.pack("<I", len(hdrl_payload)) + hdrl_payload
    riff_hdr = b"RIFF" + struct.pack("<I", 0) + b"AVI "
    movi_hdr = b"LIST" + struct.pack("<I", 0) + b"movi"
    return riff_hdr + hdrl_list + movi_hdr


class AviMjpegVideo:
    """Random-access indexed Motion-JPEG .avi reader with background frame prefetching."""

    def __init__(self, path: str, start_prefetch: bool = True):
        self.path = path
        self.width = 0
        self.height = 0
        self.fps = 20.0
        self.duration_ms = 0
        self.frames: List[Tuple[int, int]] = []  # (abs_offset, size)
        self._fp = None
        self._bg_fp = None
        self._lock = threading.Lock()
        self._cache: OrderedDict[int, QImage] = OrderedDict()
        self._closed = False
        self._pf_cond = threading.Condition()
        self._pf_anchor = 0
        self._pf_thread: Optional[threading.Thread] = None
        self._parse()
        if start_prefetch and self.frames:
            self._start_prefetcher()

    def _start_prefetcher(self) -> None:
        try:
            self._bg_fp = open(self.path, "rb", buffering=65536)
        except Exception:
            self._bg_fp = None
            return
        t = threading.Thread(target=self._prefetch_loop, name="LowCore-VidPrefetch", daemon=True)
        self._pf_thread = t
        t.start()

    def _prefetch_loop(self) -> None:
        last_seen = -1
        while not self._closed:
            with self._pf_cond:
                while not self._closed and self._pf_anchor == last_seen:
                    self._pf_cond.wait(timeout=0.35)
                if self._closed:
                    break
                anchor = self._pf_anchor
                last_seen = anchor

            if not self.frames or self._bg_fp is None:
                continue
            total = len(self.frames)
            ahead = min(total, anchor + 14)
            for idx in range(anchor, ahead):
                if self._closed:
                    break
                with self._lock:
                    if idx in self._cache:
                        continue
                offset, size = self.frames[idx]
                try:
                    self._bg_fp.seek(offset)
                    jpg = self._bg_fp.read(size)
                    img = QImage.fromData(jpg, "JPG")
                    if not img.isNull():
                        with self._lock:
                            if idx not in self._cache:
                                self._cache[idx] = img
                                if self.width <= 0 or self.height <= 0:
                                    self.width = img.width()
                                    self.height = img.height()
                                while len(self._cache) > 48:
                                    self._cache.popitem(last=False)
                except Exception:
                    break
                with self._pf_cond:
                    if self._pf_anchor != anchor and (self._pf_anchor < anchor or self._pf_anchor > ahead):
                        break

    def _parse(self) -> None:
        file_size = os.path.getsize(self.path)
        if file_size < 64:
            raise ValueError("Video file is empty or incomplete.")
        f = open(self.path, "rb", buffering=65536)
        self._fp = f

        riff_hdr = f.read(12)
        if len(riff_hdr) < 12 or riff_hdr[0:4] != b"RIFF" or riff_hdr[8:12] != b"AVI ":
            raise ValueError("Not a valid RIFF AVI file.")

        us_per_frame = 50_000
        strh_scale = 0
        strh_rate = 0
        movi_list_type_pos = -1
        movi_end = file_size
        idx1_entries: List[Tuple[int, int]] = []

        pos = 12
        while pos + 8 <= file_size:
            f.seek(pos)
            ch = f.read(8)
            if len(ch) < 8:
                break
            cid = ch[0:4]
            csize = struct.unpack("<I", ch[4:8])[0]
            data_start = pos + 8

            if cid == b"LIST":
                ltype = f.read(4)
                if len(ltype) < 4:
                    break
                list_end = min(file_size, data_start + csize) if csize > 0 else file_size
                if ltype == b"hdrl":
                    self._parse_hdrl(f, data_start + 4, list_end)
                    us_per_frame = self._parsed_us_per_frame or us_per_frame
                    strh_scale = self._parsed_scale
                    strh_rate = self._parsed_rate
                elif ltype == b"movi":
                    movi_list_type_pos = data_start
                    movi_end = list_end
                if csize == 0:
                    break
                pos = data_start + csize + (csize & 1)
            elif cid == b"idx1":
                idx_bytes = f.read(min(csize, file_size - data_start))
                for off in range(0, len(idx_bytes) - 15, 16):
                    ckid = idx_bytes[off:off + 4]
                    _flags, ck_off, ck_sz = struct.unpack("<III", idx_bytes[off + 4:off + 16])
                    if ckid in (b"00dc", b"00db") and ck_sz > 0:
                        idx1_entries.append((ck_off, ck_sz))
                pos = data_start + csize + (csize & 1)
            else:
                pos = data_start + csize + (csize & 1)

        if movi_list_type_pos >= 0 and idx1_entries:
            valid: List[Tuple[int, int]] = []
            first_rel, _ = idx1_entries[0]
            probe_base = movi_list_type_pos
            if probe_base + first_rel + 4 <= file_size:
                f.seek(probe_base + first_rel)
                if f.read(4) not in (b"00dc", b"00db") and first_rel >= 12:
                    f.seek(first_rel)
                    if f.read(4) in (b"00dc", b"00db"):
                        probe_base = 0
            for rel_off, sz in idx1_entries:
                abs_data = probe_base + rel_off + 8
                if 0 < abs_data < file_size and sz > 0:
                    valid.append((abs_data, sz))
            if valid:
                self.frames = valid

        if not self.frames and movi_list_type_pos >= 0:
            self.frames = self._scan_movi_chunks(f, movi_list_type_pos + 4, min(file_size, movi_end))

        if not self.frames:
            f.seek(0)
            head_probe = f.read(min(file_size, 65536))
            anchor = head_probe.find(b"00dc")
            while anchor >= 0 and anchor + 10 <= len(head_probe):
                sz = struct.unpack("<I", head_probe[anchor + 4:anchor + 8])[0]
                if 32 <= sz <= file_size and head_probe[anchor + 8:anchor + 10] == b"\xff\xd8":
                    self.frames = self._scan_movi_chunks(f, anchor, file_size)
                    break
                anchor = head_probe.find(b"00dc", anchor + 1)

        if strh_scale > 0 and strh_rate > 0:
            self.fps = max(1.0, min(120.0, strh_rate / float(strh_scale)))
        elif us_per_frame > 0:
            self.fps = max(1.0, min(120.0, 1_000_000.0 / float(us_per_frame)))

        if self.frames:
            self.duration_ms = max(100, int(round((len(self.frames) / self.fps) * 1000.0)))

    @staticmethod
    def _scan_movi_chunks(f, start: int, limit: int) -> List[Tuple[int, int]]:
        chunks: List[Tuple[int, int]] = []
        p = start
        while p + 8 <= limit:
            f.seek(p)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            cid = hdr[0:4]
            sz = struct.unpack("<I", hdr[4:8])[0]
            if cid == b"idx1":
                break
            if cid in (b"00dc", b"00db") and 0 < sz <= (limit - p - 8):
                chunks.append((p + 8, sz))
            step = 8 + sz + (sz & 1)
            if step <= 8:
                break
            p += step
        return chunks

    def _parse_hdrl(self, f, start: int, end: int) -> None:
        self._parsed_us_per_frame = 0
        self._parsed_scale = 0
        self._parsed_rate = 0
        p = start
        while p + 8 <= end:
            f.seek(p)
            ch = f.read(8)
            if len(ch) < 8:
                break
            cid = ch[0:4]
            sz = struct.unpack("<I", ch[4:8])[0]
            dstart = p + 8
            if cid == b"avih" and sz >= 40:
                avih = f.read(40)
                uspf, _, _, _, _, _, _, _, w, h = struct.unpack("<IIIIIIIIII", avih)
                self._parsed_us_per_frame = uspf
                if w > 0 and h > 0:
                    self.width = w
                    self.height = h
            elif cid == b"LIST":
                ltype = f.read(4)
                if ltype == b"strl":
                    self._parse_strl(f, dstart + 4, min(end, dstart + sz))
            p = dstart + sz + (sz & 1)

    def _parse_strl(self, f, start: int, end: int) -> None:
        p = start
        stream_type = b""
        while p + 8 <= end:
            f.seek(p)
            ch = f.read(8)
            if len(ch) < 8:
                break
            cid = ch[0:4]
            sz = struct.unpack("<I", ch[4:8])[0]
            dstart = p + 8
            if cid == b"strh" and sz >= 48:
                raw = f.read(48)
                fcc_type, _, _, _, _, _, scale, rate = struct.unpack("<4s4sIHHIII", raw[:28])
                stream_type = fcc_type
                if fcc_type == b"vids":
                    self._parsed_scale = scale
                    self._parsed_rate = rate
            elif cid == b"strf" and sz >= 16 and stream_type == b"vids" and (self.width == 0 or self.height == 0):
                raw = f.read(16)
                _, w, h, _, _ = struct.unpack("<IiiHH", raw)
                if w > 0 and abs(h) > 0:
                    self.width = w
                    self.height = abs(h)
            p = dstart + sz + (sz & 1)

    def frame_index_for_ms(self, t_ms: int) -> int:
        if not self.frames:
            return 0
        idx = int(round((max(0, t_ms) / 1000.0) * self.fps))
        return max(0, min(len(self.frames) - 1, idx))

    def prefetch_from(self, idx: int) -> None:
        if self._closed or not self.frames:
            return
        with self._pf_cond:
            self._pf_anchor = max(0, min(len(self.frames) - 1, idx))
            self._pf_cond.notify_all()

    def get_frame(self, idx: int) -> Optional[QImage]:
        if not self.frames or self._fp is None or self._closed:
            return None
        idx = max(0, min(len(self.frames) - 1, idx))
        with self._lock:
            cached = self._cache.get(idx)
            if cached is not None:
                self._cache.move_to_end(idx)
                self.prefetch_from(idx + 1)
                return cached
        offset, size = self.frames[idx]
        try:
            self._fp.seek(offset)
            jpg = self._fp.read(size)
            img = QImage.fromData(jpg, "JPG")
            if img.isNull():
                return None
            with self._lock:
                if self.width <= 0 or self.height <= 0:
                    self.width = img.width()
                    self.height = img.height()
                self._cache[idx] = img
                while len(self._cache) > 48:
                    self._cache.popitem(last=False)
            self.prefetch_from(idx + 1)
            return img
        except Exception:
            return None

    def close(self) -> None:
        self._closed = True
        with self._pf_cond:
            self._pf_cond.notify_all()
        if self._pf_thread is not None and self._pf_thread.is_alive():
            self._pf_thread.join(timeout=0.5)
        self._pf_thread = None
        for fp in (self._fp, self._bg_fp):
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass
        self._fp = None
        self._bg_fp = None
        with self._lock:
            self._cache.clear()


class FfmpegVideoReader:
    """Built-in .mp4/.mkv/.webm reader powered by FFmpeg pipes — requires zero OpenCV (cv2)."""

    def __init__(self, path: str):
        self.ffmpeg_bin = _find_ffmpeg()
        if not self.ffmpeg_bin:
            raise RuntimeError("FFmpeg not found for MP4/MKV playback")
        self.path = path
        self.width = 0
        self.height = 0
        self.fps = 20.0
        self.duration_ms = 0
        self.total_frames = 0
        self.has_audio = False
        self._proc: Optional[subprocess.Popen] = None
        self._next_idx = 0
        self._lock = threading.Lock()
        self._cache: OrderedDict[int, QImage] = OrderedDict()
        self._closed = False
        self._probe_stream()
        if self.width <= 0 or self.height <= 0:
            raise RuntimeError("Could not detect video dimensions")

    def _probe_stream(self) -> None:
        ffprobe_bin = _find_ffprobe()
        if ffprobe_bin:
            try:
                res = subprocess.run(
                    [
                        ffprobe_bin, "-v", "quiet", "-print_format", "json",
                        "-show_streams", "-show_format", self.path,
                    ],
                    capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW,
                )
                if res.returncode == 0 and res.stdout.strip():
                    info = json.loads(res.stdout)
                    v_stream = None
                    for st in info.get("streams", []):
                        ctype = st.get("codec_type")
                        if ctype == "video" and v_stream is None:
                            v_stream = st
                        elif ctype == "audio":
                            self.has_audio = True
                    if v_stream:
                        self.width = int(v_stream.get("width") or 0)
                        self.height = int(v_stream.get("height") or 0)
                        rate_s = str(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "20/1")
                        if "/" in rate_s:
                            num_s, den_s = rate_s.split("/", 1)
                            den = float(den_s or 1.0)
                            if den > 0:
                                self.fps = max(1.0, min(120.0, float(num_s or 20.0) / den))
                        else:
                            self.fps = max(1.0, min(120.0, float(rate_s)))
                        dur_s = v_stream.get("duration") or (info.get("format") or {}).get("duration") or 0
                        self.duration_ms = max(100, int(round(float(dur_s) * 1000.0))) if float(dur_s or 0) > 0 else 0
                        nb_f = int(v_stream.get("nb_frames") or 0)
                        if nb_f > 0:
                            self.total_frames = nb_f
                        elif self.duration_ms > 0:
                            self.total_frames = max(1, int(round((self.duration_ms / 1000.0) * self.fps)))
            except Exception:
                pass

        if self.width <= 0 or self.height <= 0 or self.duration_ms <= 0:
            try:
                res = subprocess.run(
                    [self.ffmpeg_bin, "-hide_banner", "-i", self.path],
                    capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW,
                )
                err = res.stderr or ""
                if self.width <= 0:
                    m_dim = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", err)
                    if m_dim:
                        self.width = int(m_dim.group(1))
                        self.height = int(m_dim.group(2))
                m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps\b", err)
                if m_fps:
                    self.fps = max(1.0, min(120.0, float(m_fps.group(1))))
                if self.duration_ms <= 0:
                    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
                    if m_dur:
                        secs = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
                        self.duration_ms = max(100, int(round(secs * 1000.0)))
                if "Audio:" in err:
                    self.has_audio = True
            except Exception:
                pass

        if self.duration_ms <= 0:
            self.duration_ms = 1000
        if self.total_frames <= 0:
            self.total_frames = max(1, int(round((self.duration_ms / 1000.0) * self.fps)))

    @property
    def frames(self) -> int:
        return self.total_frames

    def frame_index_for_ms(self, t_ms: int) -> int:
        if self.total_frames <= 0:
            return 0
        idx = int(round((max(0, t_ms) / 1000.0) * self.fps))
        return max(0, min(self.total_frames - 1, idx))

    def _stop_pipe(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.wait(timeout=0.5)
            except Exception:
                pass
            self._proc = None

    def _start_pipe_at(self, idx: int) -> None:
        self._stop_pipe()
        t_sec = max(0.0, idx / max(1.0, self.fps))
        cmd = [self.ffmpeg_bin, "-v", "error"]
        if idx > 0:
            cmd.extend(["-ss", f"{t_sec:.4f}"])
        cmd.extend([
            "-i", self.path,
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-vsync", "cfr", "pipe:1",
        ])
        self._proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            bufsize=self.width * self.height * 3 * 2, creationflags=NO_WINDOW,
        )
        self._next_idx = idx

    def _read_exact(self, n: int) -> Optional[bytes]:
        if self._proc is None or self._proc.stdout is None:
            return None
        buf = bytearray()
        while len(buf) < n:
            chunk = self._proc.stdout.read(n - len(buf))
            if not chunk:
                return None
            buf.extend(chunk)
        return bytes(buf)

    def get_frame(self, idx: int) -> Optional[QImage]:
        if self._closed or self.total_frames <= 0:
            return None
        idx = max(0, min(self.total_frames - 1, idx))
        with self._lock:
            cached = self._cache.get(idx)
            if cached is not None:
                self._cache.move_to_end(idx)
                return cached
            frame_sz = self.width * self.height * 3
            if self._proc is None or idx < self._next_idx or idx > self._next_idx + 12:
                self._start_pipe_at(idx)

            result_img: Optional[QImage] = None
            while self._next_idx <= idx:
                raw = self._read_exact(frame_sz)
                if not raw:
                    self._stop_pipe()
                    break
                cur = self._next_idx
                self._next_idx += 1
                img = QImage(raw, self.width, self.height, self.width * 3, QImage.Format.Format_RGB888).copy()
                self._cache[cur] = img
                while len(self._cache) > 48:
                    self._cache.popitem(last=False)
                if cur == idx:
                    result_img = img
            return result_img

    def close(self) -> None:
        self._closed = True
        with self._lock:
            self._stop_pipe()
            self._cache.clear()


class OpenCvVideoReader:
    """Optional fallback reader for .mp4/.mkv/.webm files if OpenCV is installed and FFmpeg is absent."""

    def __init__(self, path: str):
        import cv2  # type: ignore

        self._cv2 = cv2
        self.path = path
        self.has_audio = False
        self._cap = cv2.VideoCapture(path)
        if not self._cap.isOpened():
            raise RuntimeError("OpenCV failed to open video stream")
        self.fps = max(1.0, float(self._cap.get(cv2.CAP_PROP_FPS) or 20.0))
        self.total_frames = max(0, int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        self.width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        self.height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        self.duration_ms = int(round((self.total_frames / self.fps) * 1000.0)) if self.total_frames > 0 else 0
        self._cache: OrderedDict[int, QImage] = OrderedDict()
        self._last_idx = -1

    @property
    def frames(self) -> int:
        return self.total_frames

    def frame_index_for_ms(self, t_ms: int) -> int:
        if self.total_frames <= 0:
            return 0
        idx = int(round((max(0, t_ms) / 1000.0) * self.fps))
        return max(0, min(self.total_frames - 1, idx))

    def get_frame(self, idx: int) -> Optional[QImage]:
        if self.total_frames <= 0 or self._cap is None:
            return None
        idx = max(0, min(self.total_frames - 1, idx))
        if idx in self._cache:
            self._cache.move_to_end(idx)
            return self._cache[idx]
        if idx != self._last_idx + 1:
            self._cap.set(self._cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = self._cap.read()
        self._last_idx = idx
        if not ok or frame is None:
            return None
        rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
        self._cache[idx] = qimg
        while len(self._cache) > 24:
            self._cache.popitem(last=False)
        return qimg

    def close(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._cache.clear()


def _detect_windows_dshow_audio_devices(ffmpeg_bin: str) -> Tuple[List[str], List[str]]:
    """Return (mics, system_loopbacks) discovered by FFmpeg DirectShow."""
    mics: List[str] = []
    loopbacks: List[str] = []
    if not ffmpeg_bin or sys.platform != "win32":
        return mics, loopbacks
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
            capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW,
        )
        in_audio = False
        for line in (res.stderr or "").splitlines():
            if "(audio)" in line.lower() and '"' in line:
                m = re.search(r'"([^"]+)"', line)
                if m:
                    dev = m.group(1)
                    dl = dev.lower()
                    if any(k in dl for k in ("stereo mix", "what u hear", "wave out", "loopback", "cable output", "voicemeeter")):
                        loopbacks.append(dev)
                    else:
                        mics.append(dev)
            elif "directshow audio devices" in line.lower():
                in_audio = True
            elif "directshow video devices" in line.lower():
                in_audio = False
            elif in_audio and '"' in line:
                m = re.search(r'"([^"]+)"', line)
                if m and "(none)" not in m.group(1).lower():
                    dev = m.group(1)
                    dl = dev.lower()
                    if any(k in dl for k in ("stereo mix", "what u hear", "wave out", "loopback", "cable output", "voicemeeter")):
                        loopbacks.append(dev)
                    else:
                        mics.append(dev)
    except Exception:
        pass
    return mics, loopbacks


class _WinmmMicRecorder:
    """Zero-dependency Windows microphone recorder using winmm.dll waveIn (44.1kHz 16-bit stereo)."""

    def __init__(self, wav_path: str, sample_rate: int = 44100, channels: int = 2):
        self.wav_path = wav_path
        self.sample_rate = sample_rate
        self.channels = channels
        self.active = False
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.bytes_captured = 0

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        self._thread = threading.Thread(target=self._run, name="LowCore-WinmmMic", daemon=True)
        self._thread.start()
        for _ in range(15):
            if self.active or self._stop_ev.is_set():
                break
            time.sleep(0.02)
        return self.active

    def _run(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            winmm = ctypes.WinDLL("winmm")

            class WAVEFORMATEX(ctypes.Structure):
                _fields_ = [
                    ("wFormatTag", wintypes.WORD),
                    ("nChannels", wintypes.WORD),
                    ("nSamplesPerSec", wintypes.DWORD),
                    ("nAvgBytesPerSec", wintypes.DWORD),
                    ("nBlockAlign", wintypes.WORD),
                    ("wBitsPerSample", wintypes.WORD),
                    ("cbSize", wintypes.WORD),
                ]

            class WAVEHDR(ctypes.Structure):
                _fields_ = [
                    ("lpData", ctypes.c_void_p),
                    ("dwBufferLength", wintypes.DWORD),
                    ("dwBytesRecorded", wintypes.DWORD),
                    ("dwUser", ctypes.c_void_p),
                    ("dwFlags", wintypes.DWORD),
                    ("dwLoops", wintypes.DWORD),
                    ("lpNext", ctypes.c_void_p),
                    ("reserved", ctypes.c_void_p),
                ]

            block_align = self.channels * 2
            wfx = WAVEFORMATEX(
                1, self.channels, self.sample_rate,
                self.sample_rate * block_align, block_align, 16, 0,
            )
            hwi = ctypes.c_void_p()
            rc = winmm.waveInOpen(ctypes.byref(hwi), 0xFFFFFFFF, ctypes.byref(wfx), 0, 0, 0)
            if rc != 0:
                self._stop_ev.set()
                return

            buf_bytes = (self.sample_rate // 10) * block_align  # 100ms buffers
            raw_bufs = [(ctypes.c_char * buf_bytes)() for _ in range(4)]
            hdrs = []
            for rb in raw_bufs:
                h = WAVEHDR(ctypes.cast(rb, ctypes.c_void_p), buf_bytes, 0, 0, 0, 0, 0, 0)
                winmm.waveInPrepareHeader(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
                winmm.waveInAddBuffer(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
                hdrs.append(h)

            if winmm.waveInStart(hwi) != 0:
                winmm.waveInClose(hwi)
                self._stop_ev.set()
                return

            self.active = True
            with wave.open(self.wav_path, "wb") as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(2)
                wf.setframerate(self.sample_rate)
                while not self._stop_ev.is_set():
                    wrote_any = False
                    for idx, h in enumerate(hdrs):
                        if h.dwFlags & 0x00000001:  # WHDR_DONE
                            rec_n = int(h.dwBytesRecorded)
                            if rec_n > 0:
                                chunk = bytes(raw_bufs[idx])[:rec_n]
                                wf.writeframes(chunk)
                                self.bytes_captured += rec_n
                            h.dwFlags &= ~0x00000001
                            h.dwBytesRecorded = 0
                            winmm.waveInAddBuffer(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
                            wrote_any = True
                    if not wrote_any:
                        time.sleep(0.015)

            winmm.waveInStop(hwi)
            winmm.waveInReset(hwi)
            for h in hdrs:
                winmm.waveInUnprepareHeader(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
            winmm.waveInClose(hwi)
        except Exception:
            self._stop_ev.set()

    def stop(self) -> Optional[str]:
        self._stop_ev.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self.active = False
        if self.bytes_captured > 0 and os.path.isfile(self.wav_path):
            return self.wav_path
        return None


class _AudioCaptureSession:
    """Captures 44.1kHz stereo PCM WAV using FFmpeg or Windows waveIn fallback."""

    def __init__(self, wav_path: str, source: str = "mic", ffmpeg_bin: str = ""):
        self.wav_path = wav_path
        self.source = source
        self.ffmpeg_bin = ffmpeg_bin or _find_ffmpeg()
        self._proc: Optional[subprocess.Popen] = None
        self._winmm: Optional[_WinmmMicRecorder] = None
        self.active = False

    def start(self) -> bool:
        if self.source == "none":
            return False
        if self.ffmpeg_bin and self._start_ffmpeg():
            self.active = True
            return True
        if sys.platform == "win32" and self.source in ("mic", "both"):
            wm = _WinmmMicRecorder(self.wav_path)
            if wm.start():
                self._winmm = wm
                self.active = True
                return True
        return False

    def _start_ffmpeg(self) -> bool:
        cmd: List[str] = []
        if sys.platform == "win32":
            mics, loopbacks = _detect_windows_dshow_audio_devices(self.ffmpeg_bin)
            in_args: List[str] = []
            if self.source == "both" and mics and loopbacks:
                in_args = [
                    "-f", "dshow", "-i", f"audio={mics[0]}",
                    "-f", "dshow", "-i", f"audio={loopbacks[0]}",
                    "-filter_complex", "amix=inputs=2:duration=longest:dropout_transition=0",
                ]
            elif self.source == "system" and loopbacks:
                in_args = ["-f", "dshow", "-i", f"audio={loopbacks[0]}"]
            elif mics:
                in_args = ["-f", "dshow", "-i", f"audio={mics[0]}"]
            elif loopbacks:
                in_args = ["-f", "dshow", "-i", f"audio={loopbacks[0]}"]
            if not in_args:
                return False
            cmd = [self.ffmpeg_bin, "-y", "-v", "error"] + in_args + [
                "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", self.wav_path,
            ]
        elif sys.platform == "darwin":
            cmd = [
                self.ffmpeg_bin, "-y", "-v", "error",
                "-f", "avfoundation", "-i", ":0",
                "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", self.wav_path,
            ]
        else:
            dev = "default.monitor" if self.source == "system" else "default"
            cmd = [
                self.ffmpeg_bin, "-y", "-v", "error",
                "-f", "pulse", "-i", dev,
                "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", self.wav_path,
            ]
        try:
            self._proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
            )
            time.sleep(0.12)
            if self._proc.poll() is not None:
                self._proc = None
                return False
            return True
        except Exception:
            self._proc = None
            return False

    def stop(self) -> Optional[str]:
        if self._winmm is not None:
            out = self._winmm.stop()
            self._winmm = None
            self.active = False
            return out
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    if self._proc.stdin:
                        try:
                            self._proc.stdin.write(b"q\n")
                            self._proc.stdin.flush()
                        except Exception:
                            pass
                    try:
                        self._proc.wait(timeout=2.5)
                    except subprocess.TimeoutExpired:
                        self._proc.terminate()
                        try:
                            self._proc.wait(timeout=1.5)
                        except subprocess.TimeoutExpired:
                            self._proc.kill()
            except Exception:
                pass
            self._proc = None
        self.active = False
        if os.path.isfile(self.wav_path) and os.path.getsize(self.wav_path) > 44:
            return self.wav_path
        return None


def _draw_cursor_on_qimage(img: QImage, screen_geom, cursor_global: QPoint) -> QImage:
    """Composite a crisp desktop cursor onto the captured screen QImage."""
    try:
        rx = cursor_global.x() - screen_geom.left()
        ry = cursor_global.y() - screen_geom.top()
        if not (0 <= rx < screen_geom.width() and 0 <= ry < screen_geom.height()):
            return img
        sx = (rx * img.width()) / float(max(1, screen_geom.width()))
        sy = (ry * img.height()) / float(max(1, screen_geom.height()))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        poly = [
            QPointF(sx, sy),
            QPointF(sx, sy + 16.0),
            QPointF(sx + 4.5, sy + 12.0),
            QPointF(sx + 8.5, sy + 18.5),
            QPointF(sx + 10.8, sy + 17.2),
            QPointF(sx + 7.0, sy + 10.8),
            QPointF(sx + 12.0, sy + 10.2),
        ]
        path = QPainterPath()
        path.moveTo(poly[0])
        for pt in poly[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        p.setPen(QPen(QColor("#0F172A"), 1.6))
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(path)
        p.end()
    except Exception:
        pass
    return img


class LauncherScreenRecorder:
    """Zero-GUI-lag screen + audio recorder writing MP4, MKV, or Motion-JPEG AVI."""

    def __init__(
        self,
        replay_dir: str,
        instance_label: str = "Launcher Screen",
        fps: int = 20,
        max_height: int = 720,
        quality: int = 78,
        video_format: str = "mp4",
        audio_enabled: bool = True,
        audio_source: str = "mic",
        audio_bitrate: int = 192,
    ):
        self.replay_dir = replay_dir
        self.instance_label = instance_label
        self.fps = max(10, min(60, int(fps)))
        self.max_height = int(max_height)  # 0 = Native
        self.quality = max(50, min(96, int(quality)))
        fmt = str(video_format or "mp4").strip().lower()
        self.video_format = fmt if fmt in ("mp4", "avi", "mkv") else "mp4"
        self.audio_enabled = bool(audio_enabled) and (str(audio_source or "mic").lower() != "none")
        self.audio_source = str(audio_source or "mic").lower() if self.audio_enabled else "none"
        self.audio_bitrate = max(64, min(320, int(audio_bitrate)))
        self._ffmpeg_bin = _find_ffmpeg()

        os.makedirs(self.replay_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = f"screen_{stamp}"
        suf = 1
        while any(os.path.exists(os.path.join(self.replay_dir, f"{stem}{e}")) for e in (".mp4", ".avi", ".mkv")):
            stem = f"screen_{stamp}_{suf}"
            suf += 1
        self.stem = stem
        self.avi_tmp_path = os.path.join(self.replay_dir, f"{stem}.raw.avi.tmp")
        self.wav_tmp_path = os.path.join(self.replay_dir, f"{stem}.audio.wav.tmp")
        self.final_path = os.path.join(self.replay_dir, f"{stem}.avi")
        self.file_name = f"{stem}.avi"

        self.width = 0
        self.height = 0
        self.frame_count = 0
        self.dropped_frames = 0
        self.bytes_written = 0
        self.has_audio = False
        self.actual_fps = float(self.fps)
        self.started_ms = int(time.time() * 1000)
        self._t0 = time.monotonic()
        self._stop_mono: Optional[float] = None
        self._q: "queue.Queue[Optional[QImage]]" = queue.Queue(maxsize=12)
        self._stop = False
        self._audio_cap: Optional[_AudioCaptureSession] = None
        if self.audio_enabled:
            ac = _AudioCaptureSession(self.wav_tmp_path, source=self.audio_source, ffmpeg_bin=self._ffmpeg_bin)
            if ac.start():
                self._audio_cap = ac
        self._thread = threading.Thread(target=self._writer_loop, name="LowCore-LauncherRec", daemon=True)
        self._thread.start()

    def push_qimage(self, img: QImage) -> None:
        """Called on GUI thread — enqueue lightweight QImage reference without scaling or compressing."""
        if self._stop or img.isNull():
            return
        if self.width == 0 or self.height == 0:
            iw, ih = img.width(), img.height()
            if self.max_height > 0 and ih > self.max_height:
                scale = self.max_height / float(ih)
                w = max(16, int(round(iw * scale)) & ~1)
                h = max(16, self.max_height & ~1)
            else:
                w = max(16, iw & ~1)
                h = max(16, ih & ~1)
            self.width, self.height = w, h

        try:
            self._q.put_nowait(img)
        except queue.Full:
            try:
                self._q.get_nowait()
                self.dropped_frames += 1
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(img)
            except queue.Full:
                self.dropped_frames += 1

    def elapsed_ms(self) -> int:
        end_t = self._stop_mono if self._stop_mono is not None else time.monotonic()
        return max(0, int((end_t - self._t0) * 1000.0))

    def stop(self) -> Optional[str]:
        if self._stop:
            return self.final_path if os.path.isfile(self.final_path) else None
        self._stop_mono = time.monotonic()
        self._stop = True
        try:
            self._q.put(None, timeout=1.0)
        except queue.Full:
            while not self._q.empty():
                try:
                    self._q.get_nowait()
                except queue.Empty:
                    break
            try:
                self._q.put_nowait(None)
            except queue.Full:
                pass
        self._thread.join(timeout=60.0)
        return self.final_path if os.path.isfile(self.final_path) else None

    def _mux_pure_python_avi_with_wav(self, raw_avi: str, wav_path: str, out_avi: str, eff_fps: int) -> bool:
        """Merge raw MJPEG AVI video frames + 16-bit PCM WAV into a valid 2-stream RIFF/AVI."""
        try:
            vid_reader = AviMjpegVideo(raw_avi, start_prefetch=False)
            v_frames = list(vid_reader.frames)
            vw, vh = vid_reader.width or self.width, vid_reader.height or self.height
            v_fp = open(raw_avi, "rb", buffering=65536)
            wf = wave.open(wav_path, "rb")
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            pcm_all = wf.readframes(wf.getnframes())
            wf.close()
            if sw != 2 or not v_frames or not pcm_all:
                vid_reader.close()
                v_fp.close()
                return False

            hdr = _build_avi_header(vw, vh, max(1, eff_fps), has_audio=True, sample_rate=sr, channels=ch)
            movi_size_pos = len(hdr) - 8
            movi_type_pos = len(hdr) - 4
            bytes_per_frame_audio = int(round((sr * ch * 2) / float(max(1, eff_fps))))
            block_align = ch * 2
            bytes_per_frame_audio = max(block_align, (bytes_per_frame_audio // block_align) * block_align)

            tmp_out = out_avi + ".mux.tmp"
            index: List[Tuple[bytes, int, int]] = []
            with open(tmp_out, "wb", buffering=131072) as out:
                out.write(hdr)
                bytes_written = len(hdr)
                a_cursor = 0
                for idx, (v_off, v_sz) in enumerate(v_frames):
                    v_fp.seek(v_off)
                    jpg = v_fp.read(v_sz)
                    v_rel = bytes_written - movi_type_pos
                    out.write(b"00dc" + struct.pack("<I", len(jpg)))
                    out.write(jpg)
                    bytes_written += 8 + len(jpg)
                    if len(jpg) & 1:
                        out.write(b"\x00")
                        bytes_written += 1
                    index.append((b"00dc", v_rel, len(jpg)))

                    end_a = len(pcm_all) if idx == len(v_frames) - 1 else min(len(pcm_all), a_cursor + bytes_per_frame_audio)
                    achunk = pcm_all[a_cursor:end_a]
                    a_cursor = end_a
                    if achunk:
                        a_rel = bytes_written - movi_type_pos
                        out.write(b"01wb" + struct.pack("<I", len(achunk)))
                        out.write(achunk)
                        bytes_written += 8 + len(achunk)
                        if len(achunk) & 1:
                            out.write(b"\x00")
                            bytes_written += 1
                        index.append((b"01wb", a_rel, len(achunk)))

                movi_end = bytes_written
                out.write(b"idx1" + struct.pack("<I", len(index) * 16))
                bytes_written += 8
                for ckid, off_rel, sz in index:
                    out.write(struct.pack("<4sIII", ckid, 0x00000010, off_rel, sz))
                    bytes_written += 16
                out.flush()

            vid_reader.close()
            v_fp.close()

            us_per_frame = max(16_667, min(1_000_000, 1_000_000 // max(1, eff_fps)))
            with open(tmp_out, "r+b") as raf:
                raf.seek(4)
                raf.write(struct.pack("<I", bytes_written - 8))
                raf.seek(32)
                raf.write(struct.pack("<I", us_per_frame))
                raf.seek(32 + 16)
                raf.write(struct.pack("<I", len(v_frames)))
                raf.seek(108 + 24)
                raf.write(struct.pack("<I", max(1000, eff_fps * 1000)))
                raf.seek(108 + 32)
                raf.write(struct.pack("<I", len(v_frames)))
                raf.seek(movi_size_pos)
                raf.write(struct.pack("<I", movi_end - movi_type_pos))
            os.replace(tmp_out, out_avi)
            return True
        except Exception:
            return False

    def _writer_loop(self) -> None:
        hdr = b""
        index: List[Tuple[int, int]] = []
        frames = 0
        bytes_written = 0
        movi_size_pos = 0
        movi_type_pos = 0
        qbuf = QBuffer()
        qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
        try:
            with open(self.avi_tmp_path, "wb", buffering=131072) as fp:
                while True:
                    img = self._q.get()
                    if img is None:
                        break
                    if not hdr:
                        w = max(16, self.width or (img.width() & ~1))
                        h = max(16, self.height or (img.height() & ~1))
                        self.width, self.height = w, h
                        hdr = _build_avi_header(w, h, self.fps)
                        movi_size_pos = len(hdr) - 8
                        movi_type_pos = len(hdr) - 4
                        fp.write(hdr)
                        bytes_written = len(hdr)

                    if img.width() != self.width or img.height() != self.height:
                        img = img.scaled(
                            self.width,
                            self.height,
                            Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.FastTransformation,
                        )
                    qbuf.seek(0)
                    qbuf.buffer().clear()
                    if not img.save(qbuf, "JPG", self.quality):
                        continue
                    jpg = bytes(qbuf.data())
                    if not jpg:
                        continue

                    off_rel = bytes_written - movi_type_pos
                    fp.write(b"00dc" + struct.pack("<I", len(jpg)))
                    fp.write(jpg)
                    bytes_written += 8 + len(jpg)
                    if len(jpg) & 1:
                        fp.write(b"\x00")
                        bytes_written += 1
                    index.append((off_rel, len(jpg)))
                    frames += 1
                    self.frame_count = frames
                    self.bytes_written = bytes_written
                    el = max(0.2, time.monotonic() - self._t0)
                    self.actual_fps = frames / el

                if frames > 0:
                    movi_end = bytes_written
                    fp.write(b"idx1" + struct.pack("<I", len(index) * 16))
                    bytes_written += 8
                    for off_rel, sz in index:
                        fp.write(struct.pack("<4sIII", b"00dc", 0x00000010, off_rel, sz))
                        bytes_written += 16
                    fp.flush()

            wav_ready = self._audio_cap.stop() if self._audio_cap is not None else None

            if frames > 0:
                dur_ms = max(250, self.elapsed_ms())
                us_per_frame = max(16_667, min(1_000_000, (dur_ms * 1000) // frames))
                real_fps = max(1.0, (frames * 1000.0) / float(dur_ms))
                eff_rate = max(1000, int(round(real_fps * 1000.0)))
                with open(self.avi_tmp_path, "r+b") as raf:
                    raf.seek(4)
                    raf.write(struct.pack("<I", bytes_written - 8))
                    raf.seek(32)
                    raf.write(struct.pack("<I", us_per_frame))
                    raf.seek(32 + 16)
                    raf.write(struct.pack("<I", frames))
                    raf.seek(108 + 24)
                    raf.write(struct.pack("<I", eff_rate))
                    raf.seek(108 + 32)
                    raf.write(struct.pack("<I", frames))
                    raf.seek(movi_size_pos)
                    raf.write(struct.pack("<I", movi_end - movi_type_pos))

                target_ext = f".{self.video_format}"
                converted = False
                if self._ffmpeg_bin and (self.video_format in ("mp4", "mkv") or wav_ready):
                    out_target = os.path.join(self.replay_dir, f"{self.stem}{target_ext}")
                    crf = {65: "28", 78: "23", 88: "19", 95: "15"}.get(self.quality, "22")
                    cmd = [self._ffmpeg_bin, "-y", "-v", "error", "-i", self.avi_tmp_path]
                    if wav_ready:
                        cmd.extend(["-i", wav_ready])
                    if self.video_format in ("mp4", "mkv"):
                        cmd.extend(["-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p"])
                    else:
                        cmd.extend(["-c:v", "copy"])
                    if wav_ready:
                        a_codec = "pcm_s16le" if self.video_format == "avi" else "aac"
                        cmd.extend(["-c:a", a_codec])
                        if a_codec == "aac":
                            cmd.extend(["-b:a", f"{self.audio_bitrate}k"])
                        cmd.append("-shortest")
                    else:
                        cmd.append("-an")
                    if self.video_format == "mp4":
                        cmd.extend(["-movflags", "+faststart"])
                    cmd.append(out_target)
                    try:
                        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, creationflags=NO_WINDOW)
                        if res.returncode == 0 and os.path.isfile(out_target) and os.path.getsize(out_target) > 0:
                            self.final_path = out_target
                            self.file_name = os.path.basename(out_target)
                            self.has_audio = bool(wav_ready)
                            converted = True
                    except Exception:
                        converted = False

                if not converted:
                    avi_out = os.path.join(self.replay_dir, f"{self.stem}.avi")
                    if wav_ready and self._mux_pure_python_avi_with_wav(self.avi_tmp_path, wav_ready, avi_out, max(1, int(round(real_fps)))):
                        self.has_audio = True
                    else:
                        os.replace(self.avi_tmp_path, avi_out)
                        self.has_audio = False
                    self.final_path = avi_out
                    self.file_name = os.path.basename(avi_out)

                actual_ext = os.path.splitext(self.final_path)[1].lower().lstrip(".") or "avi"
                meta = {
                    "format": actual_ext,
                    "file": self.file_name,
                    "world": self.instance_label,
                    "player": "Desktop Screen",
                    "startedAt": self.started_ms,
                    "durationMs": dur_ms,
                    "hz": max(1, int(round(real_fps))),
                    "fps": max(1, int(round(real_fps))),
                    "width": self.width,
                    "height": self.height,
                    "frames": frames,
                    "hasAudio": self.has_audio,
                    "audioSource": self.audio_source if self.has_audio else "none",
                    "audioBitrate": self.audio_bitrate if self.has_audio else 0,
                    "events": 0,
                    "hits": 0,
                    "pops": 0,
                    "kills": 0,
                    "deaths": 0,
                    "bookmarks": 0,
                    "sizeBytes": os.path.getsize(self.final_path),
                    "overheadUs": 0,
                    "droppedFrames": self.dropped_frames,
                    "eventsList": [],
                }
                with open(os.path.join(self.replay_dir, f"{self.stem}.meta.json"), "w", encoding="utf-8") as mf:
                    json.dump(meta, mf, indent=2)
        except Exception:
            pass
        finally:
            qbuf.close()
            for tmp_p in (self.avi_tmp_path, self.wav_tmp_path):
                if os.path.isfile(tmp_p):
                    try:
                        os.remove(tmp_p)
                    except OSError:
                        pass


class RecordingIndicatorOverlay(QWidget):
    """
    Floating unrecorded OBS-style REC HUD pill for desktop recording.
    Applies OS-level capture exclusion (WDA_EXCLUDEFROMCAPTURE on Windows 10/11,
    NSWindowSharingNone on macOS) so it NEVER appears inside captured video files!
    """

    stop_requested = pyqtSignal()

    def __init__(self, theme: Dict[str, Any], settings: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = dict(theme)
        self._settings = normalize_recorder_settings(settings)
        self._elapsed_ms = 0
        self._fps = 0.0
        self._size_bytes = 0
        self._frames = 0
        self._dropped = 0
        self._capture_excluded = False
        self._drag_offset: Optional[QPoint] = None
        self._custom_pos = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 10, 7)
        row.setSpacing(8)

        self._lbl_text = QLabel("REC 00:00")
        self._lbl_text.setFont(_rfont(9, 800))
        row.addWidget(self._lbl_text)

        self._btn_stop = QPushButton("Stop")
        self._btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_stop.setFixedHeight(20)
        self._btn_stop.setFont(_rfont(8, 800))
        self._btn_stop.clicked.connect(self.stop_requested.emit)
        row.addWidget(self._btn_stop)

        self._apply_visual_style()
        self.adjustSize()

    @property
    def is_os_capture_excluded(self) -> bool:
        return self._capture_excluded

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_capture_exclusion()
        if not self._custom_pos:
            self.reposition()

    def _apply_capture_exclusion(self) -> None:
        try:
            if sys.platform == "win32":
                import ctypes
                from ctypes import wintypes

                hwnd = int(self.winId())
                u32 = ctypes.WinDLL("user32", use_last_error=True)
                u32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
                u32.SetWindowDisplayAffinity.restype = wintypes.BOOL
                # WDA_EXCLUDEFROMCAPTURE (0x11) on Win10 2004+, fallback WDA_MONITOR (0x01)
                ok = bool(u32.SetWindowDisplayAffinity(hwnd, 0x00000011))
                if not ok:
                    ok = bool(u32.SetWindowDisplayAffinity(hwnd, 0x00000001))
                self._capture_excluded = ok
                return
            if sys.platform == "darwin":
                import ctypes
                objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
                objc.objc_msgSend.restype = ctypes.c_void_p
                objc.sel_registerName.restype = ctypes.c_void_p
                ns_view = ctypes.c_void_p(int(self.winId()))
                sel_win = objc.sel_registerName(b"window")
                objc.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                ns_win = objc.objc_msgSend(ns_view, sel_win)
                if ns_win:
                    sel_share = objc.sel_registerName(b"setSharingType:")
                    objc.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
                    objc.objc_msgSend(ns_win, sel_share, 0)  # NSWindowSharingNone
                    self._capture_excluded = True
                    return
        except Exception:
            pass
        self._capture_excluded = False

    def _apply_visual_style(self) -> None:
        self._btn_stop.setStyleSheet(
            "QPushButton { background: rgba(239,68,68,0.88); color: #FFFFFF; border: none; "
            "border-radius: 6px; padding: 0 8px; } "
            "QPushButton:hover { background: #DC2626; }"
        )
        self._lbl_text.setStyleSheet("color: #F8FAFC; background: transparent;")

    def update_settings(self, settings: Dict[str, Any]) -> None:
        old_pos = self._settings.get("indicator_pos")
        self._settings = normalize_recorder_settings(settings)
        if old_pos != self._settings.get("indicator_pos"):
            self._custom_pos = False
            self.reposition()
        self._refresh_label()

    def update_stats(self, elapsed_ms: int, fps: float, size_bytes: int, frames: int, dropped: int) -> None:
        self._elapsed_ms = max(0, int(elapsed_ms))
        self._fps = float(fps)
        self._size_bytes = max(0, int(size_bytes))
        self._frames = max(0, int(frames))
        self._dropped = max(0, int(dropped))
        self._refresh_label()

    def _refresh_label(self) -> None:
        s = self._settings
        style = s.get("indicator_style", "pill")
        parts: List[str] = []
        if style == "compact":
            parts.append(_fmt_dur(self._elapsed_ms) if s.get("show_timer", True) else "REC")
            self._btn_stop.hide()
        else:
            parts.append(f"REC {_fmt_dur(self._elapsed_ms)}" if s.get("show_timer", True) else "REC")
            if s.get("show_fps", True) and self._fps > 0.5:
                parts.append(f"{int(round(self._fps))} FPS")
            if s.get("show_size", True):
                if self._size_bytes > 0:
                    parts.append(_fmt_bytes(self._size_bytes))
                else:
                    parts.append(f"{self._frames}f")
            if s.get("show_stats", False) or style == "detailed":
                parts.append(f"{self._dropped} drop")
            self._btn_stop.show()

        self._lbl_text.setText("   " + "  ·  ".join(parts))
        old_w = self.width()
        self.adjustSize()
        if not self._custom_pos and self.width() != old_w:
            self.reposition()
        self.update()

    def reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        g = screen.availableGeometry()
        pad = 16
        pos_key = self._settings.get("indicator_pos", "top_right")
        w = max(84, self.width())
        h = max(30, self.height())
        if pos_key == "top_left":
            x, y = g.left() + pad, g.top() + pad
        elif pos_key == "bottom_left":
            x, y = g.left() + pad, g.bottom() - h - pad
        elif pos_key == "bottom_right":
            x, y = g.right() - w - pad, g.bottom() - h - pad
        else:
            x, y = g.right() - w - pad, g.top() + pad
        self.move(x, y)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        p.setBrush(QColor(11, 15, 24, 224))
        p.setPen(QPen(QColor(239, 68, 68, 210), 1.4))
        p.drawRoundedRect(r, 10.0, 10.0)

        # Pulsing red dot
        pulse = 255 if ((int(time.monotonic() * 2.0) % 2) == 0) else 120
        p.setBrush(QColor(239, 68, 68, pulse))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(15.0, r.center().y()), 4.5, 4.5)
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._custom_pos = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def _probe_avi_quick(path: str) -> Tuple[int, int, int, int, int]:
    """Quickly reads width, height, fps, frames, durationMs from AVI header without decoding frames."""
    try:
        with open(path, "rb") as f:
            hdr = f.read(160)
        if len(hdr) >= 148 and hdr[0:4] == b"RIFF" and hdr[8:12] == b"AVI ":
            uspf = struct.unpack("<I", hdr[32:36])[0]
            total_f = struct.unpack("<I", hdr[32 + 16:32 + 20])[0]
            w = struct.unpack("<I", hdr[32 + 32:32 + 36])[0]
            h = struct.unpack("<I", hdr[32 + 36:32 + 40])[0]
            fps = int(round(1_000_000.0 / uspf)) if uspf > 0 else 20
            dur_ms = int(round((total_f * uspf) / 1000.0)) if (total_f > 0 and uspf > 0) else 0
            return int(w), int(h), max(1, fps), int(total_f), int(dur_ms)
    except Exception:
        pass
    return 0, 0, 20, 0, 0


def list_instance_replays(instance_dir: str) -> List[Dict[str, Any]]:
    rdir = os.path.join(instance_dir, "lowcore_replays")
    if not os.path.isdir(rdir):
        return []
    out: List[Dict[str, Any]] = []
    try:
        entries = list(os.scandir(rdir))
    except OSError:
        return []
    for entry in entries:
        fn = entry.name
        lower = fn.lower()
        if not any(lower.endswith(ext) for ext in ALL_REPLAY_EXTS):
            continue
        try:
            if not entry.is_file():
                continue
            st = entry.stat()
            size_bytes = st.st_size
            mtime_ms = int(st.st_mtime * 1000)
        except OSError:
            continue
        fp = entry.path
        stem = os.path.splitext(fn)[0]
        ext = os.path.splitext(lower)[1].lstrip(".")
        meta_fp = os.path.join(rdir, f"{stem}.meta.json")
        meta: Dict[str, Any] = {}
        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    meta = loaded
            except Exception:
                meta = {}

        w = int(meta.get("width") or 0)
        h = int(meta.get("height") or 0)
        fps = int(meta.get("fps") or meta.get("hz") or 20)
        frames = int(meta.get("frames") or 0)
        dur_ms = int(meta.get("durationMs") or 0)
        if ext == "avi" and (frames == 0 or w == 0):
            pw, ph, pfps, pframes, pdur = _probe_avi_quick(fp)
            w = w or pw
            h = h or ph
            fps = pfps or fps
            frames = frames or pframes
            dur_ms = dur_ms or pdur

        out.append(
            {
                "file": fn,
                "ext": ext,
                "is_video": ext in ("avi", "mp4", "mkv", "webm"),
                "path": fp,
                "meta_path": meta_fp,
                "world": str(meta.get("world") or ("Screen Capture" if ext != "lcr" else "Legacy Telemetry")),
                "player": str(meta.get("player") or "Player"),
                "startedAt": int(meta.get("startedAt") or mtime_ms),
                "durationMs": dur_ms,
                "fps": fps,
                "width": w,
                "height": h,
                "frames": frames,
                "hasAudio": bool(meta.get("hasAudio", False)),
                "hits": int(meta.get("hits") or 0),
                "pops": int(meta.get("pops") or 0),
                "kills": int(meta.get("kills") or 0),
                "deaths": int(meta.get("deaths") or 0),
                "bookmarks": int(meta.get("bookmarks") or 0),
                "sizeBytes": int(meta.get("sizeBytes") or size_bytes),
                "overheadUs": int(meta.get("overheadUs") or 0),
                "droppedFrames": int(meta.get("droppedFrames") or 0),
                "eventsList": meta.get("eventsList") if isinstance(meta.get("eventsList"), list) else [],
            }
        )
    out.sort(key=lambda x: x["startedAt"], reverse=True)
    return out


class _ReplayScanWorker(QThread):
    ready = pyqtSignal(int, str, list)

    def __init__(self, seq: int, instance_dir: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.seq = seq
        self.instance_dir = instance_dir

    def run(self) -> None:
        clips = list_instance_replays(self.instance_dir) if self.instance_dir else []
        if not self.isInterruptionRequested():
            self.ready.emit(self.seq, self.instance_dir, clips)


class _ClipOpenWorker(QThread):
    ready = pyqtSignal(int, dict, object, object, str)

    def __init__(self, seq: int, clip: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.seq = seq
        self.clip = dict(clip)

    def run(self) -> None:
        ext = self.clip.get("ext", "")
        fp = self.clip["path"]
        reader = None
        first_frame: Optional[QImage] = None
        err_msg = ""
        try:
            # Sniff container header first so misnamed AVI-inside-.mp4 files load seamlessly
            hdr = b""
            try:
                with open(fp, "rb") as hf:
                    hdr = hf.read(12)
            except OSError:
                hdr = b""
            is_riff_avi = len(hdr) >= 12 and hdr[0:4] == b"RIFF" and hdr[8:12] == b"AVI "
            if is_riff_avi or ext == "avi":
                reader = AviMjpegVideo(fp, start_prefetch=True)
            elif ext in ("mp4", "mkv", "webm"):
                if _find_ffmpeg():
                    reader = FfmpegVideoReader(fp)
                else:
                    reader = OpenCvVideoReader(fp)
        except Exception as exc:
            err_msg = f"Could not read video frames ({exc}). Click 'Open Video' below to launch it in your media player."
            reader = None

        if self.isInterruptionRequested():
            if reader is not None:
                try:
                    reader.close()
                except Exception:
                    pass
            return

        if reader is not None:
            try:
                first_frame = reader.get_frame(0)
            except Exception:
                first_frame = None
        self.ready.emit(self.seq, self.clip, reader, first_frame, err_msg)


class ReplayVideoPlayerWidget(QWidget):
    """High-efficiency video viewport caching scaled QPixmap per frame to eliminate GUI CPU spikes."""

    toggle_play_requested = pyqtSignal()

    def __init__(self, theme: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = dict(theme)
        self._frame_img: Optional[QImage] = None
        self._scaled_pm: Optional[QPixmap] = None
        self._scaled_sig: Optional[Tuple[int, int, int, bool]] = None
        self._clip_meta: Optional[Dict[str, Any]] = None
        self._events: List[Dict[str, Any]] = []
        self._time_ms: int = 0
        self._status_msg: str = ""
        self._is_playing: bool = False
        self._is_recording: bool = False
        self._rec_elapsed_ms: int = 0
        self._rec_frames: int = 0
        self.setMinimumHeight(290)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = dict(theme)
        self.update()

    def set_playing(self, playing: bool) -> None:
        if self._is_playing != bool(playing):
            self._is_playing = bool(playing)
            if not self._is_playing:
                self._scaled_sig = None  # Refresh crisp frame when paused
                self.update()

    def set_clip(self, clip: Optional[Dict[str, Any]], events: Optional[List[Dict[str, Any]]] = None, status_msg: str = "") -> None:
        self._clip_meta = clip
        self._events = list(events or [])
        self._status_msg = status_msg
        if clip is None:
            self._frame_img = None
            self._scaled_pm = None
            self._scaled_sig = None
        self.update()

    def set_frame(self, img: Optional[QImage], t_ms: int = 0) -> None:
        self._frame_img = img
        self._time_ms = max(0, int(t_ms))
        self.update()

    def set_live_recording(self, active: bool, elapsed_ms: int = 0, frames: int = 0, preview: Optional[QImage] = None) -> None:
        self._is_recording = bool(active)
        self._rec_elapsed_ms = max(0, int(elapsed_ms))
        self._rec_frames = max(0, int(frames))
        if active and preview is not None and not preview.isNull():
            self._frame_img = preview
        elif not active and self._clip_meta is None:
            self._frame_img = None
            self._scaled_pm = None
            self._scaled_sig = None
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_play_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _get_display_pixmap(self, target_w: int, target_h: int) -> Optional[QPixmap]:
        img = self._frame_img
        if img is None or img.isNull() or target_w < 8 or target_h < 8:
            return None
        smooth = not self._is_playing and not self._is_recording
        sig = (img.cacheKey(), target_w, target_h, smooth)
        if sig == self._scaled_sig and self._scaled_pm is not None:
            return self._scaled_pm
        mode = Qt.TransformationMode.SmoothTransformation if smooth else Qt.TransformationMode.FastTransformation
        scaled_img = img.scaled(target_w, target_h, Qt.AspectRatioMode.IgnoreAspectRatio, mode)
        pm = QPixmap.fromImage(scaled_img)
        self._scaled_pm = pm
        self._scaled_sig = sig
        return pm

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        ac = str(self._theme.get("accent", "#10B981"))
        bd = str(self._theme.get("border", "#1F2937"))
        sub = str(self._theme.get("text_sub", "#94A3B8"))

        path = QPainterPath()
        path.addRoundedRect(r, 12.0, 12.0)
        p.fillPath(path, QColor("#070A0F"))
        p.save()
        p.setClipPath(path)

        if self._frame_img is not None and not self._frame_img.isNull():
            iw = self._frame_img.width()
            ih = self._frame_img.height()
            if iw > 0 and ih > 0:
                scale = min(r.width() / float(iw), r.height() / float(ih))
                dw = max(8, int(round(iw * scale)))
                dh = max(8, int(round(ih * scale)))
                dx = r.left() + (r.width() - dw) * 0.5
                dy = r.top() + (r.height() - dh) * 0.5
                pm = self._get_display_pixmap(dw, dh)
                if pm is not None:
                    p.drawPixmap(int(round(dx)), int(round(dy)), pm)

            if not self._is_recording:
                active_evs = [
                    ev for ev in self._events
                    if 0 <= (self._time_ms - int(ev.get("t", 0))) <= 1600
                ]
                if active_evs:
                    ev = active_evs[-1]
                    ecol = _hcol(EV_COLORS.get(int(ev.get("type", 5)), ac), 235)
                    lbl_txt = f"{ev.get('kind', 'EVENT')} · {ev.get('label', '')}"
                    p.setFont(_rfont(9, 800))
                    fm = p.fontMetrics()
                    bw = min(r.width() - 32.0, fm.horizontalAdvance(lbl_txt) + 22.0)
                    brect = QRectF(r.left() + 14.0, r.top() + 14.0, bw, 28.0)
                    p.setBrush(QColor(10, 14, 22, 205))
                    p.setPen(QPen(ecol, 1.4))
                    p.drawRoundedRect(brect, 8.0, 8.0)
                    p.setPen(ecol)
                    p.drawText(brect.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, lbl_txt)

            if self._clip_meta and not self._is_recording:
                w = self._clip_meta.get("width") or self._frame_img.width()
                h = self._clip_meta.get("height") or self._frame_img.height()
                fps = self._clip_meta.get("fps", 20)
                info_txt = f"{self._clip_meta.get('file', '')} · {w}x{h} · {fps} FPS · Double-click to Play/Pause"
                p.setFont(_rfont(8, 600))
                p.setPen(QColor(226, 232, 240, 190))
                p.drawText(QPointF(r.left() + 14.0, r.bottom() - 10.0), info_txt)
        else:
            p.setPen(_hcol(sub, 205))
            p.setFont(_rfont(10, 600))
            msg = self._status_msg or (
                "No video clip loaded yet.\n\n"
                "Click 'Record Screen' at top-right to capture your screen right now,\n"
                "or press Right Shift inside Minecraft -> Replays -> Start REC to record gameplay video."
            )
            p.drawText(r.adjusted(28, 20, -28, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, msg)

        if self._is_recording:
            badge_txt = f"REC  {_fmt_dur(self._rec_elapsed_ms)}  ·  {self._rec_frames} frames  ·  Capturing Screen (Indicator Excluded)"
            p.setFont(_rfont(9, 800))
            bw = p.fontMetrics().horizontalAdvance(badge_txt) + 34.0
            brect = QRectF(r.left() + 14.0, r.top() + 14.0, bw, 30.0)
            p.setBrush(QColor(15, 20, 30, 225))
            p.setPen(QPen(QColor("#EF4444"), 1.5))
            p.drawRoundedRect(brect, 9.0, 9.0)
            p.setBrush(QColor("#EF4444"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(brect.left() + 14.0, brect.center().y()), 4.5, 4.5)
            p.setPen(QColor("#F8FAFC"))
            p.drawText(brect.adjusted(24, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, badge_txt)

        p.restore()
        p.setPen(QPen(_hcol("#EF4444" if self._is_recording else bd), 1.4 if self._is_recording else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class ReplayVaultView(QWidget):
    """Free Screen Replay Vault — Lightweight playback, OBS-style custom options & unrecorded indicator."""

    toast_requested = pyqtSignal(str)

    def __init__(
        self,
        get_instances: Callable[[], List[Dict[str, Any]]],
        get_active_instance: Callable[[], Dict[str, Any]],
        theme: Dict[str, Any],
        icon_fn: Callable[[str, str, int], QPixmap],
        cfg_mgr: Any = None,
        save_cfg_fn: Optional[Callable[[Any], None]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._get_instances = get_instances
        self._get_active_instance = get_active_instance
        self._theme = dict(theme)
        self._icon_fn = icon_fn
        self._cfg = cfg_mgr
        self._save_cfg_fn = save_cfg_fn
        raw_rs = (cfg_mgr.get("recorder_settings") if hasattr(cfg_mgr, "get") else None) if cfg_mgr is not None else None
        self._rec_settings: Dict[str, Any] = normalize_recorder_settings(raw_rs)
        self._syncing_opts = False

        self._current_instance_dir: str = ""
        self._clips: List[Dict[str, Any]] = []
        self._selected_clip: Optional[Dict[str, Any]] = None
        self._reader: Any = None
        self._playing: bool = False
        self._speed: float = 1.0
        self._playhead_ms: int = 0
        self._play_anchor_mono: float = 0.0
        self._play_anchor_ms: int = 0
        self._duration_ms: int = 0
        self._last_drawn_frame: int = -1
        self._scrubbing: bool = False
        self._recorder: Optional[LauncherScreenRecorder] = None
        self._indicator: Optional[RecordingIndicatorOverlay] = None
        self._last_preview_push_ts: float = 0.0
        self._scan_seq: int = 0
        self._open_seq: int = 0
        self._scan_worker: Optional[_ReplayScanWorker] = None
        self._open_worker: Optional[_ClipOpenWorker] = None
        self._pending_select_file: str = ""
        self.setObjectName("replayVaultRoot")

        self._play_timer = QTimer(self)
        self._play_timer.setInterval(16)
        self._play_timer.timeout.connect(self._on_play_tick)

        self._rec_timer = QTimer(self)
        self._rec_timer.setSingleShot(True)
        self._rec_timer.timeout.connect(self._on_rec_tick)

        self._audio_muted = False
        self._audio_player = None
        self._audio_output = None
        if HAS_QT_MEDIA and QMediaPlayer is not None and QAudioOutput is not None:
            try:
                self._audio_output = QAudioOutput(self)
                self._audio_output.setVolume(1.0)
                self._audio_player = QMediaPlayer(self)
                self._audio_player.setAudioOutput(self._audio_output)
            except Exception:
                self._audio_player = None
                self._audio_output = None

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 18, 32, 22)
        root.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        t_row = QHBoxLayout()
        t_row.setSpacing(10)
        self._title_lbl = QLabel("Screen Replay Vault")
        self._title_lbl.setFont(_rfont(22, 800))
        t_row.addWidget(self._title_lbl)

        self._free_badge = QLabel("FREE FOR ALL")
        self._free_badge.setFont(_rfont(8, 800))
        t_row.addWidget(self._free_badge)
        t_row.addStretch(1)
        t_col.addLayout(t_row)

        self._sub_lbl = QLabel(
            "Zero-lag Motion-JPEG screen recorder & player — customize capture presets and an unrecorded REC indicator."
        )
        self._sub_lbl.setWordWrap(True)
        self._sub_lbl.setFont(_rfont(9, 500))
        t_col.addWidget(self._sub_lbl)
        hdr.addLayout(t_col, 1)

        self.inst_cb = AnimatedDropdown(self._theme)
        self.inst_cb.setMinimumWidth(176)
        self.inst_cb.setFixedHeight(36)
        self.inst_cb.currentIndexChanged.connect(self._on_instance_picked)
        hdr.addWidget(self.inst_cb)

        self.btn_rec_settings = QPushButton("Recorder Options")
        self.btn_rec_settings.setCheckable(True)
        self.btn_rec_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_rec_settings.setFixedHeight(36)
        self.btn_rec_settings.clicked.connect(self._toggle_settings_drawer)
        hdr.addWidget(self.btn_rec_settings)

        self.btn_record = QPushButton("Record Screen")
        self.btn_record.setObjectName("replayPrimaryBtn")
        self.btn_record.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_record.setFixedHeight(36)
        self.btn_record.clicked.connect(self._toggle_screen_recording)
        hdr.addWidget(self.btn_record)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setFixedHeight(36)
        self.btn_refresh.clicked.connect(lambda: self.refresh(reload_instances=True))
        hdr.addWidget(self.btn_refresh)

        self.btn_open_dir = QPushButton("Open Folder")
        self.btn_open_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_dir.setFixedHeight(36)
        self.btn_open_dir.clicked.connect(self._open_replays_folder)
        hdr.addWidget(self.btn_open_dir)
        root.addLayout(hdr)

        # Collapsible OBS-style Recorder Options Drawer
        self._opts_card = QFrame()
        self._opts_card.setObjectName("replayCard")
        oc_l = QVBoxLayout(self._opts_card)
        oc_l.setContentsMargins(16, 12, 16, 12)
        oc_l.setSpacing(10)

        og = QGridLayout()
        og.setHorizontalSpacing(14)
        og.setVerticalSpacing(8)

        self._opt_labels: List[QLabel] = []

        def _add_opt_dd(row_i: int, col: int, caption: str, items: List[Tuple[str, Any]]) -> AnimatedDropdown:
            lbl = QLabel(caption)
            lbl.setFont(_rfont(8, 700))
            self._opt_labels.append(lbl)
            dd = AnimatedDropdown(self._theme)
            dd.setFixedHeight(32)
            for label_s, data_v in items:
                dd.addItem(label_s, data_v)
            og.addWidget(lbl, row_i * 2, col)
            og.addWidget(dd, row_i * 2 + 1, col)
            return dd

        self.dd_fps = _add_opt_dd(0, 0, "CAPTURE FPS", [
            ("15 FPS (Ultra Light)", 15),
            ("20 FPS (Low Overhead)", 20),
            ("30 FPS (Smooth)", 30),
            ("60 FPS (Pro)", 60),
        ])
        self.dd_res = _add_opt_dd(0, 1, "RESOLUTION", [
            ("480p (Lightweight)", 480),
            ("720p HD (Balanced)", 720),
            ("1080p Full HD", 1080),
            ("Native Window/Screen", 0),
        ])
        self.dd_qual = _add_opt_dd(0, 2, "COMPRESSION QUALITY", [
            ("Light (65% — Smallest)", 65),
            ("Balanced (78%)", 78),
            ("High (88%)", 88),
            ("Ultra (95% — Max Crisp)", 95),
        ])
        self.dd_format = _add_opt_dd(0, 3, "OUTPUT FORMAT", [
            ("MP4 (H.264 + AAC)", "mp4"),
            ("AVI (Zero-Lag MJPEG)", "avi"),
            ("MKV (Matroska)", "mkv"),
        ])

        self.dd_audio_src = _add_opt_dd(1, 0, "AUDIO SOURCE", [
            ("Microphone", "mic"),
            ("Desktop Audio", "system"),
            ("Mic + Desktop", "both"),
            ("Muted (Video Only)", "none"),
        ])
        self.dd_audio_bitrate = _add_opt_dd(1, 1, "AUDIO BITRATE", [
            ("128 kbps (Compact)", 128),
            ("192 kbps (Standard)", 192),
            ("256 kbps (High)", 256),
            ("320 kbps (Studio)", 320),
        ])
        self.dd_ind_pos = _add_opt_dd(1, 2, "REC INDICATOR CORNER", [
            ("Top Right", "top_right"),
            ("Top Left", "top_left"),
            ("Bottom Right", "bottom_right"),
            ("Bottom Left", "bottom_left"),
        ])
        self.dd_ind_style = _add_opt_dd(1, 3, "INDICATOR STYLE", [
            ("HUD Pill Badge", "pill"),
            ("Compact Timer", "compact"),
            ("Detailed Studio", "detailed"),
        ])
        oc_l.addLayout(og)

        sw_grid = QGridLayout()
        sw_grid.setHorizontalSpacing(18)
        sw_grid.setVerticalSpacing(6)
        self._opt_switches: List[AnimatedToggleSwitch] = []

        def _make_switch(row_i: int, col_i: int, txt: str) -> AnimatedToggleSwitch:
            sw = AnimatedToggleSwitch(txt, self._theme)
            self._opt_switches.append(sw)
            sw_grid.addWidget(sw, row_i, col_i)
            return sw

        self.sw_audio_enabled = _make_switch(0, 0, "Record Audio")
        self.sw_capture_cursor = _make_switch(0, 1, "Capture Mouse Cursor")
        self.sw_bg_rec = _make_switch(0, 2, "Record Across Tabs")
        self.sw_live_prev = _make_switch(0, 3, "Live Preview")

        self.sw_show_ind = _make_switch(1, 0, "Unrecorded REC HUD")
        self.sw_ind_timer = _make_switch(1, 1, "HUD Timer")
        self.sw_ind_fps = _make_switch(1, 2, "HUD FPS")
        self.sw_ind_size = _make_switch(1, 3, "HUD Size / Frames")

        self.sw_ind_stats = _make_switch(2, 0, "HUD Dropped Stats")
        self.sw_auto_rec = _make_switch(2, 1, "In-Game Auto-Record")
        oc_l.addLayout(sw_grid)

        self._opts_hint = QLabel(
            "Settings sync automatically to Minecraft (config/lowcore_recorder.json). "
            "The live REC indicator is excluded from captured video frames both on desktop and in-game."
        )
        self._opts_hint.setWordWrap(True)
        self._opts_hint.setFont(_rfont(8, 500))
        oc_l.addWidget(self._opts_hint)
        self._opts_card.hide()
        root.addWidget(self._opts_card)

        self._sync_options_ui()
        for dd in (
            self.dd_fps, self.dd_res, self.dd_qual, self.dd_format,
            self.dd_audio_src, self.dd_audio_bitrate, self.dd_ind_pos, self.dd_ind_style,
        ):
            dd.currentIndexChanged.connect(lambda _i=0: self._on_recorder_option_changed())
        for sw in self._opt_switches:
            sw.toggled.connect(lambda _c=False: self._on_recorder_option_changed())

        # Body Split: Clips Sidebar + Video Stage & Controls
        body = QHBoxLayout()
        body.setSpacing(14)

        left_card = QFrame()
        left_card.setObjectName("replayCard")
        left_card.setFixedWidth(308)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(14, 14, 14, 14)
        ll.setSpacing(10)

        lhdr = QHBoxLayout()
        self._clips_hdr = QLabel("SAVED VIDEOS (0)")
        self._clips_hdr.setFont(_rfont(9, 800))
        lhdr.addWidget(self._clips_hdr, 1)
        ll.addLayout(lhdr)

        self._clips_scroll = QScrollArea()
        self._clips_scroll.setWidgetResizable(True)
        self._clips_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._clips_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._clips_scroll.viewport().setAutoFillBackground(False)

        self._clips_host = QWidget()
        self._clips_host.setStyleSheet("background: transparent;")
        self._clips_box = QVBoxLayout(self._clips_host)
        self._clips_box.setContentsMargins(2, 4, 6, 4)
        self._clips_box.setSpacing(8)
        self._clips_scroll.setWidget(self._clips_host)
        ll.addWidget(self._clips_scroll, 1)
        body.addWidget(left_card)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(10)
        self._metric_vals: Dict[str, QLabel] = {}
        self._metric_keys: Dict[str, QLabel] = {}
        for mk, title in (
            ("dur", "DURATION & FPS"),
            ("res", "RESOLUTION & FRAMES"),
            ("combat", "KILLS / POPS / HITS"),
            ("overhead", "CAPTURE OVERHEAD"),
        ):
            mc = QFrame()
            mc.setObjectName("replayMetricCard")
            ml = QVBoxLayout(mc)
            ml.setContentsMargins(12, 9, 12, 9)
            ml.setSpacing(2)
            kl = QLabel(title)
            kl.setFont(_rfont(7, 800))
            vl = QLabel("--")
            vl.setFont(_rfont(11, 800))
            ml.addWidget(kl)
            ml.addWidget(vl)
            self._metric_keys[mk] = kl
            self._metric_vals[mk] = vl
            metrics_row.addWidget(mc, 1)
        right_col.addLayout(metrics_row)

        self.player = ReplayVideoPlayerWidget(self._theme)
        self.player.toggle_play_requested.connect(self._toggle_play)
        right_col.addWidget(self.player, 1)

        trans_card = QFrame()
        trans_card.setObjectName("replayCard")
        tl = QVBoxLayout(trans_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(10)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)
        self.btn_play = QPushButton("Play")
        self.btn_play.setObjectName("replayPrimaryBtn")
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.setFixedHeight(32)
        self.btn_play.setFixedWidth(84)
        self.btn_play.clicked.connect(self._toggle_play)
        ctrl_row.addWidget(self.btn_play)

        self.btn_speed = QPushButton("1.0x")
        self.btn_speed.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_speed.setFixedHeight(32)
        self.btn_speed.clicked.connect(self._cycle_speed)
        ctrl_row.addWidget(self.btn_speed)

        self.btn_mute = QPushButton("Audio On")
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.setFixedHeight(32)
        self.btn_mute.clicked.connect(self._toggle_mute)
        if not HAS_QT_MEDIA:
            self.btn_mute.hide()
        ctrl_row.addWidget(self.btn_mute)

        self.scrub = QSlider(Qt.Orientation.Horizontal)
        self.scrub.setRange(0, 1000)
        self.scrub.sliderPressed.connect(self._on_scrub_start)
        self.scrub.sliderMoved.connect(self._on_scrub_moved)
        self.scrub.sliderReleased.connect(self._on_scrub_end)
        ctrl_row.addWidget(self.scrub, 1)

        self.time_lbl = QLabel("00:00 / 00:00")
        self.time_lbl.setFont(_rfont(9, 700))
        ctrl_row.addWidget(self.time_lbl)

        self.btn_open_video = QPushButton("Open Video")
        self.btn_open_video.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_video.setFixedHeight(32)
        self.btn_open_video.clicked.connect(self._open_selected_video)
        ctrl_row.addWidget(self.btn_open_video)

        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setObjectName("replayDangerBtn")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setFixedHeight(32)
        self.btn_delete.clicked.connect(self._delete_selected_clip)
        ctrl_row.addWidget(self.btn_delete)
        tl.addLayout(ctrl_row)

        ev_hdr_row = QHBoxLayout()
        self._ev_hdr = QLabel("TIMELINE MARKERS (CLICK TO JUMP)")
        self._ev_hdr.setFont(_rfont(7, 800))
        ev_hdr_row.addWidget(self._ev_hdr)
        tl.addLayout(ev_hdr_row)

        ev_scroll = QScrollArea()
        ev_scroll.setFixedHeight(44)
        ev_scroll.setWidgetResizable(True)
        ev_scroll.setFrameShape(QFrame.Shape.NoFrame)
        ev_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        ev_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        ev_scroll.viewport().setAutoFillBackground(False)

        self._ev_host = QWidget()
        self._ev_host.setStyleSheet("background: transparent;")
        self._ev_row = QHBoxLayout(self._ev_host)
        self._ev_row.setContentsMargins(0, 0, 0, 2)
        self._ev_row.setSpacing(6)
        self._ev_row.setAlignment(Qt.AlignmentFlag.AlignLeft)
        ev_scroll.setWidget(self._ev_host)
        tl.addWidget(ev_scroll)

        right_col.addWidget(trans_card)
        body.addLayout(right_col, 1)
        root.addLayout(body, 1)

        self.set_theme(self._theme)

    def _sync_options_ui(self) -> None:
        self._syncing_opts = True
        try:
            s = self._rec_settings
            for dd, val in (
                (self.dd_fps, s["fps"]),
                (self.dd_res, s["resolution"]),
                (self.dd_qual, s["quality"]),
                (self.dd_format, s["video_format"]),
                (self.dd_audio_src, s["audio_source"]),
                (self.dd_audio_bitrate, s["audio_bitrate"]),
                (self.dd_ind_pos, s["indicator_pos"]),
                (self.dd_ind_style, s["indicator_style"]),
            ):
                idx = dd.findData(val)
                if idx >= 0:
                    dd.setCurrentIndex(idx)
            self.sw_audio_enabled.setChecked(bool(s["audio_enabled"]))
            self.sw_capture_cursor.setChecked(bool(s["capture_cursor"]))
            self.sw_show_ind.setChecked(bool(s["show_indicator"]))
            self.sw_ind_timer.setChecked(bool(s["show_timer"]))
            self.sw_ind_fps.setChecked(bool(s["show_fps"]))
            self.sw_ind_size.setChecked(bool(s["show_size"]))
            self.sw_ind_stats.setChecked(bool(s["show_stats"]))
            self.sw_bg_rec.setChecked(bool(s["background_rec"]))
            self.sw_live_prev.setChecked(bool(s["live_preview"]))
            self.sw_auto_rec.setChecked(bool(s["auto_record"]))
        finally:
            self._syncing_opts = False

    def _toggle_settings_drawer(self) -> None:
        self._opts_card.setVisible(self.btn_rec_settings.isChecked())

    def _on_recorder_option_changed(self) -> None:
        if self._syncing_opts:
            return
        audio_src = str(self.dd_audio_src.currentData() or "mic")
        audio_on = self.sw_audio_enabled.isChecked()
        if not audio_on and audio_src != "none":
            pass
        elif audio_src == "none" and audio_on and self.sender() is self.dd_audio_src:
            audio_on = False
            self._syncing_opts = True
            self.sw_audio_enabled.setChecked(False)
            self._syncing_opts = False
        elif audio_src == "none" and audio_on and self.sender() is self.sw_audio_enabled:
            audio_src = "mic"
            self._syncing_opts = True
            idx = self.dd_audio_src.findData("mic")
            if idx >= 0:
                self.dd_audio_src.setCurrentIndex(idx)
            self._syncing_opts = False

        self._rec_settings = normalize_recorder_settings({
            "fps": self.dd_fps.currentData(),
            "resolution": self.dd_res.currentData(),
            "quality": self.dd_qual.currentData(),
            "video_format": self.dd_format.currentData(),
            "audio_enabled": audio_on,
            "audio_source": audio_src,
            "audio_bitrate": self.dd_audio_bitrate.currentData(),
            "capture_cursor": self.sw_capture_cursor.isChecked(),
            "indicator_pos": self.dd_ind_pos.currentData(),
            "indicator_style": self.dd_ind_style.currentData(),
            "show_indicator": self.sw_show_ind.isChecked(),
            "show_timer": self.sw_ind_timer.isChecked(),
            "show_fps": self.sw_ind_fps.isChecked(),
            "show_size": self.sw_ind_size.isChecked(),
            "show_stats": self.sw_ind_stats.isChecked(),
            "background_rec": self.sw_bg_rec.isChecked(),
            "live_preview": self.sw_live_prev.isChecked(),
            "auto_record": self.sw_auto_rec.isChecked(),
        })
        if self._cfg is not None:
            try:
                if self._save_cfg_fn is not None and hasattr(self._cfg, "data"):
                    self._cfg.data["recorder_settings"] = dict(self._rec_settings)
                    self._save_cfg_fn(self._cfg)
                elif hasattr(self._cfg, "set"):
                    self._cfg.set("recorder_settings", dict(self._rec_settings))
            except Exception:
                pass
        try:
            sync_recorder_settings_to_instances(self._rec_settings, self._get_instances() or [])
        except Exception:
            pass
        if self._recorder is not None:
            if self._rec_settings["show_indicator"]:
                if self._indicator is None:
                    self._show_indicator_overlay()
                if self._indicator is not None:
                    self._indicator.update_settings(self._rec_settings)
            elif self._indicator is not None:
                self._indicator.hide()

    def apply_language(self) -> None:
        pass

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._playing:
            self._playing = False
            self.player.set_playing(False)
            self._play_timer.stop()
            self._pause_audio()
            self.btn_play.setText("Play")
        # Pause video preview repaints while tab is hidden, but keep background screen recording if enabled!
        if self._recorder is not None and not self._rec_settings.get("background_rec", True):
            self._stop_screen_recording(silent=False)

    def shutdown_workers(self) -> None:
        self._play_timer.stop()
        self._playing = False
        self._stop_audio()
        if self._recorder is not None:
            self._stop_screen_recording(silent=True)
        self._hide_indicator_overlay()
        self._close_reader()
        for attr in ("_scan_worker", "_open_worker"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.requestInterruption()
                    if w.isRunning():
                        w.wait(500)
                except RuntimeError:
                    pass
                setattr(self, attr, None)

    def _close_reader(self) -> None:
        self._stop_audio()
        if self._reader is not None:
            try:
                self._reader.close()
            except Exception:
                pass
            self._reader = None
        self._last_drawn_frame = -1

    def set_theme(self, theme: Dict[str, Any]) -> None:
        self._theme = dict(theme)
        t = self._theme
        ac = str(t.get("accent", "#10B981"))
        ink = str(t.get("accent_text") or "#04130D")
        bg_card = str(t.get("card_bg", "#121721"))
        in_bg = str(t.get("input_bg", "#0D1117"))
        bd = str(t.get("border", "#1F2937"))
        txt = str(t.get("text", "#F8FAFC"))
        sub = str(t.get("text_sub", "#94A3B8"))
        pill = str(t.get("pill_bg", "#161D29"))
        pill_h = str(t.get("pill_hover", "#1E293B"))

        self._title_lbl.setStyleSheet(f"color: {txt}; background: transparent;")
        self._sub_lbl.setStyleSheet(f"color: {sub}; background: transparent;")
        self._clips_hdr.setStyleSheet(f"color: {sub}; background: transparent; letter-spacing: 0.6px;")
        self._ev_hdr.setStyleSheet(f"color: {sub}; background: transparent; letter-spacing: 0.6px;")
        self._opts_hint.setStyleSheet(f"color: {sub}; background: transparent;")
        self.time_lbl.setStyleSheet(f"color: {txt}; background: transparent;")
        self._free_badge.setStyleSheet(
            f"color: {ac}; background: {_rgba_css(ac, 0.16)}; border: 1px solid {_rgba_css(ac, 0.48)}; "
            f"border-radius: 8px; padding: 3px 10px;"
        )
        for kl in self._metric_keys.values():
            kl.setStyleSheet(f"color: {sub}; background: transparent; letter-spacing: 0.5px;")
        for vl in self._metric_vals.values():
            vl.setStyleSheet(f"color: {txt}; background: transparent;")
        for ol in self._opt_labels:
            ol.setStyleSheet(f"color: {sub}; background: transparent; letter-spacing: 0.5px;")
        for sw in self._opt_switches:
            sw.set_theme(t)

        for dd in (
            self.inst_cb, self.dd_fps, self.dd_res, self.dd_qual, self.dd_format,
            self.dd_audio_src, self.dd_audio_bitrate, self.dd_ind_pos, self.dd_ind_style,
        ):
            dd.set_theme(t)
        self.player.set_theme(t)

        self.setStyleSheet(
            f"QWidget#replayVaultRoot {{ background: transparent; }}"
            f"QFrame#replayCard {{ background: {bg_card}; border: 1px solid {bd}; border-radius: 14px; }}"
            f"QFrame#replayMetricCard {{ background: {bg_card}; border: 1px solid {bd}; border-radius: 11px; }}"
            f"QFrame#clipItem {{ background: {in_bg}; border: 1px solid {bd}; border-radius: 10px; }}"
            f"QFrame#clipItemActive {{ background: {_rgba_css(ac, 0.12)}; border: 1.5px solid {_rgba_css(ac, 0.72)}; border-radius: 10px; }}"
            f"QPushButton {{ background: {pill}; color: {txt}; border: 1px solid {bd}; border-radius: 9px; padding: 0 13px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {pill_h}; border-color: {_rgba_css(ac, 0.45)}; }}"
            f"QPushButton:checked {{ background: {_rgba_css(ac, 0.2)}; color: {ac}; border-color: {_rgba_css(ac, 0.6)}; }}"
            f"QPushButton#replayPrimaryBtn {{ background: {ac}; color: {ink}; border: none; font-weight: 800; }}"
            f"QPushButton#replayDangerBtn {{ background: rgba(239,68,68,0.14); color: #FCA5A5; border: 1px solid rgba(239,68,68,0.42); font-weight: 700; }}"
            f"QPushButton#replayDangerBtn:hover {{ background: rgba(239,68,68,0.28); color: #FFFFFF; }}"
        )
        self._render_clip_list()

    def refresh(self, reload_instances: bool = True, select_file: str = "") -> None:
        if reload_instances:
            instances = self._get_instances() or []
            active = self._get_active_instance() or {}
            active_path = str(active.get("path") or "")
            self.inst_cb.blockSignals(True)
            self.inst_cb.clear()
            sel_idx = 0
            for i, inst in enumerate(instances):
                name = str(inst.get("name") or f"Instance {i + 1}")
                ver = str(inst.get("version") or "")
                ip = str(inst.get("path") or "")
                self.inst_cb.addItem(f"{name} ({ver})" if ver else name, ip)
                if active_path and ip == active_path:
                    sel_idx = i
            if self.inst_cb.count() > 0:
                self.inst_cb.setCurrentIndex(sel_idx)
                self._current_instance_dir = str(self.inst_cb.currentData() or "")
            else:
                self._current_instance_dir = active_path
            self.inst_cb.blockSignals(False)

        self._pending_select_file = select_file
        self._scan_seq += 1
        seq = self._scan_seq
        prev = self._scan_worker
        if prev is not None:
            try:
                prev.requestInterruption()
            except RuntimeError:
                pass
        w = _ReplayScanWorker(seq, self._current_instance_dir, self)
        self._scan_worker = w

        def _cleanup(worker=w) -> None:
            if self._scan_worker is worker:
                self._scan_worker = None
            worker.deleteLater()

        w.ready.connect(self._on_scan_ready)
        w.finished.connect(_cleanup)
        w.start()

    def _on_scan_ready(self, seq: int, scanned_dir: str, clips: list) -> None:
        if seq != self._scan_seq or scanned_dir != self._current_instance_dir:
            return
        self._clips = list(clips or [])
        self._clips_hdr.setText(f"SAVED VIDEOS ({len(self._clips)})")

        sel_file = self._pending_select_file
        self._pending_select_file = ""
        if sel_file:
            found = next((c for c in self._clips if c["path"] == sel_file or c["file"] == sel_file), None)
            if found:
                self._select_clip(found)
                self._render_clip_list()
                return

        if self._selected_clip:
            still = next((c for c in self._clips if c["path"] == self._selected_clip["path"]), None)
            self._selected_clip = still

        if not self._selected_clip and self._clips:
            first_vid = next((c for c in self._clips if c.get("is_video")), self._clips[0])
            self._select_clip(first_vid)
        elif not self._clips and self._recorder is None:
            self._selected_clip = None
            self._close_reader()
            self.player.set_clip(None)
            self._clear_playback_ui()
        self._render_clip_list()

    def _on_instance_picked(self, idx: int) -> None:
        self._current_instance_dir = str(self.inst_cb.itemData(idx) or "")
        self._selected_clip = None
        self.refresh(reload_instances=False)

    def _clear_playback_ui(self) -> None:
        self._playing = False
        self.player.set_playing(False)
        self._play_timer.stop()
        self.btn_play.setText("Play")
        self._playhead_ms = 0
        self._duration_ms = 0
        self.scrub.setValue(0)
        self.time_lbl.setText("00:00 / 00:00")
        for vl in self._metric_vals.values():
            vl.setText("--")
        while self._ev_row.count():
            it = self._ev_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _render_clip_list(self) -> None:
        t = self._theme
        ac = str(t.get("accent", "#10B981"))
        txt = str(t.get("text", "#F8FAFC"))
        sub = str(t.get("text_sub", "#94A3B8"))
        while self._clips_box.count():
            it = self._clips_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not self._clips:
            bd = str(t.get("border", "#243044"))
            empty_card = QFrame()
            empty_card.setStyleSheet(
                f"QFrame {{ background: rgba(255,255,255,0.025); border: 1px dashed {bd}; border-radius: 10px; }}"
            )
            empty_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            el = QVBoxLayout(empty_card)
            el.setContentsMargins(14, 14, 14, 16)
            el.setSpacing(8)

            e_title = QLabel("No recorded videos yet.")
            e_title.setWordWrap(True)
            e_title.setFont(_rfont(9, 700))
            e_title.setStyleSheet(f"color: {txt}; background: transparent; border: none;")
            e_title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            e_title.setMinimumHeight(max(20, e_title.heightForWidth(228) + 4))
            el.addWidget(e_title)

            e_body = QLabel(
                "Click 'Record Screen' at top-right to record your screen now, "
                "or open LowCore in-game (Right Shift) -> Replays -> Start REC."
            )
            e_body.setWordWrap(True)
            e_body.setFont(_rfont(9, 500))
            e_body.setStyleSheet(f"color: {sub}; background: transparent; border: none;")
            e_body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            e_body.setMinimumHeight(max(44, e_body.heightForWidth(228) + 8))
            el.addWidget(e_body)

            self._clips_box.addWidget(empty_card)
            self._clips_box.addStretch(1)
            return

        sel_path = self._selected_clip["path"] if self._selected_clip else ""
        for clip in self._clips:
            is_sel = clip["path"] == sel_path
            card = QFrame()
            card.setObjectName("clipItemActive" if is_sel else "clipItem")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(11, 9, 11, 9)
            cl.setSpacing(4)

            top = QHBoxLayout()
            fmt_tag = "AVI" if clip["ext"] == "avi" else ("LEGACY" if clip["ext"] == "lcr" else clip["ext"].upper())
            title = QLabel(f"[{fmt_tag}] {clip['world']} · {_fmt_dur(clip['durationMs'])}")
            title.setFont(_rfont(9, 800))
            title.setStyleSheet(f"color: {txt}; background: transparent; border: none;")
            top.addWidget(title, 1)

            sz = QLabel(_fmt_bytes(clip["sizeBytes"]))
            sz.setFont(_rfont(8, 700))
            sz.setStyleSheet(f"color: {ac if is_sel else sub}; background: transparent; border: none;")
            top.addWidget(sz)
            cl.addLayout(top)

            dt_str = ""
            if clip["startedAt"] > 0:
                try:
                    dt_str = datetime.datetime.fromtimestamp(clip["startedAt"] / 1000.0).strftime("%b %d, %H:%M")
                except Exception:
                    dt_str = ""
            res_txt = f"{clip['width']}x{clip['height']}" if clip["width"] > 0 else f"{clip['frames']}f"
            line2 = QLabel(
                f"{dt_str + ' · ' if dt_str else ''}{res_txt} · {clip['fps']}fps · {clip['kills']}K · {clip['pops']}P"
            )
            line2.setFont(_rfont(8, 500))
            line2.setStyleSheet(f"color: {sub}; background: transparent; border: none;")
            cl.addWidget(line2)

            card.mousePressEvent = lambda _e, c=clip: self._select_clip(c)
            self._clips_box.addWidget(card)
        self._clips_box.addStretch(1)

    def _select_clip(self, clip: Dict[str, Any]) -> None:
        self._selected_clip = clip
        self._playing = False
        self.player.set_playing(False)
        self._play_timer.stop()
        self.btn_play.setText("Play")
        self._close_reader()
        self._render_clip_list()

        ext = clip.get("ext", "")
        events = clip.get("eventsList") or []
        self._populate_event_markers(events)

        if ext == "lcr":
            self._clear_playback_ui()
            self._populate_event_markers(events)
            self.player.set_clip(
                clip,
                events,
                status_msg=(
                    f"{clip['file']} is an old telemetry-only (.lcr) capture from an earlier build.\n\n"
                    "LowCore now records real screen video (.avi) instead! Record a new clip with 'Record Screen' above "
                    "or in-game (Right Shift -> Replays -> Start REC)."
                ),
            )
            return

        # Populate optimistic metrics immediately so UI feels instantaneous
        dur = max(100, int(clip.get("durationMs") or 1000))
        self._duration_ms = dur
        self._playhead_ms = 0
        self.scrub.setRange(0, dur)
        self.scrub.setValue(0)
        self.time_lbl.setText(f"00:00 / {_fmt_dur(dur)}")
        fps = int(clip.get("fps") or 20)
        w = int(clip.get("width") or 0)
        h = int(clip.get("height") or 0)
        fcount = int(clip.get("frames") or 0)
        self._metric_vals["dur"].setText(f"{_fmt_dur(dur)} @ {fps} FPS")
        self._metric_vals["res"].setText(f"{w}x{h} · {fcount}f" if w > 0 else f"{fcount} frames")
        self._metric_vals["combat"].setText(f"{clip.get('kills', 0)} Kills · {clip.get('pops', 0)} Pops · {clip.get('hits', 0)} Hits")
        oh = clip.get("overheadUs", 0)
        self._metric_vals["overhead"].setText(f"{oh} µs/frame" if oh > 0 else "Desktop Screen")
        self.player.set_clip(clip, events, status_msg=f"Indexing {clip.get('file', 'video')}...")

        self._open_seq += 1
        seq = self._open_seq
        prev_ow = self._open_worker
        if prev_ow is not None:
            try:
                prev_ow.requestInterruption()
            except RuntimeError:
                pass
        ow = _ClipOpenWorker(seq, clip, self)
        self._open_worker = ow

        def _cleanup_ow(worker=ow) -> None:
            if self._open_worker is worker:
                self._open_worker = None
            worker.deleteLater()

        ow.ready.connect(self._on_clip_opened)
        ow.finished.connect(_cleanup_ow)
        ow.start()

    def _on_clip_opened(self, seq: int, clip: dict, reader: Any, first_frame: Any, err_msg: str) -> None:
        if seq != self._open_seq or not self._selected_clip or self._selected_clip.get("path") != clip.get("path"):
            if reader is not None:
                try:
                    reader.close()
                except Exception:
                    pass
            return

        self._close_reader()
        self._reader = reader
        dur = int((reader.duration_ms if reader and reader.duration_ms > 0 else clip.get("durationMs") or 1000))
        dur = max(100, dur)
        self._duration_ms = dur
        self._playhead_ms = 0
        self.scrub.setRange(0, dur)
        self.scrub.setValue(0)
        self.time_lbl.setText(f"00:00 / {_fmt_dur(dur)}")

        fps = int(round(reader.fps)) if reader else int(clip.get("fps") or 20)
        w = (reader.width if reader and reader.width > 0 else clip.get("width") or 0)
        h = (reader.height if reader and reader.height > 0 else clip.get("height") or 0)
        fcount = (len(reader.frames) if isinstance(reader, AviMjpegVideo) else (reader.frames if reader else clip.get("frames") or 0))
        self._metric_vals["dur"].setText(f"{_fmt_dur(dur)} @ {fps} FPS")
        self._metric_vals["res"].setText(f"{w}x{h} · {fcount}f" if w > 0 else f"{fcount} frames")

        events = clip.get("eventsList") or []
        self.player.set_clip(clip, events, status_msg=err_msg)
        if reader is not None and clip.get("path"):
            self._load_audio_source(clip["path"])
        if first_frame is not None and not first_frame.isNull():
            self._last_drawn_frame = 0
            self.player.set_frame(first_frame, 0)
        elif self._reader is not None:
            self._draw_frame_at_ms(0)
        else:
            self.player.set_frame(None, 0)

    def _load_audio_source(self, path: str) -> None:
        if self._audio_player is None or self._audio_output is None:
            return
        try:
            self._audio_player.stop()
            self._audio_player.setSource(QUrl.fromLocalFile(path))
            self._audio_player.setPlaybackRate(self._speed)
            self._audio_output.setMuted(self._audio_muted)
        except Exception:
            pass

    def _play_audio_from(self, pos_ms: int) -> None:
        if self._audio_player is None:
            return
        try:
            if self._audio_player.source().isEmpty():
                return
            self._audio_player.setPlaybackRate(self._speed)
            self._audio_player.setPosition(max(0, int(pos_ms)))
            self._audio_player.play()
        except Exception:
            pass

    def _pause_audio(self) -> None:
        if self._audio_player is not None:
            try:
                self._audio_player.pause()
            except Exception:
                pass

    def _stop_audio(self) -> None:
        if self._audio_player is not None:
            try:
                self._audio_player.stop()
                self._audio_player.setSource(QUrl())
            except Exception:
                pass

    def _toggle_mute(self) -> None:
        self._audio_muted = not self._audio_muted
        if self._audio_output is not None:
            try:
                self._audio_output.setMuted(self._audio_muted)
            except Exception:
                pass
        self.btn_mute.setText("Muted" if self._audio_muted else "Audio On")

    def _draw_frame_at_ms(self, t_ms: int) -> None:
        if self._reader is None:
            return
        idx = self._reader.frame_index_for_ms(t_ms)
        if idx == self._last_drawn_frame:
            self.player._time_ms = t_ms
            self.player.update()
            return
        img = self._reader.get_frame(idx)
        if img is not None:
            self._last_drawn_frame = idx
            self.player.set_frame(img, t_ms)

    def _populate_event_markers(self, events: List[Dict[str, Any]]) -> None:
        while self._ev_row.count():
            it = self._ev_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if not events:
            lbl = QLabel("No combat events or bookmarks recorded in this clip.")
            lbl.setFont(_rfont(8, 500))
            lbl.setStyleSheet(f"color: {self._theme.get('text_sub', '#94A3B8')}; background: transparent;")
            self._ev_row.addWidget(lbl)
            return
        for ev in events[:40]:
            ev_t = int(ev.get("type", 5))
            t_ms = int(ev.get("t", 0))
            col = EV_COLORS.get(ev_t, "#38BDF8")
            btn = QPushButton(f"{_fmt_dur(t_ms)} · {str(ev.get('label') or 'Mark')[:20]}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.setStyleSheet(
                f"QPushButton {{ background: {_rgba_css(col, 0.14)}; color: {col}; "
                f"border: 1px solid {_rgba_css(col, 0.42)}; border-radius: 7px; padding: 0 10px; font-size: 11px; font-weight: 700; }}"
                f"QPushButton:hover {{ background: {_rgba_css(col, 0.25)}; }}"
            )
            btn.clicked.connect(lambda _c=False, ms=t_ms: self._jump_to(ms))
            self._ev_row.addWidget(btn)

    def _jump_to(self, t_ms: int) -> None:
        if self._reader is None:
            return
        dur = max(1, self._duration_ms)
        self._playhead_ms = max(0, min(dur, t_ms))
        self._play_anchor_ms = self._playhead_ms
        self._play_anchor_mono = time.monotonic()
        self.scrub.blockSignals(True)
        self.scrub.setValue(self._playhead_ms)
        self.scrub.blockSignals(False)
        self.time_lbl.setText(f"{_fmt_dur(self._playhead_ms)} / {_fmt_dur(dur)}")
        self._draw_frame_at_ms(self._playhead_ms)
        if self._playing:
            self._play_audio_from(self._playhead_ms)

    def _toggle_play(self) -> None:
        if self._reader is None:
            return
        dur = max(1, self._duration_ms)
        if not self._playing and self._playhead_ms >= dur:
            self._playhead_ms = 0
        self._playing = not self._playing
        self.player.set_playing(self._playing)
        if self._playing:
            self._play_anchor_ms = self._playhead_ms
            self._play_anchor_mono = time.monotonic()
            self.btn_play.setText("Pause")
            self._play_audio_from(self._playhead_ms)
            self._play_timer.start()
        else:
            self.btn_play.setText("Play")
            self._play_timer.stop()
            self._pause_audio()

    def _on_play_tick(self) -> None:
        if not self._playing or self._reader is None or self._scrubbing:
            return
        dur = max(1, self._duration_ms)
        elapsed_ms = int(round((time.monotonic() - self._play_anchor_mono) * 1000.0 * self._speed))
        self._playhead_ms = min(dur, self._play_anchor_ms + max(0, elapsed_ms))
        self.scrub.blockSignals(True)
        self.scrub.setValue(self._playhead_ms)
        self.scrub.blockSignals(False)
        self.time_lbl.setText(f"{_fmt_dur(self._playhead_ms)} / {_fmt_dur(dur)}")
        self._draw_frame_at_ms(self._playhead_ms)
        if self._playhead_ms >= dur:
            self._playing = False
            self.player.set_playing(False)
            self._play_timer.stop()
            self._pause_audio()
            self.btn_play.setText("Play")

    def _cycle_speed(self) -> None:
        speeds = (0.5, 1.0, 2.0, 4.0)
        idx = speeds.index(self._speed) if self._speed in speeds else 1
        self._speed = speeds[(idx + 1) % len(speeds)]
        if self._playing:
            self._play_anchor_ms = self._playhead_ms
            self._play_anchor_mono = time.monotonic()
            self._play_audio_from(self._playhead_ms)
        self.btn_speed.setText(f"{self._speed:.1f}x")

    def _on_scrub_start(self) -> None:
        self._scrubbing = True

    def _on_scrub_moved(self, val: int) -> None:
        self._playhead_ms = max(0, int(val))
        self._play_anchor_ms = self._playhead_ms
        self._play_anchor_mono = time.monotonic()
        dur = max(1, self._duration_ms)
        self.time_lbl.setText(f"{_fmt_dur(self._playhead_ms)} / {_fmt_dur(dur)}")
        self._draw_frame_at_ms(self._playhead_ms)

    def _on_scrub_end(self) -> None:
        self._scrubbing = False
        self._play_anchor_ms = self._playhead_ms
        self._play_anchor_mono = time.monotonic()
        if self._playing:
            self._play_audio_from(self._playhead_ms)

    def _show_indicator_overlay(self) -> None:
        if not self._rec_settings.get("show_indicator", True):
            return
        if self._indicator is None:
            self._indicator = RecordingIndicatorOverlay(self._theme, self._rec_settings, parent=None)
            self._indicator.stop_requested.connect(lambda: self._stop_screen_recording(silent=False))
        else:
            self._indicator.update_settings(self._rec_settings)
        self._indicator.show()

    def _hide_indicator_overlay(self) -> None:
        if self._indicator is not None:
            try:
                self._indicator.hide()
                self._indicator.deleteLater()
            except Exception:
                pass
            self._indicator = None

    def _toggle_screen_recording(self) -> None:
        if self._recorder is not None:
            self._stop_screen_recording(silent=False)
            return
        target_dir = self._current_instance_dir
        if not target_dir:
            active = self._get_active_instance() or {}
            target_dir = str(active.get("path") or "")
        if not target_dir:
            self.toast_requested.emit("Select an instance first to store the screen recording.")
            return
        rdir = os.path.join(target_dir, "lowcore_replays")
        if self._playing:
            self._playing = False
            self.player.set_playing(False)
            self._play_timer.stop()
            self._pause_audio()
            self.btn_play.setText("Play")
        self._close_reader()
        self._selected_clip = None
        inst_lbl = self.inst_cb.currentText() or "Screen Video"
        s = self._rec_settings
        self._last_preview_push_ts = 0.0
        self._recorder = LauncherScreenRecorder(
            rdir,
            instance_label=inst_lbl,
            fps=int(s["fps"]),
            max_height=int(s["resolution"]),
            quality=int(s["quality"]),
            video_format=str(s.get("video_format", "mp4")),
            audio_enabled=bool(s.get("audio_enabled", True)),
            audio_source=str(s.get("audio_source", "mic")),
            audio_bitrate=int(s.get("audio_bitrate", 192)),
        )
        self.btn_record.setObjectName("replayDangerBtn")
        self.btn_record.setText("Stop REC (00:00)")
        self.set_theme(self._theme)
        if s.get("show_indicator", True):
            self._show_indicator_overlay()
        QTimer.singleShot(0, self._on_rec_tick)
        self.toast_requested.emit("Zero-lag screen recording started! Live REC indicator is excluded from video.")

    def _on_rec_tick(self) -> None:
        if self._recorder is None:
            self._rec_timer.stop()
            return
        t_tick = time.monotonic()
        screen = QApplication.primaryScreen()
        if screen is not None:
            pm = screen.grabWindow(0)
            if not pm.isNull():
                img = pm.toImage()
                if self._rec_settings.get("capture_cursor", True):
                    img = _draw_cursor_on_qimage(img, screen.geometry(), QCursor.pos())
                self._recorder.push_qimage(img)
                el_ms = self._recorder.elapsed_ms()
                self.btn_record.setText(f"Stop REC ({_fmt_dur(el_ms)})")
                if self._indicator is not None and self._rec_settings.get("show_indicator", True):
                    self._indicator.update_stats(
                        el_ms,
                        self._recorder.actual_fps,
                        self._recorder.bytes_written,
                        self._recorder.frame_count,
                        self._recorder.dropped_frames,
                    )
                if self.isVisible():
                    now = time.monotonic()
                    if self._rec_settings.get("live_preview", True) and (now - self._last_preview_push_ts) >= 0.22:
                        self._last_preview_push_ts = now
                        self.player.set_live_recording(True, el_ms, self._recorder.frame_count, img)
                    else:
                        self.player.set_live_recording(True, el_ms, self._recorder.frame_count, None)
        if self._recorder is not None:
            target_ms = 1000.0 / max(10.0, float(self._rec_settings["fps"]))
            spent_ms = (time.monotonic() - t_tick) * 1000.0
            delay_ms = max(4, int(round(target_ms - spent_ms)))
            self._rec_timer.start(delay_ms)

    def _stop_screen_recording(self, silent: bool = False) -> None:
        self._rec_timer.stop()
        self._hide_indicator_overlay()
        rec = self._recorder
        self._recorder = None
        if rec is not None and not silent:
            self.btn_record.setText("Saving...")
            QApplication.processEvents()
        saved_path = rec.stop() if rec is not None else None
        self.player.set_live_recording(False)
        self.btn_record.setObjectName("replayPrimaryBtn")
        self.btn_record.setText("Record Screen")
        self.set_theme(self._theme)
        if saved_path:
            self.refresh(reload_instances=False, select_file=saved_path)
            if not silent:
                self.toast_requested.emit(f"Saved screen video: {os.path.basename(saved_path)}")

    def _open_selected_video(self) -> None:
        if not self._selected_clip:
            self.toast_requested.emit("Select a recorded video first.")
            return
        fp = self._selected_clip["path"]
        if not os.path.isfile(fp):
            return
        try:
            if sys.platform == "win32":
                os.startfile(fp)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", fp])
            else:
                subprocess.Popen(["xdg-open", fp])
        except Exception as exc:
            self.toast_requested.emit(f"Could not open video: {exc}")

    def _open_replays_folder(self) -> None:
        if not self._current_instance_dir:
            self.toast_requested.emit("Select an instance first.")
            return
        rdir = os.path.join(self._current_instance_dir, "lowcore_replays")
        os.makedirs(rdir, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(rdir)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", rdir])
            else:
                subprocess.Popen(["xdg-open", rdir])
        except Exception as exc:
            self.toast_requested.emit(f"Could not open folder: {exc}")

    def _delete_selected_clip(self) -> None:
        if not self._selected_clip:
            return
        fp = self._selected_clip["path"]
        mp = self._selected_clip["meta_path"]
        fname = self._selected_clip["file"]
        self._close_reader()
        for p_rm in (fp, mp):
            if p_rm and os.path.isfile(p_rm):
                try:
                    os.remove(p_rm)
                except OSError:
                    pass
        self._selected_clip = None
        self.refresh(reload_instances=False)
        self.toast_requested.emit(f"Deleted {fname}")