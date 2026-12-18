import os
import re
import sqlite3
from pathlib import Path
from functools import wraps

from flask import Flask, jsonify, request, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "users.db"
UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=None)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-secret-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
LIKELY_LEVELS = {"LIKELY", "VERY_LIKELY"}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            )
        """)

def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    with db() as conn:
        row = conn.execute("SELECT id, name, email FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify(error="Please login first."), 401
        return fn(*args, **kwargs)
    return wrapper

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@app.get("/")
def home():
    return send_from_directory(FRONTEND_DIR, "index.html")

@app.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if not name or len(name) > 80 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify(error="Enter a valid name and email address."), 400
    if len(password) < 8:
        return jsonify(error="Password must contain at least 8 characters."), 400
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                (name, email, generate_password_hash(password))
            )
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify(error="An account with this email already exists."), 409
    session["user_id"] = user_id
    return jsonify(user={"id": user_id, "name": name, "email": email}), 201

@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify(error="Incorrect email or password."), 401
    session.clear()
    session["user_id"] = user["id"]
    return jsonify(user={"id": user["id"], "name": user["name"], "email": user["email"]})

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(message="Logged out.")

@app.get("/api/me")
@login_required
def me():
    return jsonify(user=current_user())

def moderate_with_google_vision(image_path):
    """Run Google Cloud Vision SafeSearch. Requires GOOGLE_APPLICATION_CREDENTIALS."""
    try:
        from google.cloud import vision
    except ImportError:
        return None, "Install google-cloud-vision to enable cloud moderation."

    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        return None, "Cloud Vision is not configured. Set GOOGLE_APPLICATION_CREDENTIALS."

    client = vision.ImageAnnotatorClient()
    with open(image_path, "rb") as image_file:
        content = image_file.read()
    image = vision.Image(content=content)
    response = client.safe_search_detection(image=image)
    if response.error.message:
        raise RuntimeError(response.error.message)

    annotation = response.safe_search_annotation
    fields = ["adult", "violence", "racy", "medical", "spoof"]
    scores = {field: vision.Likelihood(annotation[field]).name for field in fields}
    flagged = any(scores[field] in LIKELY_LEVELS for field in ("adult", "violence", "racy"))
    return (("REVIEW_REQUIRED" if flagged else "APPROVED"), scores), "Google Cloud Vision SafeSearch"

@app.post("/api/moderate")
@login_required
def moderate():
    uploaded = request.files.get("image")
    if not uploaded or not uploaded.filename:
        return jsonify(error="Choose an image to upload."), 400
    if not allowed_file(uploaded.filename):
        return jsonify(error="Only JPG, JPEG, PNG and WEBP images are supported."), 400

    filename = secure_filename(uploaded.filename)
    # Use a random server-side name so uploaded filenames cannot overwrite each other.
    import uuid
    stored_name = f"{uuid.uuid4().hex}_{filename}"
    path = UPLOAD_DIR / stored_name
    uploaded.save(path)

    try:
        with Image.open(path) as img:
            img.verify()
        result, provider_message = moderate_with_google_vision(path)
        if result is None:
            status = "NOT_CONFIGURED"
            scores = {}
            summary = "Image uploaded and validated, but cloud moderation has not run."
        else:
            status, scores = result
            summary = ("Potentially sensitive content detected; send this image for human review."
                       if status == "REVIEW_REQUIRED" else
                       "No high-risk SafeSearch category was detected by the configured service.")
        return jsonify(status=status, scores=scores, summary=summary,
                       provider_message=provider_message)
    except Exception as exc:
        return jsonify(error=f"Could not process image: {str(exc)}"), 500
    finally:
        # Remove the temporary upload after processing.
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="File is too large. Maximum upload size is 5 MB."), 413

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
