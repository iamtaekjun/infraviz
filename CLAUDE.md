# infraviz — 작업 규칙

설계 명세: `docs/SPEC.md` (v0.3 통합본). **작업 전 SPEC §0 "에이전트 작업 규칙"을 따른다.** 요약:

- Phase 순서대로 진행하고, 현재 Phase의 DoD(SPEC §11)를 모두 만족한 뒤 다음으로 넘어간다. 진행 상황은 `CHANGELOG.md`.
- `allowlist.py`에 없는 AWS API를 호출하지 않는다. Allowlist 변경은 사람의 승인 사항이다.
- 실제 AWS 리소스를 만드는 명령(terraform apply/destroy 등)을 실행하지 않는다.
- 정규화·분석에서 이름·설명 문자열 매칭 같은 휴리스틱으로 관계를 만들지 않는다. 확정할 수 없으면 `unresolved`로 기록한다.
- 판정이 불확실하면 pass가 아니라 unknown을 반환한다.
- VERIFY 항목에 의존하는 코드에는 `# VERIFY: V-xxx`를 달고 보수적 기본값을 둔다. `docs/VERIFY.md`의 상태를 `verified`로 바꾸지 않는다.
- 명세가 모호하면 `docs/QUESTIONS.md`에 §13 형식으로 남기고 임시 기본값으로 진행한다. 명세에 없는 기능은 `docs/PROPOSALS.md`에 제안만 한다.

## 명령

- `make ci` — 커밋 전에 반드시 통과시킬 것 (생성 파일 drift 포함)
- `make schema` — `cli/src/infraviz/schema/` 변경 후 실행. `schema/*.json`과 `viewer/src/types/snapshot.ts`는 생성물이므로 직접 고치지 않는다.
- `make policy` — `allowlist.py` 변경 후 실행
- `make package` / `make package-smoke` — Viewer를 포함한 wheel 빌드, 격리된 pipx로 설치해 `serve` 확인
- `make perf` — S/M/L 성능 측정(로컬, 수 분). `make perf-ci`는 S만, `make ci`에 포함
- `make e2e` — Playwright (Chromium). 처음 한 번 `cd viewer && pnpm exec playwright install chromium`
- `.venv/bin/infraviz validate PATH`, `infraviz scan ...`
- 골든 갱신: `cd cli && INFRAVIZ_UPDATE_GOLDEN=1 ../.venv/bin/pytest tests/golden tests/unit` (갱신 후 diff를 반드시 검토)

## 테스트 구조

- `cli/tests/fakeaws.py` + `worlds.py`: botocore 이벤트에 붙는 상태형 가짜 AWS와 시나리오 빌더. 시나리오 테스트는 SPEC §10.2 ID(T01…)를 이름에 쓴다.
- 가짜 AWS는 직렬화·파싱을 건너뛴다. 실제 파싱 경로는 `test_moto_smoke.py`로 확인한다.

## 환경 함정

- 이 맥 환경에서는 점(.)으로 시작하는 디렉터리 안의 새 파일에 `hidden` 플래그가 붙고, Python 3.13+는 hidden `.pth`를 건너뛴다. 그래서 `.venv/bin/infraviz`가 `ModuleNotFoundError`로 실패할 수 있다 (`chflags nohidden`도 곧 다시 붙음). CLI는 `make run ARGS="..."` 또는 `PYTHONPATH=cli/src .venv/bin/python -m infraviz.main ...`로 실행한다. Makefile·pytest는 영향 없음.
- botocore `Stubber`는 `register_first`로 핸들러를 끼워 넣는다. Allowlist 가드는 `provide-client-params`에도 걸려 있으므로 이를 제거하지 말 것.

## 스킬

- `/infraviz-phase` — Phase 하나를 명세 기준으로 구현하고 DoD를 점검하는 절차
- `webapp-testing` (Playwright), `frontend-design` — Viewer 작업(Phase 1b~) 시 사용
