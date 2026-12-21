---
name: quota-check
description: Check remaining provider quota (Codex 5h + weekly windows, Neuralwatt subscription + daily free pool) before dispatching subagents, so background work never eats the interactive headroom. Use before every worker/reviewer dispatch, when a provider returns a usage-limit error, or when asked "how much quota is left".
---

# quota-check — provider quota gate

Script: `~/.pi/agent/bin/quota-check` (Node, no dependencies; add `~/.pi/agent/bin` to PATH or call by path).

## Run it

```sh
quota-check                  # human table for every provider + thresholds
quota-check --json           # machine-readable (pools, used/remaining %, reset)
quota-check --gate           # exit 1 if any pool is below its threshold or errored
quota-check --gate --provider codex
quota-check --min-codex-5h 30 --min-codex-weekly 25   # stricter for a big run
```

Exit codes: `0` ok / `1` below threshold or probe error (fail closed) / normal errors on bad args.

## What it reads (and never prints)

| Provider | Pools shown | Source |
|---|---|---|
| `codex` | **5h window**, **weekly window** (remaining %, reset) | `pi auth print-bearer-token --provider openai-codex` → `GET https://chatgpt.com/backend-api/wham/usage` |
| `neuralwatt` | **subscription** energy kWh pool (currently expendable until 2026-12-26), **daily free pool** (informational; drained before the subscription is used) | `NEURALWATT_API_KEY` or `auth.json` → `GET https://api.neuralwatt.com/v1/quota` |

Credentials stay in process memory and go into request headers only. The output contains percentages, kWh, reset times and plan names — never tokens, keys, emails, or account ids. Do not add debug output that changes this.

## Default thresholds (headroom for interactive use)

| Pool | Default minimum remaining |
|---|---:|
| `codex-5h` | 20 % |
| `codex-weekly` | 15 % |
| `neuralwatt-subscription` | **0.1 kWh** buffer (`--min-neuralwatt-sub-kwh`); percent gate off by default (`--min-neuralwatt-sub`) |
| `neuralwatt-daily-free` | 0 % (displayed only) |

The **daily free pool may be consumed completely**: once it is empty, Neuralwatt draws from the normal subscription. Owner (2026-12-21): use the subscription up before the 26th, but keep a **0.1 kWh buffer** (`--min-neuralwatt-sub-kwh`) so background work never drains the pool completely empty. The percent gate is off by default; re-enable with `--min-neuralwatt-sub` / `--min-neuralwatt-free`.

Override with `--min-codex-5h`, `--min-codex-weekly`, `--min-neuralwatt-sub`, `--min-neuralwatt-free` (all in percent remaining). A missing provider credential or HTTP error counts as below threshold in `--gate` (fail closed).

## Gate rule for agent dispatch (ralph loop)

Before **every** subagent dispatch whose route is a metered provider:

1. Run `quota-check --gate --provider <codex|neuralwatt>`.
2. `exit 0` → dispatch.
3. `exit 1` → **do not dispatch on that route**. Report the remaining numbers and the next reset time to the user, and wait (or use an already-approved alternative route). Do not silently switch routes.

This exists so background workers and reviewers do not consume the Codex 5h window the user needs for their own ChatGPT work. While the Neuralwatt subscription's remaining period is expendable (owner's call), prefer `neuralwatt/*` routes for workers/reviewers over Codex — reserve Codex for interactive use. Keep more headroom before long worker runs than before a 1-minute review; raise the `--min-*` values for large dispatches.

## Adding a provider

One entry in `PROVIDERS` inside `~/.pi/agent/bin/quota-check`: `async probe()` returns `{ label, plan, pools: [{ id, label, usedPct, remainingPct, resetInSeconds | resetAt, detail }] }`. Add its threshold key to `thresholds` and a `--min-<id>` flag if it should gate. No other code changes.

## Reading failures

- `no openai-codex token` → `pi auth login openai-codex` (or token expired and refresh failed).
- `usage HTTP 401/403` → token rejected; check `pi auth check --provider openai-codex --no-refresh`.
- `no neuralwatt key` → export `NEURALWATT_API_KEY` or set it via `pi auth`.
- `quota HTTP 401` → key invalid/rotated.
