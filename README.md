[![Cloudflare](https://workers.cloudflare.com/built-with-cloudflare.svg)](https://cloudflare.com) [![refresh](https://github.com/trvny/tvpi/actions/workflows/refresh.yml/badge.svg)](https://github.com/trvny/tvpi/actions/workflows/refresh.yml) <a href="https://deepwiki.com/trvny/tvpi"><picture><source srcset="https://img.shields.io/badge/DeepWiki-trvny%2Ftvpi-blue.svg?logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACwAAAAyCAYAAAAnWDnqAAAAAXNSR0IArs4c6QAAA05JREFUaEPtmUtyEzEQhtWTQyQLHNak2AB7ZnyXZMEjXMGeK/AIi+QuHrMnbChYY7MIh8g01fJoopFb0uhhEqqcbWTp06/uv1saEDv4O3n3dV60RfP947Mm9/SQc0ICFQgzfc4CYZoTPAswgSJCCUJUnAAoRHOAUOcATwbmVLWdGoH//PB8mnKqScAhsD0kYP3j/Yt5LPQe2KvcXmGvRHcDnpxfL2zOYJ1mFwrryWTz0advv1Ut4CJgf5uhDuDj5eUcAUoahrdY/56ebRWeraTjMt/00Sh3UDtjgHtQNHwcRGOC98BJEAEymycmYcWwOprTgcB6VZ5JK5TAJ+fXGLBm3FDAmn6oPPjR4rKCAoJCal2eAiQp2x0vxTPB3ALO2CRkwmDy5WohzBDwSEFKRwPbknEggCPB/imwrycgxX2NzoMCHhPkDwqYMr9tRcP5qNrMZHkVnOjRMWwLCcr8ohBVb1OMjxLwGCvjTikrsBOiA6fNyCrm8V1rP93iVPpwaE+gO0SsWmPiXB+jikdf6SizrT5qKasx5j8ABbHpFTx+vFXp9EnYQmLx02h1QTTrl6eDqxLnGjporxl3NL3agEvXdT0WmEost648sQOYAeJS9Q7bfUVoMGnjo4AZdUMQku50McDcMWcBPvr0SzbTAFDfvJqwLzgxwATnCgnp4wDl6Aa+Ax283gghmj+vj7feE2KBBRMW3FzOpLOADl0Isb5587h/U4gGvkt5v60Z1VLG8BhYjbzRwyQZemwAd6cCR5/XFWLYZRIMpX39AR0tjaGGiGzLVyhse5C9RKC6ai42ppWPKiBagOvaYk8lO7DajerabOZP46Lby5wKjw1HCRx7p9sVMOWGzb/vA1hwiWc6jm3MvQDTogQkiqIhJV0nBQBTU+3okKCFDy9WwferkHjtxib7t3xIUQtHxnIwtx4mpg26/HfwVNVDb4oI9RHmx5WGelRVlrtiw43zboCLaxv46AZeB3IlTkwouebTr1y2NjSpHz68WNFjHvupy3q8TFn3Hos2IAk4Ju5dCo8B3wP7VPr/FGaKiG+T+v+TQqIrOqMTL1VdWV1DdmcbO8KXBz6esmYWYKPwDL5b5FA1a0hwapHiom0r/cKaoqr+27/XcrS5UwSMbQAAAABJRU5ErkJggg==" type="image/svg+xml"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></picture></a>  
[![Cloudflare Workers](https://img.shields.io/badge/Cloudflare%20Workers-F38020?logo=cloudflareworkers&logoColor=fff&style=flat)](https://tvpi.bartek.lol) [![Cloudflare Pages](https://img.shields.io/badge/Cloudflare%20Pages-F38020?logo=cloudflarepages&logoColor=fff&style=flat)](https://bartek.lol/tv/)

# [TVP Live IPTV 📺](https://bartek.lol/tv/)

---

> ## ⚠️ Bieżący stan: działa dla wszystkich tylko przy włączonym laptopie opiekuna
>
> **Adresy Workera poniżej grają u każdego tylko wtedy, gdy laptop opiekuna
> uruchamia [relay](#relay)**, i tylko dla kilku widzów naraz (całość idzie
> przez jeden domowy upload). Gdy laptop jest wyłączony, pusher też stoi, a
> Worker idzie zwykłą ścieżką (ostatni wysłany manifest przez maks. 15 min,
> potem łańcuch fallbacków); to działało wyłącznie z łącza pushera; jedyny test
> z innej sieci (telefon opiekuna) nie zagrał.
>
> - TVP zwraca `GEOIP_FILTER_FAILED` (403) dla infrastruktury spoza Polski, więc
>   GitHub Actions i Cloudflare nie mogą same pobrać tokenów dla żadnego kanału
>   poza TVP Info (API go nie blokuje; czy adres TVP Info pobrany przez
>   Cloudflare zagra u widzów, nie sprawdzono). Komputer na
>   polskim łączu domowym uruchamia `scripts/residential_push.py` i wysyła
>   świeże manifesty HLS do Workera.
> - Podpisane adresy TVP z tych manifestów działały tylko z IP pushera. Żądanie
>   z zablokowanego IP (Cloudflare) unieważniło też bieżący token dla IP
>   pushera, aż do następnego wysłania. Adres własnego Workera trzymaj dla
>   siebie: cudze próby mogą zepsuć odtwarzanie także Tobie.
> - Bez relaya przeglądarki nie odtworzą streamów: CDN TVP dopuszcza tylko
>   origin `https://vod.tvp.pl` (CORS). Relay wysyła
>   `Access-Control-Allow-Origin: *`.
> - Blokowane kanały opiekuna działają tylko wtedy, gdy jego laptop uruchamia
>   pusher albo relay.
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

Kanały TVP jako playlisty M3U. Playlista Workera zawiera stabilne endpointy
`.m3u8` dla każdego kanału; każdy udostępnia ostatnio wysłany manifest, gdy
odtwarzacz otworzy kanał. To endpointy opiekuna projektu: przed dodaniem ich do
odtwarzacza przeczytaj stan powyżej.

| Źródło | Bazowy URL | Odświeżanie | Stan |
|--------|------------|-------------|------|
| **Cloudflare Worker** [`playlist.m3u`](https://tvpi.bartek.lol/playlist.m3u) | `https://tvpi.bartek.lol` | przy każdym wysłaniu z łącza domowego | działa, gdy działa pusher |
| **GitHub Raw** [`playlist.m3u`](https://raw.githubusercontent.com/trvny/tvpi/main/streams/playlist.m3u) | `https://raw.githubusercontent.com/trvny/tvpi/main/streams/` | brak (harmonogram Actions wyłączony) | nieaktualny snapshot |

> TVP podpisuje każdy adres HLS krótkotrwałym tokenem. Endpointy Workera są
> stałe, a pusher podmienia stojący za nimi manifest. Surowe pliki zapisywał
> `generate.py` w GitHub Actions; TVP blokuje te runnery, więc harmonogram w
> `refresh.yml` jest wyłączony, a pliki nie są już odświeżane.

## Kanały

| Logo | Kanał | Worker | Kopia Raw | Stan |
|:---:|---|:---:|:---:|:---:|
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 1** | [m3u8](https://tvpi.bartek.lol/tvp1.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvp1.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvp1.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvp1.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="32" height="32"> | **TVP 2** | [m3u8](https://tvpi.bartek.lol/tvp2.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvp2.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvp2.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvp2.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.info&sz=64" width="25" height="25"> | **TVP Info** | [m3u8](https://tvpi.bartek.lol/tvpinfo.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpinfo.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpinfo.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpinfo.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=sport.tvp.pl&sz=64" width="32" height="32"> | **TVP Sport** | [m3u8](https://tvpi.bartek.lol/tvpsport.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpsport.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpsport.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpsport.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=dokument.tvp.pl&sz=64" width="25" height="25"> | **TVP Dokument** | [m3u8](https://tvpi.bartek.lol/tvpdokument.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpdokument.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpdokument.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpdokument.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=nauka.tvp.pl&sz=64" width="32" height="32"> | **TVP Nauka** | [m3u8](https://tvpi.bartek.lol/tvpnauka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpnauka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpnauka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpnauka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=rozrywka.tvp.pl&sz=64" width="25" height="25"> | **TVP Rozrywka** | [m3u8](https://tvpi.bartek.lol/tvprozrywka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvprozrywka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvprozrywka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvprozrywka.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=historia.tvp.pl&sz=64" width="32" height="32"> | **TVP Historia** | [m3u8](https://tvpi.bartek.lol/tvphistoria.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvphistoria.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvphistoria.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvphistoria.m3u) |
| <img src="https://www.google.com/s2/favicons?domain=tvp.pl&sz=64" width="25" height="25"> | **TVP Muzyka i Koncerty** | [m3u8](https://tvpi.bartek.lol/tvpmuzyka.m3u8) | [m3u](https://raw.githubusercontent.com/trvny/tvpi/main/streams/tvpmuzyka.m3u) | [![status](https://img.shields.io/website?url=https%3A%2F%2Ftvpi.bartek.lol%2Ftvpmuzyka.m3u&up_message=online&down_message=offline&label=&logo=cloudflareworkers&logoColor=white)](https://tvpi.bartek.lol/tvpmuzyka.m3u) |

Badge **Stan** odpytuje endpoint Workera na żywo. „Online” znaczy, że Worker
odpowiada, a nie że stream u Ciebie zagra.

Linki Workera są endpointami `.m3u8`. Jeśli manifest został wysłany w ciągu
ostatnich 15 minut, Worker udostępnia go bezpośrednio (`X-Source: push-manifest`);
w przeciwnym razie przechodzi łańcuch awaryjny (cache colo → API TVP na żywo,
zablokowane geograficznie dla większości kanałów → URL last-known-good z D1 →
kopia GitHub Raw → kopia R2) i robi **przekierowanie 302** do pierwszego
znalezionego adresu, który mógł już wygasnąć, albo zwraca 503, gdy nic nie
znajdzie. Zwykłe playlisty `.m3u` dla
pojedynczych kanałów nadal istnieją pod tymi samymi ścieżkami dla odtwarzaczy
preferujących playlistę zagnieżdżoną.

## Jak to działa

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=fff&style=flat)](https://www.python.org/)  
Ścieżka przez łącze domowe (jedyna, która obecnie działa):
1. Komputer na polskim łączu domowym uruchamia `scripts/residential_push.py`
   według harmonogramu, mniej więcej co 12 minut.
2. Skrypt pobiera z API TVP świeże, podpisane adresy HLS, sprawdza, czy ładuje
   się segment wideo, normalizuje manifesty i wysyła je `POST` na `/push/<slug>`
   Workera (uwierzytelnienie przez `PUSH_TOKEN`).
3. Worker zapisuje podpisany URL w D1 (last-known-good), a znormalizowany
   manifest w R2.
4. Odtwarzacz na tym samym łączu co pusher otwiera endpoint `.m3u8` Workera i
   dostaje najnowszy manifest.

```
Pusher na polskim IP domowym (co ~12 min)
        │
        ▼
   API vod.tvp.pl  ──►  podpisane URL-e HLS (krótkie, w praktyce związane z IP)
        │
        ▼
   POST /push/<slug>  ──►  Worker (D1 + R2)
        │
        ▼
   https://<twój-worker>/<slug>.m3u8
        │
        ▼
   Twój odtwarzacz IPTV 🎬 (to samo łącze co pusher)
```

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=fff&style=flat-square)](https://www.typescriptlang.org/)   
Zbiorcza playlista Workera pomija rozwiązywanie tokenów. Zawiera stabilne
endpointy kanałów, a każdy z nich udostępnia aktualnie wysłany manifest albo
uruchamia ścieżkę cache/fallback dopiero przy otwarciu kanału.

Pierwotna ścieżka przez pliki Raw (`generate.py` w GitHub Actions commitujący
`streams/*.m3u`) zostaje w repozytorium, ale nie działa już według harmonogramu:
TVP blokuje runnery GitHuba.

### Relay

`scripts/residential_relay.py` działa na domowym komputerze z pusherem i
przepuszcza przez to łącze każdą playlistę i segment, więc widzowie
skierowani do relaya nie łączą się z tvp.pl i nie mogą spalić tokenów.
Publiczne adresy relaya nie zawierają tokenów (`/<slug>.m3u8`,
`/<slug>/p/<ścieżka>`, `/<slug>/x/<id>`); pobierane jest tylko
`https://*.tvp.pl`, a przekierowania z upstreamu nie są wykonywane. Wszystko jest pod jednym hostem `https://tvpi.bartek.lol`, bez przekierowań na
drugi. Master (`/<slug>.m3u8`) idzie przez Workera i jego binding `RELAY` (VPC
Service, loopback 8787). Warianty, segmenty i klucze (`/<slug>/p/*`,
`/<slug>/x/*`) omijają Workera: host ma w Cloudflare CNAME na tunel
`tvpi-relay` (ingress `tvpi.bartek.lol` → `http://127.0.0.1:8787`), a trasy
Workers bez skryptu dla tych ścieżek wyłączają Workera (Cache Rule cache'uje
segmenty). Dzięki temu media nie liczą się do dziennego limitu requestów
Workers (cache hit też się liczy, więc samo cache'owanie w Workerze nie
pomaga). Trasy bez skryptu istnieją tylko w Cloudflare, nie w
`wrangler.jsonc`: nowy kanał wymaga dwóch tras (`tvpi.bartek.lol/<slug>/p/*`
i `/<slug>/x/*`) dodanych ręcznie. Set `TVPI_RELAY_PUBLIC_ORIGIN=https://tvpi.bartek.lol`
or leave it unset. Legacy relay-generated playlist URLs are rebased by the Worker.
If the relay is offline, the existing pushed-manifest and direct upstream
fallback remains available; this does not guarantee playback. Każdy widz to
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

## Konfiguracja

Potrzebne jest konto Cloudflare i komputer na **polskim łączu domowym**, włączony
zawsze wtedy, gdy chcesz oglądać.

1. Zrób fork repozytorium.
2. Utwórz własną bazę D1 i bucket R2, wpisz swoje account ID, nazwę i ID bazy
   oraz nazwę bucketu do `worker/wrangler.jsonc`. Ustaw `WORKER_ORIGIN` w
   `worker/src/entry.ts` na adres swojego Workera (korzystają z niego katalog
   `/api/channels` i strony opisowe). Potem w katalogu `worker/` (Wrangler jest
   lokalną zależnością deweloperską; wymaga Node.js 22.12 lub nowszego):

   ```sh
   npm ci
   npx wrangler d1 migrations apply <database_name> --remote
   npx wrangler secret put PUSH_TOKEN
   npx wrangler deploy
   ```

   `PUSH_TOKEN` ma mieć losową wartość; `TVPI_PUSH_TOKEN` pushera musi być
   taki sam.

3. Skieruj pusher na swojego Workera: zmień `WORKER_BASE` w
   `scripts/residential_push.py`.
4. Na komputerze domowym wpisz swój `PUSH_TOKEN` do zmiennej środowiskowej
   `TVPI_PUSH_TOKEN` konta, które uruchamia pusher (zmienna użytkownika w
   Windows, `EnvironmentFile=` czytelny tylko dla Ciebie w systemd), a nie do
   linii poleceń, którą zapamiętuje historia powłoki. Potem uruchamiaj
   `python3 scripts/residential_push.py` według harmonogramu (Harmonogram
   zadań, cron albo timer systemd), mniej więcej co 12 minut, jeden przebieg
   naraz. Wymaga Pythona 3.10 lub nowszego (w Windows polecenie to zwykle
   `py -3` zamiast `python3`).
5. Dodaj `https://<twój-worker>/playlist.m3u` do natywnego odtwarzacza na tym
   samym łączu.
6. Opcjonalnie, żeby oglądać z innych sieci: ustaw zmienną środowiskową
   `TVPI_RELAY_PUBLIC_ORIGIN=https://tvpi.bartek.lol`; start
   `scripts/residential_relay.py` and the existing QUIC tunnel. Bind its
   loopback HTTP service (port 8787) as `RELAY` in the Worker.
   No public tunnel hostname or `RELAY_ORIGIN` secret required. See
   [Relay](#relay).

## Uwagi

- Logotypy w tabeli są faviconami stron kanałów pobieranymi podczas renderowania.
  Badge **Stan** odpytuje Workera przez shields.io i może odświeżać się z
  opóźnieniem z powodu cache.
- Tokeny TVP są krótkotrwałe. Worker podaje wysłany manifest bezpośrednio
  tylko przez 15 minut od wysłania; potem żądania idą łańcuchem awaryjnym,
  który dla kanałów blokowanych geograficznie (wszystkich poza TVP Info)
  zwykle ma tylko stare tokeny. Te kanały wymagają ciągle działającego pushera.
- Gdy `generate.py` nie może uzyskać świeżego URL-a i nie ma zapisanej działającej
  wersji kanału, tworzy placeholder, aby reszta playlisty nadal mogła się zbudować.

## [Licencja](LICENSE)

<a href="https://spdx.org/licenses/ISC"><picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/trvny/tvpi.svg?variant=branded&size=xm&mode=dark&theme=neutral&font=jetbrains-mono"><img alt="License" src="LICENSE"></picture></a>

## Inne rzeczy

[![feeds](https://github.com/trvny/.github/blob/main/assets/profile/pin-feeds.svg)](https://github.com/trvny/feedseek) [![wam](https://github.com/trvny/.github/blob/main/assets/profile/pin-wambridge.svg)](https://github.com/travnie/wambridge)

## 💬 Cytat z szuflady

<!-- markdownlint-disable MD033 -->
<!--STARTS_HERE_QUOTE_README-->
<i>❝“Don’t document the problem, fix it.”— Atli Björgvin Oddsson❞</i>
<!--ENDS_HERE_QUOTE_README-->
<!-- markdownlint-enable MD033 -->

