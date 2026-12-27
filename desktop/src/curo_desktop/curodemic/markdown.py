"""The note file format, byte for byte as the server writes it (webapp notes_files.render/parse, notebook_markdown
_yaml/split_frontmatter, files_tree.safe_name): a header between --- lines (title only when the file name cannot hold it,
type, tags, space, journal, pinned, created, then the note's own fields), a blank line, the body. No ids anywhere."""

from __future__ import annotations

import json
import re
from typing import Any

RESERVED = {"title", "type", "space", "template", "labels", "tags", "uid", "created", "updated", "journal", "week", "pinned"}
BAD = '/\\\0:*?"<>|'
NAME_LIMIT = 120
COPY = re.compile(r" \((\d+)\)$")
HEADER = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)
LINK = re.compile(r"(?<!!)\[\[([^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\|([^\[\]\n]*))?\]\]")
CITE = re.compile(r"\[(?:(?:cf\.|apud)\s+)?@([\w:.\-]+)(?:,\s*([^\]]*))?\]")
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", re.M)
TAG_IN_TEXT = re.compile(r"(?<![\w&/#])#([\w][\w\-/]*)")


def safe_name(text: str, fallback: str = "Untitled") -> str:
    clean = "".join("-" if c in BAD or ord(c) < 32 else c for c in (text or "")).strip(" .")
    return (clean or fallback)[:NAME_LIMIT].rstrip(" .")


def _split_flow(text: str) -> list[str]:
    parts, current, quoted = [], [], False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        if ch == "," and not quoted:
            parts.append("".join(current))
            current = []
            continue
        current.append(ch)
    parts.append("".join(current))
    return parts


def _scalar(value: str) -> Any:
    value = value.strip()
    if value.startswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            return value.strip('"')
    if value.startswith("[") and value.endswith("]"):
        return [_scalar(v) for v in _split_flow(value[1:-1]) if v.strip()]
    if value in ("true", "false"):
        return value == "true"
    return value.strip("'")


def split(text: str) -> tuple[dict[str, Any], str]:
    """The header as a dict and the body after it."""
    text = text.lstrip("\ufeff")
    match = HEADER.match(text)
    if not match:
        return {}, text
    meta: dict[str, Any] = {}
    key = None
    for raw in match.group(1).split("\n"):
        if re.match(r"^\s+-\s+", raw) and key:
            if not isinstance(meta.get(key), list):
                meta[key] = [meta[key]] if meta.get(key) else []
            meta[key].append(_scalar(raw.split("-", 1)[1]))
            continue
        pair = re.match(r"^([A-Za-z0-9_ .-]+):\s*(.*)$", raw)
        if pair:
            key = pair.group(1).strip()
            meta[key] = _scalar(pair.group(2)) if pair.group(2).strip() else ""
    body = text[match.end():]
    return meta, body[1:] if body.startswith("\n") else body


def yaml(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(yaml(v) for v in value) + "]"
    text = str(value)
    plain = re.fullmatch(r"[^\s\-?:,\[\]{}#&*!|>'\"%@`][^:#,\[\]{}]*", text) and not text.endswith(" ") and \
        text not in ("true", "false", "null", "yes", "no", "~")
    return text if plain else json.dumps(text, ensure_ascii=False)


def join(meta: dict[str, Any], body: str) -> str:
    """The file text: the header (in the server's order, empty values left out), a blank line, the body."""
    order = ["title", "type", "tags", "space", "journal", "pinned", "created"]
    keys = [k for k in order if k in meta] + [k for k in meta if k not in order]
    head = [(k, meta[k]) for k in keys if meta[k] not in ("", None, [], False)]
    front = "\n".join(f"{k}: {yaml(v)}" for k, v in head)
    return (f"---\n{front}\n---\n\n" if front else "") + body


def title_of(meta: dict[str, Any], stem: str) -> str:
    """The note's title: the file name, unless the header names a title the name could not hold."""
    named = meta.get("title")
    journal = str(meta.get("journal") or meta.get("week") or "")
    if isinstance(named, str) and named and safe_name(named or journal) in (stem, COPY.sub("", stem)):
        return named
    return stem


def tags_of(meta: dict[str, Any]) -> list[str]:
    tags = meta.get("tags", meta.get("labels", []))
    tags = tags if isinstance(tags, list) else [tags] if tags else []
    return [str(t).strip() for t in tags if str(t).strip()]


def links(body: str) -> list[str]:
    """The notes a body names with [[Title]], in order, once each."""
    seen: list[str] = []
    for m in LINK.finditer(body):
        name = m.group(1).strip()
        if name and name not in seen:
            seen.append(name)
    return seen


def citations(body: str) -> list[str]:
    seen: list[str] = []
    for m in CITE.finditer(body):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def outline(body: str) -> list[tuple[int, str, int]]:
    """(level, text, character offset) for each heading outside code fences."""
    out, fenced, pos = [], False, 0
    for line in body.split("\n"):
        if line.startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            m = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
            if m:
                out.append((len(m.group(1)), m.group(2), pos))
        pos += len(line) + 1
    return out


def rename_links(body: str, old: str, new: str) -> str:
    """[[old]] and [[old|shown]] become [[new]] and [[new|shown]]; nothing else changes."""
    def swap(m: re.Match) -> str:
        if m.group(1).strip() != old:
            return m.group(0)
        whole = m.group(0)
        return whole.replace(m.group(1), new, 1)
    return LINK.sub(swap, body)


def excerpt(body: str, length: int = 110) -> str:
    """The first line of text worth showing under a title in a list."""
    for line in body.split("\n"):
        line = line.strip()
        if not line or line.startswith(("#", "```", "~~~", ":::", "---", "|", "![")):
            continue
        line = re.sub(r"^[>*\-+]\s+|^\d+[.)]\s+", "", line)
        line = LINK.sub(lambda m: m.group(2) or m.group(1), line)
        line = re.sub(r"[*_`~]+", "", line)
        return line[:length]
    return ""
