"""Tests for the self-hosted launcher (no network, no cloudflared)."""

from __future__ import annotations

import unittest

import tvpi_selfhost as sh


class TunnelLog(unittest.TestCase):
    def test_url_and_connection_lines(self) -> None:
        url_line = (
            "2026-12-07T15:52:30Z INF |  "
            "https://retail-dover-hiking-fluid.trycloudflare.com        |"
        )
        connected = (
            "2026-12-07T15:52:30Z INF Registered tunnel connection connIndex=0 "
            "location=waw06 protocol=quic"
        )
        self.assertEqual(
            sh.parse_tunnel_line(url_line),
            ("https://retail-dover-hiking-fluid.trycloudflare.com", False),
        )
        self.assertEqual(sh.parse_tunnel_line(connected), (None, True))
        requesting = "INF Requesting new quick Tunnel on trycloudflare.com..."
        self.assertEqual(sh.parse_tunnel_line(requesting), (None, False))

    def test_other_hosts_are_not_taken_for_the_link(self) -> None:
        line = "see https://developers.cloudflare.com/tunnel and https://x.example.com"
        self.assertEqual(sh.parse_tunnel_line(line), (None, False))


class Arguments(unittest.TestCase):
    def test_defaults(self) -> None:
        args = sh.build_parser().parse_args([])
        self.assertEqual(args.port, 8787)
        self.assertEqual(args.max_mbps, 10)
        self.assertFalse(args.no_public)
        self.assertFalse(args.no_browser)
        self.assertIsNone(args.cloudflared)

    def test_explicit_cloudflared_wins(self) -> None:
        self.assertEqual(sh.find_cloudflared("/opt/cf"), "/opt/cf")


if __name__ == "__main__":
    unittest.main()
