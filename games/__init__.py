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
    # ---- Wave 2 예정 (곧 오픈) ----
    "omok": {
        "id": "omok", "name": "오목", "emoji": "⚫", "min_players": 2, "max_players": 2,
        "description": "15×15 판에서 다섯 알을 먼저 이어 보세요", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
    },
    "chess": {
        "id": "chess", "name": "체스", "emoji": "♞", "min_players": 2, "max_players": 2,
        "description": "킹을 잡아라! 정통 체스 대전", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
    },
    "wordchain": {
        "id": "wordchain", "name": "끝말잇기", "emoji": "🔗", "min_players": 2, "max_players": 8,
        "description": "앞사람의 마지막 글자로 이어 말해요", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
    },
    "alkkagi": {
        "id": "alkkagi", "name": "알까기", "emoji": "🥚", "min_players": 2, "max_players": 2,
        "description": "손가락으로 알을 튕겨 상대 알을 판 밖으로!", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
    },
    "ladder": {
        "id": "ladder", "name": "사다리타기", "emoji": "🪜", "min_players": 2, "max_players": 8,
        "description": "이름과 결과를 적고 사다리를 타요", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
    },
    "bingo": {
        "id": "bingo", "name": "빙고", "emoji": "🎯", "min_players": 2, "max_players": 8,
        "description": "숫자를 부르고 줄을 먼저 완성!", "long_description": "",
        "ready": False, "engine_cls": None, "default_options": {}, "options": [],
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
