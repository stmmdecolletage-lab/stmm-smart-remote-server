
from flask import Flask, request, jsonify
import sqlite3
from datetime import datetime

app = Flask(__name__)

DB_NAME = "stmm_remote.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS remotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS buttons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            remote_id INTEGER NOT NULL,
            button_name TEXT NOT NULL,
            protocol TEXT,
            code TEXT,
            bits INTEGER,
            raw_data TEXT,
            FOREIGN KEY(remote_id) REFERENCES remotes(id)
        )
    """)
    conn.commit()
    conn.close()

@app.route("/")
def home():
    return """
    <h1>STMM SMART REMOTE</h1>
    <p>Server is running!</p>
    <p>Database is ready.</p>
    """

@app.route("/api/remotes", methods=["GET"])
def get_remotes():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM remotes ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])

@app.route("/api/remotes", methods=["POST"])
def add_remote():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()

    if not name:
        return jsonify({"error": "Remote name required"}), 400

    conn = get_db()
    cur = conn.execute(
        "INSERT INTO remotes (name, created_at) VALUES (?, ?)",
        (name, datetime.utcnow().isoformat())
    )
    conn.commit()
    remote_id = cur.lastrowid
    conn.close()

    return jsonify({"status": "saved", "id": remote_id}), 201

@app.route("/api/buttons", methods=["POST"])
def save_button():
    data = request.get_json(silent=True) or {}

    remote_id = data.get("remote_id")
    button_name = data.get("button_name")
    protocol = data.get("protocol")
    code = data.get("code")
    bits = data.get("bits")
    raw_data = data.get("raw_data")

    if not remote_id or not button_name:
        return jsonify({"error": "remote_id and button_name required"}), 400

    conn = get_db()

    remote = conn.execute(
        "SELECT id FROM remotes WHERE id = ?", (remote_id,)
    ).fetchone()

    if not remote:
        conn.close()
        return jsonify({"error": "Remote not found"}), 404

    conn.execute("""
        INSERT INTO buttons
        (remote_id, button_name, protocol, code, bits, raw_data)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (remote_id, button_name, protocol, code, bits, raw_data))

    conn.commit()
    conn.close()

    return jsonify({"status": "button saved"})

@app.route("/api/remotes/<int:remote_id>/buttons", methods=["GET"])
def get_buttons(remote_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM buttons WHERE remote_id = ? ORDER BY id",
        (remote_id,)
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
