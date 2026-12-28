# Phase 1 — Reliability (Ghanima 2.3.0)

This document describes the reliability layer added in 2.3.0: the claim ledger, the
verification receipts, the retry policy, the Store Health fields, the local APIs and
the Store Adapter interface. It is written for contributors and for anyone auditing
what Ghanima claims to know.

## Principles

1. **Never report an unverified claim as verified.** A claim is `verified` only when a
   store-side check in the bundled browser engine confirmed it. If a store gives no way
   to check independently, the claim is recorded as `claimed` or `unverified`, never as
   `verified`.
2. **Never claim the same game twice.** Once a claim is in a terminal state
   (`claimed`, `verified`, `unverified`, `manual`) no automatic or per-offer claim can
   start again. Only an explicit manual unmark removes the ledger entry.
3. **Every operation is traceable and resumable.** Attempts are idempotent, results
   are monotonic, and every change appends a numbered event to `library.json`.
4. **The data stays local and additive.** `library.json` is migrated from schema 1 to
   schema 2 by adding keys; no existing offer or setting is dropped.
5. **The Python core never executes a store claim.** It has no store session and no
   password. It records attempts and asks the bundled engine; the adapter interface
   describes that route explicitly (`claim_route: "engine"`).

## Claim state machine

| State | Meaning | Terminal | Offer `claimed` |
|---|---|---|---|
| `pending` | One attempt is in flight (stale after 15 minutes) | no | false |
| `claimed` | The engine confirmed the store accepted the claim; not independently verified yet | yes | true |
| `verified` | A store-side check confirmed the claim (see methods below) | yes, sticky | true |
| `unverified` | The claim was accepted/recorded but could not be independently confirmed | yes | true |
| `failed` | The attempt failed; retry after `next_retry_at` | no | false |
| `needs_login` | The store session is signed out; sign in then retry immediately | no | false |
| `manual` | The user marked the game as claimed by hand | yes | true |

Allowed transitions:

- new → `pending` → `claimed` | `verified` | `unverified` | `failed` | `needs_login`
- `failed` → `pending` (after `next_retry_at`) → any result
- `needs_login` → `pending` (immediately) → any result
- `pending` older than 15 minutes → `pending` (new attempt allowed)
- `claimed` → `verified` | `unverified`; `unverified` → `verified`; `manual` → `verified` | `unverified` | `claimed`
- `verified` → nothing (downgrades and failures are rejected as `protected`)
- any terminal → removed only by an explicit manual unmark

Each claim record in `state.claims` (and on `offer.claim`):

```json
{
  "offer_id": "steam:123",
  "platform": "steam",
  "title": "Example Game",
  "link": "https://store.steampowered.com/app/123/",
  "state": "verified",
  "origin": "dashboard | engine | legacy | manual | verify",
  "attempts": 1,
  "consecutive_failures": 0,
  "attempt_id": "…",
  "attempt_ids": ["…"],
  "last_attempt_at": "…", "last_result_at": "…", "last_result_attempt": "…",
  "claimed_at": "…", "verified_at": "…",
  "verification": {"result": "verified", "method": "steam-library", "checked_at": "…", "note": null},
  "last_error": {"code": "network", "message": "…", "at": "…", "retry_after_s": null},
  "next_retry_at": null,
  "fingerprint": "steam||game 100|2026-12-05T11:00:00Z",
  "updated_at": "…"
}
```

### Idempotency rules

- `attempt` is idempotent on `attempt_id`: replaying the same start while it is the
  current pending attempt returns `duplicate: true` without counting another attempt.
  An older attempt id returns `already_attempted`.
- A new attempt while one is pending returns `in_progress`; a stale pending attempt may
  be retried.
- A terminal claim returns `already_claimed` (or `verified` for verified claims).
- A failed claim before `next_retry_at` returns `retry_wait` with `retry_after_s`.
- The result endpoint ignores results for an older attempt (`stale_attempt`), repeated
  identical results (`duplicate`) and anything that would downgrade a terminal claim
  (`protected`). `verified` requires a verification method.
- Legacy offers marked `claimed` before 2.3.0 are backfilled as `unverified`
  (`origin: "legacy"`), so they are never claimed again but are never shown as verified.
- Engine list `claimed: true` marks without outstanding evidence become `unverified`
  (`origin: "engine"`, method `engine-list`); a `claimed: false` mark never clears a
  terminal claim.

## Verification receipts

The extension adds a `verification` block to new `claimHistory` records (and therefore
to the bridge `claimHistory`), and the dashboard imports it into the ledger:

| Store | Method | Evidence | Honest limit |
|---|---|---|---|
| Steam | `steam-library` | `store.steampowered.com/dynamicstore/userdata/` — `rgOwnedApps` contains the app id | An empty list is what an anonymous request returns, so empty/unavailable is `unverified`, never `verified` and never "signed out" |
| GOG | `gog-status` | `/giveaway/status` `isClaimed` after claiming | A fresh claim can take a moment to show; a `false`/unknown answer stays `unverified` |
| Epic | `epic-confirmation` | The store page's own confirmation text / launcher prompt / "In Library" transition | This is the store page confirming the order, **not** an independent account-library lookup |
| IndieGala | `indiegala-api` | The add-to-library API acknowledgement (`ok`/`added`) | No separate library HTML check is used |
| Fab, Prime Gaming | (none) | — | Recorded as `unverified` |

Historic claim-history rows without a `verification` block are imported as `unverified`
with method `engine-history`. Records that match no current offer are kept with a
synthetic id `engine:<platform>:<sha1(link or title|claimedAt)[:12]>` so old claims are
still visible in Activity.

## Retry and backoff

### Offer discovery (Python — Epic and Steam)

- Retry only transient failures: HTTP 429/500/502/503/504, `URLError`, timeouts,
  `ConnectionError` and truncated/invalid JSON. Client errors (401/403/404/...) are
  never retried.
- Backoff: `min(cap, base * 2^attempt)` with additive jitter
  `uniform(0, jitter * delay)`.
- `Retry-After` is parsed as delta-seconds or an HTTP-date and used instead of the
  exponential delay when it asks for longer (capped at 120 s).
- Policies: Epic `{retries: 2, base: 1.0 s, cap: 12 s, jitter: 0.35}`; Steam search
  `{retries: 2, base: 0.8 s, cap: 8 s, jitter: 0.35}`; Steam app details are not retried.
- Every fetch result carries `attempts`, `retries`, `error_code`, `http_status` and
  `retry_after_s`; failures also keep a friendly Arabic `error` (translated by the UI).

### Claim attempts

`claim_retry_delay(platform, consecutive_failures, retry_after_s)` in
`ghanima/claims.py` grows per store and is capped:

| Store | Backoff sequence (seconds) |
|---|---|
| Epic | 60, 180, 600, 1800, 3600 |
| Steam | 30, 120, 300, 900, 1800 |
| GOG | 45, 180, 600, 1800, 3600 |
| IndieGala | 30, 120, 300, 900, 1800 |
| other | 60, 180, 600, 1800, 3600 |

A store-provided `retry_after_s` wins when it is longer (capped at 24 h). Success resets
the failure streak. `needs_login` has no `next_retry_at` (retry right after sign-in).
The attempt response tells the UI exactly when a retry is allowed and for how long to
wait; the extension keeps its own per-store pacing as before.

### Extension network retry

`fetchWithRetry` keeps its retry count but honours `Retry-After` on 429/503 (seconds or
HTTP-date, capped) and adds jitter to its 2 s / 5 s / 10 s delays.

## Store Health Monitor fields

`state.source_status[store]` (stores: `epic`, `steam`, `gog`, `indiegala`):

```json
{
  "ok": true,
  "count": 3,
  "error": null,
  "elapsed_ms": 412,
  "checked_at": "…",
  "last_success": "…",
  "consecutive_failures": 0,
  "total_failures": 2,
  "last_failure_at": "…",
  "attempts": 1,
  "retries": 0,
  "error_code": null,
  "http_status": null,
  "retry_after_s": null,
  "next_retry_at": null
}
```

Error codes: `rate_limited`, `http_server`, `http_client`, `timeout`, `network`,
`invalid_response`, `unknown_error`, `unexpected_error`, plus `engine_only` for an
engine store when asked to scan from Python. `next_retry_at` is a display/scheduling
hint (30 s doubling to 900 s, or the store's Retry-After if longer). GOG/IndieGala rows
come from the engine sync; their `elapsed_ms` is 0 because the Python core does not
time the browser. The Activity page combines these with the bridge's sign-in state
(`true` / `false` / `null` = unknown) and its active check/claim problems. Missing data
is shown as unknown, never as healthy.

## HTTP API additions (all require `X-App-Token`)

| Endpoint | Body | Response (besides `ok` and `state`) |
|---|---|---|
| `POST /api/claims/attempt` | `{offer_id, attempt_id?}` | `allowed, duplicate, reason, retry_after_s, claim` |
| `POST /api/claims/result` | `{offer_id, state, attempt_id?, code?, message?, verification?, claimed_at?, retry_after_s?}` | `applied, duplicate, reason, claim` |
| `POST /api/claims/verify` | `{offer_id, result, method, checked_at?, note?}` | `applied, reason, claim` |
| `POST /api/claims/import` | `{records: [engine ClaimRecord…]}` (≤200) | `imported, updated, unchanged, rejected, event_seq` |

`GET /api/state` additionally exposes `claims`, `events`, `event_seq` and each offer's
`claim`. Request bodies stay limited to 64 KiB (JSON objects only); strings are trimmed
and truncated; `verified` requires a method; import records cannot open URLs or trigger
claims. `events` is an append-only ring of the latest 500 entries with a monotonically
increasing `seq`. Event types: `claim_requested`, `claim_claimed`, `claim_verified`,
`claim_unverified`, `claim_failed`, `claim_needs_login`, `claim_imported`,
`manual_claimed`, `manual_unmarked`.

## Store Adapter interface

`ghanima/adapters.py` introduces the `StoreAdapter` protocol with `info` and five
methods: `discover`, `validate`, `claim`, `verify`, `sync`. The registry contains four
adapters (`epic`, `steam`, `gog`, `indiegala`); `scan_adapters()` returns the two that
the Python fetchers discover, and `fetch_all` now iterates adapters instead of
hard-coding stores. GOG and IndieGala are engine adapters: their `discover()` reports
`engine_only`, their allowed hosts come from the adapter (used by the engine offer
sync), and the claim method describes the route (`route: "engine"`,
`executable_by_core: false`) rather than pretending the core can claim. The planned
next step is moving the per-store claim/verify logic behind this interface too; the
existing engine stays unchanged until then.

## Bundled engine version and the cached service worker

The bundled extension is version **4.4.1** for this release (manifest versions are distinct from
the app version). Real upgrade testing found that Chromium/Edge could keep executing a stale
service-worker script from an older unpacked engine even after the extension files changed — and
even after the manifest version was bumped. The dashboard then talked to old bridge code: it
answered `claimOffer` with `unknown-action`, and the GOG/IndieGala lists were missing.

To make upgrades deterministic, `prepare_engine_cache()` in `ghanima/browser.py` runs at startup,
before the browser opens:

1. It hashes every file in `extension/` except the per-run `bridge-secret.json*` and writes the
   fingerprint to `data/engine-cache.json`.
2. When the fingerprint differs from the previous run (including the first run after upgrading to
   2.3.0), it removes `<profile>/Default/Service Worker` from the app's own browser profile.
3. It records the fingerprint only after the cache removal succeeds; a locked profile is retried on
   the next start.

Only cached service-worker scripts are removed. Cookies, passwords, local storage, extension
storage (claim history, login state) and the ledger are stored elsewhere and are not touched. The
extension version should still be bumped with every engine change so diagnostics (`ping` reports
the manifest version) and future browser behaviour stay clear.

## Tests

- `tests/test_phase1.py` — ledger, state machine, idempotency, backoff, event ring,
  imports, health counters, adapter metadata, engine cache refresh, `Retry-After`
  parsing/backoff and the new HTTP endpoints.
- `tests/test_sources.py`, `test_store.py`, `test_server.py`, `test_engine_offers.py`
  and the rest of the Python suite run unchanged.
- `tests/ui/i18n_ui_test.py` — Playwright UI tests for the Activity page, claim states,
  store health, both languages and responsive layouts.
- Extension: `npm test` (vitest) covers verification metadata, claim-history parsing,
  GOG status helper, IndieGala sign-out handling and network `Retry-After`/jitter.
