#!/usr/bin/env python3
"""Residential HLS relay for tvpi.

TVP signs live HLS URLs for the IP that asked the API, and a request from a
blocked IP can invalidate the token. This relay runs on the same Polish home
connection as the pusher: it resolves each channel itself and streams every
playlist and media segment through, so viewers never contact tvp.pl.

Public URLs carry no tokens. A channel is `/<slug>.m3u8`; everything below it
is `/<slug>/p/<path relative to the channel's current tokenized directory>`,
joined onto the current token on every request, so a long session keeps
playing after the relay re-resolves a fresh token. URIs outside that directory
or with a query string get a short-lived id (`/<slug>/x/<id>`). Only https URLs
on tvp.pl hosts are fetched by the relay itself; its upstream redirects are not
followed. (Channel resolution reuses residential_push.fetch_hls, which talks to
the TVP API exactly like the pusher does.)

Expose it with a tunnel (for example cloudflared) pointing at the bound port.

Env:
  TVPI_RELAY_PUBLIC_ORIGIN public origin written into playlists
                           (default http://127.0.0.1:<port>)
  TVPI_RELAY_HOST          bind address (default 127.0.0.1)
  TVPI_RELAY_PORT          bind port (default 8787)
  TVPI_RELAY_MAX_STREAMS   concurrent upstream transfers (default 12)

Usage:
  python3 residential_relay.py
"""
from __future__ import annotations

import http.client
import os
import re
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from residential_push import (
    CHANNELS,
    HLS_ACCEPT,
    TVP_HEADERS,
    URI_ATTRIBUTE_RE,
    fetch_hls,
)

RESOLVE_TTL_SECONDS = 5 * 60
REFRESH_RETRY_SECONDS = 30
ALIAS_TTL_SECONDS = 30 * 60
PLAYLIST_LIMIT_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
UPSTREAM_TIMEOUT_SECONDS = 10
DOWNSTREAM_TIMEOUT_SECONDS = 30
SLOT_WAIT_SECONDS = 2
PLAYLIST_TYPE = "application/vnd.apple.mpegurl"

MASTER_PATH_RE = re.compile(r"^/([a-z0-9]+)\.m3u8$")
RELATIVE_PATH_RE = re.compile(r"^/([a-z0-9]+)/p/(.+)$")
ALIAS_PATH_RE = re.compile(r"^/([a-z0-9]+)/x/([A-Za-z0-9_-]{8,64})$")

Resolver = Callable[[str, "int | None"], "tuple[str, str, int] | None"]


def allowed_upstream(url: str) -> bool:
    """Only https URLs on tvp.pl or its subdomains."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host == "tvp.pl" or host.endswith(".tvp.pl")
    )


def safe_relative_path(rel: str) -> bool:
    """Reject anything that could escape the channel's tokenized directory."""
    if not rel or rel.startswith("/") or "\\" in rel or "://" in rel:
        return False
    if "?" in rel or "#" in rel:
        return False
    path = urllib.parse.unquote(rel)
    if "\\" in path:
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def directory_of(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    path = parsed.path.rsplit("/", 1)[0] + "/"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def manifest_base(manifest: str) -> str | None:
    """Directory of the first absolute URI in a normalized master playlist."""
    for line in manifest.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            match = URI_ATTRIBUTE_RE.search(line)
            candidate = match.group(1) if match else None
        else:
            candidate = line
        if candidate and candidate.startswith("https://"):
            return directory_of(candidate)
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):  # noqa: D102
        return None  # urllib then raises HTTPError with the 3xx status


OPENER = urllib.request.build_opener(_NoRedirect)


class Channel:
    """Current tokenized location of one channel, refreshed on demand."""

    def __init__(
        self, slug: str, channel_id: str, resolver: Resolver = fetch_hls
    ) -> None:
        self.slug = slug
        self.channel_id = channel_id
        self._resolver = resolver
        self._state_lock = threading.Lock()  # guards fields below; never held on I/O
        self._refresh_lock = threading.Lock()  # one resolver call at a time
        self.source_index: int | None = None
        self.base: str | None = None
        self.master: str | None = None
        self.resolved_at = 0.0
        self.failed_at: float | None = None  # last failed resolve with nothing cached

    def _current(self) -> tuple[str, str] | None:
        with self._state_lock:
            if self.base is None or self.master is None:
                return None
            return self.base, self.master

    def resolve(self, stale_base: str | None = None) -> tuple[str, str] | None:
        """Return (tokenized base directory, normalized master).

        A cached result past RESOLVE_TTL_SECONDS is still returned while one
        background refresh runs, so probes and segments never wait on the TVP API.
        Callers block only when nothing is cached, or when they saw `stale_base`
        fail (403/410) and nobody has replaced it yet.
        """
        current = self._current()
        if current and stale_base is None:
            with self._state_lock:
                expired = time.monotonic() - self.resolved_at >= RESOLVE_TTL_SECONDS
            if expired and self._refresh_lock.acquire(blocking=False):
                threading.Thread(target=self._background_refresh, daemon=True).start()
            return current
        if current and current[0] != stale_base:
            return current  # another request already refreshed it
        with self._refresh_lock:
            current = self._current()
            if current and current[0] != stale_base:
                return current  # filled or refreshed while we waited
            if current is None:
                with self._state_lock:
                    failed_at = self.failed_at
                if (
                    failed_at is not None
                    and time.monotonic() - failed_at < REFRESH_RETRY_SECONDS
                ):
                    return None  # recent failure: don't queue on the TVP API again
            return self._refresh(drop_on_failure=stale_base is not None)

    def _background_refresh(self) -> None:
        try:
            self._refresh(drop_on_failure=False)
        finally:
            self._refresh_lock.release()

    def _refresh(self, drop_on_failure: bool) -> tuple[str, str] | None:
        """Call the resolver; caller holds _refresh_lock."""
        try:
            resolved = self._resolver(self.channel_id, self.source_index)
        except Exception as exc:  # noqa: BLE001 - e.g. IncompleteRead from the API
            print(f"[{self.slug}] resolve failed: {exc!r}", file=sys.stderr)
            resolved = None
        base: str | None = None
        manifest, index = "", 0
        if resolved:
            _, manifest, index = resolved
            # A bare media playlist would be cached as a frozen window; refuse it so
            # the Worker's channel probe fails and keeps the pushed-manifest path.
            if "#EXT-X-STREAM-INF" in manifest.upper():
                base = manifest_base(manifest)
            if not base or not allowed_upstream(base):
                print(f"[{self.slug}] resolved source rejected", file=sys.stderr)
                base = None
        with self._state_lock:
            if base is None:
                if drop_on_failure or self.base is None:
                    # Upstream rejected this token: stop advertising it as playable.
                    self.base = self.master = None
                    self.failed_at = time.monotonic()
                else:
                    # Keep serving the cached token; retry after REFRESH_RETRY_SECONDS.
                    self.resolved_at = (
                        time.monotonic() - RESOLVE_TTL_SECONDS + REFRESH_RETRY_SECONDS
                    )
                return None
            # Sticky source: variants and segment numbering stay stable mid-session.
            self.source_index = index
            self.base = base
            self.master = manifest
            self.resolved_at = time.monotonic()
            self.failed_at = None
        print(f"[{self.slug}] resolved source {index}", file=sys.stderr)
        return base, manifest


class Relay:
    def __init__(
        self,
        public_origin: str,
        max_streams: int = 12,
        channels: dict[str, Channel] | None = None,
    ) -> None:
        self.public_origin = public_origin.rstrip("/")
        self.channels = channels or {
            slug: Channel(slug, channel_id) for slug, channel_id in CHANNELS.items()
        }
        self.slots = threading.BoundedSemaphore(max_streams)
        self._aliases: dict[str, tuple[str, str, float]] = {}
        self._alias_lock = threading.Lock()

    def alias(self, slug: str, url: str) -> str:
        now = time.monotonic()
        with self._alias_lock:
            for key, (alias_slug, alias_url, expires) in list(self._aliases.items()):
                if expires < now:
                    del self._aliases[key]
                elif alias_slug == slug and alias_url == url:
                    self._aliases[key] = (slug, url, now + ALIAS_TTL_SECONDS)
                    return key
            key = secrets.token_urlsafe(12)
            self._aliases[key] = (slug, url, now + ALIAS_TTL_SECONDS)
            return key

    def lookup_alias(self, slug: str, key: str) -> str | None:
        now = time.monotonic()
        with self._alias_lock:
            entry = self._aliases.get(key)
            if not entry or entry[0] != slug or entry[2] < now:
                return None
            self._aliases[key] = (slug, entry[1], now + ALIAS_TTL_SECONDS)
            return entry[1]

    def public_url(self, slug: str, absolute: str, base: str) -> str:
        rel = absolute[len(base):] if absolute.startswith(base) else ""
        if rel and safe_relative_path(rel):
            return f"{self.public_origin}/{slug}/p/{rel}"
        # Outside the token directory or carrying a query: never expose it.
        return f"{self.public_origin}/{slug}/x/{self.alias(slug, absolute)}"

    def rewrite_playlist(
        self, slug: str, body: str, playlist_url: str, base: str
    ) -> str:
        out: list[str] = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                out.append("")
            elif stripped.startswith("#"):

                def replace(match: re.Match[str]) -> str:
                    absolute = urllib.parse.urljoin(playlist_url, match.group(1))
                    return f'URI="{self.public_url(slug, absolute, base)}"'

                out.append(URI_ATTRIBUTE_RE.sub(replace, stripped))
            else:
                absolute = urllib.parse.urljoin(playlist_url, stripped)
                out.append(self.public_url(slug, absolute, base))
        return "\n".join(out) + "\n"


class RelayHandler(BaseHTTPRequestHandler):
    server_version = "tvpi-relay"
    protocol_version = "HTTP/1.1"
    timeout = DOWNSTREAM_TIMEOUT_SECONDS  # idle keep-alive and stalled writes
    relay: Relay

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        del format, args  # per-segment logs would flood; masters logged in _serve

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._drop_request_body()
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Range")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._serve(head=False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._serve(head=True)

    def _drop_request_body(self) -> None:
        # GET/HEAD/OPTIONS bodies are never read; don't let them poison keep-alive.
        if self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):
            self.close_connection = True

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")

    def _text(
        self, status: int, text: str, head: bool, content_type: str = "text/plain"
    ) -> None:
        data = text.encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def _serve(self, head: bool) -> None:
        self._drop_request_body()
        relay = self.relay
        raw = self.path
        path_only = raw.split("?", 1)[0]
        if path_only == "/healthz":
            self._text(200, "ok\n", head)
            return

        match = MASTER_PATH_RE.match(path_only)
        if match:
            channel = relay.channels.get(match.group(1))
            if not channel:
                self._text(404, "unknown channel\n", head)
                return
            current = channel.resolve()
            if not current:
                self._text(502, "channel unavailable\n", head)
                return
            base, master = current
            print(f"[{channel.slug}] master served", file=sys.stderr)
            body = relay.rewrite_playlist(channel.slug, master, base, base)
            self._text(200, body, head, PLAYLIST_TYPE)
            return

        match = RELATIVE_PATH_RE.match(path_only)
        if match:
            channel = relay.channels.get(match.group(1))
            rel = match.group(2)
            if not channel or not safe_relative_path(rel):
                self._text(400, "bad path\n", head)
                return
            current = channel.resolve()
            if not current:
                self._text(502, "channel unavailable\n", head)
                return
            self._proxy(channel, current[0], rel, None, head)
            return

        match = ALIAS_PATH_RE.match(path_only)
        if match:
            channel = relay.channels.get(match.group(1))
            target = (
                relay.lookup_alias(match.group(1), match.group(2)) if channel else None
            )
            current = channel.resolve() if channel and target else None
            if not channel or not target or not current:
                self._text(404, "expired\n", head)
                return
            self._proxy(channel, current[0], None, target, head)
            return

        self._text(404, "not found\n", head)

    def _proxy(
        self,
        channel: Channel,
        base: str,
        rel: str | None,
        target: str | None,
        head: bool,
    ) -> None:
        """Fetch `base + rel` (one token refresh on 403/410) or an alias target."""
        relay = self.relay
        if not relay.slots.acquire(timeout=SLOT_WAIT_SECONDS):
            self._text(503, "relay busy\n", head)
            return
        try:
            for attempt in (0, 1):
                upstream = base + rel if rel is not None else target or ""
                if not allowed_upstream(upstream):
                    self._text(403, "upstream not allowed\n", head)
                    return
                headers = {**TVP_HEADERS, "Accept": f"{HLS_ACCEPT}, video/*, audio/*"}
                if self.headers.get("Range"):
                    headers["Range"] = self.headers["Range"]
                request = urllib.request.Request(upstream, headers=headers)
                try:
                    res = OPENER.open(request, timeout=UPSTREAM_TIMEOUT_SECONDS)
                except urllib.error.HTTPError as exc:
                    if exc.code in (403, 410) and rel is not None and attempt == 0:
                        refreshed = channel.resolve(stale_base=base)
                        if refreshed:
                            base = refreshed[0]
                            continue
                    status = exc.code if 400 <= exc.code < 500 else 502
                    self._text(status, f"upstream {exc.code}\n", head)
                    return
                except (OSError, http.client.HTTPException) as exc:
                    # Upstream side only (URLError, timeout, reset): nothing sent yet.
                    print(f"[{channel.slug}] upstream failed: {exc}", file=sys.stderr)
                    self._text(502, "upstream failed\n", head)
                    return
                with res:
                    self._relay_response(channel.slug, base, upstream, res, head)
                return
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return  # viewer went away
        finally:
            relay.slots.release()

    def _relay_response(
        self, slug: str, base: str, upstream: str, res, head: bool
    ) -> None:
        content_type = res.headers.get("Content-Type", "application/octet-stream")
        path = urllib.parse.urlsplit(upstream).path.lower()
        if path.endswith(".m3u8") or "mpegurl" in content_type.lower():
            try:
                body = res.read(PLAYLIST_LIMIT_BYTES + 1)
            except (OSError, http.client.HTTPException) as exc:
                print(f"[{slug}] upstream read failed: {exc}", file=sys.stderr)
                self._text(502, "upstream failed\n", head)
                return
            if len(body) > PLAYLIST_LIMIT_BYTES:
                self._text(502, "playlist too large\n", head)
                return
            declared = res.headers.get("Content-Length", "")
            if declared.isdigit() and len(body) != int(declared):
                # A short read at EOF doesn't raise; never rewrite a cut-off playlist.
                self._text(502, "upstream playlist truncated\n", head)
                return
            text = self.relay.rewrite_playlist(
                slug, body.decode("utf-8", errors="replace"), upstream, base
            )
            self._text(200, text, head, PLAYLIST_TYPE)
            return

        length_header = res.headers.get("Content-Length")
        self.send_response(res.status)
        self._cors()
        self.send_header("Content-Type", content_type)
        for name in ("Content-Length", "Content-Range", "Accept-Ranges"):
            if res.headers.get(name):
                self.send_header(name, res.headers[name])
        if not length_header:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if head:
            return
        copied = 0
        try:
            while chunk := res.read(CHUNK_BYTES):
                self.wfile.write(chunk)
                copied += len(chunk)
        except (OSError, http.client.HTTPException):
            self.close_connection = True  # headers already sent; just drop it
            return
        if length_header and length_header.isdigit() and copied != int(length_header):
            # Short upstream body: closing tells the client the response is truncated.
            self.close_connection = True


class RelayServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second relay (even an older build that sets it)
    # bind the same port and silently share it. Claim it exclusively there instead.
    # Elsewhere keep SO_REUSEADDR: it only allows rebinding past TIME_WAIT on restart.
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def server_bind(self) -> None:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        super().server_bind()


def main() -> int:
    host = os.environ.get("TVPI_RELAY_HOST", "127.0.0.1")
    port = int(os.environ.get("TVPI_RELAY_PORT", "8787"))
    origin = os.environ.get("TVPI_RELAY_PUBLIC_ORIGIN", f"http://127.0.0.1:{port}")
    max_streams = int(os.environ.get("TVPI_RELAY_MAX_STREAMS", "12"))

    relay = Relay(origin, max_streams)
    RelayHandler.relay = relay
    server = RelayServer((host, port), RelayHandler)

    def warm_up() -> None:
        # Resolve every channel up front: the Worker's per-channel probe has only a
        # few seconds, a cold TVP resolution can take longer.
        for channel in relay.channels.values():
            channel.resolve()

    threading.Thread(target=warm_up, daemon=True).start()
    print(
        f"relay on {host}:{port}, public {origin}, max {max_streams} streams",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
