"""Operator only, from the repo root:

python3 scripts/portable.py export FULL_BENCHMARK.json prompts.zip
python3 scripts/portable.py evaluate answers.zip PREFLIGHTED_NATIVE_RUN NEW_OUTPUT_DIR

Send only prompts.zip, never the full dataset. Inspect submissions before running
on a disposable, prepared Linux machine. Results are informal and unjudged.
"""

import argparse
import os
import sys
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from prepare import STAGES, SUITE, prompts, read, require, roster, sha, write_json

GUIDE = """AstroVisBench Lite-72 v2.1 | Informal run, any agent or model

1. Finish processing before opening the matching visualization prompt.
   Use a fresh conversation per stage where possible. Follow the setup in
   that prompt; visualization uses its supplied processing code, not yours.

2. Local execution is optional. Use T1 as a guide, not a hard requirement.
   If you have the inputs and dependencies, check your draft in an isolated
   workspace without credentials. Aim for at most 3 runs per stage: first
   check, then up to 2 revisions with a recheck each. Count failed runs too.
   Aim for 10 minutes per check and 40 minutes total per stage. Use runtime
   errors for feedback, not plots, reference answers or scores.
   Missing data or environment? Submit the draft and note what was blocked.

3. Save only the requested Python code in answers/ (001_processing.txt ->
   001_processing.py). Keep the last checked version, or the draft if untested.
   Skip completed answers on resume. Do not include data, plots or logs.

4. In answers/run.txt record agent, model, settings, check counts and any
   deviations. Example: 001 processing: 2 checks; visualization: untested.
   Return answers/ as a private ZIP. We run and judge complete pairs centrally.

T1 reference: https://github.com/Jiangxuejian/AstroVisBench-lite/blob/main/docs/T1_PROTOCOL.md
"""


def export(dataset, output):
    require(sha(dataset) == read(SUITE)["dataset_sha256"], "Wrong upstream dataset")
    rows = {r["uid"]: r for r in read(dataset)}
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("START_HERE.txt", GUIDE)
        archive.writestr("answers/", b"")
        for task in roster():
            for stage, (system, user) in prompts(rows[task["uid"]]).items():
                stem = f"{task['index_1based']:03}_{stage}"
                archive.writestr(f"prompts/{stem}.txt", f"{system}\n\n{user}\n")


def collect(archive, rows):
    # Never extract an untrusted ZIP or import the submitted code.
    answers = {}
    expected = {f"{t['index_1based']:03}_{s}.py" for t in roster() for s in STAGES}
    with ZipFile(archive) as z:
        for member in z.infolist():
            path = PurePosixPath(member.filename)
            if member.is_dir() or "__MACOSX" in path.parts or path.name.startswith("."):
                continue
            require(path.name in expected | {"run.txt"}, f"Unexpected file: {path.name}")
            require(
                path.name not in answers and member.file_size <= 262144,
                "Duplicate or oversized answer",
            )
            answers[path.name] = z.read(member).decode("utf-8-sig")
    note = answers.pop("run.txt", "").strip()
    require(note, "Include agent and model in run.txt")
    selected = []
    missing = []
    for task, row in zip(roster(), rows, strict=True):
        require(row["uid"] == task["uid"], "Selection mismatch")
        code = {}
        for stage in STAGES:
            name = f"{task['index_1based']:03}_{stage}.py"
            code[stage + "_gen_code"] = answers.get(name, "")
            if not code[stage + "_gen_code"].strip():
                missing.append(name)
        if all(v.strip() for v in code.values()):
            selected.append({**row, **code})
    return selected, {
        "track": "informal",
        "notes": note,
        "complete_pairs": len(selected),
        "missing": missing,
        "strict_eligible": False,
    }


def evaluate(archive, run, out):
    from native_core.v21_final import evaluate_task
    from run import check

    check(run)
    require(read(run / "preflight-report.json")["ready"], "Run reference preflight first")
    rows, report = collect(archive, read(run / "selected_benchmark.json"))
    require(rows, "No complete processing/visualization pairs")
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "coverage.json", report)
    write_json(out / "generated_benchmark.json", rows)
    audit = read(run / "private/input_audit.json")
    results = []
    for row in rows:
        meta = audit[row["uid"]]
        print("Executing task", meta["index"], flush=True)
        results.append(evaluate_task(run, out / str(meta["index"]), row, meta))
    write_json(out / "executed_benchmark.json", results)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    send = commands.add_parser("export")
    send.add_argument("dataset", type=Path)
    send.add_argument("output", type=Path)
    receive = commands.add_parser("evaluate")
    receive.add_argument("archive", type=Path)
    receive.add_argument("run", type=Path)
    receive.add_argument("out", type=Path)
    args = parser.parse_args()
    if hasattr(args, "dataset"):
        export(args.dataset, args.output)
    else:
        require(os.getuid() != 0 and __debug__, "Use unprivileged Linux with assertions enabled")
        evaluate(args.archive, args.run.resolve(), args.out.resolve())
