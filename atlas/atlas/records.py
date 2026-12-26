"""Binding records: what a design has to respect. Read from the project's own files at query time, never indexed.

ADRs (docs/adr, docs/adrs, doc/adr), project coding rules (CLAUDE_project.md, CLAUDE.md, .claude/rules/), decision
notes and the standing (`surface: always`) gotcha notes; anchored gotchas already show with their query hits and files. business rules (`BR-<n>` lines) of one module from its specs and bundle documents. The full
list, no ranking and no search.
"""
import glob
import os
import re

from . import notesindex
from .common import read_text

ADR_DIRS = ("docs/adr", "docs/adrs", "doc/adr", "docs/architecture/decisions")
ADR_FILE = re.compile(r"^(?:adr[-_]?)?(\d{1,5})[-_.].*\.md$", re.I)
STATUS_LINE = re.compile(r"(?im)^[ \t]*(?:[-*][ \t]*)?\**status\**[ \t]*:\**[ \t]*\**([A-Za-z]+)")
STATUS_SECTION = re.compile(r"(?im)^#{2,3}[ \t]*status[ \t]*$\s*\**([A-Za-z]+)")
# What `binds` lists and `check-doc` lets a document cite: decided records and open decisions.
LISTED = ("accepted", "standing", "open")
# The plugin's own process text, not the project's coding rules.
PROCESS_BLOCKS = ("process-rules", "plan-rules")
RULE_HEADING = re.compile(r"(?i)\b(?:rules?|conventions?)\b")
ITEM = re.compile(r"^(?:[-*]|(\d+)\.)[ \t]+(.*)$")
BR_LINE = re.compile(r"^[ \t]*(?:[-*|#]+[ \t]*)?\**(BR-[A-Za-z0-9.-]*\d+)\**[ \t]*[:|.\u2014-]*[ \t]*(.*)$")
SPEC_DIRS = ("docs/specs", "docs/sdlc/specs")
LINE_MAX = 160
SLUG_MAX = 40
NONE_LINE = "no binding records in this project (ADRs, standing rules, open decisions)"


def one_line(text):
    """One table-safe line: markup-light, first sentence when long."""
    flat = re.sub(r"\s+", " ", re.sub(r"[*`]", "", str(text))).replace("|", "/").strip()
    if len(flat) > LINE_MAX:
        sentence = re.match(r"^(.{20,%d}?[.;])\s" % LINE_MAX, flat)
        flat = sentence.group(1) if sentence else flat[:LINE_MAX - 3].rstrip() + "..."
    return flat


def slug(text):
    """An ID part: word characters, dots and dashes only, so it is one token wherever it is cited."""
    return re.sub(r"[^\w.-]+", "-", str(text)).strip("-.")


def rule_id(text, seen):
    """`RULE-<slug of the rule's first words>`: adding or moving a rule leaves the others alone. `-2`, ... on a clash."""
    base = "RULE-" + (slug(re.sub(r"[*`]", "", text).lower().replace(".", " "))[:SLUG_MAX].rstrip("-") or "rule")
    ident, n = base, 1
    while ident in seen:
        n += 1
        ident = "%s-%d" % (base, n)
    seen.add(ident)
    return ident


def record(ident, status, decision, path):
    return {"id": ident, "status": status, "decision": one_line(decision), "path": path}


def _adr_status(text):
    m = STATUS_LINE.search(text) or STATUS_SECTION.search(text)
    return m.group(1).lower() if m else "accepted"


def _adr_decision(text, fallback):
    section = re.search(r"(?im)^##[ \t]*decision[ \t]*$(.*?)(?=^##[ \t]|\Z)", text, re.S)
    body = next((l.strip().lstrip("-* ") for l in section.group(1).splitlines() if l.strip() and not l.startswith("#")), "") if section else ""
    title = re.search(r"(?m)^#[ \t]+(.+)$", text)
    title = re.sub(r"(?i)^adr[-_ ]?\d+\s*[:.\u2014-]*\s*", "", title.group(1)) if title else fallback
    return "%s: %s" % (title, body) if body else title


def adrs(root):
    out = []
    for folder in ADR_DIRS:
        for path in sorted(glob.glob(os.path.join(root, folder, "*.md"))):
            m = ADR_FILE.match(os.path.basename(path))
            if m:
                text = read_text(path)
                out.append(record("ADR-%04d" % int(m.group(1)), _adr_status(text), _adr_decision(text, os.path.basename(path)[:-3]),
                                  os.path.relpath(path, root)))
    return out


def _items(text):
    """(heading, block, number or None, text) of every list item or paragraph outside code fences and HTML comments."""
    heading, block, fence, cur = "", "", False, None
    for line in text.splitlines() + [""]:
        mark = re.match(r"^<!-- aaxis-oro:([\w-]+):(start|end) -->", line)
        item = ITEM.match(line)
        starts_new = mark or not line.strip() or line.startswith(("#", "```", "@", "<!--")) or item
        if cur and (starts_new or fence):
            yield tuple(cur)
            cur = None
        if line.startswith("```"):
            fence = not fence
        elif fence:
            continue
        elif mark:
            block = mark.group(1) if mark.group(2) == "start" else ""
        elif line.startswith("#"):
            heading = line.lstrip("#").strip()
        elif item:
            cur = [heading, block, item.group(1), item.group(2)]
        elif line.strip() and not line.startswith(("@", "<!--")):
            if cur:
                cur[3] += " " + line.strip()
            else:
                cur = [heading, block, None, line.strip()]


def rules(root):
    out, seen = [], set()
    for name in ("CLAUDE_project.md", "CLAUDE.md"):
        text = read_text(os.path.join(root, name))
        for heading, block, number, body in _items(text):
            listed = body and block not in PROCESS_BLOCKS and RULE_HEADING.search(heading) and (number or not body.endswith(":"))
            if not listed or (block == "review-rules" and not number):
                continue
            if block == "review-rules":
                out.append(record("REVIEW-%s" % number, "standing", body, name))
            else:
                out.append(record(rule_id(body, seen), "standing", body, name))
    folder = os.path.join(root, ".claude", "rules")
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.md"), recursive=True)):
        text = re.sub(r"\A---\n.*?\n---\n", "", read_text(path), flags=re.S)
        first = next((l.lstrip("# ").strip() for l in text.splitlines() if l.strip()), "")
        if first:
            name = os.path.relpath(path, folder)[:-3].replace(".", "-")
            out.append(record(rule_id(name, seen), "standing", first, os.path.relpath(path, root)))
    return out


def notes(root, version=None):
    out = []
    for note in notesindex.read_notes(root)[0]:
        standing = note["kind"] == "decision" or (note["kind"] == "gotcha" and note["declared"] == "always")
        if standing and notesindex.is_active(note, version):
            out.append(record(slug(note["id"]), note.get("status") or "accepted", note["title"],
                              os.path.join(notesindex.NOTES_DIR, note["id"] + ".md")))
    return out


def _module_files(root, module):
    """Spec and bundle documents whose path names the module (bundle name, with or without `Bundle`)."""
    needle = re.sub(r"(?i)bundle$", "", module).lower().replace("-", "").replace("_", "")
    found = []
    for folder in SPEC_DIRS:
        found += glob.glob(os.path.join(root, folder, "**", "*.md"), recursive=True)
    found += glob.glob(os.path.join(root, "src", "**", "*.md"), recursive=True)
    return sorted(p for p in set(found) if needle in os.path.relpath(p, root).lower().replace("-", "").replace("_", ""))


def business_rules(root, module=None):
    """`BR-<n>` lines of one module's documents; every document's when `module` is None. ID: `<file stem>/BR-<n>`."""
    out, seen = [], set()
    for path in _module_files(root, module or ""):
        rel = os.path.relpath(path, root)
        stem = os.path.basename(path)[:-3]
        stem = os.path.basename(os.path.dirname(path)) if stem.lower() in ("readme", "spec", "index") else stem
        for n, line in enumerate(read_text(path).splitlines(), 1):
            m = BR_LINE.match(line)
            ident = m and "%s/%s" % (slug(stem), m.group(1).rstrip("."))
            if ident and ident not in seen and m.group(2).strip():
                seen.add(ident)
                out.append(record(ident, "accepted", m.group(2).strip(" |"), "%s:%d" % (rel, n)))
    return out


def every(root, version=None):
    """All records whatever their status (check-doc needs the superseded ones to say so)."""
    return adrs(root) + rules(root) + notes(root, version)


def binds(root, module=None, version=None):
    found = [r for r in every(root, version) if r["status"] in LISTED]
    return found + (business_rules(root, module) if module else [])


def format_line(rec):
    return "%(id)s | %(status)s | %(decision)s | %(path)s" % rec
