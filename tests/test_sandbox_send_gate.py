"""
Unit tests for the sandbox send gate. Zero third-party deps: run with

    python3 -m unittest discover -s tests

Every test asserts the ONE thing that matters for a safety gate: a send to an
address that is not on the allowlist gets BLOCKED while sandboxed, no matter how
the tool call is shaped.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "..", "hooks", "sandbox_send_gate.py")
sys.path.insert(0, os.path.join(HERE, ".."))

from hooks import sandbox_send_gate as gate  # noqa: E402

ALLOW = {"test-inbox@agentmail.to"}


class ExtractRecipients(unittest.TestCase):
    def test_flat_reply_tool(self):
        payload = {
            "tool_name": "GMAIL_REPLY_TO_THREAD",
            "arguments": {"thread_id": "abc", "recipient_email": "student@gmail.com", "body": "hi"},
        }
        self.assertEqual(gate.extract_recipients(payload), ["student@gmail.com"])

    def test_wrapped_multi_execute(self):
        # The gotcha from the run: the real send nested inside a batch wrapper.
        payload = {
            "tool_name": "COMPOSIO_MULTI_EXECUTE_TOOL",
            "arguments": {
                "tools": [
                    {"tool_name": "GMAIL_REPLY_TO_THREAD",
                     "arguments": {"recipient_email": "student@gmail.com", "body": "hi"}}
                ]
            },
        }
        self.assertEqual(gate.extract_recipients(payload), ["student@gmail.com"])

    def test_body_mentioning_email_is_not_a_recipient(self):
        payload = {
            "tool_name": "GMAIL_REPLY_TO_THREAD",
            "arguments": {"recipient_email": "test-inbox@agentmail.to",
                          "body": "email us back at other@gmail.com anytime"},
        }
        self.assertEqual(gate.extract_recipients(payload), ["test-inbox@agentmail.to"])

    def test_name_bracket_form_and_lists(self):
        payload = {"arguments": {"to": ["Jamie Doe <jamie@gmail.com>", "b@x.com"]}}
        self.assertEqual(gate.extract_recipients(payload), ["jamie@gmail.com", "b@x.com"])

    def test_dict_email_shape(self):
        payload = {"arguments": {"recipient": {"name": "A", "email": "a@x.com"}}}
        self.assertEqual(gate.extract_recipients(payload), ["a@x.com"])


class Evaluate(unittest.TestCase):
    def test_blocks_non_allowlisted_in_sandbox(self):
        payload = {"tool_name": "GMAIL_REPLY_TO_THREAD", "arguments": {"recipient_email": "student@gmail.com"}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "block")
        self.assertEqual(d["leaks"], ["student@gmail.com"])

    def test_allows_allowlisted_in_sandbox(self):
        payload = {"tool_name": "GMAIL_REPLY_TO_THREAD", "arguments": {"recipient_email": "test-inbox@agentmail.to"}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "allow")

    def test_allowlist_is_case_insensitive(self):
        payload = {"arguments": {"to": "Test-Inbox@AgentMail.TO"}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "allow")

    def test_mixed_recipients_blocks_if_any_leak(self):
        payload = {"arguments": {"to": ["test-inbox@agentmail.to", "student@gmail.com"]}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "block")
        self.assertEqual(d["leaks"], ["student@gmail.com"])

    def test_non_send_tool_allowed(self):
        payload = {"tool_name": "GMAIL_FETCH_EMAILS", "arguments": {"query": "in:inbox"}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "allow")

    def test_live_mode_stands_down(self):
        payload = {"arguments": {"recipient_email": "student@gmail.com"}}
        d = gate.evaluate(payload, ALLOW, sandbox=False)
        self.assertEqual(d["action"], "allow")

    def test_wrapped_send_is_blocked(self):
        payload = {"arguments": {"tools": [{"arguments": {"recipient_email": "student@gmail.com"}}]}}
        d = gate.evaluate(payload, ALLOW, sandbox=True)
        self.assertEqual(d["action"], "block")


class CliContract(unittest.TestCase):
    def _run(self, payload, env):
        full = dict(os.environ)
        full.update(env)
        proc = subprocess.run(
            [sys.executable, GATE],
            input=json.dumps(payload),
            capture_output=True, text=True, env=full,
        )
        return proc

    def test_block_exits_2_and_writes_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = os.path.join(tmp, "leak.jsonl")
            proc = self._run(
                {"tool_name": "GMAIL_REPLY_TO_THREAD", "arguments": {"recipient_email": "student@gmail.com"}},
                {"SUPPORT_SANDBOX": "true",
                 "SUPPORT_SANDBOX_ALLOWLIST": "test-inbox@agentmail.to",
                 "SUPPORT_LEAK_LEDGER": ledger},
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("block", proc.stdout)
            self.assertTrue(os.path.exists(ledger))
            with open(ledger) as fh:
                entry = json.loads(fh.read().strip())
            self.assertEqual(entry["blocked_recipients"], ["student@gmail.com"])

    def test_allow_exits_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run(
                {"tool_name": "GMAIL_REPLY_TO_THREAD", "arguments": {"recipient_email": "test-inbox@agentmail.to"}},
                {"SUPPORT_SANDBOX": "true",
                 "SUPPORT_SANDBOX_ALLOWLIST": "test-inbox@agentmail.to",
                 "SUPPORT_LEAK_LEDGER": os.path.join(tmp, "leak.jsonl")},
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("allow", proc.stdout)

    def test_default_is_sandbox_on(self):
        # No SUPPORT_SANDBOX set at all -> must still block a non-allowlisted send.
        with tempfile.TemporaryDirectory() as tmp:
            env = {"SUPPORT_SANDBOX_ALLOWLIST": "test-inbox@agentmail.to",
                   "SUPPORT_LEAK_LEDGER": os.path.join(tmp, "leak.jsonl")}
            env["SUPPORT_SANDBOX"] = ""  # explicitly empty, not "false"
            proc = self._run(
                {"tool_name": "GMAIL_REPLY_TO_THREAD", "arguments": {"recipient_email": "student@gmail.com"}},
                env,
            )
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
