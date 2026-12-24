[![Cloudflare](https://workers.cloudflare.com/built-with-cloudflare.svg)](https://cloudflare.com) <a href="https://deepwiki.com/trvny/tvpi"><picture><source srcset="https://img.shields.io/badge/DeepWiki-trvny%2Ftvpi-blue.svg?logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACwAAAAyCAYAAAAnWDnqAAAAAXNSR0IArs4c6QAAA05JREFUaEPtmUtyEzEQhtWTQyQLHNak2AB7ZnyXZMEjXMGeK/AIi+QuHrMnbChYY7MIh8g01fJoopFb0uhhEqqcbWTp06/uv1saEDv4O3n3dV60RfP947Mm9/SQc0ICFQgzfc4CYZoTPAswgSJCCUJUnAAoRHOAUOcATwbmVLWdGoH//PB8mnKqScAhsD0kYP3j/Yt5LPQe2KvcXmGvRHcDnpxfL2zOYJ1mFwrryWTz0advv1Ut4CJgf5uhDuDj5eUcAUoahrdY/56ebRWeraTjMt/00Sh3UDtjgHtQNHwcRGOC98BJEAEymycmYcWwOprTgcB6VZ5JK5TAJ+fXGLBm3FDAmn6oPPjR4rKCAoJCal2eAiQp2x0vxTPB3ALO2CRkwmDy5WohzBDwSEFKRwPbknEggCPB/imwrycgxX2NzoMCHhPkDwqYMr9tRcP5qNrMZHkVnOjRMWwLCcr8ohBVb1OMjxLwGCvjTikrsBOiA6fNyCrm8V1rP93iVPpwaE+gO0SsWmPiXB+jikdf6SizrT5qKasx5j8ABbHpFTx+vFXp9EnYQmLx02h1QTTrl6eDqxLnGjporxl3NL3agEvXdT0WmEost648sQOYAeJS9Q7bfUVoMGnjo4AZdUMQku50McDcMWcBPvr0SzbTAFDfvJqwLzgxwATnCgnp4wDl6Aa+Ax283gghmj+vj7feE2KBBRMW3FzOpLOADl0Isb5587h/U4gGvkt5v60Z1VLG8BhYjbzRwyQZemwAd6cCR5/XFWLYZRIMpX39AR0tjaGGiGzLVyhse5C9RKC6ai42ppWPKiBagOvaYk8lO7DajerabOZP46Lby5wKjw1HCRx7p9sVMOWGzb/vA1hwiWc6jm3MvQDTogQkiqIhJV0nBQBTU+3okKCFDy9WwferkHjtxib7t3xIUQtHxnIwtx4mpg26/HfwVNVDb4oI9RHmx5WGelRVlrtiw43zboCLaxv46AZeB3IlTkwouebTr1y2NjSpHz68WNFjHvupy3q8TFn3Hos2IAk4Ju5dCo8B3wP7VPr/FGaKiG+T+v+TQqIrOqMTL1VdWV1DdmcbO8KXBz6esmYWYKPwDL5b5FA1a0hwapHiom0r/cKaoqr+27/XcrS5UwSMbQAAAABJRU5ErkJggg==" type="image/svg+xml"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></picture></a>  
[![Cloudflare Pages](https://img.shields.io/badge/Cloudflare%20Pages-F38020?logo=cloudflarepages&logoColor=fff&style=flat)](https://bartek.lol/tv/)

# [TVP Live IPTV 📺](https://bartek.lol/tv/)

---

> ## ⚠️ Current state: plays for everyone only while the maintainer's laptop is on
>
> - The Worker addresses below play for anyone only while the maintainer's laptop runs the [relay](#relay), and only for a few viewers at once (all of it goes through one home upload). When the laptop is off, channels return 503: there are no backup sources.
> - TVP returns `GEOIP_FILTER_FAILED` (403) for infrastructure outside Poland, so GitHub Actions and Cloudflare cannot fetch any channel's streams.
> - Signed TVP addresses work only from the IP that fetched them; a request from a foreign IP invalidates the token for everyone. That is why the relay fetches the streams itself over a Polish home connection and passes the full video to viewers. Keep your own relay's address to yourself.
> - TVP's CDN allows only the origin `https://vod.tvp.pl` in CORS, so without the relay browsers will not play the streams. The relay sends `Access-Control-Allow-Origin: *`.
>
> Your own copy: the [self-hosted package](#self-hosted-package) on your own Polish home connection (no account, no Worker), or the full setup with the Worker (see [Configuration](#configuration)). A shared 24/7 runner ([issue #15](https://github.com/trvny/tvpi/issues/15)) would have to pass the video through itself, like the relay.

---

## Self-hosted package

[![Pobierz paczki](https://img.shields.io/badge/Pobierz%20paczki-238636?style=for-the-badge&logo=github&logoColor=white)](https://github.com/trvny/tvpi/releases/tag/tvpi-latest)

Download the package for your system and run it on a computer on a **Polish home connection**:

1. **Windows x64:** extract `tvpi-windows-x64.zip` and double-click `tvpi.exe` (first run: SmartScreen: "Więcej informacji" -> "Uruchom mimo to", then approve network access). **Linux x64/arm64** (glibc 2.35+, e.g. Ubuntu 22.04+, Debian 12+): extract `tvpi-linux-x64.tar.gz` / `tvpi-linux-arm64.tar.gz` and run `./tvpi`.
2. A page with links opens in the browser (it refreshes itself every 15 s; the public link appears after a few seconds). Open `playlist.m3u` from it in VLC, Kodi or another IPTV app that accepts a playlist address.

Three addresses with the same channels: `http://127.0.0.1:8787` (this computer), `http://<its LAN IP>:8787` (devices at home) and a public `https://<random>.trycloudflare.com` link from a [Cloudflare quick tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) (bundled `cloudflared`, no account; Cloudflare intends quick tunnels for testing and development). The public link changes on every start and everyone who has it can watch; viewers through it share a 10 Mb/s upload cap (`--max-mbps`), viewers at home are not capped. `--no-public` leaves only the home network. Flags: `--port 8787`, `--max-mbps 10` (0 = no cap), `--no-public`, `--no-browser`, `--cloudflared <path>`. Closing the window stops everything. Connections from outside private networks are refused (they arrive through the tunnel). The package is the [relay](#relay) (`scripts/tvpi_selfhost.py`) built with PyInstaller.

---

## Combined playlist

TVP channels as an M3U playlist. The Worker playlist carries stable `.m3u8` endpoints for every channel. These are the project maintainer's endpoints: read the state above before adding them to a player.

| Source | Base URL | State |
|--------|----------|-------|
| **Cloudflare Worker** [`playlist.m3u`](https://tvpi.bartek.lol/playlist.m3u) | `https://tvpi.bartek.lol` | works while the relay runs |

> TVP signs every HLS address with a short-lived token. Worker endpoints are stable: the master playlist is fetched from the relay on every channel open, so the token is fresh. No backup copies exist: tokens are IP-bound, so such copies would play for no one but the maintainer.

## Channels

| Logo | Channel | Worker | State |
|:---:|---|:---:|:---:|
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 1** | [m3u8](https://tvpi.bartek.lol/tvp1.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvp1.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvp1.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 2** | [m3u8](https://tvpi.bartek.lol/tvp2.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvp2.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvp2.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.info&sz=64" width="25" height="25"> | **TVP Info** | [m3u8](https://tvpi.bartek.lol/tvpinfo.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpinfo.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpinfo.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=sport.tvp.pl&sz=64" width="32" height="32"> | **TVP Sport** | [m3u8](https://tvpi.bartek.lol/tvpsport.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpsport.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpsport.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=dokument.tvp.pl&sz=64" width="25" height="25"> | **TVP Dokument** | [m3u8](https://tvpi.bartek.lol/tvpdokument.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpdokument.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpdokument.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=nauka.tvp.pl&sz=64" width="32" height="32"> | **TVP Nauka** | [m3u8](https://tvpi.bartek.lol/tvpnauka.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpnauka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpnauka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=rozrywka.tvp.pl&sz=64" width="25" height="25"> | **TVP Rozrywka** | [m3u8](https://tvpi.bartek.lol/tvprozrywka.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvprozrywka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvprozrywka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=historia.tvp.pl&sz=64" width="32" height="32"> | **TVP Historia** | [m3u8](https://tvpi.bartek.lol/tvphistoria.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvphistoria.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvphistoria.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="25" height="25"> | **TVP Muzyka i Koncerty** | [m3u8](https://tvpi.bartek.lol/tvpmuzyka.m3u8) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpmuzyka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpmuzyka.m3u) |

Badge **State** polls the Worker endpoint live. "Online" means the Worker answers, not that the stream will play for you.

Worker endpoints (GET/HEAD):

| Path | Serves |
|------|--------|
| `/`, `/playlist.m3u` | combined stable M3U with all channels |
| `/<slug>.m3u8` | master playlist from the relay; 503 with `Retry-After: 10` when the relay does not answer, no redirects, no stale manifests |
| `/<slug>.m3u` | single-channel stable playlist at the same path, for players that prefer a nested playlist |
| `/<slug>/p/*`, `/<slug>/x/*` | variants, segments, keys - no-script routes straight to the relay tunnel |
| `/api/channels` | JSON channel catalog |
| `/robots.txt`, `/index.md`, `/llms.txt`, `/llms-full.txt`, `/openapi.json`, `/.well-known/api-catalog`, `/.well-known/ard.json` | discovery documents |

## How it works

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=fff&style=flat)](https://www.python.org/)

1. A computer on a Polish home connection runs the relay (`scripts/residential_relay.py`; TVP stream resolution lives in `scripts/tvp_hls.py`) and the Cloudflare tunnel `tvpi-relay`.
2. The player opens `https://tvpi.bartek.lol/<slug>.m3u8`. The Worker fetches the master from the relay through the private `RELAY` binding, and the relay takes a fresh signed address from the TVP API.
3. Variants, segments and keys (`/<slug>/p/*`, `/<slug>/x/*`) go from the same host straight to the relay, bypassing the Worker.

```
IPTV player
   │  GET /<slug>.m3u8
   ▼
Worker (tvpi.bartek.lol, master only) ──► relay (RELAY binding) ──► API vod.tvp.pl
   │                                          ▲        (Polish home IP)
   ▼                                          │
Player ──► /<slug>/p/…  ──► no-script route + Cache Rule ──► tunnel tvpi-relay
```

The Worker does not resolve tokens and has no data store: it serves the catalog, M3U playlists, discovery documents and masters from the relay.

### relay

`scripts/residential_relay.py` runs on the home computer and passes every playlist and segment through that connection, so viewers pointed at the relay never contact tvp.pl and cannot burn tokens. Public relay addresses carry no tokens (`/<slug>.m3u8`, `/<slug>/p/<path>`, `/<slug>/x/<id>`); only `https://*.tvp.pl` is fetched (plus `https://*.cdn.emitel.pl`, which serves TVP Sport), and upstream redirects are followed at most twice, only to allowlisted hosts (Emitel answers TVP Sport segments with a 307). Everything sits under one host, `https://tvpi.bartek.lol`, with no redirects to another.

The master (`/<slug>.m3u8`) goes through the Worker and its `RELAY` binding (VPC Service, loopback 8787). Variants, segments and keys (`/<slug>/p/*`, `/<slug>/x/*`) bypass the Worker: the host has a Cloudflare CNAME to the `tvpi-relay` tunnel (ingress `tvpi.bartek.lol` -> `http://127.0.0.1:8787`), and no-script Worker routes for those paths disable the Worker (a Cache Rule caches the segments). Media therefore does not count against the daily Worker request limit (a cache hit counts too, so caching inside the Worker does not help). No-script routes exist only in Cloudflare, not in `wrangler.jsonc`: a new channel needs two routes (`tvpi.bartek.lol/<slug>/p/*` and `/<slug>/x/*`) added by hand. Addresses saved by an older relay are rebased by the Worker onto the main host. When the relay is off, channels return 503.

Each viewer costs 1.5-8.4 Mb/s of upload, depending on the variant the player picks (TVP Info: 1080p is 8.4 Mb/s).

| Env var | Default | Effect |
|---------|---------|--------|
| `TVPI_RELAY_PUBLIC_ORIGIN` | none | absolute origin written into HLS playlists; set `https://tvpi.bartek.lol` or leave empty. Empty = root-relative URIs, so one relay serves any host name viewers use; `/playlist.m3u` then lists all channels as absolute addresses built from the host the viewer used |
| `TVPI_RELAY_HOST` | `127.0.0.1` | bind address |
| `TVPI_RELAY_PORT` | `8787` | bind port; behind the Worker, changing host or port also means changing `RELAY_PRIVATE_ORIGIN` in `worker/src/entry.ts` (redeploy) and the tunnel ingress |
| `TVPI_RELAY_MAX_MBPS` | `0` (no cap) | caps the combined stream to all remote viewers; players drop to a lower quality instead of saturating the home upload. Loopback/LAN viewers without a `Cf-Connecting-Ip` or `X-TVPI-Remote: 1` header use no upload and are never capped |
| `TVPI_RELAY_MAX_VARIANT_KBPS` | `0` (keep all) | hides variants above this bitrate; the lowest variant always stays, even above the limit |
| `TVPI_RELAY_MAX_STREAMS` | `24` | concurrent upstream segment transfers; playlists have a separate pool of 8 |

The relay's own `/` (status page), `/playlist.m3u` and `/healthz` (200 `ok`) answer on its bind address, e.g. `http://127.0.0.1:8787/healthz`; `tvpi.bartek.lol` has no `/healthz`.

Full segments from `/p/` (200 with `Content-Length`) go out with `Cache-Control: public, max-age=600`, everything else with `no-store`; a CDN cache rule on the tunnel host that skips `.m3u8` and respects origin headers then serves repeats without home upload.

Logging: once a minute, while someone is watching, the relay appends an `egress ...` line and, below it, `clients N: ...` - who pulled which channels (label, player name, channels, Mb/s) or only `probing` (a player that fetched masters but no segment, e.g. an IPTV app loading a whole playlist). The label is 4 characters of a salted address hash, random per run (`lan-` prefix for LAN viewers), so the address reaches neither the log nor memory, and labels change after a restart. The player name is the first `User-Agent` token. A `master served to <label> <player>` log entry is the same kind.

When TVP moves a channel to a new product id (TVP Sport has), the relay stops resolving it and looks for a new id by name in `https://vod.tvp.pl/api/products/lives?platform=BROWSER` (list cached 10 min; a failed fetch is retried after 60 s). The new id is kept only once the channel actually resolves with it (`LIVE_TITLES` in `scripts/tvp_hls.py`).

## Configuration

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=fff&style=flat-square)](https://www.typescriptlang.org/)

Needs a Cloudflare account and a computer on a **Polish home connection**, on whenever you want to watch.

1. Fork the repository.
2. Put your account ID in `worker/wrangler.jsonc`, set `routes` to your host and `WORKER_ORIGIN` in `worker/src/entry.ts` to your Worker's address (used by the `/api/channels` catalog and the description pages). Then in `worker/` (Wrangler is a local dev dependency; requires Node.js 22.12 or newer):

   ```sh
   npm ci
   npx wrangler deploy
   ```

3. On the home computer run the relay: `python3 scripts/residential_relay.py` (Python 3.10+; on Windows usually `py -3`) with `TVPI_RELAY_PUBLIC_ORIGIN=https://<your-host>`, plus a Cloudflare tunnel to its port 8787.
4. In Cloudflare: VPC binding `RELAY` to that tunnel (`vpc_services` in `wrangler.jsonc`), CNAME of the host to the tunnel, and no-script routes `<host>/<slug>/p/*` and `<host>/<slug>/x/*` for every channel. Details: [relay](#relay).
5. Add `https://<your-worker>/playlist.m3u` to your player.

## Notes

- Logos in the table are the channel sites' favicons, fetched at render time. The **State** badge polls the Worker via shields.io and can refresh late because of cache.

## [License](LICENSE)

<a href="https://spdx.org/licenses/ISC"><picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/trvny/tvpi.svg?variant=branded&size=xm&mode=dark&theme=neutral&font=jetbrains-mono"><img alt="License" src="LICENSE"></picture></a>

## Other projects

[![feeds](https://github.com/trvny/.github/blob/main/assets/profile/pin-feeds.svg)](https://github.com/trvny/feedseek) [![wam](https://github.com/trvny/.github/blob/main/assets/profile/pin-wambridge.svg)](https://github.com/travnie/wambridge)

## 💬 Cytat z szuflady

<!-- markdownlint-disable MD033 -->
<!--STARTS_HERE_QUOTE_README-->
<i>❝The first Apple computer ever made by Steve Jobs and Steve Wozniak was made from old parts they collected for free from their staff!❞</i>
<!--ENDS_HERE_QUOTE_README-->
<!-- markdownlint-enable MD033 -->

