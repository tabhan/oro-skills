#!/usr/bin/env python3
"""UserPromptSubmit hook: on a ticket branch or ticket prompt of a set-up project, point at the ticket process once."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import _common as c  # noqa: E402
from atlas import task  # noqa: E402

PROCESS = (
    "[aaxis-oro] Ticket %s: CLAUDE_project.md 'Ticket process' applies (overrides any fast path). "
    "Start with `%s task init %s`. "
)
BIG = (
    "Before the first code change count the plan's tasks: %d or more is a big task. Ask the person, exactly two choices and "
    "no default: build with task subagents, or without. Then `%s task build start --mode subagents|single --tasks <n>`."
)


# Harness-injected text (background-task notifications, reminders) arrives in `prompt` too; Claude Code's payload has
# no field marking it, so ticket keys are read only from the user's own text outside these wrappers.
WRAPPED = re.compile(r"<(task-notification|system-reminder)\b[^>]*>.*?(?:</\1>|\Z)|\[SYSTEM NOTIFICATION.*\Z", re.S | re.I)


def user_text(prompt):
    return WRAPPED.sub(" ", prompt or "")


def decide(payload):
    """(output, verdict): the ticket process text, once per ticket and session."""
    root = c.project_root(payload.get("cwd") or os.getcwd())
    path, state = c.session_state(payload.get("session_id"))
    out, verdict = None, "skip"
    key = task.key_from(user_text(payload.get("prompt", ""))) or (task.branch_key(root) if root else None)
    if root and key and task.is_setup(root) and key not in state.get("process_keys", []):
        state["process_keys"] = state.get("process_keys", []) + [key]
        c.save_state(path, state)
        text = PROCESS % (key, c.CLI, key) + (task.build_notice(root, key) or BIG % (task.BIG_TASKS, c.CLI))
        out = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": c.clip(text)}}
        verdict = "process"
    return out, verdict


def main():
    payload = {}
    out, verdict = None, "skip"
    try:
        payload = json.load(sys.stdin)
        out, verdict = decide(payload)
    except Exception as exc:  # noqa: BLE001
        verdict = "error:%s" % type(exc).__name__
    c.log_decision(payload.get("session_id"), "UserPromptSubmit", "", verdict)
    if out:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
