TVPI self-hosted
================

Watch TVP channels from your own Polish home connection.
https://github.com/trvny/tvpi

Start
-----
Windows: double-click tvpi.exe. First start only: SmartScreen may say
"Windows protected your PC" -> "More info" -> "Run anyway"; then allow
network access so other devices at home can connect.
Linux: ./tvpi

A browser page opens with the links. The window shows them too:

  This PC:         http://127.0.0.1:8787/playlist.m3u
  Home network:    http://<this computer's address>:8787/playlist.m3u
  Public link:     https://<random words>.trycloudflare.com/playlist.m3u

Open a playlist link in VLC, Kodi, Kanarek or any IPTV app. Single channels:
<link>/tvpinfo.m3u8, <link>/tvp1.m3u8, ...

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

Options
-------
  --max-mbps 20     upload cap for the public link (0 = no cap)
  --no-public       home network only, no public link
  --port 8787       another port
  --no-browser      don't open the page

Windows: make a shortcut to tvpi.exe and add options after the path.

Polski
------
Windows: dwuklik na tvpi.exe (za pierwszym razem "Więcej informacji" ->
"Uruchom mimo to" i zgoda na dostęp do sieci). Linux: ./tvpi
Otwiera się strona z linkami: dla tego komputera, dla sieci domowej i link
publiczny (losowy przy każdym starcie, kto go ma, ten ogląda; widzowie przez
niego dzielą max 10 Mb/s uploadu). Zamknięcie okna wszystko wyłącza.

cloudflared: https://github.com/cloudflare/cloudflared (Apache-2.0,
LICENSE-cloudflared.txt), included unmodified.
