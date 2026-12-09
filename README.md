# Fixed Cost Radar

결제 문자나 이메일을 붙여넣으면 서비스명, 금액, 결제일, 결제 주기를 추출하고 자취생의 고정 지출을 관리하는 FastAPI 웹 서비스입니다.

## 기능

- 회원가입과 로그인, 비밀번호 PBKDF2 해시 저장
- 사용자별 SQLite 데이터 분리
- LLM 추출 결과 확인 후 결제 항목 등록
- API 키가 없거나 LLM 호출에 실패하면 규칙 기반 fallback
- 다음 결제일과 D-day 정렬
- 이번 달 합계와 가격 변경 표시
- LLM 호출, 실패, 버림, fallback 통계
- `/health`에서 DB 상태, LLM 키 설정 여부, 배포 커밋 확인

## 설치

Python 3.12를 준비한 뒤 PowerShell에서 실행합니다.

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
```

## 실행

```powershell
$env:DB_PATH = "$PWD\\data\\fixed_cost_radar.db"
New-Item -ItemType Directory -Force data
python -m uvicorn app.main:app --reload
```

브라우저에서 `http://127.0.0.1:8000`을 엽니다.

## 환경 변수

| 변수 | 용도 |
| --- | --- |
| `DB_PATH` | SQLite 파일 경로. Docker에서는 `/data/fixed_cost_radar.db` 사용 |
| `FACTCHAT_API_KEY` | ChatKHU API 키. 코드와 로그에 기록하지 않음 |
| `FACTCHAT_BASE_URL` | OpenAI 호환 ChatKHU 주소 |
| `FACTCHAT_MODEL` | 사용할 모델명 |
| `GIT_SHA` | 배포된 커밋 식별자 |

## 테스트

테스트는 실제 LLM이나 네트워크를 호출하지 않습니다.

```powershell
python -m pytest
```

## Docker

```powershell
docker build -t fixed-cost-radar .
docker volume create fixed-cost-radar-data
docker run --rm -p 8001:8000 --mount source=fixed-cost-radar-data,target=/data --env DB_PATH=/data/fixed_cost_radar.db fixed-cost-radar
```

## 배포 구조

GitHub Actions는 `main` push와 pull request에서 Python 3.12로 테스트합니다. `main` push에서 테스트가 성공하면 Ubuntu runner가 Docker Hub에 `latest`와 커밋 SHA 태그 이미지를 push합니다. 이후 self-hosted Windows runner가 새 이미지를 받아 `127.0.0.1:8001:8000`으로 교체 배포합니다.

SQLite는 `fixed-cost-radar-data` Docker volume에 저장됩니다. 배포 후 `/health`가 `ok`이고 `git_sha`가 새 커밋과 일치할 때만 성공으로 처리하며, 60초 안에 확인되지 않으면 이전 이미지로 rollback합니다.
