# The Sandbox Send Gate

`sandbox_send_gate.py` is the deterministic backstop that makes SANDBOX mode real. It is a
**pre-tool-call hook**: your agent runs it right before any tool call, hands it the tool call as
JSON on stdin, and honors its verdict. While sandboxed, it BLOCKS any outbound email whose
recipient is not on your allowlist, and records the attempt in a leak ledger.

## Why a hook (and not trusting the prompt)

The model can be wrong, or prompt-injected by the very email it is reading. A rule in the prompt
is a promise; a hook is enforcement. The hook sits at the tool-call boundary, so it stops a bad
send even if the model tries to make one. That is the whole point of a zero-leak sandbox.

## Why it scans recipients recursively

A Gmail send can arrive flat (`GMAIL_REPLY_TO_THREAD` with `recipient_email=...`) or wrapped
inside a batch tool (`COMPOSIO_MULTI_EXECUTE_TOOL` with the real call nested inside). Matching a
tool NAME would miss the wrapped case silently, which is the worst thing a safety gate can do.
So the hook walks the entire arguments blob and pulls every recipient-shaped field at any depth.

## Contract

- Input: the tool call as JSON on stdin.
- ALLOW → exit code `0`, prints `{"action":"allow"}`.
- BLOCK → exit code `2`, prints `{"action":"block","reason":...}` on stdout and the reason on stderr.

Exit `2` is the widely respected "block" convention (Claude Code treats a non-zero pre-tool hook
with stderr as a block). The JSON body covers Hermes-style hooks that read `{"action":"block"}`.

## Environment it reads

| Var | Default | Meaning |
|-----|---------|---------|
| `SUPPORT_SANDBOX` | `true` | Anything but the exact string `false` keeps sandbox ON (fail-safe). |
| `SUPPORT_SANDBOX_ALLOWLIST` | (empty) | Comma-separated allowed recipient addresses. In sandbox with an empty allowlist, ALL sends are blocked. |
| `SUPPORT_LEAK_LEDGER` | `~/.pab-support-agent/leak-ledger.jsonl` | Where blocked sends are appended (one JSON object per line). |

## Wiring it into your agent

### Hermes
Register it as a `pre_tool_call` hook that matches your Gmail send tool(s). In your Hermes hooks
config, point the hook at this script and pass the tool call on stdin. The included `install.sh`
does this for you when it detects a Hermes layout.

### Claude Code
Add a `PreToolUse` hook in `settings.json` that runs the script. Example matcher for MCP Gmail
tools:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "mcp__.*[Gg]mail.*|.*REPLY_TO_THREAD|.*SEND_EMAIL|.*MULTI_EXECUTE",
        "hooks": [
          { "type": "command", "command": "python3 /ABSOLUTE/PATH/hooks/sandbox_send_gate.py" }
        ]
      }
    ]
  }
}
```

Keep the matcher broad. Over-matching only costs you a fast no-op on non-send tools (the hook
allows anything with no recipient field). Under-matching costs you a leak.

## Testing it

```
python3 -m unittest discover -s tests
```

15 tests cover flat sends, wrapped/nested sends, mixed recipients, case-insensitive allowlisting,
the fail-safe default, and the ledger write. Run them after any edit.
