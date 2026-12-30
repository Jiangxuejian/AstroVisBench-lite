"""Final-evaluation kernels see only their own extracted inputs and cache dir."""

import os
import sys
from pathlib import Path

from .sandbox import bwrap


def main():
    connection = Path(sys.argv[sys.argv.index("-f") + 1]).resolve()
    if not connection.is_file():
        raise SystemExit("Missing kernel connection file")
    mounts = [(connection, "/connection.json", False)]
    cache = os.environ.get("ASTROVIS_PICKLE_DIR")
    if cache:
        path = Path(cache)
        if not str(path).startswith(("/output/cache/true/", "/output/cache/processing/")):
            raise SystemExit("Unapproved capture path")
        mounts.append((path, path, True))
    # The outer executor has an isolated offline network namespace; sharing
    # it here permits only the parent's Jupyter IPC, never host networking.
    if os.environ.get("ASTROVIS_V21_DATA") == "1":
        for name in (
            "/replay",
            "/replay-adapter",
            "/catalogue",
            "/observations",
            "/seed",
            "/driver/paired.py",
            "/driver/live_hcv_v3.py",
            "/live-hcv.sock",
        ):
            p = Path(name)
            if p.exists():
                mounts.append((p, name, False))
        mounts.append((Path("/events"), "/events", True))
        for asset in sorted(Path("/supplement").rglob("*")):
            if asset.is_file():
                assert not asset.is_symlink()
                mounts.append(
                    (asset, "/work/" + asset.relative_to("/supplement").as_posix(), False)
                )
        argv = bwrap(
            sys.executable,
            Path.cwd(),
            mounts,
            {"ASTROVIS_HTTP_VERIFY_SHA256": "1", "ASTROVIS_HTTP_DIAGNOSTIC_REQUESTS": "1"},
            share_net=True,
        )
        argv += [
            sys.executable,
            "-B",
            "/driver/paired.py",
            "--kernel-entry",
            "-f",
            "/connection.json",
        ]
    else:
        argv = bwrap(sys.executable, Path.cwd(), mounts, share_net=True)
        argv += [sys.executable, "-m", "ipykernel_launcher", "-f", "/connection.json"]
    os.execvp(argv[0], argv)


if __name__ == "__main__":
    main()
