# DR-0002 — Backend framework: FastAPI (not stdlib)

**Date:** 2026-12-10
**Status:** Accepted
**Context milestone:** M1
**Decider:** Claude's call, per design doc §5 ("FastAPI or stdlib — Claude's call, justified in the milestone doc").

## Decision

Use **FastAPI** (ASGI, served by **uvicorn**, single worker) for the local
backend. Reject a hand-rolled `http.server`/stdlib server.

## Rationale

The design doc gives Claude the call and asks for justification. Weighing the
two against the §4 constraints ($0 budget, CPU-only 2013 laptop, local-first,
mobile-first React frontend over localhost):

**Why FastAPI wins**

- **Free and light.** FastAPI + Starlette + pydantic + uvicorn are MIT/BSD and
  pure-Python (uvicorn's optional C speedups are not required). No paid tiers,
  no services — satisfies §2/§4 budget rules. Memory footprint is tens of MB,
  fine next to "one heavy model loaded at a time" (§4 RAM rule).
- **Typed contracts for free.** Pydantic models give request/response validation
  and automatic OpenAPI docs at `/docs`. For a provenance-first app where "no
  unlabeled numbers anywhere in the UI" (§5.2) is a hard rule, a schema that
  *forces* every descriptor to carry its model/version/units is a correctness
  asset, not a nicety.
- **Clean pairing with Vite.** The React dev server proxies `/api/*` to uvicorn;
  in production the same FastAPI process serves the built static frontend. One
  command, one localhost origin, no CORS gymnastics for Alek.
- **Windows wheels.** All backend deps install from wheels on `win_amd64` (no
  build toolchain needed on the ASUS). Verified for the heaviest dep, RDKit, in
  DR-0003.
- **Testability.** `fastapi.testclient.TestClient` (over httpx) lets pytest hit
  the real app in-process — the M1 exit gate runs end-to-end in CI without a
  live server or a browser.

**Why not stdlib**

- `http.server` has no routing, no validation, no schema, no docs. Rebuilding
  those by hand is more code, more bugs, and directly undermines the
  "every number labeled" guarantee (easy to forget a field with manual JSON).
  The savings (a few MB of deps) are irrelevant on a 16 GB machine with the
  venv on E:.

## Scope / constraints honored

- Single uvicorn worker, bound to `127.0.0.1` only (local-first; no network
  exposure, no Tailscale dependency — §4 network rule).
- No background task queue in M1; long jobs (docking, generation) arrive in
  M4/M6 behind a resumable/cancellable interface (§4 CPU rule) — FastAPI
  `BackgroundTasks`/async is sufficient and adds no new dependency.

## Pinned versions

Recorded in DR-0003 (fastapi 0.166.0, uvicorn 0.56.0, pydantic 2.14.4).
