"""Build only public aggregates. Run: python scripts/build_site_metrics.py /path/to/private/runs"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import ceil, isclose
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "docs/leaderboards/lite72-v2.1"
DATA = ROOT / "docs/data"
HISTORY_KEYS = {
    "Processing No Error %": "processing_no_error", "VIscore": "vi_score",
    "Visualization No Error %": "visualization_no_error", "CorrectV %": "correct_v",
    "VisFail %": "vis_fail", "MiE %": "minor", "MaE %": "major",
}
MODELS = {
    "scores.json": "GPT-6.3 Astra",
    "scores-sol-high.json": "GPT-6.2 Sol",
    "scores-kimi-k31-pro-high.json": "Kimi K3.1 Pro",
    "scores-luna-max.json": "GPT-6 Luna",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def historical_scores():
    """Include both active and archived scores, without duplicating dated views."""
    board = read(DATA / "leaderboard.json")
    rows = board["rows"] + board["archived_rows"]
    qwen = read(DATA / "qwen38-audit.json")
    require(qwen["selection_sha256"] == sha256((DATA / "lite72-candidate-v1.json").read_bytes()).hexdigest()
            and qwen["lite_candidate"]["n"] == 72, "Wrong Qwen Lite selection")
    # The original v1 comparison was a projection of the Full-432 run.
    rows.append(dict(qwen["lite_candidate"], id="qwen-v1", audit="data/qwen38-audit.json",
                     label="Qwen3.8-27B Q4_K_M", source="independent-local"))
    require(len({r["id"] for r in rows}) == len(rows), "Duplicate historical row")
    agents = {
        "gpt6-lite72-v2-selection": ("Lite-72 v2", "GPT-6 Astra Medium", "Codex · T1"),
        "claude-k3-lite72-v2-selection": ("Lite-72 v2", "Kimi K3", "Claude Code · T1"),
        "claude-code-k3-lite72": ("Lite-72 v1", "Kimi K3", "Claude Code · T1"),
        "qwen-v1": ("Lite-72 v1", "Qwen3.8-27B Q4_K_M", "No tools · Full subset"),
    }
    for row in rows:
        # Keep the extra-attempt recovery run in the archive, not the live feed.
        if row["id"] == "codex-qwen38-lite72-v2-selection-recovery":
            continue
        reference = row["source"] == "published-reference"
        if row["id"] in agents:
            suite, name, track = agents[row["id"]]
        else:
            require(reference or row.get("suite") == "Full-432", "Unmapped suite")
            suite, name = "Full-432", row.get("table_label", row["label"])
            track = "Published" if reference else "No tools"
        metrics = {key: row[column] for key, column in HISTORY_KEYS.items()}
        eligible = None
        if reference:
            # Upstream reports visualization success, not a separate crash field.
            metrics["Crash %"] = round(100 - row["visualization_no_error"], 1)
        else:
            audit = read(ROOT / "docs" / row["audit"])
            if "full" in audit:
                values = audit["lite_candidate" if row["id"] == "qwen-v1" else "full"]
                eligible = values["vi_eligible_n"]
            else:
                values = audit["metrics"]
                eligible = values["vi_eligible_workflows"]
            require(all(isclose(values[k], row[k]) for k in HISTORY_KEYS.values()), row["id"])
            metrics["Crash %"] = values["crash"]
        yield dict(name=name, suite=suite, track=track, metrics=metrics, eligible=eligible,
                   workflows=432 if suite == "Full-432" else 72,
                   source="docs/" + row.get("audit", "data/leaderboard.json"))


def messages_usage(folder, event):
    """Read only the final Messages usage (cache reads are separate from input)."""
    path = (folder / event["evidence_ref"]).resolve()
    require(path.is_relative_to((folder / "private/states").resolve()), "Invalid response path")
    body = path.read_bytes()
    require(sha256(body).hexdigest() == event["response_sha256"], "Response hash mismatch")
    for line in reversed(body.splitlines()):
        if line.startswith(b"data:") and b'"usage"' in line:
            message = json.loads(line[5:])
            if message.get("type") == "message_delta":
                u = message["usage"]
                require(u["cache_creation_input_tokens"] == 0, "Cache writes need a separate rate")
                return u["input_tokens"], u["cache_read_input_tokens"], u["output_tokens"]
    raise ValueError("Missing Messages token usage")


def aggregate(runs, filename, name):
    score = read(SCORES / filename)
    folder = runs / score["run_id"]
    judge = folder / "judge-gpt63-astra-xhigh"
    summary = judge / "score_summary.json"
    require(sha256(summary.read_bytes()).hexdigest() == score["score_summary_sha256"]
            and read(summary)["metrics"] == score["metrics"], "Score mismatch")
    manifest = read(folder / "run_manifest.json")
    claude = manifest["harness"]["name"] == "Claude Code + strict T1"
    require(manifest["harness"]["adapter_sha256"] == score["harness"]["adapter_sha256"],
            "Harness mismatch")
    require(manifest["selection_sha256"] == score["sealed_selection_sha256"]
            and manifest["execution"]["executed_sha256"] == score["executed_sha256"],
            "Wrong selection or run")
    tasks = read(folder / "suite_manifest.json")["tasks"]
    domains = {t["uid"]: t["domain"] for t in tasks}
    require(len(domains) == 72 and sorted(Counter(domains.values()).values()) == [12]*6,
            "Unexpected domain coverage")
    ledger = read(folder / "stage_ledger.json")
    stages = {(uid, stage) for uid in domains for stage in ("processing", "visualization")}
    require(len(ledger) == 144 and {(x["uid"], x["stage"]) for x in ledger} == stages,
            "Incomplete stage ledger")
    usage = defaultdict(Counter)
    with (folder / "generation_events.jsonl").open(encoding="utf-8") as stream:
        for event in map(json.loads, stream):
            if event["type"] != "route_verified":
                continue
            entry = usage[event["uid"], event["stage"]]
            if claude:
                require(event["model_returned"] == score["model"]["returned_id"], "Model mismatch")
                uncached, cached, output = messages_usage(folder, event)
            else:
                u = event["usage"]
                cached = u["input_tokens_details"]["cached_tokens"]
                uncached, output = u["input_tokens"] - cached, u["output_tokens"]
            require(min(uncached, cached, output) >= 0, "Invalid token accounting")
            entry.update(requests=1, uncached=uncached, cached=cached, output=output)
    require(set(usage) <= stages, "Unexpected model events")
    for x in ledger:
        u = usage[x["uid"], x["stage"]]
        require(u["output"] == x["output_tokens"] and u["requests"] == x["model_requests"],
                "Incomplete token accounting")

    def timing(rows):
        times = sorted(x["elapsed_seconds"] for x in rows)
        tokens = sum((usage[x["uid"], x["stage"]] for x in rows), Counter())
        return dict(n=len(rows), missing=sum(x["status"] == "missing" for x in rows),
                    median=round(median(times), 3), p90=round(times[ceil(.9*len(rows))-1], 3),
                    mean=round(mean(times), 3), checks=sum(x["candidate_checks"] for x in rows),
                    **tokens)

    groups = {s: timing([x for x in ledger if x["stage"] == s])
              for s in ("processing", "visualization")}
    groups["all"] = timing(ledger)
    records = read(judge / "gpt63_astra_xhigh_judged.json")
    require(len(records) == 72 and {x["uid"] for x in records} == set(domains),
            "Incomplete judgments")
    counts = Counter()
    breakdown = defaultdict(Counter)
    vi = []
    for x in records:
        trials = x["visualization_llm_eval_trials"]
        require([t["trial"] for t in trials] == [1, 2, 3], "Missing trial")
        labels = Counter(t["errors"] for t in trials)
        counts.update(labels)
        p = x["processing_test"]
        if p["pro_success"] and p["vi_unweighted"] is not None:
            vi.append(p["vi_unweighted"])
        breakdown[domains[x["uid"]]].update(
            processed=int(p["pro_success"]), plotted=int(x["visualization_test"]["vis_success"]),
            correct=labels["No Error"])
    require(counts == Counter(score["trial_counts"]) and len(vi) == score["counts"]["vi_eligible"]
            and isclose(mean(vi), score["metrics"]["VIscore"]), "Score breakdown mismatch")
    for key, count in [("processed", "processing_no_error"), ("plotted", "visualization_no_error")]:
        require(sum(d[key] for d in breakdown.values()) == score["counts"][count], count)
    return dict(name=name, effort=score["model"]["reasoning_effort"].title(),
                suite="Lite-72 v2.1", track="Claude Code · T1" if claude else "Codex · T1",
                workflows=72,
                source=str((SCORES / filename).relative_to(ROOT)), metrics=score["metrics"],
                trials=score["trial_counts"],
                eligible=len(vi), timing=groups, domains=breakdown,
                date=score["finished_utc"][:10])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    models = [aggregate(args.runs, f, name) for f, name in MODELS.items()]
    models.extend(historical_scores())
    (ROOT / "site/metrics.json").write_text(
        json.dumps(models, indent=2, sort_keys=True) + "\n", encoding="utf-8")
