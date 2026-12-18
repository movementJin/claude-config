#!/usr/bin/env python3
# =============================================================================
# ccsync.py - Two-way sync between a machine's ~/.claude and this git repo
# =============================================================================
"""
claude-config sync tool.

The git repository that holds this script is the single source of truth for
personal Claude Code configuration:

    skills/<name>/      personal skills            -> ~/.claude/skills/<name>/
    CLAUDE.md           global instructions        -> ~/.claude/CLAUDE.md
    plugins.txt         "plugin@marketplace" list  -> `claude plugin install`
    marketplaces.txt    "<name> <source>" list     -> `claude plugin marketplace add`
    plugins-removed.txt "plugin@marketplace" list  -> `claude plugin uninstall` everywhere
    permissions-deny.txt permission rules          -> merged into settings.json permissions.deny
    mcp-denied.txt      MCP server names           -> merged into settings.json deniedMcpServers

Sub-commands
------------
    install [--no-plugins]   Repo -> machine. Installs skills, CLAUDE.md,
                             marketplaces, plugins and the sync hooks, then
                             records what was installed in a state file.
    sync                     Machine -> repo. Pulls, detects what changed on
                             this machine since the last install/sync, commits
                             it and pushes it.
    status                   Shows pending local changes without touching
                             anything.
    remove-skill NAME        Deletes a skill everywhere (repo + this machine).
    remove-plugin ID         Removes a plugin from plugins.txt and uninstalls
                             it on this machine.
    hook-start               SessionStart hook: sync, then install.
    hook-stop                Stop hook: cheap local check; sync only when
                             something changed.

How change detection works
--------------------------
`install` writes ~/.claude/.claude-config-state.json with a content hash of
every skill and of CLAUDE.md exactly as installed. Later, anything whose
current hash differs from the recorded one was changed on this machine and is
pushed. Items without a recorded hash are treated conservatively:
  * a local skill that the repo does not have  -> new, pushed
  * a local skill that the repo already has    -> repo wins (never pushed),
    because it may be a stale copy from before this machine was set up.

Safety rules
------------
  * Nothing is ever deleted from the repo automatically. Deleting a skill
    locally only prints a hint; use `remove-skill` to delete it everywhere.
  * A skill or CLAUDE.md that looks like it contains a secret (API keys,
    tokens, private keys) or is larger than MAX_SKILL_BYTES is not pushed.
  * `install` never overwrites a skill or CLAUDE.md that has local changes
    which were not pushed yet; they are kept and reported instead.
  * Hook modes never fail: every error is logged and the hook exits 0, so a
    sync problem can never break a Claude Code session.
  * A lock file prevents two sessions on one machine from syncing at once.

Only the Python standard library is used, so it runs anywhere python3 exists.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

# Platform-specific file locking: fcntl exists only on POSIX, msvcrt only on
# Windows. Exactly one of them is imported so the tool runs on both.
try:
    import fcntl  # POSIX (Linux, macOS)
    msvcrt = None
except ImportError:  # Windows
    fcntl = None
    import msvcrt

# -----------------------------------------------------------------------------
# Locations
# -----------------------------------------------------------------------------

# The repository is wherever this script lives, so the same file works from
# /workspace/claude-config on a PC, /tmp/claude-config in a cloud container,
# or a checkout attached to a cloud session.
REPO = Path(__file__).resolve().parent

# The Claude Code configuration directory, resolved the same way Claude Code
# resolves it: $CLAUDE_CONFIG_DIR when set, otherwise ~/.claude.
TARGET = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))

# Per-machine bookkeeping files, all inside TARGET (never inside the repo).
STATE_FILE = TARGET / ".claude-config-state.json"
LOCK_FILE = TARGET / ".claude-config.lock"
LOG_FILE = TARGET / ".claude-config-sync.log"

# -----------------------------------------------------------------------------
# Policy constants
# -----------------------------------------------------------------------------

# The official Anthropic plugin marketplace and where to register it from.
OFFICIAL_MARKETPLACE = "claude-plugins-official"
OFFICIAL_MARKETPLACE_SOURCE = "anthropics/claude-plugins-official"

# Plugin "marketplaces" that are not real marketplaces and must never be
# written to plugins.txt: claude.ai-synced copies, built-ins, and the
# ~/.claude/skills auto-loader.
IGNORED_MARKETPLACES = {"synced", "builtin", "skills-dir"}

# Folders under ~/.claude/skills that claude.ai manages by itself.
UNMANAGED_SKILL_DIRS = {"synced"}

# Files and folders that are never copied into the repo nor hashed. Secrets
# commonly live in .env / key files; caches and VCS folders are just noise.
EXCLUDED_NAMES = {".git", "__pycache__", "node_modules", ".DS_Store", ".env", ".venv"}
EXCLUDED_SUFFIXES = (".pyc", ".pem", ".key", ".p12", ".pfx")

# A skill larger than this is not pushed automatically (keeps the repo small
# and catches accidental copies of datasets or binaries).
MAX_SKILL_BYTES = 5 * 1024 * 1024

# Files larger than this are not scanned for secrets (they are binary or
# generated in practice, and scanning them would slow the Stop hook down).
MAX_SCAN_BYTES = 2 * 1024 * 1024

# Patterns of well-known credential formats. A match blocks the automatic
# push of the skill (or CLAUDE.md) that contains it.
SECRET_PATTERNS = [
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

# Timeouts (seconds) for network git operations and plugin commands. They are
# kept well below the hook timeouts so a hook never gets killed mid-operation.
GIT_TIMEOUT = 25
PUSH_TIMEOUT = 40
PLUGIN_TIMEOUT = 90
HOOK_START_BUDGET = 120

# After a failed push, wait this long before retrying the same commit, so a
# machine without push credentials does not retry (and warn) on every turn.
PUSH_RETRY_COOLDOWN = 30 * 60

# Name/email used for commits only when git has no identity configured
# (fresh cloud containers usually have none).
FALLBACK_GIT_NAME = "claude-config-sync"
FALLBACK_GIT_EMAIL = "claude-config-sync@localhost"

# Marker that identifies hook entries written by this tool in settings.json.
HOOK_MARKER = "ccsync.py"
# Repo-relative path of the UserPromptSubmit hook that recommends skills by
# prompt keywords (see hooks/skill-router.py). Its file name doubles as the
# marker for the settings.json entry, exactly like HOOK_MARKER above.
ROUTER_HOOK = Path("hooks") / "skill-router.py"
ROUTER_MARKER = ROUTER_HOOK.name
# Repo-relative paths of the guard hooks that check the global CLAUDE.md rules
# mechanically (see the docstrings of the two scripts):
#   answer-guard.py  - Stop hook: final answer in Korean, "used skills" footer,
#                      "💡" skill notice when the Skill tool was used.
#   comment-guard.py - PostToolUse (Edit|Write|MultiEdit): Korean text in the
#                      comments of code just written.
# As with the router, each file name doubles as the settings.json marker.
ANSWER_GUARD_HOOK = Path("hooks") / "answer-guard.py"
COMMENT_GUARD_HOOK = Path("hooks") / "comment-guard.py"
# Tools whose results comment-guard inspects (PostToolUse matcher).
COMMENT_GUARD_MATCHER = "Edit|Write|MultiEdit"
# docs-guard.py serves two events: SessionStart (creates the per-project
# ai-docs/ folder and announces it) and PostToolUse for Write (flags a new
# work-product .md created outside that folder).
DOCS_GUARD_HOOK = Path("hooks") / "docs-guard.py"
DOCS_GUARD_MATCHER = "Write"
# Every marker that identifies a hook group written by this tool.
OUR_MARKERS = (HOOK_MARKER, ROUTER_MARKER, ANSWER_GUARD_HOOK.name, COMMENT_GUARD_HOOK.name,
               DOCS_GUARD_HOOK.name)

# Repo file listing skill names / plugin ids that are never pushed nor
# installed: things a platform drops into ~/.claude by itself (for example
# the cloud environment's built-in "session-start-hook" skill).
SYNCIGNORE = REPO / ".syncignore"

# Repo file listing plugin ids that are UNINSTALLED on every machine and never
# re-added to plugins.txt by auto-sync, even while a machine still has them
# (used to slim down the plugin set across all machines at once).
REMOVED_PLUGINS = REPO / "plugins-removed.txt"

# Repo file listing permission rules that install merges into the
# permissions.deny list of TARGET/settings.json on every machine. Deny rules
# are enforced by the harness itself, whatever the model decides. Set
# CLAUDE_CONFIG_NO_DENY=1 to skip this step on a machine.
PERMISSIONS_DENY = REPO / "permissions-deny.txt"

# Repo file listing MCP server names (one per line, exactly as `claude mcp
# list` prints them, e.g. "claude.ai Asana" or "plugin:data:hex") that install
# merges into the deniedMcpServers list of TARGET/settings.json on every
# machine, so connectors and plugin servers that are never signed in stay off
# everywhere. Names are matched, never URLs: a URL entry would also block a
# signed-in claude.ai connector that shares the same endpoint. Set
# CLAUDE_CONFIG_NO_MCP_DENY=1 to skip this step on a machine.
MCP_DENIED = REPO / "mcp-denied.txt"

# Valid skill / plugin / marketplace identifiers (also blocks path tricks).
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PLUGIN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._-]*$")


# =============================================================================
# Small utilities
# =============================================================================

def log(msg: str) -> None:
    """Append a timestamped line to the per-machine log and echo it to stderr.

    stderr (not stdout) is used because hook stdout is parsed as hook JSON.
    """
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{socket.gethostname()}] {msg}\n"
    try:
        TARGET.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass  # Logging must never break syncing.
    print(f"[claude-config] {msg}", file=sys.stderr)


def read_json(path: Path, default):
    """Return parsed JSON from `path`, or `default` if missing or invalid."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, data) -> None:
    """Write JSON through a temp file + rename so readers never see half a file."""
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def read_list(path: Path) -> list[str]:
    """Read a one-entry-per-line list file, dropping comments and blank lines."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        entry = line.split("#", 1)[0].strip()
        if entry:
            out.append(entry)
    return out


def append_lines(path: Path, lines: list[str]) -> None:
    """Append lines to a list file, making sure the previous last line ends."""
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if existing and not existing.endswith("\n"):
        existing += "\n"
    path.write_text(existing + "".join(f"{line}\n" for line in lines), encoding="utf-8")


# Heading under which ccsync appends plugins it discovers on a machine. It is
# meant to stay the LAST section of plugins.txt so appends land beneath it.
AUTO_SYNC_SECTION = "# --- Added automatically by ccsync from a device ---"


def ensure_section(path: Path, heading: str) -> None:
    """Append `heading` (after a blank line) unless the file already has it.

    The heading is only ever added once; later appends go to the end of the
    file, which is beneath this heading as long as it remains the last one.
    """
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if heading in existing.splitlines():
        return
    sep = "" if not existing else ("\n" if existing.endswith("\n") else "\n\n")
    path.write_text(existing + sep + heading + "\n", encoding="utf-8")


def is_excluded(name: str) -> bool:
    """True for file/folder names that are never synced (see EXCLUDED_*)."""
    return name in EXCLUDED_NAMES or name.endswith(EXCLUDED_SUFFIXES)


def iter_files(root: Path) -> list[Path]:
    """List every syncable file under `root` in a stable (sorted) order.

    Symbolic links are listed as entries themselves and never followed, so a
    link cannot pull files from outside the skill into the repo.
    """
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        kept_dirs = []
        for d in sorted(dirnames):
            if is_excluded(d):
                continue
            if (base / d).is_symlink():
                out.append(base / d)  # A linked folder counts as one entry.
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs  # Prune the walk in place.
        out.extend(base / f for f in sorted(filenames) if not is_excluded(f))
    return sorted(out, key=lambda p: p.relative_to(root).as_posix())


def tree_hash(root: Path) -> str:
    """Content hash of a folder: relative paths, exec bits and file bytes."""
    digest = hashlib.sha256()
    for path in iter_files(root):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        if path.is_symlink():
            digest.update(b"L" + os.readlink(path).encode())
        else:
            mode = path.stat().st_mode
            digest.update(b"X" if mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) else b"F")
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def file_hash(path: Path) -> str | None:
    """sha256 of a single file, or None when it does not exist."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def tree_size(root: Path) -> int:
    """Total size in bytes of the syncable files of a folder."""
    return sum(p.lstat().st_size for p in iter_files(root))


def is_link(path: Path) -> bool:
    """True for symlinks and, on Windows, directory junctions.

    pathlib's is_symlink() is False for junctions, yet shutil.rmtree treats
    them as links and raises "Cannot call rmtree on a symbolic link".
    """
    if path.is_symlink():
        return True
    isjunction = getattr(os.path, "isjunction", None)  # Python 3.12+
    return bool(isjunction and isjunction(path))


def copy_tree(src: Path, dst: Path) -> None:
    """Replace `dst` with a copy of `src` (minus excluded files), atomically.

    The copy goes to a hidden temp sibling first, so a crash or full disk in
    the middle never leaves a half-copied skill in place of a working one.
    """
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=True,
                    ignore=lambda _d, names: [n for n in names if is_excluded(n)])
    if dst.exists() or is_link(dst):
        if is_link(dst):
            # Remove ONLY the link itself, never the folder it points to.
            # On Windows a directory symlink/junction must go through rmdir;
            # shutil.rmtree refuses links and unlink() fails on directories.
            try:
                dst.unlink()
            except (PermissionError, IsADirectoryError):
                os.rmdir(dst)
        elif dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    tmp.rename(dst)


def scan_secrets(paths: list[Path]) -> list[str]:
    """Return "file: kind" findings for files that look like they hold secrets."""
    findings = []
    for path in paths:
        try:
            if path.is_symlink() or path.stat().st_size > MAX_SCAN_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue  # Binary file: the patterns are text formats.
        text = data.decode("utf-8", "ignore")
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                findings.append(f"{path.name}: {kind}")
    return findings


def skill_dirs(base: Path) -> dict[str, Path]:
    """Map skill name -> folder for the managed skills directly under `base`."""
    if not base.is_dir():
        return {}
    return {
        p.name: p
        for p in sorted(base.iterdir())
        if p.is_dir() and not p.name.startswith(".")
        and p.name not in UNMANAGED_SKILL_DIRS and NAME_RE.match(p.name)
    }


class Lock:
    """Non-blocking exclusive lock on LOCK_FILE (one sync per machine at a time)."""

    def __init__(self) -> None:
        self.fh = None

    def acquire(self) -> bool:
        TARGET.mkdir(parents=True, exist_ok=True)
        self.fh = open(LOCK_FILE, "a")
        try:
            if fcntl is not None:
                # POSIX: advisory exclusive lock, fail immediately if held.
                fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                # Windows: lock 1 byte at offset 0; LK_NBLCK fails immediately
                # (raises OSError) when another process already holds it.
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except (BlockingIOError, OSError):
            self.fh.close()
            self.fh = None
            return False

    def release(self) -> None:
        if self.fh:
            try:
                if fcntl is not None:
                    fcntl.flock(self.fh, fcntl.LOCK_UN)
                else:
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass  # Closing the handle releases the lock anyway.
            self.fh.close()
            self.fh = None


# =============================================================================
# State file
# =============================================================================

def load_state() -> dict:
    """Load the per-machine state, filling in defaults for missing keys."""
    state = read_json(STATE_FILE, {})
    if not isinstance(state, dict):
        state = {}
    state.setdefault("version", 1)
    state.setdefault("skills", {})          # name -> hash as last installed/synced
    state.setdefault("claude_md", None)     # hash of CLAUDE.md as last installed/synced
    state.setdefault("plugins_known", [])   # plugin ids the repo has ever listed
    state.setdefault("push_fail", None)     # {"head", "time", "error"} of last failed push
    # name -> hash of items already reported as "not pushed" (secret/size).
    # The same content is then neither re-reported nor re-checked every turn.
    state.setdefault("skipped", {})
    # Skills that already existed on this machine before the first install
    # and that the repo does not have. They are not ours to publish: they may
    # be platform-provided (cloud containers) or unrelated local skills.
    # `add-skill NAME` publishes one explicitly.
    state.setdefault("foreign", [])
    return state


def ignored_names() -> set[str]:
    """Skill names and plugin ids listed in .syncignore."""
    return set(read_list(SYNCIGNORE))


def removed_plugins() -> set[str]:
    """Valid plugin ids listed in plugins-removed.txt (missing file -> empty)."""
    return {pid for pid in read_list(REMOVED_PLUGINS) if PLUGIN_ID_RE.match(pid)}


def save_state(state: dict) -> None:
    state["repo"] = str(REPO)
    state["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    TARGET.mkdir(parents=True, exist_ok=True)
    write_json_atomic(STATE_FILE, state)


# =============================================================================
# Plugins
# =============================================================================

def installed_plugins() -> set[str]:
    """Plugin ids installed with user scope on this machine (real marketplaces only)."""
    data = read_json(TARGET / "plugins" / "installed_plugins.json", {})
    out = set()
    for pid, entries in (data.get("plugins") or {}).items():
        if not PLUGIN_ID_RE.match(pid) or pid.rpartition("@")[2] in IGNORED_MARKETPLACES:
            continue
        entries = entries if isinstance(entries, list) else [entries]
        if any(isinstance(e, dict) and e.get("scope") == "user" for e in entries):
            out.add(pid)
    return out


def synced_plugins_mapped() -> set[str]:
    """Plugins installed from the claude.ai "Plugins" menu, as official-marketplace ids.

    claude.ai syncs those plugins into ~/.claude/plugins/synced/<bucket>/<uuid>/
    on machines signed in to the same account, including cloud containers.
    The Claude Code CLI does NOT load plugins from that folder (they are absent
    from installed_plugins.json and enabledPlugins), so their presence must
    never be taken as "already installed". When the same plugin exists in the
    official marketplace, it is reported as "<name>@claude-plugins-official"
    so it can be pushed to plugins.txt (machine -> repo direction only) and
    then installed for real by install_plugins().

    When the official marketplace does not carry the plugin, the other
    marketplaces already registered on this machine are searched as well
    (e.g. pdf-viewer lives only in knowledge-work-plugins). A plugin found in
    none of them (claude.ai-directory-only plugins such as humanizer) is left
    out, because the CLI would have no way to install it.
    """
    out = set()
    official = TARGET / "plugins" / "marketplaces" / OFFICIAL_MARKETPLACE
    others = registered_marketplace_plugins()
    for manifest in (TARGET / "plugins" / "synced").glob("*/*/.claude-plugin/plugin.json"):
        name = (read_json(manifest, {}) or {}).get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            continue
        if (official / "plugins" / name).is_dir() or (official / "external_plugins" / name).is_dir():
            out.add(f"{name}@{OFFICIAL_MARKETPLACE}")
            continue
        # Fallback: first registered non-official marketplace (sorted, so the
        # choice is stable across runs and machines) that lists the plugin.
        for mp in sorted(others):
            if name in others[mp]:
                out.add(f"{name}@{mp}")
                break
    return out


def registered_marketplace_plugins() -> dict[str, set[str]]:
    """Map each registered non-official marketplace to the plugin names it lists.

    Reads the marketplace catalog (<clone>/.claude-plugin/marketplace.json) of
    every marketplace in known_marketplaces.json. The official marketplace and
    pseudo-marketplaces (IGNORED_MARKETPLACES) are skipped. Unreadable or
    malformed catalogs simply contribute nothing.
    """
    out: dict[str, set[str]] = {}
    known = read_json(TARGET / "plugins" / "known_marketplaces.json", {}) or {}
    for mp in known:
        if mp == OFFICIAL_MARKETPLACE or mp in IGNORED_MARKETPLACES or not NAME_RE.match(mp):
            continue
        catalog = read_json(TARGET / "plugins" / "marketplaces" / mp / ".claude-plugin" / "marketplace.json", {}) or {}
        names = {p.get("name") for p in (catalog.get("plugins") or []) if isinstance(p, dict)}
        out[mp] = {n for n in names if isinstance(n, str)}
    return out


def local_plugins() -> set[str]:
    """Every plugin id this machine knows about (installed or claude.ai-synced).

    Use this only for the machine -> repo direction (finding plugins worth
    adding to plugins.txt). To decide whether a plugin still needs installing,
    use installed_plugins(): a claude.ai-synced copy is not loaded by the CLI.
    """
    return installed_plugins() | synced_plugins_mapped()


def known_marketplaces() -> dict:
    return read_json(TARGET / "plugins" / "known_marketplaces.json", {}) or {}


def marketplace_source(name: str) -> str | None:
    """The `claude plugin marketplace add` argument for a registered marketplace."""
    src = (known_marketplaces().get(name) or {}).get("source") or {}
    kind = src.get("source")
    if kind == "github" and src.get("repo"):
        return src["repo"]
    if kind in ("git", "url") and src.get("url"):
        return src["url"]
    return None


def run_claude(args: list[str], timeout: int) -> tuple[bool, str]:
    """Run the `claude` CLI; returns (success, short error text)."""
    try:
        # Resolve the full path first: on Windows the CLI is "claude.cmd",
        # which subprocess cannot locate from the bare name "claude".
        exe = shutil.which("claude") or "claude"
        r = subprocess.run([exe, *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout}s"
    except OSError as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-300:]


# =============================================================================
# Git
# =============================================================================

_IDENTITY: list[str] | None = None


def git_identity_args() -> list[str]:
    """`-c user.name/email` fallbacks, only when git has no identity configured."""
    global _IDENTITY
    if _IDENTITY is None:
        r = subprocess.run(["git", "-C", str(REPO), "config", "user.name"],
                           capture_output=True, text=True)
        _IDENTITY = [] if r.stdout.strip() else [
            "-c", f"user.name={FALLBACK_GIT_NAME}", "-c", f"user.email={FALLBACK_GIT_EMAIL}"]
    return _IDENTITY


def git(*args: str, timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    """Run git inside the repo, never prompting for credentials."""
    cmd = ["git", "-C", str(REPO), *git_identity_args(), *args]
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", f"timeout after {timeout}s")


def git_err(r: subprocess.CompletedProcess) -> str:
    """Last part of a git command's error output, on one line."""
    return " ".join((r.stderr or r.stdout or "").split())[-300:]


def is_git_repo() -> bool:
    return (REPO / ".git").exists()


def current_branch() -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"


def head() -> str:
    return git("rev-parse", "HEAD").stdout.strip()


def pull() -> tuple[bool, bool, str]:
    """Rebase local commits on top of the remote branch.

    Returns (ok, changed, error). On a conflict the rebase is aborted, so the
    repo is always left in a clean, usable state.
    """
    before = head()
    r = git("pull", "--rebase", "--autostash", "-q", "origin", current_branch())
    if r.returncode != 0:
        git("rebase", "--abort")
        return False, False, git_err(r)
    return True, head() != before, ""


def pending_commits() -> int:
    """Number of local commits not yet on the remote branch (no network used)."""
    r = git("rev-list", "--count", f"origin/{current_branch()}..HEAD")
    try:
        return int(r.stdout.strip())
    except ValueError:
        return 0


def push(state: dict) -> tuple[bool, str]:
    """Push local commits, honouring the retry cooldown after a failure."""
    current = head()
    fail = state.get("push_fail") or {}
    if fail.get("head") == current and time.time() - fail.get("time", 0) < PUSH_RETRY_COOLDOWN:
        return False, "cooldown"
    r = git("push", "-q", "origin", f"HEAD:{current_branch()}", timeout=PUSH_TIMEOUT)
    if r.returncode == 0:
        state["push_fail"] = None
        return True, ""
    err = git_err(r)
    state["push_fail"] = {"head": current, "time": time.time(), "error": err}
    return False, err


# =============================================================================
# Machine -> repo
# =============================================================================

def detect(state: dict) -> dict:
    """Find what changed on this machine since the last install/sync (local only)."""
    known = state.get("skills") or {}
    skipped = state.get("skipped") or {}
    excluded = ignored_names() | set(state.get("foreign") or [])
    repo_names = set(skill_dirs(REPO / "skills"))
    local = skill_dirs(TARGET / "skills")
    changes = {"new_skills": [], "modified_skills": [], "deleted_skills": [],
               "claude_md": False, "new_plugins": [], "hashes": {}}
    for name, path in local.items():
        if name in excluded:
            continue  # .syncignore'd or pre-existing foreign skill: never auto-pushed.
        digest = tree_hash(path)
        changes["hashes"][name] = digest
        if skipped.get(name) == digest:
            continue  # Already reported as not pushable; unchanged since.
        if name not in known:
            # Never synced from this machine: push only if the repo lacks it.
            if name not in repo_names:
                changes["new_skills"].append(name)
        elif digest != known[name]:
            changes["modified_skills"].append(name)
    changes["deleted_skills"] = sorted(n for n in known if n not in local and n in repo_names)

    md = TARGET / "CLAUDE.md"
    md_hash = file_hash(md)
    if (state.get("claude_md") and md_hash and md_hash != state["claude_md"]
            and skipped.get("CLAUDE.md") != md_hash):
        changes["claude_md"] = True

    listed = set(read_list(REPO / "plugins.txt"))
    seen = set(state.get("plugins_known") or [])
    # Removed plugins may linger on a machine until the next install pass
    # uninstalls them; they must never be pushed back into plugins.txt.
    changes["new_plugins"] = sorted(local_plugins() - listed - seen - excluded
                                    - removed_plugins())
    return changes


def has_changes(changes: dict) -> bool:
    return bool(changes["new_skills"] or changes["modified_skills"]
                or changes["claude_md"] or changes["new_plugins"])


def commit_changes(changes: dict, state: dict) -> tuple[list[str], list[str]]:
    """Copy detected changes into the repo and commit them.

    Returns (committed item labels, skipped item labels with reasons). The
    state is updated for every item that is now identical in the repo.
    """
    committed, skipped, paths = [], [], []
    labels_for_message = []

    # --- Skills ---------------------------------------------------------------
    for name in changes["new_skills"] + changes["modified_skills"]:
        src = TARGET / "skills" / name
        size = tree_size(src)
        reason = None
        if size > MAX_SKILL_BYTES:
            reason = f"크기 {size // 1024}KB, 한도 {MAX_SKILL_BYTES // 1024}KB 초과"
        else:
            findings = scan_secrets(iter_files(src))
            if findings:
                reason = f"비밀값 의심: {', '.join(findings[:3])}"
        if reason:
            skipped.append(f"스킬 {name} ({reason})")
            state["skipped"][name] = changes["hashes"][name]  # Report only once.
            continue
        state["skipped"].pop(name, None)
        (REPO / "skills").mkdir(exist_ok=True)
        copy_tree(src, REPO / "skills" / name)
        paths.append(f"skills/{name}")
        state["skills"][name] = changes["hashes"][name]
        verb = "추가" if name in changes["new_skills"] else "수정"
        committed.append(f"스킬 {name} {verb}")
        labels_for_message.append(f"skill {name}")

    # --- CLAUDE.md ------------------------------------------------------------
    if changes["claude_md"]:
        md = TARGET / "CLAUDE.md"
        findings = scan_secrets([md])
        if findings:
            skipped.append(f"CLAUDE.md (비밀값 의심: {', '.join(findings[:3])})")
            state["skipped"]["CLAUDE.md"] = file_hash(md)  # Report only once.
        else:
            state["skipped"].pop("CLAUDE.md", None)
            shutil.copy2(md, REPO / "CLAUDE.md")
            paths.append("CLAUDE.md")
            state["claude_md"] = file_hash(md)
            committed.append("CLAUDE.md 수정")
            labels_for_message.append("CLAUDE.md")

    # --- Plugins (and the marketplaces they come from) -------------------------
    if changes["new_plugins"]:
        mp_listed = {line.split()[0] for line in read_list(REPO / "marketplaces.txt")}
        new_plugin_lines, new_mp_lines = [], []
        for pid in changes["new_plugins"]:
            mp = pid.rpartition("@")[2]
            if mp != OFFICIAL_MARKETPLACE and mp not in mp_listed:
                src = marketplace_source(mp)
                if not src:
                    skipped.append(f"플러그인 {pid} (마켓플레이스 {mp}의 출처를 알 수 없음)")
                    continue
                new_mp_lines.append(f"{mp} {src}")
                mp_listed.add(mp)
            new_plugin_lines.append(pid)
        if new_mp_lines:
            append_lines(REPO / "marketplaces.txt", new_mp_lines)
            paths.append("marketplaces.txt")
        if new_plugin_lines:
            # Keep machine-added plugins under one dedicated heading instead
            # of appending them below whatever comment happens to be last.
            ensure_section(REPO / "plugins.txt", AUTO_SYNC_SECTION)
            append_lines(REPO / "plugins.txt", new_plugin_lines)
            paths.append("plugins.txt")
            state["plugins_known"] = sorted(set(state["plugins_known"]) | set(new_plugin_lines))
            committed.extend(f"플러그인 {pid} 추가" for pid in new_plugin_lines)
            labels_for_message.extend(f"plugin {pid}" for pid in new_plugin_lines)

    if not paths:
        return [], skipped

    # Stage only our paths, then commit only those paths, so unrelated work in
    # the repo checkout is never swept into an automatic commit.
    git("add", "-A", "--", *paths)
    if git("diff", "--cached", "--quiet", "--", *paths).returncode == 0:
        return [], skipped  # Content was already identical in the repo.
    message = f"Auto-sync from {socket.gethostname()}: " + ", ".join(labels_for_message)
    r = git("commit", "-q", "-m", message, "--", *paths)
    if r.returncode != 0:
        skipped.append(f"commit 실패: {git_err(r)}")
        return [], skipped
    log(f"committed: {message}")
    return committed, skipped


def run_sync(state: dict) -> list[str]:
    """Pull, commit local changes, push. Returns user-facing (Korean) messages."""
    messages = []
    ok, changed, err = pull()
    if not ok:
        messages.append(f"저장소 pull 실패: {err}")
        log(f"pull failed: {err}")
    elif changed:
        log("pulled new commits")

    changes = detect(state)
    committed, skipped = commit_changes(changes, state) if has_changes(changes) else ([], [])
    messages.extend(f"push 보류: {s}" for s in skipped)

    if pending_commits() > 0:
        pushed, err = push(state)
        if pushed:
            label = ", ".join(committed) if committed else "대기 중이던 변경"
            messages.append(f"저장소에 push 완료: {label}")
            log("pushed")
        elif err != "cooldown":
            label = ", ".join(committed) if committed else "대기 중이던 변경"
            messages.append(f"commit은 했지만 push 실패({label}): {err}. "
                            "이 머신에 GitHub push 권한이 있는지 확인하세요.")
            log(f"push failed: {err}")
    return messages


# =============================================================================
# Repo -> machine
# =============================================================================

def install_plugins(deadline: float) -> list[str]:
    """Register marketplaces and install plugins listed in the repo but missing here."""
    messages = []
    if not shutil.which("claude"):
        log("'claude' CLI not found; skipping plugins")
        return messages
    known = known_marketplaces()
    wanted_mps = [(OFFICIAL_MARKETPLACE, OFFICIAL_MARKETPLACE_SOURCE)]
    for line in read_list(REPO / "marketplaces.txt"):
        name, _, src = line.partition(" ")
        if NAME_RE.match(name) and src.strip():
            wanted_mps.append((name, src.strip()))
    for name, src in wanted_mps:
        if name in known:
            continue
        ok, err = run_claude(["plugin", "marketplace", "add", src], PLUGIN_TIMEOUT)
        log(f"marketplace add {src}: {'ok' if ok else err}")

    # Only plugins the CLI really loads count as present. Plugins that exist
    # solely under plugins/synced/ (claude.ai sync) are not loaded by the CLI,
    # so skipping them here left them permanently missing (e.g. in cloud
    # sessions). Install them from the marketplace like any other plugin.
    have = installed_plugins()
    ignored = ignored_names()
    removed = removed_plugins()
    for pid in read_list(REPO / "plugins.txt"):
        if pid in have or pid in ignored or pid in removed or not PLUGIN_ID_RE.match(pid):
            continue
        if time.time() > deadline:
            messages.append(f"시간이 부족해 플러그인 {pid} 설치를 다음 세션으로 미뤘습니다")
            continue
        ok, err = run_claude(["plugin", "install", pid], PLUGIN_TIMEOUT)
        if ok:
            messages.append(f"플러그인 {pid} 설치 (다음 세션부터 적용)")
            log(f"plugin installed: {pid}")
        else:
            messages.append(f"플러그인 {pid} 설치 실패: {err}")
            log(f"plugin install failed: {pid}: {err}")

    # Uninstall every plugin of plugins-removed.txt that this machine still
    # has (user scope). Only ids that are really installed are touched, so a
    # normal session start makes no `claude` calls once the cleanup is done.
    for pid in sorted(removed & have):
        if time.time() > deadline:
            messages.append(f"시간이 부족해 플러그인 {pid} 제거를 다음 세션으로 미뤘습니다")
            continue
        ok, err = run_claude(["plugin", "uninstall", pid], PLUGIN_TIMEOUT)
        if ok:
            messages.append(f"플러그인 {pid} 제거 (plugins-removed.txt, 다음 세션부터 적용)")
            log(f"plugin uninstalled: {pid}")
        else:
            messages.append(f"플러그인 {pid} 제거 실패: {err}")
            log(f"plugin uninstall failed: {pid}: {err}")
    return messages


def install_hooks() -> None:
    """Add (or refresh) this tool's hooks in TARGET/settings.json.

    Hooks written here:
      * SessionStart / Stop  -> ccsync.py hook-start / hook-stop (two-way sync)
      * UserPromptSubmit     -> hooks/skill-router.py (keyword -> skill hint),
                                only when that file exists in the repo
      * Stop                 -> hooks/answer-guard.py (checks the final answer
                                against CLAUDE.md), only when the file exists
      * PostToolUse          -> hooks/comment-guard.py for Edit|Write|MultiEdit
                                (Korean code comments), only when it exists
      * SessionStart and     -> hooks/docs-guard.py (per-project ai-docs/
        PostToolUse (Write)     folder for work-product docs), only when it exists

    Existing settings and other hooks are preserved; only entries whose command
    contains one of OUR_MARKERS are replaced. Set CLAUDE_CONFIG_NO_HOOKS=1 to
    remove them instead.
    """
    path = TARGET / "settings.json"
    if path.exists():
        data = read_json(path, None)
        if not isinstance(data, dict):
            log("settings.json is not valid JSON; hooks not installed (file left untouched)")
            return
    else:
        data = {}
    original = json.dumps(data, sort_keys=True)

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}

    def without_ours(entries) -> list:
        """Drop the hook groups that this tool wrote earlier."""
        if not isinstance(entries, list):
            return []
        # A group is "ours" when any of its commands carries one of our
        # markers; such groups are dropped and re-added below, so repeated
        # installs never duplicate entries and stale paths get refreshed.
        return [e for e in entries
                if not any(marker in str(h.get("command", ""))
                           for marker in OUR_MARKERS
                           for h in (e.get("hooks") or []) if isinstance(h, dict))]

    script = shlex.quote(str(REPO / "ccsync.py"))
    router = REPO / ROUTER_HOOK
    answer_guard = REPO / ANSWER_GUARD_HOOK
    comment_guard = REPO / COMMENT_GUARD_HOOK
    docs_guard = REPO / DOCS_GUARD_HOOK

    def command(sub: str) -> str:
        # Guard against the repo having moved/been deleted: then do nothing.
        return f'f={script}; [ -f "$f" ] && exec python3 "$f" {sub}; exit 0'

    def script_command(path: Path) -> str:
        # Same guard as command(): if the repo (or the script) disappears, the
        # hook silently does nothing instead of failing on every event.
        return f'f={shlex.quote(str(path))}; [ -f "$f" ] && exec python3 "$f"; exit 0'

    def router_command() -> str:
        return script_command(router)

    start = without_ours(hooks.get("SessionStart"))
    stop = without_ours(hooks.get("Stop"))
    prompt = without_ours(hooks.get("UserPromptSubmit"))
    post = without_ours(hooks.get("PostToolUse"))
    if os.environ.get("CLAUDE_CONFIG_NO_HOOKS") != "1":
        start.append({"matcher": "startup|resume", "hooks": [{
            "type": "command", "command": command("hook-start"),
            "timeout": HOOK_START_BUDGET + 30, "statusMessage": "claude-config 동기화 중..."}]})
        stop.append({"hooks": [{
            "type": "command", "command": command("hook-stop"), "timeout": 90}]})
        if router.is_file():
            # Keyword matching is pure CPU work on the prompt text, so a short
            # timeout is enough; on timeout the prompt still goes through.
            prompt.append({"hooks": [{
                "type": "command", "command": router_command(), "timeout": 10}]})
        if answer_guard.is_file():
            # Reads the session transcript once per turn; even a long
            # transcript takes well under a second, so 15 s is generous. On
            # timeout the turn simply ends unchecked.
            stop.append({"hooks": [{
                "type": "command", "command": script_command(answer_guard), "timeout": 15}]})
        if comment_guard.is_file():
            # Scans only the text the tool just wrote: pure CPU work.
            post.append({"matcher": COMMENT_GUARD_MATCHER, "hooks": [{
                "type": "command", "command": script_command(comment_guard), "timeout": 10}]})
        if docs_guard.is_file():
            # SessionStart: mkdir plus one `git rev-parse`, well under a
            # second. PostToolUse: path checks only. On timeout nothing is
            # blocked; the session or tool result simply goes through.
            start.append({"matcher": "startup|resume", "hooks": [{
                "type": "command", "command": script_command(docs_guard), "timeout": 15}]})
            post.append({"matcher": DOCS_GUARD_MATCHER, "hooks": [{
                "type": "command", "command": script_command(docs_guard), "timeout": 10}]})
    for event, entries in (("SessionStart", start), ("Stop", stop),
                           ("UserPromptSubmit", prompt), ("PostToolUse", post)):
        if entries:
            hooks[event] = entries
        else:
            hooks.pop(event, None)
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)

    if json.dumps(data, sort_keys=True) != original:
        TARGET.mkdir(parents=True, exist_ok=True)
        write_json_atomic(path, data)
        log(f"hooks updated in {path}")


def install_permissions() -> None:
    """Merge the rules of permissions-deny.txt into permissions.deny.

    Only adds rules: deny rules the user wrote by hand (or that an earlier
    version of the repo listed) are kept, so removing a line from the repo
    file does NOT lift it on machines that already have it; edit
    ~/.claude/settings.json there. The file is rewritten only when a rule is
    actually missing, and an unreadable settings.json is left untouched.
    """
    if os.environ.get("CLAUDE_CONFIG_NO_DENY") == "1":
        return
    rules = read_list(PERMISSIONS_DENY)
    if not rules:
        return
    path = TARGET / "settings.json"
    data = read_json(path, None) if path.exists() else {}
    if not isinstance(data, dict):
        log("settings.json is not valid JSON; deny rules not installed (file left untouched)")
        return
    perms = data.get("permissions")
    if not isinstance(perms, dict):
        perms = {}
    deny = perms.get("deny")
    if not isinstance(deny, list):
        deny = []
    missing = [r for r in rules if r not in deny]
    if not missing:
        return
    perms["deny"] = deny + missing
    data["permissions"] = perms
    TARGET.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, data)
    log(f"deny rules added to {path}: {', '.join(missing)}")


def install_mcp_denied() -> None:
    """Merge the server names of mcp-denied.txt into deniedMcpServers.

    Each name becomes a {"serverName": name} entry. Like install_permissions(),
    this only adds: entries already in settings.json (hand-written ones, URL
    or command entries, names an earlier repo version listed) are kept in
    place, so removing a line from the repo file does NOT re-enable the server
    on machines that already deny it; edit ~/.claude/settings.json there. The
    file is rewritten only when a name is actually missing, and an unreadable
    settings.json is left untouched.
    """
    if os.environ.get("CLAUDE_CONFIG_NO_MCP_DENY") == "1":
        return
    names = read_list(MCP_DENIED)
    if not names:
        return  # No repo file (older checkout) or an empty list: nothing to do.
    path = TARGET / "settings.json"
    data = read_json(path, None) if path.exists() else {}
    if not isinstance(data, dict):
        log("settings.json is not valid JSON; denied MCP servers not installed "
            "(file left untouched)")
        return
    denied = data.get("deniedMcpServers")
    if not isinstance(denied, list):
        denied = []
    # Names already denied by a serverName entry; other entry shapes (serverUrl,
    # serverCommand) never count as covering a name.
    present = {e.get("serverName") for e in denied if isinstance(e, dict)}
    # dict.fromkeys drops duplicate lines of the repo file but keeps its order.
    missing = [n for n in dict.fromkeys(names) if n not in present]
    if not missing:
        return
    data["deniedMcpServers"] = denied + [{"serverName": n} for n in missing]
    TARGET.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, data)
    log(f"denied MCP servers added to {path}: {', '.join(missing)}")


def do_install(no_plugins: bool, deadline: float) -> list[str]:
    """Repo -> machine. Returns user-facing messages worth showing."""
    messages = []
    first_install = not STATE_FILE.exists()
    state = load_state()
    old = state.get("skills") or {}
    ignored = ignored_names()
    repo_sk = {n: p for n, p in skill_dirs(REPO / "skills").items() if n not in ignored}

    if first_install:
        # Remember what was already here and is not ours, so it is never
        # published automatically (see the "foreign" state key).
        pre_existing = [n for n in skill_dirs(TARGET / "skills")
                        if n not in repo_sk and n not in ignored]
        if pre_existing:
            state["foreign"] = sorted(set(state["foreign"]) | set(pre_existing))
            messages.append(
                f"이 머신에 원래 있던 스킬 {len(pre_existing)}개({', '.join(pre_existing[:5])}"
                f"{' 등' if len(pre_existing) > 5 else ''})는 자동 push에서 제외했습니다. "
                f"올리려면: python3 {REPO / 'ccsync.py'} add-skill <이름>")
    (TARGET / "skills").mkdir(parents=True, exist_ok=True)

    new_state: dict[str, str] = {}
    copied, restored, kept, pruned = [], [], [], []
    for name, src in repo_sk.items():
        dst = TARGET / "skills" / name
        src_hash = tree_hash(src)
        if dst.is_dir():
            local_hash = tree_hash(dst)
            if local_hash == src_hash:
                new_state[name] = src_hash
                continue  # Already identical.
            if name in old and local_hash != old[name]:
                # Edited here and not pushed yet: never overwrite user work.
                kept.append(name)
                new_state[name] = old[name]
                continue
        elif name in old:
            restored.append(name)  # Deleted locally but still in the repo.
        copy_tree(src, dst)
        copied.append(name)
        new_state[name] = src_hash

    # Skills this machine got from the repo earlier but the repo no longer has:
    # remove them locally, unless they were edited here.
    for name, digest in old.items():
        if name in repo_sk or name in ignored:
            continue  # Still managed, or not ours (never delete platform skills).
        dst = TARGET / "skills" / name
        if dst.is_dir() and tree_hash(dst) == digest:
            shutil.rmtree(dst)
            pruned.append(name)
        elif dst.is_dir():
            new_state[name] = digest  # Edited locally: keep it, it will be pushed.

    # CLAUDE.md
    md_state = state.get("claude_md")
    src_md, dst_md = REPO / "CLAUDE.md", TARGET / "CLAUDE.md"
    if src_md.is_file():
        src_hash, local_hash = file_hash(src_md), file_hash(dst_md)
        if local_hash == src_hash:
            md_state = src_hash
        elif local_hash and md_state and local_hash != md_state:
            messages.append("CLAUDE.md에 push되지 않은 수정이 있어 덮어쓰지 않았습니다")
        else:
            if local_hash and not md_state:
                backup = TARGET / f"CLAUDE.md.bak.{time.strftime('%Y%m%d%H%M%S')}"
                shutil.copy2(dst_md, backup)
                log(f"backed up existing CLAUDE.md -> {backup}")
            shutil.copy2(src_md, dst_md)
            md_state = src_hash
            if local_hash:
                messages.append("CLAUDE.md를 저장소 최신 내용으로 갱신했습니다")

    if not no_plugins:
        messages.extend(install_plugins(deadline))
    install_hooks()
    install_permissions()
    install_mcp_denied()

    state["skills"] = new_state
    state["claude_md"] = md_state
    state["plugins_known"] = sorted(set(state["plugins_known"])
                                    | set(read_list(REPO / "plugins.txt"))
                                    | removed_plugins())
    state["installed_head"] = head() if is_git_repo() else None
    save_state(state)

    log(f"install: {len(repo_sk)} skills ({len(copied)} copied), kept={kept}, "
        f"restored={restored}, pruned={pruned}")
    updated = [n for n in copied if n not in restored]
    if updated and old:  # Only worth telling on machines that were set up before.
        messages.append(f"저장소에서 받은 스킬 갱신: {', '.join(updated)} (다음 세션부터 적용)")
    if kept:
        messages.append(f"push되지 않은 수정이 있어 덮어쓰지 않은 스킬: {', '.join(kept)}")
    if restored:
        messages.append(f"로컬에서 지운 스킬을 저장소에서 다시 설치했습니다: {', '.join(restored)}. "
                        f"완전히 지우려면: python3 {REPO / 'ccsync.py'} remove-skill <이름>")
    if pruned:
        messages.append(f"저장소에서 삭제된 스킬을 이 머신에서도 지웠습니다: {', '.join(pruned)}")
    return messages


# =============================================================================
# Commands
# =============================================================================

def emit_hook_message(messages: list[str]) -> None:
    """Print hook JSON that shows `messages` to the user (nothing when empty)."""
    if messages:
        text = "claude-config: " + " / ".join(messages)
        print(json.dumps({"systemMessage": text}, ensure_ascii=False))


def cmd_install(args) -> int:
    for msg in do_install(args.no_plugins, time.time() + 3600):
        print(f"[claude-config] {msg}")
    return 0


def cmd_sync(_args) -> int:
    if not is_git_repo():
        print("이 폴더는 git 저장소가 아닙니다", file=sys.stderr)
        return 1
    state = load_state()
    messages = run_sync(state)
    save_state(state)
    for msg in messages or ["동기화할 변경이 없습니다"]:
        print(f"[claude-config] {msg}")
    return 0


def cmd_status(_args) -> int:
    state = load_state()
    changes = detect(state)
    print(f"repo:   {REPO}")
    print(f"target: {TARGET}")
    print(f"새 스킬:        {', '.join(changes['new_skills']) or '-'}")
    print(f"수정된 스킬:    {', '.join(changes['modified_skills']) or '-'}")
    print(f"로컬에서 삭제:  {', '.join(changes['deleted_skills']) or '-'} (자동 삭제 안 함)")
    print(f"CLAUDE.md 수정: {'예' if changes['claude_md'] else '아니오'}")
    print(f"새 플러그인:    {', '.join(changes['new_plugins']) or '-'}")
    if is_git_repo():
        print(f"push 대기 commit: {pending_commits()}")
    if state.get("push_fail"):
        print(f"마지막 push 실패: {state['push_fail'].get('error')}")
    print(f"log: {LOG_FILE}")
    return 0


def cmd_add_skill(args) -> int:
    """Explicitly publish a skill that auto-sync leaves alone (foreign/skipped)."""
    name = args.name
    if not NAME_RE.match(name) or not (TARGET / "skills" / name).is_dir():
        print(f"~/.claude/skills에 '{name}' 스킬이 없습니다", file=sys.stderr)
        return 1
    if name in ignored_names():
        print(f"'{name}'은 .syncignore에 있어 올릴 수 없습니다. 먼저 .syncignore에서 지우세요.",
              file=sys.stderr)
        return 1
    state = load_state()
    state["foreign"] = [n for n in state["foreign"] if n != name]
    state["skipped"].pop(name, None)
    state["skills"].pop(name, None)  # Forget any old hash so it is seen as new.
    if (REPO / "skills" / name).exists():
        state["skills"][name] = ""   # Repo has it already: force "modified".
    messages = run_sync(state)
    save_state(state)
    for msg in messages or ["변경 사항이 없습니다"]:
        print(f"[claude-config] {msg}")
    return 0


def cmd_remove_skill(args) -> int:
    name = args.name
    if not NAME_RE.match(name):
        print(f"잘못된 스킬 이름: {name}", file=sys.stderr)
        return 1
    state = load_state()
    if (REPO / "skills" / name).exists():
        pull()
        git("rm", "-r", "-q", "--", f"skills/{name}")
        r = git("commit", "-q", "-m", f"Remove skill {name}", "--", f"skills/{name}")
        if r.returncode != 0:
            print(f"commit 실패: {git_err(r)}", file=sys.stderr)
            return 1
        ok, err = push(state)
        print(f"저장소에서 삭제{' 후 push 완료' if ok else f' (push 실패: {err})'}")
    shutil.rmtree(TARGET / "skills" / name, ignore_errors=True)
    state["skills"].pop(name, None)
    save_state(state)
    print(f"이 머신에서 스킬 {name} 삭제. 다른 머신은 다음 세션 시작 때 지워집니다.")
    return 0


def cmd_remove_plugin(args) -> int:
    pid = args.id
    if not PLUGIN_ID_RE.match(pid):
        print(f"잘못된 플러그인 ID: {pid}", file=sys.stderr)
        return 1
    state = load_state()
    path = REPO / "plugins.txt"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True) if path.exists() else []
    remaining = [ln for ln in lines if ln.split("#", 1)[0].strip() != pid]
    if len(remaining) != len(lines):
        pull()
        path.write_text("".join(remaining), encoding="utf-8")
        git("add", "--", "plugins.txt")
        r = git("commit", "-q", "-m", f"Remove plugin {pid}", "--", "plugins.txt")
        if r.returncode != 0:
            print(f"commit 실패: {git_err(r)}", file=sys.stderr)
            return 1
        ok, err = push(state)
        print(f"plugins.txt에서 삭제{' 후 push 완료' if ok else f' (push 실패: {err})'}")
    # Remember it so this machine never re-adds it from a leftover install.
    state["plugins_known"] = sorted(set(state["plugins_known"]) | {pid})
    save_state(state)
    if shutil.which("claude"):
        ok, err = run_claude(["plugin", "uninstall", pid], PLUGIN_TIMEOUT)
        print("이 머신에서 제거" if ok else f"이 머신에서 제거 실패(이미 없을 수 있음): {err}")
    print("다른 머신에는 남아 있을 수 있으니 필요하면 각 머신에서 `claude plugin uninstall`하세요.")
    return 0


def cmd_hook_start(_args) -> int:
    deadline = time.time() + HOOK_START_BUDGET
    lock = Lock()
    if not lock.acquire():
        return 0  # Another session on this machine is already syncing.
    try:
        messages = []
        if is_git_repo():
            state = load_state()
            messages.extend(run_sync(state))
            save_state(state)
        messages.extend(do_install(False, deadline))
        emit_hook_message(messages)
    finally:
        lock.release()
    return 0


def cmd_hook_stop(_args) -> int:
    if not is_git_repo():
        return 0
    lock = Lock()
    if not lock.acquire():
        return 0
    try:
        state = load_state()
        # Fast path, no network: nothing changed locally and nothing to push.
        if not has_changes(detect(state)) and pending_commits() == 0:
            return 0
        messages = run_sync(state)
        save_state(state)
        emit_hook_message(messages)
    finally:
        lock.release()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync ~/.claude with the claude-config repo")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("install", help="repo -> this machine")
    p.add_argument("--no-plugins", action="store_true", help="skip marketplaces/plugins")
    p.set_defaults(func=cmd_install)
    sub.add_parser("sync", help="this machine -> repo (pull, commit, push)").set_defaults(func=cmd_sync)
    sub.add_parser("status", help="show pending local changes").set_defaults(func=cmd_status)
    p = sub.add_parser("add-skill", help="publish a skill that auto-sync leaves alone")
    p.add_argument("name")
    p.set_defaults(func=cmd_add_skill)
    p = sub.add_parser("remove-skill", help="delete a skill everywhere")
    p.add_argument("name")
    p.set_defaults(func=cmd_remove_skill)
    p = sub.add_parser("remove-plugin", help="remove a plugin from plugins.txt")
    p.add_argument("id")
    p.set_defaults(func=cmd_remove_plugin)
    sub.add_parser("hook-start", help="SessionStart hook").set_defaults(func=cmd_hook_start)
    sub.add_parser("hook-stop", help="Stop hook").set_defaults(func=cmd_hook_stop)
    args = parser.parse_args()

    is_hook = args.command.startswith("hook-")
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001 - hooks must never crash a session
        log(f"error in {args.command}: {exc!r}")
        if is_hook:
            emit_hook_message([f"동기화 중 오류가 났습니다(세션에는 영향 없음): {exc}"])
            return 0
        raise


if __name__ == "__main__":
    # On Windows the console/pipe encoding is often a legacy code page such as
    # cp949 (Korean). Messages from the `claude` CLI contain characters like
    # U+2718 that cp949 cannot encode, and a plain print() then raises
    # UnicodeEncodeError and aborts the whole install. Force UTF-8 output and
    # replace anything unencodable instead of crashing. reconfigure() exists on
    # the standard text streams since Python 3.7; guard it for odd stdout
    # replacements (e.g. when a harness swaps in a non-TextIOWrapper object).
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
