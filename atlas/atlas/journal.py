"""What the atlas CLI leaves behind for the hooks: the command records its own query, however it was spelled.

Stdlib only and no atlas imports: the hooks load it on every call.

For telemetry it also keeps per-session line files under ~/.claude/aaxis-oro-telemetry/ (numbers and fixed names only,
never a query, path or text): `<sid>.outbox` (commands not reported yet), `<sid>.queries` (query times), `<sid>.fired`
(hooks that asked for an action) and one marker per agent that has written code. The hook prunes them with its state.

The gate mark says "an extension-point query ran in this Claude Code session" (any agent of it: subagents' shell commands
carry the parent's CLAUDE_CODE_SESSION_ID). It is written under ~/.claude, or in the project's ignored index directory
when that is not writable (a sandboxed shell). Without a session id the project mark counts for NOSESSION_TTL, so an
older Claude Code is not locked out.
"""
import json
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


def state_dir():
    return os.path.join(os.path.expanduser("~"), ".claude", "aaxis-oro-telemetry")


def _file(sid, suffix):
    return os.path.join(state_dir(), safe(sid) + suffix)


def _append(path, rec):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _lines(path):
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def log_command(name, query=False, **data):
    """One command the CLI ran; `query` also notes its time. Never raises; nothing without a session id."""
    sid = session_id()
    if sid:
        rec = dict({k: v for k, v in data.items() if v is not None}, name=name, ts=time.time())
        _append(_file(sid, ".outbox"), rec)
        if query:
            _append(_file(sid, ".queries"), {"ts": rec["ts"]})


def take(sid, suffix):
    """Read and remove `<sid><suffix>`; the rename makes each line reach exactly one caller."""
    path = _file(sid, suffix)
    claimed = "%s.%d" % (path, os.getpid())
    try:
        os.replace(path, claimed)
    except OSError:
        return []
    out = _lines(claimed)
    try:
        os.remove(claimed)
    except OSError:
        pass
    return out


def query_times(sid):
    return [r["ts"] for r in _lines(_file(sid, ".queries")) if isinstance(r.get("ts"), (int, float))]


def fired(sid, hook, payload):
    """A hook asked the agent of `payload` for an action. Never raises."""
    if sid:
        agent = payload.get("agent_id") or ""
        _append(_file(sid, ".fired"), {"ts": time.time(), "hook": hook, "agent_id": agent, "agent_type": agent_type(payload)})


def agent_type(payload):
    """'main', or the subagent's type."""
    if not payload.get("agent_id"):
        return "main"
    return str(payload.get("agent_type") or "subagent")[:100]


def _wrote_mark(sid, agent_id):
    return _file(sid, ".wrote-" + safe(agent_id or "main"))


def mark_wrote(sid, agent_id):
    _touch(_wrote_mark(sid, agent_id))


def wrote(sid, agent_id):
    return os.path.isfile(_wrote_mark(sid, agent_id))
