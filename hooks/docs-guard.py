#!/usr/bin/env python3
"""docs-guard: keeps session work products (plans, reviews, ...) in one folder.

Why this exists
---------------
The global CLAUDE.md asks that Markdown files produced *by the work itself*
(implementation plans, design specs, review results, analysis reports, notes)
live in a single per-project folder, AI_DOCS_DIR (default "ai-docs"), instead
of being scattered over the repository (skills default to places such as
docs/superpowers/plans/). CLAUDE.md rules are advisory, so this hook enforces
the two mechanical parts of the rule:

1. SessionStart  - creates <project root>/ai-docs/ and its category folders
                   and tells the model the exact path to use.
2. PostToolUse   - after a Write that CREATED a new .md file inside the project
   (Write)         but outside ai-docs/, reminds the model to move it there,
                   unless the file is a rule/instruction file or ordinary
                   project documentation (see RULE_FILE_NAMES / EXEMPT_PARTS).

The same script serves both events; it dispatches on "hook_event_name".

Project root
------------
The git top-level of the session's working directory, or the working
directory itself when it is not inside a git repository. Nothing is created
when that root is the filesystem root, the user's home directory, or inside
~/.claude (configuration, not a project).

Contract with Claude Code
-------------------------
* Input : one JSON object on stdin ("hook_event_name", "cwd", and for
          PostToolUse "tool_name", "tool_input", "tool_response").
* Output: SessionStart -> {"hookSpecificOutput": {"hookEventName":
          "SessionStart", "additionalContext": ...}}.
          PostToolUse  -> {"decision": "block", "reason": ...} when a file is
          misplaced. For PostToolUse this does not undo the write; it hands
          the reason to the model as feedback. Nothing is printed otherwise.
* Exit  : always 0; any internal error lets the session/tool proceed.

Opt-out / settings
------------------
CLAUDE_DOCS_GUARD=0      disables the hook entirely.
CLAUDE_AI_DOCS_DIR=name  changes the folder name (default "ai-docs").

Installation
------------
`ccsync.py install` registers this file for SessionStart (startup|resume)
and for PostToolUse with the matcher "Write" in ~/.claude/settings.json.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

# Folder (relative to the project root) that holds every work-product doc.
AI_DOCS_DIR = os.environ.get("CLAUDE_AI_DOCS_DIR", "ai-docs").strip() or "ai-docs"

# Category sub-folders created up front, so the model never has to invent
# names. Keep this list identical to the table in CLAUDE.md.
CATEGORIES = ("plans", "specs", "reviews", "analysis", "reports", "notes")

# File names that are rules/instructions or standard project documents and
# therefore belong where they are, never in ai-docs/ (compared upper-case).
RULE_FILE_NAMES = {
    "CLAUDE.MD", "CLAUDE.LOCAL.MD", "AGENTS.MD", "GEMINI.MD", "SKILL.MD",
    "README.MD", "CHANGELOG.MD", "CONTRIBUTING.MD", "LICENSE.MD",
    "SECURITY.MD", "CODE_OF_CONDUCT.MD",
    # Progress / hand-over logs whose location a project's own instructions
    # fix (CLAUDE.md asks delegated work to be logged there).
    "PROGRESS.MD",
}

# Path components that mark rule/config trees (skills, commands, agents,
# hooks, CI templates). A new .md below any of these is never flagged.
# "_workspace" holds per-run scratch files written by the humanize-korean
# plugin (cwd-relative _workspace/<run_id>/*.md); they are tool output, not
# work-product documents, so they are not flagged either.
EXEMPT_PARTS = {".claude", ".claude-plugin", "skills", "commands", "agents",
                ".github", "node_modules", ".git", "_workspace"}


def project_root(cwd: str) -> Path | None:
    """Return the project root for `cwd`, or None when none should be used."""
    if not cwd:
        return None
    base = Path(cwd).resolve()
    if not base.is_dir():
        return None
    root = base
    try:
        # A short timeout: this runs at session start and must never hang it.
        r = subprocess.run(["git", "-C", str(base), "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            root = Path(r.stdout.strip()).resolve()
    except (OSError, subprocess.SubprocessError):
        pass  # No git, or git failed: fall back to the working directory.
    home = Path.home().resolve()
    claude_dir = home / ".claude"
    # Never scatter ai-docs/ into "/", the home directory or the config tree.
    if root == Path(root.anchor) or root == home:
        return None
    if root == claude_dir or claude_dir in root.parents:
        return None
    return root


def ensure_folders(root: Path) -> Path:
    """Create <root>/AI_DOCS_DIR and its category folders; return the folder.

    Only empty directories are created (no placeholder files), so a git
    working tree stays clean until a real document is written.
    """
    docs = root / AI_DOCS_DIR
    for cat in CATEGORIES:
        (docs / cat).mkdir(parents=True, exist_ok=True)
    return docs


def session_start_context(docs: Path) -> str:
    """Text injected into the model's context at session start."""
    cats = ", ".join(f"{c}/" for c in CATEGORIES)
    return (f"[docs-guard] 이 세션의 작업 산출물 문서 폴더: {docs}\n"
            f"계획·설계·리뷰·분석·보고·메모로 만드는 .md 파일은 모두 이 폴더의 하위 폴더({cats})에 "
            f"`YYYY-MM-DD-주제.md` 이름으로 저장하고 {AI_DOCS_DIR}/INDEX.md 목록을 갱신한다. "
            "스킬이 다른 기본 경로(예: docs/superpowers/plans/)를 제시해도 이 폴더를 우선한다. "
            "CLAUDE.md·SKILL.md·README.md 같은 규칙 파일과 프로젝트 자체 문서는 제외한다.")


def misplaced_reason(file_path: str, root: Path) -> str | None:
    """Return a feedback message if `file_path` looks like a misplaced work doc.

    A file is flagged only when ALL of these hold:
      * it is a .md file inside the project root,
      * it is not already inside <root>/AI_DOCS_DIR,
      * its name is not a rule/standard project file (RULE_FILE_NAMES),
      * no path component below the root is a rule/config tree (EXEMPT_PARTS).
    """
    if not file_path.lower().endswith(".md"):
        return None
    path = Path(file_path)
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    if root not in path.parents:
        return None  # Outside the project (scratchpad, /tmp, ~/.claude/plans ...).
    rel = path.relative_to(root)
    if rel.parts and rel.parts[0] == AI_DOCS_DIR:
        return None  # Already in the right place.
    if path.name.upper() in RULE_FILE_NAMES:
        return None
    if any(part in EXEMPT_PARTS for part in rel.parts[:-1]):
        return None
    return (f"[docs-guard] 새 md 파일 {rel} 이(가) 작업 산출물 폴더 {AI_DOCS_DIR}/ 밖에 만들어졌습니다. "
            "전역 지침에 따라, 계획·설계·리뷰·분석·보고·메모 같은 작업 결과물이면 "
            f"{AI_DOCS_DIR}/<plans|specs|reviews|analysis|reports|notes>/YYYY-MM-DD-주제.md 로 옮기고 "
            f"{AI_DOCS_DIR}/INDEX.md 를 갱신하세요. 사용자가 그 위치를 지정했거나, 프로젝트 자체 문서"
            "(매뉴얼, 사용자 가이드 등)라면 그대로 두고 넘어가세요.")


def handle(data: dict) -> dict | None:
    """Pure dispatcher used by main() and by tests: returns the JSON to print."""
    event = data.get("hook_event_name")
    root = project_root(str(data.get("cwd") or os.getcwd()))
    if root is None:
        return None
    if event == "SessionStart":
        docs = ensure_folders(root)
        return {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                       "additionalContext": session_start_context(docs)}}
    if event == "PostToolUse" and data.get("tool_name") == "Write":
        response = data.get("tool_response")
        # The Write tool reports "create" for new files and "update" for
        # overwrites; only creations are checked. When the field is missing,
        # the check still runs (better a spare reminder than a silent miss).
        if isinstance(response, dict) and response.get("type") == "update":
            return None
        file_path = (data.get("tool_input") or {}).get("file_path") or ""
        reason = misplaced_reason(str(file_path), root)
        if reason:
            return {"decision": "block", "reason": reason}
    return None


def main() -> int:
    if os.environ.get("CLAUDE_DOCS_GUARD") == "0":
        return 0
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
        out = handle(data) if isinstance(data, dict) else None
        if out:
            sys.stdout.write(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - a hook must never break the session.
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
