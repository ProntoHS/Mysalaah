# Challenge Mode Implementation Plan (3.25)

**Goal:** two children on two mats play Star Rally, by 6-digit code or "Find a player".
**Spec:** the design doc "MySalaah Challenge mode: design" (approved 22 Dec 2026).
**Architecture:** one Cloudflare Durable Object ("Lobby") holds codes, the waiting queue and live pairs in
memory and relays small JSON messages. Each mat shows itself on the left and decides only its own paddle's
hits and misses. Standard library WebSocket client, so the updater needs no new packages.
**Execution:** native, inline.

## Constraints
- Off until a grown-up sets a 4-digit PIN; "Find a player" has its own switch.
- No chat, names, photos, locations or stored history. Code lasts 5 minutes; find waits 60 s.
- Prayer steps, call to prayer, sleep, or leaving the screen end any wait or match.
- No new apt/pip packages. Arabic pack gets no new strings. Settings page must not scroll at 1080p.
- Service: wss://salaah-play.square-union-9586.workers.dev ; protocol version 1.

## Review focus
1. No network / Worker not deployed: a kind message, never a freeze.
2. Friend vanishes without closing (Wi-Fi drops): ends after 10 s.
3. Message of the wrong shape from a stranger's client: ignored, never a crash.
4. Lag: the star waits at the friend's paddle for their answer, it is never scored by guesswork.
5. Call to prayer while waiting or playing: match ends on this mat, friend told why.

## Tasks
1. `tools/challenge-worker/` worker.js + wrangler.toml; node tests of the Lobby with fake sockets.
2. `salaah/wsclient.py` (connect in a thread, poll() from the UI); tests against a local server.
3. `salaah/challenge.py` (no Qt): OnlineRules, Match; tests of two Matches wired together with delay.
4. `salaah/challenge_ui.py` overlay + StarRallyScreen hooks, settings, Settings button, strings.
5. Urdu joining; Angels page 10 seam.
6. Two real app screens through `wrangler dev`; suites; sabotage; release.
