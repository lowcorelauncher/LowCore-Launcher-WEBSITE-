import os
import sys
import json
import uuid
import time
import hmac
import struct
import socket
import hashlib
import shutil
import subprocess
import threading
import minecraft_launcher_lib

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0


def _library_version_fallback() -> str:
    """Version string for minecraft_launcher_lib when its version.txt is not available."""
    try:
        from importlib.metadata import version
        return version("minecraft-launcher-lib")
    except Exception:
        return "unknown"


def _ensure_launcher_lib_data():
    """
    Packaged builds (PyInstaller etc.) can miss minecraft_launcher_lib's version.txt, which makes
    get_minecraft_command() fail with "[Errno 2] No such file or directory: ...\\version.txt".
    If the file is missing, try to recreate it, and if that is not possible make the library's
    version lookup return a fallback instead of crashing. Does nothing when the file exists.
    """
    try:
        pkg_dir = os.path.dirname(os.path.abspath(minecraft_launcher_lib.__file__))
        version_file = os.path.join(pkg_dir, "version.txt")
        if os.path.exists(version_file):
            return

        fallback = _library_version_fallback()
        try:
            with open(version_file, "w", encoding="utf-8") as f:
                f.write(fallback)
            return
        except OSError:
            pass  # install folder is read-only: patch the lookup instead

        for name, module in list(sys.modules.items()):
            if (name == "minecraft_launcher_lib" or name.startswith("minecraft_launcher_lib.")) \
                    and module is not None and hasattr(module, "get_library_version"):
                setattr(module, "get_library_version", lambda: fallback)
    except Exception:
        pass  # never block a launch because of this safety net


# Mods shipped inside the launcher's bundled/ folder and copied into an instance's mods folder on every launch.
# Supports both GitHub Actions output names ("bundled/lowcore-mc<ver>-<modver>.jar") and legacy
# underscore naming ("bundled/LowCore-<ver_underscore>.jar").
BUNDLED_MC_VERSIONS = ("1.21.1", "1.21.4", "1.21.5", "1.21.8", "1.21.11", "26.1.2", "26.2", "26.3")
BUNDLED_MODS = [
    {
        "mc_version": ver,
        "loader": "fabric",
        "files": [
            f"bundled/lowcore-mc{ver}-2.0.0+mc{ver}.jar",
            f"bundled/lowcore-mc{ver}-2.0.0.jar",
        ],
        "legacy_files": [
            f"bundled/LowCore-{ver.replace('.', '_')}.jar",
        ],
    }
    for ver in BUNDLED_MC_VERSIONS
]


def _bundled_base_dirs():
    """Candidate root folders containing bundled/ in PyInstaller, Nuitka, Linux symlink, or source runs."""
    here = os.path.dirname(os.path.abspath(__file__))
    raw = [
        getattr(sys, "_MEIPASS", None),                      # PyInstaller
        os.path.dirname(os.path.realpath(sys.executable)),   # Nuitka standalone / Linux symlink real target
        os.path.dirname(os.path.realpath(sys.argv[0])),      # Symlink-resolved launch path
        os.path.dirname(os.path.abspath(sys.argv[0])),       # Next to launcher entry
        os.path.dirname(here),                               # Running from source (project root)
    ]
    out = []
    for d in raw:
        if d and d not in out:
            out.append(d)
    return out


def _find_bundled(rel_path: str):
    """Locate a bundled file both when running from source and when packaged (PyInstaller / Nuitka)."""
    for base in _bundled_base_dirs():
        if base:
            path = os.path.join(base, rel_path)
            if os.path.isfile(path):
                return path
    return None


def _find_bundled_mod_jar(mod: dict):
    """Locate a matching bundled mod jar, always preferring new lowcore-mc<ver> builds over legacy LowCore-<ver>.jar."""
    for rel_path in mod.get("files", ()):
        found = _find_bundled(rel_path)
        if found:
            return found

    mc_ver = mod["mc_version"]
    ver_token_a = f"mc{mc_ver}-"
    ver_token_b = f"-{mc_ver}."
    ver_token_c = f"-{mc_ver.replace('.', '_')}."
    ver_token_d = f"+mc{mc_ver}."
    modern_matches = []
    legacy_matches = []
    for base in _bundled_base_dirs():
        if not base:
            continue
        for folder in (os.path.join(base, "bundled", mc_ver), os.path.join(base, "bundled")):
            if not os.path.isdir(folder):
                continue
            is_ver_subdir = os.path.basename(folder) == mc_ver
            for fname in sorted(os.listdir(folder)):
                low = fname.lower()
                if not low.endswith(".jar") or low.endswith("-sources.jar") or low.endswith("-dev.jar"):
                    continue
                if "lowcore" not in low:
                    continue
                if is_ver_subdir or (ver_token_a in low) or (ver_token_b in low) or (ver_token_c in low) or (ver_token_d in low):
                    full = os.path.join(folder, fname)
                    if low.startswith("lowcore-mc"):
                        modern_matches.append(full)
                    else:
                        legacy_matches.append(full)
    if modern_matches:
        return modern_matches[-1]
    if legacy_matches:
        return legacy_matches[-1]

    for rel_path in mod.get("legacy_files", ()):
        found = _find_bundled(rel_path)
        if found:
            return found
    return None


def _sha1(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _matches_version_id(vid: str, loader: str, mc_version: str) -> bool:
    """Match loader and exact Minecraft version token so 1.21.1 does not collide with 1.21.11."""
    return loader in vid and (vid.endswith(f"-{mc_version}") or vid == mc_version)


def _inject_bundled_mods(version_id: str, instance_dir: str, log=None):
    """Copy bundled mods that match this instance's loader + Minecraft version into <instance>/mods."""
    vid = version_id.lower()
    for mod in BUNDLED_MODS:
        try:
            if not _matches_version_id(vid, mod["loader"], mod["mc_version"]):
                continue
            src = _find_bundled_mod_jar(mod)
            if not src:
                if log:
                    log(f"[CLIENT] Bundled mod not found for MC {mod['mc_version']} in bundled/")
                continue

            mods_dir = os.path.join(instance_dir, "mods")
            os.makedirs(mods_dir, exist_ok=True)
            target_name = os.path.basename(src)

            # Remove any stale LowCore jar from another MC version if this instance switched versions
            for existing in os.listdir(mods_dir):
                el = existing.lower()
                if el.startswith("lowcore") and el.endswith(".jar") and existing != target_name:
                    try:
                        os.remove(os.path.join(mods_dir, existing))
                    except OSError:
                        pass

            dst = os.path.join(mods_dir, target_name)
            if not os.path.exists(dst) or _sha1(dst) != _sha1(src):
                shutil.copy2(src, dst)
                if log:
                    log(f"[CLIENT] Installed bundled mod: {target_name}")
        except Exception as e:
            if log:
                log(f"[CLIENT] Could not install bundled mod: {e}")  # never block a launch


def sync_cosmetics_to_instance(instance_dir: str, account: dict = None, cfg_data: dict = None, is_premium: bool = None, log=None) -> None:
    """Sync active launcher skin (PNG + model variant) and custom cape into <instance>/config/."""
    try:
        if not instance_dir or not os.path.isdir(instance_dir):
            return
        if cfg_data is None:
            cfg_fp = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "launcher_config.json")
            if os.path.isfile(cfg_fp):
                try:
                    with open(cfg_fp, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        cfg_data = loaded
                except Exception:
                    cfg_data = {}
            else:
                cfg_data = {}

        if is_premium is None:
            try:
                from core.license import LicenseManager

                class _DictCfg:
                    def __init__(self, d):
                        self.data = d

                is_premium = bool(LicenseManager(_DictCfg(cfg_data)).is_unlocked())
            except Exception:
                is_premium = False

        cfg_dir = os.path.join(instance_dir, "config")
        os.makedirs(cfg_dir, exist_ok=True)
        cosmetics_file = os.path.join(cfg_dir, "lowcore_cosmetics.json")

        data = {}
        if os.path.isfile(cosmetics_file):
            try:
                with open(cosmetics_file, "r", encoding="utf-8") as f:
                    loaded_cos = json.load(f)
                if isinstance(loaded_cos, dict):
                    data = loaded_cos
            except Exception:
                data = {}

        is_ms = isinstance(account, dict) and account.get("type") in ("ms", "microsoft")
        acct_type = "microsoft" if is_ms else "cracked"
        player_name = str((account or {}).get("name") or "Player").strip()[:64] or "Player"

        # 1. Custom Cape sync (static PNG/JPG free for all; animated GIF gated to PRO)
        cape_enabled = bool(cfg_data.get("custom_cape_enabled", False))
        cape_src = str(cfg_data.get("custom_cape_path") or "")
        if cape_enabled and (not cape_src or not os.path.isfile(cape_src)):
            for cname in ("custom_cape.png", "custom_cape.gif"):
                fallback_cape = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe", cname)
                if os.path.isfile(fallback_cape):
                    cape_src = fallback_cape
                    break

        cape_sha = ""
        cape_ok = False
        cape_fname = ""
        if cape_enabled and cape_src and os.path.isfile(cape_src):
            src_ext = os.path.splitext(cape_src)[1].lower()
            is_gif = (src_ext == ".gif")
            if not is_gif:
                try:
                    with open(cape_src, "rb") as cf:
                        is_gif = cf.read(6) in (b"GIF87a", b"GIF89a")
                except OSError:
                    pass
            if is_gif and not is_premium:
                if log:
                    log("[CLIENT] Animated GIF cape skipped (LowCore PRO required); equip a static .PNG cape.")
            else:
                cape_fname = "lowcore_cape.gif" if is_gif else "lowcore_cape.png"
                dst_cape = os.path.join(cfg_dir, cape_fname)
                other_cape = os.path.join(cfg_dir, "lowcore_cape.png" if is_gif else "lowcore_cape.gif")
                if os.path.isfile(other_cape):
                    try:
                        os.remove(other_cape)
                    except OSError:
                        pass
                try:
                    if os.path.abspath(cape_src) != os.path.abspath(dst_cape):
                        shutil.copy2(cape_src, dst_cape)
                    cape_sha = _sha1(dst_cape)
                    cape_ok = True
                except Exception:
                    cape_ok = False
                    cape_fname = ""

        if not cape_ok:
            for cname in ("lowcore_cape.png", "lowcore_cape.gif"):
                old_cp = os.path.join(cfg_dir, cname)
                if os.path.isfile(old_cp):
                    try:
                        os.remove(old_cp)
                    except OSError:
                        pass

        # 2. Launcher Skin Sync (no Ely.by fallback — syncs exact Wardrobe skin into lowcore.jar)
        skin_enabled = False
        skin_variant = "classic"
        skin_sha = ""
        dst_skin = os.path.join(cfg_dir, "lowcore_skin.png")
        if not is_ms:
            raw_id = str((account or {}).get("id") or player_name or "default").strip()
            safe_id = "".join(c if (c.isalnum() or c in "._-") else "_" for c in raw_id) or "default"
            cache_dir = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "wardrobe_cache", safe_id)
            cache_skin = os.path.join(cache_dir, "skin.png")
            cache_meta = os.path.join(cache_dir, "meta.json")

            meta_custom = False
            if os.path.isfile(cache_meta):
                try:
                    with open(cache_meta, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    if isinstance(meta, dict):
                        meta_custom = bool(meta.get("custom_local_skin", False))
                        if str(meta.get("variant", "")).lower() == "slim":
                            skin_variant = "slim"
                except Exception:
                    pass

            off_map = cfg_data.get("offline_skins") if isinstance(cfg_data.get("offline_skins"), dict) else {}
            off_entry = off_map.get(raw_id) if isinstance(off_map, dict) else None
            if not isinstance(off_entry, dict) and isinstance(off_map, dict):
                off_entry = off_map.get(player_name)

            skin_src = ""
            if meta_custom and os.path.isfile(cache_skin):
                skin_src = cache_skin
            elif isinstance(off_entry, dict) and off_entry.get("path") and os.path.isfile(str(off_entry.get("path"))):
                skin_src = str(off_entry["path"])
                if str(off_entry.get("variant", "")).lower() == "slim":
                    skin_variant = "slim"

            if skin_src and os.path.isfile(skin_src):
                try:
                    if os.path.abspath(skin_src) != os.path.abspath(dst_skin):
                        shutil.copy2(skin_src, dst_skin)
                    skin_sha = _sha1(dst_skin)
                    skin_enabled = True
                except Exception:
                    skin_enabled = False

        if not skin_enabled and os.path.isfile(dst_skin):
            try:
                os.remove(dst_skin)
            except OSError:
                pass

        # 3. PRO Sovereign In-Game Badge & Custom [TAG] Sync
        nt_custom = bool(is_premium and cfg_data.get("pro_nametag_customized", False))
        nt_style = str(cfg_data.get("pro_nametag_style", "Auto (Gold PRO)") or "Auto (Gold PRO)")
        if nt_style not in ("Auto (Gold PRO)", "Classic White", "Crimson", "Chroma [PRO]", "Text Tag"):
            nt_style = "Auto (Gold PRO)"
        raw_tag = str(cfg_data.get("pro_nametag_tag", "PRO") or "PRO")
        nt_tag = "".join(c for c in raw_tag if c.isalnum() or c in "_+-★ ").strip()[:10] or "PRO"
        nt_show_text = bool(cfg_data.get("pro_nametag_show_text", True))
        nt_crown = bool(cfg_data.get("pro_nametag_crown", True))
        nt_gold_name = bool(cfg_data.get("pro_nametag_gold_name", True))
        nt_chroma = bool(cfg_data.get("pro_nametag_chroma", False))

        # 4. PRO-Only In-Game Cosmetics Studio Sync (disabled & stripped when not PRO)
        pro_elytra = bool(is_premium and cfg_data.get("pro_elytra_sync", True))
        pro_cos3d = str(cfg_data.get("pro_cosmetic_3d", "None") or "None") if is_premium else "None"
        if pro_cos3d not in ("None", "Halo", "Royal Crown", "Dragon Wings", "Angel Wings", "Shoulder Companion"):
            pro_cos3d = "None"
        pro_cos_col = int(cfg_data.get("pro_cosmetic_color", 0xFFF59E0B) if is_premium else 0xFFF59E0B) & 0xFFFFFFFF
        pro_pop_fx = str(cfg_data.get("pro_pop_effect", "None") or "None") if is_premium else "None"
        if pro_pop_fx not in ("None", "Lightning Strike", "Firework Burst", "Ember Vortex", "Chroma Confetti"):
            pro_pop_fx = "None"
        pro_hit_on = bool(is_premium and cfg_data.get("pro_hit_color_enabled", False))
        pro_hit_col = int(cfg_data.get("pro_hit_color", 0x99EF4444) if is_premium else 0x99EF4444) & 0xFFFFFFFF
        pro_glint_on = bool(is_premium and cfg_data.get("pro_glint_enabled", False))
        pro_glint_col = int(cfg_data.get("pro_glint_color", 0xFFA855F7) if is_premium else 0xFFA855F7) & 0xFFFFFFFF
        pro_glint_chroma = bool(is_premium and cfg_data.get("pro_glint_chroma", False))

        sync_payload = (
            f"v2|{acct_type}|{player_name}|{int(skin_enabled)}|{skin_variant}|{skin_sha}|0|"
            f"{int(cape_ok)}|{cape_fname}|{cape_sha}|"
            f"{int(nt_custom)}|{nt_style}|{nt_tag}|{int(nt_show_text)}|{int(nt_crown)}|{int(nt_gold_name)}|{int(nt_chroma)}|"
            f"{int(is_premium)}|{int(pro_elytra)}|{pro_cos3d}|{pro_cos_col:08x}|{pro_pop_fx}|"
            f"{int(pro_hit_on)}|{pro_hit_col:08x}|{int(pro_glint_on)}|{pro_glint_col:08x}|{int(pro_glint_chroma)}"
        )
        sync_id = hashlib.sha256(sync_payload.encode("utf-8")).hexdigest()[:24]

        data["account_type"] = acct_type
        data["custom_skin_account"] = player_name
        data["custom_skin_enabled"] = skin_enabled
        data["custom_skin_file"] = "lowcore_skin.png" if skin_enabled else ""
        data["custom_skin_variant"] = skin_variant
        data["ely_fallback_enabled"] = False
        data["custom_cape_enabled"] = cape_ok
        data["custom_cape_file"] = cape_fname if cape_ok else ""
        if nt_custom:
            data["nametag"] = {
                "customized": True,
                "iconStyle": nt_style,
                "tag": nt_tag,
                "showTextTag": nt_show_text,
                "crown": nt_crown,
                "goldName": nt_gold_name,
                "chroma": nt_chroma,
            }
        else:
            data.pop("nametag", None)

        if is_premium:
            data["pro_cosmetics"] = {
                "elytraSync": pro_elytra,
                "cosmetic3d": pro_cos3d,
                "cosmeticColor": pro_cos_col,
                "popEffect": pro_pop_fx,
                "hitColorEnabled": pro_hit_on,
                "hitColor": pro_hit_col,
                "glintEnabled": pro_glint_on,
                "glintColor": pro_glint_col,
                "glintChroma": pro_glint_chroma,
            }
        else:
            data.pop("pro_cosmetics", None)

        data["sync_id"] = sync_id

        tmp_cos = cosmetics_file + ".tmp"
        with open(tmp_cos, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_cos, cosmetics_file)

        if log:
            if not is_ms and skin_enabled:
                log(f"[CLIENT] Synced Wardrobe skin ({skin_variant}) to instance for in-game rendering")
            if cape_ok:
                log("[CLIENT] Synced Wardrobe custom cape to instance for in-game rendering")
            if nt_custom:
                log(f"[CLIENT] Synced PRO Sovereign Badge [{nt_tag}] to instance")
            if is_premium and (pro_elytra or pro_cos3d != "None" or pro_pop_fx != "None" or pro_hit_on or pro_glint_on):
                log(f"[CLIENT] Synced PRO In-Game Cosmetics ({pro_cos3d}, #{pro_cos_col & 0xFFFFFF:06X}) to instance")
    except Exception:
        pass


def sync_recorder_to_instance(instance_dir: str, cfg_data: dict = None, log=None) -> None:
    """Sync launcher screen recorder & unrecorded indicator preferences into <instance>/config/lowcore_recorder.json."""
    try:
        if not instance_dir or not os.path.isdir(instance_dir):
            return
        if cfg_data is None:
            cfg_fp = os.path.join(os.path.expanduser("~"), ".lowcorelauncher", "launcher_config.json")
            if os.path.isfile(cfg_fp):
                try:
                    with open(cfg_fp, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        cfg_data = loaded
                except Exception:
                    cfg_data = {}
            else:
                cfg_data = {}

        rec = cfg_data.get("recorder_settings") if isinstance(cfg_data.get("recorder_settings"), dict) else {}
        try:
            fps = int(rec.get("fps", 20))
        except Exception:
            fps = 20
        fps = min((15, 20, 30, 60), key=lambda x: abs(x - fps))
        try:
            res = int(rec.get("resolution", 720))
        except Exception:
            res = 720
        if res not in (0, 480, 720, 1080):
            res = 720
        try:
            qual = int(rec.get("quality", 78))
        except Exception:
            qual = 78
        qual = min((65, 78, 88, 95), key=lambda x: abs(x - qual))

        fmt = str(rec.get("video_format") or ("mp4" if bool(rec.get("export_mp4", True)) else "avi")).strip().lower()
        if fmt not in ("mp4", "avi", "mkv"):
            fmt = "mp4"
        audio_src = str(rec.get("audio_source") or "mic").strip().lower()
        if audio_src not in ("mic", "system", "both", "none"):
            audio_src = "mic"
        audio_on = bool(rec.get("audio_enabled", True)) and (audio_src != "none")
        try:
            abit = int(rec.get("audio_bitrate", 192))
        except Exception:
            abit = 192
        abit = min((128, 192, 256, 320), key=lambda x: abs(x - abit))

        pos = str(rec.get("indicator_pos") or "top_right").lower()
        if pos not in ("top_right", "top_left", "bottom_right", "bottom_left"):
            pos = "top_right"
        style = str(rec.get("indicator_style") or "pill").lower()
        if style not in ("pill", "compact", "detailed"):
            style = "pill"

        payload = {
            "fps": fps,
            "maxHeight": res,
            "quality": qual,
            "videoFormat": fmt.upper(),
            "recordAudio": audio_on,
            "audioSource": audio_src if audio_on else "none",
            "audioBitrate": abit,
            "captureCursor": bool(rec.get("capture_cursor", True)),
            "autoRecord": bool(rec.get("auto_record", False)),
            "showIndicator": bool(rec.get("show_indicator", True)),
            "indicatorPos": pos,
            "indicatorStyle": style,
            "showTimer": bool(rec.get("show_timer", True)),
            "showFps": bool(rec.get("show_fps", True)),
            "showSize": bool(rec.get("show_size", True)),
            "showStats": bool(rec.get("show_stats", False)),
        }
        cfg_dir = os.path.join(instance_dir, "config")
        os.makedirs(cfg_dir, exist_ok=True)
        dst = os.path.join(cfg_dir, "lowcore_recorder.json")
        tmp = dst + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp, dst)
    except Exception:
        pass



def _remove_bundled_lowcore_mods(instance_dir: str, log=None) -> int:
    """Remove any bundled LowCore client mod jar from <instance>/mods when disabled in Settings."""
    mods_dir = os.path.join(instance_dir, "mods")
    if not os.path.isdir(mods_dir):
        return 0
    removed = 0
    known_names = set()
    for m in BUNDLED_MODS:
        for rel in tuple(m.get("files", ())) + tuple(m.get("legacy_files", ())):
            known_names.add(os.path.basename(rel).lower())
    try:
        for existing in os.listdir(mods_dir):
            el = existing.lower()
            if not el.endswith(".jar"):
                continue
            if el in known_names or el.startswith("lowcore-mc") or el.startswith("lowcore-") or el.startswith("lowcore_"):
                full = os.path.join(mods_dir, existing)
                if os.path.isfile(full):
                    try:
                        os.remove(full)
                        removed += 1
                        if log:
                            log(f"[CLIENT] Removed disabled lowcore.jar: {existing}")
                    except OSError:
                        pass
    except Exception:
        pass
    return removed


_GUARD_A = b'\xd0\t\xc3\x1a\x81W\x80\xbf\xf5\xeai\xc3"\x15\\\xa1\x8b\xc7\'\x84\xfc\xc2\xd1\x19i\xe7\rj\xc0\x8d\x05\x11'
_GUARD_B = b'\xd5-nq\x0e>\x89\x16/\xa8v,\xfd\xec_\xe1YK \x87\xdd\xba\xd5\xa3\x92\x008\xba\xbb\x86JZ'


def _build_launch_handshake(is_premium: bool = False, username: str = "Player") -> tuple:
    """Create a short-lived HMAC launch token (tier + username bound) passed via env vars and JVM properties."""
    try:
        from core.optimization import OptimizationEngine
        env = OptimizationEngine.clean_subprocess_env()
    except Exception:
        env = os.environ.copy()
    key = bytes(a ^ b for a, b in zip(_GUARD_A, _GUARD_B))
    ts = str(int(time.time()))
    nonce = os.urandom(16).hex()
    tier = "1" if is_premium else "0"
    uname = (str(username or "Player")).strip()[:64] or "Player"
    payload = f"{ts}:{nonce}:{tier}:{uname}"
    sig = hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    env["LOWCORE_LAUNCH_TS"] = ts
    env["LOWCORE_LAUNCH_NONCE"] = nonce
    env["LOWCORE_LAUNCH_SIG"] = sig
    env["LOWCORE_LAUNCH_TIER"] = tier
    env["LOWCORE_LAUNCH_USER"] = uname
    jvm_props = [
        f"-Dlowcore.launch.ts={ts}",
        f"-Dlowcore.launch.nonce={nonce}",
        f"-Dlowcore.launch.sig={sig}",
        f"-Dlowcore.launch.tier={tier}",
        f"-Dlowcore.launch.user={uname}",
    ]
    try:
        from core import license as _lc_license
        fb_proj = (getattr(_lc_license, "FIREBASE_PROJECT_ID", "") or "").strip()
        pres_url = (getattr(_lc_license, "PRESENCE_API_URL", "") or "").strip()
        if fb_proj:
            env["LOWCORE_PRESENCE_FIREBASE"] = fb_proj
            jvm_props.append(f"-Dlowcore.presence.firebase={fb_proj}")
        if pres_url:
            env["LOWCORE_PRESENCE_URL"] = pres_url
            jvm_props.append(f"-Dlowcore.presence.url={pres_url}")
    except Exception:
        pass
    return env, jvm_props


def _build_launch_env(is_premium: bool = False, username: str = "Player") -> dict:
    """Backward-compatible wrapper returning only the signed process environment."""
    return _build_launch_handshake(is_premium=is_premium, username=username)[0]


def _pack_varint(val: int) -> bytes:
    out = bytearray()
    v = val & 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            break
    return bytes(out)


def _read_varint(sock: socket.socket) -> int:
    num = 0
    for i in range(5):
        raw = sock.recv(1)
        if not raw:
            raise ConnectionError("Unexpected EOF while reading VarInt")
        b = raw[0]
        num |= (b & 0x7F) << (7 * i)
        if not (b & 0x80):
            return num
    raise ValueError("VarInt too large")


def ping_minecraft_server(address: str, timeout: float = 3.0) -> dict:
    """Ping a Java Edition server via Server List Ping (SLP) and return player counts + latency."""
    raw = (address or "").strip()
    if not raw:
        return {"online": False, "error": "empty address"}
    host = raw
    port = 25565
    if ":" in raw and not raw.startswith("["):
        h, p_str = raw.rsplit(":", 1)
        if p_str.isdigit():
            host = h.strip()
            port = max(1, min(65535, int(p_str)))

    t0 = time.perf_counter()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        host_b = host.encode("utf-8")
        hs = (
            _pack_varint(0)
            + _pack_varint(767)
            + _pack_varint(len(host_b))
            + host_b
            + struct.pack(">H", port)
            + _pack_varint(1)
        )
        sock.sendall(_pack_varint(len(hs)) + hs)
        req = _pack_varint(0)
        sock.sendall(_pack_varint(len(req)) + req)

        _pkt_len = _read_varint(sock)
        pkt_id = _read_varint(sock)
        if pkt_id != 0:
            return {"online": False, "error": f"unexpected packet id {pkt_id}"}
        str_len = _read_varint(sock)
        if str_len <= 0 or str_len > 1_048_576:
            return {"online": False, "error": "invalid status payload size"}
        chunks = bytearray()
        while len(chunks) < str_len:
            part = sock.recv(min(4096, str_len - len(chunks)))
            if not part:
                break
            chunks.extend(part)
        latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
        data = json.loads(chunks.decode("utf-8", errors="replace"))
        players = data.get("players") or {}
        return {
            "online": True,
            "host": f"{host}:{port}" if port != 25565 else host,
            "players_online": int(players.get("online", 0)),
            "players_max": int(players.get("max", 0)),
            "latency_ms": latency_ms,
        }


class GameLauncher:
    def __init__(self, base_dir: str, log_callback=None):
        self.base_dir = base_dir
        self.log_callback = log_callback

    def sanitize_uuid(self, account: dict) -> str:
        raw_id = str(account.get("id", "")).strip().replace("-", "")
        uname = str(account.get("name", "Player") or "Player").strip() or "Player"
        acc_type = str(account.get("type", "") or "").strip().lower()

        if acc_type == "offline":
            return str(uuid.UUID(bytes=hashlib.md5(f"OfflinePlayer:{uname}".encode("utf-8")).digest()[:16], version=3))

        if len(raw_id) == 32:
            return f"{raw_id[:8]}-{raw_id[8:12]}-{raw_id[12:16]}-{raw_id[16:20]}-{raw_id[20:]}"

        original_id = str(account.get("id", "")).strip()
        if len(original_id) == 36 and original_id.count("-") == 4:
            return original_id

        return str(uuid.UUID(bytes=hashlib.md5(f"OfflinePlayer:{uname}".encode("utf-8")).digest()[:16], version=3))

    def launch(
        self,
        version_id: str,
        account: dict,
        jvm_args: list,
        instance_dir: str,
        java_bin: str = "java",
        custom_res: dict = None,
        multicore_enabled: bool = None,
        cpu_cores: int = 0,
        is_premium: bool = False,
        quickplay_server: str = None,
        disable_lowcore_mod: bool = False,
    ):
        clean_uuid = self.sanitize_uuid(account)
        access_token = account.get("access_token")
        player_name = account.get("name", "Player")

        if account.get("type") == "offline" or not access_token:
            access_token = "0"

        launch_env, guard_jvm_props = _build_launch_handshake(
            is_premium=bool(is_premium),
            username=player_name,
        )
        cleaned_jvm_args = [
            a for a in (jvm_args or [])
            if not str(a).startswith("-Dlowcore.launch.")
        ]
        cleaned_jvm_args.extend(guard_jvm_props)

        # Infer multicore/cores from JVM flags if caller didn't pass explicit arguments
        if multicore_enabled is None:
            multicore_enabled = True
            for arg in cleaned_jvm_args:
                s = str(arg)
                if s == "-Dlowcore.multicore=false":
                    multicore_enabled = False
                    break
        if not cpu_cores:
            for arg in cleaned_jvm_args:
                s = str(arg)
                if s.startswith("-XX:ActiveProcessorCount="):
                    try:
                        cpu_cores = int(s.split("=", 1)[1])
                    except ValueError:
                        pass

        options = {
            "username": player_name,
            "uuid": clean_uuid,
            "token": access_token,
            "gameDirectory": instance_dir,
            "jvmArguments": cleaned_jvm_args
        }

        # Window size from Settings (main_window passes {"width": .., "height": ..})
        if custom_res and custom_res.get("width") and custom_res.get("height"):
            options["customResolution"] = True
            options["resolutionWidth"] = str(int(custom_res["width"]))
            options["resolutionHeight"] = str(int(custom_res["height"]))

        _ensure_launcher_lib_data()
        if disable_lowcore_mod:
            _remove_bundled_lowcore_mods(instance_dir, self.log_callback)
            if self.log_callback:
                self.log_callback(
                    "[CLIENT] Bundled lowcore.jar disabled in Settings — FPS optimizations & R-Shift Mod Menu are turned off."
                )
        else:
            _inject_bundled_mods(version_id, instance_dir, self.log_callback)
            sync_cosmetics_to_instance(instance_dir, account=account, is_premium=is_premium, log=self.log_callback)
            sync_recorder_to_instance(instance_dir, log=self.log_callback)

        cmd = minecraft_launcher_lib.command.get_minecraft_command(
            version=version_id,
            minecraft_directory=self.base_dir,
            options=options
        )

        if java_bin and java_bin != "java":
            cmd[0] = java_bin

        # "Start Fullscreen" checkbox in Settings
        if custom_res and custom_res.get("fullscreen"):
            cmd.append("--fullscreen")

        # Direct Server Quick-Launch [PRO]
        qp_srv = (str(quickplay_server or "").strip()) if is_premium else ""
        if qp_srv and "--quickPlayMultiplayer" not in cmd:
            cmd.extend(["--quickPlayMultiplayer", qp_srv])

        # Dedicated GPU enforcement, OpenGL driver threading, and Linux GameMode
        try:
            from core.optimization import OptimizationEngine
            if OptimizationEngine.ensure_windows_high_perf_gpu(cmd[0]) and self.log_callback:
                self.log_callback("[OPT] Windows High-Performance GPU forced for Java runtime")
            gpu_notes = OptimizationEngine.build_gpu_env_overrides(launch_env)
            if gpu_notes and self.log_callback:
                self.log_callback(f"[OPT] GPU Driver Boost: {', '.join(gpu_notes)}")
        except Exception:
            pass

        if sys.platform.startswith("linux") and cmd and cmd[0] != "gamemoderun":
            gm = shutil.which("gamemoderun")
            if gm:
                cmd = [gm] + cmd
                if self.log_callback:
                    self.log_callback("[OPT] Feral GameMode active (CPU performance governor + I/O priority)")

        if self.log_callback:
            tier_lbl = "PRO" if is_premium else "FREE"
            self.log_callback(f"[CLIENT] Launching version: {version_id}")
            self.log_callback(f"[CLIENT] Instance Isolated Dir: {instance_dir}")
            self.log_callback(f"[CLIENT] Shared Assets/Libs Dir: {self.base_dir}")
            self.log_callback(f"[CLIENT] Normalized Player UUID: {clean_uuid}")
            self.log_callback(f"[CLIENT] Attached LowCore launch verification token ({tier_lbl} · env + JVM props)")
            if qp_srv:
                self.log_callback(f"[CLIENT] Direct Server Quick-Launch enabled: {qp_srv}")
            self.log_callback(f"[CLIENT] Starting process with {len(cmd)} arguments...")

        process = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,   # a windowed .exe has no console stdin: without this Popen raises WinError 6
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=instance_dir,
            env=launch_env,
            creationflags=NO_WINDOW
        )

        try:
            from core.optimization import OptimizationEngine
            aff_cores = OptimizationEngine.apply_process_core_affinity(
                process.pid,
                multicore_enabled=bool(multicore_enabled),
                cpu_cores=int(cpu_cores or 0),
            )
            if self.log_callback and aff_cores:
                mode_lbl = "MULTICORE" if multicore_enabled else "SINGLE-CORE"
                self.log_callback(f"[OPT] OS CPU Core Affinity ({mode_lbl}): {aff_cores} core(s) active")
        except Exception:
            pass

        def stream_logs():
            try:
                for line in iter(process.stdout.readline, ''):
                    if self.log_callback:
                        self.log_callback(line.rstrip())
            except Exception:
                pass
            finally:
                try:
                    process.stdout.close()
                except Exception:
                    pass

        t = threading.Thread(target=stream_logs, daemon=True)
        t.start()

        return process
