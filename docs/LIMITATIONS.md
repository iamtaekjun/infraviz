# 알려진 한계 (LIMITATIONS)

SPEC §14와 같은 내용이다. 둘이 다르면 SPEC이 기준이다.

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
