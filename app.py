"""
CivicPulse — Smart Complaint System Backend
Flask + SQLite | Rule-Based Classification | Translation Support
Run: python app.py
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import hashlib
import re
import os
from datetime import datetime

# ── Optional: Google Translate (pip install googletrans==4.0.0rc1)
try:
    from googletrans import Translator
    translator = Translator()
    TRANSLATION_ENABLED = True
except ImportError:
    TRANSLATION_ENABLED = False

app = Flask(__name__)
CORS(app)  # Allow cross-origin requests from frontend

DB_PATH = "civicpulse.db"

# ════════════════════════════════════════
#  DATABASE SETUP
# ════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            name     TEXT    NOT NULL,
            email    TEXT    UNIQUE NOT NULL,
            password TEXT    NOT NULL,
            created_at TEXT  DEFAULT (datetime('now'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER,
            name        TEXT,
            complaint   TEXT NOT NULL,
            translated  TEXT,
            language    TEXT DEFAULT 'en',
            location    TEXT,
            department  TEXT,
            priority    TEXT DEFAULT 'Normal',
            status      TEXT DEFAULT 'Pending',
            photos      TEXT,
            created_at  TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Database initialized")

# ════════════════════════════════════════
#  UTILITY FUNCTIONS
# ════════════════════════════════════════

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def translate_to_english(text: str, src_lang: str) -> str:
    """Translate complaint text to English for classification."""
    if not TRANSLATION_ENABLED or src_lang == "en":
        return text
    try:
        result = translator.translate(text, src=src_lang, dest="en")
        return result.text
    except Exception as e:
        print(f"Translation error: {e}")
        return text  # fallback: original text

# ────────────────────────────────────────
#  RULE-BASED CLASSIFIER
# ────────────────────────────────────────

DEPARTMENT_RULES = {
    "Law Enforcement": [
        r"police", r"crime", r"theft", r"robbery", r"murder", r"assault",
        r"harassment", r"illegal", r"drug", r"violence", r"fir", r"stolen",
        r"security", r"threat", r"molest", r"kidnap", r"fraud", r"scam",
    ],
    "Municipal Services": [
        r"road", r"pothole", r"garbage", r"trash", r"waste", r"drain",
        r"sewage", r"water\s*supply", r"leakage", r"streetlight", r"street light",
        r"park", r"footpath", r"pavement", r"encroachment", r"noise",
        r"construction", r"building", r"broken", r"maintenance",
    ],
    "Electricity Department": [
        r"electricity", r"power\s*cut", r"power\s*outage", r"light\s*gone",
        r"voltage", r"transformer", r"electric", r"wire", r"meter",
        r"bill\s*issue", r"no\s*power", r"blackout",
    ],
    "Water Department": [
        r"water", r"tap", r"pipeline", r"supply\s*cut", r"contaminated",
        r"dirty\s*water", r"no\s*water", r"water\s*board",
    ],
    "Health Department": [
        r"hospital", r"doctor", r"medical", r"health", r"clinic",
        r"medicine", r"ambulance", r"disease", r"sanitation",
        r"mosquito", r"dengue", r"malaria", r"vaccination",
    ],
    "Education Department": [
        r"school", r"college", r"university", r"teacher", r"professor",
        r"student", r"education", r"exam", r"fee", r"admission",
        r"scholarship", r"library", r"wifi", r"hostel", r"campus",
    ],
    "Transport Department": [
        r"bus", r"traffic", r"transport", r"auto", r"taxi", r"metro",
        r"train", r"railway", r"parking", r"signal", r"accident",
        r"overcharging", r"route",
    ],
    "Revenue / Tax Department": [
        r"tax", r"property", r"land", r"revenue", r"ration", r"subsidy",
        r"pension", r"certificate", r"registration", r"document",
        r"birth certificate", r"death certificate", r"caste", r"income",
    ],
    "Institutional Administration": [
        r"admin", r"office", r"management", r"staff", r"employee",
        r"service", r"complaint\s*not", r"no\s*response", r"delay",
        r"bribe", r"corruption", r"negligence",
    ],
}

PRIORITY_RULES = {
    "Critical": [
        r"emergency", r"urgent", r"fire", r"flood", r"accident",
        r"death", r"murder", r"child", r"abuse", r"rape", r"kidnap",
    ],
    "High": [
        r"serious", r"immediately", r"asap", r"dangerous", r"injury",
        r"hospitalized", r"critical", r"no water", r"no power",
    ],
}

def classify_complaint(text: str) -> dict:
    """Return department and priority based on keyword matching."""
    lower = text.lower()

    # Priority detection
    priority = "Normal"
    for lvl, patterns in PRIORITY_RULES.items():
        if any(re.search(p, lower) for p in patterns):
            priority = lvl
            break

    # Department detection
    scores = {}
    for dept, patterns in DEPARTMENT_RULES.items():
        scores[dept] = sum(1 for p in patterns if re.search(p, lower))

    best_dept = max(scores, key=scores.get)
    if scores[best_dept] == 0:
        best_dept = "General Administration"

    return {"department": best_dept, "priority": priority}

# ════════════════════════════════════════
#  API ROUTES
# ════════════════════════════════════════

@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "CivicPulse API running", "version": "1.0"})


# ── REGISTER
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json()
    name     = (data.get("name") or "").strip()
    email    = (data.get("email") or "").strip().lower()
    password = (data.get("password") or "")

    if not name or not email or not password:
        return jsonify({"error": "All fields are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({"error": "Invalid email address."}), 400

    hashed = hash_password(password)
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            (name, email, hashed)
        )
        conn.commit()
        conn.close()
        return jsonify({"message": "Registration successful!"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already registered."}), 409


# ── LOGIN
@app.route("/login", methods=["POST"])
def login():
    data     = request.get_json()
    email    = (data.get("email") or "").strip().lower()
    password = (data.get("password") or "")

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE email = ? AND password = ?",
        (email, hash_password(password))
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"error": "Invalid email or password."}), 401

    return jsonify({
        "message": "Login successful",
        "user": {"id": user["id"], "name": user["name"], "email": user["email"]}
    })


# ── SUBMIT COMPLAINT
@app.route("/submit_complaint", methods=["POST"])
def submit_complaint():
    data      = request.get_json()
    name      = (data.get("name") or "").strip()
    complaint = (data.get("complaint") or "").strip()
    language  = data.get("language", "en")
    location  = (data.get("location") or "").strip()
    user_id   = data.get("user_id")
    photos    = data.get("photos", [])  # list of base64 data URLs

    if not complaint:
        return jsonify({"error": "Complaint text is required."}), 400
    if len(complaint) < 10:
        return jsonify({"error": "Complaint is too short. Please describe in detail."}), 400

    # Validate & limit photos (max 5, must be base64 image)
    import json as _json
    valid_photos = []
    for p in photos[:5]:
        if isinstance(p, str) and p.startswith("data:image/"):
            valid_photos.append(p)
    photos_json = _json.dumps(valid_photos) if valid_photos else None

    # 1. Translate if needed
    translated_text = translate_to_english(complaint, language)
    was_translated  = translated_text != complaint

    # 2. Classify
    result = classify_complaint(translated_text)
    department = result["department"]
    priority   = result["priority"]

    # 3. Store
    conn = get_db()
    conn.execute(
        """INSERT INTO complaints
           (user_id, name, complaint, translated, language, location, department, priority, photos)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (user_id, name, complaint,
         translated_text if was_translated else None,
         language, location, department, priority, photos_json)
    )
    conn.commit()
    conn.close()

    return jsonify({
        "message"    : "Complaint submitted successfully!",
        "department" : department,
        "priority"   : priority,
        "translated" : was_translated,
        "photos_attached": len(valid_photos),
    }), 201


# ── GET USER COMPLAINTS
@app.route("/complaints/<int:user_id>", methods=["GET"])
def get_complaints(user_id):
    conn       = get_db()
    rows       = conn.execute(
        "SELECT * FROM complaints WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,)
    ).fetchall()
    conn.close()
    return jsonify({"complaints": [dict(r) for r in rows]})


# ── GET ALL COMPLAINTS (Admin)
@app.route("/admin/complaints", methods=["GET"])
def all_complaints():
    conn  = get_db()
    rows  = conn.execute(
        "SELECT c.*, u.email FROM complaints c LEFT JOIN users u ON c.user_id=u.id ORDER BY c.created_at DESC"
    ).fetchall()
    conn.close()
    return jsonify({"complaints": [dict(r) for r in rows]})


# ── UPDATE STATUS (Admin)
@app.route("/complaints/<int:complaint_id>/status", methods=["PATCH"])
def update_status(complaint_id):
    data   = request.get_json()
    status = data.get("status", "Pending")
    allowed = {"Pending", "Processing", "Resolved", "Rejected"}
    if status not in allowed:
        return jsonify({"error": f"Status must be one of {allowed}"}), 400

    conn = get_db()
    conn.execute(
        "UPDATE complaints SET status = ? WHERE id = ?",
        (status, complaint_id)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": f"Status updated to {status}"})


# ── STATS
@app.route("/stats/<int:user_id>", methods=["GET"])
def user_stats(user_id):
    conn = get_db()
    total   = conn.execute("SELECT COUNT(*) FROM complaints WHERE user_id=?", (user_id,)).fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM complaints WHERE user_id=? AND status='Pending'", (user_id,)).fetchone()[0]
    resolved= conn.execute("SELECT COUNT(*) FROM complaints WHERE user_id=? AND status='Resolved'", (user_id,)).fetchone()[0]
    conn.close()
    return jsonify({"total": total, "pending": pending, "resolved": resolved})


# ════════════════════════════════════════
#  ENTRY POINT
# ════════════════════════════════════════
if __name__ == "__main__":
    init_db()
    print("🚀 CivicPulse API → http://127.0.0.1:5000")
    app.run(debug=True, port=5000)
