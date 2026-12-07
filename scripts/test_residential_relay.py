"""Offline tests for residential_relay. Run: python -m unittest scripts/test_residential_relay.py"""
from __future__ import annotations

import io
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from email.message import Message
from http.server import ThreadingHTTPServer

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
)


def master_for(base: str) -> str:
    return MASTER_A.replace(BASE_A, base)


class FakeResolver:
    def __init__(self, bases: list[str]) -> None:
        self.bases = bases
        self.calls: list[int | None] = []

    def __call__(self, channel_id: str, preferred: int | None):
        self.calls.append(preferred)
        base = self.bases[min(len(self.calls) - 1, len(self.bases) - 1)]
        return base + "master.m3u8", master_for(base), 3


def resolved(channel: rr.Channel, force: bool = False) -> tuple[str, str]:
    current = channel.resolve(force=force)
    assert current is not None
    return current


def make_relay(bases: list[str]) -> tuple[rr.Relay, FakeResolver]:
    resolver = FakeResolver(bases)
    channel = rr.Channel("tvpinfo", "399699", resolver=resolver)
    return rr.Relay(ORIGIN, max_streams=4, channels={"tvpinfo": channel}), resolver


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
        self.assertTrue(rr.safe_relative_path("video-2.m3u8?x=1"))
        for bad in ("", "/etc/passwd", "../x", "a/../../x", "a/%2e%2e/x", "a//b",
                    "https://evil.com/x", "a\\b", "a/%5Cb"):
            self.assertFalse(rr.safe_relative_path(bad), bad)

    def test_manifest_base(self) -> None:
        self.assertEqual(rr.manifest_base(MASTER_A), BASE_A)

    def test_redirects_are_not_followed(self) -> None:
        self.assertIsNone(rr._NoRedirect().redirect_request(None, None, 302, "", {}, "https://x"))


class Rewrite(unittest.TestCase):
    def test_master_has_no_tokens_and_absolute_urls(self) -> None:
        relay, _ = make_relay([BASE_A])
        base, master = resolved(relay.channels["tvpinfo"])
        out = relay.rewrite_playlist("tvpinfo", master, base, base)
        self.assertNotIn("TOKEN", out)
        self.assertNotIn("tvp.pl", out)
        self.assertIn(f'URI="{ORIGIN}/tvpinfo/p/audio-1.m3u8"', out)
        self.assertIn(f"{ORIGIN}/tvpinfo/p/video-2.m3u8", out)

    def test_media_relative_and_foreign_uris(self) -> None:
        relay, _ = make_relay([BASE_A])
        out = relay.rewrite_playlist("tvpinfo", MEDIA, BASE_A + "video-2.m3u8", BASE_A)
        self.assertIn(f'URI="{ORIGIN}/tvpinfo/p/segments/1/video-2/init.mp4"', out)
        self.assertIn(f"{ORIGIN}/tvpinfo/p/segments/1/video-2/seg_1.m4s", out)
        self.assertIn(f"{ORIGIN}/tvpinfo/x/", out)
        self.assertNotIn("elsewhere", out)
        key = out.split(f"{ORIGIN}/tvpinfo/x/")[1].split()[0]
        self.assertEqual(relay.lookup_alias("tvpinfo", key), "https://elsewhere.tvp.pl/ad/seg.m4s")
        self.assertIsNone(relay.lookup_alias("tvp1", key))

    def test_public_urls_survive_token_rotation(self) -> None:
        relay, resolver = make_relay([BASE_A, BASE_B])
        channel = relay.channels["tvpinfo"]
        base_a, master_a = resolved(channel)
        base_b, master_b = resolved(channel, force=True)
        self.assertNotEqual(base_a, base_b)
        self.assertEqual(
            relay.rewrite_playlist("tvpinfo", master_a, base_a, base_a),
            relay.rewrite_playlist("tvpinfo", master_b, base_b, base_b),
        )
        self.assertEqual(resolver.calls, [None, 3])  # source index stays sticky


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, content_type: str, status: int = 200) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body))


class FakeOpener:
    """403 for the first token, real bodies for the second."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def open(self, request: urllib.request.Request, timeout: float = 0):
        url = request.full_url
        self.urls.append(url)
        if "TOKEN_A" in url:
            raise urllib.error.HTTPError(url, 403, "Forbidden", Message(), None)
        if url.endswith(".m3u8"):
            return FakeResponse(MEDIA.encode(), "application/vnd.apple.mpegurl")
        return FakeResponse(b"\x00\x01segment", "video/mp4")


class Handler(unittest.TestCase):
    def setUp(self) -> None:
        self.relay, self.resolver = make_relay([BASE_A, BASE_B])
        self.opener = FakeOpener()
        self._orig_opener = rr.OPENER
        rr.OPENER = self.opener
        handler = type("H", (rr.RelayHandler,), {"relay": self.relay})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        rr.OPENER = self._orig_opener

    def get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=5) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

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
        self.assertEqual(self.opener.urls, [BASE_A + "video-2.m3u8", BASE_B + "video-2.m3u8"])

    def test_segment_streamed(self) -> None:
        self.get("/tvpinfo.m3u8")
        self.relay.channels["tvpinfo"].resolve(force=True)  # move to TOKEN_B
        status, headers, body = self.get("/tvpinfo/p/segments/1/video-2/seg_1.m4s")
        self.assertEqual((status, body), (200, b"\x00\x01segment"))
        self.assertEqual(headers["Content-Type"], "video/mp4")

    def test_rejections(self) -> None:
        self.assertEqual(self.get("/tvpinfo/p/../secret")[0], 400)
        self.assertEqual(self.get("/tvpinfo/p/a/%2e%2e/b")[0], 400)
        self.assertEqual(self.get("/nope.m3u8")[0], 404)
        self.assertEqual(self.get("/tvpinfo/x/doesnotexist1")[0], 404)
        self.assertEqual(self.opener.urls, [])


if __name__ == "__main__":
    unittest.main()
