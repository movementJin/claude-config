# 멀티 기기 AI 개발 환경 통합 구성 가이드

> **대상 환경**: 데스크톱 PC 1대(Windows 11 Home, NAS와 같은 LAN) · 노트북 1대 · Synology DS220+ NAS 1대 · iPhone 1대  
> **구독 서비스**: Google AI Pro(Antigravity / Gemini) · Claude Max / Team(Claude Code)  
> **관련 저장소**: `movementJin/claude-config`(이 문서의 위치, 스킬·전역 지침·Hook), `movementJin/27-ds220`(NAS 구축 가이드와 `nas-bundle`)  
> **개정**: 2026-12-04. 실제 코드·설정·공식 문서와 대조해 고쳤습니다. 무엇을 어떻게 확인했는지는 [7장](#7-검토-기록-2026-12-04)에 있습니다.

이 문서는 **지금 동작하는 것**과 **앞으로 할 것**을 구분해 적습니다. "계획"이라고 표시한 항목은 아직 구현되지 않았습니다.

---

## 1. 목표와 설계 원칙

1. **한 IDE에서 두 에이전트 사용**: 데스크톱과 노트북 모두 하나의 IDE에서 Gemini(Antigravity)와 Claude(Claude Code)를 함께 쓴다.
2. **기기를 바꿔도 작업 이어가기**: 데스크톱, 노트북, iPhone 어디서든 작업을 이어간다.
3. **설정·스킬 단일화(SSOT)**: 모든 기기와 두 에이전트가 같은 스킬, 전역 지침, Hook을 쓴다.

**핵심 전략**

- **코드**: GitHub가 단일 진실 원천입니다. 주력 개발은 PC 로컬 SSD에서 하고, NAS는 24시간 켜 두는 원격 세션 허브로 씁니다.
- **맥락**: 기기 사이에 자동으로 옮겨지는 것은 Git에 커밋한 파일뿐입니다. 대화 기록과 자동 메모리는 기기마다 따로 남으므로, 이어받을 내용은 저장소 문서에 적습니다([축 2](#축-2-기기-간-작업-이어가기)).
- **스킬·전역 지침·Hook**: `claude-config` 저장소 한 곳에서 관리하고, Claude와 Antigravity가 같은 내용을 읽게 합니다.

---

## 2. 전체 구성

```text
                ┌──────────────────────────────────────────────┐
                │        GitHub (단일 진실 원천: SSOT)           │
                │  • 프로젝트 코드 (main / wip / agent 브랜치)    │
                │  • movementJin/claude-config (스킬·지침·Hook)  │
                └──────┬──────────────────┬──────────────┬─────┘
                       │ git / ccsync     │ git / ccsync │ git (수동 번들, 3단계에서 개선)
          ┌────────────▼──────┐   ┌───────▼─────────┐    │
          │ 데스크톱 PC (LAN)  │   │ 노트북 (외부)     │    │
          │ • Antigravity IDE │   │ • Antigravity IDE│    │
          │ • Claude Code     │   │ • Claude Code    │    │
          │ • 로컬 SSD 빌드    │   │ • Tailscale      │    │
          └────────┬──────────┘   └────────┬─────────┘    │
                   │ LAN                   │ Tailscale    │
                   ▼                       ▼              ▼
          ┌──────────────────────────────────────────────────────┐
          │           Synology DS220+ NAS (24시간 허브)            │
          │  • ai_claude       (tmux rc-claude, Remote Control)  │
          │  • ai_antigravity  (tmux rc-antigravity)             │
          │  • ai_codeserver   (Tailscale Serve HTTPS)           │
          │  • 야간 배치 / 장시간 에이전트 작업                      │
          └───────┬──────────────────────────────────┬───────────┘
                  │ 밖으로 나가는 HTTPS                │ Tailscale
                  ▼                                  │
          ┌────────────────────────────┐             │
          │ Anthropic / Google 중계 서버 │             │
          └───────┬────────────────────┘             │
                  │ HTTPS                            │
                  ▼                                  ▼
          ┌──────────────────────────────────────────────────────┐
          │                      iPhone                          │
          │  • Claude 앱 / claude.ai/code      (중계 서버 경유)    │
          │  • antigravity.google.com/r/...    (중계 서버 경유)    │
          │  • code-server                     (Tailscale 앱 필요)│
          └──────────────────────────────────────────────────────┘
```

Remote Control은 NAS가 iPhone과 직접 연결하는 방식이 아닙니다. NAS의 에이전트가 Anthropic·Google 서버로 나가는 연결을 열고, iPhone은 그 서버에 접속합니다. 그래서 Remote Control에는 Tailscale이 필요 없고, `code-server`에만 필요합니다.

### 기기별 역할

| 기기 | 주 역할 | 실행 환경 |
| :--- | :--- | :--- |
| **데스크톱 PC** | 주력 개발, 무거운 빌드, 대형 코드베이스 | Antigravity IDE + Claude Code(통합 터미널 또는 확장) |
| **노트북** | 외부에서 개발·리뷰 | Antigravity IDE + Claude Code + Tailscale |
| **DS220+ NAS** | 24시간 원격 세션, 장시간 에이전트 작업, 야간 배치 | `ai_claude`, `ai_antigravity`, `ai_codeserver`, 호스트의 `ai-rc.sh` |
| **iPhone** | 이동 중 지시, 진행 확인, 실행 승인 | Claude 앱, 브라우저, Tailscale 앱(`code-server`용) |

---

## 3. 설계의 세 축

### 축 1. 한 IDE에서 Gemini와 Claude 함께 쓰기

데스크톱과 노트북 모두 **Antigravity IDE**를 기본 IDE로 씁니다.

- **Gemini(Antigravity)**: IDE에 내장된 에이전트입니다.
- **Claude(Claude Code)**: 같은 IDE의 통합 터미널에서 `claude`를 실행하거나 Claude Code 확장을 씁니다.
- **교차 검증**: `~/.gemini/config/skills/claude-collab` 스킬로 Antigravity에서 Claude CLI를 불러 리뷰를 맡길 수 있습니다.

두 에이전트가 공유하는 것은 **프로젝트 폴더의 파일**뿐입니다. 대화 맥락은 에이전트마다 따로입니다. 그래서 다음 두 가지를 지킵니다.

- **같은 폴더를 동시에 고치게 하지 않습니다.** 한쪽이 작성하면 다른 쪽은 리뷰만 맡깁니다. 둘 다 동시에 써야 하면 `git worktree`로 작업 폴더를 나눕니다.
- **넘겨줄 맥락은 파일로 남깁니다.** 에이전트를 바꿀 때는 `HANDOFF.md`나 계획 문서를 읽게 합니다.

외부·모바일에서는 NAS에 만든 **세 창 구성**을 씁니다.

| 창 | 주소 | 용도 | 필요한 것 |
| :--- | :--- | :--- | :--- |
| 1 | `code-server` (Tailscale Serve HTTPS) | 코드·diff·로그 확인 | 기기에 Tailscale |
| 2 | `https://claude.ai/code` 또는 Claude 앱 | `rc-claude` 제어 | Claude 로그인 |
| 3 | `https://antigravity.google.com/r/...` | `rc-antigravity` 제어 | Google 로그인 |

---

### 축 2. 기기 간 작업 이어가기

> **주의**: 데스크톱이 NAS와 같은 LAN에 있어도 **NAS의 SMB 공유 폴더 위에서 IDE나 에이전트를 직접 돌리지 않습니다.**  
> SMB 위에서는 `git` 인덱스, `node_modules`, 파일 감시, 잠금 처리가 느리고 파일이 깨질 위험이 있습니다.

| 작업 유형 | 방식 | 방법 |
| :--- | :--- | :--- |
| **메인 개발·무거운 빌드** | PC 로컬 SSD + Git | 자리를 옮기기 전에 `wip/<기기명>`이나 기능 브랜치에 push하고, 다른 기기에서 pull합니다 |
| **장시간 에이전트 작업·모바일 지시·가벼운 개발** | NAS 상시 세션 | PC를 꺼도 NAS 컨테이너에서 세션이 유지됩니다. NAS 쪽 작업은 `agent/<에이전트>/...` 브랜치에 쌓입니다 |
| **외부에서 데스크톱 성능이 필요할 때** | 데스크톱에서 Remote Control 실행 | 데스크톱에서 `claude remote-control`을 띄워 두고 노트북·iPhone으로 지시합니다. 꺼져 있으면 NAS에서 Wake-on-LAN으로 깨웁니다(4단계, 계획) |
| **NAS가 꺼졌거나 닿지 않을 때** | Claude 클라우드 세션 | `cloud-setup-script.sh`를 환경의 Setup script에 넣어 두면 클라우드 세션에도 같은 스킬·지침이 설치됩니다 |

**데스크톱에 SSH로 붙는 방식은 기본 경로로 삼지 않습니다.** 이유는 세 가지입니다.

- Tailscale SSH 서버는 Linux와 macOS에서만 동작합니다. Windows 데스크톱은 대상이 될 수 없습니다.
- Antigravity의 Remote-SSH는 Windows 호스트에 연결할 때 실패한다는 사용자 보고가 있습니다(공식 문서가 아닌 포럼 글).
- Windows 11 Home에는 원격 데스크톱 호스트 기능이 없습니다.

SSH가 꼭 필요하면 데스크톱의 WSL2 안에 `sshd`를 띄우고 Tailscale 주소로 접속합니다.

#### 맥락을 잃지 않는 방법

- **저장소에 적습니다.** `docs/plans/`(`writing-plans` 산출물)나 `HANDOFF.md`를 커밋해 두면 기기를 옮기거나 에이전트를 바꿔도 이어서 작업할 수 있습니다.
- **대화 기록은 기기를 넘어가지 않습니다.** Claude Code의 세션 기록은 그 기기의 `~/.claude/projects/`에만 있습니다.
- **자동 메모리도 동기화되지 않습니다.** `~/.claude/projects/<경로>/memory/`는 `ccsync` 대상이 아니고, 폴더 경로별로 따로 저장됩니다. 오래 남겨야 할 사실은 프로젝트의 `AGENTS.md`나 문서에 적습니다.

---

### 축 3. 모든 환경에서 같은 스킬·전역 지침·Hook

#### 1) 현재 상태

| 대상 | 동기화 방식 | 방향 |
| :--- | :--- | :--- |
| PC의 Claude Code | `claude-config`의 `ccsync.py` (Hook이 자동 실행) | 양방향, 자동 |
| PC의 Antigravity | 수동 관리 (`~/.gemini/GEMINI.md`, `~/.gemini/config/rules/`, `~/.gemini/config/skills/`) | 없음 |
| NAS의 두 에이전트 | `27 ds220/tools/sync_skills.py`로 번들 생성 → NAS에 복사 → `setup/step12-skills.sh` | 단방향, 수동 |

`claude-config` 저장소의 내용은 다음과 같습니다.

- `skills/`: 개인 스킬 31개 → `~/.claude/skills/`
- `CLAUDE.md`: 전역 지침(한국어 응답, 스킬 우선 적용, 영문 코드 주석, 의도별 라우팅 표) → `~/.claude/CLAUDE.md`
- `plugins.txt` / `marketplaces.txt`: 플러그인 56개, 추가 마켓플레이스 6곳
- `hooks/`
  - `skill-router.py` (`UserPromptSubmit`): 프롬프트 키워드로 추천 스킬을 문맥에 넣음
  - `answer-guard.py` (`Stop`): 한국어 응답, "사용한 스킬" 줄, 💡 알림 검사
  - `comment-guard.py` (`PostToolUse`): 새로 쓴 코드 주석의 한글 검출
- `ccsync.py`: `SessionStart`와 `Stop` Hook으로 pull과 push를 자동 수행 (Windows, Linux 지원)

#### 2) 통합 계획 (미구현)

**스킬: 복사하지 않고 등록합니다.**

- Antigravity의 전역 스킬 위치는 `~/.gemini/config/skills/`입니다. `~/.agents/skills`는 전역 위치가 아니며, `.agents/skills`는 프로젝트 단위에서만 읽힙니다.
- `~/.gemini/config/skills.json`에 다른 폴더를 등록하면 Antigravity가 그 폴더를 직접 읽습니다. NAS가 이미 쓰는 방식입니다(`/config/skills`).
- PC에서는 이 파일에 `~/.claude/skills`의 **절대 경로**를 적습니다. Antigravity는 `~`를 확장하지 않으므로 `ccsync.py install`이 기기마다 이 파일을 만들게 합니다.

  ```json
  { "entries": [ { "path": "<이 기기의 홈 절대 경로>/.claude/skills" } ] }
  ```

- 구현 전에 시험할 것: 이 PC의 `~/.claude/skills`에는 `~/.agents/skills`로 가는 심볼릭 링크와 `synced/`, `.trash` 폴더가 섞여 있습니다. Antigravity가 이들을 어떻게 읽는지 확인하고, 필요하면 `exclude`로 뺍니다. 링크를 못 읽으면 `~/.gemini/config/skills/`로 복사하는 방식으로 바꿉니다.

**전역 지침: `GEMINI.md`를 덮어쓰지 않습니다.**

- 원본은 `CLAUDE.md` 하나이고, Antigravity 쪽은 변환한 결과를 받기만 합니다(단방향).
- 변환은 `27 ds220/tools/sync_skills.py`의 `transform_global_rules()`를 가져와 씁니다.
- 결과는 `~/.gemini/config/rules/` 아래 **별도 파일**로 둡니다. 첫 줄에 관리 표식을 넣어 손으로 쓴 파일과 구분합니다.
- 이 PC에는 손으로 쓴 `~/.gemini/GEMINI.md`와 `~/.gemini/config/rules/`의 `global-policy.md`, `skill-orchestration.md`가 이미 있습니다. 변환 결과와 겹치는 규칙은 한쪽으로 정리합니다.

**동기화 시점: Antigravity 세션에서도 돌게 합니다.**

- 지금은 Claude 세션의 Hook만 `ccsync`를 실행합니다. Antigravity만 쓴 날에는 설정이 갱신되지 않습니다.
- Antigravity는 `~/.gemini/config/hooks.json`을 지원합니다. `SessionStart`에 `ccsync.py hook-start`를 겁니다.

**가드 Hook: 그대로는 연결되지 않습니다(선택).**

- Antigravity Hook의 이벤트는 `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`입니다. `UserPromptSubmit`은 없습니다.
- 입출력 JSON의 필드 이름과 도구 이름이 Claude Code와 다릅니다. `comment-guard.py` 등을 쓰려면 입력을 바꿔 주는 어댑터가 필요합니다.
- 플러그인에 넣은 Hook이 IDE에서 실행되지 않는다는 사용자 보고가 있습니다. 의존하기 전에 IDE와 CLI 양쪽에서 시험합니다.

**프로젝트 규칙: `AGENTS.md` 하나로 통일합니다.**

- 공통 규칙은 프로젝트 루트의 `AGENTS.md`에 둡니다.
- `CLAUDE.md`는 첫 줄에 `@AGENTS.md`를 적어 불러옵니다. `nas-bundle/repo-template`이 이미 이 방식입니다.
- Antigravity는 작업 폴더에서 저장소 루트까지 올라가며 각 단계의 `AGENTS.md`, `GEMINI.md`, `.agents/`를 읽습니다. 하위 폴더의 `AGENTS.md`는 읽지 않습니다.

**NAS: 자동 pull 대신 승격 브랜치를 씁니다.**

- 지금의 수동 번들 복사는 사람이 내용을 확인하는 관문 역할을 합니다. NAS의 에이전트는 자동 모드로 24시간 돌기 때문에 이 관문이 중요합니다.
- `main`을 그대로 자동 pull하면, 어느 PC 세션이든 자동 push한 스킬과 지침이 검토 없이 NAS에 들어갑니다.
- 그래서 NAS는 직접 승격한 `nas-stable` 브랜치만 받습니다. 키는 읽기 전용 Deploy Key를 씁니다.
- 받은 내용은 그대로 복사하지 않고 `step12-skills.sh`의 검증(줄바꿈, 매니페스트 해시, uid 1000 쓰기, 지침 변환)을 거쳐 반영합니다.
- NAS에는 `answer-guard`를 넣지 않습니다. 무인 배치의 턴을 다시 돌리게 만들기 때문입니다.
- 구현 전에 확인할 것: DSM 호스트에 `git`이 있는지 확인합니다. 없으면 Git Server 패키지를 설치하거나 일회용 컨테이너에서 pull합니다.

**기기별 제외는 `.syncignore`로 할 수 없습니다.**

- `.syncignore`는 저장소 전체에 적용됩니다. 지금은 `session-start-hook` 한 줄만 있습니다.
- NAS에서 빼는 스킬(`jetson-inference-mem-tune`, `remembering-conversations`)은 `sync_skills.py`의 `EXCLUDE_SKILLS`가 처리합니다. 통합할 때는 대상별 제외 목록을 따로 둡니다.

---

## 4. 알려진 문제

### NAS의 Claude 자동 이어가기가 동작하지 않을 가능성

- **현상(예상)**: `ai-rc start`, `restart`, `boot`가 이전 세션을 이어가지 못하고 항상 새 세션으로 시작합니다.
- **원인**: `nas-bundle/bin/ai-rc.sh`는 `claude remote-control --name ... --spawn=same-dir --capacity 8 --continue`를 실행합니다. 공식 문서에 따르면 `--continue`는 `--spawn`, `--capacity`와 함께 쓸 수 없습니다.
- **확인 상태**: NAS에서 확인하지 않았습니다. `tools/test_step13.sh`는 명령 문자열만 검사하는 모의 시험이라 이 문제를 잡지 못합니다.
- **NAS에서 확인하는 방법**: `ai-rc restart claude`를 실행한 뒤 `ai-rc attach claude`로 화면을 봅니다. `[ai-rc] claude resume failed; starting a new session`이 보이면 이어가기가 실패한 것입니다.
- **설계상 제약**: 플래그를 고쳐도 둘을 함께 얻을 수는 없습니다. `--continue`는 세션 하나만 되살리고 그 세션이 끝나면 종료합니다. 여러 세션을 받는 서버 모드(`--capacity`)와 이어가기 중 하나를 골라야 합니다.
- **현재 권장**: 서버 모드를 유지하고, 이어가기는 `HANDOFF.md`와 Git 브랜치에 맡깁니다. 스크립트는 이번 개정에서 고치지 않았습니다.

Antigravity의 이어가기(`agy --remote-control -c`)는 이 문제와 관계없습니다.

---

## 5. 단계별 로드맵

### 0단계: NAS 13단계 마무리 (먼저)

- [4장](#4-알려진-문제)의 방법으로 Claude 이어가기 동작을 확인하고, 서버 모드와 이어가기 중 하나를 정합니다.
- 수동 검증이 끝나면 DSM **제어판 → 작업 스케줄러 → 부팅 시**에 `/bin/bash /volume1/docker/ai_workspace/bin/ai-rc.sh boot`를 `root`로 등록합니다. `BUILD-STATUS.md`의 13단계 2부에 해당합니다.

### 1단계: 노트북에 `claude-config`와 Tailscale 연결

먼저 확인할 것:

- **Python 설치**: Windows에 Python이 없으면 `python3`가 Microsoft Store 안내 프로그램으로 연결됩니다. 이때 `install.sh`는 경고만 남기고 `done`으로 끝나며 아무것도 설치하지 않습니다.
- **GitHub 인증**: 자동 push는 그 기기에서 저장소에 쓸 수 있어야 동작합니다.

```bash
# On the laptop (Git Bash on Windows)
python3 --version   # must print a version, not open the Microsoft Store
git clone https://github.com/movementJin/claude-config.git
bash claude-config/install.sh
python3 claude-config/ccsync.py status   # confirms the install actually ran
```

- 데스크톱, 노트북, iPhone 모두 Tailscale에 로그인합니다.
- Team 요금제 계정으로 Remote Control을 쓰려면 Owner가 관리자 설정에서 먼저 켜야 합니다.
- **기대 효과**: 데스크톱과 노트북의 Claude 스킬, 전역 지침, 플러그인, Hook이 같아집니다.

### 2단계: Antigravity를 `claude-config`에 연결 (핵심, 계획)

[축 3의 통합 계획](#2-통합-계획-미구현)을 `ccsync.py install`에 넣습니다.

1. `~/.gemini/config/skills.json` 생성 (심볼릭 링크 시험을 먼저 합니다)
2. 변환한 전역 지침을 `~/.gemini/config/rules/`의 별도 파일로 기록
3. `~/.gemini/config/hooks.json`의 `SessionStart`에 `ccsync.py hook-start` 등록

- **기대 효과**: 스킬이나 지침을 한 번 고치면 PC 2대의 두 에이전트에 반영됩니다.

### 3단계: NAS를 승격 브랜치 방식으로 전환 (계획)

1. `claude-config`에 `nas-stable` 브랜치를 만들고, 검토한 커밋만 올립니다.
2. NAS 호스트에 읽기 전용 Deploy Key로 저장소를 받습니다.
3. 받은 내용을 `step12-skills.sh`의 검증을 거쳐 반영하는 작업을 작업 스케줄러에 등록합니다.

구현 전까지는 지금의 절차를 그대로 씁니다.

```bash
# PC: export skills and filtered rules into nas-bundle/
python -I tools/sync_skills.py
# NAS (after copying nas-bundle): install and check
sudo bash ~/nas-bundle/setup/step12-skills.sh
```

### 4단계: 외부에서 데스크톱 쓰기 (선택, 계획)

- 데스크톱에 Wake-on-LAN을 켜고 NAS에서 깨우는 명령을 준비합니다.
- 데스크톱에서 `claude remote-control`(필요하면 Antigravity의 원격 제어)을 띄웁니다.
- SSH가 필요하면 WSL2의 `sshd`를 씁니다. Tailscale SSH는 Windows에서 쓸 수 없습니다.

---

## 6. 운영 시 주의사항

### 민감 정보

- `ccsync.py`는 `.pem`, `.key`, `.p12`, `.pfx`, `.pyc` 파일을 올리지 않습니다.
- API 키, 토큰, 개인 키처럼 보이는 내용이 든 스킬이나 5MB가 넘는 스킬은 push하지 않고 한 번 알려 줍니다.
- `.credentials.json`, `projects/`, `history.jsonl`, `keys/`는 처음부터 동기화 대상이 아닙니다.

### Git 브랜치

- 자리를 옮기기 전에 push합니다. 미완성 작업은 `wip/desktop`, `wip/laptop` 같은 브랜치에 둡니다.
- 같은 저장소의 작업 폴더가 데스크톱, 노트북, NAS 세 곳에 있습니다. NAS의 에이전트 작업은 `agent/<에이전트>/...` 브랜치로 구분됩니다.

### DS220+ 자원

- 실제 한도는 전체 RAM 18GB가 아니라 컨테이너별 설정입니다. `ai_claude`와 `ai_antigravity`는 각각 4GB, `ai_codeserver`는 2GB입니다.
- 세 컨테이너 모두 CPU 1번 코어 하나를 나눠 씁니다(`cpuset: "1"`). 0번 코어는 DSM용입니다.
- Claude 세션 하나는 약 150~400MB를 씁니다. `--capacity 8`이면 최대 3.2GB로 4GB 한도에 가깝습니다.
- `--spawn=same-dir`에서는 여러 세션이 작업 폴더 하나를 공유해 편집이 충돌할 수 있습니다. 동시에 여러 세션을 쓸 계획이면 `AI_RC_CLAUDE_CAPACITY`를 2~3으로 낮추거나 `AI_RC_CLAUDE_SPAWN=worktree`를 검토합니다.
- 사용량은 `sudo /usr/local/bin/docker stats --no-stream`으로 확인합니다.

### Remote Control의 한계

- Claude 구독 로그인이 필요합니다. API 키로는 쓸 수 없습니다.
- 서버 모드는 네트워크가 약 10분 끊기면 프로세스가 종료됩니다. `ai-rc status`로 확인하고 `ai-rc restart claude`로 다시 띄웁니다.
- `claude remote-control --continue`는 서버가 멈춘 뒤 약 4시간 안에만 동작합니다([4장](#4-알려진-문제)의 제약도 함께 봅니다).
- Antigravity는 재시작하면 `/r/...` 주소와 호스트명이 새로 발급됩니다. `ai-rc url antigravity`로 새 주소를 확인합니다.
- 사용 한도는 계정 단위입니다. 데스크톱, 노트북, NAS의 세션이 같은 한도를 나눠 씁니다.

---

## 7. 검토 기록 (2026-12-04)

초안을 실제 코드와 설정, 공식 문서에 대조해 다음을 고쳤습니다.

| # | 초안의 서술 | 확인한 사실 | 근거 |
| :--- | :--- | :--- | :--- |
| 1 | NAS Claude는 `--capacity 8`로 자동 이어가기 | `--continue`는 `--spawn`, `--capacity`와 병용 불가 | Claude Code 공식 문서, `ai-rc.sh` |
| 2 | 데스크톱에 Tailscale SSH 구성 | Tailscale SSH 서버는 Linux·macOS만 지원 | Tailscale 공식 문서 |
| 3 | `.syncignore`가 API 키와 기기 전용 스킬을 막음 | `.syncignore`에는 `session-start-hook`만 있음. 비밀 차단은 `ccsync.py`, NAS 제외는 `EXCLUDE_SKILLS` | 두 저장소의 코드 |
| 4 | Antigravity 스킬 대상은 `~/.agents/skills` 또는 `~/.gemini/config/skills` | 전역 위치는 `~/.gemini/config/skills/`. `skills.json`으로 외부 폴더 등록 가능 | Antigravity 공식 문서 |
| 5 | 18GB RAM이라 여유 | 한도는 컨테이너별 4GB·2GB와 CPU 코어 1개 | `docker-compose.yml` |
| 6 | 두 에이전트의 컨텍스트가 실시간 공유됨 | 공유되는 것은 파일뿐 | 동작 구조 |
| 7 | 노트북은 clone 후 `install.sh`만 실행 | Python이 없으면 설치 없이 `done`으로 끝남 | `install.sh` |
| 8 | NAS가 iPhone과 HTTPS로 직접 연결 | 중계 서버 경유. `code-server`는 Tailscale 필요 | Claude Code 공식 문서, `docker-compose.yml` |

### 확인하지 않은 것

- NAS에서 `--continue` 조합이 실제로 어떻게 실패하는지 (문서 기준 판단)
- Antigravity Remote-SSH의 Windows 호스트 실패 (포럼 보고 기준)
- `skills.json`이 심볼릭 링크 스킬 폴더를 읽는지
- DSM 호스트의 `git` 사용 가능 여부

### 참고 문서

- [Claude Code Remote Control](https://code.claude.com/docs/en/remote-control.md)
- [Tailscale SSH](https://tailscale.com/docs/features/tailscale-ssh)
- [Antigravity Customization discovery](https://antigravity.google/docs/customization-discovery)
- [Antigravity Hooks](https://antigravity.google/docs/hooks)
- [Antigravity Skills](https://antigravity.google/docs/skills)
- [Antigravity Remote-SSH Windows 호스트 실패 보고](https://discuss.ai.google.dev/t/remote-ssh-fails-to-connect-to-windows-remote-host-hardcoded-bash-script-expects-unix-environment/133897)
