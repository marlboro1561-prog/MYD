"""맞고(2인 고스톱) 게임 엔진 (서버 권위).

화투 48장(12달 × 4장)을 서버에서 섞고 배분한다. 상대 손패와 더미 순서는 serialize_for()
결과에 절대 들어가지 않는다(비밀 정보는 각자의 serialize 결과 안에만).

구현한 규칙 (가장 널리 쓰이는 2인 온라인 맞고 기준)
---------------------------------------------------
* 배분: 각자 10장, 바닥 8장, 더미 20장. 바닥에 같은 달 3장 이상이거나 손에 같은 달 4장(총통)이
  나오면 다시 섞어 돌린다.
* 차례: 손패 1장을 내고(같은 달 바닥 패가 있으면 가져옴, 두 장이면 고를 수 있음) 더미 맨 위
  1장을 뒤집어 똑같이 맞춘다.
* 뻑: 낸 패로 바닥 패를 먹으려는데 뒤집은 패까지 같은 달 → 세 장을 바닥에 쌓는다(아무도 못 가짐).
  그 달의 네 번째 패를 내거나 뒤집은 사람이 네 장을 모두 가져가고 상대 피 1장을 뺏는다
  (자기가 싼 뻑을 자기가 먹는 '자뻑'은 2장).
* 따닥: 바닥에 같은 달 2장이 있고 낸 패로 두 장을 먹은 뒤, 뒤집은 패까지 같은 달 → 4장 획득 + 피 1장.
* 쪽: 맞는 패 없이 낸 패와 뒤집은 패가 같은 달 → 두 장 획득 + 피 1장.
* 쓸: 차례가 끝났을 때 바닥이 비면 + 피 1장. (마지막 차례에는 쪽·쓸·따닥·뻑 피 뺏기를 적용하지 않음)
* 흔들기: 같은 달 3장을 들고 바닥에 그 달이 없을 때 공개하고 내면(승리 시) 점수 ×2.
* 폭탄: 같은 달 3장을 들고 바닥에 그 달 1장이 있을 때 3장을 한꺼번에 내어 4장 획득 + 피 1장
  + 점수 ×2 + '빈 패'(손패 없이 더미만 뒤집는 차례) 2번.
* 국진(9월 열끗): 자기 차례에 '쌍피'로 바꿀 수 있다(한 번 바꾸면 되돌리지 않음). 피 뺏기 대상이 아니다.
* 점수: 광(3광 3점·비삼광 2점·4광 4점·5광 15점), 띠(5장부터 1점씩 + 홍단/청단/초단 각 3점),
  열끗(5장부터 1점씩 + 고도리 5점), 피(10장부터 1점씩, 쌍피 2장, 국진 쌍피 2장).
* 고/스톱: 차례가 끝났을 때 기본점수 7점 이상이고 마지막 '고' 때보다 높으면 고 또는 스톱.
  고 1회 +1, 2회 +2, 3고부터 (기본점수 + 고 횟수) × 2^(고-2). 마지막 차례는 7점 이상이면 자동 스톱.
* 정산 배수: 고 배수, 흔들기·폭탄(2배씩), 멍따(열끗 7장 이상 ×2), 피박(승자 피 점수 있음 & 패자 피 1~7장 ×2),
  광박(승자 광 점수 있음 & 패자 광 0장 ×2), 고박(패자가 고를 외쳤음 ×2), 앞 판 나가리 ×2.
* 나가리: 더미와 손패를 다 써도 아무도 스톱하지 못하면 무승부.
"""
from __future__ import annotations

import random
import time
from collections import Counter

# ---------------------------------------------------------------- card catalog
MONTHS = {
    1: {"flower": "송학", "color": "#2E6B4F", "accent": "#C8402F"},
    2: {"flower": "매조", "color": "#C2456A", "accent": "#8A2F4C"},
    3: {"flower": "벚꽃", "color": "#E58AA8", "accent": "#C2456A"},
    4: {"flower": "흑싸리", "color": "#3E5C3A", "accent": "#7A4B9C"},
    5: {"flower": "난초", "color": "#5C8A4A", "accent": "#8E5BB8"},
    6: {"flower": "모란", "color": "#C8402F", "accent": "#E58AA8"},
    7: {"flower": "홍싸리", "color": "#B23A48", "accent": "#5C8A4A"},
    8: {"flower": "공산", "color": "#C99A2E", "accent": "#3B4A6B"},
    9: {"flower": "국진", "color": "#D4A017", "accent": "#8A6B12"},
    10: {"flower": "단풍", "color": "#D2601F", "accent": "#8E3B12"},
    11: {"flower": "오동", "color": "#6B4E9E", "accent": "#3E2E63"},
    12: {"flower": "비", "color": "#4A6B8A", "accent": "#2E3E52"},
}

# (종류, 추가 정보) — 달마다 4장. 순서는 카드 번호(0~3)가 된다.
DECK_SPEC = {
    1: [("gwang", {"name": "송학광"}), ("tti", {"name": "홍단 띠", "dan": "hong"}),
        ("pi", {"name": "송학 피"}), ("pi", {"name": "송학 피"})],
    2: [("yeol", {"name": "매조", "godeuri": True}), ("tti", {"name": "홍단 띠", "dan": "hong"}),
        ("pi", {"name": "매조 피"}), ("pi", {"name": "매조 피"})],
    3: [("gwang", {"name": "벚꽃광"}), ("tti", {"name": "홍단 띠", "dan": "hong"}),
        ("pi", {"name": "벚꽃 피"}), ("pi", {"name": "벚꽃 피"})],
    4: [("yeol", {"name": "흑싸리", "godeuri": True}), ("tti", {"name": "초단 띠", "dan": "cho"}),
        ("pi", {"name": "흑싸리 피"}), ("pi", {"name": "흑싸리 피"})],
    5: [("yeol", {"name": "난초"}), ("tti", {"name": "초단 띠", "dan": "cho"}),
        ("pi", {"name": "난초 피"}), ("pi", {"name": "난초 피"})],
    6: [("yeol", {"name": "모란"}), ("tti", {"name": "청단 띠", "dan": "cheong"}),
        ("pi", {"name": "모란 피"}), ("pi", {"name": "모란 피"})],
    7: [("yeol", {"name": "홍싸리"}), ("tti", {"name": "초단 띠", "dan": "cho"}),
        ("pi", {"name": "홍싸리 피"}), ("pi", {"name": "홍싸리 피"})],
    8: [("gwang", {"name": "공산광"}), ("yeol", {"name": "공산", "godeuri": True}),
        ("pi", {"name": "공산 피"}), ("pi", {"name": "공산 피"})],
    9: [("yeol", {"name": "국진", "junkin": True}), ("tti", {"name": "청단 띠", "dan": "cheong"}),
        ("pi", {"name": "국진 피"}), ("pi", {"name": "국진 피"})],
    10: [("yeol", {"name": "단풍"}), ("tti", {"name": "청단 띠", "dan": "cheong"}),
         ("pi", {"name": "단풍 피"}), ("pi", {"name": "단풍 피"})],
    11: [("gwang", {"name": "오동광"}), ("ssangpi", {"name": "오동 쌍피"}),
         ("pi", {"name": "오동 피"}), ("pi", {"name": "오동 피"})],
    12: [("gwang", {"name": "비광", "rain": True}), ("yeol", {"name": "비 열끗"}),
         ("tti", {"name": "비 띠", "dan": None}), ("ssangpi", {"name": "비 쌍피"})],
}

KIND_LABEL = {"gwang": "광", "yeol": "열끗", "tti": "띠", "pi": "피", "ssangpi": "쌍피"}
KIND_VALUE = {"gwang": 20, "yeol": 5, "tti": 10, "pi": 1, "ssangpi": 2}
TAKE_PRIORITY = {"gwang": 4, "yeol": 3, "tti": 2, "ssangpi": 1, "pi": 0}
KIND_SORT = {"gwang": 0, "yeol": 1, "tti": 2, "ssangpi": 3, "pi": 4}
DAN_LABEL = {"hong": "홍단", "cheong": "청단", "cho": "초단"}
DAN_SETS = {
    "hong": {1, 2, 3},      # 송학·매조·벚꽃
    "cheong": {6, 9, 10},   # 모란·국진·단풍
    "cho": {4, 5, 7},       # 흑싸리·난초·홍싸리 (12월 비 띠는 해당 없음)
}
GODEURI_MONTHS = {2, 4, 8}


def _build_deck():
    cards = []
    for month, specs in DECK_SPEC.items():
        for i, (kind, meta) in enumerate(specs):
            cid = f"{month}-{i}"
            card = {
                "id": cid,
                "month": month,
                "flower": MONTHS[month]["flower"],
                "kind": kind,
                "value": KIND_VALUE[kind],
                "name": meta.get("name", f"{MONTHS[month]['flower']} {KIND_LABEL[kind]}"),
                "dan": meta.get("dan"),
                "godeuri": bool(meta.get("godeuri", False)),
                "junkin": bool(meta.get("junkin", False)),
                "rain": bool(meta.get("rain", False)),
                "label": f"{month}월 {meta.get('name', KIND_LABEL[kind])}",
            }
            cards.append(card)
    return cards


ALL_CARDS = _build_deck()
CARD_BY_ID = {c["id"]: c for c in ALL_CARDS}
ALL_CARD_IDS = [c["id"] for c in ALL_CARDS]


def sort_key(cid):
    c = CARD_BY_ID[cid]
    return (c["month"], KIND_SORT[c["kind"]], cid)


# ------------------------------------------------------------------- scoring
def score_breakdown(cards, junkin_as_pi=False):
    """가져온 패 목록(카드 dict)의 점수를 계산한다. 순수 함수(테스트용)."""
    cards = list(cards)
    gwang = [c for c in cards if c["kind"] == "gwang"]
    tti = [c for c in cards if c["kind"] == "tti"]
    yeol = [c for c in cards if c["kind"] == "yeol"]
    if junkin_as_pi:
        yeol = [c for c in yeol if not c["junkin"]]

    pi_value = sum(c["value"] for c in cards if c["kind"] in ("pi", "ssangpi"))
    if junkin_as_pi and any(c["kind"] == "yeol" and c["junkin"] for c in cards):
        pi_value += 2

    # 광
    g = len(gwang)
    has_rain = any(c.get("rain") for c in gwang)
    if g >= 5:
        gwang_pts, gwang_label = 15, "5광 15점"
    elif g == 4:
        gwang_pts, gwang_label = 4, "4광 4점"
    elif g == 3:
        if has_rain:
            gwang_pts, gwang_label = 2, "비삼광 2점"
        else:
            gwang_pts, gwang_label = 3, "삼광 3점"
    else:
        gwang_pts, gwang_label = 0, ""

    # 띠
    tn = len(tti)
    tti_pts = max(0, tn - 4)
    tti_months = {c["month"] for c in tti}
    dans = [DAN_LABEL[k] for k, need in DAN_SETS.items() if need <= tti_months]
    tti_pts += 3 * len(dans)

    # 열끗
    yn = len(yeol)
    yeol_pts = max(0, yn - 4)
    godeuri = GODEURI_MONTHS <= {c["month"] for c in yeol if c.get("godeuri")}
    if godeuri:
        yeol_pts += 5

    # 피
    pi_pts = max(0, pi_value - 9)

    total = gwang_pts + tti_pts + yeol_pts + pi_pts

    lines = []
    if gwang_pts:
        lines.append(f"{gwang_label}")
    if tti_pts:
        extra = f" ({'·'.join(dans)})" if dans else ""
        lines.append(f"띠 {tn}장{extra} → {tti_pts}점")
    if yeol_pts:
        extra = " (고도리 +5)" if godeuri else ""
        lines.append(f"열끗 {yn}장{extra} → {yeol_pts}점")
    if pi_pts:
        lines.append(f"피 {pi_value}장 → {pi_pts}점")

    return {
        "gwang": gwang_pts, "gwang_count": g, "gwang_label": gwang_label, "gwang_rain": has_rain,
        "tti": tti_pts, "tti_count": tn, "dans": dans,
        "yeol": yeol_pts, "yeol_count": yn, "godeuri": godeuri,
        "pi": pi_pts, "pi_count": pi_value,
        "total": total,
        "meong": yn >= 7,
        "lines": lines,
    }


class MatgoGame:
    game_id = "matgo"
    GO_THRESHOLD = 7

    def __init__(self, players, options=None, rng=None, deck_order=None, host_id=None):
        if len(players) != 2:
            raise ValueError("맞고는 정확히 2명이어야 합니다.")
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

    # ------------------------------------------------------------------ setup
    def _valid_deal(self, ids):
        floor, h1, h2 = ids[20:28], ids[0:10], ids[10:20]
        for group, limit in ((floor, 2), (h1, 3), (h2, 3)):
            cnt = Counter(CARD_BY_ID[c]["month"] for c in group)
            if any(v > limit for v in cnt.values()):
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
        a, b = self.seats
        self.hands = {a: ids[0:10], b: ids[10:20]}
        self.floor = ids[20:28]
        self.deck = list(reversed(ids[28:48]))  # pop() 하면 덱 순서대로 뒤집힌다
        self.captured = {a: [], b: []}
        self.turn = starter_seat
        self.phase = "play"
        self.go_count = {a: 0, b: 0}
        self.last_go_base = {a: 0, b: 0}
        self.shake_count = {a: 0, b: 0}
        self.junkin_pi = {a: False, b: False}
        self.free_flips = {a: 0, b: 0}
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

    def _opp(self, pid):
        return self.seats[1] if self.seats[0] == pid else self.seats[0]

    def _month(self, cid):
        return CARD_BY_ID[cid]["month"]

    def _score(self, pid):
        return score_breakdown([CARD_BY_ID[c] for c in self.captured[pid]], self.junkin_pi[pid])

    @staticmethod
    def _take_key(cid):
        return TAKE_PRIORITY[CARD_BY_ID[cid]["kind"]]

    def _steal_pi(self, pid, times):
        """상대가 먹은 패에서 피를 times 장 뺏는다 (홑피 먼저, 없으면 쌍피. 국진은 대상 아님)."""
        opp = self._opp(pid)
        stolen = []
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
                return False, "지금은 상대가 고/스톱을 고르는 중이에요."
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
        opp = self._opp(pid)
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

        last_turn = (len(self.deck) == 0 and len(self.hands[pid]) == 0 and len(self.hands[opp]) == 0)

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

        opp = self._opp(pid)
        for c in mine:
            hand.remove(c)
        self.floor.remove(floor_m[0])
        gained = mine + floor_m
        self.captured[pid].extend(gained)
        self.shake_count[pid] += 1
        self.free_flips[pid] += 2
        steal = 1
        events = [{"type": "bomb", "cards": gained, "by": pid, "month": month}]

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

        last_turn = (len(self.deck) == 0 and len(self.hands[pid]) == 0 and len(self.hands[opp]) == 0)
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
        opp = self._opp(pid)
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
        last_turn = (len(self.deck) == 0 and len(self.hands[pid]) == 0 and len(self.hands[opp]) == 0)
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
        opp = self._opp(pid)
        round_over = (len(self.deck) == 0 and len(self.hands[pid]) == 0 and len(self.hands[opp]) == 0)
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
        self.turn = 1 - self.turn
        self._log(f"{self.names[self._cur()]} 차례")

    def _go(self, pid):
        bd = self._score(pid)
        self.go_count[pid] += 1
        self.last_go_base[pid] = bd["total"]
        self.phase = "play"
        self.turn = 1 - self.turn
        self._log(f"{self.names[pid]} 고! ({self.go_count[pid]}고 · 현재 {bd['total']}점)")
        return True, None

    def _stop(self, pid):
        self._finish_round(winner=pid, reason="stop")
        return True, None

    # ------------------------------------------------------------------ results
    def _compute_result(self, winner):
        loser = self._opp(winner)
        bd = self._score(winner)
        lbd = self._score(loser)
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

        mults = []
        if go_mult > 1:
            mults.append({"label": f"{g}고 ×{go_mult}", "factor": go_mult})
        if self.shake_count[winner] > 0:
            f = 2 ** self.shake_count[winner]
            mults.append({"label": f"흔들기·폭탄 {self.shake_count[winner]}번 ×{f}", "factor": f})
        if bd["meong"]:
            mults.append({"label": "멍따(열끗 7장 이상) ×2", "factor": 2})
        if bd["pi"] > 0 and 1 <= lbd["pi_count"] <= 7:
            mults.append({"label": f"피박(상대 피 {lbd['pi_count']}장) ×2", "factor": 2})
        if bd["gwang"] > 0 and lbd["gwang_count"] == 0:
            mults.append({"label": "광박(상대 광 0장) ×2", "factor": 2})
        if self.go_count[loser] > 0:
            mults.append({"label": f"고박(상대 {self.go_count[loser]}고) ×2", "factor": 2})
        if self.round_mult > 1:
            mults.append({"label": f"앞 판 나가리 ×{self.round_mult}", "factor": self.round_mult})

        subtotal = base + go_bonus
        mult = 1
        for x in mults:
            mult *= x["factor"]
        total = subtotal * mult
        return {
            "winner": winner,
            "winner_name": self.names[winner],
            "loser": loser,
            "loser_name": self.names[loser],
            "reason": "stop",
            "breakdown": bd,
            "loser_breakdown": lbd,
            "go_count": g,
            "go_bonus": go_bonus,
            "subtotal": subtotal,
            "multipliers": mults,
            "multiplier": mult,
            "total": total,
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
            self._log(f"🏆 {self.names[winner]} 스톱! {res['total']}점 "
                      f"(기본 {res['breakdown']['total']}"
                      + (f" + 고 {res['go_bonus']}" if res["go_bonus"] else "")
                      + (f") × {res['multiplier']}" if res["multiplier"] > 1 else ")"))
        else:
            self.result = {
                "winner": None, "winner_name": None, "loser": None, "loser_name": None,
                "reason": "draw", "total": 0, "multiplier": 1, "multipliers": [],
                "breakdown": self._score(self.seats[0]),
                "breakdowns": {self.seats[0]: self._score(self.seats[0]),
                               self.seats[1]: self._score(self.seats[1])},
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
                # 나가리: 두 사람의 점수판을 함께 보여준다
                result["breakdowns_view"] = [
                    {"name": self.names[p], "breakdown": self._score(p), "is_you": p == pid}
                    for p in self.seats
                ]

        return {
            "game": "matgo",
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
