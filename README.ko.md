# infraviz

[English](README.md)

> **알파. 실제 AWS 계정에서 일부만 검증했다.** 수집기는 AWS API 문서를 보고 만들었고 가짜 AWS와 moto로 테스트했다. 2026년 11월에는 VPC·EC2·NAT·ALB·RDS·S3 리소스를 둔 샌드박스 계정에서도 돌려, 읽기 전용 정책과 기대 결과가 맞는 것을 확인했다. 분석이 기대는 AWS 동작 중 상당수는 아직 검증하지 않았으므로([`docs/VERIFY.md`](docs/VERIFY.md)), 결과는 보안 감사가 아니라 참고 의견으로 다룬다.

AWS 계정을 **읽기 전용**으로 수집해 Account › Region › VPC › AZ › Subnet 구조와 리소스 연결을 다이어그램으로 보여주는 오픈소스 CLI와 정적 웹 뷰어. 관계마다 근거(어떤 API 필드에서 왔는지)와 확실성(confirmed / derived / unresolved)을 함께 기록하고, 인터넷에서 EC2·로드 밸런서·RDS로 들어오는 경로를 홉 단위로 판정한다.

> 상태: **명세 v0.3의 Phase 0~2c 구현 완료**. 수집, 시각화, 리댁션, trim, 내보내기, 인터넷 인바운드 노출 분석(`analyze`), 스냅샷 비교(`diff`), 성능 측정까지 동작한다. 실계정 검증은 샌드박스 계정에서 일부만 했다(`docs/VERIFY.md`). 성능은 [`docs/PERF.md`](docs/PERF.md). 설계는 [`docs/SPEC.md`](docs/SPEC.md).

## 화면 미리 보기

![infraviz 둘러보기: 계정 전체, VPC 하나, 로드 밸런서와 인터넷 경로](docs/images/walkthrough-ko.gif)

실제 AWS 계정을 읽기 전용으로 수집하고 `--redact strict`로 가린 화면이다(계정 ID, 리소스 이름, ID, 태그 값은 가명). 뷰어 화면을 그대로 찍었고, GIF는 크기와 색 수만 줄였다.

1. **계정 전체.** Account › Region › VPC › AZ › Subnet 구조와, VPC 밖 리소스(여기서는 Lambda 함수 36개와 버킷 9개)를 종류별로 묶어 아래에 보여 준다. 서브넷 색은 기본 라우팅이 어디로 가는지를 뜻한다. 분홍색 서브넷은 기본 라우팅이 중지된 인스턴스의 네트워크 인터페이스를 가리켜 블랙홀 상태다.

   ![계정 전체](docs/images/overview-ko.png)

2. **VPC 하나.** 탐색기에서 VPC를 고르고 *그리기*를 누르면 그 범위만 배치한다. 아이콘 색은 리소스 분류(컴퓨팅, 데이터, 트래픽 진입, 네트워크 세부), 모양은 종류를 뜻한다.

   ![VPC 하나만 그린 화면](docs/images/vpc-ko.png)

3. **인터넷에서 들어오는 경로.** 로드 밸런서를 선택하고 *발견 사항* 탭에서 경로를 고르면, 다이어그램이 거치는 홉을 강조하고 오른쪽에 홉별 판정(퍼블릭 노드, 라우팅, 네트워크 ACL 양방향, 보안 그룹, 리스너)과 근거가 된 API 필드를 보여 준다.

   ![로드 밸런서까지의 인터넷 경로, 홉 단위](docs/images/path-ko.png)

뷰어는 영어와 한국어로 쓸 수 있다.

## 빠른 시작

Python 3.11 이상, [pipx](https://pipx.pypa.io/), 그리고 계정을 읽을 수 있는 AWS CLI 프로파일이 필요하다.

```bash
pipx install infraviz      # 첫 릴리스 이후. 그 전에는 아래 "소스에서 설치"
infraviz scan --profile PROFILE --regions ap-northeast-2 --out snapshot.json
infraviz analyze snapshot.json
infraviz serve snapshot.json     # http://127.0.0.1:8765 에서 Viewer가 열린다
```

어떤 프로파일을 쓰면 되나:

- **AWS 관리형 정책 `SecurityAudit`이 이미 있다면** infraviz가 호출하는 액션을 모두 포함한다(2026-12-25, 정책 버전 v96 기준으로 확인). `ViewOnlyAccess`는 S3·로드 밸런서 액션 8개가 빠져 있어, 수집 현황 화면에 권한 거부로 표시된다.
- **내 계정에서 시험해 볼 때는** 평소 쓰는 프로파일로 된다. infraviz는 허용 목록에 있는 읽기 액션만 호출하고, 그 밖의 요청은 서명 전에 막는다.
- **정기적으로 쓰거나 여럿이 함께 쓰는 계정이라면** 정책 파일로 전용 읽기 역할을 만든다([IAM 권한](#iam-권한) 참고). 내 소유가 아닌 계정은 소유자 승인을 먼저 받는다.

프로파일을 `aws login`(콘솔 자격 증명)으로 만들었다면 `pipx inject infraviz 'botocore[crt]'`도 실행한다. 없으면 `scan`이 이 안내를 띄우고 멈춘다.

리댁션, trim, diff는 선택 기능이다. 아래 절을 참고한다.

## 소스에서 설치

PyPI 첫 릴리스 전까지는 저장소에서 패키지를 만든다(Viewer 빌드 포함). Python·pipx 외에 Node.js 24와 pnpm 11이 필요하다(CI와 같은 버전).

```bash
make setup        # 개발 의존성 (Python .venv, pnpm)
make package      # dist/infraviz-*.whl
pipx install dist/infraviz-*.whl
```

## 그 밖의 명령과 옵션

```bash
infraviz validate snapshot.json         # 스키마와 참조 무결성 검사
infraviz diff old.json new.json --out changes.json   # 구조적 변경 (Viewer의 변경 비교 탭에서 열기)
```

- `scan`은 수집만 하고 다음에 실행할 명령 두 개를 안내한다. `serve` 전에 `analyze`를 돌려야 한다. 안 돌리면 Viewer의 발견 사항 탭이 비어 있고 "아직 분석되지 않았습니다"라고 표시된다.
- `--regions all`은 계정에서 활성화된 모든 리전을 수집한다. opt-in이 꺼진 리전은 건너뛰고 수집 현황 화면에 표시된다.
- `--services ec2,elbv2`로 수집할 서비스를 줄일 수 있다. 제외된 서비스는 "건너뜀"으로 표시된다.
- `--vpc-id`, `--tag KEY=VALUE`는 데이터를 지우지 않고 Viewer의 기본 범위만 정한다.
- 종료 코드: 0 성공, 1 일부 수집 실패, 2 치명적 오류(자격 증명 없음 등), 3 허용 목록 위반.
- `serve`는 127.0.0.1에만 바인딩한다. 다른 주소로 여는 옵션은 없다.

Viewer는 파일을 브라우저 밖으로 보내지 않는다. 화면은 영어와 한국어 중에 고를 수 있다(상단 버튼, 브라우저 언어가 한국어면 한국어로 시작). Finding 제목처럼 CLI가 스냅샷에 쓰는 문장은 영어로 남는다. `cd viewer && pnpm dev`로 띄운 뒤 파일을 끌어다 놓아도 된다. 다이어그램은 SVG, PNG(전체 / 현재 화면), draw.io 파일로 내보낼 수 있다. 내보낸 파일은 숨김·접힘 상태를 그대로 따른다.

## 처음 실제 계정에서 써 볼 때

운영 계정 전에 **샌드박스 계정**에서 먼저 돌려 본다. 최소 구성 Terraform과 대조 테스트가 [`cli/tests/sandbox/`](cli/tests/sandbox/README.md)에 있다 (리소스 생성·삭제와 비용은 사용자 몫). 운영 계정은 계정 소유자·보안 담당의 승인을 받은 뒤 읽기 전용 역할로만 수집한다.

## IAM 권한

필요한 권한은 [`policy/infraviz-readonly-policy.json`](policy/infraviz-readonly-policy.json)에 있는 읽기 전용 Action뿐이다. 이 파일은 코드 안의 허용 목록([`allowlist.py`](cli/src/infraviz/allowlist.py))에서 생성되며, 허용 목록 밖의 API는 요청을 서명하기 전에 차단된다.

```bash
infraviz policy                                            # 위 파일과 같은 정책
infraviz policy --scope-mode verified --account 123456789012
infraviz policy --restrict-regions ap-northeast-2
```

- 리소스 범위나 리전 조건은 **검증된 항목에만** 붙는다. 검증되지 않은 항목은 `"*"`로 두고 경고를 출력한다. 현재 검증된 항목은 없다 ([`docs/VERIFY.md`](docs/VERIFY.md)).
- EC2 Describe 계열은 리소스 수준 권한을 지원하지 않는다. 실질적인 제한 수단은 이 역할을 어느 계정에 두느냐다.
- 의도적으로 제외한 권한: `secretsmanager:*`, `ssm:GetParameter*`, `ec2:DescribeInstanceAttribute`(UserData), `ecs:DescribeTaskDefinition`, `lambda:GetFunction`, `s3:GetBucketPolicy`, `s3:GetObject`, `kms:*`, `s3:ListBucket`.
- Lambda 환경 변수 값과 이름, RDS 마스터 사용자명, ALB 인증 비밀 값은 응답을 받는 즉시 제거되어 파일·로그 어디에도 남지 않는다.

## 리댁션 (공유하기 전에)

```bash
infraviz salt init ~/infraviz.salt                 # 0600 파일, 덮어쓰지 않음
infraviz scan ... --redact standard --redact-salt-file ~/infraviz.salt
```

| 항목 | basic | standard | strict |
|---|---|---|---|
| 계정 ID | 가명 | 가명 | 가명 |
| `0.0.0.0/0`, `::/0` | 유지 | 유지 | 유지 |
| 공인 IP·대역 | `public-<해시>/<길이>` | 같음 | 같음 |
| DNS 이름, S3 버킷 이름 | 유지 | 가명 | 가명 |
| 태그 값 | 유지 | `Name`·`Env`만 유지 | 전부 가명 |
| 리소스 이름 | 유지 | 유지 | `ec2-1` 같은 순번 |
| 리소스 ID | 유지 | 유지 | 가명 |
| VPC 안의 사설 IP·대역 | 유지 | 유지 | 합성 대역으로 재배치 (포함 관계 유지) |

- 가명은 salt로 만든 HMAC이다. 같은 salt 파일을 쓰면 두 스냅샷의 가명이 같아 비교할 수 있다. salt 파일이 없으면 실행마다 새 salt를 쓴다.
- salt 파일은 본인 소유, 권한 0600(또는 0400), 심볼릭 링크 아님, 상위 디렉터리에 그룹·기타 쓰기 권한 없음일 때만 읽는다.
- salt 자체는 스냅샷·로그 어디에도 기록되지 않는다. 스냅샷에는 salt를 역산할 수 없는 fingerprint만 남는다.
- strict는 서로 다른 VPC가 같은 대역을 쓰는 사실을 숨긴다 (`overlapping_vpc_cidrs_hidden` 노트).

공유 범위를 줄이려면 `infraviz trim snapshot.json --vpc-id vpc-... --out shared.json`. 범위 밖 리소스 중 범위 안에서 참조하는 것만 스텁으로 남는다.

## 개발

```bash
make ci          # 생성 파일 drift, 정책 동기화, botocore 모델 대조, lint, 테스트, 빌드, E2E, 패키지 설치 확인
make run ARGS="validate examples/sample-snapshot.json"
```

실제 AWS 계정 없이 모든 기본 테스트가 통과한다. 기여 안내는 [`CONTRIBUTING.md`](CONTRIBUTING.md), 열린 질문은 [`docs/QUESTIONS.md`](docs/QUESTIONS.md).

## 만든 방법

설계 명세를 바탕으로 [Claude Code](https://claude.com/claude-code)와 함께 작성했고, 단계마다 명세의 완료 조건으로 검증했다 ([`CHANGELOG.md`](CHANGELOG.md)). 커밋에 `Co-Authored-By` 줄이 있다.

## 알려진 한계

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

## 라이선스

MIT
