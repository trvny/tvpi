// Augments the wrangler-generated worker-configuration.d.ts (gitignored,
// regenerated in CI via `wrangler types`), which only reflects bindings from
// wrangler.jsonc. PUSH_TOKEN is a Worker secret (set via the Cloudflare API /
// dashboard, deliberately not in wrangler.jsonc), so it needs to be declared
// here by hand. Global `interface Env` merges across files.
interface Env {
  PUSH_TOKEN: string;
  // Optional public origin of scripts/residential_relay.py (e.g. a tunnel hostname).
  // Unset or empty = relay off. Stored as a Worker secret (`wrangler secret put RELAY_ORIGIN`)
  // so it survives deploys and isn't committed, leaving forks unaffected.
  RELAY_ORIGIN?: string;
}
