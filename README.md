<div align="center">

# evidence-first-claude

**명세로 시작하고, 테스트로 증명하고, 숫자에는 출처를 다는 Claude Code 하네스**

![core skills](https://img.shields.io/badge/core%20skills-5-4c6ef5) ![packs](https://img.shields.io/badge/packs-2-15aabf) ![hooks](https://img.shields.io/badge/hooks-3-12b886) ![routing eval](https://img.shields.io/badge/routing%20eval-36%20cases%20×%203%20models-fab005) ![format](https://img.shields.io/badge/format-SKILL.md-868e96) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

</div>

> AI 에이전트가 가장 그럴듯하게 틀리는 곳은 숫자다.
> 이 하네스는 문서의 모든 숫자가 그 숫자를 만든 코드와 결과 파일로 거슬러 올라가게 만들고,
> 스킬이 늘어나도 모델이 맞는 스킬을 고르는지 평가셋으로 지킨다.

## 한눈에 보기

```mermaid
flowchart LR
    A["기능 정의서"] --> B["/spec<br/>요구사항 · 설계 · 테스트 케이스"]
    B --> C{"사람이 확정"}
    C -- 수정 --> B
    C -- 확정 --> D["/tdd-step<br/>테스트 먼저 → 구현"]
    D --> E["hook<br/>편집마다 테스트 · 린트"]
    E -- 실패 --> D
    E -- 통과 --> F["/review<br/>분리된 맥락에서 검토"]
    F --> G["/claim-check<br/>숫자 = 결과 파일"]
    G --> H["/journal<br/>판단과 실수 기록"]
```

## 다른 하네스와 다른 점

| | 흔한 설정 모음 | evidence-first-claude |
|---|---|---|
| 문서의 숫자 | 에이전트가 쓴 그대로 | 결과 JSON에서 렌더링, 출처 없는 숫자는 hook과 CI가 차단 |
| 스킬이 늘어날 때 | 전부 넣거나 손으로 고름 | Core · Pack · Local 세 계층, 이름과 설명 겹침을 CI가 검사 |
| 스킬 선택이 맞는지 | 써 보며 감으로 | 평가셋으로 모델별 정확도를 재고, 떨어지면 CI 실패 |
| 검토 | 같은 대화에서 자기 검토 | 작성 맥락을 모르는 reviewer 서브에이전트 |

## 이럴 때 → 이 스킬

<!-- skills:start -->
| 이럴 때 | 스킬 | 층 | 하는 일 |
|---|---|---|---|
| “결과 정리”, “리포트 작성”, “README에 성능 추가” | [`/claim-check`](core/skills/claim-check/SKILL.md) | Core | README, 리포트, 분석 결과 문서에 숫자(지표, 개수, 비율, 시간)를 쓰거나 고칠 때, 숫자를 직접 타이핑하지 않고 결과 파일(JSON)에서 자리 표시로 채운 뒤 근거 없는 숫자가 남았는지 검사한다. |
| “오늘 정리”, “일지”, “작업 기록” | [`/journal`](core/skills/journal/SKILL.md) | Core | 오늘 한 작업을 docs/journal.md에 기록한다. |
| “리뷰해 줘”, “검토”, “PR 올리기 전에 확인” | [`/review`](core/skills/review/SKILL.md) | Core | 지금까지의 변경(diff)을 작성한 맥락과 분리된 reviewer 서브에이전트에게 넘겨, 명세 대비 누락, 버그, 데이터 누수, 근거 없는 숫자를 찾게 한다. |
| “명세부터”, “설계부터”, “요구사항 정리” | [`/spec`](core/skills/spec/SKILL.md) | Core | 기능 정의서, 화면 설계, 요구사항 메모를 받아 코드를 쓰기 전에 요구사항, 설계(모듈, DB, API), 상세 테스트 케이스를 한 문서로 확정한다. |
| “다음 단계 진행”, “TODO 이어서”, “테스트 먼저 구현” | [`/tdd-step`](core/skills/tdd-step/SKILL.md) | Core | 확정된 명세(docs/spec/)의 구현 TODO에서 다음 항목 하나를 골라, 실패하는 테스트를 먼저 쓰고 그 테스트가 통과할 만큼만 구현한 뒤 멈춘다. |
| “가설 검증”, “SQL로 확인”, “데이터로 맞는지 봐 줘” | [`/data-analysis:sql-hypothesis`](packs/data-analysis/skills/sql-hypothesis/SKILL.md) | Pack: data-analysis | 데이터에 대한 가설 하나를 SQL(DuckDB 등)로 검증한다. |
| “모델 학습”, “모델 비교”, “성능 평가” | [`/ml-eval:model-eval`](packs/ml-eval/skills/model-eval/SKILL.md) | Pack: ml-eval | 예측 모델(분류, 회귀, 랭킹)을 만들거나 비교할 때, 시간 순서 분할로 데이터 누수를 막고 단순 베이스라인부터 비교하며 문제에 맞는 지표를 이유와 함께 고른다. |
<!-- skills:end -->

Pack 스킬은 플러그인이라 `/<pack>:<skill>`로 호출되고, 필요한 프로젝트에만 설치합니다.

## 근거 없는 숫자를 막는 법 (claim-check)

```markdown
<!-- reports/model.md.tmpl -->
테스트 기간 PR-AUC는 {{ results/model.json#/test/pr_auc | .3f }}이다.
```

```bash
python .claude/tools/claim_check.py render   # .md.tmpl → .md, 맨 아래에 출처 주석
python .claude/tools/claim_check.py check    # 직접 쓴 숫자, 없는 키, 오래된 렌더링을 찾음
```

- 결과 파일이 바뀌었는데 다시 렌더링하지 않으면 `check`가 실패합니다.
- 템플릿에 숫자를 직접 쓰면 실패합니다. 날짜, 버전, 목록 번호, 코드, `S3`·`gpt-6` 같은 이름은 제외됩니다.
- 출처가 문서 밖에 있으면 그 줄에 `<!-- claim:ok 출처 -->`를 붙입니다. 이유 없이 붙이면 실패합니다.
- 작업을 끝낼 때 Stop hook이 `check`를 돌려, 통과하지 못하면 에이전트가 마무리하지 못합니다.

이 README도 같은 방식으로 만듭니다. 위 배지의 숫자는 `docs/stats.json`(코드가 생성)에서 채워집니다.

## 스킬이 늘어날 때 (세 계층과 routing eval)

| 계층 | 위치 | 켜는 방식 |
|---|---|---|
| **Core** | `~/.claude/skills/` | 항상. 어느 프로젝트에서나 쓰는 작업 방식 |
| **Pack** | 플러그인 (`packs/`) | 프로젝트마다 필요한 도메인만 설치 |
| **Local** | 프로젝트 `.claude/skills/` | 그 프로젝트에서만 |

- **스킬은 방법, `harness.toml`은 값:** 프로젝트마다 다른 명령과 경로 때문에 스킬을 복사하지 않습니다.
- **두 번 쓰이면 승격:** Local → Pack → Core. 결정은 `docs/decisions.md`에 남깁니다.
- **선택 정확도를 잽니다:** `eval/routing_cases.jsonl`의 요청마다 정답 스킬을 정해 두고, `eval/models.toml`의 모델들이 맞게 고르는지 확인합니다. 결과는 Actions 요약과 `eval/results/summary.md`에 남습니다.

자세한 규칙과 한계는 [docs/design.md](docs/design.md)에 있습니다.

### 최근 routing eval 결과

Actions 탭에서 routing-eval을 main 기준으로 실행하면, Actions가 `eval/latest.json`을 갱신하고 이 표를 다시 렌더링해 커밋합니다. 표의 숫자도 claim-check로 결과 파일에서 채웁니다.

<!-- routing:start -->
![routing eval](https://img.shields.io/badge/routing%20eval-3%2F3%20models%20pass-brightgreen)

마지막 실행 2026-12-07 18:42 UTC · 커밋 870e2da · 평가 요청 36개 · 목록에 올린 스킬 7개

| 모델 | 정답 스킬 선택 | 불필요한데 호출 | 필요한데 안 부름 | 형식 오류 | 관문 |
|---|---|---|---|---|---|
| anthropic:claude-haiku-5-5 | 100.0% | 0.0% | 0.0% | 0 | pass |
| anthropic:claude-sonnet-5-5 | 100.0% | 0.0% | 0.0% | 0 | pass |
| openai:gpt-6-luna | 100.0% | 0.0% | 0.0% | 0 | pass |
<!-- routing:end -->

## 구조

```text
evidence-first-claude/
├── core/
│   ├── skills/{spec,tdd-step,review,journal,claim-check}/SKILL.md
│   └── agents/reviewer.md          # /review가 부르는 검토 전용 서브에이전트
├── packs/                          # 플러그인 (이 레포가 marketplace)
│   ├── data-analysis/              # /data-analysis:sql-hypothesis
│   └── ml-eval/                    # /ml-eval:model-eval
├── templates/                      # install.sh init이 프로젝트에 복사
│   ├── CLAUDE.md
│   ├── harness.toml
│   ├── settings.json               # hook 등록
│   └── hooks/                      # guard_bash, after_edit, stop_check
├── tools/
│   ├── claim_check.py
│   ├── skill_lint.py
│   ├── gen_readme.py
│   └── route_eval/                 # 스킬 선택 평가
├── eval/                           # 평가셋, 모델 목록, 기준선
└── .github/workflows/              # ci, routing-eval, claude-review
```

## 설치

```bash
git clone https://github.com/hyonzin/evidence-first-claude.git
cd evidence-first-claude
./install.sh                      # Core 스킬과 reviewer를 ~/.claude에 링크
./install.sh init ~/code/my-proj  # 프로젝트에 CLAUDE.md, harness.toml, hook, claim_check 복사
./install.sh packs                # 이 레포를 플러그인 marketplace로 등록
claude plugin install data-analysis@evidence-first-packs --scope project
```

routing eval을 직접 돌리려면:

```bash
pip install -e ".[eval]"
export ANTHROPIC_API_KEY=... OPENAI_API_KEY=...
python -m tools.route_eval.run                 # 모델별 정확도, 관문 통과 여부
python -m tools.route_eval.run --update-baseline
```

## 이 하네스로 만든 프로젝트

| 프로젝트 | 내용 | 쓴 스킬 |
|---|---|---|
| _첫 프로젝트 진행 중_ | | |

<!-- | [olist-insights](https://github.com/hyonzin/olist-insights) | 이커머스 공개 데이터로 SQL 가설 검증과 낮은 리뷰 점수 예측 | `/spec` `/tdd-step` `/review` `/claim-check` `/journal` `/data-analysis:sql-hypothesis` `/ml-eval:model-eval` | -->

## 배운 것

> 프로젝트를 진행하며 채웁니다: 잘 된 것, 에이전트가 틀린 사례와 잡아낸 방법, 맡기지 않기로 한 일.

<!-- claim-check provenance (generated from README.md.tmpl; do not edit by hand)
docs/stats.json#/core_skills = 5 (sha 78ba121787bb)
docs/stats.json#/packs = 2 (sha 78ba121787bb)
docs/stats.json#/hooks = 3 (sha 78ba121787bb)
docs/stats.json#/eval_cases = 36 (sha 78ba121787bb)
docs/stats.json#/eval_models = 3 (sha 78ba121787bb)
eval/latest.json#/badge/message = 3%2F3%20models%20pass (sha 62576653226f)
eval/latest.json#/badge/color = brightgreen (sha 62576653226f)
eval/latest.json#/run_at = 2026-12-07 18:42 UTC (sha 62576653226f)
eval/latest.json#/commit = 870e2da (sha 62576653226f)
eval/latest.json#/cases = 36 (sha 62576653226f)
eval/latest.json#/skills = 7 (sha 62576653226f)
eval/latest.json#/models/0/model = anthropic:claude-haiku-5-5 (sha 62576653226f)
eval/latest.json#/models/0/accuracy = 100.0% (sha 62576653226f)
eval/latest.json#/models/0/false_trigger_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/0/miss_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/0/invalid = 0 (sha 62576653226f)
eval/latest.json#/models/0/gate = pass (sha 62576653226f)
eval/latest.json#/models/1/model = anthropic:claude-sonnet-5-5 (sha 62576653226f)
eval/latest.json#/models/1/accuracy = 100.0% (sha 62576653226f)
eval/latest.json#/models/1/false_trigger_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/1/miss_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/1/invalid = 0 (sha 62576653226f)
eval/latest.json#/models/1/gate = pass (sha 62576653226f)
eval/latest.json#/models/2/model = openai:gpt-6-luna (sha 62576653226f)
eval/latest.json#/models/2/accuracy = 100.0% (sha 62576653226f)
eval/latest.json#/models/2/false_trigger_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/2/miss_rate = 0.0% (sha 62576653226f)
eval/latest.json#/models/2/invalid = 0 (sha 62576653226f)
eval/latest.json#/models/2/gate = pass (sha 62576653226f)
-->
