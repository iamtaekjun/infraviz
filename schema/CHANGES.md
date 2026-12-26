# Snapshot schema changes

스키마 변경 PR은 여기에 변경 내용과 마이그레이션 여부를 기록한다 (SPEC §4.10).
첫 공개 릴리스 전까지는 사전 릴리스 규칙에 따라 2.0을 버전 증가 없이 변경할 수 있다.

## 2.0 동결 (v0.1.0, 2026-12-25)
- 첫 공개 릴리스부터 스냅샷 스키마 2.0을 동결한다. 이후 변경은 SPEC §4.10의 MINOR/MAJOR 규칙을 따른다 (하위 호환 추가는 MINOR, 그 밖은 MAJOR와 `infraviz migrate`).
- 동결 전 마지막 결정: SPEC §13-22~26 (Q-033 구조 그대로 동결, Q-004 Viewer는 모르는 값을 unknown으로 표시).

## 2.0 (사전 릴리스)
- 초기 정의: SPEC v0.3 §4, §7.1, §7.2, §7.7, §7.10.
- `vpc` properties에 `cidr_ipv4_blocks`, `cidr_ipv6_blocks`, `is_default` 추가 (docs/QUESTIONS.md Q-001). 마이그레이션 불필요.
- (Phase 1a) 최상위 `prefix_lists[]` 추가 (docs/QUESTIONS.md Q-010). 마이그레이션 불필요.
- (Phase 1a) `s3_bucket`의 허용 parent에 `account` 추가 (SPEC §13-20). topology.json만 변경.

## diff 1.0
- `schema/diff.schema.json` 신설 (docs/QUESTIONS.md Q-030). 스냅샷 스키마와 별개로 버전을 관리한다.
