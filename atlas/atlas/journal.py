"""What the atlas CLI leaves behind for the hooks: the command records its own query, however it was spelled.

Stdlib only and no atlas imports: the hooks load it on every call.

The gate mark says "an extension-point query ran in this Claude Code session" (any agent of it: subagents' shell commands
carry the parent's CLAUDE_CODE_SESSION_ID). It is written under ~/.claude, or in the project's ignored index directory
when that is not writable (a sandboxed shell). Without a session id the project mark counts for NOSESSION_TTL, so an
older Claude Code is not locked out.
"""
import os
import re
import time

NOSESSION = "nosession"
NOSESSION_TTL = 12 * 3600


def session_id():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or ""


def safe(name):
    return re.sub(r"[^\w.-]", "_", str(name))[:100]


def _home_mark(sid):
    return os.path.join(os.path.expanduser("~"), ".claude", "atlas-hook-state", safe(sid) + ".queried")


def _project_mark(root, sid):
    return os.path.join(root, ".oro-ai", "atlas", "queried-" + safe(sid or NOSESSION))


def _touch(path):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w"):
            pass
    except OSError:
        return False
    return True


def mark_queried(root):
    """Never raises."""
    sid = session_id()
    if not (sid and _touch(_home_mark(sid))):
        _touch(_project_mark(root, sid))


def queried(root, sid):
    if sid and (os.path.isfile(_home_mark(sid)) or os.path.isfile(_project_mark(root, sid))):
        return True
    try:
        return time.time() - os.path.getmtime(_project_mark(root, "")) < NOSESSION_TTL
    except OSError:
        return False
