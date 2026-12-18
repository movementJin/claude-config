# claude-config

개인 Claude Code 설정(스킬, 전역 지침 `CLAUDE.md`, 플러그인 목록)을 한곳에서 관리하는 저장소입니다.
이 PC의 세션, Anthropic 클라우드 세션, 다른 PC, **새 Claude 계정**까지 같은 설정을 쓸 수 있게 하고,
**어디서 스킬이나 플러그인을 설치하든 자동으로 이 저장소에 push**합니다.

## 구성

| 경로 | 내용 |
| :--- | :--- |
| `skills/` | 개인 스킬 → `~/.claude/skills/`로 설치 |
| `CLAUDE.md` | 전역 지침 → `~/.claude/CLAUDE.md` |
| `plugins.txt` | 설치할 플러그인 목록 (`이름@마켓플레이스`). 매 세션 컨텍스트를 줄이려고 꼭 쓰는 것만 둡니다 |
| `plugins-removed.txt` | **모든 머신에서 제거**할 플러그인 목록. 설치 때 지우고, 남아 있어도 `plugins.txt`에 다시 올리지 않습니다 |
| `permissions-deny.txt` | 모든 머신의 `~/.claude/settings.json` `permissions.deny`에 넣을 차단 규칙 (아래 참고) |
| `mcp-denied.txt` | 모든 머신의 `~/.claude/settings.json` `deniedMcpServers`에 넣을 MCP 서버 이름 (아래 참고) |
| `marketplaces.txt` | 공식이 아닌 마켓플레이스 목록 (`이름 출처`), 자동 관리 |
| `ccsync.py` | 양방향 동기화 도구 (설치, 자동 push, 삭제) |
| `hooks/skill-router.py` | 프롬프트 키워드로 추천 스킬을 알려 주는 UserPromptSubmit hook (아래 참고) |
| `hooks/answer-guard.py` | 최종 답변이 `CLAUDE.md` 규칙을 지켰는지 검사하는 Stop hook (아래 참고) |
| `hooks/comment-guard.py` | 새로 쓴 코드 주석의 한글을 찾는 PostToolUse hook (아래 참고) |
| `hooks/docs-guard.py` | 작업 산출물 md를 프로젝트의 `ai-docs/` 한 곳에 모으는 SessionStart·PostToolUse hook (아래 참고) |
| `check-skill-routes.py` | `CLAUDE.md` 매핑 표와 skill-router 규칙이 일치하고 모두 설치돼 있는지 점검 |
| `install.sh` | 설치 진입점. `ccsync.py install`을 실행하고, python3가 없으면 단순 복사 |
| `sync-from-local.sh` | 수동 동기화 (`ccsync.py sync`와 같음) |
| `cloud-setup-script.sh` | 클라우드 환경의 **Setup script** 칸에 넣을 내용 |
| `scripts/setup-antigravity.sh` | 이 PC에서 Antigravity CLI(`agy`) 협업을 쓰도록 점검·설치 (아래 참고) |

## 자동 동기화 동작

`install.sh`를 한 번 실행하면 그 머신의 `~/.claude/settings.json`에 hook 일곱 개가 등록됩니다.
이미 설치된 머신은 다음 세션 시작(SessionStart 동기화) 때 새 hook이 자동으로 추가됩니다.

| 시점 | 하는 일 |
| :--- | :--- |
| **세션 시작** (SessionStart) | 저장소 pull → 이 머신에서 바뀐 것 push → 저장소 내용 설치 |
| **응답이 끝날 때마다** (Stop) | 로컬 변경 검사(네트워크 없이 약 0.1초) → 변경이 있을 때만 pull·commit·push |
| **응답이 끝날 때마다** (Stop) | `hooks/answer-guard.py`가 최종 답변의 한국어 여부·"사용한 스킬" 줄·💡 알림을 검사하고, 어기면 다시 쓰게 함 |
| **프롬프트를 보낼 때마다** (UserPromptSubmit) | `hooks/skill-router.py`가 프롬프트 키워드로 작업 의도를 찾아 추천 스킬을 Claude 문맥에 넣음 |
| **파일을 고칠 때마다** (PostToolUse: Edit·Write·MultiEdit) | `hooks/comment-guard.py`가 새로 쓴 코드 주석에 한글이 있으면 영문으로 고치라고 알림 |
| **세션 시작** (SessionStart) | `hooks/docs-guard.py`가 프로젝트 루트에 `ai-docs/` 폴더를 만들고 경로를 Claude 문맥에 알림 |
| **새 파일을 만들 때마다** (PostToolUse: Write) | `hooks/docs-guard.py`가 `ai-docs/` 밖에 새로 만든 작업 산출물 md를 옮기라고 알림 |

### 스킬 자동 추천 (skill-router)
`CLAUDE.md`의 "의도별 기본 매핑" 지침은 Claude가 스스로 판단해 따르므로 빠질 수 있습니다.
skill-router hook은 하네스가 매 프롬프트마다 실행하므로, 예를 들어 "소스코드를 분석해줘"라고 하면
`code-modernization:modernize-map` 같은 추천이 항상 문맥에 들어갑니다. 최종 적용 여부는 Claude가 판단하고,
쓰지 않으면 이유를 밝히도록 `CLAUDE.md`에 적어 두었습니다.

- 규칙은 `hooks/skill-router.py`의 `RULES` 표에 있습니다. `CLAUDE.md` 매핑 표를 고치면 이 표도 함께 고치세요.
- 고친 뒤에는 `python3 check-skill-routes.py`로 점검하세요. 다음을 확인하고, 문제가 있으면 exit 1로 끝납니다.
  - 정규식 오류
  - 설치되지 않은 스킬(플러그인 삭제·비활성화·이름 변경)
  - 두 표의 스킬 목록 불일치
- Claude Code에 내장된 스킬(`simplify`, `security-review` 등)은 디스크에 파일이 없어 스크립트의 `BUILTIN_SKILLS`에 직접 적어 둡니다.
- `/명령`으로 시작하는 프롬프트, 일치하는 키워드가 없는 프롬프트에는 아무것도 넣지 않습니다.
- 끄려면 환경변수 `CLAUDE_SKILL_ROUTER=0`을 설정하거나 `/hooks`에서 비활성화하세요.
- 오류가 나도 항상 exit 0으로 끝나 프롬프트를 막지 않습니다.

### 전역 지침 검사 (answer-guard, comment-guard)
`CLAUDE.md`의 규칙 가운데 스크립트로 판단할 수 있는 것만 하네스가 직접 검사합니다. 긴 세션, 특히 서브에이전트
결과가 돌아오는 턴은 사용자 프롬프트가 없어 skill-router가 실행되지 않고, 이때 답변이 영어로 흘러간 적이 있어 만들었습니다.

**answer-guard (Stop)** — 메인 세션의 턴이 끝날 때마다 transcript에서 이번 턴을 다시 구성해 검사합니다.

| 검사 | 기준 | 건너뛰는 경우 |
| :--- | :--- | :--- |
| 한국어 답변 | 코드 블록·인라인 코드·URL·경로를 뺀 뒤, 한글이 든 단어 비율이 35% 미만이면 위반 | 단어가 12개 미만, 사용자의 마지막 프롬프트에 한글이 없고 영문이 많을 때 |
| "사용한 스킬" 줄 | 최종 답변 마지막 8줄 안에 "사용한 스킬"(또는 "사용 스킬")이 있어야 함. Skill 도구로 부른 스킬 이름도 답변에 있어야 함 | 도구를 쓰지 않은 턴의 200자 미만 짧은 답변 |
| 💡 알림 | Skill 도구를 쓴 턴이면 답변 어딘가에 💡가 있어야 함 | Skill 도구를 쓰지 않은 턴 |

- 위반하면 `{"decision":"block"}`으로 턴을 이어 가게 하고, 이유를 받은 Claude가 최종 답변만 다시 씁니다.
- 연속으로 두 번 막지 않습니다(`stop_hook_active`면 통과). 무한 반복이 생기지 않습니다.
- 이번 세션 transcript(61턴)로 재현해 보니 영어 답변은 모두 0%, 한국어 답변은 표가 많은 경우에도 47% 이상이었습니다.
- 끄려면 환경변수 `CLAUDE_ANSWER_GUARD=0`.

**comment-guard (PostToolUse)** — Edit·Write·MultiEdit 직후, 방금 쓴 텍스트의 주석만 추출해 한글을 찾습니다.

- 확장자로 언어를 정합니다(C/C++/C#/Java/JS/TS/Go/Rust, Python, 셸, PowerShell, SQL, XAML/XML, 배치 등). `.md`·`.txt`·`.json` 같은 문서는 검사하지 않습니다.
- 문자열 리터럴 안의 한글(UI 문구 등)은 문제 삼지 않습니다. Python docstring은 주석으로 봅니다.
- Edit에서 `old_string`에 이미 있던 주석 줄은 제외하므로, 기존 레거시 한글 주석 옆을 고쳐도 경고가 나지 않습니다.
- 편집을 되돌리지는 않고, 해당 주석을 Claude에게 알려 바로 고치게 합니다.
- 끄려면 환경변수 `CLAUDE_COMMENT_GUARD=0`.

**docs-guard (SessionStart, PostToolUse: Write)** — 계획·설계·리뷰·분석·보고·메모 같은 작업 산출물 md를 프로젝트마다 한 폴더에 모읍니다. 규칙은 `CLAUDE.md`의 "작업 산출물 문서 관리"에 있습니다.

- **세션 시작**: 프로젝트 루트(git 최상위 폴더, 아니면 작업 폴더)에 `ai-docs/plans·specs·reviews·analysis·reports·notes`를 만듭니다.
  - 빈 폴더만 만들기 때문에 git 작업 트리는 바뀌지 않습니다.
  - 루트가 `/`, 홈 폴더, `~/.claude` 안이면 만들지 않습니다.
- **새 md 파일 생성**: `ai-docs/` 밖에 새로 만든 md가 있으면 옮기라고 알립니다. 다음 경우는 알리지 않습니다.
  - 덮어쓰기
  - 프로젝트 밖의 파일(scratchpad, `/tmp` 등)
  - `CLAUDE.md`·`SKILL.md`·`README.md`·`CHANGELOG.md` 같은 규칙 파일과 표준 문서
  - `skills/`·`commands/`·`agents/`·`.claude/`·`.github/` 아래 파일
  - `_workspace/` 아래 파일(humanize-korean 플러그인이 실행할 때마다 남기는 중간 결과)
- 편집을 되돌리지는 않습니다. 사용자가 직접 지정한 위치나 프로젝트 자체 문서라면 Claude가 그대로 둡니다.
- 끄려면 환경변수 `CLAUDE_DOCS_GUARD=0`. 폴더 이름을 바꾸려면 `CLAUDE_AI_DOCS_DIR=이름`.

세 hook 모두 내부 오류가 나면 exit 0으로 조용히 통과하므로 세션을 막지 않습니다.

자동으로 push되는 것:
- `~/.claude/skills/`에 새로 추가하거나 수정한 스킬
- `~/.claude/CLAUDE.md` 수정
- `claude plugin install`(또는 `/plugin`)로 user 범위에 설치한 플러그인과 그 마켓플레이스
- claude.ai **플러그인 메뉴**로 설치한 플러그인 (공식 마켓플레이스나 이미 등록된 다른 마켓플레이스에 같은 플러그인이 있을 때. 어디에도 없는 플러그인(예: `humanizer`)은 claude.ai 동기화로만 들어옵니다)
- 기기에서 새로 찾은 플러그인은 `plugins.txt` 맨 끝의 "Added automatically by ccsync" 섹션에 추가됩니다

### 플러그인 줄이기와 차단 규칙
- 플러그인마다 스킬·에이전트·명령 목록이 **모든 세션**의 컨텍스트를 차지합니다. 2026-12-13에 63개를 22개로 줄였고, 요청으로 8개를 되살려 지금은 30개입니다.
- 빼낸 33개는 `plugins-removed.txt`에 있고, 각 머신은 다음 세션 시작 때 자동으로 제거합니다. 다시 쓰려면 그 줄을 `plugins.txt`로 옮기세요.
- claude.ai 계정의 플러그인 메뉴에서 켠 것(`@synced`로 보이는 것)은 CLI로 지워지지 않습니다. claude.ai 플러그인 설정에서 꺼야 합니다.
- `permissions-deny.txt`의 규칙(`.env` 읽기, `rm -rf`, `git push --force`)은 모델 판단과 상관없이 Claude Code가 막습니다. 규칙은 추가만 하므로, 줄을 지워도 이미 들어간 머신에서는 풀리지 않습니다. 끄려면 `CLAUDE_CONFIG_NO_DENY=1`.
- `mcp-denied.txt`의 MCP 서버(지금은 로그인하지 않은 claude.ai 커넥터와 플러그인 서버)는 설치할 때 `deniedMcpServers`에 `{"serverName": "이름"}`으로 들어가 꺼집니다. 이름은 `claude mcp list`에 나오는 그대로 쓰고, URL로는 막지 않습니다(같은 URL을 쓰는 로그인된 커넥터까지 꺼지기 때문). 같은 서비스가 여러 플러그인에 있으면 플러그인마다 한 줄씩 넣어야 합니다. 추가만 하므로 줄을 지워도 이미 들어간 머신에서는 풀리지 않습니다. 끄려면 `CLAUDE_CONFIG_NO_MCP_DENY=1`.

### 안전장치
- **자동으로 삭제하지 않습니다.** 로컬에서 스킬 폴더를 지워도 저장소에는 남고, 다음 세션에 다시 설치됩니다.
  완전히 지우려면 `python3 ccsync.py remove-skill <이름>`을 쓰세요. 플러그인은 `remove-plugin <ID>`입니다.
- API 키, 토큰, 개인 키처럼 보이는 내용이 들어 있거나 5MB가 넘는 스킬은 push하지 않고 한 번만 알려 줍니다.
- push되지 않은 로컬 수정은 설치할 때 덮어쓰지 않습니다.
- 처음 설치할 때 그 머신에 원래 있던 스킬은 자동 push 대상에서 뺍니다. 클라우드 기본 스킬 같은 것이 섞여 올라가지 않게 하기 위해서입니다.
  올리고 싶으면 `python3 ccsync.py add-skill <이름>`을 쓰세요.
- `.syncignore`에 적은 스킬 이름이나 플러그인 ID는 push하지도, 설치하지도 않습니다. 예: 클라우드 기본 스킬 `session-start-hook`.
- 같은 스킬을 두 곳에서 동시에 고치면 **나중에 push한 쪽**이 남습니다. 이전 내용은 git 기록에 있습니다.
- 동기화 오류가 나도 세션은 그대로 진행됩니다. 기록은 `~/.claude/.claude-config-sync.log`에 남습니다.

### push 권한이 필요합니다
자동 push는 그 머신에서 이 저장소에 쓸 수 있어야 동작합니다.

| 머신 | 방법 |
| :--- | :--- |
| 이 PC (NAS) | 저장소 전용 SSH Deploy key (`~/.claude/keys/claude-config-deploy`) |
| 다른 PC | 평소 쓰는 GitHub 인증, 또는 그 PC용 Deploy key를 따로 등록 |
| 클라우드 세션 | 세션을 만들 때 **이 저장소를 함께 선택**하면 push 가능. 선택하지 않으면 그 세션에서 설치한 것은 push되지 않음 |

push할 수 없으면 commit만 해 두고 한 번 알려 준 뒤, 30분 간격으로 다시 시도합니다.

## Antigravity(agy) 협업

Claude Code가 Antigravity CLI(`agy`, Gemini)에 일을 맡기고 결과를 검증하는 구성입니다.
커뮤니티 플러그인 [`antigravity@antigravity-for-claude-code`](https://github.com/yuting0624/antigravity-for-claude-code)를 씁니다.

| 구성 요소 | 위치 |
| :--- | :--- |
| 플러그인과 마켓플레이스 | `plugins.txt`, `marketplaces.txt` (모든 머신에 설치됨) |
| 위임 기준, 검증, 인계 문서 기록 규칙 | `CLAUDE.md`의 "Antigravity(agy) 협업" 절 |
| 스킬 추천 ("안티그라비티", "agy" 키워드) | `hooks/skill-router.py` |
| PC 준비 | `scripts/setup-antigravity.sh` |

### 새 PC 준비 (PC마다 한 번)
Windows는 **WSL(Ubuntu) 터미널**에서 실행합니다. Git Bash 같은 Windows 셸은 `agy` 헤드리스 호출이 멈추는 문제가 있어 스크립트가 거부합니다.
`sudo` 없이 평소 계정으로 실행합니다.

```bash
cd ~/claude-config && git pull && bash scripts/setup-antigravity.sh           # 점검만 (아무것도 바꾸지 않음)
cd ~/claude-config && git pull && bash scripts/setup-antigravity.sh install   # 없는 것 설치
```

- `install`은 없는 것만 설치합니다: Claude Code CLI, `agy`(공식 설치 스크립트), 이 저장소의 `install.sh`(플러그인 포함).
- **Google 로그인은 사람이 해야 합니다.** 스크립트가 안내하면 터미널에서 `agy`를 한 번 실행해 로그인하고 다시 실행하세요.
- 마지막 단계로 그 PC의 `remoteControlAtStartup`을 켭니다. 그 PC에서 시작한 모든 세션이 휴대폰·웹의 Claude 앱에 나타나 이어 쓸 수 있습니다. 원하지 않으면 `AGY_SETUP_NO_REMOTE_CONTROL=1`.
- 준비가 끝나면 플러그인의 `doctor.sh`(읽기 전용)까지 돌립니다. 마지막 줄은 `=== 끝: OK ===` 또는 `NEEDS ACTION`이고, 로그는 `~/.claude/logs/setup-antigravity-*.log`에 남습니다.
- 종료 코드: 0 준비 완료, 1 사람이 할 일이 남음, 2 실행 거부(root, Windows 셸, 잘못된 인자).

### 쓰는 곳
- **되는 곳**: 그 PC의 Claude Code(터미널, 데스크톱 앱 로컬 세션). Windows에서는 WSL 안의 `claude`로 쓰고, 휴대폰·다른 PC에서는 Remote Control로 그 세션을 이어 씁니다.
- **안 되는 곳**: 클라우드 세션. 플러그인은 설치되지만 `agy` 로그인이 없으므로 `CLAUDE.md` 규칙에 따라 위임하지 않습니다. 시작할 때 "agy not on PATH" 경고가 한 줄 나오는 것은 정상입니다.
- 다른 PC에서 이어 갈 때는 git push/pull과 프로젝트의 인계 문서를 씁니다. `agy` 대화 기록과 백그라운드 작업은 그 PC에만 남습니다.

### 끄기
- 세션마다 주입되는 위임 정책: `/plugin configure antigravity@antigravity-for-claude-code`에서 `coding_policy`를 `off`
- 프롬프트별 위임 권유: 같은 곳에서 `delegation_nudge`를 `off`
- 플러그인 전체: `python3 ccsync.py remove-plugin antigravity@antigravity-for-claude-code`

## 사용법

### 클라우드 세션
환경 설정의 **Setup script**에 `cloud-setup-script.sh` 내용을 넣어 두면 새 세션마다 자동으로 설치됩니다.

### 새 PC나 새 컨테이너
```bash
git clone https://github.com/movementJin/claude-config.git
bash claude-config/install.sh
```

### 수동 명령
```bash
python3 ccsync.py status                # what would be pushed
python3 ccsync.py sync                  # push now
python3 ccsync.py add-skill <name>      # publish a skill auto-sync leaves alone
python3 ccsync.py remove-skill <name>   # delete a skill everywhere
python3 ccsync.py remove-plugin <id>    # drop a plugin from plugins.txt
CLAUDE_CONFIG_NO_HOOKS=1 python3 ccsync.py install   # uninstall the hooks
```

## 넣지 않는 것
- `~/.claude/skills/synced/`: claude.ai가 직접 동기화하는 `anthropic-skills:*`
- `.credentials.json`, `projects/`(메모리), `history.jsonl`, `keys/` 등 계정이나 개인 정보
- `.env`, `*.pem`, `*.key` 파일, `node_modules`, `__pycache__`

## 라이선스 참고
일부 스킬은 외부에서 가져온 것입니다(`mcp-builder`, `skill-creator`, `prompt-master`는 폴더 안의 LICENSE, `design-doc-mermaid`는 MIT).
저장소를 공개할 때는 각 라이선스 고지를 유지하세요.
