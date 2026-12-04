# Stage 1 NinjaScript AddOn — ShadowExecutionAddOn.cs

The in-platform half of the shadow-mode path (Stage 0 design §2.1
hop [7]). It receives intents from the host agent through a local
folder channel, submits each one to the **Sim101 simulator only** as
a market entry, attaches the structural stop + target as one
broker-side OCO bracket the moment the entry fills, verifies the
bracket is working (an unattached bracket = critical anomaly →
immediate flatten + alarm), streams every event back as outcome
files, and carries its own independent **15:40 ET hard-flatten**.

**Status: CODE-COMPLETE / NOT COMPILED.** No NinjaTrader/.NET build
environment existed where this was written. First compile happens on
the founder's desktop (setup sheet, Part C). Do not call it tested
until it has compiled in NinjaTrader 8 and run against Sim101 under
the Stage 1 session protocol.

**Simulator-only by construction:** the account name `Sim101` is a
compile-time constant. No setting, file, or intent field can change
it in this build, every submission re-verifies the account name
immediately before submitting, and an intent naming any other
account is refused and alarmed. This build cannot submit an order to
a live account.

## Install (summary — the setup sheet is the authority)

1. Copy `ShadowExecutionAddOn.cs` into
   `Documents\NinjaTrader 8\bin\Custom\AddOns\`.
2. Open NinjaTrader → New → NinjaScript Editor → Compile (F5).
   Fix nothing silently: any compile error stops the setup.
3. Enable it: Control Center → Tools → Options → (or the AddOns
   menu) — confirm "Shadow Execution (Stage 1 — Sim101 only)"
   appears and starts without errors in the Log tab.
4. Create the channel config
   `Documents\NinjaTrader 8\ShadowStage1\shadow_addon_config.json`
   with the current front-month instrument, e.g.
   `{"instrument": "MNQ 03-27"}` — set by hand under the Stage 1
   front-month procedure; the AddOn refuses expired instruments.

## Channel contract

- Inbox (host → AddOn): `intent-<id>.json`,
  `command-flatten-<id>.json`, `command-kill-<id>.json`.
- Outbox (AddOn → host): `outcome-<id>.json` (ACK, FILL, EXIT,
  REJECTION, BRACKET_ANOMALY, FLATTEN, KILL, ALARM) and
  `addon_heartbeat.txt`, touched every second.
