#!/usr/bin/env python3
"""SessionStart step (startup, resume, compact): point the main session back to a big task's open build."""
import os

import _common as c
from atlas import task


def decide(payload):
    root = c.project_root(payload.get("cwd") or os.getcwd())
    notice = task.build_notice(root, task.branch_key(root)) if root else None
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "[aaxis-oro] " + notice}} if notice else None
