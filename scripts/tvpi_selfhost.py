#!/usr/bin/env python3
"""TVPI self-hosted: double-click, watch TVP channels at home and through a link.

Runs the relay (`residential_relay.py`) on every interface, so devices on this
network play from `http://<this-pc>:<port>/`; peers outside private networks
are refused unless they come through the tunnel. When `cloudflared` sits next
to this program, it also opens a Cloudflare quick tunnel (no account needed)
and shows the random public `https://*.trycloudflare.com` link; viewers through
it share an upload cap (`--max-mbps`). Closing the window stops everything.
"""

from __future__ import annotations

import argparse
import collections
import ctypes
import http.client
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable

from residential_relay import Relay, start_relay

TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TUNNEL_CONNECTED = "Registered tunnel connection"
PUBLIC_LABEL = "Link publiczny / public link"
LAN_LABEL = "W sieci domowej / home network"
RESTART_DELAYS = (5, 10, 30, 60)
FROZEN = bool(getattr(sys, "frozen", False))
# Recorded before anything else runs: in a onefile build this is the bootloader.
ORIGINAL_PARENT = os.getppid()
if sys.platform.startswith("linux"):
    # Resolved now, so the post-fork hook below only calls into libc (no imports
    # or library loading in a forked child of a threaded process).
    try:
        _PRCTL: Any = ctypes.CDLL(None, use_errno=True).prctl
    except (OSError, AttributeError):
        _PRCTL = None
else:
    _PRCTL = None
PR_SET_PDEATHSIG = 1


def port_number(text: str) -> int:
    value = int(text)
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("port must be 1-65535")
    return value


def megabits(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("must be a number >= 0")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="TVPI self-hosted: TVP channels at home and through a link."
    )
    parser.add_argument("--port", type=port_number, default=8787)
    parser.add_argument(
        "--max-mbps",
        type=megabits,
        default=10,
        help="upload cap for viewers outside your network, Mb/s (0 = no cap)",
    )
    parser.add_argument("--no-public", action="store_true", help="no public link")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--cloudflared", help="path to cloudflared (default: bundled)")
    return parser


def parse_tunnel_line(line: str) -> tuple[str | None, bool]:
    """(quick-tunnel URL if the line names one, whether it reports a connection)."""
    match = TUNNEL_URL_RE.search(line)
    return (match.group(0) if match else None), TUNNEL_CONNECTED in line


def app_dir() -> Path:
    if FROZEN:
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def find_cloudflared(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    name = "cloudflared.exe" if sys.platform == "win32" else "cloudflared"
    bundled = app_dir() / name
    if bundled.is_file():
        return str(bundled)
    return shutil.which("cloudflared")


def lan_address() -> str | None:
    """IPv4 of the default route (no packet is sent). Best effort: on a PC
    with a VPN up this can be the VPN address; any LAN address works too."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return None


def tvpi_listening(port: int) -> bool:
    """True when the port is held by a TVPI relay (not some other program)."""
    # http.client, not urlopen: no redirects to some other listener.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/healthz")
        res = conn.getresponse()
        return res.status == 200 and (res.getheader("Server") or "").startswith(
            "tvpi-relay"
        )
    except (OSError, http.client.HTTPException, ValueError):
        return False  # whatever holds the port, it isn't TVPI
    finally:
        conn.close()


def pause_before_closing() -> None:
    """Double-clicked console windows vanish on exit; keep errors readable."""
    if FROZEN and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("\nPress Enter to close.")
        except EOFError:
            pass


def lower_priority() -> None:
    """Keep the PC responsive: TV yields to whatever else runs here."""
    # sys.platform checks (not os.name) so type checkers skip the other OS's APIs.
    try:
        if sys.platform == "win32":
            kernel32 = ctypes.WinDLL("kernel32")
            below_normal = 0x4000
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), below_normal)
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


class KillOnCloseJob:
    """Windows job object: children die with this process, however it ends."""

    def __init__(self) -> None:
        self.handle = None
        self._kernel32: Any = None
        if sys.platform != "win32":
            return
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimits),
                ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            print("warning: no job object; cloudflared may outlive a crash")
            return
        limits = ExtendedLimits()
        kill_on_job_close = 0x2000
        limits.BasicLimitInformation.LimitFlags = kill_on_job_close
        extended_limit_information = 9
        if kernel32.SetInformationJobObject(
            job, extended_limit_information, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            self.handle = job
            self._kernel32 = kernel32
        else:
            print("warning: job object setup failed; cloudflared may outlive a crash")

    def adopt(self, process: subprocess.Popen) -> None:
        if sys.platform != "win32" or self.handle is None:
            return
        process_handle = getattr(process, "_handle", None)  # CPython internal
        if process_handle is None or not self._kernel32.AssignProcessToJobObject(
            self.handle, int(process_handle)
        ):
            print("warning: cloudflared is outside the job; it may outlive a crash")


def exit_with_bootloader(on_exit: Callable[[], None]) -> None:
    """Frozen onefile builds run as bootloader + child: follow the bootloader.

    Killing only the bootloader (Task Manager, `kill`) would otherwise leave
    this process and its tunnel running with no window. Call it first thing:
    a bootloader that is already gone triggers `on_exit` right away.
    """
    if not FROZEN:
        return
    if sys.platform == "win32":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        synchronize, infinite, wait_object_0 = 0x00100000, 0xFFFFFFFF, 0
        handle = kernel32.OpenProcess(synchronize, False, ORIGINAL_PARENT)
        if not handle:
            on_exit()  # parent already gone (same user, so not a permission issue)
            return

        def watch() -> None:
            if kernel32.WaitForSingleObject(handle, infinite) == wait_object_0:
                on_exit()

        threading.Thread(target=watch, daemon=True).start()
    elif _PRCTL is not None:
        _PRCTL(PR_SET_PDEATHSIG, signal.SIGTERM)  # SIGTERM -> normal cleanup
        if os.getppid() != ORIGINAL_PARENT:
            on_exit()  # died before the signal was armed


def _die_with_parent() -> None:
    """Linux post-fork hook for cloudflared: SIGTERM it when we die."""
    if _PRCTL is not None:
        _PRCTL(PR_SET_PDEATHSIG, signal.SIGTERM)


def minimal_cloudflared_config() -> str:
    """A quick tunnel won't start next to an existing ~/.cloudflared config,
    so point cloudflared at a minimal one of ours (an empty file logs an ERR).
    mkstemp: fresh private file, nothing predictable in a shared temp dir."""
    fd, path = tempfile.mkstemp(prefix="tvpi-cloudflared-", suffix=".yml")
    with os.fdopen(fd, "w", encoding="utf-8") as config:
        config.write("no-autoupdate: true\n")
    return path


class Tunnel:
    """Keeps one cloudflared quick tunnel running; restarts it if it dies."""

    def __init__(self, cloudflared: str, port: int, relay: Relay) -> None:
        self.config = minimal_cloudflared_config()
        self.command = [
            cloudflared,
            "tunnel",
            "--config",
            self.config,
            "--no-autoupdate",
            "--url",
            f"http://127.0.0.1:{port}",
        ]
        self.relay = relay
        self.job = KillOnCloseJob()
        self.process: subprocess.Popen | None = None
        self.stopping = False

    def run(self) -> None:
        failures = 0
        while not self.stopping:
            started = time.monotonic()
            self._run_once()
            self.relay.links.pop(PUBLIC_LABEL, None)
            if self.stopping:
                return
            failures = 0 if time.monotonic() - started > 300 else failures + 1
            delay = RESTART_DELAYS[min(max(failures - 1, 0), len(RESTART_DELAYS) - 1)]
            print(f"public link down; retrying in {delay} s", flush=True)
            time.sleep(delay)

    def _run_once(self) -> None:
        kwargs: dict = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        elif _PRCTL is not None:
            kwargs["preexec_fn"] = _die_with_parent
        try:
            process = subprocess.Popen(
                self.command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                **kwargs,
            )
        except OSError as exc:
            print(f"cloudflared failed to start: {exc}", flush=True)
            return
        self.process = process
        self.job.adopt(process)
        url = None
        recent: collections.deque[str] = collections.deque(maxlen=6)
        assert process.stderr is not None
        for line in process.stderr:
            recent.append(line.rstrip())
            found, connected = parse_tunnel_line(line)
            url = found or url
            if connected and url and self.relay.links.get(PUBLIC_LABEL) != url:
                self.relay.links[PUBLIC_LABEL] = url
                print(
                    f"\n{PUBLIC_LABEL}:\n  {url}/playlist.m3u\n"
                    "  (a fresh link can take up to a minute to resolve)\n",
                    flush=True,
                )
        process.wait()
        if not self.stopping:
            # Covers "no URL", "URL but never connected" and a later drop.
            print(f"cloudflared exited ({process.returncode}):", flush=True)
            for line in recent:
                print(f"  {line}", flush=True)

    def stop(self) -> None:
        self.stopping = True
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
        try:
            os.remove(self.config)
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")
    args = build_parser().parse_args(argv)

    tunnel_holder: list[Tunnel] = []

    def bootloader_gone() -> None:
        for tunnel in tunnel_holder:
            tunnel.stop()
        os._exit(0)

    exit_with_bootloader(bootloader_gone)

    local = f"http://127.0.0.1:{args.port}"
    try:
        relay, server = start_relay(
            "0.0.0.0",
            args.port,
            None,
            max_mbps=args.max_mbps,
            allow_public_peers=False,
        )
    except OSError as exc:
        if tvpi_listening(args.port):
            print(f"TVPI already runs: {local}/", flush=True)
            if not args.no_browser:
                webbrowser.open(f"{local}/")
            return 0
        print(f"Cannot use port {args.port}: {exc}", flush=True)
        print("Another program holds it? Start with --port 8788.", flush=True)
        pause_before_closing()
        return 1
    lower_priority()

    lan = lan_address()
    if lan:
        relay.links[LAN_LABEL] = f"http://{lan}:{args.port}"
    print("TVPI is running. Close this window to stop.\n", flush=True)
    print(f"This PC:\n  {local}/playlist.m3u", flush=True)
    if lan:
        print(f"{LAN_LABEL}:\n  http://{lan}:{args.port}/playlist.m3u", flush=True)

    if not args.no_public:
        cloudflared = find_cloudflared(args.cloudflared)
        if cloudflared:
            try:
                tunnel_holder.append(Tunnel(cloudflared, args.port, relay))
            except OSError as exc:  # temp config not writable: home still works
                print(f"No public link ({exc}): home network only.", flush=True)
            else:
                threading.Thread(target=tunnel_holder[0].run, daemon=True).start()
                cap = f"{args.max_mbps:g} Mb/s" if args.max_mbps > 0 else "no cap"
                print(f"Opening a public link (upload cap {cap})...", flush=True)
        else:
            print("cloudflared not found: home network only.", flush=True)

    def stop(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)

    opener = threading.Timer(1.0, webbrowser.open, (f"{local}/",))
    opener.daemon = True
    if not args.no_browser:
        opener.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        opener.cancel()
        for tunnel in tunnel_holder:
            tunnel.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
