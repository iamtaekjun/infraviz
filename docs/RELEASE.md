# 첫 공개(v0.1.0) 체크리스트

결정 (2026-11-25): **샌드박스 검증 후 공개**, 커밋 작성자 이메일은 GitHub noreply(재작성 완료), README는 영문 기본 + 한국어.
아래 순서대로 한다. ☐는 사람만 할 수 있는 단계.

## 1. 실계정 검증 (공개의 전제)

- ☐ `cli/tests/sandbox/README.md`대로 apply → scan → 대조 테스트 → **destroy**
- ☐ 통과한 항목을 `docs/VERIFY.md`에 검증 수준(L4)·일자·근거로 기록하고, `cli/src/infraviz/verify_status.py`도 같이 바꾼다 (두 곳이 다르면 테스트가 실패한다)
- 실패한 항목은 원인을 VERIFY 메모에 적고 코드를 고친다 (Claude Code에 출력 전달)

## 2. 스키마 동결 전 결정 (첫 릴리스부터 스냅샷 스키마 2.0이 굳는다, SPEC §4.10·§13-19)

- ☑ Q-033·Q-004·Q-023·Q-028·Q-032 결정 (2026-12-04, SPEC §13-22~26): 스키마 2.0 구조 그대로 동결, Viewer는 모르는 값을 unknown 스타일로 표시, 나머지는 임시 기본값을 확정

## 3. 버전

- ☑ `cli/pyproject.toml`의 `version`을 `0.1.0`으로, `schema/CHANGES.md`에 "2.0 동결 (v0.1.0)" 기록, CHANGELOG에 릴리스 절 추가 (2026-12-25)
- ☑ PyPI 설명은 `cli/README.md`(짧은 소개, 이미지는 공개 저장소 절대 주소)와 저장소 링크·분류. 로컬에서 `twine check --strict` 통과 (2026-12-25). 이미지는 공개 저장소가 생긴 뒤에야 보인다
- 릴리스 워크플로는 태그(`v0.1.0`)와 이 버전이 다르면 멈춘다

## 4. 공개 저장소

결정 (2026-12-25, 저장소 소유자): **공개 저장소는 기록을 새로 시작한다.** 지금 저장소를 public으로 바꾸거나 기존 기록을 그대로 push하지 않고, 현재 트리를 첫 커밋 하나로 올린다. 개발 기록은 private 저장소에 그대로 보관한다.

이유:
- 기존 기록에는 공개 전에 일반화한 문구의 이전 버전(실계정 실행의 Finding 목록 등)과 그것을 언급한 커밋 메시지가 남아 있다
- 이메일을 재작성하기 전의 커밋 객체와 GitHub Actions 실행 기록은 기존 저장소에 한동안 남아 SHA로 접근될 수 있다
- 대신 공개 저장소에서는 커밋 단위 개발 과정이 보이지 않는다. 필요하면 private 저장소를 개별로 공유한다

```bash
make no-real-data && make ci
git status --short                        # 비어 있어야 한다 (커밋된 트리만 나간다)

# 추적 중인 파일만 새 디렉터리로 꺼내 첫 커밋을 만든다
rm -rf ../infraviz-public && mkdir ../infraviz-public
git archive HEAD | tar -x -C ../infraviz-public
cd ../infraviz-public
git init -b main
git config user.name iamtaekjun
git config user.email 84218456+iamtaekjun@users.noreply.github.com
git add -A && git commit -m "infraviz v0.1.0"
git log --format='%ae' | sort -u          # noreply 주소 하나만 나와야 한다
# 실계정 식별 문자열(계정 ID, 서비스·사람 이름 등)은 저장소 밖 파일에 한 줄씩 적어 두고 검사한다
git grep -n -F -f ~/.infraviz-private-terms || echo "clean"
```

- ☐ 기존 private 저장소 이름 변경(예: `infraviz-private`). **삭제하지 않는다** (개발 기록 보관)
- ☐ **이름을 바꾸자마자 개발 저장소의 `origin`을 바꾼다**: `git remote set-url origin https://github.com/iamtaekjun/infraviz-private.git` → `git remote -v`로 확인. GitHub은 옛 이름을 새 이름으로 연결해 주지만, 같은 이름의 public 저장소를 만드는 순간 그 연결은 public 저장소로 바뀐다. 그대로 두면 개발 저장소에서 push할 때 전체 기록이 public 저장소로 올라간다
- ☐ `../infraviz-public`에서 `gh repo create iamtaekjun/infraviz --public --source . --push`
- ☐ Settings → Code security → **Private vulnerability reporting** 켜기 (`SECURITY.md`가 이 경로를 안내한다)
- ☐ `main` 브랜치 보호: CI 통과 필수, force push 금지
- ☐ 이후 개발은 공개 저장소에서 한다. private 저장소는 기록 보관용으로만 둔다 (두 곳에 따로 커밋하지 않는다)
- 로컬 `backup/pre-email-rewrite` 브랜치는 공개 저장소에 들어가지 않는다. private 저장소에서 지울지는 별도로 정한다

## 5. 배포 채널

- ☐ PyPI 계정(2FA) → Publishing → **pending trusted publisher** 추가 (프로젝트가 아직 없어도 등록할 수 있다): PyPI project `infraviz`, owner `iamtaekjun`, repository `infraviz`, workflow `release.yml`, environment `pypi`
- ☐ GitHub Settings → Environments에 `pypi` 만들기 (승인자 지정 권장)
- ☐ Settings → Pages → Source: **GitHub Actions** (Viewer가 릴리스마다 Pages에 올라간다)
- ☐ PyPI 이름 `infraviz`가 아직 비어 있는지 확인 (2026-11-25·12-25 기준 비어 있음, 먼저 올리는 사람이 가져간다)

## 6. 릴리스

```bash
git tag v0.1.0 && git push origin v0.1.0
```

`release.yml`이 전체 CI → wheel → PyPI → GitHub 프리릴리스 → Pages(`pages.yml`을 호출) 순서로 진행한다. `GITHUB_TOKEN`으로 만든 릴리스는 다른 워크플로를 실행하지 않으므로 Pages는 릴리스 이벤트가 아니라 `release.yml`의 마지막 job이 호출한다. 두 워크플로는 한 번도 실행된 적이 없다.

- PyPI 업로드 **전에** 실패하면: 원인을 고치고 태그를 지운 뒤(`git push --delete origin v0.1.0`, `git tag -d v0.1.0`) 다시 만든다
- PyPI 업로드 **후에** 문제가 발견되면: 같은 버전은 다시 올릴 수 없다. 고친 뒤 `0.1.1`로 릴리스한다
- Pages job만 실패하면: Actions에서 `viewer-pages`를 수동 실행(`workflow_dispatch`)한다

## 7. 공개 후

- ☐ 깨끗한 환경에서 `pipx install infraviz` → `infraviz --help`, 저장소의 `examples/sample-snapshot.json`으로 `infraviz serve` 확인
- ☐ Pages 주소(`https://iamtaekjun.github.io/infraviz/`)에서 "샘플 계정 보기" 확인
- ☐ PyPI 페이지에서 설명과 GIF가 보이는지 확인
- ☐ (선택, 2026-12-25 결정) **Viewer를 내 VM에도 미러로 호스팅.** Viewer는 정적 파일이라 웹 서버에 올리기만 하면 된다. 공식 체험 주소는 Pages로 두고 VM은 미러다
  - 파일: 저장소에서 `cd viewer && pnpm install --frozen-lockfile && pnpm build` 후 `viewer/dist/` 전체 (상대 경로 빌드라 어느 경로에 올려도 된다)
  - 스냅샷은 방문자 브라우저에서만 열리고 서버로 오지 않는다. 서버는 정적 파일만 내보내면 되고 업로드 기능을 붙이지 않는다
  - HTTPS, 갱신(릴리스마다 `dist/` 교체), 가용성 감시는 VM 운영자 몫. 팀 인프라에 올리면 팀 승인이 필요하다
- ☐ 포트폴리오 반영 시 서술 기준: "Claude Code와 협업해 명세를 구현·검증, 샌드박스 계정에서 직접 검증" (본인이 한 검증 범위만)

## 8. 다음 버전 (2026-12-25 저장소 소유자 결정)

알려진 한계(SPEC §14) 중 해결 가능한 것의 순서. v0.1.0은 한계를 문서화한 채로 공개한다.

- **v0.1.0 직후: Lambda Function URL** (SPEC §13-11). `AuthType NONE`인 함수를 VPC 밖 공개 진입점으로 표시한다. 새 API가 필요하므로 Allowlist 변경은 사람의 승인을 받고, 다른 후보(예: P-001 NLB 속성)와 묶어 한 번에 정책을 바꾼다. 정책을 바꾸면 이 정책으로 만든 permission set도 다시 갱신해야 한다
- **v0.2: API Gateway** (REST v1, HTTP·WebSocket v2). 실계정 실행에서 Lambda 함수들이 진입점 없이 보였던 가장 큰 공백이다
- 보류: ALB 규칙 가림 분석(조건 겹침 판정이 어려워 같은 조건·catch-all만 보수적으로 다루는 안부터), NLB 속성(검증할 NLB가 없음), NACL 임시 포트 범위 옵션, S3 Access Point
- 하지 않음 (원칙·범위): 패킷 기반 도달 확인, 문자열 휴리스틱이 필요한 RDS 서브넷·Lambda Hyperplane ENI 매핑, `DescribeTaskDefinition`이 필요한 ECS bridge/host
