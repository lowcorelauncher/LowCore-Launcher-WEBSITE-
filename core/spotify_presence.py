"""
In-place & delta updater for LowCore Client (Windows & Linux).

Supports:
  1. Windows Inno Setup installer download + UAC-safe launch (`installer_exec`).
  2. Compiled Nuitka/PyInstaller patch ZIP swap (`patch_zip`) with low-RAM disk
     streaming, stale bundled-mod cleanup, Windows robocopy swap, and Linux
     ETXTBSY-safe (`--remove-destination`) atomic swap + clean relaunch.
  3. Standalone single-binary self-swap (`exe_swap`).
  4. Custom SHA-256 delta manifest (`delta_manifest`) & allowlisted Git-tree
     delta (`github_tree_delta`) for source installs.
  5. Browser fallback (`browser`) when install directory is read-only or no
     matching OS binary asset exists.
"""
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests

try:
    from core.version import APP_VERSION as _APP_VERSION
except Exception:
    _APP_VERSION = "1.3.3"

USER_AGENT = f"LowCoreClient-Updater/{_APP_VERSION}"

# Folders/files managed inside the repo that shouldn't be pulled into end-user runtime
_SKIP_PREFIXES = (
    ".git/",
    ".github/",
    ".vscode/",
    "tools/",
    "tests/",
    "lowcore_multiversion/",
    "lowcore_1_21_11/",
    "lowcorelauncher_linux/",
    "dist/",
    "build/",
    "public/",
    "src/",
    "node_modules/",
    "__pycache__/",
    "__macosx/",
)
_LAUNCHER_ROOT_PREFIXES = ("core/", "ui/", "assets/", "bundled/")
_LAUNCHER_ROOT_FILES = ("main.py",)
_ALLOWED_EXTS = (".py", ".jar", ".png", ".ico", ".json", ".txt", ".ttf", ".otf")

_PROGRESS_MIN_INTERVAL = 0.12  # seconds between UI progress signals


def parse_version(text: str) -> tuple:
    """'v1.2.3-beta' -> (1, 2, 3). Missing parts count as 0."""
    core = re.split(r"[-+ ]", str(text).strip().lstrip("vV"), maxsplit=1)[0]
    nums = [int(x) for x in re.findall(r"\d+", core)][:4]
    return tuple(nums) if nums else (0,)


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)) > b + (0,) * (size - len(b))


def _clean_note_line(raw: str) -> str:
    s = str(raw or "").strip()
    if not s or re.fullmatch(r"[-_*=]{3,}", s):
        return ""
    # Strip markdown heading markers (#) or list bullets (-, *, •) without eating bold **...**
    s = re.sub(r"^\s*(?:[#>]+\s+|[\-\u2022]\s+|\*(?!\*)\s+)", "", s).strip()
    # Strip paired markdown bold/italic/code wrappers cleanly
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"__(.+?)__", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    return s.strip()


def _notes_list(value) -> list:
    if isinstance(value, list):
        return [c for c in (_clean_note_line(x) for x in value) if c]
    if isinstance(value, str):
        return [c for c in (_clean_note_line(ln) for ln in value.splitlines()) if c]
    return []


def _extract_github_repo(manifest_url: str) -> str:
    m = re.match(r"^https://api\.github\.com/repos/([^/]+/[^/]+)/", manifest_url or "")
    if m:
        return m.group(1)
    m2 = re.match(r"^https://raw\.githubusercontent\.com/([^/]+/[^/]+)/", manifest_url or "")
    if m2:
        return m2.group(1)
    return ""


_WIN_ASSET_TAGS = ("win32", "win64", "windows", "-win", "_win", "win_x64", "win-x64")
_LINUX_ASSET_TAGS = ("linux", "ubuntu", "debian", "appimage", "x86_64-linux")
_MAC_ASSET_TAGS = ("macos", "darwin", "osx")
_NON_PATCH_ZIP_TAGS = ("sources", "source", "multiversion", "all-versions", "-jars", "_jars", "fabric-mod")


def _is_compiled_binary() -> bool:
    """True when running inside a PyInstaller or Nuitka compiled executable (Nuitka does not set sys.frozen)."""
    if getattr(sys, "frozen", False):
        return True
    if "__compiled__" in globals():
        return True
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and hasattr(main_mod, "__compiled__"):
        return True
    exe_name = os.path.basename(sys.executable or "").lower()
    if exe_name and not re.match(r"^python(\d+(\.\d+)*)?w?(\.exe)?$", exe_name):
        return True
    return False


def _pick_github_assets(assets: list) -> Tuple[str, str, str, bool]:
    """Return (patch_zip_url, exe_url, installer_url, has_os_asset) filtered strictly for current OS."""
    is_win = sys.platform == "win32"
    is_linux = sys.platform.startswith("linux")
    is_mac = sys.platform == "darwin"

    patch_url = ""
    exe_url = ""
    installer_url = ""
    fallback_zip = ""
    has_os_pkg = False

    for a in assets or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", "")).lower()
        dl = str(a.get("browser_download_url", ""))
        if not dl.lower().startswith("https://"):
            continue

        has_win = any(t in name for t in _WIN_ASSET_TAGS) or name.endswith(".exe") or name.endswith(".msi")
        has_linux = any(t in name for t in _LINUX_ASSET_TAGS) or name.endswith((".appimage", ".deb", ".rpm", ".tar.gz", ".tar.xz"))
        has_mac = any(t in name for t in _MAC_ASSET_TAGS) or name.endswith(".dmg")

        if name.endswith(".zip"):
            if any(bad in name for bad in _NON_PATCH_ZIP_TAGS):
                continue

            if is_win and (has_linux or has_mac):
                continue
            if is_linux and (has_win or has_mac):
                continue
            if is_mac and (has_win or has_linux):
                continue

            is_patch_name = any(k in name for k in ("patch", "delta", "update", "fixed"))
            if is_win:
                if is_patch_name and not patch_url:
                    patch_url = dl
                elif "launcher" in name and not patch_url:
                    patch_url = dl
                elif (has_win or "setup" in name or "client" in name) and not fallback_zip:
                    fallback_zip = dl
            elif is_linux:
                if has_linux and is_patch_name and not patch_url:
                    patch_url = dl
                elif has_linux and not fallback_zip:
                    fallback_zip = dl
                elif is_patch_name and not has_win and not has_mac and not patch_url:
                    patch_url = dl
            elif is_mac:
                if has_mac and is_patch_name and not patch_url:
                    patch_url = dl
                elif has_mac and not fallback_zip:
                    fallback_zip = dl
        elif is_win and name.endswith(".exe"):
            if "setup" in name or "installer" in name:
                if not installer_url:
                    installer_url = dl
            else:
                if not exe_url:
                    exe_url = dl
        elif is_win and name.endswith(".msi") and not installer_url:
            installer_url = dl
        elif is_linux and name.endswith((".appimage", ".deb", ".rpm", ".tar.gz", ".tar.xz")):
            has_os_pkg = True
            if not installer_url:
                installer_url = dl
        elif is_mac and name.endswith(".dmg"):
            has_os_pkg = True
            if not installer_url:
                installer_url = dl

    chosen_zip = patch_url or fallback_zip
    has_os_asset = bool(chosen_zip or exe_url or installer_url or has_os_pkg)
    return chosen_zip, exe_url, installer_url, has_os_asset


def check_for_update(manifest_url: str, current_version: str, timeout: int = 8) -> dict:
    """Inspect release metadata and select the safest update mode for the current OS."""
    if not manifest_url.lower().startswith("https://"):
        raise ValueError("The update address must start with https://")

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    res = requests.get(manifest_url, headers=headers, timeout=timeout)
    if res.status_code == 404 and "api.github.com" in manifest_url:
        raise ValueError("No release has been published on GitHub yet.")
    if res.status_code == 403 and "api.github.com" in manifest_url:
        raise ValueError("GitHub is limiting requests right now. Try again in a while.")
    res.raise_for_status()
    data = res.json()
    if not isinstance(data, dict):
        raise ValueError("Unexpected update data.")

    repo = _extract_github_repo(manifest_url)
    tag = ""
    patch_url = ""
    exe_url = ""
    installer_url = ""
    files_map = {}
    release_available = True

    if "tag_name" in data:  # GitHub release API
        selected = data
        assets = selected.get("assets", []) or []
        patch_url, exe_url, installer_url, has_os_asset = _pick_github_assets(assets)

        # If Latest release only contains assets for a different OS (e.g. Windows-only release when user is on Linux),
        # scan recent releases to find the newest release targeting this OS — otherwise do NOT notify this OS.
        if assets and not has_os_asset:
            matched_os_release = None
            best_ver = (-1,)
            if repo and manifest_url.rstrip("/").endswith("/releases/latest"):
                try:
                    rel_list_url = f"https://api.github.com/repos/{repo}/releases?per_page=25"
                    r2 = requests.get(rel_list_url, headers=headers, timeout=timeout)
                    if r2.ok and isinstance(r2.json(), list):
                        for rel in r2.json():
                            if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
                                continue
                            rel_assets = rel.get("assets", []) or []
                            if not rel_assets:
                                continue
                            p2, e2, i2, ok2 = _pick_github_assets(rel_assets)
                            if ok2:
                                ver_t = parse_version(str(rel.get("tag_name", "")))
                                if matched_os_release is None or ver_t > best_ver:
                                    best_ver = ver_t
                                    matched_os_release = (rel, p2, e2, i2)
                except Exception:
                    matched_os_release = None
            if matched_os_release is not None:
                selected, patch_url, exe_url, installer_url = matched_os_release
                has_os_asset = True
            else:
                release_available = False

        tag = str(selected.get("tag_name", ""))
        latest = tag
        url = str(selected.get("html_url", ""))
        notes = _notes_list(selected.get("body", ""))
        revoked = []
        if not has_os_asset and not assets and _is_compiled_binary():
            release_available = False
    else:
        latest = str(data.get("version", ""))
        tag = str(data.get("tag", latest))
        url = str(data.get("url", ""))
        notes = _notes_list(data.get("notes", []))
        revoked = data.get("revoked", []) if isinstance(data.get("revoked", []), list) else []
        patch_url = str(data.get("patch_url", "") or data.get("delta_url", "") or "")
        exe_url = str(data.get("exe_url", "") or "")
        installer_url = str(data.get("installer_url", "") or "")
        if isinstance(data.get("files"), dict):
            files_map = data["files"]
        if isinstance(data.get("repo"), str) and data["repo"]:
            repo = data["repo"]

    if not latest:
        raise ValueError("The update data has no version.")
    for u_name, u_val in (("url", url), ("patch_url", patch_url), ("exe_url", exe_url), ("installer_url", installer_url)):
        if u_val and not u_val.lower().startswith("https://"):
            if u_name == "url":
                url = ""
            elif u_name == "patch_url":
                patch_url = ""
            elif u_name == "exe_url":
                exe_url = ""
            else:
                installer_url = ""

    is_frozen = _is_compiled_binary()
    frozen_dir = os.path.dirname(os.path.realpath(sys.executable)) if is_frozen else ""
    can_write = _is_dir_writable(frozen_dir) if is_frozen else True
    if is_frozen:
        if exe_url and can_write:
            mode = "exe_swap"
        elif patch_url and can_write:
            mode = "patch_zip"
        elif sys.platform == "win32" and installer_url.lower().endswith(".exe"):
            mode = "installer_exec"
        else:
            mode = "browser"
    else:
        if files_map:
            mode = "delta_manifest"
        elif patch_url and "fixed" in patch_url.lower():
            mode = "patch_zip"
        elif repo and tag:
            mode = "github_tree_delta"
        elif sys.platform == "win32" and installer_url.lower().endswith(".exe"):
            mode = "installer_exec"
        else:
            mode = "browser"

    is_avail = bool(release_available and is_newer(latest, current_version))
    clean_latest = latest.lstrip("vV")
    changelog_str = "\n".join(f"• {line}" for line in notes) if notes else ""

    return {
        "available": is_avail,
        "update_available": is_avail,
        "latest": clean_latest,
        "latest_version": clean_latest,
        "current": current_version,
        "url": url,
        "notes": notes,
        "changelog": changelog_str,
        "revoked": revoked,
        "mode": mode,
        "patch_url": patch_url,
        "exe_url": exe_url,
        "installer_url": installer_url,
        "files": files_map,
        "repo": repo,
        "tag": tag,
    }


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(131072)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _git_blob_sha1(raw: bytes) -> str:
    header = f"blob {len(raw)}\0".encode("utf-8")
    return hashlib.sha1(header + raw).hexdigest()


def _safe_target_path(app_dir: str, rel_path: str) -> Optional[str]:
    clean = str(rel_path or "").replace("\\", "/").lstrip("/")
    if not clean or clean.startswith("..") or "/../" in f"/{clean}":
        return None
    low = clean.lower()
    if low.startswith("__macosx/") or os.path.basename(low) in (".ds_store", "thumbs.db"):
        return None
    base_abs = os.path.abspath(app_dir)
    target_abs = os.path.abspath(os.path.join(base_abs, clean))
    try:
        if os.path.commonpath([base_abs, target_abs]) != base_abs:
            return None
    except ValueError:
        return None
    return target_abs


def _should_sync_repo_path(rel_path: str) -> bool:
    low = rel_path.replace("\\", "/").lower().lstrip("/")
    if not low or any(low.startswith(p) for p in _SKIP_PREFIXES):
        return False
    if low == "assets/rshift.png":
        return False
    if not (low in _LAUNCHER_ROOT_FILES or any(low.startswith(p) for p in _LAUNCHER_ROOT_PREFIXES)):
        return False
    if sys.platform == "win32" and ("lowcorelauncher_linux" in low or "/linux/" in low):
        return False
    return low.endswith(_ALLOWED_EXTS)


def _is_dir_writable(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    try:
        fd, probe = tempfile.mkstemp(dir=path, prefix=".lc_perm_")
        os.close(fd)
        os.remove(probe)
        return True
    except OSError:
        return False


def _atomic_write_bytes(dest_path: str, data: bytes):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(dest_path), prefix=".lc_upd_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, dest_path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _download_bytes(
    url: str,
    timeout: int = 30,
    progress_cb=None,
    label: str = "Downloading update...",
    pct_start: int = 5,
    pct_end: int = 75,
) -> bytes:
    if not url.lower().startswith("https://"):
        raise ValueError(f"Blocked non-HTTPS update URL: {url}")
    req_timeout = (min(15, timeout), max(timeout, 120)) if progress_cb else timeout
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=req_timeout, stream=True) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        chunks = []
        downloaded = 0
        last_pct = -1
        last_emit = 0.0
        for chunk in r.iter_content(chunk_size=131072):
            if not chunk:
                continue
            chunks.append(chunk)
            downloaded += len(chunk)
            if progress_cb:
                now = time.monotonic()
                if total > 0:
                    frac = min(1.0, downloaded / total)
                    pct = pct_start + int((pct_end - pct_start) * frac)
                    if (pct != last_pct and (now - last_emit >= _PROGRESS_MIN_INTERVAL or downloaded >= total)):
                        last_pct = pct
                        last_emit = now
                        progress_cb(
                            f"{label} ({downloaded / 1048576:.1f} / {total / 1048576:.1f} MB)",
                            pct,
                            100,
                        )
                elif now - last_emit >= _PROGRESS_MIN_INTERVAL:
                    last_emit = now
                    progress_cb(f"{label} ({downloaded / 1048576:.1f} MB)", 0, 0)
        if total > 0 and downloaded < total:
            raise ValueError(
                f"Download interrupted ({downloaded / 1048576:.1f} / {total / 1048576:.1f} MB). Please try again."
            )
        return b"".join(chunks)


def _download_to_file(
    url: str,
    dest_path: str,
    timeout: int = 300,
    progress_cb=None,
    label: str = "Downloading update...",
    pct_start: int = 5,
    pct_end: int = 75,
) -> int:
    """Stream a large update asset straight to disk (constant ~128 KB RAM) and verify completeness."""
    if not url.lower().startswith("https://"):
        raise ValueError(f"Blocked non-HTTPS update URL: {url}")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(dest_path), prefix=".lc_dl_")
    downloaded = 0
    try:
        req_timeout = (15, max(120, timeout))
        with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=req_timeout, stream=True) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            last_pct = -1
            last_emit = 0.0
            with os.fdopen(fd, "wb") as f:
                fd = -1
                for chunk in r.iter_content(chunk_size=131072):
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        now = time.monotonic()
                        if total > 0:
                            frac = min(1.0, downloaded / total)
                            pct = pct_start + int((pct_end - pct_start) * frac)
                            if pct != last_pct and (now - last_emit >= _PROGRESS_MIN_INTERVAL or downloaded >= total):
                                last_pct = pct
                                last_emit = now
                                progress_cb(
                                    f"{label} ({downloaded / 1048576:.1f} / {total / 1048576:.1f} MB)",
                                    pct,
                                    100,
                                )
                        elif now - last_emit >= _PROGRESS_MIN_INTERVAL:
                            last_emit = now
                            progress_cb(f"{label} ({downloaded / 1048576:.1f} MB)", 0, 0)
                f.flush()
                os.fsync(f.fileno())
            if total > 0 and downloaded < total:
                raise ValueError(
                    f"Download interrupted ({downloaded / 1048576:.1f} / {total / 1048576:.1f} MB). Please try again."
                )
        os.replace(tmp_path, dest_path)
        return downloaded
    except Exception:
        if fd != -1:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _apply_delta_manifest(info: dict, app_dir: str, progress_cb=None) -> dict:
    files_map: Dict[str, dict] = info.get("files") or {}
    to_fetch: List[Tuple[str, str, str, str]] = []
    skipped = 0

    for rel, meta in files_map.items():
        if not isinstance(meta, dict):
            continue
        target = _safe_target_path(app_dir, rel)
        dl_url = str(meta.get("url", ""))
        expected_sha = str(meta.get("sha256", "")).lower()
        if not target or not dl_url.lower().startswith("https://"):
            continue
        if os.path.isfile(target) and expected_sha:
            try:
                if _sha256_file(target) == expected_sha:
                    skipped += 1
                    continue
            except OSError:
                pass
        to_fetch.append((rel, target, dl_url, expected_sha))

    updated = []
    total_bytes = 0
    total = max(1, len(to_fetch))
    last_emit = 0.0
    for i, (rel, target, dl_url, expected_sha) in enumerate(to_fetch, start=1):
        if progress_cb:
            now = time.monotonic()
            if i == 1 or i == len(to_fetch) or (now - last_emit >= _PROGRESS_MIN_INTERVAL):
                last_emit = now
                progress_cb(f"Downloading changed file {i}/{len(to_fetch)}: {rel}", i - 1, total)
        raw = _download_bytes(dl_url)
        if expected_sha and _sha256_bytes(raw) != expected_sha:
            raise ValueError(f"Checksum mismatch on {rel}")
        _atomic_write_bytes(target, raw)
        updated.append(rel)
        total_bytes += len(raw)

    return {
        "mode": "delta_manifest",
        "updated_files": updated,
        "skipped_files": skipped,
        "bytes_downloaded": total_bytes,
        "needs_restart": bool(updated),
        "relaunch_script": "",
    }


def _apply_github_tree_delta(info: dict, app_dir: str, progress_cb=None) -> dict:
    repo = info.get("repo", "")
    tag = info.get("tag", "")
    if not repo or not tag:
        raise ValueError("Missing GitHub repository or release tag for delta update.")

    if progress_cb:
        progress_cb("Comparing local files with release manifest...", 0, 100)

    tree_url = f"https://api.github.com/repos/{repo}/git/trees/{quote(tag)}?recursive=1"
    res = requests.get(tree_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=15)
    res.raise_for_status()
    tree_entries = (res.json() or {}).get("tree", [])

    candidates: List[Tuple[str, str, str]] = []
    skipped = 0

    for entry in tree_entries:
        if not isinstance(entry, dict) or entry.get("type") != "blob":
            continue
        rel = str(entry.get("path", ""))
        remote_sha = str(entry.get("sha", "")).lower()
        if not _should_sync_repo_path(rel):
            continue
        target = _safe_target_path(app_dir, rel)
        if not target:
            continue
        if os.path.isfile(target) and remote_sha:
            try:
                with open(target, "rb") as f:
                    if _git_blob_sha1(f.read()) == remote_sha:
                        skipped += 1
                        continue
            except OSError:
                pass
        candidates.append((rel, target, remote_sha))

    if not candidates and skipped == 0:
        raise ValueError(
            "This release does not contain standalone launcher source files. "
            "Please download the installer from GitHub Releases."
        )

    updated = []
    total_bytes = 0
    total = max(1, len(candidates))
    last_emit = 0.0
    for i, (rel, target, remote_sha) in enumerate(candidates, start=1):
        if progress_cb:
            now = time.monotonic()
            if i == 1 or i == len(candidates) or (now - last_emit >= _PROGRESS_MIN_INTERVAL):
                last_emit = now
                progress_cb(f"Updating {i}/{len(candidates)}: {rel}", i - 1, total)
        raw_url = f"https://raw.githubusercontent.com/{repo}/{quote(tag)}/{quote(rel)}"
        raw = _download_bytes(raw_url)
        if remote_sha and _git_blob_sha1(raw) != remote_sha:
            raise ValueError(f"Git blob SHA mismatch while updating {rel}")
        _atomic_write_bytes(target, raw)
        updated.append(rel)
        total_bytes += len(raw)

    return {
        "mode": "github_tree_delta",
        "updated_files": updated,
        "skipped_files": skipped,
        "bytes_downloaded": total_bytes,
        "needs_restart": bool(updated),
        "relaunch_script": "",
    }


def _apply_patch_zip(info: dict, app_dir: str, progress_cb=None) -> dict:
    patch_url = info.get("patch_url", "")
    if not patch_url:
        raise ValueError("No patch archive URL available.")

    is_compiled = _is_compiled_binary()
    is_win_frozen = is_compiled and sys.platform == "win32"
    if is_compiled:
        app_dir = os.path.dirname(os.path.realpath(sys.executable))

    if progress_cb:
        progress_cb("Downloading update package...", 5, 100)

    tmp_zip_path = os.path.join(tempfile.gettempdir(), f"lowcore_patch_{os.getpid()}.zip")
    stage_dir = tempfile.mkdtemp(prefix="lowcore_stage_") if is_compiled else ""
    relaunch_script = ""
    updated = []
    skipped = 0
    bytes_downloaded = 0
    has_bundled_jars = False

    try:
        bytes_downloaded = _download_to_file(
            patch_url,
            tmp_zip_path,
            timeout=300,
            progress_cb=progress_cb,
            label="Downloading update package",
            pct_start=5,
            pct_end=70,
        )

        if not zipfile.is_zipfile(tmp_zip_path):
            raise ValueError("Downloaded update archive is invalid or corrupted.")

        with zipfile.ZipFile(tmp_zip_path, "r") as zf:
            members = [m for m in zf.infolist() if not m.is_dir()]
            # Detect single top-level wrapper directory inside zip (e.g. LowCore-Launcher/)
            top_dirs = {m.filename.split("/", 1)[0] for m in members if "/" in m.filename}
            strip_prefix = ""
            if len(top_dirs) == 1 and all("/" in m.filename for m in members):
                only_dir = next(iter(top_dirs))
                if only_dir not in ("core", "ui", "assets", "bundled"):
                    strip_prefix = only_dir + "/"

            total = max(1, len(members))
            last_emit = 0.0
            for i, m in enumerate(members, start=1):
                rel = m.filename[len(strip_prefix):] if strip_prefix and m.filename.startswith(strip_prefix) else m.filename
                if not rel:
                    continue
                target = _safe_target_path(app_dir, rel)
                if not target:
                    continue
                norm_rel = rel.replace("\\", "/").lstrip("/")
                if norm_rel.lower().startswith("bundled/") and norm_rel.lower().endswith(".jar"):
                    has_bundled_jars = True

                data = zf.read(m.filename)
                if os.path.isfile(target):
                    try:
                        if _sha256_file(target) == _sha256_bytes(data):
                            skipped += 1
                            continue
                    except OSError:
                        pass

                if progress_cb:
                    now = time.monotonic()
                    if i == 1 or i == len(members) or (now - last_emit >= _PROGRESS_MIN_INTERVAL):
                        last_emit = now
                        pct = 70 + int(28 * (i / total))
                        progress_cb(f"Applying {i}/{len(members)}: {os.path.basename(norm_rel)}", pct, 100)

                if is_compiled:
                    staged_target = _safe_target_path(stage_dir, norm_rel)
                    if not staged_target:
                        continue
                    _atomic_write_bytes(staged_target, data)
                    if sys.platform != "win32" and (norm_rel.endswith(".sh") or data.startswith((b"\x7fELF", b"#!"))):
                        try:
                            os.chmod(staged_target, 0o755)
                        except OSError:
                            pass
                else:
                    _atomic_write_bytes(target, data)
                    if sys.platform != "win32" and (norm_rel.endswith(".sh") or data.startswith((b"\x7fELF", b"#!"))):
                        try:
                            os.chmod(target, 0o755)
                        except OSError:
                            pass
                updated.append(norm_rel)
    except Exception:
        if stage_dir and os.path.isdir(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)
        raise
    finally:
        try:
            if os.path.isfile(tmp_zip_path):
                os.remove(tmp_zip_path)
        except OSError:
            pass

    if is_compiled:
        if updated:
            pid = os.getpid()
            current_exe = os.path.realpath(sys.executable)
            app_abs = os.path.abspath(app_dir)
            if is_win_frozen:
                relaunch_script = os.path.join(tempfile.gettempdir(), f"lowcore_swap_{pid}.bat")
                clean_bundled_cmd = (
                    f'if exist "{stage_dir}\\bundled" del /Q "{app_abs}\\bundled\\lowcore-*.jar" "{app_abs}\\bundled\\LowCore-*.jar" >nul 2>&1\r\n'
                    if has_bundled_jars
                    else ""
                )
                bat = (
                    "@echo off\r\n"
                    "chcp 65001 >nul\r\n"
                    "setlocal\r\n"
                    "set /a tries=0\r\n"
                    ":waitloop\r\n"
                    f'tasklist /FI "PID eq {pid}" /NH 2>nul | findstr /R /C:" {pid} " >nul\r\n'
                    "if not errorlevel 1 (\r\n"
                    "  set /a tries+=1\r\n"
                    "  if %tries% GEQ 45 goto docopy\r\n"
                    "  ping -n 2 127.0.0.1 >nul\r\n"
                    "  goto waitloop\r\n"
                    ")\r\n"
                    ":docopy\r\n"
                    "ping -n 2 127.0.0.1 >nul\r\n"
                    f"{clean_bundled_cmd}"
                    f'robocopy "{stage_dir}" "{app_abs}" /E /IS /IT /R:15 /W:1 /NFL /NDL /NJH /NJS /NP >nul\r\n'
                    f'if errorlevel 8 xcopy "{stage_dir}\\*" "{app_abs}\\" /E /H /I /Y /Q >nul\r\n'
                    f'if not errorlevel 8 rmdir /S /Q "{stage_dir}" >nul 2>&1\r\n'
                    f'if /I not "%~1"=="--no-relaunch" start "" /D "{app_abs}" "{current_exe}"\r\n'
                    'del "%~f0"\r\n'
                )
                with open(relaunch_script, "w", encoding="utf-8") as f:
                    f.write(bat)
            else:
                relaunch_script = os.path.join(tempfile.gettempdir(), f"lowcore_swap_{pid}.sh")
                q_stage = shlex.quote(stage_dir)
                q_app = shlex.quote(app_abs)
                q_exe = shlex.quote(current_exe)
                q_stage_exe = shlex.quote(os.path.join(stage_dir, os.path.basename(current_exe)))
                clean_bundled_sh = (
                    f'if [ -d {q_stage}/bundled ]; then rm -f {q_app}/bundled/lowcore-*.jar {q_app}/bundled/LowCore-*.jar 2>/dev/null || true; fi\n'
                    if has_bundled_jars
                    else ""
                )
                # Use --remove-destination (or rm -f target binary first) to guarantee zero ETXTBSY ("Text file busy")
                sh = (
                    "#!/bin/sh\n"
                    "tries=0\n"
                    f'while kill -0 {pid} 2>/dev/null && [ "$tries" -lt 60 ]; do\n'
                    "  tries=$((tries + 1))\n"
                    "  sleep 0.25 2>/dev/null || sleep 1\n"
                    "done\n"
                    "sleep 0.5 2>/dev/null || sleep 1\n"
                    f"{clean_bundled_sh}"
                    f"if [ -f {q_stage_exe} ]; then rm -f {q_exe} 2>/dev/null || true; fi\n"
                    f'if cp -af --remove-destination {q_stage}/. {q_app}/ 2>/dev/null || cp -af {q_stage}/. {q_app}/; then\n'
                    f"  rm -rf {q_stage}\n"
                    "fi\n"
                    f"chmod +x {q_exe} 2>/dev/null || true\n"
                    f"if [ -f {q_app}/install.sh ]; then chmod +x {q_app}/install.sh 2>/dev/null || true; fi\n"
                    f'if [ "$1" != "--no-relaunch" ]; then\n'
                    f"  cd {q_app} && nohup {q_exe} </dev/null >/dev/null 2>&1 &\n"
                    "fi\n"
                    'rm -f "$0"\n'
                )
                with open(relaunch_script, "w", encoding="utf-8") as f:
                    f.write(sh)
                os.chmod(relaunch_script, 0o755)
        elif stage_dir and os.path.isdir(stage_dir):
            shutil.rmtree(stage_dir, ignore_errors=True)

    return {
        "mode": "patch_zip",
        "updated_files": updated,
        "skipped_files": skipped,
        "bytes_downloaded": bytes_downloaded,
        "needs_restart": bool(updated),
        "relaunch_script": relaunch_script,
    }


def _apply_installer_exec(info: dict, progress_cb=None) -> dict:
    """Stream a Windows Setup .exe into TEMP so LowCore can launch it cleanly on exit."""
    installer_url = info.get("installer_url", "")
    if not installer_url:
        raise ValueError("No Windows installer URL available.")
    ver = re.sub(r"[^0-9A-Za-z._-]", "", str(info.get("latest", "latest"))) or "latest"
    dest_path = os.path.join(tempfile.gettempdir(), f"LowCoreClientSetup-v{ver}.exe")

    if progress_cb:
        progress_cb("Downloading Windows update installer...", 5, 100)

    try:
        bytes_dl = _download_to_file(
            installer_url,
            dest_path,
            timeout=300,
            progress_cb=progress_cb,
            label="Downloading Windows update installer",
            pct_start=5,
            pct_end=95,
        )
    except PermissionError:
        # Existing installer in TEMP might still be open; use a unique PID filename instead.
        dest_path = os.path.join(tempfile.gettempdir(), f"LowCoreClientSetup-v{ver}-{os.getpid()}.exe")
        bytes_dl = _download_to_file(
            installer_url,
            dest_path,
            timeout=300,
            progress_cb=progress_cb,
            label="Downloading Windows update installer",
            pct_start=5,
            pct_end=95,
        )

    with open(dest_path, "rb") as f:
        magic = f.read(2)
    if magic != b"MZ" or bytes_dl < 256 * 1024:
        try:
            os.remove(dest_path)
        except OSError:
            pass
        raise ValueError("Downloaded installer is not a valid Windows executable.")

    return {
        "mode": "installer_exec",
        "updated_files": [os.path.basename(dest_path)],
        "skipped_files": 0,
        "bytes_downloaded": bytes_dl,
        "needs_restart": True,
        "relaunch_script": "",
        "installer_path": dest_path,
    }


def _apply_exe_swap(info: dict, progress_cb=None) -> dict:
    exe_url = info.get("exe_url", "")
    if not exe_url:
        raise ValueError("No standalone executable URL available.")
    current_exe = os.path.realpath(sys.executable)
    app_abs = os.path.dirname(current_exe)
    new_exe = current_exe + ".update.tmp"

    if progress_cb:
        progress_cb("Downloading updated LowCore executable...", 5, 100)
    bytes_dl = _download_to_file(
        exe_url,
        new_exe,
        timeout=300,
        progress_cb=progress_cb,
        label="Downloading updated LowCore executable",
        pct_start=5,
        pct_end=90,
    )
    if sys.platform == "win32":
        with open(new_exe, "rb") as f:
            magic = f.read(2)
        if magic != b"MZ":
            try:
                os.remove(new_exe)
            except OSError:
                pass
            raise ValueError("Downloaded binary is not a valid Windows executable.")

    pid = os.getpid()
    if sys.platform == "win32":
        script_path = os.path.join(tempfile.gettempdir(), f"lowcore_swap_{pid}.bat")
        bat = (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            "setlocal\r\n"
            "set /a tries=0\r\n"
            ":waitloop\r\n"
            f'tasklist /FI "PID eq {pid}" /NH 2>nul | findstr /R /C:" {pid} " >nul\r\n'
            "if not errorlevel 1 (\r\n"
            "  set /a tries+=1\r\n"
            "  if %tries% GEQ 45 goto doswap\r\n"
            "  ping -n 2 127.0.0.1 >nul\r\n"
            "  goto waitloop\r\n"
            ")\r\n"
            ":doswap\r\n"
            "ping -n 2 127.0.0.1 >nul\r\n"
            f'move /Y "{new_exe}" "{current_exe}" >nul\r\n'
            f'if /I not "%~1"=="--no-relaunch" start "" /D "{app_abs}" "{current_exe}"\r\n'
            'del "%~f0"\r\n'
        )
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(bat)
    else:
        script_path = os.path.join(tempfile.gettempdir(), f"lowcore_swap_{pid}.sh")
        os.chmod(new_exe, 0o755)
        q_new = shlex.quote(new_exe)
        q_exe = shlex.quote(current_exe)
        q_app = shlex.quote(app_abs)
        sh = (
            "#!/bin/sh\n"
            "tries=0\n"
            f'while kill -0 {pid} 2>/dev/null && [ "$tries" -lt 60 ]; do\n'
            "  tries=$((tries + 1))\n"
            "  sleep 0.25 2>/dev/null || sleep 1\n"
            "done\n"
            "sleep 0.5 2>/dev/null || sleep 1\n"
            f"mv -f {q_new} {q_exe}\n"
            f"chmod +x {q_exe}\n"
            f'if [ "$1" != "--no-relaunch" ]; then cd {q_app} && nohup {q_exe} </dev/null >/dev/null 2>&1 & fi\n'
            'rm -f "$0"\n'
        )
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(sh)
        os.chmod(script_path, 0o755)

    return {
        "mode": "exe_swap",
        "updated_files": [os.path.basename(current_exe)],
        "skipped_files": 0,
        "bytes_downloaded": bytes_dl,
        "needs_restart": True,
        "relaunch_script": script_path,
    }


def apply_in_place_update(info: dict, app_dir: str, progress_cb: Optional[Callable[[str, int, int], None]] = None) -> dict:
    """Download and apply ONLY what changed based on the update mode in `info`."""
    mode = (info or {}).get("mode", "browser")
    if mode == "delta_manifest":
        return _apply_delta_manifest(info, app_dir, progress_cb)
    if mode == "patch_zip":
        return _apply_patch_zip(info, app_dir, progress_cb)
    if mode == "github_tree_delta":
        return _apply_github_tree_delta(info, app_dir, progress_cb)
    if mode == "exe_swap":
        return _apply_exe_swap(info, progress_cb)
    if mode == "installer_exec":
        return _apply_installer_exec(info, progress_cb)
    raise ValueError("This release does not have an in-place patch or direct download URL.")


def _clean_relaunch_env() -> dict:
    try:
        from core.optimization import OptimizationEngine
        return OptimizationEngine.clean_subprocess_env()
    except Exception:
        return dict(os.environ)


def launch_installer(installer_path: str):
    """Launch a downloaded Windows Setup installer using ShellExecute (handles UAC cleanly)."""
    if not installer_path or not os.path.isfile(installer_path):
        raise FileNotFoundError("Downloaded installer file is missing.")
    if sys.platform == "win32":
        os.startfile(installer_path)
    else:
        subprocess.Popen([installer_path], start_new_session=True, close_fds=True, env=_clean_relaunch_env())


def spawn_relaunch(relaunch_script: str = "", no_relaunch: bool = False):
    """Launch a delayed restart/swap helper so single-instance QLocalServer closes before relaunch."""
    if relaunch_script and os.path.isfile(relaunch_script):
        if sys.platform == "win32":
            cmd = ["cmd", "/c", relaunch_script]
            if no_relaunch:
                cmd.append("--no-relaunch")
            subprocess.Popen(
                cmd,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0),
                close_fds=True,
            )
        else:
            cmd = ["/bin/sh", relaunch_script]
            if no_relaunch:
                cmd.append("--no-relaunch")
            subprocess.Popen(cmd, start_new_session=True, close_fds=True, env=_clean_relaunch_env())
        return
    if no_relaunch:
        return

    if _is_compiled_binary():
        exe = os.path.realpath(sys.executable)
        app_abs = os.path.dirname(exe)
        pid = os.getpid()
        if sys.platform == "win32":
            bat_path = os.path.join(tempfile.gettempdir(), f"lowcore_relaunch_{pid}.bat")
            bat = (
                "@echo off\r\n"
                "chcp 65001 >nul\r\n"
                "ping -n 2 127.0.0.1 >nul\r\n"
                f'start "" /D "{app_abs}" "{exe}"\r\n'
                'del "%~f0"\r\n'
            )
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(bat)
            subprocess.Popen(
                ["cmd", "/c", bat_path],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0),
                close_fds=True,
            )
        else:
            sh_path = os.path.join(tempfile.gettempdir(), f"lowcore_relaunch_{pid}.sh")
            q_exe = shlex.quote(exe)
            q_app = shlex.quote(app_abs)
            sh = (
                "#!/bin/sh\n"
                "tries=0\n"
                f'while kill -0 {pid} 2>/dev/null && [ "$tries" -lt 60 ]; do\n'
                "  tries=$((tries + 1))\n"
                "  sleep 0.25 2>/dev/null || sleep 1\n"
                "done\n"
                "sleep 0.4 2>/dev/null || sleep 1\n"
                f"cd {q_app} && nohup {q_exe} </dev/null >/dev/null 2>&1 &\n"
                'rm -f "$0"\n'
            )
            with open(sh_path, "w", encoding="utf-8") as f:
                f.write(sh)
            os.chmod(sh_path, 0o755)
            subprocess.Popen(["/bin/sh", sh_path], start_new_session=True, close_fds=True, env=_clean_relaunch_env())
        return

    args = [sys.executable] + sys.argv
    helper = (
        "import subprocess, sys, time; "
        "time.sleep(0.9); "
        f"subprocess.Popen({args!r}, close_fds=True)"
    )
    kwargs = {"close_fds": True}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    else:
        kwargs["start_new_session"] = True
        kwargs["env"] = _clean_relaunch_env()
    subprocess.Popen([sys.executable, "-c", helper], **kwargs)
