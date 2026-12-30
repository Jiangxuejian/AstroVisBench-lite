"""Kernel-isolation-only adapter; unchanged upstream science and pickle logic."""

import ast
import os
import runpy
import sys
import types
from pathlib import Path

from nbclient import NotebookClient

ORIGINAL_START = NotebookClient.async_start_new_kernel


async def isolated_start(self, **kwargs):
    cache_dirs = set()
    last = self.nb["cells"][-1]
    source = last.get("source", "")
    # Only the final trusted upstream-injected capture cell can grant a
    # writable cache. Do not inspect solver-controlled earlier cell strings.
    if source.startswith("import pickle\n"):
        for node in ast.walk(ast.parse(source)):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.endswith(".pkl")
            ):
                path = Path(node.value)
                if str(path).startswith(("/output/cache/true/", "/output/cache/processing/")):
                    cache_dirs.add(str(path.parent))
        if len(cache_dirs) > 1:
            raise RuntimeError("Multiple capture roots refused")
    env = dict(os.environ)
    env.pop("ASTROVIS_PICKLE_DIR", None)
    if cache_dirs:
        env["ASTROVIS_PICKLE_DIR"] = cache_dirs.pop()
    kwargs["env"] = env
    await ORIGINAL_START(self, **kwargs)


def main():
    NotebookClient.async_start_new_kernel = isolated_start
    mpi = types.ModuleType("mpi4py")
    mpi.MPI = None
    sys.modules["mpi4py"] = mpi
    sys.argv = ["/operator/exec_bench.py", *sys.argv[1:]]
    runpy.run_path("/operator/exec_bench.py", run_name="__main__")


if __name__ == "__main__":
    main()
