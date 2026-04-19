import os
import json
import logging
from datetime import datetime
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import sqlite3

# Structured logging for Loki/Grafana
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s %(message)s'
)
logger = logging.getLogger("devops-snake")

app = Flask(__name__)
CORS(app)

DB_PATH = os.environ.get("DB_PATH", "/data/leaderboard.db")

def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_name TEXT NOT NULL,
                score INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()
    logger.info("Database initialized")

@app.route("/")
def index():
    logger.info("Serving game page")
    return render_template("index.html")

@app.route("/health")
def health():
    try:
        with get_db() as conn:
            conn.execute("SELECT 1")
        return jsonify({"status": "healthy", "db": "ok", "timestamp": datetime.utcnow().isoformat()}), 200
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({"status": "unhealthy", "error": str(e)}), 500

@app.route("/api/scores", methods=["GET"])
def get_scores():
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT player_name, score, created_at FROM scores ORDER BY score DESC LIMIT 10"
            ).fetchall()
        scores = [dict(row) for row in rows]
        logger.info(f"Fetched {len(scores)} scores")
        return jsonify(scores), 200
    except Exception as e:
        logger.error(f"Error fetching scores: {e}")
        return jsonify({"error": "Failed to fetch scores"}), 500

@app.route("/api/scores", methods=["POST"])
def post_score():
    try:
        data = request.get_json()
        if not data or "player_name" not in data or "score" not in data:
            return jsonify({"error": "player_name and score are required"}), 400

        player_name = str(data["player_name"])[:20].strip()
        score = int(data["score"])

        if score < 0 or score > 100000:
            return jsonify({"error": "Invalid score"}), 400

        with get_db() as conn:
            conn.execute(
                "INSERT INTO scores (player_name, score, created_at) VALUES (?, ?, ?)",
                (player_name, score, datetime.utcnow().isoformat())
            )
            conn.commit()

        logger.info(f"Score saved: player={player_name} score={score}")
        return jsonify({"message": "Score saved"}), 201
    except Exception as e:
        logger.error(f"Error saving score: {e}")
        return jsonify({"error": "Failed to save score"}), 500

@app.route("/metrics")
def metrics():
    try:
        with get_db() as conn:
            count = conn.execute("SELECT COUNT(*) as c FROM scores").fetchone()["c"]
            top = conn.execute("SELECT MAX(score) as m FROM scores").fetchone()["m"] or 0
        output = (
            "# HELP snake_total_scores Total number of scores submitted\n"
            "# TYPE snake_total_scores gauge\n"
            f"snake_total_scores {count}\n"
            "# HELP snake_top_score Highest score ever recorded\n"
            "# TYPE snake_top_score gauge\n"
            f"snake_top_score {top}\n"
        )
        return output, 200, {"Content-Type": "text/plain; charset=utf-8"}
    except Exception as e:
        logger.error(f"Metrics error: {e}")
        return "", 500

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
