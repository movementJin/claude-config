#!/usr/bin/env bash
# =============================================================================
# install.sh - Install personal Claude Code configuration into ~/.claude
# =============================================================================
#
# What it installs (all sources live next to this script):
#   1. skills/<name>/   -> $TARGET/skills/<name>/   (personal skills)
#   2. CLAUDE.md        -> $TARGET/CLAUDE.md        (global instructions)
#   3. plugins.txt      -> `claude plugin install <plugin>@<marketplace>`
#
# Where it installs:
#   $TARGET defaults to "$CLAUDE_CONFIG_DIR" when set, otherwise "$HOME/.claude".
#
# Design rules:
#   - Idempotent: running it again simply refreshes everything to the repo state.
#   - Non-destructive: skills that are NOT in this repo are left untouched, and a
#     differing CLAUDE.md is backed up before it is overwritten.
#   - Never fatal: it is meant to run from a cloud environment's setup script,
#     and a failing setup script would stop the whole session from starting.
#     Therefore every step is guarded and the script always exits 0.
#
# Usage:
#   bash install.sh              # install skills + CLAUDE.md + plugins
#   bash install.sh --no-plugins # skip the plugin step (e.g. no `claude` CLI)
# =============================================================================

# Deliberately NOT using `set -e`: one failing step must not abort the others.
set -u

# Resolve the directory holding this script, so it works from any cwd
# (cloud setup scripts start in the directory that holds repo checkouts).
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Target Claude config directory (honours CLAUDE_CONFIG_DIR like Claude Code).
TARGET="${CLAUDE_CONFIG_DIR:-${HOME}/.claude}"

# Parse the single optional flag.
INSTALL_PLUGINS=1
if [ "${1:-}" = "--no-plugins" ]; then
  INSTALL_PLUGINS=0
fi

# Small logging helper; the prefix makes lines easy to find in setup logs.
log() { printf '[claude-config] %s\n' "$*"; }

log "source: ${SRC_DIR}"
log "target: ${TARGET}"

# -----------------------------------------------------------------------------
# Preferred path: delegate to ccsync.py
# -----------------------------------------------------------------------------
# ccsync.py does everything below, plus: it never overwrites local edits that
# were not pushed yet, records a state file used for auto-sync, removes skills
# that were deleted from the repo, and installs the SessionStart/Stop hooks
# that keep this machine and the repo in sync automatically.
# The plain-bash code further down is only a fallback for machines without
# python3 (no auto-sync there, just a one-way copy).
if command -v python3 >/dev/null 2>&1 && [ -f "${SRC_DIR}/ccsync.py" ]; then
  if [ "${INSTALL_PLUGINS}" -eq 1 ]; then
    python3 "${SRC_DIR}/ccsync.py" install || log "WARN: ccsync.py install failed"
  else
    python3 "${SRC_DIR}/ccsync.py" install --no-plugins || log "WARN: ccsync.py install failed"
  fi
  log "done"
  exit 0
fi
log "python3 not found: falling back to one-way copy (no auto-sync hooks)"

mkdir -p "${TARGET}/skills" || { log "cannot create ${TARGET}/skills; aborting"; exit 0; }

# -----------------------------------------------------------------------------
# 1. Skills
# -----------------------------------------------------------------------------
# Each skill directory is replaced as a whole, so files deleted from the repo
# also disappear from the target. Skills that exist only in the target
# (e.g. the claude.ai-synced "synced/" folder) are never touched.
skill_count=0
for skill_path in "${SRC_DIR}"/skills/*/; do
  # Guard against the literal glob when skills/ is empty.
  [ -d "${skill_path}" ] || continue
  name="$(basename "${skill_path}")"
  # Copy into a temp dir first, then swap, so a partial copy never replaces
  # a working skill.
  tmp="${TARGET}/skills/.${name}.tmp.$$"
  rm -rf "${tmp}"
  if cp -R "${skill_path%/}" "${tmp}"; then
    rm -rf "${TARGET}/skills/${name}"
    mv "${tmp}" "${TARGET}/skills/${name}"
    skill_count=$((skill_count + 1))
  else
    log "WARN: failed to copy skill ${name}"
    rm -rf "${tmp}"
  fi
done
log "skills installed: ${skill_count}"

# -----------------------------------------------------------------------------
# 2. Global instructions (CLAUDE.md)
# -----------------------------------------------------------------------------
if [ -f "${SRC_DIR}/CLAUDE.md" ]; then
  if [ -f "${TARGET}/CLAUDE.md" ] && ! cmp -s "${SRC_DIR}/CLAUDE.md" "${TARGET}/CLAUDE.md"; then
    # Keep the previous version, timestamped, before overwriting it.
    backup="${TARGET}/CLAUDE.md.bak.$(date +%Y%m%d%H%M%S)"
    cp "${TARGET}/CLAUDE.md" "${backup}" && log "backed up existing CLAUDE.md -> ${backup}"
  fi
  cp "${SRC_DIR}/CLAUDE.md" "${TARGET}/CLAUDE.md" && log "CLAUDE.md installed"
fi

# -----------------------------------------------------------------------------
# 3. Plugins (plugins.txt: one "plugin@marketplace" per line, '#' comments)
# -----------------------------------------------------------------------------
if [ "${INSTALL_PLUGINS}" -eq 1 ] && [ -f "${SRC_DIR}/plugins.txt" ]; then
  if ! command -v claude >/dev/null 2>&1; then
    log "WARN: 'claude' CLI not found; skipping plugins"
  else
    # The official marketplace must be known before installing from it.
    # `marketplace add` on an already-known marketplace just fails harmlessly.
    claude plugin marketplace add anthropics/claude-plugins-official >/dev/null 2>&1 || true

    # Read plugins.txt line by line, ignoring blank lines and comments.
    while IFS= read -r line || [ -n "${line}" ]; do
      plugin="$(printf '%s' "${line%%#*}" | tr -d '[:space:]')"
      [ -n "${plugin}" ] || continue
      # `timeout` keeps a hung network call from blocking session start.
      if timeout 120 claude plugin install "${plugin}" >/dev/null 2>&1; then
        log "plugin installed: ${plugin}"
      else
        log "WARN: plugin install failed (or already installed): ${plugin}"
      fi
    done < "${SRC_DIR}/plugins.txt"
  fi
fi

log "done"
# Always succeed so a cloud session can still start even if a step failed.
exit 0
