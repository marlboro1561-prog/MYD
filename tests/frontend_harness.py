"""프론트엔드(public/app.js) 스모크 하네스 — 브라우저 없이 quickjs로 실행.

준비:  pip install --target /workspace/.tmp/jsrt quickjs
실행:  python3 tests/frontend_harness.py

app.js를 최소 DOM 스텁 위에서 불러와
  · hwatuSVG(48장 조합), cardBackSVG, yutBoardSVG
  · viewHome / viewLobby / viewYut / viewChosung / viewMatgo (진행·결정·결과·나가리)
가 예외 없이, 'undefined'/'NaN' 없이 HTML/SVG를 만들어 내는지 확인한다.
"""
import json
import os
import random
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
for cand in ("/workspace/.tmp/jsrt", os.path.join(ROOT, ".tmp", "jsrt")):
    if os.path.isdir(cand) and cand not in sys.path:
        sys.path.insert(0, cand)
import quickjs  # noqa: E402

from games.alkkagi import AlkkagiGame  # noqa: E402
from games.bingo import BingoGame  # noqa: E402
from games.chess import ChessGame  # noqa: E402
from games.gostop import GostopGame  # noqa: E402
from games.ladder import LadderGame  # noqa: E402
from games.omok import OmokGame  # noqa: E402
from games.wordchain import WordchainGame  # noqa: E402

STUBS = r'''
globalThis.window = globalThis;
globalThis.addEventListener = function(){};
globalThis.localStorage = { _d:{}, getItem(k){ return k in this._d ? this._d[k] : null; }, setItem(k,v){ this._d[k]=String(v); }, removeItem(k){ delete this._d[k]; } };
globalThis.location = { origin: 'https://game.example', pathname: '/', search: '' };
globalThis.history = { replaceState(){} };
globalThis.navigator = { clipboard: null };
globalThis.document = {
  readyState: 'loading',
  addEventListener(){}, removeEventListener(){},
  querySelector(){ return null; }, querySelectorAll(){ return []; }, getElementById(){ return null; },
  activeElement: null,
  createElement(){ return { style:{}, classList:{ add(){}, remove(){} }, remove(){}, appendChild(){} }; },
  body: { appendChild(){}, },
};
globalThis.requestAnimationFrame = (fn) => fn();
globalThis.EventSource = function(){};
globalThis.fetch = () => Promise.reject(new Error('no fetch'));
globalThis.Audio = function(){ return { play(){ return { then(){}, catch(){} }; }, pause(){}, currentTime:0, muted:false, volume:1 }; };
function __set(obj){ globalThis.__j = JSON.stringify(obj); }
function __parse(){ return JSON.parse(globalThis.__j); }
'''


def main():
    src = open(os.path.join(ROOT, "public", "app.js"), encoding="utf-8").read()
    ctx = quickjs.Context()
    ctx.eval(STUBS)
    ctx.eval(src)  # 문법 오류가 있으면 여기서 예외
    print("app.js loaded OK")

    def js(expr):
        return ctx.eval(expr)

    def setj(obj):
        ctx.eval("__set(" + json.dumps(obj, ensure_ascii=False) + ")")

    # ---- 화투 카드 SVG: 12달 × 5종 + 특수카드
    for m in range(1, 13):
        for kind in ("pi", "yeol", "tti", "gwang", "ssangpi"):
            setj({"id": f"{m}-x-{kind}", "month": m, "kind": kind, "label": f"{m}월 {kind}"})
            out = js("hwatuSVG(__parse(), 'md')")
            assert out.startswith("<svg") and out.endswith("</svg>"), (m, kind)
            assert "undefined" not in out and "NaN" not in out, (m, kind, out[:200])
    specials = [
        {"id": "1-1", "month": 1, "kind": "tti", "dan": "hong", "label": "1월 홍단 띠"},
        {"id": "4-1", "month": 4, "kind": "tti", "dan": "cho", "label": "4월 초단 띠"},
        {"id": "6-1", "month": 6, "kind": "tti", "dan": "cheong", "label": "6월 청단 띠"},
        {"id": "9-0", "month": 9, "kind": "yeol", "junkin": True, "label": "9월 국진"},
        {"id": "12-0", "month": 12, "kind": "gwang", "rain": True, "label": "12월 비광"},
        {"id": "12-2", "month": 12, "kind": "tti", "dan": None, "label": "12월 비 띠"},
        {"id": "2-0", "month": 2, "kind": "yeol", "godeuri": True, "label": "2월 매조"},
    ]
    for c in specials:
        setj(c)
        out = js("hwatuSVG(__parse())")
        assert "<svg" in out and "undefined" not in out and "NaN" not in out, c
    assert "<svg" in js("cardBackSVG()")
    print("hwatuSVG: 60 combos + specials OK")

    # ---- 윷판 SVG
    yut_state = {
        "game": "yut", "finished": False, "winner": None, "winner_name": None, "winner_color": None,
        "turn": {"owner": "a", "name": "수환", "color": "#2E8B74", "is_you": True},
        "owners": [
            {"id": "a", "name": "수환", "color": "#2E8B74", "is_you": True, "is_turn": True, "home": 1,
             "waiting": 1, "on_board": 2, "total": 4, "members": ["수환"], "color_index": 0},
            {"id": "b", "name": "나은", "color": "#E05A47", "is_you": False, "is_turn": False, "home": 0,
             "waiting": 3, "on_board": 1, "total": 4, "members": ["나은"], "color_index": 1}],
        "groups": [
            {"owner": "a", "node": 22, "piece_ids": ["p0-0"], "count": 1, "color": "#2E8B74"},
            {"owner": "a", "node": 8, "piece_ids": ["p0-1", "p0-2"], "count": 2, "color": "#2E8B74"},
            {"owner": "b", "node": 8, "piece_ids": ["p1-0"], "count": 1, "color": "#E05A47"}],
        "pending": ["gae"], "bonus_throws": 0, "can_throw": False,
        "legal_moves": [{"result_index": 0, "result": "gae", "label": "개", "steps": 2, "options": [
            {"piece_id": "p0-0", "piece_ids": ["p0-0"], "count": 1, "from": 22, "to": 28,
             "captures": [], "stacks": [], "finish": 0},
            {"piece_id": "p0-1", "piece_ids": ["p0-1", "p0-2"], "count": 2, "from": 8, "to": 10,
             "captures": ["p1-0"], "stacks": [], "finish": 0},
            {"piece_id": "p0-3", "piece_ids": ["p0-3"], "count": 1, "from": None, "to": 2,
             "captures": [], "stacks": [], "finish": 0}]}],
        "last_throw": {"result": "gae", "label": "개", "sticks": [True, True, False, False],
                       "by": "a", "owner": "a", "seq": 3},
        "mal_count": 4,
        "options": {"backdo": True, "team": False, "capture_bonus": True, "mal_count": 4},
        "log": [{"seq": 1, "text": "윷놀이 시작!"}, {"seq": 2, "text": "수환 개!"}], "seq": 3,
    }
    ctx.eval("App.ui.selResult = 0")
    setj(yut_state)
    svg = js("yutBoardSVG(__parse())")
    assert svg.startswith("<svg") and "undefined" not in svg and "NaN" not in svg, svg[:300]
    assert svg.count('class="piece') >= 3
    print("yutBoardSVG OK:", len(svg), "chars")

    # ---- 홈 / 로비
    lobby_state = {
        "ok": True, "code": "ABCD", "game": "yut", "status": "lobby", "version": 3,
        "you": {"id": "a", "name": "수환", "is_host": True, "token": "t"},
        "players": [{"id": "a", "name": "수환", "is_host": True, "is_you": True, "online": True},
                    {"id": "b", "name": "나은", "is_host": False, "is_you": False, "online": True}],
        "game_info": {"id": "yut", "name": "윷놀이", "emoji": "🎲", "min_players": 2, "max_players": 4,
                      "description": "d", "long_description": "ld", "ready": True,
                      "options": [
                          {"key": "team", "label": "편 구성",
                           "choices": [{"value": False, "label": "개인전"}, {"value": True, "label": "청팀 vs 홍팀"}]},
                          {"key": "mal_count", "label": "말 수",
                           "choices": [{"value": 4, "label": "4마리"}, {"value": 3, "label": "3마리"}]}],
                      "default_options": {"team": False, "mal_count": 4, "backdo": True}},
        "catalog": [
            {"id": "yut", "name": "윷놀이", "emoji": "🎲", "min_players": 2, "max_players": 4,
             "description": "desc", "ready": True, "options": [], "default_options": {}},
            {"id": "chosung", "name": "초성퀴즈", "emoji": "🔤", "min_players": 2, "max_players": 8,
             "description": "desc", "ready": True, "options": [], "default_options": {}},
            {"id": "matgo", "name": "맞고", "emoji": "🃏", "min_players": 2, "max_players": 2,
             "description": "desc", "ready": True, "options": [], "default_options": {}},
            {"id": "omok", "name": "오목", "emoji": "⚫", "min_players": 2, "max_players": 2,
             "description": "desc", "ready": False, "options": [], "default_options": {}}],
        "options": {"team": False, "mal_count": 4, "backdo": True}, "state": None,
        "reaction": None, "server_time": 1,
    }
    setj(lobby_state)
    ctx.eval("App.state = __parse(); App.catalog = App.state.catalog; App.view='lobby';")
    h = js("viewHome()")
    assert "방 만들기" in h and "undefined" not in h
    h = js("viewLobby()")
    assert "시작하기" in h and "곧 오픈" in h and "초대 링크" in h and "undefined" not in h
    print("home/lobby views OK")

    # ---- 윷놀이 화면
    setj(yut_state)
    ctx.eval("App.state.state = __parse(); App.state.status='playing'; App.view='game';")
    h = js("viewYut(App.state.state, App.state)")
    assert "윷 던지기" in h and "undefined" not in h
    assert "turn-banner" in js("viewGame()")
    print("yut views OK")

    # ---- 초성퀴즈 화면
    cho = {"game": "chosung", "phase": "playing", "finished": False, "round": 2, "total_rounds": 8,
           "is_host": True, "auto_advance": 0,
           "players": [{"id": "a", "name": "수환", "score": 1, "is_you": True, "is_host": True},
                       {"id": "b", "name": "나은", "score": 0, "is_you": False, "is_host": False}],
           "chosung": "ㅂㅂㅂ", "category": "음식", "hint": None, "hint_revealed": False,
           "hint_available": True, "length": None, "answer": None, "solved": None,
           "guesses": [{"name": "나은", "text": "불고기", "correct": False, "seq": 5, "is_you": False}],
           "can_next": False, "winners": [], "winner_names": [],
           "you": {"id": "a", "name": "수환"}, "log": [{"seq": 1, "text": "제 1문제"}], "seq": 6}
    setj(cho); ctx.eval("App.state.state = __parse()")
    h = js("viewChosung(App.state.state, App.state)")
    assert "chosung-tile" in h and "undefined" not in h
    cho2 = dict(cho); cho2.update({"phase": "solved", "answer": "비빔밥", "hint": "나물과 고추장",
                                   "hint_revealed": True, "length": 3,
                                   "solved": {"by": "a", "name": "수환", "is_you": True}, "can_next": True})
    setj(cho2); ctx.eval("App.state.state = __parse()")
    h = js("viewChosung(App.state.state, App.state)")
    assert "solved-banner" in h and "다음 문제" in h and "undefined" not in h
    cho3 = dict(cho); cho3.update({"phase": "finished", "finished": True, "winners": ["a"], "winner_names": ["수환"]})
    setj(cho3); ctx.eval("App.state.state = __parse()")
    h = js("viewChosung(App.state.state, App.state)")
    assert "다시 하기" in h and "undefined" not in h
    print("chosung views OK")

    # ---- 맞고 화면
    def card(m, kind, **kw):
        d = {"id": f"{m}-0", "month": m, "flower": "송학", "kind": kind, "value": 20, "name": f"{m}월",
             "label": f"{m}월 카드", "dan": None, "godeuri": False, "junkin": False, "rain": False}
        d.update(kw)
        return d

    bd = {"gwang": 3, "gwang_count": 3, "gwang_label": "삼광 3점", "gwang_rain": False, "tti": 3,
          "tti_count": 3, "dans": ["홍단"], "yeol": 0, "yeol_count": 1, "godeuri": False, "pi": 0,
          "pi_count": 2, "total": 6, "meong": False, "lines": ["삼광 3점", "띠 3장 (홍단) → 3점"]}
    mg = {"game": "matgo", "phase": "play", "finished": False, "round": 1, "round_mult": 1,
          "turn": {"pid": "a", "name": "수환", "is_you": True},
          "seats": [
              {"id": "a", "name": "수환", "is_you": True, "is_turn": True, "hand_count": 10,
               "captured": [card(1, "gwang")], "captured_count": 1, "score": bd, "go_count": 0,
               "shake_count": 0, "junkin_pi": False, "free_flips": 0, "is_winner": False},
              {"id": "b", "name": "나은", "is_you": False, "is_turn": False, "hand_count": 10,
               "captured": [], "captured_count": 0, "score": {"total": 0, "lines": []}, "go_count": 0,
               "shake_count": 0, "junkin_pi": False, "free_flips": 0, "is_winner": False}],
          "your_hand": [card(1, "tti", dan="hong"), card(2, "yeol", godeuri=True), card(5, "pi"),
                        card(9, "yeol", junkin=True)],
          "floor": [card(1, "pi"), card(3, "gwang"), card(8, "yeol", godeuri=True)],
          "deck_count": 20, "decision": None, "can_shake": [], "can_bomb": [],
          "junkin_convertible": True, "free_flips": 0, "result": None, "history": [],
          "last_event": {"events": [{"type": "jjok", "cards": [], "by": "a"}], "by": "a", "seq": 9},
          "log": [{"seq": 1, "text": "시작"}], "seq": 9, "threshold": 7}
    ctx.eval("App.ui.selCard = null")
    setj(mg); ctx.eval("App.state.state = __parse()")
    h = js("viewMatgo(App.state.state, App.state)")
    assert "hand-row" in h and "floor-row" in h and "undefined" not in h
    ctx.eval("App.ui.selCard = '1-0'")
    h = js("viewMatgo(App.state.state, App.state)")
    assert "action-bar" in h and "match" in h and "가져오기" in h
    mg2 = json.loads(json.dumps(mg))
    mg2.update({"phase": "await_decision",
                "decision": {"by": "a", "name": "수환", "is_you": True, "base": 8, "go_count": 0}})
    setj(mg2); ctx.eval("App.state.state = __parse()")
    h = js("viewMatgo(App.state.state, App.state)")
    assert "decision-bar" in h and "스톱" in h and "고!" in h
    res = {"winner": "a", "winner_name": "수환", "loser": "b", "loser_name": "나은", "reason": "stop",
           "breakdown": bd, "loser_breakdown": {"total": 0, "lines": []}, "go_count": 1, "go_bonus": 1,
           "subtotal": 7, "multipliers": [{"label": "광박(상대 광 0장) ×2", "factor": 2}],
           "multiplier": 2, "total": 14, "is_you_winner": True}
    mg3 = json.loads(json.dumps(mg)); mg3.update({"phase": "finished", "finished": True, "result": res})
    setj(mg3); ctx.eval("App.state.state = __parse(); App.ui.selCard = null;")
    h = js("viewMatgo(App.state.state, App.state)")
    assert "modal-backdrop" in h and "최종 점수" in h and "undefined" not in h
    mg4 = json.loads(json.dumps(mg))
    mg4.update({"phase": "finished", "finished": True, "result": {
        "winner": None, "winner_name": None, "reason": "draw", "total": 0, "multiplier": 1,
        "multipliers": [], "breakdown": bd,
        "breakdowns_view": [{"name": "수환", "breakdown": bd, "is_you": True},
                            {"name": "나은", "breakdown": {"total": 0, "lines": []}, "is_you": False}]}})
    setj(mg4); ctx.eval("App.state.state = __parse()")
    h = js("viewMatgo(App.state.state, App.state)")
    assert "나가리" in h and "undefined" not in h
    print("matgo views OK")

    # ---- Wave 2: 오목 / 알까기 / 체스 / 끝말잇기 / 사다리타기 / 빙고 ----
    P2 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}]
    P4 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "윤희"},
          {"id": "c", "name": "진우"}, {"id": "d", "name": "나은"}]

    def wrap(game_id, gs, you_id="a", players=None, is_host=True):
        pls = players or P2
        return {
            "ok": True, "code": "ABCD", "game": game_id, "status": "playing", "version": 9,
            "you": {"id": you_id, "name": next(p["name"] for p in pls if p["id"] == you_id),
                    "is_host": is_host, "token": "t"},
            "players": [{"id": p["id"], "name": p["name"], "is_host": p["id"] == "a",
                         "is_you": p["id"] == you_id, "online": True} for p in pls],
            "game_info": {"id": game_id, "name": game_id, "emoji": "🎲", "min_players": 2,
                          "max_players": 8, "description": "d", "long_description": "",
                          "ready": True, "options": [], "default_options": {}},
            "catalog": [], "options": {}, "state": gs, "reaction": None, "server_time": 1,
        }

    def render_game(d, setup=""):
        setj(d)
        ctx.eval("App.state = __parse(); App.view = 'game'; " + setup)
        out = js("viewGame()")
        assert "<section" in out, out[:200]
        assert "undefined" not in out, out[max(0, out.find("undefined") - 120): out.find("undefined") + 80]
        assert "NaN" not in out, out[max(0, out.find("NaN") - 120): out.find("NaN") + 80]
        return out

    # 오목 (진행 중 선택 확인 + 종료)
    og = OmokGame(P2, {})
    og.apply("a", "place", {"row": 7, "col": 7})
    og.apply("b", "place", {"row": 7, "col": 8})
    h = render_game(wrap("omok", og.serialize_for("a")), "App.ui.omokSel = null;")
    assert "omok-board" in h and "omok-stone" in h and "omok-cell" in h
    h = render_game(wrap("omok", og.serialize_for("a")), "App.ui.omokSel = {r: 7, c: 6};")
    assert "omok-confirm-ring" in h and "여기에 놓기" in h
    og2 = OmokGame(P2, {})
    for i in range(4):
        og2.apply("a", "place", {"row": 3, "col": i})
        og2.apply("b", "place", {"row": 10, "col": i})
    og2.apply("a", "place", {"row": 3, "col": 4})
    h = render_game(wrap("omok", og2.serialize_for("a")), "App.ui.omokSel = null;")
    assert "modal-backdrop" in h and "다시 하기" in h and "omok-stone black win" in h
    print("omok views OK")

    # 알까기 (초기 + 튕긴 직후 애니메이션 상태 + 종료)
    ag = AlkkagiGame(P2, {})
    h = render_game(wrap("alkkagi", ag.serialize_for("a")))
    assert "alk-board" in h and "alk-stone" in h and "can-flick" in h and "alk-aim" in h
    ok, err = ag.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -2400})
    assert ok, err
    h = render_game(wrap("alkkagi", ag.serialize_for("b")))
    assert "alk-board" in h and "alk-stone" in h
    ag2 = AlkkagiGame(P2, {})
    ag2.stones = [s for s in ag2.stones if s["id"] in ("b0", "w0")]
    for s in ag2.stones:
        if s["id"] == "b0":
            s["x"], s["y"] = 500.0, 620.0
        else:
            s["x"], s["y"] = 500.0, 300.0
    ok, err = ag2.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -2500})
    assert ok and ag2.finished and ag2.winner == "a", (ok, err, ag2.finished, ag2.winner)
    h = render_game(wrap("alkkagi", ag2.serialize_for("a")))
    assert "modal-backdrop" in h and "내가 이겼다" in h
    print("alkkagi views OK")

    # 체스 (선택 → 합법 수 점, 종료)
    cg = ChessGame(P2, {})
    cg.apply("a", "move", {"from": "e2", "to": "e4"})
    cg.apply("b", "move", {"from": "e7", "to": "e5"})
    h = render_game(wrap("chess", cg.serialize_for("a")), "App.ui.chessSel = [7, 1];")
    assert "chess-board" in h and "chess-piece" in h and "chess-dest" in h
    h = render_game(wrap("chess", cg.serialize_for("a")), "App.ui.chessSel = null; App.ui.chessPromo = {from:[4,4], to:[3,4]};")
    assert "chess-promo" in h and "승격" in h and "♛ 퀸" in h
    cg2 = ChessGame(P2, {})
    for pid, f, t in (("a", "f2", "f3"), ("b", "e7", "e5"), ("a", "g2", "g4"), ("b", "d8", "h4")):
        assert cg2.apply(pid, "move", {"from": f, "to": t})[0]
    h = render_game(wrap("chess", cg2.serialize_for("a")), "App.ui.chessSel = null; App.ui.chessPromo = null;")
    assert "modal-backdrop" in h and "체크메이트" in h and "다시 하기" in h
    print("chess views OK")

    # 끝말잇기 (힌트 포함 진행 중 + 종료)
    wc = WordchainGame(P2, {"time_limit": 20, "lives": 3}, rng=random.Random(1))
    assert wc.apply("a", "hint")[0]
    wc_state = wc.serialize_for("a")
    h = render_game(wrap("wordchain", wc_state))
    assert "wc-form" in h and "wc-hint" in h and "wc-timer" in h and "wc-req-syl" in h
    assert wc_state["hints"][0] in h
    wc2 = WordchainGame(P2, {"time_limit": 15, "lives": 1}, rng=random.Random(2))
    now = wc2.turn_started_at + 16
    wc2.tick(now=now)
    wc2.tick(now=now + 16)
    assert wc2.finished
    h = render_game(wrap("wordchain", wc2.serialize_for("a")))
    assert "modal-backdrop" in h and "다시 하기" in h
    print("wordchain views OK")

    # 사다리타기 (편집 + 공개 경로 + 종료)
    lg = LadderGame(P4, {"rows": 10}, host_id="a", rng=random.Random(5))
    h = render_game(wrap("ladder", lg.serialize_for("a"), players=P4))
    assert "ladder-board" in h and "ladder-rung" in h and "결과 저장하기" in h and "ladder-prize-input" in h
    assert lg.apply("a", "reveal")[0]
    h = render_game(wrap("ladder", lg.serialize_for("b"), you_id="b", players=P4, is_host=False))
    assert "ladder-path" in h and "ladder-bottom-chip" in h
    assert lg.apply("a", "reveal_all")[0]
    h = render_game(wrap("ladder", lg.serialize_for("a"), players=P4))
    assert "modal-backdrop" in h and "다시 섞기" in h
    print("ladder views OK")

    # 빙고 (진행 중 + 종료)
    bg = BingoGame(P2, {"lines": 3}, rng=random.Random(3))
    for n in bg.cards["a"][:7]:
        assert bg.call(bg.turn_pid, n)[0]
    h = render_game(wrap("bingo", bg.serialize_for("a")))
    assert "bingo-card" in h and "bingo-cell" in h and "bingo-num" in h and "bingo-last" in h
    for n in bg.cards["a"][7:15]:
        if n not in bg.called_set:
            assert bg.call(bg.turn_pid, n)[0]
    assert bg.finished and bg.winners == ["a"]
    h = render_game(wrap("bingo", bg.serialize_for("b"), you_id="b", is_host=False))
    assert "modal-backdrop" in h and "승리" in h
    print("bingo views OK")

    # 고스톱 3인 (남의 차례 대기 화면 + 본인 차례 + 고/스톱 결정 + 결과 모달)
    P3 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}, {"id": "c", "name": "진우"}]
    gg = GostopGame(P3, rng=random.Random(9))
    h = render_game(wrap("gostop", gg.serialize_for("b"), you_id="b", players=P3, is_host=False),
                    "App.ui.selCard = null;")
    assert "gostop-opps" in h and h.count('class="mseat ') == 3, h[:200]
    assert "turn-notice" in h and "차례" in h and "hand-row" in h and "floor-row" in h
    h = render_game(wrap("gostop", gg.serialize_for("a"), you_id="a", players=P3),
                    "App.ui.selCard = null;")
    assert "gostop-opps" in h and "hand-row" in h and "floor-row" in h and "3</b>점부터" in h
    assert "내 차례" in h and "action-bar" not in h
    hand_id = gg.serialize_for("a")["your_hand"][0]["id"]
    h = render_game(wrap("gostop", gg.serialize_for("a"), you_id="a", players=P3),
                    "App.ui.selCard = " + json.dumps(hand_id) + ";")
    assert "action-bar" in h and "ab-buttons" in h and "matgo-play" in h
    gd = GostopGame(P3, rng=random.Random(9))
    gd.captured["a"] = ["1-1", "2-1", "3-1"]
    gd.phase = "await_decision"
    gd.turn = 0
    h = render_game(wrap("gostop", gd.serialize_for("a"), you_id="a", players=P3),
                    "App.ui.selCard = null;")
    assert "decision-bar" in h and "고!" in h and "스톱" in h and "3점으로 이기기" in h
    gf = GostopGame(P3, rng=random.Random(9))
    gf.captured["a"] = ["1-0", "3-0", "8-0"]
    gf.captured["b"] = ["6-2", "6-3"]
    gf.phase = "await_decision"
    gf.turn = 0
    assert gf.apply("a", "stop")[0]
    assert gf.result and gf.result["total"] > 0
    h = render_game(wrap("gostop", gf.serialize_for("a"), you_id="a", players=P3),
                    "App.ui.selCard = null;")
    assert "modal-backdrop" in h and "최종 합계" in h and "패자 지불" in h and "내가 이겼다" in h
    h = render_game(wrap("gostop", gf.serialize_for("b"), you_id="b", players=P3, is_host=False),
                    "App.ui.selCard = null;")
    assert "modal-backdrop" in h and "수환 승리" in h and "다음 판" in h
    gz = GostopGame(P3, rng=random.Random(9))
    gz._finish_round(None, "draw")
    h = render_game(wrap("gostop", gz.serialize_for("c"), you_id="c", players=P3, is_host=False),
                    "App.ui.selCard = null;")
    assert "나가리" in h and "다음 판" in h and h.count("res-line") >= 3
    print("gostop views OK")

    print("ALL FRONTEND HARNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
