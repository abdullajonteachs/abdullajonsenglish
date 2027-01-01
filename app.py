import os, re, secrets
from flask import Flask, request, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__, static_folder="static")
url = os.environ.get("DATABASE_URL", "sqlite:///site.db").replace("postgres://", "postgresql://", 1)
app.config.update(
    SQLALCHEMY_DATABASE_URI=url,
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_SAMESITE="Lax",
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
)
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)

class Score(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    activity = db.Column(db.String(20), nullable=False)
    points = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)

with app.app_context():
    db.create_all()

def fail(msg, code=400):
    return jsonify(error=msg), code

@app.get("/")
def home():
    return app.send_static_file("index.html")

@app.post("/api/<action>")
def auth(action):
    if action == "logout":
        session.clear()
        return jsonify(ok=True)
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    password = str(data.get("password", ""))
    user = User.query.filter_by(name=name).first()
    if action == "register":
        if not 3 <= len(name) <= 30 or len(password) < 6:
            return fail("Ism kamida 3, parol kamida 6 belgi bo‘lsin.")
        if user:
            return fail("Bu ism band. Boshqasini tanlang.")
        user = User(name=name, password=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
    elif action != "login" or not user or not check_password_hash(user.password, password):
        return fail("Ism yoki parol noto‘g‘ri.", 401)
    session["uid"] = user.id
    return jsonify(name=user.name)

@app.get("/api/me")
def me():
    user = db.session.get(User, session.get("uid", 0))
    if not user:
        return jsonify(name=None, scores=[], coins=0, best={})
    rows = Score.query.filter_by(user_id=user.id).order_by(Score.id.desc()).limit(10)
    best = {}
    for r in Score.query.filter_by(user_id=user.id):
        best[r.activity] = max(best.get(r.activity, 0), r.points)
    coins = sum(v * 10 + (20 if v == 5 else 0) if k.startswith("L") else v * 2
                for k, v in best.items() if k == "game" or k.startswith("L"))
    return jsonify(name=user.name, coins=coins, best=best, scores=[
        {"activity": r.activity, "points": r.points, "total": r.total} for r in rows])

@app.post("/api/scores/save")
def save_score():
    if "uid" not in session:
        return fail("Natijani saqlash uchun kiring.", 401)
    d = request.get_json(silent=True) or {}
    a, p, t = d.get("activity"), d.get("points"), d.get("total")
    if not re.fullmatch(r"L[0-9]{1,2}|game", str(a)) or type(p) is not int or type(t) is not int or not 0 <= p <= t <= 100:
        return fail("Natija noto‘g‘ri.")
    db.session.add(Score(user_id=session["uid"], activity=a, points=p, total=t))
    db.session.commit()
    return jsonify(ok=True)

if __name__ == "__main__":
    app.run(debug=True)
