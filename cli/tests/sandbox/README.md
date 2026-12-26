# Sandbox 통합 테스트 (SPEC §10.4)

실제 AWS 계정에서 infraviz가 기대대로 수집·정규화하는지 확인한다. `docs/VERIFY.md`의 L4 검증은 여기서 나온다.

> **비용과 책임**: 아래 명령은 실제 리소스를 만든다. NAT Gateway, ALB, RDS, EC2, 공인 IPv4 주소는 시간 단위로 과금된다. **확인이 끝나면 반드시 `terraform destroy`.** 에이전트는 apply/destroy를 실행하지 않는다 (SPEC §0 규칙 6).

## 0. 준비

- 운영과 분리된 **샌드박스 계정** (회사·팀 계정에서 하지 말 것)
- 그 계정에 리소스를 만들 수 있는 **IAM 사용자**의 AWS CLI 프로파일 (아래 예: `sbx-admin`). **루트 사용자는 쓰지 않는다**: AWS는 루트가 역할을 assume하는 것을 막으므로(`Roles may not be assumed by root accounts`) 2단계의 읽기 역할을 쓸 수 없다. 새 계정이면 루트로 로그인해 `AdministratorAccess`를 가진 IAM 사용자를 하나 만들고, 그 사용자로 로그인한다.
- 프로파일을 `aws login --profile sbx-admin`으로 만들었다면 venv에 `botocore[crt]`가 필요하다: `.venv/bin/python -m pip install -e 'cli[dev,login]'`. 이 자격 증명은 몇 시간 뒤 만료되므로 1~5단계를 한 번에 진행한다.
- 비용 확인: 리전 가격표 또는 AWS Pricing Calculator로 `variables.tf`의 리소스를 미리 계산한다. 가장 싼 구성은 `cheap.tfvars.example` (NAT·ALB·RDS 없음).

## 1. 만들기

```bash
cd cli/tests/sandbox/terraform
terraform init
terraform plan  -var profile=sbx-admin            # 무엇이 생기는지 먼저 확인
terraform apply -var profile=sbx-admin            # RDS 포함 10분 남짓
terraform output -json > outputs.json             # 테스트 기대값 (gitignore됨)
```

## 2. infraviz 전용 읽기 역할 프로파일

`terraform output scan_role_arn` 값을 `~/.aws/config`에 넣는다.

```ini
[profile infraviz-sbx]
role_arn = <scan_role_arn>
source_profile = sbx-admin
region = ap-northeast-2
```

## 3. 수집해 보기

```bash
infraviz scan --profile infraviz-sbx --regions ap-northeast-2 --out ~/sbx.json
infraviz analyze ~/sbx.json
infraviz serve ~/sbx.json
```

## 4. 자동 대조 테스트

```bash
cd cli
INFRAVIZ_SANDBOX=1 INFRAVIZ_SANDBOX_PROFILE=infraviz-sbx \
INFRAVIZ_SANDBOX_OUTPUTS=tests/sandbox/terraform/outputs.json \
INFRAVIZ_SANDBOX_SNAPSHOT_DIR=$HOME \
../.venv/bin/pytest -m aws_sandbox tests/sandbox -v
```

ALB·RDS를 끈 구성(`cheap.tfvars`)에서는 T08·T09·T13이 skip으로 나온다. 정상이다.

통과하면 `docs/VERIFY.md`에서 해당 항목(V-002, V-005, V-008 등)의 검증 수준·일자·근거를 사람이 기록한다. 실패하면 그 응답이 명세와 다르다는 뜻이다: 원인을 VERIFY 항목 메모에 적고 코드를 고친다.

## 5. 지우기 (필수)

```bash
cd cli/tests/sandbox/terraform
terraform destroy -var profile=sbx-admin
terraform state list            # 비어 있어야 한다
```

콘솔의 Billing → Bills에서 다음 날 과금이 멈췄는지 확인한다. 실제 스냅샷(`~/sbx.json`)은 계정 구조가 담긴 파일이므로 저장소에 넣지 않는다.
