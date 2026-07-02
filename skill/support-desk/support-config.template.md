# Support Desk: Config Card

Copy this to `support-config.md` and fill it in on install. Values marked `<set on install>`
must be set before the first run. The one that gates going live is `SANDBOX`, and it flips to
`false` ONLY after a stress test shows zero leaks.

## Slack
- **Channel:** `<set on install>` (e.g. `#support-desk`). The queue and the approval surface.
  Drafts post here as threads; ✅ reactions and typed replies here are the send gate.
- **Bot:** must be invited to the channel, with public-channel event scopes
  (`message.channels` + `channels:history`). Reinstall after scope changes.
  `channel_not_found` means access, not config: `/invite` your bot into the channel.

## Email (Composio Gmail)
- **Support address:** `<set on install>` (the address replies send from, e.g. `support@yourdomain.com`).
  Authorized through Composio's connect flow.
- **Send transport (live):** Composio `GMAIL_REPLY_TO_THREAD`, thread preserved so the
  customer sees a normal reply from the support address.
- **Inbound detection:** poll (~60s cron), dedupe by Gmail message id.

## Sandbox (the leak boundary)
- **SANDBOX:** `true` (default). While true, every outbound reply is redirected to the test
  inbox; any recipient not on the allowlist is a hard-fail and a counted leak.
- **Test inbox + allowlist:** `<set on install>`. This is THE leak boundary. A disposable
  inbox you control (e.g. an [AgentMail](https://agentmail.to) address, or any inbox you can
  read). Lock it before the first stress run.
- **Go-live gate:** flip `SANDBOX` to `false` only after a stress test reports ZERO leaks.
  A human makes this change. The desk never flips itself.

## Environment (set these; see `.env.example` at repo root)
- `SUPPORT_SANDBOX` = `true`
- `SUPPORT_SANDBOX_ALLOWLIST` = the same test inbox address(es), comma-separated
- `SUPPORT_LEAK_LEDGER` = path where blocked sends are recorded (default `~/.pab-support-agent/leak-ledger.jsonl`)

These env vars are what the `sandbox_send_gate.py` hook reads. Keep the allowlist here IN SYNC
with the test inbox above — they must be the same address.

## Playbook
- **Path:** `support-playbook.md` in this skill dir. Grounds every draft; grows as approved
  replies and harvested sent replies get appended. Seed it from `support-playbook.example.md`,
  then replace the examples with your own real past replies.

## Send gate
- The deterministic send gate is the `hooks/sandbox_send_gate.py` pre-tool-call hook shipped
  with this repo. Every outbound email tool call is inspected before it runs. This skill is the
  workflow layer and defaults to sandbox.
