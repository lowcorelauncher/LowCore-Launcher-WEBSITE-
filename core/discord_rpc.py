import asyncio
import atexit
import os
import re
import threading
import time

from core.spotify_presence import get_spotify_now_playing, format_spotify_rpc_state


DEFAULT_CLIENT_ID = os.environ.get("LOWCORE_DISCORD_CLIENT_ID", "1565068642587123922").strip()


def _build_player_head_url(player_name: str, player_uuid: str = "", account_type: str = "offline") -> str:
    """Build a direct HTTPS Minecraft player head URL for Discord Rich Presence small_image."""
    safe_name = re.sub(r"[^A-Za-z0-9_]", "", str(player_name or "").strip())
    if safe_name:
        return f"https://minotar.net/helm/{safe_name}/128.png"
    return ""


class DiscordRPCManager:
    _instance = None
    _lock = threading.Lock()

    def __init__(self, client_id: str = None):
        self.client_id = (client_id or DEFAULT_CLIENT_ID).strip()
        self.enabled = self.client_id.isdigit()
        self.rpc = None
        self.connected = False
        self.start_time = None
        self.custom_state = ""
        self.is_premium = False
        self.spotify_enabled = False
        self.current_spotify_song = ""

        # User-configurable Discord Rich Presence privacy toggles (all free for every user)
        self.rpc_enabled = True
        self.show_skin = True
        self.show_username = True
        self.show_version = True
        self.show_instance = True
        self.show_timer = True

        self._state_lock = threading.Lock()
        self._mode = "menu"
        self._version = ""
        self._loader = ""
        self._instance_name = ""
        self._player_name = ""
        self._player_uuid = ""
        self._account_type = "offline"
        self._last_spotify_obj = None

        self._wakeup = threading.Event()
        self._stop_event = threading.Event()
        self._dirty = True
        self._loop = None
        self._worker_thread = None

        if self.enabled:
            self._start_worker()
            atexit.register(self.close)

    @classmethod
    def get_instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = DiscordRPCManager()
            return cls._instance

    @classmethod
    def shutdown(cls):
        with cls._lock:
            inst = cls._instance
        if inst is not None:
            inst.close()

    def _start_worker(self):
        if self._worker_thread is not None and self._worker_thread.is_alive():
            return
        self._worker_thread = threading.Thread(
            target=self._run_worker,
            name="LowCoreDiscordRPC",
            daemon=True,
        )
        self._worker_thread.start()

    def _safe_close_rpc(self, clear_first: bool = False):
        """Close pypresence and flush its asyncio pipe transport cleanly on the worker thread.

        Prevents Windows Python 3.12+ '_ProactorBasePipeTransport.__del__: I/O operation on closed pipe'
        tracebacks when pypresence's pipe transport is garbage-collected.
        """
        rpc = self.rpc
        was_connected = self.connected
        self.rpc = None
        self.connected = False
        if rpc is None:
            return
        try:
            if clear_first and was_connected:
                try:
                    rpc.clear()
                except Exception:
                    pass
            sock_writer = getattr(rpc, "sock_writer", None)
            if sock_writer is not None:
                try:
                    sock_writer.close()
                except Exception:
                    pass
                transport = getattr(sock_writer, "transport", None)
                if transport is not None:
                    try:
                        transport.close()
                    except Exception:
                        pass
            if self._loop is not None and not self._loop.is_closed():
                try:
                    self._loop.run_until_complete(asyncio.sleep(0.05))
                except Exception:
                    pass
            try:
                rpc.sock_writer = None
                rpc.sock_reader = None
            except Exception:
                pass
        except Exception:
            pass

    def _connect_on_worker(self) -> bool:
        if self.connected and self.rpc is not None:
            return True
        self._safe_close_rpc()
        try:
            from pypresence import Presence
            rpc = Presence(self.client_id, loop=self._loop)
            rpc.connect()
            self.rpc = rpc
            self.connected = True
            return True
        except Exception:
            self.connected = False
            self.rpc = None
            # Flush any half-opened pipe transport left by a failed connect attempt
            if self._loop is not None and not self._loop.is_closed():
                try:
                    self._loop.run_until_complete(asyncio.sleep(0.02))
                except Exception:
                    pass
            return False

    def _refresh_spotify_now(self) -> bool:
        with self._state_lock:
            want_spotify = bool(self.rpc_enabled and self.is_premium and self.spotify_enabled)
            prev_song = self.current_spotify_song
        if not want_spotify:
            with self._state_lock:
                changed = bool(self.current_spotify_song or self._last_spotify_obj is not None)
                self._last_spotify_obj = None
                self.current_spotify_song = ""
            return changed
        try:
            track = get_spotify_now_playing()
        except Exception:
            track = None
        new_song = track["song"] if track else ""
        with self._state_lock:
            self._last_spotify_obj = track
            self.current_spotify_song = new_song
        return new_song != prev_song

    def _build_payload_locked(self) -> dict:
        """Build the pypresence update() kwargs from current state & privacy flags (call with _state_lock held)."""
        prem = self.is_premium
        c_state = self.custom_state if (prem and self.custom_state) else ""
        spotify_track = self._last_spotify_obj if (prem and self.spotify_enabled) else None
        mode = self._mode
        version = self._version
        loader = self._loader
        instance_name = self._instance_name
        player_name = self._player_name
        player_uuid = self._player_uuid
        account_type = self._account_type
        start_time = self.start_time

        show_skin = self.show_skin
        show_username = self.show_username
        show_version = self.show_version
        show_instance = self.show_instance
        show_timer = self.show_timer

        brand = "LowCore Client PRO" if prem else "LowCore Client"
        large_txt = brand
        small_kwargs = {}

        if show_skin and player_name:
            small_img = _build_player_head_url(player_name, player_uuid, account_type)
            if small_img:
                small_kwargs["small_image"] = small_img
                if show_username:
                    verb = "Playing as" if mode == "game" else "Logged in as"
                    small_kwargs["small_text"] = f"{verb} {player_name}"[:128]
                else:
                    small_kwargs["small_text"] = "LowCore Player"
        elif show_username and player_name:
            # Skin icon hidden, username still allowed -> show username cleanly on large logo hover
            large_txt = f"{brand} · {player_name}"[:128]

        if mode == "game":
            spotify_line = format_spotify_rpc_state(spotify_track, playing_mc=True)
            if spotify_line:
                state_txt = spotify_line
            elif c_state:
                state_txt = c_state
            elif show_instance and instance_name:
                state_txt = f"Playing {instance_name}"
            else:
                state_txt = "In Game"

            if show_version and version:
                ver_part = f"Minecraft {version} ({loader})" if loader else f"Minecraft {version}"
            else:
                ver_part = "Playing Minecraft"

            if spotify_line:
                details_txt = f"{brand} · {ver_part}"
            elif c_state and show_instance and instance_name and show_version and version:
                details_txt = f"{ver_part} · {instance_name}"
            else:
                details_txt = f"{brand} · {ver_part}"

            payload = {
                "state": state_txt[:128],
                "details": details_txt[:128],
                "large_image": "logo",
                "large_text": large_txt,
                **small_kwargs,
            }
            if show_timer:
                payload["start"] = start_time or int(time.time())
            return payload

        spotify_line = format_spotify_rpc_state(spotify_track, playing_mc=False)
        if spotify_line:
            state_txt = spotify_line
        elif c_state:
            state_txt = c_state
        elif show_instance:
            state_txt = "Browsing Instances"
        else:
            state_txt = "In Launcher"

        details_txt = f"{brand} · Main Menu" if show_instance else brand
        return {
            "state": state_txt[:128],
            "details": details_txt[:128],
            "large_image": "logo",
            "large_text": large_txt,
            **small_kwargs,
        }

    def _push_presence_on_worker(self):
        if not self.enabled or self._stop_event.is_set():
            return
        with self._state_lock:
            user_enabled = self.rpc_enabled
        if not user_enabled:
            self._safe_close_rpc(clear_first=True)
            return
        if not self._connect_on_worker():
            return

        with self._state_lock:
            payload = self._build_payload_locked()

        try:
            self.rpc.update(**payload)
        except Exception:
            # Discord closed or restarted: close transport cleanly so the next cycle reconnects
            self._safe_close_rpc()

    def _run_worker(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        last_spotify_poll = 0.0
        last_reconnect_try = 0.0
        try:
            while not self._stop_event.is_set():
                now = time.monotonic()
                need_push = self._dirty
                self._dirty = False

                with self._state_lock:
                    user_enabled = self.rpc_enabled

                if not user_enabled:
                    if self.connected or self.rpc is not None:
                        self._safe_close_rpc(clear_first=True)
                elif need_push:
                    self._refresh_spotify_now()
                    last_spotify_poll = now
                    self._push_presence_on_worker()
                    if not self.connected:
                        last_reconnect_try = now
                elif self.connected:
                    if now - last_spotify_poll >= 6.0:
                        last_spotify_poll = now
                        if self._refresh_spotify_now():
                            self._push_presence_on_worker()
                elif now - last_reconnect_try >= 15.0:
                    last_reconnect_try = now
                    self._push_presence_on_worker()

                self._wakeup.wait(timeout=1.0)
                self._wakeup.clear()
        finally:
            self._safe_close_rpc(clear_first=True)
            try:
                if self._loop is not None and not self._loop.is_closed():
                    self._loop.run_until_complete(self._loop.shutdown_asyncgens())
                    self._loop.close()
            except Exception:
                pass
            self._loop = None

    def close(self):
        """Stop the RPC worker thread and cleanly close the Discord IPC pipe."""
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        self._wakeup.set()
        t = self._worker_thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.5)

    def _schedule_sync(self):
        if not self.enabled or self._stop_event.is_set():
            return
        self._dirty = True
        self._wakeup.set()

    def _apply_privacy_locked(self, privacy: dict = None):
        if not isinstance(privacy, dict):
            return
        if "rpc_enabled" in privacy:
            self.rpc_enabled = bool(privacy["rpc_enabled"])
        if "rpc_show_skin" in privacy:
            self.show_skin = bool(privacy["rpc_show_skin"])
        if "rpc_show_username" in privacy:
            self.show_username = bool(privacy["rpc_show_username"])
        if "rpc_show_version" in privacy:
            self.show_version = bool(privacy["rpc_show_version"])
        if "rpc_show_instance" in privacy:
            self.show_instance = bool(privacy["rpc_show_instance"])
        if "rpc_show_timer" in privacy:
            self.show_timer = bool(privacy["rpc_show_timer"])

    def set_privacy_options(self, privacy: dict):
        with self._state_lock:
            self._apply_privacy_locked(privacy)
        self._schedule_sync()

    def set_menu_presence(
        self,
        custom_state: str = None,
        is_premium: bool = None,
        spotify_enabled: bool = None,
        player_name: str = None,
        player_uuid: str = None,
        account_type: str = None,
        privacy: dict = None,
    ):
        with self._state_lock:
            self._apply_privacy_locked(privacy)
            if custom_state is not None:
                self.custom_state = str(custom_state).strip()[:128]
            if is_premium is not None:
                self.is_premium = bool(is_premium)
            if spotify_enabled is not None:
                self.spotify_enabled = bool(spotify_enabled)
            if player_name is not None:
                self._player_name = str(player_name).strip()[:32]
            if player_uuid is not None:
                self._player_uuid = str(player_uuid).strip()
            if account_type is not None:
                self._account_type = str(account_type).strip() or "offline"
            self._mode = "menu"
            self.start_time = None
        self._schedule_sync()

    def set_game_presence(
        self,
        version: str,
        loader: str,
        instance_name: str,
        custom_state: str = None,
        is_premium: bool = None,
        spotify_enabled: bool = None,
        player_name: str = None,
        player_uuid: str = None,
        account_type: str = None,
        privacy: dict = None,
    ):
        with self._state_lock:
            self._apply_privacy_locked(privacy)
            if custom_state is not None:
                self.custom_state = str(custom_state).strip()[:128]
            if is_premium is not None:
                self.is_premium = bool(is_premium)
            if spotify_enabled is not None:
                self.spotify_enabled = bool(spotify_enabled)
            if player_name is not None:
                self._player_name = str(player_name).strip()[:32]
            if player_uuid is not None:
                self._player_uuid = str(player_uuid).strip()
            if account_type is not None:
                self._account_type = str(account_type).strip() or "offline"
            self._mode = "game"
            self._version = str(version or "")
            self._loader = str(loader or "")
            self._instance_name = str(instance_name or "")
            self.start_time = int(time.time())
        self._schedule_sync()
