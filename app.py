try:
    import eventlet
    eventlet.monkey_patch()
except ImportError:
    pass

import os
import random
import string
import time

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
socketio = SocketIO(app, cors_allowed_origins="*")

# Spectrum categories: (low endpoint at 1, high endpoint at 100, subject).
CATEGORIES = [
    ("Cold", "Hot", "foods"),
    ("Bland", "Spicy", "foods"),
    ("Sweet", "Savory", "foods"),
    ("Cheap", "Expensive", "foods"),
    ("Healthy", "Unhealthy", "foods"),
    ("Common", "Exotic", "fruits"),
    ("Light", "Heavy", "meals"),
    ("Liquid", "Solid", "foods"),
    ("Boring", "Exciting", "movies"),
    ("Sad", "Happy", "movies"),
    ("Scary", "Wholesome", "movies"),
    ("Underrated", "Overrated", "movies"),
    ("Short", "Long", "movies"),
    ("Old", "New", "movies"),
    ("Realistic", "Fantasy", "movies"),
    ("Indie", "Blockbuster", "movies"),
    ("Quiet", "Loud", "animals"),
    ("Cute", "Scary", "animals"),
    ("Small", "Big", "animals"),
    ("Domestic", "Wild", "animals"),
    ("Slow", "Fast", "animals"),
    ("Friendly", "Dangerous", "animals"),
    ("Common", "Rare", "animals"),
    ("Easy", "Hard", "video games"),
    ("Casual", "Hardcore", "video games"),
    ("Short", "Long", "video games"),
    ("Old", "New", "video games"),
    ("Single-player", "Multiplayer", "video games"),
    ("Indie", "AAA", "video games"),
    ("Calm", "Energetic", "songs"),
    ("Sad", "Happy", "songs"),
    ("Old", "New", "songs"),
    ("Underrated", "Overrated", "songs"),
    ("Acoustic", "Electronic", "music"),
    ("Boring", "Exciting", "sports"),
    ("Easy", "Hard", "sports"),
    ("Indoor", "Outdoor", "sports"),
    ("Solo", "Team", "sports"),
    ("Safe", "Dangerous", "sports"),
    ("Boring", "Exciting", "cities"),
    ("Cheap", "Expensive", "cities"),
    ("Cold", "Hot", "places to live"),
    ("Safe", "Dangerous", "countries"),
    ("Touristy", "Off-the-beaten-path", "vacation spots"),
    ("Useless", "Useful", "everyday objects"),
    ("Useless", "Useful", "apps"),
    ("Cheap", "Expensive", "things to own"),
    ("Common", "Rare", "Pokemon"),
    ("Weak", "Strong", "superheroes"),
    ("Hero", "Villain", "Disney characters"),
    ("Relaxing", "Stressful", "activities"),
    ("Fun", "Boring", "chores"),
    ("Easy", "Hard", "hobbies"),
    ("Solo", "Social", "activities"),
    ("Ugly", "Beautiful", "architecture"),
    ("Modern", "Classic", "fashion"),
    ("Mild", "Strong", "alcoholic drinks"),
    ("Cheap", "Fancy", "restaurants"),
    ("Healthy", "Unhealthy", "drinks"),
    ("Old", "New", "tech"),
    ("Simple", "Complex", "websites"),
    ("Easy", "Hard", "school subjects"),
    ("Useless", "Useful", "school subjects"),
    ("Boring", "Interesting", "school subjects"),
    ("Cool", "Warm", "colors"),
    ("Dull", "Vibrant", "colors"),
    ("Worst", "Best", "holidays"),
    ("Bad", "Good", "smells"),
    ("Quiet", "Loud", "noises"),
    ("Mild", "Intense", "emotions"),
    ("Casual", "Formal", "clothing"),
    ("Cheap", "Expensive", "cars"),
    ("Slow", "Fast", "cars"),
    ("Calm", "Chaotic", "vibes"),
    ("Common", "Weird", "names"),
    ("Boring", "Cool", "jobs"),
    ("Underpaid", "Overpaid", "jobs"),
    ("Easy", "Hard", "jobs"),
    ("Tame", "Wild", "parties"),
    ("Healthy", "Junk", "snacks"),
    ("Boring", "Wild", "vacations"),
    ("Useless", "Essential", "skills"),
    ("Beginner", "Pro", "skills"),
    ("Annoying", "Pleasant", "sounds"),
    ("Lame", "Cool", "superpowers"),
    ("Mild", "Brutal", "punishments"),
    ("Stupid", "Genius", "inventions"),
    ("Boring", "Spicy", "conversation topics"),
    ("Easy", "Hard", "puzzles"),
    ("Plain", "Fancy", "weddings"),
    ("Cozy", "Stuffy", "rooms"),
    ("Embarrassing", "Impressive", "talents"),
    ("Lazy", "Productive", "weekends"),
    ("Common", "Obscure", "facts"),
    ("Predictable", "Random", "people"),
    ("Easy", "Hard", "decisions"),
]


DEFAULT_SCORING = {"exact": 5, "within5": 4, "within10": 3, "within15": 2, "within20": 1}


# rooms[code] = full game state. See create_room for shape.
rooms = {}


def new_room_code():
    while True:
        code = "".join(random.choices(string.ascii_uppercase, k=4))
        if code not in rooms:
            return code


def compute_points(actual, guess, scoring):
    diff = abs(actual - guess)
    if diff == 0:
        return scoring["exact"]
    if diff <= 5:
        return scoring["within5"]
    if diff <= 10:
        return scoring["within10"]
    if diff <= 15:
        return scoring["within15"]
    if diff <= 20:
        return scoring["within20"]
    return 0


def player_view(room, sid):
    """List of {sid, name, score, is_clue_giver, connected} for the lobby/scoreboard."""
    cg = room["current_clue_giver_sid"]
    out = []
    for psid in room["player_order"]:
        p = room["players"].get(psid)
        if not p:
            continue
        out.append({
            "sid": psid,
            "name": p["name"],
            "score": p["score"],
            "is_clue_giver": psid == cg,
            "is_you": psid == sid,
            "is_host": psid == room["host_sid"],
            "connected": p.get("connected", True),
        })
    return out


def state_for(code, sid):
    r = rooms.get(code)
    if not r:
        return None
    is_clue_giver = sid == r["current_clue_giver_sid"]
    base = {
        "code": code,
        "phase": r["phase"],
        "settings": r["settings"],
        "round_num": r["current_round"],
        "max_rounds": r["settings"]["rounds"],
        "target_score": r["settings"]["target_score"],
        "players": player_view(r, sid),
        "you_are_host": sid == r["host_sid"],
        "you_are_clue_giver": is_clue_giver,
        "category": r["current_category"],
        "clue": r["current_clue"],
        "you_guessed": sid in r["guesses"],
        "guess_count": len(r["guesses"]),
        "guesser_count": sum(1 for psid in r["player_order"]
                             if psid != r["current_clue_giver_sid"]
                             and r["players"].get(psid, {}).get("connected", True)),
        "round_history": r["round_history"],
        "winners": r.get("winners", []),
    }
    # Clue giver sees the secret number during clue phase; everyone sees it on reveal/end.
    if r["phase"] in ("reveal", "ended"):
        base["actual_number"] = r["current_number"]
        base["round_result"] = r.get("round_result")
    elif is_clue_giver and r["phase"] in ("clue", "guess"):
        base["actual_number"] = r["current_number"]
    return base


def broadcast(code):
    r = rooms.get(code)
    if not r:
        return
    for psid in list(r["players"].keys()):
        if r["players"][psid].get("connected", True):
            socketio.emit("state", state_for(code, psid), to=psid)


def pick_clue_giver(room):
    """Determine clue-giver based on mode."""
    if room["settings"]["mode"] == "fixed":
        return room["settings"]["fixed_clue_giver_sid"]
    # Rotating: cycle through player_order by round index.
    order = room["player_order"]
    if not order:
        return None
    idx = (room["current_round"] - 1) % len(order)
    return order[idx]


def start_next_round(code):
    r = rooms.get(code)
    if not r:
        return
    # Check end conditions before starting another round.
    high_score = max((p["score"] for p in r["players"].values()), default=0)
    rounds_done = r["current_round"]
    target = r["settings"]["target_score"]
    max_rounds = r["settings"]["rounds"]
    if rounds_done >= max_rounds or high_score >= target:
        end_game(code)
        return
    r["current_round"] = rounds_done + 1
    r["current_clue_giver_sid"] = pick_clue_giver(r)
    r["current_number"] = random.randint(1, 100)
    r["current_category"] = None
    r["current_clue"] = None
    r["guesses"] = {}
    r["round_result"] = None
    r["phase"] = "category"
    broadcast(code)


def end_game(code):
    r = rooms.get(code)
    if not r:
        return
    if not r["players"]:
        return
    best = max(p["score"] for p in r["players"].values())
    r["winners"] = [r["players"][psid]["name"] for psid in r["player_order"]
                    if r["players"][psid]["score"] == best]
    r["phase"] = "ended"
    broadcast(code)


@app.route("/")
def index():
    return render_template("index.html")


# ---------- SocketIO events ----------

@socketio.on("create_room")
def on_create_room(data):
    name = (data.get("name") or "").strip()[:24]
    rounds = int(data.get("rounds") or 4)
    target = int(data.get("target_score") or 10)
    mode = data.get("mode") or "rotating"
    scoring = data.get("scoring") or {}
    if mode not in ("rotating", "fixed"):
        mode = "rotating"
    if not name:
        emit("error_msg", {"message": "Enter your name."})
        return
    final_scoring = dict(DEFAULT_SCORING)
    for key in DEFAULT_SCORING:
        try:
            val = int(scoring.get(key, DEFAULT_SCORING[key]))
            final_scoring[key] = max(0, val)
        except (TypeError, ValueError):
            pass
    code = new_room_code()
    sid = request.sid
    rooms[code] = {
        "host_sid": sid,
        "players": {sid: {"name": name, "score": 0, "connected": True}},
        "player_order": [sid],
        "settings": {
            "mode": mode,
            "rounds": max(1, min(rounds, 50)),
            "target_score": max(1, min(target, 200)),
            "scoring": final_scoring,
            "fixed_clue_giver_sid": sid if mode == "fixed" else None,
        },
        "current_round": 0,
        "phase": "lobby",
        "current_clue_giver_sid": None,
        "current_number": None,
        "current_category": None,
        "current_clue": None,
        "guesses": {},
        "round_history": [],
        "round_result": None,
        "winners": [],
    }
    join_room(code)
    emit("room_created", {"code": code})
    broadcast(code)


@socketio.on("join_room_code")
def on_join_room_code(data):
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()[:24]
    if not name:
        emit("error_msg", {"message": "Enter your name."})
        return
    r = rooms.get(code)
    if not r:
        emit("error_msg", {"message": "Room not found."})
        return
    if r["phase"] != "lobby":
        emit("error_msg", {"message": "Game already in progress."})
        return
    sid = request.sid
    if sid not in r["players"]:
        if len(r["player_order"]) >= 8:
            emit("error_msg", {"message": "Room is full (8 max)."})
            return
        r["players"][sid] = {"name": name, "score": 0, "connected": True}
        r["player_order"].append(sid)
    join_room(code)
    emit("joined", {"code": code})
    broadcast(code)


@socketio.on("update_settings")
def on_update_settings(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["host_sid"] != request.sid or r["phase"] != "lobby":
        return
    s = r["settings"]
    if "mode" in data and data["mode"] in ("rotating", "fixed"):
        s["mode"] = data["mode"]
        if s["mode"] == "fixed" and not s.get("fixed_clue_giver_sid"):
            s["fixed_clue_giver_sid"] = r["host_sid"]
    if "fixed_clue_giver_sid" in data:
        target = data["fixed_clue_giver_sid"]
        if target in r["players"]:
            s["fixed_clue_giver_sid"] = target
    if "rounds" in data:
        try:
            s["rounds"] = max(1, min(int(data["rounds"]), 50))
        except (TypeError, ValueError):
            pass
    if "target_score" in data:
        try:
            s["target_score"] = max(1, min(int(data["target_score"]), 200))
        except (TypeError, ValueError):
            pass
    if "scoring" in data and isinstance(data["scoring"], dict):
        for key in DEFAULT_SCORING:
            if key in data["scoring"]:
                try:
                    s["scoring"][key] = max(0, int(data["scoring"][key]))
                except (TypeError, ValueError):
                    pass
    broadcast(code)


@socketio.on("start_game")
def on_start_game(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["host_sid"] != request.sid or r["phase"] != "lobby":
        return
    if len(r["player_order"]) < 2:
        emit("error_msg", {"message": "Need at least 2 players."})
        return
    if r["settings"]["mode"] == "fixed":
        cg = r["settings"].get("fixed_clue_giver_sid")
        if cg not in r["players"]:
            r["settings"]["fixed_clue_giver_sid"] = r["host_sid"]
    # Reset scores in case of replay.
    for p in r["players"].values():
        p["score"] = 0
    r["round_history"] = []
    r["winners"] = []
    r["current_round"] = 0
    start_next_round(code)


@socketio.on("pick_random_category")
def on_pick_random_category(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["phase"] != "category" or request.sid != r["current_clue_giver_sid"]:
        return
    low, high, subject = random.choice(CATEGORIES)
    r["current_category"] = {"low": low, "high": high, "subject": subject}
    broadcast(code)


@socketio.on("set_custom_category")
def on_set_custom_category(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["phase"] != "category" or request.sid != r["current_clue_giver_sid"]:
        return
    low = (data.get("low") or "").strip()[:30]
    high = (data.get("high") or "").strip()[:30]
    subject = (data.get("subject") or "").strip()[:40]
    if not (low and high and subject):
        emit("error_msg", {"message": "Fill in all three fields."})
        return
    r["current_category"] = {"low": low, "high": high, "subject": subject}
    broadcast(code)


@socketio.on("confirm_category")
def on_confirm_category(data):
    """Clue-giver locks in the displayed category and moves to clue phase."""
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["phase"] != "category" or request.sid != r["current_clue_giver_sid"]:
        return
    if not r["current_category"]:
        emit("error_msg", {"message": "Pick a category first."})
        return
    r["phase"] = "clue"
    broadcast(code)


@socketio.on("submit_clue")
def on_submit_clue(data):
    code = (data.get("code") or "").strip().upper()
    text = (data.get("text") or "").strip()[:120]
    r = rooms.get(code)
    if not r or r["phase"] != "clue" or request.sid != r["current_clue_giver_sid"]:
        return
    if not text:
        emit("error_msg", {"message": "Type a clue."})
        return
    r["current_clue"] = text
    r["phase"] = "guess"
    broadcast(code)


@socketio.on("submit_guess")
def on_submit_guess(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["phase"] != "guess":
        return
    sid = request.sid
    if sid == r["current_clue_giver_sid"] or sid not in r["players"]:
        return
    try:
        guess = int(data.get("guess"))
    except (TypeError, ValueError):
        return
    guess = max(1, min(100, guess))
    r["guesses"][sid] = guess
    # If every connected non-clue-giver has guessed, reveal.
    expected = [psid for psid in r["player_order"]
                if psid != r["current_clue_giver_sid"]
                and r["players"].get(psid, {}).get("connected", True)]
    if all(psid in r["guesses"] for psid in expected):
        do_reveal(code)
    else:
        broadcast(code)


def do_reveal(code):
    r = rooms.get(code)
    if not r:
        return
    actual = r["current_number"]
    scoring = r["settings"]["scoring"]
    per_player = []
    for psid, guess in r["guesses"].items():
        pts = compute_points(actual, guess, scoring)
        r["players"][psid]["score"] += pts
        per_player.append({
            "sid": psid,
            "name": r["players"][psid]["name"],
            "guess": guess,
            "points": pts,
        })
    per_player.sort(key=lambda x: x["points"], reverse=True)
    cg_sid = r["current_clue_giver_sid"]
    r["round_result"] = {
        "round_num": r["current_round"],
        "category": r["current_category"],
        "clue": r["current_clue"],
        "actual": actual,
        "clue_giver_name": r["players"].get(cg_sid, {}).get("name", "?"),
        "results": per_player,
    }
    r["round_history"].append(r["round_result"])
    r["phase"] = "reveal"
    broadcast(code)


@socketio.on("next_round")
def on_next_round(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["host_sid"] != request.sid or r["phase"] != "reveal":
        return
    start_next_round(code)


@socketio.on("play_again")
def on_play_again(data):
    code = (data.get("code") or "").strip().upper()
    r = rooms.get(code)
    if not r or r["host_sid"] != request.sid or r["phase"] != "ended":
        return
    for p in r["players"].values():
        p["score"] = 0
    r["current_round"] = 0
    r["phase"] = "lobby"
    r["round_history"] = []
    r["winners"] = []
    r["current_clue_giver_sid"] = None
    r["current_category"] = None
    r["current_clue"] = None
    r["guesses"] = {}
    r["round_result"] = None
    broadcast(code)


@socketio.on("disconnect")
def on_disconnect():
    sid = request.sid
    for code, r in list(rooms.items()):
        if sid not in r["players"]:
            continue
        # If the host leaves, close the room entirely.
        if sid == r["host_sid"]:
            for psid in list(r["players"].keys()):
                if psid != sid and r["players"][psid].get("connected", True):
                    socketio.emit("error_msg", {"message": "Host left. Room closed."}, to=psid)
            rooms.pop(code, None)
            continue
        # Non-host leaves: mark disconnected, drop from order if still in lobby.
        r["players"][sid]["connected"] = False
        if r["phase"] == "lobby":
            r["players"].pop(sid, None)
            r["player_order"] = [p for p in r["player_order"] if p != sid]
        # If the disconnected player was the clue-giver mid-round, end the round with no scoring.
        if r["phase"] in ("category", "clue", "guess") and sid == r["current_clue_giver_sid"]:
            r["round_result"] = {
                "round_num": r["current_round"],
                "category": r["current_category"],
                "clue": r["current_clue"],
                "actual": r["current_number"],
                "clue_giver_name": r["players"].get(sid, {}).get("name", "?"),
                "results": [],
                "aborted": True,
            }
            r["round_history"].append(r["round_result"])
            r["phase"] = "reveal"
        # If everyone else has guessed, trigger reveal.
        elif r["phase"] == "guess":
            expected = [psid for psid in r["player_order"]
                        if psid != r["current_clue_giver_sid"]
                        and r["players"].get(psid, {}).get("connected", True)]
            if expected and all(psid in r["guesses"] for psid in expected):
                do_reveal(code)
                continue
        broadcast(code)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5070))
    socketio.run(app, host="0.0.0.0", port=port, debug=True)
