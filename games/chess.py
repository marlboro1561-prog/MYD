"""체스(8×8) 게임 엔진 — 외부 라이브러리 없는 순수 파이썬 정통 규칙.

* 2명: 플레이어 0 = 백(아래쪽, 선수), 플레이어 1 = 흑(위쪽).
* 보드 좌표: `board[0]`이 8랭크(흑 진영), `board[7]`이 1랭크(백 진영).
  0랭크 = 흑 백랭크, 7랭크 = 백 백랭크.
* 규칙: 기물 이동 전부, 폰 두 칸 첫 이동·앙파상·승격(Q/R/B/N, 기본 퀸 자동),
  캐슬링(킹사이드/퀸사이드, 경유 칸 공격 금지), 체크·체크메이트·스테일메이트,
  50수 규칙·3회 반복·기물 부족 무승부, 기권.
* 상태 직렬화 시 자기 차례면 합법 수 목록(가능한 도착 칸·체크/메이트 표시)을 내려 준다.
"""
from __future__ import annotations

FILES = "abcdefgh"
KNIGHT_OFFSETS = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
KING_OFFSETS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
ORTHO = [(-1, 0), (1, 0), (0, -1), (0, 1)]
DIAG = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
START_ROWS = [
    "rnbqkbnr",
    "pppppppp",
    "........",
    "........",
    "........",
    "........",
    "PPPPPPPP",
    "RNBQKBNR",
]


def inside(r, c):
    return 0 <= r < 8 and 0 <= c < 8


def other(color):
    return "b" if color == "w" else "w"


def initial_board():
    board = []
    for line in START_ROWS:
        row = []
        for ch in line:
            if ch == ".":
                row.append(None)
            else:
                row.append(("w" if ch.isupper() else "b") + ch.upper())
        board.append(row)
    return board


def sq_to_rc(s):
    """'e2' 또는 [row, col] → (row, col). 잘못된 값이면 None."""
    if isinstance(s, str):
        t = s.strip().lower()
        if len(t) == 2 and t[0] in FILES and t[1] in "12345678":
            return (8 - int(t[1]), FILES.index(t[0]))
        return None
    if isinstance(s, (list, tuple)) and len(s) == 2:
        try:
            if isinstance(s[0], bool) or isinstance(s[1], bool):
                return None
            r, c = int(s[0]), int(s[1])
        except (TypeError, ValueError):
            return None
        if inside(r, c):
            return (r, c)
    return None


def rc_to_sq(rc):
    return FILES[rc[1]] + str(8 - rc[0])


def find_king(board, color):
    target = color + "K"
    for r in range(8):
        for c in range(8):
            if board[r][c] == target:
                return (r, c)
    return None


def attacked(board, r, c, by):
    """(r,c) 칸이 by 색의 공격을 받는가."""
    # 폰
    pr = r + 1 if by == "w" else r - 1
    for dc in (-1, 1):
        if inside(pr, c + dc) and board[pr][c + dc] == by + "P":
            return True
    # 나이트
    for dr, dc in KNIGHT_OFFSETS:
        rr, cc = r + dr, c + dc
        if inside(rr, cc) and board[rr][cc] == by + "N":
            return True
    # 킹
    for dr, dc in KING_OFFSETS:
        rr, cc = r + dr, c + dc
        if inside(rr, cc) and board[rr][cc] == by + "K":
            return True
    # 직선(룩·퀸)
    for dr, dc in ORTHO:
        rr, cc = r + dr, c + dc
        while inside(rr, cc):
            p = board[rr][cc]
            if p:
                if p[0] == by and p[1] in ("R", "Q"):
                    return True
                break
            rr += dr
            cc += dc
    # 대각선(비숍·퀸)
    for dr, dc in DIAG:
        rr, cc = r + dr, c + dc
        while inside(rr, cc):
            p = board[rr][cc]
            if p:
                if p[0] == by and p[1] in ("B", "Q"):
                    return True
                break
            rr += dr
            cc += dc
    return False


def in_check(board, color):
    k = find_king(board, color)
    if k is None:
        return False
    return attacked(board, k[0], k[1], other(color))


def pseudo_moves(board, r, c, castling=None, ep=None):
    """(r,c) 기물의 규칙상 이동(자기 킹 안전은 아직 검사하지 않음)."""
    p = board[r][c]
    if not p:
        return []
    color, kind = p[0], p[1]
    out = []

    def add(tr, tc, **kw):
        m = {"from": (r, c), "to": (tr, tc), "promotion": None, "castle": None,
             "ep": False, "capture": board[tr][tc] is not None}
        m.update(kw)
        out.append(m)

    if kind == "P":
        d = -1 if color == "w" else 1
        start_row = 6 if color == "w" else 1
        promo_row = 0 if color == "w" else 7
        tr = r + d
        if inside(tr, c) and board[tr][c] is None:
            if tr == promo_row:
                for q in ("Q", "R", "B", "N"):
                    add(tr, c, promotion=q)
            else:
                add(tr, c)
            tr2 = r + 2 * d
            if r == start_row and board[tr2][c] is None:
                add(tr2, c)
        for dc in (-1, 1):
            tc = c + dc
            if not inside(tr, tc):
                continue
            tp = board[tr][tc]
            if tp and tp[0] != color:
                if tr == promo_row:
                    for q in ("Q", "R", "B", "N"):
                        add(tr, tc, promotion=q)
                else:
                    add(tr, tc)
            elif tp is None and ep is not None and (tr, tc) == ep:
                # 앙파상: 방금 두 칸 간 상대 폰을 대각선으로 잡는다
                behind = board[r][tc]
                if behind == other(color) + "P":
                    out.append({"from": (r, c), "to": (tr, tc), "promotion": None,
                                "castle": None, "ep": True, "capture": True})
    elif kind == "N":
        for dr, dc in KNIGHT_OFFSETS:
            tr, tc = r + dr, c + dc
            if inside(tr, tc) and (board[tr][tc] is None or board[tr][tc][0] != color):
                add(tr, tc)
    elif kind in ("B", "R", "Q"):
        dirs = []
        if kind in ("B", "Q"):
            dirs += DIAG
        if kind in ("R", "Q"):
            dirs += ORTHO
        for dr, dc in dirs:
            tr, tc = r + dr, c + dc
            while inside(tr, tc):
                tp = board[tr][tc]
                if tp is None:
                    add(tr, tc)
                else:
                    if tp[0] != color:
                        add(tr, tc)
                    break
                tr += dr
                tc += dc
    elif kind == "K":
        for dr, dc in KING_OFFSETS:
            tr, tc = r + dr, c + dc
            if inside(tr, tc) and (board[tr][tc] is None or board[tr][tc][0] != color):
                add(tr, tc)
        if castling:
            home = 7 if color == "w" else 0
            if (r, c) == (home, 4) and board[r][c] == color + "K" and not attacked(board, r, 4, other(color)):
                if (castling.get(color + "K") and board[home][5] is None and board[home][6] is None
                        and board[home][7] == color + "R"
                        and not attacked(board, home, 5, other(color))
                        and not attacked(board, home, 6, other(color))):
                    out.append({"from": (r, c), "to": (home, 6), "promotion": None,
                                "castle": "K", "ep": False, "capture": False})
                if (castling.get(color + "Q") and board[home][1] is None and board[home][2] is None
                        and board[home][3] is None and board[home][0] == color + "R"
                        and not attacked(board, home, 3, other(color))
                        and not attacked(board, home, 2, other(color))):
                    out.append({"from": (r, c), "to": (home, 2), "promotion": None,
                                "castle": "Q", "ep": False, "capture": False})
    return out


def apply_move(board, castling, move):
    """수를 적용한 새 (board, castling, ep, captured_piece)를 돌려준다. 원본은 그대로."""
    b = [row[:] for row in board]
    fr, fc = move["from"]
    tr, tc = move["to"]
    piece = b[fr][fc]
    color, kind = piece[0], piece[1]
    b[fr][fc] = None
    captured = None
    if move["ep"]:
        captured = b[fr][tc]
        b[fr][tc] = None
    else:
        captured = b[tr][tc]
    if move["castle"] == "K":
        b[fr][5] = b[fr][7]
        b[fr][7] = None
    elif move["castle"] == "Q":
        b[fr][3] = b[fr][0]
        b[fr][0] = None
    if kind == "P" and (tr == 0 or tr == 7):
        b[tr][tc] = color + (move["promotion"] or "Q")
    else:
        b[tr][tc] = piece
    new_ep = None
    if kind == "P" and abs(tr - fr) == 2:
        new_ep = ((tr + fr) // 2, fc)
    nc = dict(castling or {})
    home_rank = 7 if color == "w" else 0
    if kind == "K":
        nc[color + "K"] = False
        nc[color + "Q"] = False
    if kind == "R" and fr == home_rank:
        if fc == 0:
            nc[color + "Q"] = False
        elif fc == 7:
            nc[color + "K"] = False
    if captured and captured[1] == "R":
        oc = captured[0]
        orank = 7 if oc == "w" else 0
        if tr == orank and tc == 0:
            nc[oc + "Q"] = False
        elif tr == orank and tc == 7:
            nc[oc + "K"] = False
    return b, nc, new_ep, captured


def legal_moves(board, color, castling, ep):
    out = []
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if not p or p[0] != color:
                continue
            for m in pseudo_moves(board, r, c, castling, ep):
                nb, _nc, _nep, _cap = apply_move(board, castling, m)
                k = find_king(nb, color)
                if k is None or not attacked(nb, k[0], k[1], other(color)):
                    out.append(m)
    return out


def insufficient_material(board):
    pieces = []
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p and p[1] != "K":
                pieces.append((p, r, c))
    if not pieces:
        return True
    if len(pieces) == 1 and pieces[0][0][1] in ("B", "N"):
        return True
    # 같은 색 칸 위의 비숍만 남은 경우
    if all(p[0][1] == "B" for p in pieces):
        squares = {(r + c) % 2 for _p, r, c in pieces}
        if len(squares) == 1:
            return True
    return False


class ChessGame:
    game_id = "chess"

    def __init__(self, players, options=None, host_id=None, rng=None):
        src = [{"id": p["id"], "name": p["name"]} for p in list(players)[:2]]
        if len(src) < 2:
            raise ValueError("체스는 2명이 필요해요.")
        self.host_id = host_id
        self.players = src
        self.player_ids = [p["id"] for p in src]
        self.names = {p["id"]: p["name"] for p in src}
        self.color_of = {self.player_ids[0]: "w", self.player_ids[1]: "b"}
        self.board = initial_board()
        self.turn = "w"
        self.castling = {"wK": True, "wQ": True, "bK": True, "bQ": True}
        self.ep = None
        self.halfmove = 0
        self.fullmove = 1
        self.captured = {"w": [], "b": []}   # 잡힌 백 기물 / 잡힌 흑 기물
        self.history = []
        self.last_move = None
        self.finished = False
        self.winner = None
        self.reason = None
        self.draw = False
        self.position_counts = {}
        self._count_position()
        self.seq = 0
        self.log = []
        self._log("체스 시작! %s(백)이 먼저 둡니다." % self.names[self.player_ids[0]])

    # ------------------------------------------------------------------ helpers
    @property
    def turn_pid(self):
        return self.player_ids[0] if self.turn == "w" else self.player_ids[1]

    def _next_seq(self):
        self.seq += 1
        return self.seq

    def _log(self, text):
        self.log.append({"seq": self._next_seq(), "text": text})
        if len(self.log) > 60:
            self.log = self.log[-60:]

    def _position_key(self, board=None, turn=None, castling=None, ep=None):
        b = self.board if board is None else board
        rows = "/".join("".join((p if p else "..") for p in row) for row in b)
        cast = "".join(k for k in ("wK", "wQ", "bK", "bQ") if (self.castling if castling is None else castling).get(k))
        ep = self.ep if ep is None else ep
        return "%s|%s|%s|%s" % (rows, self.turn if turn is None else turn, cast, ep)

    def _count_position(self):
        key = self._position_key()
        self.position_counts[key] = self.position_counts.get(key, 0) + 1
        return self.position_counts[key]

    def _legal(self):
        return legal_moves(self.board, self.turn, self.castling, self.ep)

    def _san(self, move, legal, piece, check, mate):
        fr, fc = move["from"]
        color, kind = piece[0], piece[1]
        if move["castle"] == "K":
            base = "O-O"
        elif move["castle"] == "Q":
            base = "O-O-O"
        elif kind == "P":
            base = (FILES[fc] + "x" if move["capture"] else "") + rc_to_sq(move["to"])
            if move["promotion"]:
                base += "=" + move["promotion"]
        else:
            others = [m for m in legal if m is not move and m["to"] == move["to"]
                      and self.board[m["from"][0]][m["from"][1]] == piece]
            dis = ""
            if others:
                same_file = any(m["from"][1] == fc for m in others)
                same_rank = any(m["from"][0] == fr for m in others)
                if not same_file:
                    dis = FILES[fc]
                elif not same_rank:
                    dis = str(8 - fr)
                else:
                    dis = rc_to_sq((fr, fc))
            base = kind + dis + ("x" if move["capture"] else "") + rc_to_sq(move["to"])
        if mate:
            base += "#"
        elif check:
            base += "+"
        return base

    # ------------------------------------------------------------------ actions
    def move(self, pid, from_sq, to_sq, promo=None):
        if self.finished:
            return False, "게임이 끝났어요."
        color = self.color_of.get(pid)
        if color is None:
            return False, "이 방의 참가자가 아니에요."
        if color != self.turn:
            return False, "내 차례가 아니에요."
        fr = sq_to_rc(from_sq)
        to = sq_to_rc(to_sq)
        if fr is None or to is None:
            return False, "출발·도착 칸이 올바르지 않아요."
        piece = self.board[fr[0]][fr[1]]
        if piece is None:
            return False, "그 칸에는 말이 없어요."
        if piece[0] != color:
            return False, "상대 말은 움직일 수 없어요."

        legal = self._legal()
        cands = [m for m in legal if m["from"] == fr and m["to"] == to]
        if not cands:
            pseudo = [m for m in pseudo_moves(self.board, fr[0], fr[1], self.castling, self.ep) if m["to"] == to]
            if pseudo:
                if pseudo[0]["castle"]:
                    return False, "캐슬링 조건이 맞지 않아요 (체크·경유 칸 공격·기물 이동 여부 확인)."
                return False, "킹이 위험해지는 수는 둘 수 없어요."
            return False, "그 말은 그 칸으로 갈 수 없어요."

        if cands[0]["promotion"]:
            p = str(promo or "Q").upper()
            if p not in ("Q", "R", "B", "N"):
                return False, "승격 기물은 퀸(Q)·룩(R)·비숍(B)·나이트(N) 중에 골라 주세요."
            mv = next((m for m in cands if m["promotion"] == p), None)
            if mv is None:
                return False, "승격 기물을 고를 수 없어요."
        else:
            mv = cands[0]
            p = None

        nb, nc, nep, captured = apply_move(self.board, self.castling, mv)

        # 한 수 적용 뒤 상대 상태
        opp = other(color)
        opp_in_check = in_check(nb, opp)
        opp_legal = legal_moves(nb, opp, nc, nep)
        mate = bool(opp_in_check and not opp_legal)
        check = bool(opp_in_check and opp_legal)
        san = self._san(mv, legal, piece, check, mate)

        is_capture = captured is not None
        self.board, self.castling, self.ep = nb, nc, nep
        if is_capture and captured:
            self.captured[captured[0]].append(captured[1])
        # 50수 규칙: 폰 이동·잡기면 초기화
        if piece[1] == "P" or is_capture:
            self.halfmove = 0
        else:
            self.halfmove += 1
        if color == "b":
            self.fullmove += 1

        move_no = len(self.history) + 1
        self.history.append({"san": san, "color": color, "by": pid, "name": self.names[pid],
                             "capture": bool(is_capture), "check": check, "mate": mate})
        if len(self.history) > 80:
            self.history = self.history[-80:]
        self.last_move = {
            "from": [mv["from"][0], mv["from"][1]], "to": [mv["to"][0], mv["to"][1]],
            "from_sq": rc_to_sq(mv["from"]), "to_sq": rc_to_sq(mv["to"]),
            "piece": piece, "color": color, "capture": bool(is_capture),
            "castle": mv["castle"], "promotion": mv["promotion"], "ep": bool(mv["ep"]),
            "san": san, "check": check, "mate": mate, "by": pid, "seq": self._next_seq(),
            "move_no": move_no,
        }
        who = self.names[pid]
        tail = " 체크메이트!" if mate else (" 체크!" if check else "")
        cap_txt = " (잡기)" if is_capture and not mv["ep"] else (" (앙파상)" if mv["ep"] else "")
        self._log("%s: %s%s%s" % (who, san, cap_txt, tail))

        self.turn = opp
        rep = self._count_position()
        if not opp_legal:
            self.finished = True
            if opp_in_check:
                self.winner = pid
                self.reason = "checkmate"
                self._log("🏆 %s 승리 — 체크메이트!" % who)
            else:
                self.draw = True
                self.reason = "stalemate"
                self._log("스테일메이트 — 무승부!")
        elif self.halfmove >= 100:
            self.finished = True
            self.draw = True
            self.reason = "fifty"
            self._log("50수 규칙 — 무승부!")
        elif insufficient_material(self.board):
            self.finished = True
            self.draw = True
            self.reason = "material"
            self._log("기물 부족 — 무승부!")
        elif rep >= 3:
            self.finished = True
            self.draw = True
            self.reason = "repetition"
            self._log("같은 국면 3회 반복 — 무승부!")
        return True, None

    def resign(self, pid):
        if self.finished:
            return False, "게임이 끝났어요."
        color = self.color_of.get(pid)
        if color is None:
            return False, "이 방의 참가자가 아니에요."
        winner = self.player_ids[0] if color == "b" else self.player_ids[1]
        self.finished = True
        self.winner = winner
        self.draw = False
        self.reason = "resign"
        self._log("🏳️ %s 기권 — %s 승리!" % (self.names[pid], self.names[winner]))
        return True, None

    def apply(self, pid, action, data=None):
        data = data or {}
        if action == "move":
            return self.move(pid, data.get("from"), data.get("to"), data.get("promo"))
        if action == "resign":
            return self.resign(pid)
        return False, "알 수 없는 동작이에요."

    # ------------------------------------------------------------------ view
    def _view_moves(self, legal):
        out = []
        for m in legal:
            nb, nc, nep, _cap = apply_move(self.board, self.castling, m)
            opp = other(self.turn)
            chk = in_check(nb, opp)
            mate = False
            if chk:
                mate = not legal_moves(nb, opp, nc, nep)
            out.append({
                "from": [m["from"][0], m["from"][1]],
                "to": [m["to"][0], m["to"][1]],
                "capture": bool(m["capture"]),
                "promotion": bool(m["promotion"]),
                "castle": m["castle"],
                "ep": bool(m["ep"]),
                "check": bool(chk),
                "mate": bool(mate),
            })
        return out

    def serialize_for(self, pid):
        color = self.color_of.get(pid)
        is_turn = (not self.finished) and color == self.turn
        players_view = []
        for i, p in enumerate(self.players):
            c = "w" if i == 0 else "b"
            players_view.append({
                "id": p["id"], "name": p["name"], "color": c,
                "is_you": p["id"] == pid,
                "is_turn": (not self.finished) and c == self.turn,
                "in_check": bool((not self.finished) and c == self.turn and in_check(self.board, c)),
            })
        check_now = (not self.finished) and in_check(self.board, self.turn)
        ksq = find_king(self.board, self.turn) if check_now else None
        legal_view = self._view_moves(self._legal()) if is_turn else []
        return {
            "game": "chess",
            "board": [row[:] for row in self.board],
            "turn": {"color": self.turn, "pid": self.turn_pid, "name": self.names[self.turn_pid],
                     "is_you": is_turn},
            "players": players_view,
            "your_color": color,
            "legal_moves": legal_view,
            "in_check": bool(check_now),
            "check_square": [ksq[0], ksq[1]] if ksq else None,
            "last_move": self.last_move,
            "captured": {"w": list(self.captured["w"]), "b": list(self.captured["b"])},
            "history": self.history[-16:],
            "finished": self.finished,
            "winner": self.winner,
            "winner_name": self.names.get(self.winner) if self.winner else None,
            "draw": self.draw,
            "reason": self.reason,
            "move_number": self.fullmove,
            "halfmove": self.halfmove,
            "is_host": pid == self.host_id,
            "options": {},
            "log": self.log[-25:],
            "seq": self.seq,
        }
