# Changelog

## v0.1.0 — 첫 공개 알파 (릴리스 준비 2026-12-25)

명세 v0.3의 Phase 0~2c 전체: 읽기 전용 수집, Account › Region › VPC › AZ › Subnet 다이어그램, 인터넷 인바운드 경로의 홉 단위 판정과 Finding, 리댁션(basic/standard/strict), trim, 스냅샷 diff, SVG·PNG·draw.io 내보내기, 영어/한국어 Viewer. 스냅샷 스키마 2.0을 동결한다(`schema/CHANGES.md`).

- 검증: 가짜 AWS·moto 테스트, 샌드박스 계정 두 구성(2026-11-27), 운영 중인 실계정 읽기 전용 실행(2026-12-25). `docs/VERIFY.md`의 많은 항목은 아직 미검증이라 결과는 참고 의견이다
- 패키징: PyPI 설명(`cli/README.md`)과 저장소 링크·분류 추가. 릴리스 워크플로가 Pages 배포를 직접 호출하도록 수정 (`GITHUB_TOKEN`으로 만든 릴리스는 `release: published` 워크플로를 실행하지 않는다)
- 알려진 한계: README "Known limitations"와 `docs/LIMITATIONS.md`. 다음 순서는 `docs/RELEASE.md` §8

아래 "미배포" 절들이 이 릴리스에 들어가는 개발 기록이다.

## 미배포 — `scan` 뒤 분석 안내 (2026-12-25)

- Q-034 결정(저장소 소유자, B안, SPEC §13-27): `scan`이 스냅샷을 쓴 뒤 stderr에 `next: run "infraviz analyze PATH" … then "infraviz serve PATH"`를 출력. 명령 구조는 그대로
- 테스트 `test_scan_points_to_analyze` (수정 전 실패 확인)

## 미배포 — strict 리댁션 사설 주소 결함 수정 (2026-12-25)

- 결함: strict는 VPC 사설 대역을 합성 블록으로 옮겨야 하는데(SPEC §9.4), 합성 블록을 `10.0.0.0/8` 처음부터 순차 배정해 `10.0.0.0/16`·`10.0.0.0/21`처럼 흔한 대역은 자기 자신에게 매핑됐다. README용 실계정 캡처를 strict로 만들다 실제 서브넷 대역이 남은 것을 보고 발견. 기존 strict 골든(`sample-strict.json`)도 원본과 같은 주소였다
- 수정 (저장소 소유자 승인, SPEC §9.4 2단계 갱신): 풀마다 salt에서 할당 시작점을 정하고, 원본과 같은 범위의 자리는 건너뛴다. 겹침 금지·풀 순서·소진 시 실패는 그대로, 같은 salt면 같은 결과라 diff 호환성 유지
- 테스트: `test_t43_strict_moves_the_most_common_vpc_range`(수정 전 실패 확인: `10.0.0.0/16` → `10.0.0.0/16`). `sample-strict.json` 갱신, 바뀐 줄은 IP·CIDR 20줄뿐이고 블록 안 오프셋과 포함 관계는 그대로

## 미배포 — 실계정 실행 (2026-12-25)

운영 중인 실계정에서 소유자 승인을 받아, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set으로 `scan --dump-raw` → `analyze`를 실행했다 (ap-northeast-2, 코드 `67d781a`). 샌드박스와 달리 대조용 정답 구성이 없어 대조 테스트는 돌리지 않았다. 계정 식별 정보는 기록하지 않는다.

- 수집 10초, 종료 코드 0, `validate` 통과, 노드 81·관계 33, unresolved 0
- 정책 액션 36개 중 34개 실제 호출, AccessDenied 0건. 미실행은 `ecs:DescribeTasks`(실행 중 태스크 없음), `s3:GetBucketLocation`(BucketRegion 있음)
- 경로 4개 모두 공개 ALB 80/443 `reachable_by_config`, 대상 그룹에 타깃이 없어 리스너에서 끝남. Finding 6건 (내용은 계정 소유자에게 전달하고 여기에는 기록하지 않음)
- VERIFY 메모 추가: V-001(Lambda env after-call 제거 L4), V-002(34/36), V-008(NoSuchTagSet 원문), V-009(blackhole 라우트에서 NetworkInterfaceId 동반), V-010(ALB), V-013(Variables dict). 상태 판정은 사람 몫
- 수집·분석 코드 결함은 발견되지 않음. NLB(V-010·V-012)와 실행 중인 ECS 태스크는 이 계정·리전에 없어 미확인
- Viewer 결함: 범례에 blackhole·other 서브넷 색이 없었다 (기본 라우트가 중지된 인스턴스를 가리키는 서브넷이 설명 없는 색으로 그려짐) → 범례에 두 항목 추가, E2E `the legend has a swatch for every subnet fill on the canvas`(T06 골든, 수정 전 실패 확인)
- 사용성: VPC 밖 리소스가 한 줄로 쌓여 전체 보기가 읽히지 않음 → `docs/PROPOSALS.md` P-002

## 미배포 — 스키마 동결 전 결정 (2026-12-04)

저장소 소유자가 결정, SPEC §13-22~26으로 이동 (QUESTIONS.md에서 삭제).

- Q-033: evidence 중복 제거 없이 스키마 2.0 구조 그대로 동결. 근거: M 합성 스냅샷 24.7 MB 중 evidence 9.97 MB인데 서로 다른 항목은 161개뿐이고, gzip만으로 0.47 MB가 된다. 크기 대응은 필요할 때 `.json.gz` 저장을 하위 호환 MINOR로 추가
- Q-004 구현: Viewer는 enum을 문자열로 풀고 판별 유니온에 모르는 태그를 허용한 스키마 사본으로 검증 (`viewer/src/load/lenient.ts`, diff 파일 포함). 모르는 노드 타입은 점선 테두리와 "Unknown type (…)" 라벨, 모르는 열거값은 "Unknown (…)". 무결성 검사는 모르는 타입·kind의 허용 관계를 판정하지 않고 parent 존재만 확인. 배포 스키마(`schema/*.json`)는 그대로 엄격
- 테스트: Vitest 3개(모르는 노드 타입 수용과 parent 검사, 모르는 열거값 수용, 아는 타입의 형태 오류는 계속 거부), E2E 1개(모르는 타입을 unknown 스타일로 그림). 기존 "모르는 노드 타입 거부" 테스트는 결정에 따라 대체
- Q-023·Q-028·Q-032: 임시 기본값을 그대로 확정 (코드 변경 없음)
- README 알파 경고를 "실계정에서 일부 검증"으로 갱신

## 미배포 — 첫 샌드박스 실행 (2026-11-27)

사람이 개인 샌드박스 계정에서 `cheap.tfvars` 구성(NAT·ALB·RDS 없음)으로 apply → 대조 테스트 → destroy를 수행했다. `docs/VERIFY.md` 상태 기록은 사람 몫이다.

### 결과
- `tests/sandbox`: 4 passed, 3 skipped (T08·T09 ALB, T13 RDS는 구성상 skip). 커밋된 읽기 전용 정책으로 수집한 API 호출에서 AccessDenied 0건
- 계정에 원래 있던 버킷이 S3-002(high, 버킷 정책 공개)로 탐지됨 → 계정 소유자가 삭제 → 재스캔에서 사라짐 확인
- destroy 후 state 비어 있음, 샌드박스 태그 VPC·EC2·ENI·IAM 역할·버킷 0개 확인

### 발견과 조치
- 루트 사용자는 역할을 assume할 수 없다 → 샌드박스 README 0단계에 IAM 사용자 사용 명시
- `aws login` 프로파일은 botocore에 `awscrt`가 있어야 읽힌다 (`MissingDependencyException`) → `infraviz[login]` extra 추가, `scan`이 종료 코드 2와 설치 안내를 출력 (`test_exit_2_with_hint_when_login_credentials_need_crt`), README 두 곳에 안내

### 전체 구성 실행 (같은 날, 코드 `0de4428`)
- NAT·ALB·RDS를 켠 기본 구성으로 apply → 대조 테스트 → destroy (apply·destroy는 사람이 실행)
- `tests/sandbox`: 7 passed, skip 0 (T02 NAT 분기 `nat_egress`, T08, T09, T13 포함). 정책 액션 36개 중 27개 실호출, AccessDenied 0건
- 경로 판정: 공개 ALB → 인스턴스·보조 ENI(80) `reachable_by_config`, ALB → VPC 밖 IP 대상 `indeterminate`, 인터넷 → 비공개 RDS(5432) `blocked`. Finding은 NET-002·S3-001(모두 low)
- VERIFY 메모 추가: V-001(after-call 변경 L4 확인), V-002(27/36), V-008(오류 코드 2개 원문 확인), V-010(ALB), V-014(false 경우). 상태 판정은 사람 몫
- destroy 후 state, VPC·EC2·ENI·NAT·EIP·ALB·대상 그룹·RDS·수동 스냅샷·Secret·역할·버킷 0개 확인

### 남은 것
- V-002 미실행 액션 9개(ECS·Lambda ListTags·prefix list·GetBucketLocation), V-008 NoSuchTagSet, NLB(V-010·V-012), 공개 RDS(V-014) — 샌드박스 구성 확장이 필요

## 미배포 — 공개 준비 (2026-11-25)

- 커밋 작성자 이메일을 GitHub noreply로 재작성 (공개 전, 저장소가 private이고 fork가 없을 때)
- 영문 `README.md` + 한국어 `README.ko.md`, 알파 경고, AI 협업 사실 명시. 영문판 한계 절이 SPEC §14 항목 수와 같은지 테스트
- `SECURITY.md`(비공개 제보, 실제 스냅샷 첨부 금지), `CONTRIBUTING.md`, 이슈 템플릿
- 서드파티 고지: Viewer 빌드 때 운영 의존성 37개의 라이선스 전문을 `THIRD_PARTY_NOTICES.txt`로 생성 (IBM Plex OFL-1.1, elkjs EPL-2.0 소스 위치 포함). wheel에 `LICENSE`와 고지 파일 포함
- `release.yml`: 태그·버전 일치 검사 → CI → wheel → PyPI trusted publishing → GitHub 프리릴리스. `pages.yml`: 릴리스 때 Viewer를 GitHub Pages에 배포
- 샌드박스 Terraform과 실계정 대조 테스트 (`cli/tests/sandbox/`)
- 공개 체크리스트 `docs/RELEASE.md`, 열린 질문 Q-033 (스키마 동결 전 결정)

## Phase 2c — 성능·안정화 (2026-11-25)

### 구현
- `tools/gen_synthetic.py --size S|M|L --seed N --mode raw|snapshot`: seed로 재현 가능한 합성 계정 (S 1,000 / M 5,000 / L 20,000 노드)
- `tools/perf.py`: normalize + analyze 시간, 피크 메모리(크기별 별도 프로세스), 경로 수, 스냅샷 크기. `--check-x`로 회귀 판정
- `run_scan(timings=...)`: 단계별 시간 기록
- Viewer: 로드 + 검증 + 무결성 시간 기록(`loadMs`), `e2e/perf.spec.ts`(로드, Explorer 테이블, 범위 지정 레이아웃, 1,000 노드 초과 시 범위 선택 안내 확인)
- `make perf`(S/M/L, 로컬), `make perf-ci`(S, 목표의 2배 초과 시 실패, `make ci`·GitHub Actions 포함)

### DoD 점검
- [x] S/M/L 측정 결과 기록, 목표 미달 항목은 원인과 조치 계획 기록 — `docs/PERF.md`. 모든 항목이 목표 안 (L: normalize+analyze 3.91초/목표 180초, 피크 1.2 GB/3 GB, Viewer 로드 271 ms/15초)
- [x] CI에서 S 크기 회귀 테스트 동작 — `make perf-ci`

### 명세 대비 변경·발견
- Q-032: `--max-paths`는 LB 백엔드에만 적용.
- 가장 먼저 한계에 닿는 것은 시간이 아니라 스냅샷 크기다 (L 74 MB, evidence 중복). Phase 3 후보로 기록.

### 알려진 한계
- 측정은 수집 시간을 제외한다. 실계정 수집 시간은 Sandbox 실측(§10.4)이 필요하다.
- 측정 하드웨어는 Apple M4 한 대다. 다른 환경의 값은 `make perf`로 다시 재야 한다.

## Phase 2b — 구조적 Diff (2026-11-25)

### 구현
- `infraviz diff OLD NEW [--out] [--include-volatile]`: 변경 분류 7종(§8.8 우선순위), 휘발 필드 분리, 교체 후보 그룹(`heuristic: true`, 표시 전용), 리댁션 level·salt fingerprint 불일치 시 exit 2, 1-hop 영향 리소스 (SG → 사용 리소스, NACL·라우트 테이블 → 연결 서브넷과 그 안의 리소스, 부착 변경 → 양 끝)
- diff 파일 형식 `schema/diff.schema.json`과 TS 타입 (Q-030)
- Viewer Diff 탭: diff 파일 열기와 스냅샷 짝 검사, 분류별 변경 목록(property_changed는 접힘), 휘발 변경 포함 토글, 교체 후보 표시, 캔버스 색 표시(추가 초록, 변경 노랑, 삭제 빨강 유령 노드), 변경 클릭 시 해당 리소스·관계·경로로 이동

### DoD 점검
- [x] 분류별 golden diff (SG 부착 변경, 서브넷 이동, 라우트 변경, Finding 해소) — `tests/golden/test_diff.py` (`D-sg-attachment`, `D-subnet-move`, `D-route`, `diff-sample` 골든)
- [x] 휘발 필드만 바뀐 두 스냅샷의 기본 diff가 비어 있음 — `test_volatile_only_changes_are_kept_out_of_the_default_diff`
- [x] SG 규칙 변경 diff에 영향 ENI·리소스 목록 포함 — `test_sg_rule_change_lists_affected_resources`
- [x] fingerprint 불일치 시 exit 2 — `test_cli_exit_2_on_fingerprint_mismatch`
- Viewer: `e2e/diff.spec.ts` 3종

### 명세 대비 변경·발견
- Q-030(diff 파일 형식), Q-031(분류 세부).
- 테스트 픽스처는 수집 시각이 고정이라, "계정 + 수집 시각"만으로는 diff와 스냅샷의 짝을 확인할 수 없었다. 실제로도 같은 초에 두 번 스캔하면 같은 문제가 생긴다. diff에 노드·관계 수를 함께 기록해 구분한다.

### 알려진 한계
- 경로 수준 변경 영향 분석(blast radius)은 Phase 3.
- 유령 노드는 옛 parent가 새 스냅샷에도 있을 때 그 안에, 없으면 최상위에 그린다.

## Phase 2a-2 — 규칙·Finding·경로 UI (2026-11-24)

### 구현
- 규칙 계약(`RuleSpec`)과 엔진: 리전별 coverage 자동 산출(필수 operation 실패 → 규칙 미실행, 부분 → partially_evaluated), confidence 계산, 안정적 Finding ID, `produces` 위반 시 실패, unknown hop이 있는 configuration_exposure 차단
- confidence 엔진 (§7.2 규칙 8종), VERIFY 상태 데이터(`verify_status.py`)
- 규칙 9종: NET-001(EC2), NET-002(LB, 리스너 × family당 1개), NET-003(RDS), NET-004(관리·DB 포트), NET-005(ICMP), NET-006(AZ 불일치), NET-007(장애 조치 불일치), S3-001(유효 BPA), S3-002(정책 상태·ACL 공개)
- analysis_coverage: 규칙 × 리전 상태, 플래너 note(미지원 프로토콜, 경로 상한, RDS IPv6 등), 고정 미평가 목록 13종
- `examples/sample-snapshot.json`을 scan + analyze 출력으로 갱신
- Viewer: Findings 화면(심각도 필터), Paths 목록(결과·family·포트·대상 유형 필터), 경로 상세(AZ 탭 비교와 불일치 안내, 포트 구간 표, 리스너 규칙·인증·리다이렉트, 제한 출처, 장애 조치 결과, hop 표, RDS 후보 서브넷, 근거), 캔버스 경로 강조와 임시 Internet 노드, 리소스 Detail의 "인터넷에서 들어오는 경로"

### DoD 점검
- [x] 규칙별 양성·음성 테스트, `produces` 위반 테스트, T45 — `tests/golden/test_rules.py` (NET-001~007, S3-001~002 각각 산출·미산출, `test_t45_*` 3종)
- [x] confidence 규칙별 적용 여부 테이블 테스트 — `test_confidence_rule_table` (8개 규칙 + 기본값 + 조합) 및 실제 데이터로 CONF-APPLIANCE-ROUTE·CONF-PARTIAL-COLLECTION·CONF-UNKNOWN-1·CONF-DERIVED-EVIDENCE 확인
- [x] `configuration_exposure`는 unknown hop이 없을 때만 생성 (속성 기반) — `test_exposure_only_without_unknown_hops` (hypothesis 300예) + 엔진의 런타임 검사
- [x] 경로 선택 시 AZ별 hop 표와 Canvas 강조 (Playwright) — `e2e/analysis.spec.ts` 5종

### 명세 대비 변경·발견
- **Q-027**: Finding ID에 category 추가 (명세 공식대로면 ID 충돌).
- Q-028: 차단된 경로에는 risk Finding을 내지 않는 등 규칙 세부 결정. Q-029: VERIFY 상태 데이터 위치.
- 현재 VERIFY 항목이 V-006을 빼고 모두 미검증이라, 네트워크 Finding은 CONF-UNVERIFIED로 confidence가 최대 medium이다. Sandbox 검증(L4)을 해야 high가 나온다.

### 알려진 한계
- 규칙별 severity는 §13-13 기본값이며 조직 기준에 맞춘 조정은 사람의 판단이다.
- Viewer는 경로를 계산하지 않는다. 대화형 경로 질의는 Phase 3.

## Phase 2a-1 — 경로 엔진 (2026-11-24)

### 구현
- `analyze/segments.py`: 포트 구간 합성(fail > unknown > pass), 구간 상한 64, verdict 4종 (§7.3)
- HopEvaluator 11종 (`analyze/hops/`): `public_address`, `route_to_internet`, `nacl_inbound`, `nacl_return`, `security_group`, `lb_public_node`, `listener`, `listener_rule_condition`, `weighted_forward`, `target_resolution`, `rds_public_endpoint`. 방향·출발지 종류(대표 인터넷 주소 / 내부 CIDR·SG)를 입력으로 받아 타겟 hop에서도 재사용
  - NACL: 대표 인터넷 주소는 `/0` 항목만 매치, 앞선 좁은 CIDR은 `partial_ranges`, 포트 경계로 구간 분할, 반환 트래픽은 임시 포트 범위 전체 기준 (§7.4)
  - SG: 규칙 합집합, `/0`만 인터넷 매치, 좁은 대역은 `restricted_sources`, prefix list 항목 해석(미조회 시 unknown), 내부 출발지는 CIDR 포함·SG 참조로 판정, NLB는 클라이언트 IP 보존 미수집으로 unknown (§7.5)
- PathPlanner 3종: `ec2_inbound`, `lb_inbound`(AZ별 프런트엔드, 규칙·가중치·인증·리다이렉트, 타겟 해석, `--max-paths` 시 TG당 대표 타겟), `rds_inbound`(후보 서브넷 전수 평가, 결과 불일치 시 unknown, Multi-AZ failover verdict)
- `infraviz analyze PATH [--max-paths N] [--out PATH]`: 경로를 스냅샷에 기록. 지원하지 않는 프로토콜·경로 상한 등은 note로 출력 (coverage 기록은 2a-2)
- 리댁션이 경로 데이터(via의 리스너·TG ARN, 조건 요약, partial_ranges, restricted_sources)까지 처리하도록 보강

### DoD 점검
- [x] segment 연산 속성 기반 테스트 (교차·합성 규칙, 64개 상한) — `tests/unit/test_segments.py` (hypothesis)
- [x] T02, T03, T07, T11, T28–T38 경로 기대값 — `tests/golden/test_paths.py` (각 시나리오의 hop 결과·verdict·attributes를 직접 단언하고 골든 `P-T*.json`으로 출력 고정)
- [x] 같은 입력으로 두 번 실행 시 paths가 바이트 단위로 같음 — `test_paths_are_byte_identical_across_runs`

### 명세 대비 변경·발견
- **Q-023**: §0 규칙 9와 분석의 충돌. 분석에서는 판정을 unknown으로 바꾸지 않고 confidence로 반영(2a-2).
- Q-024~Q-026: LB 백엔드 hop 번호와 IPv4 평가, EC2 후보 단위, HopEvaluator 반환형.
- 경로 데이터가 생기면서 리댁션 구멍 2개를 발견해 수정: `via.listener`·`via.target_group` ARN이 계정 ID를 그대로 남김, 조건 요약에 host-header 도메인이 남음. 경로 포함 스냅샷의 레벨별 잔존 검사(`test_residual_strings_with_paths`)를 추가.
- 분석 메시지(missing_data, note)는 이름 대신 ID를 쓴다. strict 리댁션이 자유 텍스트 안의 ID는 바꾸지만 이름은 알아볼 수 없기 때문.

### 알려진 한계
- confidence, Finding, analysis_coverage는 Phase 2a-2.
- 경로는 대표 인터넷 주소 기준이다. 특정 공인 대역 허용은 `restricted_sources`·`partial_ranges`로만 남는다 (§14).
- ALB 규칙 우선순위 가림, NLB cross-zone·클라이언트 IP 보존은 평가하지 않는다 (§14).
- Viewer의 경로 표시는 Phase 2a-2.

## Phase 1c — 배포·편의 (2026-11-24)

### 구현
- 리댁션 `redact.py` (basic / standard / strict, §9.4): 필드 의미 기반 구조적 변환, HMAC 가명, strict의 VPC 블록 오프셋 재매핑(10/8 → 172.16/12 → 192.168/16, IPv6 fd00::/8), 겹치는 VPC 대역 노트, 합성 풀 소진 시 실패(exit 2), `0.0.0.0/0`·`::/0` 보존, Lambda env_var_count 제거
- salt: `infraviz salt init`(O_EXCL, 0600), 파일 검사(심볼릭 링크·소유자·권한·상위 디렉터리), fingerprint, `check_diff_compatible`(Phase 2b diff가 사용)
- `scan --redact LEVEL --redact-salt-file PATH`
- `infraviz trim` (§5.4): 범위 밖 참조는 `out_of_scope` 스텁, 참조되는 prefix list만 유지
- `infraviz policy --scope-mode wildcard|verified --account --partition --restrict-regions` (§9.3): 검증된 항목만 좁히고 미검증 항목은 경고
- `infraviz serve` (127.0.0.1 고정, `/snapshot.json`), wheel에 Viewer 빌드 포함, `make package` / `make package-smoke`
- Viewer: SVG·PNG(전체/현재 화면)·draw.io 내보내기(현재 렌더링 정책 반영), trim 스텁 표시, 리댁션·trim 배지
- README(설치, IAM, 리댁션, 한계), `release.yml`(태그 push 시 빌드·게시)

### DoD 점검
- [x] 새 가상환경에서 `pipx install` 후 `infraviz serve examples/sample-snapshot.json` 동작 — `tools/package_smoke.sh` (임시 PIPX_HOME에 wheel 설치, `/`·`/snapshot.json`·JS 자산 응답, 비루프백 주소 미응답 확인). `make ci`와 GitHub Actions에 포함
- [ ] **draw.io 파일 수동 확인** — 사람이 draw.io에서 열어봐야 하는 항목이라 남겨둠 (`docs/VERIFY.md` 수동 체크리스트). 자동으로는 `e2e/phase1c.spec.ts`가 XML 정합성, 컨테이너 중첩, 자식 좌표가 부모 안에 있는지, 엣지 끝점, 현재 렌더링 정책 반영을 확인함
- [x] 레벨별 리댁션 잔존 문자열 테스트 — `tests/security/test_redaction.py::test_residual_strings_per_level` (11개 값 분류 × 4레벨. 낮은 레벨에서 표식이 남아 있는지도 함께 검사해 빈 통과를 막음)
- [x] trim 결과에 out_of_scope 스텁, §4.11 무결성 통과 — `tests/golden/test_trim.py`, `test_phase1c_fixtures.py`
- [x] README "알려진 한계"가 §14와 일치 — `tests/unit/test_docs.py`
- [x] T43, T44 — `test_redaction.py::test_t43_*`, `test_t44_*`. T43의 "fingerprint 상이 diff 거부"는 diff 명령이 Phase 2b라 `check_diff_compatible` 함수 수준에서 검증
- [x] strict 스냅샷이 Viewer에서 정상 렌더링, 서브넷이 VPC 블록 안 — `e2e/phase1c.spec.ts` "renders a strict snapshot…" (주소 포함 관계와 화면상 박스 포함 둘 다)
- [x] `infraviz policy --scope-mode verified`가 미검증 항목에 경고 — `test_policy.py::test_verified_mode_warns_for_unverified_items`

### 명세 대비 변경·발견
- 신규 열린 질문 Q-018~Q-022. 특히 Q-018(스텁 parent 예외)은 §4.11 E2와 E7의 충돌 해소.
- `.venv` 같은 점 디렉터리 안 파일에 hidden 플래그가 붙는 로컬 환경 문제를 확인 (CLAUDE.md). 패키지 사용자 환경과는 무관.

### 알려진 한계
- draw.io 실제 열기 확인은 사람이 해야 한다.
- strict 리댁션은 Phase 2 분석 결과(paths, findings)에도 적용되도록 작성했지만, 실제 분석 데이터로는 Phase 2a에서 검증한다.
- PNG "현재 화면"은 브라우저 창 크기에 따라 해상도가 달라진다.

## Phase 1b — 핵심 시각화 (2026-11-24)

### 구현
- 렌더링 정책 `render/policy.ts` (§4.6 기본값), 플레이스홀더 아이콘 `render/icons/index.tsx` (§8.10)
- 뷰 계산 `graph/visible.ts`: 범위(scope) 지정, TG 축약·펼침, 숨김 ENI 대상의 표시 위치(Q-016), Attachments 오버레이(lb_in_subnet, configured_in_subnet, secondary ENI). 오버레이는 레이아웃에 넣지 않음 (§8.3)
- ELK 레이아웃 `layout/` (hierarchy INCLUDE_CHILDREN, Web Worker), 1,000노드 초과 시 자동 레이아웃 대신 범위 선택 안내 (§10.5)
- Canvas (React Flow): 컨테이너 중첩, 서브넷 채움색 = 라우트 분류, derived 점선, unresolved "?" 배지, 범례, 선택 시 해당 노드로 이동
- Explorer: 트리(리소스·Finding 수 배지, "Draw" 범위 버튼)와 테이블(타입 선택, 정렬, 필터), 둘 다 가상 스크롤 (§13-9 결정)
- Resource Detail 6개 탭: Overview(배치 근거·premises 링크), Network(ENI, 서브넷 라우팅·라우트 표, 유효 SG 규칙, NACL), Relationships(범주별, 근거 펼침, premises 따라가기), Findings, Data quality, Raw
- Collection Coverage: 서비스 × 리전 매트릭스, 오퍼레이션별 결과·원인(error_class 7종 문구와 조치 안내)·IAM Action 복사, 요약 문장, analysis coverage 표, 상시 미지원 목록
- 상단 바(계정, 수집 시각, 리댁션·trimmed 배지), 파일 열기·드롭·샘플, `./snapshot.json` 자동 로드 시도
- 디자인: 측량 도면 은유 (선 굵기 = 계층, 채움 = 라우트 분류, 실선/점선 = confirmed/derived). IBM Plex 번들(외부 요청 없음), 라이트·다크
- Playwright E2E 8종을 `make ci`와 GitHub Actions에 포함

### DoD 점검
- [x] 샘플에서 Account › Region › VPC › AZ › Subnet 중첩 렌더링, TG 축약·펼침 — `e2e/viewer.spec.ts` "nests…", "collapses target groups…"
- [x] derived 점선, unresolved 배지, Attachments 토글 — "draws derived placement dashed…" (T14 스냅샷으로 배지 확인)
- [x] Explorer 선택 ↔ Canvas ↔ Detail 동기화 (Playwright) — "keeps Explorer, Canvas and Detail in sync" (트리, 캔버스, 숨김 타입, 테이블 4경로)
- [x] T18 스냅샷에서 Coverage가 실패·부분 셀과 필요한 IAM Action 표시 — "shows failed and partial collection…"
- [x] 노드 300개 레이아웃 3초 이내, `docs/PERF.md` 기록 — 308노드 163–169ms. **레이아웃 계산 시간만 측정했고 React Flow 렌더링 시간은 포함하지 않음**
- [x] Coverage가 error_class를 구분해 표시 — "tells network errors and disabled regions apart…" (T41 네트워크·권한, T27 리전 비활성). UI 문구는 영어 (Q-017)
- [x] Relationships 탭에서 derived premises를 따라갈 수 있음 — "follows derived premises…"

### 명세 대비 변경·발견
- 라우트 엣지는 캔버스에 그리지 않음 (Q-015). 라우트 테이블이 숨김 타입이라 그릴 수 있는 끝점이 없다.
- 신규 열린 질문 Q-015~Q-017.

### 알려진 한계
- 내보내기(SVG/PNG/draw.io), `serve`는 Phase 1c. Diff 탭은 비활성(Phase 2b).
- 레이아웃은 범위·TG 펼침이 바뀔 때마다 전체를 다시 계산한다. 큰 VPC를 펼칠 때 화면이 잠깐 비는 구간이 있다.
- oxlint 경고 5건(React Fast Refresh, 가상 스크롤 라이브러리의 React Compiler 호환성, 캐시 의존성)이 남아 있다. 동작에는 영향이 없다.
- 노드 1,000개 초과 스냅샷에서의 실측은 Phase 2c(§10.5)에서 한다.

## Phase 1a — 데이터 수집·정규화 (2026-11-24)

### 구현
- 수집기 7종 (`collectors/`): sts, ec2(+prefix list), elbv2, rds, ecs, lambda, s3/s3control. 호출은 모두 `CollectContext.call/paginate`를 거치고, 각 수집기는 읽는 필드를 `FIELDS_USED`로 선언한다.
- 오류 분류 `collectors/error_codes.py` (error_class 7종, S3 "설정 없음" 코드), operation 단위 상태 집계 (success/partial/failed/skipped/not_applicable), §4.9 summary 우선순위.
- S3 리전 결정 (`BucketRegion` 우선 → GetBucketLocation 폴백 → 실패 시 region null + 버킷별 API skipped), 범위 밖 리전 버킷은 개수만 skipped로 기록.
- 정규화 (`normalize/`): §4.8 Route target 매핑표(`routing.py::ROUTE_TARGET_TABLE`), routing_summary, ENI 중심 EC2 배치, LB·TG·타겟 해석(§6.5), RDS 배치(§6.6), ECS(§6.7), Lambda(§6.8), S3·계정 BPA.
- `infraviz scan` (`--regions`, `--services`, `--vpc-id`, `--tag`, `--debug`, `--dump-raw`, `--out`), opt-in 미활성 리전 skipped 처리, 리전 단위 병렬(4), 종료 코드 0/1/2/3, 실패 후 IAM Action·재실행 안내.
- `validate` 무결성 검사에 "derived는 derivation 근거 필수" 추가.
- `make verify-models`: FIELDS_USED 경로를 botocore 출력 shape와 대조.
- `examples/sample-snapshot.json`을 손으로 쓴 파일에서 **파이프라인 출력**으로 교체하고, 테스트로 고정.
- 테스트 인프라: `tests/fakeaws.py`(botocore 이벤트에 붙는 상태형 가짜 AWS. Allowlist 가드와 sanitize가 실제 경로 그대로 실행됨), `tests/worlds.py`(시나리오 빌더), 골든 파일 `tests/golden/data/`.

### DoD 점검
- [x] T01–T27, T39–T42 테스트 통과 — `tests/golden/test_scenarios.py`(T01–T19, T21–T27, T39–T41, 골든 비교 포함), `test_t20_throttling.py`(T20: HTTP 계층에서 실제 botocore 재시도 경로 사용, 골든 없음), `tests/unit/test_schema.py::test_t42_*`(T42)
- [x] 모든 relationship에 evidence, derived는 rule_id·premises 필수 — 스키마(`evidence` min 1) + `integrity.py` E4 + 시나리오 `run()` 검사
- [x] 휴리스틱 금지 AST 테스트 — `test_phase1a_rules.py::test_normalize_does_not_match_names_or_descriptions` (Description/RequesterId 접근, 정규식, 문자열 매칭 금지. ID 접두사 매칭은 명세 표가 정의한 `routing.py`만 허용)
- [x] Route target 조합이 §4.8 표의 한 행에 대응 — `test_every_route_target_field_maps_to_one_row` (botocore Route shape의 모든 대상 필드를 열거, 표에 없으면 unknown → unresolved)
- [~] §9 보안 테스트 — AST 1~4, runtime 금지 호출, 정책 동기화, sentinel(§9.5) 통과. **§9.4 리댁션 잔존 문자열 테스트는 리댁션 구현과 함께 Phase 1c** (명세 §11상 리댁션이 1c 범위)
- [x] `docs/DERIVATION_RULES.md`, VERIFY 항목별 `영향 코드` 채움 — 문서 동기화 테스트 `test_derivation_rules_are_documented`, `test_verify_comments_reference_known_items`

### 명세 대비 변경·발견
- 결정: SPEC §13-20 (리전 미확인 버킷 parent = account), §13-21 (미연결 IGW/EIGW 노드 생략).
- 신규 열린 질문 Q-007~Q-014 (`docs/QUESTIONS.md`). 특히 **Q-009**: `--role-arn`은 `sts:AssumeRole`이 Allowlist에 없어 미구현 — 사람의 판단 필요. **Q-011**: 명세 외 도출 규칙 `DERIVE-ECS-SERVICE-VPC` 추가.
- 스키마: 최상위 `prefix_lists[]` 추가 (Q-010).
- botocore 1.44의 Route에는 명세에 없는 대상 필드(`OdbNetworkArn`, `IpAddress`)가 있다. 매핑표 밖이므로 `unresolved(unsupported)`로 처리되며 테스트로 고정했다.
- 테스트는 명세의 "moto + Stubber" 대신 주로 상태형 가짜 AWS를 쓴다 (Stubber는 호출 순서 고정이라 시나리오 조합에 부적합). 이 방식은 botocore 직렬화·파싱을 건너뛰므로, 실제 파싱 경로는 moto 스모크 테스트(`test_moto_smoke.py`: EC2·ELBv2·S3)와 FIELDS_USED의 shape 대조로 보완한다.

### 알려진 한계
- 가짜 AWS 응답은 AWS 문서 기반이다. 실제 응답과의 차이(VERIFY L4)는 Sandbox 녹화 전까지 검증되지 않는다. VERIFY 19개 항목은 모두 unverified (V-006 제외).
- 콘솔 URL은 V-016 미검증으로 비활성(null).
- 리댁션(`--redact` none 외), `trim`, `serve`, `infraviz policy --scope-mode`는 Phase 1c.
- ECS bridge/host 서비스는 region에 배치되고 unresolved로 표시된다 (§6.7).

## Phase 0 — 뼈대 (2026-11-19)

### 구현
- 모노레포: `cli/`(Python 3.11+, Typer, Pydantic v2, boto3), `viewer/`(React 19 + TS + Vite), `schema/`, `examples/`, `policy/`, `tools/`, `docs/`
- 스냅샷 스키마 2.0 Pydantic 모델(Node 24종 discriminated union, Relationship, Evidence, Unresolved, Collection, Path, Finding, AnalysisCoverage)
- `schema/snapshot.schema.json`(JSON Schema 2020-12), `schema/topology.json`(§4.6 허용 parent, §4.8 관계 조합), `viewer/src/types/snapshot.ts` 자동 생성
- 참조 무결성 검사 §4.11 오류 1~9와 경고 (Python), 오류 1~3 (Viewer TS, topology.json 공유)
- `allowlist.py`(37개 오퍼레이션, 리소스 스코프·검증 상태 포함), `GuardedSession`, after-call `sanitize`, SDK 로거 WARNING 고정
- migrate 프레임워크와 2.0 항등 테스트, `infraviz validate | migrate | policy`
- `tools/verify_models.py`: 오퍼레이션·paginator 존재 검사
- `examples/sample-snapshot.json`: 2 AZ, ALB → EC2 2대, RDS(derived 서브넷), Lambda, S3
- `make schema | schema-check | policy | test | lint | build | verify-models | ci`, GitHub Actions CI

### 명세 대비 변경·발견
- **명세 오류 정정**: S3 버킷 BPA 오퍼레이션은 botocore 이름 `GetPublicAccessBlock`이다. v0.3은 IAM Action 이름(`GetBucketPublicAccessBlock`)을 오퍼레이션으로 적었다. `verify-models`가 검출했고 SPEC §5.1·§9.1에 정정 표시했다.
- **가드 등록 위치 보강**: `before-call`만 쓰면 다른 `register_first` 핸들러(예: botocore Stubber)가 먼저 실행될 수 있다. 가장 먼저 발생하는 `provide-client-params` 이벤트에도 가드를 등록했다 (V-001 메모).
- 열린 질문 Q-001~Q-006은 `docs/QUESTIONS.md`.

### 알려진 한계
- 수집·정규화·분석·Viewer 화면은 아직 없다 (Phase 1a 이후).
- `infraviz policy`는 wildcard 모드만 지원한다 (scope 모드는 Phase 1c).
- `verify_models.py`의 FIELDS_USED 필드 경로 검사는 Phase 1a.
