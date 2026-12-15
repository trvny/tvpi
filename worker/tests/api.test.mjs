import assert from "node:assert/strict";
import test from "node:test";
import tvpi from "../src/entry.ts";

const ORIGIN = "https://tvpi.bartek.lol";
const ctx = { waitUntil() {} };

function environment() {
  const now = Date.now();
  const timestamps = new Map([
    ["tvp1", now - 60_000],
    ["tvp2", now - 20 * 60_000],
    ["tvpinfo", now + 60_000],
  ]);
  const calls = { head: 0, get: 0, lastGetKey: null };
  const env = { MIRROR: {
    async head(key) {
      calls.head++;
      const slug = key.replace("manifests/", "").replace(".m3u8", "");
      if (slug === "tvpsport") throw new Error("R2 transient failure");
      if (!timestamps.has(slug)) return null;
      return { customMetadata: { ts: String(timestamps.get(slug)) } };
    },
    async get(key) {
      calls.get++;
      calls.lastGetKey = key;
      assert.equal(key, "manifests/tvp1.m3u8");
      return { customMetadata: { ts: String(now - 60_000) },
        text: async () => "#EXTM3U\\n#EXT-X-VERSION:3\\n" };
    },
  }};
  return { env, calls };
}

test("GET/HEAD channel catalog exposes stable endpoints and no signed URLs", async () => {
  const { env, calls } = environment();
  const res = await tvpi.fetch(new Request(ORIGIN + "/api/channels"), env, ctx);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("access-control-allow-origin"), "*");
  const body = await res.json();
  assert.equal(body.channels.length, 9);
  assert.equal(body.channels[0].streamUrl, ORIGIN + "/tvp1.m3u8");
  assert.equal(body.playlistUrl, ORIGIN + "/playlist.m3u");
  assert.ok(!JSON.stringify(body).includes("token="));
  const head = await tvpi.fetch(new Request(ORIGIN + "/api/channels", { method: "HEAD" }), env, ctx);
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");
  assert.equal(calls.head, 0);
});

test("GET status describes manifest freshness without claiming playback", async () => {
  const { env, calls } = environment();
  const res = await tvpi.fetch(new Request(ORIGIN + "/api/status"), env, ctx);
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("cache-control"), "no-store");
  const data = await res.json();
  assert.match(data.meaning, /playback not verified/);
  assert.equal(data.channels.length, 9);
  const by = new Map(data.channels.map(ch => [ch.slug, ch.manifest]));
  assert.equal(by.get("tvp1"), "fresh");
  assert.equal(by.get("tvp2"), "stale");
  assert.equal(by.get("tvpinfo"), "stale");
  assert.equal(by.get("tvpsport"), "unknown");
  assert.equal(by.get("tvpdokument"), "missing");
  assert.equal(calls.head, 9);
  const head = await tvpi.fetch(new Request(ORIGIN + "/api/status", { method: "HEAD" }), env, ctx);
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");
  assert.equal(calls.head, 9, "HEAD does not read R2");
});

test("legacy playlist and normalized manifest still share the catalog", async () => {
  const { env, calls } = environment();
  const playlist = await tvpi.fetch(new Request(ORIGIN + "/playlist.m3u"), env, ctx);
  assert.equal(playlist.status, 200);
  const body = await playlist.text();
  assert.equal(body.split("#EXTINF:").length - 1, 9);
  const hls = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8"), env, ctx);
  assert.equal(hls.status, 200);
  assert.equal(hls.headers.get("x-manifest"), "normalized");
  assert.equal(calls.lastGetKey, "manifests/tvp1.m3u8");
  assert.match(await hls.text(), /#EXTM3U/);
});

test("private relay serves master, nested playlists, URI attributes and media on the canonical host", async () => {
  const { env, calls } = environment();
  const requests = [];
  env.RELAY = { async fetch(url, init) {
    requests.push({ url, init });
    assert.equal(new URL(url).origin, "http://127.0.0.1:8787");
    assert.equal(init.redirect, "manual");
    assert.equal(init.headers.get("x-tvpi-remote"), "1");
    const path = new URL(url).pathname;
    if (init.method === "HEAD") return new Response(null, { headers: { "content-type": "application/vnd.apple.mpegurl" } });
    if (path.endsWith("/segment.ts")) {
      assert.equal(init.headers.get("range"), "bytes=0-2");
      return new Response("abc", { status: 206, headers: { "content-type": "video/mp2t", "content-range": "bytes 0-2/10", "cache-control": "public, max-age=600" } });
    }
    const body = path === "/tvp1.m3u8"
      ? '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\nhttps://tvpi-live.bartek.lol/tvp1/p/variant.m3u8\n'
      : '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="/tvp1/x/abcdefgh"\nsegment.ts?tag=1\n';
    return new Response(body, { headers: { "content-type": "application/vnd.apple.mpegurl" } });
  }};
  const hls = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8"), env, ctx);
  assert.equal(hls.status, 200);
  assert.equal(hls.headers.get("location"), null);
  const master = await hls.text();
  assert.ok(master.includes(ORIGIN + "/tvp1/p/variant.m3u8"));
  assert.ok(!master.includes("tvpi-live"));
  const head = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8", { method: "HEAD" }), env, ctx);
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");
  assert.equal(hls.headers.get("cache-control"), "no-store", "master playlist is not edge-cached");
  assert.equal(hls.headers.get("cloudflare-cdn-cache-control"), "no-store");
  const nested = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/variant.m3u8"), env, ctx);
  assert.equal(nested.headers.get("cache-control"), "public, max-age=0, must-revalidate");
  assert.equal(nested.headers.get("cloudflare-cdn-cache-control"),
    "public, max-age=2, stale-while-revalidate=4");
  const body = await nested.text();
  assert.ok(body.includes('URI="' + ORIGIN + '/tvp1/x/abcdefgh"'));
  assert.ok(body.includes(ORIGIN + "/tvp1/p/segment.ts?tag=1"));
  const media = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/segment.ts?tag=1", { headers: { Range: "bytes=0-2" } }), env, ctx);
  assert.equal(media.status, 206);
  assert.equal(media.headers.get("cache-control"), "public, max-age=600",
    "segments keep the relay's client-facing cache policy");
  assert.equal(media.headers.get("cloudflare-cdn-cache-control"), "no-store",
    "segments must not enter Workers Cache as a side effect");
  assert.equal(media.headers.get("content-range"), "bytes 0-2/10");
  assert.equal(await media.text(), "abc");
  const m3u = await tvpi.fetch(new Request("https://tvpi.travny.workers.dev/tvp1.m3u"), env, ctx);
  assert.ok((await m3u.text()).includes(ORIGIN + "/tvp1.m3u8"));
  assert.equal(requests.length, 4);
  assert.equal(calls.get, 0);
});

test("unknown media paths do not reach private relay; writes are rejected", async () => {
  const { env } = environment();
  env.RELAY = { fetch() { assert.fail("unexpected relay fetch"); } };
  const write = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/segment.ts", { method: "POST" }), env, ctx);
  assert.equal(write.status, 405);
  const unknown = await tvpi.fetch(new Request(ORIGIN + "/unknown/p/segment.ts"), env, ctx);
  assert.equal(unknown.status, 404);
  assert.equal(unknown.headers.get("cache-control"), "no-store",
    "error responses must not be heuristically edge-cached");
  const invalid = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/encoded%5csegment.ts"), env, ctx);
  assert.equal(invalid.status, 404);
});

test("relay refuses external and cross-channel playlist URIs", async () => {
  const { env } = environment();
  for (const uri of ["https://outside.example/stream.ts", "/tvp2/p/segment.ts", "/tvp1/p/%2e%2e/secret"]) {
    env.RELAY = { async fetch() { return new Response("#EXTM3U\n" + uri + "\n", { headers: { "content-type": "application/vnd.apple.mpegurl" } }); } };
    const response = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/variant.m3u8"), env, ctx);
    assert.equal(response.status, 503);
    assert.equal(response.headers.get("location"), null);
  }
});

test("unavailable relay preserves the existing pushed-manifest fallback", async () => {
  const { env } = environment();
  env.RELAY = { async fetch() { throw new Error("offline"); } };
  const hls = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8"), env, ctx);
  assert.equal(hls.status, 200);
  assert.equal(hls.headers.get("x-source"), "push-manifest");
  const media = await tvpi.fetch(new Request(ORIGIN + "/tvp1/p/segment.ts"), env, ctx);
  assert.equal(media.status, 503);
});

test("public discovery catalogs are readable without storage and exclude maintenance routes", async () => {
  const { env, calls } = environment();
  const catalogPath = "/.well-known/api-catalog";
  const catalog = await tvpi.fetch(new Request(ORIGIN + catalogPath), env, ctx);
  assert.equal(catalog.status, 200);
  assert.match(catalog.headers.get("content-type"), /^application\/linkset\+json; profile=/);
  assert.equal(catalog.headers.get("access-control-allow-origin"), "*");
  const linkset = (await catalog.json()).linkset;
  const openapi = await tvpi.fetch(new Request(ORIGIN + "/openapi.json"), env, ctx);
  const spec = await openapi.json();
  assert.deepEqual(Object.keys(spec.paths), ["/api/channels", "/api/status", "/playlist.m3u"]);
  assert.deepEqual(linkset.map(e => e.anchor), Object.keys(spec.paths).map(p => ORIGIN + p));
  assert.match(spec.paths["/api/status"].get.description, /does not verify playback/);
  const head = await tvpi.fetch(new Request(ORIGIN + catalogPath, { method: "HEAD" }), env, ctx);
  assert.equal(head.status, 200);
  assert.equal(head.headers.get("link"), '</.well-known/api-catalog>; rel="api-catalog"');
  assert.equal(await head.text(), "");
  const denied = await tvpi.fetch(new Request(ORIGIN + catalogPath, { method: "POST" }), env, ctx);
  assert.equal(denied.status, 405);
  const ard = await tvpi.fetch(new Request(ORIGIN + "/.well-known/ard.json"), env, ctx);
  assert.equal((await ard.json()).entries[0].url, ORIGIN + catalogPath);
  for (const path of ["/llms.txt", "/llms-full.txt", "/index.md"]) {
    const response = await tvpi.fetch(new Request(ORIGIN + path), env, ctx);
    const guide = await response.text();
    for (const resource of [...Object.keys(spec.paths), catalogPath, "/openapi.json", "/.well-known/ard.json"]) {
      assert.ok(guide.includes(ORIGIN + resource), resource);
    }
  }
  assert.equal(calls.head, 0);
  assert.equal(calls.get, 0);
});
