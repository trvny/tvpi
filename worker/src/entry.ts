import worker from "./index.ts";
import { CHANNELS, buildStablePlaylist, publicChannels } from "./channels.ts";

const MANIFEST_MAX_AGE_MS = 15 * 60_000;
const MANIFEST_MAX_BYTES = 512 * 1024;
const manifestKey = (slug: string): string => `manifests/${slug}.m3u8`;

// SHA-256 IDs of per-runner volunteer credentials. IDs are safe to publish;
// the random bearer credentials themselves stay DPAPI-protected on each runner.
const APPROVED_VOLUNTEER_IDS = new Set<string>([]);

const WORKER_ORIGIN = "https://tvpi.bartek.lol";
const API_CATALOG_PATH = "/.well-known/api-catalog";
const API_CATALOG_TYPE = 'application/linkset+json; profile="https://www.rfc-editor.org/info/rfc9727"';
const API_CATALOG_LINK = '</.well-known/api-catalog>; rel="api-catalog"';
const DISCOVERY_LINK = '</index.md>; rel="alternate"; type="text/markdown", </llms.txt>; rel="describedby", ' + API_CATALOG_LINK;

// Public read-only contract. No push credentials, relay origins or signed URLs.
const PUBLIC_RESOURCES = [
  { path: "/api/channels", operationId: "getChannels", title: "Channel catalog", type: "application/json",
    description: "Stable channel IDs, names and playlist links; no signed upstream URLs." },
  { path: "/api/status", operationId: "getManifestStatus", title: "Manifest freshness", type: "application/json",
    description: "R2 pushed-manifest freshness only; does not verify playback." },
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
  "/api/status": { type: "object", required: ["version", "generatedAt", "meaning", "channels"], properties: {
    version: { type: "integer", const: 1 }, generatedAt: { type: "string", format: "date-time" }, meaning: { type: "string" },
    channels: { type: "array", items: { type: "object", required: ["slug", "manifest", "updatedAt"], properties: {
      slug: { type: "string" }, manifest: { type: "string", enum: ["fresh", "stale", "missing", "unknown"] },
      updatedAt: { type: ["string", "null"], format: "date-time" },
    } } },
  } },
  "/playlist.m3u": { type: "string" },
};
const OPENAPI = {
  openapi: "3.1.0",
  info: { title: "TVPI public API", version: "1.0.0", description: "Read-only channel and playlist discovery. Manifest freshness does not establish playback." },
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
    description: "Read-only stable channel directory, manifest freshness and playlists.",
    capabilities: ["tv-channel-discovery", "manifest-freshness", "playlist"],
    representativeQueries: ["List the available channel URLs", "Check pushed manifest freshness"],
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
User-agent: GoogleOther
User-agent: GoogleOther-Image
User-agent: GoogleOther-Video
User-agent: Google-InspectionTool
User-agent: Google-Extended
User-agent: Applebot
User-agent: Applebot-Extended
User-agent: BingBot
User-agent: DuckDuckBot
User-agent: DuckAssistBot
User-agent: YandexBot
User-agent: YandexFavicons
User-agent: CCBot
User-agent: SemanticScholarBot
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /
Disallow: /push/

User-agent: *
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /
Disallow: /push/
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

GET / or GET /playlist.m3u returns a stable combined M3U. Its entries point to per-channel .m3u8 endpoints on the same Worker. Those endpoints serve a recently pushed manifest where available or fall through to the normal TVPI resolution stack.

## Freshness

TVP upstream signatures are short-lived. Clients should store the stable Worker endpoint, not a resolved tokenized upstream URL. The project can use a Polish residential refresh path because TVP geo-filtering prevents some server-side environments from refreshing every channel directly.

## Public resources

${API_GUIDE}
- [Markdown Worker overview](${WORKER_ORIGIN}/index.md)
- [Human TV page](https://bartek.lol/tv/index.md)
- [Source](https://github.com/trvny/tvpi/tree/main/worker)

## Non-public operation

Maintenance operations require authentication and are outside the public API contract.
`;

function pushedManifest(value: unknown): string | null {
  if (typeof value !== "string" || value.length > MANIFEST_MAX_BYTES) return null;
  return value.trimStart().startsWith("#EXTM3U") ? value : null;
}

async function credentialId(token: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
  return [...new Uint8Array(digest)]
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

async function authorizeVolunteer(request: Request, env: Env): Promise<Request> {
  const headers = new Headers(request.headers);
  headers.delete("X-TVPI-Volunteer");

  const auth = headers.get("Authorization") ?? "";
  const token = auth.startsWith("Bearer ") ? auth.slice("Bearer ".length) : "";
  if (!token.startsWith("v1_")) return new Request(request, { headers });

  const id = await credentialId(token);
  if (APPROVED_VOLUNTEER_IDS.has(id) && env.PUSH_TOKEN) {
    headers.set("Authorization", `Bearer ${env.PUSH_TOKEN}`);
    headers.set("X-TVPI-Volunteer", id);
  }
  return new Request(request, { headers });
}

async function readManifest(env: Env, slug: string): Promise<string | null> {
  try {
    const object = await env.MIRROR.get(manifestKey(slug));
    if (!object) return null;

    const timestamp = Number(object.customMetadata?.ts);
    if (!Number.isFinite(timestamp) || timestamp > Date.now()
      || Date.now() - timestamp > MANIFEST_MAX_AGE_MS) {
      return null;
    }

    return await object.text();
  } catch {
    return null;
  }
}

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

function isPublicStreamPath(path: string): boolean {
  return path === "/"
    || path === "/playlist.m3u"
    || path.endsWith(".m3u")
    || path.endsWith(".m3u8");
}
async function syncManifest(env: Env, slug: string, manifest: string | null): Promise<void> {
  try {
    if (!manifest) {
      await env.MIRROR.delete(manifestKey(slug));
      return;
    }

    await env.MIRROR.put(manifestKey(slug), manifest, {
      httpMetadata: {
        contentType: "application/vnd.apple.mpegurl",
        cacheControl: "no-store",
      },
      customMetadata: { ts: Date.now().toString() },
    });
  } catch {
    // The URL push remains usable even when the optional manifest mirror fails.
  }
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
  if (!pushedManifest(body)) throw new Error("invalid relay playlist");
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
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/$/, "") || "/";

    if (request.method === "POST" && path.startsWith("/push/")) {
      const forwarded = await authorizeVolunteer(request, env);
      let manifest: string | null = null;
      try {
        const body = (await forwarded.clone().json()) as { manifest?: unknown };
        manifest = pushedManifest(body.manifest);
      } catch {
        // The base Worker returns the canonical invalid-JSON response.
      }

      const response = await worker.fetch(forwarded, env, ctx);
      if (response.ok) {
        await syncManifest(env, path.slice("/push/".length), manifest);
      }
      return response;
    }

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

    if ((request.method === "GET" || request.method === "HEAD") && path === "/api/status") {
      if (request.method === "HEAD") {
        return new Response(null, { headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "no-store",
          "Access-Control-Allow-Origin": "*",
          "X-Robots-Tag": "noindex, nofollow",
        } });
      }
      const channels = await Promise.all(CHANNELS.map(async (ch) => {
        try {
          const object = await env.MIRROR.head(manifestKey(ch.slug));
          if (!object) return { slug: ch.slug, manifest: "missing", updatedAt: null };
          const ts = Number(object.customMetadata?.ts);
          const fresh = Number.isFinite(ts) && ts > 0 && ts <= Date.now()
            && Date.now() - ts < MANIFEST_MAX_AGE_MS;
          return {
            slug: ch.slug, manifest: fresh ? "fresh" : "stale",
            updatedAt: Number.isFinite(ts) && ts > 0 ? new Date(ts).toISOString() : null,
          };
        } catch {
          return { slug: ch.slug, manifest: "unknown", updatedAt: null };
        }
      }));
      return new Response(JSON.stringify({
        version: 1, generatedAt: new Date().toISOString(),
        meaning: "R2 pushed-manifest freshness only; playback not verified.",
        channels,
      }), { headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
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

    if (isRead && channel && path.endsWith(".m3u8")) {
      const slug = path.slice(1, -".m3u8".length);
      const manifest = await readManifest(env, slug);
      if (manifest) {
        return new Response(request.method === "HEAD" ? null : manifest, {
          headers: {
            "Content-Type": "application/vnd.apple.mpegurl",
            "Cache-Control": "no-store",
            "Access-Control-Allow-Origin": "*",
            "X-Source": "push-manifest",
            "X-Manifest": "normalized",
            "X-Robots-Tag": "noindex, nofollow",
            "Link": DISCOVERY_LINK,
          },
        });
      }
    }

    const delegated = await worker.fetch(request, env, ctx);
    return isPublicStreamPath(path) ? withStreamDiscovery(delegated) : delegated;
  },

  async scheduled(
    controller: ScheduledController,
    env: Env,
    ctx: ExecutionContext,
  ): Promise<void> {
    return worker.scheduled(controller, env, ctx);
  },
} satisfies ExportedHandler<Env>;
