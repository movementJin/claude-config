#!/usr/bin/env bash
# =============================================================================
# sync-from-local.sh - Copy this machine's ~/.claude skills/CLAUDE.md INTO the repo
# =============================================================================
#
# The reverse of install.sh. Run it on the machine where you edit or add
# skills, then review `git status` / `git diff` and commit + push, so that
# every other machine and cloud session picks up the change.
#
# It mirrors $SOURCE/skills/* into ./skills/, except the "synced/" folder,
# which holds skills that claude.ai syncs on its own (anthropic-skills:*) and
# must not be duplicated into this repo.
# =============================================================================

set -euo pipefail

# Repo root = directory of this script.
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Source Claude config directory (same resolution rule as install.sh).
SOURCE="${CLAUDE_CONFIG_DIR:-${HOME}/.claude}"

echo "[sync] from ${SOURCE} -> ${REPO_DIR}"

# Rebuild ./skills from scratch so skills removed locally are removed here too.
rm -rf "${REPO_DIR}/skills"
mkdir -p "${REPO_DIR}/skills"
for skill_path in "${SOURCE}"/skills/*/; do
  [ -d "${skill_path}" ] || continue
  name="$(basename "${skill_path}")"
  # Skip the claude.ai-managed folder.
  [ "${name}" = "synced" ] && continue
  cp -R "${skill_path%/}" "${REPO_DIR}/skills/${name}"
done

# Global instructions.
if [ -f "${SOURCE}/CLAUDE.md" ]; then
  cp "${SOURCE}/CLAUDE.md" "${REPO_DIR}/CLAUDE.md"
fi

echo "[sync] done. Review with: git -C '${REPO_DIR}' status"
