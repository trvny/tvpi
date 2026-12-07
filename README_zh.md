[![Cloudflare](https://workers.cloudflare.com/built-with-cloudflare.svg)](https://cloudflare.com) [![refresh](https://github.com/trvny/tvpi/actions/workflows/refresh.yml/badge.svg)](https://github.com/trvny/tvpi/actions/workflows/refresh.yml) <a href="https://deepwiki.com/trvny/tvpi"><picture><source srcset="https://img.shields.io/badge/DeepWiki-trvny%2Ftvpi-blue.svg?logo=data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACwAAAAyCAYAAAAnWDnqAAAAAXNSR0IArs4c6QAAA05JREFUaEPtmUtyEzEQhtWTQyQLHNak2AB7ZnyXZMEjXMGeK/AIi+QuHrMnbChYY7MIh8g01fJoopFb0uhhEqqcbWTp06/uv1saEDv4O3n3dV60RfP947Mm9/SQc0ICFQgzfc4CYZoTPAswgSJCCUJUnAAoRHOAUOcATwbmVLWdGoH//PB8mnKqScAhsD0kYP3j/Yt5LPQe2KvcXmGvRHcDnpxfL2zOYJ1mFwrryWTz0advv1Ut4CJgf5uhDuDj5eUcAUoahrdY/56ebRWeraTjMt/00Sh3UDtjgHtQNHwcRGOC98BJEAEymycmYcWwOprTgcB6VZ5JK5TAJ+fXGLBm3FDAmn6oPPjR4rKCAoJCal2eAiQp2x0vxTPB3ALO2CRkwmDy5WohzBDwSEFKRwPbknEggCPB/imwrycgxX2NzoMCHhPkDwqYMr9tRcP5qNrMZHkVnOjRMWwLCcr8ohBVb1OMjxLwGCvjTikrsBOiA6fNyCrm8V1rP93iVPpwaE+gO0SsWmPiXB+jikdf6SizrT5qKasx5j8ABbHpFTx+vFXp9EnYQmLx02h1QTTrl6eDqxLnGjporxl3NL3agEvXdT0WmEost648sQOYAeJS9Q7bfUVoMGnjo4AZdUMQku50McDcMWcBPvr0SzbTAFDfvJqwLzgxwATnCgnp4wDl6Aa+Ax283gghmj+vj7feE2KBBRMW3FzOpLOADl0Isb5587h/U4gGvkt5v60Z1VLG8BhYjbzRwyQZemwAd6cCR5/XFWLYZRIMpX39AR0tjaGGiGzLVyhse5C9RKC6ai42ppWPKiBagOvaYk8lO7DajerabOZP46Lby5wKjw1HCRx7p9sVMOWGzb/vA1hwiWc6jm3MvQDTogQkiqIhJV0nBQBTU+3okKCFDy9WwferkHjtxib7t3xIUQtHxnIwtx4mpg26/HfwVNVDb4oI9RHmx5WGelRVlrtiw43zboCLaxv46AZeB3IlTkwouebTr1y2NjSpHz68WNFjHvupy3q8TFn3Hos2IAk4Ju5dCo8B3wP7VPr/FGaKiG+T+v+TQqIrOqMTL1VdWV1DdmcbO8KXBz6esmYWYKPwDL5b5FA1a0hwapHiom0r/cKaoqr+27/XcrS5UwSMbQAAAABJRU5ErkJggg==" type="image/svg+xml"><img src="https://deepwiki.com/badge.svg" alt="Ask DeepWiki"></picture></a>  
[![Cloudflare Workers](https://img.shields.io/badge/Cloudflare%20Workers-F38020?logo=cloudflareworkers&logoColor=fff&style=flat)](https://tvpi.travny.workers.dev) [![Cloudflare Pages](https://img.shields.io/badge/Cloudflare%20Pages-F38020?logo=cloudflarepages&logoColor=fff&style=flat)](https://trfny.com/)

[Polski](README_pl.md) · [English](README.md) · **简体中文**

# [TVP Live IPTV 📺](https://bartek.lol/tv/)

---

> ## ⚠️ 当前状态：仅在维护者的笔记本开机时对所有人可用
>
> **下面的 Worker 地址只有在维护者的笔记本运行 [relay](#relay) 时才对所有人可播放**，且同时只能服务少数观众（所有流量都经过一条家庭上行带宽）。笔记本关机时推送器也会停止，Worker 走常规路径（最近一次推送的 manifest 最多保留 15 分钟，之后是回退链），而这些只在推送器自己的网络连接上播放成功过；唯一一次从其他网络（维护者的手机）进行的测试未能播放。
>
> - TVP 对非波兰基础设施返回 `GEOIP_FILTER_FAILED`（403），因此除 TVP Info 外（其 API 未做地理封锁；由 Cloudflare 获取的 TVP Info URL 能否为观众播放尚未验证），GitHub Actions 和 Cloudflare 无法自行获取任何频道的 token。由一台使用波兰家庭网络的设备运行 `scripts/residential_push.py`，把新的 HLS manifest 推送到 Worker。
> - 这些 manifest 中的 TVP 签名 URL 只在推送器的 IP 上播放成功过。来自被封锁 IP（Cloudflare）的请求还会让当前 token 在推送器 IP 上也失效，直到下一次推送。请把自己的 Worker 地址当作私密地址：他人访问可能会破坏你自己的播放。
> - 没有 relay 时浏览器无法播放：TVP CDN 的 CORS 只允许 `https://vod.tvp.pl` 来源。relay 会发送 `Access-Control-Allow-Origin: *`。
> - 维护者那些被地理封锁的频道只有在维护者的笔记本运行推送器或 relay 时才可用。
>
> 想要自己的副本，可在自己的波兰家庭网络上运行[自托管软件包](#用自己的家庭网络观看)（无需账号、无需 Worker），或完整的 Worker 方案（见[设置](#设置)）。共享的 24/7 runner（[issue #15](https://github.com/trvny/tvpi/issues/15)）也必须像 relay 一样转发视频。

---

## 用自己的家庭网络观看

[![下载软件包](https://img.shields.io/badge/%E4%B8%8B%E8%BD%BD%E8%BD%AF%E4%BB%B6%E5%8C%85-238636?style=for-the-badge&logo=github&logoColor=white)](https://github.com/trvny/tvpi/releases/tag/tvpi-latest)

下载对应系统的软件包，在连接**波兰家庭网络**的电脑上运行：

1. **Windows x64：** 解压 `tvpi-windows-x64.zip`，双击 `tvpi.exe`（首次运行时 SmartScreen 选择“更多信息” -> “仍要运行”，然后允许网络访问）。**Linux x64/arm64**（需要 glibc 2.35+，例如 Ubuntu 22.04+）：解压压缩包，运行 `./tvpi`。
2. 浏览器会打开一个包含链接的页面（页面会自动刷新，公共链接几秒后出现）；在 VLC、Kodi 或其他接受播放列表地址的 IPTV 应用中打开其中的 `playlist.m3u`。

你会得到三个提供相同频道的地址：`http://127.0.0.1:8787`（本机）、`http://<本机局域网 IP>:8787`（家中设备），以及来自 [Cloudflare quick tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) 的公共链接 `https://<随机>.trycloudflare.com`（内置 `cloudflared`，无需账号；Cloudflare 将 quick tunnel 定位为测试和开发用途）。公共链接每次启动都会变化，任何拿到链接的人都能观看；通过它观看的观众共享 10 Mb/s 上行上限（`--max-mbps`），家中观众不受限制。`--no-public` 只保留家庭网络。关闭窗口即全部停止。该软件包就是用 PyInstaller 构建的 [relay](#relay)（`scripts/tvpi_selfhost.py`）。

---

## 合并播放列表

TVP 频道以 M3U 播放列表提供。Worker 播放列表包含稳定的逐频道 `.m3u8` 端点；播放器打开频道时，端点返回最近推送的 manifest。这些是维护者自己的端点：在添加到播放器之前，请先阅读上面的状态说明。

| 来源 | URL 基址 | 刷新方式 | 状态 |
|--------|----------|---------|------|
| **Cloudflare Worker** [`playlist.m3u`](https://tvpi.travny.workers.dev/playlist.m3u) | `https://tvpi.travny.workers.dev` | 每次家庭网络推送 | 推送器运行时可用 |
| **GitHub Raw** [`playlist.m3u`](https://raw.githubusercontent.com/trvny/tvpi/main/streams/playlist.m3u) | `https://raw.githubusercontent.com/trvny/tvpi/main/streams/` | 无（Actions 计划任务已停用） | 过期快照 |

> TVP 为每个 HLS URL 签发短期 token。Worker 端点保持不变，推送器负责替换其背后的 manifest。Raw 文件原由 GitHub Actions 中的 `generate.py` 写入；TVP 封锁了这些 runner，因此 `refresh.yml` 中的计划任务已停用，文件不再刷新。

## 频道

| Logo | 频道 | Worker | Raw 镜像 | 状态 |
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

**状态** badge 会实时请求对应 Worker 端点。“online” 只表示 Worker 有响应，不表示你那里能播放。

Worker 链接是 `.m3u8` 端点。如果最近 15 分钟内有推送的 manifest，Worker 会直接返回它（`X-Source: push-manifest`）；否则会依次尝试回退链（各 colo 缓存 → 在线 TVP API（大多数频道被地理封锁）→ D1 last-known-good URL → GitHub Raw 镜像 → R2 镜像），并 **302 重定向**到找到的第一个 URL（可能已经过期）；都没有时返回 503。对于偏好嵌套播放列表的播放器，同路径仍提供普通 `.m3u` 文件。

## 工作原理

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=fff&style=flat)](https://www.python.org/)  
家庭网络推送路径（目前唯一可用的路径）：
1. 一台使用波兰家庭网络的设备按计划运行 `scripts/residential_push.py`，约每 12 分钟一次。
2. 脚本从 TVP API 获取新的签名 HLS URL，检查媒体分片能否加载，标准化 manifest，并 `POST` 到 Worker 的 `/push/<slug>`（使用 `PUSH_TOKEN` 认证）。
3. Worker 把签名 URL 存入 D1（last-known-good），把标准化后的 manifest 存入 R2。
4. 与推送器在同一网络上的播放器打开 Worker 的 `.m3u8` 端点，获得最新 manifest。

```
波兰家庭 IP 上的推送器（约每 12 分钟）
        │
        ▼
   vod.tvp.pl API  ──►  签名 HLS URL（短期，实际与 IP 绑定）
        │
        ▼
   POST /push/<slug>  ──►  Worker（D1 + R2）
        │
        ▼
   https://<你的-worker>/<slug>.m3u8
        │
        ▼
   IPTV 播放器 🎬（与推送器同一网络）
```

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=fff&style=flat-square)](https://www.typescriptlang.org/)  
Worker 的合并播放列表不会提前解析 token，而是列出稳定频道端点。频道被打开时，端点才会返回当前推送的 manifest，或执行缓存/回退解析。

最初的 Raw 文件路径（GitHub Actions 中的 `generate.py` 提交 `streams/*.m3u`）仍保留在仓库中，但不再按计划运行：TVP 封锁了 GitHub 的 runner。

### Relay

`scripts/residential_relay.py` 在运行推送器的家庭设备上运行，让每个播放列表和分片都经过这条网络连接，因此被转到 relay 的观众不会直接访问 tvp.pl，也无法烧掉其 token。relay 的公共地址不包含 token（`/<slug>.m3u8`、`/<slug>/p/<路径>`、`/<slug>/x/<id>`）；只会请求 `https://*.tvp.pl`，且不跟随上游重定向。通过隧道对外暴露（维护者使用 Cloudflare Tunnel），并把其公共地址存入 Worker secret `RELAY_ORIGIN`。只要 relay 能提供该频道（`HEAD <RELAY_ORIGIN>/<slug>.m3u8`；每个 isolate 将成功结果缓存 30 秒、失败结果缓存 10 秒），Worker 就把 `/<slug>.m3u8`（GET 和 HEAD）重定向到 relay。否则走常规路径：新鲜的推送 manifest（仅 GET），之后是回退链，此时播放器会重新直接请求 TVP 地址。每名观众占 1.5–8.4 Mb/s 上行带宽，取决于播放器选择的变体（TVP Info 的 1080p 为 8.4 Mb/s）。`TVPI_RELAY_MAX_MBPS` 限制发给所有远程观众的媒体总带宽（默认不限；来自本机或局域网且不带 `Cf-Connecting-Ip` 头的观众不占用上行，不受限制）；播放器会因此降到较低画质，而不是占满家庭上行。未设置 `TVPI_RELAY_PUBLIC_ORIGIN` 时，HLS 播放列表内部的地址为根相对路径，因此一个 relay 可服务观众使用的任意主机名；`/playlist.m3u` 以观众所用主机名构建的绝对地址列出全部频道，`/` 是简单的状态页。打包的启动器会拒绝来自私有网络以外的直接连接（外部观众经由隧道访问）。`TVPI_RELAY_MAX_VARIANT_KBPS` 隐藏高于某码率的变体（默认全部保留；最低的变体始终保留，即使高于上限），`TVPI_RELAY_MAX_STREAMS` 限制并发代理的分片传输数（默认 24；播放列表使用单独的 8 个名额）。完整的 `/p/` 分片（带 `Content-Length` 的 200 响应）带有 `Cache-Control: public, max-age=600`，其余一律为 `no-store`。在隧道主机名上配置排除 `.m3u8` 并遵循源站缓存头的 CDN 缓存规则后，重复请求就不再占用家庭上行。

## 设置

需要一个 Cloudflare 账号，以及一台使用**波兰家庭网络**、在你观看时保持开机的设备。

1. Fork 本仓库。
2. 创建自己的 D1 数据库和 R2 bucket，把你的 account ID、数据库名称和 ID、bucket 名称写入 `worker/wrangler.jsonc`。把 `worker/src/entry.ts` 中的 `WORKER_ORIGIN` 改成你的 Worker 地址（`/api/channels` 目录和说明页面会使用它）。然后在 `worker/` 目录中执行（Wrangler 是本地开发依赖；需要 Node.js 22.12 或更高版本）：

   ```sh
   npm ci
   npx wrangler d1 migrations apply <database_name> --remote
   npx wrangler secret put PUSH_TOKEN
   npx wrangler deploy
   ```

   `PUSH_TOKEN` 使用随机值；推送器的 `TVPI_PUSH_TOKEN` 必须相同。

3. 让推送器指向你的 Worker：修改 `scripts/residential_push.py` 中的 `WORKER_BASE`。
4. 在家里的设备上，把你的 `PUSH_TOKEN` 写入运行推送器的账号的 `TVPI_PUSH_TOKEN` 环境变量（Windows 用户环境变量；systemd 下使用仅自己可读的 `EnvironmentFile=`），不要写在命令行里，以免被 shell 历史记录保存。然后按计划运行 `python3 scripts/residential_push.py`（需要 Python 3.10+，Windows 上通常用 `py -3` 代替 `python3`；任务计划程序、cron 或 systemd timer），约每 12 分钟一次，同一时间只运行一个。
5. 在同一网络上的原生播放器中添加 `https://<你的-worker>/playlist.m3u`。
6. 可选，用于从其他网络观看：先把环境变量 `TVPI_RELAY_PUBLIC_ORIGIN` 设为隧道的公共地址（启动时读取；修改后需重启 relay），再在推送器旁运行 `scripts/residential_relay.py`，让隧道指向 `127.0.0.1:8787`，并在 `worker/` 目录中用同一地址执行 `npx wrangler secret put RELAY_ORIGIN`。见 [Relay](#relay)。

## 备注

- 表格中的 logo 是渲染时从频道网站 favicon 获取；**状态** badge 通过 shields.io 实时请求 Worker，可能因 badge 缓存稍有延迟。
- TVP token 寿命很短。Worker 只在推送后 15 分钟内直接提供推送的 manifest；之后请求进入回退链，而对于被地理封锁的频道（除 TVP Info 外的所有频道），回退来源通常只有旧 token。因此这些频道需要推送器持续运行。
- 如果 `generate.py` 无法获取新 URL，而且某频道也没有缓存，会写入占位 stub，从而让其余播放列表仍能正常生成。

## [许可证](LICENSE)

<a href="https://spdx.org/licenses/ISC"><picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/trvny/tvpi.svg?variant=branded&size=xm&mode=dark&theme=neutral&font=jetbrains-mono"><img alt="License" src="LICENSE"></picture></a>

## 其他项目

[![feeds](https://github.com/trvny/.github/blob/main/assets/profile/pin-feeds.svg)](https://github.com/trvny/feedseek) [![wam](https://github.com/trvny/.github/blob/main/assets/profile/pin-wambridge.svg)](https://github.com/travnie/wambridge)

## 💬 抽屉里的引语

<!-- markdownlint-disable MD033 -->
<!--STARTS_HERE_QUOTE_README-->
<i>❝When a wise man is advised of his errors, he will reflect on and improve his conduct. When his misconduct is pointed out, a foolish man will not only disregard the advice but rather repeat the same error. — Buddha❞</i>
<!--ENDS_HERE_QUOTE_README-->
<!-- markdownlint-enable MD033 -->

