#!/usr/bin/env bash
# =============================================================================
# setup-antigravity.sh - Prepare a PC so Claude Code can delegate work to the
#                        Antigravity CLI (`agy`, Gemini) through the plugin
#                        antigravity@antigravity-for-claude-code.
# =============================================================================
#
# Usage (run as your normal user, NOT with sudo, from the claude-config clone):
#   bash scripts/setup-antigravity.sh            # check  : report only, change nothing
#   bash scripts/setup-antigravity.sh install    # install: install what is missing
#
# What "install" does, in order:
#   1. Refuses native Windows shells (Git Bash / MSYS / Cygwin). The plugin's
#      headless `agy -p` calls can hang there, so Windows must use WSL.
#   2. Installs Claude Code with the official installer when `claude` is missing.
#   3. Installs the Antigravity CLI with the official installer when `agy` is missing.
#   4. Runs this repo's install.sh, which registers the plugin marketplace from
#      marketplaces.txt and installs every plugin in plugins.txt (the
#      Antigravity plugin included), plus skills, CLAUDE.md and the sync hooks.
#   5. Checks that `agy` is signed in (`agy models`). Signing in needs a browser
#      and a person, so the script cannot do it; it tells you to run `agy` once.
#   6. Runs the plugin's own read-only doctor.sh when everything above is ready.
#   7. Turns on "remoteControlAtStartup" in ~/.claude/settings.json, so every
#      Claude Code session started on this PC can be continued from the Claude
#      phone app or claude.ai/code (Remote Control). Skip with
#      AGY_SETUP_NO_REMOTE_CONTROL=1. Only this PC's user settings change.
#
# Output:
#   - Every line is also written to ~/.claude/logs/setup-antigravity-<time>.log
#   - The last line is always an end marker that says OK or NEEDS ACTION.
#   - Exit code: 0 = ready, 1 = something still needs your action, 2 = refused.
#
# Design notes:
#   - `set -euo pipefail` stops on unexpected errors. Checks whose failure is an
#     expected answer ("is agy installed?") are written as `if` tests so they do
#     not trip `set -e`.
#   - Check mode never writes anything except its own log file.
#   - Re-running is safe: every install step is skipped when already done.
# =============================================================================

set -euo pipefail

# -----------------------------------------------------------------------------
# Arguments
# -----------------------------------------------------------------------------
MODE="${1:-check}"
case "${MODE}" in
  check|install) ;;
  -h|--help)
    sed -n '2,35p' "$0"
    exit 0
    ;;
  *)
    echo "사용법: bash $0 [check|install]" >&2
    exit 2
    ;;
esac

# Directory of the claude-config clone (this script lives in <repo>/scripts/).
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Plugin id exactly as listed in plugins.txt.
PLUGIN_ID="antigravity@antigravity-for-claude-code"

# Official installers (from each product's own documentation).
AGY_INSTALL_URL="https://antigravity.google/cli/install.sh"
CLAUDE_INSTALL_URL="https://claude.ai/install.sh"

# -----------------------------------------------------------------------------
# Logging: mirror all output into a timestamped log file.
# -----------------------------------------------------------------------------
LOG_DIR="${HOME}/.claude/logs"
mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/setup-antigravity-$(date +%Y%m%d-%H%M%S).log"
# Process substitution keeps stdout/stderr on screen while appending to the log.
exec > >(tee -a "${LOG_FILE}") 2>&1

# NEEDS_ACTION collects human follow-ups; a non-empty list means exit code 1.
NEEDS_ACTION=()

say()  { printf '[setup-antigravity] %s\n' "$*"; }
ok()   { printf '  ✓ %s\n' "$*"; }
miss() { printf '  ✗ %s\n' "$*"; }
need() { NEEDS_ACTION+=("$*"); }

# finish prints the summary and the end marker, then exits with the right code.
finish() {
  echo
  if [ "${#NEEDS_ACTION[@]}" -eq 0 ]; then
    say "준비 완료. 이 PC에서 Claude Code를 열고 /antigravity:setup 으로 한 번 더 확인하세요."
    say "로그: ${LOG_FILE}"
    say "=== 끝: OK (mode=${MODE}) ==="
    exit 0
  fi
  say "남은 작업:"
  local item
  for item in "${NEEDS_ACTION[@]}"; do
    printf '  - %s\n' "${item}"
  done
  say "로그: ${LOG_FILE}"
  say "=== 끝: NEEDS ACTION (mode=${MODE}) ==="
  exit 1
}

# Make user-level install locations visible to this run. The official
# installers usually put binaries in ~/.local/bin, which a fresh shell may
# not have on PATH yet.
export PATH="${HOME}/.local/bin:${HOME}/bin:${PATH}"

say "mode=${MODE}, repo=${REPO_DIR}"

# -----------------------------------------------------------------------------
# Step 1. Platform and user
# -----------------------------------------------------------------------------
say "1/7 실행 환경 확인"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    miss "Windows 셸(Git Bash 등)에서는 지원하지 않습니다. agy 헤드리스 호출이 멈추는 문제가 있습니다."
    say "WSL(Ubuntu) 터미널에서 다시 실행하세요: wsl → cd ~/claude-config → bash scripts/setup-antigravity.sh"
    say "=== 끝: REFUSED (mode=${MODE}) ==="
    exit 2
    ;;
  Linux)
    if grep -qi microsoft /proc/version 2>/dev/null; then
      ok "WSL (Linux)"
    else
      ok "Linux"
    fi
    ;;
  Darwin) ok "macOS" ;;
  *) ok "$(uname -s) (확인되지 않은 OS, 계속 진행)" ;;
esac

# Installing as root would put agy, the plugin and the sign-in under /root,
# where the normal user's Claude Code never looks.
if [ "$(id -u)" -eq 0 ] && [ "${AGY_SETUP_ALLOW_ROOT:-0}" != "1" ]; then
  miss "root(sudo)로 실행했습니다. 설치가 /root 아래로 들어가 평소 계정에서 보이지 않습니다."
  say "sudo 없이 다시 실행하세요. (컨테이너처럼 root가 맞는 환경이면 AGY_SETUP_ALLOW_ROOT=1)"
  say "=== 끝: REFUSED (mode=${MODE}) ==="
  exit 2
fi

for tool in git curl python3; do
  if command -v "${tool}" >/dev/null 2>&1; then
    ok "${tool}"
  else
    miss "${tool} 없음"
    need "${tool}을(를) 설치하세요 (예: sudo apt install ${tool})"
  fi
done
# Without these the later steps cannot work; stop early with clear guidance.
if [ "${#NEEDS_ACTION[@]}" -gt 0 ]; then
  finish
fi

# -----------------------------------------------------------------------------
# Step 2. Claude Code CLI
# -----------------------------------------------------------------------------
say "2/7 Claude Code CLI"
if command -v claude >/dev/null 2>&1; then
  ok "claude $(claude --version 2>/dev/null | head -1 || echo '(버전 확인 실패)')"
elif [ "${MODE}" = "install" ]; then
  say "claude가 없어 공식 설치 스크립트로 설치합니다: ${CLAUDE_INSTALL_URL}"
  curl -fsSL "${CLAUDE_INSTALL_URL}" | bash
  hash -r
  if command -v claude >/dev/null 2>&1; then
    ok "claude 설치됨"
  else
    miss "claude 설치 후에도 PATH에서 찾지 못했습니다"
    need "새 터미널을 열어 claude --version 이 되는지 확인한 뒤 이 스크립트를 다시 실행하세요"
    finish
  fi
else
  miss "claude 없음 (install 단계에서 설치합니다)"
  need "bash scripts/setup-antigravity.sh install"
fi

# -----------------------------------------------------------------------------
# Step 3. Antigravity CLI (agy)
# -----------------------------------------------------------------------------
say "3/7 Antigravity CLI (agy)"
if command -v agy >/dev/null 2>&1; then
  ok "agy $(agy --version 2>/dev/null | head -1 || echo '(버전 확인 실패)')"
elif [ "${MODE}" = "install" ]; then
  say "agy가 없어 공식 설치 스크립트로 설치합니다: ${AGY_INSTALL_URL}"
  curl -fsSL "${AGY_INSTALL_URL}" | bash
  hash -r
  if command -v agy >/dev/null 2>&1; then
    ok "agy 설치됨"
  else
    miss "agy 설치 후에도 PATH에서 찾지 못했습니다"
    need "새 터미널을 열어 agy --version 이 되는지 확인한 뒤 이 스크립트를 다시 실행하세요"
  fi
else
  miss "agy 없음 (install 단계에서 설치합니다)"
  need "bash scripts/setup-antigravity.sh install"
fi

# -----------------------------------------------------------------------------
# Step 4. Plugin (through this repo's install.sh)
# -----------------------------------------------------------------------------
say "4/7 Claude Code 플러그인 ${PLUGIN_ID}"
plugin_installed() {
  # `claude plugin list` prints "  > <id>" for every installed plugin.
  command -v claude >/dev/null 2>&1 \
    && claude plugin list 2>/dev/null | grep -qF "${PLUGIN_ID}"
}
if plugin_installed; then
  ok "플러그인 설치됨"
elif [ "${MODE}" = "install" ] && command -v claude >/dev/null 2>&1; then
  say "claude-config install.sh 실행 (스킬, CLAUDE.md, 플러그인 목록 전체를 반영합니다)"
  # install.sh never fails on purpose (it also runs in cloud setup scripts),
  # so success is judged by checking the plugin list afterwards.
  bash "${REPO_DIR}/install.sh"
  if plugin_installed; then
    ok "플러그인 설치됨"
  else
    miss "install.sh 뒤에도 플러그인이 보이지 않습니다"
    need "claude plugin marketplace add yuting0624/antigravity-for-claude-code 와 claude plugin install ${PLUGIN_ID} 를 직접 실행해 오류를 확인하세요 (기록: ~/.claude/.claude-config-sync.log)"
  fi
else
  miss "플러그인 없음 (install 단계에서 설치합니다)"
  if [ "${MODE}" = "check" ]; then
    need "bash scripts/setup-antigravity.sh install"
  fi
fi

# -----------------------------------------------------------------------------
# Step 5. agy sign-in
# -----------------------------------------------------------------------------
say "5/7 agy 로그인 확인 (agy models)"
AGY_READY=0
if command -v agy >/dev/null 2>&1; then
  # `agy models` needs a valid sign-in and the network; `timeout` keeps a
  # stuck sign-in prompt from hanging the script.
  if timeout 90 agy models >/dev/null 2>&1; then
    ok "로그인됨 (모델 목록 조회 성공)"
    AGY_READY=1
  else
    miss "모델 목록을 가져오지 못했습니다 (로그인 전이거나 네트워크 문제)"
    need "터미널에서 agy 를 한 번 실행해 Google 로그인을 마친 뒤(종료: /exit) 이 스크립트를 다시 실행하세요"
  fi
else
  miss "agy가 없어 건너뜁니다"
fi

# -----------------------------------------------------------------------------
# Step 6. Plugin doctor (read-only)
# -----------------------------------------------------------------------------
say "6/7 플러그인 자체 점검 (doctor.sh, 읽기 전용)"
DOCTOR=""
if [ -d "${HOME}/.claude/plugins/cache/antigravity-for-claude-code" ]; then
  # Several versions can sit side by side in the cache; take the newest.
  DOCTOR="$(find "${HOME}/.claude/plugins/cache/antigravity-for-claude-code" \
    -path '*/scripts/doctor.sh' 2>/dev/null | sort -V | tail -1)"
fi
if [ "${AGY_READY}" -eq 1 ] && [ -n "${DOCTOR}" ]; then
  if bash "${DOCTOR}"; then
    ok "doctor 통과"
  else
    miss "doctor가 문제를 보고했습니다 (위 출력 참고)"
    need "위 doctor 출력의 ✗ 항목을 해결하세요 (플러그인 문서: docs/TROUBLESHOOTING.md)"
  fi
else
  say "  (agy 로그인과 플러그인 설치가 끝나야 실행합니다. 건너뜀)"
fi

# -----------------------------------------------------------------------------
# Step 7. Remote Control at startup (user settings of this PC only)
# -----------------------------------------------------------------------------
say "7/7 Remote Control 자동 연결 (remoteControlAtStartup)"
SETTINGS="${HOME}/.claude/settings.json"
# Prints "true", "false" or "unset"; "invalid" when settings.json is not JSON.
rc_state() {
  python3 - "${SETTINGS}" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
except FileNotFoundError:
    print("unset"); sys.exit(0)
except ValueError:
    print("invalid"); sys.exit(0)
value = data.get("remoteControlAtStartup") if isinstance(data, dict) else None
print("unset" if value is None else str(bool(value)).lower())
PY
}
RC="$(rc_state)"
if [ "${AGY_SETUP_NO_REMOTE_CONTROL:-0}" = "1" ]; then
  say "  (AGY_SETUP_NO_REMOTE_CONTROL=1: 건너뜀, 현재 값=${RC})"
elif [ "${RC}" = "true" ]; then
  ok "이미 켜져 있음"
elif [ "${RC}" = "invalid" ]; then
  miss "${SETTINGS}가 올바른 JSON이 아니라 건드리지 않았습니다"
  need "${SETTINGS}의 JSON 오류를 고친 뒤 다시 실행하세요"
elif [ "${MODE}" = "install" ]; then
  # Merge the single key; every other setting (hooks, plugins, permissions)
  # is preserved. Written to a temp file first, then moved into place.
  python3 - "${SETTINGS}" <<'PY'
import json, os, sys, tempfile
path = sys.argv[1]
try:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
except FileNotFoundError:
    data = {}
data["remoteControlAtStartup"] = True
os.makedirs(os.path.dirname(path), exist_ok=True)
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".settings.", suffix=".tmp")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")
os.replace(tmp, path)
PY
  ok "켰습니다 (다음에 시작하는 세션부터 휴대폰·웹 앱에 나타납니다)"
else
  miss "꺼져 있음 (현재 값=${RC}, install 단계에서 켭니다)"
fi

finish
