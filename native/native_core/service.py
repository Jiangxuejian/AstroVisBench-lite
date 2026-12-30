"""Five schema-checked tools; no arbitrary code or scientific stdout feedback."""

import json
import sys
from pathlib import Path

from .sandbox import check
from .state import TOOLS, Refused, State

TEXT_SUFFIXES = {
    ".txt",
    ".csv",
    ".ecsv",
    ".dat",
    ".tbl",
    ".json",
    ".yaml",
    ".yml",
    ".reg",
    ".rmap",
    ".imap",
    ".pmap",
}


class Service:
    def __init__(self, run, uid, stage):
        self.run = Path(run)
        self.state = State(run, uid, stage)
        self.packet = self.run / "private/packets" / uid / stage
        self.meta = json.loads((self.packet / "packet.json").read_text())
        self.inputs = Path(self.meta["inputs"])

    def call(self, name, args):
        required = {"read_text": {"path"}, "write_candidate": {"content"}}.get(name, set())
        if name not in TOOLS or not isinstance(args, dict) or set(args) != required:
            raise Refused("Invalid tool or arguments")
        with self.state.locked() as s:
            self.state.event("tool_call", tool=name, argument_keys=sorted(args))
            if s.get("paused_provider_quota") or s.get("relay_wait") or s.get("provider_review"):
                raise Refused("Provider pause; no solver work")
            if s["terminal"] and name != "submit":
                raise Refused("Stage frozen")
            if s["deadline"] is not None and self.state.clock() >= s["deadline"]:
                self.state.freeze(s, "stage_wall_limit")
                raise Refused("Stage deadline exhausted")
        if name == "list_inputs":
            return {"inputs": self.meta["files"], "candidate": f"{self.state.stage}_gen.py"}
        if name == "read_text":
            path = args["path"]
            if not isinstance(path, str):
                raise Refused("Invalid path")
            if path in {"START_HERE.md", "t1_solver_instructions.txt"}:
                raise Refused("Not in packet")
            if path in {
                "original_system.txt",
                "original_task.txt",
                "t1_solver_instructions.txt",
                "START_HERE.md",
            }:
                content = (self.packet / path).read_text()
                return {"path": path, "content": content, "truncated": False}
            if path == f"{self.state.stage}_gen.py":
                with self.state.locked() as s:
                    if not s["latest"]:
                        raise Refused("No candidate")
                    return {
                        "path": path,
                        "content": (
                            self.state.directory / "snapshots" / f"{s['latest']}.py"
                        ).read_text(),
                        "truncated": False,
                    }
            if not path.startswith("inputs/"):
                raise Refused("Unapproved path")
            relative = path[7:]
            if relative not in {f["path"] for f in self.meta["files"]}:
                raise Refused("Unapproved input")
            target = (self.inputs / relative).resolve()
            if self.inputs.resolve() not in target.parents or target.is_symlink():
                raise Refused("Unsafe input path")
            if target.suffix.lower() not in TEXT_SUFFIXES:
                raise Refused("Only allowlisted text inputs can be read")
            data = target.open("rb").read(32769)
            if b"\x00" in data:
                raise Refused("Binary input cannot be read as text")
            return {
                "path": path,
                "content": data[:32768].decode("utf-8", errors="replace"),
                "truncated": len(data) > 32768,
            }
        if name == "write_candidate":
            return {"sha256": self.state.write(args["content"])}
        if name == "submit":
            return self.state.submit()
        reserved = self.state.reserve_check()
        snapshot = self.state.directory / "snapshots" / f"{reserved['sha256']}.py"
        try:
            directory = self.state.directory / "checks" / str(reserved["number"])
            if "v21" in self.meta:
                from .v21 import data_context, live_failure

                data_directory = directory.with_name(directory.name + "-data")
                data_directory.mkdir(parents=True)
                with data_context(self.meta["v21"], self.run, data_directory) as (mounts, env):
                    feedback = check(
                        self.meta["python"],
                        self.inputs,
                        self.meta["prelude"],
                        snapshot,
                        directory,
                        reserved["timeout"],
                        mounts,
                        env,
                    )
                if live_failure(data_directory):
                    self.state.event(
                        "scientific_data_service_failure",
                        evidence_ref=str(
                            (data_directory / "hcv-network.jsonl").relative_to(self.run)
                        ),
                    )
                    raise RuntimeError("Required live data service failed")
            else:
                feedback = check(
                    self.meta["python"],
                    self.inputs,
                    self.meta["prelude"],
                    snapshot,
                    directory,
                    reserved["timeout"],
                )
        except Exception:  # noqa: BLE001 - never leak raw sandbox details to the solver
            # Infrastructure details remain operator-side, never in tool feedback.
            self.state.finish("infrastructure_failure")
            raise Refused("Candidate sandbox infrastructure failure")
        self.state.complete_check(feedback)
        return feedback


def serve(run, uid, stage):
    service = Service(run, uid, stage)
    schemas = []
    for name in sorted(TOOLS):
        properties = (
            {"path": {"type": "string"}}
            if name == "read_text"
            else {"content": {"type": "string"}}
            if name == "write_candidate"
            else {}
        )
        schemas.append(
            {
                "name": name,
                "description": f"Controlled T1 {name}",
                "inputSchema": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties),
                    "additionalProperties": False,
                },
            }
        )
    for line in sys.stdin:
        req = json.loads(line)
        if "id" not in req:
            continue
        try:
            method = req.get("method")
            p = req.get("params") or {}
            if method == "initialize":
                result = {
                    "protocolVersion": p.get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "astrovis-native", "version": "20261123.1"},
                }
            elif method == "tools/list":
                result = {"tools": schemas}
            elif method == "ping":
                result = {}
            elif method == "tools/call":
                try:
                    result = {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(service.call(p["name"], p.get("arguments", {}))),
                            }
                        ]
                    }
                except Refused as error:
                    result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
            else:
                raise Refused("Unknown MCP method")
            response = {"jsonrpc": "2.0", "id": req["id"], "result": result}
        except Exception:  # noqa: BLE001 - MCP errors must be sanitized too
            response = {
                "jsonrpc": "2.0",
                "id": req["id"],
                "error": {"code": -32603, "message": "Controlled tool service failure"},
            }
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    serve(*sys.argv[1:])
