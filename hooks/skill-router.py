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
Keep the RULES table below in sync with the mapping table in CLAUDE.md;
`python3 check-skill-routes.py` (repo root) verifies that both name the same
skills and that every named skill is actually installed on this machine.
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
        # Reading or producing office/PDF files (specs such as SRS/SwRS are
        # often delivered as PDF or Word files).
        "문서 파일 읽기·작성 (PDF/Word/Excel/PowerPoint)",
        [r"\bpdf\b", r"\.docx?\b", r"\bword\s*(?:file|document|doc)", r"워드",
         r"엑셀", r"\bexcel\b", r"\.xlsx?\b", r"\.csv\b", r"스프레드\s*시트",
         r"spreadsheet", r"파워\s*포인트", r"\bpptx?\b", r"슬라이드", r"사양서"],
        # pdf-viewer:view-pdf covers interactive PDF work (annotate, fill
        # forms, sign); the anthropic-skills ones cover reading/generating.
        ["anthropic-skills:pdf", "anthropic-skills:docx", "anthropic-skills:xlsx",
         "anthropic-skills:pptx", "pdf-viewer:view-pdf"],
    ),
    (
        "기술 문서 작성",
        [r"문서화", r"문서\s*(?:를|을)?\s*(?:작성|만들|정리)", r"readme", r"매뉴얼",
         r"가이드\s*(?:작성|문서)", r"runbook", r"document\s+(?:this|the)",
         r"write\s+(?:the\s+)?docs"],
        ["engineering:documentation"],
    ),
    (
        # Receiving feedback must be checked before the generic review rule,
        # because prompts such as "리뷰 의견 반영해줘" also contain "리뷰".
        "리뷰 피드백 대응",
        [r"리뷰\s*(?:의견|코멘트|지적|피드백)", r"피드백\s*(?:을|를)?\s*반영",
         r"지적\s*사항", r"review\s+(?:comments?|feedback)", r"address\s+(?:the\s+)?feedback"],
        ["receiving-code-review"],
    ),
    (
        "코드 리뷰",
        [r"리뷰", r"검토", r"\breview", r"pull\s*request", r"\bpr\b", r"\bdiff\b"],
        # code-review:code-review (plugin) reviews a GitHub pull request;
        # the personal code-review skill reviews local changes since a point.
        ["code-review", "requesting-code-review", "code-review:code-review"],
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
         r"injection", r"공격\s*표면", r"attack\s*surface", r"하드닝", r"harden"],
        ["claude-security:claude-security", "claude-security:attack-surface-analysis",
         "security-review", "code-modernization:modernize-harden"],
    ),
    (
        "코드 품질·기술 부채·단순화",
        [r"기술\s*부채", r"코드\s*품질", r"단순화", r"간결하게", r"중복\s*제거",
         r"정리\s*해", r"tech(?:nical)?\s*debt", r"code\s*quality", r"simplif",
         r"clean\s*up", r"code\s*health"],
        ["engineering:tech-debt", "simplify", "karpathy-guidelines"],
    ),
    (
        "테스트 전략·테스트 작성",
        [r"테스트\s*(?:전략|계획|케이스|코드|작성)", r"단위\s*테스트", r"커버리지",
         r"test\s*(?:strategy|plan|cases?)", r"unit\s*tests?", r"coverage"],
        ["engineering:testing-strategy", "test-driven-development"],
    ),
    (
        "신규 기능·구현",
        [r"구현", r"기능\s*추가", r"개발해", r"implement", r"add\s+(?:a\s+)?feature",
         r"new\s+feature"],
        ["brainstorming", "test-driven-development", "writing-plans"],
    ),
    (
        "작성된 계획 실행",
        [r"계획\s*(?:대로|을\s*실행|실행)", r"플랜\s*(?:대로|실행)", r"단계별로\s*진행",
         r"execute\s+(?:the\s+)?plan", r"implementation\s+plan"],
        ["executing-plans", "subagent-driven-development"],
    ),
    (
        "아키텍처·설계·리팩터링",
        [r"아키텍처", r"설계", r"리팩[터토]링?", r"architecture", r"refactor",
         r"\bdesign\b", r"\badr\b", r"시스템\s*설계", r"system\s*design"],
        ["codebase-design", "brainstorming", "engineering:architecture",
         "engineering:system-design"],
    ),
    (
        "버전 업그레이드·마이그레이션",
        [r"업그레이드", r"마이그레이션", r"버전\s*(?:을|를)?\s*올", r"upgrade",
         r"migrat"],
        ["code-modernization:modernize-uplift"],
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
        "커밋·PR 작성",
        [r"커밋", r"\bcommit", r"pr\s*(?:을|를)?\s*(?:만들|생성|올려|열어)",
         r"(?:open|create)\s+(?:a\s+)?(?:pr|pull\s*request)"],
        ["commit-commands:commit", "commit-commands:commit-push-pr"],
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
        "Claude API·MCP·플러그인·Agent SDK 개발",
        [r"claude\s*api", r"anthropic\s*(?:api|sdk)", r"\bmcp\b", r"플러그인\s*(?:을|를)?\s*(?:만들|개발|작성)",
         r"(?:create|build|write)\s+(?:a\s+)?plugin", r"agent\s*sdk"],
        ["claude-api", "mcp-builder", "mcp-server-dev:build-mcp-server",
         "plugin-dev:create-plugin", "agent-sdk-dev:new-sdk-app"],
    ),
    (
        # Delegating work to the Antigravity CLI (agy / Gemini) through the
        # antigravity@antigravity-for-claude-code plugin. Only the tool names
        # are matched; a bare "gemini" would also fire on unrelated questions.
        "Antigravity(Gemini)에 작업 위임·교차 검토",
        [r"안티\s*그라비티", r"antigravity", r"\bagy\b"],
        ["antigravity:antigravity"],
    ),
    (
        "데이터 분석·차트·시각화",
        [r"차트", r"그래프", r"시각화", r"대시보드", r"\bchart", r"\bgraph\b",
         r"\bplot", r"visuali[sz]", r"dashboard"],
        ["dataviz", "data:analyze"],
    ),
    (
        # Korean prose polishing: strips "AI-written" tells (translationese,
        # mechanical parallelism, bullet/emoji overuse) from Korean text. The
        # English "humanizer" plugin (claude.ai sync only) is left out: the route
        # checker cannot see claude.ai-synced skills.
        "한국어 글 윤문·AI 티 제거",
        [r"윤문", r"AI\s*티", r"번역\s*투", r"사람이\s*쓴", r"자연스럽게\s*(?:다듬|고쳐|바꿔)",
         r"humani[sz]"],
        ["humanize-korean:humanize-korean"],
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
MAX_RULES = 6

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
    # re.ASCII makes \b treat Hangul as a non-word character. Without it an
    # English keyword followed directly by a Korean particle (e.g. "PDF" +
    # the locative particle "e", "PR" + the object particle "eul") has no
    # word boundary after it and never matches.
    # No pattern relies on \w matching Hangul, and \s still covers the
    # ordinary spaces used in prompts.
    flags = re.IGNORECASE | re.ASCII
    for label, patterns, skills in RULES:
        if any(re.search(p, text, flags) for p in patterns):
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
