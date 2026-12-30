# T1 Native 1.1.0 · Claude Code + Opus 5.6 High

Experimental, opt-in track for **Lite-72 v2.1**. Use your own Claude Pro login.
No API key, proxy, automatic upload or judge. Native results must not enter
the [Strict leaderboard](../docs/T1_PROTOCOL.md).

The harness enforces the five tools, three checks, 600 seconds per check,
2,400 seconds per stage and last-checked selection. It requests High effort,
20 turns and 8,192 tokens per response, and stops at 32,768 observed output
tokens or a visible overrun. Native CLI events arrive **after** inference.
Internal retries, compaction and reasoning may be hidden. This is not a hard
provider budget. Check your plan and disable paid extra usage before launch.

## Setup

Use a dedicated, unprivileged Linux account without third-party plugins or custom hooks.
Reviewed Claude Code built-ins are allowed only with built-in path and source.
The five-tool allowlist and Pro-only authentication still apply.
On a Mac, run the harness **and Claude Code** inside a Linux VM; on Windows
use Linux under WSL2. These platforms need their own smoke checks. Native macOS
is not supported. Install Bubblewrap as /usr/bin/bwrap, Python 3.10+ with
requests for the operator, and the [benchmark dependencies](../reqs_resolve/)
in a dedicated Python 3.10 venv with Jupyter, ipykernel and CPU TensorFlow.
Use a disposable VM with no unrelated secrets for untrusted generated code.
Sign in with [Claude Code](https://code.claude.com/docs/en/authentication).
Confirm your subscription includes the requested model. The initial CLI target
is 2.1.358; the harness pins the installed executable after the probe.

### Upgrading from 1.0

Keep your old run untouched. From the new release directory, set BENCH to
the absolute path to the scientific venv's Python. Install the exact IERS
tables for the frozen observations. Preparation checks both version and hash.

```sh
"$BENCH" -m pip install 'astropy-iers-data==0.2026.9.14.0.56.43'
python3 native/run.py --version
python3 native/run.py probe-only --use-pro
```

If that venv has no pip, use `uv pip install --python "$BENCH" 'astropy-iers-data==0.2026.9.14.0.56.43'`.
The optional probe-only command uses one synthetic subscription session,
needs no data, and does not approve a benchmark run. To proceed later, reuse
the restored inputs with a **new** RUN and repeat preparation, preflight and
the run-specific probe. Never edit the old revision or environment checks.

### Memory

Tasks run one at a time. Aim for 32 GiB RAM available to Linux for the full
suite; this is planning guidance, not a measured minimum. Tasks 30 and 31 use
a 2.08 GB FITS cube and build multiple array copies. On a 15 GiB machine try
16 GiB of SSD swap with other heavy applications closed. Swap is permitted;
record the configuration. It may slow checks and does not extend timeouts.
Check `free -h` inside Linux, not just on the host. If preflight still runs out
of memory, move to a larger machine; do not downsample or skip tasks.

### Prepare a new run

Follow the [v2.1 release setup](../docs/lite72-frozen-first-v2.1.md#before-downloading)
to restore the data. If using shared storage, copy bundle.json and files/ to
private local storage first. Use the pinned full upstream JSON, not the previous
selection. Allow extra disk for extracted archives, caches and plots.
Run from the repository root, using absolute paths:

```sh
RUN=/path/to/new-private-run
DATA=/path/to/frozen-data
FULL=/path/to/astrovisbench_queries.json
BENCH=/path/to/bench-venv/bin/python
python3 native/run.py doctor --run "$RUN"
python3 native/run.py prepare --run "$RUN" --data "$DATA" --dataset "$FULL" --python "$BENCH"
python3 native/run.py preflight --run "$RUN"
```

Preparation checks a synthetic sandbox and input hashes. Preflight runs the
reference code through both stages of all 72 tasks. Only 219 uses the live
HCV v3 broker; 264 stays frozen. This is an execution smoke test, not validation
of every scientific product. Review status.json on failure. Never substitute
cached HCV answers. Rerun preflight to retry an interrupted reference.

## Subscription and handoff

Only the next two commands request inference. The first runs one synthetic
session to check model identity and tool use. Stop if it fails. The second
runs 144 independent sessions, serially. Do not give operator files to a solver.

```sh
python3 native/run.py probe --run "$RUN" --use-pro
python3 native/run.py generate --run "$RUN" --use-pro
python3 native/run.py execute --run "$RUN"
python3 native/run.py package --run "$RUN"
```

For a documented quota rejection with a reset time, wait for availability,
then repeat generate with **--resume-quota**. Keep the same login, Claude
session, binary, paths and run directory. No polling or new attempt. Other
interruptions within a stage require review; never erase state or regenerate
frozen answers. Completed stages are skipped. No mid-session machine migration.

After all submissions freeze, execute runs the pinned evaluator. The package
command writes **T1-Native-Claude-v1.unjudged.tar.gz** and its SHA256 sidecar
in RUN. Inspect for sensitive content and send both privately, or save them
to a private folder on Itamos. The archive contains reference material and
plots; do not publish it. Never send your Claude login or session directory.

Offline developer test: from native/, run `python3 -B -m unittest test_native`.
The simulated agent is only a test double, not a measured model.
