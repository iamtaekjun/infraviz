# 구현 중 열린 질문

명세가 모호하거나 충돌하는 지점 (SPEC §0 규칙 3). §13 형식을 따르고, **임시 기본값으로 진행 중**이다. 결정되면 SPEC §13에 옮기고 여기서 지운다.

결정 완료 (2026-11-24, SPEC §13-20·21로 이동): Q-002 리전 미확인 S3 버킷 parent = `account`, Q-003 미연결 IGW/EIGW는 노드 없이 수집 기록에 개수만 남김.

결정 완료 (2026-12-04, 저장소 소유자, SPEC §13-22~26으로 이동): Q-004 Viewer는 모르는 열거값·노드 타입을 unknown 스타일로 표시, Q-023 미검증 항목은 confidence로 반영, Q-028 규칙별 세부 판정, Q-032 `--max-paths`는 LB 백엔드만, Q-033 스키마 2.0 구조 그대로 동결.

결정 완료 (2026-12-25, 저장소 소유자, SPEC §13-27로 이동): Q-034 `scan`은 수집만 하고 끝에 `analyze` → `serve` 안내를 출력.

| # | 항목 | 임시 기본값 | 고려 사항 | 발견 위치 |
|---|---|---|---|---|
| Q-001 | VPC 노드 properties가 §4.7에 정의되지 않음. §9.4 strict 재매핑은 "모든 VPC CIDR 블록"이 필요 | `vpc` properties에 `cidr_ipv4_blocks[]`, `cidr_ipv6_blocks[]`, `is_default` 추가 | DescribeVpcs 응답으로 채울 수 있어 API 추가 없음 | Phase 0 스키마 |
| Q-005 | §12는 ESLint + Prettier를 지정했으나 Vite 템플릿 기본은 oxlint | oxlint + Prettier 사용 | ESLint 규칙 호환, 교체 비용 작음 | Phase 0 viewer |
| Q-006 | §4.8에서 `targets`·`service_registers`의 category가 표 배치 오류로 모호했음 | 둘 다 `traffic` | §8.8 `traffic_changed`가 targets를 포함 | 명세 통합 |
| Q-007 | §4.5 unresolved id `unres:{subject}:{expected_kind}`는 한 리소스에 같은 종류의 미확정이 여럿이면 충돌 (라우트 여러 개, TG 타겟 여러 개) | relationship처럼 선택적 `:{discriminator}` 접미사 (라우트 목적지, 타겟 ID) | id 형식만 확장, 필드 변화 없음 | Phase 1a T39·T09 |
| Q-008 | §4.6 `external_target` id `external:{id}`와 parent=vpc가 충돌. TGW·피어링은 여러 VPC 라우트에서 참조됨 | id를 `external:{vpc_id}:{target_id}`로 VPC별 스코프 (IP 타겟은 `external:{vpc_id}:ip:{ip}`) | 같은 TGW가 VPC 수만큼 노드가 됨. Viewer에서 묶어 보일지 Phase 1b에서 결정 | Phase 1a 정규화 |
| Q-009 | §5.7 `--role-arn`은 `sts:AssumeRole`이 필요하나 Allowlist에 없음 | `--role-arn` 미구현. 대신 `~/.aws/config` 프로파일의 `role_arn`을 사용 (botocore 자격 증명 체인이 수행) | 프로파일 경유 AssumeRole은 GuardedSession 밖에서 일어남. 자격 증명 획득용이라 수집 API는 아니지만 Allowlist 원칙상 사람의 판단 필요 | Phase 1a CLI |
| Q-010 | prefix list 항목(§5.1 수집, §7.5 평가)을 저장할 스키마 위치가 없음. `analyze`는 스냅샷만 입력으로 받음 | 최상위 `prefix_lists[]` 추가 (`entries = null`이면 조회 실패) | 사전 릴리스 규칙(§4.10)으로 버전 증가 없음 | Phase 1a 스키마 |
| Q-011 | §6.7 "awsvpc: parent = vpc"인데 DescribeServices는 VpcId를 주지 않음. 서브넷의 VPC로 판단해야 함 | 신규 도출 규칙 `DERIVE-ECS-SERVICE-VPC` (설정 서브넷이 모두 한 VPC일 때만). 서브넷 미수집이면 region + unresolved | §0 규칙 7(추측 금지)에 맞게 유일한 결론일 때만 derived | Phase 1a T16 |
| Q-012 | 배치할 수 없는 리소스(VPC 미수집 Lambda/LB/TG, 서브넷 미수집 NAT/ENI/EC2, terminated 인스턴스, deleted NAT)의 처리가 명세에 없음 | 노드를 만들지 않고 해당 operation의 `detail`에 사유와 개수를 기록 | 허용 parent가 없어 노드를 만들면 무결성 오류. unresolved는 subject 노드가 필요 | Phase 1a 정규화 |
| Q-013 | `load_balancer.rules_collected`의 NLB(규칙 개념 없음) 값 | 리스너 수집에 성공하면 true. ALB는 모든 리스너의 DescribeRules 성공까지 요구 | Phase 2a에서 의미 재확인 | Phase 1a 정규화 |
| Q-014 | 단일 호출 operation의 `items` 의미 | 성공 응답 수 (operation마다 결과 키가 달라 항목 수를 일반화하지 않음) | Coverage 화면 표시용 | Phase 1a 수집 |
| Q-015 | 라우트 테이블은 숨김 타입(§4.6)이라 `route` traffic 엣지를 캔버스에 그릴 수 없음 | 라우트는 캔버스에 그리지 않고 Detail Network 탭(서브넷 라우팅, 라우트 표)과 서브넷 채움색(routing_summary 분류)으로 표현 | 서브넷 → 게이트웨이 선을 그리면 데이터에 없는 엣지를 화면에서 만드는 셈 | Phase 1b |
| Q-016 | TG 축약 엣지의 끝이 숨김 타입 ENI(IP 타겟)일 때 표시 위치 | `eni_attached_to` 대상 인스턴스, 또는 `running_task_eni_ids`로 연결된 ECS 서비스로 표시. 둘 다 아니면 ENI를 예외적으로 그림 (`graph/visible.ts::display`) | 기록된 사실만 사용. 렌더링 정책이므로 데이터는 바뀌지 않음 | Phase 1b |
| Q-017 | UI 언어 (§13-12 영어)와 DoD 문구(한국어 "권한 문제/네트워크 오류/리전 비활성") | UI는 영어: "Permission denied" / "Network error" / "Region disabled" | 문구만 다르고 구분 기준은 동일 (`coverage/labels.ts`) | Phase 1b |
| Q-018 | §4.11 E2(스텁 parent 존재)와 E7(스텁은 자식 없음)이 trim에서 충돌. 다른 VPC의 리소스를 스텁으로 남기면 그 parent를 둘 방법이 없음 | 스텁(`out_of_scope: true`)만 parent가 스냅샷에 없어도 허용 (Python·Viewer 무결성 검사 모두) | parent 체인을 스텁으로 남기면 자식 있는 스텁이 되어 E7 위반 | Phase 1c trim |
| Q-019 | trim 후 Viewer는 `default_view.vpc_ids`로 범위를 좁혀 열므로 범위 밖 스텁이 그려지지 않음 | 범위 안 엣지의 끝점인 스텁은 범위 밖이어도 최상위에 점선으로 그림 (`graph/visible.ts`) | 스텁의 존재 이유가 "참조 대상 표시"이므로 | Phase 1c Viewer |
| Q-020 | §9.4 표에 없는 값의 리댁션 | ALB host-header 조건 값 = DNS 이름(standard+), source-ip 조건 = 주소, 그 외 조건 값·ECS 컨테이너 이름·고객 prefix list 이름 = strict에서 가명. 헬스체크 경로는 유지 | strict 리소스 이름 순번(`ec2-1`)은 스냅샷마다 달라질 수 있음. diff는 이름이 아니라 가명 ID로 추적해야 함 (Phase 2b) | Phase 1c 리댁션 |
| Q-021 | 공인 주소 판정에 문서용 대역(RFC 5737 / 3849)을 어떻게 볼지 | 공인으로 간주해 가명 처리 (Python `is_private`는 이를 사설로 봄) | 테스트·예제가 문서용 대역을 공인 주소 대용으로 씀 | Phase 1c 리댁션 |
| Q-022 | 릴리스 버전과 태그의 관계 | `cli/pyproject.toml`의 정적 버전 0.0.1, 태그 push 시 `release.yml`이 빌드·게시. 첫 태그 시 §4.10 사전 릴리스 규칙 종료 (§13-19) | 태그와 버전 불일치를 막는 검사는 아직 없음 | Phase 1c |
| Q-024 | LB 백엔드 hop 번호와 범위 | (a) 규칙 hop(`listener_rule_condition`, `weighted_forward`)을 리스너 다음 7·8번에 두고 타겟 hop은 9~12번. (b) 듀얼스택 LB도 LB → 타겟 구간은 IPv4로 평가. (c) 백엔드 경로는 해당 AZ 프런트엔드 hop 1~6을 포함 | §7.6.2 표는 타겟 hop을 7~10으로 적었으나 규칙 hop 위치를 정하지 않음. 경로 수 제어 공식에 AZ가 들어 있어 (c)로 해석 | Phase 2a-1 |
| Q-025 | EC2 경로 후보의 단위 | (ENI, family, protocol, SG가 `/0`에 허용하는 포트 구간의 합집합 중 연속 구간 하나)마다 경로 1개. 조회되지 않은 prefix list가 허용하는 구간도 후보에 넣어 unknown으로 드러냄 | 공인 주소가 없는 ENI도 SG가 `/0`을 허용하면 경로가 생기고 `public_address` fail로 blocked가 됨 (명세대로) | Phase 2a-1 |
| Q-026 | §7.7 `HopEvaluator.evaluate`의 반환형이 `list[Segment]` | `HopOutcome`(segments + evidence, missing_data, partial_ranges, candidates)을 반환 | Path 스키마의 hop 필드를 채우려면 segments 외 정보가 필요. 확장 구조의 수용 기준(planner 추가만으로 새 path_type)은 유지 | Phase 2a-1 |
| Q-027 | §7.8 Finding ID 공식(`rule_id, version, exposure_type, resource_ids, path_id`)에 category가 없음. 한 경로에서 pass 구간(exposure)과 unknown 구간(potential)을 따로 산출하면(§7.3) ID가 같아져 E1 위반 | 해시 입력에 category 추가 | diff 추적성은 유지 (같은 Finding은 같은 category) | Phase 2a-2 |
| Q-029 | §7.2 CONF-UNVERIFIED가 읽을 VERIFY 상태의 위치 | `infraviz/verify_status.py`에 데이터로 두고 `docs/VERIFY.md`와 일치를 테스트로 강제. 상태 변경은 사람이 두 곳 모두 수정 | 현재 V-006 외 전부 미검증이라 대부분의 네트워크 Finding이 confidence medium 이하 | Phase 2a-2 |
| Q-030 | §8.8은 diff 결과 파일 형식을 정하지 않음 | `schema/diff.schema.json` (Pydantic `SnapshotDiff`, diff_version 1.0): old/new 스냅샷 참조(계정, 수집 시각, 리댁션, 노드·관계 수), `changes`, `volatile_changes`, `replacement_candidates`. Viewer는 같은 스키마로 검증하고, 열린 스냅샷이 diff의 new와 다르면 경고 | 노드·관계 수는 같은 초에 찍힌 두 스캔을 구분하기 위한 보조 값 | Phase 2b |
| Q-031 | diff 분류 세부 | (a) exposure_change: Finding은 (rule_id, resource_ids, path_id)로 짝지어 생성·해소·범주 변화, 경로는 path id별 verdict 변화. (b) attachment_changed의 1-hop 영향은 관계 양 끝. (c) property_changed에 이름·태그 포함. (d) 휘발 필드는 §8.8 목록(타겟 health, ECS running_count·running_task_eni_ids)만. 수집 시각·duration은 애초에 비교하지 않음 | 경로 수준 영향 분석(blast radius)은 Phase 3 | Phase 2b |
