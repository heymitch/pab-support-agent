# Install Runbook — for the AGENT reading this

**You are the coding/agent assistant a human just asked to install the PAB Support Agent.**
Your job: install the `support-desk` skill into this machine's agent, wire the sandbox send
gate, and prove it runs in SANDBOX (no real customer is ever hit). Do NOT improvise the wiring.
**Inspect the real config at each step; never assume paths.** When you need a value only the
human has (their support address, their test inbox), ASK for it — one question at a time.

## 0. Get the repo onto this machine
If you are not already inside a clone of `heymitch/pab-support-agent`, clone it:
```
git clone https://github.com/heymitch/pab-support-agent.git
cd pab-support-agent
```

## 1. Run the installer
```
./install.sh
```
This copies the skill into your skills load path (it auto-detects Hermes `~/.hermes` or Claude
Code `~/.claude`; override with `SUPPORT_SKILL_DIR=/path`), seeds the config and playbook from
templates without clobbering existing ones, and runs the send-gate tests. Read its output — it
ends with the three steps below.

## 2. Fill in the config (ask the human)
Open the seeded `support-config.md` in the install destination. Ask the human for, and set:
- **Slack channel** — where drafts post and approvals happen. The bot must be invited to it
  (`/invite` your bot). `channel_not_found` later means access, not config.
- **Support email address** — the Gmail the desk reads and sends from, connected via Composio.
- **Test inbox + allowlist** — a disposable inbox the human controls (e.g. an AgentMail
  address). This is THE leak boundary. Nothing ships until it is set.
- **SANDBOX: leave `true`.** Do not flip it.

## 3. Set env + wire the send gate (deterministic backstop)
- Copy `.env.example` to `.env` and set `SUPPORT_SANDBOX=true` and
  `SUPPORT_SANDBOX_ALLOWLIST=<the test inbox from step 2>`. The allowlist MUST match the test
  inbox exactly.
- Register `hooks/sandbox_send_gate.py` as a **pre-tool-call hook** that runs before Gmail send
  tools. Follow `hooks/README.md` for your harness (it has the Hermes and Claude Code wiring).
  Use a BROAD tool matcher — over-matching is a harmless no-op, under-matching is a leak.
- Confirm the gate works on this machine: `python3 -m unittest discover -s tests` → 15 pass.

## 4. Wire the tools (INSPECT each; a missing one is where installs fail)
- **Composio Gmail:** confirm the support address is connected (Composio status). The desk uses
  `GMAIL_FETCH_EMAILS` and `GMAIL_REPLY_TO_THREAD`.
- **Slack:** the bot is a MEMBER of the configured channel and can post there, with
  `channels:history`. If the desk goes silent later, this is almost always why.
- **Test inbox:** reachable by the human (to confirm redirected sends land there).
- If any of these is missing, STOP and report rather than half-installing.

## 5. Reload the agent and verify the skill loads
Reload however this agent runs (e.g. Hermes gateway reload / launchd; or restart Claude Code).
Verify the skill is listed and enabled (e.g. `hermes skills list` shows `support-desk`).

## 6. DRY RUN in SANDBOX (prove zero leaks end to end)
With `SANDBOX=true`, have the human send a test email INTO the support inbox from an address
they control, then watch the full loop:
- **6a.** A draft thread appears in the Slack channel: the test email as parent, the drafted
  reply marked `DRAFT: react with ✅ to send, or type your own reply.`
- **6b.** React with ✅ on the draft.
- **6c.** A `Sent ✅` confirmation posts back into the thread.
- **6d.** Open the TEST inbox and confirm the reply landed THERE, not at the address it was sent
  from. The recipient was rewritten and the gate allowed it. Zero real inboxes hit.

Also test the guardrails:
- **Gate bites:** temporarily point a draft at a non-allowlisted address (or trust the rewrite)
  and confirm the hook BLOCKS it and writes a line to the leak ledger. A blocked leak is the
  gate working, not a bug.
- **Typed reply:** on another thread, type your own reply instead of ✅. Confirm your exact
  words go out (redirected to the test inbox), not the draft.
- **Escalation:** send a question the playbook cannot answer. Confirm the desk posts
  `[NO PLAYBOOK MATCH]` instead of inventing an answer.

## 7. Report
Tell the human: the skill is enabled, the dry-run outcome, and explicitly
**"zero leaks: every test send landed in the test inbox, no real address touched."** Note
anything you had to decide or any tool that was not wired.

## NEVER (carry these into the install)
- NEVER flip `SANDBOX` to `false` during install. Going live is a separate, deliberate step the
  human takes after a clean zero-leak stress test.
- NEVER wire the desk to send marketing or a sequence. It sends 1:1 support replies only, and
  only on a ✅ or a typed reply.
- NEVER assume a path. Inspect the config. If Composio Gmail, the Slack bot, or the test inbox
  is not wired, STOP and report rather than half-installing.
