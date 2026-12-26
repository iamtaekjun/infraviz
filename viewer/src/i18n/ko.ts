// Korean UI strings, keyed by the English source. AWS terms follow the Korean AWS console
// (서브넷, 보안 그룹, 라우팅 테이블, 대상 그룹 …). Identifiers, API names and CLI commands
// stay as they are. i18n.test.ts fails when a key used in the code is missing here.
export const KO: Record<string, string> = {
  // ---------------------------------------------------------------- shell
  "AWS account": "AWS 계정",
  "Collected {time}": "{time} 수집",
  "Redacted: {level}": "리댁션: {level}",
  Trimmed: "일부만 포함",
  Views: "보기",
  Diagram: "다이어그램",
  Findings: "발견 사항",
  Coverage: "수집 현황",
  Diff: "변경 비교",
  "has collection problems": "수집 문제 있음",
  Attachments: "연결",
  "Open another file": "다른 파일 열기",
  "Open a snapshot to draw your AWS network":
    "스냅샷을 열어 AWS 네트워크를 그려 보세요",
  "Drop the JSON file that infraviz scan wrote, or choose it. The file stays in this browser; nothing is uploaded.":
    "infraviz scan이 만든 JSON 파일을 끌어다 놓거나 선택하세요. 파일은 이 브라우저 안에서만 열리고 어디에도 업로드되지 않습니다.",
  "Choose snapshot file": "스냅샷 파일 선택",
  "View the sample account": "샘플 계정 보기",
  "(missing)": "(없음)",
  'This file uses schema {version}, which this viewer cannot read. Run "infraviz migrate FILE --to 2.0" and open the result.':
    '이 파일은 스키마 {version}을 사용해 이 뷰어로 읽을 수 없습니다. "infraviz migrate FILE --to 2.0"을 실행한 뒤 결과 파일을 여세요.',
  "This file is not a valid infraviz snapshot: {errors}":
    "올바른 infraviz 스냅샷이 아닙니다: {errors}",
  'This snapshot refers to resources it does not contain: {errors}. Run "infraviz validate FILE" for the full list.':
    '이 스냅샷이 포함하지 않은 리소스를 참조합니다: {errors}. 전체 목록은 "infraviz validate FILE"로 확인하세요.',
  '{name} is not JSON. Choose the file written by "infraviz scan".':
    '{name}은(는) JSON 파일이 아닙니다. "infraviz scan"이 만든 파일을 선택하세요.',

  // ---------------------------------------------------------------- explorer
  Explorer: "탐색기",
  "Explorer mode": "탐색기 보기 방식",
  Tree: "트리",
  Table: "표",
  "Containment tree": "포함 관계 트리",
  Collapse: "접기",
  Expand: "펼치기",
  "Resources inside": "안에 있는 리소스 수",
  "Draw everything": "전체 그리기",
  "Draw only this scope": "이 범위만 그리기",
  Drawing: "그리는 중",
  Draw: "그리기",
  "publicly accessible": "퍼블릭 액세스 가능",
  private: "비공개",
  "{n} targets": "대상 {n}개",
  Name: "이름",
  ID: "ID",
  VPC: "VPC",
  Subnet: "서브넷",
  Details: "세부 정보",
  "Resource type": "리소스 종류",
  "Filter by name, ID, tag": "이름, ID, 태그로 필터",
  "Filter rows": "행 필터",
  "{n} rows": "{n}개 행",

  // ---------------------------------------------------------------- canvas
  "Placement derived from other facts (dashed)":
    "다른 사실에서 추론한 배치 (점선)",
  Removed: "삭제됨",
  "Outside the trimmed scope": "잘라낸 범위 밖",
  Internet: "인터넷",
  "{count} unresolved: see Data quality":
    "확정 못 한 항목 {count}개: 데이터 품질 탭 참고",
  "This snapshot has {count} drawable resources. Drawing all of them at once is slow and hard to read.":
    "이 스냅샷에는 그릴 리소스가 {count}개 있습니다. 한꺼번에 그리면 느리고 읽기 어렵습니다.",
  "Choose a VPC or subnet in the Explorer and select “Draw this scope”.":
    "탐색기에서 VPC나 서브넷을 골라 “그리기”를 누르세요.",
  Export: "내보내기",
  "SVG, whole diagram": "SVG, 전체 다이어그램",
  "PNG, whole diagram": "PNG, 전체 다이어그램",
  "PNG, current view": "PNG, 현재 화면",
  "draw.io file": "draw.io 파일",
  "Exports follow what is drawn now: hidden types, folded target groups and the attachments toggle.":
    "지금 그려진 그대로 내보냅니다: 숨긴 종류, 접은 대상 그룹, 연결 표시 여부까지 반영됩니다.",
  Legend: "범례",
  "Subnet with a default route to an internet gateway":
    "기본 라우팅이 인터넷 게이트웨이로 가는 서브넷",
  "Subnet whose default route goes to a NAT gateway":
    "기본 라우팅이 NAT 게이트웨이로 가는 서브넷",
  "Subnet with no default route": "기본 라우팅이 없는 서브넷",
  "Subnet whose default route is a blackhole (target unavailable)":
    "기본 라우팅이 블랙홀인 서브넷 (대상 사용 불가)",
  "Subnet whose default route goes elsewhere, or is not classified":
    "기본 라우팅이 다른 곳으로 가거나 분류되지 않은 서브넷",
  "Stated by an AWS API field": "AWS API 필드에 명시된 관계",
  "Derived from other facts": "다른 사실에서 추론한 관계",
  "Something could not be resolved": "확정하지 못한 항목 있음",

  // resource families (render/icons)
  "Compute (EC2, ECS, Lambda)": "컴퓨팅 (EC2, ECS, Lambda)",
  "Data (RDS, S3)": "데이터 (RDS, S3)",
  "Traffic entry (load balancers, gateways, endpoints)":
    "트래픽 진입 (로드 밸런서, 게이트웨이, 엔드포인트)",
  "Network detail (ENI, security groups, routes)":
    "네트워크 세부 (ENI, 보안 그룹, 라우팅)",

  // resource types (render/policy)
  Account: "계정",
  Region: "리전",
  "Outside VPC": "VPC 외부",
  "Availability Zone": "가용 영역",
  "Internet gateway": "인터넷 게이트웨이",
  "Egress-only gateway": "외부 전용 게이트웨이",
  "NAT gateway": "NAT 게이트웨이",
  "VPC endpoint": "VPC 엔드포인트",
  "Route table": "라우팅 테이블",
  "Network ACL": "네트워크 ACL",
  "Security group": "보안 그룹",
  "Network interface": "네트워크 인터페이스",
  "EC2 instance": "EC2 인스턴스",
  "Load balancer": "로드 밸런서",
  "Target group": "대상 그룹",
  "RDS instance": "RDS 인스턴스",
  "ECS cluster": "ECS 클러스터",
  "ECS service": "ECS 서비스",
  "Lambda function": "Lambda 함수",
  "S3 bucket": "S3 버킷",
  "Outside this scan": "이번 수집 범위 밖",
  "Unknown type ({type})": "알 수 없는 종류 ({type})",

  // ---------------------------------------------------------------- detail
  "Select a resource in the diagram or the Explorer to see its details.":
    "다이어그램이나 탐색기에서 리소스를 선택하면 세부 정보가 나옵니다.",
  Overview: "개요",
  Network: "네트워크",
  Relationships: "관계",
  "Data quality": "데이터 품질",
  Raw: "원본",
  "Fold target group into the line": "대상 그룹을 선으로 접기",
  "Show target group": "대상 그룹 펼치기",
  "Stated directly by an AWS API field": "AWS API 필드에 직접 명시됨",
  "Concluded from other confirmed facts; see the rule and premises":
    "확인된 다른 사실에서 추론함. 규칙과 전제를 확인하세요",
  confirmed: "확인됨",
  derived: "추론됨",
  "No evidence recorded (synthetic container).":
    "기록된 근거 없음 (합성 컨테이너).",
  Rule: "규칙",
  ", based on:": ", 근거:",
  "missing relationship": "없는 관계",
  Global: "글로벌",
  Inside: "상위",
  "Top level": "최상위",
  "Placement evidence": "배치 근거",
  Tags: "태그",
  "No tags": "태그 없음",
  Console: "콘솔",
  "Open in AWS console": "AWS 콘솔에서 열기",
  "No verified console link for this type":
    "이 종류는 검증된 콘솔 링크가 없습니다",
  "Network interfaces": "네트워크 인터페이스",
  Interface: "인터페이스",
  "Private IPv4": "프라이빗 IPv4",
  "Public IPv4": "퍼블릭 IPv4",
  None: "없음",
  "Routing for": "라우팅:",
  "IPv4 default route": "IPv4 기본 라우팅",
  "IPv6 default route": "IPv6 기본 라우팅",
  Note: "참고",
  "Some routes send traffic to an appliance; path results for this subnet have low confidence.":
    "일부 라우팅이 트래픽을 어플라이언스로 보냅니다. 이 서브넷의 경로 판정은 신뢰도가 낮습니다.",
  "Route table association was not collected.":
    "라우팅 테이블 연결 정보가 수집되지 않았습니다.",
  "A public route only means a default route to an internet gateway. Whether anything is reachable depends on addresses, NACLs and security groups.":
    "퍼블릭 라우팅은 인터넷 게이트웨이로 가는 기본 라우팅이 있다는 뜻일 뿐입니다. 실제 도달 여부는 주소, 네트워크 ACL, 보안 그룹에 따라 달라집니다.",
  "Security group rules": "보안 그룹 규칙",
  Direction: "방향",
  Protocol: "프로토콜",
  Ports: "포트",
  Action: "동작",
  Inbound: "인바운드",
  Outbound: "아웃바운드",
  All: "전체",
  allow: "허용",
  deny: "거부",
  "No network details for this resource type.":
    "이 리소스 종류에는 네트워크 세부 정보가 없습니다.",
  Group: "그룹",
  Source: "소스",
  "IPv4 range": "IPv4 범위",
  "IPv6 range": "IPv6 범위",
  "security group": "보안 그룹",
  "prefix list": "접두사 목록",
  "Routes in": "라우팅 목록:",
  Destination: "대상 주소",
  Target: "대상",
  State: "상태",
  to: "→",
  from: "←",
  Evidence: "근거",
  Traffic: "트래픽",
  "No relationships recorded for this resource.":
    "이 리소스에 기록된 관계가 없습니다.",
  "This snapshot has not been analysed. Run infraviz analyze to add exposure findings.":
    "이 스냅샷은 아직 분석되지 않았습니다. infraviz analyze를 실행하면 노출 발견 사항이 추가됩니다.",
  "No findings for this resource.": "이 리소스의 발견 사항이 없습니다.",
  "{level} confidence": "신뢰도 {level}",
  "Show path": "경로 보기",
  "Paths from the internet": "인터넷에서 들어오는 경로",
  "No internet path ends at this resource.":
    "이 리소스로 끝나는 인터넷 경로가 없습니다.",
  Unresolved: "확정 못 한 항목",
  "Nothing unresolved for this resource.":
    "이 리소스에 확정 못 한 항목이 없습니다.",
  "Candidates:": "후보:",
  "Collection for this resource type ({type})": "{type} 수집 결과",
  "Every related API call succeeded.": "관련 API 호출이 모두 성공했습니다.",
  global: "글로벌",
  "Collapsed connection": "접힌 연결",
  Relationship: "관계",
  "This line stands for {count} recorded relationships.":
    "이 선은 기록된 관계 {count}개를 묶어 보여 줍니다.",

  // ---------------------------------------------------------------- paths
  "This path is not in the snapshot.": "이 경로는 스냅샷에 없습니다.",
  "Internet to {name}": "인터넷 → {name}",
  "Availability zones": "가용 영역",
  "Availability zones disagree. Clients resolve the load balancer to every zone, so one open zone is enough to reach it.":
    "가용 영역마다 결과가 다릅니다. 클라이언트는 로드 밸런서 주소를 모든 영역으로 받으므로 한 영역만 열려 있어도 도달할 수 있습니다.",
  Result: "결과",
  Listener: "리스너",
  "Rule priority": "규칙 우선순위",
  Conditions: "조건",
  Authentication: "인증",
  "Required before forwarding": "전달 전에 인증 필요",
  Backend: "백엔드",
  "None: the listener answers or redirects itself":
    "없음: 리스너가 직접 응답하거나 리디렉션합니다",
  "Also allowed from specific ranges, which this analysis does not treat as the whole internet:":
    "특정 범위에서도 허용됩니다. 이 분석은 이를 인터넷 전체로 보지 않습니다:",
  "After a failover to the standby zone:": "대기 영역으로 장애 조치된 뒤:",
  Hops: "홉",
  "Earlier rules for specific ranges:": "특정 범위에 먼저 적용되는 규칙:",
  "Candidate subnets": "후보 서브넷",
  "{protocol} {ports} {family} to {name}":
    "{protocol} {ports} {family} → {name}",
  pass: "통과",
  fail: "차단",
  unknown: "알 수 없음",
  "not applicable": "해당 없음",
  // hop names (graph/paths)
  "Public address": "퍼블릭 주소",
  "Route to internet": "인터넷 라우팅",
  "Network ACL, inbound": "네트워크 ACL, 인바운드",
  "Network ACL, return traffic": "네트워크 ACL, 응답 트래픽",
  "Load balancer public node": "로드 밸런서 퍼블릭 노드",
  "Listener rule conditions": "리스너 규칙 조건",
  "Weighted forward": "가중치 전달",
  "Target network ACL, inbound": "대상 네트워크 ACL, 인바운드",
  "Target network ACL, return traffic": "대상 네트워크 ACL, 응답 트래픽",
  "Target security group": "대상 보안 그룹",
  "Public endpoint": "퍼블릭 엔드포인트",
  // verdicts (graph/paths)
  "Reachable by configuration": "설정상 도달 가능",
  "Partly reachable": "일부 도달 가능",
  "Cannot be determined": "판정 불가",
  Blocked: "차단됨",

  // ---------------------------------------------------------------- findings
  "This snapshot has not been analysed. Run infraviz analyze FILE and open the result to see findings and paths.":
    "이 스냅샷은 아직 분석되지 않았습니다. infraviz analyze FILE을 실행하고 결과 파일을 열면 발견 사항과 경로가 나옵니다.",
  "Findings ({count})": "발견 사항 ({count})",
  "Paths ({count})": "경로 ({count})",
  "Results come from configuration only. Operating system firewalls, listening processes and application authentication are not checked.":
    "결과는 설정만 보고 판단합니다. 운영체제 방화벽, 실제로 열린 포트, 애플리케이션 인증은 확인하지 않습니다.",
  Severity: "심각도",
  high: "높음",
  medium: "중간",
  low: "낮음",
  info: "정보",
  "No findings match.": "조건에 맞는 발견 사항이 없습니다.",
  "Rule {id}.": "규칙 {id}.",
  "Missing:": "누락:",
  "Show resource": "리소스 보기",
  Verdict: "판정",
  "Any result": "모든 결과",
  "Address family": "주소 체계",
  "IPv4 and IPv6": "IPv4와 IPv6",
  "Destination type": "목적지 종류",
  "Any destination": "모든 목적지",
  Port: "포트",
  Zone: "영역",
  // categories (findings)
  "Exposed by configuration": "설정상 노출",
  "Possibly exposed": "노출 가능성",
  "Risky setting": "위험한 설정",

  // ---------------------------------------------------------------- diff
  "{name} is not JSON.": "{name}은(는) JSON 파일이 아닙니다.",
  Changes: "변경 사항",
  "Compare two snapshots with infraviz diff OLD NEW --out changes.json, open the newer snapshot here, then open the diff file.":
    "infraviz diff OLD NEW --out changes.json으로 두 스냅샷을 비교한 뒤, 여기서 새 스냅샷을 열고 비교 파일을 여세요.",
  "Choose diff file": "비교 파일 선택",
  "{count} changes since {time}": "{time} 이후 변경 {count}건",
  "Include volatile changes ({count})": "자주 바뀌는 항목 포함 ({count})",
  "No structural changes.": "구조 변경이 없습니다.",
  "Same type, Name tag and parent. A display hint only.":
    "종류, Name 태그, 상위가 같습니다. 표시용 힌트일 뿐입니다.",
  "possible replacement": "교체 가능성",
  Affects: "영향:",
  "This diff was not made against the open snapshot. Open the newer snapshot of the pair so changes line up with the diagram.":
    "이 비교 파일은 지금 연 스냅샷 기준으로 만든 것이 아닙니다. 두 스냅샷 중 새 것을 열어야 변경 사항이 다이어그램과 맞습니다.",
  // change classes (graph/diff)
  Exposure: "노출",
  Added: "추가됨",
  Moved: "이동됨",
  Rules: "규칙",
  "Other properties": "기타 속성",

  // ---------------------------------------------------------------- coverage
  "Collection status by service and region": "서비스·리전별 수집 상태",
  Service: "서비스",
  Operations: "API 호출",
  Operation: "API 호출",
  Cause: "원인",
  "IAM action": "IAM 액션",
  "Analysis coverage": "분석 범위",
  "This snapshot has not been analysed, so no rule results are available. Run infraviz analyze to add them.":
    "이 스냅샷은 아직 분석되지 않아 규칙 결과가 없습니다. infraviz analyze를 실행하면 추가됩니다.",
  Status: "상태",
  Reason: "이유",
  evaluated: "평가함",
  "partially evaluated": "일부 평가함",
  "not evaluated": "평가 안 함",
  "Never collected": "수집하지 않는 항목",
  "{n} item": "{n}개 항목",
  "{n} items": "{n}개 항목",
  Copied: "복사됨",
  Copy: "복사",
  "{service} failed": "{service} 수집 실패",
  "{service} was only partly collected": "{service} 일부만 수집",
  "{ok} of {total} services collected completely.":
    "서비스 {total}개 중 {ok}개를 빠짐없이 수집했습니다.",
  // services (coverage)
  "Load balancing": "로드 밸런싱",
  "S3 account settings": "S3 계정 설정",
  // never collected (coverage)
  "Classic Load Balancer": "Classic Load Balancer",
  "API Gateway, CloudFront, Lambda function URLs":
    "API Gateway, CloudFront, Lambda 함수 URL",
  "EKS pods and services": "EKS 파드와 서비스",
  "Transit Gateway, VPC peering and VPN beyond the route":
    "라우팅 너머의 Transit Gateway, VPC 피어링, VPN",
  "S3 directory buckets": "S3 디렉터리 버킷",
  // collection status and error classes (coverage/labels)
  Collected: "수집됨",
  "Partly collected": "일부 수집",
  Failed: "실패",
  Skipped: "건너뜀",
  "Nothing to collect": "수집할 것 없음",
  "Permission denied": "권한 거부",
  "Throttled by AWS": "AWS 요청 제한",
  "Network error": "네트워크 오류",
  "Region disabled": "비활성 리전",
  "AWS service error": "AWS 서비스 오류",
  "Request rejected": "요청 거부됨",
  "Unknown error": "알 수 없는 오류",
  "Add the IAM action below to the scanning role, then scan again.":
    "아래 IAM 액션을 수집용 역할에 추가하고 다시 수집하세요.",
  "AWS slowed the requests down. Scanning again usually succeeds.":
    "AWS가 요청 속도를 제한했습니다. 다시 수집하면 대개 성공합니다.",
  "The request did not reach AWS. Check connectivity and scan again. This is not a permission problem.":
    "요청이 AWS에 닿지 못했습니다. 네트워크 연결을 확인하고 다시 수집하세요. 권한 문제가 아닙니다.",
  "This region is not enabled for the account. Enable it in the account settings to scan it.":
    "이 계정에서 활성화되지 않은 리전입니다. 수집하려면 계정 설정에서 리전을 활성화하세요.",
  "AWS returned a server error. Scanning again usually succeeds.":
    "AWS가 서버 오류를 반환했습니다. 다시 수집하면 대개 성공합니다.",
  "AWS rejected the request. This may be a bug in infraviz; please report it.":
    "AWS가 요청을 거부했습니다. infraviz 버그일 수 있으니 제보해 주세요.",
  "The error code is not in infraviz's table. The code is shown as AWS returned it.":
    "infraviz가 모르는 오류 코드입니다. AWS가 반환한 코드를 그대로 보여 줍니다.",
};
