"""No host home/secrets, no external network, fresh work, hard tree deadlines."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

SYSTEM_DIRS = ("/usr", "/bin", "/sbin", "/lib", "/lib64")
SAFE_ENV = {
    "LANG": "C.UTF-8",
    "PYTHONNOUSERSITE": "1",
    "CUDA_VISIBLE_DEVICES": "",
    "TF_ENABLE_ONEDNN_OPTS": "0",
    "TF_CPP_MIN_LOG_LEVEL": "3",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "JUPYTER_PLATFORM_DIRS": "1",
}


def bwrap(python, work, mounts=(), env=None, share_net=False):
    argv = [
        shutil.which("bwrap") or "/usr/bin/bwrap",
        "--die-with-parent",
        "--new-session",
        "--unshare-all",
        "--clearenv",
    ]
    if share_net:
        argv += ["--share-net"]  # ONLY nested kernels in an offline outer namespace
    argv += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for path in SYSTEM_DIRS:
        if Path(path).exists():
            argv += ["--ro-bind", path, path]
    for path in ("/etc/ssl/certs", "/etc/fonts", "/etc/localtime", "/etc/mime.types"):
        if Path(path).exists():
            argv += ["--ro-bind", str(Path(path).resolve()), path]
    python = Path(python)
    venv = python.parent.parent
    argv += ["--ro-bind", str(venv), str(venv)]
    # Preserve every intermediate interpreter symlink target, not just the
    # final /usr binary. This host's bench venv links through the base venv.
    hop = python
    seen = set()
    while hop.is_symlink() and str(hop) not in seen:
        seen.add(str(hop))
        link = Path(os.readlink(hop))
        target = link if link.is_absolute() else hop.parent / link
        if not (
            str(target).startswith(str(venv) + "/")
            or any(str(target).startswith(p + "/") for p in SYSTEM_DIRS)
        ):
            argv += ["--ro-bind", str(target.resolve()), str(target)]
        hop = target
    argv += ["--bind", str(work), "/work", "--chdir", "/work"]
    for source, target, writable in mounts:
        argv += ["--bind" if writable else "--ro-bind", str(source), str(target)]
    config = {
        **SAFE_ENV,
        "PATH": f"{python.parent}:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/work",
        "JUPYTER_RUNTIME_DIR": "/work/.jupyter_runtime",
        "MPLCONFIGDIR": "/work/.matplotlib",
        **(env or {}),
    }
    for k, v in config.items():
        argv += ["--setenv", k, str(v)]
    return argv


def process(argv, log, timeout, cwd=None):
    started = time.monotonic()
    with Path(log).open("wb") as out:
        child = subprocess.Popen(
            argv, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True, env={}
        )
        timed_out = False
        try:
            child.wait(timeout=max(0.01, timeout))
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
    return {
        "exit_status": child.returncode,
        "timed_out": timed_out,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }


CHECK_RUNNER = r"""
import json
from pathlib import Path
import nbformat
from nbclient import NotebookClient
cfg=json.loads(Path('/control/config.json').read_text())
nb=nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell(c) for c in cfg['prelude']]
    +[nbformat.v4.new_code_cell(Path('/control/candidate.py').read_text())])
client=NotebookClient(nb,timeout=cfg['timeout'],kernel_name='python3',
    resources={'metadata':{'path':'/work'}},allow_errors=True)
try:
    client.execute()
finally:
    nbformat.write(nb,'/work/notebook.ipynb')
"""

# Exception strings and traceback source lines are never exposed: candidate
# code could deliberately put arbitrary scientific values/image data in them.
SAFE_EXCEPTIONS = {
    "ValueError",
    "TypeError",
    "NameError",
    "KeyError",
    "IndexError",
    "AttributeError",
    "ImportError",
    "ModuleNotFoundError",
    "FileNotFoundError",
    "PermissionError",
    "RuntimeError",
    "OSError",
    "IOError",
    "AssertionError",
    "SyntaxError",
    "IndentationError",
    "ZeroDivisionError",
    "OverflowError",
    "MemoryError",
    "TimeoutError",
    "KeyboardInterrupt",
    "HTTPError",
    "URLError",
    "ReadTimeout",
    "ConnectionError",
    "RemoteServiceError",
    "NoDataFoundError",
}


def check(python, inputs, prelude, snapshot, directory, timeout, extra_mounts=(), env=None):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    work = directory / "work"
    work.mkdir()
    control = directory / "control"
    control.mkdir()
    (control / "candidate.py").write_bytes(Path(snapshot).read_bytes())
    (control / "runner.py").write_text(CHECK_RUNNER)
    (control / "config.json").write_text(
        json.dumps({"prelude": prelude, "timeout": max(1, int(timeout))})
    )
    mounts = [(control, "/control", False)]
    for source in sorted(Path(inputs).rglob("*")):
        if not source.is_file():
            continue
        if source.is_symlink():
            raise ValueError("Input links forbidden")
        relative = source.relative_to(inputs)
        mounts.append((source, "/work/" + relative.as_posix(), False))
    # Supplemental data is passed through the same read-only work mounts.
    argv = bwrap(python, work, mounts + list(extra_mounts), env) + [
        str(python),
        "/control/runner.py",
    ]
    result = process(argv, directory / "raw.log", timeout)
    notebook = work / "notebook.ipynb"
    if not result["timed_out"] and (not notebook.is_file() or notebook.is_symlink()):
        raise RuntimeError("Sandbox did not produce a notebook")
    errors = []
    if notebook.exists():
        for cell in json.loads(notebook.read_text()).get("cells", []):
            for output in cell.get("outputs", []):
                if output.get("output_type") == "error":
                    name = output.get("ename", "")
                    errors.append(name if name in SAFE_EXCEPTIONS else "RuntimeError")
    if errors and result["exit_status"] == 0:
        result["exit_status"] = 1
    result["exception_types"] = errors[:8]
    # No raw stdout, stderr, filenames, arrays, representations or displays.
    (directory / "feedback.json").write_text(json.dumps(result, indent=2))
    return result
