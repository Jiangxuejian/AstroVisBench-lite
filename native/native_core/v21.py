"""Sealed v2.1 input policy shared by checks and per-workflow evaluation."""

import hashlib
import importlib.util
import json
import shutil
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from .state import write_json

VERSION = "lite72-frozen-first-v2.1"
LIVE_TASK = 219


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    with Path(path).open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(8 * 1024**2), b""):
            h.update(block)
        return h.hexdigest()


def relative(name):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or not p.parts or p.as_posix() != name:
        raise ValueError("Noncanonical input path")
    return p


def unpack(archive, target, expected_count):
    files = []
    target.mkdir(parents=True)
    with tarfile.open(archive, "r:gz") as tar:
        for item in tar:
            path = target / relative(item.name)
            if not item.isfile():
                raise ValueError("V2.1 archive must contain only regular files")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(item) as raw, path.open("xb") as output:
                shutil.copyfileobj(raw, output, 8 * 1024**2)
            assert path.stat().st_size == item.size
            files.append({"path": item.name, "size": item.size})
    assert len(files) == expected_count
    return files


def stage_data(run, index, profile, snapshot):
    private = run / "private"
    source = snapshot / "inputs"
    archive = source / relative(profile["archive"]["path"])
    assert sha(archive) == profile["archive"]["sha256"]
    task_dir = private / "workflows" / str(index)
    task_dir.mkdir(parents=True)
    files = unpack(archive, task_dir / "raw", profile["archive"]["file_count"])
    mounts = []

    def data_mount(src, dest):
        mounts.append((str(src.resolve(strict=True)), dest))

    data_mount(source / relative(profile["replay_directory"]), "/replay")
    data_mount(source / "adapters", "/replay-adapter")
    if index == LIVE_TASK:
        assert profile["response_keys"] == []
        assert not any((source / relative(profile["replay_directory"])).glob("survey-inputs*"))
    for kind in ("catalogue", "observations"):
        if profile["profile"][kind]:
            data_mount(
                source
                / relative(
                    profile.get("catalogue_directory", kind) if kind == "catalogue" else kind
                ),
                "/" + kind,
            )
    for filename, rel in profile["seed_files"].items():
        data_mount(source / relative(rel), "/seed/" + relative(filename).as_posix())
    if profile["supplement"]:
        path = source / relative(profile["supplement"]["directory"])
        data_mount(path, "/supplement")
        for item in sorted(path.rglob("*")):
            assert not item.is_symlink()
            if item.is_file():
                name = item.relative_to(path).as_posix()
                dst = task_dir / "raw" / relative(name)
                dst.parent.mkdir(parents=True, exist_ok=True)
                with item.open("rb") as src, dst.open("xb") as out:
                    shutil.copyfileobj(src, out, 8 * 1024**2)
                files.append({"path": name, "size": dst.stat().st_size})
    data_mount(private / "v21-runtime/paired.py", "/driver/paired.py")
    data_mount(private / "v21-runtime/live_hcv_v3.py", "/driver/live_hcv_v3.py")
    return {
        "index": index,
        "archive": str(archive),
        "mounts": mounts,
        "raw": str(task_dir / "raw"),
        "files": files,
        "live_hcv": index == LIVE_TASK,
    }


@contextmanager
def data_context(meta, run, log_dir):
    """Only this task's frozen replay and, when required, one broker socket."""
    mounts = [(Path(p), target, False) for p, target in meta["mounts"]]
    for p, _, _ in mounts:
        assert p.exists()
    events = log_dir / "events"
    events.mkdir(parents=True, exist_ok=False)
    mounts.append((events, "/events", True))
    env = {
        "ASTROVIS_HTTP_VERIFY_SHA256": "1",
        "ASTROVIS_HTTP_DIAGNOSTIC_REQUESTS": "1",
        "JUPYTER_PATH": "/kernels",
        "ASTROVIS_V21_DATA": "1",
    }
    kernels = log_dir / "kernels"
    for name in ("python", "python3"):
        write_json(
            kernels / "kernels" / name / "kernel.json",
            {
                "argv": [
                    meta["python"],
                    "-B",
                    "/driver/paired.py",
                    "--kernel-entry",
                    "-f",
                    "{connection_file}",
                ],
                "display_name": "Lite v2.1 isolated data kernel",
                "language": "python",
            },
        )
    mounts.append((kernels, "/kernels", False))
    if not meta["live_hcv"]:
        yield mounts, env
        return
    assert meta["index"] == LIVE_TASK
    path = run / "private/v21-runtime/live_hcv_v3.py"
    spec = importlib.util.spec_from_file_location("v21_operator_live_hcv", path)
    broker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(broker)
    # The socket is the only network capability granted to the isolated task.
    with tempfile.TemporaryDirectory(prefix="avb-v21-hcv-") as work:
        sock = Path(work) / "mast.sock"
        with broker.serve(sock, log_dir / "hcv-network.jsonl") as server:
            try:
                yield mounts + [(sock, "/live-hcv.sock", False)], env
            finally:
                server.shutdown()


def live_failure(directory):
    evidence = directory / "hcv-network.jsonl"
    if not evidence.exists():
        return False
    rows = list(map(json.loads, evidence.read_text().splitlines()))
    # The broker records a successful retry after each recovered transient.
    last = {}
    for row in rows:
        last[row["endpoint"]] = row["kind"]
    return any(
        x in ("upstream_transport_failure", "upstream_service_failure") for x in last.values()
    )
