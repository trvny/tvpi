import { CHANNELS, buildStablePlaylist, publicChannels } from "./channels.ts";

const WORKER_ORIGIN = "https://tvpi.bartek.lol";
const API_CATALOG_PATH = "/.well-known/api-catalog";
const API_CATALOG_TYPE = 'application/linkset+json; profile="https://www.rfc-editor.org/info/rfc9727"';
const API_CATALOG_LINK = '</.well-known/api-catalog>; rel="api-catalog"';
const DISCOVERY_LINK = '</index.md>; rel="alternate"; type="text/markdown", </llms.txt>; rel="describedby", ' + API_CATALOG_LINK;

// Public read-only contract. No relay origins or signed URLs.
const PUBLIC_RESOURCES = [
  { path: "/api/channels", operationId: "getChannels", title: "Channel catalog", type: "application/json",
    description: "Stable channel IDs, names and playlist links; no signed upstream URLs." },
  { path: "/playlist.m3u", operationId: "getPlaylist", title: "Combined playlist", type: "application/x-mpegurl",
    description: "Stable M3U with per-channel entry points." },
] as const;
const API_CATALOG = { linkset: PUBLIC_RESOURCES.map(resource => ({
  anchor: WORKER_ORIGIN + resource.path,
  "service-desc": [{ href: WORKER_ORIGIN + "/openapi.json", type: "application/json" }],
  "service-doc": [{ href: WORKER_ORIGIN + "/llms-full.txt", type: "text/plain" }],
})) };
const channelFields = ["id", "number", "slug", "name", "group", "logo", "streamUrl"];
const RESPONSE_SCHEMAS = {
  "/api/channels": { type: "object", required: ["version", "playlistUrl", "channels"], properties: {
    version: { type: "integer", const: 1 }, playlistUrl: { type: "string", format: "uri" },
    channels: { type: "array", items: { type: "object", required: channelFields,
      properties: Object.fromEntries(channelFields.map(field => [field, { type: "string", ...(["logo", "streamUrl"].includes(field) ? { format: "uri" } : {}) }])) } },
  } },
  "/playlist.m3u": { type: "string" },
};
const OPENAPI = {
  openapi: "3.1.0",
  info: { title: "TVPI public API", version: "1.0.0", description: "Read-only channel and playlist discovery." },
  servers: [{ url: WORKER_ORIGIN }],
  paths: Object.fromEntries(PUBLIC_RESOURCES.map(resource => [resource.path, {
    get: { operationId: resource.operationId, description: resource.description,
      responses: { 200: { description: resource.description, content: {
        [resource.type]: { schema: RESPONSE_SCHEMAS[resource.path] },
      } } } },
  }])),
};
const ARD = {
  specVersion: "0.9",
  host: { displayName: "TVPI", identifier: "tvpi.bartek.lol", documentationUrl: WORKER_ORIGIN + "/llms.txt" },
  entries: [{
    identifier: "urn:air:tvpi.bartek.lol:api:public",
    displayName: "TVPI public API",
    type: "application/linkset+json",
    url: WORKER_ORIGIN + API_CATALOG_PATH,
    description: "Read-only stable channel directory and playlists.",
    capabilities: ["tv-channel-discovery", "playlist"],
    representativeQueries: ["List the available channel URLs"],
  }],
};
const API_GUIDE = [
  ...PUBLIC_RESOURCES.map(resource => "- [" + resource.title + "](" + WORKER_ORIGIN + resource.path + "): " + resource.description),
  "- [API catalog](" + WORKER_ORIGIN + API_CATALOG_PATH + "): RFC 9727.",
  "- [OpenAPI](" + WORKER_ORIGIN + "/openapi.json): public HTTP contract.",
  "- [ARD](" + WORKER_ORIGIN + "/.well-known/ard.json): agent resources.",
].join("\n");

const WORKER_ROBOTS = `User-agent: GPTBot
User-agent: OAI-SearchBot
User-agent: OAI-AdsBot
User-agent: ChatGPT-User
User-agent: anthropic-ai
User-agent: ClaudeBot
User-agent: Claude-SearchBot
User-agent: Claude-User
User-agent: Claude-Agent
User-agent: Claude-Web
User-agent: PerplexityBot
User-agent: Perplexity-User
User-agent: MistralAI-Index
User-agent: MistralAI-Training
User-agent: MistralAI-User
User-agent: KimiBot
User-agent: Kimi-SearchBot
User-agent: Kimi-User
User-agent: Meta-WebIndexer
User-agent: Meta-ExternalFetcher
User-agent: Meta-ExternalAgent
User-agent: Meta-ExternalAds
User-agent: facebookexternalhit
User-agent: HatchFeed
User-agent: Googlebot
User-agent: Googlebot-News
User-agent: Googlebot-Image
User-agent: Googlebot-Video
User-agent: Googlebot-Mobile
User-agent: GoogleOther
User-agent: GoogleOther-Image
User-agent: GoogleOther-Video
User-agent: Google-InspectionTool
User-agent: Google-Extended
User-agent: Google-Agent
User-agent: APIs-Google
User-agent: Applebot
User-agent: Applebot-Extended
User-agent: BingBot
User-agent: DuckDuckBot
User-agent: DuckAssistBot
User-agent: YandexBot
User-agent: YandexFavicons
User-agent: QwantBot
User-agent: SeznamBot
User-agent: MojeekBot
User-agent: SeekportBot
User-agent: search.marginalia.nu
User-agent: CCBot
User-agent: SemanticScholarBot
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /

User-agent: *
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /
`;
const WORKER_INDEX_MD = `# TVPI streaming Worker

> Stable M3U and HLS entry points for the TVP channels exposed by TRAVNY.

${API_GUIDE}
- [Human TV page](https://bartek.lol/tv/)
- [Concise LLM guide](${WORKER_ORIGIN}/llms.txt)
- [Full LLM guide](${WORKER_ORIGIN}/llms-full.txt)
- [Source](https://github.com/trvny/tvpi/tree/main/worker)

Resolved upstream stream URLs are short-lived. Use the stable Worker endpoints instead of storing tokenized HLS URLs.
`;
const WORKER_LLMS = `# TVPI streaming Worker

> Stable public M3U/HLS gateway for TRAVNY's TVP channel list.

## Resources

- [Worker overview](${WORKER_ORIGIN}/index.md): Markdown description of the Worker.
${API_GUIDE}
- [Human TV page](https://bartek.lol/tv/index.md): Markdown page for the browser UI.
- [Full LLM guide](${WORKER_ORIGIN}/llms-full.txt): complete Worker guide.
- [Source](https://github.com/trvny/tvpi/tree/main/worker): implementation and deployment files.
`;
const WORKER_LLMS_FULL = `# TVPI streaming Worker full documentation

Source: ${WORKER_ORIGIN}/

Description: Complete LLM-oriented guide to the public TVPI streaming Worker.

## Stable playlist model

GET / or GET /playlist.m3u returns a stable combined M3U. Its entries point to per-channel .m3u8 endpoints on the same Worker. Each master playlist is fetched by a relay on a Polish home connection and passed through the Worker; variants and segments go straight to the relay on the same hostname. While the relay is offline the endpoints return 503.

## Freshness

TVP upstream signatures are short-lived. Clients should store the stable Worker endpoint, not a resolved tokenized upstream URL. TVP geo-filtering blocks server-side environments, so streams are fetched by a relay on a Polish home connection and channels play only while it is online.

## Public resources

${API_GUIDE}
- [Markdown Worker overview](${WORKER_ORIGIN}/index.md)
- [Human TV page](https://bartek.lol/tv/index.md)
- [Source](https://github.com/trvny/tvpi/tree/main/worker)
`;

function withStreamDiscovery(response: Response): Response {
  const headers = new Headers(response.headers);
  headers.set("X-Robots-Tag", "noindex, nofollow");
  headers.set(
    "Link",
    DISCOVERY_LINK,
  );
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

// Residential relay, reached privately through its Tunnel VPC binding. On
// tvpi.bartek.lol only master playlists get here: /<slug>/{p,x}/* are
// no-script routes that skip the Worker and go straight to the tunnel (each
// Worker request, cache hits included, counts against the daily quota). This
// media path is the fallback for hosts without those routes, e.g. workers.dev.
const RELAY_PRIVATE_ORIGIN = "http://127.0.0.1:8787";
// Only accepted while decoding legacy relay output; never used as a fetch destination.
const RELAY_LEGACY_ORIGIN = "https://tvpi-live.bartek.lol";
const relayRetryAfter = new Map<string, number>();
const RELAY_RETRY_MS = 10_000;

function relayMediaSlug(path: string): string | undefined {
  const match = /^\/([a-z0-9]+)\/(?:p\/(.+)|x\/([A-Za-z0-9_-]{8,64}))$/u.exec(path);
  if (!match || !CHANNELS.some(ch => ch.slug === match[1])) return;
  if (match[2]) {
    try {
      const decoded = decodeURIComponent(match[2]);
      const invalid = [...decoded].some(char => char.charCodeAt(0) < 32 || "\\?#".includes(char));
      if (invalid || decoded.split("/").some(part => !part || part === "." || part === "..")) return;
    } catch { return; }
  }
  return match[1];
}

// Older residential installs may still emit their old tunnel origin.
// Rebase both playlist lines and URI attributes; never expose another host.
function rebaseRelayPlaylist(body: string, path: string, slug: string): string {
  if (!body.trimStart().startsWith("#EXTM3U")) throw new Error("invalid relay playlist");
  function rebase(value: string) {
    const target = new URL(value, WORKER_ORIGIN + path);
    if (![WORKER_ORIGIN, RELAY_LEGACY_ORIGIN, RELAY_PRIVATE_ORIGIN].includes(target.origin)
      || relayMediaSlug(target.pathname) !== slug || target.username || target.password) {
      throw new Error("invalid relay URI");
    }
    return WORKER_ORIGIN + target.pathname + target.search;
  }
  return body.split(/\r?\n/u).map(line => {
    const trimmed = line.trim();
    if (!trimmed) return "";
    return trimmed.startsWith("#")
      ? trimmed.replace(/URI="([^"]+)"/gu, (_, uri: string) => 'URI="' + rebase(uri) + '"')
      : rebase(trimmed);
  }).join("\n");
}

async function relayResponse(request: Request, env: Env, path: string, slug: string, master: boolean): Promise<Response | null> {
  if (!env.RELAY) return null;
  if (master && (relayRetryAfter.get(slug) ?? 0) > Date.now()) return null;
  const url = new URL(request.url);
  const target = RELAY_PRIVATE_ORIGIN + path + url.search;
  const headers = new Headers({ "Accept": "*/*",
    // The local relay must count tunneled viewers against its upload budget.
    "CF-Connecting-IP": request.headers.get("CF-Connecting-IP") || "192.0.2.1",
    "X-TVPI-Remote": "1",
  });
  const range = request.headers.get("Range");
  if (range) headers.set("Range", range);
  // Only so the relay's client log can name the player; capped, the relay reduces it further.
  const agent = request.headers.get("User-Agent");
  if (agent) headers.set("User-Agent", agent.slice(0, 200));
  try {
    const upstream = await env.RELAY.fetch(target, {
      method: request.method, headers, redirect: "manual",
      signal: AbortSignal.timeout(master ? 8_000 : 30_000),
    });
    const type = upstream.headers.get("content-type") ?? "";
    const playlist = type.toLowerCase().includes("mpegurl");
    if (!upstream.ok || (master && !playlist) || (!playlist && type.includes("text/html"))) {
      await upstream.body?.cancel();
      throw new Error("relay unavailable");
    }
    const resultHeaders = new Headers({
      "Content-Type": type || "application/octet-stream",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Expose-Headers": "Content-Range, Accept-Ranges, X-Source",
      "X-Source": "relay",
      "X-Robots-Tag": "noindex, nofollow",
    });
    for (const key of ["cache-control", "content-range", "accept-ranges", "etag", "last-modified"]) {
      const value = upstream.headers.get(key);
      if (value) resultHeaders.set(key, value);
    }
    if (playlist && !master) {
      // Media playlists are the request-volume driver: every viewer polls
      // them every few seconds. Let Workers Cache absorb repeat polls at
      // the edge (2s fresh, brief stale-while-revalidate) so they do not
      // reach the residential relay. This offloads the relay and saves
      // Worker CPU; it does not reduce the daily request allowance, since
      // cache-served requests count the same as invocations. Clients still
      // revalidate every time (max-age=0), so player behavior is unchanged;
      // the playlist window is far longer than 2s, so a 2s-old copy cannot
      // stall playback.
      resultHeaders.set("Cache-Control", "public, max-age=0, must-revalidate");
      resultHeaders.set("Cloudflare-CDN-Cache-Control",
        "public, max-age=2, stale-while-revalidate=4");
    } else {
      if (!resultHeaders.has("cache-control") || playlist) {
        resultHeaders.set("Cache-Control", "no-store");
      }
      // Segments keep the relay's client-facing Cache-Control (complete
      // segments are public, max-age=600), but must not enter Workers
      // Cache as a side effect of enabling it: Range/206 and key responses
      // are not safe to replay from the edge without a deliberate design.
      resultHeaders.set("Cloudflare-CDN-Cache-Control", "no-store");
    }
    let body: BodyInit | null = null;
    if (request.method !== "HEAD") {
      if (playlist) {
        body = rebaseRelayPlaylist(await upstream.text(), path, slug);
        resultHeaders.delete("etag");
        resultHeaders.delete("last-modified");
      } else {
        const size = upstream.headers.get("content-length");
        if (size) resultHeaders.set("Content-Length", size);
        body = upstream.body;
      }
    }
    relayRetryAfter.delete(slug);
    return new Response(body, { status: upstream.status, headers: resultHeaders });
  } catch {
    if (master) relayRetryAfter.set(slug, Date.now() + RELAY_RETRY_MS);
    return null;
  }
}

function channelPlaylist(ch: (typeof CHANNELS)[number]): Response {
  const body = [
    "#EXTM3U",
    `#EXTINF:-1 tvg-id="${ch.id}" tvg-name="${ch.name}" tvg-logo="${ch.logo}" group-title="${ch.group}",${ch.name}`,
    `${WORKER_ORIGIN}/${ch.slug}.m3u8`,
  ].join("\n") + "\n";
  return new Response(body, {
    headers: {
      "Content-Type": "application/x-mpegurl",
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*",
      "X-Playlist-Type": "stable-channel-endpoints",
    },
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/$/, "") || "/";

    // Read-only catalog; no signed upstream URLs in the public API.
    if ((request.method === "GET" || request.method === "HEAD") && path === "/api/channels") {
      return new Response(request.method === "HEAD" ? null : JSON.stringify({
        version: 1, playlistUrl: `${WORKER_ORIGIN}/playlist.m3u`,
        channels: publicChannels(WORKER_ORIGIN),
      }), { headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "public, max-age=120",
        "Access-Control-Allow-Origin": "*",
        "X-Robots-Tag": "noindex, nofollow",
      } });
    }

    const agentDiscovery = new Map<string, [object, string]>([
      [API_CATALOG_PATH, [API_CATALOG, API_CATALOG_TYPE]],
      ["/openapi.json", [OPENAPI, "application/json"]],
      ["/.well-known/ard.json", [ARD, "application/ard+json"]],
    ]).get(path);
    if (agentDiscovery) {
      if (request.method !== "GET" && request.method !== "HEAD") {
        return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
      }
      const [document, contentType] = agentDiscovery;
      return new Response(request.method === "HEAD" ? null : JSON.stringify(document, null, 2) + "\n", {
        headers: {
          "Content-Type": contentType + "; charset=utf-8",
          "Cache-Control": "public, max-age=3600",
          "Access-Control-Allow-Origin": "*",
          "X-Robots-Tag": "noindex, follow",
          "Link": API_CATALOG_LINK,
        },
      });
    }

    const discovery = new Map<string, [string, string, number]>([
      ["/robots.txt", [WORKER_ROBOTS, "text/plain; charset=utf-8", 86400]],
      ["/index.md", [WORKER_INDEX_MD, "text/markdown; charset=utf-8", 3600]],
      ["/llms.txt", [WORKER_LLMS, "text/plain; charset=utf-8", 3600]],
      ["/llms-full.txt", [WORKER_LLMS_FULL, "text/plain; charset=utf-8", 3600]],
    ]).get(path);
    if (discovery && (request.method === "GET" || request.method === "HEAD")) {
      const [body, contentType, maxAge] = discovery;
      return new Response(request.method === "HEAD" ? null : body, {
        headers: {
          "Content-Type": contentType,
          "Cache-Control": `public, max-age=${maxAge}`,
          ...(path === "/robots.txt" ? {} : { "Link": DISCOVERY_LINK }),
        },
      });
    }

    if ((request.method === "GET" || request.method === "HEAD") && (path === "/" || path === "/playlist.m3u")) {
      return new Response(request.method === "HEAD" ? null : buildStablePlaylist(WORKER_ORIGIN), {
        headers: {
          "Content-Type": "application/x-mpegurl",
          "Cache-Control": "no-store",
          "Access-Control-Allow-Origin": "*",
          "X-Playlist-Type": "stable-channel-endpoints",
          "X-Robots-Tag": "noindex, nofollow",
          "Link": DISCOVERY_LINK,
        },
      });
    }

    const isRead = request.method === "GET" || request.method === "HEAD";
    const mediaSlug = relayMediaSlug(path);
    const channel = /^\/[a-z0-9]+\.m3u8?$/u.test(path)
      ? CHANNELS.find(ch => ch.slug === path.slice(1).replace(/\.m3u8?$/u, "")) : undefined;
    if (request.method === "OPTIONS" && (mediaSlug || channel)) {
      return new Response(null, { status: 204, headers: {
        "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
        "Access-Control-Allow-Headers": "Range", "Access-Control-Max-Age": "600",
      } });
    }
    if (mediaSlug) {
      if (!isRead) return new Response(null, { status: 405, headers: { Allow: "GET, HEAD, OPTIONS" } });
      return await relayResponse(request, env, path, mediaSlug, false)
        ?? new Response(request.method === "HEAD" ? null : "Relay unavailable.\n", { status: 503,
          headers: { "Cache-Control": "no-store", "Access-Control-Allow-Origin": "*" } });
    }
    if (isRead && channel) {
      if (path.endsWith(".m3u")) {
        const response = withStreamDiscovery(channelPlaylist(channel));
        return request.method === "HEAD" ? new Response(null, { headers: response.headers }) : response;
      }
      const relay = await relayResponse(request, env, path, channel.slug, true);
      if (relay) return withStreamDiscovery(relay);
    }

    // No relay answer: an honest 503, never a stale manifest or a redirect to an
    // expired token (TVP tokens are bound to the relay's IP).
    const noStore = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow" };
    if (isRead && channel && path.endsWith(".m3u8")) {
      return withStreamDiscovery(new Response(request.method === "HEAD" ? null : "Relay unavailable.\n", {
        status: 503,
        headers: { ...noStore, "Retry-After": "10", "Access-Control-Allow-Origin": "*", "Content-Type": "text/plain" },
      }));
    }
    return new Response(request.method === "HEAD" ? null : "Not found.\n", {
      status: 404, headers: { ...noStore, "Content-Type": "text/plain" },
    });
  },
} satisfies ExportedHandler<Env>;
