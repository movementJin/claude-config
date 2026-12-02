# claude-config

개인 Claude Code 설정(스킬, 전역 지침 `CLAUDE.md`, 플러그인 목록)을 한곳에서 관리하는 저장소입니다.
이 PC의 세션, Anthropic 클라우드 세션, 다른 PC, **새 Claude 계정**까지 같은 설정을 쓸 수 있게 합니다.

## 구성

| 경로 | 내용 |
| :--- | :--- |
| `skills/` | 개인 스킬 31개 → `~/.claude/skills/`로 설치 |
| `CLAUDE.md` | 전역 지침(한국어 답변, 스킬 라우팅 등) → `~/.claude/CLAUDE.md` |
| `plugins.txt` | 설치할 플러그인 목록(`이름@마켓플레이스`) |
| `install.sh` | 위 내용을 `~/.claude`에 설치(여러 번 실행해도 안전, 항상 exit 0) |
| `sync-from-local.sh` | 반대 방향: 이 PC의 `~/.claude` 내용을 저장소로 가져옴 |
| `cloud-setup-script.sh` | 클라우드 환경 **Setup script** 칸에 붙여 넣을 내용 |

## 사용법

### 1) 클라우드 세션 (claude.ai/code)
1. 환경 설정(예: "Default")을 열고 **Setup script** 칸에 `cloud-setup-script.sh` 내용을 붙여 넣습니다.
2. 이후 그 환경에서 새로 시작하는 모든 세션에 스킬, CLAUDE.md, 플러그인이 설치됩니다.

> 저장소가 **공개**면 어느 세션에서든 그대로 동작합니다.
> **비공개**면 setup script가 저장소를 받아올 수 없어서, 세션을 만들 때 이 저장소를 함께 선택해야 합니다(스크립트가 checkout된 폴더를 먼저 찾습니다).

### 2) 새 PC나 새 컨테이너
```bash
git clone https://github.com/movementJin/claude-config.git
bash claude-config/install.sh
```

### 3) 스킬을 추가하거나 고쳤을 때
이 PC의 `~/.claude/skills`에서 작업한 다음:
```bash
bash sync-from-local.sh
git add -A && git commit -m "Update skills" && git push
```
클라우드 세션은 다음에 시작할 때 자동으로 최신 내용을 받습니다.

## 넣지 않은 것
- `~/.claude/skills/synced/`: claude.ai가 직접 동기화하는 `anthropic-skills:*`
- `.credentials.json`, `projects/`(메모리), `history.jsonl` 등 계정이나 개인 정보

## 라이선스 참고
일부 스킬은 외부에서 가져온 것입니다(`mcp-builder`, `skill-creator`, `prompt-master`는 폴더 안의 LICENSE, `design-doc-mermaid`는 MIT).
저장소를 공개할 때는 각 라이선스 고지를 유지하세요.
