# claude-config

개인 Claude Code 설정(스킬, 전역 지침 `CLAUDE.md`, 플러그인 목록)을 한곳에서 관리하는 저장소입니다.
이 PC의 세션, Anthropic 클라우드 세션, 다른 PC, **새 Claude 계정**까지 같은 설정을 쓸 수 있게 하고,
**어디서 스킬이나 플러그인을 설치하든 자동으로 이 저장소에 push**합니다.

## 구성

| 경로 | 내용 |
| :--- | :--- |
| `skills/` | 개인 스킬 → `~/.claude/skills/`로 설치 |
| `CLAUDE.md` | 전역 지침 → `~/.claude/CLAUDE.md` |
| `plugins.txt` | 설치할 플러그인 목록 (`이름@마켓플레이스`) |
| `marketplaces.txt` | 공식이 아닌 마켓플레이스 목록 (`이름 출처`), 자동 관리 |
| `ccsync.py` | 양방향 동기화 도구 (설치, 자동 push, 삭제) |
| `hooks/skill-router.py` | 프롬프트 키워드로 추천 스킬을 알려 주는 UserPromptSubmit hook (아래 참고) |
| `install.sh` | 설치 진입점. `ccsync.py install`을 실행하고, python3가 없으면 단순 복사 |
| `sync-from-local.sh` | 수동 동기화 (`ccsync.py sync`와 같음) |
| `cloud-setup-script.sh` | 클라우드 환경의 **Setup script** 칸에 넣을 내용 |

## 자동 동기화 동작

`install.sh`를 한 번 실행하면 그 머신의 `~/.claude/settings.json`에 hook 세 개가 등록됩니다.

| 시점 | 하는 일 |
| :--- | :--- |
| **세션 시작** (SessionStart) | 저장소 pull → 이 머신에서 바뀐 것 push → 저장소 내용 설치 |
| **응답이 끝날 때마다** (Stop) | 로컬 변경 검사(네트워크 없이 약 0.1초) → 변경이 있을 때만 pull·commit·push |
| **프롬프트를 보낼 때마다** (UserPromptSubmit) | `hooks/skill-router.py`가 프롬프트 키워드로 작업 의도를 찾아 추천 스킬을 Claude 문맥에 넣음 |

### 스킬 자동 추천 (skill-router)
`CLAUDE.md`의 "의도별 기본 매핑" 지침은 Claude가 스스로 판단해 따르므로 빠질 수 있습니다.
skill-router hook은 하네스가 매 프롬프트마다 실행하므로, 예를 들어 "소스코드를 분석해줘"라고 하면
`code-modernization:modernize-map` 같은 추천이 항상 문맥에 들어갑니다. 최종 적용 여부는 Claude가 판단하고,
쓰지 않으면 이유를 밝히도록 `CLAUDE.md`에 적어 두었습니다.

- 규칙은 `hooks/skill-router.py`의 `RULES` 표에 있습니다. `CLAUDE.md` 매핑 표를 고치면 이 표도 함께 고치세요.
- `/명령`으로 시작하는 프롬프트, 일치하는 키워드가 없는 프롬프트에는 아무것도 넣지 않습니다.
- 끄려면 환경변수 `CLAUDE_SKILL_ROUTER=0`을 설정하거나 `/hooks`에서 비활성화하세요.
- 오류가 나도 항상 exit 0으로 끝나 프롬프트를 막지 않습니다.

자동으로 push되는 것:
- `~/.claude/skills/`에 새로 추가하거나 수정한 스킬
- `~/.claude/CLAUDE.md` 수정
- `claude plugin install`(또는 `/plugin`)로 user 범위에 설치한 플러그인과 그 마켓플레이스
- claude.ai **플러그인 메뉴**로 설치한 플러그인 (공식 마켓플레이스에 같은 플러그인이 있을 때)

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
