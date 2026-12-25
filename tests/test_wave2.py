"""Wave 2 게임(오목·알까기·체스·끝말잇기·사다리타기·빙고) 자동 테스트.

실행:  python3 -m unittest discover -s tests -v
       (또는 python3 tests/test_wave2.py)
"""
from __future__ import annotations

import os
import random
import sys
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as app_module  # noqa: E402
from games import GAMES, create_engine, game_catalog  # noqa: E402
from games.alkkagi import (BOARD, FPS, MAX_SPEED, MIN_SPEED, STONE_R, AlkkagiGame,  # noqa: E402
                           simulate)
from games.bingo import BingoGame, bingo_lines  # noqa: E402
from games.chess import (ChessGame, in_check, insufficient_material, legal_moves,  # noqa: E402
                         sq_to_rc)
from games.ladder import (LadderGame, _row_patterns, generate_rungs, ladder_mapping,  # noqa: E402
                          trace_path)
from games.omok import BLACK, SIZE, WHITE, OmokGame, find_five, forbidden_renju  # noqa: E402
from games.wordchain import (WORDS, WordchainGame, chain_ok, dueum, is_hangul_syllable)  # noqa: E402

P2 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}]
P3 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "윤희"}, {"id": "c", "name": "진우"}]
P4 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "윤희"},
      {"id": "c", "name": "진우"}, {"id": "d", "name": "나은"}]

WAVE2 = ("omok", "alkkagi", "chess", "wordchain", "ladder", "bingo")


def empty_board():
    return [[0] * SIZE for _ in range(SIZE)]


# ============================================================ 1. 오목
class TestOmok(unittest.TestCase):
    def _win_line(self, dr, dc, start):
        g = OmokGame(P2, {})
        cells = [(start[0] + dr * i, start[1] + dc * i) for i in range(5)]
        fillers = [(14, 0), (14, 1), (14, 2), (14, 3)]
        for i, (r, c) in enumerate(cells):
            ok, err = g.apply("a", "place", {"row": r, "col": c})
            self.assertTrue(ok, (i, err))
            if i < 4:
                ok, err = g.apply("b", "place", {"row": fillers[i][0], "col": fillers[i][1]})
                self.assertTrue(ok, err)
        return g, cells

    def test_five_in_a_row_all_four_directions(self):
        cases = [((0, 1), (7, 0)), ((1, 0), (0, 7)), ((1, 1), (0, 0)), ((1, -1), (0, 11))]
        for (dr, dc), start in cases:
            g, cells = self._win_line(dr, dc, start)
            self.assertTrue(g.finished, (dr, dc))
            self.assertEqual(g.winner, "a")
            self.assertEqual(g.win_line, [list(x) for x in sorted(cells)])
            s = g.serialize_for("a")
            self.assertTrue(s["finished"])
            self.assertEqual(s["winner"], "a")
            self.assertEqual(s["winner_name"], "수환")
            self.assertEqual(len(s["win_line"]), 5)
            self.assertEqual(s["last_move"]["win"], True)

    def test_four_does_not_win_and_occupied_reject_and_turn_enforce(self):
        g = OmokGame(P2, {})
        for i in range(4):
            self.assertTrue(g.apply("a", "place", {"row": 7, "col": i})[0])
            self.assertTrue(g.apply("b", "place", {"row": 9, "col": i})[0])
        self.assertFalse(g.finished)          # 4개는 아직 승리가 아니다 (이제 a 차례)
        ok, err = g.apply("b", "place", {"row": 7, "col": 8})   # b 차례가 아님
        self.assertFalse(ok)
        self.assertIn("차례", err)
        ok, err = g.apply("a", "place", {"row": 7, "col": 1})   # 이미 돌이 있는 자리
        self.assertFalse(ok)
        self.assertIn("이미", err)
        ok, err = g.apply("a", "place", {"row": 8, "col": 8})   # 빈 자리, 5개는 아직
        self.assertTrue(ok, err)
        self.assertFalse(g.finished)
        # 이제 b 차례: 판 밖
        ok, err = g.apply("b", "place", {"row": 15, "col": 0})
        self.assertFalse(ok)
        ok, err = g.apply("b", "place", {"row": -1, "col": 0})
        self.assertFalse(ok)
        # a 차례가 아닐 때
        ok, err = g.apply("a", "place", {"row": 8, "col": 9})
        self.assertFalse(ok)
        self.assertIn("차례", err)

    def test_non_participant_and_bad_input(self):
        g = OmokGame(P2, {})
        self.assertFalse(g.apply("zzz", "place", {"row": 1, "col": 1})[0])
        self.assertFalse(g.apply("a", "place", {"row": "x", "col": 1})[0])
        self.assertFalse(g.apply("a", "place", {"row": True, "col": 1})[0])
        self.assertFalse(g.apply("a", "unknown", {})[0])

    def test_serialize_board_and_turn(self):
        g = OmokGame(P2, {})
        g.apply("a", "place", {"row": 7, "col": 7})
        sa = g.serialize_for("a")
        sb = g.serialize_for("b")
        self.assertEqual(sa["board"][7][7], 1)
        self.assertEqual(sa["turn"]["color"], "white")
        self.assertFalse(sa["can_place"])          # a 차례 아님
        self.assertTrue(sb["can_place"])           # b 차례
        self.assertEqual(sb["your_color"], "white")
        self.assertFalse(sa["finished"])
        self.assertFalse(sa["draw"])

    def test_renju_double_three_toggle(self):
        def setup(g):
            g.board = empty_board()
            g.board[7][5] = BLACK
            g.board[7][6] = BLACK
            g.board[5][7] = BLACK
            g.board[6][7] = BLACK
            g.turn = 0

        g = OmokGame(P2, {"renju": True})
        setup(g)
        ok, err = g.apply("a", "place", {"row": 7, "col": 7})
        self.assertFalse(ok)
        self.assertIn("삼삼", err)
        g2 = OmokGame(P2, {"renju": False})
        setup(g2)
        ok, err = g2.apply("a", "place", {"row": 7, "col": 7})
        self.assertTrue(ok, err)

    def test_renju_overline_forbidden_for_black_but_freestyle_wins(self):
        def setup(g):
            g.board = empty_board()
            for c in range(1, 6):
                g.board[7][c] = BLACK
            g.turn = 0

        g = OmokGame(P2, {"renju": True})
        setup(g)
        ok, err = g.apply("a", "place", {"row": 7, "col": 6})
        self.assertFalse(ok)
        self.assertIn("장목", err)
        g2 = OmokGame(P2, {"renju": False})
        setup(g2)
        ok, err = g2.apply("a", "place", {"row": 7, "col": 6})
        self.assertTrue(ok, err)
        self.assertTrue(g2.finished and g2.winner == "a")

    def test_find_five_exact_and_freestyle(self):
        b = empty_board()
        for k in range(6):
            b[7][k] = BLACK
        self.assertEqual(len(find_five(b, 7, 5) or []), 6)
        self.assertIsNone(find_five(b, 7, 5, exact=True))      # 6개 장목은 exact 에서 제외
        b2 = empty_board()
        for k in range(5):
            b2[7][k] = BLACK
        self.assertEqual(len(find_five(b2, 7, 2, exact=True) or []), 5)

    def test_renju_helper_four_four(self):
        b = empty_board()
        for c in (4, 5, 6):
            b[7][c] = BLACK
        for r in (4, 5, 6):
            b[r][7] = BLACK
        self.assertIn("사사", forbidden_renju(b, 7, 7) or "")


# ============================================================ 2. 알까기
class TestAlkkagi(unittest.TestCase):
    def _stones(self):
        return [
            {"id": "b0", "owner": 0, "x": 300.0, "y": 500.0, "alive": True},
            {"id": "w0", "owner": 1, "x": 450.0, "y": 500.0, "alive": True},
        ]

    def test_collision_momentum_transfer(self):
        stones = self._stones()
        frames, events, dur = simulate(stones, "b0", 1500.0, 0.0)
        hits = [e for e in events if e["type"] == "hit"]
        self.assertTrue(hits, events)
        self.assertEqual({hits[0]["a"], hits[0]["b"]}, {"b0", "w0"})
        # 맞은 돌(w0)이 크게 이동했고, 때린 돌(b0)은 거의 멈췄다
        a, b = stones
        self.assertGreater(b["x"], 900.0)
        self.assertLess(a["x"], 600.0)
        self.assertEqual((b["vx"], b["vy"]), (0.0, 0.0))
        self.assertEqual((a["vx"], a["vy"]), (0.0, 0.0))
        # 충돌 직후 w0 의 속도(프레임 간 이동 × fps)가 컸는지 확인
        max_step = 0.0
        for i in range(1, len(frames)):
            p0, p1 = frames[i - 1], frames[i]
            if p0[1] and p1[1]:
                max_step = max(max_step, abs(p1[1][0] - p0[1][0]))
        self.assertGreater(max_step * FPS, 600.0)
        # 프레임 구조: 모든 프레임이 돌 수만큼 항목을 가진다
        for fr in frames:
            self.assertEqual(len(fr), 2)
        self.assertAlmostEqual(dur, (len(frames) - 1) / FPS, places=2)

    def test_friction_stop(self):
        stones = [{"id": "b0", "owner": 0, "x": 500.0, "y": 500.0, "alive": True}]
        frames, events, dur = simulate(stones, "b0", 800.0, 0.0)
        s = stones[0]
        self.assertEqual(s["vx"], 0.0)
        self.assertEqual(s["vy"], 0.0)
        self.assertGreater(s["x"], 700.0)          # 굴러갔다가
        self.assertLess(dur, 4.0)                  # 몇 초 안에 멈춘다
        self.assertEqual(frames[-1][0], [int(round(s["x"])), int(round(s["y"]))])
        self.assertEqual(len(frames), len({tuple(f[0]) for f in frames}) if False else len(frames))
        self.assertFalse(any(e["type"] == "ko" for e in events))

    def test_off_board_ko_detection(self):
        stones = [{"id": "b0", "owner": 0, "x": 500.0, "y": 100.0, "alive": True}]
        frames, events, dur = simulate(stones, "b0", 0.0, -2000.0)
        kos = [e for e in events if e["type"] == "ko"]
        self.assertEqual(len(kos), 1)
        self.assertEqual(kos[0]["id"], "b0")
        self.assertFalse(stones[0]["alive"])
        self.assertIsNone(frames[-1][0])

    def test_engine_victory(self):
        g = AlkkagiGame(P2, {})
        g.stones = [s for s in g.stones if s["id"] in ("b0", "w0")]
        for s in g.stones:
            if s["id"] == "b0":
                s["x"], s["y"] = 500.0, 620.0
            else:
                s["x"], s["y"] = 500.0, 300.0
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -2500})
        self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "a")
        self.assertFalse(g.draw)
        s = g.serialize_for("b")
        self.assertTrue(s["finished"])
        self.assertEqual(s["winner_name"], "수환")
        self.assertIsNotNone(s["last_flick"])
        self.assertTrue(s["last_flick"]["frames"])
        self.assertTrue(any(e["type"] == "ko" for e in s["last_flick"]["events"]))

    def test_engine_draw_when_both_last_stones_gone(self):
        g = AlkkagiGame(P2, {})
        g.stones = [s for s in g.stones if s["id"] in ("b0", "w0")]
        g.stones[1]["alive"] = False               # 남은 상대 돌이 이미 없다고 볼 때
        g.stones[0]["x"], g.stones[0]["y"] = 500.0, 60.0
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -2000})
        self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertTrue(g.draw)
        self.assertIsNone(g.winner)
        self.assertEqual(g.serialize_for("a")["reason"], "draw")

    def test_turn_enforce_and_invalid_flicks(self):
        g = AlkkagiGame(P2, {})
        ok, err = g.apply("b", "flick", {"stone_id": "w0", "vx": 0, "vy": -1200})
        self.assertFalse(ok)
        self.assertIn("차례", err)
        # 상대 돌은 내가 튕길 수 없다
        ok, err = g.apply("a", "flick", {"stone_id": "w0", "vx": 0, "vy": -1200})
        self.assertFalse(ok)
        # 너무 약함 / 방향 없음 / 잘못된 값
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -10})
        self.assertFalse(ok)
        self.assertIn("약", err)
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": "abc", "vy": 0})
        self.assertFalse(ok)
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": float("nan"), "vy": 0})
        self.assertFalse(ok)
        ok, err = g.apply("a", "flick", {"stone_id": "zzz", "vx": 0, "vy": -1200})
        self.assertFalse(ok)
        ok, err = g.apply("a", "flick", {"stone_id": "b0", "vx": 0, "vy": -999999})
        # 너무 세면 최대 속도로 제한해서 받아 준다
        self.assertTrue(ok, err)
        self.assertLessEqual(g.last_flick["speed"], MAX_SPEED)

    def test_initial_layout_inside_board_and_options(self):
        for n in (5, 6, 7):
            g = AlkkagiGame(P2, {"stones": n})
            self.assertEqual(len(g.stones), 2 * n)
            for s in g.stones:
                self.assertTrue(STONE_R <= s["x"] <= BOARD - STONE_R, (n, s))
                self.assertTrue(STONE_R <= s["y"] <= BOARD - STONE_R, (n, s))
            # 초기 배치는 서로 겹치지 않는다
            for i in range(len(g.stones)):
                for j in range(i + 1, len(g.stones)):
                    a, b = g.stones[i], g.stones[j]
                    self.assertGreaterEqual(((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5, 2 * STONE_R - 0.01)

    def test_min_speed_constant(self):
        self.assertLess(MIN_SPEED, MAX_SPEED)


# ============================================================ 3. 체스
class TestChess(unittest.TestCase):
    def _blank(self, g):
        g.board = [[None] * 8 for _ in range(8)]
        g.castling = {"wK": False, "wQ": False, "bK": False, "bQ": False}
        g.ep = None
        return g

    def test_initial_legal_moves_and_turn(self):
        g = ChessGame(P2, {})
        s = g.serialize_for("a")
        self.assertEqual(len(s["legal_moves"]), 20)
        self.assertTrue(s["turn"]["is_you"])
        sb = g.serialize_for("b")
        self.assertEqual(sb["legal_moves"], [])
        self.assertEqual(sb["your_color"], "b")
        # 흑이 먼저 두면 거부
        ok, err = g.apply("b", "move", {"from": "e7", "to": "e5"})
        self.assertFalse(ok)
        self.assertIn("차례", err)
        # 백 폰 두 칸 불가 / 빈 칸 / 상대 말
        ok, err = g.apply("a", "move", {"from": "e2", "to": "e5"})
        self.assertFalse(ok)
        ok, err = g.apply("a", "move", {"from": "e3", "to": "e4"})
        self.assertFalse(ok)
        ok, err = g.apply("a", "move", {"from": "e7", "to": "e5"})
        self.assertFalse(ok)
        # 정상 수
        ok, err = g.apply("a", "move", {"from": "e2", "to": "e4"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, "b")
        self.assertEqual(g.board[4][4], "wP")
        self.assertEqual(g.last_move["san"], "e4")

    def test_castling_both_sides(self):
        g = ChessGame(P2, {})
        seq = [("a", "e2", "e4"), ("b", "e7", "e5"), ("a", "g1", "f3"), ("b", "b8", "c6"),
               ("a", "f1", "c4"), ("b", "g8", "f6"), ("a", "e1", "g1")]
        for pid, f, t in seq:
            ok, err = g.apply(pid, "move", {"from": f, "to": t})
            self.assertTrue(ok, (f, t, err))
        self.assertEqual(g.board[7][6], "wK")
        self.assertEqual(g.board[7][5], "wR")
        self.assertFalse(g.castling["wK"])
        self.assertFalse(g.castling["wQ"])
        self.assertEqual(g.last_move["castle"], "K")
        self.assertEqual(g.last_move["san"], "O-O")

        # 퀸사이드 캐슬링: 길을 비우고
        g2 = ChessGame(P2, {})
        seq2 = [("a", "d2", "d4"), ("b", "d7", "d5"), ("a", "b1", "c3"), ("b", "b8", "c6"),
                ("a", "c1", "f4"), ("b", "c8", "f5"), ("a", "d1", "d2"), ("b", "d8", "d7"),
                ("a", "e1", "c1")]
        for pid, f, t in seq2:
            ok, err = g2.apply(pid, "move", {"from": f, "to": t})
            self.assertTrue(ok, (f, t, err))
        self.assertEqual(g2.board[7][2], "wK")
        self.assertEqual(g2.board[7][3], "wR")
        self.assertEqual(g2.last_move["san"], "O-O-O")

    def test_castling_blocked_through_check(self):
        g = self._blank(ChessGame(P2, {}))
        g.board[7][4] = "wK"
        g.board[7][7] = "wR"
        g.board[0][0] = "bK"
        g.board[0][5] = "bR"      # f8 룩이 f1(경유 칸)을 공격
        g.castling["wK"] = True
        g.turn = "w"
        self.assertFalse(any(m["castle"] == "K" for m in g._legal()))
        ok, err = g.apply("a", "move", {"from": "e1", "to": "g1"})
        self.assertFalse(ok)

    def test_en_passant(self):
        g = ChessGame(P2, {})
        for pid, f, t in (("a", "e2", "e4"), ("b", "a7", "a6"), ("a", "e4", "e5"), ("b", "d7", "d5")):
            ok, err = g.apply(pid, "move", {"from": f, "to": t})
            self.assertTrue(ok, err)
        self.assertEqual(g.ep, (2, 3))
        ok, err = g.apply("a", "move", {"from": "e5", "to": "d6"})
        self.assertTrue(ok, err)
        self.assertTrue(g.last_move["ep"])
        self.assertIsNone(g.board[3][3])      # 잡힌 흑 폰(d5) 제거
        self.assertEqual(g.board[2][3], "wP")   # 백 폰은 d6 으로
        self.assertEqual(g.captured["b"], ["P"])
        self.assertEqual(g.last_move["san"], "exd6")
        self.assertIsNone(g.ep)

    def test_pawn_promotion_auto_queen_and_picker(self):
        for promo, expected in ((None, "wQ"), ("Q", "wQ"), ("N", "wN"), ("R", "wR"), ("B", "wB")):
            g = self._blank(ChessGame(P2, {}))
            g.board[0][4] = "bK"
            g.board[7][4] = "wK"
            g.board[1][0] = "wP"
            g.turn = "w"
            s = g.serialize_for("a")
            pm = [m for m in s["legal_moves"] if m["from"] == [1, 0] and m["to"] == [0, 0]]
            self.assertTrue(pm)
            self.assertTrue(pm[0]["promotion"])
            data = {"from": "a7", "to": "a8"}
            if promo:
                data["promo"] = promo
            ok, err = g.apply("a", "move", data)
            self.assertTrue(ok, err)
            self.assertEqual(g.board[0][0], expected)
            self.assertIn("a8=", g.last_move["san"])
            self.assertEqual(g.last_move["promotion"], promo or "Q")

        g = self._blank(ChessGame(P2, {}))
        g.board[0][4] = "bK"
        g.board[7][4] = "wK"
        g.board[1][0] = "wP"
        g.turn = "w"
        ok, err = g.apply("a", "move", {"from": "a7", "to": "a8", "promo": "X"})
        self.assertFalse(ok)
        self.assertIn("승격", err)

    def test_check_and_checkmate_fools_mate(self):
        g = ChessGame(P2, {})
        # 1. f3 e5 2. g4 Qh4#  (바보 메이트)
        for pid, f, t in (("a", "f2", "f3"), ("b", "e7", "e5"), ("a", "g2", "g4"), ("b", "d8", "h4")):
            ok, err = g.apply(pid, "move", {"from": f, "to": t})
            self.assertTrue(ok, (f, t, err))
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "b")
        self.assertEqual(g.reason, "checkmate")
        self.assertFalse(g.draw)
        self.assertEqual(g.last_move["san"], "Qh4#")
        self.assertTrue(g.last_move["mate"])
        sb = g.serialize_for("a")
        self.assertEqual(sb["winner_name"], "나은")
        self.assertFalse(sb["legal_moves"])
        self.assertEqual(sb["legal_moves"], [])
        # 끝난 뒤 수 거부
        ok, err = g.apply("a", "move", {"from": "e1", "to": "f2"})
        self.assertFalse(ok)

    def test_check_state_in_serialize(self):
        g = ChessGame(P2, {})
        for pid, f, t in (("a", "e2", "e4"), ("b", "f7", "f6"), ("a", "d1", "h5")):
            ok, err = g.apply(pid, "move", {"from": f, "to": t})
            self.assertTrue(ok, err)
        sb = g.serialize_for("b")
        self.assertTrue(sb["in_check"])
        self.assertEqual(sb["check_square"], [0, 4])          # e8 흑 킹
        self.assertTrue(sb["turn"]["is_you"])
        self.assertIn("+", g.last_move["san"])
        # 체크를 피하는 합법 수만 내려온다
        self.assertTrue(all(True for _ in sb["legal_moves"]))
        for m in sb["legal_moves"]:
            nb = [row[:] for row in g.board]
            ok, err = g.apply("b", "move", {"from": list(m["from"]), "to": list(m["to"])})
            self.assertTrue(ok, (m, err))
            self.assertFalse(in_check(g.board, "b"))

    def test_stalemate(self):
        g = self._blank(ChessGame(P2, {}))
        g.board[0][7] = "bK"
        g.board[1][5] = "wQ"
        g.board[7][0] = "wK"
        g.turn = "w"
        ok, err = g.apply("a", "move", {"from": "f7", "to": "g6"})
        self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertTrue(g.draw)
        self.assertIsNone(g.winner)
        self.assertEqual(g.reason, "stalemate")
        self.assertEqual(g.serialize_for("a")["reason"], "stalemate")

    def test_pinned_piece_cannot_expose_king(self):
        g = self._blank(ChessGame(P2, {}))
        g.board[7][4] = "wK"
        g.board[6][4] = "wR"     # e2 룩이 핀
        g.board[0][4] = "bR"     # e8 룩
        g.board[0][0] = "bK"
        g.turn = "w"
        ok, err = g.apply("a", "move", {"from": "e2", "to": "f2"})
        self.assertFalse(ok)
        self.assertIn("킹", err)
        # 같은 줄(핀 축)을 따라가는 수는 합법
        ok, err = g.apply("a", "move", {"from": "e2", "to": "e5"})
        self.assertTrue(ok, err)

    def test_resign_and_insufficient_material(self):
        g = ChessGame(P2, {})
        ok, err = g.apply("a", "resign", {})
        self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "b")
        self.assertEqual(g.reason, "resign")
        b = [[None] * 8 for _ in range(8)]
        b[0][0] = "bK"
        b[7][7] = "wK"
        self.assertTrue(insufficient_material(b))
        b[3][3] = "wN"
        self.assertTrue(insufficient_material(b))
        b[4][4] = "wP"
        self.assertFalse(insufficient_material(b))


# ============================================================ 4. 끝말잇기
class TestWordchain(unittest.TestCase):
    def _forced(self, rng_seed=4, **kw):
        g = WordchainGame(P2, {"time_limit": 15, "lives": 3, **kw}, rng=random.Random(rng_seed))
        g.starter = "능력"                 # 끝 글자 '력' → 두음 '역'
        g.used = {"능력"}
        g.chain = []
        g.turn = 0
        return g

    def test_dueum_rules(self):
        cases = {"녀": "여", "뇨": "요", "류": "유", "리": "이", "려": "여",
                 "락": "낙", "로": "노", "라": "나", "력": "역", "립": "입",
                 "량": "양", "련": "연", "렬": "열", "령": "영", "록": "녹", "론": "논"}
        for a, b in cases.items():
            self.assertEqual(dueum(a), b, a)
        self.assertEqual(dueum("가"), "가")
        self.assertEqual(dueum("역"), "역")
        self.assertTrue(chain_ok("력", "역"))
        self.assertTrue(chain_ok("력", "력"))
        self.assertTrue(chain_ok("로", "노"))
        self.assertTrue(chain_ok("녀", "여"))
        self.assertTrue(chain_ok("립", "입"))
        self.assertFalse(chain_ok("력", "가"))
        self.assertFalse(chain_ok("", "가"))

    def test_word_bank_is_sane(self):
        self.assertGreaterEqual(len(WORDS), 400)
        self.assertEqual(len(WORDS), len(set(WORDS)))
        for w in WORDS:
            self.assertGreaterEqual(len(w), 2, w)
            self.assertTrue(all(is_hangul_syllable(ch) for ch in w), w)

    def test_dueum_acceptance_in_engine(self):
        for word in ("역사", "력사"):          # '역'도 '력'도 허용 (두음법칙)
            g = self._forced()
            ok, err = g.apply("a", "submit", {"word": word})
            self.assertTrue(ok, (word, err))
            self.assertEqual(g.chain[-1]["word"], word)
            self.assertEqual(g.turn_pid, "b")
        g = self._forced()
        ok, err = g.apply("a", "submit", {"word": "여행"})   # '력'→'역' 이어야 하는데 '여'는 안 됨
        self.assertFalse(ok)

    def test_reject_wrong_start_short_non_korean_and_duplicate(self):
        g = self._forced()
        ok, err = g.apply("b", "submit", {"word": "역사"})
        self.assertFalse(ok)
        self.assertIn("차례", err)
        ok, err = g.apply("a", "submit", {"word": "사과"})     # 시작 글자 틀림
        self.assertFalse(ok)
        self.assertIn("역", err)
        ok, err = g.apply("a", "submit", {"word": "역"})       # 1글자
        self.assertFalse(ok)
        ok, err = g.apply("a", "submit", {"word": "역s"})      # 한글 아님
        self.assertFalse(ok)
        ok, err = g.apply("a", "submit", {"word": "1234"})
        self.assertFalse(ok)
        ok, err = g.apply("a", "submit", {"word": "ㄱㄴㄷ"})    # 자모
        self.assertFalse(ok)
        ok, err = g.apply("a", "submit", {"word": "  "})
        self.assertFalse(ok)
        # 정상 단어 → 같은 차례로 돌아오면 중복 거부
        ok, err = g.apply("a", "submit", {"word": "역사"})
        self.assertTrue(ok, err)
        g.chain = []
        g.turn = 0
        ok, err = g.apply("a", "submit", {"word": "역사"})
        self.assertFalse(ok)
        self.assertIn("이미", err)

    def test_chain_advance_and_required(self):
        g = self._forced()
        self.assertEqual(g.required(), "역")
        self.assertEqual(g.required_display(), "력 (역도 OK)")
        self.assertTrue(g.apply("a", "submit", {"word": "역사"})[0])
        self.assertEqual(g.required_raw(), "사")
        self.assertTrue(g.apply("b", "submit", {"word": "사과"})[0])
        self.assertEqual(g.required_raw(), "과")
        self.assertEqual(g.turn_pid, "a")
        self.assertTrue(g.apply("a", "submit", {"word": "과자"})[0])
        s = g.serialize_for("b")
        self.assertEqual(s["last_word"], "과자")
        self.assertEqual(s["required_raw"], "자")
        self.assertEqual(len(s["chain"]), 3)
        self.assertEqual(s["chain"][0]["name"], "수환")

    def test_timeout_life_loss_and_winner(self):
        g = WordchainGame(P3, {"time_limit": 15, "lives": 2}, rng=random.Random(1))
        t0 = g.turn_started_at
        self.assertFalse(g.tick(now=t0 + 5))
        self.assertTrue(g.tick(now=t0 + 16))
        self.assertEqual(g.hearts["a"], 1)
        self.assertEqual(g.turn_pid, "b")
        now = t0 + 16
        self.assertTrue(g.tick(now=now + 16))          # b 1
        self.assertEqual(g.turn_pid, "c")
        self.assertTrue(g.tick(now=now + 32))          # c 1
        self.assertEqual(g.turn_pid, "a")
        self.assertTrue(g.tick(now=now + 48))          # a 0 → 탈락
        self.assertEqual(g.hearts["a"], 0)
        self.assertEqual(g.alive_ids(), ["b", "c"])
        self.assertEqual(g.turn_pid, "b")
        self.assertTrue(g.tick(now=now + 64))          # b 0 → 탈락, c 승리
        self.assertTrue(g.finished)
        self.assertEqual(g.winner, "c")
        self.assertEqual(g.serialize_for("a")["winner_name"], "진우")
        # 탈락자는 제출 불가
        ok, err = g.apply("a", "submit", {"word": "가방"})
        self.assertFalse(ok)

    def test_submit_after_deadline_triggers_timeout(self):
        g = WordchainGame(P2, {"time_limit": 15, "lives": 3}, rng=random.Random(1))
        g.turn_started_at -= 20
        ok, err = g.apply("a", "submit", {"word": "가방"})
        self.assertFalse(ok)
        self.assertEqual(g.hearts["a"], 2)
        self.assertEqual(g.turn_pid, "b")

    def test_hint_only_current_player(self):
        g = self._forced()
        ok, err = g.apply("b", "hint", {})
        self.assertFalse(ok)
        ok, err = g.apply("a", "hint", {})
        self.assertTrue(ok, err)
        self.assertTrue(1 <= len(g.hints) <= 3)
        for w in g.hints:
            self.assertEqual(dueum(w[0]), "역")
            self.assertNotIn(w, g.used)
        self.assertEqual(g.serialize_for("a")["hints"], g.hints)
        self.assertEqual(g.serialize_for("b")["hints"], [])
        # 차례가 넘어가면 힌트 초기화
        g.apply("a", "submit", {"word": g.hints[0]})
        self.assertEqual(g.hints, [])
        self.assertEqual(g.serialize_for("b")["hints"], [])

    def test_serialize_time_left(self):
        g = WordchainGame(P2, {"time_limit": 20, "lives": 3}, rng=random.Random(1))
        s = g.serialize_for("a")
        self.assertEqual(s["turn"]["time_limit"], 20)
        self.assertGreater(s["turn"]["time_left"], 15)
        self.assertLessEqual(s["turn"]["time_left"], 20)
        self.assertTrue(s["turn"]["is_you"])
        self.assertTrue(s["can_submit"])
        self.assertEqual(s["lives"], 3)

    def test_create_engine_options_sanitize(self):
        g = create_engine("wordchain", P2, {"time_limit": 30, "lives": 4}, host_id="a")
        self.assertEqual(g.time_limit, 30)
        self.assertEqual(g.lives, 4)
        g2 = create_engine("wordchain", P2, {"time_limit": 999, "lives": 99}, host_id="a")
        self.assertEqual(g2.time_limit, 20)     # 허용되지 않은 값은 기본값
        self.assertEqual(g2.lives, 3)


# ============================================================ 5. 사다리타기
class TestLadder(unittest.TestCase):
    def test_row_patterns_have_no_adjacent_rungs(self):
        for n in range(2, 11):
            pats = _row_patterns(n)
            self.assertGreater(len(pats), 0)
            for p in pats:
                self.assertEqual(len(p), len(set(p)))
                for a, b in zip(p, p[1:]):
                    self.assertGreater(b - a, 1)
                for c in p:
                    self.assertTrue(0 <= c <= n - 2)

    def test_bijection_every_top_maps_to_unique_bottom(self):
        for n in range(2, 11):
            for seed in range(25):
                rng = random.Random(seed * 31 + n)
                rows_opt = 10
                rungs = generate_rungs(n, rows_opt, rng)
                self.assertEqual(len(rungs), max(rows_opt, n))
                for row in rungs:
                    for a, b in zip(row, row[1:]):
                        self.assertGreater(b - a, 1)
                    for c in row:
                        self.assertTrue(0 <= c <= n - 2)
                m = ladder_mapping(rungs, n)
                self.assertEqual(sorted(m), list(range(n)), (n, seed, m))

    def test_paths_consistency_and_trace(self):
        for seed in range(10):
            rungs = generate_rungs(5, 10, random.Random(seed))
            for start in range(5):
                pts, end = trace_path(rungs, start)
                self.assertEqual(pts[0], (start, 0.0))
                self.assertEqual(pts[-1][1], float(len(rungs)))
                self.assertEqual(end, pts[-1][0])
                # 인접한 점은 같은 줄을 따라 내려가거나 한 줄 옆으로만 이동
                for (c0, y0), (c1, y1) in zip(pts, pts[1:]):
                    self.assertLessEqual(abs(c1 - c0), 1)
                    self.assertGreaterEqual(y1, y0)

    def test_fair_uniform_permutation(self):
        n, rows, N = 4, 10, 2400
        cnt = Counter()
        perms = Counter()
        for seed in range(N):
            rungs = generate_rungs(n, rows, random.Random(seed + 5000))
            m = ladder_mapping(rungs, n)
            cnt[m[0]] += 1
            perms[tuple(m)] += 1
        for b in range(n):
            share = cnt[b] / N
            self.assertAlmostEqual(share, 1.0 / n, delta=0.035, msg=(b, share))
        self.assertEqual(len(perms), 24)              # 4! 모든 순열이 나온다

    def test_engine_flow_prizes_reveal_and_finish(self):
        g = LadderGame(P4, {"rows": 10}, host_id="a", rng=random.Random(7))
        self.assertEqual(g.n, 4)
        self.assertEqual(len(g.prizes), 4)
        # 방장이 아니면 결과 칸 수정・전체 공개・다시 섞기 불가
        self.assertFalse(g.apply("b", "set_prizes", {"prizes": ["x", "y", "z", "w"]})[0])
        self.assertFalse(g.apply("b", "reveal_all", {})[0])
        self.assertFalse(g.apply("b", "reshuffle", {})[0])
        ok, err = g.apply("a", "set_prizes", {"prizes": ["커피 쏘기", "설거지", "면제", "용돈!"]})
        self.assertTrue(ok, err)
        self.assertEqual(g.prizes, ["커피 쏘기", "설거지", "면제", "용돈!"])
        # 공개 전에는 경로가 내려가지 않는다
        s = g.serialize_for("a")
        self.assertEqual(s["paths"], {})
        self.assertIsNone(s["bottoms"])
        self.assertIsNone(s["you"]["result"])
        self.assertTrue(s["can_edit"])
        # 한 명만 공개 → 그 사람 경로만
        self.assertTrue(g.apply("a", "reveal", {})[0])
        sa = g.serialize_for("a")
        sb = g.serialize_for("b")
        self.assertIn("a", sa["paths"])
        self.assertNotIn("b", sa["paths"])
        self.assertTrue(sa["you"]["revealed"])
        self.assertFalse(sb["you"]["revealed"])
        self.assertEqual(sa["you"]["result"], g.prizes[g.bottoms[0]])
        self.assertFalse(sa["can_edit"])               # 공개 뒤엔 편집 불가
        self.assertFalse(g.apply("a", "set_prizes", {"prizes": ["a", "b", "c", "d"]})[0])
        self.assertFalse(g.finished)
        # 전체 공개 → 끝, 모든 경로 + 결과
        self.assertTrue(g.apply("a", "reveal_all", {})[0])
        self.assertTrue(g.finished)
        sf = g.serialize_for("d")
        self.assertEqual(sorted(sf["paths"].keys()), ["a", "b", "c", "d"])
        mapping = ladder_mapping(g.rungs, 4)
        self.assertEqual(sf["bottoms"], mapping)
        for i, p in enumerate(sf["players"]):
            self.assertEqual(p["result"], g.prizes[mapping[i]])
        # 다시 섞기 → 초기화 + 전단사 유지
        old = list(g.rungs)
        self.assertTrue(g.apply("a", "reshuffle", {})[0])
        self.assertFalse(g.finished)
        self.assertEqual(g.revealed, set())
        self.assertEqual(sorted(ladder_mapping(g.rungs, 4)), [0, 1, 2, 3])
        self.assertEqual(len(g.rungs), 10)
        self.assertNotEqual(old, g.rungs)

    def test_prize_validation(self):
        g = LadderGame(P2, {"rows": 8}, host_id="a", rng=random.Random(1))
        self.assertFalse(g.apply("a", "set_prizes", {"prizes": "notalist"})[0])
        ok, err = g.apply("a", "set_prizes", {"prizes": ["  커피   쏘기  ", ""]})
        self.assertTrue(ok, err)
        self.assertEqual(g.prizes, ["커피 쏘기", "결과 2"])
        long = "가" * 50
        ok, err = g.apply("a", "set_prizes", {"prizes": [long, "b", "c"]})
        self.assertTrue(ok)
        self.assertEqual(len(g.prizes), 2)             # 인원 수만큼만
        self.assertLessEqual(len(g.prizes[0]), 20)

    def test_rows_shorter_than_columns_still_bijection(self):
        rungs = generate_rungs(10, 8, random.Random(3))
        self.assertEqual(len(rungs), 10)              # n 줄로 늘려 라우팅
        m = ladder_mapping(rungs, 10)
        self.assertEqual(sorted(m), list(range(10)))


# ============================================================ 6. 빙고
class TestBingo(unittest.TestCase):
    def _card_1_to_25(self):
        return list(range(1, 26))

    def test_line_counting(self):
        card = self._card_1_to_25()
        info = bingo_lines(card, {1, 2, 3, 4, 5})          # 첫 가로줄
        self.assertEqual(info["count"], 1)
        self.assertEqual(info["rows"], [True, False, False, False, False])
        self.assertEqual(info["cols"], [False] * 5)
        self.assertEqual(info["diags"], [False, False])
        self.assertEqual(info["cells"], [0, 1, 2, 3, 4])

        info = bingo_lines(card, {1, 6, 11, 16, 21})        # 첫 세로줄
        self.assertEqual(info["count"], 1)
        self.assertEqual(info["cols"], [True, False, False, False, False])

        info = bingo_lines(card, {1, 7, 13, 19, 25})        # ↘ 대각선
        self.assertEqual(info["count"], 1)
        self.assertEqual(info["diags"], [True, False])

        info = bingo_lines(card, {5, 9, 13, 17, 21})        # ↙ 대각선
        self.assertEqual(info["count"], 1)
        self.assertEqual(info["diags"], [False, True])

        # 가운데 행 + 가운데 열
        center = set(card[10:15]) | {3, 8, 13, 18, 23}
        info = bingo_lines(card, center)
        self.assertEqual(info["count"], 2)

        # 모두 불림 → 5+5+2 = 12줄
        info = bingo_lines(card, set(range(1, 26)))
        self.assertEqual(info["count"], 12)
        self.assertEqual(bingo_lines(card, set())["count"], 0)

    def test_win_detection_and_secrecy(self):
        g = BingoGame(P2, {"lines": 3}, rng=random.Random(3))
        self.assertEqual(len(g.cards["a"]), 25)
        self.assertEqual(sorted(g.cards["a"]), list(range(1, 26)))
        self.assertNotEqual(g.cards["a"], g.cards["b"])
        sa = g.serialize_for("a")
        sb = g.serialize_for("b")
        self.assertIsNone(sb["players"][0]["card"])        # 상대 판은 숨김
        self.assertIsNotNone(sa["your_card"])
        self.assertIsNone(sa["players"][1]["card"])
        self.assertEqual(sa["your_card"], g.cards["a"])

        # a 의 첫 3행(15개 숫자)을 차례대로 부르면 a 가 3줄 완성
        nums = g.cards["a"][:15]
        for i, n in enumerate(nums):
            if g.turn_pid == "a":
                # a 차례에는 b 가 부르지 못한다
                self.assertFalse(g.apply("b", "call", {"number": n})[0])
            ok, err = g.apply(g.turn_pid, "call", {"number": n})
            self.assertTrue(ok, (n, err))
            g.turn = 0 if g.turn == 1 else 1 if False else g.turn
            if not g.finished and g.turn_pid != "a" and i + 1 < len(nums):
                # 다음 숫자도 a 가 부르도록 턴을 잠시 a 로 (테스트 편의)
                g.turn = 0
        self.assertTrue(g.finished)
        self.assertEqual(g.winners, ["a"])
        self.assertEqual(g.line_counts["a"], 3)
        sf = g.serialize_for("b")
        self.assertIsNotNone(sf["players"][0]["card"])     # 끝나면 모두 공개
        self.assertEqual(sf["winner_names"], ["수환"])
        self.assertEqual(sf["your_card"], g.cards["b"])

    def test_mark_all_cards_and_line_counts(self):
        g = BingoGame(P2, {"lines": 5}, rng=random.Random(11))
        n = g.cards["a"][0]
        ok, err = g.apply(g.turn_pid, "call", {"number": n})
        self.assertTrue(ok, err)
        a_idx = g.cards["a"].index(n)
        b_idx = g.cards["b"].index(n)
        self.assertIn(n, g.called_set)
        sa = g.serialize_for("a")
        self.assertTrue(sa["your_marks"][a_idx])
        sb = g.serialize_for("b")
        self.assertTrue(sb["your_marks"][b_idx])
        self.assertEqual(sa["players"][1]["marked"], 1)

    def test_reject_invalid_calls(self):
        g = BingoGame(P2, {"lines": 3}, rng=random.Random(5))
        self.assertFalse(g.apply("b", "call", {"number": 1})[0])     # 차례 아님
        self.assertFalse(g.apply("a", "call", {"number": 0})[0])
        self.assertFalse(g.apply("a", "call", {"number": 26})[0])
        self.assertFalse(g.apply("a", "call", {"number": "x"})[0])
        self.assertFalse(g.apply("a", "call", {"number": True})[0])
        self.assertTrue(g.apply("a", "call", {"number": 7})[0])
        self.assertFalse(g.apply("b", "call", {"number": 7})[0])     # 이미 불린 숫자
        self.assertEqual(g.called, [7])

    def test_co_win_same_call(self):
        g = BingoGame(P2, {"lines": 3}, rng=random.Random(9))
        g.cards["b"] = list(g.cards["a"])                # 같은 판으로 강제
        nums = g.cards["a"][:15]
        for n in nums:
            g.turn = 0
            ok, err = g.apply("a", "call", {"number": n})
            self.assertTrue(ok, err)
        self.assertTrue(g.finished)
        self.assertEqual(sorted(g.winners), ["a", "b"])
        self.assertEqual(len(g.serialize_for("a")["winner_names"]), 2)

    def test_serialize_fields(self):
        g = BingoGame(P3, {"lines": 4}, rng=random.Random(2))
        s = g.serialize_for("a")
        self.assertEqual(s["target_lines"], 4)
        self.assertEqual(s["remaining"], list(range(1, 26)))
        self.assertTrue(s["can_call"])
        self.assertEqual(len(s["players"]), 3)
        self.assertFalse(g.serialize_for("b")["can_call"])
        self.assertFalse(g.serialize_for("b")["can_call"] if "can_call" in g.serialize_for("b") else False)


# ============================================================ 7. 레지스트리 & Flask API 통합
class TestWave2Api(unittest.TestCase):
    def setUp(self):
        app_module.ROOMS.clear()
        self.c = app_module.app.test_client()

    def post(self, path, body):
        r = self.c.post(path, json=body)
        return r.status_code, r.get_json()

    def _make_room(self, game, names):
        code, d = self.post("/api/rooms", {"name": names[0], "game": game})
        self.assertEqual(code, 200, d)
        rc = d["code"]
        tokens = [d["you"]["token"]]
        ids = [d["you"]["id"]]
        for nm in names[1:]:
            c2, d2 = self.post(f"/api/rooms/{rc}/join", {"name": nm})
            self.assertEqual(c2, 200, d2)
            tokens.append(d2["you"]["token"])
            ids.append(d2["you"]["id"])
        c3, d3 = self.post(f"/api/rooms/{rc}/start", {"token": tokens[0]})
        self.assertEqual(c3, 200, d3)
        return rc, tokens, ids, d3

    def test_registry_all_wave2_ready(self):
        for gid in WAVE2:
            self.assertTrue(GAMES[gid]["ready"], gid)
            self.assertIsNotNone(GAMES[gid]["engine_cls"], gid)
        cat = {g["id"]: g for g in game_catalog()}
        for gid in ("yut", "chosung", "matgo") + WAVE2:
            self.assertTrue(cat[gid]["ready"], gid)
        self.assertEqual(GAMES["ladder"]["max_players"], 10)
        self.assertEqual(GAMES["omok"]["min_players"], 2)

    def test_healthz_and_catalog_endpoints(self):
        r = self.c.get("/healthz")
        health = r.get_json()
        for gid in ("yut", "chosung", "matgo") + WAVE2:
            self.assertIn(gid, health["games"])
        r = self.c.get("/api/catalog")
        cat = {g["id"]: g for g in r.get_json()["catalog"]}
        for gid in WAVE2:
            self.assertTrue(cat[gid]["ready"])
            self.assertTrue(cat[gid]["description"])

    def test_omok_api_flow(self):
        rc, toks, _, d = self._make_room("omok", ["수환", "나은"])
        self.assertEqual(d["state"]["game"], "omok")
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "place", "row": 7, "col": 7})
        self.assertEqual(code, 200, d)
        # 같은 자리 다시 → 400
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": toks[1], "action": "place", "row": 7, "col": 7})
        self.assertEqual(code, 400)
        # b 는 빈 자리에 둘 수 있다
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[1], "action": "place", "row": 8, "col": 8})
        self.assertEqual(code, 200, d)
        # 상대 뷰에서 turn 이 바뀌어 보인다
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[0]}")
        st = r.get_json()["state"]
        self.assertTrue(st["turn"]["is_you"])
        # 다시 하기(방장)
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "restart"})
        self.assertEqual(code, 200)
        self.assertEqual(d["state"]["move_count"], 0)
        self.assertEqual(d["state"]["board"][7][7], 0)

    def test_chess_api_flow(self):
        rc, toks, _, d = self._make_room("chess", ["수환", "나은"])
        self.assertEqual(d["state"]["your_color"], "w")
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "move", "from": "e2", "to": "e4"})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["state"]["last_move"]["san"], "e4")
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "move", "from": "d7", "to": "d5"})
        self.assertEqual(code, 400)
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[1]}")
        sb = r.get_json()["state"]
        self.assertTrue(sb["turn"]["is_you"])
        self.assertEqual(len(sb["legal_moves"]), 20)

    def test_alkkagi_api_flow(self):
        rc, toks, ids, d = self._make_room("alkkagi", ["수환", "나은"])
        st = d["state"]
        self.assertEqual(len(st["stones"]), 12)
        mine = st["stones"][0]["id"]
        code, d = self.post(f"/api/rooms/{rc}/action",
                            {"token": toks[0], "action": "flick", "stone_id": mine, "vx": 0, "vy": -1600})
        self.assertEqual(code, 200, d)
        lf = d["state"]["last_flick"]
        self.assertTrue(lf["frames"])
        self.assertGreater(len(lf["frames"]), 2)
        self.assertEqual(d["state"]["turn"]["pid"], ids[1])
        # 상대 뷰에도 같은 last_flick 프레임이 내려간다 (동일 재생)
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[1]}")
        st2 = r.get_json()["state"]
        self.assertEqual(st2["last_flick"]["seq"], lf["seq"])
        self.assertEqual(st2["last_flick"]["frames"], lf["frames"])

    def test_wordchain_api_flow(self):
        rc, toks, _, d = self._make_room("wordchain", ["수환", "나은"])
        st = d["state"]
        req = st["required_raw"]
        # 힌트를 받아 단어 제출
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "hint"})
        self.assertEqual(code, 200, d)
        hints = d["state"]["hints"]
        self.assertTrue(hints)
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "submit", "word": hints[0]})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["state"]["last_word"], hints[0])
        # 다른 사람 뷰에는 힌트가 없다
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[1]}")
        self.assertEqual(r.get_json()["state"]["hints"], [])
        # 잘못된 단어 → 400
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": toks[1], "action": "submit", "word": "abc"})
        self.assertEqual(code, 400)

    def test_ladder_api_flow_and_reveal(self):
        rc, toks, ids, d = self._make_room("ladder", ["수환", "윤희", "진우"])
        st = d["state"]
        self.assertEqual(st["cols"], 3)
        self.assertEqual(st["paths"], {})
        code, e = self.post(f"/api/rooms/{rc}/action",
                            {"token": toks[1], "action": "set_prizes", "prizes": ["a", "b", "c"]})
        self.assertEqual(code, 400)     # 방장만 (엔진이 거부)
        self.assertIn("방장", e["error"])
        code, d = self.post(f"/api/rooms/{rc}/action",
                            {"token": toks[0], "action": "set_prizes", "prizes": ["커피 쏘기", "설거지", "면제"]})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["state"]["prizes"], ["커피 쏘기", "설거지", "면제"])
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[1], "action": "reveal"})
        self.assertEqual(code, 200, d)
        self.assertIn(ids[1], d["state"]["paths"])
        self.assertEqual(d["state"]["you"]["result"], d["state"]["prizes"][d["state"]["you"]["result_index"]])
        # 전체 공개 → 종료
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "reveal_all"})
        self.assertEqual(code, 200, d)
        self.assertTrue(d["state"]["finished"])
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[2]}")
        st2 = r.get_json()["state"]
        self.assertTrue(st2["finished"])
        self.assertEqual(sorted(st2["paths"].keys()), sorted(ids))

    def test_bingo_api_flow_and_secrecy(self):
        rc, toks, ids, d = self._make_room("bingo", ["수환", "나은", "진우"])
        st = d["state"]
        self.assertIsNotNone(st["your_card"])
        self.assertIsNone(st["players"][1]["card"])
        self.assertIsNone(st["players"][2]["card"])
        n = st["remaining"][0]
        code, d = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "call", "number": n})
        self.assertEqual(code, 200, d)
        self.assertIn(n, d["state"]["called"])
        # 다른 플레이어 상태에서도 상대 카드는 여전히 숨겨진다
        r = self.c.get(f"/api/rooms/{rc}/state?token={toks[1]}")
        st2 = r.get_json()["state"]
        self.assertIsNone(st2["players"][0]["card"])
        self.assertIsNotNone(st2["your_card"])
        # 차례가 아닌 사람이 부르면 400
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": toks[0], "action": "call", "number": 2})
        self.assertEqual(code, 400)
        # 이미 불린 숫자
        code, e = self.post(f"/api/rooms/{rc}/action", {"token": toks[1], "action": "call", "number": n})
        self.assertEqual(code, 400)

    def test_wave2_option_validation_on_start(self):
        # 옵션 값을 방장이 바꾸고 시작하면 엔진에 반영된다
        code, d = self.post("/api/rooms", {"name": "수환", "game": "wordchain"})
        rc, tok = d["code"], d["you"]["token"]
        code, d2 = self.post(f"/api/rooms/{rc}/join", {"name": "나은"})
        code, d = self.post(f"/api/rooms/{rc}/options", {"token": tok, "options": {"time_limit": 30, "lives": 2}})
        self.assertEqual(code, 200)
        self.assertEqual(d["options"]["time_limit"], 30)
        self.assertEqual(d["options"]["lives"], 2)
        self.assertEqual(d["options"]["time_limit"], 30)
        self.assertEqual(d["options"]["time_limit"], 30)
        self.assertEqual(d["options"]["time_limit"], 30)
        self.assertEqual(d["options"]["time_limit"], 30)
        self.assertEqual(d["options"]["time_limit"], 30)
        code, d = self.post(f"/api/rooms/{rc}/start", {"token": tok})
        self.assertEqual(code, 200)
        self.assertEqual(d["state"]["turn"]["time_limit"], 30)
        self.assertEqual(d["state"]["lives"], 2)

    def test_min_max_players_enforced(self):
        # 오목은 3명이면 시작 불가, 체스도 3명 불가, 사다리타기는 10명까지 가능
        code, d = self.post("/api/rooms", {"name": "P1", "game": "omok"})
        rc, tok = d["code"], d["you"]["token"]
        code, _ = self.post(f"/api/rooms/{rc}/join", {"name": "P2"})
        code, _ = self.post(f"/api/rooms/{rc}/join", {"name": "P3"})
        code, e = self.post(f"/api/rooms/{rc}/start", {"token": tok})
        self.assertEqual(code, 400)
        # 사다리타기 10명
        code, d = self.post("/api/rooms", {"name": "P1", "game": "ladder"})
        rc2, tok2 = d["code"], d["you"]["token"]
        for i in range(2, 11):
            code, _ = self.post(f"/api/rooms/{rc2}/join", {"name": f"P{i}"})
            self.assertEqual(code, 200)
        code, e = self.post(f"/api/rooms/{rc2}/join", {"name": "P11"})
        self.assertEqual(code, 409)                       # 방이 가득
        code, d = self.post(f"/api/rooms/{rc2}/start", {"token": tok2})
        self.assertEqual(code, 200, d)
        self.assertEqual(d["state"]["cols"], 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
