#!/usr/bin/env python3
"""Residential HLS relay for tvpi.

TVP signs live HLS URLs for the IP that asked the API, and a request from a
blocked IP can invalidate the token. This relay runs on a Polish home
connection: it resolves each channel itself and streams every playlist and
media segment through, so viewers never contact tvp.pl.

Public URLs carry no tokens. A channel is `/<slug>.m3u8`; everything below it
is `/<slug>/p/<path relative to the channel's current tokenized directory>`,
joined onto the current token on every request, so a long session keeps
playing after the relay re-resolves a fresh token. URIs outside that directory
or with a query string get a short-lived id (`/<slug>/x/<id>`). Only https URLs
on tvp.pl hosts (and TVP Sport's *.cdn.emitel.pl) are fetched by the relay
itself; upstream redirects are followed at most twice, and only to such hosts.
(Channel resolution is tvp_hls.fetch_hls, which talks to the TVP API.)

Expose it with a tunnel (for example cloudflared) pointing at the bound port.
Media segments are sent with a public Cache-Control so a CDN in front (a
Cloudflare Cache Rule on the tunnel hostname) can serve repeats; playlists and
errors are never cacheable. `/playlist.m3u` lists every channel and `/` is a
small status page. `tvpi_selfhost.py` is the double-click launcher around it.

Env:
  TVPI_RELAY_PUBLIC_ORIGIN absolute origin written into HLS playlists, for
                           players sent here by a redirect (default: none, so
                           URIs are root-relative and work on any host name)
  TVPI_RELAY_HOST          bind address (default 127.0.0.1)
  TVPI_RELAY_PORT          bind port (default 8787)
  TVPI_RELAY_MAX_STREAMS   concurrent upstream transfers (default 24)
  TVPI_RELAY_MAX_MBPS      cap on media sent to remote viewers (tunnel or
                           non-private peers), shared by all of them (default
                           0 = no cap); players drop to a lower quality instead
                           of saturating the home upload. LAN viewers use no
                           upload and are never capped
  TVPI_RELAY_MAX_VARIANT_KBPS  hide variants above this BANDWIDTH from the
                           master (default 0 = keep all)

Usage:
  python3 residential_relay.py
"""
from __future__ import annotations

import http.client
import os
import re
import gzip
import hashlib
import html
import ipaddress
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

from tvp_hls import (
    CHANNELS,
    HLS_ACCEPT,
    TVP_HEADERS,
    URI_ATTRIBUTE_RE,
    LiveIds,
    fetch_hls,
)

RESOLVE_TTL_SECONDS = 5 * 60
REFRESH_RETRY_SECONDS = 30
ALIAS_TTL_SECONDS = 30 * 60
PLAYLIST_LIMIT_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
UPSTREAM_TIMEOUT_SECONDS = 10
DOWNSTREAM_TIMEOUT_SECONDS = 30
SLOT_WAIT_SECONDS = 5
PLAYLIST_SLOTS = 8
PLAYLIST_TYPE = "application/vnd.apple.mpegurl"
GZIP_MIN_BYTES = 1024
SEGMENT_CACHE_CONTROL = "public, max-age=600"
STATS_INTERVAL_SECONDS = 60
MAX_CLIENTS = 64  # labels tracked per stats interval
TOKEN_COMPONENT_RE = re.compile(r"[A-Za-z0-9_=-]{20,}")
# Known media suffixes use the segment slot pool; anything else (playlists,
# extensionless URLs) the small playlist pool, so a playlist can't be starved.
MEDIA_SUFFIXES = (".m4s", ".ts", ".mp4", ".m4a", ".m4v", ".aac", ".vtt", ".key")
ATTRIBUTE_RE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')

HOST_HEADER_RE = re.compile(r"[A-Za-z0-9.-]+(:\d{1,5})?")
TVP_LOGO = "https://s.tvp.pl/files/tvp.pl/images/vod-logo-header.png"
# Display names, same as worker/src/channels.ts.
CHANNEL_NAMES = {
    "tvp1": "TVP 1 HD",
    "tvp2": "TVP 2 HD",
    "tvpinfo": "TVP Info",
    "tvpsport": "TVP Sport",
    "tvpdokument": "TVP Dokument",
    "tvpnauka": "TVP Nauka",
    "tvprozrywka": "TVP Rozrywka",
    "tvphistoria": "TVP Historia",
    "tvpmuzyka": "TVP Muzyka i Koncerty",
}
MASTER_PATH_RE = re.compile(r"^/([a-z0-9]+)\.m3u8$")
RELATIVE_PATH_RE = re.compile(r"^/([a-z0-9]+)/p/(.+)$")
ALIAS_PATH_RE = re.compile(r"^/([a-z0-9]+)/x/([A-Za-z0-9_-]{8,64})$")

Resolver = Callable[[str, "int | None"], "tuple[str, str, int] | None"]


def allowed_upstream(url: str) -> bool:
    """Only https URLs on tvp.pl, or on TVP Sport's CDN (*.cdn.emitel.pl)."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host == "tvp.pl"
        or host.endswith(".tvp.pl")
        or host.endswith(".cdn.emitel.pl")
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


def source_tag(base: str) -> str:
    """Short, stable id of an upstream source: its base path minus the token.

    Derived from the exact base a response came from, so a segment URL's CDN
    cache key can never name a different source than the bytes behind it, and
    it survives token rotation (only the last path component changes).
    """
    parts = urllib.parse.urlsplit(base)
    # Drop token-like components wherever they sit (`.../<token>/` or
    # `.../<token>/156/`); stream ids and dates stay, so sources still differ.
    kept = [p for p in parts.path.split("/") if not TOKEN_COMPONENT_RE.fullmatch(p)]
    source = parts.netloc + "/".join(kept)
    return hashlib.sha256(source.encode()).hexdigest()[:8]


def is_playlist(url: str, content_type: str) -> bool:
    path = urllib.parse.urlsplit(url).path.lower()
    return path.endswith(".m3u8") or "mpegurl" in content_type.lower()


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

# Emitel packages the live edge just in time and answers those segments with a
# 307 to the same edge host. Follow that, but only a couple of hops and only to
# URLs the allowlist accepts; anything else surfaces as the 3xx error.
MAX_UPSTREAM_REDIRECTS = 2
REDIRECT_STATUSES = (301, 302, 303, 307, 308)


def open_upstream(request: urllib.request.Request):  # noqa: ANN201
    for hop in range(MAX_UPSTREAM_REDIRECTS + 1):
        try:
            return OPENER.open(request, timeout=UPSTREAM_TIMEOUT_SECONDS)
        except urllib.error.HTTPError as exc:
            location = exc.headers.get("Location") if exc.headers else None
            target = (
                urllib.parse.urljoin(request.full_url, location) if location else ""
            )
            if (
                exc.code not in REDIRECT_STATUSES
                or hop == MAX_UPSTREAM_REDIRECTS
                or not allowed_upstream(target)
            ):
                raise
            exc.close()
            request = urllib.request.Request(target, headers=dict(request.headers))
    raise AssertionError("unreachable")  # pragma: no cover


class Channel:
    """Current tokenized location of one channel, refreshed on demand."""

    def __init__(
        self,
        slug: str,
        channel_id: str,
        resolver: Resolver = fetch_hls,
        id_lookup: Callable[[str], str | None] | None = None,
    ) -> None:
        self.slug = slug
        self.channel_id = channel_id
        self._resolver = resolver
        self._id_lookup = id_lookup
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

    def _lookup_id(self) -> str | None:
        if self._id_lookup is None:
            return None
        try:
            return self._id_lookup(self.slug)
        except Exception as exc:  # noqa: BLE001 - never let a lookup break resolve()
            print(f"[{self.slug}] id lookup failed: {exc!r}", file=sys.stderr)
            return None

    def _call_resolver(
        self, channel_id: str, preferred: int | None
    ) -> tuple[str, str, int] | None:
        try:
            return self._resolver(channel_id, preferred)
        except Exception as exc:  # noqa: BLE001 - e.g. IncompleteRead from the API
            print(f"[{self.slug}] resolve failed: {exc!r}", file=sys.stderr)
            return None

    def _refresh(self, drop_on_failure: bool) -> tuple[str, str] | None:
        """Call the resolver; caller holds _refresh_lock."""
        resolved = self._call_resolver(self.channel_id, self.source_index)
        new_id: str | None = None
        if resolved is None and self._id_lookup is not None:
            # TVP may have moved the channel to a new product id: ask the live
            # list by title. The new id is kept only once its manifest has passed
            # the checks below, so a bad answer never costs us the old id.
            candidate = self._lookup_id()
            if candidate and candidate != self.channel_id:
                resolved = self._call_resolver(candidate, None)
                new_id = candidate if resolved is not None else None
        base: str | None = None
        manifest, index = "", 0
        if resolved:
            _, manifest, index = resolved
            # A bare media playlist would be cached as a frozen window; refuse it so
            # the channel fails (503) instead of playing a stale window.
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
            if new_id is not None:
                print(
                    f"[{self.slug}] product id {self.channel_id} -> {new_id}",
                    file=sys.stderr,
                )
                self.channel_id = new_id
            # Sticky source: variants and segment numbering stay stable mid-session.
            self.source_index = index
            self.base = base
            self.master = manifest
            self.resolved_at = time.monotonic()
            self.failed_at = None
        print(f"[{self.slug}] resolved source {index}", file=sys.stderr)
        return base, manifest


class EgressLimiter:
    """Token bucket shared by every media transfer (rate <= 0: unlimited).

    Each caller reserves its bytes and then sleeps off its own debt outside the
    lock, so concurrent viewers split the rate roughly evenly. Writers send at
    most `piece` bytes per reservation, so even a low cap never bursts more than
    about a quarter second of its rate at once.
    """

    def __init__(self, bytes_per_second: float, burst_seconds: float = 1.0) -> None:
        self.rate = bytes_per_second
        if bytes_per_second > 0:
            self.piece = int(min(CHUNK_BYTES, max(1024.0, bytes_per_second / 4)))
        else:
            self.piece = CHUNK_BYTES
        self.capacity = max(bytes_per_second * burst_seconds, float(self.piece))
        self._tokens = self.capacity
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def take(self, size: int) -> None:
        if self.rate <= 0:
            return
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._updated
            self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
            self._updated = now
            self._tokens -= size
            debt = -self._tokens
        if debt > 0:
            time.sleep(debt / self.rate)


class ClientStats:
    """One viewer's activity in the current stats interval."""

    def __init__(self, agent: str) -> None:
        self.agent = agent
        self.media: dict[str, int] = {}  # slug -> bytes sent
        self.masters: dict[str, int] = {}  # slug -> master playlists served


def agent_name(header: str) -> str:
    """First product token of a User-Agent ("VLC/3.0.20 LibVLC/3.0.20" -> "VLC")."""
    token = re.split(r"[\s/;(]", header.strip(), maxsplit=1)[0]
    return re.sub(r"[^A-Za-z0-9._-]", "", token)[:20] or "?"


def client_summary(clients: dict[str, ClientStats], seconds: int) -> str:
    """One log line: who pulled which channel, or only asked for masters (probing)."""
    to_mbps = 8 / seconds / 1_000_000
    parts = []
    for label, entry in sorted(clients.items()):
        if entry.media:
            channels = "+".join(sorted(entry.media))
            rate = sum(entry.media.values()) * to_mbps
            parts.append(f"{label} {entry.agent} {channels} {rate:.1f} Mb/s")
        elif entry.masters:
            asked = ",".join(sorted(entry.masters))
            parts.append(f"{label} {entry.agent} probing {asked}")
    return f"clients {len(parts)}: " + "; ".join(parts) if parts else ""


class EgressStats:
    """Bytes sent to viewers, logged per interval so the cap and CDN hit rate show."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.media = 0
        self.playlists = 0
        self.active = 0
        self.peak_active = 0
        # Per-interval view by viewer. The salt is random per process, so a label
        # cannot be tied to an address, nor followed across restarts.
        self._salt = secrets.token_bytes(16)
        self._clients: dict[str, ClientStats] = {}

    def label(self, address: str, local: bool) -> str:
        """Short anonymous label: salted address hash, `lan-` prefix when local."""
        digest = hashlib.sha256(self._salt + address.encode()).hexdigest()[:4]
        return f"lan-{digest}" if local else digest

    def add(
        self,
        media: int = 0,
        playlists: int = 0,
        client: tuple[str, str] | None = None,
        slug: str = "",
    ) -> None:
        with self._lock:
            self.media += media
            self.playlists += playlists
            if client and media and slug:
                entry = self._client(client)
                if entry:
                    entry.media[slug] = entry.media.get(slug, 0) + media

    def master(self, client: tuple[str, str], slug: str) -> None:
        """A player (re)started `slug`; players that only do this are probing."""
        with self._lock:
            entry = self._client(client)
            if entry:
                entry.masters[slug] = entry.masters.get(slug, 0) + 1

    def _client(self, client: tuple[str, str]) -> ClientStats | None:
        # Caller holds the lock. Bounded, so a flood of labels can't grow it.
        entry = self._clients.get(client[0])
        if entry is None:
            if len(self._clients) >= MAX_CLIENTS:
                return None
            entry = self._clients[client[0]] = ClientStats(client[1])
        elif entry.agent == "?" and client[1] != "?":
            entry.agent = client[1]  # a later request names the player
        return entry

    def take_all(self) -> tuple[int, int, int, dict[str, ClientStats]]:
        """take_snapshot() plus the per-viewer table, under one lock (lines agree)."""
        with self._lock:
            snapshot = (self.media, self.playlists, self.peak_active)
            self.media = self.playlists = 0
            self.peak_active = self.active
            clients, self._clients = self._clients, {}
            return (*snapshot, clients)

    def take_clients(self) -> dict[str, ClientStats]:
        with self._lock:
            clients, self._clients = self._clients, {}
            return clients

    def transfer(self, delta: int) -> None:
        with self._lock:
            self.active += delta
            self.peak_active = max(self.peak_active, self.active)

    def take_snapshot(self) -> tuple[int, int, int]:
        with self._lock:
            snapshot = (self.media, self.playlists, self.peak_active)
            self.media = self.playlists = 0
            self.peak_active = self.active
            return snapshot


def limit_variants(master: str, max_bandwidth: int) -> str:
    """Drop variants above max_bandwidth (bps), keeping at least the lowest one."""
    if max_bandwidth <= 0:
        return master
    lines = master.splitlines()
    rates = [
        rate
        for line in lines
        if line.startswith("#EXT-X-STREAM-INF:")
        and (rate := bandwidth_of(line)) is not None
    ]
    if not rates:
        return master
    ceiling = max(max_bandwidth, min(rates))
    out: list[str] = []
    skip_uri = False
    for line in lines:
        if skip_uri and line.strip() and not line.startswith("#"):
            skip_uri = False
            continue
        if line.startswith(("#EXT-X-STREAM-INF:", "#EXT-X-I-FRAME-STREAM-INF:")):
            rate = bandwidth_of(line)
            if rate is not None and rate > ceiling:
                # I-frame (trick-play) entries carry their URI as an attribute.
                skip_uri = line.startswith("#EXT-X-STREAM-INF:")
                continue
        out.append(line)
    return "\n".join(out) + "\n"


def accepts_gzip(header: str) -> bool:
    """True when Accept-Encoding allows gzip (q > 0, directly or through `*`)."""
    qualities: dict[str, float] = {}
    for item in header.split(","):
        coding, _, params = item.strip().lower().partition(";")
        quality = 1.0
        for param in params.split(";"):
            key, _, value = param.strip().partition("=")
            if key == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        if coding:
            qualities[coding.strip()] = quality
    if "gzip" in qualities:
        return qualities["gzip"] > 0
    return qualities.get("*", 0.0) > 0


def bandwidth_of(tag: str) -> int | None:
    """BANDWIDTH from an HLS attribute list, ignoring text inside quoted values."""
    for name, value in ATTRIBUTE_RE.findall(tag.split(":", 1)[1] if ":" in tag else ""):
        if name == "BANDWIDTH":
            return int(value) if value.isdigit() else None
    return None


class Relay:
    def __init__(
        self,
        public_origin: str | None,
        max_streams: int = 24,
        channels: dict[str, Channel] | None = None,
        max_mbps: float = 0,
        max_variant_kbps: int = 0,
    ) -> None:
        # Empty: root-relative URIs (`/<slug>/p/...`), so one playlist serves every
        # host a viewer used (LAN IP, localhost, quick tunnel, tvpi.bartek.lol via
        # the named tunnel). Set it only when players reach the relay under a
        # different host than the one in their playlist URL (e.g. after a redirect).
        self.public_origin = (public_origin or "").rstrip("/")
        # Shown on the status page to local viewers; filled in by the launcher.
        self.links: dict[str, str] = {}
        # False: only loopback/private peers (the tunnel arrives via loopback).
        self.allow_public_peers = True
        live_ids = LiveIds()
        self.channels = channels or {
            slug: Channel(slug, channel_id, id_lookup=live_ids.get)
            for slug, channel_id in CHANNELS.items()
        }
        self.slots = threading.BoundedSemaphore(max_streams)
        # Playlists get their own small pool: never starved by throttled segments,
        # still bounded against floods of arbitrary `.m3u8` paths.
        self.playlist_slots = threading.BoundedSemaphore(PLAYLIST_SLOTS)
        self.limiter = EgressLimiter(max_mbps * 1_000_000 / 8)
        self.max_variant_bandwidth = max_variant_kbps * 1000
        self.stats = EgressStats()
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

    def public_url(
        self,
        slug: str,
        absolute: str,
        base: str,
        relative_dir: str | None = None,
        cache_tag: str | None = None,
    ) -> str:
        rel = absolute[len(base):] if absolute.startswith(base) else ""
        if rel and safe_relative_path(rel):
            # Segments are CDN-cacheable by URL; tag them with the upstream source
            # so a source switch that reuses a path can't serve the old bytes.
            # The relay itself ignores the query.
            is_media = not rel.lower().endswith(".m3u8")
            suffix = f"?s={cache_tag}" if cache_tag is not None and is_media else ""
            short = rel[len(relative_dir):] if relative_dir is not None else ""
            if short and rel.startswith(relative_dir or "") and ":" not in short:
                # Media playlists are fetched from /<slug>/p/<dir>, so a short
                # relative URI resolves to the same public URL (~40% smaller).
                # (A colon could read as a URI scheme; those stay absolute.)
                return short + suffix
            return f"{self.public_origin}/{slug}/p/{rel}{suffix}"
        # Outside the token directory or carrying a query: never expose it.
        return f"{self.public_origin}/{slug}/x/{self.alias(slug, absolute)}"

    def rewrite_playlist(
        self,
        slug: str,
        body: str,
        playlist_url: str,
        base: str,
        relative_dir: str | None = None,
        cache_tag: str | None = None,
    ) -> str:
        """Point every URI at the relay.

        `relative_dir` is the directory of the playlist's own `/p/` path; pass it
        only for playlists served there (never the master, which players reach
        through the Worker's redirect and must get absolute URLs). `cache_tag`
        (the upstream source) is appended to segment URLs as a CDN cache key.
        """
        out: list[str] = []
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                out.append("")
            elif stripped.startswith("#"):

                def replace(match: re.Match[str]) -> str:
                    absolute = urllib.parse.urljoin(playlist_url, match.group(1))
                    url = self.public_url(
                        slug, absolute, base, relative_dir, cache_tag
                    )
                    return f'URI="{url}"'

                out.append(URI_ATTRIBUTE_RE.sub(replace, stripped))
            else:
                absolute = urllib.parse.urljoin(playlist_url, stripped)
                out.append(
                    self.public_url(slug, absolute, base, relative_dir, cache_tag)
                )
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
        self,
        status: int,
        text: str,
        head: bool,
        content_type: str = "text/plain",
        cors: bool = True,
    ) -> None:
        data = text.encode("utf-8")
        # The list may be split across several header lines.
        accepts = ",".join(self.headers.get_all("Accept-Encoding") or [])
        gzipped = len(data) >= GZIP_MIN_BYTES and accepts_gzip(accepts)
        if gzipped:
            data = gzip.compress(data, compresslevel=6)
        self.send_response(status)
        if cors:
            self._cors()
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if gzipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head:
            self.wfile.write(data)
            self.relay.stats.add(playlists=len(data))

    def _local_peer(self) -> bool:
        """Viewer on this machine or its LAN (no upload used, so never capped).

        A tunnel (Cloudflare adds `Cf-Connecting-Ip`) or any other address counts
        as remote, so a port-forward or public IP can't bypass the cap. (A VPN
        that hands out private addresses counts as home: the owner's choice.)
        """
        if self.headers.get("Cf-Connecting-Ip") or self.headers.get("X-TVPI-Remote") == "1":
            return False
        return self._private_peer()

    def _client(self) -> tuple[str, str]:
        """(anonymous label, player name) for the stats; the address is not kept."""
        # Only the loopback tunnel or proxy sets a trustworthy client address; a LAN
        # client could otherwise forge labels and fill the per-interval table.
        forwarded = ""
        if self.client_address[0] in ("127.0.0.1", "::1"):
            forwarded = self.headers.get("Cf-Connecting-Ip", "").split(",")[0].strip()
        address = forwarded or self.client_address[0]
        label = self.relay.stats.label(address, self._local_peer())
        return label, agent_name(self.headers.get("User-Agent", ""))

    def _private_peer(self) -> bool:
        """The TCP peer is this machine or a private/link-local network."""
        try:
            peer = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        if isinstance(peer, ipaddress.IPv6Address) and peer.ipv4_mapped:
            peer = peer.ipv4_mapped
        return peer.is_loopback or peer.is_private or peer.is_link_local

    def _request_origin(self) -> str:
        """Origin the viewer used, for the few absolute links (M3U, status page)."""
        if self.relay.public_origin:
            return self.relay.public_origin
        host = self.headers.get("Host", "")
        if not HOST_HEADER_RE.fullmatch(host):
            address, port = self.connection.getsockname()[:2]
            host = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        scheme = "http"
        # Only a local proxy (cloudflared) may claim https.
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1") and (
            self.headers.get("X-Forwarded-Proto", "").lower() == "https"
        ):
            scheme = "https"
        return f"{scheme}://{host}"

    def _host_is_address(self) -> bool:
        """Host is an IP literal or localhost (what local viewers type)."""
        host = self.headers.get("Host", "")
        name = host[1:].split("]", 1)[0] if host.startswith("[") else (
            host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        )
        if name.lower() == "localhost":
            return True
        try:
            ipaddress.ip_address(name)
        except ValueError:
            return False
        return True

    def _playlist_m3u(self, head: bool) -> None:
        origin = self._request_origin()
        lines = ["#EXTM3U"]
        for slug, channel in self.relay.channels.items():
            name = CHANNEL_NAMES.get(slug, slug)
            lines.append(
                f'#EXTINF:-1 tvg-id="{channel.channel_id}" tvg-name="{name}" '
                f'tvg-logo="{TVP_LOGO}" group-title="Polska",{name}'
            )
            lines.append(f"{origin}/{slug}.m3u8")
        self._text(200, "\n".join(lines) + "\n", head, "audio/x-mpegurl")

    def _status_page(self, head: bool) -> None:
        origin = self._request_origin()
        esc = html.escape
        rows = "".join(
            f'<li><a href="{esc(origin)}/{slug}.m3u8">'
            f"{esc(CHANNEL_NAMES.get(slug, slug))}</a></li>"
            for slug in self.relay.channels
        )
        links = refresh = ""
        # LAN address and public link: only for this machine's/LAN's own browser,
        # never for tunnel visitors or cross-site scripts (no CORS on this page,
        # none when the browser marks the request as cross-origin, and none for
        # a domain-name Host, which is what a DNS-rebinding page would send).
        if (
            self._local_peer()
            and not self.headers.get("Origin")
            and self._host_is_address()
        ):
            links = "".join(
                f"<p>{esc(label)}: <code>{esc(url)}/playlist.m3u</code></p>"
                for label, url in sorted(list(self.relay.links.items()))
            )
            # The tunnel link appears (or changes) after the page first loads.
            refresh = '<meta http-equiv="refresh" content="15">\n'
        page = f"""<!doctype html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{refresh}<title>TVPI</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:2rem auto;
padding:0 1rem}}code{{background:#8882;padding:.1rem .3rem;border-radius:.2rem;
word-break:break-all}}</style></head><body>
<h1>TVPI</h1>
<p>Playlista z wszystkimi kanałami / all channels:
<code>{esc(origin)}/playlist.m3u</code></p>
{links}
<p>Otwórz w VLC, Kodi lub aplikacji IPTV. / Open in VLC, Kodi or an IPTV app.</p>
<ul>{rows}</ul>
</body></html>
"""
        self._text(200, page, head, "text/html", cors=False)

    def _serve(self, head: bool) -> None:
        self._drop_request_body()
        relay = self.relay
        if not relay.allow_public_peers and not self._private_peer():
            # Self-hosted mode binds every interface: outsiders come through
            # the tunnel (a loopback peer), never straight in.
            self._text(403, "use the public link\n", head)
            return
        raw = self.path
        path_only = raw.split("?", 1)[0]
        if path_only == "/healthz":
            self._text(200, "ok\n", head)
            return
        if path_only == "/playlist.m3u":
            self._playlist_m3u(head)
            return
        if path_only == "/":
            self._status_page(head)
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
            client = self._client()
            print(
                f"[{channel.slug}] master served to {client[0]} {client[1]}",
                file=sys.stderr,
            )
            master = limit_variants(master, relay.max_variant_bandwidth)
            body = relay.rewrite_playlist(channel.slug, master, base, base)
            self._text(200, body, head, PLAYLIST_TYPE)
            relay.stats.master(client, channel.slug)  # only once it was delivered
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
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(raw).query)
            requested_tag = query.get("s", [None])[0]
            self._proxy(channel, current[0], rel, None, head, requested_tag)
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
        requested_tag: str | None = None,
    ) -> None:
        """Fetch `base + rel` (one token refresh on 403/410) or an alias target."""
        relay = self.relay
        # Playlists use their own pool: small, unthrottled and needed to start or
        # downshift, so throttled segments must never starve them.
        path = urllib.parse.urlsplit(rel or target or "").path.lower()
        slots = relay.slots if path.endswith(MEDIA_SUFFIXES) else relay.playlist_slots
        if not slots.acquire(timeout=SLOT_WAIT_SECONDS):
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
                    res = open_upstream(request)
                    # After a followed redirect, relative URIs in a playlist are
                    # relative to where it was actually served from.
                    final = getattr(res, "geturl", lambda: "")()
                    if final and allowed_upstream(final):
                        upstream = final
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
                # From the base this response actually came from (after any retry).
                cache_tag = source_tag(base)
                with res:
                    content_type = res.headers.get("Content-Type", "")
                    if slots is relay.playlist_slots and not is_playlist(
                        upstream, content_type
                    ):
                        # Unlisted suffix turned out to be media: move it to the
                        # segment pool so playlist slots stay free.
                        if not relay.slots.acquire(timeout=SLOT_WAIT_SECONDS):
                            self._text(503, "relay busy\n", head)
                            return
                        relay.playlist_slots.release()
                        slots = relay.slots
                    self._relay_response(
                        channel.slug,
                        base,
                        upstream,
                        res,
                        head,
                        rel,
                        cache_tag,
                        requested_tag == cache_tag,
                    )
                return
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return  # viewer went away
        finally:
            slots.release()

    def _relay_response(
        self,
        slug: str,
        base: str,
        upstream: str,
        res,
        head: bool,
        rel: str | None = None,
        cache_tag: str | None = None,
        tag_matches: bool = False,
    ) -> None:
        """`tag_matches`: the request's `?s=` names the source that sent these bytes."""
        content_type = res.headers.get("Content-Type", "application/octet-stream")
        if is_playlist(upstream, content_type):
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
            relative_dir = rel.rsplit("/", 1)[0] + "/" if rel and "/" in rel else ""
            text = self.relay.rewrite_playlist(
                slug,
                # Nested masters (master -> sub-master -> media) get the ceiling too.
                limit_variants(
                    body.decode("utf-8", errors="replace"),
                    self.relay.max_variant_bandwidth,
                ),
                upstream,
                base,
                relative_dir if rel is not None else None,
                cache_tag,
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
        # Segment paths carry no token and never change content, so a CDN may keep
        # full copies. Partial (206), alias and close-delimited responses stay
        # uncached: without a Content-Length a cut-off body would look complete.
        # So do responses whose `?s=` tag names another source (stale playlist,
        # source switch mid-request): the CDN key must match the bytes.
        cacheable = (
            rel is not None
            and tag_matches
            and res.status == 200
            and bool(length_header and length_header.isdigit())
        )
        self.send_header(
            "Cache-Control", SEGMENT_CACHE_CONTROL if cacheable else "no-store"
        )
        if not length_header:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if head:
            return
        copied = 0
        stats = self.relay.stats
        limiter = self.relay.limiter
        capped = not self._local_peer()  # home viewers use no upload
        client = self._client()
        stats.transfer(+1)
        try:
            while chunk := res.read(CHUNK_BYTES):
                for start in range(0, len(chunk), limiter.piece):
                    piece = chunk[start:start + limiter.piece]
                    if capped:
                        limiter.take(len(piece))
                    # No refund on a failed write: sendall may have sent part of it.
                    self.wfile.write(piece)
                    copied += len(piece)
                    # per write: interval logs stay true
                    stats.add(media=len(piece), client=client, slug=slug)
        except (OSError, http.client.HTTPException):
            self.close_connection = True  # headers already sent; just drop it
            return
        finally:
            stats.transfer(-1)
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


def start_relay(
    host: str,
    port: int,
    public_origin: str | None,
    max_streams: int = 24,
    max_mbps: float = 0,
    max_variant_kbps: int = 0,
    allow_public_peers: bool = True,
) -> tuple[Relay, RelayServer]:
    """Bind the server and start warm-up + stats threads; caller serves it.

    Raises OSError when the port is taken (the bind is exclusive on Windows).
    """
    relay = Relay(
        public_origin,
        max_streams,
        max_mbps=max_mbps,
        max_variant_kbps=max_variant_kbps,
    )
    relay.allow_public_peers = allow_public_peers
    handler = type("BoundRelayHandler", (RelayHandler,), {"relay": relay})
    server = RelayServer((host, port), handler)

    def warm_up() -> None:
        # Resolve every channel up front: the Worker's per-channel probe has only a
        # few seconds, a cold TVP resolution can take longer.
        for channel in relay.channels.values():
            channel.resolve()

    def report() -> None:
        while True:
            time.sleep(STATS_INTERVAL_SECONDS)
            media, playlists, peak, clients = relay.stats.take_all()
            if media or playlists:
                to_mbps = 8 / STATS_INTERVAL_SECONDS / 1_000_000
                print(
                    f"egress {media * to_mbps:.1f} Mb/s media, "
                    f"{playlists * to_mbps:.2f} Mb/s playlists, "
                    f"peak {peak} transfers",
                    file=sys.stderr,
                )
                if summary := client_summary(clients, STATS_INTERVAL_SECONDS):
                    print(summary, file=sys.stderr)

    threading.Thread(target=warm_up, daemon=True).start()
    threading.Thread(target=report, daemon=True).start()
    return relay, server


def main() -> int:
    host = os.environ.get("TVPI_RELAY_HOST", "127.0.0.1")
    port = int(os.environ.get("TVPI_RELAY_PORT", "8787"))
    origin = os.environ.get("TVPI_RELAY_PUBLIC_ORIGIN") or None
    max_streams = int(os.environ.get("TVPI_RELAY_MAX_STREAMS", "24"))
    max_mbps = float(os.environ.get("TVPI_RELAY_MAX_MBPS", "0"))
    max_variant_kbps = int(os.environ.get("TVPI_RELAY_MAX_VARIANT_KBPS", "0"))
    _, server = start_relay(
        host, port, origin, max_streams, max_mbps, max_variant_kbps
    )
    cap = f"{max_mbps:g} Mb/s" if max_mbps > 0 else "uncapped"
    ceiling = f", variants <= {max_variant_kbps} kb/s" if max_variant_kbps else ""
    print(
        f"relay on {host}:{port}, public {origin or '(root-relative)'}, "
        f"max {max_streams} streams, remote egress {cap}{ceiling}",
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
