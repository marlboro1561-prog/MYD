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
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for cand in ("/workspace/.tmp/jsrt", os.path.join(ROOT, ".tmp", "jsrt")):
    if os.path.isdir(cand) and cand not in sys.path:
        sys.path.insert(0, cand)
import quickjs  # noqa: E402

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
    print("ALL FRONTEND HARNESS CHECKS PASSED")


if __name__ == "__main__":
    main()
