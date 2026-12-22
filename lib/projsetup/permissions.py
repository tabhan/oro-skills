"""Merge the plugin's read-only and test/check commands into the project's .claude/settings.json allow list.

An entry ending in `:*` also allows any arguments, so add one only when EVERY command that starts that way is safe:
nothing that drops, restores, resets, switches, deploys, pushes or writes outside the workspace.
"""
import json
import os
import subprocess

REL = os.path.join(".claude", "settings.json")
ATLAS = ("entity", "event", "service", "tag", "unsafe", "grid", "workflow", "operation", "mq", "config", "layout", "js",
         "search", "notes", "status")
PREFIXES = tuple("aaxis-oro atlas %s" % c for c in ATLAS) + (
    "aaxis-oro version",
    "aaxis-oro review check",
    "aaxis-oro task check",
    "aaxis-oro task small",
    "aaxis-oro task timing",
    "aaxis-oro setup status",
    "aaxis-oro env check",
    "aaxis-oro spec coverage",
    "aaxis-oro test local-test phpunit",
    "aaxis-oro test local-test e2e",
)
# Exact only: with arguments `task base` records the person's choice and `spec report --out` writes any path.
EXACT = (
    "aaxis-oro task base",
    "aaxis-oro spec report",
    "aaxis-oro test local-test verify",
    "aaxis-oro test local verify",
)
ALLOW = tuple("Bash(%s:*)" % c for c in PREFIXES) + tuple("Bash(%s)" % c for c in EXACT)


def sync(root, dry):
    """Append the missing ALLOW entries to permissions.allow; everything else is kept. Returns output lines."""
    path = os.path.join(root, REL)
    data = {}
    if os.path.lexists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return ["warning: %s is not valid JSON; permissions not added, left untouched" % REL]
    perms = data.get("permissions", {}) if isinstance(data, dict) else None
    allow = perms.get("allow", []) if isinstance(perms, dict) else None
    if not isinstance(allow, list):
        return ["warning: %s has an unexpected shape; permissions not added, left untouched" % REL]
    added = [rule for rule in ALLOW if rule not in allow]
    if not added:
        return ["%s: permissions unchanged" % REL]
    if not dry:
        data.setdefault("permissions", {})["allow"] = allow + added
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    lines = ["%s: %s %d allow rules (read-only and test commands); commit it to share with the team"
             % (REL, "would add" if dry else "added", len(added))]
    try:
        ignored = subprocess.run(["git", "-C", root, "check-ignore", "-q", REL], capture_output=True).returncode == 0
    except OSError:
        ignored = False
    return lines + (["note: %s is git-ignored, so only this clone gets the rules" % REL] if ignored else [])
