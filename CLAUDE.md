# CLAUDE.md

미니 프로젝트(개인). 주제·기술 스택은 기획 중이며, 확정되면 이 파일을 갱신한다.

## 실행 방법

- TBD (스택 확정 후 작성)

## 브랜치 규칙

- `main`: 항상 돌아가는 상태만 둔다. 직접 push 금지 (초기 세팅 커밋 제외).
- `feat/<기능명>`: 기능 개발
- `fix/<버그명>`: 버그 수정
- 작업 흐름: `git switch main` → `git pull` → `git switch -c feat/...` → 작업·커밋 → `git push -u origin feat/...`
- PR은 사용자가 GitHub 웹의 "Compare & pull request" 버튼으로 직접 올리고 머지한다. Claude는 PR을 만들거나 머지하지 않는다.
- 이 PC에는 `gh` CLI가 없다.

## 커밋 메시지

- `feat:` 기능 추가 / `fix:` 버그 수정 / `docs:` 문서 / `style:` 서식 / `refactor:` 구조 정리
- 한 줄로, 무엇을 왜 바꿨는지 알 수 있게.

## 비밀 키

- API 키·토큰은 `.env`에만 두고 코드에서는 환경 변수로 읽는다. 하드코딩 금지.
- 필요한 키 목록은 `.env.example`에 값 없이 적는다.

## 문서

- 기획서: `docs/기획서.md`
