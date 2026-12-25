"""빙고(5×5, 1~25 숫자) 게임 엔진 (서버 권위, 2~8명 턴제).

* 참가자마다 1~25 숫자를 섞은 5×5 판을 서버가 나눠 준다.
  자기 판은 본인에게만 내려가고, 다른 사람의 판 배열은 끝나기 전까지 숨긴다(줄 수만 공개).
* 자기 차례에 아직 안 불린 숫자 하나를 부르면(call) 모두의 판에서 그 숫자가 자동으로 체크된다.
* 가로 5줄·세로 5줄·대각선 2줄 중 완성된 줄 수를 세어, 목표 줄(기본 3줄, 3/4/5줄 선택)을
  먼저 채운 사람이 승리. 같은 숫자 호출로 여러 명이 동시에 채우면 공동 우승.
"""
from __future__ import annotations

import random

SIZE = 5
MAX_NUM = SIZE * SIZE


def make_card(rng):
    nums = list(range(1, MAX_NUM + 1))
    rng.shuffle(nums)
    return nums


def bingo_lines(card, called):
    """card: 길이 25 숫자 배열, called: set/컬렉션. 완성된 줄 정보를 돌려준다."""
    called = called if isinstance(called, (set, frozenset)) else set(called)
    rows = [all(card[r * SIZE + c] in called for c in range(SIZE)) for r in range(SIZE)]
    cols = [all(card[r * SIZE + c] in called for r in range(SIZE)) for c in range(SIZE)]
    diags = [all(card[i * SIZE + i] in called for i in range(SIZE)),
             all(card[i * SIZE + (SIZE - 1 - i)] in called for i in range(SIZE))]
    cells = set()
    for r in range(SIZE):
        if rows[r]:
            cells.update(r * SIZE + c for c in range(SIZE))
    for c in range(SIZE):
        if cols[c]:
            cells.update(r * SIZE + c for r in range(SIZE))
    if diags[0]:
        cells.update(i * SIZE + i for i in range(SIZE))
    if diags[1]:
        cells.update(i * SIZE + (SIZE - 1 - i) for i in range(SIZE))
    count = sum(1 for v in rows if v) + sum(1 for v in cols if v) + sum(1 for v in diags if v)
    return {"rows": rows, "cols": cols, "diags": diags, "count": count, "cells": sorted(cells)}


class BingoGame:
    game_id = "bingo"

    def __init__(self, players, options=None, host_id=None, rng=None):
        options = options or {}
        self.host_id = host_id
        self.rng = rng or random.Random()
        src = [{"id": p["id"], "name": p["name"]} for p in players]
        if len(src) < 2:
            raise ValueError("빙고는 2명 이상이 필요해요.")
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        try:
            target = int(options.get("lines", 3) or 3)
        except (TypeError, ValueError):
            target = 3
        self.target_lines = max(1, min(5, target))
        self.cards = {p["id"]: make_card(self.rng) for p in src}
        self.called = []
        self.called_set = set()
        self.line_counts = {p["id"]: 0 for p in src}
        self.turn = 0
        self.last_called = None
        self.finished = False
        self.winners = []
        self.winner = None
        self.seq = 0
        self.log = []
        self._log("빙고 시작! %s님이 먼저 숫자를 불러요. 목표: %d줄!" % (
            self.names[self.turn_pid], self.target_lines))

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
            self.log = self.log[-60:]

    def _lines_of(self, pid):
        return bingo_lines(self.cards[pid], self.called_set)

    def remaining(self):
        return [n for n in range(1, MAX_NUM + 1) if n not in self.called_set]

    # ------------------------------------------------------------------ actions
    def call(self, pid, number):
        if self.finished:
            return False, "게임이 끝났어요."
        if pid not in self.cards:
            return False, "이 방의 참가자가 아니에요."
        if pid != self.turn_pid:
            return False, "내 차례가 아니에요."
        try:
            if isinstance(number, bool):
                raise ValueError
            num = int(number)
        except (TypeError, ValueError):
            return False, "부를 숫자가 올바르지 않아요."
        if num < 1 or num > MAX_NUM:
            return False, "1부터 25 사이 숫자만 부를 수 있어요."
        if num in self.called_set:
            return False, "이미 불린 숫자예요!"

        self.called.append(num)
        self.called_set.add(num)
        name = self.names[pid]
        self.last_called = {"n": num, "by": pid, "by_name": name, "seq": self._next_seq()}
        self._log("%s: %d!" % (name, num))

        new_winners = []
        for qid in self.player_ids:
            info = self._lines_of(qid)
            prev = self.line_counts.get(qid, 0)
            self.line_counts[qid] = info["count"]
            if info["count"] > prev:
                if info["count"] >= self.target_lines:
                    new_winners.append(qid)
                else:
                    self._log("🎉 %s %d줄 빙고! (%d/%d줄)" % (
                        self.names[qid], info["count"], info["count"], self.target_lines))

        if new_winners:
            self.finished = True
            self.winners = new_winners
            self.winner = new_winners[0]
            names = ", ".join(self.names[q] for q in new_winners)
            if len(new_winners) > 1:
                self._log("🏆 공동 우승! %s — %d줄 빙고!" % (names, self.target_lines))
            else:
                self._log("🏆 %s 승리! %d줄 빙고 완성!" % (names, self.target_lines))
            return True, None

        self.turn = (self.turn + 1) % len(self.player_ids)
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action in ("call", "call_number"):
            return self.call(pid, data.get("number", data.get("n")))
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        show_all = self.finished
        cur = self.turn_pid
        players_view = []
        for p in self.players:
            qid = p["id"]
            mine = qid == pid
            info = self._lines_of(qid)
            card = self.cards[qid] if (mine or show_all) else None
            entry = {
                "id": qid, "name": p["name"],
                "is_you": mine,
                "is_turn": (not self.finished) and qid == cur,
                "lines": info["count"],
                "marked": sum(1 for n in self.cards[qid] if n in self.called_set),
                "card": card,
            }
            if card is not None:
                entry["detail"] = info
            players_view.append(entry)
        my_card = self.cards.get(pid) if pid in self.cards else None
        my_info = self._lines_of(pid) if my_card is not None else None
        is_turn = (not self.finished) and pid == cur
        return {
            "game": "bingo",
            "finished": self.finished,
            "winners": list(self.winners),
            "winner": self.winner,
            "winner_names": [self.names[q] for q in self.winners],
            "draw": bool(self.finished and len(self.winners) > 1),
            "players": players_view,
            "turn": {"pid": cur, "name": self.names[cur], "is_you": is_turn},
            "your_card": my_card,
            "your_marks": ([n in self.called_set for n in my_card] if my_card else []),
            "your_lines": my_info["count"] if my_info else 0,
            "your_detail": my_info,
            "target_lines": self.target_lines,
            "called": list(self.called),
            "called_history": [{"n": n} for n in self.called],
            "last_called": self.last_called,
            "remaining": self.remaining(),
            "can_call": bool(is_turn),
            "is_host": pid == self.host_id,
            "options": {"lines": self.target_lines},
            "log": self.log[-25:],
            "seq": self.seq,
        }
