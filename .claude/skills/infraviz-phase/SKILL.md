---
name: infraviz-phase
description: infraviz의 다음 Phase(또는 지정한 Phase)를 docs/SPEC.md 기준으로 구현하고 DoD를 점검한다. "다음 단계 진행", "Phase 1a 시작", "DoD 확인해줘" 같은 요청에 사용.
---

# infraviz Phase 진행 절차

## 1. 현재 위치 파악
- `CHANGELOG.md`의 마지막 Phase와 "알려진 한계"를 읽는다.
- `docs/SPEC.md` §11에서 대상 Phase의 작업 목록과 **DoD 체크리스트**를 읽는다. 이전 Phase DoD가 미충족이면 그것부터 끝낸다.
- 대상 Phase가 참조하는 SPEC 절(§4~§10)을 모두 읽는다. 표(Route target 매핑, hop 정의, confidence 규칙 등)는 구현의 유일한 기준이다.

## 2. 구현 원칙 (SPEC §0, §12)
- 계층 분리: collectors는 정규화하지 않고, normalize/analyze는 AWS를 호출하지 않는다.
- 새 AWS 호출이 필요하면 멈추고 `docs/PROPOSALS.md`에 기록한다 (Allowlist 변경은 사람 승인).
- derivation 규칙, 분석 규칙, confidence 규칙, VERIFY 항목은 ID 상수로 등록하고 `docs/DERIVATION_RULES.md`·`docs/VERIFY.md`와 1:1로 맞춘다.
- 수집기는 읽는 필드를 `FIELDS_USED`로 선언한다 (`make verify-models`가 대조).
- 모호한 명세는 `docs/QUESTIONS.md`에 남기고 임시 기본값으로 진행한다. 추측으로 관계를 만들지 않는다.
- 스키마 변경 시 `make schema` 후 `schema/CHANGES.md`에 기록한다.

## 3. 테스트
- SPEC §10.2 시나리오 ID(T01~T45) 중 대상 Phase DoD에 지정된 것을 테스트 이름에 그대로 쓴다 (`test_t13_rds_single_subnet_per_az`).
- moto가 지원하지 않거나 응답이 부정확한 API는 Stubber + `cli/tests/fixtures/raw/`로 대체하고 VERIFY.md에 적는다.
- Viewer 화면 검증은 `webapp-testing` 스킬(Playwright)로 스크린샷을 찍어 확인한다.

## 4. 마무리
- `make ci` 통과.
- DoD 항목을 하나씩 근거(테스트 이름, 명령 출력)와 함께 체크한다. 충족하지 못한 항목은 숨기지 말고 이유와 함께 남긴다.
- `CHANGELOG.md`에 구현 내용, 명세 대비 변경, 알려진 한계를 기록한다.
