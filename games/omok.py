"""오목(15×15) 게임 엔진 (서버 권위).

* 2명: 선수(플레이어 0)가 흑, 후수(플레이어 1)가 백.
* 15×15 교차점 판. 가로·세로·두 대각선 방향으로 연속 5개 이상(자유 오목)이면 승리.
  `renju` 옵션(렌주 룰)을 켜면 흑의 장목(6개 이상)·사사(4-4)·삼삼(3-3)이 금지되고,
  흑은 정확히 5개일 때만 이긴다. 백은 5개 이상이면 이긴다.
* 판이 가득 차면 무승부. 마지막 수는 `last_move`, 승리 줄은 `win_line`으로 내려 준다.
"""
from __future__ import annotations

SIZE = 15
EMPTY, BLACK, WHITE = 0, 1, 2
DIRS = [(0, 1), (1, 0), (1, 1), (1, -1)]
COLORS = {BLACK: "black", WHITE: "white"}


def inside(r, c):
    return 0 <= r < SIZE and 0 <= c < SIZE


def _at(board, r, c):
    if inside(r, c):
        return board[r][c]
    return -1


def run_cells(board, r, c, dr, dc):
    """(r,c)의 돌을 포함해 dr,dc 방향으로 이어진 같은 색 돌 좌표 전부."""
    player = board[r][c]
    if player == EMPTY:
        return []
    cells = [(r, c)]
    for s in (1, -1):
        rr, cc = r + dr * s, c + dc * s
        while inside(rr, cc) and board[rr][cc] == player:
            cells.append((rr, cc))
            rr += dr * s
            cc += dc * s
    cells.sort()
    return cells


def find_five(board, r, c, exact=False):
    """마지막 돌 (r,c)로 5개가 완성됐는지 검사. 완성된 줄 좌표(리스트) 또는 None.

    exact=True 이면 정확히 5개(6개 이상 장목은 제외)만 인정한다.
    """
    if not inside(r, c) or board[r][c] == EMPTY:
        return None
    best = None
    for dr, dc in DIRS:
        cells = run_cells(board, r, c, dr, dc)
        n = len(cells)
        if exact:
            if n == 5:
                return [list(x) for x in cells]
        elif n >= 5:
            if best is None or n > len(best):
                best = [list(x) for x in cells]
    return best


# ---- 렌주 금지수(흑) 보조: 삼삼(3-3), 사사(4-4), 장목 ---------------------------------

def _is_open_four_through(board, r, c, dr, dc):
    """(r,c)에 돌이 놓인 상태에서 이 방향으로 '열린 4'(양 끝이 비어 있는 연속 4개)가 있는지."""
    cells = run_cells(board, r, c, dr, dc)
    if len(cells) != 4:
        return False
    sr, sc = cells[0]
    er, ec = cells[-1]
    before = _at(board, sr - dr, sc - dc)
    after = _at(board, er + dr, ec + dc)
    return before == EMPTY and after == EMPTY


def _makes_open_four(board, r, c, dr, dc):
    """(r,c)에 이미 흑돌이 있다고 볼 때, 이 방향 어딘가 한 칸 더 채우면 열린 4가 되는가."""
    player = board[r][c]
    for step in range(-4, 5):
        if step == 0:
            continue
        er, ec = r + dr * step, c + dc * step
        if not inside(er, ec) or board[er][ec] != EMPTY:
            continue
        board[er][ec] = player
        ok = _is_open_four_through(board, r, c, dr, dc) or _is_open_four_through(board, er, ec, dr, dc)
        board[er][ec] = EMPTY
        if ok:
            return True
    return False


def _makes_four(board, r, c, dr, dc):
    """(r,c)에 흑돌이 있다고 볼 때, 이 방향에 한 칸 더 채워 5가 되는 자리(사)가 있는가."""
    player = board[r][c]
    for step in range(-4, 5):
        if step == 0:
            continue
        er, ec = r + dr * step, c + dc * step
        if not inside(er, ec) or board[er][ec] != EMPTY:
            continue
        board[er][ec] = player
        cells = run_cells(board, r, c, dr, dc)
        ok = len(cells) >= 5
        board[er][ec] = EMPTY
        if ok:
            return True
    return False


def forbidden_renju(board, r, c):
    """흑이 (r,c)에 둘 때 렌주 금지수(장목·사사·삼삼)인지. 금지면 이유 문자열, 아니면 None."""
    board[r][c] = BLACK
    try:
        overline = False
        fours = 0
        threes = 0
        for dr, dc in DIRS:
            n = len(run_cells(board, r, c, dr, dc))
            if n >= 6:
                overline = True
            elif n == 5:
                # 5개 완성 줄은 위반이 아니다 (그 방향의 사/삼은 승리로 흡수)
                continue
            if _makes_four(board, r, c, dr, dc):
                fours += 1
            elif _makes_open_four(board, r, c, dr, dc):
                threes += 1
        if overline:
            return "장목(6개 이상)"
        if fours >= 2:
            return "사사(4-4)"
        if threes >= 2:
            return "삼삼(3-3)"
        return None
    finally:
        board[r][c] = EMPTY


class OmokGame:
    game_id = "omok"

    def __init__(self, players, options=None, host_id=None, rng=None):
        options = options or {}
        self.host_id = host_id
        self.renju = bool(options.get("renju", False))
        src = [{"id": p["id"], "name": p["name"]} for p in list(players)[:2]]
        if len(src) < 2:
            raise ValueError("오목은 2명이 필요해요.")
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        self.color_of = {self.player_ids[0]: BLACK, self.player_ids[1]: WHITE}
        self.board = [[EMPTY] * SIZE for _ in range(SIZE)]
        self.turn = 0                      # players 인덱스 (0=흑, 1=백)
        self.finished = False
        self.winner = None                 # pid 또는 None(무승부)
        self.draw = False
        self.win_line = None
        self.last_move = None
        self.move_count = 0
        self.seq = 0
        self.log = []
        self._log("오목 시작! %s(흑)이 먼저 둡니다.%s" % (
            self.names[self.player_ids[0]],
            " 렌주 룰: 흑은 삼삼·사사·장목 금지!" if self.renju else ""))

    # ------------------------------------------------------------------ helpers
    @property
    def turn_pid(self):
        return self.player_ids[self.turn]

    @property
    def turn_color(self):
        return BLACK if self.turn == 0 else WHITE

    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    def count_stones(self, color):
        return sum(1 for row in self.board for v in row if v == color)

    # ------------------------------------------------------------------ action
    def place(self, pid, row, col):
        if self.finished:
            return False, "게임이 끝났어요."
        if pid not in self.color_of:
            return False, "이 방의 참가자가 아니에요."
        if pid != self.turn_pid:
            return False, "내 차례가 아니에요."
        try:
            if isinstance(row, bool) or isinstance(col, bool):
                raise ValueError
            r, c = int(row), int(col)
        except (TypeError, ValueError):
            return False, "놓을 자리가 올바르지 않아요."
        if not inside(r, c):
            return False, "판 밖에는 놓을 수 없어요."
        if self.board[r][c] != EMPTY:
            return False, "이미 돌이 있는 자리예요."

        color = self.turn_color
        if self.renju and color == BLACK:
            why = forbidden_renju(self.board, r, c)
            if why:
                return False, "렌주 금지수(%s)는 흑이 둘 수 없어요." % why

        self.board[r][c] = color
        self.move_count += 1
        line = find_five(self.board, r, c, exact=(self.renju and color == BLACK))
        name = self.names[pid]
        mark = COLORS[color]
        sq = "%d,%d" % (r + 1, c + 1)
        self.last_move = {"row": r, "col": c, "color": mark, "by": pid,
                          "seq": self._next_seq(), "move": self.move_count}

        if line:
            self.finished = True
            self.winner = pid
            self.win_line = line
            self.last_move["win"] = True
            self._log("🎉 %s %s — %s, 오목 완성! 승리!" % (name, mark, sq))
            return True, None

        if self.move_count >= SIZE * SIZE:
            self.finished = True
            self.draw = True
            self.winner = None
            self._log("판이 가득 찼어요 — 무승부!")
            return True, None

        self._log("%s %s → %s" % (name, mark, sq))
        self.turn = (self.turn + 1) % 2
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action == "place":
            row = data.get("row", data.get("r"))
            col = data.get("col", data.get("c"))
            return self.place(pid, row, col)
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def serialize_for(self, pid):
        your_color = self.color_of.get(pid)
        is_turn = (not self.finished) and pid == self.turn_pid
        players_view = []
        for i, p in enumerate(self.players):
            col = BLACK if i == 0 else WHITE
            players_view.append({
                "id": p["id"], "name": p["name"],
                "color": COLORS[col],
                "is_you": p["id"] == pid,
                "is_turn": (not self.finished) and self.turn == i,
                "stones": self.count_stones(col),
            })
        return {
            "game": "omok",
            "size": SIZE,
            "board": [row[:] for row in self.board],
            "turn": {
                "pid": self.turn_pid,
                "name": self.names[self.turn_pid],
                "color": COLORS[self.turn_color],
                "is_you": is_turn,
            },
            "players": players_view,
            "your_color": COLORS.get(your_color),
            "can_place": bool(is_turn),
            "last_move": self.last_move,
            "win_line": self.win_line,
            "finished": self.finished,
            "winner": self.winner,
            "winner_name": self.names.get(self.winner) if self.winner else None,
            "draw": self.draw,
            "move_count": self.move_count,
            "renju": self.renju,
            "options": {"renju": self.renju},
            "log": self.log[-25:],
            "seq": self.seq,
        }
