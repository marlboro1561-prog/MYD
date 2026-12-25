"""윷놀이 게임 엔진 (서버 권위) — 29칸 정통 판, 지름길, 잡기, 업기, 빽도, 윷·모 추가 던지기.

판 번호 (0~28)
--------------
  바깥 둘레 20칸:
      0(출발·골, 왼쪽 아래) → 1 → 2 → 3 → 4 → 5(모서리 '모', 오른쪽 아래)
      → 6 → 7 → 8 → 9 → 10(모서리 '뒷모', 오른쪽 위)
      → 11 → 12 → 13 → 14 → 15(모서리 '찌모', 왼쪽 위)
      → 16 → 17 → 18 → 19 → 골인(HOME)
  지름길 A (5 → 중앙 → 15): 5 → 20 → 21 → 22(중앙 방) → 23 → 24 → 15
  지름길 B (10 → 중앙 → 골인): 10 → 25 → 26 → 22(중앙 방) → 27 → 28 → 골인

규칙 요약
---------
* 모서리 5·10·중앙 22 에 **딱 멈춘** 말은 다음 이동 때 지름길로 들어간다.
  이동 중에 지나치기만 하면 바깥길/원래 길 그대로 간다.
* 중앙 22 에 멈추면 다음 이동은 27 → 28 → 골인 쪽으로 꺾는다.
  5 에서 온 말이 21→22 를 지나치면 23→24→15 로, 10 에서 온 말이 지나치면 27→28→골인으로 이어진다.
* 15(찌모)는 지름길 A 가 합류하는 곳이며, 15 에서 나가는 길은 16→17→18→19→골인 뿐이다.
* 윷(4)·모(5) 는 한 번 더 던진다. 던진 결과는 pending 큐에 쌓이고, 어느 결과로 어느 말을
  옮길지는 플레이어가 고른다.
* 잡기: 도착한 칸에 상대 말이 있으면 모두 대기(판 밖)로 보내고 한 번 더 던진다.
* 업기: 같은 칸에 내 말이 여럿이면 무리로 묶여 함께 움직인다(자동 업기).
* 빽도: 표시된 윷가락 하나만 평평한 면이 위로 나오면 1칸 뒤로 간다.
  - 지나온 길(came_from)을 따라 한 칸 물러난다. 중앙 22 에서는 들어온 대각선 쪽으로 되돌아간다.
  - 첫 칸(1)에 있던 말이 빽도를 쓰면 판 밖(대기)으로 돌아간다.
  - 판 위에 내 말이 하나도 없으면 빽도는 도처럼 대기 중인 말 하나를 첫 칸에 올린다.
* 완주는 마지막 칸을 지나가면 된다(정확히 맞출 필요 없음). 말을 모두 먼저 완주시킨 편이 이긴다.
* 팀전(2~4명, 청팀/홍팀)에서는 팀의 말을 팀원 아무나 자기 팀 차례에 옮긴다.
"""
from __future__ import annotations

import random

HOME = "home"
OUT = "out"

# 0..19 바깥 둘레, 20..28 지름길. 값은 "이 칸에 멈춰 있을 때 한 칸 가면 가는 곳".
STOP_NEXT = {
    0: 1, 1: 2, 2: 3, 3: 4, 4: 5,
    5: 20, 6: 7, 7: 8, 8: 9, 9: 10,
    10: 25, 11: 12, 12: 13, 13: 14, 14: 15,
    15: 16, 16: 17, 17: 18, 18: 19, 19: HOME,
    20: 21, 21: 22, 22: 27, 23: 24, 24: 15,
    25: 26, 26: 22, 27: 28, 28: HOME,
}

# 이동 중에 그 칸을 "지나갈 때"는 멈춰 있을 때와 다른 길로 가는 경우.
# key = (지금 칸, 바로 전에 있던 칸) -> 다음 칸
PASS_NEXT = {
    (5, 4): 6,      # 5 를 지나치면 지름길이 아니라 바깥 6 으로
    (10, 9): 11,    # 10 을 지나치면 바깥 11 로
    (22, 21): 23,   # 5 에서 온 말이 중앙을 지나치면 15 쪽으로
    # (22, 26) -> 27 은 STOP_NEXT[22] 와 같으므로 따로 두지 않는다.
}

STEPS = {"do": 1, "gae": 2, "geol": 3, "yut": 4, "mo": 5}
EXTRA_THROW = {"yut", "mo"}
RESULT_LABEL = {"do": "도", "gae": "개", "geol": "걸", "yut": "윷", "mo": "모", "backdo": "빽도"}
RESULT_ORDER = ["do", "gae", "geol", "yut", "mo", "backdo"]

OWNER_COLORS = ["#2E8B74", "#E05A47", "#D99B26", "#3B6FB6"]
TEAM_COLORS = {"teamA": "#2E8B74", "teamB": "#E05A47"}
TEAM_NAMES = {"teamA": "청팀", "teamB": "홍팀"}

MAX_PENDING = 8  # 안전장치: 한 차례에 쌓이는 던지기 결과 상한


def sticks_for(result: str):
    """결과에 맞는 윷가락 4개(True = 평평한 면 위)를 만든다. 표시된 가락은 0번."""
    if result == "mo":
        return [False, False, False, False]
    if result == "yut":
        return [True, True, True, True]
    if result == "geol":
        return [True, True, True, False]
    if result == "gae":
        return [True, True, False, False]
    if result == "backdo":
        return [True, False, False, False]
    return [False, True, False, False]  # do


def roll_sticks(rng):
    """윷가락 4개를 던진 결과와 가락 상태를 돌려준다."""
    sticks = [rng.random() < 0.5 for _ in range(4)]  # True = 평평한 면(배) 위
    flat = sum(sticks)
    if flat == 0:
        res = "mo"
    elif flat == 4:
        res = "yut"
    elif flat == 3:
        res = "geol"
    elif flat == 2:
        res = "gae"
    else:  # flat == 1
        res = "backdo" if sticks[0] else "do"
    return res, sticks


def simulate(node, steps):
    """node(0=출발)에서 steps 칸 앞으로 갈 때 (도착지, 바로 전 칸)을 돌려준다."""
    cur = node
    prev = None
    for i in range(steps):
        if i == 0:
            nxt = STOP_NEXT[cur]
        else:
            nxt = PASS_NEXT.get((cur, prev), STOP_NEXT[cur])
        prev, cur = cur, nxt
        if cur == HOME:
            break
    return cur, prev


class YutGame:
    game_id = "yut"

    def __init__(self, players, options=None, rng=None, forced_results=None):
        options = options or {}
        self.mal_count = max(2, min(4, int(options.get("mal_count", 4) or 4)))
        self.use_backdo = bool(options.get("backdo", True))
        self.team_mode = bool(options.get("team", False)) and len(players) >= 2
        self.capture_bonus = bool(options.get("capture_bonus", True))
        self.rng = rng or random.Random()
        self.forced_results = list(forced_results or [])  # 테스트용: 던지면 이 결과가 나온다

        players = [{"id": p["id"], "name": p["name"]} for p in players]
        self.player_ids = [p["id"] for p in players]
        self.player_names = {p["id"]: p["name"] for p in players}

        if self.team_mode:
            self.owners = ["teamA", "teamB"]
            self.owner_names = dict(TEAM_NAMES)
            self.owner_colors = dict(TEAM_COLORS)
            self.owner_of = {p["id"]: ("teamA" if i % 2 == 0 else "teamB") for i, p in enumerate(players)}
            self.members = {"teamA": [p["id"] for i, p in enumerate(players) if i % 2 == 0],
                            "teamB": [p["id"] for i, p in enumerate(players) if i % 2 == 1]}
        else:
            self.owners = list(self.player_ids)
            self.owner_names = dict(self.player_names)
            self.owner_colors = {pid: OWNER_COLORS[i % len(OWNER_COLORS)] for i, pid in enumerate(self.owners)}
            self.owner_of = {pid: pid for pid in self.player_ids}
            self.members = {pid: [pid] for pid in self.player_ids}

        self.pieces = []
        for oi, o in enumerate(self.owners):
            for i in range(self.mal_count):
                self.pieces.append({"id": f"p{oi}-{i}", "owner": o, "mal": i, "node": None, "came_from": None})

        self.turn = 0
        self.pending: list[str] = []
        self.bonus_throws = 0
        self.throw_used = False
        self.finished = False
        self.winner = None
        self.last_throw = None
        self.seq = 0
        self.log = []
        self._log(f"윷놀이 시작! {self.owner_names[self.current_owner]}부터 던집니다.")

    # ------------------------------------------------------------------ basics
    @property
    def current_owner(self):
        return self.owners[self.turn]

    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    def _who(self, pid):
        if self.team_mode:
            return f"{self.player_names.get(pid, '?')}({self.owner_names[self.owner_of[pid]]})"
        return self.player_names.get(pid, "?")

    def is_turn_player(self, pid):
        return (not self.finished) and self.owner_of.get(pid) == self.current_owner

    def can_throw(self, pid=None):
        if self.finished:
            return False
        if pid is not None and not self.is_turn_player(pid):
            return False
        if len(self.pending) >= MAX_PENDING:
            return False
        return self.bonus_throws > 0 or not self.throw_used

    # ------------------------------------------------------------------ helpers
    def _group_of(self, owner, piece_id):
        """piece_id 가 속한 무리(같은 칸에 있는 같은 편 말 전부)를 돌려준다."""
        target = None
        for p in self.pieces:
            if p["id"] == piece_id and p["owner"] == owner:
                target = p
                break
        if target is None or target["node"] == HOME:
            return None
        if target["node"] is None:
            return [target]
        return [p for p in self.pieces if p["owner"] == owner and p["node"] == target["node"]]

    def _dest_for(self, node, came_from, result):
        if result == "backdo":
            if node is None:
                return 1  # 판이 비었을 때 빽도 → 도처럼 첫 칸에 올린다
            if node == 1:
                return OUT  # 첫 칸에서 한 칸 뒤 → 판 밖(대기)
            if came_from is None:
                return node
            return came_from
        steps = STEPS.get(result)
        if steps is None:
            return None
        start = 0 if node is None else node
        dest, _prev = simulate(start, steps)
        return dest

    def _option_for(self, owner, group, result):
        node = group[0]["node"]
        dest = self._dest_for(node, group[0]["came_from"], result)
        if dest is None:
            return None
        opt = {
            "piece_id": group[0]["id"],
            "piece_ids": [p["id"] for p in group],
            "count": len(group),
            "from": node,
            "to": dest,
            "captures": [],
            "stacks": [],
            "finish": 0,
        }
        if isinstance(dest, int):
            opt["captures"] = [p["id"] for p in self.pieces if p["owner"] != owner and p["node"] == dest]
            opt["stacks"] = [p["id"] for p in self.pieces
                             if p["owner"] == owner and p["node"] == dest and p not in group]
        elif dest == HOME:
            opt["finish"] = len(group)
        return opt

    def _legal_moves_for(self, result):
        owner = self.current_owner
        pieces = [p for p in self.pieces if p["owner"] == owner]
        nodes = sorted({p["node"] for p in pieces if isinstance(p["node"], int)})
        waiting = [p for p in pieces if p["node"] is None]
        options = []
        for n in nodes:
            group = [p for p in pieces if p["node"] == n]
            opt = self._option_for(owner, group, result)
            if opt:
                options.append(opt)
        if result == "backdo":
            # 빽도는 판 위에 내 말이 없을 때만 대기 말을 올릴 수 있다
            if not nodes and waiting:
                opt = self._option_for(owner, [waiting[0]], result)
                if opt:
                    options.append(opt)
        elif waiting:
            opt = self._option_for(owner, [waiting[0]], result)
            if opt:
                options.append(opt)
        return options

    def _auto_discard(self):
        """어떤 말로도 쓸 수 없는 결과는 버린다."""
        changed = True
        while changed and self.pending and not self.finished:
            changed = False
            for i, res in enumerate(self.pending):
                if not self._legal_moves_for(res):
                    self.pending.pop(i)
                    self._log(f"쓸 수 없는 {RESULT_LABEL[res]}는 버립니다.")
                    changed = True
                    break

    def _end_turn(self):
        self.turn = (self.turn + 1) % len(self.owners)
        self.throw_used = False
        self.pending = []
        self.bonus_throws = 0

    # ------------------------------------------------------------------ actions
    def throw(self, pid):
        if self.finished:
            return False, "게임이 끝났어요."
        if not self.is_turn_player(pid):
            return False, "내 차례가 아니에요."
        if not self.can_throw(pid):
            return False, "지금은 더 던질 수 없어요. 결과를 써 주세요."

        if self.throw_used:
            self.bonus_throws -= 1
        self.throw_used = True

        if self.forced_results:
            res = self.forced_results.pop(0)
            sticks = sticks_for(res)
        else:
            res, sticks = roll_sticks(self.rng)
        if res == "backdo" and not self.use_backdo:
            res = "do"
            sticks = sticks_for("do")

        self.pending.append(res)
        if res in EXTRA_THROW and len(self.pending) < MAX_PENDING:
            self.bonus_throws += 1
        self.last_throw = {"result": res, "label": RESULT_LABEL[res], "sticks": sticks,
                           "by": pid, "owner": self.current_owner, "seq": self._next_seq()}
        extra = " — 한 번 더!" if res in EXTRA_THROW else ""
        self._log(f"{self._who(pid)} {RESULT_LABEL[res]}!{extra}")
        self._auto_discard()
        return True, None

    def move(self, pid, result_index=None, piece_id=None):
        if self.finished:
            return False, "게임이 끝났어요."
        if not self.is_turn_player(pid):
            return False, "내 차례가 아니에요."
        if not self.pending:
            return False, "먼저 윷을 던져 주세요."
        try:
            idx = int(result_index)
        except (TypeError, ValueError):
            return False, "쓸 결과를 골라 주세요."
        if idx < 0 or idx >= len(self.pending):
            return False, "그 결과는 없어요."
        result = self.pending[idx]
        owner = self.current_owner
        group = self._group_of(owner, piece_id)
        if not group:
            return False, "옮길 수 없는 말이에요."
        src = group[0]["node"]
        if result == "backdo" and src is None:
            if any(isinstance(p["node"], int) for p in self.pieces if p["owner"] == owner):
                return False, "빽도는 판 위의 말을 한 칸 뒤로 옮겨요."
        opt = self._option_for(owner, group, result)
        if not opt:
            return False, "그 말은 옮길 수 없어요."
        dest = opt["to"]

        self.pending.pop(idx)
        label = RESULT_LABEL[result]
        name = self._who(pid)
        total = len(group)

        if dest == HOME:
            for p in group:
                p["node"] = HOME
                p["came_from"] = None
            self._log(f"{name} {label} — 말 {total}마리 완주!")
        elif dest == OUT:
            for p in group:
                p["node"] = None
                p["came_from"] = None
            self._log(f"{name} {label} — 말이 빽도로 출발 대기로 돌아갔어요.")
        else:
            captured = [p for p in self.pieces if p["owner"] != owner and p["node"] == dest]
            stacked = [p for p in self.pieces if p["owner"] == owner and p["node"] == dest]
            if result == "backdo":
                came_from_new = src if src is not None else 0
            else:
                _d, came_from_new = simulate(0 if src is None else src, STEPS[result])
            for p in group:
                p["node"] = dest
                p["came_from"] = came_from_new
            for p in stacked:
                p["came_from"] = came_from_new

            bits = [f"{name} {label}"]
            if src is None:
                bits.append(f"새 말 출발 → {dest}번 칸")
            else:
                bits.append(f"{src} → {dest}번 칸")
            if stacked:
                bits.append(f"업기! 말 {total + len(stacked)}마리가 함께")
            if captured:
                for p in captured:
                    p["node"] = None
                    p["came_from"] = None
                if self.capture_bonus:
                    self.bonus_throws += 1
                bits.append(f"상대 말 {len(captured)}마리 잡기!")
            self._log(" · ".join(bits))

        # 승리 확인
        own = [p for p in self.pieces if p["owner"] == owner]
        if own and all(p["node"] == HOME for p in own):
            self.finished = True
            self.winner = owner
            self.pending = []
            self.bonus_throws = 0
            self._log(f"🎉 {self.owner_names[owner]} 승리!")
            return True, None

        self._auto_discard()
        if self.pending:
            pass  # 남은 결과를 이어서 쓴다
        elif self.bonus_throws > 0:
            pass  # 던질 기회가 남았다
        else:
            self._end_turn()
        return True, None

    def discard(self, pid, result_index):
        if not self.is_turn_player(pid):
            return False, "내 차례가 아니에요."
        try:
            idx = int(result_index)
        except (TypeError, ValueError):
            return False, "결과를 골라 주세요."
        if idx < 0 or idx >= len(self.pending):
            return False, "그 결과는 없어요."
        res = self.pending.pop(idx)
        self._log(f"{self._who(pid)} {RESULT_LABEL[res]} 버림")
        if not self.pending and self.bonus_throws <= 0:
            self._end_turn()
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action == "throw":
            return self.throw(pid)
        if action == "move":
            return self.move(pid, data.get("result_index"), data.get("piece_id"))
        if action == "discard":
            return self.discard(pid, data.get("result_index"))
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        owner = self.owner_of.get(pid)
        is_turn = (not self.finished) and owner == self.current_owner

        owners_view = []
        for o in self.owners:
            mine = [p for p in self.pieces if p["owner"] == o]
            owners_view.append({
                "id": o,
                "name": self.owner_names[o],
                "color": self.owner_colors[o],
                "is_you": o == owner,
                "is_turn": (not self.finished) and o == self.current_owner,
                "home": sum(1 for p in mine if p["node"] == HOME),
                "waiting": sum(1 for p in mine if p["node"] is None),
                "on_board": sum(1 for p in mine if isinstance(p["node"], int)),
                "total": len(mine),
                "members": [self.player_names[m] for m in self.members.get(o, [])],
                "color_index": self.owners.index(o),
            })

        groups = []
        for o in self.owners:
            by_node = {}
            for p in self.pieces:
                if p["owner"] == o and isinstance(p["node"], int):
                    by_node.setdefault(p["node"], []).append(p["id"])
            for node in sorted(by_node):
                groups.append({
                    "owner": o,
                    "node": node,
                    "piece_ids": by_node[node],
                    "count": len(by_node[node]),
                    "color": self.owner_colors[o],
                })

        legal = []
        if is_turn:
            for i, res in enumerate(self.pending):
                opts = self._legal_moves_for(res)
                legal.append({
                    "result_index": i,
                    "result": res,
                    "label": RESULT_LABEL[res],
                    "steps": STEPS.get(res, -1),
                    "options": opts,
                })

        return {
            "game": "yut",
            "finished": self.finished,
            "winner": self.winner,
            "winner_name": self.owner_names.get(self.winner) if self.winner else None,
            "winner_color": self.owner_colors.get(self.winner) if self.winner else None,
            "turn": {
                "owner": self.current_owner,
                "name": self.owner_names[self.current_owner],
                "color": self.owner_colors[self.current_owner],
                "is_you": is_turn,
            },
            "owners": owners_view,
            "groups": groups,
            "pending": list(self.pending),
            "bonus_throws": self.bonus_throws,
            "can_throw": bool(is_turn and self.can_throw(pid)),
            "legal_moves": legal,
            "last_throw": self.last_throw,
            "mal_count": self.mal_count,
            "options": {
                "backdo": self.use_backdo,
                "team": self.team_mode,
                "capture_bonus": self.capture_bonus,
                "mal_count": self.mal_count,
            },
            "log": self.log[-25:],
            "seq": self.seq,
        }
