"""Lite-72 v2.1 T1 Native operator. No judging, network upload or Strict intake."""

import argparse
import fcntl
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import claude
import diagnostics
from native_core.state import LIMITS, State, digest, write_json
from native_core.v21 import live_failure, read, sha
from native_core.v21_final import evaluate_task
from prepare import (
    BUNDLE,
    STAGES,
    environment,
    packet_identity,
    prepare,
    require,
    revision,
    roster,
    verify,
)

TRACK = "T1-Native-Claude-v1"
VERSION = "1.1.0"
FILES = (
    "run_manifest.json",
    "suite_manifest.json",
    "requirements.freeze.txt",
    "native_policy.txt",
    "preflight-report.json",
    "stage_ledger.json",
    "generation_events.jsonl",
    "generated_benchmark.json",
    "executed_benchmark.json",
    "execution.json",
)


def check(run):
    cfg = read(run / "private/setup.json")
    require(cfg["revision"] == revision(), "Harness changed since preparation")
    require(cfg["packets"] == packet_identity(run), "Stage prompts or packet metadata changed")
    for p, pin in cfg["pins"].items():
        require(sha(run / p) == pin, "Changed: " + p)
    require(
        environment(cfg["python"]) == (run / "requirements.freeze.txt").read_bytes(),
        "Scientific Python environment changed",
    )
    return cfg


def evaluate(run, rows, reference):
    audit = read(run / "private/input_audit.json")
    root = run / "private" / ("references" if reference else "final")
    output = []
    for task, row in zip(roster(), rows, strict=True):
        uid = task["uid"]
        require(uid == row["uid"], "Unexpected ordering")
        index = task["index_1based"]
        if reference:
            row = dict(
                row,
                processing_gen_code=row["processing_gt_code"],
                visualization_gen_code=row["visualization_gt_code"],
            )
        folder = root / str(index)
        key = digest(json.dumps(row, sort_keys=True))
        receipt = folder / "complete.json"
        if not receipt.exists():
            if folder.exists():
                require(reference, "Incomplete final execution: stop for review")
                folder.rename(root / f"{index}-incomplete-{time.time_ns()}")
            try:
                result = evaluate_task(run, folder, row, audit[uid])
                if reference:
                    require(
                        result["processing_test"]["pro_success"]
                        and result["visualization_test"]["vis_success"]
                        and len(result["visualization_test"]["gen_vis_list"]) == 1,
                        "Reference failed",
                    )
                if index == 219:
                    for part in ("reference", "executed"):
                        log = folder / part / "hcv-network.jsonl"
                        require(
                            log.is_file() and log.stat().st_size and not live_failure(log.parent),
                            "HCV evidence missing",
                        )
            except Exception:
                network = any(live_failure(folder / x) for x in ("reference", "executed"))
                write_json(
                    run / "status.json",
                    {
                        "task": index,
                        "reference": reference,
                        "blocked": "network" if network else "reference or infrastructure",
                    },
                )
                raise
            write_json(receipt, {"source": key, "result": sha(folder / "result.json")})
        saved = read(receipt)
        require(
            saved == {"source": key, "result": sha(folder / "result.json")},
            "Execution evidence mismatch",
        )
        output.append(read(folder / "result.json"))
        print("Reference" if reference else "Final", len(output), "/72", flush=True)
    return output


def preflight(run):
    evaluate(run, read(run / "selected_benchmark.json"), True)
    write_json(
        run / "preflight-report.json",
        {
            "track": TRACK,
            "revision": revision(),
            "bundle": BUNDLE,
            "reference_execution_passes": 144,
            "online": [219],
            "ready": True,
            "model_calls": 0,
        },
    )


def frozen(run):
    rows = read(run / "selected_benchmark.json")
    ledger = []
    for task, row in zip(roster(), rows, strict=True):
        uid = task["uid"]
        require(uid == row["uid"], "Unexpected UID")
        for stage in STAGES:
            state = State(run, uid, stage)
            s = state.view()
            t = s["terminal"]
            require(
                t
                and s.get("validated")
                and not s["active_check"]
                and not s["paused_provider_quota"]
                and t["terminal_reason"] != "infrastructure_failure",
                "Not ready to freeze",
            )
            key = t["code_sha256"]
            require(
                key == (s["checks"][-1]["sha256"] if s["checks"] else s["latest"]),
                "Selection changed",
            )
            code = (
                (state.directory / "snapshots" / f"{key}.py").read_bytes().decode() if key else ""
            )
            require(not key or digest(code) == key, "Candidate changed")
            row[stage + "_gen_code"] = code
            entry = dict(t)
            entry.pop("model_requests")
            entry.pop("output_tokens")
            ledger.append(
                dict(
                    entry,
                    uid=uid,
                    stage=stage,
                    session=s["conversation_id"],
                    visible_turns=s["requests"],
                    observed_output=s["tokens"] if s.get("observed") else None,
                    provider_requests=None,
                    provider_output_total=None,
                )
            )
    require(len(ledger) == 144, "Incomplete generation")
    return rows, ledger


def generate(run, resume):
    report = read(run / "preflight-report.json")
    require(
        report["ready"]
        and report["track"] == TRACK
        and report["revision"] == revision()
        and report["reference_execution_passes"] == 144,
        "Native preflight required",
    )
    manifest = run / "run_manifest.json"
    require(not (run / "private/freeze.json").exists(), "Already frozen")
    account = claude.identity()
    require(read(run / "private/probe.json") == account, "Run the synthetic Claude probe first")
    if manifest.exists():
        require(read(manifest)["adapter"] == account, "Claude configuration changed")
    else:
        write_json(
            manifest,
            {
                "track": TRACK,
                "strict_eligible": False,
                "native_version": VERSION,
                "suite": "lite72-frozen-first-v2.1",
                "data_manifest": BUNDLE,
                "revision": revision(),
                "adapter": account,
                "started": time.time(),
                "packet_sha256": packet_identity(run),
                "executor_sha256": sha(run / "private/exec_bench.py"),
                "environment": {
                    "system": os.uname().sysname,
                    "machine": os.uname().machine,
                    "kernel": os.uname().release,
                    "operator_python": sys.version,
                    "linux_memory_kib": {
                        k.rstrip(":"): int(v)
                        for k, v, *_ in (
                            line.split() for line in Path("/proc/meminfo").read_text().splitlines()
                        )
                        if k in ("MemTotal:", "SwapTotal:")
                    },
                },
                "targets": LIMITS,
                "provider_accounting": "visible CLI events only; hidden requests, retries and reasoning unverified",
                "hard_controls": [
                    "candidate_checks",
                    "check_timeout",
                    "stage_deadline",
                    "sandbox",
                    "tool_allowlist",
                ],
            },
        )
    for i, t in enumerate(roster(), 1):
        for name in STAGES:
            print("Native", i, name, flush=True)
            claude.stage(run, t["uid"], name, account["binary"], resume)
    rows, ledger = frozen(run)
    write_json(run / "stage_ledger.json", ledger)
    write_json(run / "generated_benchmark.json", rows)
    write_json(run / "private/freeze.json", {p: sha(run / p) for p in FILES[:-2]})


def execute(run):
    pins = read(run / "private/freeze.json")
    require(pins == {p: sha(run / p) for p in FILES[:-2]}, "Generation changed")
    require(read(run / "run_manifest.json")["track"] == TRACK, "Not Native")
    rows, ledger = frozen(run)
    require(
        ledger == read(run / "stage_ledger.json")
        and rows == read(run / "generated_benchmark.json"),
        "Invalid freeze",
    )
    require(not (run / "execution.json").exists(), "Already executed")
    results = evaluate(run, rows, False)
    write_json(run / "executed_benchmark.json", results)
    write_json(
        run / "execution.json",
        {
            "track": TRACK,
            "unjudged": True,
            "finished": time.time(),
            "hashes": {p: sha(run / p) for p in FILES[:-1]},
        },
    )


def package(run):
    receipt = read(run / "execution.json")
    manifest = read(run / "run_manifest.json")
    require(manifest["track"] == TRACK and manifest["strict_eligible"] is False, "Wrong track")
    require(
        receipt["track"] == TRACK
        and receipt["unjudged"]
        and receipt["hashes"] == {p: sha(run / p) for p in FILES[:-1]},
        "Invalid execution receipt",
    )
    rows = read(run / "executed_benchmark.json")
    stages = read(run / "stage_ledger.json")
    require(
        [row["uid"] for row in rows] == [t["uid"] for t in roster()]
        and [(s["uid"], s["stage"]) for s in stages]
        == [(t["uid"], n) for t in roster() for n in STAGES],
        "Wrong roster or incomplete submission",
    )
    for s, row in zip(stages, (r for r in rows for _ in STAGES), strict=True):
        code = row[s["stage"] + "_gen_code"]
        require(
            (digest(code) if code else None) == s["code_sha256"], "Final code differs from freeze"
        )
        require(
            "processing_test" in row and "visualization_test" in row and row["gt_visualization"],
            "Missing execution evidence",
        )
    out = run / "T1-Native-Claude-v1.unjudged.tar.gz"
    with tarfile.open(out, "x:gz") as archive:
        for name in FILES:
            require(
                (run / name).is_file() and not (run / name).is_symlink(), "Invalid handoff file"
            )
            archive.add(run / name, arcname=name, recursive=False)
    out.with_suffix(".gz.sha256").write_text(sha(out) + "  " + out.name + "\n")
    print(out)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument(
        "command",
        choices=[
            "prepare",
            "preflight",
            "generate",
            "execute",
            "package",
            "doctor",
            "probe",
            "probe-only",
            "sandbox",
        ],
    )
    p.add_argument("--run", type=Path)
    for field in ("data", "dataset", "python"):
        p.add_argument("--" + field, type=Path)
    p.add_argument("--resume-quota", action="store_true")
    p.add_argument("--use-pro", action="store_true")
    a = p.parse_args()
    require(
        sys.platform == "linux" and os.getuid() != 0 and __debug__ and shutil.which("bwrap"),
        "Use unprivileged Linux with Bubblewrap, without Python optimization",
    )
    if a.command == "probe-only":
        require(a.use_pro and not a.run, "Use probe-only --use-pro without a run directory")
        with tempfile.TemporaryDirectory() as name:
            probe_root = Path(name)
            (probe_root / "private").mkdir()
            diagnostics.probe(probe_root, claude.identity())
        return
    require(a.run, "Specify --run")
    run = a.run.resolve()
    if a.command == "sandbox":
        require(a.python, "Specify --python")
        diagnostics.sandbox(a.python.absolute())
        return
    if a.command == "doctor":
        print(claude.identity())
        return
    if a.command == "prepare":
        require(a.python and a.data and a.dataset, "Specify --python, --data and --dataset")
        diagnostics.sandbox(a.python.absolute())
        prepare(run, a.data.resolve(), a.dataset.resolve(), a.python.absolute())
        return
    with (run / "private/operator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cfg = check(run)
        if a.command == "probe":
            require(a.use_pro, "Explicit --use-pro required for the synthetic subscription probe")
            require(
                not (run / "run_manifest.json").exists(),
                "No probes during generation or quota waits",
            )
            diagnostics.probe(run, claude.identity())
            return
        if a.command != "package":
            verify(Path(cfg["data"]))
        if a.command == "generate":
            require(a.use_pro, "Pass --use-pro only after approving subscription usage")
            generate(run, a.resume_quota)
        else:
            {"preflight": preflight, "execute": execute, "package": package}[a.command](run)


if __name__ == "__main__":
    main()
