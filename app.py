

import os
from datetime import datetime

import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
CSV_PATH = os.path.join(BASE_DIR, "Traffic.csv")

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-to-a-random-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"  # lands in instance/users.db
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)


# ---------------------------------------------------------------------------
# Traffic.csv helpers — loaded once at startup, reused for the homepage
# and live-data charts so we don't re-read the file on every request
# ---------------------------------------------------------------------------
_traffic_df = None


def get_traffic_df():
    """Lazily load and cache Traffic.csv as a DataFrame."""
    global _traffic_df
    if _traffic_df is None:
        df = pd.read_csv(CSV_PATH)
        df["hour"] = pd.to_datetime(df["Time"], format="%I:%M:%S %p").dt.hour
        _traffic_df = df
    return _traffic_df


def compute_dashboard_stats():
    """Aggregates used by home.html and live-data.html."""
    df = get_traffic_df()

    hourly_avg = df.groupby("hour")["Total"].mean().round(1).to_dict()

    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    day_avg = df.groupby("Day of the week")["Total"].mean().round(1).reindex(day_order).to_dict()

    situation_counts = df["Traffic Situation"].value_counts().to_dict()

    vehicle_totals = {
        "Car": int(df["CarCount"].sum()),
        "Bike": int(df["BikeCount"].sum()),
        "Bus": int(df["BusCount"].sum()),
        "Truck": int(df["TruckCount"].sum()),
    }

    peak_hour = max(hourly_avg, key=hourly_avg.get)
    busiest_day = max(day_avg, key=day_avg.get)

    return {
        "record_count": len(df),
        "avg_total": round(df["Total"].mean(), 1),
        "hourly_avg": hourly_avg,
        "day_avg": day_avg,
        "situation_counts": situation_counts,
        "vehicle_totals": vehicle_totals,
        "peak_hour": peak_hour,
        "busiest_day": busiest_day,
    }


# Thresholds derived from the median Total per Traffic Situation in Traffic.csv
# (low ~63.5, normal ~79, high ~145, heavy ~196 -> midpoints below)
def classify_traffic(total):
    if total < 71:
        return "low"
    if total < 112:
        return "normal"
    if total < 170:
        return "high"
    return "heavy"


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------
def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.query.get(user_id)


@app.context_processor
def inject_user():
    # makes `current_user` available in every template automatically
    return {"current_user": current_user()}


def login_required(view_func):
    from functools import wraps

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please sign in to continue.", "error")
            return redirect(url_for("sign_in"))
        return view_func(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Routes — one per template in templates/
# ---------------------------------------------------------------------------
@app.route("/")
@app.route("/home")
def home():
    stats = compute_dashboard_stats()
    return render_template("home.html", stats=stats)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/live-data")
def live_data():
    stats = compute_dashboard_stats()
    return render_template("live-data.html", stats=stats)


@app.route("/predication", methods=["GET", "POST"])
def predication():
    result = None
    if request.method == "POST":
        car = int(request.form.get("car", 0) or 0)
        bike = int(request.form.get("bike", 0) or 0)
        bus = int(request.form.get("bus", 0) or 0)
        truck = int(request.form.get("truck", 0) or 0)
        total = car + bike + bus + truck

        result = {
            "car": car,
            "bike": bike,
            "bus": bus,
            "truck": truck,
            "total": total,
            "situation": classify_traffic(total),
        }
    return render_template("predication.html", result=result)


@app.route("/api/predict", methods=["POST"])
def api_predict():
    """JSON endpoint for the predication.html form if you'd rather call it via fetch()."""
    data = request.get_json(force=True) or {}
    car = int(data.get("car", 0) or 0)
    bike = int(data.get("bike", 0) or 0)
    bus = int(data.get("bus", 0) or 0)
    truck = int(data.get("truck", 0) or 0)
    total = car + bike + bus + truck

    return jsonify({
        "total": total,
        "situation": classify_traffic(total),
    })


@app.route("/sign-in", methods=["GET", "POST"])
def sign_in():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            session["user_id"] = user.id
            flash("Signed in successfully.", "success")
            return redirect(url_for("home"))

        flash("Invalid email or password.", "error")

    return render_template("sign_in.html")


@app.route("/sign-up", methods=["GET", "POST"])
def sign_up():
    if request.method == "POST":
        first_name = request.form.get("first-name", "").strip()
        last_name = request.form.get("last-name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not all([first_name, last_name, email, password]):
            flash("Please fill in every field.", "error")
            return render_template("sign_up.html")

        if User.query.filter_by(email=email).first():
            flash("An account with that email already exists.", "error")
            return render_template("sign_up.html")

        user = User(first_name=first_name, last_name=last_name, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session["user_id"] = user.id
        flash("Account created. Welcome to FlowCast.", "success")
        return redirect(url_for("home"))

    return render_template("sign_up.html")


@app.route("/sign-out")
def sign_out():
    session.pop("user_id", None)
    flash("Signed out.", "success")
    return redirect(url_for("home"))


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()  # creates instance/users.db and tables on first run
    app.run(debug=True)