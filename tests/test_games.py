"""우리 가족 게임방 — 자동 테스트.

실행:  python3 -m unittest discover -s tests -v     (또는 python3 tests/test_games.py)
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as app_module  # noqa: E402
from games.chosung import WORDS, ChosungGame, chosung_of  # noqa: E402
from games.matgo import (ALL_CARDS, ALL_CARD_IDS, CARD_BY_ID, MatgoGame, score_breakdown,  # noqa: E402
                         sort_key)
from games.yut import STEPS, YutGame, roll_sticks, simulate  # noqa: E402

P2 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}]
P4 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "윤희"},
      {"id": "c", "name": "진우"}, {"id": "d", "name": "나은"}]


# ============================================================ 1. 방/API 테스트
class TestRoomsApi(unittest.TestCase):
    def setUp(self):
        app_module.ROOMS.clear()
        self.c = app_module.app.test_client()

    def post(self, path, body):
        r = self.c.post(path, json=body)
        return r.status_code, r.get_json()

    def test_create_join_reconnect_duplicate_and_leave(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "yut"})
        self.assertEqual(code, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(len(d["code"]), 4)
        room_code = d["code"]
        host_id, host_token = d["you"]["id"], d["you"]["token"]
        self.assertTrue(d["you"]["is_host"])
        self.assertEqual(d["status"], "lobby")

        # 다른 사람 입장
        code, d2 = self.post(f"/api/rooms/{room_code}/join", {"name": "윤희"})
        self.assertEqual(code, 200)
        self.assertEqual(len(d2["players"]), 2)
        self.assertNotEqual(d2["you"]["token"], host_token)

        # 같은 닉네임으로 다시 입장(토큰 없음) → 다른 사람으로 보고 닉네임에 번호를 붙인다
        code, d3 = self.post(f"/api/rooms/{room_code}/join", {"name": "윤희"})
        self.assertEqual(code, 200)
        self.assertEqual(d3["you"]["name"], "윤희 (2)")
        self.assertEqual(len(d3["players"]), 3)

        # 토큰이 맞으면 새 사람이 아니라 같은 사람으로 재접속 (인원 증가 없음)
        code, d4 = self.post(f"/api/rooms/{room_code}/join", {"name": "아무개", "token": host_token})
        self.assertEqual(code, 200)
        self.assertEqual(d4["you"]["id"], host_id)
        self.assertEqual(len(d4["players"]), 3)

        # 잘못된 토큰으로 상태 조회 → 401
        r = self.c.get(f"/api/rooms/{room_code}/state?token=bogus")
        self.assertEqual(r.status_code, 401)
        # 없는 방 → 404
        r = self.c.get("/api/rooms/ZZZZ/state?token=x")
        self.assertEqual(r.status_code, 404)

        # 방장이 나가면 방장이 자동 이양된다
        code, lv = self.post(f"/api/rooms/{room_code}/leave", {"token": host_token})
        self.assertEqual(code, 200)
        self.assertTrue(lv["left"])
        self.assertNotEqual(lv["host_id"], host_id)
        r = self.c.get(f"/api/rooms/{room_code}/state?token={d2['you']['token']}")
        self.assertEqual(r.status_code, 200)
        st = r.get_json()
        self.assertEqual(lv["host_id"], d2["you"]["id"])
        self.assertTrue(st["you"]["is_host"])          # 방장이 나가면 다음 사람이 방장이 된다
        hosts = [p for p in st["players"] if p["is_host"]]
        self.assertEqual([h["id"] for h in hosts], [d2["you"]["id"]])

    def test_host_only_controls_and_start_validation(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "matgo"})
        rc = d["code"]
        host_tok = d["you"]["token"]
        code, d2 = self.post(f"/api/rooms/{rc}/join", {"name": "윤희"})
        p2_tok = d2["you"]["token"]

        # 방장이 아닌 사람은 게임 변경/시작 불가
        code, e = self.post(f"/api/rooms/{rc}/game", {"token": p2_tok, "game": "yut"})
        self.assertEqual(code, 403)
        code, e = self.post(f"/api/rooms/{rc}/start", {"token": p2_tok})
        self.assertEqual(code, 403)

        # 맞고는 3명이면 시작 불가
        code, d3 = self.post(f"/api/rooms/{rc}/join", {"name": "진우"})
        code, e = self.post(f"/api/rooms/{rc}/start", {"token": host_tok})
        self.assertEqual(code, 400)
        # 3명인데 윷놀이로 바꾸면 시작 가능
        code, d = self.post(f"/api/rooms/{rc}/game", {"token": host_tok, "game": "yut"})
        self.assertEqual(code, 200)
        self.assertEqual(d["game"], "yut")
        code, d = self.post(f"/api/rooms/{rc}/start", {"token": host_tok})
        self.assertEqual(code, 200)
        self.assertEqual(d["status"], "playing")
        self.assertEqual(d["state"]["game"], "yut")
        # 게임 중에는 새 사람 입장 불가
        code, e = self.post(f"/api/rooms/{rc}/join", {"name": "새손님"})
        self.assertEqual(code, 409)

    def test_sse_stream_sends_initial_state(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "chosung"})
        rc, tok = d["code"], d["you"]["token"]
        resp = self.c.get(f"/api/rooms/{rc}/stream?token={tok}", buffered=False)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.mimetype.startswith("text/event-stream"))
        it = iter(resp.response)
        chunk = next(it)
        if isinstance(chunk, bytes):
            chunk = chunk.decode("utf-8")
        self.assertIn("event: state", chunk)
        self.assertIn(rc, chunk)
        resp.close()

    def test_api_game_flow_yut(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "yut"})
        rc, t1 = d["code"], d["you"]["token"]
        code, d2 = self.post(f"/api/rooms/{rc}/join", {"name": "나은"})
        t2 = d2["you"]["token"]
        code, d = self.post(f"/api/rooms/{rc}/start", {"token": t1, "options": {"mal_count": 3, "backdo": False}})
        self.assertEqual(code, 200, d)
        st = d["state"]
        self.assertEqual(st["game"], "yut")
        self.assertEqual(st["mal_count"], 3)
        self.assertFalse(st["options"]["backdo"])
        self.assertTrue(st["turn"]["is_you"])
        # 내 차례가 아니면 던지기 거부
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": t2, "action": "throw"})
        self.assertEqual(code, 400)
        # 던지기 → legal_moves 가 내려온다
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": t1, "action": "throw"})
        self.assertEqual(code, 200, d)
        st = d["state"]
        self.assertEqual(len(st["pending"]), 1)
        self.assertEqual(len(st["legal_moves"]), 1)
        opt = st["legal_moves"][0]["options"][0]
        self.assertIsNone(opt["from"])
        code, d = self.post(f"/api/rooms/{rc}/action",
                            {"token": t1, "action": "move", "result_index": 0, "piece_id": opt["piece_id"]})
        self.assertEqual(code, 200, d)
        # 이모지 반응
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": t2, "action": "send_emoji", "emoji": "👏"})
        self.assertEqual(code, 200)
        self.assertEqual(d["reaction"]["emoji"], "👏")
        # 게임 중에 나가면 그 판은 중단되고 방은 로비로 돌아간다 (남은 사람이 계속 놀 수 있게)
        code, lv = self.post(f"/api/rooms/{rc}/leave", {"token": t2})
        self.assertEqual(code, 200)
        r = self.c.get(f"/api/rooms/{rc}/state?token={t1}")
        st2 = r.get_json()
        self.assertEqual(st2["status"], "lobby")
        self.assertIsNone(st2["state"])
        self.assertEqual(len(st2["players"]), 1)

    def test_api_matches_hide_opponent_hand(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "matgo"})
        rc, t1 = d["code"], d["you"]["token"]
        code, d2 = self.post(f"/api/rooms/{rc}/join", {"name": "나은"})
        t2 = d2["you"]["token"]
        code, d = self.post(f"/api/rooms/{rc}/start", {"token": t1})
        self.assertEqual(code, 200, d)
        code, d = self.c.get(f"/api/rooms/{rc}/state?token={t2}").status_code, self.c.get(f"/api/rooms/{rc}/state?token={t2}").get_json()
        self.assertEqual(code, 200)
        me = [s for s in d["state"]["seats"] if s["is_you"]][0]
        opp = [s for s in d["state"]["seats"] if not s["is_you"]][0]
        self.assertEqual(len(d["state"]["your_hand"]), 10)
        self.assertEqual(opp["hand_count"], 10)
        self.assertNotIn("hand", opp)
        self.assertEqual(len(d["state"]["floor"]), 8)
        self.assertEqual(d["state"]["deck_count"], 20)


# ============================================================ 2. 윷놀이 규칙
def place(g, owner_idx, mal_idx, node, came_from=None):
    for p in g.pieces:
        if p["id"] == f"p{owner_idx}-{mal_idx}":
            p["node"] = node
            p["came_from"] = came_from
            return p
    raise KeyError(mal_idx)



def node(g, owner_idx, mal_idx):
    for p in g.pieces:
        if p["id"] == f"p{owner_idx}-{mal_idx}":
            return p["node"]
    raise KeyError(mal_idx)

def give_turn(g, owner_idx, results=()):
    g.turn = owner_idx
    g.throw_used = False
    g.pending = []
    g.bonus_throws = 0
    g.forced_results = list(results)


class TestYutRules(unittest.TestCase):
    def make(self, **opts):
        options = {"mal_count": 4, "backdo": True}
        options.update(opts)
        return YutGame(P2, options)

    # ---- 판 구조 / 지름길
    def test_board_transitions(self):
        self.assertEqual(simulate(0, 5)[0], 5)       # 출발 + 모 → 모서리 5
        self.assertEqual(simulate(5, 1)[0], 20)      # 5 에 멈춘 말 + 도 → 지름길 A
        self.assertEqual(simulate(5, 3)[0], 22)      # 5 + 걸 → 중앙 22
        self.assertEqual(simulate(5, 4)[0], 23)      # 5 + 윷 → 중앙을 지나 23
        self.assertEqual(simulate(5, 5)[0], 24)
        self.assertEqual(simulate(22, 1)[0], 27)     # 중앙에 멈춘 말 + 도 → 골인 쪽
        self.assertEqual(simulate(22, 2)[0], 28)
        self.assertEqual(simulate(22, 3)[0], "home")  # 중앙 22 + 걸 → 골인
        self.assertEqual(simulate(4, 2)[0], 6)       # 4 + 개 → 5 를 지나쳐 6 (지름길 못 탄다)
        self.assertEqual(simulate(10, 1)[0], 25)     # 10 에 멈춘 말 + 도 → 지름길 B
        self.assertEqual(simulate(10, 3)[0], 22)
        self.assertEqual(simulate(10, 5)[0], 28)
        self.assertEqual(simulate(9, 2)[0], 11)      # 9 + 개 → 10 을 지나쳐 11
        self.assertEqual(simulate(21, 2)[0], 23)     # 21 + 개 → 중앙을 지나 23
        self.assertEqual(simulate(25, 2)[0], 22)     # 25 + 개 → 중앙에 멈춤
        self.assertEqual(simulate(25, 4)[0], 28)     # 25 + 윷 → 중앙 지나 28
        self.assertEqual(simulate(25, 5)[0], "home")
        self.assertEqual(simulate(24, 1)[0], 15)
        self.assertEqual(simulate(15, 5)[0], "home")  # 찌모에서 골인까지 5칸
        self.assertEqual(simulate(19, 1)[0], "home")
        self.assertEqual(simulate(28, 1)[0], "home")
        self.assertEqual(simulate(23, 2)[0], 15)
        self.assertEqual(simulate(23, 3)[0], 16)

    def test_shortcut_via_engine_move(self):
        g = self.make()
        place(g, 0, 0, 5, came_from=4)
        give_turn(g, 0, ["do"])
        ok, err = g.throw("a")
        self.assertTrue(ok, err)
        view = g.serialize_for("a")
        opts = view["legal_moves"][0]["options"]
        from5 = [o for o in opts if o["from"] == 5][0]
        self.assertEqual(from5["to"], 20)
        ok, err = g.move("a", 0, "p0-0")
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 20)
        self.assertEqual(g.current_owner, "b")  # 결과를 다 써서 차례 넘어감

        # 20 에서 걸(3) → 21 → 22(지나침) → 23
        give_turn(g, 0, ["geol"])
        g.throw("a")
        g.move("a", 0, "p0-0")
        self.assertEqual(node(g, 0, 0), 23)
        # 23 에서 걸(3) → 24 → 15 → 16
        give_turn(g, 0, ["geol"])
        g.throw("a")
        g.move("a", 0, "p0-0")
        self.assertEqual(node(g, 0, 0), 16)
        # 16 에서 윷(4) → 17 → 18 → 19 → 골인
        give_turn(g, 0, ["yut"])
        g.throw("a")
        g.move("a", 0, "p0-0")
        self.assertEqual(node(g, 0, 0), "home")     # 완주 1마리
        v = g.serialize_for("a")
        self.assertEqual(v["owners"][0]["home"], 1)
        self.assertFalse(v["finished"])

        # 중앙 22 에 멈춘 말 + 걸 → 골인
        g2 = self.make()
        place(g2, 0, 0, 22, came_from=21)
        give_turn(g2, 0, ["geol"])
        g2.throw("a")
        g2.move("a", 0, "p0-0")
        self.assertEqual(node(g2, 0, 0), "home")

    def test_pass_through_center(self):
        g = self.make()
        place(g, 0, 0, 21, came_from=20)  # 21 에서 개 → 22 를 지나 23
        give_turn(g, 0, ["gae"])
        g.throw("a")
        g.move("a", 0, "p0-0")
        self.assertEqual(node(g, 0, 0), 23)

    # ---- 윷·모 추가 던지기 + pending 큐
    def test_chained_throws_queue(self):
        g = self.make()
        g.forced_results = ["yut", "gae"]
        ok, _ = g.throw("a")
        self.assertTrue(ok)
        self.assertEqual(g.pending, ["yut"])
        self.assertEqual(g.bonus_throws, 1)
        self.assertTrue(g.can_throw("a"))
        ok, _ = g.throw("a")           # 윷으로 받은 추가 던지기 → 보너스 소진
        self.assertTrue(ok)
        self.assertEqual(g.pending, ["yut", "gae"])
        self.assertEqual(g.bonus_throws, 0)
        self.assertFalse(g.can_throw("a"))   # 던지기는 끝, 남은 결과를 써야 한다

        # 개(결과 1번)로 새 말 → 2번 칸
        ok, err = g.move("a", 1, "p0-0")
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 2)
        self.assertEqual(g.pending, ["yut"])
        self.assertEqual(g.current_owner, "a")  # 결과가 남아 같은 차례가 이어짐

        # 윷으로 다른 새 말 → 4번 칸
        ok, err = g.move("a", 0, "p0-1")
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 1), 4)
        self.assertEqual(g.pending, [])
        self.assertEqual(g.current_owner, "b")  # 결과를 다 써서 차례 넘어감

        # 윷을 연달아 두 번 → 추가 던지기가 두 번 쌓인다
        g2 = self.make()
        g2.forced_results = ["yut", "yut", "do"]
        g2.throw("a")
        self.assertEqual(g2.bonus_throws, 1)
        g2.throw("a")
        self.assertEqual(g2.bonus_throws, 1)
        g2.throw("a")
        self.assertEqual(g2.bonus_throws, 0)
        self.assertEqual(g2.pending, ["yut", "yut", "do"])
        self.assertFalse(g2.can_throw("a"))

    # ---- 잡기 + 추가 던지기
    def test_capture_grants_extra_throw(self):
        g = self.make()
        place(g, 0, 0, 6, came_from=5)
        place(g, 1, 0, 8, came_from=7)
        place(g, 1, 1, 8, came_from=6)     # 업힌 상대 말 두 마리
        give_turn(g, 0, ["gae"])
        g.throw("a")
        opts = g.serialize_for("a")["legal_moves"][0]["options"]
        from6 = [o for o in opts if o["from"] == 6][0]
        self.assertEqual(from6["to"], 8)
        self.assertEqual(sorted(from6["captures"]), ["p1-0", "p1-1"])
        ok, err = g.move("a", 0, "p0-0")
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 8)
        self.assertIsNone(node(g, 1, 0))
        self.assertIsNone(node(g, 1, 1))
        self.assertEqual(g.bonus_throws, 1)         # 잡으면 한 번 더
        self.assertEqual(g.current_owner, "a")
        self.assertTrue(g.can_throw("a"))

    # ---- 업기
    def test_stacking_moves_together(self):
        g = self.make()
        place(g, 0, 0, 3, came_from=2)
        place(g, 0, 1, 5, came_from=4)
        give_turn(g, 0, ["gae", "do"])
        g.throw("a")
        ok, err = g.move("a", 0, "p0-0")   # 3 + 개 → 5 (업기)
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 5)
        self.assertEqual(node(g, 0, 1), 5)
        groups = [gr for gr in g.serialize_for("a")["groups"] if gr["node"] == 5]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["count"], 2)

        give_turn(g, 0, ["do"])
        g.throw("a")
        opts = [o for o in g.serialize_for("a")["legal_moves"][0]["options"] if o["from"] == 5]
        self.assertEqual(len(opts), 1)          # 한 무리로만 잡힌다
        self.assertEqual(opts[0]["count"], 2)
        self.assertEqual(opts[0]["to"], 20)     # 5 에 멈춘 무리 → 지름길 A
        ok, err = g.move("a", 0, "p0-1")        # 무리 대표가 아닌 말을 눌러도 같은 무리 이동
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 20)
        self.assertEqual(node(g, 0, 1), 20)

    # ---- 빽도
    def test_backdo_rules(self):
        g = self.make()
        place(g, 0, 0, 8, came_from=7)
        g.turn = 1  # b 차례 → b 는 판 위에 말이 없으니 빽도로 첫 칸에 올린다
        give_turn(g, 1, ["backdo"])
        g.throw("b")
        opts = g.serialize_for("b")["legal_moves"][0]["options"]
        self.assertEqual(len(opts), 1)
        self.assertIsNone(opts[0]["from"])
        self.assertEqual(opts[0]["to"], 1)
        ok, err = g.move("b", 0, opts[0]["piece_id"])
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 1, 0), 1)

        # 판 위에 말이 있으면 빽도는 판 위의 말만 한 칸 뒤로 (came_from 쪽으로) — 대기 말 불가
        give_turn(g, 0, ["backdo"])
        g.throw("a")
        opts = g.serialize_for("a")["legal_moves"][0]["options"]
        self.assertEqual([o["from"] for o in opts], [8])
        self.assertEqual(opts[0]["to"], 7)
        g.move("a", 0, "p0-0")  # 무시: 판 위의 말(8)을 눌러야 한다
        # (실제로 p0-0 는 8 에 있으므로 성공해야 함)
        self.assertEqual(node(g, 0, 0), 7)

        # 첫 칸(1)에서 빽도 → 판 밖(대기)
        g2 = self.make()
        place(g2, 0, 0, 1, came_from=0)
        give_turn(g2, 0, ["backdo"])
        g2.throw("a")
        g2.move("a", 0, "p0-0")
        self.assertIsNone(node(g2, 0, 0))

        # 중앙(22)에서 빽도 → 들어온 대각선 쪽으로 되돌아간다
        g3 = self.make()
        place(g3, 0, 0, 22, came_from=21)
        give_turn(g3, 0, ["backdo"])
        g3.throw("a")
        opts = g3.serialize_for("a")["legal_moves"][0]["options"]
        self.assertEqual(opts[0]["to"], 21)
        g3.move("a", 0, "p0-0")
        self.assertEqual(node(g3, 0, 0), 21)

        g4 = self.make()
        place(g4, 0, 0, 22, came_from=26)
        give_turn(g4, 0, ["backdo"])
        g4.throw("a")
        self.assertEqual(g4.serialize_for("a")["legal_moves"][0]["options"][0]["to"], 26)

    def test_backdo_can_capture(self):
        g = self.make()
        place(g, 0, 0, 8, came_from=7)
        place(g, 1, 0, 7, came_from=6)
        give_turn(g, 0, ["backdo"])
        g.throw("a")
        ok, err = g.move("a", 0, "p0-0")
        self.assertTrue(ok, err)
        self.assertEqual(node(g, 0, 0), 7)
        self.assertIsNone(node(g, 1, 0))
        self.assertEqual(g.bonus_throws, 1)

    def test_backdo_disabled_turns_into_do(self):
        g = self.make(backdo=False)
        g.forced_results = ["backdo"]
        g.throw("a")
        self.assertEqual(g.pending, ["do"])
        g2 = self.make(backdo=False)
        g2.forced_results = ["backdo"]
        g2.throw("a")
        self.assertEqual(g2.pending, ["do"])

    # ---- 완주 / 승리
    def test_win_when_all_home(self):
        g = self.make(mal_count=2)
        place(g, 0, 0, "home")
        place(g, 0, 1, 19, came_from=18)
        give_turn(g, 0, ["do"])
        g.throw("a")
        ok, err = g.move("a", 0, "p0-1")
        self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "a")
        v = g.serialize_for("b")
        self.assertTrue(v["finished"])
        self.assertEqual(v["winner"], "a")

    def test_overshoot_still_finishes(self):
        g = self.make(mal_count=2)
        place(g, 0, 0, "home")
        place(g, 0, 1, 27, came_from=26)
        give_turn(g, 0, ["mo"])      # 27 + 모 → 골인을 지나쳐도 골인
        g.throw("a")
        g.move("a", 0, "p0-1")
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "a")

    # ---- 팀전
    def test_team_mode(self):
        g = YutGame(P4, {"team": True, "mal_count": 3})
        self.assertEqual(g.owners, ["teamA", "teamB"])
        self.assertEqual(g.owner_of, {"a": "teamA", "b": "teamB", "c": "teamA", "d": "teamB"})
        self.assertEqual(len(g.pieces), 6)
        g.forced_results = ["do"]
        v = g.serialize_for("a")
        self.assertEqual(v["turn"]["name"], "청팀")     # 팀 이름이 보인다
        self.assertTrue(v["turn"]["is_you"])            # 청팀원 a 에게는 내 차례로 보인다
        self.assertTrue(g.serialize_for("c")["turn"]["is_you"])   # 같은 팀 c 도 마찬가지
        self.assertFalse(g.serialize_for("b")["turn"]["is_you"])
        ok, err = g.throw("c")      # 팀원 아무나 자기 팀 차례에 던질 수 있다
        self.assertTrue(ok, err)
        ok, err = g.throw("b")      # 상대 팀은 못 던진다
        self.assertFalse(ok)
        opt = g.serialize_for("c")["legal_moves"][0]["options"][0]
        ok, err = g.move("c", 0, opt["piece_id"])
        self.assertTrue(ok, err)
        v = g.serialize_for("a")
        self.assertEqual(v["turn"]["name"], "홍팀")     # 차례가 홍팀으로 넘어감
        self.assertEqual(len(v["owners"]), 2)
        self.assertEqual(v["owners"][0]["members"], ["수환", "진우"])

    # ---- 확률 분포
    def test_yut_probabilities(self):
        import random
        rng = random.Random(20261225)
        counts = {}
        n = 32000
        for _ in range(n):
            res, _sticks = roll_sticks(rng)
            counts[res] = counts.get(res, 0) + 1
        expected = {"do": 3 / 16, "gae": 6 / 16, "geol": 4 / 16, "yut": 1 / 16, "mo": 1 / 16, "backdo": 1 / 16}
        for k, p in expected.items():
            self.assertAlmostEqual(counts.get(k, 0) / n, p, delta=0.015, msg=k)
        self.assertEqual(sum(STEPS.values()), 15)


# ============================================================ 3. 초성퀴즈
class TestChosung(unittest.TestCase):
    def test_word_bank(self):
        self.assertGreaterEqual(len(WORDS), 120)
        words = [w["word"] for w in WORDS]
        self.assertEqual(len(words), len(set(words)), "단어 중복 없음")
        cats = {}
        for w in WORDS:
            cats[w["category"]] = cats.get(w["category"], 0) + 1
            self.assertTrue(w["hint"])
            self.assertEqual(len(chosung_of(w["word"])), len(w["word"]), w["word"])
        self.assertEqual(len(cats), 5)
        for c, n in cats.items():
            self.assertGreaterEqual(n, 20, c)
        self.assertEqual(chosung_of("비빔밥"), "ㅂㅂㅂ")
        self.assertEqual(chosung_of("김밥"), "ㄱㅂ")

    def test_round_flow(self):
        g = ChosungGame(P2, {"rounds": 2}, host_id="a", word_order=["비빔밥", "김밥"])
        self.assertEqual(g.phase, "await_round")
        ok, err = g.apply("b", "next_round")   # 첫 문제는 아무나? await_round 에서도 참가자는 열 수 있다
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "playing")
        self.assertEqual(g.round_no, 1)

        # 진행 중에는 정답·힌트가 절대 새지 않는다
        for viewer in ("a", "b"):
            v = g.serialize_for(viewer)
            dump = json.dumps(v, ensure_ascii=False)
            self.assertIsNone(v["answer"])
            self.assertIsNone(v["hint"])
            self.assertNotIn("비빔밥", dump)
            self.assertEqual(v["chosung"], "ㅂㅂㅂ")
            self.assertEqual(v["category"], "음식")

        # 오답
        ok, _ = g.apply("b", "submit_guess", {"text": "불고기"})
        self.assertTrue(ok)
        v = g.serialize_for("a")
        self.assertEqual(v["guesses"][-1]["text"], "불고기")
        self.assertFalse(v["guesses"][-1]["correct"])
        self.assertEqual(g.scores["b"], 0)
        self.assertEqual(g.phase, "playing")

        # 힌트는 방장만
        ok, _ = g.apply("b", "hint")
        self.assertFalse(ok)
        ok, _ = g.apply("a", "hint")
        self.assertTrue(ok)
        v = g.serialize_for("b")
        self.assertTrue(v["hint_revealed"])
        self.assertIsNotNone(v["hint"])
        self.assertEqual(v["length"], 3)
        self.assertIsNone(v["answer"])

        # 정답 → +1점, 공개
        ok, _ = g.apply("b", "submit_guess", {"text": " 비빔밥! "})
        self.assertTrue(ok)
        self.assertEqual(g.phase, "solved")
        self.assertEqual(g.scores["b"], 1)
        v = g.serialize_for("a")
        self.assertEqual(v["answer"], "비빔밥")
        self.assertEqual(v["solved"]["by"], "b")
        self.assertFalse(v["solved"]["is_you"])
        self.assertTrue(g.serialize_for("b")["solved"]["is_you"])
        # 정답 뒤에는 추가 제출 거부
        ok, _ = g.apply("a", "submit_guess", {"text": "비빔밥"})
        self.assertFalse(ok)

        # 다음 문제
        ok, err = g.apply("a", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.round_no, 2)
        self.assertEqual(g.phase, "playing")
        self.assertEqual(g.serialize_for("a")["chosung"], "ㄱㅂ")

        ok, _ = g.apply("a", "submit_guess", {"text": "김밥"})
        self.assertTrue(ok)
        self.assertEqual(g.scores["a"], 1)
        ok, err = g.apply("a", "next_round")   # 마지막 문제 → 끝
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertEqual(set(g.winners), {"a", "b"})
        self.assertTrue(g.serialize_for("b")["finished"])

    def test_skip_and_auto_advance(self):
        g = ChosungGame(P2, {"rounds": 3, "auto_advance": 0.05}, host_id="a",
                        word_order=["사과", "포도", "귤"])
        g.apply("a", "next_round")
        ok, _ = g.apply("b", "skip")
        self.assertFalse(ok)             # 건너뛰기는 방장만
        ok, _ = g.apply("a", "skip")
        self.assertTrue(ok)
        self.assertEqual(g.phase, "revealed")
        self.assertEqual(g.serialize_for("b")["answer"], "사과")
        ok, _ = g.apply("a", "next_round")
        self.assertEqual(g.round_no, 2)
        g.apply("b", "submit_guess", {"text": "포도"})
        self.assertEqual(g.phase, "solved")
        time.sleep(0.08)
        self.assertTrue(g.tick())
        self.assertEqual(g.round_no, 3)
        self.assertEqual(g.phase, "playing")


# ============================================================ 4. 맞고
def craft_deck(p1=None, p2=None, floor=None, flips=None):
    """테스트용 48장 배열: [p1 10장][p2 10장][floor 8장][더미 20장(뒤집을 순서대로)].

    시나리오에 명시한 달은 바닥 채우기에서 피하고, 바닥에는 달마다 한 장씩만 깐다.
    """
    p1 = list(p1 or [])
    p2 = list(p2 or [])
    floor = list(floor or [])
    flips = list(flips or [])
    used = set(p1 + p2 + floor + flips)
    assert len(used) == len(p1) + len(p2) + len(floor) + len(flips), "중복 카드"
    rest = [c for c in ALL_CARD_IDS if c not in used]
    explicit_months = {CARD_BY_ID[c]["month"] for c in (p1 + p2 + floor + flips)}

    fill_floor = []
    for c in list(rest):
        m = CARD_BY_ID[c]["month"]
        if m in explicit_months:
            continue
        if any(CARD_BY_ID[x]["month"] == m for x in floor + fill_floor):
            continue
        fill_floor.append(c)
        rest.remove(c)
        if len(floor) + len(fill_floor) >= 8:
            break
    floor = floor + fill_floor
    while len(floor) < 8:
        floor.append(rest.pop(0))

    def take(n):
        out = rest[:n]
        del rest[:n]
        return out

    p1 = p1 + take(10 - len(p1))
    p2 = p2 + take(10 - len(p2))
    flips = flips + take(20 - len(flips))
    return p1 + p2 + floor + flips


def pick_playable(g, pid):
    for cid in g.hands[pid]:
        m = CARD_BY_ID[cid]["month"]
        cnt = sum(1 for f in g.floor if CARD_BY_ID[f]["month"] == m)
        if cnt <= 1:
            return cid
    return g.hands[pid][0]


class TestMatgoDeckAndScoring(unittest.TestCase):
    def test_deck_48_unique(self):
        self.assertEqual(len(ALL_CARDS), 48)
        self.assertEqual(len({c["id"] for c in ALL_CARDS}), 48)
        by_month = {}
        for c in ALL_CARDS:
            by_month.setdefault(c["month"], []).append(c)
        self.assertEqual(sorted(by_month), list(range(1, 13)))
        for m, cs in by_month.items():
            self.assertEqual(len(cs), 4, m)
        kinds = {}
        for c in ALL_CARDS:
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        self.assertEqual(kinds, {"gwang": 5, "yeol": 9, "tti": 10, "pi": 22, "ssangpi": 2})
        # 단 구성: 홍단 1·2·3, 청단 6·9·10, 초단 4·5·7
        dan = {c["dan"]: [] for c in ALL_CARDS if c["kind"] == "tti" and c["dan"]}
        for c in ALL_CARDS:
            if c["kind"] == "tti" and c["dan"]:
                dan[c["dan"]].append(c["month"])
        self.assertEqual({k: sorted(v) for k, v in dan.items()},
                         {"hong": [1, 2, 3], "cheong": [6, 9, 10], "cho": [4, 5, 7]})
        godeuri = sorted(c["month"] for c in ALL_CARDS if c["godeuri"])
        self.assertEqual(godeuri, [2, 4, 8])
        junkin = [c for c in ALL_CARDS if c["junkin"]]
        self.assertEqual(len(junkin), 1)
        self.assertEqual(junkin[0]["month"], 9)

    def test_score_gwang(self):
        g = lambda ids: score_breakdown([CARD_BY_ID[i] for i in ids])
        self.assertEqual(g(["1-0", "3-0", "8-0"])["total"], 3)                 # 삼광 3점
        self.assertEqual(g(["1-0", "3-0", "12-0"])["total"], 2)                # 비삼광 2점
        self.assertEqual(g(["1-0", "3-0", "8-0", "11-0"])["total"], 4)         # 4광 4점
        self.assertEqual(g(["1-0", "3-0", "8-0", "11-0", "12-0"])["total"], 15)  # 5광 15점
        self.assertEqual(g(["1-0", "3-0"])["total"], 0)

    def test_score_tti_and_dan(self):
        g = lambda ids: score_breakdown([CARD_BY_ID[i] for i in ids])
        b = g(["1-1", "2-1", "3-1"])          # 홍단 3장
        self.assertEqual(b["tti"], 3)
        self.assertEqual(b["dans"], ["홍단"])
        self.assertEqual(b["total"], 3)
        b = g(["4-1", "5-1", "7-1"])          # 초단
        self.assertEqual(b["dans"], ["초단"])
        self.assertEqual(b["total"], 3)
        b = g(["6-1", "9-1", "10-1"])         # 청단
        self.assertEqual(b["dans"], ["청단"])
        self.assertEqual(b["total"], 3)
        # 띠 5장: 장수 점수 1 + 단 3 = 4
        b = g(["1-1", "2-1", "3-1", "4-1", "5-1"])
        self.assertEqual(b["tti_count"], 5)
        self.assertEqual(b["tti"], 4)
        # 12월 비 띠는 단에 들어가지 않지만 띠 장수에는 들어간다
        b = g(["12-2"])
        self.assertEqual(b["tti_count"], 1)
        self.assertEqual(b["tti"], 0)
        b = g(["1-1", "2-1", "3-1", "12-2"])
        self.assertEqual(b["tti_count"], 4)
        self.assertEqual(b["tti"], 3)

    def test_score_yeol_godeuri_meong(self):
        g = lambda ids, jp=False: score_breakdown([CARD_BY_ID[i] for i in ids], jp)
        b = g(["2-0", "4-0", "8-1"])          # 고도리 (2·4·8월 새)
        self.assertTrue(b["godeuri"])
        self.assertEqual(b["yeol"], 5)
        self.assertEqual(b["total"], 5)
        b = g(["2-0", "4-0", "8-1", "5-0", "6-0"])   # 열끗 5장 = 1 + 고도리 5 = 6
        self.assertEqual(b["yeol_count"], 5)
        self.assertEqual(b["yeol"], 6)
        b = g(["2-0", "4-0", "8-1", "5-0", "6-0", "7-0", "10-0"])   # 7장 → 멍따
        self.assertTrue(b["meong"])
        self.assertEqual(b["yeol_count"], 7)
        self.assertEqual(b["yeol"], 3 + 5)     # 7-4 = 3 + 고도리 5

    def test_score_pi_and_junkin(self):
        g = lambda ids, junkin_as_pi=False: score_breakdown([CARD_BY_ID[i] for i in ids], junkin_as_pi)
        pi8 = ["1-2", "1-3", "2-2", "2-3", "3-2", "3-3", "4-2", "4-3"]   # 홑피 8장
        self.assertEqual(g(pi8)["total"], 0)
        self.assertEqual(g(pi8 + ["5-2", "5-3"])["total"], 1)             # 10장 → 1점
        self.assertEqual(g(pi8 + ["5-2", "5-3", "6-2"])["total"], 2)      # 11장 → 2점
        # 쌍피는 2장으로 계산: 쌍피 1 + 홑피 8 = 10 → 1점
        b = g(pi8 + ["11-1"])
        self.assertEqual(b["pi_count"], 10)
        self.assertEqual(b["total"], 1)
        # 국진(9월 열끗)을 쌍피로: 열끗 0장, 피 +2
        b = g(pi8 + ["9-0"], junkin_as_pi=True)
        self.assertEqual(b["pi_count"], 10)
        self.assertEqual(b["total"], 1)
        self.assertEqual(b["yeol_count"], 0)
        b2 = g(pi8 + ["9-0"], junkin_as_pi=False)   # 안 바꾸면 열끗 1장 → 0점
        self.assertEqual(b2["total"], 0)
        self.assertEqual(b2["yeol_count"], 1)

    def test_score_mixed(self):
        ids = ["1-0", "3-0", "8-0", "1-1", "2-1", "3-1", "2-0", "4-0", "8-1"]  # 삼광3 + 홍단3 + 고도리5
        b = score_breakdown([CARD_BY_ID[i] for i in ids])
        self.assertEqual((b["gwang"], b["tti"], b["yeol"]), (3, 3, 5))
        self.assertEqual(b["total"], 11)


class TestMatgoEngine(unittest.TestCase):
    def test_deal_and_secrecy(self):
        g = MatgoGame(P2)
        self.assertEqual(len(g.hands["a"]), 10)
        self.assertEqual(len(g.hands["b"]), 10)
        self.assertEqual(len(g.floor), 8)
        self.assertEqual(len(g.deck), 20)
        all_ids = g.hands["a"] + g.hands["b"] + g.floor + g.deck
        self.assertEqual(len(all_ids), 48)
        self.assertEqual(len(set(all_ids)), 48)
        # 바닥 같은 달 3장 이상 / 손에 같은 달 4장(총통) 없음
        from collections import Counter
        for grp, lim in ((g.floor, 2), (g.hands["a"], 3), (g.hands["b"], 3)):
            self.assertLessEqual(max(Counter(CARD_BY_ID[c]["month"] for c in grp).values()), lim)

        va = g.serialize_for("a")
        vb = g.serialize_for("b")
        for view, me, opp in ((va, "a", "b"), (vb, "b", "a")):
            dump = json.dumps(view, ensure_ascii=False)
            ids_in_view = set(re.findall(r'"(\d{1,2}-\d)"', dump))
            self.assertFalse(ids_in_view & set(g.hands[opp]), "상대 손패가 샜다")
            self.assertFalse(ids_in_view & set(g.deck), "더미 순서가 샜다")
            self.assertTrue(set(g.floor) <= ids_in_view)
            self.assertEqual({c["id"] for c in view["your_hand"]}, set(g.hands[me]))
            opp_seat = [s for s in view["seats"] if not s["is_you"]][0]
            self.assertNotIn("hand", opp_seat)
            self.assertNotIn("deck", view)
            self.assertEqual(view["deck_count"], 20)

    def test_match_and_capture(self):
        deck = craft_deck(p1=["1-2"], p2=["5-2"], floor=["1-3", "5-3"], flips=["7-2"])
        g = MatgoGame(P2, deck_order=deck)
        g.hands = {"a": ["1-2", "3-2"], "b": ["5-2", "4-2"]}
        g.floor = ["1-3", "5-3"]
        g.deck = list(reversed(["7-2", "3-3", "10-2"]))
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertIn("1-2", g.captured["a"])
        self.assertIn("1-3", g.captured["a"])
        self.assertNotIn("1-3", g.floor)
        # 뒤집은 7월은 바닥에 깔린다
        self.assertIn("7-2", g.floor)
        self.assertEqual(g.turn, 1)

        # b 차례: 5월 패로 바닥 5-3 먹기
        ok, err = g.apply("b", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertIn("5-3", g.captured["b"])
        self.assertIn("5-2", g.captured["b"])
        self.assertEqual(g.turn, 0)

    def test_two_floor_matches_need_target(self):
        deck = craft_deck(p1=["3-0"], p2=["6-2"], floor=["3-2", "3-3"], flips=["8-2"])
        g = MatgoGame(P2, deck_order=deck)
        ok, err = g.apply("a", "play_card", {"card_id": "3-0"})
        self.assertFalse(ok)   # 두 장 중 어느 것을 가져올지 골라야 한다
        self.assertIn("골라", err)
        ok, err = g.apply("a", "play_card", {"card_id": "3-0", "target_id": "3-3"})
        self.assertTrue(ok, err)
        self.assertIn("3-0", g.captured["a"])
        self.assertIn("3-3", g.captured["a"])
        self.assertNotIn("3-2", g.captured["a"])   # 다른 한 장은 바닥에 남는다
        self.assertIn("3-2", g.floor)

    def test_jjok(self):
        deck = craft_deck(p1=["4-0"], p2=["6-2"], floor=["9-2"], flips=["4-2"])   # 낸 4월, 뒤집은 4월
        g = MatgoGame(P2, deck_order=deck)
        g.captured["b"] = ["7-2"]  # 상대가 피를 먹고 있어야 뺏기가 보인다
        ok, err = g.apply("a", "play_card", {"card_id": "4-0"})
        self.assertTrue(ok, err)
        self.assertIn("4-0", g.captured["a"])
        self.assertIn("4-2", g.captured["a"])
        self.assertIn("7-2", g.captured["a"])       # 쪽 → 피 1장 뺏기
        self.assertNotIn("7-2", g.captured["b"])

    def test_ttadak(self):
        deck = craft_deck(p1=["6-0"], p2=["9-2"], floor=["6-2", "6-3"], flips=["6-1"])
        g = MatgoGame(P2, deck_order=deck)
        ok, err = g.apply("a", "play_card", {"card_id": "6-0", "target_id": "6-3"})
        self.assertTrue(ok, err)
        got = set(g.captured["a"])
        self.assertTrue({"6-0", "6-2", "6-3", "6-1"} <= got, got)  # 따닥 → 4장 모두
        self.assertFalse([f for f in g.floor if CARD_BY_ID[f]["month"] == 6])

    def test_ppeok_then_take(self):
        # a: 1월 패(1-2) 냄, 바닥에 1-3, 뒤집은 패도 1-1 → 뻑(3장 바닥에 쌓임)
        deck = craft_deck(p1=["1-2"], p2=["1-0"], floor=["1-3"], flips=["1-1", "9-2"])
        g = MatgoGame(P2, deck_order=deck)
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(sorted(c for c in g.floor if CARD_BY_ID[c]["month"] == 1), sorted(["1-1", "1-2", "1-3"]))
        self.assertNotIn("1-2", g.captured["a"])    # 뻑은 아무도 못 가진다
        self.assertEqual(g.turn, 1)
        # b 가 1월 마지막 패(1-0)를 내면 4장 모두 획득
        ok, err = g.apply("b", "play_card", {"card_id": "1-0"})
        self.assertTrue(ok, err)
        got = {c for c in g.captured["b"] if CARD_BY_ID[c]["month"] == 1}
        self.assertEqual(len(got), 4)

    def test_sweep_steals_pi(self):
        deck = craft_deck(p1=["1-2"], p2=["9-2"], floor=["1-3", "7-2"], flips=["7-3"])
        g = MatgoGame(P2, deck_order=deck)
        g.hands = {"a": ["1-2", "2-2"], "b": ["9-2", "3-2"]}
        g.floor = ["1-3", "7-2"]
        g.deck = list(reversed(["7-3", "5-2"]))
        g.captured["b"] = ["6-2"]
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.floor, [])                     # 바닥이 비었다 → 쓸
        self.assertIn("6-2", g.captured["a"])             # 피 1장 뺏기
        self.assertNotIn("6-2", g.captured["b"])

    def test_junkin_convert(self):
        deck = craft_deck(p1=["2-2"], p2=["3-2"], floor=["8-2"], flips=["10-2"])
        g = MatgoGame(P2, deck_order=deck)
        g.captured["a"] = ["9-0"]
        ok, err = g.apply("a", "convert_junkin")
        self.assertTrue(ok, err)
        self.assertTrue(g.junkin_pi["a"])
        ok, err = g.apply("a", "convert_junkin")
        self.assertFalse(ok)
        self.assertEqual(g.serialize_for("a")["seats"][0]["score"]["pi_count"], 2)
        self.assertEqual(g.serialize_for("a")["seats"][0]["score"]["yeol_count"], 0)

    def test_shake_and_bomb(self):
        # 흔들기: 6월 3장, 바닥에 6월 없음
        deck = craft_deck(p1=["6-0", "6-1", "6-2"], p2=["3-2"], floor=["8-2"], flips=["10-2"])
        g = MatgoGame(P2, deck_order=deck)
        g.hands = {"a": ["6-0", "6-1", "6-2", "2-2"], "b": ["3-2", "4-2"]}
        g.floor = ["8-2"]
        g.deck = list(reversed(["10-2", "11-2"]))
        v = g.serialize_for("a")
        self.assertIn(6, v["can_shake"])
        self.assertNotIn(6, v["can_bomb"])
        ok, err = g.apply("a", "play_card", {"card_id": "6-0", "shake": True})
        self.assertTrue(ok, err)
        self.assertEqual(g.shake_count["a"], 1)

        # 폭탄: 5월 3장, 바닥에 5월 1장
        deck = craft_deck(p1=["5-0", "5-1", "5-2"], p2=["3-2"], floor=["5-3"], flips=["10-2"])
        g = MatgoGame(P2, deck_order=deck)
        g.hands = {"a": ["5-0", "5-1", "5-2", "2-2"], "b": ["3-2", "4-2"]}
        g.floor = ["5-3", "8-2"]
        g.deck = list(reversed(["10-2", "11-2"]))
        v = g.serialize_for("a")
        self.assertIn(5, v["can_bomb"])
        self.assertNotIn(5, v["can_shake"])
        ok, err = g.apply("a", "bomb", {"month": 5})
        self.assertTrue(ok, err)
        self.assertEqual(len([c for c in g.captured["a"] if CARD_BY_ID[c]["month"] == 5]), 4)
        self.assertEqual(g.shake_count["a"], 1)
        self.assertEqual(g.free_flips["a"], 2)
        self.assertEqual(g.free_flips["b"], 0)

    def test_go_stop_scoring_and_multipliers(self):
        deck = craft_deck(p1=["9-0"], p2=["2-0"], floor=["5-2"], flips=["6-2"])
        g = MatgoGame(P2, deck_order=deck)
        g.hands = {"a": ["9-0", "3-2", "4-2"], "b": ["2-0", "7-2"]}
        g.floor = ["5-2", "8-2"]
        g.deck = list(reversed(["6-2", "10-2", "11-2"]))
        # a 가 4광(4점) + 홍단(3점) = 7점
        g.captured["a"] = ["1-0", "3-0", "8-0", "11-0", "1-1", "2-1", "3-1"]
        ok, err = g.apply("a", "play_card", {"card_id": "9-0"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "await_decision")
        v = g.serialize_for("a")
        self.assertTrue(v["decision"]["is_you"])
        self.assertEqual(v["decision"]["base"], 7)
        self.assertFalse(g.serialize_for("b")["decision"]["is_you"])

        # 상대는 고/스톱을 대신 눌러줄 수 없다
        ok, _ = g.apply("b", "stop")
        self.assertFalse(ok)

        ok, err = g.apply("a", "go")
        self.assertTrue(ok, err)
        self.assertEqual(g.go_count["a"], 1)
        self.assertEqual(g.last_go_base["a"], 7)
        self.assertEqual(g.turn, 1)

        # b 차례 진행 → 다시 a 차례
        card_b = pick_playable(g, "b")
        ok, err = g.apply("b", "play_card", {"card_id": card_b})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 0)
        self.assertEqual(g.phase, "play")   # 7점이라도 직전 고(7점)보다 높아야 다시 결정 가능

        # a 가 비광을 얻어 5광(15점) + 홍단(3점) = 18점
        g.captured["a"].append("12-0")
        card_a = pick_playable(g, "a")
        ok, err = g.apply("a", "play_card", {"card_id": card_a})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "await_decision")
        ok, err = g.apply("a", "stop")
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        res = g.result
        self.assertEqual(res["winner"], "a")
        self.assertEqual(res["breakdown"]["total"], 18)
        self.assertEqual(res["go_bonus"], 1)
        self.assertEqual(res["subtotal"], 19)
        labels = [m["label"] for m in res["multipliers"]]
        self.assertTrue(any("광박" in l for l in labels), labels)   # b 광 0장 → 광박 ×2
        self.assertEqual(res["multiplier"], 2)
        self.assertEqual(res["total"], 38)
        v = g.serialize_for("a")
        self.assertTrue(v["result"]["is_you_winner"])
        self.assertFalse(g.serialize_for("b")["result"]["is_you_winner"])

        # 다음 판 → 선은 승자(a, 자리 0), 새 판 시작
        ok, err = g.apply("a", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.round_no, 2)
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.go_count["a"], 0)

    def test_pibak_and_meong_and_gobak(self):
        g = MatgoGame(P2, deck_order=craft_deck())
        # 승자 a: 피 10장 이상(피 점수 있음) + 열끗 7장(멍따) ; 패자 b: 피 3장, 광 0장, 1고 했음
        a_cards = ["1-2", "1-3", "2-2", "2-3", "3-2", "3-3", "4-2", "4-3", "5-2", "5-3",  # 홑피 10장
                   "1-0", "3-0", "8-0",                                                   # 삼광 3점
                   "2-0", "4-0", "8-1", "5-0", "6-0", "7-0", "10-0"]                        # 열끗 7장(고도리 포함)
        b_cards = ["6-2", "6-3", "7-2", "7-3"]                                           # 피 4장
        g.captured = {"a": a_cards, "b": b_cards}
        g.go_count = {"a": 0, "b": 1}
        res = g._compute_result("a")
        labels = [m["label"] for m in res["multipliers"]]
        self.assertTrue(any("멍따" in l for l in labels), labels)
        self.assertTrue(any("피박" in l for l in labels), labels)
        self.assertTrue(any("광박" in l for l in labels), labels)
        self.assertTrue(any("고박" in l for l in labels), labels)
        base = res["breakdown"]["total"]
        self.assertEqual(res["multiplier"], 16)   # 멍따 × 피박 × 광박 × 고박
        self.assertEqual(res["total"], base * 16)

        # 피 0장인 상대는 피박 면제
        g.captured["b"] = []
        res2 = g._compute_result("a")
        self.assertFalse(any("피박" in m["label"] for m in res2["multipliers"]))

    def test_nagari_and_double_next_round(self):
        g = MatgoGame(P2, deck_order=craft_deck())
        g.deck = []
        g.hands = {"a": ["1-2"], "b": []}
        g.captured = {"a": [], "b": []}
        g.floor = ["9-2"]
        g.turn = 0
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertIsNone(g.winner)
        self.assertEqual(g.result["reason"], "draw")
        self.assertEqual(g.round_mult, 1)
        ok, err = g.apply("b", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.round_no, 2)
        self.assertEqual(g.round_mult, 2)        # 나가리 이월 ×2
        self.assertEqual(g.turn, 0)              # 나가리면 선 유지

    def test_last_turn_auto_stop(self):
        g = MatgoGame(P2, deck_order=craft_deck())
        g.deck = ["2-0"]
        g.hands = {"a": [], "b": ["5-2"]}
        g.captured = {"a": [], "b": ["1-0", "3-0", "8-0", "11-0", "1-1", "2-1", "3-1"]}  # 7점
        g.floor = ["9-2"]
        g.turn = 1
        ok, err = g.apply("b", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertEqual(g.winner, "b")
        self.assertEqual(g.result["reason"], "auto_stop")
        self.assertEqual(g.result["breakdown"]["total"], 7)


# ============================================================ 5. 정적 파일
class TestStaticAssets(unittest.TestCase):
    def test_pages_and_assets(self):
        c = app_module.app.test_client()
        r = c.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        for needle in ("우리 가족 게임방", "style.css", "app.js", "viewport"):
            self.assertIn(needle, html)
        r2 = c.get("/?room=TEST")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_data(as_text=True), html)

        r = c.get("/style.css")
        self.assertEqual(r.status_code, 200)
        css = r.get_data(as_text=True)
        self.assertGreater(len(css), 2000)
        self.assertIn("safe-area-inset", css)

        r = c.get("/app.js")
        self.assertEqual(r.status_code, 200)
        js = r.get_data(as_text=True)
        self.assertGreater(len(js), 20000)
        # 외부 CDN 의존 없음
        self.assertNotIn("cdn.", js.lower())
        self.assertNotIn("https://", js)
        self.assertNotIn("http://", js)
        self.assertIn("SoundManager", js)

        # 오디오 파일 서빙 확인
        r = c.get("/audio/yut_do.mp3")
        self.assertIn(r.status_code, (200, 206))
        self.assertTrue(r.mimetype in ("audio/mpeg", "audio/mp3"))
        r.close()

    def test_app_js_parses_with_quickjs_if_available(self):
        """quickjs 파이썬 패키지가 있으면 app.js 전체 문법을 정식으로 검사한다 (없으면 생략)."""
        for path in ("/workspace/.tmp/jsrt", os.path.join(ROOT, ".tmp", "jsrt")):
            if os.path.isdir(path) and path not in sys.path:
                sys.path.insert(0, path)
        try:
            import quickjs  # type: ignore
        except Exception:
            self.skipTest("quickjs 미설치 — JS 정식 파서 검증 생략")
        src = open(os.path.join(ROOT, "public", "app.js"), encoding="utf-8").read()
        ctx = quickjs.Context()
        ctx.eval("(function(){\n" + src + "\n})")   # 문법 오류가 있으면 예외

    def test_js_balanced_syntax_heuristics(self):
        js = open(os.path.join(ROOT, "public", "app.js"), encoding="utf-8").read()
        # 문자열·주석·정규식을 제거한 뒤 괄호 짝이 맞는지 대략 검사
        stripped = _strip_js(js)
        for op, cl in (("{", "}"), ("(", ")"), ("[", "]")):
            self.assertEqual(stripped.count(op), stripped.count(cl),
                             f"JS 괄호 불일치 {op}{cl}: {stripped.count(op)} vs {stripped.count(cl)}")


def _strip_js(src):
    """주석·문자열·정규식·템플릿 글자를 지운 JS 소스 (괄호 짝 검사용)."""
    out = []
    i, n = 0, len(src)
    mode = "code"  # code | tpl | line | block | squote | dquote | regex
    tpl_expr_depth = []
    prev_sig = ""
    in_class = False
    while i < n:
        ch = src[i]
        nx = src[i + 1] if i + 1 < n else ""
        if mode == "line":
            if ch == "\n":
                mode = "code"
                out.append("\n")
            i += 1
            continue
        if mode == "block":
            if ch == "*" and nx == "/":
                mode = "code"
                i += 2
                continue
            i += 1
            continue
        if mode == "tpl":
            if ch == "\\":
                i += 2
                continue
            if ch == "`":
                mode = "code"
                prev_sig = "`"
                i += 1
                continue
            if ch == "$" and nx == "{":
                out.append("{")
                tpl_expr_depth.append(0)
                mode = "code"
                prev_sig = "{"
                i += 2
                continue
            i += 1
            continue
        if mode in ("squote", "dquote"):
            if ch == "\\":
                i += 2
                continue
            if (mode == "squote" and ch == "'") or (mode == "dquote" and ch == '"'):
                mode = "code"
                prev_sig = '"'
            i += 1
            continue
        if mode == "regex":
            if ch == "\\":
                i += 2
                continue
            if ch == "[":
                in_class = True
            elif ch == "]":
                in_class = False
            elif ch == "/" and not in_class:
                mode = "code"
                prev_sig = "/"
            i += 1
            continue
        # ---- code mode
        if ch == "/" and nx == "/":
            mode = "line"
            i += 2
            continue
        if ch == "/" and nx == "*":
            mode = "block"
            i += 2
            continue
        if ch == "/" and prev_sig in "(,=:[!&|?{};+-*%<>~^":
            mode = "regex"
            in_class = False
            i += 1
            continue
        if ch == "'":
            mode = "squote"
            i += 1
            continue
        if ch == '"':
            mode = "dquote"
            i += 1
            continue
        if ch == "`":
            mode = "tpl"
            i += 1
            continue
        if ch == "{" and tpl_expr_depth:
            tpl_expr_depth[-1] += 1
        if ch == "}" and tpl_expr_depth:
            if tpl_expr_depth[-1] == 0:
                tpl_expr_depth.pop()
                out.append("}")
                mode = "tpl"
                i += 1
                continue
            tpl_expr_depth[-1] -= 1
        out.append(ch)
        if not ch.isspace():
            prev_sig = ch
        i += 1
    return "".join(out)


# ============================================================ 6. 실제 서버 기동
class TestServerStartup(unittest.TestCase):
    def test_server_on_free_port(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        env = os.environ.copy()
        env["PORT"] = str(port)
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            base = f"http://127.0.0.1:{port}"
            health = None
            for _ in range(80):
                if proc.poll() is not None:
                    out = proc.stdout.read().decode("utf-8", "replace")
                    self.fail("서버가 일찍 종료됨:\n" + out)
                try:
                    with urllib.request.urlopen(base + "/healthz", timeout=1) as resp:
                        health = json.loads(resp.read().decode("utf-8"))
                    break
                except Exception:
                    time.sleep(0.15)
            self.assertIsNotNone(health, "healthz 응답 없음")
            self.assertTrue(health["ok"])
            self.assertIn("yut", health["games"])
            self.assertIn("chosung", health["games"])
            self.assertIn("matgo", health["games"])

            with urllib.request.urlopen(base + "/", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("우리 가족 게임방", resp.read().decode("utf-8"))

            req = urllib.request.Request(base + "/api/rooms", method="POST",
                                         data=json.dumps({"name": "수환", "game": "yut"}).encode("utf-8"),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(d["ok"])
            self.assertEqual(len(d["code"]), 4)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
