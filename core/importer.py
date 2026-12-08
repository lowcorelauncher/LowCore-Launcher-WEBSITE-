"""
Bring instances over from other launchers. Nothing here touches the original files: everything is COPIED.

Supported: Official Minecraft Launcher (+ TLauncher / SKLauncher profiles), Lunar Client
(.lunarclient offline/multiver, versioned offline/<ver>, profiles, & settings/game/profiles.json),
Prism / PolyMC / MultiMC, CurseForge app, Modrinth App, ATLauncher, GDLauncher - plus "any folder".
"""
import os
import re
import json
import time
import shutil
import sqlite3
import tempfile
import zipfile
from typing import Callable, Dict, List, Optional, Set, Tuple

try:
    from core.modinfo import guess_loader_and_version
except ImportError:
    def guess_loader_and_version(mods_dir: str) -> Tuple[Optional[str], Optional[str]]:
        if not mods_dir or not os.path.isdir(mods_dir):
            return None, None
        found_loader = None
        found_mc = None
        try:
            for fn in os.listdir(mods_dir):
                low = fn.lower()
                if not low.endswith(".jar"):
                    continue
                fp = os.path.join(mods_dir, fn)
                try:
                    with zipfile.ZipFile(fp, "r") as zf:
                        names = set(zf.namelist())
                        if "fabric.mod.json" in names:
                            found_loader = found_loader or "fabric"
                            meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                            deps = meta.get("depends") or {}
                            mc_req = deps.get("minecraft")
                            if isinstance(mc_req, list):
                                mc_req = mc_req[0] if mc_req else ""
                            if isinstance(mc_req, str):
                                m = re.search(r"(\d+\.\d+(?:\.\d+)?)", mc_req)
                                if m and m.group(1) != "1":
                                    found_mc = found_mc or m.group(1)
                        elif "quilt.mod.json" in names:
                            found_loader = found_loader or "quilt"
                        elif "META-INF/neoforge.mods.toml" in names:
                            found_loader = found_loader or "neoforge"
                        elif "META-INF/mods.toml" in names:
                            found_loader = found_loader or "forge"
                except Exception:
                    continue
        except OSError:
            pass
        return found_loader, found_mc

LOADER_NAMES = {
    "fabric": "Fabric",
    "quilt": "Quilt",
    "forge": "Forge",
    "neoforge": "NeoForge",
    "neo-forge": "NeoForge",
    "vanilla": "Vanilla",
}

_MC_RELEASE = re.compile(r"^\d+\.\d+(?:\.\d+)?$")
_MC_SNAPSHOT = re.compile(r"^\d{2}w\d{2}[a-z]$")
_MC_PRE = re.compile(r"^\d+\.\d+(?:\.\d+)?-(?:pre|rc)\d+$")
_MC_AT_END = re.compile(r"(\d+\.\d+(?:\.\d+)?(?:-(?:pre|rc)\d+)?|\d{2}w\d{2}[a-z])$")

# Minecraft options.txt / level.dat DataVersion -> MC version fallback (helps Lunar Client multiver)
_DATA_VERSION_TO_MC: Tuple[Tuple[int, str], ...] = (
    (4650, "1.21.11"),
    (4550, "1.21.10"),
    (4435, "1.21.8"),
    (4324, "1.21.5"),
    (4189, "1.21.4"),
    (4082, "1.21.3"),
    (4080, "1.21.2"),
    (3955, "1.21.1"),
    (3953, "1.21"),
    (3839, "1.20.6"),
    (3837, "1.20.5"),
    (3700, "1.20.4"),
    (3698, "1.20.3"),
    (3578, "1.20.2"),
    (3465, "1.20.1"),
    (3463, "1.20"),
    (3337, "1.19.4"),
    (3218, "1.19.3"),
    (3120, "1.19.2"),
    (3105, "1.19"),
    (2975, "1.18.2"),
    (2865, "1.18.1"),
    (2730, "1.17.1"),
    (2586, "1.16.5"),
    (2567, "1.16.1"),
    (2230, "1.15.2"),
    (1976, "1.14.4"),
)

# Things that belong to the OTHER launcher / are rebuilt by LowCore: never copied.
EXCLUDE_TOP = {
    "logs", "crash-reports", "versions", "libraries", "assets", "runtime", "natives", "webcache", "webcache2",
    "cache", ".fabric", ".mixin.out", "downloads", ".git",
    "launcher_profiles.json", "launcher_accounts.json", "launcher_msa_credentials.bin", "launcher_settings.json",
    "launcher_log.txt", "launcher_ui_state.json", "launcher_gamer_pics.json", "launcher_entitlements.json",
    "launcher_cef_log.txt", "usercache.json", "usernamecache.json", "tlauncherprofiles.json",
    "tlauncher_profiles.json", "tlauncher-library", "tlauncher",
    # Lunar Client runtime & engine bloat that should not pollute imported LowCore instances
    "jre", "jres", "textures", "icicle", "sentry", "offline", "profiles", "settings", "licenses", "lunar-assets",
    # metadata of other launchers (copying it would even overwrite LowCore's own instance.json)
    "instance.json", "instance.cfg", "mmc-pack.json", "minecraftinstance.json", "profile.json", "config.json",
    ".lowcore_managed.json",
}


# ------------------------------------------------------------------ small helpers

def looks_like_mc_version(v: str) -> bool:
    v = (v or "").strip()
    return bool(_MC_RELEASE.match(v) or _MC_SNAPSHOT.match(v) or _MC_PRE.match(v))


def _vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def _parse_cfg(path: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith(("[", "#", ";")) or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def _norm_loader(name: str) -> str:
    return LOADER_NAMES.get((name or "").strip().lower(), "Vanilla")


def format_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def _entry(source: str, name: str, mc: Optional[str], loader: str, game_dir: str, **extra) -> dict:
    e = {"source": source, "name": name, "mc_version": mc, "loader": loader, "game_dir": game_dir,
         "loader_version": None, "note": "", "guessed": False, "size": 0}
    e.update({k: v for k, v in extra.items() if v is not None})
    return e


def _guess_mc_from_options_txt(game_dir: str) -> Optional[str]:
    opt = os.path.join(game_dir, "options.txt")
    if not os.path.isfile(opt):
        return None
    try:
        with open(opt, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("version:"):
                    dv = int(line.split(":", 1)[1].strip())
                    for threshold, mc in _DATA_VERSION_TO_MC:
                        if dv >= threshold:
                            return mc
                    break
    except Exception:
        pass
    return None


def _guess_mc_from_latest_log(game_dir: str) -> Tuple[Optional[str], Optional[str]]:
    log_path = os.path.join(game_dir, "logs", "latest.log")
    if not os.path.isfile(log_path):
        return None, None
    try:
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            head = f.read(16384)
        loader = None
        if "FabricLoader" in head or "Loading Minecraft" in head and "fabric" in head.lower():
            loader = "Fabric"
        elif "NeoForge" in head:
            loader = "NeoForge"
        elif "MinecraftForge" in head or "fml" in head.lower():
            loader = "Forge"
        for pat in (
            r"Loading Minecraft\s+(\d+\.\d+(?:\.\d+)?)",
            r"Starting net\.minecraft.*?\b(\d+\.\d+(?:\.\d+)?)",
            r"Environment:.*?minecraft[=\s:]+(\d+\.\d+(?:\.\d+)?)",
            r"\[LC\]\s*Launched\s+Minecraft\s+(\d+\.\d+(?:\.\d+)?)",
        ):
            m = re.search(pat, head, re.I)
            if m and looks_like_mc_version(m.group(1)):
                return m.group(1), loader
    except Exception:
        pass
    return None, None


# ------------------------------------------------------------------ official launcher (and TLauncher / SKLauncher)

def parse_version_id(version_id: str, versions_dir: Optional[str] = None) -> Tuple[Optional[str], str, Optional[str], str]:
    """Official-launcher version id -> (minecraft version, loader, loader version, note)."""
    vid = (version_id or "").strip()

    if versions_dir:
        data = _read_json(os.path.join(versions_dir, vid, f"{vid}.json"))
        if isinstance(data, dict):
            libs = [str(l.get("name", "")) for l in data.get("libraries", []) if isinstance(l, dict)]
            for prefix, loader in (("net.fabricmc:fabric-loader", "Fabric"), ("org.quiltmc:quilt-loader", "Quilt"),
                                   ("net.neoforged:neoforge", "NeoForge"), ("net.neoforged.fancymodloader", "NeoForge"),
                                   ("net.minecraftforge:forge", "Forge"), ("net.minecraftforge:fmlloader", "Forge")):
                hit = next((l for l in libs if l.startswith(prefix)), None)
                if hit:
                    parts = hit.split(":")
                    mc = data.get("inheritsFrom")
                    return (mc if looks_like_mc_version(mc or "") else None), loader, (parts[2] if len(parts) > 2 else None), ""

    m = re.match(r"^(?:fabric|quilt)-loader-(?P<lv>.+?)-(?P<mc>.+)$", vid)
    if m and _MC_AT_END.search(m.group("mc")):
        loader = "Fabric" if vid.startswith("fabric") else "Quilt"
        return _MC_AT_END.search(m.group("mc")).group(1), loader, m.group("lv"), ""

    m = re.match(r"^(?P<mc>\d+\.\d+(?:\.\d+)?)-forge-?(?P<fv>.+)$", vid, re.I)
    if m:
        return m.group("mc"), "Forge", m.group("fv"), ""

    m = re.match(r"^neoforge-(?P<nv>\d+)\.(?P<minor>\d+)\.", vid, re.I)
    if m:
        major, minor = m.group("nv"), int(m.group("minor"))
        mc = f"1.{major}.{minor}" if minor else f"1.{major}"
        return mc, "NeoForge", vid.split("-", 1)[1], ""

    m = re.match(r"^(?P<mc>\d+\.\d+(?:\.\d+)?)-OptiFine", vid, re.I)
    if m:
        return m.group("mc"), "Vanilla", None, "OptiFine is not a mod loader: imported as Vanilla (Sodium + Iris on Fabric replace it)."

    if looks_like_mc_version(vid):
        return vid, "Vanilla", None, ""
    return None, "Vanilla", None, ""


def _latest_installed(versions_dir: str, snapshots: bool) -> Optional[str]:
    best = None
    try:
        names = os.listdir(versions_dir)
    except OSError:
        return None
    for n in names:
        if not os.path.isfile(os.path.join(versions_dir, n, f"{n}.json")):
            continue
        ok = _MC_RELEASE.match(n) or (snapshots and (_MC_SNAPSHOT.match(n) or _MC_PRE.match(n)))
        if ok and (best is None or _vtuple(n) > _vtuple(best)):
            best = n
    return best


def detect_official(root: str, source: str = "Minecraft Launcher") -> List[dict]:
    out, seen = [], set()
    versions_dir = os.path.join(root, "versions")
    for fname in ("launcher_profiles.json", "TlauncherProfiles.json", "tlauncher_profiles.json"):
        data = _read_json(os.path.join(root, fname))
        if not isinstance(data, dict):
            continue
        label = source if fname == "launcher_profiles.json" else "TLauncher"
        for prof in (data.get("profiles") or {}).values():
            if not isinstance(prof, dict):
                continue
            vid = (prof.get("lastVersionId") or "").strip()
            if vid.startswith("latest"):
                vid = _latest_installed(versions_dir, "snapshot" in vid) or ""
            if not vid:
                continue
            game_dir = prof.get("gameDir") or root
            if not os.path.isdir(game_dir):
                continue
            key = (vid, os.path.normcase(os.path.abspath(game_dir)))
            if key in seen:
                continue
            seen.add(key)
            mc, loader, lv, note = parse_version_id(vid, versions_dir)
            name = (prof.get("name") or "").strip() or (f"{loader} {mc}" if mc else vid)
            out.append(_entry(label, name, mc, loader, game_dir, loader_version=lv, note=note))
    return out


# ------------------------------------------------------------------ Lunar Client

def _has_mc_content(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    return any(
        os.path.isdir(os.path.join(path, d))
        for d in ("saves", "mods", "resourcepacks", "shaderpacks", "config", "screenshots")
    ) or os.path.isfile(os.path.join(path, "options.txt"))


def _normalize_lunar_mc_version(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).strip()
    if looks_like_mc_version(s):
        return s
    # Handles "1.21.4-fabric", "1_21_1", "v1.21.1", "1.8.9-lunar"
    s_dot = s.replace("_", ".")
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", s_dot)
    if m and looks_like_mc_version(m.group(1)):
        return m.group(1)
    return None


def _detect_lunar_loader_hint(raw_text: str, mods_dir: Optional[str] = None) -> str:
    txt = (raw_text or "").lower()
    if "neoforge" in txt:
        return "NeoForge"
    if "forge" in txt:
        return "Forge"
    if "quilt" in txt:
        return "Quilt"
    if "fabric" in txt:
        return "Fabric"
    if mods_dir and os.path.isdir(mods_dir):
        gl, _ = guess_loader_and_version(mods_dir)
        if gl:
            return _norm_loader(gl)
        try:
            if any(f.lower().endswith(".jar") for f in os.listdir(mods_dir)):
                return "Fabric"
        except OSError:
            pass
    return "Vanilla"


def _lunar_resolve_appdata_custom_dirs() -> List[str]:
    """Read %APPDATA%/lunarclient or ~/.config/lunarclient config files for custom game dirs."""
    extra_roots: List[str] = []
    home = os.path.expanduser("~")
    candidates = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        candidates.append(os.path.join(appdata, "lunarclient"))
    else:
        candidates += [
            os.path.join(home, ".config", "lunarclient"),
            os.path.join(home, "Library", "Application Support", "lunarclient"),
        ]
    for cfg_dir in candidates:
        for fn in ("settings.json", "config.json"):
            data = _read_json(os.path.join(cfg_dir, fn))
            if isinstance(data, dict):
                for key in ("customMinecraftDirectory", "minecraftDirectory", "gameDir", "lunarDir"):
                    val = data.get(key)
                    if isinstance(val, str) and os.path.isdir(val):
                        extra_roots.append(val)
    return extra_roots


def detect_lunar(root: str) -> List[dict]:
    """
    Detect instances & profiles inside a Lunar Client folder (e.g. ~/.lunarclient,
    .lunarclient/offline/multiver, .lunarclient/offline/<ver>, or .lunarclient/profiles/<name>).
    """
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return []

    out: List[dict] = []
    seen_keys: Set[Tuple[str, str, str]] = set()

    def add_unique(name: str, mc: Optional[str], loader: str, game_dir: str, **extra):
        norm_dir = os.path.normcase(os.path.abspath(game_dir))
        key = (norm_dir, str(mc or ""), str(extra.get("extra_mods_dir") or ""))
        if key in seen_keys:
            return
        seen_keys.add(key)
        out.append(_entry("Lunar Client", name, mc, loader, game_dir, **extra))

    # Locate the actual .lunarclient root even if user picked offline/ or multiver/ directly
    base_name = os.path.basename(root).lower()
    lunar_root = root
    if base_name in ("multiver", "offline", "profiles") or looks_like_mc_version(base_name):
        parent = os.path.dirname(root)
        if base_name == "multiver" and os.path.basename(parent).lower() == "offline":
            lunar_root = os.path.dirname(parent)
        elif os.path.basename(parent).lower() in ("offline", "profiles"):
            lunar_root = os.path.dirname(parent)
        elif os.path.isdir(os.path.join(parent, "offline")):
            lunar_root = parent

    offline_dir = os.path.join(lunar_root, "offline")
    multiver_dir = os.path.join(offline_dir, "multiver")
    profiles_dir = os.path.join(lunar_root, "profiles")

    # 1. Read Lunar Client JSON profile manifests (settings/game/profiles.json or profiles.json)
    for prof_json in (
        os.path.join(lunar_root, "settings", "game", "profiles.json"),
        os.path.join(lunar_root, "profiles.json"),
        os.path.join(lunar_root, "settings", "game", "launcher.json"),
    ):
        pdata = _read_json(prof_json)
        if not pdata:
            continue
        raw_profiles = []
        if isinstance(pdata, list):
            raw_profiles = pdata
        elif isinstance(pdata, dict):
            if isinstance(pdata.get("profiles"), list):
                raw_profiles = pdata["profiles"]
            elif isinstance(pdata.get("profiles"), dict):
                raw_profiles = list(pdata["profiles"].values())
            elif pdata.get("selectedVersion") or pdata.get("version"):
                raw_profiles = [pdata]

        for p in raw_profiles:
            if not isinstance(p, dict):
                continue
            mc = _normalize_lunar_mc_version(
                p.get("gameVersion") or p.get("mcVersion") or p.get("version") or p.get("selectedVersion") or ""
            )
            if not mc:
                continue
            pname = str(p.get("name") or p.get("displayName") or f"Lunar {mc}").strip()
            if "lunar" not in pname.lower():
                pname = f"Lunar · {pname}"
            gdir = (
                p.get("gameDir")
                or p.get("customGameDir")
                or p.get("minecraftDir")
                or p.get("modpackDir")
                or (os.path.join(profiles_dir, str(p.get("id"))) if p.get("id") and os.path.isdir(os.path.join(profiles_dir, str(p.get("id")))) else None)
                or (multiver_dir if os.path.isdir(multiver_dir) else None)
                or (os.path.join(offline_dir, mc) if os.path.isdir(os.path.join(offline_dir, mc)) else None)
            )
            if not gdir or not _has_mc_content(gdir):
                continue
            extra_mods = None
            ver_mods = os.path.join(multiver_dir, "mods", mc)
            if os.path.isdir(ver_mods):
                extra_mods = ver_mods
            loader_hint = " ".join([
                str(p.get("module") or ""),
                str(p.get("modpack") or ""),
                str(p.get("loader") or ""),
                str(p.get("branch") or ""),
                pname,
            ])
            loader = _detect_lunar_loader_hint(loader_hint, extra_mods or os.path.join(gdir, "mods"))
            note = "Imported from Lunar Client profile"
            if extra_mods:
                note += f" (+ mods/{mc} jars)"
            add_unique(pname, mc, loader, gdir, extra_mods_dir=extra_mods, note=note)

    # 2. Scan .lunarclient/profiles/<profile_name> (Lunar v3 custom/Fabric profiles)
    if os.path.isdir(profiles_dir):
        for d in sorted(os.listdir(profiles_dir)):
            p = os.path.join(profiles_dir, d)
            if not os.path.isdir(p) or d.startswith("."):
                continue
            meta = (
                _read_json(os.path.join(p, "profile.json"))
                or _read_json(os.path.join(p, "lunar_profile.json"))
                or {}
            )
            if not _has_mc_content(p):
                continue
            mc = _normalize_lunar_mc_version(
                (meta.get("gameVersion") or meta.get("mcVersion") or meta.get("version") or "")
                if isinstance(meta, dict) else ""
            )
            guessed = False
            loader = None
            if not mc:
                gl, gmc = guess_loader_and_version(os.path.join(p, "mods"))
                mc = gmc or _guess_mc_from_options_txt(p) or _guess_mc_from_latest_log(p)[0]
                if gl:
                    loader = _norm_loader(gl)
                guessed = True
            if not loader:
                hint = str(meta.get("loader") or meta.get("module") or d) if isinstance(meta, dict) else d
                loader = _detect_lunar_loader_hint(hint, os.path.join(p, "mods"))
            pname = (meta.get("name") if isinstance(meta, dict) else None) or f"Lunar Profile · {d}"
            add_unique(pname, mc, loader, p, guessed=guessed, note="Lunar Client custom profile")

    # 3. Scan .lunarclient/offline/<version>/ (e.g. 1.8.9, 1.20.4, 1.21.1, 1.21.4, multiver)
    if os.path.isdir(offline_dir):
        for d in sorted(os.listdir(offline_dir)):
            sub = os.path.join(offline_dir, d)
            if not os.path.isdir(sub) or d.startswith("."):
                continue
            if d.lower() == "multiver":
                continue
            mc = _normalize_lunar_mc_version(d)
            if not mc or not _has_mc_content(sub):
                continue
            loader = _detect_lunar_loader_hint(d, os.path.join(sub, "mods"))
            add_unique(f"Lunar Client {mc}", mc, loader, sub, note=f"Lunar Client offline/{d}")

    # 4. Scan .lunarclient/offline/multiver/ (shared Lunar multiver + versioned mods/<mc_ver>/)
    if os.path.isdir(multiver_dir) and _has_mc_content(multiver_dir):
        mods_root = os.path.join(multiver_dir, "mods")
        ver_subdirs: List[Tuple[str, str]] = []
        if os.path.isdir(mods_root):
            for sub_name in sorted(os.listdir(mods_root)):
                sub_path = os.path.join(mods_root, sub_name)
                ver = _normalize_lunar_mc_version(sub_name)
                if os.path.isdir(sub_path) and ver:
                    try:
                        has_jars = any(f.lower().endswith(".jar") for f in os.listdir(sub_path))
                    except OSError:
                        has_jars = False
                    if has_jars:
                        ver_subdirs.append((ver, sub_path))

        if ver_subdirs:
            for ver, vmods_path in ver_subdirs:
                loader = _detect_lunar_loader_hint("fabric", vmods_path)
                add_unique(
                    f"Lunar Client {ver}",
                    ver,
                    loader,
                    multiver_dir,
                    extra_mods_dir=vmods_path,
                    note=f"Includes Lunar multiver worlds, resource packs, settings & mods/{ver}",
                )

        # If no profile or versioned subfolder produced an entry for multiver yet, detect version via mods/options/log
        already_has_multiver = any(
            os.path.normcase(os.path.abspath(e["game_dir"])) == os.path.normcase(os.path.abspath(multiver_dir))
            for e in out
        )
        if not already_has_multiver:
            gl, gmc = guess_loader_and_version(mods_root)
            log_mc, log_loader = _guess_mc_from_latest_log(multiver_dir)
            opt_mc = _guess_mc_from_options_txt(multiver_dir)
            mc = gmc or log_mc or opt_mc
            loader = _norm_loader(gl) if gl else (log_loader or _detect_lunar_loader_hint("", mods_root))
            add_unique(
                f"Lunar Client {mc}" if mc else "Lunar Client (Multiver)",
                mc,
                loader,
                multiver_dir,
                guessed=bool(mc and not gmc),
                note="Lunar Client multiver game directory (worlds, settings, resource packs)",
            )

    # 5. If user browsed directly to a standalone folder containing saves/options inside Lunar
    if not out and _has_mc_content(root):
        gl, gmc = guess_loader_and_version(os.path.join(root, "mods"))
        log_mc, log_loader = _guess_mc_from_latest_log(root)
        mc = gmc or log_mc or _guess_mc_from_options_txt(root)
        loader = _norm_loader(gl) if gl else (log_loader or _detect_lunar_loader_hint("", os.path.join(root, "mods")))
        add_unique(
            os.path.basename(root) or "Lunar Client",
            mc,
            loader,
            root,
            guessed=True,
            note="Lunar Client directory",
        )

    return out


# ------------------------------------------------------------------ Prism / PolyMC / MultiMC

_PRISM_LOADERS = {
    "net.fabricmc.fabric-loader": "Fabric",
    "org.quiltmc.quilt-loader": "Quilt",
    "net.minecraftforge": "Forge",
    "net.neoforged": "NeoForge",
}


def parse_prism_instance(inst_dir: str, source: str = "Prism Launcher") -> Optional[dict]:
    pack = _read_json(os.path.join(inst_dir, "mmc-pack.json"))
    cfg = _parse_cfg(os.path.join(inst_dir, "instance.cfg"))
    if not isinstance(pack, dict) and not cfg:
        return None
    mc, loader, lv = None, "Vanilla", None
    for comp in (pack or {}).get("components", []):
        if not isinstance(comp, dict):
            continue
        uid, ver = comp.get("uid"), comp.get("version") or comp.get("cachedVersion")
        if uid == "net.minecraft":
            mc = ver
        elif uid in _PRISM_LOADERS:
            loader, lv = _PRISM_LOADERS[uid], ver
    game_dir = next((os.path.join(inst_dir, d) for d in ("minecraft", ".minecraft") if os.path.isdir(os.path.join(inst_dir, d))), None)
    if not game_dir:
        return None
    extra = {}
    try:
        secs = int(cfg.get("totalTimePlayed", 0))
        if secs > 0:
            extra["playtime_seconds"] = secs
        last = int(cfg.get("lastLaunchTime", 0))
        if last > 0:
            extra["last_played"] = last // 1000
    except ValueError:
        pass
    return _entry(source, cfg.get("name") or os.path.basename(inst_dir), mc, loader, game_dir, loader_version=lv, **extra)


def _prism_label(root: str) -> str:
    base = os.path.basename(os.path.normpath(root)).lower()
    return "PolyMC" if "polymc" in base else ("MultiMC" if "multimc" in base else "Prism Launcher")


def prism_instances_dir(root: str) -> str:
    for cfg_name in ("prismlauncher.cfg", "polymc.cfg", "multimc.cfg"):
        d = _parse_cfg(os.path.join(root, cfg_name)).get("InstanceDir")
        if d:
            return d if os.path.isabs(d) else os.path.join(root, d)
    return os.path.join(root, "instances")


def detect_prism_like(instances_dir: str, source: str = "Prism Launcher") -> List[dict]:
    out = []
    if not os.path.isdir(instances_dir):
        return out
    for d in sorted(os.listdir(instances_dir)):
        p = os.path.join(instances_dir, d)
        if d.startswith(("_", ".")) or not os.path.isdir(p):
            continue
        e = parse_prism_instance(p, source)
        if e:
            out.append(e)
    return out


# ------------------------------------------------------------------ CurseForge app

def parse_curseforge_instance(inst_dir: str) -> Optional[dict]:
    data = _read_json(os.path.join(inst_dir, "minecraftinstance.json"))
    if not isinstance(data, dict):
        return None
    base = data.get("baseModLoader") or {}
    bname = str(base.get("name") or "").lower()
    loader, lv = "Vanilla", None
    for prefix, name in (("neoforge-", "NeoForge"), ("forge-", "Forge"), ("fabric-", "Fabric"), ("quilt-", "Quilt")):
        if bname.startswith(prefix):
            loader, lv = name, bname[len(prefix):]
            break
    if loader == "Vanilla" and base:
        loader = {1: "Forge", 4: "Fabric", 5: "Quilt", 6: "NeoForge"}.get(base.get("type"), "Vanilla")
    mc = data.get("gameVersion") or base.get("minecraftVersion")
    return _entry("CurseForge", data.get("name") or os.path.basename(inst_dir), mc, loader, inst_dir, loader_version=lv)


def detect_curseforge(instances_dir: str) -> List[dict]:
    out = []
    if os.path.isdir(instances_dir):
        for d in sorted(os.listdir(instances_dir)):
            p = os.path.join(instances_dir, d)
            e = parse_curseforge_instance(p) if os.path.isdir(p) else None
            if e:
                out.append(e)
    return out


# ------------------------------------------------------------------ Modrinth App

def _read_modrinth_db(db_path: str) -> Dict[str, dict]:
    rows: Dict[str, dict] = {}

    def query(path: str, uri: bool) -> None:
        con = sqlite3.connect(path, uri=uri)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(profiles)")}
            want = [c for c in ("path", "name", "game_version", "mod_loader", "mod_loader_version") if c in cols]
            if "path" not in want or "game_version" not in want:
                return
            for r in con.execute(f"SELECT {', '.join(want)} FROM profiles"):
                rec = dict(zip(want, r))
                rows[str(rec["path"])] = rec
        finally:
            con.close()

    try:
        query("file:" + db_path.replace("\\", "/") + "?mode=ro", True)
    except Exception:
        tmp = tempfile.mkdtemp()  # app running / locked: read a private copy instead
        try:
            for suffix in ("", "-wal", "-shm"):
                if os.path.exists(db_path + suffix):
                    shutil.copy2(db_path + suffix, os.path.join(tmp, "app.db" + suffix))
            query(os.path.join(tmp, "app.db"), False)
        except Exception:
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return rows


def detect_modrinth_app(root: str) -> List[dict]:
    profiles_dir = os.path.join(root, "profiles")
    if not os.path.isdir(profiles_dir):
        return []
    rows = _read_modrinth_db(os.path.join(root, "app.db")) if os.path.isfile(os.path.join(root, "app.db")) else {}
    out = []
    for d in sorted(os.listdir(profiles_dir)):
        p = os.path.join(profiles_dir, d)
        if not os.path.isdir(p):
            continue
        row = rows.get(d)
        if row and row.get("game_version"):
            out.append(_entry("Modrinth App", row.get("name") or d, row["game_version"], _norm_loader(row.get("mod_loader")), p,
                              loader_version=row.get("mod_loader_version")))
        else:
            e = parse_loose_game_dir(p, "Modrinth App")
            if e:
                out.append(e)
    return out


# ------------------------------------------------------------------ ATLauncher / GDLauncher

def parse_atlauncher_instance(inst_dir: str) -> Optional[dict]:
    data = _read_json(os.path.join(inst_dir, "instance.json"))
    if not isinstance(data, dict) or not isinstance(data.get("launcher"), dict):
        return None  # (LowCore's own instance.json has no "launcher" block)
    launcher = data["launcher"]
    m = re.match(r"^\d+\.\d+(?:\.\d+)?", str(data.get("id") or ""))
    mc = m.group(0) if m else None
    lv = launcher.get("loaderVersion") if isinstance(launcher.get("loaderVersion"), dict) else {}
    return _entry("ATLauncher", launcher.get("name") or os.path.basename(inst_dir), mc, _norm_loader(lv.get("type")), inst_dir,
                  loader_version=lv.get("version"))


def parse_gdlauncher_instance(inst_dir: str) -> Optional[dict]:
    data = _read_json(os.path.join(inst_dir, "config.json"))
    loader = data.get("loader") if isinstance(data, dict) else None
    if not isinstance(loader, dict) or not loader.get("mcVersion"):
        return None
    return _entry("GDLauncher", os.path.basename(inst_dir), loader.get("mcVersion"), _norm_loader(loader.get("loaderType")), inst_dir,
                  loader_version=loader.get("loaderVersion"))


def _detect_children(instances_dir: str, parsers) -> List[dict]:
    out = []
    if os.path.isdir(instances_dir):
        for d in sorted(os.listdir(instances_dir)):
            p = os.path.join(instances_dir, d)
            if os.path.isdir(p):
                for parse in parsers:
                    e = parse(p)
                    if e:
                        out.append(e)
                        break
    return out


# ------------------------------------------------------------------ any folder (best effort)

def parse_loose_game_dir(path: str, source: str = "Folder") -> Optional[dict]:
    has_game_files = _has_mc_content(path)
    if not has_game_files:
        return None
    loader, mc = guess_loader_and_version(os.path.join(path, "mods"))
    if not mc:
        log_mc, log_loader = _guess_mc_from_latest_log(path)
        mc = log_mc or _guess_mc_from_options_txt(path)
        if not loader and log_loader:
            loader = log_loader
    return _entry(source, os.path.basename(os.path.normpath(path)) or "Imported", mc, _norm_loader(loader or "vanilla"), path,
                  guessed=True)


# ------------------------------------------------------------------ discovery

def default_sources() -> List[Tuple[str, str]]:
    """(kind, folder) pairs worth checking on this computer."""
    home = os.path.expanduser("~")
    srcs: List[Tuple[str, str]] = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        localapp = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        srcs += [
            ("official", os.path.join(appdata, ".minecraft")),
            ("lunar", os.path.join(home, ".lunarclient")),
            ("lunar", os.path.join(appdata, ".lunarclient")),
            ("lunar", os.path.join(localapp, ".lunarclient")),
            ("prism", os.path.join(appdata, "PrismLauncher")),
            ("prism", os.path.join(appdata, "PolyMC")),
            ("prism", os.path.join(appdata, "MultiMC")),
            ("curseforge", os.path.join(home, "curseforge", "minecraft", "Instances")),
            ("curseforge", os.path.join(home, "Documents", "curseforge", "minecraft", "Instances")),
            ("modrinth", os.path.join(appdata, "ModrinthApp")),
            ("modrinth", os.path.join(appdata, "com.modrinth.theseus")),
            ("atlauncher", os.path.join(appdata, "ATLauncher", "instances")),
            ("gdlauncher", os.path.join(appdata, "gdlauncher_next", "instances")),
        ]
    else:
        share = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        mac = os.path.join(home, "Library", "Application Support")
        srcs += [
            ("official", os.path.join(home, ".minecraft")),
            ("official", os.path.join(mac, "minecraft")),
            ("lunar", os.path.join(home, ".lunarclient")),
            ("lunar", os.path.join(share, "lunarclient")),
            ("lunar", os.path.join(home, ".var", "app", "com.lunarclient.LunarClient", "data", ".lunarclient")),
            ("lunar", os.path.join(mac, "lunarclient")),
            ("prism", os.path.join(share, "PrismLauncher")),
            ("prism", os.path.join(share, "PolyMC")),
            ("prism", os.path.join(home, ".var", "app", "org.prismlauncher.PrismLauncher", "data", "PrismLauncher")),
            ("prism", os.path.join(mac, "PrismLauncher")),
            ("modrinth", os.path.join(share, "ModrinthApp")),
            ("modrinth", os.path.join(mac, "ModrinthApp")),
            ("atlauncher", os.path.join(share, "ATLauncher", "instances")),
            ("curseforge", os.path.join(home, "curseforge", "minecraft", "Instances")),
        ]
    for custom_root in _lunar_resolve_appdata_custom_dirs():
        srcs.append(("lunar", custom_root))
    return srcs


def _run_source(kind: str, path: str) -> List[dict]:
    if not os.path.isdir(path):
        return []
    try:
        if kind == "official":
            return detect_official(path)
        if kind == "lunar":
            return detect_lunar(path)
        if kind == "prism":
            return detect_prism_like(prism_instances_dir(path), _prism_label(path))
        if kind == "curseforge":
            return detect_curseforge(path)
        if kind == "modrinth":
            return detect_modrinth_app(path)
        if kind == "atlauncher":
            return _detect_children(path, [parse_atlauncher_instance])
        if kind == "gdlauncher":
            return _detect_children(path, [parse_gdlauncher_instance])
    except Exception:
        return []
    return []


def _finish(entries: List[dict], with_sizes: bool) -> List[dict]:
    seen, out = set(), []
    for e in entries:
        key = (
            os.path.normcase(os.path.abspath(e["game_dir"])),
            e["name"].lower(),
            e.get("mc_version"),
            e["loader"],
            str(e.get("extra_mods_dir") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        if with_sizes:
            e["size"] = dir_size(e["game_dir"], include_worlds=True)
        out.append(e)
    return sorted(out, key=lambda e: (e["source"], e["name"].lower()))


def scan_default(with_sizes: bool = True) -> List[dict]:
    entries: List[dict] = []
    for kind, path in default_sources():
        entries += _run_source(kind, path)
    return _finish(entries, with_sizes)


def _is_lunar_path(path: str, names: Set[str]) -> bool:
    low_path = path.lower()
    if "lunarclient" in low_path or ".lunarclient" in low_path:
        return True
    if "offline" in names and os.path.isdir(os.path.join(path, "offline")):
        return True
    if os.path.isdir(os.path.join(path, "settings", "game")):
        return True
    if os.path.basename(path).lower() == "multiver" and os.path.basename(os.path.dirname(path)).lower() == "offline":
        return True
    return False


def scan_folder(path: str, with_sizes: bool = True) -> List[dict]:
    """Smart scan of a folder the user picked: a launcher folder, an instances folder or a single instance."""
    path = os.path.abspath(path)
    entries: List[dict] = []
    if not os.path.isdir(path):
        return entries

    single_parsers = [parse_prism_instance, parse_curseforge_instance, parse_atlauncher_instance, parse_gdlauncher_instance]
    names = set(os.listdir(path))

    if _is_lunar_path(path, names):
        entries += detect_lunar(path)
    if "launcher_profiles.json" in names or "TlauncherProfiles.json" in names or ("versions" in names and "libraries" in names):
        entries += detect_official(path)
    for parse in single_parsers:
        e = parse(path)
        if e:
            entries.append(e)
            break
    if "profiles" in names and os.path.isdir(os.path.join(path, "profiles")) and not _is_lunar_path(path, names):
        entries += detect_modrinth_app(path)
    for sub in ("instances", "Instances"):
        if sub in names:
            entries += detect_prism_like(os.path.join(path, sub), _prism_label(path))
            entries += detect_curseforge(os.path.join(path, sub))
            entries += _detect_children(os.path.join(path, sub), [parse_atlauncher_instance, parse_gdlauncher_instance])
    if not entries:  # the folder itself may be an "instances" folder
        entries += detect_prism_like(path, _prism_label(path))
        entries += detect_curseforge(path)
        entries += _detect_children(path, [parse_atlauncher_instance, parse_gdlauncher_instance])
    if not entries:
        for candidate in (os.path.join(path, "minecraft"), os.path.join(path, ".minecraft"), path):
            e = parse_loose_game_dir(candidate)
            if e:
                entries.append(e)
                break
    return _finish(entries, with_sizes)


# ------------------------------------------------------------------ copying

def _excluded(name: str, is_dir: bool, include_worlds: bool) -> bool:
    low = name.lower()
    if low in EXCLUDE_TOP or low.startswith(("hs_err_pid", "zulu", "lunar", "ichor", "genesis")) or low.endswith(".lock"):
        return True
    return is_dir and low == "saves" and not include_worlds


def _walk_files(src: str, include_worlds: bool):
    for root, dirs, files in os.walk(src):
        if os.path.normpath(root) == os.path.normpath(src):
            dirs[:] = [d for d in dirs if not _excluded(d, True, include_worlds)]
            files = [f for f in files if not _excluded(f, False, include_worlds)]
        for f in files:
            p = os.path.join(root, f)
            if not os.path.islink(p):
                yield p


def dir_size(path: str, include_worlds: bool = True) -> int:
    total = 0
    try:
        for p in _walk_files(path, include_worlds):
            try:
                total += os.path.getsize(p)
            except OSError:
                pass
    except OSError:
        pass
    return total


def copy_instance_files(src: str, dst: str, include_worlds: bool = True,
                        progress_cb: Optional[Callable[[int, int], None]] = None,
                        extra_mods_dir: Optional[str] = None) -> List[str]:
    """Copies the game folder (plus optional versioned extra_mods_dir for Lunar). Returns failed files."""
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    try:
        common = os.path.commonpath([src, dst])
    except ValueError:  # different drives: no overlap possible
        common = None
    if common in (src, dst):  # same folder, one inside the other: copying would loop or overwrite itself
        raise ValueError("The source folder and the new instance folder overlap.")

    files = list(_walk_files(src, include_worlds))
    extra_mod_files: List[str] = []
    if extra_mods_dir and os.path.isdir(extra_mods_dir):
        try:
            for fn in os.listdir(extra_mods_dir):
                fp = os.path.join(extra_mods_dir, fn)
                if os.path.isfile(fp) and fn.lower().endswith((".jar", ".jar.disabled")):
                    extra_mod_files.append(fp)
        except OSError:
            pass

    sizes = {}
    for p in files + extra_mod_files:
        try:
            sizes[p] = os.path.getsize(p)
        except OSError:
            sizes[p] = 0
    total, done, failed, last_emit = sum(sizes.values()), 0, [], 0.0

    for p in files:
        rel = os.path.relpath(p, src)
        # never let a file land inside the instance's own metadata
        if rel.lower() == "instance.json":
            continue
        target = os.path.join(dst, rel)
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(p, target)
        except OSError as e:
            failed.append(f"{rel}: {e}")
        done += sizes[p]
        if progress_cb and time.time() - last_emit > 0.1:
            last_emit = time.time()
            progress_cb(done, total)

    if extra_mod_files:
        dst_mods = os.path.join(dst, "mods")
        os.makedirs(dst_mods, exist_ok=True)
        for mp in extra_mod_files:
            fn = os.path.basename(mp)
            target = os.path.join(dst_mods, fn)
            try:
                shutil.copy2(mp, target)
            except OSError as e:
                failed.append(f"mods/{fn}: {e}")
            done += sizes[mp]
            if progress_cb and time.time() - last_emit > 0.1:
                last_emit = time.time()
                progress_cb(done, total)

    if progress_cb:
        progress_cb(total, total)
    return failed


def _unique_name(name: str, taken: Set[str]) -> str:
    if name.lower() not in taken:
        return name
    n = 2
    while f"{name} ({n})".lower() in taken:
        n += 1
    return f"{name} ({n})"


def import_entry(entry: dict, inst_mgr, include_worlds: bool = True,
                 progress_cb: Optional[Callable[[int, int], None]] = None,
                 taken_names: Optional[Set[str]] = None) -> dict:
    """Creates a LowCore instance for `entry` and copies its files."""
    mc = entry.get("mc_version")
    if not mc or not looks_like_mc_version(mc):
        raise ValueError("Minecraft version unknown")
    taken = set(taken_names or {i.get("name", "").lower() for i in inst_mgr.list_instances()})
    name = _unique_name(entry["name"], taken)
    loader = entry.get("loader") or "Vanilla"

    inst = inst_mgr.create_instance(name, mc, loader)
    try:
        failed = copy_instance_files(
            entry["game_dir"],
            inst["path"],
            include_worlds,
            progress_cb,
            extra_mods_dir=entry.get("extra_mods_dir"),
        )
        meta_path = os.path.join(inst["path"], "instance.json")
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        meta["imported_from"] = entry.get("source", "")
        if entry.get("loader_version"):
            meta["loader_version"] = entry["loader_version"]
        if entry.get("playtime_seconds"):
            meta["playtime_seconds"] = int(entry["playtime_seconds"])
        if entry.get("last_played"):
            meta["last_played"] = int(entry["last_played"])
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=4)
    except Exception:
        inst_mgr.delete_instance(inst["path"])  # do not leave a half-imported instance behind
        raise
    return {
        "name": name,
        "folder": os.path.basename(inst["path"]),
        "path": inst["path"],
        "mc_version": mc,
        "loader": loader,
        "failed_files": failed,
    }
