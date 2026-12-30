"""Synthetic smoke checks. Only the explicit probe command uses a subscription."""

import os
import tempfile
from pathlib import Path

import claude
from native_core.service import Service
from native_core.state import State, write_json
from prepare import require


def fixture(root):
    packet = root / "private/packets/synthetic/processing"
    inputs = packet / "inputs"
    inputs.mkdir(parents=True)
    (inputs / "sample.txt").write_text("42")
    (packet / "original_system.txt").write_text(
        "You are testing the AstroVisBench Native tool connection."
    )
    (packet / "original_task.txt").write_text(
        "Use write_candidate with the exact content x = 42 and then submit. Do not run a check."
    )
    return packet, inputs


def sandbox(python):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        packet, inputs = fixture(root)
        marker = root / "operator-only"
        marker.touch()
        write_json(
            packet / "packet.json",
            {
                "inputs": str(inputs),
                "files": [{"path": "sample.txt"}],
                "python": str(python),
                "prelude": [],
            },
        )
        service = Service(root, "synthetic", "processing")
        service.state.start()
        checks = "\n".join(
            f"assert os.readlink('/proc/self/ns/{n}') != {os.readlink('/proc/self/ns/' + n)!r}"
            for n in ("mnt", "pid", "net")
        )
        code = f"""import os
assert os.getuid()!=0
assert not os.path.exists({str(marker)!r})
assert not os.getenv('ANTHROPIC_API_KEY')
assert open('sample.txt').read()=='42'
{checks}
print('not-for-solver')
"""
        service.call("write_candidate", {"content": code})
        result = service.call("run_candidate", {})
        require(
            result["exit_status"] == 0
            and not result["timed_out"]
            and "not-for-solver" not in str(result),
            "Sandbox smoke failed",
        )
        service.call("submit", {})
        print("Sandbox passed: fresh namespaces, isolated input, sanitized feedback")


def probe(run, account):
    with tempfile.TemporaryDirectory(dir=run / "private") as folder:
        root = Path(folder)
        packet, inputs = fixture(root)
        # Even an unsolicited check cannot run code in this credential probe.
        write_json(packet / "packet.json", {"inputs": str(inputs), "files": []})
        claude.stage(root, "synthetic", "processing", account["binary"])
        state = State(root, "synthetic", "processing")
        s = state.view()
        require(
            s["terminal"]["terminal_reason"] == "submitted"
            and not s["checks"]
            and s["latest"]
            and (state.directory / "snapshots" / (s["latest"] + ".py")).read_text().strip()
            == "x = 42",
            "Native tool probe failed",
        )
        write_json(run / "private/probe.json", account)
        print("Native subscription probe passed")
