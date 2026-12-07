[![Cloudflare](https://workers.cloudflare.com/built-with-cloudflare.svg)](https://cloudflare.com) [![refresh](https://github.com/trvny/tvpi/actions/workflows/refresh.yml/badge.svg)](https://github.com/trvny/tvpi/actions/workflows/refresh.yml) <a href="https://deepwiki.com/trvny/tvpi"><img src="https://img.shields.io/badge/DeepWiki-trvny%2Ftvpi-blue.svg?logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACwAAAAyCAYAAAAnWDnqAAAAAXNSR0IArs4c6QAAA05JREFUaEPtmUtyEzEQhtWTQyQLHNak2AB7ZnyXZMEjXMGeK/AIi+QuHrMnbChYY7MIh8g01fJoopFb0uhhEqqcbWTp06/uv1saEDv4O3n3dV60RfP947Mm9/SQc0ICFQgzfc4CYZoTPAswgSJCCUJUnAAoRHOAUOcATwbmVLWdGoH//PB8mnKqScAhsD0kYP3j/Yt5LPQe2KvcXmGvRHcDnpxfL2zOYJ1mFwrryWTz0advv1Ut4CJgf5uhDuDj5eUcAUoahrdY/56ebRWeraTjMt/00Sh3UDtjgHtQNHwcRGOC98BJEAEymycmYcWwOprTgcB6VZ5JK5TAJ+fXGLBm3FDAmn6oPPjR4rKCAoJCal2eAiQp2x0vxTPB3ALO2CRkwmDy5WohzBDwSEFKRwPbknEggCPB/imwrycgxX2NzoMCHhPkDwqYMr9tRcP5qNrMZHkVnOjRMWwLCcr8ohBVb1OMjxLwGCvjTikrsBOiA6fNyCrm8V1rP93iVPpwaE+gO0SsWmPiXB+jikdf6SizrT5qKasx5j8ABbHpFTx+vFXp9EnYQmLx02h1QTTrl6eDqxLnGjporxl3NL3agEvXdT0WmEost648sQOYAeJS9Q7bfUVoMGnjo4AZdUMQku50McDcMWcBPvr0SzbTAFDfvJqwLzgxwATnCgnp4wDl6Aa+Ax283gghmj+vj7feE2KBBRMW3FzOpLOADl0Isb5587h/U4gGvkt5v60Z1VLG8BhYjbzRwyQZemwAd6cCR5/XFWLYZRIMpX39AR0tjaGGiGzLVyhse5C9RKC6ai42ppWPKiBagOvaYk8lO7DajerabOZP46Lby5wKjw1HCRx7p9sVMOWGzb/vA1hwiWc6jm3MvQDTogQkiqIhJV0nBQBTU+3okKCFDy9WwferkHjtxib7t3xIUQtHxnIwtx4mpg26/HfwVNVDb4oI9RHmx5WGelRVlrtiw43zboCLaxv46AZeB3IlTkwouebTr1y2NjSpHz68WNFjHvupy3q8TFn3Hos2IAk4Ju5dCo8B3wP7VPr/FGaKiG+T+v+TQqIrOqMTL1VdWV1DdmcbO8KXBz6esmYWYKPwDL5b5FA1a0hwapHiom0r/cKaoqr+27/XcrS5UwSMbQAAAABJRU5ErkJggg==" alt="DeepWiki"></a>

[![Cloudflare Workers](https://img.shields.io/badge/Cloudflare%20Workers-F38020?logo=cloudflareworkers&logoColor=fff&style=flat)](https://tvpi.travny.workers.dev) [![Cloudflare Pages](https://img.shields.io/badge/Cloudflare%20Pages-F38020?logo=cloudflarepages&logoColor=fff&style=flat)](https://trfny.com/)

[Polski](README_pl.md) · **English** · [简体中文](README_zh.md)

# [TVP Live IPTV 📺](https://bartek.lol/tv/)

---

> ## ⚠️ Status: plays for everyone only while the maintainer's laptop is on
>
> **The Worker URLs below play for anyone only while the maintainer's laptop
> runs the [relay](#relay)**, and only for a few viewers at a time (it streams
> through one home upload). When the laptop is off, the pusher stops too and
> the Worker takes its normal path (the last pushed manifest for up to 15 min,
> then the fallback chain); that has only played from the pusher's own connection;
> the one test from a different network (the maintainer's phone) did not play.
>
> - TVP returns `GEOIP_FILTER_FAILED` (403) to non-Polish infrastructure, so
>   GitHub Actions and Cloudflare cannot fetch tokens themselves for any channel
>   except TVP Info (not geo-blocked at the API; whether a Cloudflare-resolved
>   TVP Info URL plays for viewers is not verified). A machine on a
>   Polish home connection runs `scripts/residential_push.py` and pushes fresh
>   HLS manifests to the Worker.
> - The signed TVP URLs in those manifests have only played from the pusher's
>   IP. A request from a blocked (Cloudflare) IP also made the current token
>   stop working for the pusher's IP until the next push. Treat your Worker URL
>   as private: other people opening it can break your own playback.
> - Without the relay, browsers can't play the streams: TVP's CDN only allows
>   the `https://vod.tvp.pl` origin (CORS). The relay sends
>   `Access-Control-Allow-Origin: *`.
> - The maintainer's geo-blocked channels are live only while the maintainer's
>   laptop runs the pusher or the relay.
>
> For your own copy, run the [self-hosted package](#watch-from-your-own-home-connection)
> on your own Polish home connection (no account, no Worker), or the full
> Worker setup (see [Setup](#setup)). A shared 24/7 runner
> ([issue #15](https://github.com/trvny/tvpi/issues/15)) would need to relay
> the video too, as the relay does.

---

## Watch from your own home connection

[![Download packages](https://img.shields.io/badge/Download%20packages-238636?style=for-the-badge&logo=github&logoColor=white)](https://github.com/trvny/tvpi/releases/tag/tvpi-latest)

Download the package for your system and start it on a computer on a **Polish home connection**:

1. **Windows x64:** extract `tvpi-windows-x64.zip`, double-click `tvpi.exe`
   (first start: SmartScreen "More info" -> "Run anyway", then allow network
   access). **Linux x64/arm64** (glibc 2.35+, e.g. Ubuntu 22.04+): extract
   the tarball, run `./tvpi`.
2. A page opens with the links (it refreshes itself; the public link appears
   within a few seconds); open `playlist.m3u` from it in VLC, Kodi or another
   IPTV app that takes a playlist URL.

You get three addresses, all serving the same channels:
`http://127.0.0.1:8787` (this computer), `http://<its LAN IP>:8787` (devices at
home), and a public `https://<random>.trycloudflare.com` link from a
[Cloudflare quick tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
(bundled `cloudflared`, no account; Cloudflare offers quick tunnels for
testing and development). The public link changes on every start and anyone
who has it can watch; viewers through it share a 10 Mb/s upload cap
(`--max-mbps`), home viewers are not capped. `--no-public` keeps it to your
network. Closing the window stops everything. The package is the [relay](#relay)
(`scripts/tvpi_selfhost.py`) built with PyInstaller.

---

## Combined playlist

TVP channels as M3U playlists. The Worker playlist contains stable per-channel
`.m3u8` endpoints; each one serves the latest pushed manifest when the player
opens it. These are the maintainer's own endpoints: see the status above before
pointing a player at them.

| Source | URL base | Refresh | State |
|--------|----------|---------|-------|
| **Cloudflare Worker** [`playlist.m3u`](https://tvpi.travny.workers.dev/playlist.m3u) | `https://tvpi.travny.workers.dev` | each residential push | live while the pusher runs |
| **GitHub Raw** [`playlist.m3u`](https://raw.githubusercontent.com/trvny/tvpi/main/streams/playlist.m3u) | `https://raw.githubusercontent.com/trvny/tvpi/main/streams/` | none (Actions schedule disabled) | stale snapshot |

> TVP signs each HLS URL with a short-lived token. The Worker endpoints stay
> stable while the pusher replaces the manifest behind them. The raw files were
> written by `generate.py` from GitHub Actions; TVP geo-blocks those runners, so
> the schedule in `refresh.yml` is disabled and the files are no longer refreshed.

## Channels

| Logo | Channel | Worker | Raw mirror | Status |
|:---:|---|:---:|:---:|:---:|
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 1** | [m3u8](https://tvpi.travny.workers.dev/tvp1.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvp1.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvp1.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvp1.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 2** | [m3u8](https://tvpi.travny.workers.dev/tvp2.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvp2.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvp2.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvp2.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.info&sz=64" width="25" height="25"> | **TVP Info** | [m3u8](https://tvpi.travny.workers.dev/tvpinfo.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpinfo.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvpinfo.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvpinfo.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=sport.tvp.pl&sz=64" width="32" height="32"> | **TVP Sport** | [m3u8](https://tvpi.travny.workers.dev/tvpsport.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpsport.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvpsport.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvpsport.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=dokument.tvp.pl&sz=64" width="25" height="25"> | **TVP Dokument** | [m3u8](https://tvpi.travny.workers.dev/tvpdokument.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpdokument.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvpdokument.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvpdokument.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=nauka.tvp.pl&sz=64" width="32" height="32"> | **TVP Nauka** | [m3u8](https://tvpi.travny.workers.dev/tvpnauka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpnauka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvpnauka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvpnauka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=rozrywka.tvp.pl&sz=64" width="25" height="25"> | **TVP Rozrywka** | [m3u8](https://tvpi.travny.workers.dev/tvprozrywka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvprozrywka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvprozrywka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvprozrywka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=historia.tvp.pl&sz=64" width="32" height="32"> | **TVP Historia** | [m3u8](https://tvpi.travny.workers.dev/tvphistoria.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvphistoria.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvphistoria.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvphistoria.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="25" height="25"> | **TVP Muzyka i Koncerty** | [m3u8](https://tvpi.travny.workers.dev/tvpmuzyka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpmuzyka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.travny.workers.dev%2Ftvpmuzyka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.travny.workers.dev/tvpmuzyka.m3u) |

The **Status** badge pings the Worker endpoint live. "Online" means the Worker
answers, not that the stream plays for you.

The Worker links are `.m3u8` endpoints. If a manifest was pushed in the last
15 minutes, the Worker serves it directly (`X-Source: push-manifest`);
otherwise it walks the fallback chain (per-colo cache → live TVP API, which is
geo-blocked for most channels → D1 last-known-good URL → raw GitHub mirror →
R2 mirror) and answers with a **302 redirect** to the first URL it finds, which
may already have expired, or a 503 if none. (Plain `.m3u` per-channel
playlists still exist at the same paths for players that prefer a nested
playlist.)

## How it works

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=fff&style=flat)](https://www.python.org/)  
The residential push path (the only one that currently works):
1. A machine on a Polish home connection runs `scripts/residential_push.py`
   on a timer, about every 12 minutes.
2. The script asks the TVP API for fresh signed HLS URLs, checks that a media
   segment loads, normalizes the manifests and `POST`s them to
   `/push/<slug>` on the Worker (authenticated with `PUSH_TOKEN`).
3. The Worker stores the signed URL in D1 (last-known-good) and the normalized
   manifest in R2.
4. Your player, on the same connection as the pusher, opens the Worker
   `.m3u8` endpoint and gets the latest manifest.

```
Pusher on a Polish home IP (every ~12 min)
        │
        ▼
   vod.tvp.pl API  ──►  signed HLS URLs (short-lived, IP-bound in practice)
        │
        ▼
   POST /push/<slug>  ──►  Worker (D1 + R2)
        │
        ▼
   https://<your-worker>/<slug>.m3u8
        │
        ▼
   Your IPTV player 🎬 (same connection as the pusher)
```

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=fff&style=flat-square)](https://www.typescriptlang.org/)   
The Worker combined playlist skips token resolution. It lists stable channel
endpoints, and each endpoint serves the current pushed manifest or runs the
cache/fallback resolution only when that channel is opened.

The original raw-file path (`generate.py` in GitHub Actions committing
`streams/*.m3u`) is kept in the repo but no longer runs on a schedule:
TVP geo-blocks GitHub's runners.

### Relay

`scripts/residential_relay.py` runs on the pusher's home machine and streams
every playlist and segment through that connection, so viewers sent to the
relay never contact tvp.pl and can't burn its tokens. Public relay URLs carry
no tokens (`/<slug>.m3u8`, `/<slug>/p/<path>`, `/<slug>/x/<id>`); only
`https://*.tvp.pl` is fetched and upstream redirects aren't followed. Expose
it with a tunnel (the maintainer uses Cloudflare Tunnel) and store its public
origin in the Worker secret `RELAY_ORIGIN`. While the relay serves a channel
(`HEAD <RELAY_ORIGIN>/<slug>.m3u8`; each isolate caches a pass for 30 s and a
failure for 10 s), the Worker redirects `/<slug>.m3u8` (GET and HEAD) to the
relay. Otherwise it takes the normal path: a fresh pushed manifest (GET only),
then the fallback chain, where players fetch TVP URLs directly again.
Each viewer costs 1.5–8.4 Mb/s of upload, depending on the variant
their player picks (TVP Info: 1080p is 8.4 Mb/s).
`TVPI_RELAY_MAX_MBPS` caps the media sent to all remote viewers together
(default: no cap; viewers on loopback or the LAN without a
`Cf-Connecting-Ip` header use no upload and are never capped); players then
drop to a lower quality instead of saturating the home line. Without
`TVPI_RELAY_PUBLIC_ORIGIN` the URIs inside the HLS playlists are
root-relative, so one relay serves every host name viewers use;
`/playlist.m3u` lists all channels as absolute URLs built from the host the
viewer used, and `/` is a small status page. Peers outside private networks
are refused in the packaged launcher (they come in through the tunnel). `TVPI_RELAY_MAX_VARIANT_KBPS` hides variants above a bitrate (default:
all; the lowest variant always stays, even above the ceiling), and
`TVPI_RELAY_MAX_STREAMS` caps concurrent proxied segment transfers
(default 24; playlists use a separate pool of 8). Complete `/p/` segments (200 with a
`Content-Length`) are sent with `Cache-Control: public, max-age=600`; all
else is `no-store`. A CDN Cache Rule on the tunnel hostname that excludes
`.m3u8` and respects origin cache headers then serves repeats without
touching the home upload.

## Setup

You need a Cloudflare account and a machine on a **Polish home connection** that
is on whenever you want to watch.

1. Fork this repo.
2. Create your own D1 database and R2 bucket, and put your account ID, the
   database name and ID, and the bucket name into `worker/wrangler.jsonc`.
   Set `WORKER_ORIGIN` in `worker/src/entry.ts` to your Worker URL (the
   `/api/channels` catalog and discovery pages use it). Then, from `worker/`
   (Wrangler is a local dev dependency; needs Node.js 22.12 or newer):

   ```sh
   npm ci
   npx wrangler d1 migrations apply <database_name> --remote
   npx wrangler secret put PUSH_TOKEN
   npx wrangler deploy
   ```

   Give `PUSH_TOKEN` a random value; the pusher's `TVPI_PUSH_TOKEN` must
   match it.

3. Point the pusher at your Worker: change `WORKER_BASE` in
   `scripts/residential_push.py`.
4. On the home machine, put your `PUSH_TOKEN` into the `TVPI_PUSH_TOKEN`
   environment variable of the account that runs the pusher (a user
   environment variable on Windows, an `EnvironmentFile=` readable only by you
   under systemd), not on the command line where shell history keeps it. Then
   run `python3 scripts/residential_push.py` on a timer (Task Scheduler, cron
   or a systemd timer), about every 12 minutes, one run at a time. Needs
   Python 3.10 or newer (on Windows the command is usually `py -3` instead of
   `python3`).
5. Add `https://<your-worker>/playlist.m3u` to a native player on the same
   connection.
6. Optional, to watch from other networks: set the environment variable
   `TVPI_RELAY_PUBLIC_ORIGIN` to the tunnel's public URL (read at startup;
   restart the relay after changing it), then keep
   `scripts/residential_relay.py` running next to the pusher, point a tunnel
   at `127.0.0.1:8787`, and from `worker/` run
   `npx wrangler secret put RELAY_ORIGIN` with that same URL. See
   [Relay](#relay).

## Notes

- Logos in the table are channel-site favicons fetched at render time; the
  **Status** badges ping the Worker live via shields.io and may take a moment to
  refresh due to badge caching.
- TVP tokens are short-lived. The Worker serves a pushed manifest directly
  only for 15 minutes after the push; after that requests go through the
  fallback chain, which for geo-blocked channels (all except TVP Info) usually
  holds only old tokens. Those channels need the pusher running continuously.
- If `generate.py` can't get a fresh URL **and** has no cached one for a channel,
  it writes a placeholder stub so the rest of the playlist still builds.

## [License](LICENSE) <picture><source media="(prefers-color-scheme: dark)" srcset="https://github.com/github/github-mcp-server/blob/main/pkg/octicons/icons/law-dark.png"><source media="(prefers-color-scheme: light)" srcset="https://github.com/github/github-mcp-server/blob/main/pkg/octicons/icons/law-light.png"><img src="https://github.com/github/github-mcp-server/blob/main/pkg/octicons/icons/law-light.png" width="20" height="20" alt="law"></picture>

<a href="https://spdx.org/licenses/ISC"><picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/trvny/tvpi.svg?variant=branded&size=xm&mode=dark&theme=neutral&font=jetbrains-mono"><img alt="License" src="LICENSE"></picture></a>

## Other stuff

[![feeds](https://github.com/trvny/.github/blob/main/assets/profile/pin-feeds.svg)](https://github.com/trvny/feedseek) [![wam](https://github.com/trvny/.github/blob/main/assets/profile/pin-wambridge.svg)](https://github.com/travnie/wambridge)

## 💬 Quote from the drawer

<!-- markdownlint-disable MD033 -->
<!--STARTS_HERE_QUOTE_README-->
<i>❝When a wise man is advised of his errors, he will reflect on and improve his conduct. When his misconduct is pointed out, a foolish man will not only disregard the advice but rather repeat the same error. — Buddha❞</i>
<!--ENDS_HERE_QUOTE_README-->
<!-- markdownlint-enable MD033 -->

