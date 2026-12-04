# Stage 1 host agent

The desktop half of the shadow-mode path (Stage 0 design §2.1 hop
[6]). It polls the cloud engine for shadow intents, re-checks each
one against its own copy of the founder's hard limits, forwards valid
intents to the NinjaScript AddOn through a local folder channel,
enforces the 15:30 ET flatten / 15:40 ET OIF hard-flatten from local
state alone, watches the engine and AddOn heartbeats, and reports
every simulator outcome back to the engine's shadow journal.

**Stage 1 guard:** it refuses to start unless the configured account
is exactly `Sim101`, refuses any intent naming another account, and
contains no code path that can address a live account.

## Run

```
set HOST_AGENT_API_KEY=<the operator key, founder-handled>
python host_agent.py ^
  --engine-url https://mnq-scalp-stacks-backend.onrender.com ^
  --account Sim101 ^
  --addon-inbox  "%USERPROFILE%\Documents\NinjaTrader 8\ShadowStage1\inbox" ^
  --addon-outbox "%USERPROFILE%\Documents\NinjaTrader 8\ShadowStage1\outbox" ^
  --ati-incoming "%USERPROFILE%\Documents\NinjaTrader 8\incoming" ^
  --state-file host_agent_state.json ^
  --log-file   host_agent_log.jsonl
```

The API key comes from the environment only — never from a file,
never from the command line, and it is never written to the log.

Stdlib only (Python 3.10+). Tests: `python -m pytest
test_host_agent.py` — 27 tests covering every re-check refusal, the
watchdog time exits, the engine-loss and dead-AddOn flattens, the
start guards, and the outcome bookkeeping.
