import base64
import json
import os
import re
import threading
import time
from typing import Optional
from PyQt6.QtGui import QPixmap, QImage, QPainter, QPainterPath
from PyQt6.QtCore import Qt

_AVATAR_SESSION = None
_inflight = set()
_inflight_lock = threading.Lock()
_session_refreshed = set()

# After a failed download (offline / all mirrors down) don't try again for a few minutes,
# otherwise every account-list refresh would block the UI for several seconds again.
_RETRY_AFTER_SECONDS = 300
_REFRESH_TTL_SECONDS = 180
_failed_until = {}


def _get_avatar_session():
    global _AVATAR_SESSION
    if _AVATAR_SESSION is None:
        import requests
        from core.version import APP_VERSION
        sess = requests.Session()
        sess.trust_env = False
        sess.headers.update({
            "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) LowCoreClient/{APP_VERSION}"
        })
        _AVATAR_SESSION = sess
    return _AVATAR_SESSION


class AvatarService:
    CACHE_DIR = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "avatars")

    @staticmethod
    def _is_ms_account(account: Optional[dict]) -> bool:
        if not isinstance(account, dict):
            return False
        return str(account.get("type", "offline")).strip().lower() in ("ms", "microsoft")

    @classmethod
    def _cache_path(cls, acc_type: str, key: str, size: int) -> str:
        norm_type = "ms" if str(acc_type).strip().lower() in ("ms", "microsoft") else "offline"
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", key) or "player"
        return os.path.join(cls.CACHE_DIR, f"{norm_type}_{safe}_{size}.png")

    @classmethod
    def _wardrobe_skin_path(cls, account: dict) -> str:
        raw_id = str(account.get("id") or "").strip()
        raw_uuid = str(account.get("uuid") or "").strip()
        uname = str(account.get("name") or "").strip()
        candidates = []
        for cand in (raw_id, raw_id.replace("-", ""), raw_uuid, raw_uuid.replace("-", ""), uname):
            if cand and cand not in candidates:
                candidates.append(cand)
        base = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe_cache")
        for cand in candidates:
            safe = re.sub(r"[^A-Za-z0-9._-]", "_", cand) or "default"
            fp = os.path.join(base, safe, "skin.png")
            if os.path.isfile(fp):
                return fp
        if not cls._is_ms_account(account):
            legacy_off = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe", "active_offline_skin.png")
            if os.path.isfile(legacy_off):
                return legacy_off
        return ""

    @staticmethod
    def _hat_layer_visible(skin_img: QImage, sc: int) -> bool:
        """Return True when the skin's hat/helmet overlay (40,8,8,8) should be composited."""
        if skin_img.height() < 32 * sc or skin_img.width() < 48 * sc:
            return False
        hat = skin_img.copy(40 * sc, 8 * sc, 8 * sc, 8 * sc)
        # Modern 64x64 / 128x128 skins and transparent-hat 64x32 skins carry alpha on empty overlay pixels.
        # Legacy opaque 64x32 skins sometimes fill unused hat pixels with solid black (0,0,0,255).
        if hat.hasAlphaChannel():
            for y in range(hat.height()):
                for x in range(hat.width()):
                    if hat.pixelColor(x, y).alpha() < 250:
                        return True
        # No transparent pixels: only draw if it's a 64x64+ skin and not uniform solid black
        if skin_img.height() >= 64 * sc:
            first = hat.pixelColor(0, 0)
            for y in range(hat.height()):
                for x in range(hat.width()):
                    if hat.pixelColor(x, y) != first:
                        return True
            return first.alpha() > 0 and (first.red() != 0 or first.green() != 0 or first.blue() != 0)
        return False

    @classmethod
    def _render_head_image(cls, skin_img: QImage, size: int) -> Optional[QImage]:
        if skin_img.isNull() or skin_img.width() < 64 or skin_img.height() < 32:
            return None
        skin_argb = skin_img.convertToFormat(QImage.Format.Format_ARGB32)
        sc = max(1, skin_argb.width() // 64)
        out = QImage(size, size, QImage.Format.Format_ARGB32)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        face = skin_argb.copy(8 * sc, 8 * sc, 8 * sc, 8 * sc).scaled(
            size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
        )
        p.drawImage(0, 0, face)
        if cls._hat_layer_visible(skin_argb, sc):
            hat = skin_argb.copy(40 * sc, 8 * sc, 8 * sc, 8 * sc).scaled(
                size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
            )
            p.drawImage(0, 0, hat)
        p.end()
        return out

    @classmethod
    def _render_head_from_skin_bytes(cls, skin_bytes: bytes, size: int, cache_path: str) -> bool:
        try:
            skin_img = QImage.fromData(skin_bytes)
            out = cls._render_head_image(skin_img, size)
            if out is None:
                return False
            os.makedirs(cls.CACHE_DIR, exist_ok=True)
            tmp = f"{cache_path}.{threading.get_ident()}.part"
            try:
                if out.save(tmp, "PNG"):
                    os.replace(tmp, cache_path)
                    return True
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            return False
        except Exception:
            return False

    @classmethod
    def _render_head_from_skin_file(cls, skin_fp: str, size: int, cache_path: str) -> Optional[QPixmap]:
        try:
            skin_img = QImage(skin_fp)
            out = cls._render_head_image(skin_img, size)
            if out is None:
                return None
            os.makedirs(cls.CACHE_DIR, exist_ok=True)
            out.save(cache_path, "PNG")
            return cls._round_pixmap(QPixmap.fromImage(out), size)
        except Exception:
            return None

    @classmethod
    def invalidate_avatar(cls, account: dict) -> None:
        if not isinstance(account, dict):
            return
        raw_id = str(account.get("id") or "").strip()
        raw_uuid = str(account.get("uuid") or "").strip()
        uname = str(account.get("name") or "").strip()
        keys = {
            uname,
            raw_id,
            raw_id.replace("-", ""),
            raw_uuid,
            raw_uuid.replace("-", ""),
        }
        safe_keys = {re.sub(r"[^A-Za-z0-9_.-]", "_", k).lower() for k in keys if k}
        for cp in list(_session_refreshed):
            base = os.path.basename(cp).lower()
            if any(
                base.startswith(f"ms_{sk}_")
                or base.startswith(f"microsoft_{sk}_")
                or base.startswith(f"offline_{sk}_")
                or base.startswith(f"{sk}_")
                for sk in safe_keys
            ):
                _session_refreshed.discard(cp)
        if not os.path.isdir(cls.CACHE_DIR):
            return
        for fn in list(os.listdir(cls.CACHE_DIR)):
            low = fn.lower()
            for sk_l in safe_keys:
                if (
                    low.startswith(f"ms_{sk_l}_")
                    or low.startswith(f"microsoft_{sk_l}_")
                    or low.startswith(f"offline_{sk_l}_")
                    or low.startswith(f"{sk_l}_")
                ):
                    fp = os.path.join(cls.CACHE_DIR, fn)
                    _failed_until.pop(fp, None)
                    _session_refreshed.discard(fp)
                    try:
                        os.remove(fp)
                    except OSError:
                        pass

    @classmethod
    def get_avatar(cls, account: dict, size: int = 24, on_ready=None, blocking: bool = True) -> QPixmap:
        """
        Returns the account's head (base face + hat/crown overlay).
        Pass blocking=False to return immediately from cache (or Steve) and silently refresh
        stale Microsoft skins directly from Mojang in the background.
        """
        os.makedirs(cls.CACHE_DIR, exist_ok=True)
        is_ms = cls._is_ms_account(account)
        acc_type = "ms" if is_ms else "offline"
        username = str(account.get("name") or "").strip()
        uuid = str(account.get("id") or account.get("uuid") or "").replace("-", "").strip()
        cache_id = (uuid or username) if not is_ms else (username or uuid)

        cache_path = cls._cache_path(acc_type, cache_id or username, size)

        local_skin = cls._wardrobe_skin_path(account)
        if local_skin:
            try:
                local_mtime = os.path.getmtime(local_skin)
            except OSError:
                local_mtime = 0.0
            try:
                cache_mtime = os.path.getmtime(cache_path) if os.path.exists(cache_path) else -1.0
            except OSError:
                cache_mtime = -1.0
            if cache_mtime < 0 or local_mtime >= cache_mtime:
                local_pix = cls._render_head_from_skin_file(local_skin, size, cache_path)
                if local_pix is not None and not local_pix.isNull():
                    if is_ms and username and not blocking:
                        cls._maybe_schedule_ms_refresh(username, uuid, size, cache_path, on_ready)
                    return local_pix

        if os.path.exists(cache_path):
            pix = QPixmap(cache_path)
            if not pix.isNull():
                if is_ms and username and not blocking:
                    cls._maybe_schedule_ms_refresh(username, uuid, size, cache_path, on_ready)
                return cls._round_pixmap(pix, size)

        if is_ms and username and time.time() >= _failed_until.get(cache_path, 0):
            if blocking:
                if cls._download_head(username, uuid, size, cache_path):
                    _session_refreshed.add(cache_path)
                    pix = QPixmap(cache_path)
                    if not pix.isNull():
                        return cls._round_pixmap(pix, size)
                _failed_until[cache_path] = time.time() + _RETRY_AFTER_SECONDS
            else:
                cls._fetch_in_background(username, uuid, size, cache_path, on_ready)

        return cls._create_default_steve(size)

    @classmethod
    def _maybe_schedule_ms_refresh(cls, username: str, uuid: str, size: int, cache_path: str, on_ready=None) -> None:
        if time.time() < _failed_until.get(cache_path, 0):
            return
        needs_refresh = cache_path not in _session_refreshed
        if not needs_refresh:
            try:
                age = time.time() - os.path.getmtime(cache_path)
                if age >= _REFRESH_TTL_SECONDS:
                    needs_refresh = True
            except OSError:
                needs_refresh = True
        if needs_refresh:
            cls._fetch_in_background(username, uuid, size, cache_path, on_ready)

    @staticmethod
    def _is_valid_image_bytes(data: bytes) -> bool:
        if not data or len(data) < 16:
            return False
        return (
            data.startswith(b"\x89PNG\r\n\x1a\n")
            or data.startswith(b"\xff\xd8\xff")
            or data.startswith((b"GIF87a", b"GIF89a"))
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        )

    @classmethod
    def _download_mojang_skin_bytes(cls, username: str, uuid: str) -> Optional[bytes]:
        """Fetch the exact live skin PNG from Mojang SessionServer (zero CDN staleness)."""
        sess = _get_avatar_session()
        clean_uuid = str(uuid or "").replace("-", "").strip()
        if (not clean_uuid or len(clean_uuid) != 32) and username:
            try:
                ur = sess.get(f"https://api.mojang.com/users/profiles/minecraft/{username}", timeout=(2, 4))
                if ur.status_code == 200:
                    clean_uuid = str(ur.json().get("id") or "").replace("-", "").strip()
            except Exception:
                clean_uuid = ""
        if not clean_uuid:
            return None
        try:
            pr = sess.get(
                f"https://sessionserver.mojang.com/session/minecraft/profile/{clean_uuid}",
                timeout=(2, 4),
            )
            if pr.status_code != 200:
                return None
            for prop in pr.json().get("properties") or []:
                if prop.get("name") == "textures" and prop.get("value"):
                    tex = json.loads(base64.b64decode(prop["value"]).decode("utf-8"))
                    skin_url = ((tex.get("textures") or {}).get("SKIN") or {}).get("url")
                    if skin_url:
                        sr = sess.get(skin_url, timeout=(2, 5))
                        if sr.status_code == 200 and cls._is_valid_image_bytes(sr.content):
                            return sr.content
        except Exception:
            return None
        return None

    @classmethod
    def _download_head(cls, username: str, uuid: str, size: int, cache_path: str) -> bool:
        # 1. Authoritative Mojang skin texture -> exact face + hat overlay composite
        skin_bytes = cls._download_mojang_skin_bytes(username, uuid)
        if skin_bytes and cls._render_head_from_skin_bytes(skin_bytes, size, cache_path):
            return True

        # 2. Fallback mirrors (strictly overlay-enabled endpoints; never base-only avatars)
        sess = _get_avatar_session()
        clean_uuid = str(uuid or "").replace("-", "").strip()
        endpoints = []
        if username:
            endpoints.append(f"https://minotar.net/helm/{username}/{size}.png")
        if clean_uuid:
            endpoints.append(f"https://crafatar.com/avatars/{clean_uuid}?size={size}&overlay")
        for url in endpoints:
            tmp = f"{cache_path}.{threading.get_ident()}.part"
            try:
                resp = sess.get(url, timeout=(2, 4))
                if resp.status_code == 200 and cls._is_valid_image_bytes(resp.content):
                    with open(tmp, "wb") as f:
                        f.write(resp.content)
                    os.replace(tmp, cache_path)
                    return True
            except Exception:
                continue
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
        return False

    @classmethod
    def _fetch_in_background(cls, username: str, uuid: str, size: int, cache_path: str, on_ready=None):
        with _inflight_lock:
            if cache_path in _inflight:
                return
            _inflight.add(cache_path)

        def worker():
            try:
                old_bytes = b""
                try:
                    if os.path.isfile(cache_path):
                        with open(cache_path, "rb") as f:
                            old_bytes = f.read()
                except OSError:
                    old_bytes = b""

                if cls._download_head(username, uuid, size, cache_path):
                    _session_refreshed.add(cache_path)
                    new_bytes = b""
                    try:
                        if os.path.isfile(cache_path):
                            with open(cache_path, "rb") as f:
                                new_bytes = f.read()
                    except OSError:
                        new_bytes = b""
                    if on_ready and (not old_bytes or new_bytes != old_bytes):
                        try:
                            on_ready()
                        except Exception:
                            pass
                else:
                    _failed_until[cache_path] = time.time() + _RETRY_AFTER_SECONDS
            finally:
                with _inflight_lock:
                    _inflight.discard(cache_path)

        threading.Thread(target=worker, daemon=True).start()

    @classmethod
    def _create_default_steve(cls, size: int) -> QPixmap:
        img = QImage(8, 8, QImage.Format.Format_RGB32)
        colors = {
            'H': 0xFF2A1C14,
            'S': 0xFFB98563,
            'E': 0xFFFFFFFF,
            'B': 0xFF2C397E,
            'N': 0xFFA56D4D,
            'M': 0xFF5D3924
        }
        matrix = [
            "HHHHHHHH",
            "HHHHHHHH",
            "HHSHHSHH",
            "SSSSSSSS",
            "SESBBSES",
            "SSSSSSSS",
            "SSMMMMSS",
            "SSSHHSSS"
        ]
        for y, row in enumerate(matrix):
            for x, char in enumerate(row):
                img.setPixelColor(x, y, colors.get(char, 0xFF000000))

        scaled = QPixmap.fromImage(img).scaled(
            size, size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation
        )
        return cls._round_pixmap(scaled, size)

    @staticmethod
    def _round_pixmap(pixmap: QPixmap, size: int) -> QPixmap:
        rounded = QPixmap(size, size)
        rounded.fill(Qt.GlobalColor.transparent)

        painter = QPainter(rounded)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        path = QPainterPath()
        path.addRoundedRect(0, 0, size, size, 4, 4)
        painter.setClipPath(path)
        if pixmap.width() == size and pixmap.height() == size:
            painter.drawPixmap(0, 0, pixmap)
        else:
            painter.drawPixmap(
                0,
                0,
                pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation),
            )
        painter.end()

        return rounded
