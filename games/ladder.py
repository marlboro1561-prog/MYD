"""사다리타기(제비뽑기) 게임 엔진.

* 2~10명. 위쪽에 참가자 이름(입장 순), 아래쪽에 결과/벌칙 칸(방장이 자유롭게 편집).
* 서버가 공정한 가로줄(rungs)을 만든다: 한 줄에서 이웃한 가로줄이 붙지 않도록(no adjacent touching),
  한 줄에서 가능한 모든 가로줄 배치 중 균등하게 뽑는다.
* 각 가로줄은 인접한 두 세로줄을 맞바꾸는 스왑이라, 위→아래 대응은 항상 1:1 전단사(bijection).
* 참가자는 자기 차례/버튼으로 자기 경로를 공개(reveal), 방장은 전체 공개(reveal_all) 가능.
  모두 공개하면 finished. 방장은 결과 칸 편집(set_prizes)·다시 섞기(reshuffle) 가능.
"""
from __future__ import annotations

import random

DEFAULT_PRIZES = [
    "면제 🎉", "커피 쏘기 ☕", "설거지 🧽", "용돈 💰",
    "간식 사기 🍬", "꽝 😢", "청소 당번 🧹", "안마 10분 💆",
    "설탕 사기 🍭", "노래 한 곡 🎤",
]
MAX_PRIZE_LEN = 20
MAX_ROWS = 16
MIN_ROWS = 4


def _row_patterns(n):
    """세로줄 n개에서 한 줄에 놓을 수 있는 가로줄 배치(이웃 금지) 전부.

    가로줄 c 는 세로줄 c 와 c+1 을 잇는다 (0 <= c <= n-2).
    """
    patterns = []

    def rec(start, cur):
        if start >= n - 1:
            patterns.append(tuple(cur))
            return
        rec(start + 1, cur)              # 이 자리에 가로줄 없음
        cur.append(start)
        rec(start + 2, cur)              # c 와 c+1 은 이웃하므로 c+2 부터
        cur.pop()

    rec(0, [])
    return patterns


def generate_rungs(n, rows, rng):
    """공정한 사다리 가로줄을 만든다.

    위→아래 대응이 n! 개 순열 위에서 **정확히 균등**하도록 만든다:
      1) 목표 순열 π를 균등하게 뽑는다(토큰 i의 도착 열 = π(i)).
      2) 앞쪽 `rows - n` 줄은 가능한 가로줄 배치 중 균등하게 뽑은 랜덤 매칭.
         (각 줄은 서로 이웃하지 않는 가로줄만 있어 어떤 순열이든 항상 1:1 전단사)
      3) 뒤쪽 n 줄은 홀짝 전치 정렬(odd-even transposition sort) 라우팅:
         토큰의 목표 열 순서대로 인접 비교-교환을 n단계에 걸쳐 하면(각 단계는
         짝수/홀수 가장자리만 써서 서로 이웃하지 않음) 토큰 i가 정확히 π(i) 열에 도착한다.
    결과 순열은 π 그대로이므로 편향이 없다. (rows < n 이면 n줄로 늘려 라우팅)
    """
    total = max(int(rows), n)
    target = list(range(n))
    rng.shuffle(target)                  # target[token] = 도착 열
    pos = list(range(n))                 # pos[열] = 그 열에 있는 토큰
    patterns = _row_patterns(n)
    rungs = []
    extra = total - n
    for _ in range(extra):
        row = list(rng.choice(patterns))
        rungs.append(row)
        for c in row:
            pos[c], pos[c + 1] = pos[c + 1], pos[c]
    for phase in range(n):
        row = []
        j = phase % 2
        while j < n - 1:
            a, b = pos[j], pos[j + 1]
            if target[a] > target[b]:
                pos[j], pos[j + 1] = pos[j + 1], pos[j]
                row.append(j)
            j += 2
        rungs.append(row)
    return rungs


def trace_path(rungs, start_col):
    """start_col 에서 시작해 사다리를 타고 내려가며 (경로 좌표 목록, 도착 열)을 돌려준다.

    경로 좌표는 [col, y] 이고 y 는 0(위) ~ len(rungs)(아래) 단위.
    """
    col = start_col
    pts = [(col, 0.0)]
    for r, row in enumerate(rungs):
        if col in row:
            pts.append((col, r + 0.5))
            col += 1
            pts.append((col, r + 0.5))
        elif col - 1 in row:
            pts.append((col, r + 0.5))
            col -= 1
            pts.append((col, r + 0.5))
    pts.append((col, float(len(rungs))))
    return pts, col


def ladder_mapping(rungs, n):
    """위쪽 열 index → 아래쪽 열 index 대응표(전단사)."""
    return [trace_path(rungs, i)[1] for i in range(n)]


class LadderGame:
    game_id = "ladder"

    def __init__(self, players, options=None, host_id=None, rng=None):
        options = options or {}
        self.host_id = host_id
        self.rng = rng or random.Random()
        src = [{"id": p["id"], "name": p["name"]} for p in players]
        if len(src) < 2:
            raise ValueError("사다리타기는 2명 이상이 필요해요.")
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        self.index_of = {p["id"]: i for i, p in enumerate(src)}
        self.n = len(src)
        try:
            rows = int(options.get("rows", 10) or 10)
        except (TypeError, ValueError):
            rows = 10
        self.rows = max(MIN_ROWS, min(MAX_ROWS, rows))
        self.prizes = self._default_prizes(self.n)
        self.rungs = generate_rungs(self.n, self.rows, self.rng)
        self.paths = [trace_path(self.rungs, i)[0] for i in range(self.n)]
        self.bottoms = ladder_mapping(self.rungs, self.n)
        self.revealed = set()
        self.finished = False
        self.seq = 0
        self.log = []
        self._log("사다리타기 준비 완료! 각자 자기 이름을 눌러 결과를 확인하세요.")

    # ------------------------------------------------------------------ helpers
    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    @staticmethod
    def _default_prizes(n):
        out = []
        for i in range(n):
            out.append(DEFAULT_PRIZES[i % len(DEFAULT_PRIZES)])
        return out

    def _rebuild(self):
        self.paths = [trace_path(self.rungs, i)[0] for i in range(self.n)]
        self.bottoms = ladder_mapping(self.rungs, self.n)

    # ------------------------------------------------------------------ actions
    def set_prizes(self, pid, prizes):
        if pid != self.host_id:
            return False, "결과 칸은 방장만 바꿀 수 있어요."
        if self.revealed or self.finished:
            return False, "이미 누군가 결과를 봤어요. 다시 섞은 뒤에 바꿔 주세요."
        if not isinstance(prizes, (list, tuple)):
            return False, "결과 목록이 올바르지 않아요."
        cleaned = []
        for v in list(prizes)[: self.n]:
            s = " ".join(str(v if v is not None else "").split()).strip()
            if not s:
                s = "결과 %d" % (len(cleaned) + 1)
            cleaned.append(s[:MAX_PRIZE_LEN])
        while len(cleaned) < self.n:
            cleaned.append("결과 %d" % (len(cleaned) + 1))
        self.prizes = cleaned
        self._log("결과 칸을 바꿨어요: " + " / ".join(cleaned))
        return True, None

    def reshuffle(self, pid):
        if pid != self.host_id:
            return False, "다시 섞기는 방장만 할 수 있어요."
        self.rungs = generate_rungs(self.n, self.rows, self.rng)
        self._rebuild()
        self.revealed = set()
        self.finished = False
        self._log("사다리를 다시 섞었어요! 🪜")
        return True, None

    def reveal(self, pid):
        if self.finished:
            return True, None
        if pid not in self.index_of:
            return False, "이 방의 참가자가 아니에요."
        if pid in self.revealed:
            return True, None
        self.revealed.add(pid)
        idx = self.index_of[pid]
        prize = self.prizes[self.bottoms[idx]]
        self._log("🪜 %s → 「%s」" % (self.names[pid], prize))
        if len(self.revealed) >= self.n:
            self.finished = True
            self._log("모두 결과를 확인했어요! 🎉")
        return True, None

    def reveal_all(self, pid):
        if pid != self.host_id:
            return False, "전체 공개는 방장만 할 수 있어요."
        if self.finished:
            return True, None
        for q in self.player_ids:
            if q not in self.revealed:
                self.revealed.add(q)
                idx = self.index_of[q]
                self._log("🪜 %s → 「%s」" % (self.names[q], self.prizes[self.bottoms[idx]]))
        self.finished = True
        self._log("모두의 사다리를 공개했어요! 🎉")
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action in ("set_prizes", "set_prize"):
            return self.set_prizes(pid, data.get("prizes"))
        if action == "reshuffle":
            return self.reshuffle(pid)
        if action == "reveal":
            return self.reveal(pid)
        if action == "reveal_all":
            return self.reveal_all(pid)
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        idx = self.index_of.get(pid)
        show_all = self.finished
        paths = {}
        players_view = []
        for i, p in enumerate(self.players):
            revealed = show_all or p["id"] in self.revealed
            entry = {
                "id": p["id"], "name": p["name"], "top_index": i,
                "is_you": p["id"] == pid, "is_host": p["id"] == self.host_id,
                "revealed": bool(p["id"] in self.revealed or show_all),
                "result_index": self.bottoms[i] if revealed else None,
                "result": self.prizes[self.bottoms[i]] if revealed else None,
            }
            players_view.append(entry)
            if revealed:
                paths[p["id"]] = [[round(c, 2), round(y, 2)] for c, y in self.paths[i]]
        you = players_view[idx] if idx is not None else None
        return {
            "game": "ladder",
            "finished": self.finished,
            "cols": self.n,
            "rows": self.rows,
            "rungs": [list(r) for r in self.rungs],
            "prizes": list(self.prizes),
            "players": players_view,
            "paths": paths,
            "is_host": pid == self.host_id,
            "can_edit": bool(pid == self.host_id and not self.revealed and not self.finished),
            "can_reveal_all": bool(pid == self.host_id and not self.finished),
            "you": {
                "top_index": idx,
                "revealed": bool(you and you["revealed"]),
                "result_index": you["result_index"] if you else None,
                "result": you["result"] if you else None,
            },
            "revealed_count": self.n if show_all else len(self.revealed),
            "bottoms": list(self.bottoms) if show_all else None,
            "options": {"rows": self.rows},
            "log": self.log[-25:],
            "seq": self.seq,
        }
