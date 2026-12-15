"""TVP HLS resolution shared by the residential relay.

Resolves a channel's live HLS URL from TVP's API (from a Polish residential IP),
validates a media segment behind each HLS master and normalizes relative playlist
references. `residential_relay.py` is the only consumer; the old Worker push
(`/push/<slug>`) and its candidate-index cache were removed.
"""
import http.client
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

CHANNELS = {
    "tvp1": "399697",
    "tvp2": "399698",
    "tvpinfo": "399699",
    "tvpsport": "3606260",
    "tvpdokument": "399721",
    "tvpnauka": "399722",
    "tvprozrywka": "399724",
    "tvphistoria": "399703",
    "tvpmuzyka": "2999109",
}

# TVP moves channels to new product ids without notice (TVP Sport, December
# 2026: 399702 -> 3606260, then 503 for days). The live channel list names
# every id, so a channel that stops resolving can be found again by title.
LIVES_URL = "https://vod.tvp.pl/api/products/lives?platform=BROWSER"
LIVE_TITLES = {
    "tvp1": "TVP 1",
    "tvp2": "TVP 2",
    "tvpinfo": "TVP INFO",
    "tvpsport": "TVP SPORT",
    "tvpdokument": "TVP DOKUMENT",
    "tvpnauka": "TVP NAUKA",
    "tvprozrywka": "TVP ROZRYWKA",
    "tvphistoria": "TVP HISTORIA",
    "tvpmuzyka": "TVP MUZYKA I KONCERTY",
}

TVP_API_URL = (
    "https://vod.tvp.pl/api/products/{id}/videos/playlist"
    "?platform=BROWSER&videoType=LIVE"
)

TVP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": "https://vod.tvp.pl/",
    "Accept": "application/json, */*",
}

HLS_ACCEPT = "application/vnd.apple.mpegurl, application/x-mpegURL, */*"
URI_ATTRIBUTE_RE = re.compile(r'URI="([^"]+)"', re.IGNORECASE)
GROUP_ID_RE = re.compile(r'(?:^|,)GROUP-ID="([^"]+)"', re.IGNORECASE)
BANDWIDTH_RE = re.compile(r'(?:^|,)BANDWIDTH=(\d+)', re.IGNORECASE)


def set_attribute(line: str, name: str, value: str) -> str:
    pattern = re.compile(rf"(?i)(?:^|,){re.escape(name)}=[^,]*")
    match = pattern.search(line)
    replacement = f"{name}={value}"
    if match:
        prefix = "," if match.group(0).startswith(",") else ""
        return line[: match.start()] + prefix + replacement + line[match.end() :]
    return line + "," + replacement


def normalize_manifest(url: str, body: str) -> str:
    """Make child URIs absolute and choose one default per audio group."""
    raw_lines = body.splitlines()
    audio_groups: dict[str, list[int]] = {}

    for index, line in enumerate(raw_lines):
        upper = line.upper()
        if not (
            upper.startswith("#EXT-X-MEDIA:")
            and "TYPE=AUDIO" in upper
            and "URI=" in upper
        ):
            continue
        group_match = GROUP_ID_RE.search(line)
        group = group_match.group(1) if group_match else f"__ungrouped_{index}"
        audio_groups.setdefault(group, []).append(index)

    preferred_audio: set[int] = set()
    for indexes in audio_groups.values():
        preferred = next(
            (
                index
                for index in indexes
                if 'LANGUAGE="POL"' in raw_lines[index].upper()
                or 'LANGUAGE="PL"' in raw_lines[index].upper()
                or "POLSK" in raw_lines[index].upper()
            ),
            None,
        )
        if preferred is None:
            preferred = next(
                (
                    index
                    for index in indexes
                    if "DEFAULT=YES" in raw_lines[index].upper()
                ),
                indexes[0],
            )
        preferred_audio.add(preferred)

    audio_indexes = {index for indexes in audio_groups.values() for index in indexes}
    normalized: list[str] = []
    for index, line in enumerate(raw_lines):
        stripped = line.strip()
        if not stripped:
            normalized.append("")
            continue

        if stripped.startswith("#"):

            def replace_uri(match: re.Match[str]) -> str:
                return f'URI="{urllib.parse.urljoin(url, match.group(1))}"'

            rewritten = URI_ATTRIBUTE_RE.sub(replace_uri, stripped)
            if index in audio_indexes:
                rewritten = set_attribute(
                    rewritten,
                    "DEFAULT",
                    "YES" if index in preferred_audio else "NO",
                )
                rewritten = set_attribute(rewritten, "AUTOSELECT", "YES")
            normalized.append(rewritten)
        else:
            normalized.append(urllib.parse.urljoin(url, stripped))

    return "\n".join(normalized) + "\n"


def default_audio_urls(base_url: str, body: str) -> list[str]:
    urls: list[str] = []
    for line in body.splitlines():
        upper = line.upper()
        if not (
            upper.startswith("#EXT-X-MEDIA:")
            and "TYPE=AUDIO" in upper
            and "DEFAULT=YES" in upper
        ):
            continue
        match = URI_ATTRIBUTE_RE.search(line)
        if match:
            urls.append(urllib.parse.urljoin(base_url, match.group(1)))
    return urls


def fetch_manifest(url: str) -> tuple[str, str] | None:
    headers = {**TVP_HEADERS, "Accept": HLS_ACCEPT}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as res:
            return res.geturl(), res.read().decode("utf-8", errors="replace")
    except (
        urllib.error.URLError,
        TimeoutError,
        http.client.IncompleteRead,
    ) as exc:
        print(f"manifest rejected: {exc}", file=sys.stderr)
        return None


def variant_urls(base_url: str, raw_lines: list[str]) -> list[str]:
    variants: list[tuple[int, str]] = []
    pending_bandwidth: int | None = None

    for line in raw_lines:
        upper = line.upper()
        if upper.startswith("#EXT-X-STREAM-INF:"):
            match = BANDWIDTH_RE.search(line)
            pending_bandwidth = int(match.group(1)) if match else 0
            continue
        if pending_bandwidth is None or not line or line.startswith("#"):
            continue
        variants.append((pending_bandwidth, urllib.parse.urljoin(base_url, line)))
        pending_bandwidth = None

    variants.sort(reverse=True)
    return [url for _, url in variants]


def first_segment_url(base_url: str, raw_lines: list[str]) -> str | None:
    for line in raw_lines:
        if line and not line.startswith("#"):
            return urllib.parse.urljoin(base_url, line)
    return None


def init_segment_url(base_url: str, raw_lines: list[str]) -> str | None:
    for line in raw_lines:
        if not line.upper().startswith("#EXT-X-MAP:"):
            continue
        match = URI_ATTRIBUTE_RE.search(line)
        if match:
            return urllib.parse.urljoin(base_url, match.group(1))
    return None


def probe_resource(url: str) -> bool:
    headers = {**TVP_HEADERS, "Accept": "*/*", "Range": "bytes=0-0"}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as res:
            return bool(res.read(1))
    except (
        urllib.error.URLError,
        TimeoutError,
        http.client.IncompleteRead,
    ) as exc:
        print(f"media probe rejected: {exc}", file=sys.stderr)
        return False


def probe_playlist(url: str, body: str | None = None, depth: int = 0) -> bool:
    final_url = url
    if body is None:
        fetched = fetch_manifest(url)
        if not fetched:
            return False
        final_url, body = fetched

    if not body.lstrip().startswith("#EXTM3U"):
        print("manifest rejected: response is not HLS", file=sys.stderr)
        return False

    raw_lines = [line.strip() for line in body.splitlines()]
    variants = variant_urls(final_url, raw_lines)
    if variants:
        if depth >= 2:
            print("manifest rejected: nested master is too deep", file=sys.stderr)
            return False
        for variant in variants:
            if probe_playlist(variant, depth=depth + 1):
                return True
        print("manifest rejected: no variant reaches a media segment", file=sys.stderr)
        return False

    segment = first_segment_url(final_url, raw_lines)
    if not segment:
        print("manifest rejected: media playlist has no segment", file=sys.stderr)
        return False

    init_segment = init_segment_url(final_url, raw_lines)
    if init_segment and not probe_resource(init_segment):
        return False
    return probe_resource(segment)


def inspect_manifest(url: str) -> tuple[int, str, str] | None:
    fetched = fetch_manifest(url)
    if not fetched:
        return None
    final_url, body = fetched

    if not body.lstrip().startswith("#EXTM3U"):
        print("manifest rejected: response is not HLS", file=sys.stderr)
        return None

    raw_lines = [line.strip() for line in body.splitlines()]
    lines = [line.upper() for line in raw_lines]
    stream_lines = [line for line in lines if line.startswith("#EXT-X-STREAM-INF")]
    media_lines = [line for line in lines if line.startswith("#EXT-X-MEDIA")]
    uri_lines = [line for line in raw_lines if line and not line.startswith("#")]
    segments = sum(line.startswith("#EXTINF:") for line in lines)
    if not uri_lines or (not stream_lines and segments == 0):
        print("manifest rejected: no playable entries", file=sys.stderr)
        return None

    if not probe_playlist(final_url, body):
        return None

    normalized = normalize_manifest(final_url, body)
    for audio_url in default_audio_urls(final_url, normalized):
        if not probe_playlist(audio_url):
            print("manifest rejected: default audio is not playable", file=sys.stderr)
            return None

    audio_codecs = ("MP4A", "AAC", "AC-3", "EC-3")
    muxed_audio = any(
        any(codec in line for codec in audio_codecs) and "AUDIO=" not in line
        for line in stream_lines
    )
    separate_audio = any(
        "TYPE=AUDIO" in line and "URI=" in line for line in media_lines
    )
    default_audio = any(
        "TYPE=AUDIO" in line and "DEFAULT=YES" in line for line in media_lines
    )
    variants = len(stream_lines)

    if muxed_audio:
        score, label = 400, "declared muxed audio"
    elif separate_audio and default_audio:
        score, label = 300, "default alternate audio"
    elif separate_audio:
        score, label = 250, "alternate audio normalized"
    else:
        score, label = 100, "audio unknown"

    return score + variants + min(segments, 20), f"{label}; media verified", normalized


def source_candidates(sources: list[object]) -> list[tuple[int, str]]:
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()
    for index, source in enumerate(sources, start=1):
        url = source.get("src") if isinstance(source, dict) else None
        if not isinstance(url, str) or not url.startswith("https://") or url in seen:
            continue
        seen.add(url)
        candidates.append((index, url))
    return candidates


def _title_key(title: object) -> str:
    return " ".join(str(title).upper().split())


def parse_live_ids(items: object) -> dict[str, str]:
    """slug -> product id for every channel the live list names exactly."""
    by_title: dict[str, str] = {}
    if not isinstance(items, list):
        return {}
    for item in items:
        if isinstance(item, dict) and item.get("id") is not None and item.get("title"):
            by_title.setdefault(_title_key(item["title"]), str(item["id"]))
    return {
        slug: by_title[_title_key(title)]
        for slug, title in LIVE_TITLES.items()
        if _title_key(title) in by_title
    }


def fetch_live_ids() -> dict[str, str]:
    """Current ids from TVP's live list; {} when it cannot be read."""
    req = urllib.request.Request(LIVES_URL, headers=TVP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return parse_live_ids(json.load(res).get("items"))
    except (
        urllib.error.URLError,
        TimeoutError,
        http.client.HTTPException,
        json.JSONDecodeError,
        AttributeError,
    ) as exc:
        print(f"live list failed: {exc}", file=sys.stderr)
        return {}


class LiveIds:
    """slug -> id from the live list, shared by all channels and cached.

    One fetch serves every channel that fails at once (a TVP outage must not
    become nine list requests); a failed fetch is retried sooner than a good one.
    """

    def __init__(
        self,
        fetch: Callable[[], dict[str, str]] = fetch_live_ids,
        ttl: float = 600.0,
        retry: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._ttl = ttl
        self._retry = retry
        self._clock = clock
        self._lock = threading.Lock()
        self._ids: dict[str, str] = {}
        self._expires = float("-inf")

    def get(self, slug: str) -> str | None:
        with self._lock:
            now = self._clock()
            if now >= self._expires:
                self._ids = self._fetch()
                self._expires = now + (self._ttl if self._ids else self._retry)
            return self._ids.get(slug)


def fetch_hls(
    channel_id: str, preferred_index: int | None
) -> tuple[str, str, int] | None:
    req = urllib.request.Request(TVP_API_URL.format(id=channel_id), headers=TVP_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.load(res)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[{channel_id}] fetch failed: {exc}", file=sys.stderr)
        return None

    try:
        sources = data["sources"]["HLS"]
        if not isinstance(sources, list):
            raise TypeError("HLS sources are not a list")
    except (KeyError, TypeError):
        print(f"[{channel_id}] unexpected response shape: {data}", file=sys.stderr)
        return None

    available = source_candidates(sources)
    preferred = next((item for item in available if item[0] == preferred_index), None)
    if preferred:
        index, url = preferred
        inspected = inspect_manifest(url)
        if inspected:
            _, label, manifest = inspected
            print(f"[{channel_id}] reused HLS {index}/{len(sources)} ({label})")
            return url, manifest, index
        print(f"[{channel_id}] cached HLS {index} failed; rescanning", file=sys.stderr)

    inspected_candidates: list[tuple[int, str, str, str, int]] = []
    for index, url in available:
        if preferred and index == preferred[0]:
            continue
        inspected = inspect_manifest(url)
        if inspected:
            score, label, manifest = inspected
            inspected_candidates.append((score, url, label, manifest, index))

    if not inspected_candidates:
        print(f"[{channel_id}] no playable HLS manifest", file=sys.stderr)
        return None

    _, url, label, manifest, index = max(inspected_candidates)
    print(f"[{channel_id}] selected HLS {index}/{len(sources)} ({label})")
    return url, manifest, index
