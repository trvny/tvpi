[![Cloudflare](https://workers.cloudflare.com/built-with-cloudflare.svg)](https://cloudflare.com) <a href="https://deepwiki.com/trvny/tvpi"><picture><source srcset="https://img.shields.io/badge/DeepWiki-trvny%2Ftvpi-blue.svg?logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACwAAAAyCAYAAAAnWDnqAAAAAXNSR0IArs4c6QAAA05JREFUaEPtmUtyEzEQhtWTQyQLHNak2AB7ZnyXZMEjXMGeK/AIi+QuHrMnbChYY7MIh8g01fJoopFb0uhhEqqcbWTp06/uv1saEDv4O3n3dV60RfP947Mm9/SQc0ICFQgzfc4CYZoTPAswgSJCCUJUnAAoRHOAUOcATwbmVLWdGoH//PB8mnKqScAhsD0kYP3j/Yt5LPQe2KvcXmGvRHcDnpxfL2zOYJ1mFwrryWTz0advv1Ut4CJgf5uhDuDj5eUcAUoahrdY/56ebRWeraTjMt/00Sh3UDtjgHtQNHwcRGOC98BJEAEymycmYcWwOprTgcB6VZ5JK5TAJ+fXGLBm3FDAmn6oPPjR4rKCAoJCal2eAiQp2x0vxTPB3ALO2CRkwmDy5WohzBDwSEFKRwPbknEggCPB/imwrycgxX2NzoMCHhPkDwqYMr9tRcP5qNrMZHkVnOjRMWwLCcr8ohBVb1OMjxLwGCvjTikrsBOiA6fNyCrm8V1rP93iVPpwaE+gO0SsWmPiXB+jikdf6SizrT5qKasx5j8ABbHpFTx+vFXp9EnYQmLx02h1QTTrl6eDqxLnGjporxl3NL3agEvXdT0WmEost648sQOYAeJS9Q7bfUVoMGnjo4AZdUMQku50McDcMWcBPvr0SzbTAFDfvJqwLzgxwATnCgnp4wDl6Aa+Ax283gghmj+vj7feE2KBBRMW3FzOpLOADl0Isb5587h/U4gGvkt5v60Z1VLG8BhYjbzRwyQZemwAd6cCR5/XFWLYZRIMpX39AR0tjaGGiGzLVyhse5C9RKC6ai42ppWPKiBagOvaYk8lO7DajerabOZP46Lby5wKjw1HCRx7p9sVMOWGzb/vA1hwiWc6jm3MvQDTogQkiqIhJV0nBQBTU+3okKCFDy9WwferkHjtxib7t3xIUQtHxnIwtx4mpg26/HfwVNVDb4oI9RHmx5WGelRVlrtiw43zboCLaxv46AZeB3IlTkwouebTr1y2NjSpHz68WNFjHvupy3q8TFn3Hos2IAk4Ju5dCo8B3wP7VPr/FGaKiG+T+v+TQqIrOqMTL1VdWV1DdmcbO8KXBz6esmYWYKPwDL5b5FA1a0hwapHiom0r/cKaoqr+27/XcrS5UwSMbQAAAABJRU5ErkJggg==" type="image/svg+xml"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></picture></a>  
[![Cloudflare Workers](https://img.shields.io/badge/Cloudflare%20Workers-F38020?logo=cloudflareworkers&logoColor=fff&style=flat)](https://tvpi.bartek.lol) [![Cloudflare Pages](https://img.shields.io/badge/Cloudflare%20Pages-F38020?logo=cloudflarepages&logoColor=fff&style=flat)](https://bartek.lol/tv/)

# [TVP Live IPTV 📺](https://bartek.lol/tv/)

---

> ## ⚠️ Bieżący stan: działa dla wszystkich tylko przy włączonym laptopie opiekuna
>
> **Adresy Workera poniżej grają u każdego tylko wtedy, gdy laptop opiekuna
> uruchamia [relay](#relay)**, i tylko dla kilku widzów naraz (całość idzie
> przez jeden domowy upload). Gdy laptop jest wyłączony, kanały zwracają 503:
> nie ma żadnych zapasowych źródeł.
>
> - TVP zwraca `GEOIP_FILTER_FAILED` (403) dla infrastruktury spoza Polski, więc
>   GitHub Actions i Cloudflare nie mogą pobrać streamów żadnego kanału.
> - Podpisane adresy TVP działają tylko z IP, które je pobrało; żądanie z obcego
>   IP unieważnia token dla wszystkich. Dlatego relay sam pobiera streamy z
>   polskiego łącza domowego i przekazuje widzom całe wideo. Adres własnego
>   relaya trzymaj dla siebie.
> - CDN TVP dopuszcza w CORS tylko origin `https://vod.tvp.pl`, więc bez relaya
>   przeglądarki nie odtworzą streamów. Relay wysyła
>   `Access-Control-Allow-Origin: *`.
>
> Własną kopię daje [paczka do samodzielnego uruchomienia](#oglądanie-z-własnego-łącza-domowego)
> na własnym polskim łączu domowym (bez konta i bez Workera) albo pełna
> konfiguracja z Workerem (zobacz [Konfiguracja](#konfiguracja)). Wspólny
> runner 24/7 ([issue #15](https://github.com/trvny/tvpi/issues/15)) musiałby,
> tak jak relay, przekazywać też samo wideo.

---

## Oglądanie z własnego łącza domowego

[![Pobierz paczki](https://img.shields.io/badge/Pobierz%20paczki-238636?style=for-the-badge&logo=github&logoColor=white)](https://github.com/trvny/tvpi/releases/tag/tvpi-latest)

Pobierz paczkę dla swojego systemu i uruchom ją na komputerze podłączonym do **polskiego łącza domowego**:

1. **Windows x64:** rozpakuj `tvpi-windows-x64.zip` i kliknij dwa razy
   `tvpi.exe` (za pierwszym razem SmartScreen: „Więcej informacji” ->
   „Uruchom mimo to”, potem zgoda na dostęp do sieci). **Linux x64/arm64**
   (glibc 2.35+, np. Ubuntu 22.04+): rozpakuj archiwum i uruchom `./tvpi`.
2. Otworzy się strona z linkami (sama się odświeża; link publiczny pojawia
   się po kilku sekundach); otwórz z niej `playlist.m3u` w VLC, Kodi albo
   innej aplikacji IPTV, która przyjmuje adres playlisty.

Dostajesz trzy adresy z tymi samymi kanałami: `http://127.0.0.1:8787` (ten
komputer), `http://<jego IP w sieci lokalnej>:8787` (urządzenia w domu) i
publiczny link `https://<losowy>.trycloudflare.com` z
[quick tunnelu Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
(dołączony `cloudflared`, bez konta; Cloudflare przeznacza quick tunnele do
testów i developmentu). Link publiczny zmienia się przy każdym starcie i
ogląda każdy, kto go ma; widzowie przez niego dzielą limit 10 Mb/s uploadu
(`--max-mbps`), widzowie w domu nie mają limitu. `--no-public` zostawia tylko
sieć domową. Zamknięcie okna wyłącza wszystko. Paczka to [relay](#relay)
(`scripts/tvpi_selfhost.py`) zbudowany PyInstallerem.

---

## Zbiorcza playlista

Kanały TVP jako playlista M3U. Playlista Workera zawiera stabilne endpointy
`.m3u8` dla każdego kanału. To endpointy opiekuna projektu: przed dodaniem ich
do odtwarzacza przeczytaj stan powyżej.

| Źródło | Bazowy URL | Stan |
|--------|------------|------|
| **Cloudflare Worker** [`playlist.m3u`](https://tvpi.bartek.lol/playlist.m3u) | `https://tvpi.bartek.lol` | działa, gdy działa relay |

> TVP podpisuje każdy adres HLS krótkotrwałym tokenem. Endpointy Workera są
> stałe: master playlista jest pobierana z relaya przy każdym otwarciu kanału,
> więc token jest świeży. Dawne źródła (pliki Raw z GitHub Actions, push
> manifestów do D1 i R2) usunięto: tokeny są wiązane z IP, więc takie kopie nie
> grały nikomu poza opiekunem.

## Kanały

| Logo | Kanał | Worker | Stan |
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

Badge **Stan** odpytuje endpoint Workera na żywo. „Online” znaczy, że Worker
odpowiada, a nie że stream u Ciebie zagra.

Linki Workera są endpointami `.m3u8` (master playlista z relaya). Gdy relay nie
odpowiada, zwracają **503** z `Retry-After: 10`, bez przekierowań i bez starych
manifestów. Zwykłe playlisty `.m3u` dla pojedynczych kanałów istnieją pod tymi
samymi ścieżkami dla odtwarzaczy preferujących playlistę zagnieżdżoną.

## Jak to działa

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=fff&style=flat)](https://www.python.org/)
1. Komputer na polskim łączu domowym uruchamia relay (`scripts/residential_relay.py`;
   rozwiązywanie streamów TVP jest w `scripts/tvp_hls.py`) oraz tunel Cloudflare
   `tvpi-relay`.
2. Odtwarzacz otwiera `https://tvpi.bartek.lol/<slug>.m3u8`. Worker pobiera
   master z relaya przez prywatny binding `RELAY`, a relay bierze świeży,
   podpisany adres z API TVP.
3. Warianty, segmenty i klucze (`/<slug>/p/*`, `/<slug>/x/*`) idą z tego samego
   hosta prosto do relaya, z pominięciem Workera.

```
Odtwarzacz IPTV
   │  GET /<slug>.m3u8
   ▼
Worker (tvpi.bartek.lol, tylko master) ──► relay (binding RELAY) ──► API vod.tvp.pl
   │                                          ▲        (polskie IP domowe)
   ▼                                          │
Odtwarzacz ──► /<slug>/p/…  ──► trasa bez skryptu + Cache Rule ──► tunel tvpi-relay
```

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=fff&style=flat-square)](https://www.typescriptlang.org/)
Worker nie rozwiązuje tokenów i nie ma magazynu danych: serwuje katalog,
playlisty M3U, dokumenty discovery oraz masterowie z relaya.

### Relay

`scripts/residential_relay.py` działa na domowym komputerze i
przepuszcza przez to łącze każdą playlistę i segment, więc widzowie
skierowani do relaya nie łączą się z tvp.pl i nie mogą spalić tokenów.
Publiczne adresy relaya nie zawierają tokenów (`/<slug>.m3u8`,
`/<slug>/p/<ścieżka>`, `/<slug>/x/<id>`); pobierane jest tylko
`https://*.tvp.pl` (oraz `https://*.cdn.emitel.pl`, skąd gra TVP Sport), a przekierowania z upstreamu nie są wykonywane. Wszystko jest pod jednym hostem `https://tvpi.bartek.lol`, bez przekierowań na
drugi. Master (`/<slug>.m3u8`) idzie przez Workera i jego binding `RELAY` (VPC
Service, loopback 8787). Warianty, segmenty i klucze (`/<slug>/p/*`,
`/<slug>/x/*`) omijają Workera: host ma w Cloudflare CNAME na tunel
`tvpi-relay` (ingress `tvpi.bartek.lol` → `http://127.0.0.1:8787`), a trasy
Workers bez skryptu dla tych ścieżek wyłączają Workera (Cache Rule cache'uje
segmenty). Dzięki temu media nie liczą się do dziennego limitu requestów
Workers (cache hit też się liczy, więc samo cache'owanie w Workerze nie
pomaga). Trasy bez skryptu istnieją tylko w Cloudflare, nie w
`wrangler.jsonc`: nowy kanał wymaga dwóch tras (`tvpi.bartek.lol/<slug>/p/*`
i `/<slug>/x/*`) dodanych ręcznie. Ustaw `TVPI_RELAY_PUBLIC_ORIGIN=https://tvpi.bartek.lol`
albo zostaw puste. Adresy zapisane przez starszy relay Worker przepisuje na
host główny. Gdy relay jest wyłączony, kanały zwracają 503. Każdy widz to
1,5–8,4 Mb/s uploadu, zależnie od wariantu wybranego przez odtwarzacz (TVP
Info: 1080p to 8,4 Mb/s). `TVPI_RELAY_MAX_MBPS` ogranicza łączny strumień do
wszystkich zdalnych widzów (domyślnie bez limitu; widzowie z loopbacka lub
sieci lokalnej bez nagłówka `Cf-Connecting-Ip` lub `X-TVPI-Remote: 1` nie zużywają uploadu i nie mają
limitu); odtwarzacze schodzą wtedy na niższą jakość, zamiast zapychać domowe
łącze. Bez `TVPI_RELAY_PUBLIC_ORIGIN` adresy wewnątrz playlist HLS są
względne wobec katalogu głównego, więc jeden relay obsługuje każdą nazwę hosta,
której używają widzowie; `/playlist.m3u` zawiera wszystkie kanały jako
bezwzględne adresy zbudowane z hosta, którego użył widz, a `/` to prosta
strona stanu. W spakowanym launcherze połączenia spoza sieci prywatnych są
odrzucane (przychodzą przez tunel). `TVPI_RELAY_MAX_VARIANT_KBPS` ukrywa
warianty powyżej danego bitrate (domyślnie wszystkie; najniższy wariant
zostaje zawsze, nawet ponad limitem), a `TVPI_RELAY_MAX_STREAMS` ogranicza
równoległe przesyłanie segmentów (domyślnie 24; playlisty mają osobną pulę 8). Pełne
segmenty z `/p/` (200 z `Content-Length`) idą z
`Cache-Control: public, max-age=600`, wszystko inne z `no-store`. Reguła cache
CDN na hoście tunelu, która pomija `.m3u8` i respektuje nagłówki z originu,
obsługuje wtedy powtórki bez domowego uploadu.

Co minutę, gdy ktoś ogląda, relay dopisuje do logu linię `egress ...`, a pod nią
`clients N: ...`: kto pobierał które kanały (etykieta, nazwa odtwarzacza,
kanały, Mb/s) albo tylko `probing` (odtwarzacz, który pobrał mastery, ale żadnego
segmentu, np. IPTV wczytujące całą playlistę). Etykieta to 4 znaki skrótu
adresu z solą losową dla danego uruchomienia (`lan-` przed nią dla widzów
z sieci lokalnej), więc adres nie trafia do logu ani do pamięci, a po restarcie
etykiety są inne. Nazwa odtwarzacza to pierwszy token `User-Agent`. Wpis `master served to
<etykieta> <odtwarzacz>` w logu jest tego samego rodzaju.

Gdy TVP przeniesie kanał pod nowe id produktu (tak było z TVP Sport), relay
przestaje go rozwiązywać i raz na 10 minut szuka nowego id po nazwie na liście
`vod.tvp.pl/api/products/lives`. Nowe id zapamiętuje dopiero wtedy, gdy kanał
faktycznie się z nim rozwiąże (`LIVE_TITLES` w `scripts/tvp_hls.py`).

## Konfiguracja

Potrzebne jest konto Cloudflare i komputer na **polskim łączu domowym**, włączony
zawsze wtedy, gdy chcesz oglądać.

1. Zrób fork repozytorium.
2. Wpisz swoje account ID w `worker/wrangler.jsonc`, ustaw `routes` na swój host
   i `WORKER_ORIGIN` w `worker/src/entry.ts` na adres swojego Workera
   (korzystają z niego katalog `/api/channels` i strony opisowe). Potem w
   katalogu `worker/` (Wrangler jest lokalną zależnością deweloperską; wymaga
   Node.js 22.12 lub nowszego):

   ```sh
   npm ci
   npx wrangler deploy
   ```

3. Na komputerze domowym uruchom relay: `python3 scripts/residential_relay.py`
   (Python 3.10+; w Windows zwykle `py -3`) ze zmienną
   `TVPI_RELAY_PUBLIC_ORIGIN=https://<twój-host>`, oraz tunel Cloudflare do jego
   portu 8787.
4. W Cloudflare: binding VPC `RELAY` do tego tunelu (`vpc_services` w
   `wrangler.jsonc`), CNAME hosta na tunel i trasy bez skryptu
   `<host>/<slug>/p/*` oraz `<host>/<slug>/x/*` dla każdego kanału. Szczegóły:
   [Relay](#relay).
5. Dodaj `https://<twój-worker>/playlist.m3u` do odtwarzacza.

## Uwagi

- Logotypy w tabeli są faviconami stron kanałów pobieranymi podczas renderowania.
  Badge **Stan** odpytuje Workera przez shields.io i może odświeżać się z
  opóźnieniem z powodu cache.
- Tokeny TVP są krótkotrwałe i związane z IP, więc nie ma zapasowych kopii: gdy
  relay jest wyłączony, kanały zwracają 503.

## [Licencja](LICENSE)

<a href="https://spdx.org/licenses/ISC"><picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/trvny/tvpi.svg?variant=branded&size=xm&mode=dark&theme=neutral&font=jetbrains-mono"><img alt="License" src="LICENSE"></picture></a>

## Inne rzeczy

[![feeds](https://github.com/trvny/.github/blob/main/assets/profile/pin-feeds.svg)](https://github.com/trvny/feedseek) [![wam](https://github.com/trvny/.github/blob/main/assets/profile/pin-wambridge.svg)](https://github.com/travnie/wambridge)

## 💬 Cytat z szuflady

<!-- markdownlint-disable MD033 -->
<!--STARTS_HERE_QUOTE_README-->
<i>❝The Space Shuttle never flew on new year’s day or eve because its computers couldn’t handle a year rollover.❞</i>
<!--ENDS_HERE_QUOTE_README-->
<!-- markdownlint-enable MD033 -->

