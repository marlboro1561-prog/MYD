"""끝말잇기 게임 엔진 (서버 권위, 2~8명 턴제).

* 앞사람이 말한 단어의 마지막 글자로 시작하는 한국어 단어(2글자 이상)를 이어 간다.
* 두음법칙 허용: 녀→여, 뇨→요, 류→유, 리→이, 려→여, 락→낙, 로→노, 라→나, 력→역,
  립→입, 량→양, 련→연, 렬→열, 령→영, 록→녹, 론→논 … (앞 글자·뒷 글자 모두 두음형으로 비교)
* 같은 단어 중복 금지, 한글 음절이 아닌 글자/2글자 미만 거부.
* 제한 시간(15/20/30초) 안에 말하지 못하면 하트 1개 감소. 하트가 0이 되면 탈락.
  마지막까지 남은 사람이 승리.
* 내장 단어 은행(약 470개 명사)으로 시작 단어를 고르고, 현재 차례 사람에게 힌트를 3개까지 준다.
"""
from __future__ import annotations

import random
import time

# ---- 한글 음절 분해·두음법칙 --------------------------------------------------------
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_IOTIZED = {2, 3, 6, 7, 12, 17, 20}          # ㅑ ㅒ ㅕ ㅖ ㅛ ㅠ ㅣ
_RA_TO_NA = {0, 1, 8, 11, 13, 18}            # ㅏ ㅐ ㅗ ㅚ ㅜ ㅡ


def decompose(ch):
    code = ord(ch) - 0xAC00
    if code < 0 or code >= 11172:
        return None
    return code // 588, (code % 588) // 28, code % 28


def compose(cho, jung, jong):
    return chr(0xAC00 + cho * 588 + jung * 28 + jong)


def dueum(ch):
    """두음법칙을 적용한 대표 음절. 예) 녀→여, 력→역, 립→입, 락→낙, 로→노, 라→나, 리→이."""
    d = decompose(ch)
    if d is None:
        return ch
    cho, jung, jong = d
    if cho == 5:                              # ㄹ
        if jung in _IOTIZED:                  # 려→여, 류→유, 리→이, 랴→야
            return compose(11, jung, jong)    # ㅇ
        if jung in _RA_TO_NA:                 # 락→낙, 래→내, 로→노, 뢰→뇌, 루→누, 르→느
            return compose(2, jung, jong)     # ㄴ
    if cho == 2 and jung in _IOTIZED:         # 녀→여, 뇨→요, 뉴→유, 니→이
        return compose(11, jung, jong)
    return ch


def chain_ok(prev_syllable, first_syllable):
    """앞 단어의 끝 글자와 다음 단어의 첫 글자가 끝말잇기로 이어지는가(두음법칙 포함)."""
    if not prev_syllable or not first_syllable:
        return False
    return prev_syllable == first_syllable or dueum(prev_syllable) == dueum(first_syllable)


def is_hangul_syllable(ch):
    return "가" <= ch <= "힣"


# ---- 내장 단어 은행 (명사 중심) ------------------------------------------------------
_BANK = {
    "가": ["가방", "가을", "가족", "가위", "가게", "가수", "가구", "가면", "가로등", "가슴", "가스레인지", "가발"],
    "과": ["과자", "과일", "과제", "과목", "과학"],
    "교": ["교실", "교과서", "교회", "교통", "교복", "교대"],
    "구": ["구름", "구두", "구멍", "구슬", "구급차", "구이", "구도"],
    "글": ["글씨", "글자", "글짓기"],
    "기": ["기차", "기린", "기계", "기타", "기분", "기침", "기와", "기름", "기상", "기억"],
    "개": ["개미", "개구리", "개나리", "개울", "개인"],
    "거": ["거울", "거실", "거북이", "거품", "거리", "거지"],
    "게": ["게임", "게살", "게으름"],
    "갑": ["갑옷", "갑판"],
    "감": ["감자", "감귤", "감사", "감기", "감자탕"],
    "갈": ["갈비", "갈대", "갈증"],
    "골": ["골프", "골목", "골키퍼", "골짜기"],
    "공": ["공책", "공원", "공항", "공룡", "공주", "공기"],
    "나": ["나무", "나비", "나라", "나이", "나침반", "나뭇잎", "나팔", "나방", "나물"],
    "너": ["너구리"],
    "노": ["노트북", "노래", "노을", "노인", "노동", "노란색"],
    "누": ["누나", "누룽지", "누에"],
    "니": ["니트"],
    "다": ["다리", "다람쥐", "다이아몬드", "다리미"],
    "도": ["도시", "도로", "도마", "도토리", "도서관", "도끼", "도넛", "도움", "도장", "도화지"],
    "두": ["두부", "두꺼비", "두루마리", "두통"],
    "드": ["드라마", "드럼", "드라이기", "드레스"],
    "디": ["디저트", "디자인", "디딤돌"],
    "라": ["라면", "라디오", "라켓", "라벤더", "라이언"],
    "리": ["리본", "리모컨", "리듬", "리어카", "리필"],
    "레": ["레고", "레몬", "레시피"],
    "로": ["로봇", "로켓", "로프", "로비"],
    "루": ["루비", "루돌프", "루프탑"],
    "마": ["마음", "마차", "마늘", "마법", "마트", "마이크", "마스크", "마라탕", "마을"],
    "망": ["망원경", "망치", "망고"],
    "모": ["모자", "모래", "모기", "모터", "모래시계", "모험"],
    "무": ["무지개", "무릎", "무궁화", "무인도"],
    "미": ["미역", "미소", "미국", "미로", "미술", "미용실"],
    "민": ["민들레", "민속촌"],
    "바": ["바다", "바람", "바나나", "바늘", "바구니", "바퀴", "바이올린", "바베큐"],
    "방": ["방학", "방울", "방패", "방앗간", "방송"],
    "박": ["박수", "박물관", "박쥐", "박하"],
    "발": ["발가락", "발바닥", "발표", "발자국", "발레"],
    "밥": ["밥그릇", "밥솥", "밥상"],
    "배": ["배추", "배구", "배꼽", "배낭", "배터리", "배달"],
    "버": ["버스", "버섯", "버터", "버튼"],
    "번": ["번개", "번호"],
    "베": ["베개", "베이컨", "베이지"],
    "벽": ["벽돌", "벽화"],
    "보": ["보트", "보름달", "보물", "보리", "보온병", "보도"],
    "복": ["복숭아", "복도", "복권", "복날"],
    "부": ["부엌", "부채", "부자", "부메랑", "부품", "부산", "부침개"],
    "분": ["분수", "분필", "분식", "분홍색"],
    "불": ["불고기", "불꽃", "불펜", "불빛", "불도저"],
    "비": ["비행기", "비누", "비둘기", "비밀", "비디오", "비키니", "비빔밥", "비옷"],
    "빵": ["빵집", "빵가루", "빵틀"],
    "사": ["사과", "사자", "사다리", "사탕", "사진", "사람", "사계절", "사막"],
    "산": ["산책", "산불", "산호", "산삼"],
    "삼": ["삼각형", "삼겹살"],
    "서": ["서랍", "서리", "서점", "서쪽", "서핑"],
    "선": ["선풍기", "선인장", "선물", "선수", "선글라스", "선로"],
    "설": ["설거지", "설탕", "설날", "설명서", "설악산"],
    "세": ["세탁기", "세수", "세상", "세일", "세모"],
    "소": ["소금", "소파", "소방차", "소리", "소시지", "소풍", "소주"],
    "손": ["손가락", "손수건", "손전등", "손목", "손톱"],
    "수": ["수박", "수도", "수첩", "수영", "수프", "수염", "수탉", "수돗물", "수건"],
    "숟": ["숟가락"],
    "스": ["스마트폰", "스케이트", "스프", "스트레칭", "스티커", "스타킹"],
    "시": ["시계", "시장", "시골", "시소", "시리얼", "시험", "시합", "시내버스", "시금치"],
    "식": ["식탁", "식당", "식물", "식빵", "식기"],
    "신": ["신발", "신문", "신호등", "신기루", "신용카드"],
    "실": ["실내화", "실수", "실험", "실리콘", "실밥"],
    "아": ["아침", "아기", "아빠", "아이", "아파트", "아구찜", "아웃도어", "아나운서", "아몬드"],
    "안": ["안경", "안개", "안전벨트", "안내소", "안마"],
    "약": ["약국", "약사", "약속", "약봉지"],
    "양": ["양말", "양파", "양초", "양동이", "양궁"],
    "어": ["어머니", "어깨", "어항", "어부", "어른", "어린이", "어둠"],
    "여": ["여우", "여행", "여름", "여권", "여관", "여자", "여행가방"],
    "오": ["오리", "오목", "오이", "오렌지", "오후", "오징어", "오토바이", "오케스트라"],
    "옥": ["옥수수", "옥상", "옥탑방"],
    "온": ["온도계", "온천", "온실"],
    "요": ["요리", "요가", "요정", "요요", "요구르트"],
    "우": ["우산", "우유", "우주", "우체국", "우물", "우동", "우회전", "우비"],
    "운": ["운동화", "운동장", "운전", "운석"],
    "원": ["원숭이", "원피스", "원탁", "원두"],
    "월": ["월요일", "월세", "월급"],
    "위": ["위성", "위생", "위험", "위장", "위층"],
    "유": ["유리", "유자", "유치원", "유행", "유도", "유리병"],
    "육": ["육교", "육개장", "육지"],
    "을": ["을지로", "을숙도"],
    "음": ["음식", "음악", "음료", "음력"],
    "이": ["이불", "이발", "이슬", "이모", "이빨", "이어폰", "이삭", "이름", "이발소"],
    "인": ["인어", "인형", "인절미", "인터넷", "인주", "인삼"],
    "일": ["일기", "일기예보", "일자리", "일요일", "일기장"],
    "자": ["자동차", "자전거", "자리", "자물쇠", "잠자리", "자판기", "자석"],
    "장": ["장갑", "장미", "장난감", "장터", "장식", "장기", "장독대"],
    "재": ["재활용", "재채기"],
    "전": ["전화", "전기", "전단지", "전자레인지", "전갈", "전구", "전망대", "전복"],
    "정": ["정원", "정수기", "정글", "정지", "정보", "정육점"],
    "조": ["조개", "조상", "조명", "조각", "조리개", "조끼", "조약돌"],
    "종": ["종이", "종소리", "종이컵"],
    "주": ["주스", "주머니", "주사위", "주전자", "주방", "주차장", "주말", "주유소", "주먹밥"],
    "줄": ["줄넘기", "줄기", "줄자"],
    "지": ["지갑", "지구", "지도", "지하철", "지우개", "지붕", "지진", "지게차"],
    "진": ["진주", "진달래", "진공청소기", "진돗개"],
    "차": ["차표", "차고", "차선", "차량", "차돌박이", "차도"],
    "참": ["참외", "참치", "참나무", "참새"],
    "책": ["책상", "책가방", "책장", "책갈피"],
    "천": ["천장", "천둥", "천사"],
    "철": ["철길", "철봉", "철도"],
    "초": ["초콜릿", "초등학교", "초록", "초밥", "초인종", "초가집", "초코"],
    "치": ["치즈", "치킨", "치약", "치마", "치과"],
    "카": ["카메라", "카트", "카펫", "카레", "카카오", "카누", "카네이션"],
    "커": ["커피", "커튼", "컴퓨터", "컵라면", "컬러", "커피숍"],
    "코": ["코끼리", "코트", "코미디", "코인", "코알라", "코스터", "코스모스"],
    "쿠": ["쿠키", "쿠션", "쿠폰"],
    "크": ["크레용", "크리스마스", "크림", "크루즈", "크래커"],
    "키": ["키보드", "키위", "키링", "키친타월", "키다리"],
    "타": ["타조", "타워", "타자", "타일", "타올", "타르트"],
    "태": ["태양", "태풍", "태국", "택시", "태권도", "태그"],
    "터": ["터널", "터미널", "터치"],
    "토": ["토끼", "토마토", "토요일", "토스트", "토지", "토양"],
    "투": ["투구", "투명", "투표", "투어"],
    "트": ["트럭", "트리", "트램폴린", "트레이닝", "트로피"],
    "티": ["티켓", "티셔츠", "티스푼"],
    "파": ["파도", "파리", "파스타", "파티", "파인애플", "파자마", "파뿌리", "파일"],
    "팬": ["팬케이크", "팬클럽", "팬더"],
    "포": ["포도", "포크", "포장", "포스터", "포장지"],
    "표": ["표범", "표정", "표지판"],
    "푸": ["푸딩", "푸른색", "푸드코트", "푸들"],
    "프": ["프리즘", "프린터", "프라이팬", "프랑스", "프레임", "프린트"],
    "피": ["피자", "피아노", "피구", "피망", "피켓", "피부", "피클"],
    "하": ["하늘", "하마", "하루", "하트", "학교", "하모니카", "하얀색", "하수구", "하늘색"],
    "한": ["한글", "한라산", "한옥", "한복", "한우", "한숨", "한국"],
    "항": ["항구", "항공기", "항아리"],
    "해": ["해바라기", "해변", "해물", "해외", "해시계", "해파리", "해돋이"],
    "햄": ["햄스터", "햄버거"],
    "호": ["호랑이", "호수", "호텔", "호두", "호박", "호주머니", "호떡"],
    "홍": ["홍차", "홍시", "홍합"],
    "화": ["화장실", "화산", "화분", "화요일", "화가", "화면", "화장지"],
    "회": ["회전", "회의", "회사"],
    "후": ["후추", "후라이팬", "후크", "후식"],
    "흰": ["흰색"],
    "물": ["물고기", "물병", "물감", "물티슈", "물개", "물리", "물놀이"],
    "색": ["색연필", "색종이", "색깔"],
    "상": ["상자", "상어", "상추", "상점", "상처", "상장"],
    "국": ["국수", "국밥", "국어", "국기", "국물", "국화"],
    "계": ["계단", "계란", "계곡", "계절", "계기"],
    "탕": ["탕수육"],
    "목": ["목걸이", "목욕", "목요일", "목마", "목소리"],
    "면": ["면도기", "면접", "면역", "면장갑"],
    "대": ["대나무", "대문", "대답", "대학교", "대장", "대파", "대추"],
    "폰": ["폰케이스", "폰트"],
    "임": ["임금", "임야"],
    "울": ["울타리", "울음", "울보"],
    "용": ["용돈", "용기", "용산", "용의자", "용수철"],
    "등": ["등대", "등굣길", "등산", "등불", "등뼈"],
    "돌": ["돌멩이", "돌고래"],
    "내": ["내복", "내일", "내과"],
    "낙": ["낙서", "낙엽", "낙타"],
    "끼": ["끼니"],
    "관": ["관람차", "관문"],
    "고": ["고구마", "고기", "고양이", "고무", "고추", "고향", "고개"],
    "형": ["형광펜"],
    "행": ["행복", "행사", "행성", "행운"],
    "합": ["합창", "합계", "합격"],
    "필": ["필통", "필름", "필기구"],
    "풍": ["풍선", "풍차", "풍선껌"],
    "품": ["품질"],
    "판": ["판다", "판자", "판화"],
    "통": ["통나무", "통장", "통닭", "통조림"],
    "탁": ["탁구", "탁자"],
    "컨": ["컨테이너", "컨트롤", "컨디션"],
    "침": ["침대", "침실", "침구"],
    "추": ["추억", "추석", "추리닝"],
    "집": ["집게", "집안", "집주소", "집사"],
    "즈": ["즈음"],
    "쥐": ["쥐약", "쥐포"],
    "점": ["점심", "점수", "점원"],
    "외": ["외투", "외국", "외출"],
    "옷": ["옷걸이", "옷장"],
    "역": ["역사", "역무원"],
    "슬": ["슬리퍼", "슬라이드"],
    "석": ["석탄", "석류", "석고"],
    "살": ["살구", "살림"],
    "병": ["병원", "병아리", "병풍", "병뚜껑"],
    "명": ["명찰", "명란", "명절", "명단"],
    "동": ["동물", "동생", "동네", "동화", "동전"],
    "달": ["달력", "달걀", "달팽이"],
    "남": ["남자", "남산", "남매", "남극"],
    "날": ["날개", "날씨", "날짜"],
    "권": ["권투", "권총", "권리"],
    "잉": ["잉어", "잉크"],
    "더": ["더위", "더미"],
    "널": ["널빤지"],
    "낭": ["낭떠러지"],
    "문": ["문어", "문장", "문지방", "문구"],
    "성": ["성냥", "성곽", "성당"],
    "생": ["생일", "생선", "생수", "생강"],
    "금": ["금붕어", "금고", "금요일", "금메달"],
    "경": ["경찰", "경기장", "경치", "경적"],
    "단": ["단풍", "단추", "단감", "단지"],
    "절": ["절구", "절벽"],
    "펜": ["펜슬", "펜팔"],
    "퍼": ["퍼즐", "퍼레이드"],
    "억": ["억새"],
    "씨": ["씨앗", "씨름"],
    "난": ["난로", "난방", "난초"],
}

WORDS = sorted({w for ws in _BANK.values() for w in ws})
WORD_SET = set(WORDS)

# 시작 단어: 마지막 글자로 이어 말할 단어가 은행에 넉넉히 있는 단어들
STARTERS = [
    "사과", "바다", "고양이", "학교", "자동차", "김치", "호랑이", "우주", "오리", "나무",
    "가방", "도토리", "수박", "비행기", "라면", "바나나", "딸기", "장미", "피자", "토마토",
    "컴퓨터", "아이", "우산", "포도", "도시", "하마", "모자", "기차",
]


class WordchainGame:
    game_id = "wordchain"
    tick_interval = 0.5   # SSE 스트림이 이 간격으로 깨어나 시간 초과(tick)를 검사한다

    def __init__(self, players, options=None, host_id=None, rng=None):
        options = options or {}
        self.host_id = host_id
        try:
            self.time_limit = int(options.get("time_limit", 20) or 20)
        except (TypeError, ValueError):
            self.time_limit = 20
        self.time_limit = max(5, min(120, self.time_limit))
        try:
            self.lives = int(options.get("lives", 3) or 3)
        except (TypeError, ValueError):
            self.lives = 3
        self.lives = max(1, min(5, self.lives))
        self.rng = rng or random.Random()
        src = [{"id": p["id"], "name": p["name"]} for p in players]
        if len(src) < 2:
            raise ValueError("끝말잇기는 2명 이상이 필요해요.")
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        self.hearts = {p["id"]: self.lives for p in src}
        self.turn = 0
        self.chain = []                     # [{"word","pid","name","seq"}]
        self.used = set()
        self.starter = self.rng.choice(STARTERS)
        self.used.add(self.starter)
        self.turn_started_at = time.time()
        self.hints = []
        self.finished = False
        self.winner = None
        self.draw = False
        self.seq = 0
        self.log = []
        self._log("끝말잇기 시작! 시작 단어: 「%s」" % self.starter)
        self._log("%s 차례 — 「%s」로 시작하는 단어를 말해요!" % (self.names[self.turn_pid], self.required_display()))

    # ------------------------------------------------------------------ helpers
    @property
    def turn_pid(self):
        return self.player_ids[self.turn]

    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 80:
            self.log = self.log[-80:]

    def alive_ids(self):
        return [pid for pid in self.player_ids if self.hearts.get(pid, 0) > 0]

    def last_word(self):
        return self.chain[-1]["word"] if self.chain else self.starter

    def required_raw(self):
        w = self.last_word()
        return w[-1] if w else ""

    def required(self):
        return dueum(self.required_raw())

    def required_display(self):
        raw = self.required_raw()
        d = dueum(raw)
        return raw if d == raw else "%s (%s도 OK)" % (raw, d)

    def _hint_candidates(self):
        req = self.required()
        out = []
        for w in WORDS:
            if w in self.used:
                continue
            if dueum(w[0]) == req:
                out.append(w)
        return out

    def time_left(self, now=None):
        now = time.time() if now is None else now
        return max(0.0, self.time_limit - (now - self.turn_started_at))

    # ------------------------------------------------------------------ turn flow
    def _advance_turn(self, now=None):
        """다음 살아 있는 사람으로 차례를 넘긴다. 남은 사람이 1명이면 끝."""
        now = time.time() if now is None else now
        alive = self.alive_ids()
        if len(alive) <= 1:
            self.finished = True
            if len(alive) == 1:
                self.winner = alive[0]
                self._log("🏆 끝말잇기 끝! 우승: %s" % self.names[self.winner])
            else:
                self.draw = True
                self.winner = None
                self._log("모두 탈락 — 무승부!")
            self.hints = []
            return
        n = len(self.player_ids)
        for step in range(1, n + 1):
            idx = (self.turn + step) % n
            pid = self.player_ids[idx]
            if self.hearts.get(pid, 0) > 0:
                self.turn = idx
                break
        self.turn_started_at = now
        self.hints = []
        if not self.finished:
            self._log("%s 차례 — 「%s」" % (self.names[self.turn_pid], self.required_display()))

    def tick(self, now=None):
        """제한 시간이 지나면 하트 1개 감소 후 다음 차례로. 바뀌면 True."""
        if self.finished:
            return False
        now = time.time() if now is None else now
        if now - self.turn_started_at < self.time_limit:
            return False
        cur = self.turn_pid
        self.hearts[cur] = max(0, self.hearts.get(cur, 0) - 1)
        name = self.names[cur]
        if self.hearts[cur] <= 0:
            self._log("⏰ 시간 초과! 💔 %s 탈락!" % name)
        else:
            self._log("⏰ 시간 초과! %s 하트 -1 (남은 하트 %d)" % (name, self.hearts[cur]))
        self._advance_turn(now=now)
        return True

    # ------------------------------------------------------------------ actions
    def submit(self, pid, word):
        if self.finished:
            return False, "게임이 끝났어요."
        if pid not in self.hearts:
            return False, "이 방의 참가자가 아니에요."
        if self.hearts.get(pid, 0) <= 0:
            return False, "이미 탈락했어요."
        # 시간이 이미 지났으면 먼저 시간 초과 처리
        if self.tick():
            if pid != self.turn_pid or self.finished:
                return False, "시간 초과로 차례가 넘어갔어요."
        if pid != self.turn_pid:
            return False, "내 차례가 아니에요."
        raw = str(word or "").strip()
        if not raw:
            return False, "단어를 입력해 주세요."
        if len(raw) > 20:
            return False, "20글자 이하로 말해 주세요."
        if not all(is_hangul_syllable(ch) for ch in raw):
            return False, "한글 단어만 말할 수 있어요."
        if len(raw) < 2:
            return False, "두 글자 이상 단어를 말해 주세요."
        req = self.required()
        if dueum(raw[0]) != req:
            return False, "「%s」로 시작하는 단어를 말해 주세요." % self.required_display()
        if raw in self.used:
            return False, "이미 나온 단어예요!"

        self.chain.append({"word": raw, "pid": pid, "name": self.names[pid], "seq": self._next_seq()})
        if len(self.chain) > 40:
            self.chain = self.chain[-40:]
        self.used.add(raw)
        self._log("%s: 「%s」" % (self.names[pid], raw))
        self._advance_turn()
        return True, None

    def hint(self, pid):
        if self.finished:
            return False, "게임이 끝났어요."
        if pid != self.turn_pid:
            return False, "내 차례에만 힌트를 볼 수 있어요."
        if not self.hints:
            cands = self._hint_candidates()
            if not cands:
                self.hints = []
                return False, "아는 단어로 도전해 보세요! (은행에 힌트가 없어요)"
            take = min(3, len(cands))
            self.hints = self.rng.sample(cands, take)
            self._log("💡 %s 힌트 %d개를 봤어요" % (self.names[pid], take))
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action in ("submit", "word", "submit_word"):
            return self.submit(pid, data.get("word", data.get("text")))
        if action == "hint":
            return self.hint(pid)
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        now = time.time()
        cur = self.turn_pid
        alive = self.alive_ids()
        players_view = []
        for p in self.players:
            players_view.append({
                "id": p["id"], "name": p["name"],
                "is_you": p["id"] == pid,
                "hearts": self.hearts.get(p["id"], 0),
                "lives": self.lives,
                "alive": self.hearts.get(p["id"], 0) > 0,
                "is_turn": (not self.finished) and p["id"] == cur,
            })
        is_cur = (not self.finished) and pid == cur
        return {
            "game": "wordchain",
            "finished": self.finished,
            "winner": self.winner,
            "winner_name": self.names.get(self.winner) if self.winner else None,
            "draw": self.draw,
            "players": players_view,
            "turn": {
                "pid": cur, "name": self.names[cur], "is_you": is_cur,
                "time_limit": self.time_limit,
                "time_left": round(self.time_left(now), 1),
            },
            "chain": [{"word": c["word"], "name": c["name"], "pid": c["pid"],
                       "is_you": c["pid"] == pid, "seq": c["seq"]} for c in self.chain[-14:]],
            "starter": self.starter,
            "last_word": self.last_word(),
            "required": self.required(),
            "required_raw": self.required_raw(),
            "required_display": self.required_display(),
            "hints": list(self.hints) if (is_cur and self.hints) else [],
            "can_hint": bool(is_cur),
            "can_submit": bool(is_cur),
            "used_count": len(self.used),
            "lives": self.lives,
            "options": {"time_limit": self.time_limit, "lives": self.lives},
            "log": self.log[-25:],
            "seq": self.seq,
        }
