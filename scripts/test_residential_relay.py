"""Offline tests for residential_relay.

Run: python -m unittest scripts/test_residential_relay.py
"""
from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import os
import sys
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import residential_relay as rr  # noqa: E402
import tvp_hls  # noqa: E402

ORIGIN = "https://relay.example"
BASE_A = "https://cdn-a.tvp.pl/token/video/live/1/20261207/2/TOKEN_A/"
BASE_B = "https://cdn-b.tvp.pl/token/video/live/1/20261207/2/TOKEN_B/"

MASTER_A = (
    "#EXTM3U\n"
    f'#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",URI="{BASE_A}audio-1.m3u8"\n'
    "#EXT-X-STREAM-INF:BANDWIDTH=3700000\n"
    f"{BASE_A}video-2.m3u8\n"
)
MEDIA = (
    "#EXTM3U\n"
    '#EXT-X-MAP:URI="segments/1/video-2/init.mp4"\n'
    "#EXTINF:4.000,\n"
    "segments/1/video-2/seg_1.m4s\n"
    "#EXTINF:4.000,\n"
    "https://elsewhere.tvp.pl/ad/seg.m4s\n"
    "#EXTINF:4.000,\n"
    "segments/1/video-2/seg_2.m4s?sig=SECRET\n"
)


def master_for(base: str) -> str:
    return MASTER_A.replace(BASE_A, base)


class FakeResolver:
    def __init__(self, bases: list[str | None]) -> None:
        self.bases = bases
        self.calls: list[int | None] = []

    def __call__(self, _channel_id: str, preferred: int | None):
        self.calls.append(preferred)
        base = self.bases[min(len(self.calls) - 1, len(self.bases) - 1)]
        if base is None:
            return None
        return base + "master.m3u8", master_for(base), 3


def resolved(channel: rr.Channel, stale_base: str | None = None) -> tuple[str, str]:
    current = channel.resolve(stale_base=stale_base)
    assert current is not None
    return current


def make_relay(
    bases: list[str | None], max_streams: int = 4
) -> tuple[rr.Relay, FakeResolver]:
    resolver = FakeResolver(bases)
    channel = rr.Channel("tvpinfo", "399699", resolver=resolver)
    relay = rr.Relay(ORIGIN, max_streams=max_streams, channels={"tvpinfo": channel})
    return relay, resolver


class PathRules(unittest.TestCase):
    def test_allowed_upstream(self) -> None:
        self.assertTrue(rr.allowed_upstream("https://tvp.pl/x"))
        self.assertTrue(rr.allowed_upstream("https://sdt-epix7-54.tvp.pl/a.m3u8"))
        self.assertFalse(rr.allowed_upstream("http://sdt.tvp.pl/a.m3u8"))
        self.assertFalse(rr.allowed_upstream("https://eviltvp.pl/a"))
        self.assertFalse(rr.allowed_upstream("https://tvp.pl.evil.com/a"))
        self.assertFalse(rr.allowed_upstream("https://127.0.0.1/a"))
        # TVP Sport streams from the Emitel CDN; only that subtree is allowed
        self.assertTrue(rr.allowed_upstream("https://edge08.cdn.emitel.pl/bpk-tv/a.m3u8"))
        self.assertTrue(rr.allowed_upstream("https://rr.cdn.emitel.pl/bpk-tv/a.m3u8"))
        self.assertFalse(rr.allowed_upstream("https://emitel.pl/a"))
        self.assertFalse(rr.allowed_upstream("https://www.emitel.pl/a"))
        self.assertFalse(rr.allowed_upstream("https://cdn.emitel.pl.evil.com/a"))
        self.assertFalse(rr.allowed_upstream("http://rr.cdn.emitel.pl/a"))

    def test_safe_relative_path(self) -> None:
        self.assertTrue(rr.safe_relative_path("segments/1/video-2/seg_1.m4s"))
        for bad in (
            "",
            "/etc/passwd",
            "../x",
            "a/../../x",
            "a/%2e%2e/x",
            "a//b",
            "https://evil.com/x",
            "a\\b",
            "a/%5Cb",
            "video-2.m3u8?sig=x",
        ):
            self.assertFalse(rr.safe_relative_path(bad), bad)

    def test_manifest_base(self) -> None:
        self.assertEqual(rr.manifest_base(MASTER_A), BASE_A)

    def test_opener_does_not_follow_redirects(self) -> None:
        followed: list[str] = []

        class Redirector(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/target":
                    followed.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/target")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                del format, args

        server = ThreadingHTTPServer(("127.0.0.1", 0), cast(Any, Redirector))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_address[1]}/start"
        with self.assertRaises(urllib.error.HTTPError) as raised:
            rr.OPENER.open(url, timeout=5)
        raised.exception.close()
        self.assertEqual(raised.exception.code, 302)
        self.assertEqual(followed, [])


class Server(unittest.TestCase):
    def test_second_relay_cannot_share_the_port(self) -> None:
        first = rr.RelayServer(("127.0.0.1", 0), cast(Any, rr.RelayHandler))
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            rr.RelayServer(first.server_address, cast(Any, rr.RelayHandler))

    @unittest.skipUnless(sys.platform == "win32", "Windows port sharing")
    def test_reuseaddr_listener_cannot_take_a_running_relays_port(self) -> None:
        first = rr.RelayServer(("127.0.0.1", 0), cast(Any, rr.RelayHandler))
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            # What an older relay build (plain HTTPServer) would do.
            ThreadingHTTPServer(first.server_address, cast(Any, rr.RelayHandler))


class Egress(unittest.TestCase):
    def test_limiter_paces_to_rate(self) -> None:
        limiter = rr.EgressLimiter(200_000, burst_seconds=0.1)  # 200 kB/s, 20 kB burst
        start = time.monotonic()
        for _ in range(4):
            limiter.take(rr.CHUNK_BYTES)
        elapsed = time.monotonic() - start
        # 256 kB minus the 64 kB minimum burst at 200 kB/s.
        expected = (4 * rr.CHUNK_BYTES - rr.CHUNK_BYTES) / 200_000
        self.assertGreater(elapsed, expected * 0.8)
        self.assertLess(elapsed, expected * 1.5 + 0.2)

    def test_limiter_shares_rate_between_threads(self) -> None:
        limiter = rr.EgressLimiter(400_000, burst_seconds=0.1)
        start = time.monotonic()

        def send() -> None:
            for _ in range(5):
                limiter.take(40_000)

        threads = [threading.Thread(target=send) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        elapsed = time.monotonic() - start
        expected = (4 * 5 * 40_000 - rr.CHUNK_BYTES) / 400_000
        self.assertGreater(elapsed, expected * 0.8)

    def test_low_cap_uses_small_pieces(self) -> None:
        limiter = rr.EgressLimiter(12_500)  # 0.1 Mb/s
        self.assertLessEqual(limiter.piece, 12_500 / 4 + 1)
        self.assertLessEqual(limiter.capacity, 12_500)

    def test_accepts_gzip(self) -> None:
        self.assertTrue(rr.accepts_gzip("gzip, deflate, br"))
        self.assertTrue(rr.accepts_gzip("br;q=1.0, gzip;q=0.5"))
        self.assertTrue(rr.accepts_gzip("*"))
        self.assertFalse(rr.accepts_gzip("gzip;q=0, identity;q=1"))
        self.assertFalse(rr.accepts_gzip("*;q=0"))
        self.assertFalse(rr.accepts_gzip("identity"))
        self.assertFalse(rr.accepts_gzip(""))

    def test_bandwidth_ignores_quoted_values(self) -> None:
        tag = '#EXT-X-STREAM-INF:NAME="x,BANDWIDTH=1",BANDWIDTH=6000000'
        self.assertEqual(rr.bandwidth_of(tag), 6_000_000)

    def test_unlimited_never_sleeps(self) -> None:
        limiter = rr.EgressLimiter(0)
        start = time.monotonic()
        for _ in range(1000):
            limiter.take(rr.CHUNK_BYTES)
        self.assertLess(time.monotonic() - start, 0.5)

    def test_limit_variants(self) -> None:
        master = (
            "#EXTM3U\n"
            "#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080\nhd.m3u8\n"
            "#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\nmid.m3u8\n"
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",URI="audio.m3u8"\n'
            '#EXT-X-I-FRAME-STREAM-INF:BANDWIDTH=900000,URI="hd-iframe.m3u8"\n'
            '#EXT-X-I-FRAME-STREAM-INF:BANDWIDTH=90000,URI="low-iframe.m3u8"\n'
            "#EXT-X-STREAM-INF:BANDWIDTH=800000\nlow.m3u8\n"
        )
        capped = rr.limit_variants(master, 3_500_000)
        self.assertNotIn("hd.m3u8", capped)
        self.assertNotIn("6000000", capped)
        self.assertIn("mid.m3u8", capped)
        self.assertIn("low.m3u8", capped)
        self.assertIn("audio.m3u8", capped)
        self.assertEqual(rr.limit_variants(master, 0), master)
        lowest_only = rr.limit_variants(master, 100)  # never empties the master
        self.assertIn("low.m3u8", lowest_only)
        self.assertNotIn("mid.m3u8", lowest_only)
        self.assertNotIn("hd-iframe", lowest_only)  # I-frame entries capped too
        self.assertIn("low-iframe", lowest_only)


class ClientStats(unittest.TestCase):
    @staticmethod
    def salted(salt: bytes) -> rr.EgressStats:
        stats = rr.EgressStats()
        stats._salt = salt  # fixed, so the expected labels are deterministic
        return stats

    def test_label_is_a_salted_hash_of_the_address(self) -> None:
        stats = self.salted(b"s" * 16)
        label = stats.label("203.0.113.7", local=False)
        expected = hashlib.sha256(b"s" * 16 + b"203.0.113.7").hexdigest()[:4]
        self.assertEqual(label, expected)
        self.assertEqual(label, stats.label("203.0.113.7", local=False))
        self.assertEqual(stats.label("192.168.1.5", local=True)[:4], "lan-")
        # The tables hold labels only: the address is nowhere in the state.
        stats.master((label, "VLC"), "tvp2")
        self.assertNotIn("203.0.113.7", repr(vars(stats)))
        self.assertNotIn("203.0.113.7", repr(vars(stats.take_clients()[label])))

    def test_label_changes_with_the_salt(self) -> None:
        first, second = self.salted(b"a" * 16), self.salted(b"b" * 16)
        self.assertNotEqual(
            first.label("198.51.100.1", local=False),
            second.label("198.51.100.1", local=False),
        )

    def test_a_forged_forwarded_address_is_ignored_off_loopback(self) -> None:
        stats = self.salted(b"s" * 16)
        relay = types.SimpleNamespace(stats=stats)

        def client(peer: str) -> tuple[str, str]:
            handler = types.SimpleNamespace(
                headers={"Cf-Connecting-Ip": "203.0.113.7", "User-Agent": "VLC/3"},
                client_address=(peer, 5000),
                relay=relay,
                _local_peer=lambda: False,
            )
            return rr.RelayHandler._client(cast(Any, handler))

        self.assertEqual(client("127.0.0.1")[0], stats.label("203.0.113.7", False))
        self.assertEqual(client("::1")[0], stats.label("203.0.113.7", False))
        self.assertEqual(client("192.168.1.9")[0], stats.label("192.168.1.9", False))

    def test_take_all_hands_out_both_views_at_once(self) -> None:
        stats = rr.EgressStats()
        stats.master(("aaaa", "VLC"), "tvp2")
        stats.add(media=10, playlists=2, client=("aaaa", "VLC"), slug="tvp2")
        media, playlists, peak, clients = stats.take_all()
        self.assertEqual((media, playlists, peak), (10, 2, 0))
        self.assertEqual(clients["aaaa"].media, {"tvp2": 10})
        self.assertEqual(stats.take_all(), (0, 0, 0, {}))

    def test_agent_name_keeps_only_a_safe_product_token(self) -> None:
        self.assertEqual(rr.agent_name("VLC/3.0.20 LibVLC/3.0.20"), "VLC")
        self.assertEqual(rr.agent_name("Mozilla/5.0 (Windows NT 10.0)"), "Mozilla")
        self.assertEqual(rr.agent_name("Lavf/60.16.100"), "Lavf")
        self.assertEqual(rr.agent_name(""), "?")
        self.assertEqual(rr.agent_name("<script>x/1"), "scriptx")
        self.assertEqual(len(rr.agent_name("A" * 200)), 20)

    def test_summary_separates_viewers_from_probing(self) -> None:
        stats = rr.EgressStats()
        viewer, prober = ("aaaa", "VLC"), ("bbbb", "Jellyfin")
        stats.master(viewer, "tvp2")
        stats.add(media=7_500_000, client=viewer, slug="tvp2")  # 1 Mb/s over 60 s
        for slug in ("tvp1", "tvpinfo", "tvp1"):
            stats.master(prober, slug)
        line = rr.client_summary(stats.take_clients(), 60)
        self.assertEqual(
            line, "clients 2: aaaa VLC tvp2 1.0 Mb/s; bbbb Jellyfin probing tvp1,tvpinfo"
        )
        self.assertEqual(rr.client_summary(stats.take_clients(), 60), "")  # taken: empty

    def test_a_later_request_names_the_player(self) -> None:
        stats = rr.EgressStats()
        stats.master(("aaaa", "?"), "tvp2")  # e.g. via a proxy that drops the User-Agent
        stats.add(media=1, client=("aaaa", "VLC"), slug="tvp2")
        stats.master(("aaaa", "Other"), "tvp2")  # a known name is not replaced
        self.assertEqual(stats.take_clients()["aaaa"].agent, "VLC")

    def test_clients_are_bounded(self) -> None:
        stats = rr.EgressStats()
        for n in range(rr.MAX_CLIENTS + 20):
            stats.master((f"{n:04x}", "x"), "tvp1")
        self.assertEqual(len(stats.take_clients()), rr.MAX_CLIENTS)


class Rewrite(unittest.TestCase):
    def test_nested_media_playlist_uris_are_relative_to_its_directory(self) -> None:
        relay, _ = make_relay([BASE_A])
        body = (
            "#EXTM3U\n"
            "seg/1.m4s\n"
            "../other/2.m4s\n"
            "seg/a:3.m4s\n"
        )
        out = relay.rewrite_playlist(
            "tvpinfo", body, BASE_A + "v/index.m3u8", BASE_A, "v/"
        )
        self.assertIn("\nseg/1.m4s\n", out)
        self.assertIn(f"{ORIGIN}/tvpinfo/p/other/2.m4s", out)  # outside v/: absolute
        self.assertIn(f"{ORIGIN}/tvpinfo/p/v/seg/a:3.m4s", out)  # colon: absolute

    def test_master_has_no_tokens_and_absolute_urls(self) -> None:
        relay, _ = make_relay([BASE_A])
        base, master = resolved(relay.channels["tvpinfo"])
        out = relay.rewrite_playlist("tvpinfo", master, base, base)
        self.assertNotIn("TOKEN", out)
        self.assertNotIn("tvp.pl", out)
        self.assertIn(f'URI="{ORIGIN}/tvpinfo/p/audio-1.m3u8"', out)
        self.assertIn(f"{ORIGIN}/tvpinfo/p/video-2.m3u8", out)

    def test_media_relative_foreign_and_query_uris(self) -> None:
        relay, _ = make_relay([BASE_A])
        out = relay.rewrite_playlist("tvpinfo", MEDIA, BASE_A + "video-2.m3u8", BASE_A)
        self.assertIn(f'URI="{ORIGIN}/tvpinfo/p/segments/1/video-2/init.mp4"', out)
        self.assertIn(f"{ORIGIN}/tvpinfo/p/segments/1/video-2/seg_1.m4s", out)
        self.assertNotIn("elsewhere", out)
        self.assertNotIn("SECRET", out)
        keys = [line.rsplit("/", 1)[1] for line in out.splitlines() if "/x/" in line]
        self.assertEqual(len(keys), 2)
        foreign = "https://elsewhere.tvp.pl/ad/seg.m4s"
        self.assertEqual(relay.lookup_alias("tvpinfo", keys[0]), foreign)
        self.assertIsNone(relay.lookup_alias("tvp1", keys[0]))

    def test_public_urls_survive_token_rotation(self) -> None:
        relay, resolver = make_relay([BASE_A, BASE_B])
        channel = relay.channels["tvpinfo"]
        base_a, master_a = resolved(channel)
        base_b, master_b = resolved(channel, stale_base=base_a)
        self.assertNotEqual(base_a, base_b)
        self.assertEqual(
            relay.rewrite_playlist("tvpinfo", master_a, base_a, base_a),
            relay.rewrite_playlist("tvpinfo", master_b, base_b, base_b),
        )
        self.assertEqual(resolver.calls, [None, 3])  # source index stays sticky

    def test_expired_cache_refreshes_in_background(self) -> None:
        relay, resolver = make_relay([BASE_A, BASE_B])
        channel = relay.channels["tvpinfo"]
        resolved(channel)
        channel.resolved_at -= rr.RESOLVE_TTL_SECONDS + 1
        self.assertEqual(resolved(channel)[0], BASE_A)  # served without waiting
        for _ in range(100):
            if channel.base == BASE_B:
                break
            time.sleep(0.01)
        self.assertEqual(resolved(channel)[0], BASE_B)
        self.assertEqual(len(resolver.calls), 2)

    def test_resolver_exception_is_a_failed_resolve(self) -> None:
        def broken(_channel_id: str, _preferred: int | None):
            raise ConnectionResetError("cut off")

        channel = rr.Channel("tvpinfo", "399699", resolver=broken)
        self.assertIsNone(channel.resolve())

    def test_bare_media_playlist_source_is_refused(self) -> None:
        def media_only(_channel_id: str, _preferred: int | None):
            return BASE_A + "video-2.m3u8", MEDIA, 1

        channel = rr.Channel("tvpinfo", "399699", resolver=media_only)
        self.assertIsNone(channel.resolve())

    def test_repeated_stale_report_refreshes_once(self) -> None:
        relay, resolver = make_relay([BASE_A, BASE_B, "https://cdn-c.tvp.pl/x/"])
        channel = relay.channels["tvpinfo"]
        base_a, _ = resolved(channel)
        resolved(channel, stale_base=base_a)
        base, _ = resolved(channel, stale_base=base_a)  # already replaced
        self.assertEqual(base, BASE_B)
        self.assertEqual(len(resolver.calls), 2)


LIVE_LIST = [
    {"id": 399697, "title": "TVP 1"},
    {"id": 3606260, "title": "TVP  sport "},
    {"id": 399725, "title": "TVP HISTORIA 2"},
    {"id": 399703, "title": "TVP HISTORIA"},
    {"id": 5, "title": "Not ours"},
    {"title": "no id"},
    "junk",
]


class LiveIdTests(unittest.TestCase):
    def test_parse_matches_titles_exactly(self) -> None:
        ids = tvp_hls.parse_live_ids(LIVE_LIST)
        self.assertEqual(ids["tvp1"], "399697")
        self.assertEqual(ids["tvpsport"], "3606260")  # case and spacing ignored
        self.assertEqual(ids["tvphistoria"], "399703")  # not "TVP HISTORIA 2"
        self.assertNotIn("tvpinfo", ids)
        self.assertEqual(tvp_hls.parse_live_ids({"items": []}), {})

    def test_read_failures_mean_no_ids(self) -> None:
        for outcome in (
            ConnectionResetError("reset"),
            contextlib.nullcontext(io.BytesIO(b"\xff\xfe not json")),
            contextlib.nullcontext(io.BytesIO(b"[]")),  # JSON of the wrong shape
        ):
            with mock.patch.object(
                tvp_hls.urllib.request, "urlopen", side_effect=[outcome]
            ):
                self.assertEqual(tvp_hls.fetch_live_ids(), {})

    def test_live_ids_cache_and_retry(self) -> None:
        now = [0.0]
        calls: list[int] = []
        answers = [{}, {"tvpsport": "NEW"}]

        def fetch() -> dict[str, str]:
            calls.append(1)
            return answers[min(len(calls) - 1, len(answers) - 1)]

        live = tvp_hls.LiveIds(fetch, ttl=600, retry=60, clock=lambda: now[0])
        self.assertIsNone(live.get("tvpsport"))
        self.assertIsNone(live.get("tvpsport"))  # failed fetch is not repeated at once
        self.assertEqual(len(calls), 1)
        now[0] = 61.0  # failures are retried after `retry`
        self.assertEqual(live.get("tvpsport"), "NEW")
        now[0] = 500.0  # a good answer is kept for `ttl`
        self.assertEqual(live.get("tvpsport"), "NEW")
        self.assertEqual(len(calls), 2)
        now[0] = 700.0
        live.get("tvpsport")
        self.assertEqual(len(calls), 3)


class ChannelIdLookup(unittest.TestCase):
    @staticmethod
    def resolver_for(good: str, calls: list[str]):
        def resolve(channel_id: str, _preferred: int | None):
            calls.append(channel_id)
            if channel_id != good:
                return None
            return BASE_B + "master.m3u8", master_for(BASE_B), 1

        return resolve

    def test_moved_channel_is_found_by_title(self) -> None:
        calls: list[str] = []
        lookups: list[str] = []

        def lookup(slug: str) -> str | None:
            lookups.append(slug)
            return "NEW"

        channel = rr.Channel(
            "tvpsport",
            "OLD",
            resolver=self.resolver_for("NEW", calls),
            id_lookup=lookup,
        )
        self.assertEqual(resolved(channel)[0], BASE_B)
        self.assertEqual(calls, ["OLD", "NEW"])
        self.assertEqual(channel.channel_id, "NEW")
        self.assertEqual(lookups, ["tvpsport"])
        # from now on it resolves directly with the new id
        resolved(channel, stale_base=BASE_B)
        self.assertEqual(calls[2:], ["NEW"])

    def test_no_lookup_while_the_id_works(self) -> None:
        lookups: list[str] = []

        def lookup(slug: str) -> str | None:
            lookups.append(slug)
            return "OTHER"

        channel = rr.Channel(
            "tvpsport",
            "OK",
            resolver=self.resolver_for("OK", []),
            id_lookup=lookup,
        )
        resolved(channel)
        self.assertEqual(lookups, [])
        self.assertEqual(channel.channel_id, "OK")

    def test_new_id_is_kept_only_if_it_resolves(self) -> None:
        calls: list[str] = []
        channel = rr.Channel(
            "tvpsport",
            "OLD",
            resolver=self.resolver_for("NOPE", calls),
            id_lookup=lambda _slug: "NEW",
        )
        self.assertIsNone(channel.resolve())
        self.assertEqual(calls, ["OLD", "NEW"])
        self.assertEqual(channel.channel_id, "OLD")

    def test_failing_lookup_does_not_break_resolve(self) -> None:
        def broken(_slug: str) -> str | None:
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")

        channel = rr.Channel(
            "tvpsport",
            "OLD",
            resolver=self.resolver_for("NOPE", []),
            id_lookup=broken,
        )
        self.assertIsNone(channel.resolve())
        self.assertEqual(channel.channel_id, "OLD")

    def test_new_id_with_an_unusable_manifest_is_not_kept(self) -> None:
        def resolve(channel_id: str, _preferred: int | None):
            if channel_id == "NEW":  # parses, but a bare media playlist is refused
                return BASE_B + "media.m3u8", MEDIA, 1
            return None

        channel = rr.Channel(
            "tvpsport", "OLD", resolver=resolve, id_lookup=lambda _slug: "NEW"
        )
        self.assertIsNone(channel.resolve())
        self.assertEqual(channel.channel_id, "OLD")

    def test_same_id_from_the_list_is_not_retried(self) -> None:
        calls: list[str] = []
        channel = rr.Channel(
            "tvpsport",
            "OLD",
            resolver=self.resolver_for("NOPE", calls),
            id_lookup=lambda _slug: "OLD",
        )
        self.assertIsNone(channel.resolve())
        self.assertEqual(calls, ["OLD"])


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, content_type: str, status: int = 200) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body))
        self.url = ""

    def geturl(self) -> str:
        return self.url


class FakeOpener:
    """403 for any URL containing a token in `forbidden`, real bodies otherwise."""

    def __init__(self, forbidden: tuple[str, ...] = ("TOKEN_A",)) -> None:
        self.forbidden = forbidden
        self.urls: list[str] = []

    def open(self, request: urllib.request.Request, timeout: float = 0):
        del timeout
        url = request.full_url
        self.urls.append(url)
        if any(token in url for token in self.forbidden):
            raise urllib.error.HTTPError(url, 403, "Forbidden", Message(), None)
        if url.endswith(".m3u8"):
            response = FakeResponse(MEDIA.encode(), "application/vnd.apple.mpegurl")
        else:
            response = FakeResponse(b"\x00\x01segment", "video/mp4")
        response.url = url
        return response


class RedirectingOpener(FakeOpener):
    """Answers URLs containing `jitt` with a redirect to `target(url)`."""

    def __init__(self, target: Callable[[str], str], status: int = 307) -> None:
        super().__init__(forbidden=())
        self.target = target
        self.status = status

    def open(self, request: urllib.request.Request, timeout: float = 0):
        if "jitt" in request.full_url:
            self.urls.append(request.full_url)
            headers = Message()
            headers["Location"] = self.target(request.full_url)
            raise urllib.error.HTTPError(
                request.full_url, self.status, "Redirect", headers, None
            )
        return super().open(request, timeout)


class RelayServerCase(unittest.TestCase):
    """Shared relay server fixture; no tests of its own."""

    bases: list[str | None] = [BASE_A, BASE_B]
    forbidden: tuple[str, ...] = ("TOKEN_A",)

    def setUp(self) -> None:
        self.relay, self.resolver = make_relay(self.bases, max_streams=2)
        self.opener = FakeOpener(self.forbidden)
        patcher = mock.patch.object(rr, "OPENER", self.opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        handler = type("H", (rr.RelayHandler,), {"relay": self.relay})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), cast(Any, handler))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(
        self, path: str, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        request = urllib.request.Request(url, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, dict(exc.headers), exc.read()


class Redirects(RelayServerCase):
    bases = [BASE_B]
    forbidden = ()

    def use(self, target: Callable[[str], str]) -> RedirectingOpener:
        opener = RedirectingOpener(target)
        patcher = mock.patch.object(rr, "OPENER", opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        return opener

    def test_follows_redirect_to_an_allowed_host(self) -> None:
        opener = self.use(lambda url: url.replace("jitt", "final"))
        self.get("/tvpinfo.m3u8")
        status, _, body = self.get("/tvpinfo/p/jitt/seg_1.m4s")
        self.assertEqual((status, body), (200, b"\x00\x01segment"))
        self.assertEqual(len(opener.urls), 2)
        self.assertTrue(opener.urls[1].endswith("/final/seg_1.m4s"))

    def test_relative_location_is_resolved(self) -> None:
        opener = self.use(lambda _url: "/elsewhere/seg_2.m4s")
        self.get("/tvpinfo.m3u8")
        status, _, _ = self.get("/tvpinfo/p/jitt/seg_1.m4s")
        self.assertEqual(status, 200)
        self.assertTrue(opener.urls[-1].endswith("/elsewhere/seg_2.m4s"))
        self.assertTrue(opener.urls[-1].startswith("https://"))

    def test_redirected_playlist_is_rewritten_against_its_final_url(self) -> None:
        self.use(lambda url: url.replace("/jitt/", "/relocated/dir/"))
        self.get("/tvpinfo.m3u8")
        status, _, body = self.get("/tvpinfo/p/jitt/media.m3u8")
        self.assertEqual(status, 200)
        text = body.decode()
        # relative to /relocated/dir/ it is outside the playlist's own directory,
        # so it must not be mapped onto the requested /p/jitt/ directory
        self.assertNotIn("/tvpinfo/p/jitt/", text)
        self.assertNotIn("/tvpinfo/p/segments/1/video-2/seg_1.m4s", text)
        self.assertIn("/tvpinfo/p/relocated/dir/segments/1/video-2/seg_1.m4s", text)

    def test_redirect_to_a_foreign_host_is_not_followed(self) -> None:
        opener = self.use(lambda _url: "https://evil.example/seg.m4s")
        self.get("/tvpinfo.m3u8")
        status, _, body = self.get("/tvpinfo/p/jitt/seg_1.m4s")
        self.assertEqual((status, body), (502, b"upstream 307\n"))
        self.assertFalse(any("evil.example" in url for url in opener.urls))

    def test_redirect_loop_is_bounded(self) -> None:
        opener = self.use(lambda url: url)
        self.get("/tvpinfo.m3u8")
        status, _, _ = self.get("/tvpinfo/p/jitt/seg_1.m4s")
        self.assertEqual(status, 502)
        self.assertEqual(
            len([u for u in opener.urls if "jitt" in u]),
            rr.MAX_UPSTREAM_REDIRECTS + 1,
        )


class Handler(RelayServerCase):
    def test_healthz_and_cors(self) -> None:
        status, headers, body = self.get("/healthz")
        self.assertEqual((status, body), (200, b"ok\n"))
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), "*")

    def test_master(self) -> None:
        status, headers, body = self.get("/tvpinfo.m3u8")
        self.assertEqual(status, 200)
        self.assertIn("mpegurl", headers["Content-Type"])
        self.assertNotIn(b"tvp.pl", body)

    def test_expired_token_is_re_resolved_once(self) -> None:
        self.get("/tvpinfo.m3u8")
        status, _, body = self.get("/tvpinfo/p/video-2.m3u8")
        self.assertEqual(status, 200)
        # Relative to /p/, tagged with the upstream source as a CDN cache key.
        tag = rr.source_tag(BASE_B).encode()
        self.assertIn(b"\nsegments/1/video-2/seg_1.m4s?s=" + tag + b"\n", body)
        self.assertIn(b'URI="segments/1/video-2/init.mp4?s=' + tag + b'"', body)
        self.assertEqual(
            self.opener.urls, [BASE_A + "video-2.m3u8", BASE_B + "video-2.m3u8"]
        )

    def test_cache_tag_names_the_base_that_answered(self) -> None:
        self.get("/tvpinfo.m3u8")
        _, _, body = self.get("/tvpinfo/p/video-2.m3u8")  # A: 403 -> refresh -> B
        self.assertIn(b"seg_1.m4s?s=" + rr.source_tag(BASE_B).encode(), body)
        self.assertNotIn(rr.source_tag(BASE_A).encode(), body)

    def test_source_tag_ignores_token_only(self) -> None:
        live = "https://cdn.tvp.pl/token/video/live/51696820/20261207/1542280677/"
        for suffix in ("{}/", "{}/156/"):  # token last, or before a sub-path
            old = live + suffix.format("a" * 40)
            new = live + suffix.format("Zb-_9" * 8)
            self.assertEqual(rr.source_tag(old), rr.source_tag(new))
        other = live.replace("51696820", "51689486") + "a" * 40 + "/"
        self.assertNotEqual(rr.source_tag(live + "a" * 40 + "/"), rr.source_tag(other))
        self.assertNotEqual(rr.source_tag(BASE_A), rr.source_tag(BASE_B))

    def test_segment_streamed(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        status, headers, body = self.get("/tvpinfo/p/segments/1/video-2/seg_1.m4s")
        self.assertEqual((status, body), (200, b"\x00\x01segment"))
        self.assertEqual(headers["Content-Type"], "video/mp4")

    def test_truncated_playlist_answers_502(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        short = FakeResponse(MEDIA.encode()[:40], "application/vnd.apple.mpegurl")
        short.headers.replace_header("Content-Length", str(len(MEDIA.encode())))
        with mock.patch.object(self.opener, "open", return_value=short):
            self.assertEqual(self.get("/tvpinfo/p/video-2.m3u8")[0], 502)

    def test_segments_cacheable_playlists_not(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        segment_path = "/tvpinfo/p/segments/1/video-2/seg_1.m4s?s="
        _, segment, _ = self.get(segment_path + rr.source_tag(BASE_B))
        self.assertEqual(segment["Cache-Control"], rr.SEGMENT_CACHE_CONTROL)
        # Untagged or tagged for another source: served, never cached.
        for path in (
            "/tvpinfo/p/segments/1/video-2/seg_1.m4s",
            segment_path + rr.source_tag(BASE_A),
        ):
            status, headers, body = self.get(path)
            self.assertEqual((status, body), (200, b"\x00\x01segment"))
            self.assertEqual(headers["Cache-Control"], "no-store")
        _, playlist, _ = self.get("/tvpinfo/p/video-2.m3u8")
        self.assertEqual(playlist["Cache-Control"], "no-store")
        _, master, _ = self.get("/tvpinfo.m3u8")
        self.assertEqual(master["Cache-Control"], "no-store")
        _, error, _ = self.get("/nope.m3u8")
        self.assertEqual(error["Cache-Control"], "no-store")

    def test_close_delimited_segment_is_not_cacheable(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        body = FakeResponse(b"\x00\x01segment", "video/mp4")
        del body.headers["Content-Length"]
        with mock.patch.object(self.opener, "open", return_value=body):
            tagged = "/tvpinfo/p/segments/1/video-2/seg_1.m4s?s="
            _, headers, _ = self.get(tagged + rr.source_tag(BASE_B))
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_playlists_gzip_when_accepted(self) -> None:
        url = f"http://127.0.0.1:{self.port}/tvpinfo.m3u8"
        request = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
        long_master = MASTER_A + "".join(
            f"#EXT-X-STREAM-INF:BANDWIDTH={n}\n{BASE_A}video-{n}.m3u8\n"
            for n in range(100, 140)
        )
        channel = self.relay.channels["tvpinfo"]
        resolved(channel)
        channel.master = long_master
        with urllib.request.urlopen(request, timeout=5) as res:
            self.assertEqual(res.headers["Content-Encoding"], "gzip")
            text = gzip.decompress(res.read()).decode()
        self.assertIn(f"{ORIGIN}/tvpinfo/p/video-139.m3u8", text)

    def test_media_counted_in_stats(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        self.get("/tvpinfo/p/segments/1/video-2/seg_1.m4s")
        for _ in range(100):  # the handler records after its last write
            if self.relay.stats.active == 0:
                break
            time.sleep(0.01)
        media, playlists, peak = self.relay.stats.take_snapshot()
        self.assertEqual(media, len(b"\x00\x01segment"))
        self.assertGreater(playlists, 0)
        self.assertEqual(peak, 1)

    def test_clients_seen_through_the_tunnel_headers(self) -> None:
        tunnel = {"Cf-Connecting-Ip": "203.0.113.7", "User-Agent": "VLC/3.0.20 LibVLC/3.0.20"}
        self.get("/tvpinfo.m3u8", tunnel)
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        self.get("/tvpinfo/p/segments/1/video-2/seg_1.m4s", tunnel)
        for _ in range(100):
            if self.relay.stats.active == 0:
                break
            time.sleep(0.01)
        self.get("/tvpinfo.m3u8")  # direct from this machine: a "lan-" label
        clients = self.relay.stats.take_clients()
        remote = self.relay.stats.label("203.0.113.7", local=False)
        self.assertEqual(clients[remote].agent, "VLC")
        self.assertEqual(clients[remote].media, {"tvpinfo": len(b"\x00\x01segment")})
        self.assertEqual(clients[remote].masters, {"tvpinfo": 1})
        lan = [label for label in clients if label.startswith("lan-")]
        self.assertEqual(len(lan), 1)
        self.assertEqual(clients[lan[0]].media, {})
        # Nothing keeps the address itself.
        self.assertNotIn("203.0.113.7", repr(vars(self.relay.stats)))

    def test_busy_relay_answers_503_but_playlists_pass(self) -> None:
        self.get("/tvpinfo.m3u8")
        resolved(self.relay.channels["tvpinfo"], stale_base=BASE_A)  # -> TOKEN_B
        for _ in range(2):
            self.assertTrue(self.relay.slots.acquire(timeout=1))
        try:
            with mock.patch.object(rr, "SLOT_WAIT_SECONDS", 0.05):
                segment = "/tvpinfo/p/segments/1/video-2/seg_1.m4s"
                self.assertEqual(self.get(segment)[0], 503)
                self.assertEqual(self.opener.urls, [])
                # Playlists (and extensionless ones) never wait on segment slots.
                self.assertEqual(self.get("/tvpinfo/p/video-2.m3u8")[0], 200)
                playlist = FakeResponse(MEDIA.encode(), "application/vnd.apple.mpegurl")
                with mock.patch.object(self.opener, "open", return_value=playlist):
                    status, _, body = self.get("/tvpinfo/p/video-2")
                self.assertEqual(status, 200)
                self.assertIn(b"#EXTM3U", body)
                # Extensionless media moves to the (full) segment pool: 503, and
                # the playlist slot is handed back.
                self.assertEqual(self.get("/tvpinfo/p/segments/1/seg")[0], 503)
                for _ in range(rr.PLAYLIST_SLOTS):
                    self.assertTrue(self.relay.playlist_slots.acquire(timeout=1))
                for _ in range(rr.PLAYLIST_SLOTS):
                    self.relay.playlist_slots.release()
        finally:
            for _ in range(2):
                self.relay.slots.release()

    def test_rejections(self) -> None:
        self.assertEqual(self.get("/tvpinfo/p/../secret")[0], 400)
        self.assertEqual(self.get("/tvpinfo/p/a/%2e%2e/b")[0], 400)
        self.assertEqual(self.get("/nope.m3u8")[0], 404)
        self.assertEqual(self.get("/tvpinfo/x/doesnotexist1")[0], 404)
        self.assertEqual(self.opener.urls, [])


class FailedRefresh(RelayServerCase):
    bases = [BASE_A, None]
    forbidden = ("TOKEN_A", "TOKEN_B")

    def test_rejected_token_then_failed_refresh(self) -> None:
        self.get("/tvpinfo.m3u8")
        status, _, _ = self.get("/tvpinfo/p/video-2.m3u8")
        self.assertEqual(status, 403)
        self.assertEqual(self.opener.urls, [BASE_A + "video-2.m3u8"])
        self.assertEqual(len(self.resolver.calls), 2)
        # The rejected token is no longer advertised: master (and the Worker probe) 502,
        # and the retry window keeps further requests off the TVP API.
        self.assertEqual(self.get("/tvpinfo.m3u8")[0], 502)
        self.assertEqual(self.get("/tvpinfo.m3u8")[0], 502)
        self.assertEqual(len(self.resolver.calls), 2)


class SelfHosted(RelayServerCase):
    """No fixed public origin: the packaged launcher's mode."""

    def setUp(self) -> None:
        super().setUp()
        self.relay.public_origin = ""

    def test_master_uses_root_relative_uris(self) -> None:
        _, _, body = self.get("/tvpinfo.m3u8")
        self.assertIn(b'URI="/tvpinfo/p/audio-1.m3u8"', body)
        self.assertIn(b"\n/tvpinfo/p/video-2.m3u8\n", body)
        self.assertNotIn(b"http", body)

    def test_alias_is_root_relative(self) -> None:
        relay, _ = make_relay([BASE_A])
        relay.public_origin = ""
        url = relay.public_url("tvpinfo", "https://other.tvp.pl/a.m3u8", BASE_A)
        self.assertRegex(url, r"^/tvpinfo/x/[A-Za-z0-9_-]+$")

    def test_playlist_m3u_uses_the_host_the_viewer_used(self) -> None:
        _, headers, body = self.get("/playlist.m3u", {"Host": "10.0.0.5:8787"})
        text = body.decode()
        self.assertIn("mpegurl", headers["Content-Type"])
        # Only the relay's own channels (this fixture serves just one).
        self.assertEqual(text.count(".m3u8"), len(self.relay.channels))
        self.assertIn("http://10.0.0.5:8787/tvpinfo.m3u8", text)
        self.assertIn('tvg-name="TVP Info"', text)

    def test_https_only_when_a_local_proxy_says_so(self) -> None:
        tunnel = {"Host": "a-b.trycloudflare.com", "X-Forwarded-Proto": "https"}
        _, _, body = self.get("/playlist.m3u", tunnel)
        self.assertIn(b"https://a-b.trycloudflare.com/tvpinfo.m3u8", body)
        _, _, plain = self.get("/playlist.m3u", {"Host": "a-b.trycloudflare.com"})
        self.assertIn(b"http://a-b.trycloudflare.com/tvpinfo.m3u8", plain)

    def test_https_claim_from_a_lan_peer_is_ignored(self) -> None:
        handler = cast(Any, rr.RelayHandler).__new__(rr.RelayHandler)
        handler.relay = self.relay
        handler.headers = Message()
        handler.headers["Host"] = "10.0.0.5:8787"
        handler.headers["X-Forwarded-Proto"] = "https"
        handler.client_address = ("10.0.0.7", 1)
        self.assertEqual(handler._request_origin(), "http://10.0.0.5:8787")

    def test_bad_host_falls_back_to_the_socket_address(self) -> None:
        _, _, body = self.get("/playlist.m3u", {"Host": "evil.com/<x>"})
        self.assertIn(f"http://127.0.0.1:{self.port}/tvpinfo.m3u8".encode(), body)
        self.assertNotIn(b"evil", body)

    def test_status_page_hides_links_from_tunnel_visitors(self) -> None:
        self.relay.links["LAN"] = "http://10.0.0.5:8787"
        _, headers, local = self.get("/")
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn(b"10.0.0.5", local)
        _, _, remote = self.get("/", {"Cf-Connecting-Ip": "203.0.113.9"})
        self.assertNotIn(b"10.0.0.5", remote)
        self.assertIn(b"/playlist.m3u", remote)

    def test_status_page_is_not_readable_cross_origin(self) -> None:
        self.relay.links["public"] = "https://secret-words.trycloudflare.com"
        _, headers, _ = self.get("/")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        _, _, body = self.get("/", {"Origin": "https://evil.example"})
        self.assertNotIn(b"secret-words", body)
        # DNS rebinding: same-origin to the browser, but the Host is a name.
        _, _, rebound = self.get("/", {"Host": "evil.example:8787"})
        self.assertNotIn(b"secret-words", rebound)
        for host in ("127.0.0.1:8787", "localhost:8787", "[::1]:8787", "10.0.0.5"):
            _, _, own = self.get("/", {"Host": host})
            self.assertIn(b"secret-words", own, host)

    def test_public_peers_refused_in_self_hosted_mode(self) -> None:
        self.relay.allow_public_peers = False
        handler = cast(Any, rr.RelayHandler).__new__(rr.RelayHandler)
        handler.headers = Message()
        handler.relay = self.relay
        handler.path = "/healthz"
        handler.client_address = ("91.237.85.229", 1)
        handler._drop_request_body = mock.Mock()
        handler._text = mock.Mock()
        handler._serve(False)
        handler._text.assert_called_once_with(403, "use the public link\n", False)
        # Loopback (the tunnel) and LAN peers still get through.
        self.assertEqual(self.get("/healthz")[0], 200)

    def test_cap_applies_only_to_remote_viewers(self) -> None:
        self.get("/tvpinfo.m3u8")
        rr_channel = self.relay.channels["tvpinfo"]
        resolved(rr_channel, stale_base=BASE_A)  # -> TOKEN_B
        segment = "/tvpinfo/p/segments/1/video-2/seg_1.m4s"
        with mock.patch.object(self.relay.limiter, "take") as take:
            self.assertEqual(self.get(segment)[0], 200)  # loopback, no tunnel
            take.assert_not_called()
            self.get(segment, {"Cf-Connecting-Ip": "203.0.113.9"})
            take.assert_called()

    def test_public_peer_is_remote(self) -> None:
        handler = cast(Any, rr.RelayHandler).__new__(rr.RelayHandler)
        handler.headers = Message()
        for address, local in (
            ("127.0.0.1", True),
            ("192.168.1.20", True),
            ("::ffff:10.0.0.5", True),
            ("fe80::1", True),
            # (Documentation ranges count as private in ipaddress; use real ones.)
            ("91.237.85.229", False),
            ("2a00:1450:4001::1", False),
        ):
            handler.client_address = (address, 1)
            self.assertEqual(handler._local_peer(), local, address)


if __name__ == "__main__":
    unittest.main()
