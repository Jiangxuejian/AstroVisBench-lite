"""Build only public aggregates. Run: python scripts/build_site_metrics.py /path/to/private/runs"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
import re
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
    "scores-qwen4-35b-a3b.json": "Qwen4-35B-A3B UD-IQ4_XS",
}

# Standard, non-batch API equivalents, in USD per million tokens.
PRICE_DATE = "2026-12-28"
OPENAI = "https://developers.openai.com/api/docs/pricing?latest-pricing=standard&latest-pricing-expanded=true"
KIMI = "https://platform.kimi.ai/"
# Returned ID: (uncached input, cached input, output, official rate card)
API_RATES = {
    "claude-opus-5-6": (4, 0.20, 20, "https://platform.claude.com/docs/en/models/opus-5-6/overview"),
    "gpt-6-astra": (10, 1, 50, "https://developers.openai.com/api/docs/models/gpt-6-astra"),
    "gpt-6.3-astra": (8, 0.40, 40, OPENAI),
    "gpt-6.2-sol": (2, 0.10, 10, OPENAI),
    "gpt-6-luna": (0.10, 0.01, 0.50, OPENAI),
    "k3.1-pro": (2, 0.20, 10, KIMI),
    "k3": (3, 0.30, 15, "https://platform.kimi.ai/docs/pricing/chat"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def add_estimates(model_id, groups):
    if model_id not in API_RATES:
        return None
    uncached, cached, output, source = API_RATES[model_id]
    rates = dict(uncached=uncached, cached=cached, output=output)
    for stats in groups.values():
        total = sum(stats[k] * Decimal(str(rate)) for k, rate in rates.items()) / 1_000_000
        stats["estimated_usd"] = float(total)
        stats["estimated_usd_per_task"] = float(total / stats["n"])
    return dict(model_id=model_id, as_of=PRICE_DATE, source=source, usd_per_million=rates)


def approval_waits(folder, events):
    """Only exclude a frozen missing stage's wait for a matching resume receipt."""
    private = folder / "private"
    approvals = defaultdict(list)
    files = list(private.glob("resume-missing-*.json"))
    files.extend((private / "auto-missing").glob("approval-*.json"))
    for path in files:
        data = read(path)
        when = (data["created"] if "created" in data
                else datetime.fromisoformat(data["created_utc"]).timestamp())
        for s in data["stages"]:
            approvals[s["uid"], s["stage"]].append(when)
    waits = []
    for stop, start in zip(events[1::2], events[2::2]):
        if stop["status"] != "missing" or stop["terminal_reason"] != "infrastructure_failure":
            continue
        candidates = [t for t in approvals[stop["uid"], stop["stage"]]
                      if stop["time"] <= t <= start["time"]]
        if candidates:
            waits.append(min(candidates) - stop["time"])
    return sum(waits)


def reference_wait(folder, manifest):
    if not manifest["execution"].get("recovery_evidence"):
        return 0
    # Pin the observed interval, not filesystem times that may change on restore.
    # Original task 277 executed.json closed at 07:08:34.994 UTC. Recovery
    # started at 07:21:59 UTC. Keep both reference attempts and model execution.
    evidence = "private/execution-recovery/20261228T072159Z"
    require(manifest["run_id"] == "claude-code-k31-pro-high-t1-lite72-v21"
            and manifest["execution"]["recovery_evidence"] == evidence,
            "Review final-execution recovery timing")
    status = read(folder / evidence / "prior-status.json")
    require(status["stage"] == "blocked_v21_execution" and status["source_task"] == 277
            and "reference plot missing" in status["error"], "Unexpected recovery cause")
    return (datetime.fromisoformat("2026-12-28T07:21:59+00:00")
            - datetime.fromisoformat("2026-12-28T07:08:35+00:00")).total_seconds()


def elapsed_run(folder, events, ledger, manifest):
    """One observed run span. Final execution is not individually timed by stage."""
    pairs = list(zip(events[::2], events[1::2]))
    require(len(events) == 2 * len(ledger), "Incomplete stage timing")
    expected = {(row["uid"], row["stage"]) for row in ledger}
    for start, stop in pairs:
        key = (start["uid"], start["stage"])
        require(start["type"] == "stage_started" and stop["type"] == "stage_frozen"
                and key == (stop["uid"], stop["stage"]) and key in expected
                and start["time"] <= stop["time"], "Invalid stage timing")
        expected.remove(key)
    gaps = [b["time"] - a["time"] for a, b in zip(events[1::2], events[2::2])]
    require(all(g >= 0 for g in gaps), "Overlapping generation sessions")
    first, frozen = events[0]["time"], events[-1]["time"]
    finished_utc = manifest["finished_utc"]
    end = datetime.fromisoformat(finished_utc.replace("Z", "+00:00")).timestamp()
    active = sum(r["elapsed_seconds"] for r in ledger)
    blocked = approval_waits(folder, events)
    recovery = reference_wait(folder, manifest)
    adjusted = end - first - blocked - recovery
    require(end - frozen >= recovery and frozen - first >= active + blocked, "Invalid run timestamps")
    return dict(first_stage_utc=events[0]["utc"], last_stage_utc=events[-1]["utc"],
                execution_finished_utc=finished_utc,
                active_generation_seconds=round(active, 3),
                harness_wait_seconds=round(blocked, 3),
                reference_wait_seconds=recovery,
                generation_seconds=round(frozen - first - blocked, 3),
                execution_seconds=round(end - frozen - recovery, 3),
                total_seconds=round(end - first, 3),
                adjusted_seconds=round(adjusted, 3),
                adjusted_seconds_per_task=round(adjusted / len(ledger), 3))


def historical_astra(runs, audit):
    """Reconstruct only the 65 + 7 workflows in the historical score."""
    stages = ("processing", "visualization")
    ledger = {}
    response_ids = set()
    execution = 0
    for part, count in (("baseline", 65), ("supplement", 7)):
        folder = runs / audit["run"][part + "_id"]
        selected = {x["uid"] for x in audit["records"] if x["execution_artifact"] == part + "_execution"}
        require(len(selected) == count, "Unexpected historical selection")
        manifest = folder / "execution_manifest_t1.json"
        require(sha256(manifest.read_bytes()).hexdigest() == audit["checksums"][part + "_execution_manifest_sha256"]
                and read(manifest)["exit_code"] == 0, "Unverified historical execution")
        # The serial executor advances once after both stages for each input UID.
        raw = (folder / "filled_benchmark.json").read_bytes()
        require(sha256(raw).hexdigest() == audit["checksums"][part + "_generation_sha256"], "Generation mismatch")
        order = [x["uid"] for x in json.loads(raw)]
        del raw
        tasks = read(folder / "assembly_manifest.json")["tasks"]
        require(order == [x["uid"] for x in tasks] and selected <= set(order), "Assembly order mismatch")
        log = (folder / "execution_t1.log").read_text(errors="replace")
        ticks = re.findall(r"(\d+)/" + str(len(order)) + r" \[([\d:]+)", log)
        require(ticks[-1] == ticks[-2] and [int(i) for i, _ in ticks[:-1]] == list(range(len(order)+1)),
                "Incomplete execution clock")
        seconds = [sum(int(v)*60**j for j, v in enumerate(reversed(t.split(":")))) for _, t in ticks[:-1]]
        require(seconds == sorted(seconds) and seconds[0] == 0, "Invalid execution clock")
        events = defaultdict(list)
        with (folder / "events.jsonl").open() as stream:
            for e in map(json.loads, stream):
                if e["uid"] in selected:
                    events[e["uid"], e["stage"]].append(e)
        for i, task in enumerate(tasks):
            uid = task["uid"]
            if uid not in selected:
                continue
            execution += seconds[i+1] - seconds[i]
            for stage in stages:
                key = uid, stage
                rows = events[key]
                end, = [e for e in rows if e["type"] == "session_ended"]
                require(key not in ledger and task["stages"][stage]["status"] == "assembled"
                        and end["terminal"]["sha256"] == task["stages"][stage]["snapshot_sha256"],
                        "Historical terminal mismatch")
                counts = Counter(e["type"] for e in rows)
                stats = Counter(requests=counts["model_request"], checks=counts["check_reserved"],
                                unknown=counts["unknown_usage_charged"], recorded=counts["route_verified"])
                require(stats["requests"] == stats["recorded"] + stats["unknown"], "Unaccounted request")
                for e in rows:
                    if e["type"] != "route_verified":
                        continue
                    require(e["response_id"] and e["response_id"] not in response_ids, "Duplicate Astra response")
                    response_ids.add(e["response_id"])
                    u = e["usage"]
                    details = u["input_tokens_details"]
                    cached = details["cached_tokens"]
                    require(e["model_returned"] == "gpt-6-astra" and e["effort"] == "medium"
                            and 0 <= cached <= u["input_tokens"] <= 272000 and not details.get("cache_write_tokens")
                            and u["output_tokens"] >= 0, "Review historical pricing")
                    stats.update(uncached=u["input_tokens"]-cached, cached=cached, output=u["output_tokens"])
                ledger[key] = (end["elapsed_seconds"], stats)
    require(len(ledger) == 144, "Incomplete historical ledger")
    return historical_efficiency(ledger, execution, "gpt-6-astra")


def historical_efficiency(ledger, execution, model):
    groups = {}
    for stage in ("processing", "visualization", "all"):
        rows = [v for k, v in ledger.items() if stage == "all" or k[1] == stage]
        times = sorted(t for t, _ in rows)
        totals = sum((s for _, s in rows), Counter())
        for key in ("cached", "uncached", "output", "checks"):
            totals.setdefault(key, 0)
        groups[stage] = dict(n=len(rows), missing=0, median=round(median(times), 3),
                             mean=round(mean(times), 3), p90=times[ceil(.9*len(times))-1],
                             **totals)
    pricing = add_estimates(model, groups)
    pricing["as_of"] = "2026-12-29"
    generation = round(sum(t for t, _ in ledger.values()), 3)
    return dict(timing=groups, pricing=pricing,
                elapsed=dict(generation_seconds=generation, execution_seconds=execution,
                             adjusted_seconds=round(generation + execution, 3),
                             adjusted_seconds_per_task=round((generation + execution) / len(ledger), 3),
                             total_seconds=None, reconstructed=True))


def clock_seconds(clock):
    return sum(int(n) * 60**i for i, n in enumerate(reversed(clock.split(":"))))


def k3_direct_execution(folder):
    """Recover one execution interval per workflow from the archived serial and retry logs."""
    files = ("execution-attempt1.log", "execution-attempt3.log", "execution-attempt4.log",
             "execution.log", "execution-recovery-120-130/recovery.log",
             "execution-recovery-segments/recovery.log")
    raw = [(folder / f).read_bytes() for f in files]
    # The retry boundaries and exceptional record below apply to these exact logs only.
    require(sha256(b"".join(raw)).hexdigest() ==
            "c7b4b35406ad31374f671cb098fecf3d3589b373a81ec85049c7c151210d1420", "Review K3 recovery clocks")
    logs = [b.decode(errors="replace") for b in raw]
    seconds = 0
    for log, stop in zip(logs, (3, 19, 118, 119)):
        # First completion, not the repeated progress line on interrupt.
        seconds += clock_seconds(re.search(rf"\b{stop}/432 \[([\d:]+)", log)[1])

    # The first recovery driver buffered START/END *after* each subprocess.
    # Count one completed progress clock per invocation; omit the zero-time cache skip.
    early = []
    for block in logs[4].split("0/1 [00:00")[1:]:
        ticks = re.findall(r"1/1 \[([\d:]+)", block)
        if ticks and ticks[-1] != "00:00":
            early.append(clock_seconds(ticks[-1]))
    require(len(early) == 91, "Incomplete K3 records 120–210")
    # The final driver used zero-based indices. Ignore the superseded 301–432
    # batch and use the last successful clock per index for overlapping retries.
    late = logs[5]
    durations = {}
    for block in (late[:late.index("START index=299")], late[late.rindex("START index=300"):]):
        for tick, index in re.findall(r"1/1 \[([\d:]+)|END index=(\d+) returncode=0", block):
            if tick:
                duration = clock_seconds(tick)
            else:
                durations[int(index)] = duration
    # Record 300 has output but no final progress line. Pin original input/output
    # file timestamps (2026-10-01 22:26:24.809–22:26:56.521 UTC), not restore mtimes.
    durations[299] = 31.712
    require(set(durations) == set(range(210, 432)), "Incomplete K3 records 211–432")
    return seconds + sum(early) + sum(durations.values())


def historical_k3(runs, audit):
    folder = runs / audit["run"]["run_id"]
    direct = audit["model"].get("tools") == "none"
    manifest = folder / ("execution_manifest.json" if direct else "execution_manifest_t1.json")
    require(sha256(manifest.read_bytes()).hexdigest() == audit["run"]["execution_manifest_sha256"],
            "Wrong K3 execution manifest")
    ledger = {}
    if direct:
        for call in map(json.loads, (folder / "api_calls.jsonl").read_text().splitlines()):
            key = call["uid"], call["stage"]
            u = call["usage"]
            cached = u.get("prompt_tokens_details", {}).get("cached_tokens", 0)
            require(call["model"] == "k3" and key not in ledger and 0 <= cached <= u["prompt_tokens"]
                    and cached == u.get("cached_tokens", 0)
                    and u["prompt_tokens"] + u["completion_tokens"] == u["total_tokens"], "K3 usage mismatch")
            ledger[key] = (call["elapsed_seconds"], Counter(requests=1, cached=cached,
                           uncached=u["prompt_tokens"] - cached, output=u["completion_tokens"]))
        execution = k3_direct_execution(folder)
    else:
        events = defaultdict(list)
        for event in map(json.loads, (folder / "events.jsonl").read_text().splitlines()):
            events[event["uid"], event["stage"]].append(event)
        for task in read(folder / "assembly_manifest.json")["tasks"]:
            uid = task["uid"]
            for stage, snapshot in task["stages"].items():
                rows = events[uid, stage]
                end, = [e for e in rows if e["type"] == "session_ended"]
                require(snapshot["status"] == "assembled" and end["terminal"]["sha256"] == snapshot["snapshot_sha256"],
                        "K3 submission mismatch")
                path = folder / "private/transcripts" / uid / (stage + ".jsonl")
                records = [json.loads(s) for s in path.read_text().splitlines() if s.startswith("{")]
                result, = [r for r in records if r["type"] == "result"]
                usage = result["usage"]
                # Streamed blocks repeat message IDs. The CLI reports cumulative input
                # once per session. The transport also saw output for three extra calls.
                messages = {r["message"]["id"] for r in records if r["type"] == "assistant"
                            and r["message"]["model"] == "k3"}
                counts = Counter(e["type"] for e in rows)
                output = sum(e["completion_tokens"] for e in rows if e["type"] == "model_usage")
                require(set(result["modelUsage"]) == {"k3"} and usage["cache_creation_input_tokens"] == 0
                        and usage["output_tokens"] <= output
                        and len(messages) <= counts["model_usage"] <= counts["model_request"], "K3 usage mismatch")
                ledger[uid, stage] = (end["elapsed_seconds"], Counter(
                    requests=counts["model_request"], checks=counts["check_reserved"],
                    recorded=len(messages), output_only=counts["model_usage"] - len(messages),
                    unknown=counts["model_request"] - counts["model_usage"],
                    uncached=usage["input_tokens"], cached=usage["cache_read_input_tokens"], output=output))
        log = (folder / "execution_t1.log").read_text(errors="replace")
        ticks = re.findall(r"(\d+)/72 \[([\d:]+)", log)
        require(read(manifest)["exit_code"] == 0 and [int(i) for i, _ in ticks] == [*range(73), 72],
                "Incomplete K3 serial execution")
        execution = clock_seconds(ticks[-1][1])
    uids = {uid for uid, _ in ledger}
    require(len(uids) == audit["run"]["execution_records"] and
            set(ledger) == {(uid, s) for uid in uids for s in ("processing", "visualization")}, "K3 coverage")
    return historical_efficiency(ledger, execution, "k3")


def historical_scores(runs=None):
    """Build historical scores, adding efficiency only with private logs."""
    board = read(DATA / "leaderboard.json")
    rows = board["rows"] + board["archived_rows"]
    require(len({r["id"] for r in rows}) == len(rows), "Duplicate historical row")
    agents = {
        "gpt6-lite72-v2-selection": ("Lite-72 v2", "GPT-6 Astra Medium", "Codex · T1"),
        "claude-code-k3-lite72": ("Lite-72 v1", "Kimi K3", "Claude Code · T1"),
    }
    for row in rows:
        # These two historical v2 rows remain in the archive only.
        if row["id"] in {"codex-qwen38-lite72-v2-selection-recovery", "claude-k3-lite72-v2-selection"}:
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
        metadata = {}
        if reference:
            # Upstream reports visualization success, not a separate crash field.
            metrics["Crash %"] = round(100 - row["visualization_no_error"], 1)
        else:
            audit = read(ROOT / "docs" / row["audit"])
            if row["id"] == "gpt6-lite72-v2-selection" and runs is not None:
                metadata.update(historical_astra(runs, audit))
            if row["id"] in {"kimi-k3", "claude-code-k3-lite72"} and runs is not None:
                metadata.update(historical_k3(runs, audit))
            # Use the generation request or observed harness, never the judge or protocol target.
            model = audit.get("model", {})
            effort = model.get("harness_effort_observed") or model.get("generation_reasoning_effort")
            if effort:
                metadata["effort"] = effort.title()
            if "full" in audit:
                values = audit["full"]
                eligible = values["vi_eligible_n"]
            else:
                values = audit["metrics"]
                eligible = values["vi_eligible_workflows"]
            require(all(isclose(values[k], row[k]) for k in HISTORY_KEYS.values()), row["id"])
            metrics["Crash %"] = values["crash"]
        yield dict(name=name, suite=suite, track=track, metrics=metrics, eligible=eligible,
                   workflows=432 if suite == "Full-432" else 72,
                   source="docs/" + row.get("audit", "data/leaderboard.json"), **metadata)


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
    boundaries = []
    model_id = score["model"]["returned_id"]
    with (folder / "generation_events.jsonl").open(encoding="utf-8") as stream:
        for event in map(json.loads, stream):
            if event["type"] in ("stage_started", "stage_frozen"):
                boundaries.append(event)
            if event["type"] != "route_verified":
                continue
            entry = usage[event["uid"], event["stage"]]
            require(event["model_returned"] == model_id, "Model mismatch")
            if claude:
                uncached, cached, output = messages_usage(folder, event)
            else:
                u = event["usage"]
                require(u["input_tokens"] <= 272_000, "Review long-context pricing")
                require(not u["input_tokens_details"].get("cache_write_tokens"),
                        "Cache writes need separate pricing")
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
    pricing = add_estimates(model_id, groups)
    require(manifest["execution"]["exit_code"] == 0, "Final execution incomplete")
    elapsed = elapsed_run(folder, boundaries, ledger, manifest)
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
    effort = "Thinking off" if score["model"].get("thinking") is False else score["model"]["reasoning_effort"].title()
    return dict(name=name, effort=effort,
                suite="Lite-72 v2.1", track="Claude Code · T1" if claude else "Codex · T1",
                workflows=72,
                source=str((SCORES / filename).relative_to(ROOT)), metrics=score["metrics"],
                trials=score["trial_counts"],
                eligible=len(vi), timing=groups, domains=breakdown, pricing=pricing, elapsed=elapsed,
                date=score["finished_utc"][:10])


def native_opus():
    """Include the original submission in the main ranking as T1 Native."""
    path = SCORES / "scores-opus56-native.json"
    score = read(path)
    counts, trials = score["counts"], score["trial_counts"]
    require(score["track"] == "T1-Native-Claude-v1" and score["strict_eligible"] is False
            and score["selection_sha256"] == sha256((DATA / "lite72-frozen-first-v2.1.json").read_bytes()).hexdigest(),
            "Unexpected Native protocol or selection")
    require(counts["workflows"] == 72 and sum(trials.values()) == counts["total_trial_outcomes"] == 216
            and counts["model_judge_calls"] == 216 - trials["VisFail"] - trials["Crash"],
            "Incomplete Native judgments")
    for key, count in (("processed", counts["processing_no_error"]), ("plotted", counts["visualization_no_error"]),
                       ("correct", trials["No Error"])):
        require(sum(d[key] for d in score["domains"].values()) == count, "Native domain totals differ")
    # Keep the maintainer's workload assumptions separate from recorded usage.
    model_id = score["model"]["requested_id"]
    uncached, cached, output, source = API_RATES[model_id]
    rates = dict(uncached=uncached, cached=cached, output=output, write_5m=5)
    assumptions = score["cost_assumptions"]
    tokens = assumptions["tokens"]
    require(model_id == "claude-opus-5-6" and tokens.keys() == rates.keys(), "Review Opus rates")
    usd = sum(tokens[k] * rate for k, rate in rates.items()) / 1_000_000
    # Use the one-significant-figure run estimate for the per-task figure too.
    rounded = float(f"{usd:.1g}")
    scenario = dict(model_id=model_id, as_of="2026-12-31", source=source, basis="assumed_tokens",
                    usd_per_million=rates, assumed_tokens=tokens, scenario_usd=usd,
                    plausible_run_usd=assumptions["plausible_run_usd"],
                    usd=rounded, usd_per_task=rounded / (2 * counts["workflows"]))
    return dict(name="Claude Opus 5.6", effort=score["model"]["reasoning_effort_requested"].title(),
                suite="Lite-72 v2.1", track="Claude Code · T1 Native",
                source=str(path.relative_to(ROOT)), workflows=72, eligible=counts["vi_eligible"],
                metrics=score["metrics"], domains=score["domains"], trials=trials,
                observed=score["observed"], cost_scenario=scenario, date=score["finished_utc"][:10])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    models = [aggregate(args.runs, f, name) for f, name in MODELS.items()]
    models.extend(historical_scores(args.runs))
    models.append(native_opus())
    (ROOT / "site/metrics.json").write_text(
        json.dumps(models, indent=2, sort_keys=True) + "\n", encoding="utf-8")
