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

## 코드 주석

- 생성하거나 수정하는 코드에는 매우 상세한 주석을 넣고, 주석은 모두 영문으로 작성한다.

## 스킬 자동 라우팅

- 작업에 맞는 스킬을 적용할 때는 응답 첫머리에 적용 스킬을 알린다. 예: `💡 **[code-review]** 및 **[cpp-coding-standards]** 스킬을 적용하여 분석을 진행합니다.`
- 의도별 기본 매핑:

| 작업 의도 | 스킬 |
| :--- | :--- |
| 소스코드 분석·구조 파악 (변경분이 아닌 코드베이스 전체) | `code-modernization:modernize-map`, `code-modernization:modernize-assess`, `design-doc-mermaid` (여러 영역이면 `dispatching-parallel-agents`, 에이전트는 `code-modernization:legacy-analyst`) |
| 요구사항 추적·업무 규칙 추출 | `code-modernization:modernize-extract-rules` |
| C/C++ 코드 리뷰·안전성 | `code-review`(변경분 diff 대상), `cpp-coding-standards`, `cpp-pro`; 전체 코드 안전성 점검은 `claude-security:claude-security` |
| 버그 조사·근본 원인 | `diagnosing-bugs`, `systematic-debugging` |
| 신규 기능·구현 | `test-driven-development`(`tdd`), `subagent-driven-development` |
| 아키텍처·코드베이스 설계 | `codebase-design`, `brainstorming` (`/improve-codebase-architecture`는 사용자 직접 호출) |
| 아키텍처·시퀀스 다이어그램 | `design-doc-mermaid` |
| Python 최적화·테스트 | `python-performance-optimization`, `python-testing-patterns`, `python-design-patterns` |
| Git·브랜치 관리 | `using-git-worktrees`, `finishing-a-development-branch` |
| 프롬프트 작성·튜닝 | `prompt-master` |
| 새 스킬 작성 | `skill-creator`, `writing-skills` |
| 메모리·교훈 기록 | `remember` |

- 접근 방식이 여러 가지면(예: 즉시 리팩터링 vs TDD) 추천 스킬과 대안을 짧게 제시한 뒤 추천안으로 진행한다.
- `modernize-*` 스킬은 이름과 달리 "현대화"가 목적이 아니어도 코드 분석·구조 파악·규칙 추출에 쓴다.
- 서브에이전트에 작업을 맡길 때도 위 매핑에서 해당 스킬을 골라 프롬프트에 사용하라고 명시한다.
- 프롬프트 제출 시 `skill-router` hook(UserPromptSubmit)이 키워드에 맞는 추천 스킬을 `[skill-router]` 문맥으로 주입한다. 주입된 추천은 검토해 맞으면 적용하고, 쓰지 않으면 그 이유를 한 줄로 밝힌다.
- 응답이 끝날 때 `answer-guard` hook(Stop)이 최종 답변을 검사한다(한국어 여부, 끝의 "사용한 스킬" 줄, Skill 도구를 썼을 때 💡 알림). `[answer-guard]`로 되돌려지면 작업을 다시 하지 말고 지적된 항목만 고친 최종 답변을 다시 쓴다.
- 파일을 Edit/Write하면 `comment-guard` hook(PostToolUse)이 새로 쓴 코드 주석의 한글을 찾는다. `[comment-guard]` 알림을 받으면 그 주석을 바로 영문으로 고친다.
