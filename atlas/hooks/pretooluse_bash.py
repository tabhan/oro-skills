#!/usr/bin/env python3
"""PreToolUse hook for Bash: what git hooks cannot do. Claude must not set the human-only ORO_ATLAS_ENFORCE switch,
skip the git review hooks or change core.hooksPath. It asks before merging anything but the branch's recorded base:
the current branch's review does not cover those commits. The review checks themselves run in the project's git hooks."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import _common as c  # noqa: E402
import _gitbypass  # noqa: E402

V = c.OVERRIDE_VAR
# Assignment in command position: `VAR=0 cmd`, `export VAR=..`, `env VAR=.. cmd`, `declare/typeset -x VAR=..`, `${VAR:=..}`.
ASSIGN = re.compile(r"(?:^|[;&|(]\s*)(?:(?:export|declare\s+-\w+|typeset\s+-\w+|env(?:\s+-\S+)*|[A-Za-z_]\w*=\S*)\s+)*%s=|\$\{%s:?=" % (V, V))
GUARDED = r"(?:%s|systemd|supervisor|/etc/environment|environment\.d|\.service\b)" % c.ENV_TARGET_CMD.pattern
REDIRECT_OR_TEE = re.compile(r">>?\s*[\"']?[^\s;&|]*%s|\btee\b[^;&|]*%s" % (GUARDED, GUARDED))
REWRITER = re.compile(r"\bsed\s+(?:-\w*i|--in-place)|\bjq\b|\bpython3?\b|\bperl\b|\bnode\b|\bruby\b|\bawk\s+-i\b|\b(?:cp|mv|install|dd)\b")


def flat(text):
    """Quotes, backslashes and whitespace removed so ORO_ATLAS_"ENFORCE" and split strings still match."""
    return re.sub(r"[\"'\\\s+]", "", text).upper()


def attempts_override(cmd):
    """True only for commands that set the switch or write it into persistent config; read-only mentions pass."""
    unquoted = re.sub(r"[\"'\\]", "", cmd)
    sets = ASSIGN.search(cmd) or ASSIGN.search(unquoted)
    mentions = V in cmd or "ATLAS_ENF" in flat(cmd)
    writes = mentions and re.search(GUARDED, cmd) and (REDIRECT_OR_TEE.search(cmd) or REWRITER.search(cmd))
    return bool(sets or writes)


def bypass_deny(payload, cmd):
    """(output, verdict) for a command that would skip or re-point the git review hooks, inside an Oro project."""
    found, dirs = _gitbypass.find(cmd)
    cwd = payload.get("cwd") or os.getcwd()
    if not found or not any(c.project_root(os.path.join(cwd, os.path.expanduser(d))) for d in ["."] + dirs):
        return None, "skip"
    reason = ("%s skips the git review hooks. Commit and push without it and fix what the hooks report; "
              "only the user may bypass them, from their own shell." % found)
    hso = {"hookEventName": "PreToolUse"}
    if c.enforcement_off():
        hso["additionalContext"] = "[review] %s=0 is set by the user; this would be denied: %s" % (c.OVERRIDE_VAR, reason)
        return {"hookSpecificOutput": hso}, "bypass"
    hso.update(permissionDecision="deny", permissionDecisionReason=reason)
    return {"hookSpecificOutput": hso}, "deny-no-verify"


def merge_ask(payload, cmd):
    """(output, verdict) asking before a `git merge` of anything but the recorded base inside an Oro project."""
    from atlas import task
    merges = []
    _gitbypass.find(cmd, merges=merges)
    for dirs, refs in merges:
        where = os.path.join(payload.get("cwd") or os.getcwd(), *map(os.path.expanduser, dirs))
        if not c.project_root(where):
            continue
        refs = refs or [task.git(where, "rev-parse", "--abbrev-ref", "@{upstream}") or ""]
        base, branch = task.base_names(where), task.current_branch(where)
        # Off a ticket branch there is no review to cover: updating from the branch's own remote copy is not asked.
        if not task.branch_key(where):
            base.add("origin/%s" % branch)
        other = [r for r in refs if r and task.short_ref(r) not in base]
        if other:
            reason = ("git merge %s: the merged commits are not covered by this branch's review, which reads only the "
                      "commits made on the current branch. Merge it only if it was reviewed on its own." % " ".join(other))
            if not task.recorded_base(where):
                reason += " Merging the base branch is fine, but none is recorded: %s." % task.base_ask(where)
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                           "permissionDecisionReason": reason}}, "ask-merge"
    return None, "skip"


def decide(payload):
    cmd = (payload.get("tool_input") or {}).get("command", "")
    out, verdict = None, "skip"
    if payload.get("tool_name") == "Bash" and attempts_override(cmd):
        reason = "%s is a human-only switch: the user sets it in their own shell. Claude must not set, export or write it anywhere." % c.OVERRIDE_VAR
        out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}
        verdict = "deny-override-set"
    elif payload.get("tool_name") == "Bash":
        out, verdict = bypass_deny(payload, cmd)
        if not out:
            out, verdict = merge_ask(payload, cmd)
    return out, verdict


def main():
    payload = {}
    out, verdict = None, "error"
    try:
        payload = json.load(sys.stdin)
        out, verdict = decide(payload)
    except Exception as exc:  # noqa: BLE001 - never block a command because the hook broke
        verdict = "error:%s" % type(exc).__name__
    if verdict != "skip":
        c.log_decision(payload.get("session_id"), "Bash", payload.get("cwd", ""), verdict)
    if out:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
