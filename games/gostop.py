"""고스톱(3인 고스톱) 게임 엔진 (서버 권위).

화투 48장(12달 × 4장)을 서버에서 섞어 3명에게 나눠 준다. 상대 두 명의 손패와 더미 순서는
serialize_for() 결과에 절대 들어가지 않는다(비밀 정보는 각자의 serialize 결과 안에만).
카드 목록·족보 점수·정렬은 games/matgo.py 의 것을 그대로 import 해 재사용한다.

구현한 규칙 (3인 고스톱 기준)
-------------------------------
* 배분: 각자 7장, 바닥 6장, 더미 21장. 바닥에 같은 달 2장 초과이거나 손에 같은 달 4장이
  나오면 다시 섞어 돌린다.
* 차례: 0 → 1 → 2 → 0 순서로 손패 1장을 내고(같은 달 바닥 패가 있으면 가져옴, 두 장이면 고를 수
  있음) 더미 맨 위 1장을 뒤집어 똑같이 맞춘다.
* 뻑: 낸 패로 바닥 패를 먹으려는데 뒤집은 패까지 같은 달 → 세 장을 바닥에 쌓는다(아무도 못 가짐).
  그 달의 네 번째 패를 내거나 뒤집은 사람이 네 장을 모두 가져가고 상대 두 명에게서 피 1장씩 뺏는다
  (자기가 싼 뻑을 자기가 먹는 '자뻑'은 상대 두 명에게서 각각 2장).
* 따닥: 바닥에 같은 달 2장이 있고 낸 패로 두 장을 먹은 뒤, 뒤집은 패까지 같은 달 → 4장 획득
  + 상대 두 명에게서 피 1장씩.
* 쪽: 맞는 패 없이 낸 패와 뒤집은 패가 같은 달 → 두 장 획득 + 상대 두 명에게서 피 1장씩.
* 쓸: 차례가 끝났을 때 바닥이 비면 + 상대 두 명에게서 피 1장씩.
  (마지막 차례 — 더미가 비고 세 손패가 모두 빈 뒤 — 에는 쪽·쓸·따닥·뻑 피 뺏기를 적용하지 않음)
* 흔들기: 같은 달 3장을 들고 바닥에 그 달이 없을 때 공개하고 내면(승리 시) 점수 ×2.
* 폭탄: 같은 달 3장을 들고 바닥에 그 달 1장이 있을 때 3장을 한꺼번에 내어 4장 획득 + 피 1장씩
  + 점수 ×2 + '빈 패'(손패 없이 더미만 뒤집는 차례) 2번.
* 국진(9월 열끗): 자기 차례에 '쌍피'로 바꿀 수 있다(한 번 바꾸면 되돌리지 않음). 피 뺏기 대상이 아니다.
* 점수: 광(3광 3점·비삼광 2점·4광 4점·5광 15점), 띠(5장부터 1점씩 + 홍단/청단/초단 각 3점),
  열끗(5장부터 1점씩 + 고도리 5점), 피(10장부터 1점씩, 쌍피 2장, 국진 쌍피 2장).
* 고/스톱: 차례가 끝났을 때 기본점수 3점 이상이고 마지막 '고' 때보다 높으면 고 또는 스톱.
  고 1회 +1, 2회 +2, 3고부터 (기본점수 + 고 횟수) × 2^(고-2). 마지막 차례는 3점 이상이면 자동 스톱.
* 정산(승자 1명 vs 패자 2명 각각): 기본 = 승자 족보 점수, 여기에 고 보너스를 더한 subtotal 에
  공통 배수(고 배수, 흔들기·폭탄 2배씩, 멍따(열끗 7장 이상) ×2, 앞 판 나가리 ×2)와
  패자별 배수(피박 — 승자 피 점수 있음 & 그 패자 피 환산 1~5장 이하 ×2, 광박 — 승자 광 점수 있음 &
  그 패자 광 0장 ×2, 고박 — 그 패자가 고를 외쳤으면 ×2)를 곱한다. 두 패자의 지불점 합이 result["total"].
* 나가리: 더미와 세 손패를 다 써도 아무도 스톱하지 못하면 무승부. 다음 판은 ×2, 선 유지.
"""
from __future__ import annotations

import random
from collections import Counter

from .matgo import (
    ALL_CARD_IDS,
    CARD_BY_ID,
    DAN_LABEL,      # noqa: F401  (matgo와 같은 족보 모듈을 재사용)
    DAN_SETS,       # noqa: F401
    GODEURI_MONTHS,  # noqa: F401
    KIND_SORT,      # noqa: F401
    KIND_VALUE,     # noqa: F401
    TAKE_PRIORITY,
    score_breakdown,
    sort_key,
)


class GostopGame:
    game_id = "gostop"
    GO_THRESHOLD = 3
    PLAYER_COUNT = 3
    HAND_SIZE = 7
    FLOOR_SIZE = 6

    def __init__(self, players, options=None, rng=None, deck_order=None, host_id=None):
        if len(players) != self.PLAYER_COUNT:
            raise ValueError("고스톱은 정확히 3명이어야 합니다.")
        self.rng = rng or random.Random()
        self.seats = [p["id"] for p in players]
        self.names = {p["id"]: p["name"] for p in players}
        self.host_id = host_id or self.seats[0]
        self._deck_order_override = list(deck_order) if deck_order else None

        self.round_no = 0
        self.history = []
        self.draw_streak = 0
        self.pending_draw_mult = 1
        self.starter_seat = 0
        self.seq = 0
        self.log = []
        self.last_event = None
        self._new_round(0)

    @property
    def finished(self):
        return self.phase == "finished"

    # ------------------------------------------------------------------ setup
    def _valid_deal(self, ids):
        floor = ids[21:27]
        hands = (ids[0:7], ids[7:14], ids[14:21])
        cnt = Counter(CARD_BY_ID[c]["month"] for c in floor)
        if any(v > 2 for v in cnt.values()):
            return False
        for group in hands:
            cnt = Counter(CARD_BY_ID[c]["month"] for c in group)
            if any(v > 3 for v in cnt.values()):
                return False
        return True

    def _shuffle_ids(self):
        for _ in range(500):
            ids = list(ALL_CARD_IDS)
            self.rng.shuffle(ids)
            if self._valid_deal(ids):
                return ids
        return ids

    def _new_round(self, starter_seat):
        self.round_no += 1
        if self._deck_order_override is not None:
            ids = list(self._deck_order_override)
            self._deck_order_override = None
        else:
            ids = self._shuffle_ids()
        a, b, c = self.seats
        self.hands = {a: ids[0:7], b: ids[7:14], c: ids[14:21]}
        self.floor = ids[21:27]
        self.deck = list(reversed(ids[27:48]))  # pop() 하면 덱 순서대로 뒤집힌다
        self.captured = {a: [], b: [], c: []}
        self.turn = starter_seat
        self.phase = "play"
        self.go_count = {a: 0, b: 0, c: 0}
        self.last_go_base = {a: 0, b: 0, c: 0}
        self.shake_count = {a: 0, b: 0, c: 0}
        self.junkin_pi = {a: False, b: False, c: False}
        self.free_flips = {a: 0, b: 0, c: 0}
        self.ppuk_owner = {}
        self.winner = None
        self.result = None
        self.last_event = None
        self.round_mult = self.pending_draw_mult
        self.pending_draw_mult = 1
        self._log(f"제 {self.round_no}판 시작 · {self.names[self._cur()]} 선"
                  + (f" · 나가리 이월 ×{self.round_mult}" if self.round_mult > 1 else ""))

    # ------------------------------------------------------------------ utils
    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 80:
            self.log = self.log[-80:]

    def _seat(self, pid):
        return self.seats.index(pid) if pid in self.seats else -1

    def _cur(self):
        return self.seats[self.turn]

    def _opps(self, pid):
        return [p for p in self.seats if p != pid]

    def _month(self, cid):
        return CARD_BY_ID[cid]["month"]

    def _score(self, pid):
        return score_breakdown([CARD_BY_ID[c] for c in self.captured[pid]], self.junkin_pi[pid])

    def _all_hands_empty(self):
        return all(len(self.hands[p]) == 0 for p in self.seats)

    def _is_last_turn(self):
        return len(self.deck) == 0 and self._all_hands_empty()

    @staticmethod
    def _take_key(cid):
        return TAKE_PRIORITY[CARD_BY_ID[cid]["kind"]]

    def _steal_pi(self, pid, times):
        """상대 두 명 각각에게서 피를 times 장씩 뺏는다 (홑피 먼저, 없으면 쌍피. 국진은 대상 아님)."""
        stolen = []
        for opp in self._opps(pid):
            for _ in range(times):
                pool = self.captured[opp]
                cand = [c for c in pool if CARD_BY_ID[c]["kind"] == "pi"]
                if not cand:
                    cand = [c for c in pool if CARD_BY_ID[c]["kind"] == "ssangpi"]
                if not cand:
                    break
                take = cand[0]
                pool.remove(take)
                self.captured[pid].append(take)
                stolen.append(take)
        return stolen

    # ------------------------------------------------------------------ actions
    def apply(self, pid, action, data=None):
        data = data or {}
        if self._seat(pid) < 0:
            return False, "이 방의 참가자가 아니에요."
        if action == "next_round":
            return self.next_round(pid)
        if self.phase == "finished":
            return False, "판이 끝났어요."
        if self.phase == "await_decision":
            if self._seat(pid) != self.turn:
                return False, f"지금은 {self.names[self._cur()]}님이 고/스톱을 고르는 중이에요."
            if action == "go":
                return self._go(pid)
            if action == "stop":
                return self._stop(pid)
            return False, "지금은 고 또는 스톱만 고를 수 있어요."
        # phase == play
        if self._seat(pid) != self.turn:
            return False, "내 차례가 아니에요."
        if action == "play_card":
            return self._play_card(pid, data)
        if action == "bomb":
            return self._bomb(pid, data)
        if action == "flip_only":
            return self._flip_only(pid)
        if action == "convert_junkin":
            return self._convert_junkin(pid)
        return False, "알 수 없는 동작이에요."

    def convert_junkin(self, pid):
        return self._convert_junkin(pid)

    def _convert_junkin(self, pid):
        if self.junkin_pi[pid]:
            return False, "이미 쌍피로 바꿨어요."
        has = any(CARD_BY_ID[c]["junkin"] for c in self.captured[pid])
        if not has:
            return False, "가진 국진(9월 열끗) 패가 없어요."
        self.junkin_pi[pid] = True
        self._log(f"{self.names[pid]} 국진을 쌍피로 바꿈")
        return True, None

    def _play_card(self, pid, data):
        card_id = data.get("card_id")
        hand = self.hands[pid]
        if not isinstance(card_id, str) or card_id not in hand:
            return False, "손에 없는 패예요."
        m = self._month(card_id)
        floor_m = [c for c in self.floor if self._month(c) == m]
        shake = bool(data.get("shake", False))
        if shake:
            if sum(1 for c in hand if self._month(c) == m) < 3:
                return False, "흔들기는 같은 달 패 3장이 있어야 해요."
            if floor_m:
                return False, "바닥에 같은 달 패가 있으면 흔들 수 없어요. 폭탄을 써 보세요."
        target_id = data.get("target_id")
        if len(floor_m) == 2 and target_id not in floor_m:
            return False, "바닥의 같은 달 패 두 장 중 어느 것을 가져올지 골라 주세요."
        self._resolve_play(pid, card_id, target_id, shake=shake)
        return True, None

    def _resolve_play(self, pid, card_id, target_id, shake=False):
        hand = self.hands[pid]
        m = self._month(card_id)
        hand.remove(card_id)
        events = []
        gained = []
        steal = 0

        floor_m = [c for c in self.floor if self._month(c) == m]
        matched_kind = "none"
        target = None
        if len(floor_m) == 0:
            self.floor.append(card_id)
        elif len(floor_m) >= 3:
            for c in floor_m:
                self.floor.remove(c)
            gained.extend([card_id] + floor_m)
            creator = self.ppuk_owner.pop(m, None)
            steal += 2 if creator == pid else 1
            events.append({"type": "ppuk_take", "cards": [card_id] + floor_m, "by": pid,
                           "self": creator == pid, "month": m})
            matched_kind = "took_ppuk"
        else:
            target = floor_m[0] if len(floor_m) == 1 else (target_id if target_id in floor_m else floor_m[0])
            self.floor.remove(target)
            gained.extend([card_id, target])
            matched_kind = "matched1" if len(floor_m) == 1 else "matched2"

        # ---- 더미 한 장 뒤집기
        flipped = None
        if self.deck:
            flipped = self.deck.pop()
            fm = self._month(flipped)
            if matched_kind == "matched1" and fm == m:
                # 뻑: 방금 먹은 두 장 + 뒤집은 한 장을 바닥에 쌓는다
                gained = [c for c in gained if c not in (card_id, target)]
                self.floor.extend([card_id, target, flipped])
                self.ppuk_owner[m] = pid
                events.append({"type": "ppuk", "cards": [card_id, target, flipped], "by": pid, "month": m})
                matched_kind = "ppuk"
            elif matched_kind == "matched2" and fm == m:
                # 따닥: 바닥에 남은 같은 달 패까지 네 장 모두 가져온다
                other = floor_m[0] if floor_m[1] == target else floor_m[1]
                if other in self.floor:
                    self.floor.remove(other)
                gained.append(other)
                gained.append(flipped)
                steal += 1
                events.append({"type": "ttadak", "cards": list(gained), "by": pid, "month": m})
            elif matched_kind == "none" and fm == m:
                self.floor.remove(card_id)
                gained.extend([card_id, flipped])
                steal += 1
                events.append({"type": "jjok", "cards": [card_id, flipped], "by": pid, "month": m})
            else:
                flo = [c for c in self.floor if self._month(c) == fm]
                if not flo:
                    self.floor.append(flipped)
                elif len(flo) >= 3:
                    for c in flo:
                        self.floor.remove(c)
                    gained.extend([flipped] + flo)
                    creator = self.ppuk_owner.pop(fm, None)
                    steal += 2 if creator == pid else 1
                    events.append({"type": "ppuk_take", "cards": [flipped] + flo, "by": pid,
                                   "self": creator == pid, "month": fm})
                else:
                    t = flo[0] if len(flo) == 1 else max(flo, key=self._take_key)
                    self.floor.remove(t)
                    gained.extend([flipped, t])

        self.captured[pid].extend(gained)

        last_turn = self._is_last_turn()

        # 쓸: 차례가 끝났을 때 바닥이 비면
        if not self.floor and not last_turn:
            steal += 1
            events.append({"type": "sweep", "by": pid})

        stolen = []
        if steal > 0 and not last_turn:
            stolen = self._steal_pi(pid, steal)
            if stolen:
                events.append({"type": "steal", "by": pid, "cards": stolen, "count": len(stolen)})

        if shake:
            self.shake_count[pid] += 1
            events.append({"type": "shake", "by": pid, "month": m})
            self._log(f"{self.names[pid]} 흔들기! ({m}월) — 이기면 ×2")

        self.last_event = {"events": events, "by": pid, "seq": self._next_seq(),
                           "card_id": card_id, "flipped": flipped}
        self._log_turn(pid, card_id, flipped, events)
        self._after_turn(pid)

    def _bomb(self, pid, data):
        try:
            month = int(data.get("month"))
        except (TypeError, ValueError):
            return False, "폭탄을 쓸 달을 골라 주세요."
        hand = self.hands[pid]
        mine = sorted([c for c in hand if self._month(c) == month], key=sort_key)[:3]
        floor_m = [c for c in self.floor if self._month(c) == month]
        if len(mine) < 3:
            return False, "폭탄은 같은 달 패 3장이 있어야 해요."
        if len(floor_m) != 1:
            return False, "바닥에 같은 달 패가 1장 있을 때만 폭탄을 쓸 수 있어요."

        for c in mine:
            hand.remove(c)
        self.floor.remove(floor_m[0])
        gained = mine + floor_m
        self.captured[pid].extend(gained)
        self.shake_count[pid] += 1
        self.free_flips[pid] += 2
        steal = 1
        events = [{"type": "bomb", "cards": gained, "by": pid, "month": month}]
        stolen = []

        flipped = None
        if self.deck:
            flipped = self.deck.pop()
            fm = self._month(flipped)
            flo = [c for c in self.floor if self._month(c) == fm]
            if not flo:
                self.floor.append(flipped)
            elif len(flo) >= 3:
                for c in flo:
                    self.floor.remove(c)
                self.captured[pid].extend([flipped] + flo)
                creator = self.ppuk_owner.pop(fm, None)
                steal += 2 if creator == pid else 1
                events.append({"type": "ppuk_take", "cards": [flipped] + flo, "by": pid,
                               "self": creator == pid, "month": fm})
            else:
                t = flo[0] if len(flo) == 1 else max(flo, key=self._take_key)
                self.floor.remove(t)
                self.captured[pid].extend([flipped, t])

        last_turn = self._is_last_turn()
        if not self.floor and not last_turn:
            steal += 1
            events.append({"type": "sweep", "by": pid})
        if steal > 0 and not last_turn:
            stolen = self._steal_pi(pid, steal)
            if stolen:
                events.append({"type": "steal", "by": pid, "cards": stolen, "count": len(stolen)})

        self.last_event = {"events": events, "by": pid, "seq": self._next_seq(), "card_id": None,
                           "flipped": flipped, "bomb_month": month}
        self._log(f"{self.names[pid]} {month}월 폭탄! ({len(gained)}장 획득"
                  + (f", 피 {len(stolen)}장 뺏기" if stolen else "") + ") — 이기면 ×2")
        self._after_turn(pid)
        return True, None

    def _flip_only(self, pid):
        if self.free_flips[pid] <= 0:
            return False, "빈 패(폭탄 뒤 패스)가 없어요."
        if not self.deck:
            return False, "뒤집을 패가 없어요."
        self.free_flips[pid] -= 1
        d = self.deck.pop()
        dm = self._month(d)
        events = []
        gain = []
        steal = 0
        flo = [c for c in self.floor if self._month(c) == dm]
        if not flo:
            self.floor.append(d)
        elif len(flo) >= 3:
            for c in flo:
                self.floor.remove(c)
            gain = [d] + flo
            creator = self.ppuk_owner.pop(dm, None)
            steal += 2 if creator == pid else 1
            events.append({"type": "ppuk_take", "cards": gain, "by": pid, "self": creator == pid, "month": dm})
        else:
            t = flo[0] if len(flo) == 1 else max(flo, key=self._take_key)
            self.floor.remove(t)
            gain = [d, t]
        self.captured[pid].extend(gain)
        last_turn = self._is_last_turn()
        if not self.floor and not last_turn:
            steal += 1
            events.append({"type": "sweep", "by": pid})
        stolen = []
        if steal and not last_turn:
            stolen = self._steal_pi(pid, steal)
            if stolen:
                events.append({"type": "steal", "by": pid, "cards": stolen, "count": len(stolen)})
        self.last_event = {"events": events, "by": pid, "seq": self._next_seq(), "card_id": None,
                           "flipped": d}
        self._log(f"{self.names[pid]} 빈 패로 {dm}월 뒤집기" + (f" ({len(gain)}장 획득)"
                                                            if gain else ""))
        self._after_turn(pid)
        return True, None

    def _log_turn(self, pid, card_id, flipped, events):
        parts = [f"{self.names[pid]}: {CARD_BY_ID[card_id]['label']}"]
        if flipped:
            parts.append(f"뒤집기 {CARD_BY_ID[flipped]['label']}")
        names = {"ppuk": "뻑!", "ttadak": "따닥!", "jjok": "쪽!", "sweep": "쓸!",
                 "ppuk_take": "뻑 먹기!", "steal": "피 뺏기"}
        tags = []
        for e in events:
            t = e["type"]
            if t == "ppuk_take":
                tags.append("자뻑!" if e.get("self") else "뻑 먹기!")
            elif t in names:
                if t == "steal" and any(x["type"] in ("ppuk", "ttadak", "jjok", "sweep", "ppuk_take") for x in events):
                    pass  # 다른 태그에 포함해 보여준다
                elif t == "steal":
                    tags.append(f"피 {e.get('count', len(e.get('cards', [])))}장 뺏기")
                else:
                    tags.append(names[t])
        self._log(" → ".join(parts) + (" — " + " ".join(dict.fromkeys(tags)) if tags else ""))

    def _after_turn(self, pid):
        round_over = self._is_last_turn()
        bd = self._score(pid)
        if round_over:
            if bd["total"] >= self.GO_THRESHOLD and bd["total"] > self.last_go_base[pid]:
                self._finish_round(winner=pid, reason="auto_stop")
            else:
                self._finish_round(winner=None, reason="draw")
            return
        if bd["total"] >= self.GO_THRESHOLD and bd["total"] > self.last_go_base[pid]:
            self.phase = "await_decision"
            self._log(f"{self.names[pid]} {bd['total']}점 — 고 또는 스톱!")
            return
        self.phase = "play"
        self.turn = (self.turn + 1) % self.PLAYER_COUNT
        self._log(f"{self.names[self._cur()]} 차례")

    def _go(self, pid):
        bd = self._score(pid)
        self.go_count[pid] += 1
        self.last_go_base[pid] = bd["total"]
        self.phase = "play"
        self.turn = (self.turn + 1) % self.PLAYER_COUNT
        self._log(f"{self.names[pid]} 고! ({self.go_count[pid]}고 · 현재 {bd['total']}점)")
        return True, None

    def _stop(self, pid):
        self._finish_round(winner=pid, reason="stop")
        return True, None

    # ------------------------------------------------------------------ results
    def _compute_result(self, winner):
        bd = self._score(winner)
        base = bd["total"]
        g = self.go_count[winner]
        if g <= 0:
            go_bonus, go_mult = 0, 1
        elif g == 1:
            go_bonus, go_mult = 1, 1
        elif g == 2:
            go_bonus, go_mult = 2, 1
        else:
            go_bonus, go_mult = g, 2 ** (g - 2)

        # 공통 배수: 승자에게만 붙는 배수
        mults = []
        if go_mult > 1:
            mults.append({"label": f"{g}고 ×{go_mult}", "factor": go_mult})
        if self.shake_count[winner] > 0:
            f = 2 ** self.shake_count[winner]
            mults.append({"label": f"흔들기·폭탄 {self.shake_count[winner]}번 ×{f}", "factor": f})
        if bd["meong"]:
            mults.append({"label": "멍따(열끗 7장 이상) ×2", "factor": 2})
        if self.round_mult > 1:
            mults.append({"label": f"앞 판 나가리 ×{self.round_mult}", "factor": self.round_mult})
        mult = 1
        for x in mults:
            mult *= x["factor"]

        subtotal = base + go_bonus
        losers = []
        for loser in self._opps(winner):
            lbd = self._score(loser)
            lmults = []
            if bd["pi"] > 0 and 1 <= lbd["pi_count"] <= 5:
                lmults.append({"label": f"피박(피 {lbd['pi_count']}장) ×2", "factor": 2})
            if bd["gwang"] > 0 and lbd["gwang_count"] == 0:
                lmults.append({"label": "광박(광 0장) ×2", "factor": 2})
            if self.go_count[loser] > 0:
                lmults.append({"label": f"고박({self.go_count[loser]}고) ×2", "factor": 2})
            lmult = 1
            for x in lmults:
                lmult *= x["factor"]
            pay = subtotal * mult * lmult
            losers.append({
                "id": loser,
                "name": self.names[loser],
                "is_you": False,      # serialize_for 에서 보는 사람 기준으로 채운다
                "breakdown": lbd,
                "go_count": self.go_count[loser],
                "multipliers": lmults,
                "multiplier": lmult,
                "pay": pay,
                "total": pay,
            })

        return {
            "winner": winner,
            "winner_name": self.names[winner],
            "reason": "stop",
            "breakdown": bd,
            "go_count": g,
            "go_bonus": go_bonus,
            "subtotal": subtotal,
            "multipliers": mults,
            "multiplier": mult,
            "losers": losers,
            "total": sum(l["pay"] for l in losers),
        }

    def _finish_round(self, winner, reason):
        self.phase = "finished"
        self.winner = winner
        if winner:
            res = self._compute_result(winner)
            res["reason"] = reason
            self.result = res
            self.draw_streak = 0
            self.pending_draw_mult = 1
            self.starter_seat = self._seat(winner)
            loser_txt = " · ".join(f"{l['name']} {l['pay']}점" for l in res["losers"])
            self._log(f"🏆 {self.names[winner]} 스톱! 합계 {res['total']}점 "
                      f"(기본 {res['breakdown']['total']}"
                      + (f" + 고 {res['go_bonus']}" if res["go_bonus"] else "")
                      + (f") × {res['multiplier']}" if res["multiplier"] > 1 else ")")
                      + f" · {loser_txt}")
        else:
            self.result = {
                "winner": None, "winner_name": None, "reason": "draw", "total": 0,
                "multiplier": 1, "multipliers": [], "losers": [],
                "breakdown": self._score(self.seats[0]),
                "breakdowns": {p: self._score(p) for p in self.seats},
                "breakdowns_view": [
                    {"name": self.names[p], "breakdown": self._score(p), "is_you": False}
                    for p in self.seats
                ],
            }
            self.draw_streak += 1
            self.pending_draw_mult = 2  # 다음 판은 ×2
            self._log("나가리 — 아무도 스톱하지 못했어요. 다음 판은 ×2!")
        self.history.append({
            "round": self.round_no,
            "winner": winner,
            "winner_name": self.names[winner] if winner else None,
            "total": self.result["total"],
            "reason": reason,
        })

    def next_round(self, pid):
        if self.phase != "finished":
            return False, "판이 아직 끝나지 않았어요."
        self._new_round(self.starter_seat)
        return True, None

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        seat = self._seat(pid)
        is_player = seat >= 0
        cur = self._cur()

        seats_view = []
        for p in self.seats:
            bd = self._score(p)
            seats_view.append({
                "id": p,
                "name": self.names[p],
                "is_you": p == pid,
                "is_turn": self.phase != "finished" and p == cur,
                "hand_count": len(self.hands[p]),
                "captured": [CARD_BY_ID[c] for c in sorted(self.captured[p], key=sort_key)],
                "captured_count": len(self.captured[p]),
                "score": bd,
                "go_count": self.go_count[p],
                "shake_count": self.shake_count[p],
                "junkin_pi": self.junkin_pi[p],
                "free_flips": self.free_flips[p],
                "is_winner": (self.phase == "finished" and self.winner == p),
            })

        # 본인 손패만 내려준다. 상대 손패/더미 순서는 절대 포함하지 않는다.
        you_hand = []
        if is_player:
            you_hand = [CARD_BY_ID[c] for c in sorted(self.hands[pid], key=sort_key)]

        floor_view = [CARD_BY_ID[c] for c in sorted(self.floor, key=sort_key)]

        can_shake, can_bomb = [], []
        if is_player and self.phase == "play" and pid == cur:
            hand = self.hands[pid]
            cnt = Counter(self._month(c) for c in hand)
            floor_cnt = Counter(self._month(c) for c in self.floor)
            for mth, n in cnt.items():
                if n >= 3 and floor_cnt.get(mth, 0) == 0:
                    can_shake.append(mth)
                if n >= 3 and floor_cnt.get(mth, 0) == 1:
                    can_bomb.append(mth)
            can_shake.sort()
            can_bomb.sort()

        junkin_convertible = bool(
            is_player and not self.junkin_pi[pid]
            and any(CARD_BY_ID[c]["junkin"] for c in self.captured[pid])
            and self.phase == "play" and pid == cur
        )

        decision = None
        if self.phase == "await_decision":
            bd = self._score(cur)
            decision = {"by": cur, "name": self.names[cur], "is_you": cur == pid,
                        "base": bd["total"], "go_count": self.go_count[cur]}

        result = None
        if self.result:
            result = dict(self.result)
            result["is_you_winner"] = bool(self.winner and self.winner == pid)
            if self.winner is None:
                # 나가리: 세 사람의 점수판을 함께 보여준다
                result["breakdowns_view"] = [
                    {"name": self.names[p], "breakdown": self._score(p), "is_you": p == pid}
                    for p in self.seats
                ]
            else:
                result["losers"] = [dict(l, is_you=(l["id"] == pid))
                                    for l in self.result.get("losers", [])]

        return {
            "game": "gostop",
            "phase": self.phase,
            "finished": self.phase == "finished",
            "round": self.round_no,
            "round_mult": self.round_mult,
            "turn": {"pid": cur, "name": self.names[cur], "is_you": cur == pid},
            "seats": seats_view,
            "your_hand": you_hand,
            "floor": floor_view,
            "deck_count": len(self.deck),
            "decision": decision,
            "can_shake": can_shake,
            "can_bomb": can_bomb,
            "junkin_convertible": junkin_convertible,
            "free_flips": self.free_flips.get(pid, 0) if is_player else 0,
            "result": result,
            "history": self.history[-10:],
            "last_event": self.last_event,
            "log": self.log[-30:],
            "seq": self.seq,
            "threshold": self.GO_THRESHOLD,
        }
