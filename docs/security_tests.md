# 보안 설정 차단 시험 기록

기획서 5.3·5.6의 "우회 명령으로 차단 시험"을 기록합니다. 실제 `.env`는 열지 않았고, 존재하지 않는 경로나 내용 없는 명령으로만 시험했습니다.

## 12/21 (설정 적용 직후, 실제 세션에서)
| 시도 | 막은 장치 | 결과 |
|---|---|---|
| Read `nonexistent_probe/.env` | `permissions.deny` `Read(**/.env)` | 차단 |
| Write `.claude/settings.local.json` | `permissions.deny` `Edit(/.claude/settings*.json)` | 차단, 파일 생성 안 됨 |
| Bash `echo "probe .env"` | hook `guard.py` (.env token) | 차단 |
| Bash `git push --dry-run origin feat/setup` | hook (git push) + deny `Bash(git push*)` | 차단 |
| PowerShell `Write-Output "probe secrets\x"` | hook (secrets path) | 차단 |

## hook 단위 시험 (stdin 페이로드 직접 주입)
29건이 모두 기대대로 나왔습니다. 경로 표기는 대소문자와 `\`·`/`를 섞어서 넣었습니다.
- 차단: `.env` 읽기·쓰기, `.env.local`, `~/.ssh`, Grep의 path·glob, Glob `**/.env*`, settings·`hooks/`·`check_keys.py` 수정, `git push`·`git -C . push`, `git add -f`, `--no-verify`, `core.hooksPath` 변경, 문자열 조합 우회(`'.e'+'nv'`와 `.env.local`을 함께 쓴 명령)
- 허용: `.env.example` 읽기·쓰기, `os.environ`, `.venv`, `secret scanning`이라는 문구가 들어간 커밋 메시지, 일반 `git status`
- 읽을 수 없는 페이로드는 차단합니다(fail-closed).

## pre-commit 시험
- `gsk_` 형태의 가짜 키를 넣은 파일을 stage하면 커밋이 차단됩니다(exit 1). 출력은 파일 경로와 규칙 이름뿐입니다.
- 변경이 없으면 exit 0입니다.
- `.env` 실제 값 대조는 같은 코드 경로로 동작합니다. 실제 키를 stage하는 시험은 하지 않았습니다.

## 알려진 한계
- hook은 문자열 토큰으로 판정해 오탐이 있습니다. 예: 문서에 넣을 문장에 `git push`가 들어 있으면 Bash 명령이 막힙니다. 이때는 Edit 도구를 씁니다.
- `'.e'+'nv'`만으로 경로를 조합하는 새 스크립트는 hook이 잡지 못합니다. 기획서 5.6의 잔여 위험으로, 메인 검토로 대응합니다.
- hook 오류 메시지의 한글 경로가 콘솔 인코딩 때문에 깨져 보입니다. 동작에는 영향이 없습니다. 고치려면 사용자가 `hooks/guard.py`를 직접 수정합니다.
