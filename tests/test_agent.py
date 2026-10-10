import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from agent_workbench.agent import Runner, TOOLS
from agent_workbench.provider import ProviderError
from agent_workbench.store import ConflictError, Store


def call(name, **arguments):
    return {"type": "function_call", "name": name, "arguments": json.dumps(arguments), "call_id": name}


class Script:
    def __init__(self, steps):
        self.steps = iter(steps)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        output = next(self.steps)
        if isinstance(output, Exception):
            raise output
        return {"output": output, "usage": {"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}}


FINAL = [{"type": "message", "content": [{"type": "output_text", "text": "Pending approval"}]}]


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "agent.sqlite3"
        self.store = Store(self.path)
        self.runner = Runner(self.store)

    def pending(self):
        run = self.runner.run("读取 T-101 并开始处理")
        self.assertEqual(run["status"], "completed")
        return run["proposals"][0]

    def test_demo_proposes_without_writing(self):
        proposal = self.pending()
        self.assertEqual(proposal["state"], "pending")
        self.assertEqual(self.store.get_ticket("T-101")["status"], "open")

    def test_approval_persists_and_cannot_replay(self):
        proposal = self.pending()
        self.store.decide(proposal["id"], True)
        self.assertEqual(Store(self.path).get_ticket("T-101")["status"], "in_progress")
        with self.assertRaises(ConflictError):
            self.store.decide(proposal["id"], True)

    def test_rejection_does_not_write(self):
        proposal = self.pending()
        self.store.decide(proposal["id"], False)
        self.assertEqual(self.store.get_ticket("T-101")["version"], 0)

    def test_stale_version_is_rejected(self):
        first, second = self.pending(), self.pending()
        self.store.decide(first["id"], True)
        with self.assertRaises(ConflictError):
            self.store.decide(second["id"], True)

    def test_expiration(self):
        proposal = self.pending()
        with patch("agent_workbench.store.time.time", return_value=proposal["created"] + 3601):
            with self.assertRaises(ConflictError):
                self.store.decide(proposal["id"], True)

    def test_unknown_tool_and_bad_arguments_return_tool_errors(self):
        script = Script([[call("run_shell", command="whoami")], [call("get_ticket", ticket_id=42)], FINAL])
        run = self.runner.run("inspect", script)
        errors = [t["result"] for t in run["trace"] if t["event"] == "tool_call"]
        self.assertTrue(all("error" in e for e in errors))
        self.assertEqual(len(run["proposals"]), 0)

    def test_write_proposal_requires_prior_read(self):
        script = Script([[call("propose_status", ticket_id="T-101", new_status="resolved", reason="x")], FINAL])
        run = self.runner.run("inspect", script)
        self.assertEqual(run["proposals"], [])
        self.assertIn("Read the ticket", run["trace"][1]["result"]["error"])

    def test_repeated_tool_deduplicated_and_usage_aggregated(self):
        change = call("propose_status", ticket_id="T-101", new_status="in_progress", reason="x")
        script = Script([[call("get_ticket", ticket_id="T-101")], [change], [change], FINAL])
        run = self.runner.run("inspect", script)
        self.assertEqual(len(run["proposals"]), 1)
        self.assertEqual(run["usage"]["total_tokens"], 20)
        self.assertTrue(run["trace"][5]["cached"])
        self.assertEqual(script.requests[0]["tools"], TOOLS)
        self.assertFalse(script.requests[0]["parallel_tool_calls"])

    def test_turn_budget_and_call_budget(self):
        for runner in [Runner(self.store, max_turns=1), Runner(self.store, max_calls=1)]:
            run = runner.run("读取 T-101 并开始处理")
            self.assertEqual(run["status"], "failed")
            self.assertTrue(all(p["state"] == "cancelled" for p in run["proposals"]))

    def test_provider_failure_cancels_pending_proposals(self):
        script = Script([[call("get_ticket", ticket_id="T-101")],
                         [call("propose_status", ticket_id="T-101", new_status="resolved", reason="x")],
                         ProviderError("timeout")])
        run = self.runner.run("inspect", script)
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["proposals"][0]["state"], "cancelled")
        with self.assertRaises(ConflictError):
            self.store.decide(run["proposals"][0]["id"], True)

    def test_final_text_does_not_apply_changes(self):
        script = Script([[{"type": "message", "content": [{"type": "output_text", "text": "I resolved T-101"}]}]])
        self.runner.run("inspect", script)
        self.assertEqual(self.store.get_ticket("T-101")["status"], "open")

    def test_bad_input_and_unknown_ticket(self):
        for prompt in [None, "", "x" * 2001]:
            with self.assertRaises(ValueError):
                self.runner.run(prompt)
        proposal = self.pending()
        with self.assertRaises(ValueError):
            self.store.decide(proposal["id"], "true")
        with self.assertRaises(ValueError):
            self.store.get_ticket("T-999")


if __name__ == "__main__":
    unittest.main()
