#!/usr/bin/env python3
"""answer-guard: Stop hook that checks the main session's final answer.

Why this exists
---------------
The global CLAUDE.md requires three things of every answer, and all three are
advisory: the model follows them by its own judgement and, in long sessions,
drifts away from them (observed: after many subagent hand-back turns the
answers slid into English). The UserPromptSubmit hook (skill-router.py) cannot
help there, because hand-back turns are not started by a user prompt, so no
prompt-time reminder is injected. A Stop hook runs at the end of *every* main
turn, whatever started it, so it is the one place where the rules can be
checked mechanically.

Checks (only the ones a script can decide reliably)
---------------------------------------------------
1. Language   - the final answer must be mostly Korean. Code blocks, inline
                code, URLs and paths are removed first, then the share of
                word tokens that contain Hangul is measured. Skipped when the
                user's own last prompt had no Hangul at all (CLAUDE.md allows
                answering in the user's language).
2. Skill line - the final answer must end with the "used skills" footer line, and every
                skill invoked with the Skill tool in this turn must be named
                in the final answer. Skipped for short replies of a turn that
                used no tools (a one-line acknowledgement needs no footer).
3. Notice     - when the Skill tool was used in this turn, some answer text of
                the turn must carry the "💡" skill notice.

Contract with Claude Code
-------------------------
* Input : one JSON object on stdin with "transcript_path", "stop_hook_active"
          and, on recent versions, "last_assistant_message".
* Output: on a violation, {"decision": "block", "reason": "..."} on stdout.
          Claude Code then keeps the turn going and shows the reason to the
          model, which rewrites its final answer. Nothing is printed when the
          answer is fine.
* Loops : when "stop_hook_active" is true the model is already answering a
          previous block, so this hook never blocks twice in a row.
* Exit  : always 0. Any internal error lets the turn end normally; a broken
          guard must never trap a session.

Opt-out
-------
Set the environment variable CLAUDE_ANSWER_GUARD=0 to disable the hook.

Installation
------------
`ccsync.py install` (run by install.sh and by the SessionStart sync hook)
registers this file as a Stop hook in ~/.claude/settings.json.
"""

from __future__ import annotations

import json
import os
import re
import sys

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------
# Minimum share of word tokens that contain Hangul for the answer to count as
# Korean. Token based (not character based) on purpose: one Hangul syllable
# carries far more than one Latin letter, so a normal Korean sentence with a
# few English identifiers (an identifier or two per sentence) is about
# 50% Latin by characters but about 80% Hangul by tokens. English answers
# score close to 0, Korean technical answers usually above 0.6.
MIN_HANGUL_TOKEN_SHARE = 0.35

# Answers with fewer letter-bearing tokens than this are not language checked:
# a short reply such as "OK" or a bare file path says nothing about drift.
MIN_TOKENS_FOR_LANGUAGE = 12

# A final answer of a tool-free turn shorter than this (characters, after code
# removal) does not need the "used skills" footer.
MIN_CHARS_FOR_SKILL_LINE = 200

# How many trailing non-empty lines of the final answer are searched for the
# "used skills" footer.
SKILL_LINE_TAIL = 8

# Footer pattern: the Korean phrase for "used skills", with or without the
# adnominal suffix, so the "no skills used" variant of the footer matches too.
SKILL_LINE_RE = re.compile(r"사용(한)?\s*스킬")

# Skill notice marker required by CLAUDE.md ("💡 **[skill]** ...").
NOTICE_MARK = "\U0001F4A1"

# Hangul syllables, Hangul jamo and compatibility jamo.
HANGUL_RE = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]")
LATIN_RE = re.compile(r"[A-Za-z]")

# Pieces of an answer that are legitimately not Korean and must not count:
FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)        # fenced code blocks
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")                   # `inline code`
URL_RE = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I)     # URLs
MD_LINK_TARGET_RE = re.compile(r"\]\([^)]*\)")              # [text](target)
# a/b/c.ext or C:\a\b - ASCII only, so that Korean phrases joined by a slash
# are not mistaken for paths and removed from the language measurement.
PATH_RE = re.compile(r"(?:[A-Za-z]:)?[\\/]?(?:[A-Za-z0-9_.-]+[\\/])+[A-Za-z0-9_.-]+")
TAG_BLOCK_RE = re.compile(r"<([A-Za-z_][\w-]*)\b[^>]*>.*?</\1>", re.S)  # <tag>..</tag>


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------
def read_input() -> dict:
    """Return the hook input object, or {} when stdin is missing/invalid.

    stdin is read as raw bytes and decoded as UTF-8 explicitly: on Windows the
    default text encoding of sys.stdin is the ANSI code page (cp949 here),
    which would corrupt the Korean text in the payload.
    """
    raw = sys.stdin.buffer.read()
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8", errors="replace"))
    return data if isinstance(data, dict) else {}


def load_transcript(path: str) -> list[dict]:
    """Read the session transcript (JSON Lines) into a list of entries.

    Lines that are not valid JSON (for example a line still being written) are
    skipped rather than aborting the whole check.
    """
    entries = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                entries.append(obj)
    return entries


def content_blocks(entry: dict) -> list:
    """Return the message content of an entry as a list of blocks.

    A plain-string content (typical for a typed user prompt) is wrapped into a
    single text block so callers only deal with one shape.
    """
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content if isinstance(content, list) else []


def is_tool_result(entry: dict) -> bool:
    """True for the user-role entries that only carry tool results."""
    return any(isinstance(b, dict) and b.get("type") == "tool_result"
               for b in content_blocks(entry))


def starts_turn(entry: dict) -> bool:
    """True when a user-role entry makes the model start a new turn.

    Turn starters are typed prompts, subagent hand-backs / peer messages,
    task notifications and compaction summaries. Not turn starters are tool
    results and the meta entries the harness injects in the middle of a turn
    without an origin (for example the body of a skill loaded by the Skill
    tool), which follow a tool call of the same turn.
    """
    if entry.get("type") != "user" or entry.get("isSidechain"):
        return False
    if is_tool_result(entry):
        return False
    if entry.get("isMeta") and not (entry.get("origin") or {}).get("kind"):
        return False
    return True


def is_human_prompt(entry: dict) -> bool:
    """True for a prompt the user typed (used to detect the user's language).

    Recent transcripts mark it with origin.kind == "human"; older ones carry no
    origin, in which case any non-meta, non-summary prompt is accepted.
    """
    if not starts_turn(entry) or entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    kind = (entry.get("origin") or {}).get("kind")
    return kind in (None, "human")


def block_text(blocks: list) -> str:
    """Concatenate the text blocks of one message."""
    return "\n".join(b.get("text") or "" for b in blocks
                     if isinstance(b, dict) and b.get("type") == "text")


# ---------------------------------------------------------------------------
# Turn analysis
# ---------------------------------------------------------------------------
class Turn:
    """What the current main turn did, reconstructed from the transcript.

    Attributes:
        texts        - assistant text blocks of the turn, in order.
        final_text   - the text written after the last tool call (the answer
                       the user reads last).
        used_tools   - True when the turn made any tool call.
        skills       - names passed to the Skill tool in this turn.
        user_prompt  - text of the user's most recent typed prompt.
    """

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.final_text = ""
        self.used_tools = False
        self.skills: list[str] = []
        self.user_prompt = ""


def analyse(entries: list[dict]) -> Turn:
    """Build a Turn from the transcript entries."""
    turn = Turn()

    # The user's language comes from the latest prompt they actually typed,
    # which may lie before the current turn (a hand-back turn has none).
    for entry in reversed(entries):
        if is_human_prompt(entry):
            turn.user_prompt = block_text(content_blocks(entry))
            break

    # The current turn starts right after the last turn-starting user entry.
    start = 0
    for i in range(len(entries) - 1, -1, -1):
        if starts_turn(entries[i]):
            start = i + 1
            break

    final_parts: list[str] = []
    for entry in entries[start:]:
        if entry.get("type") != "assistant" or entry.get("isSidechain"):
            continue
        # Streaming writes one content block per entry, but a single entry may
        # also hold several blocks; walk them in order either way.
        for b in content_blocks(entry):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and (b.get("text") or "").strip():
                turn.texts.append(b["text"])
                final_parts.append(b["text"])
            elif b.get("type") == "tool_use":
                turn.used_tools = True
                final_parts = []  # text before a tool call is not the final answer
                if b.get("name") == "Skill":
                    name = str((b.get("input") or {}).get("skill") or "").strip()
                    if name:
                        turn.skills.append(name)
    turn.final_text = "\n".join(final_parts)
    return turn


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def strip_non_prose(text: str) -> str:
    """Remove the parts of an answer that are allowed to be non-Korean."""
    for regex in (FENCE_RE, TAG_BLOCK_RE, INLINE_CODE_RE, URL_RE,
                  MD_LINK_TARGET_RE, PATH_RE):
        text = regex.sub(" ", text)
    return text


def hangul_token_share(text: str) -> tuple[float, int]:
    """Return (share of letter tokens containing Hangul, number of such tokens)."""
    tokens = [t for t in re.split(r"\s+", text) if t]
    lettered = [t for t in tokens if HANGUL_RE.search(t) or LATIN_RE.search(t)]
    if not lettered:
        return 1.0, 0
    hangul = sum(1 for t in lettered if HANGUL_RE.search(t))
    return hangul / len(lettered), len(lettered)


def user_writes_korean(prompt: str) -> bool:
    """False only when the user's prompt clearly is in another language.

    Tagged blocks (IDE selections, system reminders, pasted content) are
    removed first so that only the user's own words decide.
    """
    own = TAG_BLOCK_RE.sub(" ", prompt)
    if HANGUL_RE.search(own):
        return True
    # No Hangul at all: treat it as another language only when there is a
    # meaningful amount of Latin text (an empty prompt or "ok" proves nothing).
    return len(LATIN_RE.findall(own)) < 20


def short_name(skill: str) -> str:
    """'superpowers:verification-before-completion' -> 'verification-before-completion'."""
    return skill.split(":")[-1].strip()


def check(turn: Turn) -> list[str]:
    """Return the list of violations (Korean, user-facing), empty when fine."""
    problems: list[str] = []
    final = turn.final_text.strip()
    if not final:
        # The turn ended on a tool call or with no text: nothing to judge.
        return problems
    prose = strip_non_prose(final)

    # 1. Language of the final answer.
    if user_writes_korean(turn.user_prompt):
        share, count = hangul_token_share(prose)
        if count >= MIN_TOKENS_FOR_LANGUAGE and share < MIN_HANGUL_TOKEN_SHARE:
            problems.append(
                f"최종 답변이 한국어가 아닙니다(한글 포함 단어 비율 {share:.0%}). "
                "전역 지침에 따라 최종 답변 전체를 한국어로 다시 작성하세요. "
                "코드·명령어·로그·식별자만 원문 그대로 둘 수 있습니다.")

    # 2. "used skills" footer and the names of the skills actually invoked.
    needs_footer = turn.used_tools or len(prose.strip()) >= MIN_CHARS_FOR_SKILL_LINE
    if needs_footer:
        tail = [ln for ln in final.splitlines() if ln.strip()][-SKILL_LINE_TAIL:]
        if not any(SKILL_LINE_RE.search(ln) for ln in tail):
            problems.append(
                "답변 끝에 '사용한 스킬: …' 줄이 없습니다. 이번 작업에 사용한 스킬 이름을 "
                "적고, 사용하지 않았으면 '사용한 스킬 없음'이라고 적으세요.")
        missing = sorted({short_name(s) for s in turn.skills
                          if short_name(s) and short_name(s) not in final})
        if missing:
            problems.append(
                "이번 턴에서 Skill 도구로 호출한 스킬이 최종 답변에 적혀 있지 않습니다: "
                + ", ".join(missing) + ". '사용한 스킬' 줄에 포함하세요.")

    # 3. Skill notice at the start of the work.
    if turn.skills and not any(NOTICE_MARK in t for t in turn.texts):
        problems.append(
            "Skill 도구를 사용했는데 '💡 **[스킬명]** 스킬을 적용하여 …' 형식의 적용 스킬 "
            "알림이 없습니다. 최종 답변 첫머리에 넣으세요.")
    return problems


def main() -> int:
    """Hook entry point; always returns 0 (see module docstring)."""
    if os.environ.get("CLAUDE_ANSWER_GUARD") == "0":
        return 0
    try:
        data = read_input()
        # Never block twice in a row: the model is already fixing its answer.
        if data.get("stop_hook_active"):
            return 0
        path = data.get("transcript_path")
        if not path or not os.path.isfile(path):
            return 0
        turn = analyse(load_transcript(path))
        # Newer Claude Code passes the final message directly; prefer it when
        # the transcript has not been flushed with the last block yet.
        last = data.get("last_assistant_message")
        if isinstance(last, str) and last.strip() and last.strip() not in turn.final_text:
            turn.final_text = last
            turn.texts.append(last)
        problems = check(turn)
    except Exception:  # noqa: BLE001 - a guard must never break the session
        return 0
    if problems:
        reason = ("[answer-guard] 최종 답변이 전역 지침(~/.claude/CLAUDE.md)을 어겼습니다. "
                  "작업을 다시 하지 말고, 아래 항목만 고친 최종 답변을 다시 출력하세요.\n- "
                  + "\n- ".join(problems))
        # ensure_ascii=True keeps stdout pure ASCII (Korean is \u-escaped), which
        # avoids any console-encoding problem on Windows; Claude Code decodes
        # the JSON escapes back to Korean.
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason},
                                    ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
