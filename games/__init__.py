"""게임 레지스트리.

새 게임은 `games/<id>.py` 파일 하나에 엔진 클래스를 만들고(아래 엔진 계약 참고)
이 파일의 GAMES 사전에 항목 하나만 추가하면 로비·방·실시간 동기화·재접속이 자동으로 붙는다.

엔진 계약
---------
* __init__(players, options=None, host_id=None, ...) — players: [{"id","name"}, ...] (입장 순)
* apply(pid, action, data) -> (ok: bool, error: str|None)
* serialize_for(pid) -> dict     # 그 플레이어가 봐도 되는 것만! (패 숨김 등)
* 선택: tick(now=None) -> bool   # 시간 기반 자동 진행이 있으면 (바뀌면 True)
* 속성: finished: bool, game_id: str
"""
from .yut import YutGame
from .chosung import ChosungGame
from .matgo import MatgoGame
from .gostop import GostopGame
from .omok import OmokGame
from .alkkagi import AlkkagiGame
from .chess import ChessGame
from .wordchain import WordchainGame
from .ladder import LadderGame
from .bingo import BingoGame

GAMES = {
    "yut": {
        "id": "yut",
        "name": "윷놀이",
        "emoji": "🎲",
        "min_players": 2,
        "max_players": 4,
        "description": "29칸 정통 판 · 지름길·잡기·업기·뒷도 · 팀전 OK",
        "long_description": "윷·모가 나오면 한 번 더! 모서리 5·10에 멈추면 지름길, 중앙에서 꺾으면 최단 11칸. "
                            "상대 말을 잡으면 한 번 더 던지고, 같은 칸 내 말은 업어서 함께 가요.",
        "ready": True,
        "engine_cls": YutGame,
        "default_options": {"team": False, "mal_count": 4, "backdo": True},
        "options": [
            {"key": "team", "label": "편 구성", "type": "choice", "default": False, "choices": [
                {"value": False, "label": "개인전"},
                {"value": True, "label": "청팀 vs 홍팀"},
            ]},
            {"key": "mal_count", "label": "말 수", "type": "choice", "default": 4, "choices": [
                {"value": 4, "label": "4마리"},
                {"value": 3, "label": "3마리"},
            ]},
            {"key": "backdo", "label": "빽도", "type": "choice", "default": True, "choices": [
                {"value": True, "label": "사용"},
                {"value": False, "label": "안 씀"},
            ]},
        ],
    },
    "chosung": {
        "id": "chosung",
        "name": "초성퀴즈",
        "emoji": "🔤",
        "min_players": 2,
        "max_players": 8,
        "description": "음식·동물·영화·생활·자동차 170단어 · 먼저 정답을 치면 +1점",
        "long_description": "초성만 보고 단어를 맞혀요. 방장이 힌트를 열 수 있고, "
                            "정답을 가장 먼저 맞힌 사람이 1점을 가져가요. 아이들과 하기 좋아요!",
        "ready": True,
        "engine_cls": ChosungGame,
        "default_options": {"rounds": 8},
        "options": [
            {"key": "rounds", "label": "문제 수", "type": "choice", "default": 8, "choices": [
                {"value": 5, "label": "5문제"},
                {"value": 8, "label": "8문제"},
                {"value": 12, "label": "12문제"},
                {"value": 20, "label": "20문제"},
            ]},
        ],
    },
    "matgo": {
        "id": "matgo",
        "name": "맞고",
        "emoji": "🃏",
        "min_players": 2,
        "max_players": 2,
        "description": "2인 화투 맞고 · 7점부터 고/스톱 · 피박·광박·고도리·흔들기·폭탄",
        "long_description": "각자 10장, 바닥 8장, 더미 20장. 서버가 패를 섞고 상대 손패는 보이지 않아요. "
                            "뻑·쪽·따닥·쓸, 국진 쌍피 전환, 고/스톱과 박 배수까지 정통 규칙 그대로.",
        "ready": True,
        "engine_cls": MatgoGame,
        "default_options": {},
        "options": [],
    },
    "gostop": {
        "id": "gostop",
        "name": "고스톱",
        "emoji": "🀄",
        "min_players": 3,
        "max_players": 3,
        "description": "3인 화투 고스톱 · 3점부터 고/스톱 · 뻑·따닥·쪽·쓸 피 뺏기",
        "long_description": "각자 7장, 바닥 6장, 더미 21장. 3명이 반시계 방향으로 손패 1장, 더미 1장을 번갈아 먹어요. "
                            "3점부터 고/스톱, 뻑·따닥·쪽·쓸은 상대 두 명에게서 피를 1장씩 뺏고, 피박은 5장 이하 기준이에요.",
        "ready": True,
        "engine_cls": GostopGame,
        "default_options": {},
        "options": [],
    },
    # ---- Wave 2 ----
    "omok": {
        "id": "omok", "name": "오목", "emoji": "⚫", "min_players": 2, "max_players": 2,
        "description": "15×15 판 · 가로·세로·대각선 5개를 먼저! 렌주 삼삼 금지 옵션",
        "long_description": "흑이 먼저 두고 번갈아 놓아요. 다섯 개를 먼저 이으면 승리! "
                            "렌주 룰을 켜면 흑의 삼삼(3-3)·사사(4-4)·장목이 금지돼요. "
                            "모바일 오터치를 막는 확인 링으로 놓습니다.",
        "ready": True, "engine_cls": OmokGame,
        "default_options": {"renju": False},
        "options": [
            {"key": "renju", "label": "규칙", "type": "choice", "default": False, "choices": [
                {"value": False, "label": "일반 오목"},
                {"value": True, "label": "렌주(흑 3-3 금지)"},
            ]},
        ],
    },
    "chess": {
        "id": "chess", "name": "체스", "emoji": "♞", "min_players": 2, "max_players": 2,
        "description": "정통 체스 8×8 · 캐슬링·앙파상·승격·체크메이트",
        "long_description": "백이 먼저 둡니다. 합법 수 칸을 점으로 보여 주고, 체크·체크메이트를 알려 줘요. "
                            "폰이 끝 줄에 닿으면 퀸·룩·비숍·나이트로 승격!",
        "ready": True, "engine_cls": ChessGame, "default_options": {}, "options": [],
    },
    "wordchain": {
        "id": "wordchain", "name": "끝말잇기", "emoji": "🔗", "min_players": 2, "max_players": 8,
        "description": "두음법칙 OK · 제한 시간 안에 이어 말해요 · 하트 3개",
        "long_description": "앞 단어의 마지막 글자로 시작하는 단어를 말해요. 녀→여, 력→역 같은 두음법칙을 인정하고 "
                            "같은 단어는 두 번 쓸 수 없어요. 시간 안에 못 말하면 하트 1개 감소, 마지막까지 남은 사람이 승리!",
        "ready": True, "engine_cls": WordchainGame,
        "default_options": {"time_limit": 20, "lives": 3},
        "options": [
            {"key": "time_limit", "label": "제한 시간", "type": "choice", "default": 20, "choices": [
                {"value": 15, "label": "15초"},
                {"value": 20, "label": "20초"},
                {"value": 30, "label": "30초"},
            ]},
            {"key": "lives", "label": "하트", "type": "choice", "default": 3, "choices": [
                {"value": 2, "label": "2개"},
                {"value": 3, "label": "3개"},
                {"value": 4, "label": "4개"},
            ]},
        ],
    },
    "alkkagi": {
        "id": "alkkagi", "name": "알까기", "emoji": "🥚", "min_players": 2, "max_players": 2,
        "description": "손가락으로 알을 튕겨 상대 알을 판 밖으로! 서버 물리 시뮬레이션",
        "long_description": "내 돌을 잡아당겨 놓으면 그 반대 방향으로 튕겨 나가요. 돌끼리 부딪혀 상대 돌을 "
                            "판 밖으로 떨어뜨리면 KO! 상대 돌을 모두 떨어뜨리면 승리예요.",
        "ready": True, "engine_cls": AlkkagiGame,
        "default_options": {"stones": 6},
        "options": [
            {"key": "stones", "label": "돌 수", "type": "choice", "default": 6, "choices": [
                {"value": 5, "label": "5개"},
                {"value": 6, "label": "6개"},
                {"value": 7, "label": "7개"},
            ]},
        ],
    },
    "ladder": {
        "id": "ladder", "name": "사다리타기", "emoji": "🪜", "min_players": 2, "max_players": 10,
        "description": "이름과 결과를 적고 사다리를 타요 · 공정한 가로줄",
        "long_description": "방장이 결과 칸(「커피 쏘기」「설거지」「면제」「용돈!」)을 자유롭게 고치고, "
                            "각자 자기 이름을 눌러 사다리를 타면 결과가 공개돼요.",
        "ready": True, "engine_cls": LadderGame,
        "default_options": {"rows": 10},
        "options": [
            {"key": "rows", "label": "사다리 높이", "type": "choice", "default": 10, "choices": [
                {"value": 8, "label": "짧게 8줄"},
                {"value": 10, "label": "보통 10줄"},
                {"value": 12, "label": "높게 12줄"},
                {"value": 14, "label": "아주 높게 14줄"},
            ]},
        ],
    },
    "bingo": {
        "id": "bingo", "name": "빙고", "emoji": "🎯", "min_players": 2, "max_players": 8,
        "description": "1~25 숫자 빙고 · 가로·세로·대각선 줄을 먼저!",
        "long_description": "각자 다른 5×5 숫자 판을 받아요. 차례대로 숫자를 부르면 모두의 판에서 자동으로 체크! "
                            "목표 줄(기본 3줄)을 먼저 완성하면 승리예요.",
        "ready": True, "engine_cls": BingoGame,
        "default_options": {"lines": 3},
        "options": [
            {"key": "lines", "label": "목표 줄", "type": "choice", "default": 3, "choices": [
                {"value": 3, "label": "3줄"},
                {"value": 4, "label": "4줄"},
                {"value": 5, "label": "5줄"},
            ]},
        ],
    },
}

# 기본 정렬 순서 (레지스트리 선언 순서 그대로)
GAME_ORDER = list(GAMES.keys())


def game_catalog():
    """클라이언트로 내려보낼 JSON 안전 메타데이터 목록."""
    out = []
    for gid in GAME_ORDER:
        g = GAMES[gid]
        out.append({
            "id": g["id"], "name": g["name"], "emoji": g["emoji"],
            "min_players": g["min_players"], "max_players": g["max_players"],
            "description": g["description"], "long_description": g.get("long_description", ""),
            "ready": bool(g["ready"]),
            "options": g.get("options", []),
            "default_options": g.get("default_options", {}),
        })
    return out


def default_options(game_id):
    g = GAMES.get(game_id)
    if not g:
        return {}
    return dict(g.get("default_options", {}))


def sanitize_options(game_id, raw):
    """로비에서 온 옵션 값을 레지스트리 schema 에 맞게 정리한다."""
    g = GAMES.get(game_id)
    if not g:
        return {}
    raw = raw if isinstance(raw, dict) else {}
    out = dict(g.get("default_options", {}))
    for opt in g.get("options", []):
        key = opt["key"]
        if key not in raw:
            continue
        val = raw[key]
        allowed = [c["value"] for c in opt.get("choices", [])]
        for a in allowed:
            if isinstance(a, bool):
                if bool(val) == a and (isinstance(val, bool) or str(val).lower() in ("true", "false", "1", "0")):
                    out[key] = a
                    break
            elif isinstance(a, int):
                try:
                    if int(val) == a:
                        out[key] = a
                        break
                except (TypeError, ValueError):
                    pass
            elif val == a:
                out[key] = a
                break
    return out


def create_engine(game_id, players, options=None, host_id=None, **kwargs):
    g = GAMES.get(game_id)
    if not g or not g["ready"] or g["engine_cls"] is None:
        raise ValueError("아직 준비되지 않은 게임이에요.")
    opts = sanitize_options(game_id, options if options is not None else default_options(game_id))
    cls = g["engine_cls"]
    try:
        return cls(players, opts, host_id=host_id, **kwargs)
    except TypeError:
        return cls(players, opts, **kwargs)
