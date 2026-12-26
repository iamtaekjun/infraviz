# 제안 (PROPOSALS)

명세에 없는 AWS 서비스·API·기능이 필요하다고 판단될 때 여기에 기록만 한다 (SPEC §0 규칙 2). 채택은 사람이 결정한다.

| # | 제안 | 이유 | 영향 | 상태 |
|---|---|---|---|---|
| P-001 | `elbv2:DescribeLoadBalancerAttributes`, `elbv2:DescribeTargetGroupAttributes` 추가 | NLB cross-zone·preserve_client_ip 미수집으로 NLB 백엔드 hop이 unknown (SPEC §13-6에서 우선순위 상승으로 표시됨) | 권한 2개 추가, unknown hop 감소 | 제안 |
| P-002 | `aws_managed_network`("VPC 외부") 컨테이너 안의 리소스를 세로 한 줄 대신 격자로 배치하거나, 일정 개수(예: 10개)를 넘으면 기본으로 접고 개수만 표시 | 실계정 실행(2026-12-25)에서 VPC 밖 Lambda 36개와 S3 버킷 9개가 한 줄로 쌓여, 첫 화면의 전체 보기가 가늘고 긴 띠가 되고 VPC 구조가 읽히지 않았다. Explorer에서 VPC를 골라 Draw해야 구조가 보인다 | Viewer 레이아웃만 변경, 스키마·수집 영향 없음. 접는 경우 Tree·Table에서는 그대로 보인다 | 채택 (2026-12-25, 저장소 소유자: 격자 + 종류별 묶음) — `viewer/src/layout/elk.ts` |
| P-003 | 같은 이름으로 보이는 리소스가 여럿이면 표시 이름에 실제 리소스 이름(또는 짧은 ID)을 덧붙인다. 스냅샷의 `name` 규칙(SPEC §4: Name 태그 > 리소스 이름 > ID)은 그대로 두고 Viewer 표시만 바꾼다 | 실계정 실행(2026-12-25)에서 서로 다른 Lambda 함수 2개가 같은 Name 태그를 가져 트리·다이어그램·표에서 구별되지 않았다 | Viewer만 변경, 스키마·수집 영향 없음 | 제안 |
| P-004 | CLI가 스냅샷에 쓰는 문장(Finding 제목·설명, unresolved 사유, 수집 오류 상세)을 한국어로도 보여 주기. 예: Finding에 규칙 ID와 인자를 구조화해 두고 Viewer가 언어별 템플릿으로 문장을 만든다 | Viewer UI는 한/영 전환이 되지만(SPEC §13-12) 이 문장들은 영어로 남는다 | 스키마 MINOR 변경(구조화 필드 추가)과 규칙별 템플릿. 보류 권장: 문장이 규칙 수만큼 늘고 번역 검수 비용이 큼 | 보류 (2026-12-25) |
