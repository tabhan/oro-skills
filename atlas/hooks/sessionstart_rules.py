"""SessionStart step: rewrite the outdated managed rule blocks in a set-up project's CLAUDE_project.md, so nobody has to
run setup. Only blocks of an older revision; never creates the file, adds a block, commits or touches other text.

Off: AAXIS_ORO_NO_AUTO_RULES=1, or `git config aaxis-oro.autoRules false` in the repository.
"""
import os

import _common as c
from atlas import task
from projsetup import cli, reviewhooks


def decide(payload):
    root = c.project_root(payload.get("cwd") or os.getcwd())
    if not task.is_setup(root) or os.environ.get("AAXIS_ORO_NO_AUTO_RULES"):
        return None
    if reviewhooks.git(root, "config", "--type=bool", "aaxis-oro.autoRules") == "false":
        return None
    try:
        updated = cli.refresh_blocks(os.path.join(root, "CLAUDE_project.md"))
    except (OSError, UnicodeDecodeError, cli.SetupError):
        return None  # missing, unreadable or read-only: `setup status` reports it
    if not updated:
        return None
    text = ("[rules] CLAUDE_project.md: the plugin updated its managed blocks (%s); read them again and commit the file "
            "with your next change." % ", ".join(updated))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
