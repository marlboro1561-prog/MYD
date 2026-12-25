# 🎲 우리 가족 게임방 (family-game-hub)

링크 하나만 카톡에 던지면 온 가족이 앱 설치 없이 폰으로 같이 노는 실시간 멀티 미니게임 허브.
**Python 3.12 + Flask** · 외부 JS 라이브러리/CDN 0개 · HTML/CSS/JS 전부 자체 벡터 그래픽(SVG)과 Web Audio.

| 게임 | 인원 | 상태 |
| --- | --- | --- |
| 🎲 **윷놀이** | 2~4명 (청팀 vs 홍팀 팀전 가능) | ✅ |
| 🔤 **초성퀴즈** | 2~8명 | ✅ |
| 🃏 **맞고** | 2명 | ✅ |
| ⚫ **오목** | 2명 (15×15 · 렌주 삼삼 금지 옵션) | ✅ |
| 🥚 **알까기** | 2명 (흑/백 5~7돌 · 서버 물리) | ✅ |
| ♞ **체스** | 2명 (정통 규칙 · 캐슬링·앙파상·승격) | ✅ |
| 🔗 **끝말잇기** | 2~8명 (두음법칙 · 제한 시간 · 하트) | ✅ |
| 🪜 **사다리타기** | 2~10명 (결과 칸 편집 · 공정한 가로줄) | ✅ |
| 🎯 **빙고** | 2~8명 (1~25 숫자 · 먼저 3줄) | ✅ |

---

## 1. 로컬 실행 (5초)

```bash
cd work/family-game-hub
pip install -r requirements.txt      # flask, gunicorn
python3 app.py                       # → http://localhost:5000
```

- 폰과 같은 와이파이면 `http://<PC의 IP>:5000` 으로 접속하면 가족이 바로 들어올 수 있어요.
- 방 만들기 → 방 코드(4글자, 예: `ABCD`) → **📤 카톡·링크로 공유** → 링크(`https://<host>/?room=ABCD`)를 누르면 코드가 미리 채워진 입장 화면이 열립니다.
- 새로고침해도 `localStorage`의 내 토큰으로 자동 재접속(같은 닉네임·같은 자리).
- 테스트: `python3 -m unittest discover -s tests -v` (103개: Phase 1 44 + Wave 2 59) · 프론트엔드 하네스: `python3 tests/frontend_harness.py` (quickjs, 9게임 전부 스모크 렌더)

---

## 2. 배포하기 (외부 무료 서버)

방 상태가 **프로세스 메모리**에 있으므로 **워커는 반드시 1개** (`-w 1 --threads 8`)여야 합니다.
(여러 워커로 늘리려면 방 저장소를 Redis 등으로 바꿔야 해요 — Phase 2 과제)

### A. Render (가장 쉬움, 무료)
1. 이 폴더(`work/family-game-hub`)를 GitHub 저장소에 올립니다.
2. Render → **New → Blueprint** → 저장소 선택 → `render.yaml` 자동 인식 → **Apply**.
   - 또는 **New → Web Service** 수동 설정:
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `gunicorn -w 1 --threads 8 --timeout 0 -b 0.0.0.0:$PORT app:app`
     - Health Check Path: `/healthz`
3. 배포가 끝나면 `https://<서비스>.onrender.com/?room=ABCD` 형태의 링크를 가족에게 공유.
   - 무료 플랜은 15분 정도 아무도 안 쓰면 잠들어 첫 접속이 30~50초 걸릴 수 있어요(이후엔 정상 속도).

### B. Docker (아무 클라우드나)
```bash
docker build -t family-game-hub .
docker run -p 8080:8080 -e PORT=8080 family-game-hub
# → http://localhost:8080
```
`Dockerfile`은 `python:3.12-slim` + gunicorn(`-w 1 --threads 8 --timeout 0`).

### C. Google Cloud Run / Fly.io
- Cloud Run: 컨테이너 포트 `$PORT`(기본 8080) 사용, **최소 인스턴스 0·최대 1** 로 두세요(인메모리 방 유지).
  `gcloud run deploy family-game-hub --source . --port 8080 --max-instances 1 --allow-unauthenticated`

> ⚠️ `-w 2` 이상으로 띄우면 A가 만든 방이 B 프로세스에서 안 보입니다. 꼭 `-w 1`.

---

## 3. 파일 구조

```
family-game-hub/
├── app.py                  # Flask 서버: 방 저장소(RLock)·토큰 인증·SSE+폴링·REST API
├── games/
│   ├── __init__.py         # 게임 레지스트리(GAMES) + 옵션 검증 + create_engine()
│   ├── yut.py              # 윷놀이 엔진 (29칸 판, 지름길·잡기·업기·빽도·윷모 큐·팀전)
│   ├── chosung.py          # 초성퀴즈 엔진 (170단어 은행 5분야, 정답/힌트 숨김)
│   ├── matgo.py            # 맞고 엔진 (화투 48장, 섞기·비밀 손패·뻑/쪽/따닥/쓸·고/스톱·박)
│   ├── omok.py             # 오목 엔진 (15×15, 4방향 5목, 렌주 3-3·4-4·장목 금지)
│   ├── alkkagi.py          # 알까기 엔진 (서버 2D 물리 시뮬, 30fps 프레임 스냅샷, KO)
│   ├── chess.py            # 체스 엔진 (합법 수·캐슬링·앙파상·승격·체크/메이트·무승부)
│   ├── wordchain.py        # 끝말잇기 엔진 (두음법칙, 872단어 은행·힌트, 타이머·하트)
│   ├── ladder.py           # 사다리타기 엔진 (균등 순열 라우팅, 결과 칸·경로 공개)
│   └── bingo.py            # 빙고 엔진 (5×5 1~25, 줄 계산, 판 비밀 유지)
├── public/
│   ├── index.html
│   ├── style.css           # 한지/나무 톤 모바일 퍼스트 (safe-area, 44px+ 터치)
│   ├── app.js              # 화면 3종 + 9게임 보드 SVG + SoundManager
│   └── audio/              # 보이스 MP3 16개 (yut_do … win)
├── tests/test_games.py     # Phase 1 자동 테스트 44개 (엔진·API·SSE·정적파일·실서버 기동)
├── tests/test_wave2.py     # Wave 2 자동 테스트 59개 (6게임 규칙·API 통합·비밀 유지)
├── tests/frontend_harness.py # app.js 뷰/SVG 스모크 하네스 (quickjs, 선택)
├── requirements.txt · Procfile · render.yaml · Dockerfile
```

### 실시간 동기화
- **SSE** `GET /api/rooms/<code>/stream?token=…` — 상태가 바뀔 때마다 `event: state`, 15초마다 `: ping` 하트비트, 10분 뒤 재연결 유도.
- **폴링 폴백** `GET /api/rooms/<code>/state?token=…` — EventSource가 끊기면(카톡 인앱 브라우저·프록시) 1.4초 간격 폴링으로 자동 전환.
- 방은 마지막 활동 6시간 뒤 자동 정리.

### 비밀 정보 분리
`engine.serialize_for(player_id)` 가 플레이어마다 **볼 수 있는 것만** 직렬화합니다.
- 맞고: 내 손패(`your_hand`)만 내려가고 상대 손패는 장수(`hand_count`)만, 더미는 장수만. 테스트로 상대 손패·더미 카드 id가 새지 않음을 검증.
- 초성퀴즈: 진행 중에는 `answer`·`hint`가 `null` (힌트 열기/정답 공개 전).

### REST API 요약
| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| POST | `/api/rooms` | `{name, game}` 방 만들기 → `{code, you:{token,…}, …}` |
| POST | `/api/rooms/<code>/join` | `{name, token?}` 입장 / 토큰 일치 시 재접속 |
| POST | `/api/rooms/<code>/game` | 방장: 게임 변경 `{game}` |
| POST | `/api/rooms/<code>/options` | 방장: 설정 변경 `{options:{…}}` |
| POST | `/api/rooms/<code>/start` | 방장: 시작 `{options?}` |
| POST | `/api/rooms/<code>/action` | `{action, …}` 게임 동작 — Phase 1: `throw`·`move`·`submit_guess`·`hint`·`next_round`·`play_card`·`go`·`stop`·`bomb`·`flip_only`·`convert_junkin`·`send_emoji`·`restart`·`to_lobby` / Wave 2: 오목 `place` · 알까기 `flick` · 체스 `move`·`resign` · 끝말잇기 `submit`·`hint` · 사다리 `set_prizes`·`reveal`·`reveal_all`·`reshuffle` · 빙고 `call` |
| POST | `/api/rooms/<code>/leave` | 나가기 (방장이 나가면 자동 이양) |
| GET | `/api/rooms/<code>/state?token=` | 현재 상태 |
| GET | `/api/rooms/<code>/stream?token=` | SSE |
| GET | `/api/rooms/<code>/exists` · `/api/catalog` · `/healthz` | 방 존재 확인 · 게임 목록 · 헬스체크 |

---

## 4. 게임 규칙 메모 (집안 규칙 포함)

### 🎲 윷놀이
- 판 번호: 바깥 0~19, 지름길 20~28, **중앙(방) = 22**.
  `5 → 20 → 21 → 22(방) → 23 → 24 → 15`, `10 → 25 → 26 → 22 → 27 → 28 → 골인`
- **딱 멈춰야** 지름길: 5·10에 멈춘 말은 다음 이동이 20/25번으로, 22에 멈춘 말은 27→28→골인. 지나치면 바깥길 그대로(4→5→6, 21→22→23).
- 윷·모는 **한 번 더**: 던진 결과가 `pending` 큐에 쌓이고, 어느 결과로 어느 말을 옮길지 플레이어가 고릅니다.
- 잡기: 도착 칸의 상대 말 전부 대기로 + **한 번 더 던지기**. 업기: 같은 칸 내 말은 자동으로 묶여 함께 이동.
- 빽도: 표시된 윷가락 하나만 평평한 면이면 1칸 뒤로(지나온 길 `came_from` 따라). **첫 칸(1)에서 빽도 → 대기로**, 판 위에 내 말이 없으면 도처럼 1번 칸에 올림.
- 말 수 3/4, 팀전(청팀/홍팀, 팀원 누구나 자기 팀 차례에 조작) 로비에서 선택. 빽도 on/off.

### 🔤 초성퀴즈
- 5분야(음식·동물·영화·만화·생활·자동차·캠핑) **170+ 단어**, 문제 수 5/8/12/20 선택.
- 먼저 정확히 입력한 사람 +1점(공백·기호 무시), 오답은 피드에 표시. 힌트·건너뛰기는 방장만.

### 🃏 맞고 (2인)
- 각 10장, 바닥 8장, 더미 20장. **같은 달 3장 이상 바닥 / 4장 손패(총통)가 나오면 다시 섞어 돌림.**
- 손패 1장 → 같은 달 바닥 패 획득(2장이면 고르기), 더미 1장 뒤집어 같은 규칙.
- **뻑**(세 장 바닥에 쌓임) · **쪽** · **따닥** · **쓸** · 뻑 먹기(자뻑 2장) → 상대 피 뺏기(홑피 먼저, 국진 제외, 마지막 차례엔 뺏기 없음).
- **국진(9월 열끗)**: 자기 차례에 쌍피로 전환(한 번 바꾸면 고정, 피 뺏기 대상 아님).
- **흔들기**: 같은 달 3장 + 바닥에 없음 → 공개 후 내면 승리 시 ×2. **폭탄**: 같은 달 3장 + 바닥 1장 → 4장 획득 + 피 1장 + ×2 + '빈 패' 2회.
- 점수: 광(삼광 3·비삼광 2·4광 4·5광 15) · 띠(5장부터 1점씩 + 홍 1·2·3 / 청 6·9·10 / 초 4·5·7 각 3점) · 열끗(5장부터 1점씩 + 고도리 5) · 피(10장부터 1점씩, 쌍피 2).
- **고/스톱**: 차례 종료 시 기본점수 7점 이상 & 직전 고보다 높으면 선택. 1고 +1, 2고 +2, 3고부터 (기본+고)×2^(고−2). 마지막 차례는 7점 이상이면 자동 스톱, 아니면 **나가리**.
- 정산 배수: 고 배수 · 흔들기/폭탄(2배씩) · 멍따(열끗 7장 ×2) · 피박(승자 피 점수 있음 & 패자 피 1~7장) · 광박(승자 광 점수 있음 & 패자 광 0장) · 고박(패자가 고를 외침) · 앞 판 나가리 ×2.
- 다음 판 선은 승자(나가리면 유지).

### ⚫ 오목 (2인)
- 15×15 교차점, 흑(방장/플레이어 0)이 먼저. 가로·세로·두 대각선 5개 이상(자유 오목)을 이으면 승리.
- **렌주 옵션**: 켜면 흑은 장목(6+), 사사(4-4), 삼삼(3-3) 금지(거부), 흑은 정확히 5개일 때만 승리. 백은 5개 이상.
- 모바일 오터치 방지: 빈 칸 탭 → 확인 링 표시 → 한 번 더 탭 또는 「여기에 놓기」.

### 🥚 알까기 (2인)
- 흑돌 5~7개 vs 백돌 5~7개(기본 6개), 판 1000×1000, 돌 반지름 34.
- 내 돌을 잡아당겼다 놓으면 **반대 방향**으로 튕김(최대 2500 u/s, 약하면 거부).
- 서버가 1/120초 고정 스텝으로 시뮬: 지수 마찰(감쇠 2.4/s), 원-원 탄성 충돌(반발계수 0.96),
  돌 중심이 판 밖으로 나가면 KO. 30fps 위치 스냅샷(frames)과 충돌·KO 이벤트(events)를 모두에게 전송 → 전원 동일 재생.
- 상대 돌이 0개면 승리, 양쪽 마지막 돌이 함께 나가면 무승부.

### ♞ 체스 (2인)
- 백(플레이어 0)이 먼저. 모든 기물 이동, 폰 첫 두 칸·**앙파상**·**승격**(퀸/룩/비숍/나이트, 기본 퀸),
  **캐슬링**(킹사이드/퀸사이드, 체크·경유 칸 공격 시 불가), 체크·체크메이트·스테일메이트.
- 50수 규칙·3회 반복·기물 부족 무승부, 기권. 합법 수 칸은 점으로 표시, 체크 경고 배너.

### 🔗 끝말잇기 (2~8인)
- 앞 단어 끝 글자로 시작하는 한글 단어(2글자 이상). **두음법칙 허용**(녀→여, 력→역, 립→입, 락→낙, 로→노, 라→나, 리→이 …).
- 중복 단어·시작 글자 불일치·비한글·1글자는 거부. 시간 안에 못 말하면(15/20/30초) 하트 −1, 0이면 탈락, 마지막 1인 승리(하트 2~4개 선택).
- 내장 872단어 은행에서 시작 단어를 뽑고, 현재 차례 사람만 힌트 3개를 볼 수 있음(다른 사람에게는 비밀).

### 🪜 사다리타기 (2~10인)
- 위쪽=참가자(입장 순), 아래쪽=결과 칸(방장이 자유 편집, 기본 10종).
- 서버는 목표 순열을 균등 추첨한 뒤 홀짝 전치 정렬 라우팅으로 가로줄을 만들어 위→아래 대응이 **정확히 균등**.
- 한 줄에 이웃한 가로줄 금지(항상 전단사). 각자 「내 사다리 타기」로 자기 경로 공개, 방장은 전체 공개·다시 섞기.

### 🎯 빙고 (2~8인)
- 각자 1~25를 섞은 5×5 판(서버 보관, 남의 판 배열은 끝나기 전까지 비공개·줄 수만 공개).
- 차례대로 아직 안 불린 숫자를 부르면 모두의 판에서 자동 마킹 → 가로·세로·대각선 줄 수 계산.
- 목표 줄(3/4/5줄, 기본 3줄)을 먼저 채우면 승리. 같은 호출로 여러 명 동시 달성 시 공동 우승.

---

## 5. 새 게임 추가 방법 (Wave 2: 오목·체스·끝말잇기·알까기·사다리타기·빙고)

1. `games/<id>.py` 에 엔진 클래스 작성:
   ```python
   class MyGame:
       game_id = "omok"
       def __init__(self, players, options=None, host_id=None): ...
       def apply(self, pid, action, data) -> (ok: bool, error: str | None): ...
       def serialize_for(self, pid) -> dict: ...   # 그 플레이어가 봐도 되는 것만
       def tick(self, now=None) -> bool: ...       # (선택) 시간 기반 자동 진행
   ```
2. `games/__init__.py` 의 `GAMES` 에서 해당 항목의 `ready: True`, `engine_cls: MyGame` (그리고 `description`·`options`) 만 바꾸면 끝.
3. 로비 카드 그리드·방·토큰·SSE·폴링·"곧 오픈" 표시는 자동으로 붙습니다.
   (프론트엔드는 `viewGame()` 에서 `gs.game === 'omok'` 분기 하나만 추가)

---

## 6. 사운드

- **합성 효과음**(Web Audio, 파일 없음): 윷가락 나무 소리(`woodClack`), 돌·기물 소리, 카드 내려놓기/뒤집기(`cardSlap`/`cardFlip`), 정답 딩동(`ding`), 오답 부저(`buzz`), 승리 팡파레(`fanfare`), 폭탄(`boom`), 클릭·팝·휘두름(`whoosh`) 등.
- Wave 2 배치: 오목 돌=woodClack / 알까기 튕김=whoosh, 충돌=woodClack, KO=pop / 체스 이동=cardSlap·잡기=woodClack·체크=ding /
  끝말잇기 정답=ding·시간 초과=buzz+quiz_wrong / 사다리 공개=whoosh+ding / 빙고 호출=pop·줄 완성=ding+quiz_correct / 모두 승리=fanfare+`win`.
- **보이스 MP3 16개** (`public/audio/`): `yut_do` `yut_gae` `yut_geol` `yut_yut` `yut_mo` `yut_backdo` `yut_capture` `yut_stack` `matgo_go` `matgo_stop` `matgo_jjok` `matgo_ppeok` `matgo_ssul` `quiz_correct` `quiz_wrong` `win`.
- 상단 **🔊/🔇 토글**(`localStorage` `fgh:sound`). 모바일 자동재생 정책 때문에 첫 탭에서 오디오 언락 + 보이스 워밍을 하고, 그 뒤 상태 변화에 맞춰 재생합니다. 파일이 없거나 차단돼도 조용히 넘어갑니다.

---

## 7. 알려진 한계 / 메모

- 방 상태가 서버 프로세스 메모리에 있어 **재시작·재배포 시 방이 사라짐**(가족 게임이라 문제없음, 확장 시 Redis).
- SSE는 접속자당 스레드 1개 (`--threads 8` → 동시 8연결). 가족 규모(2~8명)엔 충분.
- Render 무료 플랜은 유휴 시 슬립(첫 접속 지연).
- 초성퀴즈 자동 넘김(`auto_advance`)은 기본 0(방장이 "다음 문제" 클릭). 필요 시 옵션으로 초 단위 지정 가능.
