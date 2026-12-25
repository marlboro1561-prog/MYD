"""초성퀴즈 게임 엔진 (서버 권위).

진우·나은이 같은 아이부터 어른까지 다 같이 할 수 있는 가족용 단어 은행(5개 분야, 150단어+)을 쓴다.
문제가 진행 중일 때는 정답(word)과 힌트(hint)가 serialize_for() 결과에 절대 들어가지 않는다.
"""
from __future__ import annotations

import random
import time

CHOSUNG_LIST = list("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ")
CATEGORIES = ["음식", "동물", "영화·만화", "생활", "자동차·캠핑"]

_BANK = {
    "음식": [
        ("비빔밥", "나물과 고추장을 비벼 먹는 밥"),
        ("김치찌개", "김치를 넣고 끓인 얼큰한 찌개"),
        ("불고기", "달콤한 양념에 재운 고기 요리"),
        ("떡볶이", "고추장 양념의 매콤한 떡 요리"),
        ("김밥", "김에 밥과 재료를 말아 썬 음식"),
        ("라면", "끓는 물에 넣어 먹는 면"),
        ("삼겹살", "돼지 뱃살 부위 고기"),
        ("치킨", "바삭하게 튀긴 닭고기"),
        ("피자", "치즈와 토핑을 올린 둥근 빵"),
        ("햄버거", "빵 사이에 고기 패티를 넣은 음식"),
        ("아이스크림", "차갑고 달콤한 얼음 간식"),
        ("수박", "여름에 먹는 크고 빨간 과일"),
        ("사과", "빨갛고 아삭한 과일"),
        ("바나나", "노랗게 생긴 길쭉한 과일"),
        ("딸기", "빨갛고 작은 씨가 박힌 과일"),
        ("포도", "송이송이 달린 보라색 과일"),
        ("귤", "겨울에 먹는 주황색 작은 과일"),
        ("떡국", "설날에 먹는 떡이 들어간 국"),
        ("만두", "밀가루 피에 고기와 채소를 넣은 음식"),
        ("잡채", "당면과 채소를 볶은 요리"),
        ("김치", "배추를 절여 양념한 반찬"),
        ("된장찌개", "된장을 풀어 끓인 구수한 찌개"),
        ("순두부찌개", "몽글몽글 순두부가 들어간 찌개"),
        ("팥빙수", "얼음 위에 팥을 얹은 여름 간식"),
        ("호떡", "달콤한 설탕 소가 들어간 겨울 간식"),
        ("붕어빵", "물고기 모양 틀에 구운 겨울 간식"),
        ("갈비탕", "소갈비를 푹 끓인 국"),
        ("짜장면", "검은 춘장 소스에 비벼 먹는 면"),
        ("짬뽕", "얼큰한 해물 국물 면"),
        ("탕수육", "튀긴 고기에 새콤달콤한 소스를 부은 요리"),
        ("미역국", "생일에 먹는 미역이 들어간 국"),
        ("초콜릿", "카카오로 만든 달콤한 간식"),
        ("솜사탕", "설탕을 돌려 만든 구름 같은 사탕"),
        ("콜라", "톡 쏘는 탄산음료"),
        ("식혜", "단술이라고도 하는 달콤한 전통 음료"),
        ("수제비", "밀가루 반죽을 뜯어 넣은 국"),
        ("계란찜", "계란을 부풀려 쪄 낸 반찬"),
        ("부침개", "밀가루 반죽을 기름에 부친 전"),
        ("군밤", "가을·겨울에 먹는 구운 밤"),
        ("고구마", "달콤한 군고구마의 그 채소"),
    ],
    "동물": [
        ("호랑이", "산속의 줄무늬 맹수"),
        ("사자", "초원의 갈기가 있는 왕"),
        ("코끼리", "코가 긴 가장 큰 육지 동물"),
        ("기린", "목이 아주 긴 동물"),
        ("원숭이", "나무를 잘 타는 영장류"),
        ("토끼", "귀가 길고 당근을 좋아해요"),
        ("거북이", "등에 단단한 껍데기를 지고 천천히 걸어요"),
        ("펭귄", "얼음 나라에서 사는 새"),
        ("고릴라", "힘센 큰 유인원"),
        ("다람쥐", "도토리를 모으는 작은 동물"),
        ("고양이", "야옹하고 울는 반려동물"),
        ("강아지", "멍멍하고 짖는 반려동물"),
        ("판다", "대나무를 먹는 흑백 곰"),
        ("낙타", "사막에서 사는 혹 달린 동물"),
        ("얼룩말", "줄무늬가 있는 말"),
        ("캥거루", "배주머니에 새끼를 넣고 뛰어요"),
        ("악어", "강가에 사는 이빨 많은 파충류"),
        ("하마", "물속에 사는 뚱뚱한 동물"),
        ("여우", "영리하다고 소문난 동물"),
        ("늑대", "무리 지어 사는 야생 개과 동물"),
        ("사슴", "뿔이 멋진 초식 동물"),
        ("염소", "메에 하고 우는 동물"),
        ("돼지", "꿀꿀하고 우는 동물"),
        ("오리", "꽥꽥하고 우는 물새"),
        ("독수리", "하늘을 나는 큰 맹금류"),
        ("부엉이", "밤에 우는 둥근 눈의 새"),
        ("까치", "설날 아침에 울면 반가운 새"),
        ("까마귀", "검은 깃털의 새"),
        ("물고기", "물속에서 헤엄쳐요"),
        ("상어", "등지느러미가 뾰족한 바다 맹수"),
        ("고래", "바다에서 사는 큰 포유류"),
        ("문어", "다리가 여덟 개인 바다 동물"),
        ("오징어", "다리가 열 개인 연체동물"),
        ("조개", "껍데기 속에 사는 바다 생물"),
        ("개미", "줄지어 다니는 작은 곤충"),
        ("꿀벌", "꿀을 모으는 곤충"),
        ("나비", "꽃을 좋아하는 예쁜 곤충"),
        ("잠자리", "가을에 날아다니는 날씬한 곤충"),
        ("무당벌레", "빨간 날개에 검은 점이 있는 곤충"),
        ("공룡", "오래전에 멸종한 파충류"),
        ("카멜레온", "몸 색깔을 바꾸는 동물"),
        ("고슴도치", "등에 가시가 난 동물"),
        ("두더지", "땅을 파는 동물"),
        ("너구리", "얼굴에 검은 무늬가 있는 동물"),
        ("앵무새", "사람 말을 따라 하는 새"),
        ("올빼미", "눈이 큰 야행성 새"),
        ("비둘기", "하늘을 날아다니는 도시의 새"),
        ("개구리", "개굴개굴 우는 동물"),
        ("뱀", "다리가 없는 긴 동물"),
        ("두꺼비", "몸이 울퉁불퉁한 개구리 친척"),
    ],
    "영화·만화": [
        ("겨울왕국", "엘사와 안나가 나오는 애니메이션"),
        ("토이스토리", "장난감들이 살아 움직이는 애니메이션"),
        ("스파이더맨", "거미줄을 쏘며 도시를 지켜요"),
        ("해리포터", "마법 학교에 다니는 소년"),
        ("미녀와야수", "장미와 성이 나오는 동화 영화"),
        ("알라딘", "마법 램프와 양탄자 이야기"),
        ("인어공주", "바다 아래에 사는 공주"),
        ("라이온킹", "사자의 왕이 되는 이야기"),
        ("신데렐라", "유리 구두를 잃어버린 공주"),
        ("백설공주", "일곱 난쟁이와 함께 살아요"),
        ("피노키오", "거짓말하면 코가 길어지는 인형"),
        ("슈퍼맨", "하늘을 나는 망토 영웅"),
        ("배트맨", "박쥐 가면을 쓴 영웅"),
        ("아이언맨", "빨간 강철 갑옷을 입은 영웅"),
        ("스폰지밥", "바다 속 파인애플 집에 사는 노란 스펀지"),
        ("포켓몬", "몬스터볼에 들어가는 캐릭터들"),
        ("짱구", "떡잎마을의 다섯 살 장난꾸러기"),
        ("도라에몽", "주머니가 있는 파란 로봇 고양이"),
        ("원피스", "밀짚모자를 쓴 해적 루피의 모험"),
        ("명탐정코난", "안경 소년 탐정 이야기"),
        ("라푼젤", "긴 머리를 탑에서 내려뜨린 공주"),
        ("주토피아", "동물들이 사는 도시의 토끼 경찰"),
        ("인사이드아웃", "머릿속 감정들이 주인공인 애니메이션"),
        ("피카츄", "번개 능력을 가진 노란 쥐 포켓몬"),
        ("뽀로로", "눈 덮인 마을의 꼬마 펭귄"),
        ("프로도", "뽀로로의 검은 고양이 친구"),
        ("호그와트", "해리포터가 다니는 마법 학교"),
        ("반지의제왕", "마법 반지를 둘러싼 대모험"),
        ("타이타닉", "커다란 배가 빙산에 부딪힌 영화"),
        ("쥬라기공원", "공룡들을 되살린 테마파크"),
        ("스타워즈", "광선검과 우주 전쟁 이야기"),
        ("어벤져스", "여러 영웅이 모인 팀"),
        ("쿵푸팬더", "쿵푸를 배우는 판다"),
        ("드래곤볼", "구슬 일곱 개를 모으는 이야기"),
        ("슬램덩크", "농구부 청소년들의 이야기"),
        ("원더우먼", "밧줄을 무기로 쓰는 히어로"),
        ("슈렉", "초록색 귀가 달린 괴물"),
        ("니모를찾아서", "바다를 헤매는 아기 물고기"),
        ("엘사", "겨울왕국에서 얼음을 다루는 언니"),
        ("올라프", "겨울왕국의 눈사람 친구"),
    ],
    "생활": [
        ("냉장고", "음식을 차갑게 보관하는 가전"),
        ("세탁기", "빨래를 돌려 빨아 주는 가전"),
        ("에어컨", "여름에 시원한 바람을 내보내요"),
        ("텔레비전", "영상이 나오는 화면 기기"),
        ("청소기", "먼지를 빨아들이는 기계"),
        ("칫솔", "이를 닦는 도구"),
        ("치약", "칫솔에 짜서 쓰는 것"),
        ("수건", "물기를 닦는 천"),
        ("베개", "잘 때 머리를 괴는 것"),
        ("이불", "잘 때 몸을 덮는 것"),
        ("우산", "비를 막아 주는 도구"),
        ("시계", "시간을 알려 주는 것"),
        ("거울", "내 얼굴을 비춰 보는 것"),
        ("책상", "공부할 때 앉는 가구"),
        ("의자", "앉는 가구"),
        ("침대", "잘 때 눕는 가구"),
        ("소파", "거실에 놓인 푹신한 의자"),
        ("가위", "종이를 자르는 도구"),
        ("연필", "지우개로 지울 수 있는 필기도구"),
        ("지우개", "연필 자국을 지우는 것"),
        ("공책", "필기하는 종이 묶음"),
        ("가방", "물건을 넣어 들고 다니는 것"),
        ("신발", "발에 신는 것"),
        ("양말", "발에 신는 옷"),
        ("모자", "머리에 쓰는 것"),
        ("장갑", "손에 끼는 것"),
        ("안경", "눈이 잘 안 보일 때 쓰는 것"),
        ("지갑", "돈을 넣고 다니는 것"),
        ("열쇠", "문을 여는 도구"),
        ("전화기", "멀리 있는 사람과 얘기하는 기기"),
        ("컴퓨터", "일하고 검색하는 기계"),
        ("주전자", "물을 끓이는 그릇"),
        ("프라이팬", "달군 뒤 부쳐 먹는 납작한 그릇"),
        ("냄비", "국이나 찌개를 끓이는 그릇"),
        ("숟가락", "밥을 떠먹는 도구"),
        ("젓가락", "반찬을 집는 두 개의 막대"),
        ("접시", "음식을 담는 그릇"),
        ("빗자루", "바닥을 쓸는 도구"),
        ("다리미", "옷 주름을 펴는 가전"),
        ("우체국", "편지를 부치는 곳"),
        ("병원", "아플 때 가는 곳"),
        ("학교", "공부하러 가는 곳"),
        ("도서관", "책을 빌려 읽는 곳"),
        ("놀이터", "미끄럼틀이 있는 곳"),
        ("공원", "산책하고 쉬는 곳"),
        ("마트", "장을 보는 가게"),
        ("편의점", "밤에도 여는 작은 가게"),
        ("은행", "돈을 맡기는 곳"),
        ("소방서", "불을 끄러 가는 곳"),
        ("경찰서", "치안을 지키는 곳"),
        ("미용실", "머리를 자르는 곳"),
        ("부엌", "요리하는 집 안 공간"),
        ("현관", "집에 들어오는 첫 문"),
    ],
    "자동차·캠핑": [
        ("자동차", "도로를 달리는 탈것"),
        ("트럭", "짐을 실어 나르는 큰 차"),
        ("버스", "여러 사람이 함께 타는 차"),
        ("기차", "철길을 달리는 차"),
        ("비행기", "하늘을 나는 탈것"),
        ("자전거", "페달을 밟아 타는 두 바퀴"),
        ("오토바이", "시끄러운 두 바퀴 탈것"),
        ("택시", "돈을 내고 타는 승용차"),
        ("지하철", "땅 밑으로 달리는 기차"),
        ("캠핑카", "숙소가 달린 차"),
        ("텐트", "캠핑에서 치는 천막"),
        ("침낭", "캠핑에서 타는 따뜻한 잠자리"),
        ("모닥불", "장작을 태워 피우는 불"),
        ("바비큐", "숯불에 고기를 구워 먹는 것"),
        ("랜턴", "캠핑에서 쓰는 손전등"),
        ("버너", "휴대용 가스 불"),
        ("돗자리", "잔디에 펴는 자리"),
        ("아이스박스", "얼음과 음료를 담는 상자"),
        ("카라반", "차에 매달고 다니는 집"),
        ("루프탑", "차 위에 올리는 천막 텐트"),
        ("루프랙", "차 지붕에 짐을 얹는 틀"),
        ("오버랜딩", "차와 함께 자연에서 즐기는 캠핑"),
        ("캐노피", "햇볕을 막는 지붕 천막"),
        ("리프트", "차를 들어 올리는 장비"),
        ("타이어", "차 바퀴의 검은 고무"),
        ("핸들", "차를 조종하는 둥근 손잡이"),
        ("와이퍼", "비 올 때 유리창을 닦아요"),
        ("사이드미러", "옆을 보는 거울"),
        ("번호판", "차에 붙은 숫자판"),
        ("주유소", "차에 기름을 넣는 곳"),
        ("고속도로", "빨리 달리는 넓은 도로"),
        ("신호등", "빨강·노랑·초록 불"),
        ("횡단보도", "사람이 길을 건너는 줄무늬 길"),
        ("주차장", "차를 세워 두는 곳"),
        ("세차", "차를 씻는 일"),
        ("엔진", "차를 움직이는 심장"),
        ("배터리", "전기를 저장하는 장치"),
        ("등산", "산에 오르는 일"),
        ("계곡", "산 사이로 물이 흐르는 곳"),
        ("바다", "넓고 짠 물"),
        ("해수욕장", "바다에서 수영하는 곳"),
        ("물놀이", "물에서 노는 일"),
        ("낚시", "물고기를 잡는 놀이"),
        ("수영", "물속에서 헤엄치는 것"),
    ],
}

# 평평한 단어 목록 (단어, 분야, 힌트)
WORDS = []
for _cat in CATEGORIES:
    for _w, _h in _BANK[_cat]:
        WORDS.append({"word": _w, "category": _cat, "hint": _h})
WORD_INDEX = {w["word"]: w for w in WORDS}


def chosung_of(word: str) -> str:
    out = []
    for ch in word:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            out.append(CHOSUNG_LIST[(code - 0xAC00) // 588])
    return "".join(out)


def normalize_guess(text: str) -> str:
    if not text:
        return ""
    cleaned = "".join(ch for ch in str(text) if ch.isalnum())
    return cleaned.lower()


DEFAULT_ROUNDS = 8


class ChosungGame:
    game_id = "chosung"

    def __init__(self, players, options=None, rng=None, host_id=None, words=None, word_order=None):
        options = options or {}
        self.rng = rng or random.Random()
        self.players = [{"id": p["id"], "name": p["name"]} for p in players]
        self.ids = [p["id"] for p in self.players]
        self.names = {p["id"]: p["name"] for p in self.players}
        self.host_id = host_id or self.ids[0]
        try:
            self.total_rounds = max(1, min(30, int(options.get("rounds", DEFAULT_ROUNDS))))
        except (TypeError, ValueError):
            self.total_rounds = DEFAULT_ROUNDS
        try:
            self.auto_advance = float(options.get("auto_advance", 0) or 0)
        except (TypeError, ValueError):
            self.auto_advance = 0.0

        bank = list(words) if words is not None else list(WORDS)
        if word_order is not None:
            words_list = [WORD_INDEX[w] if isinstance(w, str) else w for w in word_order]
        else:
            words_list = list(bank)
            self.rng.shuffle(words_list)
        self._pool = list(words_list)
        self._pool_pos = 0

        self.scores = {pid: 0 for pid in self.ids}
        self.round_no = 0
        self.phase = "await_round"  # await_round | playing | solved | revealed | finished
        self.current = None  # {"word","category","hint","chosung","hint_revealed"}
        self.guesses = []  # 이번 문제 추측 기록 (최근 것만)
        self.solved = None  # {"by": pid, "name": ..., "at": ts}
        self.solved_at = None
        self.started_at = None
        self.finished = False
        self.winners = []
        self.seq = 0
        self.log = []
        self._log(f"초성퀴즈 준비 완료! {self.total_rounds}문제 · 호스트가 '문제 내기'를 누르면 시작해요.")

    # ------------------------------------------------------------------ utils
    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    def _is_player(self, pid):
        return pid in self.scores

    def _next_word(self):
        if self._pool_pos >= len(self._pool):
            # 은행을 다 쓴 경우 다시 섞어 처음부터 (직전 문제만 피한다)
            last = self.current["word"] if self.current else None
            self._pool = list(WORDS)
            self.rng.shuffle(self._pool)
            if last and len(self._pool) > 1 and self._pool[0]["word"] == last:
                self._pool[0], self._pool[-1] = self._pool[-1], self._pool[0]
            self._pool_pos = 0
        w = self._pool[self._pool_pos]
        self._pool_pos += 1
        return w

    # ------------------------------------------------------------------ rounds
    def _begin_round(self):
        w = self._next_word()
        self.round_no += 1
        self.current = {
            "word": w["word"],
            "category": w["category"],
            "hint": w["hint"],
            "chosung": chosung_of(w["word"]),
            "hint_revealed": False,
        }
        self.guesses = []
        self.solved = None
        self.solved_at = None
        self.started_at = time.time()
        self.phase = "playing"
        self._log(f"제 {self.round_no}문제 · [{w['category']}] {self.current['chosung']}")

    def _finish(self):
        self.phase = "finished"
        self.finished = True
        best = max(self.scores.values()) if self.scores else 0
        self.winners = [pid for pid, s in self.scores.items() if s == best]
        names = ", ".join(self.names[p] for p in self.winners)
        self._log(f"🏆 초성퀴즈 끝! 우승: {names} ({best}점)")

    def maybe_auto_advance(self, now=None):
        """auto_advance(초)가 설정돼 있으면 정답 공개 뒤 자동으로 다음 문제로 넘어간다."""
        if self.phase != "solved" or not self.solved_at or self.auto_advance <= 0:
            return False
        now = time.time() if now is None else now
        if now - self.solved_at < self.auto_advance:
            return False
        self._advance(host_pid=None, auto=True)
        return True

    tick = maybe_auto_advance

    def _advance(self, host_pid=None, auto=False):
        if self.phase in ("await_round",) or self.phase in ("solved", "revealed"):
            if self.round_no >= self.total_rounds and self.phase != "await_round":
                self._finish()
                return True, None
            self._begin_round()
            return True, None
        if self.phase == "finished":
            return False, "게임이 끝났어요."
        return False, "아직 문제를 푸는 중이에요."

    # ------------------------------------------------------------------ actions
    def submit_guess(self, pid, text):
        if not self._is_player(pid):
            return False, "이 방의 참가자가 아니에요."
        if self.phase != "playing":
            return False, "지금은 정답을 낼 수 없어요."
        guess = str(text or "").strip()
        if not guess:
            return False, "단어를 입력해 주세요."
        if len(guess) > 30:
            guess = guess[:30]
        word = self.current["word"]
        ok = normalize_guess(guess) == normalize_guess(word)
        name = self.names[pid]
        self.guesses.append({"pid": pid, "name": name, "text": guess, "correct": ok, "seq": self._next_seq()})
        if len(self.guesses) > 40:
            self.guesses = self.guesses[-40:]
        if ok:
            self.scores[pid] = self.scores.get(pid, 0) + 1
            self.solved = {"by": pid, "name": name, "at": time.time()}
            self.solved_at = time.time()
            self.phase = "solved"
            self._log(f"정답! {name} +1 — [{word}]")
        return True, None

    def hint(self, pid):
        if pid != self.host_id:
            return False, "힌트는 방장만 열 수 있어요."
        if self.phase != "playing":
            return False, "지금은 힌트를 열 수 없어요."
        if self.current["hint_revealed"]:
            return True, None  # 이미 열려 있음
        self.current["hint_revealed"] = True
        self._log(f"힌트 공개: {self.current['hint']} ({len(self.current['word'])}글자)")
        return True, None

    def skip(self, pid):
        if pid != self.host_id:
            return False, "건너뛰기는 방장만 할 수 있어요."
        if self.phase != "playing":
            return False, "지금은 건너뛸 수 없어요."
        word = self.current["word"]
        self.current["hint_revealed"] = True
        self.phase = "revealed"
        self.solved_at = time.time()
        self._log(f"건너뛰기 — 정답은 [{word}]")
        return True, None

    def next_round(self, pid):
        if pid != self.host_id and pid not in self.scores:
            return False, "참가자가 아니에요."
        if self.phase == "playing":
            return False, "아직 문제를 푸는 중이에요."
        if self.phase == "finished":
            return False, "게임이 끝났어요. 다시 하기는 방장이 눌러 주세요."
        if self.phase in ("solved", "revealed") and self.round_no >= self.total_rounds:
            self._finish()
            return True, None
        return self._advance(host_pid=pid)

    def reveal(self, pid):
        """정답 공개(같은 문제를 포기)."""
        return self.skip(pid)

    def apply(self, pid, action, data=None):
        data = data or {}
        if action == "submit_guess":
            return self.submit_guess(pid, data.get("text"))
        if action == "guess":
            return self.submit_guess(pid, data.get("text"))
        if action == "hint":
            return self.hint(pid)
        if action == "skip":
            return self.skip(pid)
        if action == "next_round":
            return self.next_round(pid)
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        cur = self.current
        show_answer = self.phase in ("solved", "revealed", "finished")
        reveal_hint = bool(cur and cur["hint_revealed"])
        players_view = []
        for p in self.players:
            players_view.append({
                "id": p["id"],
                "name": p["name"],
                "score": self.scores.get(p["id"], 0),
                "is_you": p["id"] == pid,
                "is_host": p["id"] == self.host_id,
            })
        is_host = pid == self.host_id
        can_next = (self.phase in ("solved", "revealed")) or (self.phase == "await_round" and is_host)
        view = {
            "game": "chosung",
            "phase": self.phase,
            "finished": self.finished,
            "round": self.round_no,
            "total_rounds": self.total_rounds,
            "is_host": is_host,
            "auto_advance": self.auto_advance,
            "players": players_view,
            "chosung": cur["chosung"] if cur else None,
            "category": cur["category"] if cur else None,
            "hint": (cur["hint"] if (cur and (reveal_hint or show_answer)) else None),
            "hint_revealed": reveal_hint,
            "hint_available": bool(cur) and not reveal_hint and self.phase == "playing",
            "length": len(cur["word"]) if (cur and (reveal_hint or show_answer)) else None,
            "answer": cur["word"] if (cur and show_answer) else None,
            "solved": ({"by": self.solved["by"], "name": self.solved["name"], "is_you": self.solved["by"] == pid}
                       if self.solved else None),
            "guesses": [{"name": g["name"], "text": g["text"], "correct": g["correct"], "seq": g["seq"],
                         "is_you": g["pid"] == pid} for g in self.guesses[-12:]],
            "can_next": can_next and (is_host or self.phase in ("solved", "revealed")),
            "winners": self.winners,
            "winner_names": [self.names[p] for p in self.winners],
            "you": {"id": pid, "name": self.names.get(pid, "")},
            "log": self.log[-20:],
            "seq": self.seq,
        }
        return view
