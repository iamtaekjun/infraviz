# VERIFY

AWS 동작에 대한 주장과 검증 상태 (SPEC §5.5). **상태를 `verified`로 바꾸는 것은 사람만 한다.** 근거(URL, 실행 로그)를 함께 적는다.

검증 수준: L1 문서 / L2 SDK 모델(`make verify-models`) / L3 Mock / L4 Sandbox

| ID | 제목 | 상태 |
|---|---|---|
| [V-001](#v-001) | botocore 이벤트 핸들러 시그니처와 after-call 응답 변경 | unverified |
| [V-002](#v-002) | ALLOWLIST 오퍼레이션별 IAM Action 이름 | unverified |
| [V-003](#v-003) | Action별 리소스 수준 권한 지원과 ARN 형식 | unverified |
| [V-004](#v-004) | aws:RequestedRegion 조건 적용 가능성 | unverified |
| [V-005](#v-005) | 페이지네이션 ListBuckets의 BucketRegion | verified |
| [V-006](#v-006) | GetBucketLocation 정규화 | verified |
| [V-007](#v-007) | HeadBucket 필요 권한 | unverified |
| [V-008](#v-008) | S3 "설정 없음" 오류 코드 | unverified |
| [V-009](#v-009) | InstanceId 라우트의 NetworkInterfaceId 동반 여부 | unverified |
| [V-010](#v-010) | LB AvailabilityZones[].LoadBalancerAddresses | unverified |
| [V-011](#v-011) | DescribeRules 인증 액션 필드와 비밀 값 반환 여부 | unverified |
| [V-012](#v-012) | NLB SG 미설정 시 SecurityGroups 필드 형태 | unverified |
| [V-013](#v-013) | ListFunctions 환경 변수 반환 형태 | unverified |
| [V-014](#v-014) | RDS PubliclyAccessible 의미와 IGW 라우트 요구 | unverified |
| [V-015](#v-015) | opt-in 미활성 리전 호출 시 오류 코드 | unverified |
| [V-016](#v-016) | 콘솔 URL 템플릿 | unverified |
| [V-017](#v-017) | S3 BPA 플래그의 기존 정책·ACL에 대한 효과 | unverified |
| [V-018](#v-018) | DescribeNetworkAcls의 기본 거부 항목(32767) 포함 여부 | verified |
| [V-019](#v-019) | NACL 임시 포트 범위 권장값 | unverified |

## V-001 botocore 이벤트 핸들러 시그니처와 after-call 응답 변경
- 주장: `before-call`·`provide-client-params` 핸들러가 `model` 키워드를 받고, `after-call`에서 받은 파싱된 dict를 제자리 변경하면 호출자에게 반영된다
- 영향 코드: session.py::_before_call_guard, sanitize.py::after_call_handler
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: L3 테스트로 동작 확인(tests/security/test_guarded_session.py, test_phase1a_rules.py sentinel). 원 명세의 `before-call` 단독 등록은 Stubber 같은 다른 register_first 핸들러에 밀릴 수 있어 `provide-client-params`에도 등록함 / 샌드박스 실행 2026-11-27(개인 샌드박스 계정, ap-northeast-2, cheap.tfvars: NAT·ALB·RDS 없음, 코드 4d6ba14, botocore 1.44.6, 커밋된 읽기 전용 정책의 역할로 수집, `tests/sandbox` 4 passed / 3 skipped): GuardedSession을 거친 실제 호출 36회가 핸들러 오류 없이 끝남 → before-call·provide-client-params 시그니처는 실제 SDK와 호환. after-call 제자리 변경(Lambda env·RDS·ALB 비밀 값)은 대상 리소스가 없어 실행되지 않음(L3까지만) / 전체 구성 샌드박스 실행 2026-11-27(NAT·ALB·RDS 포함, 코드 0de4428, botocore 1.44.6, 읽기 전용 역할로 수집, `tests/sandbox` 7 passed): `--dump-raw` 원문(수집기가 받은 응답)의 DescribeDBInstances에 MasterUsername이 없음 → after-call 제자리 변경이 호출자에게 반영됨을 L4로 확인(RDS). Lambda env·ALB 인증 비밀 값은 대상이 없어 미확인 / 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): Lambda 함수 36개 중 3개가 환경 변수를 가졌고, `--dump-raw` 원문(수집기가 받은 응답)에는 Environment가 없고 변수 개수 필드만 남음 → after-call 제자리 변경이 Lambda env에도 반영됨을 L4로 확인. ALB 인증 비밀 값은 인증 액션이 있는 규칙이 없어 미확인

## V-002 ALLOWLIST 오퍼레이션별 IAM Action 이름
- 주장: allowlist.py의 iam_action 값이 Service Authorization Reference와 일치한다
- 영향 코드: allowlist.py::ALLOWLIST
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: s3 `GetPublicAccessBlock`(botocore) ↔ `s3:GetBucketPublicAccessBlock`(IAM) 매핑 포함. s3control `GetPublicAccessBlock` ↔ `s3:GetAccountPublicAccessBlock` / 샌드박스 실행 2026-11-27(개인 샌드박스 계정, ap-northeast-2, cheap.tfvars: NAT·ALB·RDS 없음, 코드 4d6ba14, botocore 1.44.6, 커밋된 읽기 전용 정책의 역할로 수집, `tests/sandbox` 4 passed / 3 skipped): 정책 액션 36개 중 23개 실제 호출, AccessDenied 0건(S3 매핑 두 개 포함). 미실행 13개(대상 리소스 없음): ec2:DescribeManagedPrefixLists, ec2:GetManagedPrefixListEntries, ecs:DescribeClusters/DescribeServices/DescribeTasks/ListServices/ListTasks, elasticloadbalancing:DescribeListeners/DescribeRules/DescribeTags/DescribeTargetHealth, lambda:ListTags, s3:GetBucketLocation / 전체 구성 샌드박스 실행 2026-11-27(NAT·ALB·RDS 포함, 코드 0de4428, botocore 1.44.6, 읽기 전용 역할로 수집, `tests/sandbox` 7 passed): 정책 액션 36개 중 27개 실제 호출, AccessDenied 0건(ELB DescribeListeners·DescribeRules·DescribeTags·DescribeTargetHealth 추가). 미실행 9개: ec2:DescribeManagedPrefixLists, ec2:GetManagedPrefixListEntries, ecs:DescribeClusters/DescribeServices/DescribeTasks/ListServices/ListTasks, lambda:ListTags, s3:GetBucketLocation (테스트 구성에 ECS·Lambda·prefix list 없음, GetBucketLocation은 BucketRegion이 있으면 호출 안 됨) / 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): 정책 액션 36개 중 34개 실제 호출, AccessDenied 0건(ECS ListClusters·DescribeClusters·ListServices·DescribeServices·ListTasks, lambda:ListTags, ec2 prefix list 2개 추가). 미실행 2개: ecs:DescribeTasks(실행 중 태스크 0개라 not_applicable), s3:GetBucketLocation(BucketRegion이 있어 not_applicable)

## V-003 Action별 리소스 수준 권한 지원과 ARN 형식
- 주장: resource_scope_status·resource_arn_patterns가 문서와 일치한다
- 영향 코드: allowlist.py::ALLOWLIST (resource_scope_status), policy.py
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: EC2 Describe*는 미지원으로 문서 확인됨(명세 v0.3)

## V-004 aws:RequestedRegion 조건 적용 가능성
- 주장: 서비스·Action별로 aws:RequestedRegion 조건이 평가된다
- 영향 코드: allowlist.py::ALLOWLIST (region_condition) — 정책 반영은 Phase 1c
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: EC2 문서 내 서술 충돌

## V-005 페이지네이션 ListBuckets의 BucketRegion
- 주장: paginator로 호출한 ListBuckets의 Buckets[].BucketRegion에 버킷 리전이 포함된다
- 영향 코드: collectors/s3.py::resolve_bucket_region
- 출처: cli/tests/sandbox/test_sandbox.py, 샌드박스 실행 2026-11-27 (메모 참고)
- 검증 수준: L4
- 상태: verified
- 검증자 / 일자: 정택준 / 2026-11-27
- 메모: 공지 확인, 응답 미검증 / 샌드박스 실행 2026-11-27(개인 샌드박스 계정, ap-northeast-2, cheap.tfvars: NAT·ALB·RDS 없음, 코드 4d6ba14, botocore 1.44.6, 커밋된 읽기 전용 정책의 역할로 수집, `tests/sandbox` 4 passed / 3 skipped): 버킷 2개 모두 BucketRegion으로 리전 확정, GetBucketLocation은 not_applicable(호출 안 됨), T24 통과. 두 버킷 모두 ap-northeast-2라 다른 리전 버킷은 미확인

## V-006 GetBucketLocation 정규화
- 주장: LocationConstraint null → us-east-1, "EU" → eu-west-1
- 영향 코드: collectors/s3.py::normalize_location
- 출처:
- 검증 수준: L1
- 상태: verified
- 검증자 / 일자: (명세 v0.3 작성자)
- 메모: 명세 v0.3 작성 시 AWS API Reference로 확인(L1)

## V-007 HeadBucket 필요 권한
- 주장: HeadBucket은 s3:ListBucket 권한을 요구한다 (그래서 Allowlist에서 제외)
- 영향 코드: allowlist.py::INTENTIONALLY_EXCLUDED_IAM_ACTIONS
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## V-008 S3 "설정 없음" 오류 코드
- 주장: BPA 없음 NoSuchPublicAccessBlockConfiguration, 정책 없음 NoSuchBucketPolicy, 태그 없음 NoSuchTagSet
- 영향 코드: collectors/error_codes.py::NOT_CONFIGURED_CODES, collectors/s3.py::_collect_bucket
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 샌드박스 실행 2026-11-27(개인 샌드박스 계정, ap-northeast-2, cheap.tfvars: NAT·ALB·RDS 없음, 코드 4d6ba14, botocore 1.44.6, 커밋된 읽기 전용 정책의 역할로 수집, `tests/sandbox` 4 passed / 3 skipped): 계정 BPA 없음(bpa_account null), 정책 없는 버킷, 태그 없는 버킷이 모두 실패가 아닌 '설정 없음'으로 처리됨 → 응답 코드가 NOT_CONFIGURED_CODES 안에 있었음(간접). 상황별 정확한 코드는 구분되지 않음 → 다음 실행에서 --dump-raw로 원문 확인 / 전체 구성 샌드박스 실행 2026-11-27(NAT·ALB·RDS 포함, 코드 0de4428, botocore 1.44.6, 읽기 전용 역할로 수집, `tests/sandbox` 7 passed): 읽기 전용 역할로 직접 호출해 원문 코드 확인 — 정책 없는 버킷의 GetBucketPolicyStatus → NoSuchBucketPolicy, 계정 BPA 없음의 s3control GetPublicAccessBlock → NoSuchPublicAccessBlockConfiguration. NoSuchTagSet과 버킷 수준 NoSuchPublicAccessBlockConfiguration은 해당 상태의 버킷이 없어 미확인 / 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): 태그 없는 버킷에 같은 읽기 전용 권한으로 GetBucketTagging을 직접 호출해 원문 코드 NoSuchTagSet 확인. 스캔에서도 태그 없는 버킷 4개가 실패 없이 '설정 없음'으로 처리됨. 버킷 수준 NoSuchPublicAccessBlockConfiguration은 해당 상태의 버킷이 없어 여전히 미확인

## V-009 InstanceId 라우트의 NetworkInterfaceId 동반 여부
- 주장: InstanceId 대상 라우트 응답에 NetworkInterfaceId가 함께 오는지
- 영향 코드: normalize/routing.py::ROUTE_TARGET_TABLE (InstanceId 행)
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): InstanceId 대상 라우트 2개 모두 응답에 NetworkInterfaceId가 함께 옴. 단 대상 인스턴스가 중지 상태라 두 라우트 모두 State blackhole — 활성 라우트에서는 미확인

## V-010 LB AvailabilityZones[].LoadBalancerAddresses
- 주장: ALB/NLB별 내용 차이, AZ당 서브넷 1개
- 영향 코드: normalize/elb.py::_az_mapping, analyze/hops/lb.py::LbPublicNode
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 전체 구성 샌드박스 실행 2026-11-27(NAT·ALB·RDS 포함, 코드 0de4428, botocore 1.44.6, 읽기 전용 역할로 수집, `tests/sandbox` 7 passed): internet-facing ALB 1개 — AZ 3개 각각 서브넷 1개, LoadBalancerAddresses는 모든 AZ에서 빈 배열. NLB는 미확인 / 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): internet-facing ALB 1개 — AZ 2개, LoadBalancerAddresses는 모든 AZ에서 빈 배열(샌드박스와 같음). NLB는 이 리전에 없어 미확인

## V-011 DescribeRules 인증 액션 필드와 비밀 값 반환 여부
- 주장: AuthenticateOidcConfig.ClientSecret 반환 여부
- 영향 코드: sanitize.py::_strip_auth_secrets
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 반환되지 않더라도 훅은 유지

## V-012 NLB SG 미설정 시 SecurityGroups 필드 형태
- 주장: 키 없음 / 빈 배열 중 무엇인지
- 영향 코드: normalize/elb.py::build_nodes (sg_enforced)
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## V-013 ListFunctions 환경 변수 반환 형태
- 주장: Environment.Variables가 평문 dict로 오는지, Error 필드 형태
- 영향 코드: sanitize.py::_sanitize_lambda_functions
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 실계정 실행 2026-12-25(운영 중인 실계정, 소유자 승인, 커밋된 읽기 전용 정책을 인라인으로 넣은 permission set, ap-northeast-2, 코드 67d781a, botocore 1.44.6, `--dump-raw`, 샌드박스와 달리 대조용 정답 구성 없음): 환경 변수가 있는 함수 3개에서 Environment.Variables가 dict로 와서 변수 개수가 계산됨(원문 값은 저장 전 제거되어 남지 않음). Error 필드 형태는 미확인

## V-014 RDS PubliclyAccessible 의미와 IGW 라우트 요구
- 주장: PubliclyAccessible=true가 공인 엔드포인트를 뜻하고 IGW 라우트가 필요한지
- 영향 코드: normalize/services.py::rds, analyze/hops/lb.py::RdsPublicEndpoint
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 전체 구성 샌드박스 실행 2026-11-27(NAT·ALB·RDS 포함, 코드 0de4428, botocore 1.44.6, 읽기 전용 역할로 수집, `tests/sandbox` 7 passed): PubliclyAccessible=false인 RDS에서 rds_inbound 경로가 rds_public_endpoint hop에서 blocked로 판정됨. true인 경우와 IGW 라우트 요구는 미확인

## V-015 opt-in 미활성 리전 호출 시 오류 코드
- 주장: region_disabled로 분류할 오류 코드. 구현은 DescribeRegions(AllRegions=True)의 OptInStatus로 미활성 리전을 호출 전에 제외하고(skipped + region_disabled), 호출 중 `OptInRequired`만 region_disabled로 분류한다
- 영향 코드: collectors/error_codes.py::REGION_DISABLED_CODES, scan.py::_target_regions
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## V-016 콘솔 URL 템플릿
- 주장: normalize/console_urls.py의 타입별 URL이 실제 콘솔 화면으로 연결된다
- 영향 코드: normalize/console_urls.py (ENABLED = False)
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## V-017 S3 BPA 플래그의 기존 정책·ACL에 대한 효과
- 주장: RestrictPublicBuckets·IgnorePublicAcls만 기존 공개 상태 판정에 쓴다
- 영향 코드: (Phase 2a) analyze/rules S3-001/S3-002
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## V-018 DescribeNetworkAcls의 기본 거부 항목(32767) 포함 여부
- 주장: 응답에 32767 deny 항목이 포함되는지
- 영향 코드: analyze/hops/network.py::nacl_segments (응답에 32767이 없으면 마지막에 암묵적 deny)
- 출처: cli/tests/sandbox/test_sandbox.py, 샌드박스 실행 2026-11-27 (메모 참고)
- 검증 수준: L4
- 상태: verified
- 검증자 / 일자: 정택준 / 2026-11-27
- 메모: 샌드박스 실행 2026-11-27(개인 샌드박스 계정, ap-northeast-2, cheap.tfvars: NAT·ALB·RDS 없음, 코드 4d6ba14, botocore 1.44.6, 커밋된 읽기 전용 정책의 역할로 수집, `tests/sandbox` 4 passed / 3 skipped): NACL 2개 모두 응답에 32767 항목(인·아웃바운드) 포함. 정규화는 32767을 합성하지 않으므로 응답 원문 값. IPv6가 켜진 VPC의 NACL에는 32768(IPv6 기본 거부)도 함께 옴. 기본 VPC 1개 + 샌드박스 VPC 1개 기준

## V-019 NACL 임시 포트 범위 권장값
- 주장: 클라이언트 임시 포트 기본값 1024–65535의 타당성
- 영향 코드: analyze/context.py::DEFAULT_EPHEMERAL, analyze/hops/network.py::NaclReturn
- 출처:
- 검증 수준:
- 상태: unverified
- 검증자 / 일자:
- 메모: 

## 수동 체크리스트

- [ ] draw.io 내보내기 파일이 draw.io에서 오류 없이 열린다 (Phase 1c)
