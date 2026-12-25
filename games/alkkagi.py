"""알까기 게임 엔진 (서버 권위 2D 물리).

* 2명: 흑돌(플레이어 0) vs 백돌(플레이어 1), 각 5~7개(기본 6개).
* 자기 차례에 자기 돌 하나를 튕겨(vx, vy) 상대 돌을 판 밖으로 밀어내면 KO.
  - 마찰 감쇠(지수)로 굴러가다 멈추고, 돌끼리 탄성 충돌(운동량 전달, 반발계수 0.96).
  - 돌의 중심이 판(0~BOARD) 밖으로 나가면 판 밖으로 떨어져 KO.
* 서버가 고정 시간 간격(1/120초)으로 시뮬레이션하고 30fps 위치 스냅샷(frames)과
  충돌·KO 이벤트(events)를 기록해 모두에게 내려 준다 → 모든 폰이 똑같이 재생.
* 상대 돌이 0개가 되면 승리. 자기 마지막 돌도 같이 나가 양쪽 다 0개면 무승부.
"""
from __future__ import annotations

import math

BOARD = 1000.0          # 판 한 변 (정사각형)
STONE_R = 34.0          # 돌 반지름
DT = 1.0 / 120.0        # 물리 고정 스텝
SNAP_EVERY = 4          # 4스텝마다 스냅샷 → 30fps
FPS = int(round(1.0 / (DT * SNAP_EVERY)))
FRICTION_K = 2.4        # 1/s 속도 감쇠 계수 (v(t) = v0 * e^(-k t))
STOP_SPEED = 8.0        # 이 속도 아래면 정지
MAX_SPEED = 2500.0      # 최대 튕김 속도 (판 한 변을 살짝 넘게 갈 수 있음)
MIN_SPEED = 120.0       # 이보다 약하면 거부
MAX_TIME = 6.0          # 시뮬레이션 최대 시간(초)
RESTITUTION = 0.96      # 반발 계수 (돌 = 유리알)
HIT_MIN = 40.0          # 이보다 약한 충돌은 소리 이벤트 생략


def _snapshot(stones):
    frame = []
    for s in stones:
        if s["alive"]:
            frame.append([int(round(s["x"])), int(round(s["y"]))])
        else:
            frame.append(None)
    return frame


def simulate(stones, flick_id, vx, vy, board=BOARD, radius=STONE_R, max_time=MAX_TIME):
    """돌 목록을 제자리에서 시뮬레이션한다.

    stones: [{"id","owner","x","y","alive",...}, ...] (x,y,alive 가 갱신된다)
    반환: (frames, events, duration)
      frames  — 30fps 스냅샷 목록. 각 프레임은 돌 순서대로 [x, y] 또는 None(이미 KO).
      events  — [{"t","type":"hit","a","b","x","y"}, {"t","type":"ko","id","owner"}]
    """
    by_id = {s["id"]: s for s in stones}
    for s in stones:
        s["vx"] = 0.0
        s["vy"] = 0.0
    flick = by_id[flick_id]
    flick["vx"] = float(vx)
    flick["vy"] = float(vy)

    frames = [_snapshot(stones)]
    events = []
    last_hit = {}
    t = 0.0
    steps = 0
    max_steps = int(max_time / (DT * SNAP_EVERY))
    min_d = radius * 2.0
    while steps < max_steps:
        for _ in range(SNAP_EVERY):
            t += DT
            # 1) 마찰 + 적분
            for s in stones:
                if not s["alive"]:
                    continue
                sp = math.hypot(s["vx"], s["vy"])
                if sp > 0.0:
                    if sp <= STOP_SPEED:
                        s["vx"] = 0.0
                        s["vy"] = 0.0
                    else:
                        f = math.exp(-FRICTION_K * DT)
                        s["vx"] *= f
                        s["vy"] *= f
                s["x"] += s["vx"] * DT
                s["y"] += s["vy"] * DT
            # 2) 판 밖 낙하(KO)
            for s in stones:
                if not s["alive"]:
                    continue
                if s["x"] < 0.0 or s["x"] > board or s["y"] < 0.0 or s["y"] > board:
                    s["alive"] = False
                    s["vx"] = 0.0
                    s["vy"] = 0.0
                    events.append({"t": round(t, 3), "type": "ko", "id": s["id"], "owner": s["owner"]})
            # 3) 원-원 탄성 충돌 (겹침 보정 2회)
            alive = [s for s in stones if s["alive"]]
            for _pass in range(2):
                for i in range(len(alive)):
                    a = alive[i]
                    for j in range(i + 1, len(alive)):
                        b = alive[j]
                        dx = b["x"] - a["x"]
                        dy = b["y"] - a["y"]
                        d2 = dx * dx + dy * dy
                        if d2 >= min_d * min_d:
                            continue
                        d = math.sqrt(d2)
                        if d < 1e-6:
                            nx, ny = 1.0, 0.0
                        else:
                            nx, ny = dx / d, dy / d
                        overlap = min_d - d
                        a["x"] -= nx * overlap * 0.5
                        a["y"] -= ny * overlap * 0.5
                        b["x"] += nx * overlap * 0.5
                        b["y"] += ny * overlap * 0.5
                        vrel = (b["vx"] - a["vx"]) * nx + (b["vy"] - a["vy"]) * ny
                        if vrel < 0.0:
                            impulse = -(1.0 + RESTITUTION) * vrel / 2.0  # 같은 질량
                            a["vx"] -= impulse * nx
                            a["vy"] -= impulse * ny
                            b["vx"] += impulse * nx
                            b["vy"] += impulse * ny
                            if -vrel > HIT_MIN:
                                key = (a["id"], b["id"])
                                if t - last_hit.get(key, -1.0) > 0.06:
                                    last_hit[key] = t
                                    events.append({
                                        "t": round(t, 3), "type": "hit", "a": a["id"], "b": b["id"],
                                        "x": int(round(a["x"] + nx * radius)),
                                        "y": int(round(a["y"] + ny * radius)),
                                    })
        steps += 1
        frames.append(_snapshot(stones))
        moving = any(s["alive"] and (s["vx"] != 0.0 or s["vy"] != 0.0) for s in stones)
        if not moving:
            break
    return frames, events, round(t, 3)


def _layout(owner, n, board=BOARD):
    """돌 초기 배치: 흑은 아래쪽, 백은 위쪽. 한 줄에 3개씩."""
    out = []
    for i in range(n):
        row = i // 3
        col = i % 3
        in_row = min(3, n - row * 3)
        x = board / 2.0 + (col - (in_row - 1) / 2.0) * 120.0
        if owner == 0:
            y = board - 135.0 - row * 100.0
        else:
            y = 135.0 + row * 100.0
        out.append((x, y))
    return out


class AlkkagiGame:
    game_id = "alkkagi"

    def __init__(self, players, options=None, host_id=None, rng=None, stone_count=None):
        options = options or {}
        self.host_id = host_id
        n = stone_count if stone_count is not None else options.get("stones", 6)
        try:
            n = int(n)
        except (TypeError, ValueError):
            n = 6
        self.stone_count = max(5, min(7, n))
        src = [{"id": p["id"], "name": p["name"]} for p in list(players)[:2]]
        if len(src) < 2:
            raise ValueError("알까기는 2명이 필요해요.")
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        self.index_of = {self.player_ids[0]: 0, self.player_ids[1]: 1}
        self.turn = 0
        self.finished = False
        self.winner = None
        self.draw = False
        self.reason = None
        self.last_flick = None
        self.seq = 0
        self.log = []
        self.stones = []
        for owner in (0, 1):
            prefix = "b" if owner == 0 else "w"
            for i, (x, y) in enumerate(_layout(owner, self.stone_count)):
                self.stones.append({"id": "%s%d" % (prefix, i), "owner": owner,
                                    "x": x, "y": y, "alive": True})
        self._log("알까기 시작! %s(흑돌)이 먼저 튕깁니다." % self.names[self.player_ids[0]])

    # ------------------------------------------------------------------ helpers
    @property
    def turn_pid(self):
        return self.player_ids[self.turn]

    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    def alive_count(self, owner):
        return sum(1 for s in self.stones if s["alive"] and s["owner"] == owner)

    def reset_layout(self):
        """돌을 초기 위치로 되돌린다(테스트·재대결용)."""
        self.stones = []
        for owner in (0, 1):
            prefix = "b" if owner == 0 else "w"
            for i, (x, y) in enumerate(_layout(owner, self.stone_count)):
                self.stones.append({"id": "%s%d" % (prefix, i), "owner": owner,
                                    "x": x, "y": y, "alive": True})
        self.turn = 0
        self.finished = False
        self.winner = None
        self.draw = False
        self.reason = None
        self.last_flick = None

    # ------------------------------------------------------------------ action
    def flick(self, pid, stone_id, vx, vy):
        if self.finished:
            return False, "게임이 끝났어요."
        if pid not in self.index_of:
            return False, "이 방의 참가자가 아니에요."
        if pid != self.turn_pid:
            return False, "내 차례가 아니에요."
        mine = self.index_of[pid]
        stone = next((s for s in self.stones if s["id"] == stone_id), None)
        if stone is None or not stone["alive"] or stone["owner"] != mine:
            return False, "내 돌만 튕길 수 있어요."
        try:
            if isinstance(vx, bool) or isinstance(vy, bool):
                raise ValueError
            vx = float(vx)
            vy = float(vy)
        except (TypeError, ValueError):
            return False, "튕길 방향이 올바르지 않아요."
        if not (math.isfinite(vx) and math.isfinite(vy)):
            return False, "튕길 방향이 올바르지 않아요."
        speed = math.hypot(vx, vy)
        if speed < MIN_SPEED:
            return False, "너무 약해요. 더 세게 당겼다 놓아 주세요."
        if speed > MAX_SPEED:
            scale = MAX_SPEED / speed
            vx *= scale
            vy *= scale
            speed = MAX_SPEED

        frames, events, duration = simulate(self.stones, stone_id, vx, vy)
        for s in self.stones:
            s["x"] = int(round(s["x"]))
            s["y"] = int(round(s["y"]))
            s.pop("vx", None)
            s.pop("vy", None)

        ko_events = [e for e in events if e["type"] == "ko"]
        ko_opp = sum(1 for e in ko_events if e["owner"] != mine)
        ko_own = sum(1 for e in ko_events if e["owner"] == mine)
        my_alive = self.alive_count(mine)
        opp_alive = self.alive_count(1 - mine)
        seq = self._next_seq()
        self.last_flick = {
            "seq": seq, "by": pid, "by_name": self.names[pid],
            "stone_id": stone_id, "vx": round(vx, 1), "vy": round(vy, 1),
            "speed": round(speed, 1),
            "frames": frames, "events": events, "fps": FPS,
            "duration": duration, "ko": [e["id"] for e in ko_events],
        }

        msg = "%s %s 튕김!" % (self.names[pid], "흑돌" if mine == 0 else "백돌")
        if ko_opp:
            msg += " 상대 %d개 KO!" % ko_opp
        if ko_own:
            msg += " (내 돌 %d개 아웃)" % ko_own
        self._log(msg)

        if my_alive == 0 and opp_alive == 0:
            self.finished = True
            self.draw = True
            self.winner = None
            self.reason = "draw"
            self._log("양쪽 마지막 돌이 함께 나갔어요 — 무승부!")
        elif opp_alive == 0:
            self.finished = True
            self.winner = pid
            self.reason = "ko"
            self._log("🏆 %s 승리! 상대 돌을 모두 떨어뜨렸어요!" % self.names[pid])
        elif my_alive == 0:
            other = self.player_ids[1 - mine]
            self.finished = True
            self.winner = other
            self.reason = "self_ko"
            self._log("🏆 %s 승리! 상대가 자기 마지막 돌을 떨어뜨렸어요!" % self.names[other])
        else:
            self.turn = 1 - self.turn
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action == "flick":
            return self.flick(pid, data.get("stone_id"), data.get("vx"), data.get("vy"))
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        your_index = self.index_of.get(pid)
        is_turn = (not self.finished) and pid == self.turn_pid
        players_view = []
        for i, p in enumerate(self.players):
            players_view.append({
                "id": p["id"], "name": p["name"], "owner": i,
                "color": "black" if i == 0 else "white",
                "is_you": p["id"] == pid,
                "is_turn": (not self.finished) and self.turn == i,
                "stones_left": self.alive_count(i),
            })
        return {
            "game": "alkkagi",
            "finished": self.finished,
            "winner": self.winner,
            "winner_name": self.names.get(self.winner) if self.winner else None,
            "draw": self.draw,
            "reason": self.reason,
            "turn": {"pid": self.turn_pid, "name": self.names[self.turn_pid],
                     "index": self.turn, "is_you": is_turn},
            "players": players_view,
            "stones": [{"id": s["id"], "owner": s["owner"], "x": int(s["x"]),
                        "y": int(s["y"]), "alive": bool(s["alive"])} for s in self.stones],
            "board": {"w": BOARD, "h": BOARD, "r": STONE_R},
            "your_index": your_index,
            "can_flick": bool(is_turn),
            "last_flick": self.last_flick,
            "options": {"stones": self.stone_count},
            "log": self.log[-25:],
            "seq": self.seq,
        }
