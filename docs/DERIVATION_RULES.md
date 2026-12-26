# Derivation 규칙 목록

`derived` 관계·배치의 근거 규칙 (SPEC §4.4). 규칙은 `normalize/`(배치·관계) 또는 `analyze/`(경로 판정)에 ID 상수로 등록하고, 이 표와 1:1로 맞춘다. `tests/security/test_phase1a_rules.py::test_derivation_rules_are_documented`가 normalize·analyze 규칙의 등재를 검사한다.

| rule_id | 결론 | 전제 (premises) | SPEC | 구현 위치 | 상태 |
|---|---|---|---|---|---|
| DERIVE-MAIN-RT | 명시 연결이 없는 서브넷 → VPC main 라우트 테이블 | RT `properties.is_main` (명시 연결 부재는 같은 응답의 Associations로 확인) | §6.1 | `normalize/network.py::_route_tables` | 구현 (T05) |
| DERIVE-RDS-SINGLE-SUBNET-AZ | RDS parent = 인스턴스 AZ의 유일한 서브넷 그룹 멤버 | RDS `properties.az`, 해당 `db_subnet_group_member` 관계 | §6.6 | `normalize/services.py::rds` | 구현 (T13) |
| DERIVE-IP-TARGET-ENI | IP 타겟 → 같은 VPC에서 그 IP를 가진 유일한 ENI | ENI `properties.private_ipv4s`, TG `properties.targets` | §6.5 | `normalize/elb.py::_ip_target` | 구현 (T09) |
| DERIVE-ECS-SERVICE-VPC | awsvpc ECS 서비스 parent = 설정된 서브넷들이 속한 유일한 VPC | 각 설정 서브넷의 `containment.parent` | §6.7 | `normalize/services.py::_ecs_service` | 구현 (T16). **명세 외 신규** (docs/QUESTIONS.md Q-011) |
| DERIVE-LB-NODE-PER-SUBNET | internet-facing LB는 활성 서브넷마다 공인 노드를 가진다 | `lb_in_subnet`, `scheme` | §7.6.2 | `analyze/hops/lb.py::LbPublicNode` | 구현 (T28, T29), V-010 |
| DERIVE-RDS-PUBLIC-ENDPOINT | `publicly_accessible = true` → 공인 엔드포인트 존재 | RDS `publicly_accessible` | §7.6.3 | `analyze/hops/lb.py::RdsPublicEndpoint` | 구현 (T32), V-014 |
| DERIVE-ALL-CANDIDATES | RDS 후보 서브넷 전부의 결과가 같으면 그 결과 | 후보 서브넷 노드 | §7.6.3 | `analyze/planners/rds_inbound.py::over_candidates` | 구현 (T34) |
