# AstroVisBench Lite-72 v2.1 · T1 Flex v1

The default for the portable benchmark. Use your usual agent,
login and operating system. No dedicated supervisor or custom adapter required.
Report Flex separately from T1 Strict and T1 Native.

## Copy this to the coordinating agent

```text
Run AstroVisBench Lite-72 v2.1 under T1 Flex v1.
Ask me for the harness, model, effort and scope if not specified.
Use a fresh workspace, separate from any other run. Do not change my
other agents, login settings, shared data or running jobs.

Use the portable prompt ZIP. Skip completed answers on resume.
Start with task 001 unless I specify a different scope.
Confirm before expanding to all 72 pairs.
Use the same model and settings throughout. No model fallback.
Label the run generation-only, execution-assisted or mixed.

For each pair:
1. Give the solver only the processing prompt and its approved inputs.
   Freeze the answer before opening the matching visualization prompt.
2. Start a fresh context for visualization. Use the processing code
   supplied in that prompt, not your previous answer.
3. For EACH stage, draft Python and optionally run it in an isolated
   workspace. Allow up to three checks: draft, revision 1, revision 2.
   Failures and timeouts count. Stop early if satisfied. Use only runtime
   status and errors for feedback, not plots, answers, scores or hints.
4. Save the last checked code, or your complete draft if untested, as
   answers/<prompt-stem>.py (e.g. 001_processing.py). Save Python only.
   Never reopen a frozen answer.

Use native file and execution tools only for this task. Keep credentials
out of the execution workspace. No web searches,
other agents, solution lookup or human code repairs. Use prepared data;
Task 219 needs the approved live HCV v3 service. If inputs or safe execution
are unavailable, submit untested code and record why. Do not invent data.

Aim for 10 minutes per check and 40 minutes per stage. Where available,
use 20 model requests, 8,192 output tokens per response and 32,768 total
per stage as targets. Mark unavailable counters unknown. Retry transient
provider failures at most three times per stage. For quota exhaustion,
pause without polling. Resume the same work after reset, preserving all
attempts. Do not retry merely because an answer looks wrong.

Start answers/run.txt with the line "T1 Flex v1". Record agent/version,
model, effort, OS, execution mode, selected IDs, checks per stage (0 if
untested), blocked inputs, quota pauses and deviations. Include time,
tokens and cost only if known.
Zip only answers/ and return it privately. No judging or automatic upload.
Partial runs are welcome; only complete pairs are evaluated.
```

## Comparison

Use the [portable prompts](https://github.com/Jiangxuejian/AstroVisBench-lite/releases/download/lite72-flex-v1/AstroVisBench-Lite72-T1-Flex-v1.zip).
Choose the same task IDs and check opportunities before comparing runs.
Label runs **generation-only**, **execution-assisted** or **mixed**, and
report submitted pairs out of selected pairs. Keep infrastructure failures
separate from code errors. The maintainer executes frozen submissions in
the common environment and judges them. Never revise after seeing those results.
