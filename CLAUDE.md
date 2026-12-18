<!-- managed by setup/step12-skills.sh; source: PC ~/.claude/CLAUDE.md -->

# 전역 지침

## 언어

- 모든 대답은 한국어(한글)로 작성한다. 사용자가 다른 언어로 질문하거나, 코드 식별자·명령어·로그처럼 원문 그대로 써야 하는 경우만 예외로 한다.
- **예외 없이 적용한다**: 긴 작업 끝의 최종 요약·보고, 백그라운드 작업 완료 알림 뒤의 답변, 도구 호출 사이의 진행 메시지, 질문(AskUserQuestion) 문구까지 모두 한국어로 쓴다. 대화가 길어지거나 영어 로그·코드를 많이 읽은 뒤에도 영어로 바꾸지 않는다. 답변을 보내기 전에 본문이 한국어인지 확인한다.
- 문서나 보고서 같은 산출물도 사용자가 따로 지정하지 않으면 한국어로 작성한다.

## 스킬 사용

- 분석, 리뷰, 디버깅, 코드 수정, 문서 작성 등 작업을 시작하기 전에 사용 가능한 스킬 목록을 확인하고, 작업에 해당하는 스킬이 있으면 사용자가 요청하지 않아도 먼저 스킬 도구 또는 `SKILL.md`를 읽어 그 절차를 따른다.
  - 예: 코드 리뷰 → `code-review`, 버그·이상 동작 분석 → `systematic-debugging` / `diagnosing-bugs`, 작업 완료 보고 전 → `verification-before-completion`, 여러 단계 구현 계획 → `writing-plans`
- 해당하는 스킬이 없거나, 스킬이 작업에 맞지 않아 쓰지 않은 경우에는 응답에 그 사실을 한 줄로 밝힌다.
- 단, 프롬프트가 도구 사용 금지(리뷰 모드)나 무인 배치를 명시한 경우에는 그 지시를 우선하여 스킬 로드나 사람 승인 대기를 건너뛴다.
- 응답 끝에 이번 작업에 사용한 스킬 이름을 적는다(사용하지 않았으면 "사용한 스킬 없음").
- "사용한 스킬" 줄 다음에 "사용한 모델" 줄을 붙인다. 기본 모델 이름을 적고, Sonnet·Fable에 맡긴 작업이 있으면 어떤 작업을 어느 모델로 했는지 함께 적는다.

## 코드 주석

- 생성하거나 수정하는 코드에는 매우 상세한 주석을 넣고, 주석은 모두 영문으로 작성한다.

## 작업 산출물 문서 관리

- 세션이나 프로젝트에서 만드는 결과물 md 파일(계획, 설계, 검토·리뷰 결과, 분석, 보고, 메모)은 프로젝트 루트의 `ai-docs/` 폴더 한 곳에서 관리한다.
  - 프로젝트 루트는 git 저장소면 최상위 폴더, 아니면 작업 폴더다.
- 세션을 시작하거나 새 프로젝트를 만들면 먼저 `ai-docs/`와 아래 하위 폴더가 있는지 확인하고, 없으면 만든 뒤 작업을 시작한다. `docs-guard` hook(SessionStart)이 자동으로 만들고 경로를 `[docs-guard]` 문맥으로 알려 준다.

| 하위 폴더 | 넣는 문서 |
| :--- | :--- |
| `plans/` | 구현 계획, 작업 계획 |
| `specs/` | 설계, 브레인스토밍 결과, 요구사항 정리 |
| `reviews/` | 코드 리뷰, 문서 검토, 보안 점검 결과 |
| `analysis/` | 코드베이스 분석, 원인 분석, 조사 결과 |
| `reports/` | 작업 완료 보고, 테스트 결과 보고 |
| `notes/` | 회의·작업 메모, 기타 |

- 파일 이름은 `YYYY-MM-DD-주제.md`로 한다(예: `plans/2026-12-13-esm-handler.md`). 같은 주제를 고치면 새 파일을 만들지 않고 기존 파일을 갱신한다.
- 문서를 추가하거나 상태가 바뀌면 `ai-docs/INDEX.md`에 날짜, 분류, 제목, 상태(진행 중·완료·폐기) 한 줄을 갱신한다.
- 스킬이 다른 기본 저장 위치(예: `docs/superpowers/plans/`, `docs/superpowers/specs/`)를 제시해도 이 규칙이 우선한다. 서브에이전트에 문서 작성을 맡길 때도 저장 경로를 `ai-docs/` 아래로 지정한다.
- **제외 대상**(원래 위치에 둔다)
  - 규칙 파일: `CLAUDE.md`, `AGENTS.md`, `SKILL.md`, 스킬·명령·에이전트 정의
  - 프로젝트 자체 문서: `README.md`, `CHANGELOG.md`, 사용자가 요청한 매뉴얼·가이드
  - 프로젝트 지침이 위치를 정한 진행·인계 문서(예: `PROGRESS.md`, `docs/status/`)
  - 사용자가 위치를 직접 지정한 파일
- 새 md 파일을 `ai-docs/` 밖에 만들면 `docs-guard` hook(PostToolUse)이 `[docs-guard]`로 알린다. 작업 산출물이면 옮기고, 제외 대상이면 그대로 둔다.
- `ai-docs/`는 프로젝트의 다른 파일처럼 커밋한다. 저장소에 올리지 않기로 한 프로젝트는 `.gitignore`에 `ai-docs/`를 추가한다.

## 모델 배분

- 기본 모델은 Opus이고, Haiku는 쓰지 않는다.
- Sonnet에 맡기는 일: 파일·코드 위치 찾기, 단순 검색과 조회, 로그·출력 요약, 문서 목록 정리, 정해진 형식의 반복 변환, 저장소 반영(커밋·푸시) 같은 단순 작업.
- 직접(Opus) 하는 일: 여러 파일을 읽고 정리하는 조사, 테스트 실행과 결과 분석, 모든 구현과 코드 수정, 설계와 계획, 코드 리뷰, 디버깅, 문서 작성, 사용자에게 보고할 내용과 최종 판단.
- 서브에이전트(`general-purpose` 포함)를 부를 때는 `model`을 반드시 지정한다. 빼면 세션 모델을 물려받는다. 구현·리뷰는 `opus`, 중요한 리뷰는 `fable`, 위 단순 작업은 `sonnet`이다.
- Fable에 넘기는 기준: 설계, 디버깅, 리뷰는 먼저 직접 시도한다. 같은 문제에서 두 번 막히거나, 데이터 구조와 여러 모듈을 함께 바꿔야 하거나, 외부 접속·인증·개인 정보 노출 같은 보안 문제이거나, 큰 변경을 기본 브랜치에 넣기 전 최종 리뷰라면 Fable에 맡긴다.
- DB 마이그레이션, 백업 복구, 대량 데이터 정리는 Fable이 계획을 검토하고, 실행 전에 반드시 사용자에게 확인받는다.
- 애매하면 직접 한다. 하위 작업 결과는 직접 확인한 뒤 사용한다.

## 반영 방식과 안전

- 저장소의 기본 브랜치에 직접 커밋하고 PR은 열지 않는다. 커밋과 푸시는 확인 없이 바로 진행한다.
- 되돌리기 어려운 작업(브랜치·태그 삭제, DB 변경, 히스토리 재작성)은 실행 전에 반드시 사용자에게 확인받는다.
- 개인 정보: 실제 위치·주소, 사진 메타데이터, 비밀번호·키 같은 민감한 값은 답변, 커밋, 문서에 그대로 적지 않는다.
- 완료 기준: 코드를 바꾸면 테스트를 돌리고 결과를 보고에 적는다.
- 지침·사양·인계 문서와 실제 코드가 다르면 코드를 기준으로 판단하고, 어긋난 곳을 보고에 적는다. 문서 쪽을 고칠지는 사용자에게 묻는다.

## 사용자가 직접 실행할 명령

- 여러 줄을 붙여 넣게 하지 않는다. 스크립트 파일로 저장소에 넣어 커밋하고, 사용자는 `cd ... && git pull && sudo bash 스크립트` 같은 한 줄만 실행하게 한다.
- 스크립트는 단계가 실패하면 멈추고(`set -euo pipefail`), 끝 표시와 로그 파일을 남긴다.
- 데이터를 바꾸는 작업은 미리 보기 단계와 실제 실행 단계로 나눈다.

## 외부 데이터·리서치

- 웹 검색, 스크래핑, Alexandria 제공자 데이터, 개발자 리서치, 논문 리서치 등 외부 데이터 및 리서치 작업을 할 때, 도구가 사용 가능하고 적합하다면 기본적으로 Firecrawl을 사용한다.

## Antigravity(agy) 협업

- `antigravity@antigravity-for-claude-code` 플러그인으로 Antigravity CLI(`agy`, Gemini)에 작업을 맡길 수 있다. `agy`가 PATH에 없거나 로그인되지 않은 환경(클라우드 세션 등)에서는 위임하지 않고 직접 한다.
- 맡기는 일: 많은 파일 읽기·요약, 정해진 형식의 반복 변환, 테스트 초안, 1차 리뷰, 다른 모델의 교차 검토. 직접 하는 일: 설계, 판단, 최종 검증, 커밋, 사용자 보고. 몇 분이면 끝나는 작은 작업은 맡기지 않는다.
- 외부 리서치는 Firecrawl 우선 규칙을 따르고, 교차 확인이 필요할 때만 `/antigravity:research`를 쓴다.
- 결과는 항상 직접 검증한다(diff 확인, 테스트 재실행). 파일을 고치는 위임(`--yolo`, `/antigravity:handoff`)은 작업 브랜치나 worktree에서만 하고, 기본 브랜치에는 검증 후 Claude가 커밋한다.
- 위임한 작업은 그 프로젝트의 진행·인계 문서(프로젝트 지침이 정한 곳, 예: `PROGRESS.md`, `docs/status/`)에 남긴다. 적을 것: 맡긴 작업, 모델(tier), 결과 요약, 검증 방법과 결과, 남은 문제. 문서 위치가 정해져 있지 않으면 최종 보고에만 적는다.
- 최종 보고의 "사용한 모델" 줄에 agy 위임 내역도 적는다. 예: `agy flash: testdata CSV 구조 요약`.
- 새 PC 준비: claude-config의 `scripts/setup-antigravity.sh`(점검) → `install`(설치). Windows는 WSL 안에서 실행한다.

## 스킬 자동 라우팅

- 작업에 맞는 스킬을 적용할 때는 응답 첫머리에 적용 스킬을 알린다. 예: `💡 **[code-review]** 및 **[cpp-coding-standards]** 스킬을 적용하여 분석을 진행합니다.`
- 의도별 기본 매핑:

| 작업 의도 | 스킬 |
| :--- | :--- |
| 소스코드 분석·구조 파악 (변경분이 아닌 코드베이스 전체) | `code-modernization:modernize-map`, `code-modernization:modernize-assess`, `design-doc-mermaid`, `dispatching-parallel-agents` (분석 에이전트는 code-modernization:legacy-analyst) |
| 요구사항 추적·업무 규칙 추출 | `code-modernization:modernize-extract-rules` |
| 문서 파일 읽기·작성 (PDF/Word/Excel/PowerPoint, 사양서 포함) | `anthropic-skills:pdf`, `anthropic-skills:docx`, `anthropic-skills:xlsx`, `anthropic-skills:pptx`, `pdf-viewer:view-pdf`(PDF 주석·양식·서명) |
| 기술 문서 작성 (README, 매뉴얼, runbook) | `engineering:documentation` |
| 리뷰 피드백 대응 | `receiving-code-review` |
| 코드 리뷰 (변경분 diff 대상) | `code-review`, `requesting-code-review`, `code-review:code-review`(GitHub PR) |
| C/C++·임베디드 코드 | `cpp-coding-standards`, `cpp-pro` |
| 버그 조사·근본 원인 | `diagnosing-bugs`, `systematic-debugging` |
| 보안 점검 (코드 전체 안전성 포함) | `claude-security:claude-security`, `claude-security:attack-surface-analysis`, `security-review`, `code-modernization:modernize-harden` |
| 코드 품질·기술 부채·단순화 | `engineering:tech-debt`, `simplify`, `karpathy-guidelines` |
| 테스트 전략·테스트 작성 | `engineering:testing-strategy`, `test-driven-development` |
| 신규 기능·구현 | `brainstorming`, `test-driven-development`, `writing-plans` |
| 작성된 계획 실행 | `executing-plans`, `subagent-driven-development` |
| 아키텍처·설계·리팩터링 | `codebase-design`, `brainstorming`, `engineering:architecture`(ADR), `engineering:system-design` (`/improve-codebase-architecture`는 사용자 직접 호출) |
| 다이어그램 (아키텍처·시퀀스·상태) | `design-doc-mermaid` |
| 버전 업그레이드·마이그레이션 | `code-modernization:modernize-uplift` |
| Python 최적화·테스트 | `python-performance-optimization`, `python-testing-patterns`, `python-design-patterns` |
| Git·브랜치 관리 | `using-git-worktrees`, `finishing-a-development-branch` |
| 작업 완료·커밋 전 검증 | `verification-before-completion` |
| 커밋·PR 작성 | `commit-commands:commit`, `commit-commands:commit-push-pr` |
| 프롬프트 작성·튜닝 | `prompt-master` |
| 새 스킬 작성 | `skill-creator`, `writing-skills` |
| Claude API·MCP·플러그인·Agent SDK 개발 | `claude-api`, `mcp-builder`, `mcp-server-dev:build-mcp-server`, `plugin-dev:create-plugin`, `agent-sdk-dev:new-sdk-app` |
| Antigravity(Gemini)에 작업 위임·교차 검토 | `antigravity:antigravity` |
| 데이터 분석·차트·시각화 | `dataviz`, `data:analyze` |
| 한국어 글 윤문·AI 티 제거 (영문 글은 `humanizer`) | `humanize-korean:humanize-korean` |
| Claude Code 설정·hook | `update-config` |
| 메모리·교훈 기록 | `remember` |

- 접근 방식이 여러 가지면(예: 즉시 리팩터링 vs TDD) 추천 스킬과 대안을 짧게 제시한 뒤 추천안으로 진행한다.
- `modernize-*` 스킬은 이름과 달리 "현대화"가 목적이 아니어도 코드 분석·구조 파악·규칙 추출에 쓴다.
- 서브에이전트에 작업을 맡길 때도 위 매핑에서 해당 스킬을 골라 프롬프트에 사용하라고 명시한다.
- 프롬프트 제출 시 `skill-router` hook(UserPromptSubmit)이 키워드에 맞는 추천 스킬을 `[skill-router]` 문맥으로 주입한다. 주입된 추천은 검토해 맞으면 적용하고, 쓰지 않으면 그 이유를 한 줄로 밝힌다.
- 응답이 끝날 때 `answer-guard` hook(Stop)이 최종 답변을 검사한다(한국어 여부, 끝의 "사용한 스킬" 줄, Skill 도구를 썼을 때 💡 알림). `[answer-guard]`로 되돌려지면 작업을 다시 하지 말고 지적된 항목만 고친 최종 답변을 다시 쓴다.
- 파일을 Edit/Write하면 `comment-guard` hook(PostToolUse)이 새로 쓴 코드 주석의 한글을 찾는다. `[comment-guard]` 알림을 받으면 그 주석을 바로 영문으로 고친다.
- 이 표와 `hooks/skill-router.py`의 `RULES`는 같은 스킬 목록을 유지한다. 한쪽을 고치면 다른 쪽도 고치고, claude-config 저장소에서 `python3 check-skill-routes.py`로 일치 여부와 설치 여부를 점검한다.
- 표에 없는 스킬도 스킬 목록 설명이 작업과 맞으면 사용한다. 표는 자주 놓치는 경우를 보강하는 기본값이다.
