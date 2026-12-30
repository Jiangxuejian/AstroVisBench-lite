"""Build operator-only stage packets from the verified contributor restore."""

import ast
import copy
import json
import shutil
import subprocess
from pathlib import Path

from native_core.state import digest, write_json
from native_core.v21 import read, sha, stage_data

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SUITE = REPO / "docs/data/lite72-frozen-first-v2.1.json"
BUNDLE = "e7da91e28219e4d85e0bb709254d692a5ff40ebd660e1b67d18b30c41e9c93c2"
STAGES = ("processing", "visualization")
IERS = "astropy-iers-data==0.2026.9.14.0.56.43"
SEED = """import os
import random
import numpy as np
import tensorflow as tf
random.seed(42)
np.random.seed(42)
tf.random.set_seed(42)

"""


def require(value, message):
    if not value:
        raise RuntimeError(message)


def roster():
    require(
        sha(SUITE) == "3ce964d5493e4f42d5c15c7f10556bff2cf466b1c2fe427eb383574f6bbfbdf4",
        "Wrong suite",
    )
    return read(SUITE)["tasks"]


def revision():
    files = sorted(p for p in HERE.glob("*.py") if not p.name.startswith("test_")) + sorted(
        (HERE / "native_core").glob("*.py")
    )
    files += [HERE / "profiles.json", HERE / "policy.txt", REPO / "scripts/live_hcv_v3.py"]
    return digest(json.dumps([sha(p) for p in files]))


def verify(data):
    require(sha(data / "bundle.json") == BUNDLE, "Wrong data release")
    pins = read(data / "bundle.json")["files"]
    files = data / "files"
    seen = set()
    for p in files.rglob("*"):
        require(not p.is_symlink(), "Unexpected data link")
        if not p.is_dir():
            rel = p.relative_to(files).as_posix()
            require(rel in pins and sha(p) == pins[rel]["sha256"], "Invalid data: " + rel)
            seen.add(rel)
            if len(seen) % 50 == 0:
                print("Verified", len(seen), "/", len(pins), flush=True)
    require(seen == set(pins), "Missing inputs: " + str(set(pins) - seen))


def packet_identity(run):
    return digest(
        json.dumps(
            [
                (p.relative_to(run).as_posix(), sha(p))
                for p in sorted((run / "private/packets").rglob("*"))
                if p.is_file()
            ]
        )
    )


def environment(python):
    return subprocess.check_output(
        [
            str(python),
            "-I",
            "-B",
            "-c",
            (
                "import importlib.metadata as m,sys; print(sys.version); "
                "print('\\n'.join(sorted(d.metadata['Name']+'=='+d.version for d in m.distributions())))"
            ),
        ]
    )


def prompts(task):
    source = REPO / "generate_code/generate_code.py"
    require(
        sha(source) == "2a49a8e7f34d587da8703de1541cfa183d219a5790001dd7de5bf8c71e9d74e2",
        "Prompt builder changed",
    )
    nodes = [
        n
        for n in ast.parse(source.read_text()).body
        if isinstance(n, ast.FunctionDef) and n.name in ("generate_code", "remove_ticks")
    ]
    calls = []

    class Recorder:
        def __init__(self, **kwargs):
            self.system = ""

        def set_sys_message(self, value):
            self.system = value

        def chat(self, value):
            calls.append((self.system, value))
            return "pass"

    ns = {"llmchain": Recorder, "deepcopy": copy.deepcopy}
    # Only two hash-pinned upstream functions; candidate code never enters this interpreter.
    exec(compile(ast.Module(nodes, []), str(source), "exec"), ns)  # noqa: S102
    ns["generate_code"](task, "capture-only", "local")
    require(len(calls) == 2, "Unexpected prompt count")
    return dict(zip(STAGES, calls))


def verify_iers(python, data):
    # Check both the distribution and the exact file the scientific kernel reads.
    version, actual = subprocess.check_output(
        [
            str(python),
            "-I",
            "-B",
            "-c",
            (
                "from importlib.metadata import version; from astropy.utils import iers; "
                "from hashlib import sha256; from pathlib import Path; "
                "print(version('astropy-iers-data'), sha256(Path(iers.IERS_B_FILE).read_bytes()).hexdigest())"
            ),
        ],
        text=True,
    ).split()
    expected = read(data / "files/inputs/adapters/aux-inputs.json")["iers_b_sha256"]
    require(
        "astropy-iers-data==" + version == IERS and actual == expected,
        f"Wrong IERS version or table in {python}; install {IERS} in the scientific venv",
    )


def prepare(run, data, dataset, python):
    tasks = roster()
    suite = read(SUITE)
    require(not run.exists(), "New run required")
    require(
        sha(dataset) == suite["dataset_sha256"]
        and sha(REPO / "exec_bench.py") == suite["executor_sha256"],
        "Wrong upstream benchmark or evaluator",
    )
    require(
        python.name.startswith("python")
        and python.parent.name == "bin"
        and (python.parent.parent / "pyvenv.cfg").is_file(),
        "Use a dedicated scientific venv",
    )
    verify_iers(python, data)
    verify(data)
    rows = {r["uid"]: r for r in read(dataset)}
    profiles = read(HERE / "profiles.json")
    private = run / "private"
    runtime = private / "v21-runtime"
    runtime.mkdir(parents=True)
    shutil.copyfile(HERE / "kernel.py", runtime / "paired.py")
    shutil.copyfile(REPO / "scripts/live_hcv_v3.py", runtime / "live_hcv_v3.py")
    shutil.copyfile(REPO / "exec_bench.py", private / "exec_bench.py")
    shutil.copyfile(SUITE, run / "suite_manifest.json")
    shutil.copyfile(HERE / "policy.txt", run / "native_policy.txt")
    env = environment(python)
    (run / "requirements.freeze.txt").write_bytes(env)
    audit = {}
    for task in tasks:
        index, uid = task["index_1based"], task["uid"]
        profile = profiles[str(index)]
        require(uid == profile["uid"], "Profile UID mismatch")
        snapshot = data / "files"
        if index == 219:
            snapshot = private / "live"
            source = snapshot / "inputs"
            replay = source / profile["replay_directory"]
            replay.mkdir(parents=True)
            write_json(replay / "profile.json", profile["profile"])
            for d in ("archives", "adapters"):
                (source / d).symlink_to(data / "files/inputs" / d, target_is_directory=True)
        meta = stage_data(run, index, profile, snapshot)
        meta.update(python=str(python), archive_sha256=profile["archive"]["sha256"])
        audit[uid] = meta
        print("Prepared", len(audit), "/72", flush=True)
        row = rows[uid]
        for stage, (system, user) in prompts(row).items():
            folder = private / "packets" / uid / stage
            folder.mkdir(parents=True)
            (folder / "original_system.txt").write_text(system)
            (folder / "original_task.txt").write_text(user)
            prelude = [SEED + row["setup_gt_code"]]
            if stage == "visualization":
                prelude.append(row["processing_gt_code"])
            write_json(
                folder / "packet.json",
                {
                    "inputs": meta["raw"],
                    "files": meta["files"],
                    "python": str(python),
                    "prelude": prelude,
                    "v21": meta,
                },
            )
    write_json(private / "input_audit.json", audit)
    write_json(run / "selected_benchmark.json", [rows[t["uid"]] for t in tasks])
    write_json(
        private / "setup.json",
        {
            "data": str(data),
            "python": str(python),
            "revision": revision(),
            "packets": packet_identity(run),
            "pins": {
                p: sha(run / p)
                for p in [
                    "private/exec_bench.py",
                    "private/input_audit.json",
                    "private/v21-runtime/paired.py",
                    "private/v21-runtime/live_hcv_v3.py",
                    "selected_benchmark.json",
                    "requirements.freeze.txt",
                    "native_policy.txt",
                    "suite_manifest.json",
                ]
            },
        },
    )
