"""Merge the plugin's read-only and test/check commands into the project's .claude/settings.json allow list.

An entry ending in `:*` also allows any arguments, so add one only when EVERY command that starts that way is safe:
nothing that drops, restores, resets, switches, deploys, pushes or writes outside the workspace.
"""
import json
import os
import subprocess

REL = os.path.join(".claude", "settings.json")
ATLAS = ("entity", "event", "service", "tag", "unsafe", "grid", "workflow", "operation", "mq", "config", "layout", "js",
         "code", "search", "notes", "binds", "check-doc", "status")
PREFIXES = tuple("aaxis-oro atlas %s" % c for c in ATLAS) + (
    "aaxis-oro version",
    "aaxis-oro review check",
    "aaxis-oro task check",
    "aaxis-oro task small",
    "aaxis-oro task timing",
    "aaxis-oro setup status",
    "aaxis-oro env check",
    "aaxis-oro spec coverage",
)
# Exact only: with arguments `task base` records the person's choice, `spec report --out` writes any path, and the test
# runners take flags that overwrite or delete files (--update-snapshots, --output, --log-junit, --bootstrap).
EXACT = (
    "aaxis-oro task base",
    "aaxis-oro spec report",
    "aaxis-oro test local-test verify",
    "aaxis-oro test local verify",
    "aaxis-oro test local-test phpunit",
    "aaxis-oro test local-test e2e",
)
# Added by 0.35.0 and too wide; sync takes them out again.
RETIRED = ("Bash(aaxis-oro test local-test phpunit:*)", "Bash(aaxis-oro test local-test e2e:*)")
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
    removed = [rule for rule in allow if rule in RETIRED]
    if not added and not removed:
        return ["%s: permissions unchanged" % REL]
    if not dry:
        data.setdefault("permissions", {})["allow"] = [rule for rule in allow if rule not in RETIRED] + added
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    lines = ["%s: %s %d allow rules (read-only and test commands); commit it to share with the team"
             % (REL, "would add" if dry else "added", len(added))]
    if removed:
        lines.append("%s: %s %d too-wide rules: %s" % (REL, "would remove" if dry else "removed", len(removed),
                                                    ", ".join(removed)))
    try:
        ignored = subprocess.run(["git", "-C", root, "check-ignore", "-q", REL], capture_output=True).returncode == 0
    except OSError:
        ignored = False
    return lines + (["note: %s is git-ignored, so only this clone gets the rules" % REL] if ignored else [])
