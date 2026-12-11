import assert from "node:assert/strict";
import test from "node:test";
import tvpi from "../src/entry.ts";

const ORIGIN = "https://tvpi.travny.workers.dev";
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

async function withFetch(impl, fn) {
  const original = globalThis.fetch;
  const fetches = [];
  globalThis.fetch = async (input, init) => {
    fetches.push(String(input));
    return impl(String(input), init);
  };
  try {
    await fn(fetches);
  } finally {
    globalThis.fetch = original;
  }
}

test("healthy relay: .m3u8 redirects there, .m3u points at the stable .m3u8", async () => {
  const relay = "https://relay-up.example";
  const { env, calls } = environment();
  env.RELAY_ORIGIN = relay + "/";
  const playlist = () =>
    new Response(null, { headers: { "content-type": "application/vnd.apple.mpegurl" } });
  await withFetch(async () => playlist(), async (fetches) => {
    const hls = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8"), env, ctx);
    assert.equal(hls.status, 302);
    assert.equal(hls.headers.get("location"), relay + "/tvp1.m3u8");
    assert.equal(hls.headers.get("x-source"), "relay");
    const again = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8", { method: "HEAD" }), env, ctx);
    assert.equal(again.status, 302, "HEAD follows the relay too");
    assert.equal(again.headers.get("location"), relay + "/tvp1.m3u8");
    const nested = await tvpi.fetch(new Request(ORIGIN + "/tvpinfo.m3u"), env, ctx);
    assert.equal(nested.status, 200);
    const body = await nested.text();
    assert.ok(body.includes(ORIGIN + "/tvpinfo.m3u8"));
    assert.ok(!body.includes("tvp.pl/token"));
    assert.deepEqual(
      fetches,
      [relay + "/tvp1.m3u8", relay + "/tvpinfo.m3u8"],
      "one channel probe each, cached between requests",
    );
  });
  assert.equal(calls.get, 0, "relay path does not read R2");
});

test("unknown slug never consults the relay", async () => {
  const { env } = environment();
  env.RELAY_ORIGIN = "https://relay-unknown.example";
  await withFetch(async () => new Response("nope", { status: 404 }), async (fetches) => {
    const res = await tvpi.fetch(new Request(ORIGIN + "/robots.m3u8"), env, ctx);
    assert.notEqual(res.headers.get("x-source"), "relay");
    assert.ok(!fetches.some((u) => new URL(u).hostname === "relay-unknown.example"));
  });
});

test("relay down, timing out, not a playlist or unset: existing pushed-manifest path", async () => {
  const relays = [
    "https://relay-down.example",
    "https://relay-timeout.example",
    "https://relay-html.example",
    "",
  ];
  for (const relay of relays) {
    const { env } = environment();
    if (relay) env.RELAY_ORIGIN = relay;
    await withFetch(async (url) => {
      const host = new URL(url).hostname;
      if (host === "relay-timeout.example") {
        throw new DOMException("timeout", "TimeoutError");
      }
      if (host === "relay-html.example") {
        return new Response("<html>sign in</html>", { headers: { "content-type": "text/html" } });
      }
      return new Response("down", { status: 502 });
    }, async (fetches) => {
      const hls = await tvpi.fetch(new Request(ORIGIN + "/tvp1.m3u8"), env, ctx);
      assert.equal(hls.status, 200, relay || "unset");
      assert.equal(hls.headers.get("x-source"), "push-manifest");
      assert.deepEqual(fetches, relay ? [relay + "/tvp1.m3u8"] : [], "relay probed iff set");
    });
  }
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
