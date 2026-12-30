import os, sqlite3
from datetime import date, timedelta
from flask import Flask, g, jsonify, request

app = Flask(__name__)
app.config["DB"] = os.path.join(os.path.dirname(__file__), "travai.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms(id INTEGER PRIMARY KEY, number TEXT UNIQUE, type TEXT,
 rate REAL, min_rate REAL, max_rate REAL, status TEXT DEFAULT 'ready');
CREATE TABLE IF NOT EXISTS reservations(id INTEGER PRIMARY KEY, guest TEXT, email TEXT,
 room_id INTEGER REFERENCES rooms(id), check_in TEXT, check_out TEXT, rate REAL,
 channel TEXT, status TEXT DEFAULT 'booked');
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, room_id INTEGER, title TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY, name TEXT UNIQUE, commission REAL, stop_sell INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS loyalty(email TEXT PRIMARY KEY, points INTEGER DEFAULT 0);
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB"])
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

def rows(sql, *a): return [dict(r) for r in db().execute(sql, a)]
def one(sql, *a): return db().execute(sql, a).fetchone()
def fail(msg, code=400): return jsonify(error=msg), code

def init_db():
    with app.app_context():
        c = db(); c.executescript(SCHEMA)
        if not one("SELECT 1 FROM rooms"):
            c.executemany("INSERT INTO rooms(number,type,rate,min_rate,max_rate) VALUES(?,?,?,?,?)",
                [("101","Standard",2500,2000,3500),("102","Standard",2500,2000,3500),
                 ("201","Deluxe",4000,3200,5500),("301","Suite",7000,5500,9500)])
            c.executemany("INSERT INTO channels(name,commission) VALUES(?,?)",
                [("Direct",0),("OTA",15),("Travel agent",10),("Corporate",5)])
        c.commit()

def parse_dates(a, b):
    try: i, o = date.fromisoformat(a), date.fromisoformat(b)
    except (ValueError, TypeError): return None
    return (i, o) if o > i else None

FREE = """SELECT * FROM rooms WHERE id NOT IN (SELECT room_id FROM reservations
 WHERE status IN ('booked','checked_in') AND check_in < ? AND check_out > ?) ORDER BY number"""

@app.get("/api/search")
def search():
    d = parse_dates(request.args.get("check_in"), request.args.get("check_out"))
    if not d: return fail("Check-out must be after check-in.")
    return jsonify(rows(FREE, d[1].isoformat(), d[0].isoformat()))

@app.get("/api/reservations")
def reservations():
    return jsonify(rows("SELECT r.*, m.number room FROM reservations r JOIN rooms m ON m.id=r.room_id ORDER BY r.id DESC"))

@app.post("/api/reservations")
def book():
    j = request.get_json(silent=True) or {}
    guest, email = str(j.get("guest","")).strip(), str(j.get("email","")).strip().lower()
    d = parse_dates(j.get("check_in"), j.get("check_out"))
    if not guest or "@" not in email: return fail("Enter a guest name and a valid email.")
    if not d: return fail("Check-out must be after check-in.")
    if d[0] < date.today(): return fail("Check-in can't be in the past.")
    ch = one("SELECT * FROM channels WHERE name=?", j.get("channel","Direct"))
    if not ch or ch["stop_sell"]: return fail("This channel is closed for sales.")
    c = db(); c.execute("BEGIN IMMEDIATE")   # lock so two requests can't take one room
    room = next((r for r in rows(FREE, d[1].isoformat(), d[0].isoformat()) if r["id"] == j.get("room_id")), None)
    if not room: c.rollback(); return fail("That room is not available for these dates.", 409)
    c.execute("INSERT INTO reservations(guest,email,room_id,check_in,check_out,rate,channel) VALUES(?,?,?,?,?,?,?)",
        (guest, email, room["id"], d[0].isoformat(), d[1].isoformat(), room["rate"], ch["name"]))
    c.commit()
    return jsonify(ok=True), 201

@app.post("/api/reservations/<int:rid>/<action>")
def move(rid, action):
    r = one("SELECT * FROM reservations WHERE id=?", rid)
    if not r: return fail("Reservation not found.", 404)
    c, today = db(), date.today().isoformat()
    need = {"checkin":("booked","checked_in"), "checkout":("checked_in","checked_out"), "cancel":("booked","cancelled")}
    if action not in need or r["status"] != need[action][0]: return fail("That action isn't allowed now.")
    if action == "checkin":
        if not r["check_in"] <= today < r["check_out"]: return fail("Check-in is only possible during the stay dates.")
        if one("SELECT status FROM rooms WHERE id=?", r["room_id"])["status"] != "ready":
            return fail("Room is not ready. Finish its housekeeping task first.")
        c.execute("UPDATE rooms SET status='occupied' WHERE id=?", (r["room_id"],))
    if action == "checkout":
        c.execute("UPDATE rooms SET status='dirty' WHERE id=?", (r["room_id"],))
        c.execute("INSERT INTO tasks(room_id,title) VALUES(?, 'Clean after checkout')", (r["room_id"],))
        nights = (date.fromisoformat(r["check_out"]) - date.fromisoformat(r["check_in"])).days
        c.execute("INSERT INTO loyalty VALUES(?,?) ON CONFLICT(email) DO UPDATE SET points=points+excluded.points",
                  (r["email"], int(r["rate"] * nights // 100)))
    c.execute("UPDATE reservations SET status=? WHERE id=?", (need[action][1], rid))
    c.commit()
    return jsonify(ok=True)

@app.get("/api/tasks")
def tasks():
    return jsonify(rows("SELECT t.*, m.number room FROM tasks t JOIN rooms m ON m.id=t.room_id ORDER BY t.status DESC, t.id DESC"))

@app.post("/api/tasks")
def add_task():
    j = request.get_json(silent=True) or {}
    title = str(j.get("title","")).strip()
    if not title or not one("SELECT 1 FROM rooms WHERE id=?", j.get("room_id")):
        return fail("Choose a room and describe the request.")
    db().execute("INSERT INTO tasks(room_id,title) VALUES(?,?)", (j["room_id"], title)); db().commit()
    return jsonify(ok=True), 201

@app.post("/api/tasks/<int:tid>/done")
def done(tid):
    t = one("SELECT * FROM tasks WHERE id=?", tid)
    if not t: return fail("Task not found.", 404)
    c = db(); c.execute("UPDATE tasks SET status='done' WHERE id=?", (tid,))
    if not one("SELECT 1 FROM tasks WHERE room_id=? AND status='open'", t["room_id"]):
        c.execute("UPDATE rooms SET status='ready' WHERE id=? AND status='dirty'", (t["room_id"],))
    c.commit()
    return jsonify(ok=True)

@app.get("/api/channels")
def channels():
    return jsonify(rows("""SELECT c.*, COUNT(r.id) bookings,
      COALESCE(SUM(r.rate*(julianday(r.check_out)-julianday(r.check_in))*(1-c.commission/100.0)),0) net
      FROM channels c LEFT JOIN reservations r ON r.channel=c.name AND r.status!='cancelled' GROUP BY c.id"""))

@app.post("/api/channels/<int:cid>/toggle")
def toggle(cid):
    db().execute("UPDATE channels SET stop_sell=1-stop_sell WHERE id=?", (cid,)); db().commit()
    return jsonify(ok=True)

@app.get("/api/dashboard")
def dashboard():
    t, n = date.today(), date.today() + timedelta(days=1)
    rooms = rows("SELECT * FROM rooms ORDER BY number")
    sold = rows("SELECT rate FROM reservations WHERE status IN ('booked','checked_in') AND check_in<=? AND check_out>?", t.isoformat(), t.isoformat())
    occ, rev = len(sold)/len(rooms), sum(s["rate"] for s in sold)
    for r in rooms:  # rule-based suggestion, kept within min/max guardrails
        r["suggested"] = round(min(r["max_rate"], max(r["min_rate"], r["rate"]*(1+(occ-0.5)*0.4))))
    return jsonify(occupancy=round(occ*100), adr=round(rev/len(sold)) if sold else 0,
                   revpar=round(rev/len(rooms)), rooms=rooms,
                   loyalty=rows("SELECT * FROM loyalty ORDER BY points DESC"))

@app.post("/api/rooms/<int:rid>/apply-rate")
def apply_rate(rid):
    j = request.get_json(silent=True) or {}
    r = one("SELECT * FROM rooms WHERE id=?", rid)
    v = j.get("rate")
    if not r or not isinstance(v,(int,float)) or not r["min_rate"] <= v <= r["max_rate"]:
        return fail("Rate is outside the allowed range.")
    db().execute("UPDATE rooms SET rate=? WHERE id=?", (v, rid)); db().commit()
    return jsonify(ok=True)

init_db()
if __name__ == "__main__":
    app.run(port=5000)
