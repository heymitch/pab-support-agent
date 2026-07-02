#!/usr/bin/env python3
"""
sandbox_send_gate.py — deterministic pre-tool-call send gate for the PAB Support Agent.

This is the SECOND of two independent guards (the first is the human ✅ / typed-reply
gate in the skill itself). While the agent is in SANDBOX mode, this hook inspects every
outbound email tool call BEFORE it runs and BLOCKS any send whose recipient is not on the
allowlist. A blocked send is recorded in a leak ledger.

Why a hook and not a service:
    The agent sends mail through its own Composio (or Gmail) MCP connection. There is no
    standalone credential a separate "send service" could use. So enforcement has to live
    at the tool-call boundary, where the harness lets a pre-tool-call hook veto the call.

Why recursive recipient scanning and not tool-name matching:
    A Composio Gmail send can arrive flat (GMAIL_REPLY_TO_THREAD with recipient_email=...)
    or wrapped (COMPOSIO_MULTI_EXECUTE_TOOL with the real call nested in a batch). Matching
    a tool NAME misses the wrapped case silently. Instead we walk the whole arguments blob
    and pull every recipient-shaped field, at any depth. Unknown shape still gets inspected.

Contract (harness-agnostic):
    - Reads the tool call as JSON on stdin.
    - ALLOW  -> exit 0, prints {"action":"allow"} on stdout.
    - BLOCK  -> exit 2, prints {"action":"block","reason":...} on stdout AND reason on stderr.
      (exit 2 is the widely respected "block" convention; the JSON covers Hermes-style hooks.)

Config (env, with safe defaults):
    SUPPORT_SANDBOX            "true"/"false"  default "true"  (fail-safe: anything but an
                                               explicit false keeps sandbox ON)
    SUPPORT_SANDBOX_ALLOWLIST  comma-separated allowed recipient addresses (case-insensitive)
    SUPPORT_LEAK_LEDGER        path to append blocked sends (JSONL)
                                default: ~/.pab-support-agent/leak-ledger.jsonl
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

# Keys that name an email recipient. Matched case-insensitively, exact key name only
# (so a message BODY that mentions an address is never treated as a recipient).
RECIPIENT_KEYS = {
    "to",
    "cc",
    "bcc",
    "recipient",
    "recipients",
    "recipient_email",
    "recipient_emails",
    "to_email",
    "to_emails",
    "deliver_to",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def sandbox_on() -> bool:
    """Fail-safe: sandbox is ON unless the env var is the explicit string 'false'."""
    return os.environ.get("SUPPORT_SANDBOX", "true").strip().lower() != "false"


def load_allowlist() -> set:
    raw = os.environ.get("SUPPORT_SANDBOX_ALLOWLIST", "")
    return {a.strip().lower() for a in raw.split(",") if a.strip()}


def ledger_path() -> str:
    default = os.path.join(os.path.expanduser("~"), ".pab-support-agent", "leak-ledger.jsonl")
    return os.environ.get("SUPPORT_LEAK_LEDGER", default)


def _emails_from_value(value) -> list:
    """Pull email addresses out of a recipient value (string, 'Name <a@b>', or list)."""
    found = []
    if isinstance(value, str):
        found.extend(EMAIL_RE.findall(value))
    elif isinstance(value, list):
        for item in value:
            found.extend(_emails_from_value(item))
    elif isinstance(value, dict):
        # e.g. {"email": "a@b.com", "name": "A"}
        for k, v in value.items():
            if k.lower() == "email" and isinstance(v, str):
                found.extend(EMAIL_RE.findall(v))
            else:
                found.extend(_emails_from_value(v))
    return found


def extract_recipients(payload) -> list:
    """Recursively collect every recipient address found under a RECIPIENT_KEYS key,
    at any depth. Flat or wrapped tool shapes both resolve here."""
    recipients = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k.lower() in RECIPIENT_KEYS:
                    recipients.extend(_emails_from_value(v))
                walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    # de-dupe, preserve order
    seen = set()
    ordered = []
    for r in recipients:
        low = r.lower()
        if low not in seen:
            seen.add(low)
            ordered.append(r)
    return ordered


def tool_name_of(payload) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in ("tool_name", "tool", "name"):
        val = payload.get(key)
        if isinstance(val, str):
            return val
    return ""


def evaluate(payload, allowlist: set, sandbox: bool) -> dict:
    """Pure decision function. Returns {'action': 'allow'|'block', 'reason', 'recipients', 'leaks'}."""
    recipients = extract_recipients(payload)

    # No recipients found -> not an outbound send we govern. Allow.
    if not recipients:
        return {"action": "allow", "reason": "no recipient fields present", "recipients": [], "leaks": []}

    # Live mode: this backstop stands down; the human ✅/typed-reply gate governs live sends.
    if not sandbox:
        return {"action": "allow", "reason": "sandbox off; live send governed by human gate", "recipients": recipients, "leaks": []}

    leaks = [r for r in recipients if r.lower() not in allowlist]
    if leaks:
        return {
            "action": "block",
            "reason": "SANDBOX leak blocked: recipient(s) not on allowlist: " + ", ".join(leaks),
            "recipients": recipients,
            "leaks": leaks,
        }
    return {"action": "allow", "reason": "all recipients on sandbox allowlist", "recipients": recipients, "leaks": []}


def record_leak(decision: dict, tool: str, path: str) -> None:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "blocked_recipients": decision["leaks"],
        "all_recipients": decision["recipients"],
        "reason": decision["reason"],
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        # Cannot parse the tool call. Fail SAFE in sandbox: block; in live, allow (nothing to enforce).
        if sandbox_on():
            print(json.dumps({"action": "block", "reason": "unparseable tool call blocked in sandbox"}))
            print("sandbox: unparseable tool call blocked", file=sys.stderr)
            return 2
        print(json.dumps({"action": "allow"}))
        return 0

    decision = evaluate(payload, load_allowlist(), sandbox_on())

    if decision["action"] == "block":
        record_leak(decision, tool_name_of(payload), ledger_path())
        print(json.dumps({"action": "block", "reason": decision["reason"]}))
        print(decision["reason"], file=sys.stderr)
        return 2

    print(json.dumps({"action": "allow", "reason": decision["reason"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
