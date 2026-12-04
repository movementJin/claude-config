# 여러 기기에서 AI와 함께 일하는 환경 안내

> **무엇에 대한 문서인가**: 데스크톱, 노트북, NAS, iPhone 네 기기에서 두 AI(Claude, Gemini)와 끊김 없이 일하는 방법을 설명합니다.  
> **누가 읽나**: 본문(1~7장)은 개발자가 아니어도 읽을 수 있게 썼습니다. 부록은 처음 설정을 맡은 사람을 위한 상세입니다.  
> **목표**: 처음 한 번 설정한 뒤에는 **검은 명령어 창이나 원격 접속(SSH) 없이** 쓰는 것입니다.  
> **개정**: 2026-12-04 (3판). 확인한 내용과 근거는 [부록 B](#부록-b-검토-기록)에 있습니다.

이 문서는 **지금 되는 것**과 **앞으로 할 것**을 구분합니다. "계획"이라고 적은 항목은 아직 만들지 않았습니다.

---

## 1. 한눈에 보기

기기마다 맡은 역할이 다릅니다. 작업 내용은 인터넷의 공용 보관함(GitHub)에 올려 두고, 어느 기기에서든 꺼내 이어서 씁니다.

```mermaid
flowchart LR
    subgraph OUT["🚶 밖"]
        PHONE["📱 iPhone<br/>리모컨"]
        NB["💻 노트북<br/>들고 다니는 작업대"]
    end
    subgraph CLOUD["☁️ 인터넷 서비스"]
        RELAY["🔁 Claude · Google 서버<br/>폰과 컴퓨터를<br/>이어 주는 중계소"]
        GH["📚 GitHub<br/>공용 보관함<br/>작업 내용과 AI 설정"]
    end
    subgraph HOME["🏠 집 · 사무실"]
        NAS["🗄️ NAS<br/>24시간 켜 둔<br/>AI 작업실"]
        PC["🖥️ 데스크톱<br/>주 작업대"]
    end

    PHONE -->|"지시 · 확인 · 승인"| RELAY
    RELAY <-->|"연결 유지"| NAS
    RELAY <-->|"연결 유지"| PC
    NB <-->|"올리기 · 받기"| GH
    GH <-->|"올리기 · 받기"| NAS
    GH <-->|"올리기 · 받기"| PC

    classDef cloud fill:#E6E6FA,stroke:#333,stroke-width:2px,color:#00008B
    classDef home fill:#90EE90,stroke:#333,stroke-width:2px,color:#006400
    classDef out fill:#87CEEB,stroke:#333,stroke-width:2px,color:#00008B
    class GH,RELAY cloud
    class PC,NAS home
    class NB,PHONE out
```

| 기기 | 비유 | 하는 일 |
| :--- | :--- | :--- |
| **데스크톱** | 주 작업대 | 대부분의 작업과 시간이 오래 걸리는 무거운 작업 |
| **노트북** | 들고 다니는 작업대 | 밖에서 하는 작업과 검토 |
| **NAS** | 24시간 켜 둔 AI 작업실 | 컴퓨터를 꺼도 AI가 계속 일하는 곳. 밤새 돌리는 작업 |
| **iPhone** | 리모컨 | AI에게 지시하고, 진행 상황을 보고, 허락이 필요한 일을 승인 |
| **GitHub** | 공용 보관함 | 작업 내용과 AI 설정을 모든 기기가 여기서 주고받음 |

폰은 NAS나 데스크톱에 직접 접속하지 않습니다. 컴퓨터 쪽 AI가 Claude·Google 서버에 연결을 열어 두고, 폰은 그 서버에 들어가 지시합니다. 그래서 폰에는 Claude 앱만 있으면 됩니다. 보안 통로(Tailscale)는 밖에서 NAS의 관리 화면이나 파일 보기 화면을 열 때만 씁니다.

---

## 2. 이 환경이 해 주는 세 가지

1. **어느 PC에서든 같은 AI 두 명과 일합니다.** 한 화면(Antigravity IDE)에서 Gemini와 Claude를 함께 씁니다.
2. **자리를 옮겨도 이어서 합니다.** 데스크톱에서 하던 일을 폰으로 지켜보고, 노트북에서 이어 갑니다.
3. **설정은 한 번만 고칩니다.** AI에게 준 규칙과 스킬을 한 곳에서 고치면 다른 기기에도 반영됩니다.

---

## 3. 평소에는 이렇게 씁니다

명령어를 입력할 일은 없습니다. AI에게 말로 부탁하거나 화면의 버튼을 누릅니다.

```mermaid
sequenceDiagram
    autonumber
    actor U as 👤 사용자
    participant D as 🖥️ 데스크톱
    participant G as 📚 GitHub
    participant N as 🗄️ NAS의 AI
    participant P as 📱 iPhone
    participant L as 💻 노트북

    U->>D: 오전에 AI와 함께 작업
    U->>D: "작업 저장해서 올려 줘"
    D->>G: 작업 내용 올리기
    U->>P: 이동 중에 Claude 앱 열기
    P->>N: "테스트 돌리고 결과 정리해 줘"
    N->>G: 최신 내용을 받아 작업하고 결과 올리기
    N-->>P: 끝났다는 알림
    U->>L: 저녁에 "최신 내용 받아 줘"
    G->>L: 작업 내용 받기
    U->>L: 이어서 작업
```

### 책상에서 일할 때

- Antigravity IDE를 엽니다. Gemini는 IDE에 들어 있고, Claude는 옆의 Claude 패널에서 씁니다.
- 한 AI에게 작성을 맡기면 다른 AI에게는 검토만 맡깁니다. 두 AI가 같은 파일을 동시에 고치면 서로의 작업을 덮어쓸 수 있습니다.

### 자리를 뜰 때

- AI에게 **"지금까지 한 작업을 저장해서 올려 줘"** 라고 말합니다. IDE 왼쪽 소스 제어 화면의 **동기화** 버튼을 눌러도 됩니다.
- 하던 일이 남았으면 **"어디까지 했고 다음에 뭘 할지 인계 메모로 남겨 줘"** 라고 덧붙입니다. 다른 기기의 AI는 이 메모를 읽고 이어 갑니다.

### 다른 기기에서 이어받을 때

- AI에게 **"최신 내용 받아 주고, 인계 메모 읽고 이어서 해 줘"** 라고 말합니다.

### 폰으로 지시할 때

- Claude 앱을 열고 **Code**를 누르면 연결된 컴퓨터 목록이 보입니다. 초록 점이 켜진 것을 고릅니다.
- NAS의 Claude는 `ds220-claude`라는 이름으로 보입니다.
- AI가 허락을 구하거나 일을 마치면 폰으로 알림이 옵니다.

### 어디에 맡길지 고르기

```mermaid
flowchart TD
    START(["🤔 지금 어디에<br/>있나요?"]) --> Q1{"책상 앞인가요?"}
    Q1 -->|"예"| A1["🖥️ 데스크톱에서<br/>직접 작업"]
    Q1 -->|"아니오"| Q2{"노트북이 있나요?"}
    Q2 -->|"예"| Q3{"무겁고 오래 걸리는 작업인가요?"}
    Q3 -->|"아니오"| A2["💻 노트북에서<br/>직접 작업"]
    Q3 -->|"예"| A3["🖥️ 켜져 있는 데스크톱에<br/>원격으로 지시"]
    Q2 -->|"폰만 있음"| Q4{"NAS가<br/>켜져 있나요?"}
    Q4 -->|"예"| A4["🗄️ NAS의 AI에게<br/>지시"]
    Q4 -->|"아니오"| A5["☁️ Claude 클라우드<br/>세션에 지시"]

    classDef decision fill:#FFD700,stroke:#333,stroke-width:2px,color:#000000
    classDef action fill:#90EE90,stroke:#333,stroke-width:2px,color:#006400
    classDef start fill:#87CEEB,stroke:#333,stroke-width:2px,color:#00008B
    class Q1,Q2,Q3,Q4 decision
    class A1,A2,A3,A4,A5 action
    class START start
```

- **NAS는 느립니다.** 가벼운 수정, 검토, 밤새 돌리는 작업에 맞습니다. 무거운 작업은 데스크톱에 맡깁니다.
- **클라우드 세션**은 Claude 회사의 컴퓨터에서 돌아갑니다. NAS와 PC가 모두 꺼져 있어도 폰에서 시작할 수 있습니다.

---

## 4. 명령어 없이 쓰기 위한 방법

이전 판에서는 일상적인 일에도 명령어나 NAS 원격 접속이 필요했습니다. 이번에 하나씩 대체 방법을 찾았습니다.

| 하려는 일 | 예전 방식 | 명령어 없는 방식 | 상태 |
| :--- | :--- | :--- | :--- |
| 작업 올리기·받기 | `git push`, `git pull` | AI에게 말로 부탁하거나 IDE의 동기화 버튼 | 지금 가능 |
| 스킬·규칙을 다른 PC에 반영 | 수동 복사 | 자동 (Claude) | 지금 가능 |
| PC의 Claude를 폰에서 이어 쓰기 | 터미널에서 `claude remote-control` | "모든 세션 자동 연결" 설정을 켜 둠 | 처음 한 번 설정 |
| AI가 끝냈는지 확인 | 화면을 계속 봄 | Claude 앱 푸시 알림 | 처음 한 번 설정 |
| NAS의 AI 세션 켜기 | SSH 접속 후 `ai-rc start` | NAS가 켜질 때 자동 시작 | 처음 한 번 설정 |
| NAS의 AI 세션이 죽었을 때 | SSH 접속 후 `ai-rc restart` | 매시간 자동 점검해 다시 켬 | 처음 한 번 설정 |
| NAS의 AI 세션 강제 재시작 | SSH 접속 후 `ai-rc restart` | NAS 관리 화면에서 **실행** 버튼 | 처음 한 번 설정 |
| NAS 상태 확인 | SSH 접속 후 `docker stats` | NAS 관리 화면의 Container Manager | 지금 가능 |
| NAS가 꺼졌을 때 폰으로 작업 | 불가 | Claude 클라우드 세션 | 처음 한 번 설정 |
| Antigravity의 새 접속 주소 확인 | SSH 접속 후 `ai-rc url` | 주소를 파일로 남겨 브라우저에서 확인 | 계획 |
| NAS에 새 스킬 반영 | 수동 복사 후 SSH에서 설치 | GitHub 웹에서 승인하면 자동 반영 | 계획 |
| Antigravity에 스킬·규칙 반영 | 수동 관리 | 자동 | 계획 |
| 꺼진 데스크톱 켜기 | 불가 | NAS 관리 화면에서 **실행** 버튼 | 계획 |

"NAS 관리 화면"은 브라우저로 여는 Synology DSM입니다. 밖에서는 Tailscale을 켠 뒤 엽니다.

### NAS는 스스로 켜고 스스로 복구합니다

NAS 관리 화면의 **작업 스케줄러**에 작업 세 개를 등록해 두면 SSH 접속이 필요 없어집니다.

```mermaid
flowchart LR
    BOOT(["🔌 NAS가 켜짐"]) --> T1["⚙️ 자동 시작 작업"]
    T1 --> RUN["✅ AI 세션 동작 중"]
    CLOCK(["⏰ 매시간"]) --> T2{"세션이 살아 있나요?"}
    T2 -->|"예"| RUN
    T2 -->|"아니오"| T3["♻️ 다시 켬"]
    T3 --> RUN
    USER(["👤 사용자가<br/>실행 버튼 누름"]) --> T4["🔄 강제 재시작<br/>작업"]
    T4 --> RUN

    classDef trigger fill:#87CEEB,stroke:#333,stroke-width:2px,color:#00008B
    classDef task fill:#E6E6FA,stroke:#333,stroke-width:2px,color:#00008B
    classDef ok fill:#90EE90,stroke:#333,stroke-width:2px,color:#006400
    classDef decision fill:#FFD700,stroke:#333,stroke-width:2px,color:#000000
    class BOOT,CLOCK,USER trigger
    class T1,T3,T4 task
    class RUN ok
    class T2 decision
```

- 세션을 일부러 꺼 두려면 작업 스케줄러에서 "매시간" 작업의 체크를 풉니다. 그러지 않으면 한 시간 안에 다시 켜집니다.
- 작업이 실패하면 이메일로 알리도록 설정할 수 있습니다.
- 등록할 값은 [부록 A.2](#a2-nas-작업-스케줄러에-등록할-작업)에 있습니다.

### 그래도 명령어가 필요한 드문 경우

아래는 일상이 아니라 설치와 수리에 해당합니다. 설정을 맡은 사람이 처리합니다.

- 새 기기에 처음 설치할 때
- NAS의 AI 로그인이 만료되어 다시 로그인할 때
- NAS의 AI 프로그램을 새 버전으로 올릴 때
- 자동 복구로 해결되지 않는 고장을 진단할 때

### 검토했지만 넣지 않은 것

- **작업 자동 올리기**: 대화가 끝날 때마다 자동으로 올리면 덜 된 작업이 섞이고, 두 기기의 내용이 조용히 엇갈릴 수 있습니다. 말로 부탁하는 방식을 유지합니다.
- **데스크톱에 원격 접속(SSH)**: Windows에서는 지원이 제한됩니다. 폰과 노트북에서 데스크톱의 Claude에 지시하는 방식으로 대신합니다.

---

## 5. 설정이 퍼지는 길

AI에게 준 규칙과 스킬은 `claude-config`라는 보관함 한 곳에서 관리합니다. 실선은 지금 동작하는 길이고, 점선은 계획입니다.

```mermaid
flowchart LR
    EDIT["✏️ 어느 PC에서든<br/>스킬 · 규칙 수정"] -->|"자동"| CC["📚 claude-config<br/>GitHub 보관함"]
    CC -->|"자동"| C1["🤖 PC 2대의 Claude"]
    CC -.->|"자동 (계획)"| A1["✨ PC 2대의 Antigravity"]
    CC -.->|"검토 후 승인 (계획)"| ST["🔒 NAS용 승인본"]
    ST -.->|"자동 (계획)"| NA["🗄️ NAS의 두 AI"]
    EDIT -->|"수동 복사 (현재)"| NA

    classDef src fill:#87CEEB,stroke:#333,stroke-width:2px,color:#00008B
    classDef repo fill:#E6E6FA,stroke:#333,stroke-width:2px,color:#00008B
    classDef target fill:#90EE90,stroke:#333,stroke-width:2px,color:#006400
    classDef gate fill:#FFD700,stroke:#333,stroke-width:2px,color:#000000
    class EDIT src
    class CC repo
    class C1,A1,NA target
    class ST gate
```

NAS에만 "검토 후 승인" 단계를 두는 이유가 있습니다. NAS의 AI는 사람이 지켜보지 않아도 24시간 스스로 일합니다. 검토하지 않은 규칙이 자동으로 들어가면 위험하므로, 사람이 GitHub 웹 화면에서 승인한 것만 받게 합니다.

---

## 6. 처음 한 번 해 둘 설정

설정을 맡은 사람이 하는 일입니다. 이 단계에서는 명령어를 씁니다. 자세한 값은 부록 A에 있습니다.

| 순서 | 할 일 | 어디서 | 상태 |
| :--- | :--- | :--- | :--- |
| 1 | NAS 작업 스케줄러에 자동 시작·매시간 점검·강제 재시작 작업 등록 | NAS 관리 화면 | 할 일 |
| 2 | 노트북에 `claude-config` 설치 | 노트북 | 할 일 |
| 3 | 모든 기기에 Tailscale 로그인 | 각 기기의 앱 | NAS 완료, 나머지 확인 |
| 4 | PC 두 대에서 "모든 세션 자동 연결"과 푸시 알림 켜기 | Claude 설정 화면 | 할 일 |
| 5 | PC가 잠들지 않게 전원 설정 | Windows 설정 | 할 일 |
| 6 | Claude 클라우드 환경에 설치 스크립트 붙여 넣기 | Claude 웹 설정 | 할 일 |
| 7 | Antigravity를 `claude-config`에 연결 | `claude-config` 개선 | 계획 |
| 8 | NAS를 승인본 방식으로 전환 | `claude-config`, NAS | 계획 |
| 9 | 꺼진 데스크톱을 NAS에서 켜기 | NAS 관리 화면 | 계획 (선택) |

Team 요금제 계정은 관리자(Owner)가 원격 제어 기능을 먼저 켜야 합니다.

---

## 7. 알아 둘 한계

- **AI와 나눈 대화는 기기를 넘어가지 않습니다.** 넘어가는 것은 올려 둔 작업 내용과 인계 메모입니다. 자리를 뜰 때 메모를 남기는 습관이 필요합니다.
- **두 AI에게 같은 파일을 동시에 맡기지 않습니다.** 한쪽은 작성, 다른 쪽은 검토로 나눕니다.
- **NAS의 Claude는 다시 켜지면 새 대화로 시작합니다.** 이전 대화를 자동으로 잇는 기능은 현재 설정에서 동작하지 않을 가능성이 높습니다([부록 A.6](#a6-알려진-문제-nas의-claude-이어가기)).
- **PC의 Claude는 PC가 켜져 있고 IDE가 열려 있을 때만 폰에서 보입니다.**
- **사용 한도는 계정 하나를 모든 기기가 나눠 씁니다.** NAS에서 많이 쓰면 PC에서 쓸 양이 줄어듭니다.
- **NAS의 공유 폴더를 PC에서 직접 열어 작업하지 않습니다.** 느리고 파일이 깨질 수 있습니다. 작업은 항상 PC 안의 폴더에서 하고 GitHub로 주고받습니다.

---

## 8. 용어 풀이

| 용어 | 뜻 |
| :--- | :--- |
| **GitHub** | 작업 내용을 올려 두는 인터넷 보관함. 모든 기기가 여기서 주고받습니다 |
| **저장소** | 보관함 안의 프로젝트 하나 |
| **올리기 / 받기** | 내 기기의 작업을 보관함에 보내기(push) / 보관함의 최신 내용을 가져오기(pull) |
| **브랜치** | 원본을 건드리지 않고 따로 작업하는 갈래. 덜 끝난 작업을 올려 둘 때 씁니다 |
| **IDE** | 코드를 쓰고 AI와 대화하는 작업 프로그램. 여기서는 Antigravity IDE |
| **Claude Code** | Anthropic의 AI 코딩 도우미 |
| **Antigravity** | Google의 AI 코딩 도구. Gemini가 들어 있습니다 |
| **스킬** | AI에게 주는 작업 설명서. 예: 코드 검토하는 순서 |
| **전역 지침** | AI가 항상 지키는 규칙. 예: 한국어로 답하기 |
| **Hook** | 특정 시점에 자동으로 실행되는 작은 프로그램. 예: 대화가 끝나면 설정 동기화 |
| **Remote Control** | 컴퓨터에서 돌고 있는 AI를 폰이나 다른 컴퓨터에서 조종하는 기능 |
| **세션** | AI와 나누는 대화 한 건 |
| **NAS** | 집에 두는 작은 서버. 24시간 켜 둡니다 |
| **DSM** | Synology NAS의 관리 화면. 브라우저로 엽니다 |
| **작업 스케줄러** | DSM에서 정해진 때에 작업을 자동 실행하는 기능 |
| **컨테이너** | NAS 안에서 AI를 다른 것과 격리해 돌리는 칸막이 방 |
| **Tailscale** | 내 기기끼리만 통하는 보안 통로 |
| **SSH / CLI** | 글자 명령으로 컴퓨터를 조작하는 방식. 이 문서가 일상에서 없애려는 것 |
| **code-server** | 브라우저로 여는 코드 편집기. NAS의 파일을 볼 때 씁니다 |

---

## 부록 A. 설정하는 사람을 위한 상세

### A.1 관련 저장소와 현재 동기화 상태

- `movementJin/claude-config`: 스킬, 전역 지침, Hook, 이 문서
- `movementJin/27-ds220`: NAS 구축 가이드와 `nas-bundle`

| 대상 | 동기화 방식 | 방향 |
| :--- | :--- | :--- |
| PC의 Claude Code | `ccsync.py` (Hook이 자동 실행) | 양방향, 자동 |
| PC의 Antigravity | 수동 관리 (`~/.gemini/GEMINI.md`, `~/.gemini/config/rules/`, `~/.gemini/config/skills/`) | 없음 |
| NAS의 두 에이전트 | `27 ds220/tools/sync_skills.py` → 번들 복사 → `setup/step12-skills.sh` | 단방향, 수동 |

`claude-config`의 구성은 다음과 같습니다.

- `skills/`: 개인 스킬 31개 → `~/.claude/skills/`
- `CLAUDE.md`: 전역 지침 → `~/.claude/CLAUDE.md`
- `plugins.txt` / `marketplaces.txt`: 플러그인 56개, 추가 마켓플레이스 6곳
- `hooks/`: `skill-router.py`(`UserPromptSubmit`), `answer-guard.py`(`Stop`), `comment-guard.py`(`PostToolUse`)
- `ccsync.py`: `SessionStart`와 `Stop` Hook으로 pull과 push를 자동 수행

### A.2 NAS 작업 스케줄러에 등록할 작업

DSM **제어판 → 작업 스케줄러**에서 사용자 정의 스크립트로 등록합니다. 모두 `root`로 실행합니다. 스크립트를 고칠 필요는 없습니다.

| 작업 | 종류 | 명령 | 상태 |
| :--- | :--- | :--- | :--- |
| 자동 시작 | 트리거된 작업, 부팅 시 | `/bin/bash /volume1/docker/ai_workspace/bin/ai-rc.sh boot` | 미등록 (`BUILD-STATUS.md` 13단계 2부) |
| 매시간 점검 | 예약된 작업, 매시간 | `/bin/bash /volume1/docker/ai_workspace/bin/ai-rc.sh start all` | 미등록 |
| 강제 재시작 | 예약된 작업, 일정 끔(수동 실행용) | `/bin/bash /volume1/docker/ai_workspace/bin/ai-rc.sh restart all` | 미등록 |
| 접속 주소 기록 | 매시간 점검 뒤에 이어서 실행 | `/bin/bash /volume1/docker/ai_workspace/bin/ai-rc.sh url all > /volume1/docker/ai_workspace/pipeline-logs/rc-url.txt 2>&1` | 계획 |

- **매시간 점검이 동작하는 이유**: `ai-rc.sh start`는 세션이 살아 있으면 아무것도 하지 않고, 프로그램이 종료된 세션만 정리한 뒤 다시 띄웁니다(`launch_agent`). 코드로 확인했고 NAS에서는 아직 실행하지 않았습니다.
- **실패 알림**: 작업 설정에서 "스크립트가 비정상 종료될 때만 실행 상세 정보를 이메일로 보내기"를 켭니다.
- **결과 확인**: 작업 스케줄러의 **작업 → 결과 보기**에서 출력을 봅니다.
- **접속 주소 기록 위치**: `pipeline-logs/`는 root만 쓰고 `code-server`에 `/pipeline-logs`로 읽기 전용 연결되어 있습니다. 에이전트가 쓸 수 있는 `logs/`에는 root가 쓰지 않습니다.
- **Antigravity 주소**: 재시작하면 `/r/...` 주소가 새로 발급됩니다. Claude는 주소가 필요 없고 앱의 세션 목록에 `ds220-claude`로 나타납니다.

### A.3 PC에서 Remote Control과 알림 켜기

- **자동 연결**: Claude Code 안에서 `/config`를 열고 **Enable Remote Control for all sessions**를 켭니다. VS Code 계열 확장은 명령 메뉴의 Settings에, Claude 데스크톱 앱은 **Settings > Code**의 **Connect new sessions to Remote Control**에 있습니다. `~/.claude/settings.json`의 `remoteControlAtStartup: true`와 같습니다.
- **한 번만 연결**: 확장이나 데스크톱 앱의 입력창에 `/rc`를 입력합니다.
- **푸시 알림**: 폰에 Claude 앱을 설치해 같은 계정으로 로그인하고 알림을 허용합니다. 그다음 `/config`에서 **Push when Claude decides**와 **Push when actions required**를 켭니다.
- **조건**: Claude 구독 로그인이 필요하고 API 키로는 쓸 수 없습니다. Team·Enterprise는 Owner가 관리자 설정에서 먼저 켜야 합니다.
- **끊김**: 대화형 세션은 PC가 깨어나거나 네트워크가 돌아오면 스스로 다시 연결합니다. IDE나 앱을 닫으면 세션이 오프라인이 됩니다.

### A.4 노트북 설치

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

### A.5 통합 계획 (미구현)

**스킬은 복사하지 않고 등록합니다.**

- Antigravity의 전역 스킬 위치는 `~/.gemini/config/skills/`입니다. `~/.agents/skills`는 전역 위치가 아닙니다.
- `~/.gemini/config/skills.json`에 `~/.claude/skills`의 절대 경로를 적으면 Antigravity가 그 폴더를 직접 읽습니다. NAS가 이미 쓰는 방식입니다.
- Antigravity는 `~`를 확장하지 않으므로 `ccsync.py install`이 기기마다 이 파일을 만들게 합니다.

  ```json
  { "entries": [ { "path": "<이 기기의 홈 절대 경로>/.claude/skills" } ] }
  ```

- 구현 전에 시험할 것: 이 PC의 `~/.claude/skills`에는 `~/.agents/skills`로 가는 심볼릭 링크와 `synced/`, `.trash` 폴더가 섞여 있습니다. 읽히지 않으면 `~/.gemini/config/skills/`로 복사하는 방식으로 바꿉니다.

**전역 지침은 `GEMINI.md`를 덮어쓰지 않습니다.**

- 원본은 `CLAUDE.md` 하나이고 Antigravity 쪽은 변환 결과를 받기만 합니다.
- 변환은 `27 ds220/tools/sync_skills.py`의 `transform_global_rules()`를 가져와 씁니다.
- 결과는 `~/.gemini/config/rules/` 아래 별도 파일로 두고 첫 줄에 관리 표식을 넣습니다.
- 이 PC에 이미 있는 `~/.gemini/GEMINI.md`, `global-policy.md`, `skill-orchestration.md`와 겹치는 규칙은 한쪽으로 정리합니다.

**Antigravity 세션에서도 동기화가 돌게 합니다.**

- 지금은 Claude 세션의 Hook만 `ccsync`를 실행합니다.
- `~/.gemini/config/hooks.json`의 `SessionStart`에 `ccsync.py hook-start`를 겁니다.

**가드 Hook은 그대로 연결되지 않습니다(선택).**

- Antigravity Hook의 이벤트는 `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`입니다. `UserPromptSubmit`은 없습니다.
- 입출력 JSON의 필드 이름과 도구 이름이 Claude Code와 달라 어댑터가 필요합니다.
- 플러그인의 Hook이 IDE에서 실행되지 않는다는 사용자 보고가 있습니다. IDE와 CLI 양쪽에서 시험합니다.

**프로젝트 규칙은 `AGENTS.md` 하나로 통일합니다.**

- 공통 규칙은 프로젝트 루트의 `AGENTS.md`에 둡니다. `CLAUDE.md`는 첫 줄에 `@AGENTS.md`를 적어 불러옵니다.
- Antigravity는 작업 폴더에서 저장소 루트까지 올라가며 `AGENTS.md`, `GEMINI.md`, `.agents/`를 읽습니다. 하위 폴더는 읽지 않습니다.

**NAS는 승격 브랜치만 받습니다.**

- `claude-config`에 `nas-stable` 브랜치를 두고, GitHub 웹에서 `main` → `nas-stable` 풀 리퀘스트를 병합하는 것으로 승인합니다.
- NAS 호스트는 읽기 전용 Deploy Key로 `nas-stable`만 받습니다.
- 받은 내용은 `step12-skills.sh`의 검증(줄바꿈, 매니페스트 해시, uid 1000 쓰기, 지침 변환)을 거쳐 반영하고, 이 작업을 작업 스케줄러에 등록합니다.
- NAS에는 `answer-guard`를 넣지 않습니다. 무인 배치의 턴을 다시 돌리게 만들기 때문입니다.
- 구현 전에 확인할 것: DSM 호스트의 `git` 사용 가능 여부. 없으면 Git Server 패키지나 일회용 컨테이너를 씁니다.
- 구현 전까지는 지금의 수동 절차를 씁니다.

  ```bash
  # PC: export skills and filtered rules into nas-bundle/
  python -I tools/sync_skills.py
  # NAS (after copying nas-bundle): install and check
  sudo bash ~/nas-bundle/setup/step12-skills.sh
  ```

**기기별 제외는 `.syncignore`로 할 수 없습니다.**

- `.syncignore`는 저장소 전체에 적용되고, 지금은 `session-start-hook` 한 줄만 있습니다.
- NAS에서 빼는 스킬은 `sync_skills.py`의 `EXCLUDE_SKILLS`가 처리합니다. 통합할 때는 대상별 제외 목록을 따로 둡니다.

**꺼진 데스크톱 켜기(선택).**

- NAS가 같은 LAN에서 Wake-on-LAN 신호를 보내는 작업을 작업 스케줄러에 등록하고, 필요할 때 **실행** 버튼을 누릅니다.
- DSM에서 신호를 보내는 명령(`synonet --wake`)은 동작하지 않았다는 사용자 보고가 있습니다. 등록 전에 실제로 켜지는지 확인합니다.
- 켜진 뒤 Claude가 폰에 보이려면 Windows 자동 로그인과 IDE 또는 Claude 데스크톱 앱의 자동 실행이 필요합니다.
- 데스크톱에 SSH로 붙는 방식은 쓰지 않습니다. Tailscale SSH 서버는 Linux·macOS만 지원하고, Antigravity Remote-SSH는 Windows 호스트에서 실패한다는 보고가 있으며, Windows 11 Home에는 원격 데스크톱 호스트가 없습니다.

### A.6 알려진 문제: NAS의 Claude 이어가기

- **현상(예상)**: `ai-rc start`, `restart`, `boot`가 이전 세션을 잇지 못하고 항상 새 세션으로 시작합니다.
- **원인**: `nas-bundle/bin/ai-rc.sh`는 `claude remote-control --name ... --spawn=same-dir --capacity 8 --continue`를 실행합니다. 공식 문서에 따르면 `--continue`는 `--spawn`, `--capacity`와 함께 쓸 수 없습니다.
- **확인 상태**: NAS에서 확인하지 않았습니다. `tools/test_step13.sh`는 명령 문자열만 검사합니다.
- **명령어 없이 확인하는 방법**: 강제 재시작 작업을 실행한 뒤 Claude 앱의 세션 목록에서 이전 대화가 이어지는지 봅니다.
- **설계상 제약**: `--continue`는 세션 하나만 되살리고 그 세션이 끝나면 종료합니다. 여러 세션을 받는 서버 모드와 이어가기 중 하나를 골라야 합니다.
- **현재 권장**: 서버 모드를 유지하고, 이어가기는 인계 메모와 Git 브랜치에 맡깁니다. 스크립트는 고치지 않았습니다.

Antigravity의 이어가기(`agy --remote-control -c`)는 이 문제와 관계없습니다.

### A.7 자원과 보안

#### DS220+ 자원

- 한도는 전체 RAM 18GB가 아니라 컨테이너별 설정입니다. `ai_claude`와 `ai_antigravity`는 각각 4GB, `ai_codeserver`는 2GB입니다.
- 세 컨테이너 모두 CPU 1번 코어 하나를 나눠 씁니다(`cpuset: "1"`). 0번 코어는 DSM용입니다.
- Claude 세션 하나는 약 150~400MB를 씁니다. `--capacity 8`이면 최대 3.2GB로 4GB 한도에 가깝습니다.
- `--spawn=same-dir`에서는 여러 세션이 작업 폴더 하나를 공유합니다. 동시에 여러 세션을 쓸 계획이면 `AI_RC_CLAUDE_CAPACITY`를 2~3으로 낮추거나 `AI_RC_CLAUDE_SPAWN=worktree`를 검토합니다.
- 사용량은 DSM의 Container Manager에서 봅니다.

#### 민감 정보

- `ccsync.py`는 `.pem`, `.key`, `.p12`, `.pfx`, `.pyc` 파일을 올리지 않습니다.
- API 키, 토큰, 개인 키처럼 보이는 내용이 든 스킬이나 5MB가 넘는 스킬은 push하지 않고 한 번 알려 줍니다.
- `.credentials.json`, `projects/`, `history.jsonl`, `keys/`는 동기화 대상이 아닙니다.

#### Remote Control 동작

- 서버 모드(NAS)는 네트워크가 약 10분 끊기면 프로세스가 종료됩니다. 매시간 점검 작업이 다시 띄웁니다.
- `claude remote-control --continue`는 서버가 멈춘 뒤 약 4시간 안에만 동작합니다.
- 대화 기록(`~/.claude/projects/`)과 자동 메모리(`~/.claude/projects/<경로>/memory/`)는 `ccsync` 대상이 아니라 기기마다 따로 남습니다.

---

## 부록 B. 검토 기록

### 2차 검토 (2026-12-04): 실제 코드·공식 문서 대조

| # | 초안의 서술 | 확인한 사실 | 근거 |
| :--- | :--- | :--- | :--- |
| 1 | NAS Claude는 `--capacity 8`로 자동 이어가기 | `--continue`는 `--spawn`, `--capacity`와 병용 불가 | Claude Code 공식 문서, `ai-rc.sh` |
| 2 | 데스크톱에 Tailscale SSH 구성 | Tailscale SSH 서버는 Linux·macOS만 지원 | Tailscale 공식 문서 |
| 3 | `.syncignore`가 API 키와 기기 전용 스킬을 막음 | `.syncignore`에는 `session-start-hook`만 있음 | 두 저장소의 코드 |
| 4 | Antigravity 스킬 대상은 `~/.agents/skills` | 전역 위치는 `~/.gemini/config/skills/` | Antigravity 공식 문서 |
| 5 | 18GB RAM이라 여유 | 한도는 컨테이너별 4GB·2GB와 CPU 코어 1개 | `docker-compose.yml` |
| 6 | 두 에이전트의 컨텍스트가 실시간 공유됨 | 공유되는 것은 파일뿐 | 동작 구조 |
| 7 | 노트북은 clone 후 `install.sh`만 실행 | Python이 없으면 설치 없이 `done`으로 끝남 | `install.sh` |
| 8 | NAS가 iPhone과 직접 연결 | 중계 서버 경유 | Claude Code 공식 문서 |

### 3차 검토 (2026-12-04): 명령어 없이 쓰는 관점

| # | 명령어가 필요했던 지점 | 대체 방법 | 근거 |
| :--- | :--- | :--- | :--- |
| 1 | NAS 세션 시작·복구에 SSH와 `ai-rc` | DSM 작업 스케줄러의 부팅 시·매시간·수동 실행 작업 | `ai-rc.sh`의 `launch_agent`, `cmd_boot` |
| 2 | PC에서 터미널로 `claude remote-control` | 자동 연결 설정, 입력창의 `/rc` | Claude Code 공식 문서 |
| 3 | 진행 확인을 위해 화면 주시 | Claude 앱 푸시 알림 | Claude Code 공식 문서 |
| 4 | `git push`, `git pull` | AI에게 말로 요청, IDE 동기화 버튼 | 도구 기본 기능 |
| 5 | NAS 스킬 반영에 SSH | GitHub 웹에서 `nas-stable` 병합 (계획) | 설계 제안 |
| 6 | `docker stats`로 자원 확인 | DSM Container Manager | DSM 기본 기능 |
| 7 | 데스크톱 원격 접속에 SSH | 데스크톱 Remote Control | Claude Code·Tailscale 공식 문서 |

### 확인하지 않은 것

- NAS에서 `--continue` 조합이 실제로 어떻게 실패하는지 (문서 기준 판단)
- 매시간 `ai-rc.sh start all`이 NAS에서 의도대로 복구하는지 (코드 기준 판단)
- Antigravity Remote-SSH의 Windows 호스트 실패 (포럼 보고 기준)
- `skills.json`이 심볼릭 링크 스킬 폴더를 읽는지
- DSM 호스트의 `git` 사용 가능 여부와 Wake-on-LAN 명령

### 참고 문서

- [Claude Code Remote Control](https://code.claude.com/docs/en/remote-control.md)
- [Tailscale SSH](https://tailscale.com/docs/features/tailscale-ssh)
- [Antigravity Customization discovery](https://antigravity.google/docs/customization-discovery)
- [Antigravity Hooks](https://antigravity.google/docs/hooks)
- [Antigravity Skills](https://antigravity.google/docs/skills)
- [Synology DSM 작업 스케줄러](https://kb.synology.com/ko-kr/DSM/help/DSM/AdminCenter/system_taskscheduler?version=7)
- [Antigravity Remote-SSH Windows 호스트 실패 보고](https://discuss.ai.google.dev/t/remote-ssh-fails-to-connect-to-windows-remote-host-hardcoded-bash-script-expects-unix-environment/133897)
- [Synology NAS에서 Wake-on-LAN 보내기(사용자 글)](https://www.nextofwindows.com/how-to-wake-up-windows-machine-via-wol-from-synology-nas)
