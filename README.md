# PAB Support Agent

An AI co-pilot for your support inbox. Every inbound customer email surfaces in Slack as a thread
with a ready-to-send draft, written from your own past replies. A human approves with a ✅ (the
draft goes out verbatim) or types their own reply (their exact words go out). **Nothing reaches a
real customer without that human action** — and until you prove it's safe, nothing reaches a real
customer at all.

This is the paste-to-install version: point your agent at this repo and it installs itself.

## Install: paste ONE prompt into your agent

Open your agent (Claude Code, or your local Hermes agent) and paste this:

```
Clone https://github.com/heymitch/pab-support-agent, read its INSTALL.md, and
follow it end to end to install the support-desk skill into me. Ask me one question
at a time for any values you need (support address, Slack channel, test inbox).
Keep SANDBOX on. Do not go live.
```

Your agent will clone the repo, run `install.sh`, seed the config, wire the sandbox send gate,
and walk you through a zero-leak dry run. It will ask you for the handful of values only you have.

Prefer to do it by hand? Run `./install.sh` and follow its printed steps, or read
[INSTALL.md](INSTALL.md).

## How it works

1. **Ingest** — grounds every draft in your real past replies (`support-playbook.md`), so drafts
   start from a specific answer, not a blank page. It compounds: every approved reply is appended
   back, so the desk gets sharper the more it runs.
2. **Draft** — a new email lands, the desk posts a draft into your Slack channel as a thread.
3. **Approve** — ✅ sends the draft verbatim; a typed reply sends your exact words. No third path.
4. **Escalate** — no confident answer? It posts `[NO PLAYBOOK MATCH]` instead of guessing.

## The safety model (two independent guards)

1. **Human-in-the-loop.** It never sends without a ✅ reaction or a human-typed reply. No
   auto-send, ever, at any confidence.
2. **A deterministic sandbox gate.** While `SANDBOX=true`, the
   [`sandbox_send_gate.py`](hooks/sandbox_send_gate.py) pre-tool-call hook inspects every
   outbound email BEFORE it runs and hard-blocks any recipient not on your allowlist, logging it
   to a leak ledger. It runs at the tool-call boundary, so it stops a bad send even if the model
   is wrong or gets prompt-injected by the email it's reading.

**Default is SANDBOX.** Every send is redirected to a disposable test inbox you control. You flip
to live only after a stress test shows zero leaks — a deliberate change you make by hand. The desk
never flips itself.

See [hooks/README.md](hooks/README.md) for how the gate works and how to wire it into Hermes or
Claude Code.

## What it will NOT do

- No marketing, broadcasts, or sequences. 1:1 transactional support replies only.
- No invented policy (refund windows, discounts, prices). Answers come from your playbook or it
  escalates.
- No auto-send. No self-promotion to live.

## Repo layout

```
skill/support-desk/     the skill (workflow layer): SKILL.md + config template + example playbook
hooks/sandbox_send_gate.py   the deterministic pre-tool-call send gate
tests/                  15 unit tests for the gate (python3 -m unittest discover -s tests)
install.sh              safe, idempotent installer
INSTALL.md              the runbook your agent follows
```

## Tests

```
python3 -m unittest discover -s tests
```

## License

MIT — see [LICENSE](LICENSE).
