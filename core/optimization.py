import ctypes
import json
import os
import re
import subprocess
import sys
from typing import Dict, List, Optional, Tuple


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0


class OptimizationEngine:
    """True Multicore CPU, Java 21+ GC, Dedicated GPU & Config Auto-Tuning for LowCore Client."""

    _JAVA_MAJOR_CACHE: Dict[str, int] = {}

    @staticmethod
    def _memory_info():
        try:
            import psutil
            vm = psutil.virtual_memory()
            return vm.total // (1024 * 1024), vm.available // (1024 * 1024)
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                class _MEMSTAT(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_uint32),
                        ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64),
                    ]

                st = _MEMSTAT()
                st.dwLength = ctypes.sizeof(_MEMSTAT)
                k32 = ctypes.WinDLL("kernel32", use_last_error=False)
                k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMSTAT)]
                k32.GlobalMemoryStatusEx.restype = ctypes.c_int
                if k32.GlobalMemoryStatusEx(ctypes.byref(st)):
                    return int(st.ullTotalPhys // (1024 * 1024)), int(st.ullAvailPhys // (1024 * 1024))
            except Exception:
                pass
        elif sys.platform.startswith("linux"):
            try:
                mem_total_kb = 0
                mem_avail_kb = 0
                mem_free_kb = 0
                buffers_kb = 0
                cached_kb = 0
                with open("/proc/meminfo", "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.startswith("MemTotal:"):
                            mem_total_kb = int(line.split()[1])
                        elif line.startswith("MemAvailable:"):
                            mem_avail_kb = int(line.split()[1])
                        elif line.startswith("MemFree:"):
                            mem_free_kb = int(line.split()[1])
                        elif line.startswith("Buffers:"):
                            buffers_kb = int(line.split()[1])
                        elif line.startswith("Cached:"):
                            cached_kb = int(line.split()[1])
                if mem_total_kb > 0:
                    avail_kb = mem_avail_kb or (mem_free_kb + buffers_kb + cached_kb) or (mem_total_kb // 2)
                    return int(mem_total_kb // 1024), int(avail_kb // 1024)
            except Exception:
                pass
        if hasattr(os, "sysconf"):
            try:
                pages = os.sysconf("SC_PHYS_PAGES")
                page_size = os.sysconf("SC_PAGE_SIZE")
                if pages > 0 and page_size > 0:
                    total_mb = int((pages * page_size) // (1024 * 1024))
                    return total_mb, total_mb // 2
            except Exception:
                pass
        return None, None

    @staticmethod
    def detect_cpu_count() -> int:
        return max(1, os.cpu_count() or 4)

    @staticmethod
    def detect_physical_cores() -> int:
        try:
            import psutil
            phys = psutil.cpu_count(logical=False)
            if phys:
                return max(1, int(phys))
        except Exception:
            pass
        logical = OptimizationEngine.detect_cpu_count()
        return max(1, logical // 2) if logical >= 4 else logical

    @staticmethod
    def detect_java_major(java_bin: str = "") -> int:
        """Detect Java major version (e.g., 8, 17, 21, 24, 25) safely with memoization."""
        key = str(java_bin or "").strip()
        if not key:
            return 0
        if key in OptimizationEngine._JAVA_MAJOR_CACHE:
            return OptimizationEngine._JAVA_MAJOR_CACHE[key]

        major = 0
        try:
            proc = subprocess.run(
                [key, "-version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3.0,
                creationflags=_NO_WINDOW,
            )
            out = proc.stdout or ""
            m = re.search(r'version\s+"(\d+)(?:\.(\d+))?', out)
            if m:
                first = int(m.group(1))
                second = int(m.group(2) or 0)
                major = second if first == 1 and second > 0 else first
            else:
                m2 = re.search(r'\bopenjdk\s+(\d+)', out, re.IGNORECASE)
                if m2:
                    major = int(m2.group(1))
        except Exception:
            # Fast path-name fallback (e.g. .../jdk-21.0.4/bin/java.exe or java-25)
            pm = re.search(r'(?:jdk|jre|java|temurin|zulu|runtime)[-_]?(\d{1,2})\b', key, re.IGNORECASE)
            if pm:
                try:
                    major = int(pm.group(1))
                except ValueError:
                    major = 0

        OptimizationEngine._JAVA_MAJOR_CACHE[key] = major
        return major

    @staticmethod
    def resolve_core_count(multicore_enabled: bool = True, cpu_cores: int = 0) -> int:
        """Resolve active CPU cores passed to -XX:ActiveProcessorCount and OS affinity."""
        total_cores = OptimizationEngine.detect_cpu_count()
        if not multicore_enabled:
            return 1
        try:
            requested = int(cpu_cores or 0)
        except (TypeError, ValueError):
            requested = 0
        if requested > 0:
            return max(1, min(total_cores, requested))
        # Auto: use all cores on 2–4 core CPUs, or leave 1 core free for OS/GPU on larger CPUs
        return max(2, total_cores - 1) if total_cores > 4 else total_cores

    @staticmethod
    def resolve_thread_count(
        multicore_enabled: bool = True,
        cpu_threads: int = 0,
        cpu_cores: int = 0,
    ) -> int:
        """Pick parallel GC / JIT / worker threads paired with the active core count."""
        total_cores = OptimizationEngine.detect_cpu_count()
        active_cores = OptimizationEngine.resolve_core_count(multicore_enabled, cpu_cores)
        if not multicore_enabled:
            return 1
        try:
            requested = int(cpu_threads or 0)
        except (TypeError, ValueError):
            requested = 0
        if requested > 0:
            return max(2, min(total_cores, requested))
        return max(2, active_cores) if total_cores > 1 else 1

    @staticmethod
    def recommend_hardware_profile() -> dict:
        """Analyze system RAM and CPU topology to recommend optimal LowCore allocation & multicore settings."""
        total_mb, _ = OptimizationEngine._memory_info()
        if not total_mb or total_mb < 1024:
            total_mb = 8192
        logical_cores = OptimizationEngine.detect_cpu_count()
        physical_cores = OptimizationEngine.detect_physical_cores()

        if total_mb >= 28000:
            rec_ram = 12288
        elif total_mb >= 16000:
            rec_ram = 8192
        elif total_mb >= 12000:
            rec_ram = 6144
        elif total_mb >= 7800:
            rec_ram = 4096
        elif total_mb >= 5800:
            rec_ram = 3072
        else:
            rec_ram = 2048

        multicore_on = logical_cores >= 4
        rec_cores = OptimizationEngine.resolve_core_count(multicore_on, 0)
        rec_threads = OptimizationEngine.resolve_thread_count(multicore_on, 0, 0)
        return {
            "total_ram_mb": int(total_mb),
            "physical_cores": int(physical_cores),
            "logical_cores": int(logical_cores),
            "recommended_ram_mb": int(rec_ram),
            "recommended_cores": int(rec_cores),
            "recommended_threads": int(rec_threads),
            "multicore_enabled": bool(multicore_on),
        }

    @staticmethod
    def _windows_gpu_descriptions() -> List[str]:
        descs: List[str] = []
        if sys.platform != "win32":
            return descs
        try:
            import winreg
            base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root:
                for i in range(16):
                    try:
                        subname = winreg.EnumKey(root, i)
                    except OSError:
                        break
                    if not subname.isdigit():
                        continue
                    try:
                        with winreg.OpenKey(root, subname) as sk:
                            desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                            if desc:
                                descs.append(str(desc).strip())
                    except OSError:
                        continue
        except Exception:
            pass
        return descs

    @staticmethod
    def _linux_drm_devices() -> List[Tuple[str, str, str, str]]:
        """Returns list of (card_name, vendor_hex, device_hex, driver_name) from /sys/class/drm."""
        devices: List[Tuple[str, str, str, str]] = []
        if not sys.platform.startswith("linux"):
            return devices
        drm_root = "/sys/class/drm"
        try:
            if not os.path.isdir(drm_root):
                return devices
            for entry in sorted(os.listdir(drm_root)):
                if not re.fullmatch(r"card\d+", entry):
                    continue
                dev_dir = os.path.join(drm_root, entry, "device")
                vpath = os.path.join(dev_dir, "vendor")
                dpath = os.path.join(dev_dir, "device")
                drv_link = os.path.join(dev_dir, "driver")
                vendor = ""
                device = ""
                driver = ""
                if os.path.isfile(vpath):
                    with open(vpath, "r", encoding="utf-8", errors="ignore") as f:
                        vendor = f.read().strip().lower()
                if os.path.isfile(dpath):
                    with open(dpath, "r", encoding="utf-8", errors="ignore") as f:
                        device = f.read().strip().lower()
                if os.path.islink(drv_link) or os.path.exists(drv_link):
                    try:
                        driver = os.path.basename(os.path.realpath(drv_link)).lower()
                    except Exception:
                        driver = ""
                if vendor:
                    devices.append((entry, vendor, device, driver))
        except Exception:
            pass
        return devices

    @staticmethod
    def _linux_drm_vendors() -> List[str]:
        return [v for (_card, v, _dev, _drv) in OptimizationEngine._linux_drm_devices()]

    @staticmethod
    def _linux_has_proprietary_nvidia(devices: Optional[List[Tuple[str, str, str, str]]] = None) -> bool:
        if not sys.platform.startswith("linux"):
            return False
        devs = devices if devices is not None else OptimizationEngine._linux_drm_devices()
        nv_driver = any(v == "0x10de" and drv == "nvidia" for _c, v, _d, drv in devs) or os.path.isdir("/sys/module/nvidia")
        if not nv_driver:
            return False
        glx_paths = (
            "/usr/lib/x86_64-linux-gnu/libGLX_nvidia.so.0",
            "/usr/lib64/libGLX_nvidia.so.0",
            "/usr/lib/libGLX_nvidia.so.0",
            "/usr/lib/x86_64-linux-gnu/nvidia/libGLX_nvidia.so.0",
        )
        if any(os.path.exists(p) for p in glx_paths):
            return True
        try:
            if ctypes.util.find_library("GLX_nvidia"):
                return True
        except Exception:
            pass
        return False

    @staticmethod
    def clean_subprocess_env(base_env: Optional[dict] = None) -> Dict[str, str]:
        """Restore original desktop/library env before spawning Java, Horizon, updaters, or xdg-open."""
        env = dict(base_env if base_env is not None else os.environ)
        if not sys.platform.startswith("linux"):
            return env
        had_orig = env.pop("LOWCORE_HAD_LD_LIBRARY_PATH", None)
        orig_ld = env.pop("LOWCORE_ORIG_LD_LIBRARY_PATH", None)
        fallback_active = env.pop("LOWCORE_XCB_FALLBACK_ACTIVE", None)
        env.pop("LOWCORE_XCB_REEXEC", None)
        if had_orig == "1" and orig_ld is not None:
            env["LD_LIBRARY_PATH"] = orig_ld
        elif had_orig == "0" or fallback_active == "1":
            env.pop("LD_LIBRARY_PATH", None)
        elif "LD_LIBRARY_PATH" in env:
            parts = [
                p for p in env["LD_LIBRARY_PATH"].split(":")
                if p and "xcb_fallback_libs" not in p and "lowcoreclient" not in p.lower()
            ]
            if parts:
                env["LD_LIBRARY_PATH"] = ":".join(parts)
            else:
                env.pop("LD_LIBRARY_PATH", None)
        for qk in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH"):
            env.pop(qk, None)
        defaulted = env.pop("LOWCORE_DEFAULTED_QT_ENV", "")
        if defaulted:
            for qk in defaulted.split(","):
                qk = qk.strip()
                if qk:
                    env.pop(qk, None)
        return env

    @staticmethod
    def detect_discrete_gpu() -> str:
        """Detect a dedicated NVIDIA/AMD/Arc GPU if present on Windows or Linux."""
        if sys.platform == "win32":
            discrete_markers = (
                "nvidia", "geforce", "rtx", "gtx", "quadro",
                "radeon rx", "radeon pro", "radeon (tm) rx", "radeon r9", "radeon r7",
                "intel(r) arc", "arc(tm) a", "arc(tm) b",
            )
            for d in OptimizationEngine._windows_gpu_descriptions():
                dl = d.lower()
                if any(m in dl for m in discrete_markers):
                    return d
        elif sys.platform.startswith("linux"):
            devs = OptimizationEngine._linux_drm_devices()
            if OptimizationEngine._linux_has_proprietary_nvidia(devs):
                return "NVIDIA GPU"
            if any(v == "0x1002" and drv in ("amdgpu", "radeon") for _c, v, _d, drv in devs):
                return "AMD Radeon GPU"
        return ""

    @staticmethod
    def ensure_windows_high_perf_gpu(java_bin: str) -> bool:
        """
        Register the Minecraft Java runtime under Windows DirectX UserGpuPreferences
        as 'High Performance' (GpuPreference=2;) so Optimus / AMD Switchable laptops
        never accidentally run Minecraft on integrated graphics.
        Requires zero administrator privileges (HKCU).
        """
        if sys.platform != "win32" or not java_bin:
            return False
        if not OptimizationEngine.detect_discrete_gpu():
            return False
        try:
            import winreg
            abs_java = os.path.abspath(java_bin)
            if not os.path.isfile(abs_java):
                return False
            targets = [abs_java]
            base_dir = os.path.dirname(abs_java)
            exe_name = os.path.basename(abs_java).lower()
            sibling = "javaw.exe" if exe_name == "java.exe" else ("java.exe" if exe_name == "javaw.exe" else "")
            if sibling:
                sib_path = os.path.join(base_dir, sibling)
                if os.path.isfile(sib_path):
                    targets.append(sib_path)

            reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
            updated = False
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                for tgt in targets:
                    try:
                        cur_val, _ = winreg.QueryValueEx(key, tgt)
                    except OSError:
                        cur_val = ""
                    if "GpuPreference=2;" not in str(cur_val):
                        winreg.SetValueEx(key, tgt, 0, winreg.REG_SZ, "GpuPreference=2;")
                        updated = True
            return updated
        except Exception:
            return False

    @staticmethod
    def build_gpu_env_overrides(env: dict) -> List[str]:
        """
        Apply safe, proven OpenGL driver multi-threading & hybrid-GPU offload
        environment variables to the launched Minecraft process environment.
        """
        notes: List[str] = []
        if not isinstance(env, dict):
            return notes
        if OptimizationEngine.detect_legacy_gpu():
            return notes

        if sys.platform.startswith("linux"):
            devs = OptimizationEngine._linux_drm_devices()
            vendors = [v for (_c, v, _d, _drv) in devs]
            has_intel = "0x8086" in vendors
            has_amd = any(v == "0x1002" and drv in ("amdgpu", "radeon", "") for _c, v, _d, drv in devs)
            has_prop_nv = OptimizationEngine._linux_has_proprietary_nvidia(devs)

            if has_prop_nv:
                if "__GL_THREADED_OPTIMIZATIONS" not in env:
                    env["__GL_THREADED_OPTIMIZATIONS"] = "1"
                    notes.append("NVIDIA Threaded OpenGL")
                if "__GL_SHADER_DISK_CACHE" not in env:
                    env["__GL_SHADER_DISK_CACHE"] = "1"
                if "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP" not in env:
                    env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"
                if has_intel and "__NV_PRIME_RENDER_OFFLOAD" not in env:
                    env["__NV_PRIME_RENDER_OFFLOAD"] = "1"
                    env.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
                    notes.append("NVIDIA PRIME Offload")
            else:
                # Mesa threaded OpenGL for AMD / Intel / nouveau
                if "mesa_glthread" not in env:
                    env["mesa_glthread"] = "true"
                    notes.append("Mesa glthread")
                if has_intel and has_amd and "DRI_PRIME" not in env:
                    env["DRI_PRIME"] = "1"
                    notes.append("AMD DRI_PRIME Offload")
        else:
            # Windows NVIDIA threaded OpenGL & shader disk cache
            if "__GL_THREADED_OPTIMIZATIONS" not in env:
                env["__GL_THREADED_OPTIMIZATIONS"] = "1"
                notes.append("NVIDIA Threaded OpenGL")
            if "__GL_SHADER_DISK_CACHE" not in env:
                env["__GL_SHADER_DISK_CACHE"] = "1"
            if "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP" not in env:
                env["__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"] = "1"
        return notes

    @staticmethod
    def detect_legacy_gpu() -> str:
        """
        Detect legacy Intel HD 2000/2500/3000/4000 (Sandy/Ivy Bridge, OpenGL <= 4.2)
        or VM/basic display adapters that crash with aggressive OpenGL 4.4+
        mods like ImmediatelyFast / RRLS on older laptops (e.g. ThinkPad T430).
        Returns the matched GPU description string, or "" if modern / unknown.
        """
        if sys.platform == "win32":
            try:
                descs = OptimizationEngine._windows_gpu_descriptions()
                # If a discrete/modern GPU is also present (e.g. NVIDIA/AMD/Intel Arc/UHD/Iris), don't flag legacy
                modern_markers = ("nvidia", "geforce", "rtx", "gtx", "quadro", "radeon", "amd ", "rx ", "intel(r) arc", "iris", "uhd")
                for d in descs:
                    dl = d.lower()
                    if any(m in dl for m in modern_markers):
                        return ""
                legacy_markers = (
                    "hd graphics 5500",
                    "hd graphics 5200",
                    "hd graphics 5000",
                    "hd graphics 4600",
                    "hd graphics 4400",
                    "hd graphics 4200",
                    "hd graphics 4000",
                    "hd graphics 3000",
                    "hd graphics 2500",
                    "hd graphics 2000",
                    "graphics media accelerator",
                    "gma ",
                    "microsoft basic display",
                    "standard vga",
                    "virtualbox",
                    "vmware svga",
                    "radeon hd 2",
                    "radeon hd 3",
                    "radeon hd 4",
                    "radeon hd 5",
                    "radeon hd 6",
                    "geforce 8",
                    "geforce 9",
                    "geforce gt 2",
                    "geforce gt 3",
                    "geforce gt 4",
                    "geforce gt 5",
                    "geforce gt 610",
                )
                for d in descs:
                    dl = d.lower()
                    if any(m in dl for m in legacy_markers):
                        return d
                    if dl in ("intel(r) hd graphics", "intel hd graphics"):
                        return d
            except Exception:
                pass
        elif sys.platform.startswith("linux"):
            try:
                devs = OptimizationEngine._linux_drm_devices()
                if not devs:
                    return ""
                if OptimizationEngine._linux_has_proprietary_nvidia(devs):
                    return ""
                if any(v == "0x1002" and drv == "amdgpu" for _c, v, _d, drv in devs):
                    return ""
                vm_vendors = {
                    "0x15ad": "VMware SVGA Virtual GPU",
                    "0x80ee": "VirtualBox Graphics Adapter",
                    "0x1af4": "VirtIO Virtual GPU",
                    "0x1234": "QEMU/Bochs Virtual GPU",
                }
                for _c, v, d, _drv in devs:
                    if v in vm_vendors:
                        return vm_vendors[v]
                # Legacy Intel iGPUs (Ironlake, Sandy Bridge, Ivy Bridge, Bay Trail, Braswell)
                legacy_intel_ids = {
                    "0x0042": "Intel HD Graphics (Ironlake)",
                    "0x0046": "Intel HD Graphics (Ironlake Mobile)",
                    "0x0102": "Intel HD Graphics 2000 (Sandy Bridge)",
                    "0x0106": "Intel HD Graphics 2000/3000 Mobile",
                    "0x010a": "Intel HD Graphics P3000",
                    "0x0112": "Intel HD Graphics 3000",
                    "0x0116": "Intel HD Graphics 3000 Mobile",
                    "0x0122": "Intel HD Graphics 3000",
                    "0x0126": "Intel HD Graphics 3000 Mobile",
                    "0x0152": "Intel HD Graphics 2500 (Ivy Bridge)",
                    "0x0156": "Intel HD Graphics 2500 Mobile",
                    "0x015a": "Intel HD Graphics 2500",
                    "0x0162": "Intel HD Graphics 4000 (Ivy Bridge)",
                    "0x0166": "Intel HD Graphics 4000 Mobile",
                    "0x016a": "Intel HD Graphics P4000",
                    "0x0f30": "Intel HD Graphics (Bay Trail)",
                    "0x0f31": "Intel HD Graphics (Bay Trail)",
                    "0x0f32": "Intel HD Graphics (Bay Trail)",
                    "0x0f33": "Intel HD Graphics (Bay Trail)",
                    "0x22b0": "Intel HD Graphics (Braswell)",
                    "0x22b1": "Intel HD Graphics (Braswell)",
                }
                for _c, v, d, _drv in devs:
                    if v == "0x8086" and d in legacy_intel_ids:
                        return legacy_intel_ids[d]
            except Exception:
                pass
        return ""

    @staticmethod
    def parse_custom_jvm_args(raw: str) -> List[str]:
        """Split a user-entered JVM argument string into clean tokens while preserving quotes & Windows paths."""
        text = str(raw or "").replace("\r", " ").replace("\n", " ").replace("\t", " ").strip()
        if not text:
            return []
        tokens: List[str] = []
        buf: List[str] = []
        quote_char: Optional[str] = None
        in_token = False
        for ch in text:
            if quote_char is not None:
                if ch == quote_char:
                    quote_char = None
                else:
                    buf.append(ch)
                in_token = True
            elif ch in ('"', "'"):
                quote_char = ch
                in_token = True
            elif ch.isspace():
                if in_token:
                    tok = "".join(buf).strip()
                    if tok:
                        tokens.append(tok)
                    buf.clear()
                    in_token = False
            else:
                buf.append(ch)
                in_token = True
        if in_token:
            tok = "".join(buf).strip()
            if tok:
                tokens.append(tok)
        return tokens

    @staticmethod
    def _jvm_arg_key(flag: str) -> str:
        s = str(flag or "").strip()
        if not s:
            return ""
        if s.startswith("-Xms"):
            return "Xms"
        if s.startswith("-Xmx"):
            return "Xmx"
        if s.startswith("-Xss"):
            return "Xss"
        if s.startswith("-Xmn"):
            return "Xmn"
        if s.startswith("-XX:"):
            body = s[4:]
            if body.startswith("+") or body.startswith("-"):
                return f"XX:{body[1:].split('=', 1)[0]}"
            if "=" in body:
                return f"XX:{body.split('=', 1)[0]}"
            return f"XX:{body}"
        if s.startswith("-D"):
            prop = s[2:].split("=", 1)[0]
            if prop:
                return f"D:{prop}"
        return ""

    @staticmethod
    def _parse_jvm_mem_mb(flag: str, prefix: str) -> Optional[int]:
        s = str(flag or "").strip()
        if not s.startswith(prefix):
            return None
        val = s[len(prefix):].strip()
        m = re.fullmatch(r"(\d+)\s*([kKmMgG]?)", val)
        if not m:
            return None
        num = int(m.group(1))
        unit = m.group(2).lower()
        if unit == "g":
            return num * 1024
        if unit == "k":
            return max(1, num // 1024)
        if unit == "":
            return max(1, num // (1024 * 1024))
        return num

    @staticmethod
    def merge_custom_jvm_args(base_args: List[str], custom_args: str) -> List[str]:
        """Merge user custom JVM arguments cleanly on top of auto-tuned flags without GC or heap conflicts."""
        user_tokens = OptimizationEngine.parse_custom_jvm_args(custom_args)
        if not user_tokens:
            return list(base_args)

        gc_selector_flags = {
            "-XX:+UseG1GC",
            "-XX:+UseZGC",
            "-XX:+UseShenandoahGC",
            "-XX:+UseParallelGC",
            "-XX:+UseParallelOldGC",
            "-XX:+UseSerialGC",
            "-XX:+UseConcMarkSweepGC",
            "-XX:+UseEpsilonGC",
        }
        gc_specific_prefixes = (
            "-XX:G1",
            "-XX:MaxGCPauseMillis=",
            "-XX:InitiatingHeapOccupancyPercent=",
            "-XX:MaxTenuringThreshold=",
            "-XX:SurvivorRatio=",
            "-XX:ConcGCThreads=",
            "-XX:ParallelGCThreads=",
            "-Dlowcore.gc=",
        )
        gc_specific_keys = {
            "XX:UseG1GC",
            "XX:UseZGC",
            "XX:ZGenerational",
            "XX:UseShenandoahGC",
            "XX:UseParallelGC",
            "XX:UseParallelOldGC",
            "XX:UseSerialGC",
            "XX:UseConcMarkSweepGC",
            "XX:UseEpsilonGC",
            "XX:UseStringDeduplication",
            "XX:AlwaysPreTouch",
        }

        # Deduplicate user tokens by key keeping last occurrence while preserving order
        last_idx_for_key: Dict[str, int] = {}
        for idx, tok in enumerate(user_tokens):
            k = OptimizationEngine._jvm_arg_key(tok)
            if k:
                last_idx_for_key[k] = idx

        clean_user_tokens: List[str] = []
        for idx, tok in enumerate(user_tokens):
            k = OptimizationEngine._jvm_arg_key(tok)
            if not k or last_idx_for_key.get(k) == idx:
                clean_user_tokens.append(tok)

        user_keys = {OptimizationEngine._jvm_arg_key(tok) for tok in clean_user_tokens}
        user_keys.discard("")

        user_chose_gc = any(tok in gc_selector_flags for tok in clean_user_tokens)
        user_xmx_mb: Optional[int] = None
        for tok in clean_user_tokens:
            parsed_xmx = OptimizationEngine._parse_jvm_mem_mb(tok, "-Xmx")
            if parsed_xmx is not None:
                user_xmx_mb = parsed_xmx

        filtered_base: List[str] = []
        for arg in base_args:
            s = str(arg).strip()
            k = OptimizationEngine._jvm_arg_key(s)
            if k and k in user_keys:
                continue
            if user_chose_gc and (
                k in gc_specific_keys or any(s.startswith(pfx) for pfx in gc_specific_prefixes)
            ):
                continue
            # Prevent JVM startup failure if user lowered -Xmx below LowCore's auto -Xms
            if user_xmx_mb is not None and k == "Xms":
                auto_xms_mb = OptimizationEngine._parse_jvm_mem_mb(s, "-Xms")
                if auto_xms_mb is not None and auto_xms_mb > user_xmx_mb:
                    filtered_base.append(f"-Xms{max(128, user_xmx_mb)}M")
                    continue
            filtered_base.append(arg)

        if user_chose_gc and "D:lowcore.gc" not in user_keys:
            if "-XX:+UseG1GC" in clean_user_tokens:
                filtered_base.append("-Dlowcore.gc=g1gc")
            elif "-XX:+UseZGC" in clean_user_tokens:
                filtered_base.append("-Dlowcore.gc=zgc")
            else:
                filtered_base.append("-Dlowcore.gc=custom")

        return filtered_base + clean_user_tokens

    @staticmethod
    def build_high_tier_jvm_args(
        ram_mb: int,
        multicore_enabled: bool = True,
        cpu_threads: int = 0,
        cpu_cores: int = 0,
        gc_mode: str = "auto",
        java_bin: str = "",
        custom_args: str = "",
    ) -> List[str]:
        total_cores = OptimizationEngine.detect_cpu_count()
        active_cores = OptimizationEngine.resolve_core_count(multicore_enabled, cpu_cores)
        threads = OptimizationEngine.resolve_thread_count(multicore_enabled, cpu_threads, cpu_cores)
        conc_threads = max(1, threads // 2)
        # HotSpot TieredCompilation requires CICompilerCount >= 2 (1 causes immediate JVM startup failure)
        jit_threads = max(2, min(8, active_cores)) if multicore_enabled else 2
        forkjoin_parallelism = max(1, active_cores - 1) if multicore_enabled else 1

        ram_mb = max(768, int(ram_mb or 2048))
        total_mb, avail_mb = OptimizationEngine._memory_info()
        if total_mb:
            # Leave safe OS headroom so 4-8 GB older PCs never OOM or thrash the pagefile
            headroom_cap = max(1024, int(total_mb - 1536)) if total_mb <= 8192 else int(total_mb * 0.75)
            ram_mb = max(768, min(ram_mb, int(total_mb * 0.75), headroom_cap))
        # Guard 32-bit OS/JVM heap ceiling (32-bit HotSpot crashes if -Xmx exceeds ~1400M)
        if sys.maxsize <= 2**32 and os.environ.get("PROCESSOR_ARCHITEW6432", "") == "":
            ram_mb = min(ram_mb, 1280)

        # Use a modest initial heap (-Xms) so 4-8 GB laptops don't fail VirtualAlloc on startup
        init_ram_mb = min(ram_mb, 1024 if ram_mb >= 4096 else 512)
        if avail_mb and avail_mb < init_ram_mb + 384:
            init_ram_mb = max(256, min(init_ram_mb, max(256, int(avail_mb * 0.45))))

        java_major = OptimizationEngine.detect_java_major(java_bin) if java_bin else 0
        norm_gc = str(gc_mode or "auto").strip().lower()
        use_zgc = (
            norm_gc == "zgc"
            or (
                norm_gc == "auto"
                and multicore_enabled
                and ram_mb >= 6144
                and active_cores >= 4
                and java_major >= 21
            )
        )

        args = [
            f"-Xms{init_ram_mb}M",
            f"-Xmx{ram_mb}M",
            "-XX:+UnlockExperimentalVMOptions",
            f"-XX:CICompilerCount={jit_threads}",
            "-XX:+PerfDisableSharedMem",
        ]
        # ActiveProcessorCount was only added in Java 8u191+ / Java 10+; guard for older Java 8 runtimes
        if java_major == 0 or java_major >= 11:
            args.append(f"-XX:ActiveProcessorCount={active_cores}")

        if use_zgc:
            # Generational ZGC: sub-millisecond GC pauses (eliminates 1% low PvP stutters on Java 21+)
            args.append("-XX:+UseZGC")
            if 21 <= java_major <= 22:
                # Java 23+ made Generational ZGC the default and deprecated/removed -XX:+ZGenerational
                args.append("-XX:+ZGenerational")
            args.append(f"-XX:ConcGCThreads={conc_threads}")
            if avail_mb and avail_mb > init_ram_mb + 1536:
                args.append("-XX:+AlwaysPreTouch")
            args.append("-Dlowcore.gc=zgc")
        else:
            # Modern low-pause G1GC tuned for Minecraft client frame pacing
            if ram_mb <= 2048:
                g1_region = "4M"
            elif ram_mb <= 4096:
                g1_region = "8M"
            elif ram_mb <= 8192:
                g1_region = "16M"
            else:
                g1_region = "32M"

            args += [
                "-XX:+UseG1GC",
                f"-XX:ParallelGCThreads={threads}",
                f"-XX:ConcGCThreads={conc_threads}",
                "-XX:G1NewSizePercent=30",
                "-XX:G1MaxNewSizePercent=40",
                "-XX:G1ReservePercent=15",
                f"-XX:G1HeapRegionSize={g1_region}",
                "-XX:InitiatingHeapOccupancyPercent=15",
                "-XX:G1MixedGCLiveThresholdPercent=90",
                "-XX:MaxTenuringThreshold=1",
                "-XX:SurvivorRatio=32",
                "-XX:+UseStringDeduplication",
                "-XX:MaxGCPauseMillis=20",
                "-Dlowcore.gc=g1gc",
            ]

        if multicore_enabled and active_cores >= 2:
            args += [
                "-XX:+ParallelRefProcEnabled",
                f"-Djava.util.concurrent.ForkJoinPool.common.parallelism={forkjoin_parallelism}",
            ]

        args += [
            f"-Dlowcore.multicore={'true' if multicore_enabled else 'false'}",
            f"-Dlowcore.multicore.cores={active_cores}",
            f"-Dlowcore.worker.threads={threads}",
            f"-Dlowcore.cpu.cores={total_cores}",
            "-XX:+DisableExplicitGC",
            "-Dsun.rmi.dgc.server.gcInterval=2147483646",
            "-Dsun.rmi.dgc.client.gcInterval=2147483646",
            "-Djdk.tls.client.protocols=TLSv1.2,TLSv1.3",
            "-Djava.net.preferIPv4Stack=true",
            "-Dlog4j2.formatMsgNoLookups=true",
        ]
        if custom_args and str(custom_args).strip():
            return OptimizationEngine.merge_custom_jvm_args(args, str(custom_args))
        return args

    @staticmethod
    def apply_instance_perf_configs(instance_dir: str, profile: str = "competitive") -> List[str]:
        """
        Non-destructively write optimal default configs for Sodium, EntityCulling,
        ImmediatelyFast, MoreCulling, BadOptimizations, and FPS-safe options.txt
        keys without ever overwriting existing user mod configs or keybinds.
        """
        applied: List[str] = []
        if not instance_dir or not os.path.isdir(instance_dir):
            return applied

        cfg_dir = os.path.join(instance_dir, "config")
        try:
            os.makedirs(cfg_dir, exist_ok=True)
        except OSError:
            return applied

        legacy_gpu = bool(OptimizationEngine.detect_legacy_gpu())

        def write_json_if_missing(filename: str, payload: dict, label: str):
            path = os.path.join(cfg_dir, filename)
            if os.path.exists(path):
                return
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2)
                applied.append(label)
            except OSError:
                pass

        # 1. Sodium optimal defaults
        write_json_if_missing(
            "sodium-options.json",
            {
                "quality": {
                    "weather_quality": "FAST",
                    "leaves_quality": "FAST",
                    "enable_vignette": False,
                },
                "advanced": {
                    "enable_memory_tracing": False,
                    "use_advanced_staging_buffers": not legacy_gpu,
                    "cpu_render_ahead_limit": 3,
                },
                "performance": {
                    "chunk_builder_threads": 0,
                    "always_defer_chunk_updates_v2": True,
                    "animate_only_visible_textures": True,
                    "use_entity_culling": True,
                    "use_fog_occlusion": True,
                    "use_block_face_culling": True,
                    "use_no_error_g_l_context": False,
                },
            },
            "Sodium",
        )

        # 2. EntityCulling optimal defaults
        write_json_if_missing(
            "entityculling.json",
            {
                "configVersion": 7,
                "renderNametagsThroughWalls": True,
                "tracingDistance": 128,
                "sleepDelay": 10,
                "hitboxLimit": 50,
                "tickCulling": False,
                "skipMarkerArmorStands": True,
                "disableF3": False,
            },
            "EntityCulling",
        )

        # 3. ImmediatelyFast optimal defaults (skipped on legacy GPUs)
        if not legacy_gpu:
            write_json_if_missing(
                "immediatelyfast.json",
                {
                    "font_atlas_resizing": True,
                    "map_atlas_generation": True,
                    "hud_batching": True,
                    "fast_text_lookup": True,
                    "fast_buffer_upload": True,
                    "fast_buffer_upload_size_mb": 64,
                    "experimental_disable_error_checking": False,
                    "experimental_sign_text_buffering": False,
                    "experimental_screen_batching": False,
                },
                "ImmediatelyFast",
            )

        # 4. MoreCulling optimal defaults
        if not legacy_gpu:
            write_json_if_missing(
                "moreculling.json",
                {
                    "enableSodiumMenu": True,
                    "cloudCulling": True,
                    "signTextCulling": True,
                    "rainCulling": True,
                    "beaconBeamCulling": True,
                    "useBlockStateCulling": True,
                    "useCustomItemFrameRenderer": True,
                    "itemFrameMapCulling": True,
                    "leavesCullingMode": "DEFAULT",
                },
                "MoreCulling",
            )

        # 5. BadOptimizations optimal defaults
        bo_path = os.path.join(cfg_dir, "badoptimizations.txt")
        if not os.path.exists(bo_path):
            try:
                with open(bo_path, "w", encoding="utf-8") as f:
                    f.write(
                        "# LowCore auto-tuned BadOptimizations defaults\n"
                        "config_version=4\n"
                        "enable_lightmap_caching=true\n"
                        "enable_sky_color_caching=true\n"
                        "enable_toast_optimizations=true\n"
                        "enable_debug_renderer_disable_if_not_needed=true\n"
                        "enable_entity_renderer_caching=true\n"
                        "enable_block_entity_renderer_caching=true\n"
                        "enable_remove_redundant_fov_calculations=true\n"
                    )
                applied.append("BadOptimizations")
            except OSError:
                pass

        # 6. Safe options.txt starter / gentle FPS tuning (never touches keybinds, FOV, sensitivity, or audio)
        opts_path = os.path.join(instance_dir, "options.txt")
        try:
            if not os.path.exists(opts_path):
                with open(opts_path, "w", encoding="utf-8") as f:
                    f.write(
                        "biomeBlendRadius:1\n"
                        "entityShadows:false\n"
                        "enableVsync:false\n"
                        "maxFps:260\n"
                        "prioritizeChunkUpdates:1\n"
                        "mipmapLevels:2\n"
                        "particles:1\n"
                    )
                applied.append("options.txt")
            else:
                with open(opts_path, "r", encoding="utf-8", errors="ignore") as f:
                    lines = f.readlines()
                changed = False
                new_lines = []
                seen = set()
                for line in lines:
                    if line.startswith("entityShadows:true"):
                        new_lines.append("entityShadows:false\n")
                        seen.add("entityShadows")
                        changed = True
                    elif line.startswith("biomeBlendRadius:"):
                        seen.add("biomeBlendRadius")
                        try:
                            val = int(line.split(":", 1)[1].strip())
                        except ValueError:
                            val = 2
                        if val > 2:
                            new_lines.append("biomeBlendRadius:1\n")
                            changed = True
                        else:
                            new_lines.append(line)
                    else:
                        new_lines.append(line)
                if "entityShadows" not in seen and any(l.startswith("entityShadows:") for l in lines):
                    seen.add("entityShadows")
                if changed:
                    tmp = opts_path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        f.writelines(new_lines)
                    os.replace(tmp, opts_path)
                    applied.append("options.txt")
        except OSError:
            pass

        return applied

    @staticmethod
    def repair_unsafe_perf_configs(instance_dir: str) -> List[str]:
        """
        One-time non-destructive migration that turns off hazardous experimental flags
        written by earlier auto-opt releases (which caused GPU/render crashes on some servers/PCs).
        """
        repaired: List[str] = []
        if not instance_dir or not os.path.isdir(instance_dir):
            return repaired
        cfg_dir = os.path.join(instance_dir, "config")
        marker = os.path.join(cfg_dir, ".lowcore_safe_cfg_v1")
        if os.path.exists(marker):
            return repaired
        try:
            os.makedirs(cfg_dir, exist_ok=True)
        except OSError:
            return repaired

        def _patch_json(filename: str, updater, label: str):
            p = os.path.join(cfg_dir, filename)
            if not os.path.isfile(p):
                return
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    return
                if updater(data):
                    tmp = p + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
                    os.replace(tmp, p)
                    repaired.append(label)
            except Exception:
                pass

        def _fix_sodium(d: dict) -> bool:
            perf = d.get("performance")
            if isinstance(perf, dict) and perf.get("use_no_error_g_l_context") is True:
                perf["use_no_error_g_l_context"] = False
                return True
            return False

        def _fix_ifast(d: dict) -> bool:
            changed = False
            for k in (
                "experimental_disable_error_checking",
                "experimental_sign_text_buffering",
                "experimental_screen_batching",
            ):
                if d.get(k) is True:
                    d[k] = False
                    changed = True
            if isinstance(d.get("fast_buffer_upload_size_mb"), int) and d["fast_buffer_upload_size_mb"] > 128:
                d["fast_buffer_upload_size_mb"] = 64
                changed = True
            return changed

        def _fix_ec(d: dict) -> bool:
            if d.get("tickCulling") is True:
                d["tickCulling"] = False
                return True
            return False

        _patch_json("sodium-options.json", _fix_sodium, "Sodium")
        _patch_json("immediatelyfast.json", _fix_ifast, "ImmediatelyFast")
        _patch_json("entityculling.json", _fix_ec, "EntityCulling")

        try:
            with open(marker, "w", encoding="utf-8") as mf:
                mf.write("1\n")
        except OSError:
            pass
        return repaired

    @staticmethod
    def apply_process_core_affinity(
        pid: int,
        multicore_enabled: bool = True,
        cpu_cores: int = 0,
    ) -> int:
        """Apply OS-level CPU core affinity (and priority on Windows) to the launched JVM PID."""
        if not pid:
            return 0
        total_cores = OptimizationEngine.detect_cpu_count()
        try:
            requested = int(cpu_cores or 0)
        except (TypeError, ValueError):
            requested = 0

        if not multicore_enabled:
            target_count = 1
        elif requested > 0:
            target_count = max(1, min(total_cores, requested))
        else:
            # In Auto multicore mode, unlock all CPU cores at the OS scheduler level
            # while -XX:ActiveProcessorCount guides Java's thread pools cleanly.
            target_count = total_cores

        core_list = list(range(target_count))
        apply_mask = target_count < total_cores

        if sys.platform == "win32":
            try:
                from ctypes import wintypes
                PROCESS_SET_INFORMATION = 0x0200
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
                NORMAL_PRIORITY_CLASS = 0x00000020
                k32 = ctypes.WinDLL("kernel32", use_last_error=False)
                k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                k32.OpenProcess.restype = wintypes.HANDLE
                k32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
                k32.SetProcessAffinityMask.restype = wintypes.BOOL
                k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
                k32.SetPriorityClass.restype = wintypes.BOOL
                k32.CloseHandle.argtypes = [wintypes.HANDLE]
                k32.CloseHandle.restype = wintypes.BOOL

                handle = k32.OpenProcess(
                    PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION,
                    False,
                    int(pid),
                )
                if handle:
                    try:
                        # Only pin cores when restricting (single-core / custom cap); let Windows Thread Director
                        # manage hybrid Intel P+E cores and >64-thread CPUs naturally when using all cores.
                        if apply_mask:
                            mask = 0
                            for idx in core_list:
                                if idx < 64:
                                    mask |= (1 << idx)
                            if mask:
                                k32.SetProcessAffinityMask(handle, ctypes.c_size_t(mask))
                        # Only elevate priority on 4+ core CPUs so 1-2 core older PCs never starve audio/input/OS
                        prio = ABOVE_NORMAL_PRIORITY_CLASS if (multicore_enabled and total_cores >= 4) else NORMAL_PRIORITY_CLASS
                        k32.SetPriorityClass(handle, prio)
                    finally:
                        k32.CloseHandle(handle)
                return len(core_list)
            except Exception:
                pass

        if apply_mask and hasattr(os, "sched_setaffinity"):
            try:
                os.sched_setaffinity(int(pid), set(core_list))
                return len(core_list)
            except Exception:
                pass

        if apply_mask:
            try:
                import psutil
                psutil.Process(int(pid)).cpu_affinity(core_list)
                return len(core_list)
            except Exception:
                pass
        return len(core_list)
