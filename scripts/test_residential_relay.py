"""Offline tests for residential_relay.

Run: python -m unittest scripts/test_residential_relay.py
"""
from __future__ import annotations

import io
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import residential_relay as rr  # noqa: E402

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


class Rewrite(unittest.TestCase):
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


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, content_type: str, status: int = 200) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body))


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
            return FakeResponse(MEDIA.encode(), "application/vnd.apple.mpegurl")
        return FakeResponse(b"\x00\x01segment", "video/mp4")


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

    def get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=5) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, dict(exc.headers), exc.read()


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
        self.assertIn(f"{ORIGIN}/tvpinfo/p/segments/1/video-2/seg_1.m4s".encode(), body)
        self.assertEqual(
            self.opener.urls, [BASE_A + "video-2.m3u8", BASE_B + "video-2.m3u8"]
        )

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

    def test_busy_relay_answers_503(self) -> None:
        self.get("/tvpinfo.m3u8")
        for _ in range(2):
            self.assertTrue(self.relay.slots.acquire(timeout=1))
        try:
            with mock.patch.object(rr, "SLOT_WAIT_SECONDS", 0.05):
                self.assertEqual(self.get("/tvpinfo/p/video-2.m3u8")[0], 503)
        finally:
            for _ in range(2):
                self.relay.slots.release()
        self.assertEqual(self.opener.urls, [])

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


if __name__ == "__main__":
    unittest.main()
