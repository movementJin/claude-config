#!/usr/bin/env python3
"""comment-guard: PostToolUse (Edit/Write) hook that flags Korean code comments.

Why this exists
---------------
The global CLAUDE.md requires every comment in code that Claude writes or
modifies to be in English. Like the other CLAUDE.md rules this is advisory,
and Korean comments slip in when the conversation itself is in Korean. This
hook runs after each Edit / Write / MultiEdit, extracts the *comments* of the
text that was just written and reports the ones that contain Hangul, so the
model fixes them right away.

What is checked
---------------
* Only the newly written text: Write -> "content", Edit -> "new_string",
  MultiEdit -> every "new_string". For an edit, comment lines that already
  appear in the replaced text ("old_string") are ignored, so editing near an
  existing legacy Korean comment does not raise a false alarm.
* Only comments, never string literals: Korean UI text in a string is fine.
  A small per-language scanner skips string literals before looking for
  comment starts.
* Only source files, chosen by extension (see LANGS). Markdown, text, JSON,
  resource files and so on are never checked.

Contract with Claude Code
-------------------------
* Input : one JSON object on stdin with "tool_name" and "tool_input".
* Output: when Korean comments are found, {"decision": "block", "reason": ...}.
          For PostToolUse this does not undo the edit; it hands the reason to
          the model as feedback so it rewrites those comments in English.
          Nothing is printed otherwise.
* Exit  : always 0; any internal error lets the tool result through unchanged.

Opt-out
-------
Set the environment variable CLAUDE_COMMENT_GUARD=0 to disable the hook.

Installation
------------
`ccsync.py install` registers this file as a PostToolUse hook with the
matcher "Edit|Write|MultiEdit" in ~/.claude/settings.json.
"""

from __future__ import annotations

import json
import os
import re
import sys

# Hangul syllables, Hangul jamo and compatibility jamo.
HANGUL_RE = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")

# Comment syntax per language family:
#   line   - tokens that start a comment running to the end of the line
#   block  - (open, close) pairs of block comments
#   quotes - string delimiters whose contents must be skipped
C_LIKE = {"line": ["//"], "block": [("/*", "*/")], "quotes": ['"', "'", "`"]}
HASH = {"line": ["#"], "block": [], "quotes": ['"', "'"]}
PYTHON = {"line": ["#"], "block": [], "quotes": ['"', "'"], "docstring": True}
POWERSHELL = {"line": ["#"], "block": [("<#", "#>")], "quotes": ['"', "'"]}
DASHDASH = {"line": ["--"], "block": [("/*", "*/")], "quotes": ['"', "'"]}
LUA = {"line": ["--"], "block": [("--[[", "]]")], "quotes": ['"', "'"]}
XML = {"line": [], "block": [("<!--", "-->")], "quotes": []}
BATCH = {"line": ["::", "REM ", "rem "], "block": [], "quotes": []}
ASM = {"line": [";", "//", "#"], "block": [("/*", "*/")], "quotes": ['"', "'"]}

LANGS = {
    # C family and friends
    ".c": C_LIKE, ".h": C_LIKE, ".cc": C_LIKE, ".cpp": C_LIKE, ".cxx": C_LIKE,
    ".hpp": C_LIKE, ".hh": C_LIKE, ".hxx": C_LIKE, ".inl": C_LIKE,
    ".cs": C_LIKE, ".java": C_LIKE, ".kt": C_LIKE, ".kts": C_LIKE,
    ".scala": C_LIKE, ".swift": C_LIKE, ".go": C_LIKE, ".rs": C_LIKE,
    ".js": C_LIKE, ".jsx": C_LIKE, ".mjs": C_LIKE, ".cjs": C_LIKE,
    ".ts": C_LIKE, ".tsx": C_LIKE, ".dart": C_LIKE, ".php": C_LIKE,
    ".css": C_LIKE, ".scss": C_LIKE, ".less": C_LIKE, ".proto": C_LIKE,
    ".groovy": C_LIKE, ".gradle": C_LIKE,
    # Hash comments
    ".py": PYTHON, ".pyw": PYTHON, ".sh": HASH, ".bash": HASH, ".zsh": HASH,
    ".rb": HASH, ".pl": HASH, ".pm": HASH, ".r": HASH, ".yaml": HASH,
    ".yml": HASH, ".toml": HASH, ".cmake": HASH, ".mk": HASH,
    ".ps1": POWERSHELL, ".psm1": POWERSHELL,
    # Others
    ".sql": DASHDASH, ".lua": LUA, ".bat": BATCH, ".cmd": BATCH,
    ".s": ASM, ".asm": ASM,
    ".xaml": XML, ".xml": XML, ".csproj": XML, ".props": XML, ".targets": XML,
    ".html": XML, ".htm": XML, ".vue": XML,
}
# Files recognised by their whole name rather than an extension.
NAMES = {"makefile": HASH, "cmakelists.txt": HASH, "dockerfile": HASH}

# At most this many offending comments are quoted back to the model.
MAX_REPORTED = 5


def read_input() -> dict:
    """Return the hook input object, or {} when stdin is missing/invalid.

    stdin is decoded as UTF-8 explicitly because the Windows default for
    sys.stdin is the ANSI code page, which would corrupt Korean text.
    """
    raw = sys.stdin.buffer.read()
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8", errors="replace"))
    return data if isinstance(data, dict) else {}


def language_for(path: str):
    """Return the comment syntax for a file path, or None to skip the file."""
    base = os.path.basename(path).lower()
    if base in NAMES:
        return NAMES[base]
    return LANGS.get(os.path.splitext(base)[1])


def extract_comments(text: str, lang: dict) -> list[str]:
    """Return the comment texts in `text`, skipping string literals.

    A deliberately small scanner: it walks the text once, and at each position
    either enters a string (skipping to the matching unescaped delimiter),
    enters a block comment (collecting up to the closing token) or a line
    comment (collecting to the end of the line). It does not need to be a full
    parser: a rare misread only costs one wrong report, never a blocked edit.
    """
    comments: list[str] = []
    line_tokens = lang.get("line", [])
    blocks = lang.get("block", [])
    quotes = lang.get("quotes", [])
    i, n = 0, len(text)
    at_line_start = True  # only whitespace seen since the last newline
    while i < n:
        ch = text[i]
        # Python docstrings: a triple-quoted string that opens a line is
        # documentation, so its text counts as a comment.
        if lang.get("docstring") and at_line_start and text.startswith(('"""', "'''"), i):
            delim = text[i:i + 3]
            end = text.find(delim, i + 3)
            end = n if end < 0 else end
            comments.append(text[i + 3:end])
            i = end + 3
            at_line_start = False
            continue
        # Block comments.
        opened = next((b for b in blocks if text.startswith(b[0], i)), None)
        if opened:
            end = text.find(opened[1], i + len(opened[0]))
            end = n if end < 0 else end
            comments.append(text[i + len(opened[0]):end])
            i = end + len(opened[1])
            at_line_start = False
            continue
        # Line comments. Word-like tokens (batch "REM ") only count at the
        # start of a line, so "REM" inside a command is not a comment; symbol
        # tokens ("//", "#", "--", ";", "::") count anywhere outside a string.
        tok = next((t for t in line_tokens if text.startswith(t, i)
                    and (at_line_start or not t.strip().isalpha())), None)
        if tok:
            end = text.find("\n", i)
            end = n if end < 0 else end
            comments.append(text[i + len(tok):end])
            i = end
            continue
        # String literals: skip to the closing quote, honouring backslash
        # escapes; a newline also ends a single/double-quoted string so that
        # an unbalanced apostrophe in prose cannot swallow the rest.
        if ch in quotes:
            if text.startswith(ch * 3, i):  # triple-quoted (Python, C# raw)
                end = text.find(ch * 3, i + 3)
                i = n if end < 0 else end + 3
                at_line_start = False
                continue
            j = i + 1
            while j < n and text[j] != ch:
                if text[j] == "\\":
                    j += 1
                elif text[j] == "\n" and ch != "`":
                    break
                j += 1
            i = j + 1
            at_line_start = False
            continue
        if ch == "\n":
            at_line_start = True
        elif not ch.isspace():
            at_line_start = False
        i += 1
    return comments


def written_pieces(tool: str, ti: dict) -> list[tuple[str, str]]:
    """Return (new_text, old_text) pairs for what the tool just wrote."""
    if tool == "Write":
        return [(str(ti.get("content") or ""), "")]
    if tool == "Edit":
        return [(str(ti.get("new_string") or ""), str(ti.get("old_string") or ""))]
    if tool == "MultiEdit":
        return [(str(e.get("new_string") or ""), str(e.get("old_string") or ""))
                for e in (ti.get("edits") or []) if isinstance(e, dict)]
    return []


def find_korean_comments(path: str, pieces: list[tuple[str, str]]) -> list[str]:
    """Return the new comment lines that contain Hangul."""
    lang = language_for(path)
    if not lang:
        return []
    found: list[str] = []
    for new, old in pieces:
        # Comment lines that were already in the replaced text are legacy
        # content the edit merely kept; only genuinely new lines count.
        old_lines = {ln.strip() for c in extract_comments(old, lang)
                     for ln in c.splitlines() if ln.strip()} if old else set()
        for comment in extract_comments(new, lang):
            for ln in comment.splitlines():
                s = ln.strip()
                if s and HANGUL_RE.search(s) and s not in old_lines:
                    found.append(s)
    return found


def main() -> int:
    """Hook entry point; always returns 0 (see module docstring)."""
    if os.environ.get("CLAUDE_COMMENT_GUARD") == "0":
        return 0
    try:
        data = read_input()
        ti = data.get("tool_input") or {}
        path = str(ti.get("file_path") or "")
        if not path:
            return 0
        found = find_korean_comments(path, written_pieces(str(data.get("tool_name") or ""), ti))
    except Exception:  # noqa: BLE001 - a guard must never break the session
        return 0
    if found:
        quoted = "\n".join(f"  - {s[:120]}" for s in found[:MAX_REPORTED])
        more = f"\n  (외 {len(found) - MAX_REPORTED}건)" if len(found) > MAX_REPORTED else ""
        reason = (f"[comment-guard] {os.path.basename(path)}에 한글 주석 {len(found)}건이 "
                  "들어갔습니다. 전역 지침에 따라 코드 주석은 영문으로 작성해야 하므로, "
                  "다음 주석을 영문으로 고치세요(문자열 리터럴의 한글은 해당 없음):\n"
                  + quoted + more)
        # ensure_ascii=True: pure-ASCII stdout avoids Windows console encoding
        # issues; Claude Code decodes the escapes back to Korean.
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason},
                                    ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
