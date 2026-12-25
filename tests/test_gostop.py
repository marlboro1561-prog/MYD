"""3인 고스톱(게임 id: gostop) 자동 테스트.

실행:  python3 -m unittest tests.test_gostop -v      (또는 python3 -m unittest discover -s tests)
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as app_module  # noqa: E402
from games import GAMES, game_catalog  # noqa: E402
from games.gostop import GostopGame  # noqa: E402
from games.matgo import ALL_CARD_IDS, CARD_BY_ID  # noqa: E402

P3 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}, {"id": "c", "name": "진우"}]
P2 = [{"id": "a", "name": "수환"}, {"id": "b", "name": "나은"}]
P4 = P3 + [{"id": "d", "name": "윤희"}]


def craft_deck3(p1=None, p2=None, p3=None, floor=None, flips=None):
    """테스트용 48장 배열: [1번 손패 7장][2번 7장][3번 7장][바닥 6장][더미 21장(뒤집을 순서대로)].

    시나리오에 명시한 달은 바닥 채우기에서 피하고, 바닥에는 달마다 한 장씩만 깐다.
    """
    p1 = list(p1 or [])
    p2 = list(p2 or [])
    p3 = list(p3 or [])
    floor = list(floor or [])
    flips = list(flips or [])
    used = set(p1 + p2 + p3 + floor + flips)
    assert len(used) == len(p1) + len(p2) + len(p3) + len(floor) + len(flips), "중복 카드"
    rest = [c for c in ALL_CARD_IDS if c not in used]
    explicit_months = {CARD_BY_ID[c]["month"] for c in (p1 + p2 + p3 + floor + flips)}

    fill_floor = []
    for c in list(rest):
        m = CARD_BY_ID[c]["month"]
        if m in explicit_months:
            continue
        if any(CARD_BY_ID[x]["month"] == m for x in floor + fill_floor):
            continue
        fill_floor.append(c)
        rest.remove(c)
        if len(floor) + len(fill_floor) >= 6:
            break
    floor = floor + fill_floor
    while len(floor) < 6:
        floor.append(rest.pop(0))

    def take(n):
        out = rest[:n]
        del rest[:n]
        return out

    p1 = p1 + take(7 - len(p1))
    p2 = p2 + take(7 - len(p2))
    p3 = p3 + take(7 - len(p3))
    flips = flips + take(21 - len(flips))
    return p1 + p2 + p3 + floor + flips


def flip_order(*flips):
    """deck 은 뒤집을 순서를 뒤집어 쌓는다(pop 이 먼저 준다)."""
    return list(reversed(list(flips)))


# ============================================================ 1. 배분·등록
class TestGostopDeal(unittest.TestCase):
    def test_requires_exactly_three_players(self):
        for players in (P2, P4):
            with self.assertRaises(ValueError):
                GostopGame(players)

    def test_registry_entry(self):
        g = GAMES["gostop"]
        self.assertEqual(g["name"], "고스톱")
        self.assertEqual((g["min_players"], g["max_players"]), (3, 3))
        self.assertTrue(g["ready"])
        self.assertIs(g["engine_cls"], GostopGame)
        self.assertEqual(g["options"], [])
        self.assertIn("3점", g["description"])
        self.assertIn("피박", g["long_description"])
        cat = {c["id"]: c for c in game_catalog()}
        self.assertIn("gostop", cat)
        self.assertEqual((cat["gostop"]["min_players"], cat["gostop"]["max_players"]), (3, 3))
        self.assertEqual(cat["gostop"]["emoji"], "🀄")
        # 맞고(2인)는 그대로
        self.assertEqual((GAMES["matgo"]["min_players"], GAMES["matgo"]["max_players"]), (2, 2))

    def test_deal_counts_and_validity(self):
        g = GostopGame(P3, rng=random.Random(7))
        self.assertEqual(g.game_id, "gostop")
        self.assertEqual(g.GO_THRESHOLD, 3)
        for p in ("a", "b", "c"):
            self.assertEqual(len(g.hands[p]), 7)
        self.assertEqual(len(g.floor), 6)
        self.assertEqual(len(g.deck), 21)
        all_ids = g.hands["a"] + g.hands["b"] + g.hands["c"] + g.floor + g.deck
        self.assertEqual(len(all_ids), 48)
        self.assertEqual(len(set(all_ids)), 48)
        # 바닥 같은 달 2장 초과 금지 / 손패 같은 달 3장 초과 금지
        self.assertLessEqual(max(Counter(CARD_BY_ID[c]["month"] for c in g.floor).values()), 2)
        for p in ("a", "b", "c"):
            self.assertLessEqual(max(Counter(CARD_BY_ID[c]["month"] for c in g.hands[p]).values()), 3)
        self.assertEqual(g.turn, 0)
        self.assertEqual(g.starter_seat, 0)
        self.assertEqual(g.round_mult, 1)
        self.assertEqual(g.phase, "play")

    def test_valid_deal_rules_and_reshuffle(self):
        g = GostopGame(P3, rng=random.Random(1))
        # ALL_CARD_IDS 순서는 1월 4장이 한 손패(0:7)에 몰려 총통 → 부정 배분
        self.assertFalse(g._valid_deal(list(ALL_CARD_IDS)))
        # 바닥(21:27)에 같은 달 3장 → 부정 배분
        bad_floor = list(ALL_CARD_IDS)
        for i, cid in enumerate(["1-0", "1-1", "1-2"]):
            j = bad_floor.index(cid)
            bad_floor[j], bad_floor[21 + i] = bad_floor[21 + i], bad_floor[j]
        self.assertFalse(g._valid_deal(bad_floor))
        # 바닥 같은 달 2장까지는 허용 (손패도 3장 이하)
        valid = craft_deck3(
            p1=["1-2", "1-3", "2-1", "2-2", "2-3", "3-1", "3-2"],
            p2=["3-3", "4-1", "4-2", "4-3", "5-1", "5-2", "5-3"],
            p3=["6-0", "6-1", "6-2", "7-0", "7-1", "7-2", "8-0"],
            floor=["1-0", "1-1", "2-0", "3-0", "4-0", "5-0"],
        )
        self.assertTrue(g._valid_deal(valid))

        # 섞기가 부정 배분을 내면 다시 섞는다
        class SeqRng:
            def __init__(self, seqs):
                self.seqs = list(seqs)
                self.calls = 0

            def shuffle(self, arr):
                arr[:] = list(self.seqs[min(self.calls, len(self.seqs) - 1)])
                self.calls += 1

        rng = SeqRng([list(ALL_CARD_IDS), bad_floor, valid])
        g2 = GostopGame(P3, rng=rng)
        self.assertEqual(rng.calls, 3)
        dealt = (g2.hands["a"] + g2.hands["b"] + g2.hands["c"] + g2.floor + list(reversed(g2.deck)))
        self.assertTrue(g2._valid_deal(dealt))
        self.assertEqual(g2.hands["a"], valid[0:7])
        self.assertEqual(g2.hands["b"], valid[7:14])
        self.assertEqual(g2.hands["c"], valid[14:21])
        self.assertEqual(g2.floor, valid[21:27])
        self.assertEqual(g2.deck[0], valid[47])   # deck 은 reversed(ids[27:48])

    def test_secrecy_in_serialize(self):
        g = GostopGame(P3, rng=random.Random(11))
        for me in ("a", "b", "c"):
            view = g.serialize_for(me)
            others = [p for p in ("a", "b", "c") if p != me]
            dump = json.dumps(view, ensure_ascii=False)
            ids_in_view = set(re.findall(r'"(\d{1,2}-\d)"', dump))
            for o in others:
                self.assertFalse(ids_in_view & set(g.hands[o]), "상대 손패가 샜다")
            self.assertFalse(ids_in_view & set(g.deck), "더미 순서가 샜다")
            self.assertTrue(set(g.floor) <= ids_in_view)
            self.assertEqual({c["id"] for c in view["your_hand"]}, set(g.hands[me]))
            self.assertEqual(len(view["seats"]), 3)
            self.assertEqual(sum(1 for s in view["seats"] if s["is_you"]), 1)
            for s in view["seats"]:
                self.assertNotIn("hand", s)
            self.assertNotIn("deck", view)
            self.assertEqual(view["deck_count"], 21)
            self.assertEqual(view["threshold"], 3)
            self.assertEqual(view["game"], "gostop")
            self.assertFalse(view["finished"])
            self.assertEqual(len(view["seats"][0]["captured"]), 0)


# ============================================================ 2. 차례·동작
class TestGostopTurns(unittest.TestCase):
    def test_turn_rotation_three_players(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["1-2", "2-2"], "b": ["5-2", "4-2"], "c": ["11-2", "12-2"]}
        g.floor = ["1-3", "6-2", "7-2", "8-2", "9-2", "10-2"]
        g.deck = flip_order("3-2", "4-3", "5-3", "6-3")

        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertIn("1-2", g.captured["a"])
        self.assertIn("1-3", g.captured["a"])
        self.assertIn("3-2", g.floor)            # 뒤집은 3월은 바닥에 깔린다
        self.assertEqual(g.turn, 1)

        ok, err = g.apply("b", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 2)

        # 남의 차례에는 낼 수 없다
        ok, _ = g.apply("b", "play_card", {"card_id": "4-2"})
        self.assertFalse(ok)

        ok, err = g.apply("c", "play_card", {"card_id": "11-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 0)              # 2 → 0 순환

        ok, err = g.apply("a", "play_card", {"card_id": "2-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 1)

    def test_two_floor_matches_need_target(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["3-0", "2-2"], "b": ["6-2"], "c": ["11-2"]}
        g.floor = ["3-2", "3-3", "6-3", "7-2", "8-2", "9-2"]
        g.deck = flip_order("10-2", "5-3")
        ok, err = g.apply("a", "play_card", {"card_id": "3-0"})
        self.assertFalse(ok)
        self.assertIn("골라", err)
        ok, err = g.apply("a", "play_card", {"card_id": "3-0", "target_id": "3-3"})
        self.assertTrue(ok, err)
        self.assertIn("3-0", g.captured["a"])
        self.assertIn("3-3", g.captured["a"])
        self.assertNotIn("3-2", g.captured["a"])
        self.assertIn("3-2", g.floor)
        self.assertEqual(g.turn, 1)

    def test_shake_bomb_free_flips_junkin(self):
        # 흔들기: 6월 3장, 바닥에 6월 없음
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["6-0", "6-1", "6-2", "2-2"], "b": ["3-2", "4-2"], "c": ["4-3", "5-2"]}
        g.floor = ["8-2", "9-2"]
        g.deck = flip_order("10-2", "11-2", "12-2")
        v = g.serialize_for("a")
        self.assertIn(6, v["can_shake"])
        self.assertNotIn(6, v["can_bomb"])
        ok, err = g.apply("a", "play_card", {"card_id": "6-0", "shake": True})
        self.assertTrue(ok, err)
        self.assertEqual(g.shake_count["a"], 1)
        self.assertEqual(g.turn, 1)

        # 폭탄: 5월 3장, 바닥에 5월 1장 → 4장 + 상대 두 명에게서 피 1장씩 + 빈 패 2회
        g2 = GostopGame(P3, deck_order=craft_deck3())
        g2.hands = {"a": ["5-0", "5-1", "5-2", "2-2"], "b": ["3-2", "4-2"], "c": ["4-3", "7-2"]}
        g2.floor = ["5-3", "8-2"]
        g2.deck = flip_order("10-2", "11-2", "12-2")
        g2.captured = {"a": [], "b": ["1-2"], "c": ["1-3"]}
        v2 = g2.serialize_for("a")
        self.assertIn(5, v2["can_bomb"])
        self.assertNotIn(5, v2["can_shake"])
        ok, err = g2.apply("a", "bomb", {"month": 5})
        self.assertTrue(ok, err)
        self.assertEqual(len([c for c in g2.captured["a"] if CARD_BY_ID[c]["month"] == 5]), 4)
        self.assertEqual(g2.shake_count["a"], 1)
        self.assertEqual(g2.free_flips["a"], 2)
        self.assertEqual(g2.free_flips["b"], 0)
        self.assertIn("1-2", g2.captured["a"])
        self.assertIn("1-3", g2.captured["a"])
        self.assertEqual(g2.turn, 1)

        # 빈 패로 뒤집기
        g3 = GostopGame(P3, deck_order=craft_deck3())
        g3.hands = {"a": ["2-2"], "b": ["3-2"], "c": ["4-2"]}
        g3.floor = ["8-2", "9-2"]
        g3.deck = flip_order("10-2", "11-2", "12-2")
        g3.free_flips["a"] = 2
        ok, err = g3.apply("a", "flip_only")
        self.assertTrue(ok, err)
        self.assertEqual(g3.free_flips["a"], 1)
        self.assertIn("10-2", g3.floor)

        # 국진 → 쌍피
        g4 = GostopGame(P3, deck_order=craft_deck3())
        g4.captured["a"] = ["9-0"]
        ok, err = g4.apply("a", "convert_junkin")
        self.assertTrue(ok, err)
        self.assertTrue(g4.junkin_pi["a"])
        ok, _ = g4.apply("a", "convert_junkin")
        self.assertFalse(ok)
        self.assertEqual(g4.serialize_for("a")["seats"][0]["score"]["pi_count"], 2)
        self.assertEqual(g4.serialize_for("a")["seats"][0]["score"]["yeol_count"], 0)


# ============================================================ 3. 피 뺏기 (상대 두 명 각각)
class TestGostopSteals(unittest.TestCase):
    def test_jjok_steals_one_from_each_opponent(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["4-0", "2-2"], "b": ["6-2", "3-2"], "c": ["7-2", "8-3"]}
        g.floor = ["9-2", "5-2", "10-2", "11-2", "12-2", "1-3"]
        g.deck = flip_order("4-2", "5-3", "6-3")
        g.captured = {"a": [], "b": ["1-2", "1-0"], "c": ["2-2", "2-0"]}
        ok, err = g.apply("a", "play_card", {"card_id": "4-0"})
        self.assertTrue(ok, err)
        self.assertIn("4-0", g.captured["a"])
        self.assertIn("4-2", g.captured["a"])
        # 상대 두 명 각각에게서 홑피 1장씩
        self.assertIn("1-2", g.captured["a"])
        self.assertIn("2-2", g.captured["a"])
        self.assertNotIn("1-2", g.captured["b"])
        self.assertNotIn("2-2", g.captured["c"])
        self.assertEqual(g.captured["b"], ["1-0"])     # 광은 그대로
        self.assertEqual(g.captured["c"], ["2-0"])
        steal = [e for e in g.last_event["events"] if e["type"] == "steal"]
        self.assertEqual(len(steal), 1)
        self.assertEqual(steal[0]["count"], 2)
        self.assertEqual(g.turn, 1)

    def test_steal_prefers_ssangpi_when_no_plain_pi(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["4-0", "2-2"], "b": ["6-2", "3-2"], "c": ["7-2", "8-3"]}
        g.floor = ["9-2", "5-2", "10-2", "11-2", "12-2", "1-3"]
        g.deck = flip_order("4-2", "5-3", "6-3")
        g.captured = {"a": [], "b": ["11-1", "1-0"], "c": ["9-0", "12-3"]}   # 쌍피만 있는 상대
        ok, err = g.apply("a", "play_card", {"card_id": "4-0"})
        self.assertTrue(ok, err)
        self.assertIn("11-1", g.captured["a"])
        self.assertIn("12-3", g.captured["a"])
        self.assertEqual(g.captured["b"], ["1-0"])
        self.assertEqual(g.captured["c"], ["9-0"])

    def test_ttadak_steals_from_both(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["6-0", "2-2"], "b": ["9-2", "3-2"], "c": ["10-2", "8-3"]}
        g.floor = ["6-2", "6-3", "5-2", "7-2", "11-2", "12-2"]
        g.deck = flip_order("6-1", "8-2", "10-3")
        g.captured = {"a": [], "b": ["1-2"], "c": ["2-2"]}
        ok, err = g.apply("a", "play_card", {"card_id": "6-0", "target_id": "6-3"})
        self.assertTrue(ok, err)
        got = set(g.captured["a"])
        self.assertTrue({"6-0", "6-2", "6-3", "6-1"} <= got, got)   # 따닥 → 4장 모두
        self.assertFalse([f for f in g.floor if CARD_BY_ID[f]["month"] == 6])
        self.assertIn("1-2", got)
        self.assertIn("2-2", got)
        self.assertEqual(g.captured["b"], [])
        self.assertEqual(g.captured["c"], [])
        self.assertEqual(g.turn, 1)

    def test_sweep_steals_from_both(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["1-2", "2-2"], "b": ["9-2", "3-2"], "c": ["10-2", "4-3"]}
        g.floor = ["1-3", "7-2"]
        g.deck = flip_order("7-3", "5-3")
        g.captured = {"a": [], "b": ["3-3"], "c": ["4-2"]}
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.floor, [])                 # 바닥이 비었다 → 쓸
        self.assertEqual(g.captured["b"], [])
        self.assertEqual(g.captured["c"], [])
        self.assertIn("3-3", g.captured["a"])
        self.assertIn("4-2", g.captured["a"])
        types = [e["type"] for e in g.last_event["events"]]
        self.assertIn("sweep", types)
        self.assertIn("steal", types)

    def test_ppeok_take_steals_one_from_each(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["1-2", "2-2"], "b": ["1-0", "9-2"], "c": ["3-2", "10-2"]}
        g.floor = ["1-3", "5-2"]
        g.deck = flip_order("1-1", "8-2", "11-2")
        g.captured = {"a": ["4-2"], "b": [], "c": ["6-2"]}
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.ppuk_owner.get(1), "a")
        self.assertEqual(sorted(c for c in g.floor if CARD_BY_ID[c]["month"] == 1),
                         ["1-1", "1-2", "1-3"])
        self.assertNotIn("1-2", g.captured["a"])        # 뻑은 아무도 못 가진다
        self.assertEqual(g.turn, 1)

        ok, err = g.apply("b", "play_card", {"card_id": "1-0"})
        self.assertTrue(ok, err)
        got = {c for c in g.captured["b"] if CARD_BY_ID[c]["month"] == 1}
        self.assertEqual(len(got), 4)
        self.assertIn("4-2", g.captured["b"])           # a 에게서 피 1장
        self.assertIn("6-2", g.captured["b"])           # c 에게서 피 1장
        self.assertEqual(g.captured["a"], [])
        self.assertEqual(g.captured["c"], [])
        self.assertNotIn(1, g.ppuk_owner)
        self.assertEqual(g.turn, 2)

    def test_self_ppeok_take_steals_two_from_each(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["1-2", "1-0"], "b": ["5-2", "3-2"], "c": ["6-2", "4-2"]}
        g.floor = ["1-3", "8-2"]
        g.deck = flip_order("1-1", "9-2", "10-2", "11-2", "12-2")
        g.captured = {"a": [], "b": ["7-2", "7-3"], "c": ["11-1", "12-3"]}   # b 홑피 2장, c 쌍피 2장
        ok, err = g.apply("a", "play_card", {"card_id": "1-2"})   # a 가 뻑을 싼다
        self.assertTrue(ok, err)
        self.assertEqual(g.ppuk_owner.get(1), "a")
        ok, err = g.apply("b", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 2)
        ok, err = g.apply("c", "play_card", {"card_id": "6-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 0)

        ok, err = g.apply("a", "play_card", {"card_id": "1-0"})   # 자기가 싼 뻑을 자기가 먹음
        self.assertTrue(ok, err)
        got = {c for c in g.captured["a"] if CARD_BY_ID[c]["month"] == 1}
        self.assertEqual(len(got), 4)
        self.assertIn("7-2", g.captured["a"])           # b 에게서 2장
        self.assertIn("7-3", g.captured["a"])
        self.assertIn("11-1", g.captured["a"])          # c 에게서 쌍피 2장
        self.assertIn("12-3", g.captured["a"])
        self.assertEqual(g.captured["b"], [])
        self.assertEqual(g.captured["c"], [])
        take = [e for e in g.last_event["events"] if e["type"] == "ppuk_take"]
        self.assertEqual(len(take), 1)
        self.assertTrue(take[0]["self"])
        steal = [e for e in g.last_event["events"] if e["type"] == "steal"]
        self.assertEqual(steal[0]["count"], 4)


# ============================================================ 4. 고/스톱·정산
class TestGostopGoStop(unittest.TestCase):
    def test_three_point_threshold_and_go_passes_turn(self):
        # 2점(비삼광)은 3점 문턱 미만 → 고/스톱 없이 차례가 넘어간다
        g = GostopGame(P3, deck_order=craft_deck3())
        g.hands = {"a": ["9-0", "3-2", "4-2"], "b": ["2-0", "7-2", "5-2"], "c": ["6-2", "8-2", "10-2"]}
        g.floor = ["11-2", "12-2"]
        g.deck = flip_order("1-0", "3-0", "8-0", "4-0", "5-0", "6-0", "7-0")
        g.captured = {"a": ["1-0", "3-0", "12-0"], "b": [], "c": []}       # 비삼광 2점
        ok, err = g.apply("a", "play_card", {"card_id": "9-0"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.turn, 1)

        # 3점(홍단) → await_decision
        g2 = GostopGame(P3, deck_order=craft_deck3())
        g2.hands = {"a": ["9-0", "3-2", "4-2"], "b": ["2-0", "7-2", "5-2"], "c": ["6-2", "8-2", "10-2"]}
        g2.floor = ["11-2", "12-2"]
        g2.deck = flip_order("1-0", "3-0", "8-0", "4-0", "5-0", "6-0", "7-0")
        g2.captured = {"a": ["1-1", "2-1", "3-1", "4-0"], "b": [], "c": []}   # 홍단 3점
        ok, err = g2.apply("a", "play_card", {"card_id": "9-0"})
        self.assertTrue(ok, err)
        self.assertEqual(g2.phase, "await_decision")
        va = g2.serialize_for("a")
        self.assertTrue(va["decision"]["is_you"])
        self.assertEqual(va["decision"]["base"], 3)
        self.assertEqual(va["decision"]["go_count"], 0)
        vb = g2.serialize_for("b")
        self.assertFalse(vb["decision"]["is_you"])
        # 다른 사람은 대신 고/스톱을 누를 수 없다
        ok, _ = g2.apply("b", "go")
        self.assertFalse(ok)
        ok, _ = g2.apply("b", "stop")
        self.assertFalse(ok)
        # 고 → 차례가 다음 사람(b, 자리 1)으로 넘어간다
        ok, err = g2.apply("a", "go")
        self.assertTrue(ok, err)
        self.assertEqual(g2.go_count["a"], 1)
        self.assertEqual(g2.last_go_base["a"], 3)
        self.assertEqual(g2.phase, "play")
        self.assertEqual(g2.turn, 1)

    def test_stop_settlement_two_losers_and_breakdown(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        # 승자 a: 삼광 3점 + 피 10장(1점) = 4점, 1고(+1) → subtotal 5
        g.captured = {
            "a": ["1-0", "3-0", "8-0",
                  "1-2", "1-3", "2-2", "2-3", "3-3", "4-2", "4-3", "5-3", "6-3", "7-2"],
            "b": ["9-2", "9-3", "10-2", "10-3", "11-2"],                    # 피 5장 → 피박, 광 0장 → 광박
            "c": ["11-0", "7-3", "8-2", "8-3", "11-1", "12-3"],             # 피 7장(쌍피 포함) → 피박 아님, 광 1장, 2고 → 고박
        }
        g.go_count = {"a": 1, "b": 0, "c": 2}
        g.phase = "await_decision"
        g.turn = 0
        ok, err = g.apply("a", "stop")
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        res = g.result
        self.assertEqual(res["winner"], "a")
        self.assertEqual(res["winner_name"], "수환")
        self.assertEqual(res["reason"], "stop")
        self.assertEqual(res["breakdown"]["total"], 4)
        self.assertEqual(res["go_count"], 1)
        self.assertEqual(res["go_bonus"], 1)
        self.assertEqual(res["subtotal"], 5)
        self.assertEqual(res["multiplier"], 1)
        self.assertEqual([l["id"] for l in res["losers"]], ["b", "c"])
        lb, lc = res["losers"]
        self.assertEqual(lb["name"], "나은")
        self.assertEqual(lc["name"], "진우")
        self.assertTrue(any("피박(피 5장)" in m["label"] for m in lb["multipliers"]))
        self.assertTrue(any("광박" in m["label"] for m in lb["multipliers"]))
        self.assertEqual(lb["multiplier"], 4)
        self.assertEqual(lb["pay"], 20)
        self.assertFalse(any("피박" in m["label"] for m in lc["multipliers"]))   # 피 7장 > 5
        self.assertFalse(any("광박" in m["label"] for m in lc["multipliers"]))   # 광 1장
        self.assertTrue(any("고박(2고)" in m["label"] for m in lc["multipliers"]))
        self.assertEqual(lc["multiplier"], 2)
        self.assertEqual(lc["pay"], 10)
        self.assertEqual(res["total"], 30)
        self.assertEqual(res["total"], lb["pay"] + lc["pay"])
        self.assertEqual(lb["breakdown"]["pi_count"], 5)
        self.assertEqual(lc["go_count"], 2)

        # 보는 사람 기준 is_you / is_you_winner
        va = g.serialize_for("a")
        self.assertTrue(va["result"]["is_you_winner"])
        self.assertFalse(any(l["is_you"] for l in va["result"]["losers"]))
        vb = g.serialize_for("b")
        self.assertFalse(vb["result"]["is_you_winner"])
        self.assertTrue([l for l in vb["result"]["losers"] if l["id"] == "b"][0]["is_you"])
        self.assertFalse([l for l in vb["result"]["losers"] if l["id"] == "c"][0]["is_you"])
        self.assertTrue(vb["seats"][0]["is_winner"])

        # 다음 판 선은 승자(a, 자리 0)
        ok, err = g.apply("c", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.round_no, 2)
        self.assertEqual(g.turn, 0)
        self.assertEqual(g.go_count["a"], 0)
        self.assertEqual(g.phase, "play")

    def test_pibak_boundary_and_winner_without_pi(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        winner = ["1-0", "3-0", "8-0",
                  "1-2", "1-3", "2-2", "2-3", "3-2", "3-3", "4-2", "4-3", "5-2", "5-3"]
        g.captured = {
            "a": winner,
            "b": ["6-2", "6-3", "7-2", "7-3", "8-2"],                # 피 5장 → 피박
            "c": ["8-3", "9-2", "9-3", "10-2", "10-3", "11-2"],       # 피 6장 → 피박 아님
        }
        g.go_count = {"a": 0, "b": 0, "c": 0}
        res = g._compute_result("a")
        lb, lc = res["losers"]
        self.assertTrue(any("피박(피 5장)" in m["label"] for m in lb["multipliers"]))
        self.assertFalse(any("피박" in m["label"] for m in lc["multipliers"]))
        self.assertTrue(any("광박" in m["label"] for m in lb["multipliers"]))
        self.assertTrue(any("광박" in m["label"] for m in lc["multipliers"]))
        self.assertEqual(lb["pay"], 4 * 4)     # 삼광 3 + 피 1 = 4 → ×피박 ×광박
        self.assertEqual(lc["pay"], 4 * 2)     # ×광박
        self.assertEqual(res["total"], 24)

        # 승자에게 피 점수가 없으면 패자가 피 1장이어도 피박 아님
        g.captured["a"] = ["1-0", "3-0", "8-0"]     # 삼광 3점만
        g.captured["c"] = []
        res2 = g._compute_result("a")
        self.assertFalse(any("피박" in m["label"] for m in res2["losers"][0]["multipliers"]))
        self.assertEqual(res2["losers"][0]["pay"], 3 * 2)   # 광박만

    def test_go_bonus_and_multiplier_table(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.captured = {"a": ["1-1", "2-1", "3-1"], "b": [], "c": []}   # 홍단 3점
        g.shake_count = {"a": 0, "b": 0, "c": 0}
        g.round_mult = 1
        for n, bonus, mult in ((0, 0, 1), (1, 1, 1), (2, 2, 1), (3, 3, 2), (4, 4, 4)):
            g.go_count = {"a": n, "b": 0, "c": 0}
            res = g._compute_result("a")
            self.assertEqual(res["go_bonus"], bonus, n)
            self.assertEqual(res["subtotal"], 3 + bonus, n)
            self.assertEqual(res["multiplier"], mult, n)
            # 패자 둘 모두 패자배수 1 → 지불은 각각 subtotal × mult, total 은 그 두 배
            self.assertEqual([l["pay"] for l in res["losers"]], [(3 + bonus) * mult] * 2, n)
            self.assertEqual(res["total"], (3 + bonus) * mult * 2, n)

    def test_common_multipliers_apply_to_both_losers(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.captured = {"a": ["2-0", "4-0", "8-1", "5-0", "6-0", "7-0", "10-0"],  # 열끗 7장(고도리) → 멍따
                      "b": [], "c": []}
        g.shake_count = {"a": 1, "b": 0, "c": 0}
        g.round_mult = 2
        g.go_count = {"a": 0, "b": 0, "c": 0}
        res = g._compute_result("a")
        labels = [m["label"] for m in res["multipliers"]]
        self.assertTrue(any("흔들기" in l for l in labels))
        self.assertTrue(any("멍따" in l for l in labels))
        self.assertTrue(any("나가리" in l for l in labels))
        self.assertEqual(res["multiplier"], 8)
        bd = res["breakdown"]["total"]
        for l in res["losers"]:
            self.assertEqual(l["pay"], bd * 8)
        self.assertEqual(res["total"], bd * 8 * 2)


# ============================================================ 5. 판 흐름
class TestGostopRoundFlow(unittest.TestCase):
    def test_next_round_requires_finished(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        ok, _ = g.apply("a", "next_round")
        self.assertFalse(ok)

    def test_nagari_doubles_and_starter_stays(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.starter_seat = 1
        g.turn = 1
        g.deck = []
        g.hands = {"a": [], "b": ["1-2"], "c": []}
        g.floor = ["9-2"]
        g.captured = {"a": [], "b": [], "c": []}
        ok, err = g.apply("b", "play_card", {"card_id": "1-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertIsNone(g.winner)
        self.assertEqual(g.result["reason"], "draw")
        self.assertEqual(g.result["total"], 0)
        self.assertEqual(g.round_mult, 1)
        v = g.serialize_for("c")
        self.assertEqual(len(v["result"]["breakdowns_view"]), 3)
        mine = [b for b in v["result"]["breakdowns_view"] if b["is_you"]]
        self.assertEqual([m["name"] for m in mine], ["진우"])
        self.assertEqual(v["history"][-1]["reason"], "draw")
        ok, err = g.apply("a", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.round_no, 2)
        self.assertEqual(g.round_mult, 2)         # 나가리 이월 ×2
        self.assertEqual(g.turn, 1)               # 나가리면 선 유지
        self.assertEqual(g.phase, "play")
        self.assertEqual(g.go_count["b"], 0)

    def test_last_turn_auto_stop_no_steal_and_winner_starts_next(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.deck = []
        g.hands = {"a": [], "b": [], "c": ["5-2"]}
        g.captured = {"a": ["6-2", "6-3"], "b": ["7-2", "7-3"], "c": ["1-1", "2-1", "3-1"]}  # c 홍단 3점
        g.floor = ["5-3"]
        g.turn = 2
        ok, err = g.apply("c", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertEqual(g.winner, "c")
        self.assertEqual(g.result["reason"], "auto_stop")
        self.assertEqual(g.result["breakdown"]["total"], 3)
        # 마지막 차례에는 쓸 피 뺏기를 적용하지 않는다 (바닥이 비었어도)
        self.assertEqual(g.floor, [])
        self.assertEqual(g.captured["a"], ["6-2", "6-3"])
        self.assertEqual(g.captured["b"], ["7-2", "7-3"])
        types = [e["type"] for e in g.last_event["events"]]
        self.assertNotIn("sweep", types)
        self.assertNotIn("steal", types)
        self.assertEqual(g.result["total"], 6)    # 패자 둘 각각 3점
        ok, err = g.apply("a", "next_round")
        self.assertTrue(ok, err)
        self.assertEqual(g.turn, 2)               # 승자가 다음 판 선

    def test_last_turn_below_threshold_is_draw(self):
        g = GostopGame(P3, deck_order=craft_deck3())
        g.deck = []
        g.hands = {"a": [], "b": ["5-2"], "c": []}
        g.captured = {"a": [], "b": ["1-1", "2-1"], "c": []}   # 띠 2장 → 0점
        g.floor = ["9-2"]
        g.turn = 1
        ok, err = g.apply("b", "play_card", {"card_id": "5-2"})
        self.assertTrue(ok, err)
        self.assertEqual(g.phase, "finished")
        self.assertIsNone(g.winner)
        self.assertEqual(g.result["reason"], "draw")


# ============================================================ 6. API 스모크
class TestGostopApi(unittest.TestCase):
    def setUp(self):
        app_module.ROOMS.clear()
        self.c = app_module.app.test_client()

    def post(self, path, body):
        r = self.c.post(path, json=body)
        return r.status_code, r.get_json()

    def test_catalog_and_healthz_include_gostop(self):
        r = self.c.get("/api/catalog")
        cat = {g["id"]: g for g in r.get_json()["catalog"]}
        self.assertIn("gostop", cat)
        self.assertEqual((cat["gostop"]["min_players"], cat["gostop"]["max_players"]), (3, 3))
        self.assertTrue(cat["gostop"]["ready"])
        h = self.c.get("/healthz").get_json()
        self.assertIn("gostop", h["games"])
        self.assertIn("matgo", h["games"])

    def test_three_player_room_start_and_play_card(self):
        code, d = self.post("/api/rooms", {"name": "수환", "game": "gostop"})
        self.assertEqual(code, 200)
        rc, t1 = d["code"], d["you"]["token"]
        code, d2 = self.post(f"/api/rooms/{rc}/join", {"name": "나은"})
        self.assertEqual(code, 200)
        # 2명일 때는 시작 불가
        code, e = self.post(f"/api/rooms/{rc}/start", {"token": t1})
        self.assertEqual(code, 400)
        code, d3 = self.post(f"/api/rooms/{rc}/join", {"name": "진우"})
        t2, t3 = d2["you"]["token"], d3["you"]["token"]
        # 4명째가 있으면 시작 불가
        code, d4 = self.post(f"/api/rooms/{rc}/join", {"name": "윤희"})
        t4 = d4["you"]["token"]
        code, e = self.post(f"/api/rooms/{rc}/start", {"token": t1})
        self.assertEqual(code, 400)
        self.post(f"/api/rooms/{rc}/leave", {"token": t4})

        code, d = self.post(f"/api/rooms/{rc}/start", {"token": t1})
        self.assertEqual(code, 200, d)
        st = d["state"]
        self.assertEqual(st["game"], "gostop")
        self.assertEqual(len(st["seats"]), 3)
        self.assertEqual(st["threshold"], 3)
        self.assertEqual(len(d["players"]), 3)
        self.assertEqual(len(st["your_hand"]), 7)
        self.assertEqual(st["deck_count"], 21)

        # 방장(a) 차례 — 손패 1장 play_card → 200
        card = st["your_hand"][0]
        payload = {"token": t1, "action": "play_card", "card_id": card["id"]}
        matches = [f for f in st["floor"] if f["month"] == card["month"]]
        if len(matches) == 2:
            payload["target_id"] = matches[0]["id"]
        code, d = self.post(f"/api/rooms/{rc}/action", payload)
        self.assertEqual(code, 200, d)
        self.assertEqual(len(d["state"]["your_hand"]), 6)
        self.assertNotIn(card["id"], [c["id"] for c in d["state"]["your_hand"]])
        self.assertGreater(d["state"]["seq"], st["seq"])

        # 다른 사람(b) 뷰: 자기 손패 7장, 남의 손패 미노출, 좌석 3개
        r = self.c.get(f"/api/rooms/{rc}/state?token={t2}")
        vb = r.get_json()["state"]
        self.assertEqual(len(vb["seats"]), 3)
        self.assertEqual(len(vb["your_hand"]), 7)
        self.assertEqual(sum(1 for s in vb["seats"] if s["is_you"]), 1)
        dump = json.dumps(vb, ensure_ascii=False)
        ids_in_view = set(re.findall(r'"(\d{1,2}-\d)"', dump))
        a_hand_ids = {c["id"] for c in d["state"]["your_hand"]}
        self.assertFalse(ids_in_view & a_hand_ids, "a 의 남은 손패가 b 뷰에 샜다")
        # b 가 자기 차례가 아니면 play_card 는 400
        if not vb["turn"]["is_you"] and vb["phase"] == "play":
            code, e = self.post(f"/api/rooms/{rc}/action",
                                {"token": t3, "action": "play_card", "card_id": vb["your_hand"][0]["id"]})
            self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
