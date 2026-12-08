"""
LowCore Client — "Fully Optimized" Mod Suite & Dependency Engine.

Scans an instance's mods/ folder (via fabric.mod.json, quilt.mod.json, mods.toml,
LowCore manifests, and normalized filename tokens), detects any FPS/performance mods
already installed so they are NEVER duplicated, and downloads every missing optimization
mod plus its Modrinth `required` dependencies for the target Minecraft version & loader.
"""
import json
import os
import re
import shutil
import zipfile
from typing import Callable, Dict, List, Optional, Set, Tuple

from core.version import APP_VERSION

# Master catalog of proven, compatible Minecraft performance / optimization mods on Modrinth.
# Ordered carefully: core APIs & rendering foundation first, then CPU/tick/memory/culling/micro-opt.
# Modrinth's API automatically resolves any additional `required` dependencies (e.g. fzzy-config,
# fabric-language-kotlin, yacl, cloth-config, placeholder-api) and skips `incompatible` mods.
FULL_OPTIMIZATION_CATALOG: List[dict] = [
    # ---- Loader API Foundation ----
    {
        "slug": "fabric-api",
        "name": "Fabric API",
        "loaders": ["fabric"],
        "mod_ids": ["fabric-api", "fabric"],
        "alt_slugs": [],
        "category": "Core API",
    },
    {
        "slug": "qsl",
        "name": "Quilted Fabric API (QFAPI)",
        "loaders": ["quilt"],
        "mod_ids": ["quilted_fabric_api", "qsl", "fabric-api"],
        "alt_slugs": ["qfapi"],
        "category": "Core API",
    },
    # ---- Rendering & GPU Pipeline ----
    {
        "slug": "sodium",
        "name": "Sodium",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["sodium"],
        "alt_slugs": [],
        "conflicts_with": ["embeddium", "optifine"],
        "category": "Rendering Engine",
    },
    {
        "slug": "embeddium",
        "name": "Embeddium",
        "loaders": ["forge", "neoforge"],
        "mod_ids": ["embeddium"],
        "alt_slugs": [],
        "conflicts_with": ["sodium", "optifine"],
        "category": "Rendering Engine",
    },
    {
        "slug": "sodium-extra",
        "name": "Sodium Extra",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["sodium-extra", "sodium_extra"],
        "alt_slugs": [],
        "category": "Rendering Engine",
    },
    {
        "slug": "reeses-sodium-options",
        "name": "Reese's Sodium Options",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["reeses-sodium-options", "reeses_sodium_options"],
        "alt_slugs": [],
        "category": "Rendering UI",
    },
    {
        "slug": "indium",
        "name": "Indium",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["indium"],
        "alt_slugs": [],
        "category": "Rendering Bridge",
    },
    {
        "slug": "immediatelyfast",
        "name": "ImmediatelyFast",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["immediatelyfast"],
        "alt_slugs": [],
        "category": "Immediate Rendering",
    },
    {
        "slug": "entityculling",
        "name": "Entity Culling",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["entityculling", "entity-culling"],
        "alt_slugs": [],
        "category": "Occlusion Culling",
    },
    {
        "slug": "moreculling",
        "name": "More Culling",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["moreculling", "more-culling"],
        "alt_slugs": [],
        "category": "Block & Face Culling",
        "server_risk": True,
        "risk_reason": "Aggressively culls block faces, signs, and item frames; can conflict with server resource packs or Sodium versions.",
    },
    {
        "slug": "enhanced-block-entities",
        "name": "Enhanced Block Entities",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["enhancedblockentities", "enhanced-block-entities"],
        "alt_slugs": [],
        "category": "Tile Entity Baking",
        "server_risk": True,
        "risk_reason": "Replaces chest, sign, and bed rendering pipelines; can crash on multiplayer hubs or custom server resource packs.",
    },
    {
        "slug": "dynamic-fps",
        "name": "Dynamic FPS",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["dynamicfps", "dynamic-fps"],
        "alt_slugs": [],
        "category": "Background Throttling",
    },
    # ---- CPU Tick, AI, Lighting & Chunk Threading ----
    {
        "slug": "lithium",
        "name": "Lithium",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["lithium"],
        "alt_slugs": [],
        "conflicts_with": ["radium"],
        "category": "Tick & Physics Engine",
        "server_risk": True,
        "risk_reason": "Modifies physics & collision math (primarily helps singleplayer; some strict PvP anticheats flag physics-altering mods).",
    },
    {
        "slug": "radium",
        "name": "Radium Reforged",
        "loaders": ["forge", "neoforge"],
        "mod_ids": ["radium"],
        "alt_slugs": [],
        "conflicts_with": ["lithium"],
        "category": "Tick & Physics Engine",
        "server_risk": True,
        "risk_reason": "Modifies physics & collision math (primarily helps singleplayer; some strict servers flag physics-altering mods).",
    },
    {
        "slug": "c2me-fabric",
        "name": "C2ME (Concurrent Chunks)",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["c2me", "c2me-fabric"],
        "alt_slugs": ["c2me"],
        "category": "Multicore Chunks",
        "server_risk": True,
        "risk_reason": "Concurrent chunk threading can crash or desync on multiplayer servers, older CPUs, or newer Minecraft versions.",
    },
    {
        "slug": "noisium",
        "name": "Noisium",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["noisium"],
        "alt_slugs": [],
        "category": "Worldgen Optimization",
    },
    {
        "slug": "scalablelux",
        "name": "ScalableLux",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["scalablelux"],
        "alt_slugs": [],
        "conflicts_with": ["starlight"],
        "category": "Lighting Engine",
    },
    {
        "slug": "starlight",
        "name": "Starlight",
        "loaders": ["fabric", "quilt", "forge"],
        "mod_ids": ["starlight"],
        "alt_slugs": [],
        "conflicts_with": ["scalablelux"],
        "category": "Lighting Engine",
    },
    {
        "slug": "threadtweak",
        "name": "ThreadTweak",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["threadtweak", "smoothboot"],
        "alt_slugs": ["smoothboot"],
        "category": "Thread Scheduling",
    },
    {
        "slug": "vmp-fabric",
        "name": "Very Many Players (VMP)",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["vmp", "vmp-fabric"],
        "alt_slugs": ["very-many-players"],
        "category": "Entity & Player Scaling",
        "server_risk": True,
        "risk_reason": "Alters entity/player tracking and chunk packet handling; can cause disconnects or crashes on some Paper/Aternos servers.",
    },
    # ---- Memory, Heap Allocation & Leak Fixes ----
    {
        "slug": "ferrite-core",
        "name": "FerriteCore",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["ferritecore", "ferrite-core"],
        "alt_slugs": [],
        "category": "Memory Reduction",
    },
    {
        "slug": "modernfix",
        "name": "ModernFix",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["modernfix"],
        "alt_slugs": [],
        "category": "Memory & Startup",
        "server_risk": True,
        "risk_reason": "Injects deep core game & entity mixins; occasionally flagged by strict server modlists or anticheats.",
    },
    {
        "slug": "memoryleakfix",
        "name": "Memory Leak Fix",
        "loaders": ["fabric", "quilt", "forge"],
        "mod_ids": ["memoryleakfix"],
        "alt_slugs": [],
        "category": "Leak Prevention",
    },
    {
        "slug": "fastload",
        "name": "Fastload",
        "loaders": ["fabric", "quilt", "forge"],
        "mod_ids": ["fastload"],
        "alt_slugs": [],
        "category": "World Load Speed",
        "server_risk": True,
        "risk_reason": "Alters chunk & world join timing; can cause early-join position/packet desync flags on strict servers.",
    },
    {
        "slug": "fastquit",
        "name": "FastQuit",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["fastquit"],
        "alt_slugs": [],
        "category": "Async World Save",
    },
    # ---- Micro-Optimizations, Particles, Networking & Utility ----
    {
        "slug": "badoptimizations",
        "name": "BadOptimizations",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["badoptimizations", "bad_optimizations"],
        "alt_slugs": [],
        "category": "Micro-Optimizations",
        "server_risk": True,
        "risk_reason": "Modifies client tick & update loops; some competitive servers disallow or flag tick-altering mods.",
    },
    {
        "slug": "krypton",
        "name": "Krypton",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["krypton"],
        "alt_slugs": [],
        "category": "Network Stack",
        "server_risk": True,
        "risk_reason": "Replaces Netty networking & packet flushing; can trigger strict packet-timing anticheats (Grim, Polar, Watchdog).",
    },
    {
        "slug": "clumps",
        "name": "Clumps",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["clumps"],
        "alt_slugs": [],
        "category": "XP Orb Merging",
    },
    {
        "slug": "particle-core",
        "name": "Particle Core",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["particle_core", "particle-core"],
        "alt_slugs": [],
        "category": "Particle Culling",
    },
    {
        "slug": "let-me-despawn",
        "name": "Let Me Despawn",
        "loaders": ["fabric", "quilt", "neoforge", "forge"],
        "mod_ids": ["letmedespawn", "let-me-despawn"],
        "alt_slugs": [],
        "category": "Entity Cleanup",
    },
    {
        "slug": "debugify",
        "name": "Debugify",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["debugify"],
        "alt_slugs": [],
        "category": "Vanilla Bug & Lag Fixes",
        "server_risk": True,
        "risk_reason": "Patches vanilla movement, input, and hit-delay bugs — frequently flagged by anticheats or disallowed on multiplayer servers.",
    },
    {
        "slug": "language-reload",
        "name": "Language Reload",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["languagereload", "language-reload"],
        "alt_slugs": [],
        "category": "Instant Language Reload",
    },
    {
        "slug": "rrls",
        "name": "Remove Reloading Screen",
        "loaders": ["fabric", "quilt", "neoforge"],
        "mod_ids": ["rrls", "remove-reloading-screen"],
        "alt_slugs": ["remove-reloading-screen"],
        "category": "Async Resource Reload",
        "server_risk": True,
        "risk_reason": "Lets you move/interact while server resource packs reload; restricted on some multiplayer servers.",
    },
    {
        "slug": "modmenu",
        "name": "Mod Menu",
        "loaders": ["fabric", "quilt"],
        "mod_ids": ["modmenu"],
        "alt_slugs": [],
        "category": "Mod Config UI",
    },
]

# Common library / dependency slugs mapped to their in-jar mod IDs for duplicate-free checks
COMMON_DEPENDENCY_MOD_IDS: Dict[str, List[str]] = {
    "fabric-api": ["fabric-api", "fabric"],
    "fabric-language-kotlin": ["fabric-language-kotlin", "fabric_language_kotlin"],
    "cloth-config": ["cloth-config", "cloth-config2", "cloth_config"],
    "yacl": ["yet_another_config_lib_v3", "yacl", "yet-another-config-lib"],
    "fzzy-config": ["fzzy_config", "fzzy-config"],
    "architectury-api": ["architectury"],
    "placeholder-api": ["placeholder-api"],
    "collective": ["collective"],
}


# Extra well-known Modrinth mods that commonly trigger bans or are disallowed on multiplayer servers
EXTRA_SERVER_RISK_MODS: Dict[str, str] = {
    "freecam": "Lets you detach your camera and look through walls — banned on almost all multiplayer/PvP servers.",
    "tweakeroo": "Includes automated placement, freecam, and client movement tweaks — banned on many competitive servers.",
    "litematica": "Easy-place / printer features can trigger anticheats or break server rules on many servers.",
    "xaerosminimap": "Entity/cave radar on minimaps is disallowed on many PvP & competitive servers (use Fair-Play edition if allowed).",
    "xaerosworldmap": "World map / radar features are restricted on some competitive servers.",
    "journeymap": "Entity & cave radar features are disallowed on many multiplayer servers.",
    "inventoryprofilesnext": "Automated inventory sorting/refilling sends fast click packets that can trigger anticheat bans.",
    "itemscroller": "Fast crafting/scrolling packet macros can trigger anticheat bans on strict servers.",
    "chesttracker": "Stores container contents across worlds; disallowed on some competitive servers.",
    "baritone": "Automated pathfinding/bot mod — strictly banned on virtually all multiplayer servers.",
}


def norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def get_catalog_risk_mods(loader: str = "Fabric") -> List[dict]:
    """Return list of catalog optimization mods flagged as potentially risky on multiplayer servers."""
    target_loader = (loader or "Fabric").strip().lower()
    if target_loader == "vanilla":
        target_loader = "fabric"
    return [
        {
            "slug": m["slug"],
            "name": m["name"],
            "reason": m.get("risk_reason", "May trigger anticheats or be disallowed on some multiplayer servers."),
        }
        for m in FULL_OPTIMIZATION_CATALOG
        if m.get("server_risk") and target_loader in m.get("loaders", [])
    ]


def get_server_risk_warning(slug: str = "", title: str = "") -> Optional[str]:
    """Return a ban-risk warning reason if the given mod slug/title is known to be risky on multiplayer servers."""
    tokens = {norm_token(slug), norm_token(title)}
    tokens.discard("")
    if not tokens:
        return None
    for spec in FULL_OPTIMIZATION_CATALOG:
        if not spec.get("server_risk"):
            continue
        spec_tokens = {norm_token(spec.get("slug", "")), norm_token(spec.get("name", ""))}
        for mid in spec.get("mod_ids") or []:
            spec_tokens.add(norm_token(mid))
        if tokens & spec_tokens:
            return spec.get("risk_reason") or "May trigger anticheats or be disallowed on some multiplayer servers."
    for key, reason in EXTRA_SERVER_RISK_MODS.items():
        if any(key in t for t in tokens):
            return reason
    return None


def _filename_base_token(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    if filename.lower().endswith(".jar.disabled"):
        stem = filename[:-len(".jar.disabled")]
    cleaned = re.sub(
        r"(?:[-_+ ]+(?:mc)?[vr]?\d+(?:\.\d+)*.*|[-_+]+(?:fabric|forge|neoforge|quilt|universal)(?:[-_+].*)?)$",
        "",
        stem,
        flags=re.IGNORECASE,
    )
    return norm_token(cleaned or stem)


def scan_installed_mods(instance_dir: str) -> dict:
    """
    Thoroughly scan <instance_dir>/mods/ and .lowcore_content_manifest.json.
    Returns:
        {
            "mod_ids": set[str] (normalized),
            "raw_ids": set[str] (lowercase original mod ids),
            "names": set[str] (normalized display names & filename bases),
            "project_ids": set[str] (Modrinth project IDs),
            "files": dict[normalized_id_or_base -> filename],
            "jar_count": int,
        }
    """
    result = {
        "mod_ids": set(),
        "raw_ids": set(),
        "names": set(),
        "project_ids": set(),
        "files": {},
        "jar_count": 0,
    }
    if not instance_dir or not os.path.isdir(instance_dir):
        return result

    mods_dir = os.path.join(instance_dir, "mods")
    if not os.path.isdir(mods_dir):
        return result

    try:
        entries = os.listdir(mods_dir)
    except OSError:
        return result

    entries_lower = {e.lower(): e for e in entries}

    # 1. Read LowCore Modrinth content manifest
    manifest_path = os.path.join(instance_dir, ".lowcore_content_manifest.json")
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                mdata = json.load(f) or {}
            mods_bucket = mdata.get("mods", {})
            if isinstance(mods_bucket, dict):
                for pid, meta in mods_bucket.items():
                    if not isinstance(meta, dict):
                        continue
                    rec_files = meta.get("files") or []
                    hit = next((os.path.basename(rf) for rf in rec_files if os.path.basename(rf).lower() in entries_lower), None)
                    if hit:
                        real_name = entries_lower[hit.lower()]
                        result["project_ids"].add(str(pid))
                        for key in (meta.get("slug", ""), meta.get("title", "")):
                            tok = norm_token(key)
                            if tok:
                                result["mod_ids"].add(tok)
                                result["names"].add(tok)
                                result["files"].setdefault(tok, real_name)
        except Exception:
            pass

    # 2. Inspect actual .jar / .jar.disabled archives inside mods/
    for fname in entries:
        low = fname.lower()
        if not (low.endswith(".jar") or low.endswith(".jar.disabled")):
            continue
        full_path = os.path.join(mods_dir, fname)
        if not os.path.isfile(full_path):
            continue
        result["jar_count"] += 1

        base_tok = _filename_base_token(fname)
        if base_tok:
            result["names"].add(base_tok)
            result["files"].setdefault(base_tok, fname)

        try:
            with zipfile.ZipFile(full_path, "r") as zf:
                names = set(zf.namelist())
                if "fabric.mod.json" in names:
                    raw = zf.read("fabric.mod.json").decode("utf-8", errors="ignore")
                    meta = json.loads(raw)
                    for mid in [meta.get("id", "")] + list(meta.get("provides") or []):
                        if isinstance(mid, str) and mid.strip():
                            result["raw_ids"].add(mid.strip().lower())
                            tok = norm_token(mid)
                            if tok:
                                result["mod_ids"].add(tok)
                                result["files"].setdefault(tok, fname)
                    mname = meta.get("name", "")
                    if isinstance(mname, str) and mname.strip():
                        ntok = norm_token(mname)
                        if ntok:
                            result["names"].add(ntok)
                            result["files"].setdefault(ntok, fname)
                elif "quilt.mod.json" in names:
                    raw = zf.read("quilt.mod.json").decode("utf-8", errors="ignore")
                    ql = (json.loads(raw) or {}).get("quilt_loader", {})
                    ids = [ql.get("id", "")]
                    for p in ql.get("provides") or []:
                        if isinstance(p, dict) and p.get("id"):
                            ids.append(p["id"])
                        elif isinstance(p, str):
                            ids.append(p)
                    for mid in ids:
                        if isinstance(mid, str) and mid.strip():
                            result["raw_ids"].add(mid.strip().lower())
                            tok = norm_token(mid)
                            if tok:
                                result["mod_ids"].add(tok)
                                result["files"].setdefault(tok, fname)
                    qname = (ql.get("metadata") or {}).get("name", "")
                    if isinstance(qname, str) and qname.strip():
                        ntok = norm_token(qname)
                        if ntok:
                            result["names"].add(ntok)
                            result["files"].setdefault(ntok, fname)
                else:
                    for toml_path in ("META-INF/mods.toml", "META-INF/neoforge.mods.toml"):
                        if toml_path in names:
                            raw = zf.read(toml_path).decode("utf-8", errors="ignore")
                            for m in re.finditer(r'modId\s*=\s*["\']([^"\']+)["\']', raw):
                                mid = m.group(1).strip()
                                result["raw_ids"].add(mid.lower())
                                tok = norm_token(mid)
                                if tok:
                                    result["mod_ids"].add(tok)
                                    result["files"].setdefault(tok, fname)
                            for m in re.finditer(r'displayName\s*=\s*["\']([^"\']+)["\']', raw):
                                ntok = norm_token(m.group(1))
                                if ntok:
                                    result["names"].add(ntok)
                                    result["files"].setdefault(ntok, fname)
                            break
        except Exception:
            pass

    return result


def find_existing_match(mod_spec: dict, installed: dict) -> Optional[str]:
    """Return existing filename if this optimization mod (or alias) is already installed."""
    tokens = []
    tokens.append(mod_spec.get("slug", ""))
    tokens.append(mod_spec.get("name", ""))
    tokens.extend(mod_spec.get("mod_ids") or [])
    tokens.extend(mod_spec.get("alt_slugs") or [])
    for tok in tokens:
        nt = norm_token(tok)
        if not nt:
            continue
        if nt in installed["mod_ids"] or nt in installed["names"]:
            return installed["files"].get(nt, tok)
    return None


def find_existing_by_slug(slug: str, title: str, project_id: str, installed: dict) -> Optional[str]:
    """Duplicate check for dynamically discovered Modrinth required dependencies."""
    if project_id and str(project_id) in installed["project_ids"]:
        return project_id
    candidates = [slug or "", title or ""] + COMMON_DEPENDENCY_MOD_IDS.get((slug or "").lower(), [])
    for c in candidates:
        nt = norm_token(c)
        if nt and (nt in installed["mod_ids"] or nt in installed["names"]):
            return installed["files"].get(nt, c)
    return None


def _record_installed_tokens(installed: dict, project_id: str, slug: str, title: str, mod_ids: List[str], filename: str):
    if project_id:
        installed["project_ids"].add(str(project_id))
    for item in [slug, title] + list(mod_ids or []):
        nt = norm_token(item)
        if nt:
            installed["mod_ids"].add(nt)
            installed["names"].add(nt)
            installed["files"].setdefault(nt, filename)


def _save_manifest_entry(instance_dir: str, project_id: str, slug: str, title: str, filename: str):
    if not instance_dir or not project_id or not filename:
        return
    m_path = os.path.join(instance_dir, ".lowcore_content_manifest.json")
    data = {}
    if os.path.isfile(m_path):
        try:
            with open(m_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = {}
    bucket = data.setdefault("mods", {})
    bucket[str(project_id)] = {
        "slug": slug or "",
        "title": title or "",
        "files": [os.path.basename(filename)],
    }
    try:
        with open(m_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def inspect_instance_optimization_status(instance_dir: str, loader: str = "Fabric") -> dict:
    """
    Quick offline inspection of an instance before installing:
    returns how many catalog mods are already present vs candidates to add.
    """
    installed = scan_installed_mods(instance_dir)
    target_loader = (loader or "Fabric").strip().lower()
    if target_loader == "vanilla":
        target_loader = "fabric"

    already = []
    missing = []
    for spec in FULL_OPTIMIZATION_CATALOG:
        if target_loader not in spec.get("loaders", []):
            continue
        hit = find_existing_match(spec, installed)
        if hit:
            already.append({"name": spec["name"], "slug": spec["slug"], "file": hit})
        else:
            missing.append({"name": spec["name"], "slug": spec["slug"], "category": spec.get("category", "")})

    return {
        "already_present": already,
        "missing_candidates": missing,
        "total_jar_count": installed["jar_count"],
    }


def apply_full_optimization(
    root_dir: str,
    instance_dir: str,
    mc_version: str,
    loader: str = "Fabric",
    inst_mgr=None,
    upgrade_vanilla_to_fabric: bool = True,
    include_risky_mods: bool = False,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    disable_lowcore_mod: bool = False,
) -> dict:
    """
    Install compatible optimization mods + their Modrinth required dependencies
    for (mc_version, loader) into <instance_dir>/mods/ without ever duplicating
    FPS/performance mods the user already has.
    When include_risky_mods is False (default Safe Multiplayer Mode), skips mods
    that modify ticks, networking, physics, or vanilla bug fixes (Debugify,
    BadOptimizations, Krypton, ModernFix, Lithium/Radium, RRLS, Fastload).
    """
    import requests

    def emit_progress(msg: str, cur: int, tot: int):
        if progress_cb:
            progress_cb(msg, cur, tot)

    def emit_log(msg: str):
        if log_cb:
            log_cb(msg)

    norm_loader = (loader or "Fabric").strip()
    if norm_loader.lower() == "vanilla":
        if upgrade_vanilla_to_fabric:
            norm_loader = "Fabric"
            meta_path = os.path.join(instance_dir, "instance.json")
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        meta = json.load(f) or {}
                    meta["loader"] = "Fabric"
                    meta.pop("loader_version", None)
                    tmp_meta = meta_path + ".tmp"
                    with open(tmp_meta, "w", encoding="utf-8") as f:
                        json.dump(meta, f, indent=4)
                    os.replace(tmp_meta, meta_path)
                except Exception:
                    pass
            emit_log(f"[OPT] Upgraded instance loader Vanilla -> Fabric so FPS optimization mods can load.")
        else:
            return {
                "already_present": [],
                "newly_added": [],
                "dependencies_added": [],
                "skipped_unavailable": [],
                "skipped_conflicts": [],
                "loader": norm_loader,
                "mc_version": mc_version,
            }

    loader_key = norm_loader.lower()
    mods_dir = os.path.join(instance_dir, "mods")
    os.makedirs(mods_dir, exist_ok=True)

    # Also ensure LowCore's own bundled mod jar exists if available locally (unless disabled in Settings)
    if disable_lowcore_mod:
        try:
            from core.game_launcher import _remove_bundled_lowcore_mods
            _remove_bundled_lowcore_mods(instance_dir, log=emit_log)
            emit_log("[OPT] Skipped bundled lowcore.jar (disabled by user setting)")
        except Exception:
            pass
    else:
        try:
            from core.game_launcher import BUNDLED_MODS, _find_bundled_mod_jar
            for bmod in BUNDLED_MODS:
                if bmod.get("mc_version") == mc_version:
                    bsrc = _find_bundled_mod_jar(bmod)
                    if bsrc and os.path.isfile(bsrc):
                        dst_b = os.path.join(mods_dir, os.path.basename(bsrc))
                        if not os.path.exists(dst_b):
                            shutil.copy2(bsrc, dst_b)
                            emit_log(f"[OPT] Added LowCore client mod for MC {mc_version}")
                    break
        except Exception:
            pass

    # Write starter LowCore FPS config if none exists yet (preserves user tweaks if already present)
    lc_cfg_dir = os.path.join(instance_dir, "config", "lowcore")
    lc_cfg_path = os.path.join(lc_cfg_dir, "config.json")
    if not os.path.isfile(lc_cfg_path):
        try:
            os.makedirs(lc_cfg_dir, exist_ok=True)
            with open(lc_cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "customFont": True,
                        "modules": {
                            "fps_booster": {"enabled": True, "settings": {"fastMath": True, "entityCulling": True, "itemCulling": True, "blockEntityCulling": True, "particleLimit": True, "ambientParticleCull": True}},
                            "render_optimizer": {"enabled": True, "settings": {"disableShadows": True, "signCulling": True}},
                            "chunk_optimizer": {"enabled": True, "settings": {"behindCamCull": True, "wallOcclusion": True, "lightmapCache": True, "halfRateTextures": True, "noShadows": True, "lowBiomeBlend": True}},
                            "memory_optimizer": {"enabled": True},
                            "multi_core": {"enabled": True},
                        },
                    },
                    f,
                    indent=2,
                )
        except Exception:
            pass

    cache_dir = os.path.join(root_dir, "cached_mods", f"{mc_version}_{loader_key}")
    legacy_cache_dir = os.path.join(root_dir, "cached_mods", mc_version)
    os.makedirs(cache_dir, exist_ok=True)

    installed = scan_installed_mods(instance_dir)
    headers = {"User-Agent": f"LowCoreClient/{APP_VERSION}"}
    session = requests.Session()
    session.headers.update(headers)

    legacy_gpu = ""
    try:
        from core.optimization import OptimizationEngine
        legacy_gpu = OptimizationEngine.detect_legacy_gpu()
    except Exception:
        legacy_gpu = ""

    legacy_skip_slugs = {"immediatelyfast", "rrls", "moreculling", "enhanced-block-entities", "c2me-fabric"}
    catalog = [m for m in FULL_OPTIMIZATION_CATALOG if loader_key in m.get("loaders", [])]
    skipped_risky: List[str] = []
    if not include_risky_mods:
        skipped_risky = [m["name"] for m in catalog if m.get("server_risk")]
        catalog = [m for m in catalog if not m.get("server_risk")]
        if skipped_risky:
            emit_log(
                "[OPT] Safe Multiplayer Mode active — skipped anticheat/server-sensitive mods: "
                + ", ".join(skipped_risky)
            )
    if legacy_gpu:
        emit_log(
            f"[GPU] Legacy GPU detected ({legacy_gpu}) — skipping OpenGL 4.4+/heavy-thread mods "
            f"(ImmediatelyFast, RRLS, MoreCulling, EBE, C2ME) for crash-free stability."
        )
        catalog = [m for m in catalog if m.get("slug") not in legacy_skip_slugs]
    total_steps = max(1, len(catalog))

    already_present: List[dict] = []
    newly_added: List[dict] = []
    dependencies_added: List[dict] = []
    skipped_unavailable: List[str] = []
    skipped_conflicts: List[str] = []
    project_meta_cache: Dict[str, dict] = {}
    resolving_stack: Set[str] = set()
    paired_meta = {"version": mc_version}

    def fetch_project_info(pid_or_slug: str) -> dict:
        if pid_or_slug in project_meta_cache:
            return project_meta_cache[pid_or_slug]
        res = session.get(f"https://api.modrinth.com/v2/project/{pid_or_slug}", timeout=10)
        if res.status_code == 200:
            data = res.json() or {}
            project_meta_cache[pid_or_slug] = data
            if data.get("id"):
                project_meta_cache[data["id"]] = data
            if data.get("slug"):
                project_meta_cache[data["slug"]] = data
            return data
        return {}

    def install_one_slug(
        slug: str,
        display_name: str,
        mod_ids: List[str],
        alt_slugs: List[str],
        is_dependency: bool = False,
    ) -> Tuple[str, Optional[str]]:
        """Returns (status, filename_or_reason). status in {'exists','added','unavailable','conflict'}."""
        existing = find_existing_by_slug(slug, display_name, "", installed)
        if not existing:
            for mid in mod_ids:
                nt = norm_token(mid)
                if nt in installed["mod_ids"] or nt in installed["names"]:
                    existing = installed["files"].get(nt, mid)
                    break
        if existing:
            return ("exists", existing)

        if slug in resolving_stack:
            return ("exists", slug)
        resolving_stack.add(slug)

        try:
            chosen_ver = None
            resolved_slug = slug
            for candidate_slug in [slug] + list(alt_slugs or []):
                try:
                    res = session.get(
                        f"https://api.modrinth.com/v2/project/{candidate_slug}/version",
                        params={
                            "loaders": json.dumps([loader_key]),
                            "game_versions": json.dumps([mc_version]),
                        },
                        timeout=12,
                    )
                    if res.status_code == 200:
                        versions = res.json() or []
                        if versions:
                            chosen_ver = next((v for v in versions if v.get("version_type") == "release"), versions[0])
                            resolved_slug = candidate_slug
                            break
                except Exception:
                    continue

            if not chosen_ver:
                return ("unavailable", None)

            pid = str(chosen_ver.get("project_id") or "")
            if pid and pid in installed["project_ids"]:
                return ("exists", pid)

            # Check Modrinth dependencies & incompatibilities BEFORE installing this jar
            deps = chosen_ver.get("dependencies") or []
            for dep in deps:
                dtype = str(dep.get("dependency_type") or "").lower()
                dep_pid = str(dep.get("project_id") or "")
                if dtype == "incompatible" and dep_pid:
                    if dep_pid in installed["project_ids"]:
                        return ("conflict", f"Incompatible with installed project {dep_pid}")
                    dinfo = fetch_project_info(dep_pid)
                    dslug = dinfo.get("slug", "")
                    dtitle = dinfo.get("title", dep_pid)
                    if dslug and find_existing_by_slug(dslug, dtitle, dep_pid, installed):
                        return ("conflict", f"Incompatible with {dtitle}")

            # Recursively install any `required` dependencies first
            for dep in deps:
                dtype = str(dep.get("dependency_type") or "").lower()
                if dtype != "required":
                    continue
                dep_pid = str(dep.get("project_id") or "")
                dep_vid = str(dep.get("version_id") or "")
                if not dep_pid and dep_vid:
                    try:
                        vres = session.get(f"https://api.modrinth.com/v2/version/{dep_vid}", timeout=10)
                        if vres.status_code == 200:
                            dep_pid = str((vres.json() or {}).get("project_id") or "")
                    except Exception:
                        dep_pid = ""
                if not dep_pid:
                    continue
                dinfo = fetch_project_info(dep_pid)
                dep_slug = dinfo.get("slug") or dep_pid
                dep_title = dinfo.get("title") or dep_slug
                dep_ids = COMMON_DEPENDENCY_MOD_IDS.get(dep_slug.lower(), [dep_slug])
                if find_existing_by_slug(dep_slug, dep_title, dep_pid, installed):
                    continue
                d_status, d_file = install_one_slug(dep_slug, dep_title, dep_ids, [], is_dependency=True)
                if d_status == "added" and d_file:
                    dependencies_added.append({"name": dep_title, "slug": dep_slug, "file": d_file})
                    emit_log(f"[OPT] + Added required dependency: {dep_title} ({d_file})")

            files = chosen_ver.get("files") or []
            primary = next((f for f in files if f.get("primary")), files[0] if files else None)
            if not primary or not primary.get("url"):
                return ("unavailable", None)

            orig = os.path.basename(primary.get("filename") or f"{resolved_slug}-{mc_version}.jar")
            prefix = f"{resolved_slug}-"
            chosen_fname = orig if orig.lower().startswith(prefix.lower()) else f"{prefix}{orig}"

            # Check loader-specific disk cache for the exact version filename (prevents sodium/sodium-extra & cross-loader collisions)
            exact_cached = os.path.join(cache_dir, chosen_fname)
            cached_src = exact_cached if (os.path.isfile(exact_cached) and os.path.getsize(exact_cached) > 0) else None
            if not cached_src and loader_key == "fabric":
                legacy_exact = os.path.join(legacy_cache_dir, chosen_fname)
                if os.path.isfile(legacy_exact) and os.path.getsize(legacy_exact) > 0:
                    cached_src = legacy_exact

            target_jar = os.path.join(mods_dir, chosen_fname)
            if cached_src:
                shutil.copy2(cached_src, target_jar)
            else:
                cpath = os.path.join(cache_dir, chosen_fname)
                tmp_path = cpath + ".tmp"
                try:
                    with session.get(primary["url"], stream=True, timeout=30) as dl:
                        dl.raise_for_status()
                        with open(tmp_path, "wb") as out:
                            for chunk in dl.iter_content(chunk_size=65536):
                                if chunk:
                                    out.write(chunk)
                    os.replace(tmp_path, cpath)
                    shutil.copy2(cpath, target_jar)
                finally:
                    if os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass

            _record_installed_tokens(installed, pid, resolved_slug, display_name, mod_ids, chosen_fname)
            _save_manifest_entry(instance_dir, pid, resolved_slug, display_name, chosen_fname)

            if resolved_slug == "fabric-api":
                paired_meta["fabric_api_file"] = chosen_fname
            elif resolved_slug == "sodium":
                paired_meta["sodium_file"] = chosen_fname

            return ("added", chosen_fname)
        except Exception:
            return ("unavailable", None)
        finally:
            resolving_stack.discard(slug)

    try:
        for idx, spec in enumerate(catalog, start=1):
            slug = spec["slug"]
            display = spec["name"]
            emit_progress(f"Checking {display} ({idx}/{total_steps}) for MC {mc_version}...", idx - 1, total_steps)

            # Check explicit mutual exclusions (e.g. ScalableLux vs Starlight, Sodium vs Embeddium)
            conflict_hit = None
            for cname in spec.get("conflicts_with") or []:
                cnt = norm_token(cname)
                if cnt in installed["mod_ids"] or cnt in installed["names"]:
                    conflict_hit = cname
                    break
            if conflict_hit:
                skipped_conflicts.append(f"{display} (replaced/covered by {conflict_hit})")
                continue

            # Fast local duplicate detection before any network call
            existing_file = find_existing_match(spec, installed)
            if existing_file:
                already_present.append({"name": display, "slug": slug, "file": existing_file})
                emit_log(f"[OPT] Kept existing (no duplicate): {display} -> {existing_file}")
                continue

            emit_progress(f"Installing {display} ({idx}/{total_steps}) for MC {mc_version}...", idx - 1, total_steps)
            status, detail = install_one_slug(
                slug=slug,
                display_name=display,
                mod_ids=spec.get("mod_ids") or [slug],
                alt_slugs=spec.get("alt_slugs") or [],
                is_dependency=False,
            )
            if status == "exists":
                already_present.append({"name": display, "slug": slug, "file": detail or display})
                emit_log(f"[OPT] Kept existing (no duplicate): {display}")
            elif status == "added":
                newly_added.append({"name": display, "slug": slug, "file": detail})
                emit_log(f"[OPT] + Added {display}: {detail}")
            elif status == "conflict":
                skipped_conflicts.append(f"{display} ({detail})")
            else:
                skipped_unavailable.append(display)
    finally:
        try:
            session.close()
        except Exception:
            pass

    emit_progress(f"Fully Optimized complete for MC {mc_version}!", total_steps, total_steps)

    # Save paired mods meta for LaunchWorker compatibility
    paired_path = os.path.join(instance_dir, ".lowcore_paired_mods.json")
    try:
        if os.path.isfile(paired_path):
            with open(paired_path, "r", encoding="utf-8") as f:
                old_p = json.load(f) or {}
            if old_p.get("version") == mc_version:
                for k, v in old_p.items():
                    paired_meta.setdefault(k, v)
        with open(paired_path, "w", encoding="utf-8") as f:
            json.dump(paired_meta, f, indent=2)
    except Exception:
        pass

    # Non-destructively write optimal default configs for Sodium/EntityCulling/ImmediatelyFast/MoreCulling/BadOptimizations + options.txt
    tuned_configs: List[str] = []
    try:
        from core.optimization import OptimizationEngine
        tuned_configs = OptimizationEngine.apply_instance_perf_configs(instance_dir)
        if tuned_configs:
            emit_log(f"[OPT] Auto-tuned FPS configs: {', '.join(tuned_configs)}")
    except Exception:
        pass

    return {
        "already_present": already_present,
        "newly_added": newly_added,
        "dependencies_added": dependencies_added,
        "skipped_unavailable": skipped_unavailable,
        "skipped_conflicts": skipped_conflicts,
        "skipped_risky": skipped_risky,
        "include_risky_mods": include_risky_mods,
        "tuned_configs": tuned_configs,
        "loader": norm_loader,
        "mc_version": mc_version,
    }


def sanitize_legacy_gpu_mods(instance_dir: str, log_cb: Optional[Callable[[str], None]] = None) -> List[str]:
    """
    On legacy Intel HD 2000–4600 / Microsoft Basic Display Adapter GPUs (e.g. ThinkPad T430),
    disable LowCore-installed ImmediatelyFast / RRLS / C2ME jars that crash ig7icd64.dll on launch.
    Only touches jars recorded in .lowcore_content_manifest.json so user-added mods are respected.
    """
    disabled: List[str] = []
    try:
        from core.optimization import OptimizationEngine
        legacy_gpu = OptimizationEngine.detect_legacy_gpu()
    except Exception:
        legacy_gpu = ""
    if not legacy_gpu:
        return disabled

    mods_dir = os.path.join(instance_dir, "mods")
    manifest_path = os.path.join(instance_dir, ".lowcore_content_manifest.json")
    if not (os.path.isdir(mods_dir) and os.path.isfile(manifest_path)):
        return disabled

    risky_slugs = {"immediatelyfast", "rrls", "remove-reloading-screen", "c2me-fabric", "c2me"}
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            mdata = json.load(f) or {}
        mods_bucket = mdata.get("mods") or {}
        for meta in mods_bucket.values():
            if not isinstance(meta, dict):
                continue
            slug = str(meta.get("slug") or "").strip().lower()
            if slug not in risky_slugs:
                continue
            for rf in meta.get("files") or []:
                fname = os.path.basename(str(rf))
                if not fname.lower().endswith(".jar"):
                    continue
                src = os.path.join(mods_dir, fname)
                dst = src + ".disabled"
                if os.path.isfile(src) and not os.path.exists(dst):
                    try:
                        os.replace(src, dst)
                        disabled.append(fname)
                    except OSError:
                        pass
        if disabled and log_cb:
            log_cb(
                f"[GPU] Legacy GPU ({legacy_gpu}): disabled incompatible auto-opt mod(s) "
                f"{', '.join(disabled)} to prevent OpenGL driver crashes."
            )
    except Exception:
        pass
    return disabled


def scan_instances_for_risky_mods(instances: List[dict]) -> List[dict]:
    """
    Scan all provided instances' mods/ folders for enabled .jar files matching any
    server/anticheat-sensitive optimization mod (Debugify, BadOptimizations, Krypton,
    ModernFix, Lithium/Radium, Remove Reloading Screen, Fastload).
    Returns list of dicts: {instance_name, instance_dir, mod_name, slug, file_name, reason}.
    """
    risk_specs = [m for m in FULL_OPTIMIZATION_CATALOG if m.get("server_risk")]
    # Precompute normalized tokens for each risky spec
    spec_token_pairs = []
    for spec in risk_specs:
        toks = {norm_token(spec.get("slug", "")), norm_token(spec.get("name", ""))}
        for mid in spec.get("mod_ids") or []:
            toks.add(norm_token(mid))
        for alt in spec.get("alt_slugs") or []:
            toks.add(norm_token(alt))
        toks.discard("")
        spec_token_pairs.append((spec, toks))

    found: List[dict] = []
    seen_paths: Set[str] = set()

    for inst in instances or []:
        if not isinstance(inst, dict):
            continue
        inst_dir = str(inst.get("path") or "").strip()
        inst_name = str(inst.get("name") or os.path.basename(inst_dir) or "Instance").strip()
        if not inst_dir or not os.path.isdir(inst_dir):
            continue
        mods_dir = os.path.join(inst_dir, "mods")
        if not os.path.isdir(mods_dir):
            continue
        try:
            entries = sorted(os.listdir(mods_dir))
        except OSError:
            continue

        for fname in entries:
            if not fname.lower().endswith(".jar"):
                continue
            full_path = os.path.join(mods_dir, fname)
            if not os.path.isfile(full_path):
                continue

            jar_tokens: Set[str] = set()
            bt = _filename_base_token(fname)
            if bt:
                jar_tokens.add(bt)
            try:
                with zipfile.ZipFile(full_path, "r") as zf:
                    names = set(zf.namelist())
                    if "fabric.mod.json" in names:
                        meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                        for mid in [meta.get("id", ""), meta.get("name", "")] + list(meta.get("provides") or []):
                            if isinstance(mid, str) and mid.strip():
                                jar_tokens.add(norm_token(mid))
                    elif "quilt.mod.json" in names:
                        ql = (json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="ignore")) or {}).get("quilt_loader", {})
                        if ql.get("id"):
                            jar_tokens.add(norm_token(str(ql["id"])))
                        mname = (ql.get("metadata") or {}).get("name", "")
                        if mname:
                            jar_tokens.add(norm_token(str(mname)))
                    else:
                        for tp in ("META-INF/mods.toml", "META-INF/neoforge.mods.toml"):
                            if tp in names:
                                raw = zf.read(tp).decode("utf-8", errors="ignore")
                                for m in re.finditer(r'modId\s*=\s*["\']([^"\']+)["\']', raw):
                                    jar_tokens.add(norm_token(m.group(1)))
                                break
            except Exception:
                pass

            jar_tokens.discard("")
            for spec, stoks in spec_token_pairs:
                if jar_tokens & stoks:
                    key = os.path.normcase(os.path.abspath(full_path))
                    if key not in seen_paths:
                        seen_paths.add(key)
                        found.append({
                            "instance_name": inst_name,
                            "instance_dir": inst_dir,
                            "mod_name": spec["name"],
                            "slug": spec["slug"],
                            "file_name": fname,
                            "reason": spec.get("risk_reason") or "May trigger anticheats or be disallowed on some multiplayer servers.",
                        })
                    break

    return found


def remove_risky_mods_from_instances(hits: List[dict]) -> int:
    """
    Delete all flagged risky mod .jar files returned by scan_instances_for_risky_mods
    and clean matching entries from .lowcore_content_manifest.json if present.
    Returns number of jar files removed.
    """
    removed = 0
    touched_dirs: Dict[str, Set[str]] = {}
    for h in hits or []:
        inst_dir = str(h.get("instance_dir") or "")
        fname = str(h.get("file_name") or "")
        if not inst_dir or not fname:
            continue
        jar_path = os.path.join(inst_dir, "mods", fname)
        if os.path.isfile(jar_path):
            try:
                os.remove(jar_path)
                removed += 1
                touched_dirs.setdefault(inst_dir, set()).add(fname.lower())
            except OSError:
                pass

    # Clean up manifest entries for deleted jars so Content Browser reflects removal
    for inst_dir, removed_names in touched_dirs.items():
        m_path = os.path.join(inst_dir, ".lowcore_content_manifest.json")
        if not os.path.isfile(m_path):
            continue
        try:
            with open(m_path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            mods_bucket = data.get("mods")
            if isinstance(mods_bucket, dict):
                to_del = []
                for pid, meta in mods_bucket.items():
                    if not isinstance(meta, dict):
                        continue
                    files = [os.path.basename(str(x)).lower() for x in (meta.get("files") or [])]
                    if files and all(fn in removed_names for fn in files):
                        to_del.append(pid)
                for pid in to_del:
                    mods_bucket.pop(pid, None)
                if to_del:
                    with open(m_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
        except Exception:
            pass

    return removed


