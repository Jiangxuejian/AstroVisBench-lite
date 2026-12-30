"""Offline integration tests. No credentials or model calls."""

import io
import json
import os
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import claude
import run
from native_core.state import Refused, State, write_json
from native_core.v21 import sha

# Use the real MCP subprocess and transport. Only the agent is a test double.
SIM = """
import sys, subprocess, json
args=sys.argv
def arg(name):
    return args[args.index(name)+1]
def send(**d):
    print(json.dumps(d),flush=True)
resume='--resume' in args
sid=arg('--resume' if resume else '--session-id')
tools=arg('--allowedTools').split(',')
send(type='system',subtype='init',session_id=sid,model=arg('--model'),tools=tools)
send(type='assistant',message=dict(id='msg',model=arg('--model'),usage=dict(output_tokens=31)))
if not resume:
    send(type='rate_limit_event',rate_limit_info=dict(status='rejected',resetsAt=1))
    send(type='result',is_error=True,num_turns=1,usage=dict(output_tokens=31))
else:
    assert arg('--max-turns')=='19'
    cfg=json.load(open(arg('--mcp-config')))['mcpServers']['astrovis_t1']
    calls=[('write_candidate',{'content':'print(1)'}),('submit',{})]
    rpc=''.join(json.dumps(dict(id=i,method='tools/call',params=dict(name=n,arguments=a)))+'\\n'
                for i,(n,a) in enumerate(calls))
    replies=subprocess.check_output([cfg['command'],*cfg['args']],input=rpc,text=True)
    assert 'submitted' in replies
    send(type='result',is_error=False,num_turns=1,usage=dict(output_tokens=31))
"""


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = State(self.root, "sample", "processing")
        packet = self.root / "private/packets/sample/processing"
        write_json(packet / "packet.json", {"inputs": str(packet), "files": []})
        for f in ("original_system", "original_task"):
            (packet / (f + ".txt")).write_text("fixture")

    def test_subscription_environment(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test", "ANTHROPIC_BASE_URL": "test"}):
            self.assertFalse(any(k.startswith("ANTHROPIC") for k in claude.environment()))

    def test_pro_only(self):
        with (
            patch("claude.shutil.which", return_value=sys.executable),
            patch("claude.subprocess.run") as p,
        ):
            p.return_value.stdout = '{"loggedIn":true,"authMethod":"apiKey"}'
            with self.assertRaises(RuntimeError):
                claude.identity()

    def test_quota_resume_mcp(self):
        real = claude.launch

        def fake(*args):
            argv, folder, env, prompt = real(*args)
            return [sys.executable, "-c", SIM, *argv[1:]], folder, env, prompt

        with patch("claude.launch", fake):

            def stage(resume=False):
                claude.stage(self.root, "sample", "processing", "fake", resume)

            with self.assertRaisesRegex(RuntimeError, "Quota paused"):
                stage()
            pause = self.state.view()
            with self.assertRaisesRegex(RuntimeError, "confirm reset"):
                stage()
            stage(True)
            final = self.state.view()
            self.assertEqual(final["conversation_id"], pause["conversation_id"])
            self.assertEqual(len(final["quota_pauses"]), 1)
            self.assertEqual((final["requests"], final["tokens"]), (2, 62))
            self.assertEqual(final["terminal"]["status"], "submitted")
            stage()
            self.assertEqual(final, self.state.view())

    def test_check_limit(self):
        self.state.start()
        for i in range(3):
            key = self.state.write(str(i))
            self.assertEqual(self.state.reserve_check()["timeout"], 600)
            self.state.complete_check({"exit_status": 1})
        self.assertEqual(self.state.view()["terminal"]["code_sha256"], key)
        with self.assertRaises(Refused):
            self.state.write("again")

    def test_selection(self):
        self.state.start()
        checked = self.state.write("a")
        self.state.reserve_check()
        self.state.complete_check({"exit_status": 0})
        self.state.write("b")
        self.assertEqual(self.state.submit()["code_sha256"], checked)

    def test_deadline(self):
        self.state.start()
        self.state.clock = lambda: time.time() + 2401
        with self.assertRaises(Refused):
            self.state.write("late")
        self.assertEqual(self.state.view()["terminal"]["terminal_reason"], "stage_wall_limit")

    def test_wrong_tools(self):
        self.state.start()
        self.state.set_conversation("id")
        init = {
            "type": "system",
            "subtype": "init",
            "model": claude.MODEL,
            "session_id": "id",
            "tools": ["Bash"],
        }
        child = type("Child", (), {"stdout": io.StringIO(json.dumps(init))})
        with self.assertRaisesRegex(RuntimeError, "tools mismatch"):
            claude.supervise(self.state, child)

    def test_144_stage_workflow(self):
        # Use the real freeze, reference gates, evidence hashes and packaging.
        tasks = run.roster()
        write_json(
            self.root / "selected_benchmark.json",
            [
                {"uid": t["uid"], "processing_gt_code": "p", "visualization_gt_code": "v"}
                for t in tasks
            ],
        )
        write_json(self.root / "private/input_audit.json", {t["uid"]: {} for t in tasks})
        for name in (
            "suite_manifest.json",
            "requirements.freeze.txt",
            "native_policy.txt",
            "private/exec_bench.py",
        ):
            (self.root / name).write_text("fixture")

        def stage(root, uid, name, *args):
            s = State(root, uid, name)
            s.start()
            s.write("x=42")
            s.submit()
            with s.locked() as data:
                data["validated"] = True

        def evaluate(root, folder, row, meta):
            folder.mkdir(parents=True)
            if folder.name == "219":
                for part in ("reference", "executed"):
                    write_json(folder / part / "marker.json", {})
                    (folder / part / "hcv-network.jsonl").write_text(
                        '{"endpoint":"hcv","kind":"live_ok"}'
                    )
            result = dict(
                row,
                processing_test={"pro_success": True},
                visualization_test={"vis_success": True, "gen_vis_list": ["fixture"]},
                gt_visualization="fixture",
            )
            write_json(folder / "result.json", result)
            return result

        with (
            patch("run.evaluate_task", evaluate),
            patch("claude.identity", return_value={"binary": "fake"}),
            patch("claude.stage", stage),
            patch("builtins.print"),
        ):
            run.preflight(self.root)
            with self.assertRaises(FileNotFoundError):
                run.generate(self.root, False)
            write_json(self.root / "private/probe.json", {"binary": "fake"})
            run.generate(self.root, False)
            with self.assertRaises(RuntimeError):
                run.generate(self.root, False)
            run.execute(self.root)
            run.package(self.root)
            self.assertEqual(len(run.read(self.root / "stage_ledger.json")), 144)
            self.assertFalse(run.read(self.root / "run_manifest.json")["strict_eligible"])

    def test_handoff(self):
        for name in run.FILES[:-1]:
            write_json(self.root / name, {})
        write_json(self.root / "run_manifest.json", {"track": run.TRACK, "strict_eligible": False})
        write_json(
            self.root / "stage_ledger.json",
            [
                {"uid": t["uid"], "stage": name, "code_sha256": None}
                for t in run.roster()
                for name in run.STAGES
            ],
        )
        write_json(
            self.root / "executed_benchmark.json",
            [
                {
                    "uid": t["uid"],
                    "processing_test": {},
                    "visualization_test": {},
                    "gt_visualization": "fixture",
                    "processing_gen_code": "",
                    "visualization_gen_code": "",
                }
                for t in run.roster()
            ],
        )
        write_json(
            self.root / "execution.json",
            {
                "track": run.TRACK,
                "unjudged": True,
                "hashes": {p: sha(self.root / p) for p in run.FILES[:-1]},
            },
        )
        (self.root / "private/secret").write_text("never include")
        run.package(self.root)
        with tarfile.open(next(self.root.glob("*.tar.gz"))) as archive:
            self.assertEqual(set(archive.getnames()), set(run.FILES))
        (self.root / "stage_ledger.json").write_text("[]")
        with self.assertRaises(RuntimeError):
            run.package(self.root)
