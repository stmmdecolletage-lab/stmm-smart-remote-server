from flask import Flask, request, jsonify, Response
import sqlite3
import os
import json
from datetime import datetime, timezone

app = Flask(__name__)
DB_PATH = os.environ.get("DATABASE_PATH", "stmm_remote.db")
DEVICE_ID = "STMM-ESP8266-01"

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS remotes (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      device_id TEXT NOT NULL DEFAULT 'STMM-ESP8266-01',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS buttons (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      remote_id INTEGER NOT NULL,
      page INTEGER NOT NULL,
      button_index INTEGER NOT NULL,
      name TEXT NOT NULL,
      protocol TEXT DEFAULT '',
      code TEXT DEFAULT '',
      bits INTEGER DEFAULT 0,
      updated_at TEXT NOT NULL,
      UNIQUE(remote_id, page, button_index)
    );
    CREATE TABLE IF NOT EXISTS commands (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      device_id TEXT NOT NULL,
      remote_id INTEGER NOT NULL,
      page INTEGER NOT NULL,
      button_index INTEGER NOT NULL,
      action TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending',
      created_at TEXT NOT NULL,
      result TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS devices (
      device_id TEXT PRIMARY KEY,
      last_seen TEXT NOT NULL,
      ip TEXT DEFAULT ''
    );
    """)
    row = con.execute("SELECT id FROM remotes LIMIT 1").fetchone()
    if not row:
        cur = con.execute(
            "INSERT INTO remotes(name,device_id,created_at) VALUES(?,?,?)",
            ("STMM SMART REMOTE", DEVICE_ID, now()))
        remote_id = cur.lastrowid
        names = ["POWER","UP","VOL_PLUS","LEFT","OK","RIGHT","VOL_MINUS","DOWN","EXIT"]
        for p in range(1, 5):
            for b, name in enumerate(names):
                con.execute("""INSERT OR IGNORE INTO buttons
                    (remote_id,page,button_index,name,protocol,code,bits,updated_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (remote_id,p,b,name,"","",0,now()))
    con.commit()
    con.close()

init_db()

PAGE = r"""<!doctype html>
<html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>STMM SMART REMOTE</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#071426;color:#fff;font-family:Arial;text-align:center}
header{background:#102c4d;padding:18px;color:#35baff;font-size:22px;font-weight:bold}
.status{padding:12px;color:#42e6a4}.tabs{display:flex;justify-content:center;flex-wrap:wrap;gap:7px;padding:10px}
button{cursor:pointer}.tabs button{background:#183858;color:white;border:1px solid #2875a8;padding:12px 17px;border-radius:9px}
.tabs button.active{background:#087cc1}.remote{width: min(92vw,340px);margin:20px auto;padding:20px;background:#10243b;border:1px solid #22618b;border-radius:22px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.key{height:65px;border:1px solid #279bdc;border-radius:14px;background:#153b5e;color:white;font-size:13px;font-weight:bold}
.key.selected{border:2px solid #36e5ff;background:#087cc1}.actions{margin:15px auto;display:flex;justify-content:center;gap:8px;flex-wrap:wrap}
.actions button{padding:13px 15px;border:0;border-radius:9px;color:white;font-weight:bold}.send{background:#087cc1}.learn{background:#16865c}.change{background:#a36b13}
#message{color:#42e6a4;min-height:25px;padding-top:8px}
</style></head><body><header>STMM SMART REMOTE</header>
<div class="status" id="status">Connecting to STMM Cloud...</div>
<div class="tabs"><button onclick="changePage(1)" id="tab1">PAGE 1</button><button onclick="changePage(2)" id="tab2">PAGE 2</button><button onclick="changePage(3)" id="tab3">PAGE 3</button><button onclick="changePage(4)" id="tab4">PAGE 4</button></div>
<div class="remote"><div class="grid" id="buttons"></div>
<div class="actions"><button class="send" onclick="action('send')">SEND</button><button class="learn" onclick="action('learn')">LEARN</button><button class="change" onclick="action('change')">CHANGE</button></div><div id="message"></div></div>
<script>
const names=["POWER","UP","VOL +","LEFT","OK","RIGHT","VOL -","DOWN","EXIT"];
let page=1,selected=0;
function build(){let h="";names.forEach((n,i)=>h+=`<button class="key ${selected===i?'selected':''}" onclick="selectButton(${i})">${n}</button>`);document.getElementById('buttons').innerHTML=h;for(let i=1;i<=4;i++)document.getElementById('tab'+i).classList.toggle('active',i===page)}
function changePage(p){page=p;selected=0;build()}
function selectButton(i){selected=i;build()}
async function action(a){let m=document.getElementById('message');m.innerText='Sending...';try{let r=await fetch('/api/commands',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({device_id:'STMM-ESP8266-01',remote_id:1,page:page,button:selected,action:a})});let d=await r.json();m.innerText=d.message||d.error||'Request sent';}catch(e){m.innerText='Cloud connection error'}}
async function status(){try{let r=await fetch('/api/esp/status');let d=await r.json();document.getElementById('status').innerText='CLOUD: ONLINE | ESP: '+d.status;}catch(e){document.getElementById('status').innerText='CLOUD: CONNECTION ERROR'}}
build();status();setInterval(status,5000);
</script></body></html>"""

@app.get("/")
def home():
    return Response(PAGE, mimetype="text/html")

@app.get("/api/esp/status")
def esp_status():
    con = db()
    row = con.execute("SELECT last_seen FROM devices WHERE device_id=?", (DEVICE_ID,)).fetchone()
    con.close()
    if not row:
        return jsonify(status="OFFLINE", last_seen=None)
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(row["last_seen"])).total_seconds()
    except Exception:
        age = 999999
    return jsonify(status="ONLINE" if age < 60 else "OFFLINE",
                   last_seen=row["last_seen"], seconds_since_last_seen=int(age))

@app.post("/api/esp/heartbeat")
def heartbeat():
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id", DEVICE_ID)
    con = db()
    con.execute("""INSERT INTO devices(device_id,last_seen,ip) VALUES(?,?,?)
      ON CONFLICT(device_id) DO UPDATE SET last_seen=excluded.last_seen,ip=excluded.ip""",
      (device_id, now(), request.headers.get("X-Forwarded-For", request.remote_addr or "")))
    con.commit()
    con.close()
    return jsonify(status="received", server_time=now())

@app.post("/api/commands")
def create_command():
    data = request.get_json(silent=True) or {}
    try:
        remote_id = int(data.get("remote_id", 1))
        page = int(data["page"])
        button = int(data["button"])
        action = str(data["action"]).lower()
        device_id = str(data.get("device_id", DEVICE_ID))
    except Exception:
        return jsonify(error="Invalid command data"), 400
    if page not in range(1,5) or button not in range(0,9) or action not in ("send","learn","change"):
        return jsonify(error="Invalid page, button or action"), 400
    con = db()
    cur = con.execute("""INSERT INTO commands(device_id,remote_id,page,button_index,action,status,created_at)
                         VALUES(?,?,?,?,?,'pending',?)""",
                      (device_id,remote_id,page,button,action,now()))
    command_id = cur.lastrowid
    con.commit()
    con.close()
    return jsonify(status="queued", command_id=command_id,
                   message=("Command queued: "+action.upper()))

@app.get("/api/commands/next")
def next_command():
    device_id = request.args.get("device_id", DEVICE_ID)
    con = db()
    row = con.execute("""SELECT * FROM commands WHERE device_id=? AND status='pending'
                         ORDER BY id LIMIT 1""", (device_id,)).fetchone()
    if not row:
        con.close()
        return jsonify(command=None)
    con.execute("UPDATE commands SET status='delivered' WHERE id=?", (row["id"],))
    con.commit()
    result = dict(row)
    con.close()
    return jsonify(command={"id":result["id"],"remote_id":result["remote_id"],
      "page":result["page"],"button":result["button_index"],"action":result["action"]})

@app.post("/api/commands/ack")
def ack_command():
    data = request.get_json(silent=True) or {}
    command_id = data.get("id")
    result = str(data.get("result","done"))
    con = db()
    con.execute("UPDATE commands SET status='done',result=? WHERE id=?", (result,command_id))
    con.commit()
    con.close()
    return jsonify(status="ok")

@app.get("/api/remotes")
def get_remotes():
    con=db()
    rows=con.execute("SELECT * FROM remotes ORDER BY id").fetchall()
    con.close()
    return jsonify([dict(x) for x in rows])

@app.post("/api/remotes")
def add_remote():
    data=request.get_json(silent=True) or {}
    name=str(data.get("name","STMM Remote"))
    con=db()
    cur=con.execute("INSERT INTO remotes(name,device_id,created_at) VALUES(?,?,?)",(name,DEVICE_ID,now()))
    rid=cur.lastrowid
    names=["POWER","UP","VOL_PLUS","LEFT","OK","RIGHT","VOL_MINUS","DOWN","EXIT"]
    for p in range(1,5):
        for b,n in enumerate(names):
            con.execute("""INSERT INTO buttons(remote_id,page,button_index,name,updated_at)
              VALUES(?,?,?,?,?)""",(rid,p,b,n,now()))
    con.commit();con.close()
    return jsonify(id=rid,name=name),201

@app.get("/api/remotes/<int:remote_id>/buttons")
def get_buttons(remote_id):
    con=db()
    rows=con.execute("""SELECT page,button_index,name,protocol,code,bits FROM buttons
                         WHERE remote_id=? ORDER BY page,button_index""",(remote_id,)).fetchall()
    con.close()
    return jsonify([dict(x) for x in rows])

@app.post("/api/buttons")
def save_button():
    data=request.get_json(silent=True) or {}
    try:
        remote_id=int(data.get("remote_id",1)); page=int(data["page"])
        button=int(data["button"]); protocol=str(data["protocol"])
        code=str(data["code"]); bits=int(data["bits"])
    except Exception:
        return jsonify(error="Invalid button data"),400
    if page not in range(1,5) or button not in range(0,9):
        return jsonify(error="Invalid page/button"),400
    con=db()
    con.execute("""INSERT INTO buttons(remote_id,page,button_index,name,protocol,code,bits,updated_at)
      VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(remote_id,page,button_index) DO UPDATE SET
      protocol=excluded.protocol,code=excluded.code,bits=excluded.bits,updated_at=excluded.updated_at""",
      (remote_id,page,button,"BUTTON_"+str(button),protocol,code,bits,now()))
    con.commit();con.close()
    return jsonify(status="saved")

@app.get("/health")
def health():
    return jsonify(status="ok")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)))
