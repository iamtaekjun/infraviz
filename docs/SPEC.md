# AWS 인프라 시각화 도구 설계명세서 (v0.3)

> 프로젝트 가칭: **`infraviz`**
> 형태: **오픈소스 CLI(수집·정규화·분석) + 정적 웹 뷰어(시각화)**. 서버·DB·SaaS 없음.
> 이전 버전: v0.2. 기술 스택·모노레포 구조·데이터 모델 원칙은 유지하고, 분석 정확성·IAM·AWS 호환성·확장 구조를 보강했다.
> **v0.3에서 변경·추가된 부분은 ◆로 표시한다.** (★는 v0.2 표시)
> **통합본 (2026-11-19)**: v0.1·v0.2 파일을 삭제하면서, 본문이 "v0.1/v0.2 유지"로만 참조하던 내용(CLI 명령, 병렬 처리, 콘솔 링크, 내보내기·아이콘, 의도적 제외 API, 고정 미평가 목록)을 이 문서에 옮겨 적었다. 옮긴 부분은 `(통합)`으로 표시한다. 설계 내용 자체는 바꾸지 않았다.

---

## 변경 이력 (v0.2 → v0.3) ◆

복잡도: L(1~2일), M(3~7일), H(1주 이상)

| # | 영역 | 변경 | 이유 | 기대 효과 | 복잡도 |
|---|---|---|---|---|---|
| D1 | 분석 | Finding을 `category` × `exposure_type` 두 축으로 분리, `confirmed_exposure` → `configuration_exposure` (§7.1) | v0.2에서 "모든 홉 pass"라는 정의와, 홉이 없는 S3-002(정책 공개)가 같은 범주를 공유해 충돌 | 네트워크 노출과 정책 노출을 일관되게 표현 | L |
| D2 | 분석 | `decision` 객체와 결정적 confidence 규칙 표 (§7.2) | v0.2 confidence 기준이 서술형이라 구현마다 달라질 수 있었음 | 같은 입력에 같은 confidence | L |
| D3 | 경로 | EC2·LB·RDS 대상별 hop 정의 (§7.6) | v0.2는 LB·RDS 경로를 사실상 정의하지 않음 | 구현 시 추측 제거 | M |
| D4 | 경로 | LB 진입 경로를 관리형 ENI 없이 `lb_in_subnet` 기준 AZ별로 평가 (§7.6.2) | ENI 매핑 금지 원칙과 LB 경로 평가가 양립해야 함 | 휴리스틱 없이 AZ별 판정 | M |
| D5 | 경로 | RDS 후보 서브넷 전수 평가, 결과 일치 시에만 확정 (§7.6.3) | 서브넷을 모르는 RDS의 경로가 판정 불가였음 | 확정 가능한 경우를 늘리되 추측은 하지 않음 | M |
| D6 | 경로 | NACL "대표 인터넷 주소" 의미론, 포트 구간 분할, 반환 트래픽 규칙 (§7.3, §7.4) | v0.2는 좁은 CIDR 규칙과 부분 포트 허용의 처리가 모호 | 결정적 판정 | M |
| D7 | 경로 | ALB 리스너 규칙 조건·우선순위·가중치·인증 액션 원형 보존 및 판정 규칙 (§4.7, §7.6.2) | v0.2는 forward만 관계로 남기고 나머지 정보 손실 | 인증·소스 IP 제한 반영 | M |
| D8 | 경로 | 프로토콜 범위 명시: TCP/UDP 경로, ICMP는 위험 설정만 (§7.3) | 범위 미정의 | 구현 범위 명확화 | L |
| D9 | 경로 | Path 스키마에 path_type·source/destination 추상화, HopEvaluator/PathPlanner 인터페이스 (§7.7). 구현은 internet_inbound만 | 향후 outbound/internal/service 확장 시 스키마 파괴 방지 | MINOR 변경으로 확장 가능 | M |
| D10 | 분석 | 규칙 입출력 계약(RuleSpec), coverage 자동 산출, 안정적 Finding ID (§7.8) | 규칙마다 coverage 판단이 흩어져 있었음 | 규칙 추가 비용 감소, diff 추적 가능 | M |
| D11 | IAM | Allowlist에 리소스 스코프·리전 조건·검증 상태 추가, 정책 생성 모드 분리 (§9.1, §9.3) | 요청 반영. 단, EC2 Describe* 등은 리소스 수준 권한이 없어 실익이 제한적임을 확인 | 검증된 항목만 좁히고 나머지는 안전하게 wildcard | M |
| D12 | 보안 | salt fingerprint, salt 파일 권한 검사 (§9.4) | v0.2는 diff 시 salt 동일성을 검증할 방법이 없었음 | 잘못된 diff 방지, salt 유출 방지 | L |
| D13 | 보안 | strict에서 사설 IP/CIDR을 VPC 블록 오프셋으로 재매핑 (§9.4) | v0.2 strict가 내부망 대역을 그대로 노출 | 포함 관계를 보존하며 대역 은닉 | M |
| D14 | 데이터 | Route target 유형과 relationship kind 1:1 매핑표, InstanceId/ENI/local 규칙 (§4.8) | v0.2 판별 순서와 kind 표가 불일치 | 정규화 누락 방지 | L |
| D15 | 데이터 | collection 상태 우선순위(skipped, not_applicable 포함)와 `error_class` (§4.9) | 우선순위 미정의, 권한 실패와 네트워크 실패가 구분되지 않음 | Coverage 화면 정확도, 재시도 판단 | L |
| D16 | 데이터 | 참조 무결성 검사 범위 정의 (§4.11) | `validate`의 검사 범위가 모호 | 스냅샷 품질 보장 | L |
| D17 | 호환성 | S3 리전: 페이지네이션 ListBuckets의 `BucketRegion` 우선, GetBucketLocation 폴백(null → us-east-1, EU → eu-west-1) (§5.1) | AWS가 GetBucketLocation을 더 이상 모범 사례로 보지 않고, 이 API는 버킷 정책의 영향을 받아 거부될 수 있음 | 호출 수 감소, 실패율 감소 | L |
| D18 | 호환성 | API 응답·예외 검증 절차(4단계), VERIFY.md 템플릿과 초기 항목 (§5.5) | 검증 대상이 문서 곳곳에 흩어져 있었음 | 추측 기반 구현 방지 | M |
| D19 | 호환성 | 미지원 API·서비스 한계표 (§5.6) | CLB 등 누락 사실조차 기록되지 않았음 | 사용자 기대 관리 | L |
| D20 | 품질 | 대규모 합성 스냅샷 성능 테스트 (§10.5, Phase 2c) | 성능 목표가 300 노드 레이아웃 하나뿐이었음 | 병목 조기 발견 | M |
| D21 | Diff | 1-hop 영향 리소스는 2b에 포함, 전체 변경 영향 분석은 Phase 3 (§8.8, §11) | 전체 영향 분석은 두 스냅샷의 경로 재계산이 필요해 비용이 큼 | 일정 유지하며 핵심 가치 제공 | L(2b) / H(3) |
| D22 | 경로 | ALB `ip_address_type = dualstack-without-public-ipv4` 반영 (§7.6.2) | 이 타입은 공인 IPv4가 없어 IPv4 경로가 성립하지 않음 | 오탐 제거 | L |

**검토 후 채택하지 않은 안**
- `HeadBucket`으로 버킷 리전 확인: 필요 권한 `s3:ListBucket`이 객체 키 목록 권한이라 최소 권한 원칙에 어긋난다 (V-007).
- 접두사 보존 암호화(Crypto-PAn)로 사설 IP 리댁션: 리댁션은 분석 후 표시용이므로 이득 대비 구현·검증 비용이 크다.
- Describe 계열 전체의 ARN 스코프 적용: 공식 문서상 다수가 미지원이다.

## 변경 이력 (v0.1 → v0.2)

| # | 영역 | 변경 | 이유 | 기대 효과 |
|---|---|---|---|---|
| C1 | 데이터 모델 | 관계를 containment / network_attachment / traffic 3범주로 분리 (§4) | v0.1은 `parent` 하나에 배치와 연결 의미를 함께 실어 다중 서브넷 리소스를 정확히 표현할 수 없었음 | 레이아웃(포함)과 분석(연결)이 서로 독립 |
| C2 | 데이터 모델 | certainty를 `confirmed`/`derived` 2단계로 제한, 휴리스틱 관계 생성 금지, 미확정은 `unresolved`로 기록 (§4.5) | v0.1의 `inferred` 배치는 추측을 사실처럼 그릴 위험이 있었음 | 그림에 있는 관계는 모두 근거가 있음 |
| C3 | 데이터 모델 | 모든 관계에 evidence 기록 (§4.4) | 사용자가 "왜 이 선이 있나"를 검증할 수 없었음 | 상세 패널에서 근거 추적 가능 |
| C4 | 데이터 모델 | target_group을 데이터에 유지, 렌더링 정책은 viewer에서 분리 (§4.7, §8.3) | v0.1은 데이터 단계에서 TG를 지워 분석 정보가 손실됨 | 분석 정확성과 그림 단순성을 모두 확보 |
| C5 | 수집 | `collection` 섹션에 서비스×리전×오퍼레이션 단위 상태 기록 (§4.8) | v0.1 `errors` 배열로는 무엇이 수집됐는지 알 수 없었음 | Coverage 화면, 분석 신뢰도 계산의 근거 |
| C6 | 스키마 | 버전 정책·마이그레이션 프레임워크 정의, 스키마 2.0 (§4.10) | 호환성 규칙이 없었음 | 향후 변경 시 기존 스냅샷 보호 |
| C7 | 네트워크 | IPv4/IPv6 라우팅 분리, IGW/NAT/EIGW 구분, "public subnet"과 "인터넷 도달 가능" 분리 (§6) | v0.1은 기본 라우트 하나로 public을 판정해 노출 여부와 혼동 | 노출 분석의 오탐 감소 |
| C8 | 네트워크 | ENI를 1급 노드로 도입, 다중 ENI·다중 서브넷 처리 (§6.3) | v0.1은 EC2를 단일 서브넷에만 배치 | 실제 네트워크 연결을 정확히 표현 |
| C9 | 네트워크 | RDS ENI 매핑 규칙 폐기 (§6.6) | RDS ENI에는 인스턴스 식별자가 없어 다중 인스턴스 환경에서 매핑이 불가능 (v0.1 오류) | 잘못된 배치 제거 |
| C10 | 분석 | Finding을 configuration_risk / potential_exposure / confirmed_exposure로 구분, 홉별 판정 (§7) | v0.1 규칙은 조건 일부만 보고 노출로 판단 | 판단 근거와 불확실성이 명시됨 |
| C11 | 분석 | NACL, Managed Prefix List, S3 PolicyStatus 수집·평가 추가 (§5, §7) | v0.1은 NACL 미평가, S3는 BPA만으로 판단 | 분석 커버리지 확대 |
| C12 | 보안 | 이름 접두사 규칙을 명시적 Allowlist로 교체, AST+Runtime 이중 검사 (§9) | `get_` 허용 시 `secretsmanager:GetSecretValue` 같은 민감한 읽기가 통과함 (v0.1 결함) | 허용된 API만 호출 가능함을 보장 |
| C13 | 보안 | IAM 정책을 Allowlist에서 생성 (§9.3) | 정책과 코드의 불일치 위험 | 단일 원본으로 일관성 유지 |
| C14 | 보안 | 리댁션 3단계, 민감 데이터 처리 경로 명시 (§9.4, §9.5) | v0.1은 리댁션 범위가 고정, 디버그 로그 유출 경로 미고려 | 공개 범위별 선택 가능, 유출 차단 |
| C15 | 수집 | 필터를 수집 전 / 정규화 후로 분리 (§5.4) | v0.1은 필터가 분석 대상 그래프를 잘라 분석 결과를 왜곡할 수 있었음 | 분석은 항상 전체 그래프 기준 |
| C16 | Viewer | Explorer, 상세 탭, Coverage, Traffic Path, 구조적 Diff 추가 (§8) | 다이어그램만으로는 대규모 계정 탐색이 어려움 | 실사용성 향상 |
| C17 | 테스트 | 엣지 케이스 테스트 매트릭스, Mock/Sandbox 분리 (§10) | v0.1 테스트는 정상 경로 위주 | 회귀 방지 |
| C18 | 일정 | Phase 1을 1a/1b/1c로, Phase 2를 2a/2b로 분할 (§11) | 범위 확대에 맞춰 단위 축소 | 단계별 검토 가능 |

---

## 0. 에이전트 작업 규칙 (먼저 읽을 것)

1. **Phase 순서대로** 구현한다. 한 Phase의 DoD를 모두 만족하기 전에 다음 Phase로 넘어가지 않는다.
2. 이 문서에 없는 AWS 서비스·API·기능을 임의로 추가하지 않는다. 필요하면 `docs/PROPOSALS.md`에 제안만 기록한다.
3. 명세가 모호하거나 충돌하면 추측으로 구현하지 말고, §13 형식으로 질문을 남긴 뒤 표기된 임시 기본값으로 진행한다.
4. **Allowlist(§9.1)에 없는 AWS API는 호출하지 않는다.** Allowlist 변경은 사람의 승인 사항이다.
5. 실제 AWS 계정 없이 모든 기본 테스트가 통과해야 한다.
6. **Sandbox 통합 테스트용 AWS 리소스를 생성·변경·삭제하는 명령(terraform apply/destroy 등)을 실행하지 않는다.** 사람이 수행한다.
7. 정규화·분석 코드에서 **휴리스틱(이름·설명 문자열 매칭 등)으로 관계를 생성하지 않는다.** 확정할 수 없으면 `unresolved`로 기록한다. (§4.5)
8. 각 Phase 종료 시 `CHANGELOG.md`에 구현 내용과 알려진 한계를 기록한다.
9. ◆ `docs/VERIFY.md`에서 `status != verified`인 항목에 의존하는 동작은 구현하되, 해당 코드에 `# VERIFY: V-xxx` 주석을 달고 **보수적 기본값**(unknown 반환, 기능 비활성)을 둔다. VERIFY 상태를 에이전트가 `verified`로 바꾸지 않는다. 검증 근거를 기록하는 것은 사람의 몫이다.
10. ◆ 분석 코드에서 판정이 불확실하면 pass가 아니라 unknown을 반환한다.

---

## 1. 목적과 범위

### 1.1 목적
AWS 계정의 실제 리소스를 **읽기 전용**으로 수집해, 계층 구조(Account › Region › VPC › AZ › Subnet)와 리소스 간 연결을 자동 배치한 다이어그램으로 보여준다. 모든 관계와 분석 결과는 **근거(evidence)와 확실성(certainty)을 함께 제공**한다.

### 1.2 대상 사용자
- 자기 계정 구조를 빠르게 파악하려는 개인 개발자·소규모 팀
- 보안 리뷰나 문서화를 위해 최신 다이어그램이 필요한 인프라 담당자

### 1.3 설계 원칙
- **신뢰**: 자격 증명과 수집 결과는 사용자 로컬에만 존재한다.
- **범위 제한 우선**: "리전/VPC/태그로 잘라 보기"를 기본 경험으로 둔다.
- **정직한 표현**: API로 확인한 사실(confirmed), 확인된 사실에서 논리적으로 유일하게 도출한 사실(derived), 알 수 없는 것(unresolved)을 구분한다. 추측은 생성하지 않는다.
- **단일 원본**: 스키마는 Pydantic, API 허용 목록은 Allowlist 파일, 분석 로직은 Python 한 곳에만 둔다. (Viewer는 분석을 재구현하지 않는다)

### 1.4 비목표
- 멀티테넌트 SaaS, 로그인, 과금
- 모든 쓰기 동작 (Reachability Analyzer의 `CreateNetworkInsightsPath` 같은 분석용 생성 API 포함)
- 비용 분석, 실시간 트래픽 관찰(X-Ray, Flow Logs)
- 실제 패킷 전송을 통한 도달성 검증 (포트 스캔 등)
- Azure/GCP, AWS 전 서비스 커버리지

---

## 2. 전체 구조

```
┌─────────────────────────────┐  snapshot.json  ┌─────────────────────────────┐
│ CLI (Python)                 │ ──────────────▶ │ Viewer (정적 웹)              │
│ GuardedSession(allowlist)    │                 │ load → validate → migrate?   │
│ → collect → sanitize         │                 │ → render policy → ELK layout │
│ → normalize → analyze → diff │                 │ → explore / detail / paths   │
└─────────────────────────────┘                 └─────────────────────────────┘
```

- CLI와 Viewer 사이의 유일한 계약은 snapshot JSON 스키마(§4)다.
- 분석(노출 경로·Finding)은 CLI에서만 계산하고 스냅샷에 저장한다. Viewer는 표시·필터링만 한다.

### 2.1 저장소 구조 (v0.1 유지, 추가 항목 ★)

```
infraviz/
├── cli/
│   ├── src/infraviz/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── session.py              # GuardedSession: allowlist 강제, sanitize 훅 등록 ★
│   │   ├── allowlist.py            # 허용 API 단일 원본 ★
│   │   ├── sanitize.py             # after-call 민감 필드 제거 ★
│   │   ├── collectors/             # ec2, elbv2, rds, ecs, lambda_, s3, s3control ★
│   │   ├── normalize/
│   │   │   ├── nodes.py
│   │   │   ├── containment.py      ★
│   │   │   ├── attachments.py      ★
│   │   │   ├── traffic.py          ★
│   │   │   ├── routing.py          # IPv4/IPv6 라우트 해석 ★
│   │   │   ├── evidence.py         ★
│   │   │   └── console_urls.py
│   │   ├── analyze/
│   │   │   ├── segments.py         # 포트 구간 연산 ◆
│   │   │   ├── hops/               # HopEvaluator: public_address, route, nacl, sg, listener, target ◆
│   │   │   ├── planners/           # PathPlanner: ec2_inbound, lb_inbound, rds_inbound ◆
│   │   │   ├── paths.py            # 경로 조립·verdict ★
│   │   │   ├── confidence.py       ◆
│   │   │   ├── rules/              # RuleSpec + evaluate ★◆
│   │   │   └── coverage.py         ★
│   │   ├── diff/
│   │   │   ├── structural.py       ★
│   │   │   └── volatile.py         ★
│   │   ├── migrate/                # 스키마 마이그레이션 체인 ★
│   │   ├── redact.py
│   │   ├── schema/models.py
│   │   └── serve.py
│   └── tests/
│       ├── unit/, golden/, security/, perf/ ◆
│       ├── fixtures/raw/           # botocore Stubber용 응답 JSON
│       └── sandbox/                # 선택적 통합 테스트 ★
│           └── terraform/          # 사람이 apply/destroy
├── viewer/src/
│   ├── types/snapshot.ts           # 자동 생성
│   ├── load/, graph/, layout/, render/
│   ├── render/policy.ts            # 타입별 렌더링 정책 ★
│   ├── explorer/                   ★
│   ├── detail/                     ★
│   ├── coverage/                   ★
│   ├── paths/                      ★
│   ├── diff/                       ★
│   └── export/
├── schema/snapshot.schema.json
├── examples/sample-snapshot.json
├── policy/infraviz-readonly-policy.json   # allowlist에서 생성
├── tools/ ◆
│   ├── verify_models.py            # allowlist·필드 경로를 botocore 모델과 대조
│   └── gen_synthetic.py            # 대규모 합성 데이터 생성
└── docs/ (PROPOSALS.md, VERIFY.md, LIMITATIONS.md ★, DERIVATION_RULES.md, PERF.md)
```

---

## 3. 기술 스택 (v0.1 유지, 추가만)

| 영역 | 선택 | v0.2 변경 |
|---|---|---|
| CLI | Python 3.11+, boto3, Typer, Pydantic v2 | — |
| 재시도 | botocore adaptive retry | — |
| Mock 테스트 | pytest, moto, **botocore Stubber** | Stubber 추가: moto가 지원하지 않거나 응답 형태가 부정확한 API용 |
| Viewer | React + TS + Vite, `@xyflow/react`, elkjs(Web Worker) | — |
| 스키마 검증 | **ajv (JSON Schema 2020-12, `ajv/dist/2020`)** | 명시. Pydantic v2 출력이 2020-12이기 때문 |
| 대용량 목록 | **가상 스크롤 라이브러리 1종** (Explorer 테이블용) | 추가. 선택은 §13-9 |
| Viewer 테스트 | Vitest, Playwright | — |

---

## 4. 데이터 모델 (snapshot schema 2.0)

### 4.1 최상위 구조

```jsonc
{
  "schema_version": "2.0",
  "metadata": {
    "tool_version": "0.2.0",
    "generated_at": "2026-11-18T09:00:00Z",
    "account_id": "123456789012",
    "partition": "aws",
    "redaction": { "level": "none", "salt_fingerprint": null, "notes": [] },  // ◆ §9.4
    "sdk": { "boto3": "x.y.z", "botocore": "x.y.z" },                         // ◆ 응답 구조 추적용
    "scope": {
      "pre_collection":  { "regions": ["ap-northeast-2"], "services": ["ec2","elbv2","rds","ecs","lambda","s3"] },
      "default_view":    { "vpc_ids": [], "tags": {} },   // 정규화 후 필터 (§5.4)
      "trimmed": false
    }
  },
  "collection": { /* §4.8 */ },
  "nodes": [ /* Node[] §4.2 */ ],
  "relationships": [ /* Relationship[] §4.3 */ ],
  "unresolved": [ /* Unresolved[] §4.5 */ ],
  "paths": [ /* Path[] §7.7 — analyze 실행 시 */ ],
  "findings": [ /* Finding[] §7.1~7.2 — analyze 실행 시 */ ],
  "analysis_coverage": [ /* §7.10 — analyze 실행 시 */ ]
}
```

### 4.2 Node

```jsonc
{
  "id": "arn:aws:ec2:ap-northeast-2:123456789012:instance/i-0abc",
  "type": "ec2_instance",
  "name": "web-1",                      // Name 태그 > 리소스 이름 > 리소스 ID
  "account_id": "123456789012",
  "region": "ap-northeast-2",           // 전역/합성 노드는 null 허용
  "tags": { "Project": "demo" },
  "properties": { /* 타입별, §4.7 */ },
  "containment": {
    "parent": "arn:...:subnet/subnet-0123",
    "certainty": "confirmed",           // confirmed | derived
    "evidence": [ /* Evidence[] */ ]
  },
  "source_operations": ["ec2:DescribeInstances"],
  "console_url": null,
  "out_of_scope": false                 // trim 시 남긴 참조용 스텁 여부
}
```

**containment 규칙**
- 모든 노드는 정확히 하나의 parent를 가진다(최상위 `account`만 null).
- parent는 **확정 가능한 가장 깊은 컨테이너**다. 더 깊은 위치를 확정할 수 없으면 상위 컨테이너에 두고 `unresolved`에 기록한다. 예: RDS의 서브넷을 알 수 없으면 AZ에 둔다.
- containment는 레이아웃의 중첩 구조로만 쓴다. 네트워크 의미는 relationships에서 해석한다.

### 4.3 Relationship

```jsonc
{
  "id": "rel:{category}:{kind}:{source}:{target}[:{discriminator}]",
  "category": "network_attachment",    // network_attachment | traffic
  "kind": "eni_in_subnet",
  "source": "...", "target": "...",
  "certainty": "confirmed",            // confirmed | derived
  "evidence": [ /* Evidence[] */ ],
  "properties": {}
}
```

- `discriminator`는 같은 (source, kind, target)이 여러 개일 수 있을 때 사용한다. 예: 리스너 포트, 라우트 목적지 CIDR.
- containment는 relationships에 중복 기록하지 않는다.

### 4.4 Evidence

```jsonc
{
  "type": "api_field",                 // api_field | derivation
  "operation": "ec2:DescribeNetworkInterfaces",
  "field_path": "NetworkInterfaces[].Attachment.InstanceId",
  "region": "ap-northeast-2",
  "collected_at": "2026-11-18T09:00:03Z",
  // derivation 전용
  "rule_id": null,                     // 예: "DERIVE-RDS-SINGLE-SUBNET-AZ"
  "premises": []                       // ◆ [{ "ref_type": "relationship" | "node_property", "id": "...", "field": "properties.az" }]
}
```

- `confirmed`: 단일 API 필드가 관계를 직접 명시. evidence type = `api_field`.
- `derived`: confirmed 사실들로부터 **유일한 결론**이 나오는 경우. evidence type = `derivation`이고, `rule_id`와 `premises`는 필수다. 모든 derivation 규칙은 `normalize/` 안에 ID를 붙여 등록하고 `docs/DERIVATION_RULES.md`에 목록으로 남긴다.
- evidence에는 값(value)을 저장하지 않는다. (리댁션 일관성 유지)

### 4.5 Unresolved (알 수 없음의 표현)

```jsonc
{
  "id": "unres:{subject}:{expected_kind}",
  "subject": "arn:...:db:mydb",
  "expected_kind": "placed_in_subnet",
  "reason": "ambiguous",               // ambiguous | not_collected | permission_denied | unsupported | external
  "candidates": ["subnet-a", "subnet-b"],  // 사실로 확인된 후보만 (예: subnet group 멤버)
  "detail": "Subnet group has 2 subnets in ap-northeast-2a"
}
```

- unresolved는 관계를 만들지 않는다. Viewer는 해당 노드에 "?" 배지를 표시한다.
- `permission_denied`/`not_collected`는 §4.8 collection 상태와 연결한다.

### 4.6 Node type 열거형

| type | 데이터 | 기본 렌더링 (§8.3) | containment parent |
|---|---|---|---|
| `account` | 합성 | 컨테이너 | null |
| `region` | 합성 | 컨테이너 | account |
| `aws_managed_network` | 합성 | 컨테이너 ("VPC 외부") | region |
| `vpc` | 수집 | 컨테이너 | region |
| `az` | 합성 (`synthetic:az:{region}:{az}:{vpc}`) | 컨테이너 | vpc |
| `subnet` | 수집 | 컨테이너 | az |
| `internet` | 합성 (`synthetic:internet`) | 경로 표시 시에만 | account |
| `internet_gateway` | 수집 | 아이콘 (VPC 경계) | vpc |
| `egress_only_internet_gateway` | 수집 | 아이콘 (VPC 경계) | vpc |
| `nat_gateway` | 수집 | 아이콘 | subnet |
| `vpc_endpoint` | 수집 | 아이콘 | vpc (Interface 타입은 attachment로 서브넷 연결) |
| `route_table` | 수집 | 숨김 (상세 패널) | vpc |
| `network_acl` | 수집 | 숨김 | vpc |
| `security_group` | 수집 | 숨김 | vpc |
| `eni` | 수집 | 숨김 (상세 패널, 토글 시 표시) | subnet |
| `ec2_instance` | 수집 | 아이콘 | subnet (primary ENI 기준) |
| `load_balancer` | 수집 | 아이콘 | vpc |
| `target_group` | 수집 | 기본은 엣지 라벨로 축약, 펼치면 노드 | vpc (Lambda TG는 region) |
| `rds_instance` | 수집 | 아이콘 | subnet / az / vpc (§6.6) |
| `ecs_cluster` | 수집 | 숨김 (토글 시 그룹) | region |
| `ecs_service` | 수집 | 아이콘 | vpc (awsvpc) / region (그 외, §6.7) |
| `lambda_function` | 수집 | 아이콘 | vpc (VPC 연결) / aws_managed_network |
| `s3_bucket` | 수집 | 아이콘 | aws_managed_network (리전 미확인 시 account, §13-20) |
| `external_target` | 합성 (`external:{id}`) | 작은 아이콘 | vpc |

`external_target`은 라우트가 가리키지만 수집하지 않는 대상(TGW, VPC Peering, VGW, Carrier/Local GW, 외부 IP 타겟 등)을 표현한다. 라우트 자체는 confirmed이지만 그 너머는 탐색하지 않는다.

### 4.7 타입별 properties (필수 필드)

- `subnet`: `cidr_ipv4`, `cidr_ipv6[]`, `az`, `map_public_ip_on_launch`, `assign_ipv6_on_creation`, `ipv6_native`, `routing_summary` (§6.2)
- `eni`: `interface_type`, `requester_managed`, `private_ipv4s[]`, `public_ipv4` (Association), `ipv6_addresses[]`, `subnet_id`, `security_group_ids[]`, `attachment`: `{instance_id, device_index, network_card_index}` 또는 null, `source_dest_check`
- `ec2_instance`: `instance_type`, `state`, `primary_eni_id`, `eni_ids[]`, `iam_instance_profile_arn`
- `load_balancer` ◆: `lb_type`(application|network|gateway), `scheme`, `ip_address_type`(ipv4|dualstack|dualstack-without-public-ipv4), `dns_name`, `security_group_ids[]`, `sg_enforced`, `az_mappings[]`: `{az, subnet_id, eip_allocation_ids[], private_ipv4s[], ipv6_addresses[]}` (`AvailabilityZones[].LoadBalancerAddresses`, V-010), `listeners[]`: `{arn, protocol, port, default_actions[], rules[]}`, `rules_collected`(bool)
  - `rules[]` ◆: `{arn, priority (정수 | "default"), conditions[], actions[]}`
  - `conditions[]`: `{field, values[] 또는 *Config 원형}`. API 응답 구조를 키 이름 그대로 보존한다.
  - `actions[]`: `Order` 오름차순. `{order, type: forward|authenticate-oidc|authenticate-cognito|redirect|fixed-response, forward?: {target_groups: [{arn, weight}], stickiness_enabled}, authenticate?: {on_unauthenticated_request, scope}}`. 인증 설정의 비밀 값(`ClientSecret` 등)은 sanitize에서 제거한다 (§9.5, V-011).
- `target_group`: `target_type`(instance|ip|lambda|alb), `protocol`, `port`, `vpc_id`, `health_check` 요약, `targets[]`: `{id, port, az, health_state}`
- `rds_instance`: `engine`, `instance_class`, `multi_az`, `publicly_accessible`, `endpoint_port`, `az`, `secondary_az`, `db_subnet_group_subnet_ids[]`, `security_group_ids[]`, `network_type`(IPV4|DUAL)
- `ecs_service`: `cluster_arn`, `launch_type`/`capacity_provider_strategy`, `network_mode`, `desired_count`, `running_count`, `configured_subnet_ids[]`, `configured_security_group_ids[]`, `assign_public_ip`, `load_balancers[]`: `{target_group_arn, container_name, container_port}`
- `lambda_function`: `runtime`, `vpc_subnet_ids[]`, `vpc_security_group_ids[]`, `role_arn`, `env_var_count`(standard 이하 리댁션에서만), `ipv6_allowed_for_dual_stack`
- `s3_bucket`: `region`, `bpa_bucket` (4 flags | null | "not_collected"), `policy_is_public` (bool | null), `acl_public_grants[]`
- `security_group`: `vpc_id`, `ingress[]`, `egress[]`. 각 규칙은 `{protocol, from_port, to_port, sources: [{kind: cidr_v4|cidr_v6|sg|prefix_list, value}]}`
- `network_acl`: `vpc_id`, `is_default`, `entries[]`: `{rule_number, egress, protocol, port_range, cidr_v4|cidr_v6, action}`
- `route_table`: `vpc_id`, `is_main`, `routes[]`: `{family: ipv4|ipv6|prefix_list, destination, target_type, target_id, state}`
- `account`: `bpa_account` (4 flags | null | "not_collected")

### 4.8 Relationship kind 열거형

**network_attachment**

| kind | source → target | 근거 API |
|---|---|---|
| `eni_attached_to` | eni → ec2_instance | ENI `Attachment.InstanceId` (properties에 device_index) |
| `eni_in_subnet` | eni → subnet | ENI `SubnetId` |
| `uses_security_group` | eni / load_balancer / rds_instance / lambda_function / ecs_service → security_group | 각 리소스의 SG 필드 |
| `subnet_route_table` | subnet → route_table | RT `Associations` (명시 연결) 또는 main RT (`derived`, rule `DERIVE-MAIN-RT`) |
| `subnet_network_acl` | subnet → network_acl | NACL `Associations` |
| `gateway_attached_to_vpc` | internet_gateway / egress_only_internet_gateway → vpc | `Attachments` |
| `lb_in_subnet` | load_balancer → subnet | `AvailabilityZones[].SubnetId` |
| `configured_in_subnet` | ecs_service / lambda_function → subnet | 서비스·함수 네트워크 구성 (설정 수준, 실제 ENI 아님) |
| `db_subnet_group_member` | rds_instance → subnet | `DBSubnetGroup.Subnets` |
| `endpoint_in_subnet` | vpc_endpoint → subnet | `SubnetIds` (Interface 타입) |

**traffic**

| kind | source → target | 근거 API |
|---|---|---|
| `route` | route_table → 아래 Route target 매핑표의 대상 | RT `Routes` (discriminator = `{family}:{destination}`) ◆ |
| `listener_forwards` | load_balancer → target_group | 리스너 default action + 규칙 forward action. ◆ discriminator = `{listener_port}:{priority}:{action_order}`, properties = `{weight, rule_arn, requires_authentication}` |
| `targets` | target_group → ec2_instance / eni / lambda_function / load_balancer / external_target | `DescribeTargetHealth` (§6.5) |
| `service_registers` | ecs_service → target_group | `DescribeServices.loadBalancers` |

**Route target 매핑표** ◆ (`normalize/routing.py`의 유일한 기준)

| Routes 필드 | 값 | `target_type` | 대상 노드 | relationship |
|---|---|---|---|---|
| `GatewayId` | `local` | `local` | 없음 | **만들지 않음.** route_table properties에만 기록. 경로 평가에서 "VPC 내부 전달" |
| `GatewayId` | `igw-*` | `internet_gateway` | internet_gateway | route |
| `GatewayId` | `vgw-*` | `vpn_gateway` | external_target `external:vgw-*` | route |
| `GatewayId` | `vpce-*` | `vpc_endpoint` | vpc_endpoint (Gateway 타입 또는 GWLB endpoint, `VpcEndpointType`으로 구분) | route |
| `EgressOnlyInternetGatewayId` | `eigw-*` | `egress_only_internet_gateway` | egress_only_internet_gateway | route |
| `NatGatewayId` | `nat-*` | `nat_gateway` | nat_gateway | route |
| `NetworkInterfaceId` (+`InstanceId` 동시 존재 가능) | `eni-*` | `eni` | eni | route. `InstanceId`가 있으면 properties `via_instance_id`로 보존 |
| `InstanceId`만 존재 | `i-*` | `instance` | ec2_instance | route (V-009: API가 ENI를 함께 반환하는지 확인 전까지 이 행을 유지) |
| `TransitGatewayId` | `tgw-*` | `transit_gateway` | external_target | route |
| `VpcPeeringConnectionId` | `pcx-*` | `vpc_peering` | external_target | route |
| `CarrierGatewayId` | `cagw-*` | `carrier_gateway` | external_target | route |
| `LocalGatewayId` | `lgw-*` | `local_gateway` | external_target | route |
| `CoreNetworkArn` | ARN | `core_network` | external_target | route |
| 그 외 / 인식 불가 | — | `unknown` | 없음 | 만들지 않음, `unresolved(unsupported)` |

- 대상이 수집 대상 타입인데 노드가 없으면(다른 계정 ENI, 수집 실패 등) relationship을 만들지 않고 `unresolved(not_collected)`를 기록한다.
- `State = blackhole`이어도 relationship은 만들고 properties `state`에 기록한다. 경로 평가에서는 fail이다.
- 목적지가 `DestinationPrefixListId`면 family는 `prefix_list`이고, prefix list 항목을 해석해 IPv4/IPv6 판정에 쓴다.

### 4.9 Collection 상태

```jsonc
"collection": {
  "operations": [
    { "service": "rds", "region": "ap-northeast-2", "operation": "DescribeDBInstances",
      "status": "failed",              // success | partial | failed | skipped | not_applicable
      "error_code": "AccessDeniedException",
      "error_class": "permission",   // ◆ permission | throttling | network | region_disabled | service | client | unknown
      "items": 0, "pages": 0, "duration_ms": 412,
      "required_iam_action": "rds:DescribeDBInstances" }
  ],
  "summary": [
    { "service": "rds", "region": "ap-northeast-2", "status": "failed",
      "affected_node_types": ["rds_instance"] }
  ]
}
```

- `partial`: 페이지네이션 도중 실패, 또는 하위 호출(예: TG별 `DescribeTargetHealth`) 일부 실패
- `skipped`: 사전 필터로 제외됨
- `not_applicable`: 해당 리전에 상위 리소스가 없어 호출하지 않음 (예: LB가 없어 `DescribeListeners` 생략)
- ◆ **상태 우선순위**: `failed > partial > success > not_applicable > skipped`. summary는 해당 서비스·리전 operation 중 우선순위가 가장 높은 상태다. 단, `skipped`·`not_applicable`은 다른 상태가 하나라도 있으면 계산에서 제외한다. 모든 operation이 `skipped`면 `skipped`, 모두 `not_applicable`이면 `not_applicable`이다.
- ◆ **error_class 분류** (`collectors/error_codes.py`, 코드 목록은 VERIFY 대상)

| error_class | 예 | 의미 |
|---|---|---|
| `permission` | AccessDenied, AccessDeniedException, UnauthorizedOperation, AuthorizationError | IAM 권한 부족. 정책 수정으로 해결 |
| `throttling` | Throttling, ThrottlingException, RequestLimitExceeded, TooManyRequestsException (재시도 소진 후) | 일시적. 재실행으로 해결 가능 |
| `network` | botocore `EndpointConnectionError`, `ConnectTimeoutError`, `ReadTimeoutError`, `ConnectionClosedError`, `SSLError` | 클라이언트·네트워크 문제. **권한 문제가 아님** |
| `region_disabled` | opt-in 미활성 리전에서의 인증 실패 (V-015) | 리전 활성화 필요 |
| `service` | HTTP 5xx, InternalError, ServiceUnavailable | AWS 측 문제 |
| `client` | ValidationError, InvalidParameterValue 등 | 도구 버그 가능성. 이슈 보고 대상 |
| `unknown` | 분류표에 없는 코드 | 그대로 기록. 예외로 중단하지 않음 |

- ◆ **부분 실패 vs 네트워크 오류**: `partial`은 "일부 데이터는 받았음"(페이지 도중 실패, 하위 호출 일부 실패)이라는 **수집 결과**이고, `error_class`는 **실패 원인**이다. 둘은 독립 축이다. 예: 2페이지째에 네트워크 오류 → `status: partial, error_class: network`.
- ◆ 스캔 종료 시 `error_class = network`가 1건 이상이면 "네트워크 오류로 일부 수집 실패, 재실행 권장"을 출력하고, `permission`이면 필요한 IAM Action 목록을 출력한다.

### 4.10 스키마 버전 정책

- 형식 `MAJOR.MINOR`.
  - **MINOR**: 선택 필드나 열거값 추가처럼 하위 호환되는 변경. Viewer는 모르는 필드를 무시한다(tolerant reader). 모르는 열거값은 "unknown" 스타일로 표시한다.
  - **MAJOR**: 필드 삭제·의미 변경·필수 필드 추가.
- 마이그레이션은 `cli/src/infraviz/migrate/`에 `migrate_{from}_{to}(doc) -> doc` 순수 함수 체인으로 둔다. `infraviz migrate PATH --to X.Y` 명령으로 실행한다.
- Viewer는 **현재 MAJOR만 지원**하고, 다른 MAJOR면 `infraviz migrate`를 실행하라고 안내한다. (분석 로직처럼 마이그레이션도 Python 단일 원본)
- **1.0 → 2.0 마이그레이션은 만들지 않는다.** 1.0은 배포된 적이 없다. 프레임워크와 2.0 → 2.0 항등 테스트만 구현한다. (§13-4)
- 스키마 변경 PR은 `schema/CHANGES.md`에 변경과 마이그레이션 여부를 기록해야 한다.
- ◆ **사전 릴리스 규칙**: 첫 공개 릴리스 전까지 스키마 2.0은 버전 증가 없이 변경할 수 있다 (v0.3의 `confirmed_exposure` 이름 변경, Path 구조 변경 포함). 첫 릴리스부터 위 MAJOR/MINOR 규칙을 엄격히 적용한다. (§13-19)

### 4.11 참조 무결성 검사 범위 ◆

`infraviz validate`와 `analyze`/`diff`/`trim`의 입력 검사, Viewer 로드 시(동일 규칙의 TS 구현은 **오류 항목 1~3만**) 수행한다.

**오류 (검증 실패, exit 1)**
1. 노드 id, relationship id, path id, finding id가 각각 유일하다.
2. `containment.parent`가 존재하고(account만 null), 순환이 없으며, parent 타입이 §4.6 표의 허용 parent 타입이다.
3. relationship의 source/target이 존재하고, (kind, source 타입, target 타입) 조합이 §4.8 표에 있다.
4. derived evidence의 `premises`가 가리키는 relationship/node가 존재한다.
5. `unresolved.subject`와 `candidates`가 존재한다.
6. path의 source/destination 노드, hop의 node, finding의 `resource_ids`·`path_id`가 존재한다.
7. `out_of_scope: true` 노드는 `scope.trimmed = true`일 때만 존재하고, 자식(containment)을 갖지 않는다. (구현 결정 Q-018) 스텁의 containment parent는 스냅샷에 없어도 된다.
8. `redaction.level != none`이면 `salt_fingerprint`가 존재하고, none이면 null이다.
9. Finding의 (category, exposure_type) 조합이 §7.1 허용 조합이다.

**경고 (검증 통과, 목록 출력)**
- properties 안의 ID 목록(`security_group_ids`, `subnet_ids` 등)이 존재하지 않는 노드를 가리킴. 미수집 리소스일 수 있으므로 오류로 보지 않는다.
- collection 상태가 failed인 operation에 의존하는 노드 타입이 0개임 (정상일 수도 있으므로 경고).

**검사하지 않음**
- 실제 AWS 리소스 존재 여부, 서로 다른 스냅샷 간 참조, properties 값의 의미적 정합성(예: CIDR이 VPC 블록 안에 있는지)

---

## 5. 수집 명세

### 5.1 수집기와 API

모든 호출은 §9.1 Allowlist와 정확히 일치해야 한다. 목록형 API는 paginator가 있으면 반드시 사용한다.

| 수집기 | 오퍼레이션 (botocore 이름) | 비고 |
|---|---|---|
| sts | GetCallerIdentity | IAM 권한 불필요 |
| ec2 | DescribeRegions, DescribeVpcs, DescribeSubnets, DescribeInternetGateways, DescribeEgressOnlyInternetGateways, DescribeNatGateways, DescribeRouteTables, DescribeNetworkAcls, DescribeSecurityGroups, DescribeNetworkInterfaces, DescribeInstances, DescribeVpcEndpoints, DescribeManagedPrefixLists, GetManagedPrefixListEntries | 마지막 2개는 SG·RT가 참조하는 prefix list만 조회 |
| elbv2 | DescribeLoadBalancers, DescribeListeners, DescribeRules, DescribeTargetGroups, DescribeTargetHealth, DescribeTags | Rules는 ALB 리스너만 |
| rds | DescribeDBInstances | TagList, DBSubnetGroup 포함 |
| ecs | ListClusters, DescribeClusters, ListServices, DescribeServices(include=TAGS), ListTasks, DescribeTasks | Tasks는 awsvpc 서비스의 실제 ENI 확인용 |
| lambda | ListFunctions, ListTags | ListTags는 함수별 호출 |
| s3 | ListBuckets(◆ 페이지네이션 필수), GetBucketLocation(◆ 폴백 전용), GetPublicAccessBlock, GetBucketPolicyStatus, GetBucketAcl, GetBucketTagging | 정책 원문(GetBucketPolicy)은 수집하지 않음. (정정 2026-11-19) 버킷 BPA의 botocore 오퍼레이션 이름은 `GetPublicAccessBlock`이다. v0.3 원문의 `GetBucketPublicAccessBlock`은 IAM Action 이름이며 `verify-models`가 불일치를 검출했다 |
| s3control | GetPublicAccessBlock | 계정 수준 BPA |

**S3 버킷 리전 결정** ◆ (`collectors/s3.py::resolve_bucket_region`)
1. ListBuckets를 **반드시 paginator로** 호출한다. AWS는 페이지네이션된 ListBuckets 응답에 버킷 리전을 포함한다고 공지했다(2024-10). 각 버킷의 `BucketRegion`을 사용한다. (V-005)
2. `BucketRegion`이 없거나 비어 있으면 GetBucketLocation으로 폴백하고, `LocationConstraint`를 정규화한다:
   - `null`, 키 없음, 빈 문자열 → `us-east-1`
   - `"EU"` → `eu-west-1`
   - 그 외 → 값 그대로 (리전 코드 형식 정규식 `^[a-z]{2}(-[a-z]+)+-\d$`에 맞지 않으면 `unresolved(unsupported)`)
   (V-006, AWS API Reference로 확인됨)
3. 폴백이 실패하면(GetBucketLocation은 버킷 정책의 영향을 받아 거부될 수 있음) 버킷 노드는 만들되 `region = null`, `unresolved(permission_denied 또는 not_collected)`를 기록하고, 해당 버킷의 버킷별 API는 호출하지 않는다(`skipped`). 임의의 리전으로 시도하지 않는다.
4. `HeadBucket`은 사용하지 않는다 (§9.1 의도적 제외, V-007).

**S3 "설정 없음" 응답 처리** (v0.2 유지)
- BPA 미설정 시 `NoSuchPublicAccessBlockConfiguration`, 정책 없음은 `NoSuchBucketPolicy`, 태그 없음은 `NoSuchTagSet` 계열 오류가 반환된다. 이는 **실패가 아니라 "설정 없음"**으로 처리한다. (V-008)

### 5.2 오류 처리
- ◆ 수집기 공통 래퍼가 `ClientError`와 botocore 네트워크 예외(`EndpointConnectionError`, `ConnectTimeoutError`, `ReadTimeoutError`, `ConnectionClosedError`, `SSLError`)를 잡아 §4.9 `error_class`로 분류·기록하고 계속 진행한다. 그 외 예외(프로그래밍 오류)는 잡지 않는다.
- Allowlist 위반 예외(`ForbiddenOperationError`)는 잡지 않는다. 스캔을 중단하고 exit code 3을 반환한다.
- 자격 증명이 없으면 exit 2. 스로틀링은 adaptive retry에 위임한다.

### 5.3 리전·병렬
- (통합) `--regions` 미지정 시 세션 기본 리전만 스캔한다. `--regions all`은 DescribeRegions로 활성 리전을 조회한다.
- (통합) 리전 단위 병렬 처리(ThreadPoolExecutor, 기본 4). 서비스 내부 호출은 순차.
- ◆ S3 ListBuckets는 계정 전체를 1회 페이지네이션 조회하고, 버킷별 API는 §5.1에서 결정한 버킷 리전의 클라이언트로 호출한다. `--regions` 범위 밖 리전의 버킷은 노드를 만들지 않고 개수만 `collection`에 `skipped`로 기록한다.

### 5.4 필터링 (변경)

| 단계 | 옵션 | 동작 | 이유 |
|---|---|---|---|
| 수집 전 | `--regions`, `--services` | API 호출 자체를 줄임. 제외된 항목은 `collection.status = skipped` | 비용·시간 절감, 권한 최소화 |
| 정규화 후 | `--vpc-id`, `--tag` | **데이터는 삭제하지 않고** `metadata.scope.default_view`에 저장. Viewer가 기본 필터로 적용 | 분석이 전체 그래프 기준으로 정확하게 계산되도록 |
| 공유용 축소 | `infraviz trim PATH --vpc-id ... --out` | 범위 밖 노드를 제거하되, 범위 안에서 참조하는 노드는 `out_of_scope: true` 스텁으로 남김. `metadata.scope.trimmed = true` | 공유 파일 크기·노출 축소. 분석 결과는 trim 전에 계산된 것임을 명시 |

- `analyze`가 trimmed 스냅샷에서 실행되면 경고하고 모든 Finding의 `limitations`에 "trimmed snapshot"을 추가한다.

### 5.5 AWS API 응답·예외 검증 절차 ◆

**검증 수준**

| 수준 | 방법 | 자동화 | 확인 가능한 것 |
|---|---|---|---|
| L1 문서 | AWS API Reference, Service Authorization Reference, 사용자 가이드 | 수동 | 의미, IAM Action, 리소스 수준 권한 |
| L2 SDK 모델 | `make verify-models` | CI | 오퍼레이션·paginator 존재, 수집기가 읽는 필드 경로가 출력 shape에 존재 |
| L3 Mock | moto, Stubber | CI | 코드 경로. **실제 AWS 동작의 증거는 아님** |
| L4 Sandbox | 실계정 호출, 응답 녹화 | 수동 실행 | 실제 응답 구조, 오류 코드, 권한 동작 |

**`make verify-models` (`tools/verify_models.py`)**
1. ALLOWLIST의 모든 (service, Operation)이 설치된 botocore 서비스 모델에 존재한다.
2. 수집기가 `get_paginator`로 쓰는 오퍼레이션에 paginator 정의가 있다.
3. 각 수집기는 읽는 필드 경로를 `FIELDS_USED: dict[Operation, list[str]]`로 선언하고(예: `"NetworkInterfaces[].Attachment.DeviceIndex"`), 스크립트는 이 경로가 출력 shape에 존재하는지 확인한다. 선언되지 않은 필드 접근은 AST 테스트로 금지한다.
4. 결과와 botocore 버전을 출력한다. 스냅샷의 `metadata.sdk`에도 버전을 기록한다.

**오류 코드**: botocore 모델은 모든 오류 코드를 정의하지 않는다(특히 S3). 따라서 오류 코드는 `collectors/error_codes.py`의 데이터로 관리하고, 각 코드에 VERIFY ID를 붙인다. 알 수 없는 코드는 `error_class = unknown`으로 기록하고 실패로 중단하지 않는다.

**Sandbox 녹화** (사람 수행): `pytest -m aws_sandbox --record-fixtures`가 sanitize 이후의 응답을 `tests/fixtures/recorded/`에 저장한다. 사람이 검토하고 리댁션(strict)한 뒤 커밋한다. 이후 Stubber 테스트는 녹화본을 우선 사용한다.

**VERIFY.md 항목 템플릿**

```markdown
## V-005 페이지네이션 ListBuckets 응답의 BucketRegion
- 주장: paginator로 호출한 ListBuckets의 Buckets[].BucketRegion에 버킷 리전이 포함된다
- 영향 코드: collectors/s3.py::resolve_bucket_region
- 출처: (API Reference URL)
- 검증 수준: L1 | L2 | L4
- 상태: unverified | verified | contradicted
- 검증자 / 일자:
- 메모 (contradicted면 대응 변경 사항):
```

**초기 VERIFY 목록** (Phase 0에 작성)

| ID | 내용 | 초기 상태 |
|---|---|---|
| V-001 | botocore `before-call` 핸들러 시그니처, `after-call`에서 파싱된 응답 변경 가능 여부 | unverified |
| V-002 | ALLOWLIST 오퍼레이션별 IAM Action 이름 | unverified |
| V-003 | Action별 리소스 수준 권한 지원과 ARN 형식 | unverified (EC2 Describe*는 미지원으로 문서 확인) |
| V-004 | `aws:RequestedRegion` 조건의 서비스·Action별 적용 가능성 | unverified (EC2 문서 내 서술 충돌) |
| V-005 | 페이지네이션 ListBuckets의 BucketRegion | unverified (공지 확인, 응답 미검증) |
| V-006 | GetBucketLocation null → us-east-1, EU → eu-west-1 | verified (L1) |
| V-007 | HeadBucket 필요 권한 | unverified |
| V-008 | S3 "설정 없음" 오류 코드 | unverified |
| V-009 | InstanceId 라우트 응답에 NetworkInterfaceId 동반 여부 | unverified |
| V-010 | LB `AvailabilityZones[].LoadBalancerAddresses` 내용(ALB/NLB 차이), AZ당 1서브넷 | unverified |
| V-011 | DescribeRules 인증 액션 필드, 비밀 값 반환 여부 | unverified |
| V-012 | NLB SG 미설정 시 `SecurityGroups` 필드 형태 | unverified |
| V-013 | ListFunctions의 환경 변수 반환 형태(평문/오류 필드) | unverified |
| V-014 | RDS `PubliclyAccessible`의 의미와 IGW 라우트 요구 | unverified |
| V-015 | opt-in 미활성 리전 호출 시 오류 코드 | unverified |
| V-016 | 콘솔 URL 템플릿 | unverified |
| V-017 | S3 BPA 각 플래그의 기존 정책·ACL에 대한 효과 | unverified |
| V-018 | DescribeNetworkAcls 응답의 기본 거부 항목(32767) 포함 여부 | unverified |
| V-019 | NACL 임시 포트 범위 권장값 | unverified |

### 5.6 미지원 API·서비스와 한계 ◆

| 대상 | 상태 | 영향·표시 |
|---|---|---|
| Classic Load Balancer (elb v1) | 미지원 | 노드 없음. Coverage에 "미지원 서비스"로 상시 표시 (§13-17) |
| Gateway Load Balancer | 노드만 | 경로 평가 제외 |
| LB/TG 속성 (cross-zone, preserve_client_ip) | 미수집 | NLB 백엔드 hop unknown (§13-6) |
| Elastic IP 미연결 주소 | 미수집 (DescribeAddresses 미포함) | 연결된 EIP는 ENI Association으로 표시됨 |
| ENI IP prefix (prefix delegation) | properties만 | 경로 평가 미반영 |
| TGW, VPC Peering, VPN, Direct Connect | external_target | 너머의 경로 미평가 |
| EKS | 노드 EC2, 컨트롤러가 만든 LB만 보임 | Pod·Service 매핑 없음 |
| Aurora | DescribeDBInstances가 반환하는 인스턴스만 (V-014와 함께 확인) | 클러스터 엔드포인트 미수집 |
| S3 directory bucket | 미지원 | ListBuckets에 나타나지 않음 |
| Lambda Function URL, API Gateway, CloudFront, App Runner | 미지원 | Coverage 고정 미평가 |
| EC2 Instance Connect Endpoint, SSM Session Manager | 미지원 | 관리용 접근 경로 미표시 |
| 다계정(Organizations) | 미지원 | 단일 계정 스캔 |

### 5.7 CLI 명령 (통합)

v0.1 §7의 명령 목록에 v0.2·v0.3에서 본문에 추가된 명령·옵션을 합쳤다.

```
infraviz scan     [--profile NAME] [--regions R1,R2|all] [--services S1,S2]
                  [--role-arn ARN [--external-id ID]]
                  [--vpc-id VPC]... [--tag KEY=VALUE]...          # 정규화 후 default_view (§5.4)
                  [--redact none|basic|standard|strict] [--redact-salt-file PATH]   # §9.4
                  [--debug] [--dump-raw DIR] [--out PATH]         # 기본: ./snapshot-{account}-{UTC시각}.json
infraviz validate PATH                                            # 스키마 + 참조 무결성 (§4.11)
infraviz serve    PATH [--port 8765]
infraviz analyze  PATH [--max-paths N] [--out PATH]               # Phase 2a
infraviz diff     OLD NEW [--include-volatile] [--out PATH]       # Phase 2b
infraviz trim     PATH --vpc-id VPC... --out PATH                 # §5.4
infraviz migrate  PATH --to X.Y                                   # §4.10
infraviz policy   [--scope-mode wildcard|verified] [--account ID] [--partition aws] [--restrict-regions R1,R2]  # §9.3
infraviz salt init PATH                                           # §9.4
```

- 기본 인증은 boto3 표준 자격 증명 체인(프로파일, SSO, 환경 변수). `--role-arn`은 다른 계정 조회용 선택 옵션이다.
- `serve`는 Python 패키지에 포함된 viewer 빌드 결과(`infraviz/_viewer/`)를 `127.0.0.1`에만 바인딩해 서빙하고 `/snapshot.json`으로 스냅샷을 제공한다. 외부 인터페이스 바인딩 옵션은 만들지 않는다.
- 종료 코드: 0 성공, 1 부분 실패(collection에 failed/partial 존재) 또는 `validate` 실패, 2 치명적 실패(자격 증명 없음, salt 파일 검사 실패, fingerprint 불일치, strict 합성 풀 소진), 3 Allowlist 위반(§5.2).

---

## 6. 네트워크 모델 및 정규화 규칙

### 6.1 라우트 해석 (IPv4/IPv6 분리)
- 라우트를 `family`로 분리한다. `DestinationCidrBlock` → ipv4, `DestinationIpv6CidrBlock` → ipv6, `DestinationPrefixListId` → prefix_list.
- ◆ target 해석은 §4.8 **Route target 매핑표만** 따른다. 판별 순서: `NetworkInterfaceId`가 있으면 eni 행이 우선이고(`InstanceId` 동반 시 properties로 보존), 그다음 나머지 필드를 표 순서대로 확인한다. 표에 없는 조합은 `unresolved(unsupported)`다.
- `State: blackhole` 라우트는 경로에서 통과로 취급하지 않는다.
- 서브넷에 명시적 연결이 없으면 VPC main RT를 사용한다 (`DERIVE-MAIN-RT`, derived).

### 6.2 서브넷 routing_summary

```jsonc
"routing_summary": {
  "ipv4_default": { "target_type": "internet_gateway", "target_id": "igw-1", "state": "active" },  // 없으면 null
  "ipv6_default": { "target_type": "egress_only_internet_gateway", "target_id": "eigw-1", "state": "active" },
  "has_more_specific_routes_to_appliances": true,   // /0이 아닌 라우트가 eni/instance/vpce(GWLB)로 향함
  "classification": {
    "ipv4": "public_route",   // public_route(IGW) | nat_egress | private | other | blackhole
    "ipv6": "egress_only"     // public_route(IGW) | egress_only(EIGW) | private | other | blackhole | no_ipv6
  }
}
```

- **"public subnet"은 라우팅 속성일 뿐이다.** 인터넷에서 실제로 도달 가능한지는 리소스의 공인 주소·SG·NACL까지 평가하는 §7에서만 판단한다. UI 문구도 "Public route"로 표기하고 "Exposed" 같은 표현을 쓰지 않는다.
- IPv6에서 IGW를 향하는 `::/0` 라우트가 있으면, IPv6 GUA를 가진 ENI는 NAT 없이 인바운드 경로가 열린다. EIGW는 아웃바운드 전용이다.
- 한계: /0보다 더 구체적인 라우트가 인터넷 트래픽을 어플라이언스(방화벽 ENI, GWLB endpoint)로 돌리는 구성과 IGW 엣지 연결(gateway route table, ingress routing)은 평가하지 않는다. 해당 플래그가 true인 서브넷의 경로 분석 결과는 `confidence: low`로 낮춘다.

### 6.3 ENI 중심 배치 (EC2)
- 모든 ENI를 `eni` 노드로 만든다. containment parent는 ENI의 subnet이다.
- EC2 인스턴스의 containment parent는 **primary ENI(device_index 0, network_card_index 0)의 subnet**이다 (confirmed).
- secondary ENI가 다른 서브넷에 있으면 `eni_attached_to` + `eni_in_subnet`으로 표현한다. Viewer는 인스턴스에서 해당 서브넷 경계로 "secondary attachment" 선을 그린다.
- 인스턴스의 SG는 인스턴스가 아니라 **ENI별로** `uses_security_group`를 만든다. (ENI마다 SG가 다를 수 있음)

### 6.4 Load Balancer
- containment parent = vpc. 서브넷 연결은 `lb_in_subnet` (confirmed). ◆ AZ별 인터넷 진입 평가는 이 관계를 단위로 한다 (§7.6.2).
- LB가 관리하는 ENI는 수집되지만 LB와의 연결은 **만들지 않는다.** ENI의 description 문자열 매칭은 휴리스틱이므로 금지한다. 상세 패널에 "관리형 ENI 후보"로 표시하는 것도 하지 않는다.
- NLB는 SG가 없을 수 있다. 이 경우 `sg_enforced: false`로 두고, 분석에서는 SG 홉을 "해당 없음(pass)"으로 처리하되 타겟의 SG를 평가한다. NLB가 클라이언트 IP를 보존하는지 여부(`preserve_client_ip`)는 TG 속성 API(DescribeTargetGroupAttributes)가 Allowlist에 없으므로 **수집하지 않는다** → 해당 홉을 unknown으로 둔다. (§13-6)
- ◆ ALB 리스너 규칙: DescribeRules 응답의 조건·우선순위·액션 순서를 §4.7 구조로 **원형 보존**한다. forward는 TG별 `listener_forwards`를 만들고, weight 0도 relationship은 만들되 `weight: 0`을 기록한다. authenticate-*, redirect, fixed-response는 relationship 없이 rule properties에만 남는다.

### 6.5 Target Group과 타겟 해석

| target_type | 해석 | certainty |
|---|---|---|
| instance | `Target.Id` = instance ID → ec2_instance | confirmed |
| lambda | `Target.Id` = 함수 ARN → lambda_function | confirmed |
| alb | `Target.Id` = ALB ARN → load_balancer | confirmed |
| ip | 같은 VPC 안에서 해당 private IP를 가진 ENI가 **정확히 1개**면 → eni | derived (`DERIVE-IP-TARGET-ENI`) |
| ip, `AvailabilityZone == "all"` 또는 VPC 내 일치 ENI 없음 | → `external_target` (`external:ip:{ip}`) | confirmed (외부 대상이라는 사실) |
| ip, 일치 ENI가 2개 이상 | 관계 생성 안 함, `unresolved(ambiguous)` | — |

- ECS 서비스의 TG 연결은 `service_registers`로 별도 표현한다. 실제 타겟(태스크 ENI)은 위 ip 규칙으로 해석된다.

### 6.6 RDS (v0.1 규칙 폐기 및 교체)
1. containment 기본값은 `az` 노드(인스턴스 `AvailabilityZone`의 AZ 컨테이너)다. AZ는 API로 확인되므로 confirmed.
2. DBSubnetGroup의 서브넷 중 그 AZ에 속한 서브넷이 **정확히 1개**면 그 서브넷을 parent로 한다 (derived, `DERIVE-RDS-SINGLE-SUBNET-AZ`).
3. 2개 이상이면 AZ에 두고 `unresolved(ambiguous, candidates=[...])`.
4. AZ 컨테이너가 없으면(그 VPC의 해당 AZ에 수집된 서브넷이 없는 경우 등) vpc에 둔다.
5. Multi-AZ standby(`SecondaryAvailabilityZone`)는 노드로 만들지 않고 properties에 기록한다.
6. RDS ENI(requester-managed)와 인스턴스의 매핑은 **시도하지 않는다.** 근거 필드가 없다.

### 6.7 ECS
- `network_mode = awsvpc`: containment parent = vpc. `configured_in_subnet`(설정)과, DescribeTasks attachment의 ENI ID가 수집된 ENI와 일치하면 `eni_attached_to`가 아닌 **properties `running_task_eni_ids[]`**에 기록한다. 태스크는 생성·소멸이 잦아 노드로 만들지 않는다 (diff 노이즈 방지).
- `bridge`/`host` 모드: 네트워크는 호스트 EC2 인스턴스를 따른다. 컨테이너 인스턴스와 EC2를 매핑하려면 `ecs:ListContainerInstances`/`DescribeContainerInstances`가 필요하므로 **v0.2에서는 수집하지 않는다.** parent = region, `unresolved(not_collected)`. (§13-7)

### 6.8 Lambda
- VPC 미연결: parent = `aws_managed_network`.
- VPC 연결: parent = vpc, `configured_in_subnet` (confirmed). SG는 `uses_security_group`.
- Lambda Hyperplane ENI는 여러 함수가 공유할 수 있으므로 함수와 ENI를 연결하지 않는다.

### 6.9 콘솔 링크
(통합) 타입별 URL 템플릿을 `normalize/console_urls.py` 한 곳에 모은다. 예:
- EC2: `https://{region}.console.aws.amazon.com/ec2/home?region={region}#InstanceDetails:instanceId={id}`
- VPC: `https://{region}.console.aws.amazon.com/vpcconsole/home?region={region}#VpcDetails:VpcId={id}`

템플릿을 확신할 수 없는 타입은 null로 두고 추측한 URL을 넣지 않는다. 각 템플릿은 `docs/VERIFY.md`(V-016)에 검증 목록으로 남긴다.

---

## 7. 보안 분석 명세 (`infraviz analyze`) ◆ 전면 개정

### 7.1 Finding 분류: category × exposure_type ◆

v0.2의 단일 category 축을 두 축으로 분리한다.

| 축 | 값 | 의미 |
|---|---|---|
| `category` (판정 강도) | `configuration_risk` | 노출이 성립하지 않거나(fail 홉 ≥ 1) 노출과 무관한 단일 위험 설정 |
| | `potential_exposure` | 노출 성립 조건에 fail은 없고 unknown이 1개 이상 |
| | `configuration_exposure` | 노출 성립 조건이 모두 API 데이터로 충족됨 |
| `exposure_type` (무엇이 노출되는가) | `network_reachability` | 인터넷 → 리소스 네트워크 경로 (§7.3~7.6) |
| | `resource_policy_public` | AWS가 평가한 리소스 정책/ACL 상태가 공개 (S3 등) |
| | `none` | 노출 개념이 없는 위험 설정 |

허용 조합:

| category \ exposure_type | network_reachability | resource_policy_public | none |
|---|---|---|---|
| configuration_risk | O (경로 차단됐지만 상위 조건이 위험) | O | O |
| potential_exposure | O | O | X |
| configuration_exposure | O | O | X |

**이름 결정**: v0.2의 `confirmed_exposure`를 `configuration_exposure`로 변경한다.
- 이유: "confirmed"는 실제 접속 확인으로 읽힌다. 요청서의 대안 `configuration_reachable`은 도달성 개념이 없는 S3 정책 공개에 맞지 않는다.
- 기대 효과: 두 노출 유형에 같은 범주명을 일관되게 쓸 수 있다.
- 복잡도: L. 스키마 2.0은 미배포 상태라 마이그레이션이 필요 없다 (§4.10 사전 릴리스 규칙).
- 모든 `configuration_exposure` Finding의 `limitations`에는 "구성 기반 판정이며 OS 방화벽·리스닝 프로세스·애플리케이션 인증은 확인하지 않음"을 반드시 포함한다. (resource_policy_public이면 "객체 수준 권한·KMS 키 정책 미평가")

### 7.2 판정 근거(decision)와 confidence 산정 ◆

모든 Finding은 `decision` 객체를 갖는다.

```jsonc
"decision": {
  "basis": "all_hops_pass",          // 아래 열거형
  "decisive_hops": ["route_to_internet", "security_group"],
  "unknown_hops": [],
  "failed_hops": [],
  "confidence_rules_applied": ["CONF-DERIVED-EVIDENCE"]
}
```

`basis` 열거형: `all_hops_pass`, `hop_failed`, `unknown_hops`, `policy_status_public`, `acl_public_grant`, `single_setting`, `partial_segments`.

**confidence 산정 규칙** (결정적이다. high에서 시작해 해당하는 규칙 중 가장 낮은 값을 적용한다)

| ID | 조건 | 결과 |
|---|---|---|
| CONF-DERIVED-EVIDENCE | decisive hop의 evidence에 derived 포함 | medium |
| CONF-UNKNOWN-1 | unknown hop 정확히 1개 | medium |
| CONF-UNKNOWN-N | unknown hop 2개 이상 | low |
| CONF-PARTIAL-COLLECTION | rule의 requires_operations 중 해당 리전 상태가 partial | medium |
| CONF-APPLIANCE-ROUTE | 경로상 서브넷의 `has_more_specific_routes_to_appliances = true` | low |
| CONF-TRIMMED | `scope.trimmed = true` | low |
| CONF-UNVERIFIED | rule의 `verify_dependencies` 중 `status != verified`인 항목 존재 | medium |
| CONF-ATTRIBUTE-UNKNOWN | 미수집 속성(NLB preserve_client_ip, cross-zone)이 판정에 영향 | medium |

- `configuration_exposure`는 unknown hop이 없으므로 CONF-UNKNOWN-*는 적용될 수 없다. 다른 규칙으로 low까지 내려갈 수 있다.
- 적용한 규칙 ID는 `decision.confidence_rules_applied`에 모두 기록한다.

**Finding 구조** (통합: v0.2 §7.5 구조에 v0.3의 `exposure_type`·`decision`·`rule_version`을 합침)

```jsonc
{
  "id": "finding:{sha256 앞 16자}",     // §7.8 계약 3
  "rule_id": "NET-001",
  "rule_version": 1,
  "category": "potential_exposure",    // §7.1
  "exposure_type": "network_reachability",
  "severity": "high",                  // high | medium | low | info (§7.9)
  "confidence": "medium",              // high | medium | low (§7.2)
  "resource_ids": ["..."],
  "path_id": "path:...",               // 해당 시, 없으면 null
  "title": "SSH reachable from internet (IPv4)",
  "description": "...",
  "decision": { /* 위 decision */ },
  "evidence": [ /* Evidence[] */ ],
  "missing_data": [],                  // 빈 배열이어도 필수
  "limitations": []                    // 빈 배열이어도 필수
}
```

### 7.3 경로 평가 공통 규칙 ◆

**질문의 정의**: 경로 분석은 "**대표 인터넷 주소**(어떤 허용·차단 목록에도 개별적으로 포함되지 않은 임의의 공인 주소)가 해당 프로토콜·포트로 연결을 시작할 수 있는가"를 판정한다.
- SG·NACL 규칙 중 소스/목적지가 `/0`(0.0.0.0/0, ::/0)인 규칙만 대표 주소의 판정에 사용한다.
- `/0`보다 좁은 공인 CIDR 규칙은 판정에 쓰지 않고, 경로의 `attributes.restricted_sources` 또는 hop의 `partial_ranges`에 기록한다.
- 이 모델로 판단할 수 없는 경우(예: 소스 IP 조건이 있는 리스너 규칙)는 해당 hop이 "대표 주소 기준 fail"로 끝나고, 제한된 소스 정보는 attributes에 남긴다.

**프로토콜 범위**

| 프로토콜 | 경로 평가 | 비고 |
|---|---|---|
| TCP (IPv4/IPv6) | O | |
| UDP (IPv4/IPv6) | O | NLB UDP/TCP_UDP 리스너, EC2 |
| ICMP / ICMPv6 | X | /0 허용 시 NET-005 (configuration_risk, info) |
| 규칙 protocol `-1` (all) | TCP 0–65535 + UDP 0–65535 + ICMP로 확장 | |
| 그 외 프로토콜 번호 (예: 50 ESP) | X | analysis_coverage에 `unsupported_protocol`로 기록 |

**포트 구간(segment) 연산** (`analyze/segments.py`)
- 경로 후보는 `(protocol, [lo, hi])`를 갖는다. 각 HopEvaluator는 `list[Segment(lo, hi, result, evidence)]`를 반환한다.
- 경로의 최종 결과는 모든 hop의 segment를 구간 교차로 합성한 것이다. 합성 규칙: 한 구간에서 하나라도 fail → fail, 그렇지 않고 하나라도 unknown → unknown, 모두 pass/not_applicable → pass.
- 경로당 segment가 64개를 넘으면 초과분을 하나의 unknown segment로 합치고 `missing_data`에 "segment limit exceeded"를 기록한다.

**hop 결과 의미**: `pass | fail | unknown | not_applicable`
- unknown이 되는 경우: 필요한 수집 operation이 failed/partial, 관련 unresolved 존재, prefix list 해석 실패, 미수집 속성 의존.
- **불확실하면 pass가 아니라 unknown을 반환한다.**

**경로 verdict**

| verdict | 조건 |
|---|---|
| `reachable_by_config` | 모든 segment pass |
| `partially_reachable` | pass segment ≥ 1이고, 나머지가 fail 또는 unknown |
| `indeterminate` | pass segment 0, unknown segment ≥ 1 |
| `blocked` | 모든 segment fail |

- Finding 생성 시 `reachable_by_config`, `partially_reachable`은 pass 구간에 대해 `configuration_exposure`이고, unknown 구간은 별도 `potential_exposure`로 산출한다.

### 7.4 NACL 평가 ◆

- 입력: 대상 서브넷의 `subnet_network_acl` 관계. 관계가 없거나 `DescribeNetworkAcls`가 실패·부분 실패면 해당 hop은 unknown이다.
- 항목 선택: direction(ingress/egress)과 family(`CidrBlock` → IPv4, `Ipv6CidrBlock` → IPv6)로 거르고, `rule_number` 오름차순으로 평가한다. 기본 거부 규칙(`32767`, `*`)이 응답에 있으면 그대로 평가하고, 없으면 마지막에 암묵적 deny를 둔다. (V-018)
- 프로토콜 매치: `-1`은 전부, `6`은 TCP, `17`은 UDP. TCP/UDP는 `PortRange`로 매치하고, 그 외 프로토콜 항목은 TCP/UDP 평가에서 무시한다.
- **대표 인터넷 주소 매치**: CIDR이 `/0`인 항목만 매치한다. 그보다 앞선 순번의 좁은 CIDR 항목은 `partial_ranges`에 `{cidr, action, rule_number}`로 기록한다.
- **내부 소스 매치** (LB → 타겟): 항목 CIDR이 소스 CIDR을 **완전히 포함**하면 매치, 겹치기만 하면 해당 포트 구간은 unknown이다.

**인바운드 (`nacl_inbound`)**: 경로 포트 구간을 항목의 포트 경계로 나눈 뒤, 각 구간에서 첫 매치 항목의 action을 결과로 한다.

**반환 트래픽 (`nacl_return`)**: NACL은 상태를 저장하지 않으므로 응답 방향(egress)을 따로 평가한다.
- 목적지: 소스와 같은 주소(대표 인터넷 주소 또는 내부 소스 CIDR). 프로토콜은 동일하다.
- 포트: 클라이언트 임시 포트 범위 `E`. 설정 `analysis.ephemeral_range`의 기본값은 `[1024, 65535]`다. (§13-14, V-019)
- 판정: E 전체 allow → pass, E 전체 deny → fail, 혼재 → unknown(구간 상세 기록).
- 반환 판정은 인바운드 포트와 무관하므로 `(subnet, family, protocol, source)`마다 1회 계산하고 캐시한다.

### 7.5 Security Group 평가 (v0.2 유지 + 보강)

- 상태를 저장하므로 반환 평가가 없다. 대상 ENI(또는 LB/RDS)에 연결된 모든 SG 규칙의 합집합으로 평가한다.
- 소스 분류: `/0` → 대표 인터넷 주소 / 그 외 CIDR → restricted / SG 참조 → 그 SG를 가진 리소스 / prefix list → 항목 해석(실패 시 unknown).
- 내부 소스 매치: CIDR 규칙은 소스 CIDR을 완전히 포함할 때만 pass, SG 참조는 소스 리소스가 그 SG를 가질 때 pass.

### 7.6 대상별 경로 정의 ◆

#### 7.6.1 EC2 (ENI 단위, planner `ec2_inbound`)

- 후보 ENI: `eni_attached_to → ec2_instance`이고 `requester_managed = false`, `interface_type = "interface"`인 ENI. 그 외 ENI(LB, NAT, Lambda, RDS 관리형)는 EC2 경로에서 제외한다.
- 후보 (protocol, 포트): ENI의 SG 규칙 중 `/0` 소스를 허용하는 TCP/UDP 구간. 없으면 경로를 만들지 않는다. (NET-004 등 설정 위험은 별도 규칙이 다룬다)

| seq | hop | IPv4 | IPv6 |
|---|---|---|---|
| 1 | `public_address` | ENI `public_ipv4` 존재 → pass | ENI `ipv6_addresses` 존재 → pass (GUA 가정, §13-8) |
| 2 | `route_to_internet` | 서브넷 IPv4 기본 라우트 = active IGW → pass. NAT/없음/blackhole → fail. 그 외(TGW, ENI, 피어링) → unknown | IPv6 기본 라우트 = active IGW → pass. EIGW/없음/blackhole → fail. 그 외 → unknown |
| 3 | `nacl_inbound` | §7.4 | §7.4 |
| 4 | `nacl_return` | §7.4 | §7.4 |
| 5 | `security_group` | §7.5 | §7.5 |

- 2번 hop의 근거: 인바운드 연결의 응답이 같은 IGW로 나가야 연결이 성립한다. 기본 라우트가 다른 대상이면 비대칭 경로가 되어 판단할 수 없으므로 unknown이다.

#### 7.6.2 Load Balancer (planner `lb_inbound`)

**LB 관리형 ENI를 매핑하지 않는 원칙을 유지한다.** 대신 AWS가 보장하는 사실을 사용한다: internet-facing LB의 노드는 공인 IP를 가지며, 활성화된 서브넷마다(AZ당 1개) 노드가 존재한다. (`DERIVE-LB-NODE-PER-SUBNET`, V-010)

**프런트엔드: AZ별 독립 평가**
- 단위: `(lb_in_subnet 관계 1개 = AZ 1개) × family × listener`. AZ마다 별도 Path를 만든다 (`via.az`).
- 대상: `scheme = internet-facing`이고 `lb_type ∈ {application, network}`. gateway LB는 경로 평가에서 제외한다 (coverage에 기록).

| seq | hop | 판정 |
|---|---|---|
| 1 | `lb_public_node` | IPv4: `ip_address_type ∈ {ipv4, dualstack}` → pass, `dualstack-without-public-ipv4` → fail. IPv6: `dualstack*` → pass, 그 외 → fail. evidence는 scheme·ip_address_type 필드와 derivation |
| 2 | `route_to_internet` | LB 서브넷의 family 기본 라우트로 판정 (§7.6.1과 동일 규칙) |
| 3 | `nacl_inbound` | LB 서브넷 NACL, 리스너 포트 |
| 4 | `nacl_return` | LB 서브넷 NACL |
| 5 | `security_group` | `sg_enforced = true`면 LB SG, 아니면 not_applicable |
| 6 | `listener` | 해당 포트·프로토콜의 리스너 존재. HTTP/HTTPS/TLS/TCP → TCP, UDP → UDP, TCP_UDP → 둘 다 |

- LB 전체 판정: AZ 중 하나라도 `reachable_by_config`면 프런트엔드는 노출이다. DNS가 활성 AZ 노드들을 반환하므로 클라이언트는 어느 AZ로든 접속할 수 있다.
- AZ 간 판정이 다르면 NET-006(configuration_risk, low)을 산출한다.

**백엔드: 리스너 규칙 → 타겟**
- 리스너의 각 규칙(default 포함)을 **독립적으로** 평가한다. 우선순위에 따른 가림(shadowing)은 분석하지 않는다 (§14).
- 규칙 처리:

| 규칙 요소 | 처리 |
|---|---|
| 조건 `source-ip` | 값에 `/0`이 없으면 hop `listener_rule_condition` = fail (대표 주소 기준). 값은 `restricted_sources`에 기록 |
| 그 외 조건 (host-header, path-pattern, http-header, http-request-method, query-string) | 네트워크 판정에 쓰지 않음. `via.conditions_summary`에 기록 |
| `authenticate-oidc` / `authenticate-cognito` 액션 | `attributes.requires_authentication = true`. category는 바꾸지 않고, severity는 규칙 표(§7.9)에 따라 낮춤 |
| `forward` (가중치) | TG별 경로 분기. weight 0이면 hop `weighted_forward` = fail |
| `redirect` / `fixed-response` | 백엔드 경로 없음. `attributes.terminates_at_listener = true` |

- 타겟 hop (TG의 타겟별):

| seq | hop | ALB | NLB |
|---|---|---|---|
| 7 | `target_resolution` | `targets` 관계 존재 → pass. unresolved/external → unknown | 동일 |
| 8 | `target_nacl_inbound` | 타겟 ENI 서브넷 NACL. 소스 = **모든** LB 서브넷 CIDR (ALB는 항상 cross-zone) | 소스 = 모든 LB 서브넷 CIDR. cross-zone 속성을 수집하지 않으므로 CONF-ATTRIBUTE-UNKNOWN 적용 |
| 9 | `target_nacl_return` | 타겟 서브넷 egress → LB 서브넷 CIDR, 범위 E | 동일 |
| 10 | `target_security_group` | 타겟 SG가 LB SG 참조, 또는 모든 LB 서브넷 CIDR을 포함하는 CIDR, 또는 `/0`을 허용 → pass | `/0` 허용 → pass. LB SG 참조/서브넷 CIDR만 허용 → unknown (preserve_client_ip 미수집, §13-6) |

- 타겟 포트: `targets[].port`, 없으면 TG 포트.
- Lambda 타겟: hop 7만 평가하고 이후는 not_applicable.
- 타겟 health는 판정에 쓰지 않는다 (휘발 정보, 상세 패널에만 표시).
- 경로 수 제어: `(AZ × family × listener × rule × action × TG × target)` 조합이 `--max-paths`를 넘으면, 프런트엔드 경로는 모두 유지하고 백엔드는 타겟을 TG당 대표 1개(ID 정렬 첫 번째)로 줄인다. 이 사실은 analysis_coverage에 기록한다.

#### 7.6.3 RDS (planner `rds_inbound`)

| seq | hop | 판정 |
|---|---|---|
| 1 | `rds_public_endpoint` | `publicly_accessible = true` → pass (derived, `DERIVE-RDS-PUBLIC-ENDPOINT`, V-014). false → fail (경로 종료, NET-003 미산출) |
| 2 | `route_to_internet` | 아래 후보 서브넷 규칙 |
| 3 | `nacl_inbound` | 후보 서브넷 규칙, 포트 = `endpoint_port`, TCP |
| 4 | `nacl_return` | 후보 서브넷 규칙 |
| 5 | `security_group` | RDS 인스턴스 SG |

**후보 서브넷 규칙** (`DERIVE-ALL-CANDIDATES`)
- containment parent가 subnet(§6.6 규칙 2)이면 그 서브넷만 평가한다.
- 아니면 후보 집합 C = 인스턴스 AZ에 속한 `db_subnet_group_member` 서브넷들이다. hop 2~4를 C의 모든 서브넷에 대해 평가한다.
  - 모든 후보가 같은 결과면 그 결과를 쓴다. evidence는 derivation이고 premises는 후보별 결과다.
  - 결과가 다르면 unknown이고, 후보별 결과를 `hops[].candidates`에 기록한다.
- Multi-AZ: `secondary_az`의 후보 서브넷도 같은 방식으로 평가해 `attributes.failover_verdict`에 기록한다. 주 판정과 다르면 NET-007(configuration_risk, low, "장애 조치 시 노출 상태 변화")을 산출한다.
- IPv6 경로는 평가하지 않는다 (§13-16). analysis_coverage에 기록한다.

### 7.7 Path 스키마 (확장 가능 구조) ◆

```jsonc
{
  "id": "path:{path_type}:{hash}",
  "path_type": "internet_inbound",     // internet_inbound | internet_outbound | internal | service
  "planner": "lb_inbound",
  "source":      { "kind": "internet", "family": "ipv4" },   // kind: internet | node | cidr
  "destination": { "kind": "node", "node": "arn:..." },
  "protocol": "tcp",
  "segments": [ { "port_range": [443, 443], "verdict": "pass" } ],
  "via": { "az": "ap-northeast-2a", "listener": "arn:...", "rule_priority": 10,
           "action_order": 2, "target_group": "arn:...", "conditions_summary": "host-header=api.*" },
  "hops": [
    { "seq": 1, "hop": "lb_public_node", "node": "arn:...",
      "segments": [ { "port_range": [0, 65535], "result": "pass" } ],
      "evidence": [ ], "missing_data": [ ], "partial_ranges": [ ], "candidates": [ ] }
  ],
  "attributes": { "requires_authentication": false, "restricted_sources": [ ],
                  "terminates_at_listener": false, "failover_verdict": null },
  "verdict": "reachable_by_config"
}
```

**v0.3 구현 범위**: `path_type = internet_inbound`, planner `ec2_inbound`, `lb_inbound`, `rds_inbound`만 구현한다.

**엔진 인터페이스** (`analyze/hops/`, `analyze/planners/`)

```python
class HopEvaluator(Protocol):
    hop_id: str
    def evaluate(self, ctx: AnalysisContext, inp: HopInput) -> list[Segment]: ...

class PathPlanner(Protocol):
    path_type: PathType
    planner_id: str
    def candidates(self, ctx: AnalysisContext) -> Iterable[PathCandidate]: ...
    def hop_plan(self, ctx: AnalysisContext, c: PathCandidate) -> list[HopInput]: ...
```

- HopEvaluator는 방향(`direction: inbound | outbound`)과 소스/목적지 종류를 입력으로 받도록 작성한다. 그래야 향후 `internet_outbound`(SG egress, NACL egress, NAT/EIGW 라우트), `internal`(local 라우트, SG 참조), `service`(LB → 타겟 단독 체인) planner가 같은 evaluator를 재사용할 수 있다.
- 새 path_type 추가는 planner 추가와 열거값 추가(MINOR 스키마 변경)로 끝나야 한다. 이것이 확장 구조의 수용 기준이다.

### 7.8 분석 규칙 입출력 계약 ◆

```python
@dataclass(frozen=True)
class RuleSpec:
    rule_id: str                       # "NET-001"
    version: int                       # 판정 로직 변경 시 증가
    title: str
    requires_operations: tuple[tuple[str, str], ...]   # (service, Operation)
    requires_node_types: tuple[NodeType, ...]
    uses_planners: tuple[str, ...]
    produces: tuple[tuple[Category, ExposureType], ...]
    verify_dependencies: tuple[str, ...]               # ("V-014",)

def evaluate(ctx: AnalysisContext) -> RuleResult: ...  # findings + coverage
```

계약:
1. **순수 함수**다. AWS 호출, 파일 I/O, 현재 시각 참조, 난수를 쓰지 않는다. `ctx`를 변경하지 않는다.
2. **결정적**이다. 같은 입력이면 같은 출력이 나오고, 출력은 id로 정렬한다.
3. **안정적 ID**: `finding.id = "finding:" + sha256(rule_id, rule version, exposure_type, sorted(resource_ids), path_id)[:16]`. diff에서 같은 Finding을 추적하는 데 쓴다.
4. **coverage 자동 산출**: 엔진이 리전별로 `requires_operations`의 수집 상태를 보고 판정한다. 하나라도 failed → `not_evaluated`(rule을 실행하지 않음), partial → `partially_evaluated`, 그 외 → `evaluated`. 규칙은 이 결과를 낮출 수만 있고 높일 수는 없다.
5. 규칙 출력은 `produces`에 선언한 조합만 허용하고, 위반 시 테스트가 실패한다.
6. 모든 Finding은 `decision`, `evidence`, `confidence`, `missing_data`, `limitations`를 가진다 (스키마 필수).

### 7.9 규칙 목록 (Phase 2a) ◆

| rule_id | 대상 | produces | severity (기본값, §13-13) |
|---|---|---|---|
| NET-001 | EC2 ENI 인터넷 인바운드 (§7.6.1) | risk / potential / exposure × network | pass 구간에 관리·DB 포트 포함 → high, 그 외 → medium. potential은 한 단계 낮춤 |
| NET-002 | LB 프런트엔드 + 백엔드 (§7.6.2) | 위와 동일 | 프런트엔드만(백엔드 없음) → info. 타겟 도달 → low. `requires_authentication`이면 info |
| NET-003 | RDS (§7.6.3) | 위와 동일 | exposure → high, potential → medium |
| NET-004 | 관리 포트(22, 3389)·DB 포트(3306, 5432, 1433, 1521, 6379, 27017)를 `/0`에 허용하는 SG | risk × none | 공인 주소가 있는 ENI에 연결 → high, 다른 리소스에 연결 → medium, 미연결 → info |
| NET-005 | ICMP/ICMPv6를 `/0`에 허용하는 SG | risk × none | info |
| NET-006 | LB AZ 간 프런트엔드 판정 불일치 | risk × network | low |
| NET-007 | RDS 장애 조치 AZ 판정 불일치 | risk × network | low |
| S3-001 | 유효 BPA가 4개 플래그를 모두 켜지 않음 | risk × none | low |
| S3-002 | 공개 정책 또는 공개 ACL이 유효 BPA로 차단되지 않음 | exposure / potential × resource_policy_public | high |

**S3 유효 BPA 계산** (V-017)
- 플래그별로 `effective = account_flag OR bucket_flag`. 한쪽을 수집하지 못하면 그 플래그는 unknown이다.
- 기존 공개 정책의 실제 접근을 막는 플래그는 `RestrictPublicBuckets`, 기존 공개 ACL을 무시하게 하는 플래그는 `IgnorePublicAcls`다. `BlockPublicPolicy`와 `BlockPublicAcls`는 새 설정을 막을 뿐 기존 상태의 공개 여부 판정에는 쓰지 않는다.
- S3-002 판정:
  - `policy_is_public = true`이고 effective `RestrictPublicBuckets = false` → configuration_exposure, basis `policy_status_public`
  - ACL에 AllUsers/AuthenticatedUsers 부여이고 effective `IgnorePublicAcls = false` → configuration_exposure, basis `acl_public_grant`
  - 위 조건에서 관련 값이 unknown이면 potential_exposure
  - `GetBucketPolicyStatus` 실패 시 정책 원문을 해석하지 않고 potential_exposure 또는 미산출로 처리한다 (missing_data 기록).

### 7.10 Analysis coverage (v0.2 + 확장)

```jsonc
{ "rule_id": "NET-003", "region": "ap-northeast-2",
  "status": "not_evaluated",   // evaluated | partially_evaluated | not_evaluated
  "reason_code": "required_operation_failed",   // ◆ required_operation_failed | required_operation_partial | unsupported_protocol | path_limit | unsupported_resource | fixed_scope
  "detail": "rds:DescribeDBInstances failed (permission)" }
```

고정 미평가 목록(`reason_code: fixed_scope`, `analyze/coverage.py`)은 항상 `not_evaluated`로 기록한다. (통합) v0.2 목록: Lambda Function URL, API Gateway, CloudFront, 리소스 정책 기반 접근(SQS/SNS/KMS 등), S3 Access Point, VPC Peering/TGW 너머 경로, Gateway Load Balancer 경유 검사, OS·애플리케이션 계층. v0.3 추가: Classic Load Balancer, Gateway Load Balancer 경로, RDS IPv6 경로, 리스너 규칙 우선순위 가림, NLB cross-zone·클라이언트 IP 보존 속성, 인터넷 아웃바운드·내부·서비스 경로 유형.

---

## 8. Viewer 명세

### 8.1 로드 (v0.1 유지 + 변경)
- 파일 드롭/선택, `serve` 시 자동 로드, 샘플 보기.
- ajv(2020-12) 검증. `schema_version` MAJOR가 다르면 로드를 중단하고 `infraviz migrate` 안내를 보여준다.
- `redaction.level`과 `scope.trimmed`를 상단 바에 배지로 표시한다.

### 8.2 화면 구성

```
┌──────────────────────────────────────────────────────────────────────┐
│ 상단 바: 계정·생성 시각·리댁션 배지 | 탭: Diagram / Coverage / Diff    │
├───────────────┬──────────────────────────────────────┬───────────────┤
│ Explorer      │ Canvas (React Flow)                   │ Detail        │
│ (트리/테이블) │                                       │ (탭 구성)     │
└───────────────┴──────────────────────────────────────┴───────────────┘
```

### 8.3 렌더링 정책 (`render/policy.ts`)
- 데이터 모델과 독립된 설정 파일이다. 타입별로 `visibility: shown | hidden | collapsed_into_edge`와 아이콘, 컨테이너 여부를 정의한다 (§4.6 기본값).
- **Target Group 축약 규칙**: `collapsed_into_edge`일 때 `load_balancer —listener_forwards→ target_group —targets→ X`를 `load_balancer → X` 엣지 하나로 그리고, 라벨은 `{listener port} → {TG name}:{port}`로 한다. TG를 펼치면 원래 노드와 엣지를 표시한다. 축약 엣지를 클릭하면 상세 패널에 원래 relationship 2개를 보여준다.
- certainty 시각화: confirmed는 실선, derived는 점선. unresolved가 있는 노드에는 "?" 배지를 단다.
- network_attachment 엣지(`lb_in_subnet`, `configured_in_subnet`, secondary ENI)는 기본 숨김이고 "Attachments" 토글로 표시한다.
- ELK 입력은 containment 트리와 traffic 엣지만 사용한다. 숨겨진 엣지는 레이아웃에 넣지 않는다.

### 8.4 Infrastructure Explorer
- **트리 모드**: containment 트리 (Account › Region › VPC › AZ › Subnet › 리소스). 노드별 리소스 수와 Finding 수 배지.
- **테이블 모드**: 타입 선택 → 컬럼(이름, ID, 리전, VPC, 서브넷, 주요 properties, 태그, Finding 수). 정렬, 텍스트 필터, 가상 스크롤.
- 선택은 Canvas·Detail과 동기화된다. Explorer에서 선택하면 Canvas가 해당 노드로 이동하고, 숨김 타입(SG, ENI 등)이면 Detail만 연다.
- "이 범위만 보기": 트리 노드에서 하위 범위로 Canvas를 재배치한다(VPC/서브넷 단위). 대규모 계정 대응의 기본 경로다.

### 8.5 Resource Detail (탭)

| 탭 | 내용 |
|---|---|
| Overview | 이름, 타입, ID/ARN, 리전, 태그, 콘솔 링크, containment 위치와 certainty |
| Network | ENI 목록(서브넷, IP, 공인 IP, IPv6), 서브넷 routing_summary, 유효 SG 규칙 표(ENI별 SG 합집합, 소스 종류 표시), NACL 규칙 표 |
| Relationships | 범주별(attachment / traffic) 목록. 각 항목에 certainty 배지, evidence 팝오버(operation, field_path, rule_id) |
| Findings | 이 리소스가 포함된 Finding, 경로 보기 버튼 |
| Data Quality | unresolved 항목, 이 리소스 타입의 수집 상태, missing_data |
| Raw | sanitize·리댁션이 적용된 properties JSON (읽기 전용) |

### 8.6 Collection Coverage 화면
- 서비스 × 리전 매트릭스. 셀 색상은 summary 상태이고, 셀을 클릭하면 operation 목록·오류 코드·필요한 IAM Action을 보여준다.
- 하단에 analysis_coverage 표(규칙 × 리전 상태, 고정 미평가 목록)를 둔다.
- 상단 요약 문구 예: "6개 서비스 중 5개 수집 완료. RDS 수집 실패로 NET-003 미평가."
- AccessDenied 셀에는 "정책 파일의 이 Action이 필요합니다" 안내와 Action 이름 복사 버튼을 둔다.

### 8.7 Traffic Path 탐색
- 데이터 원천은 스냅샷의 `paths`다. **Viewer는 경로를 계산하지 않는다.**
- 진입점: (a) 리소스 Detail의 "인터넷에서 들어오는 경로", (b) Findings 패널, (c) Paths 목록(필터: verdict, family, 포트, 대상 타입).
- 경로를 선택하면 Canvas에서 홉 노드·엣지를 강조하고, `internet` 노드를 일시 표시한다. 사이드 패널에 홉별 결과 표(pass/fail/unknown, 근거, missing_data)를 보여준다.
- ◆ LB 경로는 AZ 탭으로 나란히 비교한다. 판정이 다른 AZ를 강조한다.
- ◆ 포트 구간(segments)이 여러 개면 구간별 verdict 표를 보여준다.
- ◆ `via`의 리스너 규칙 정보(우선순위, 조건 요약, 가중치, 인증 여부)와 `attributes`(제한된 소스, 리스너에서 종료)를 표시한다.
- ◆ RDS 경로에서 후보 서브넷별 결과(`hops[].candidates`)를 펼쳐 볼 수 있다.
- 범위 밖: 임의의 출발지·목적지를 고르는 대화형 경로 질의, 리소스 간 내부 경로, 아웃바운드 경로. (§13-5)

### 8.8 Snapshot Diff (구조적 변경 중심)
`infraviz diff OLD NEW`가 계산하고, Viewer는 결과 파일(또는 두 스냅샷과 diff 결과)을 표시한다.

변경 분류(우선순위 순):

| 분류 | 정의 |
|---|---|
| `exposure_change` | Finding·path verdict의 생성/해소/범주 변화 (가장 위에 표시) |
| `resource_added` / `resource_removed` | 노드 ID 기준 |
| `containment_changed` | parent 변경 (예: 서브넷 이동) |
| `attachment_changed` | network_attachment relationship id 추가/삭제 (SG 부착, 서브넷 연결 등) |
| `traffic_changed` | route, listener_forwards, targets 추가/삭제 |
| `rule_changed` | SG/NACL 규칙, 라우트 테이블 엔트리 변경 (규칙 단위 diff) |
| `property_changed` | 위에 해당하지 않는 비휘발 속성 변경 (기본 접힘) |

- **휘발 필드**(`diff/volatile.py`에 목록화): 타겟 health 상태, ECS running_count·running_task_eni_ids, 수집 시각, `collection.operations`의 duration. diff에서 제외하되 "휘발 변경 포함" 토글로 볼 수 있다.
- 교체 후보: 삭제·추가된 리소스가 같은 type, 같은 Name 태그, 같은 parent이면 "교체 후보"로 묶어 보여준다. 이는 표시용 그룹이며 `heuristic: true`로 표시하고 관계 데이터에는 반영하지 않는다.
- ◆ 두 스냅샷의 `redaction.level`과 `salt_fingerprint`가 다르면 diff를 거부한다 (§9.4).
- ◆ **1-hop 영향 리소스**: `rule_changed`(SG/NACL/라우트 테이블)와 `attachment_changed` 항목에 영향 범위를 붙인다. SG 변경 → 그 SG를 쓰는 ENI·LB·RDS·Lambda·ECS 서비스. NACL·라우트 테이블 변경 → 연결된 서브넷과 그 안의 리소스. 관계 한 단계만 따라가며, 경로 재계산은 하지 않는다. 경로 수준의 변경 영향 분석은 Phase 3이다.
- Canvas diff 모드: 추가 초록, 삭제 빨강(유령 노드로 표시), 변경 노랑. 좌측에 분류별 변경 목록.

### 8.9 내보내기
(통합)
- SVG, PNG(현재 화면 / 전체).
- draw.io XML: 레이아웃 결과 좌표를 그대로 사용해 `mxGraphModel`을 만든다. 컨테이너는 group 셀, 리소스는 아이콘 셀. draw.io에서 열어 편집할 수 있어야 한다.
- draw.io 내보내기는 현재 렌더링 정책(숨김·축약 상태)을 그대로 반영한다.

### 8.10 아이콘 (통합)
AWS 공식 Architecture Icons 사용을 목표로 하되, 저장소에 포함 가능한지 약관을 확인하기 전까지(§13-2) 타입별 단색 SVG 플레이스홀더(`render/icons/placeholder/`)로 구현하고, 아이콘 매핑은 `render/icons/index.ts` 한 파일에 모은다. → 2026-12-25 결정(§13-2): 자체 글리프로 대체.

---

## 9. 보안 및 수집 구조

### 9.1 Allowlist (단일 원본) ◆ 리소스 스코프 추가

`cli/src/infraviz/allowlist.py`:

```python
@dataclass(frozen=True)
class AllowedOperation:
    service: str                      # botocore service_name
    operation: str                    # botocore Operation 이름
    iam_action: str | None            # None = 권한 불필요
    resource_arn_patterns: tuple[str, ...]   # 빈 튜플 = "*"만 가능
    # 패턴 치환자: {partition} {account} {region}
    resource_scope_status: Literal["wildcard_required", "unverified", "verified"]
    region_condition: Literal["unverified", "verified", "not_supported"]  # aws:RequestedRegion
    verify_ids: tuple[str, ...]

ALLOWLIST: tuple[AllowedOperation, ...] = (...)
```

**스코프 결정 규칙**
- `wildcard_required`: 공식 문서상 리소스 수준 권한을 지원하지 않음. 정책은 항상 `"*"`.
- `unverified`: ARN 패턴 후보는 있지만 검증하지 않음. 정책 생성 기본 모드에서는 `"*"`를 쓴다.
- `verified`: Service Authorization Reference 확인과 Sandbox 실행(§9.3)을 모두 통과함. `verified` 모드 정책에서 ARN 패턴을 쓴다.

| service | Operation | IAM Action | 리소스 스코프 (v0.3 상태) | verify |
|---|---|---|---|---|
| sts | GetCallerIdentity | (불필요) | — | |
| ec2 | DescribeRegions, DescribeVpcs, DescribeSubnets, DescribeInternetGateways, DescribeEgressOnlyInternetGateways, DescribeNatGateways, DescribeRouteTables, DescribeNetworkAcls, DescribeSecurityGroups, DescribeNetworkInterfaces, DescribeInstances, DescribeVpcEndpoints, DescribeManagedPrefixLists | `ec2:` + 동일 이름 | `wildcard_required` (AWS 문서: EC2 Describe* 액션은 리소스 수준 권한 미지원) | V-003 |
| ec2 | GetManagedPrefixListEntries | ec2:GetManagedPrefixListEntries | `unverified` 후보: `arn:{partition}:ec2:{region}:{account}:prefix-list/*` | V-003 |
| elbv2 | DescribeLoadBalancers, DescribeListeners, DescribeRules, DescribeTargetGroups, DescribeTargetHealth, DescribeTags | `elasticloadbalancing:` + 동일 이름 | `unverified` (wildcard로 생성) | V-003 |
| rds | DescribeDBInstances | rds:DescribeDBInstances | `unverified` 후보: `arn:{partition}:rds:{region}:{account}:db:*` | V-003 |
| ecs | ListClusters | ecs:ListClusters | `unverified` (wildcard) | V-003 |
| ecs | DescribeClusters | ecs:DescribeClusters | `unverified` 후보: `arn:{partition}:ecs:{region}:{account}:cluster/*` | V-003 |
| ecs | ListServices, DescribeServices, ListTasks, DescribeTasks | `ecs:` + 동일 이름 | `unverified` (wildcard) | V-003 |
| lambda | ListFunctions | lambda:ListFunctions | `unverified` (wildcard) | V-003 |
| lambda | ListTags | lambda:ListTags | `unverified` 후보: `arn:{partition}:lambda:{region}:{account}:function:*` | V-003 |
| s3 | ListBuckets | s3:ListAllMyBuckets | `wildcard_required` 예상 | V-003 |
| s3 | GetBucketLocation, GetPublicAccessBlock (정정), GetBucketPolicyStatus, GetBucketAcl, GetBucketTagging | s3:GetBucketLocation, s3:GetBucketPublicAccessBlock, s3:GetBucketPolicyStatus, s3:GetBucketAcl, s3:GetBucketTagging | `unverified` 후보: `arn:{partition}:s3:::*` (버킷 ARN에는 계정·리전이 없어 계정 단위 제한은 ARN으로 불가) | V-003 |
| s3control | GetPublicAccessBlock | s3:GetAccountPublicAccessBlock | `unverified` (wildcard) | V-003 |

- `region_condition`은 v0.3에서 전부 `unverified`로 시작한다. 공식 문서 간 서술이 엇갈리는 부분이 있어(EC2 사용자 가이드의 "모든 EC2 액션이 aws:RequestedRegion 지원"과 "Describe 액션은 조건 없이 지정") Sandbox 검증 전에는 확정하지 않는다. (V-004)
- 의도적 제외 목록 (통합, v0.2): `secretsmanager:*`, `ssm:GetParameter*`, `ec2:DescribeInstanceAttribute`(UserData), `ecs:DescribeTaskDefinition`(환경 변수), `lambda:GetFunction`(코드 URL), `lambda:GetFunctionConfiguration`, `s3:GetBucketPolicy`(원문), `s3:GetObject`, `kms:*`.
- 이 목록에 **`s3:HeadBucket`(필요 권한 s3:ListBucket이 객체 키 목록 권한이므로)**을 추가한다. (V-007)

### 9.2 강제 메커니즘 (AST + Runtime)

**Runtime (1차 방어)**
- `GuardedSession`만 boto3 클라이언트를 생성할 수 있다. 생성 시 botocore 이벤트 `before-call`에 핸들러를 등록한다.
- 핸들러는 `model.service_model.service_name`과 `model.name`을 ALLOWLIST와 대조하고, 없으면 `ForbiddenOperationError`를 발생시킨다. 이 시점은 요청 서명·전송 전이다.
- paginator 호출도 같은 이벤트를 거치므로 별도 처리하지 않는다.
- 같은 세션에 `after-call` sanitize 핸들러(§9.5)를 등록한다.

**AST (2차 방어, 정적 테스트)**
1. `boto3`/`botocore` import는 `session.py`, `allowlist.py`, `sanitize.py`에서만 허용한다.
2. `collectors/` 안의 `client.<method>(...)` 호출과 `get_paginator("<method>")` 인자를 수집하고, 각 클라이언트의 `meta.method_to_api_mapping`으로 오퍼레이션 이름을 구해 ALLOWLIST에 있는지 확인한다.
3. `collectors/`에서 `getattr(client, ...)`, `client._make_api_call` 같은 동적 호출을 금지한다.
4. ALLOWLIST의 모든 항목이 최소 한 수집기에서 사용되는지 확인한다. 사용되지 않는 권한은 남기지 않는다.

**테스트**
- 허용되지 않은 오퍼레이션(`ec2:TerminateInstances`, `secretsmanager:GetSecretValue`, `s3:GetObject`)을 GuardedSession으로 호출하면 `ForbiddenOperationError`가 발생하고 HTTP 요청이 전송되지 않는다 (Stubber에 응답을 넣지 않은 상태로 검증).

### 9.3 IAM 정책 생성 ◆

- `make policy`는 **wildcard 모드** 정책을 `policy/infraviz-readonly-policy.json`으로 생성한다. 모든 Action, `Resource: "*"`, Condition 없음. 이 파일만 커밋한다.
- `infraviz policy [--scope-mode wildcard|verified] [--account ID] [--partition aws] [--restrict-regions R1,R2]`는 사용자 맞춤 정책을 stdout으로 출력한다 (파일 미생성).
  - `verified`: `resource_scope_status = verified`인 항목만 ARN 패턴으로 별도 Statement를 만들고, 나머지는 `"*"` Statement로 둔다. `--account`가 필수다.
  - `--restrict-regions`: `region_condition = verified`인 항목에만 `Condition: {"StringEquals": {"aws:RequestedRegion": [...]}}`을 붙인다. 미검증 항목에는 붙이지 않고, stderr로 경고 목록을 출력한다.
- Statement는 (리소스 패턴 집합, Condition) 조합으로 그룹화하고, Action과 Statement는 정렬해 출력이 결정적이게 한다.
- 테스트
  - ALLOWLIST의 모든 `iam_action`이 생성 정책에 정확히 한 번 존재하고, 그 외 Action이 없을 것
  - 패턴 렌더링 결과가 ARN 형식 정규식에 맞을 것
  - CI에서 wildcard 정책이 커밋본과 같을 것
- **검증 승격 절차** (사람 수행): Sandbox 계정에서 `verified` 모드 정책을 붙인 역할로 `scan`을 실행해 AccessDenied가 없으면, 해당 항목을 `verified`로 바꾸고 VERIFY.md에 근거를 기록한다.
- 스코프 제한의 실익은 제한적이다. 읽기 전용 Describe 계열 대부분이 `"*"`만 허용하므로, 실질적인 제한 수단은 리전 조건과 역할을 어느 계정에 두느냐다. README에 이 점을 명시한다.

### 9.4 Redaction 레벨 ◆ (salt fingerprint, strict 재검토)

| 항목 | none | basic | standard | strict |
|---|---|---|---|---|
| 계정 ID (모든 ARN·필드 내 포함) | 원본 | 가명 | 가명 | 가명 |
| `0.0.0.0/0`, `::/0` | 원본 | 원본 | 원본 | 원본 (분석상 핵심 사실, 절대 치환 안 함) |
| 공인 IPv4/IPv6 주소·공인 CIDR | 원본 | `public-<h8>/<len>` | 동일 | 동일 |
| DNS 이름 (LB, RDS endpoint) | 원본 | 원본 | 가명 | 가명 |
| S3 버킷 이름 | 원본 | 원본 | 가명 | 가명 |
| 태그 값 | 원본 | 원본 | `Name`·`Env`만 유지, 나머지 가명 | 전부 가명 |
| 리소스 이름 (Name 태그 포함) | 원본 | 원본 | 원본 | 타입별 순번 (`ec2-1`) |
| 리소스 ID (i-, subnet- 등) | 원본 | 원본 | 원본 | 가명 |
| VPC 내부 사설 IP·CIDR | 원본 | 원본 | 원본 | **VPC 블록 오프셋 재매핑** ◆ |
| VPC 밖 사설 CIDR (SG 규칙의 온프렘 대역 등) | 원본 | 원본 | 원본 | `cidr-<h8>/<len>` ◆ |
| Lambda `env_var_count` | 유지 | 유지 | 유지 | 제거 |

**가명 생성**
- `pseudonym = prefix + hex(HMAC-SHA256(salt, domain + ":" + original))[:10]`. `domain`은 값 종류(`account`, `bucket`, `tag`, `id:subnet` 등)이며, 서로 다른 종류의 같은 문자열이 같은 가명이 되지 않게 한다.
- `<h8>`은 같은 HMAC의 앞 8자리다.

**strict 사설 주소 재매핑** (v0.2 "사설 CIDR 원본 유지" 결정을 변경)
- 이유: 사설 대역은 내부망 구조를 드러낸다. 리댁션은 분석 이후 적용되므로 분석 정확성과 무관하고, 표시상의 포함 관계만 보존하면 된다.
- 알고리즘
  1. 스냅샷의 모든 VPC CIDR 블록(IPv4 연결 블록 전체, IPv6 블록)을 원본 주소 순으로 정렬한다.
  2. 블록마다 같은 prefix 길이의 합성 블록을 할당한다. IPv4는 `10.0.0.0/8`에서 할당하고, 소진 시 `172.16.0.0/12`, `192.168.0.0/16`을 쓴다. IPv6는 `fd00::/8`에서 할당한다. 합성 블록끼리는 겹치지 않는다. ◆ **2026-12-25 변경 (저장소 소유자 승인)**: 풀마다 할당 시작점을 `HMAC-SHA256(salt, "cidr-pool:" + 풀)`로 정하고(풀 끝에서 처음으로 돌아감), 합성 블록이 원본 블록과 같은 범위가 되는 자리는 건너뛴다. 풀 처음부터 순차 할당하면 가장 흔한 `10.0.0.0/16` 같은 VPC가 자기 자신에게 매핑되어 원본 대역이 그대로 남았다(실계정 실행에서 발견). salt가 같으면 결과가 같으므로 diff 호환성(D12)은 유지된다.
  3. 원본 블록 안의 주소·CIDR은 블록 시작 기준 오프셋을 유지해 합성 블록으로 옮긴다. 서브넷 포함 관계와 prefix 길이가 보존된다.
  4. 원본 VPC 블록끼리 겹치면(다른 VPC가 같은 대역 사용) 각각 다른 합성 블록이 되어 **겹침 사실이 사라진다.** `metadata.redaction.notes`에 `overlapping_vpc_cidrs_hidden`을 기록한다.
  5. 합성 풀이 소진되면 리댁션을 실패시킨다(exit 2). 다른 방식으로 조용히 대체하지 않는다.
- 복잡도: M. 접두사 보존 암호화(Crypto-PAn 등)는 구현·검증 비용 대비 이득이 작아 채택하지 않는다.

**salt와 fingerprint**
- salt: `secrets.token_bytes(32)`.
- `salt_fingerprint = hex(HMAC-SHA256(salt, b"infraviz:salt-fingerprint:v1"))[:16]`. `metadata.redaction.salt_fingerprint`에 저장한다. salt는 고엔트로피이므로 fingerprint로 salt를 역산할 수 없다.
- `level = none`이면 fingerprint는 null, 그 외에는 필수다 (§4.11 무결성 검사).
- salt 자체는 스냅샷, 로그, dump 어디에도 기록하지 않는다 (§9.5 sentinel 테스트에 salt도 추가).

**salt 파일** (`--redact-salt-file PATH`, 생성은 `infraviz salt init PATH`)
- 형식: 1행 `infraviz-salt-v1`, 2행 salt hex 64자. 다른 형식이면 거부한다.
- `salt init`: 파일이 이미 있으면 거부한다 (덮어쓰기 금지). `os.open(O_CREAT | O_EXCL, 0o600)`으로 생성한다.
- 읽기 전 검사 (POSIX):
  - `os.lstat`으로 심볼릭 링크면 거부
  - 소유자 uid가 현재 사용자와 다르면 거부
  - 권한이 `0600` 또는 `0400`이 아니면 거부
  - 상위 디렉터리가 group/other 쓰기 가능이면 거부
  - 거부 시 exit 2와 수정 방법(`chmod 600 PATH`) 안내. 검사를 우회하는 옵션은 제공하지 않는다.
- Windows: 위 검사를 신뢰성 있게 구현할 수 없으므로 경고를 출력하고 진행한다 (§13-15).
- 기본 저장 위치는 정하지 않는다. 사용자가 경로를 명시해야 한다 (§13-3).

**diff 검증**: 두 스냅샷의 `redaction.level`과 `salt_fingerprint`가 모두 같아야 diff를 허용한다. none끼리는 허용한다. 다르면 exit 2로 종료하고, 두 fingerprint를 함께 출력한다.

### 9.5 민감 데이터 처리 경로

```
AWS 응답 → botocore 파싱 → [after-call sanitize 훅] → 수집기 → 정규화 → 분석 → 리댁션 → 파일
                              ▲ 여기서 제거. 이후 어떤 단계도 원본을 보지 못함
```

| 데이터 | 처리 |
|---|---|
| Lambda `Environment.Variables` (ListFunctions 응답) | after-call 훅에서 변수 개수만 `_infraviz_env_var_count`로 남기고 dict를 삭제. 키 이름도 저장하지 않음 (키 이름 자체가 정보를 노출할 수 있음) |
| Lambda `Environment.Error` | 삭제 |
| RDS `MasterUsername` | 삭제 |
| ◆ ALB 인증 액션의 비밀 값 (`AuthenticateOidcConfig.ClientSecret` 등) | after-call 훅에서 삭제 (반환 여부는 V-011로 확인하되, 반환되지 않더라도 훅은 유지) |
| ◆ 리댁션 salt | 스냅샷·로그·dump 어디에도 기록하지 않음. sentinel 테스트 대상에 포함 |
| EC2 UserData | API 미호출 (Allowlist 제외) |
| ECS 태스크 정의 환경 변수 | API 미호출 |
| S3 버킷 정책 원문 | API 미호출 |

**로그 유출 차단**
- `--debug`에서도 `botocore`·`urllib3` 로거 레벨을 WARNING 이상으로 강제한다. botocore의 DEBUG 로그는 응답 본문을 포함할 수 있기 때문이다.
- `--dump-raw DIR`(디버그용 원시 응답 저장)은 sanitize 이후의 응답만 기록하고, 파일 권한 0600, 실행 시 경고를 출력한다.

**테스트**
- moto로 환경 변수 값이 `SENTINEL-4f2a` 인 Lambda를 만들고, `--debug --dump-raw` 상태로 scan을 실행한다. 이후 snapshot, dump 디렉터리, 캡처된 로그(caplog, stderr) 어디에도 sentinel 문자열과 변수 키 이름이 없어야 한다.

---

## 10. 테스트 전략

### 10.1 계층

| 계층 | 도구 | 실행 | 목적 |
|---|---|---|---|
| Unit | pytest | 항상 | 라우트 해석, 홉 평가, NACL/SG 매칭, derivation 규칙 |
| Mock 통합 | moto + botocore Stubber | 항상 (CI) | 수집 → 정규화 → 분석 전체 흐름, golden snapshot |
| Security | pytest (AST, runtime, sentinel) | 항상 | §9 보장 |
| Viewer | Vitest, Playwright | 항상 | 그래프 변환, 렌더링 정책, 주요 화면 스모크 |
| Sandbox 통합 | pytest `-m aws_sandbox` | **선택**: `INFRAVIZ_SANDBOX=1`과 전용 프로파일이 있을 때만 | moto와 실제 API 응답 차이 검증 |

- moto가 지원하지 않거나 응답이 실제와 다른 API는 Stubber와 `tests/fixtures/raw/`의 JSON으로 대체하고, 어떤 API인지 `docs/VERIFY.md`에 기록한다.

### 10.2 시나리오 매트릭스 (Mock 통합, 각각 golden 비교)

| ID | 시나리오 | 검증 포인트 |
|---|---|---|
| T01 | EC2 다중 ENI, secondary ENI가 다른 서브넷·다른 SG | parent = primary 서브넷, ENI별 SG 관계, secondary attachment |
| T02 | 듀얼스택 서브넷: IPv4 → NAT, IPv6 → IGW | classification ipv4=nat_egress, ipv6=public_route, IPv6 인바운드 경로 생성 |
| T03 | 듀얼스택 서브넷: IPv6 → EIGW | IPv6 인바운드 경로 route 홉 fail |
| T04 | IPv6 전용 서브넷 | ipv4 classification 처리, 오류 없음 |
| T05 | 명시 연결 없는 서브넷 (main RT) | `DERIVE-MAIN-RT` derived 관계 |
| T06 | blackhole 라우트 | route 홉 fail |
| T07 | 어플라이언스로 향하는 구체 라우트 | flag true, 관련 Finding confidence low |
| T08 | 3개 AZ에 걸친 ALB | lb_in_subnet 3개, parent = vpc |
| T09 | IP 타입 TG: VPC 내 IP 1개, 외부 IP 1개(AZ=all), VPC 내 중복 매칭 1개 | derived / external_target / unresolved(ambiguous) |
| T10 | Lambda 타입 TG, ALB 타입 TG(NLB → ALB) | confirmed 관계 |
| T11 | NLB, SG 없음 | sg_enforced false, SG 홉 not_applicable, preserve_client_ip unknown |
| T12 | ALB 리스너 규칙: host 기반 2개 TG + weighted forward | listener_forwards discriminator 구분 |
| T13 | RDS: 서브넷 그룹이 AZ당 1개 서브넷 | derived 서브넷 배치 |
| T14 | RDS: 같은 AZ에 서브넷 2개 | AZ 배치 + unresolved(ambiguous, candidates 2) |
| T15 | RDS Multi-AZ | secondary_az properties, 노드 1개 |
| T16 | ECS awsvpc 서비스 + TG / bridge 모드 서비스 | service_registers, bridge는 region + unresolved(not_collected) |
| T17 | VPC Lambda 2개가 같은 서브넷·SG 공유 | 함수-ENI 관계 없음 |
| T18 | rds AccessDenied, elbv2 DescribeTargetHealth 일부 TG 실패 | collection failed/partial, NET-003 not_evaluated, NET-002 missing_data |
| T19 | DescribeInstances 2페이지째 실패 | partial, 1페이지 노드는 유지 |
| T20 | 스로틀링 후 성공 | success, 재시도 반영 |
| T21 | SG가 prefix list 참조 (AWS 관리형 / 고객 관리형 / 조회 실패) | 소스 분류, unknown 처리 |
| T22 | SG가 다른 SG 참조 | 인터넷 노출로 판정하지 않음 |
| T23 | NACL: 낮은 번호 deny가 allow를 가림 / 응답 포트 일부만 허용 | fail / unknown |
| T24 | S3: BPA 꺼짐 + 정책 비공개 / BPA 꺼짐 + PolicyStatus 공개 / 계정 BPA가 버킷 설정을 덮음 | S3-001만 / S3-002 / 미산출 |
| T25 | S3 설정 없음 오류 코드(BPA·태그 없음) | 실패가 아닌 "설정 없음" |
| T26 | 빈 계정 | 컨테이너만, 오류 없음 |
| T27 | `--regions all` 일부 리전 opt-in 미활성 | skipped/not_applicable 처리, error_class region_disabled |
| T28 ◆ | ALB 3개 AZ, 한 AZ 서브넷 NACL이 443 거부 | AZ별 verdict 상이, LB는 노출, NET-006 |
| T29 ◆ | ALB `dualstack-without-public-ipv4` | IPv4 `lb_public_node` fail, IPv6 평가 |
| T30 ◆ | ALB 규칙: source-ip 제한 / authenticate-oidc 후 forward / weight 0 TG / redirect 전용 리스너 | listener_rule_condition fail, requires_authentication, weighted_forward fail, terminates_at_listener |
| T31 ◆ | NLB UDP 리스너, SG 없음, 타겟 SG가 LB 서브넷 CIDR만 허용 | 프런트 SG not_applicable, 타겟 SG unknown, CONF-ATTRIBUTE-UNKNOWN |
| T32 ◆ | RDS publicly accessible, 후보 서브넷 1개(public) | configuration_exposure, derived evidence, confidence medium |
| T33 ◆ | RDS 같은 AZ 후보 2개(public 1, private 1) | route hop unknown, 후보별 결과, potential_exposure |
| T34 ◆ | RDS 후보 2개 모두 private | blocked (derived) |
| T35 ◆ | NACL: 좁은 CIDR deny가 /0 allow보다 앞 / 좁은 CIDR allow가 /0 deny보다 앞 | pass + partial_ranges / fail + restricted 기록 |
| T36 ◆ | NACL은 80–443만 허용, SG는 0–65535 허용 | segments 분할, partially_reachable |
| T37 ◆ | NACL egress가 32768–60999만 허용 | nacl_return unknown |
| T38 ◆ | SG protocol -1 /0 허용, ICMP /0 허용, ESP(50) 규칙 | TCP/UDP 확장, NET-005, unsupported_protocol coverage |
| T39 ◆ | 라우트: InstanceId+NetworkInterfaceId / InstanceId만(Stubber) / local / 인식 불가 필드 / blackhole | §4.8 매핑표 대응, unresolved |
| T40 ◆ | S3 리전: BucketRegion 존재 / 없음 → LocationConstraint null, "EU", 거부 | 정규화, 거부 시 region null + 버킷별 API skipped |
| T41 ◆ | 네트워크 예외 vs AccessDenied, 2페이지째 네트워크 오류, skipped·not_applicable 혼합 summary | error_class 구분, partial+network, 우선순위 |
| T42 ◆ | 무결성: 매달린 relationship, containment 순환, 잘못된 parent 타입, 자식 있는 스텁, 허용되지 않는 Finding 조합 | validate 실패 |
| T43 ◆ | strict: 서브넷 포함 관계 보존, 겹치는 VPC CIDR 노트, /0 보존, fingerprint 상이 diff 거부 | 리댁션·diff |
| T44 ◆ | salt 파일 0644 / 심볼릭 링크 / 타 사용자 소유 / 이미 존재하는 경로에 init | 모두 거부 |
| T45 ◆ | 필수 operation 실패 시 규칙 미실행, 2회 실행 시 Finding ID 동일, produces 외 조합 출력 | not_evaluated, 안정 ID, 테스트 실패 |

### 10.3 보안 테스트
- §9.2 AST 1~4, runtime 금지 호출, §9.3 정책 동기화, §9.4 레벨별 잔존 문자열, §9.5 sentinel.

### 10.4 Sandbox 통합 테스트
- `tests/sandbox/terraform/`에 T01, T02, T08, T09, T13, T24를 재현하는 최소 구성을 둔다.
- **apply/destroy는 사람이 실행한다.** NAT Gateway와 Load Balancer는 시간 단위 과금이 있으므로, README에 실행 후 반드시 destroy하라는 안내와 예상 비용 확인 방법을 적는다.
- 테스트는 수집 결과와 기대값을 비교하되, ID처럼 실행마다 바뀌는 값은 비교에서 제외한다.
- CI 기본 파이프라인에 포함하지 않는다.

### 10.5 대규모 성능 테스트 ◆

- `tools/gen_synthetic.py --size S|M|L --seed N --mode raw|snapshot`
  - `raw`: Stubber용 원시 응답을 생성한다 (정규화·분석 성능 측정용).
  - `snapshot`: 정규화된 스냅샷을 직접 생성한다 (Viewer 성능 측정용).
  - 분포: VPC당 AZ 3개, 서브넷 6개, 인스턴스당 ENI 1~3개, SG 규칙 수와 LB 리스너 규칙 수를 무작위로 하되 seed로 재현 가능하게 한다.
- 크기: S = 노드 1,000개, M = 5,000개, L = 20,000개 (ENI 포함).
- 측정 항목과 **초기 목표**. 아래 수치는 근거가 있는 값이 아니라 측정 후 보정할 가설이다:

| 측정 | S | M | L |
|---|---|---|---|
| normalize + analyze 시간 | 5초 | 30초 | 3분 |
| 피크 메모리 (CLI) | 500MB | 1GB | 3GB |
| 경로 수 / `--max-paths` 도달 여부 | 기록 | 기록 | 기록 |
| 스냅샷 파일 크기 | 기록 | 기록 | 기록 |
| Viewer 로드 + 스키마 검증 + 무결성(1~3) | 2초 | 5초 | 15초 |
| Explorer 테이블 (최대 타입 행 수) 초기 렌더 | 1초 | 1초 | 2초 |
| 범위 지정 레이아웃 (≤ 500 노드) | 3초 | 3초 | 3초 |

- Viewer는 노드가 1,000개를 넘으면 전체 레이아웃을 자동으로 시도하지 않고, Explorer에서 범위를 고르도록 안내한다.
- `make perf`는 로컬 전용이다. CI는 S 크기만 실행하고, 목표의 2배를 넘으면 실패시킨다(회귀 감지용).
- 결과는 하드웨어 정보와 함께 `docs/PERF.md`에 기록한다.

---

## 11. 단계별 계획과 완료 조건 ◆ 개정

추정 기간은 1인 기준이며, 사람의 검토 시간은 포함하지 않는다. v0.3 변경으로 전체 기간이 v0.2 대비 약 2~3주 늘었다.

### Phase 0 — 뼈대 (4~5일)
- 모노레포, Makefile(`schema`, `policy`, `test`, `build`, `lint`, `verify-models`, `perf`), CI
- Pydantic 2.0 모델(§4, §7.7 Path, §7.1 Finding 포함) → JSON Schema → TS 타입
- `allowlist.py`(§9.1 구조), `GuardedSession`, migrate 프레임워크
- `tools/verify_models.py` 1차 버전 (오퍼레이션·paginator 존재 검사)
- `docs/VERIFY.md`에 §5.5의 초기 항목 V-001~V-019 작성 (상태 unverified, V-006만 verified-doc)
- `examples/sample-snapshot.json`

**DoD**
- [ ] `make test`, `make schema`, `make policy`, `make verify-models` 통과, 생성 파일 diff 없음
- [ ] 샘플 스냅샷이 Python·ajv 검증과 §4.11 무결성 검사를 통과
- [ ] runtime 금지 호출 테스트 통과

### Phase 1a — 데이터 수집·정규화 (2.5~3.5주)
- §5 수집기 전체, sanitize, error_class 분류, collection 우선순위
- S3 리전 결정 로직(§5.1), Route target 매핑(§4.8), §6 정규화 전체
- `scan`, `validate`(무결성 검사 포함), 수집 전 필터, default_view 기록
- `verify_models.py`의 필드 경로 검사, Stubber 기반 fixture 정비

**DoD**
- [ ] T01–T27, T39–T42 golden 테스트 통과 (분석 기대값 제외)
- [ ] 모든 relationship에 evidence가 있고, derived는 rule_id·premises가 필수
- [ ] 휴리스틱 금지 AST 테스트 통과
- [ ] 모든 Route target 조합이 §4.8 표의 한 행에 대응함을 테스트로 확인 (표에 없는 조합은 unresolved)
- [ ] §9 보안 테스트 전체 통과
- [ ] `docs/DERIVATION_RULES.md`, VERIFY 항목별 `영향 코드` 필드 채움

### Phase 1b — 핵심 시각화 (2~3주)
- 렌더링 정책(§8.3), ELK 레이아웃, Canvas
- Explorer(트리·테이블, §8.4), Resource Detail(6개 탭, §8.5), Collection Coverage 화면(§8.6)

**DoD**
- [ ] 샘플 스냅샷에서 Account › Region › VPC › AZ › Subnet 중첩 렌더링, TG 축약·펼침 동작
- [ ] derived 점선, unresolved 배지, Attachments 토글 동작
- [ ] Explorer 선택 ↔ Canvas ↔ Detail 동기화 (Playwright)
- [ ] T18 기반 스냅샷에서 Coverage 화면이 실패·부분 셀과 필요한 IAM Action 표시
- [ ] 노드 300개 스냅샷 레이아웃 3초 이내 (로컬 측정 결과를 `docs/PERF.md`에 기록)
- [ ] Coverage 화면이 error_class를 구분해 표시 ("권한 문제" / "네트워크 오류" / "리전 비활성")
- [ ] Detail의 Relationships 탭이 derived premises를 따라갈 수 있음

### Phase 1c — 배포·편의 (2~2.5주)
- `serve`, 내보내기(SVG/PNG/draw.io), `trim`, `migrate`
- 리댁션 3단계 + salt init/fingerprint/파일 권한 검사, strict 재매핑 (§9.4)
- `infraviz policy` 스코프 모드 (§9.3)
- pipx 설치 패키징(viewer 빌드 포함), README(설치, IAM 정책, 리댁션, 한계), 릴리스 워크플로

**DoD**
- [ ] 새 가상환경에서 `pipx install` 후 `infraviz serve examples/sample-snapshot.json` 동작
- [ ] draw.io 파일 수동 확인 (`docs/VERIFY.md` 체크리스트)
- [ ] 레벨별 리댁션 잔존 문자열 테스트 통과
- [ ] trim 결과에 out_of_scope 스텁이 있고 §4.11 무결성 검증 통과
- [ ] README의 "알려진 한계" 섹션이 §14와 일치
- [ ] T43, T44 통과
- [ ] strict 스냅샷이 Viewer에서 정상 렌더링되고 서브넷이 VPC 블록 안에 표시됨
- [ ] `infraviz policy --scope-mode verified`가 미검증 항목에 경고를 출력

### Phase 2a-1 — 경로 엔진 (3~4주)
- `segments.py`, HopEvaluator 전체, planner `ec2_inbound` / `lb_inbound` / `rds_inbound`, Path 생성·verdict, `--max-paths` 처리

**DoD**
- [ ] segment 연산 속성 기반 테스트 (교차·합성 규칙, 64개 상한)
- [ ] T02, T03, T07, T11, T28–T38 경로 기대값 통과
- [ ] 같은 입력으로 두 번 실행 시 paths가 바이트 단위로 같음

### Phase 2a-2 — 규칙·Finding·경로 UI (1.5~2주)
- RuleSpec/evaluate 계약, coverage 자동 산출, confidence 엔진, NET-001~007, S3-001~002
- Viewer Findings 패널, Traffic Path(AZ 비교, segment, 리스너 규칙 표시)

**DoD**
- [ ] 규칙별 양성·음성 테스트, `produces` 위반 테스트, T45 통과
- [ ] confidence 규칙별로 적용 여부를 검증하는 테이블 테스트
- [ ] `configuration_exposure`는 unknown hop이 없을 때만 생성됨 (속성 기반 테스트)
- [ ] 경로 선택 시 AZ별 hop 표와 Canvas 강조 (Playwright)

### Phase 2b — 구조적 Diff (1~2주)
- `diff` 명령, 변경 분류 7종(§8.8), 휘발 필드, 교체 후보 그룹, fingerprint 검증, 1-hop 영향 리소스
- Viewer diff 탭

**DoD**
- [ ] 분류별 golden diff 테스트 (SG 부착 변경, 서브넷 이동, 라우트 변경, Finding 해소 포함)
- [ ] 휘발 필드만 바뀐 두 스냅샷의 기본 diff가 비어 있음
- [ ] SG 규칙 변경 diff에 영향 ENI·리소스 목록이 포함됨
- [ ] fingerprint 불일치 시 exit 2

### Phase 2c — 성능·안정화 (1주)
- `tools/gen_synthetic.py`, `make perf`, §10.5 측정, `docs/PERF.md` 작성, 병목 개선

**DoD**
- [ ] S/M/L 측정 결과 기록. 목표 미달 항목은 원인과 조치 계획 기록 (목표 달성 자체는 DoD가 아님)
- [ ] CI에서 S 크기 회귀 테스트 동작

### Phase 3 — 확장 후보 (범위 아님)
| 후보 | 복잡도 | 비고 |
|---|---|---|
| `internet_outbound`, `internal`, `service` path_type | M~H | §7.7 evaluator 재사용 |
| 대화형 경로 질의 | H | §13-5 |
| **Diff 변경 영향 분석** (변경이 열거나 닫는 경로 전체, blast radius) | H | 두 스냅샷의 경로를 모두 재계산해 비교해야 함. 2b의 1-hop 영향은 그 하위 집합 |
| 리스너 규칙 우선순위 가림 분석 | M | 조건 포함 관계 판정 필요 |
| LB/TG 속성 수집 (cross-zone, preserve_client_ip) | L | §13-6 |
| Classic Load Balancer | M | §13-17 |
| IAM 기반 접근 추론, CloudWatch 알람 오버레이, Terraform drift, ECS bridge 매핑, Lambda Function URL, 추가 서비스(SQS, SNS, DynamoDB, CloudFront, API Gateway) | — | 개별 검토 |

**총 추정**: Phase 0~2c 약 15~20주

---

## 12. 코드 컨벤션 (v0.1 유지 + 추가)
- ruff, mypy(strict: `schema/`, `normalize/`, `analyze/`), TS strict, ESLint + Prettier, Conventional Commits
- 계층 분리: 수집기는 정규화하지 않고, 정규화·분석은 AWS를 호출하지 않는다.
- derivation 규칙, 분석 규칙, confidence 규칙, VERIFY 항목은 ID 상수로 등록하고 문서와 1:1 대응시킨다. ◆
- VERIFY 항목에 의존하는 코드에는 `# VERIFY: V-xxx` 주석을 단다. ◆
- 열거형 외 문자열 사용 금지.

---

## 13. 열린 결정 사항 ◆ 갱신

| # | 항목 | v0.3 상태 / 임시 기본값 | 고려 사항 |
|---|---|---|---|
| 1 | `confirmed_exposure` 이름 | **결정**: `configuration_exposure` + exposure_type 분리 (§7.1) | 되돌리려면 사람이 결정 |
| 2 | AWS 공식 아이콘 포함 | **결정 (2026-12-25, 저장소 소유자)**: 공식 아이콘 대신 자체 글리프. 분류 4가지(컴퓨트·데이터·트래픽 진입·네트워크 세부)는 색, 타입은 모양과 라벨로 구별 (`render/icons/index.tsx`) | AWS 아이콘 페이지(2026-12-25 확인)는 "아키텍처 다이어그램 작성" 용도만 허용한다고 적고, 도구에 넣어 재배포하는 경우는 언급하지 않음 |
| 3 | salt 기본 저장 위치 | 없음 (경로 명시 필수) | 편의성 vs 유출 위험 |
| 4 | 1.0 스냅샷 지원 | 미지원 | |
| 5 | 대화형 Traffic Path 엔진 | Phase 3 | Python 로직의 TS 중복 또는 Pyodide 필요 |
| 6 | DescribeLoadBalancerAttributes / DescribeTargetGroupAttributes 추가 | 미추가 | v0.3에서 NLB cross-zone과 preserve_client_ip가 판정에 영향을 주므로 **우선순위 상승**. 권한 2개 추가로 unknown hop 감소 |
| 7 | ECS bridge/host 매핑 | 미추가 | |
| 8 | IPv6 주소의 GUA 간주 | 간주 | ULA 사용 가능성 |
| 9 | 가상 스크롤 라이브러리 | **결정 (2026-11-24)**: `@tanstack/react-virtual` (Explorer 트리·테이블) | 헤드리스라 렌더링 정책·스타일과 충돌 없음 |
| 10 | strict 사설 CIDR | **결정**: VPC 블록 오프셋 재매핑 (§9.4) | |
| 11 | Lambda Function URL 수집 | 미수집 | 실제 공개 진입점 |
| 12 | 이름·라이선스·UI 언어 | `infraviz`, MIT. **UI 언어 결정 (2026-12-25, 저장소 소유자)**: 영어·한국어 전환. 브라우저 언어가 한국어면 한국어로 시작하고, 선택은 브라우저에 저장 (`viewer/src/i18n/`) | CLI가 스냅샷에 쓰는 문장(Finding 제목·설명, unresolved 사유, 수집 오류 상세)과 리소스 이름은 번역하지 않음 |
| 13 | 규칙별 severity 값 (§7.9) | 표의 기본값 | **사람의 보안 판단 영역**. 조직 기준에 따라 다름 |
| 14 | NACL 반환 평가의 임시 포트 범위 | `[1024, 65535]` | 좁히면 Linux 클라이언트 기준으로 pass가 늘어남 |
| 15 | Windows salt 파일 권한 처리 | 경고 후 진행 | ACL 검사 구현 여부 |
| 16 | RDS IPv6 경로 평가 | 미평가 | DUAL 네트워크에서의 공개 엔드포인트 동작 확인 필요 |
| 17 | Classic Load Balancer 지원 | 미지원 | 레거시 계정에서 흔함. elb(v1) API 추가 필요 |
| 18 | LB Finding 집계 단위 | 리스너 × family당 1개, AZ별 경로를 하위에 연결 | AZ별 Finding으로 나누면 diff 추적은 정밀해지지만 Finding 수 증가 |
| 19 | 스냅샷 사전 릴리스 규칙 종료 시점 | 첫 공개 릴리스(tool 0.x 첫 태그) | §4.10 |
| 20 | 리전을 확인하지 못한 S3 버킷의 parent (구현 질문 Q-002) | **결정 (2026-11-24)**: `account`. §4.6 s3_bucket 허용 parent에 account 추가. unresolved(bucket_region) 동반 | §4.2 "확정 가능한 가장 깊은 컨테이너" 원칙 |
| 21 | VPC에 연결되지 않은 IGW/EIGW (구현 질문 Q-003) | **결정 (2026-11-24)**: 노드를 만들지 않고 해당 operation `detail`에 개수 기록 | 경로에 영향 없음 |
| 22 | Viewer와 모르는 열거값 (구현 질문 Q-004) | **결정 (2026-12-04, 저장소 소유자)**: 배포 스키마는 엄격하게 유지하고, Viewer는 enum을 문자열로 풀고 판별 유니온에 모르는 태그를 허용한 사본으로 검증한다 (`viewer/src/load/lenient.ts`). 모르는 노드 타입은 점선 테두리와 "Unknown type (…)" 라벨로, 모르는 열거값은 "Unknown (…)"으로 표시. 무결성 검사는 모르는 타입·kind의 허용 관계를 판정하지 않고 parent 존재만 본다 | §4.10 tolerant reader |
| 23 | 미검증 VERIFY 항목과 분석 판정 (구현 질문 Q-023) | **결정 (2026-12-04, 저장소 소유자)**: 분석은 판정을 unknown으로 바꾸지 않고 §7.2 `CONF-UNVERIFIED`로 confidence를 낮춘다. 수집·정규화는 §0 규칙 9를 그대로 적용 | 규칙 9를 분석에도 적용하면 모든 경로가 unknown |
| 24 | 규칙별 세부 판정 (구현 질문 Q-028) | **결정 (2026-12-04, 저장소 소유자)**: (a) NET-001/002/003은 차단된 경로에 configuration_risk를 내지 않음 (b) NET-002는 리스너 × family당 1개 (c) S3-002 potential은 medium (d) S3 정책 상태 조회 실패는 potential | severity는 사람이 다시 바꿀 수 있음 |
| 25 | `--max-paths` 적용 범위 (구현 질문 Q-032) | **결정 (2026-12-04, 저장소 소유자)**: LB 백엔드에만 적용. EC2·RDS 경로는 제한하지 않음 | 노출 경로가 빠지는 위험 회피 |
| 26 | 첫 릴리스 전 스키마 변경 (구현 질문 Q-033) | **결정 (2026-12-04, 저장소 소유자)**: evidence 중복 제거 없이 2.0 구조 그대로 동결. 크기는 필요해지면 압축 저장(.json.gz)을 하위 호환 MINOR로 추가 | M 합성 스냅샷 측정: evidence가 24.7 MB 중 9.97 MB(서로 다른 항목 161개), gzip만으로 0.47 MB |
| 27 | `scan` 뒤 분석 안내 (구현 질문 Q-034) | **결정 (2026-12-25, 저장소 소유자)**: 명령 구조(§5.7)는 그대로 두고, `scan`이 스냅샷을 쓴 뒤 stderr에 `infraviz analyze PATH` → `infraviz serve PATH` 다음 단계를 한 줄 안내한다 | 대안이던 "`scan`이 기본으로 analyze까지 실행"은 채택하지 않음. Viewer는 분석 안 된 스냅샷에 안내를 이미 표시한다 |

---

## 14. 알려진 한계 (README·`docs/LIMITATIONS.md`에 명시) ◆ 갱신

- **구성 기반 분석이다.** 실제 패킷 도달, OS 방화벽, 리스닝 프로세스, 애플리케이션 인증은 확인하지 않는다.
- 경로 분석은 "대표 인터넷 주소" 기준이다. 특정 공인 대역에서만 허용·차단되는 경우는 판정이 아니라 부가 정보로 표시된다.
- NACL 반환 트래픽 평가는 클라이언트 임시 포트 범위를 가정한다(기본 1024–65535).
- API로 보이는 구조적 관계만 표현한다. 애플리케이션 코드 수준 호출은 표현하지 않는다.
- RDS 인스턴스의 정확한 서브넷을 확정할 수 없으면 후보 서브넷 전체를 평가하고, 결과가 엇갈리면 판정 불가로 표시한다. RDS IPv6 경로는 평가하지 않는다.
- ECS bridge/host 모드, Lambda Hyperplane ENI와 함수의 매핑은 제공하지 않는다.
- 어플라이언스 경유 라우팅, gateway route table, VPC Peering·TGW 너머 경로는 평가하지 않는다.
- NLB cross-zone과 클라이언트 IP 보존 속성을 수집하지 않아 NLB 백엔드 평가가 불완전하다.
- ALB 리스너 규칙의 우선순위에 따른 가림(실제로는 도달하지 않는 규칙)은 분석하지 않는다. 모든 규칙을 독립적으로 평가한다.
- Classic Load Balancer, Gateway Load Balancer 경로, S3 directory bucket은 지원하지 않는다.
- S3 공개 여부는 버킷 정책 상태·ACL·BPA 수준이다. 객체 ACL, Access Point, KMS 키 정책은 평가하지 않는다. 버킷 리전을 확인하지 못한 버킷은 버킷별 설정을 수집하지 않는다.
- strict 리댁션은 VPC 간 CIDR 겹침 사실을 숨긴다.
- IAM 정책의 리소스 범위 제한은 대부분의 Describe 계열 API에서 불가능하다.
- Lambda Function URL, API Gateway, CloudFront 등 VPC 밖 공개 진입점은 평가하지 않는다.
- 스냅샷은 수집 시점의 상태이며, 리전 간 수집 시각이 다를 수 있다.
