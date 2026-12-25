"""우리 가족 게임방 — Flask 서버.

* 단일 프로세스 메모리 방 저장소(threading.RLock 보호), 오래된 방은 6시간 뒤 자동 정리
* 실시간 동기화: SSE(GET /api/rooms/<code>/stream?token=...) 15초 하트비트
  + 폴링 폴백(GET /api/rooms/<code>/state?token=...)
* 플레이어마다 비밀 토큰(localStorage 저장 → 새로고침해도 자동 재접속)
* serialize_for(player_id) 로 플레이어별 비밀 정보(맞고 손패·더미)를 분리
* 게임 엔진은 games/__init__.py 레지스트리에서 고른다 (새 게임 = 파일 1개 + 레지스트리 1줄)
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
import uuid

from flask import Flask, Response, jsonify, request, send_from_directory

from games import GAMES, create_engine, default_options, game_catalog, sanitize_options

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

app = Flask(__name__, static_folder=PUBLIC_DIR, static_url_path="")
app.config["JSON_AS_ASCII"] = False

IDLE_TIMEOUT = 6 * 3600          # 6시간 동안 아무도 안 들어오면 방 정리
ONLINE_WINDOW = 25               # 이 시간 안에 상태를 읽었으면 '접속 중'
MAX_ROOM_PLAYERS = 10
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 헷갈리는 I, L, O, 0, 1 제외
HEARTBEAT_SECONDS = 15
STREAM_MAX_SECONDS = 600

LOCK = threading.RLock()
COND = threading.Condition(LOCK)
ROOMS: dict[str, "Room"] = {}


class Room:
    def __init__(self, code: str, host_id: str, host_name: str, game: str = "yut"):
        self.code = code
        self.host_id = host_id
        self.game = game
        self.status = "lobby"          # lobby | playing
        self.players: dict[str, dict] = {}
        self.by_token: dict[str, str] = {}
        self.order: list[str] = []
        self.options = {gid: default_options(gid) for gid in GAMES}
        self.engine = None
        self.engine_options = None
        self.version = 0
        self.created_at = time.time()
        self.updated_at = self.created_at
        self.reaction = None
        self.add_player(host_id, host_name)

    # -- 내부 잠금이 잡힌 상태에서만 호출
    def add_player(self, pid: str, name: str) -> str:
        token = secrets.token_urlsafe(24)
        now = time.time()
        self.players[pid] = {"id": pid, "name": name, "token": token, "joined_at": now, "last_seen": now}
        self.by_token[token] = pid
        self.order.append(pid)
        return token

    def touch(self):
        self.version += 1
        self.updated_at = time.time()
        COND.notify_all()


# --------------------------------------------------------------------- helpers
def now_ts():
    return time.time()


def err(message, status=400, code=None, **extra):
    body = {"ok": False, "error": message if isinstance(message, str) else "요청을 처리하지 못했어요."}
    if code:
        body["code"] = code
    body.update(extra)
    return jsonify(body), status


def clean_name(raw, fallback="손님"):
    if not isinstance(raw, str):
        raw = ""
    s = " ".join(raw.split()).strip()
    if not s:
        return fallback
    return s[:12]


def new_code_locked() -> str:
    for _ in range(500):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
        if code not in ROOMS:
            return code
    raise RuntimeError("방 코드를 만들지 못했어요.")


def cleanup_locked(now=None):
    now = time.time() if now is None else now
    dead = [c for c, r in ROOMS.items() if now - r.updated_at > IDLE_TIMEOUT]
    for c in dead:
        ROOMS.pop(c, None)
    return len(dead)


def game_meta(game_id):
    g = GAMES.get(game_id)
    if not g:
        return None
    return {
        "id": g["id"], "name": g["name"], "emoji": g["emoji"],
        "min_players": g["min_players"], "max_players": g["max_players"],
        "description": g["description"], "long_description": g.get("long_description", ""),
        "ready": bool(g["ready"]), "options": g.get("options", []),
        "default_options": g.get("default_options", {}),
    }


def tick_locked(room):
    """시간 기반 자동 진행(초성퀴즈 자동 넘김 등). 바뀌면 version 을 올린다."""
    eng = room.engine
    if eng is not None and hasattr(eng, "tick"):
        try:
            if eng.tick():
                room.touch()
        except Exception:
            pass


def auth_locked(code, token):
    room = ROOMS.get((code or "").upper())
    if room is None:
        return None, None, err("그런 방이 없어요. 초대 코드를 확인해 주세요.", 404, "no_room")
    if not token or token not in room.by_token:
        return None, None, err("방에 다시 들어가 주세요. (인증 정보가 없어요)", 401, "no_auth")
    return room, room.by_token[token], None


def build_state(room: Room, pid: str):
    now = time.time()
    p = room.players.get(pid)
    if p:
        p["last_seen"] = now
    room.updated_at = now
    players = []
    for qid in room.order:
        q = room.players[qid]
        players.append({
            "id": qid,
            "name": q["name"],
            "is_host": qid == room.host_id,
            "is_you": qid == pid,
            "online": (now - q["last_seen"]) < ONLINE_WINDOW,
        })
    state = None
    if room.engine is not None:
        try:
            state = room.engine.serialize_for(pid)
        except Exception as ex:  # 엔진 오류가 방 전체를 막지 않게
            state = {"error": str(ex)}
    return {
        "ok": True,
        "code": room.code,
        "game": room.game,
        "status": room.status,
        "version": room.version,
        "you": {
            "id": pid,
            "name": p["name"] if p else "",
            "is_host": pid == room.host_id,
            "token": p["token"] if p else None,
        },
        "players": players,
        "game_info": game_meta(room.game),
        "catalog": game_catalog(),
        "options": room.options.get(room.game, {}),
        "state": state,
        "reaction": room.reaction,
        "server_time": now,
    }


def players_payload_locked(room):
    return [{"id": i, "name": room.players[i]["name"]} for i in room.order]


def launch_engine_locked(room: Room):
    g = GAMES[room.game]
    players = players_payload_locked(room)
    n = len(players)
    if n < g["min_players"]:
        return f"{g['name']}은(는) {g['min_players']}명 이상 필요해요."
    if n > g["max_players"]:
        return f"{g['name']}은(는) 최대 {g['max_players']}명까지 할 수 있어요. (지금 {n}명)"
    opts = dict(room.options.get(room.game) or default_options(room.game))
    try:
        engine = create_engine(room.game, players, opts, host_id=room.host_id)
    except Exception as ex:
        return f"게임을 시작하지 못했어요: {ex}"
    if room.game == "chosung":
        engine.apply(room.host_id, "next_round", {})
    room.engine = engine
    room.engine_options = opts
    room.status = "playing"
    return None


# --------------------------------------------------------------------- routes
@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.get("/healthz")
def healthz():
    with LOCK:
        cleanup_locked()
        return jsonify({"ok": True, "rooms": len(ROOMS), "games": [g for g in GAMES if GAMES[g]["ready"]],
                        "time": time.time()})


@app.get("/api/catalog")
def api_catalog():
    return jsonify({"ok": True, "catalog": game_catalog()})


@app.post("/api/rooms")
def api_create_room():
    data = request.get_json(silent=True) or {}
    name = clean_name(data.get("name") or data.get("nickname"))
    game = data.get("game") or "yut"
    if game not in GAMES or not GAMES[game]["ready"]:
        return err("그 게임은 아직 준비 중이에요.", 400, "not_ready")
    with COND:
        cleanup_locked()
        code = new_code_locked()
        pid = uuid.uuid4().hex[:10]
        room = Room(code, pid, name, game)
        room.options[game] = sanitize_options(game, {**default_options(game), **(data.get("options") or {})})
        ROOMS[code] = room
        room.touch()
        return jsonify(build_state(room, pid))


@app.get("/api/rooms/<code>/exists")
def api_room_exists(code):
    room = ROOMS.get(code.upper())
    if room is None:
        return jsonify({"ok": True, "exists": False})
    info = game_meta(room.game)
    return jsonify({
        "ok": True, "exists": True, "code": room.code, "game": room.game,
        "game_name": info["name"] if info else "", "game_emoji": info["emoji"] if info else "",
        "players": len(room.players), "in_progress": room.status == "playing",
        "can_join": room.status != "playing" and len(room.players) < MAX_ROOM_PLAYERS,
    })


@app.post("/api/rooms/<code>/join")
def api_join_room(code):
    data = request.get_json(silent=True) or {}
    token = data.get("token")
    name = clean_name(data.get("name") or data.get("nickname"))
    with COND:
        room = ROOMS.get(code.upper())
        if room is None:
            return err("그런 방이 없어요. 초대 코드를 확인해 주세요.", 404, "no_room")
        cleanup_locked()
        now = time.time()
        if token and token in room.by_token:
            pid = room.by_token[token]
            room.players[pid]["last_seen"] = now
            room.touch()
            return jsonify(build_state(room, pid))
        if room.status == "playing":
            return err("게임이 진행 중이에요. 같은 기기에서만 다시 들어올 수 있어요.", 409, "in_progress")
        if len(room.players) >= MAX_ROOM_PLAYERS:
            return err("방이 가득 찼어요.", 409, "full")
        existing = {p["name"] for p in room.players.values()}
        final_name = name
        k = 2
        while final_name in existing:
            final_name = f"{name} ({k})"
            k += 1
        pid = uuid.uuid4().hex[:10]
        room.add_player(pid, final_name)
        room.touch()
        return jsonify(build_state(room, pid))


@app.post("/api/rooms/<code>/game")
def api_select_game(code):
    data = request.get_json(silent=True) or {}
    with COND:
        room, pid, e = auth_locked(code, data.get("token"))
        if e:
            return e
        if pid != room.host_id:
            return err("게임은 방장만 고를 수 있어요.", 403, "not_host")
        if room.status == "playing":
            return err("게임 중에는 바꿀 수 없어요.", 409, "in_progress")
        game = data.get("game")
        if game not in GAMES or not GAMES[game]["ready"]:
            return err("아직 준비 중인 게임이에요.", 400, "not_ready")
        room.game = game
        room.touch()
        return jsonify(build_state(room, pid))


@app.post("/api/rooms/<code>/options")
def api_set_options(code):
    data = request.get_json(silent=True) or {}
    with COND:
        room, pid, e = auth_locked(code, data.get("token"))
        if e:
            return e
        if pid != room.host_id:
            return err("게임 설정은 방장만 바꿀 수 있어요.", 403, "not_host")
        if room.status == "playing":
            return err("게임 중에는 설정을 바꿀 수 없어요.", 409, "in_progress")
        raw = data.get("options")
        if not isinstance(raw, dict):
            return err("options 가 필요해요.")
        cur = {**default_options(room.game), **(room.options.get(room.game) or {})}
        cur.update(raw)
        room.options[room.game] = sanitize_options(room.game, cur)
        room.touch()
        return jsonify(build_state(room, pid))


@app.post("/api/rooms/<code>/start")
def api_start(code):
    data = request.get_json(silent=True) or {}
    with COND:
        room, pid, e = auth_locked(code, data.get("token"))
        if e:
            return e
        if pid != room.host_id:
            return err("게임 시작은 방장만 눌러 주세요.", 403, "not_host")
        if room.status == "playing":
            return err("이미 게임이 진행 중이에요.", 409, "in_progress")
        if isinstance(data.get("options"), dict):
            cur = {**default_options(room.game), **(room.options.get(room.game) or {})}
            cur.update(data["options"])
            room.options[room.game] = sanitize_options(room.game, cur)
        problem = launch_engine_locked(room)
        if problem:
            return err(problem, 400)
        room.touch()
        return jsonify(build_state(room, pid))


@app.post("/api/rooms/<code>/action")
def api_action(code):
    data = request.get_json(silent=True) or {}
    with COND:
        room, pid, e = auth_locked(code, data.get("token"))
        if e:
            return e
        action = data.get("action") or data.get("type")   # Wave 2 클라이언트는 {type:'flick', …} 도 허용
        if not isinstance(action, str):
            return err("action 이 필요해요.")
        payload = {k: v for k, v in data.items() if k not in ("token", "action", "type")}

        if action == "send_emoji":
            emoji = str(payload.get("emoji", ""))[:4]
            room.reaction = {"emoji": emoji, "name": room.players[pid]["name"], "pid": pid,
                             "seq": room.version + 1, "at": time.time()}
            room.touch()
            return jsonify(build_state(room, pid))

        if action == "restart":
            if pid != room.host_id:
                return err("다시 하기는 방장만 눌러 주세요.", 403, "not_host")
            if room.status != "playing" or room.engine is None:
                return err("진행 중인 게임이 없어요.", 409)
            room.options[room.game] = dict(room.engine_options or room.options.get(room.game) or {})
            problem = launch_engine_locked(room)
            if problem:
                return err(problem, 400)
            room.touch()
            return jsonify(build_state(room, pid))

        if action == "to_lobby":
            if pid != room.host_id:
                return err("로비로 돌아가기는 방장만 할 수 있어요.", 403, "not_host")
            room.engine = None
            room.status = "lobby"
            room.touch()
            return jsonify(build_state(room, pid))

        if room.engine is None:
            return err("지금은 게임 중이 아니에요.", 409, "no_game")
        tick_locked(room)
        ok, error = room.engine.apply(pid, action, payload)
        if not ok:
            msg = error if isinstance(error, str) else (error or {}).get("message", "할 수 없는 동작이에요.")
            return err(msg, 400, "invalid_action")
        room.touch()
        return jsonify(build_state(room, pid))


@app.post("/api/rooms/<code>/leave")
def api_leave(code):
    data = request.get_json(silent=True) or {}
    with COND:
        room, pid, e = auth_locked(code, data.get("token"))
        if e:
            return e
        # 게임 중에 나가면 그 판은 중단되고 방은 로비로 돌아간다 (남은 사람들이 계속 놀 수 있게)
        p = room.players.pop(pid)
        room.by_token.pop(p["token"], None)
        room.order.remove(pid)
        if not room.players:
            ROOMS.pop(room.code, None)
            return jsonify({"ok": True, "left": True, "room_deleted": True})
        if room.host_id == pid:
            room.host_id = room.order[0]
        if room.engine is not None:
            room.engine = None
            room.engine_options = None
            room.status = "lobby"
        room.touch()
        return jsonify({"ok": True, "left": True, "code": room.code, "host_id": room.host_id})


@app.get("/api/rooms/<code>/state")
def api_state(code):
    token = request.args.get("token", "")
    with COND:
        room, pid, e = auth_locked(code, token)
        if e:
            return e
        tick_locked(room)
        return jsonify(build_state(room, pid))


@app.get("/api/rooms/<code>/stream")
def api_stream(code):
    """SSE: 상태가 바뀔 때마다 state 이벤트, 15초마다 핑. 10분 뒤에는 재연결을 유도한다."""
    code = code.upper()
    token = request.args.get("token", "")
    with LOCK:
        room, pid, e = auth_locked(code, token)
        if e:
            body, status = e
            return body, status

    def gen():
        last = None
        last_ping = time.time()
        started = time.time()
        try:
            while time.time() - started < STREAM_MAX_SECONDS:
                payload = None
                with COND:
                    room2 = ROOMS.get(code)
                    if room2 is None or token not in room2.by_token:
                        break
                    tick_locked(room2)
                    if room2.version != last:
                        payload = build_state(room2, pid)
                        last = room2.version
                    else:
                        wait = max(0.2, HEARTBEAT_SECONDS - (time.time() - last_ping))
                        eng = room2.engine
                        ti = getattr(eng, "tick_interval", None) if eng is not None else None
                        if ti:
                            wait = min(wait, float(ti))
                        COND.wait(timeout=wait)
                if payload is not None:
                    yield "event: state\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
                    last_ping = time.time()
                elif time.time() - last_ping >= HEARTBEAT_SECONDS:
                    yield ": ping\n\n"
                    last_ping = time.time()
            yield "event: reconnect\ndata: {}\n\n"
        except GeneratorExit:
            raise

    resp = Response(gen(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache, no-transform"
    resp.headers["X-Accel-Buffering"] = "no"
    resp.headers["Connection"] = "keep-alive"
    return resp


@app.errorhandler(404)
def handle_404(_e):
    if request.path.startswith("/api/"):
        return err("찾을 수 없어요.", 404)
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.errorhandler(500)
def handle_500(_e):
    return err("서버 오류가 났어요. 잠시 뒤 다시 시도해 주세요.", 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, threaded=True, debug=False)
