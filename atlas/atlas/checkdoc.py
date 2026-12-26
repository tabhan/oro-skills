"""`atlas check-doc <file>`: a design or plan names the records that bind it, and what it cites exists.

One line per fault: the `## Binding records` section, record IDs (must be listed by `atlas binds`) and cited `file:line`.
"""
import os
import re

from . import records

SECTION = re.compile(r"(?ms)^##[ \t]+Binding records[ \t]*$(.*?)(?=^#{1,2}[ \t]|\Z)")
COMMENT = re.compile(r"<!--.*?-->", re.S)
NONE_APPLIES = re.compile(r"(?i)\bread\s+\d+\s*,\s*none appl(?:y|ies)\b")
# Only unindented bullets and table rows name records; indented lines explain the entry above.
ENTRY = re.compile(r"^(?:[-*+]|\d+\.|\|)\s*(.*)$")
TABLE_RULE = re.compile(r"^\|[ \t:|-]*-[ \t:|-]*$")
FIRST_TOKEN = re.compile(r"^[*_`\[\s]*([A-Za-z0-9][\w./-]*)")
ID_SHAPE = re.compile(r"^(?:ADR-\d+|REVIEW-\d+|RULE-[\w-]+|[\w.-]+/BR-[\w.-]+)$")
ADR_MENTION = re.compile(r"\bADR-(\d{1,5})\b")
CITED = re.compile(r"(?<![\w./@-])(/?(?:[\w.@-]+/)+[\w.@-]+\.[A-Za-z0-9]+|[\w@-][\w.@-]*\.(?:php|ya?ml|js|ts|twig|md|xml|scss)):(\d+)\b")


def known(root):
    """{id: status} of every record the project has, business rules included."""
    return {r["id"]: r["status"] for r in records.every(root) + records.business_rules(root)}


def section_ids(section):
    """(cited IDs, has a "none applies" line) of the Binding records section."""
    ids, none = [], False
    lines = section.splitlines()
    for line, after in zip(lines, lines[1:] + [""]):
        if NONE_APPLIES.search(line):
            none = True
            continue
        if line[:1].isspace() or TABLE_RULE.match(line) or TABLE_RULE.match(after) and line.startswith("|"):
            continue  # a continuation, a table separator or the header row above it
        entry = ENTRY.match(line)
        token = FIRST_TOKEN.match(entry.group(1) if entry else line)
        ident = token.group(1).rstrip(".") if token else ""
        if ident and (entry or ID_SHAPE.match(ident)):
            ids.append(ident)
    return ids, none


def _lines_of(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return None


def faults(root, path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            text = COMMENT.sub("", fh.read())
    except OSError:
        return ["%s: unreadable" % path]
    found, have = [], known(root)
    section = SECTION.search(text)
    ids, none = section_ids(section.group(1)) if section else ([], False)
    if not section:
        found.append("missing section '## Binding records' (IDs from `atlas binds`, or 'read <N>, none applies')")
    elif not ids and not none:
        found.append("'## Binding records' names no record: list IDs, or 'read <N>, none applies'")
    mentioned = ["ADR-%04d" % int(n) for n in ADR_MENTION.findall(text)]
    ids = ["ADR-%04d" % int(i[4:]) if re.match(r"ADR-\d+$", i) else i for i in ids]
    for ident in dict.fromkeys(ids + mentioned):
        status = have.get(ident)
        if status is None:
            found.append("%s: no such record (see `atlas binds`)" % ident)
        elif status not in records.LISTED:
            found.append("%s: is %s; cite only records `atlas binds` lists" % (ident, status))
    for cited, line in dict.fromkeys(CITED.findall(text)):
        total = _lines_of(os.path.join(root, cited))
        if total is None:
            found.append("%s:%s: cited file does not exist" % (cited, line))
        elif int(line) > total:
            found.append("%s:%s: the file has only %d lines" % (cited, line, total))
    return found
