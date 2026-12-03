#!/usr/bin/env python3
"""check-skill-routes: verify the skill routing table against this machine.

Skill routing lives in two places that must stay in step:
  * CLAUDE.md, section "스킬 자동 라우팅", the "의도별 기본 매핑" table
    (advisory instructions read by Claude), and
  * hooks/skill-router.py, the RULES table (the UserPromptSubmit hook that
    injects skill recommendations on every prompt).

A skill named in either place is only useful if it is really available: a
plugin can be uninstalled, disabled or renamed, and then the hook would keep
recommending a skill that does not exist. This script checks:

  1. every RULES pattern is a valid regular expression;
  2. every skill named in RULES is installed on this machine;
  3. every skill named in the CLAUDE.md table is installed on this machine;
  4. RULES and the CLAUDE.md table name exactly the same set of skills.

Usage:
    python3 check-skill-routes.py            # check against ~/.claude
    CLAUDE_CONFIG_DIR=/path python3 check-skill-routes.py

Exit status: 0 when everything is consistent, 1 when a problem was found,
2 when the inputs (RULES, CLAUDE.md) could not be read at all.

What counts as "installed" (mirrors how Claude Code names skills):
  * personal skills   ~/.claude/skills/<name>/SKILL.md            -> <name>
  * claude.ai synced  ~/.claude/skills/synced/<id>/<name>/SKILL.md -> anthropic-skills:<name>
  * plugin skills     <installPath>/skills/<dir>/SKILL.md          -> <plugin>:<dir>
                      (and <plugin>:<frontmatter name> when it differs)
  * plugin commands   <installPath>/commands/<name>.md             -> <plugin>:<name>
    for every plugin that is both enabled in settings.json and recorded in
    plugins/installed_plugins.json
  * skills bundled with Claude Code itself (BUILTIN_SKILLS below); they have
    no file on disk, so they are listed by hand.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
ROUTER = REPO / "hooks" / "skill-router.py"
CLAUDE_MD = REPO / "CLAUDE.md"
TARGET = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")

# Skills that ship inside Claude Code (no SKILL.md on disk). Keep this list to
# names that actually appear in the session's skill listing; extend it when a
# routed built-in skill is reported as missing although it is available.
BUILTIN_SKILLS = {
    "claude-api", "claude-approvals", "dataviz", "fewer-permission-prompts",
    "init", "keybindings-help", "loop", "plugin-authoring", "run", "schedule",
    "security-review", "simplify", "update-config", "workflow-authoring",
}

# Heading text that introduces the mapping table inside CLAUDE.md.
TABLE_MARKER = "의도별 기본 매핑"


def load_rules() -> list:
    """Import RULES from hooks/skill-router.py without running the hook.

    The file name contains a hyphen, so it cannot be imported with a plain
    `import`; importlib loads it from its path instead. Importing is safe
    because the hook only acts under `if __name__ == "__main__"`.
    """
    spec = importlib.util.spec_from_file_location("skill_router", ROUTER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.RULES


def table_skills(md_text: str) -> tuple[set[str], set[str]]:
    """Return (skills, slash_commands) named in the CLAUDE.md mapping table.

    Only backtick-quoted tokens inside table rows that follow TABLE_MARKER are
    taken; the first column (the intent) is ignored. Tokens starting with "/"
    are user-invoked commands: they are checked for existence but are not
    expected in RULES, because the hook never recommends a user-only command.
    """
    skills: set[str] = set()
    commands: set[str] = set()
    in_section = in_table = False
    for line in md_text.splitlines():
        if TABLE_MARKER in line:
            in_section = True
            continue
        if not in_section:
            continue
        stripped = line.strip()
        if stripped.startswith("|"):
            in_table = True
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cells) < 2 or set(cells[1]) <= set(":- "):
                continue  # Separator row (| :--- | :--- |).
            for token in re.findall(r"`([^`]+)`", " | ".join(cells[1:])):
                (commands if token.startswith("/") else skills).add(token.lstrip("/"))
        elif in_table:
            break  # First non-table line after the table ends it.
    return skills, commands


def frontmatter_name(skill_md: Path) -> str | None:
    """Return the `name:` value of a SKILL.md front matter, if any."""
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.match(r"---\s*\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return None
    name = re.search(r"^name:\s*['\"]?([^'\"\n]+?)['\"]?\s*$", match.group(1), re.MULTILINE)
    return name.group(1).strip() if name else None


def installed_skills() -> set[str]:
    """Collect every skill/command name Claude Code would list on this machine."""
    names = set(BUILTIN_SKILLS)
    skills_dir = TARGET / "skills"

    # Personal skills (one folder per skill). "synced" is claude.ai's folder.
    if skills_dir.is_dir():
        for sub in skills_dir.iterdir():
            if sub.name != "synced" and (sub / "SKILL.md").is_file():
                names.add(sub.name)
        # claude.ai synced skills, listed under the anthropic-skills: prefix.
        for skill_md in skills_dir.glob("synced/*/*/SKILL.md"):
            names.add(f"anthropic-skills:{skill_md.parent.name}")

    # Plugins: enabled in settings.json AND present in installed_plugins.json.
    settings = _read_json(TARGET / "settings.json")
    enabled = {pid for pid, on in (settings.get("enabledPlugins") or {}).items() if on is True}
    installed = (_read_json(TARGET / "plugins" / "installed_plugins.json").get("plugins") or {})
    for pid, records in installed.items():
        if pid not in enabled or not isinstance(records, list):
            continue
        plugin = pid.split("@", 1)[0]
        for record in records:
            root = Path(str((record or {}).get("installPath", "")))
            if not root.is_dir():
                continue
            for skill_md in root.glob("skills/*/SKILL.md"):
                names.add(f"{plugin}:{skill_md.parent.name}")
                alt = frontmatter_name(skill_md)
                if alt:
                    names.add(f"{plugin}:{alt}")
            for command in root.glob("commands/*.md"):
                names.add(f"{plugin}:{command.stem}")
    return names


def _read_json(path: Path) -> dict:
    """Read a JSON object, returning {} when the file is missing or invalid."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def main() -> int:
    # Korean output must not crash on consoles whose code page is not UTF-8.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    try:
        rules = load_rules()
        md_skills, md_commands = table_skills(CLAUDE_MD.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report any load failure plainly
        print(f"입력을 읽지 못했습니다: {exc}")
        return 2
    if not md_skills:
        print(f"CLAUDE.md에서 '{TABLE_MARKER}' 표를 찾지 못했습니다.")
        return 2

    problems: list[str] = []

    # 1. Regex validity: a broken pattern would make the hook raise (and then
    #    silently inject nothing) on every prompt.
    rule_skills: set[str] = set()
    for label, patterns, skills in rules:
        rule_skills.update(skills)
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                problems.append(f"RULES '{label}': 잘못된 정규식 {pattern!r} ({exc})")

    # 2-3. Installation check for both sources.
    available = installed_skills()
    for source, names in (("RULES", rule_skills), ("CLAUDE.md 표", md_skills | md_commands)):
        for name in sorted(names - available):
            problems.append(f"{source}: 설치되지 않은 스킬 `{name}`")

    # 4. Both tables must name the same skills.
    for name in sorted(rule_skills - md_skills):
        problems.append(f"RULES에만 있고 CLAUDE.md 표에 없음: `{name}`")
    for name in sorted(md_skills - rule_skills):
        problems.append(f"CLAUDE.md 표에만 있고 RULES에 없음: `{name}`")

    print(f"대상: {TARGET}")
    print(f"RULES {len(rules)}개 규칙, 스킬 {len(rule_skills)}개 / "
          f"CLAUDE.md 표 스킬 {len(md_skills)}개 / 설치된 스킬·명령 {len(available)}개")
    if problems:
        print(f"문제 {len(problems)}건:")
        for item in problems:
            print(f"  - {item}")
        return 1
    print("문제 없음: 두 표가 같은 스킬을 가리키고, 모두 설치되어 있습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
