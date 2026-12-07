#!/usr/bin/env python3
"""TVPI self-hosted: double-click, watch TVP channels at home and through a link.

Runs the relay (`residential_relay.py`) on every interface, so devices on this
network play from `http://<this-pc>:<port>/`. When `cloudflared` sits next to
this program, it also opens a Cloudflare quick tunnel (no account needed) and
shows the random public `https://*.trycloudflare.com` link; viewers through it
share an upload cap (`--max-mbps`). Closing the window stops everything.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from residential_relay import Relay, start_relay

TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TUNNEL_CONNECTED = "Registered tunnel connection"
PUBLIC_LABEL = "Link publiczny / public link"
LAN_LABEL = "W sieci domowej / home network"
RESTART_DELAYS = (5, 10, 30, 60)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="TVPI self-hosted: TVP channels at home and through a link."
    )
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--max-mbps",
        type=float,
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
    if getattr(sys, "frozen", False):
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
    """Primary IPv4 of this machine (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return None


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
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return
        limits = ExtendedLimits()
        kill_on_job_close = 0x2000
        limits.BasicLimitInformation.LimitFlags = kill_on_job_close
        extended_limit_information = 9
        if kernel32.SetInformationJobObject(
            wintypes.HANDLE(job),
            extended_limit_information,
            ctypes.byref(limits),
            ctypes.sizeof(limits),
        ):
            self.handle = job
            self._kernel32 = kernel32

    def adopt(self, process: subprocess.Popen) -> None:
        if sys.platform != "win32" or self.handle is None:
            return
        from ctypes import wintypes

        process_handle = getattr(process, "_handle", None)  # CPython internal
        if process_handle is None:
            return
        process_handle = int(process_handle)
        self._kernel32.AssignProcessToJobObject(
            wintypes.HANDLE(self.handle), wintypes.HANDLE(process_handle)
        )


def exit_with_bootloader(on_exit) -> None:
    """Frozen onefile builds run as bootloader + child: follow the bootloader.

    Killing only the bootloader (Task Manager, `kill`) would otherwise leave
    this process and its tunnel running with no window.
    """
    if not getattr(sys, "frozen", False):
        return
    parent = os.getppid()
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32")
        synchronize, infinite = 0x00100000, 0xFFFFFFFF
        handle = kernel32.OpenProcess(synchronize, False, parent)
        if not handle:
            return

        def watch() -> None:
            kernel32.WaitForSingleObject(handle, infinite)
            on_exit()

        threading.Thread(target=watch, daemon=True).start()
    elif sys.platform.startswith("linux"):
        _die_with_parent()  # SIGTERM -> KeyboardInterrupt -> normal cleanup


def _die_with_parent() -> None:
    """Linux: SIGTERM the child when this process dies (prctl PR_SET_PDEATHSIG)."""
    try:
        libc = ctypes.CDLL(None)
        libc.prctl(1, signal.SIGTERM)
    except (OSError, AttributeError):
        pass


class Tunnel:
    """Keeps one cloudflared quick tunnel running; restarts it if it dies."""

    def __init__(self, cloudflared: str, port: int, relay: Relay) -> None:
        self.command = [
            cloudflared,
            "tunnel",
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
            delay = RESTART_DELAYS[min(failures, len(RESTART_DELAYS) - 1)]
            print(f"public link down; retrying in {delay} s", flush=True)
            time.sleep(delay)

    def _run_once(self) -> None:
        kwargs: dict = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        elif sys.platform.startswith("linux"):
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
        assert process.stderr is not None
        for line in process.stderr:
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

    def stop(self) -> None:
        self.stopping = True
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    local = f"http://127.0.0.1:{args.port}"
    try:
        relay, server = start_relay("0.0.0.0", args.port, None, max_mbps=args.max_mbps)
    except OSError:
        print(f"TVPI already runs on port {args.port}: {local}/", flush=True)
        if not args.no_browser:
            webbrowser.open(f"{local}/")
        return 0
    lower_priority()

    lan = lan_address()
    if lan:
        relay.links[LAN_LABEL] = f"http://{lan}:{args.port}"
    print("TVPI is running. Close this window to stop.\n", flush=True)
    print(f"This PC:\n  {local}/playlist.m3u", flush=True)
    if lan:
        print(f"{LAN_LABEL}:\n  http://{lan}:{args.port}/playlist.m3u", flush=True)

    tunnel = None
    if not args.no_public:
        cloudflared = find_cloudflared(args.cloudflared)
        if cloudflared:
            tunnel = Tunnel(cloudflared, args.port, relay)
            threading.Thread(target=tunnel.run, daemon=True).start()
            cap = f"{args.max_mbps:g} Mb/s" if args.max_mbps > 0 else "no cap"
            print(f"Opening a public link (upload cap {cap})...", flush=True)
        else:
            print("cloudflared not found: home network only.", flush=True)

    def stop(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)

    def bootloader_gone() -> None:
        if tunnel:
            tunnel.stop()
        os._exit(0)

    exit_with_bootloader(bootloader_gone)

    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, (f"{local}/",)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel:
            tunnel.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
