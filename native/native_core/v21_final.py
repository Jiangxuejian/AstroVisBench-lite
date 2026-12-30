"""Serial, task-isolated execution with the byte-pinned original evaluator."""

from pathlib import Path

from .sandbox import bwrap, process
from .state import write_json
from .v21 import data_context, live_failure, read, sha


def evaluate_task(run, root, record, meta):
    """Use unchanged comparator and a fresh reference plot under the same profile."""
    root.mkdir(parents=True, exist_ok=False)
    work = root / "work"
    work.mkdir()
    output = root / "output"
    output.mkdir()
    control = root / "control"
    control.mkdir()
    write_json(control / "source.json", [record])
    py = meta["python"]
    kernels = root / "final-kernels"
    for name in ("python", "python3"):
        write_json(
            kernels / "kernels" / name / "kernel.json",
            {
                "argv": [py, "-m", "native_core.kernel_launch", "-f", "{connection_file}"],
                "display_name": "Lite v2.1 scoped evaluation kernel",
                "language": "python",
            },
        )
    notebook = Path(record["nb_path"]).stem
    archive = Path(meta["archive"])
    assert sha(archive) == meta["archive_sha256"]
    adapter = Path(__file__).resolve().parent
    common = [
        (archive, "/data/" + notebook + "/" + archive.name, False),
        (control, "/control", False),
        (run / "private/exec_bench.py", "/operator/exec_bench.py", False),
        (adapter, "/adapter/native_core", False),
        (output, "/output", True),
    ]
    base = [
        py,
        "-m",
        "native_core.executor_bootstrap",
        "/control/source.json",
        "/data",
        "--true-cache",
        "/output/cache/true",
        "--gen-cache",
        "/output/cache/processing",
        "--vis-cache",
        "/output/cache/visualization",
        "--min-diff-only",
    ]
    results = {}
    for key, args in (
        (
            "reference",
            [
                "--gt-vis-parsing",
                "--vis-cache",
                "/output/cache/reference",
                "--outfile",
                "/output/reference.json",
            ],
        ),
        ("executed", ["--temp-caching", "--outfile", "/output/executed.json"]),
    ):
        data_dir = root / key
        data_dir.mkdir()
        with data_context(meta, run, data_dir) as (mounts, env):
            # Use the inner kernel confinement, not the direct candidate kernel.
            mounts = [m for m in mounts if m[1] != "/kernels"] + [(kernels, "/kernels", False)]
            argv = bwrap(py, work, common + mounts, {**env, "PYTHONPATH": "/adapter"}) + base + args
            write_json(root / (key + "-argv.json"), argv)
            result = process(argv, root / (key + ".log"), 2700)
        if result["exit_status"] != 0 or live_failure(data_dir):
            raise RuntimeError(f"v2.1 execution/data infrastructure failure: {key}")
        (row,) = read(output / (key + ".json"))
        assert all(
            row[k] == record[k]
            for k in (
                "uid",
                "setup_gt_code",
                "processing_gt_code",
                "visualization_gt_code",
                "processing_gen_code",
                "visualization_gen_code",
            )
        )
        results[key] = row
    result = results["executed"]
    if not results["reference"]["gt_visualization"]:
        raise RuntimeError("Current v2.1 reference plot missing; not a model failure")
    result["gt_visualization"] = results["reference"]["gt_visualization"]
    write_json(root / "result.json", result)
    return result
