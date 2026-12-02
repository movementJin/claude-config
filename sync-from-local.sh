#!/usr/bin/env bash
# =============================================================================
# sync-from-local.sh - Push this machine's skill/CLAUDE.md/plugin changes
# =============================================================================
#
# Thin wrapper around `ccsync.py sync`, kept for backwards compatibility.
#
# Unlike the original version (which rebuilt ./skills from ~/.claude/skills
# and could silently delete skills that other machines had added), the sync
# is now safe:
#   - it pulls the latest repo first (rebase), so it is never behind remote;
#   - it only adds or updates what actually changed on this machine since the
#     last install, detected through ~/.claude/.claude-config-state.json;
#   - it never deletes anything from the repo (use `ccsync.py remove-skill`);
#   - it refuses to push skills that look like they contain secrets.
#
# Normally you do not need to run this: the Stop hook installed by install.sh
# runs the same sync automatically after every Claude Code turn.
# =============================================================================

set -euo pipefail

# Repo root = directory of this script.
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec python3 "${REPO_DIR}/ccsync.py" sync
