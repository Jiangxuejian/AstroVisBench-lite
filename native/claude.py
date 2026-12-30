"""Native Claude Code adapter. Never handles an access token or starts a proxy."""

import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from native_core.state import TOOLS, State, write_json
from native_core.v21 import sha
from prepare import HERE, require

MODEL = "claude-opus-5-6"
EFFORT = "high"
PREFIX = "mcp__astrovis_t1__"
ALLOWED = {PREFIX + n for n in TOOLS}
BUILTINS = {
    "cc-plugin-agents-md",
    "cc-plugin-privacy",
    "cc-plugin-plugin-authoring",
    "cc-plugin-flag-gate",
    "cc-plugin-flag",
    "cc-plugin-verbs",
    "cc-plugin-telemetry",
}


def validate_init_sources(event):
    require(
        event.get("apiKeySource") in (None, "none"),
        "Unexpected API key source; use the native Claude Pro login",
    )
    plugins = event.get("plugins", [])
    require(isinstance(plugins, list), "Malformed Claude plugin list")
    found = set()
    for item in plugins:
        require(isinstance(item, dict), "Malformed Claude plugin")
        name = item.get("name")
        require(
            isinstance(name, str)
            and name in BUILTINS
            and name not in found
            and item.get("path") == "builtin"
            and item.get("source") in ("@builtin", name + "@builtin"),
            "Unrecognized or external Claude plugin; use a clean profile",
        )
        found.add(name)
    return sorted(found)


def environment():
    env = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "LANG", "USER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
        if k in os.environ
    }
    env.update(
        DISABLE_AUTOUPDATER="1",
        DISABLE_NONESSENTIAL_MODEL_CALLS="1",
        CLAUDE_CODE_DISABLE_AUTO_MEMORY="1",
        CLAUDE_CODE_DISABLE_CLAUDE_MDS="1",
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        CLAUDE_CODE_DISABLE_TELEMETRY="1",
        ENABLE_TOOL_SEARCH="false",
        CLAUDE_CODE_MAX_OUTPUT_TOKENS="8192",
        MCP_TOOL_TIMEOUT="610000",
    )
    return env


def identity():
    binary = shutil.which("claude")
    require(binary, "Install Claude Code and sign in using your own Pro account")
    with tempfile.TemporaryDirectory() as cwd:

        def local(*args):
            return subprocess.run(
                [binary, *args],
                cwd=cwd,
                env=environment(),
                capture_output=True,
                check=True,
                timeout=30,
                text=True,
                stdin=subprocess.DEVNULL,
            ).stdout

        version = local("--version").strip()
        account = json.loads(local("auth", "status", "--json"))
    require(
        account.get("loggedIn") is True
        and account.get("authMethod") == "claude.ai"
        and account.get("subscriptionType") == "pro"
        and account.get("apiProvider") == "firstParty",
        "Native first-party Claude Pro login not verified; no API fallback",
    )
    return {
        "binary": binary,
        "sha256": sha(binary),
        "version": version,
        "auth": "Claude Pro",
        "requested_model": MODEL,
        "effort": EFFORT,
    }


def launch(state, binary, resume):
    s = state.view()
    packet = state.run / "private/packets" / state.uid / state.stage
    folder = state.directory / "empty"
    folder.mkdir(exist_ok=True)
    require(not any(folder.iterdir()), "Solver workspace is not empty")
    config = state.directory / "mcp.json"
    write_json(
        config,
        {
            "mcpServers": {
                "astrovis_t1": {
                    "command": sys.executable,
                    "args": [
                        "-I",
                        "-B",
                        "-c",
                        "import sys;sys.path.insert(0,sys.argv[1]);from native_core.service import serve;serve(*sys.argv[2:])",
                        str(HERE),
                        str(state.run),
                        state.uid,
                        state.stage,
                    ],
                }
            }
        },
    )
    args = [
        binary,
        "-p",
        "--model",
        MODEL,
        "--effort",
        EFFORT,
        "--tools",
        "",
        "--strict-mcp-config",
        "--mcp-config",
        str(config),
        "--setting-sources",
        "",
        "--allowedTools",
        ",".join(sorted(ALLOWED)),
        "--permission-mode",
        "dontAsk",
        "--disable-slash-commands",
        "--no-chrome",
        "--exclude-dynamic-system-prompt-sections",
        "--output-format",
        "stream-json",
        "--verbose",
        "--max-turns",
        str(20 - s["requests"]),
        "--resume" if resume else "--session-id",
        s["conversation_id"],
        "--system-prompt",
        (packet / "original_system.txt").read_text(),
        "--append-system-prompt",
        (HERE / "policy.txt").read_text(),
    ]
    prompt = (
        "Continue this same stage with the remaining budget."
        if resume
        else (packet / "original_task.txt").read_text()
    )
    env = environment()
    env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(min(8192, 32768 - s["tokens"]))
    return args, folder, env, prompt


def stream(child, events):
    try:
        for line in child.stdout:
            events.put(json.loads(line))
    except (OSError, ValueError):
        events.put({"type": "invalid"})
    finally:
        events.put(None)


def supervise(state, child):
    events = queue.Queue()
    threading.Thread(target=stream, args=(child, events), daemon=True).start()
    prior = state.view()
    seen = {}
    result = reset = None
    initialized = False
    while True:
        s = state.view()
        if s["terminal"] and initialized and seen and events.empty():
            require(
                s["terminal"]["terminal_reason"] != "infrastructure_failure",
                "Sandbox or data failure",
            )
            return
        if time.time() >= s["deadline"]:
            state.finish("stage_wall_limit")
            return
        try:
            event = events.get(timeout=0.2)
        except queue.Empty:
            continue
        if event is None:
            break
        kind = event["type"]
        require(kind != "invalid", "Invalid Claude event")
        if kind == "system" and event.get("subtype") == "init":
            require(
                event.get("session_id") == s["conversation_id"]
                and event.get("model") == MODEL
                and set(event["tools"]) == ALLOWED,
                "Session, model or tools mismatch",
            )
            builtins = validate_init_sources(event)
            require(event.get("effort") in (None, EFFORT), "Different effort reported")
            initialized = True
            state.event(
                "native_init",
                builtin_plugins=builtins,
                model=MODEL,
                effort_requested=EFFORT,
                effort_reported=event.get("effort"),
                tools=sorted(ALLOWED),
            )
        elif kind == "assistant":
            msg = event["message"]
            if event.get("error"):
                continue
            require(initialized and msg["model"] == MODEL, "Unexpected response identity")
            for block in msg.get("content", []):
                if block.get("type") == "tool_use":
                    require(block["name"] in ALLOWED, "Unapproved tool")
            usage = msg.get("usage", {}).get("output_tokens")
            ident = msg["id"]
            require(isinstance(usage, int) and usage >= 0, "Missing native output count")
            seen[ident] = max(usage, seen.get(ident, 0))
            with state.locked() as current:
                current["observed"] = True
                current["requests"] = prior["requests"] + len(seen)
                current["tokens"] = prior["tokens"] + sum(seen.values())
                state.event(
                    "native_observation",
                    model=MODEL,
                    visible_messages=current["requests"],
                    observed_output=current["tokens"],
                    response_output=usage,
                )
                if usage > 8192 or current["tokens"] >= 32768 or current["requests"] > 20:
                    state.freeze(current, "observed_native_limit")
                    return
        elif kind == "rate_limit_event":
            info = event.get("rate_limit_info", {})
            if info.get("status") == "rejected" and isinstance(info.get("resetsAt"), (int, float)):
                reset = info["resetsAt"]
        elif kind == "result":
            result = event
    require(initialized, "Claude session not confirmed")
    if result:
        usage = result.get("usage", {}).get("output_tokens")
        turns = result.get("num_turns")
        with state.locked() as current:
            if type(usage) is int:
                current["tokens"] = max(current["tokens"], prior["tokens"] + usage)
            if type(turns) is int:
                current["requests"] = max(current["requests"], prior["requests"] + turns)
            state.event("native_result", output_tokens=usage, num_turns=turns)
    s = state.view()
    if s["terminal"]:
        require(
            seen and s["terminal"]["terminal_reason"] != "infrastructure_failure",
            "Unverified stage",
        )
        return
    if s["requests"] >= 20 or s["tokens"] >= 32768:
        state.finish("observed_native_limit")
    elif reset and (not result or result.get("is_error")):
        state.pause_quota("native_rate_limit_rejected", "generation_events.jsonl", reset)
        raise RuntimeError(
            "Quota paused. After reset use generate --resume-quota with the same login."
        )
    else:
        require(
            result and (not result.get("is_error") or result.get("subtype") == "error_max_turns"),
            "Unclassified CLI failure; operator review required",
        )
        require(seen, "No observed model response")
        state.finish("native_session_end")


def stage(run, uid, name, binary, resume_quota=False):
    state = State(run, uid, name)
    s = state.view()
    if s["terminal"]:
        require(
            s["terminal"]["terminal_reason"] != "infrastructure_failure" and s.get("validated"),
            "Unverified or interrupted stage; stop",
        )
        return
    resume = bool(s["paused_provider_quota"])
    if resume:
        require(resume_quota, "Quota paused; confirm reset explicitly")
        state.resume_quota(provider_available=True)
    else:
        require(s["started"] is None, "Interrupted stage; do not regenerate or reset")
        state.set_conversation(str(uuid.uuid4()))
        state.start()
    args, cwd, env, prompt = launch(state, binary, resume)
    with tempfile.TemporaryFile() as input_file:
        input_file.write(prompt.encode())
        input_file.seek(0)
        child = subprocess.Popen(
            args,
            cwd=cwd,
            env=env,
            stdin=input_file,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            supervise(state, child)
            with state.locked() as saved:
                require(
                    saved["terminal"]
                    and saved["terminal"]["terminal_reason"] != "infrastructure_failure",
                    "Stage incomplete",
                )
                saved["validated"] = True
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            child.stdout.close()
