#!/usr/bin/env python3
"""skill-router: UserPromptSubmit hook that recommends skills by keyword.

Why this exists
---------------
The global CLAUDE.md asks Claude to check the skill list before every task and
to follow a fixed intent -> skill mapping. That instruction is advisory: the
model decides on its own whether a skill applies, and it can miss one (for
example it did not connect "analyze this source code" with the
code-modernization:modernize-* skills). A hook is executed by the Claude Code
harness itself, so whatever it prints is injected on *every* prompt. This
script turns the CLAUDE.md mapping table into deterministic keyword rules and
injects the matching skill names as additional context.

Contract with Claude Code
-------------------------
* Input : one JSON object on stdin. The field used here is "prompt" (the text
          the user just submitted).
* Output: when at least one rule matches, a JSON object on stdout with
          hookSpecificOutput.additionalContext set to a short Korean note that
          lists the recommended skills. When nothing matches, nothing is
          printed so the context is not polluted.
* Exit  : always 0. A hook must never block or break a prompt, so every error
          is swallowed (the prompt simply goes through without a hint).

Opt-out
-------
Set the environment variable CLAUDE_SKILL_ROUTER=0 to disable the hook without
editing settings.json.

Installation
------------
`ccsync.py install` (run by install.sh and by the SessionStart sync hook)
registers this file as a UserPromptSubmit hook in ~/.claude/settings.json.
Keep the RULES table below in sync with the mapping table in CLAUDE.md.
"""

from __future__ import annotations

import json
import os
import re
import sys

# ---------------------------------------------------------------------------
# Rule table
# ---------------------------------------------------------------------------
# Each rule is (label, patterns, skills):
#   label    - short Korean description of the detected intent (shown to Claude)
#   patterns - regular expressions matched case-insensitively against the
#              prompt; ANY match triggers the rule. Plain words are written as
#              regexes so that file-extension style patterns (\.c\b) can live
#              in the same list.
#   skills   - skill names to recommend, in priority order. Names must match
#              the skill listing exactly (plugin skills use "plugin:skill").
RULES: list[tuple[str, list[str], list[str]]] = [
    (
        "소스코드 분석·구조 파악",
        [r"분석", r"구조\s*파악", r"코드\s*베이스", r"소스\s*코드", r"동작\s*원리",
         r"analy[sz]", r"codebase", r"code\s*base", r"walk\s*me\s*through",
         r"how\s+does\s+.*\s+work"],
        ["code-modernization:modernize-map", "code-modernization:modernize-assess",
         "design-doc-mermaid", "dispatching-parallel-agents"],
    ),
    (
        "요구사항 추적·업무 규칙 추출",
        [r"요구\s*사항", r"추적성", r"업무\s*규칙", r"비즈니스\s*규칙",
         r"requirement", r"traceab", r"business\s*rule", r"\bs(?:w)?rs\b"],
        ["code-modernization:modernize-extract-rules"],
    ),
    (
        "코드 리뷰",
        [r"리뷰", r"검토", r"\breview", r"pull\s*request", r"\bpr\b", r"\bdiff\b"],
        ["code-review", "requesting-code-review"],
    ),
    (
        "C/C++·임베디드 코드",
        [r"c\+\+", r"\bcpp\b", r"\.(?:c|h|cc|cpp|hpp)\b", r"임베디드", r"펌웨어",
         r"firmware", r"embedded", r"misra", r"\bmcu\b", r"rtos"],
        ["cpp-coding-standards", "cpp-pro"],
    ),
    (
        "버그·이상 동작 분석",
        [r"버그", r"오류", r"에러", r"디버그", r"디버깅", r"안\s*돼", r"안\s*됨",
         r"실패", r"크래시", r"죽어", r"느려", r"\bbug", r"\berror", r"debug",
         r"crash", r"\bfail", r"broken", r"regression", r"\bslow"],
        ["diagnosing-bugs", "systematic-debugging"],
    ),
    (
        "보안 점검",
        [r"보안", r"취약", r"security", r"vulnerab", r"\bcve\b", r"owasp",
         r"injection"],
        ["claude-security:claude-security"],
    ),
    (
        "신규 기능·구현",
        [r"구현", r"기능\s*추가", r"개발해", r"implement", r"add\s+(?:a\s+)?feature",
         r"new\s+feature"],
        ["brainstorming", "test-driven-development", "writing-plans"],
    ),
    (
        "아키텍처·설계·리팩터링",
        [r"아키텍처", r"설계", r"리팩[터토]링?", r"architecture", r"refactor",
         r"\bdesign\b"],
        ["codebase-design", "brainstorming"],
    ),
    (
        "다이어그램",
        [r"다이어그램", r"시퀀스", r"흐름도", r"플로우\s*차트", r"상태\s*도",
         r"mermaid", r"diagram", r"flowchart"],
        ["design-doc-mermaid"],
    ),
    (
        "Python 최적화·테스트",
        [r"python", r"파이썬", r"\.py\b", r"pytest"],
        ["python-performance-optimization", "python-testing-patterns",
         "python-design-patterns"],
    ),
    (
        "Git·브랜치 관리",
        [r"브랜치", r"워크\s*트리", r"머지", r"\bbranch", r"worktree", r"\bmerge"],
        ["using-git-worktrees", "finishing-a-development-branch"],
    ),
    (
        "작업 완료·커밋 전 검증",
        [r"커밋", r"푸시", r"배포", r"완료\s*보고", r"\bcommit", r"\bpush",
         r"\bdeploy", r"\bship\b"],
        ["verification-before-completion"],
    ),
    (
        "프롬프트 작성·튜닝",
        [r"프롬프트\s*(?:작성|개선|튜닝|만들)", r"(?:write|improve|tune)\s+(?:a\s+)?prompt"],
        ["prompt-master"],
    ),
    (
        "새 스킬 작성",
        [r"스킬\s*(?:을|를)?\s*(?:만들|작성|생성)", r"새\s*스킬",
         r"(?:create|write|build)\s+(?:a\s+)?skill"],
        ["skill-creator", "writing-skills"],
    ),
    (
        "Claude Code 설정·hook",
        [r"\bhooks?\b", r"훅", r"settings\.json", r"권한\s*허용", r"permission"],
        ["update-config"],
    ),
    (
        "메모리·교훈 기록",
        [r"기억\s*해", r"교훈", r"\bremember\b"],
        ["remember"],
    ),
]

# Upper bound on how many intents are reported for one prompt. A long prompt
# can hit many rules; listing all of them would dilute the hint, so only the
# first N rules (table order = priority order) are kept.
MAX_RULES = 5

# Prompts longer than this are only scanned up to this many characters. Huge
# pastes (logs, whole files) would otherwise trigger nearly every rule.
MAX_SCAN_CHARS = 2000


def read_prompt() -> str:
    """Return the submitted prompt text, or "" when stdin is missing/invalid.

    stdin is read as raw bytes and decoded as UTF-8 explicitly: on Windows the
    default console code page is not UTF-8, and Korean prompts would otherwise
    be garbled before matching.
    """
    raw = sys.stdin.buffer.read()
    if not raw:
        return ""
    data = json.loads(raw.decode("utf-8", errors="replace"))
    prompt = data.get("prompt") if isinstance(data, dict) else None
    return prompt if isinstance(prompt, str) else ""


def match_rules(prompt: str) -> list[tuple[str, list[str]]]:
    """Return (label, skills) for every rule whose patterns hit the prompt."""
    text = prompt[:MAX_SCAN_CHARS]
    hits: list[tuple[str, list[str]]] = []
    for label, patterns, skills in RULES:
        if any(re.search(p, text, re.IGNORECASE) for p in patterns):
            hits.append((label, skills))
        if len(hits) >= MAX_RULES:
            break
    return hits


def build_context(hits: list[tuple[str, list[str]]]) -> str:
    """Format the hint that is injected into Claude's context (Korean)."""
    lines = ["[skill-router] 프롬프트 키워드로 감지한 작업 의도와 추천 스킬:"]
    for label, skills in hits:
        lines.append(f"- {label}: " + ", ".join(f"`{s}`" for s in skills))
    lines.append(
        "작업을 시작하기 전에 위 스킬이 실제로 맞는지 판단해, 맞으면 Skill 도구로 불러와 "
        "그 절차를 따르고 응답 첫머리에 적용 스킬을 알린다. 키워드 매칭이라 오탐이 있을 수 "
        "있으니, 쓰지 않은 추천 스킬은 그 이유를 응답에 한 줄로 밝힌다. 사용자의 명시적 "
        "지시가 이 추천보다 우선한다.")
    return "\n".join(lines)


def main() -> int:
    # Global opt-out switch (see module docstring).
    if os.environ.get("CLAUDE_SKILL_ROUTER") == "0":
        return 0
    prompt = read_prompt().strip()
    # An explicit slash command already names the skill/command to run, so a
    # keyword hint would only add noise.
    if not prompt or prompt.startswith("/"):
        return 0
    hits = match_rules(prompt)
    if not hits:
        return 0
    out = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": build_context(hits),
        }
    }
    # ensure_ascii=True keeps stdout pure ASCII (Korean is \u-escaped), which
    # avoids any console-encoding problem on Windows; Claude Code decodes the
    # JSON escapes back to Korean.
    sys.stdout.write(json.dumps(out, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - a hook must never break the prompt
        sys.exit(0)
