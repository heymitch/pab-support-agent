#!/usr/bin/env bash
#
# install.sh — installs the support-desk skill into your local agent.
#
# Safe by design:
#   - It copies SKILL.md into your agent's skills load path.
#   - It SEEDS support-config.md and support-playbook.md from templates ONLY if they
#     don't already exist, so re-running never clobbers your filled-in config or your
#     grown playbook.
#   - It does NOT wire the hook or flip SANDBOX for you. Those are deliberate steps
#     it prints at the end, because they need your real values and your inspection.
#
# Override the destination with:  SUPPORT_SKILL_DIR=/path ./install.sh

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO_DIR/skill/support-desk"

# --- Decide where the skill goes (inspect, don't assume) ---
if [ -n "${SUPPORT_SKILL_DIR:-}" ]; then
  DEST="$SUPPORT_SKILL_DIR"
elif [ -d "$HOME/.hermes" ]; then
  DEST="$HOME/.hermes/skills/support/support-desk"
  AGENT="Hermes"
elif [ -d "$HOME/.claude" ]; then
  DEST="$HOME/.claude/skills/support-desk"
  AGENT="Claude Code"
else
  echo "Could not find ~/.hermes or ~/.claude." >&2
  echo "Set SUPPORT_SKILL_DIR=/your/agent/skills/support-desk and re-run." >&2
  exit 1
fi
AGENT="${AGENT:-your agent}"

echo "==> Installing support-desk into: $DEST  ($AGENT)"
mkdir -p "$DEST"

# SKILL.md: always refresh (it is not user-edited).
cp "$SRC/SKILL.md" "$DEST/SKILL.md"
echo "    copied SKILL.md"

# Config: seed from template only if not already present.
if [ -f "$DEST/support-config.md" ]; then
  echo "    kept existing support-config.md (not overwritten)"
else
  cp "$SRC/support-config.template.md" "$DEST/support-config.md"
  echo "    seeded support-config.md from template  <-- FILL THIS IN"
fi

# Playbook: seed from example only if not already present.
if [ -f "$DEST/support-playbook.md" ]; then
  echo "    kept existing support-playbook.md (not overwritten)"
else
  cp "$SRC/support-playbook.example.md" "$DEST/support-playbook.md"
  echo "    seeded support-playbook.md from example  <-- REPLACE WITH YOUR REPLIES"
fi

# --- Run the gate's tests so you know the safety hook works on this machine ---
echo "==> Testing the sandbox send gate"
if command -v python3 >/dev/null 2>&1; then
  ( cd "$REPO_DIR" && python3 -m unittest discover -s tests >/dev/null 2>&1 ) \
    && echo "    gate tests PASS" \
    || echo "    WARNING: gate tests failed — do NOT go live until they pass"
else
  echo "    python3 not found — the send gate needs it. Install python3 before going live."
fi

cat <<EOF

==> Files are in place. Three steps remain (they need YOUR values — do them, don't skip):

  1. FILL IN CONFIG
     Edit: $DEST/support-config.md
     Set the Slack channel, the support email address, and the test inbox + allowlist.
     Leave SANDBOX = true.

  2. SET ENV + WIRE THE HOOK
     Copy $REPO_DIR/.env.example to $REPO_DIR/.env and set:
       SUPPORT_SANDBOX=true
       SUPPORT_SANDBOX_ALLOWLIST=<your test inbox, same as the config>
     Then register hooks/sandbox_send_gate.py as a pre-tool-call hook.
     See: $REPO_DIR/hooks/README.md  (Hermes and Claude Code both covered)

  3. RELOAD + DRY RUN
     Reload your agent so it picks up the skill, then send a test email into the
     support inbox and watch the draft appear in Slack. Approve it and confirm the
     reply landed in your TEST inbox, not the sender. Zero real inboxes hit = pass.

  Do NOT set SANDBOX=false until that dry run shows zero leaks.
EOF
