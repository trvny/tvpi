TVPI self-hosted
================

Watch TVP channels from your own Polish home connection.
https://github.com/trvny/tvpi

Start
-----
Windows: double-click tvpi.exe. First start only: SmartScreen may say
"Windows protected your PC" -> "More info" -> "Run anyway"; then allow
network access so other devices at home can connect.
Linux: ./tvpi (needs glibc 2.35 or newer, e.g. Ubuntu 22.04+, Debian 12+)

A browser page opens with the links (it refreshes itself; the public link
shows up within a few seconds). The window shows them too:

  This PC:         http://127.0.0.1:8787/playlist.m3u
  Home network:    http://<this computer's address>:8787/playlist.m3u
  Public link:     https://<random words>.trycloudflare.com/playlist.m3u

Open a playlist link in VLC, Kodi or another IPTV app that takes a
playlist URL. Single channels use the same address with the channel name:
  http://<this computer's address>:8787/tvpinfo.m3u8
  https://<random words>.trycloudflare.com/tvp1.m3u8

Closing the window stops everything.

Public link
-----------
Made by Cloudflare's free "quick tunnel" (bundled cloudflared, no account).
- New random address on every start; anyone who has it can watch.
- Viewers through it use your upload. Together they get at most 10 Mb/s
  (one HD stream is 2-8 Mb/s; players drop to lower quality when it's full).
  Viewers in your home network are not capped.
- Cloudflare offers quick tunnels for testing and development; they can be
  slow or go away. Its terms apply to you.
- Devices outside your home network can only connect through the public
  link, not directly (even with a port forward).

Options
-------
  --max-mbps 10     upload cap for the public link, Mb/s (default 10;
                    0 = no cap)
  --no-public       home network only, no public link
  --port 8787       another port (default 8787)
  --no-browser      don't open the page

Windows: make a shortcut to tvpi.exe and add options after the path.

Polski
------
Windows: dwuklik na tvpi.exe (za pierwszym razem "Więcej informacji" ->
"Uruchom mimo to" i zgoda na dostęp do sieci). Linux: ./tvpi (glibc 2.35+).
Otwiera się strona z linkami: dla tego komputera, dla sieci domowej i link
publiczny (losowy przy każdym starcie, kto go ma, ten ogląda; widzowie przez
niego dzielą max 10 Mb/s uploadu). Link wklej do VLC, Kodi albo innej
aplikacji IPTV. Zamknięcie okna wszystko wyłącza.

Licenses: TVPI is ISC (LICENSE.txt). cloudflared is Apache-2.0
(LICENSE-cloudflared.txt), https://github.com/cloudflare/cloudflared,
included unmodified.
