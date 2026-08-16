import os
from datetime import datetime

import pandas as pd
import joblib
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# -------------------------------------------------
# App setup
# -------------------------------------------------

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
CSV_PATH = os.path.join(BASE_DIR, 'Traffic.csv')

app = Flask(__name__)
app.config['SECRET_KEY'] = 'flowcast-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# -------------------------------------------------
# Database Models
# -------------------------------------------------

class User(db.Model):
    __tablename__ = 'users'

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


class PredictionHistory(db.Model):
    __tablename__ = 'prediction_history'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    car_count = db.Column(db.Integer, nullable=False)
    bike_count = db.Column(db.Integer, nullable=False)
    bus_count = db.Column(db.Integer, nullable=False)
    truck_count = db.Column(db.Integer, nullable=False)

    total = db.Column(db.Integer, nullable=False)
    traffic_situation = db.Column(db.String(20), nullable=False)

    predicted_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='predictions')

# -------------------------------------------------
# Traffic helpers
# -------------------------------------------------

_traffic_df = None

def get_traffic_df():
    global _traffic_df

    if _traffic_df is None:
        df = pd.read_csv(CSV_PATH)
        df['hour'] = pd.to_datetime(df['Time'], format='%I:%M:%S %p').dt.hour
        _traffic_df = df

    return _traffic_df




_traffic_model = None

def get_model():
    global _traffic_model
    if _traffic_model is None:
        model_path = os.path.join(BASE_DIR, 'traffic_model.pkl')
        _traffic_model = joblib.load(model_path)
    return _traffic_model

def predict_traffic(hour, day, car, bike, bus, truck):
    model = get_model()
    total = car + bike + bus + truck
    
    period = 'AM' if hour < 12 else 'PM'
    h_12 = 12 if hour % 12 == 0 else hour % 12
    time_str = f"{h_12}:00:00 {period}"

    
    date_val = datetime.utcnow().day
    
    df = pd.DataFrame({
        "Time": [time_str],
        "Date": [date_val],
        "Day of the week": [day],
        "CarCount": [car],
        "BikeCount": [bike],
        "BusCount": [bus],
        "TruckCount": [truck],
        "Total": [total]
    })
    
    prediction = model.predict(df)
    return prediction[0].capitalize()

# -------------------------------------------------
# Login required decorator
# -------------------------------------------------

def login_required(func):
    from functools import wraps

    @wraps(func)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please sign in first.')
            return redirect(url_for('sign_in'))
        return func(*args, **kwargs)

    return wrapper

# -------------------------------------------------
# Routes
# -------------------------------------------------

@app.route('/')
def home():
    return render_template('home.html')


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/live-data')
def live_data():
    return render_template('live-data.html')


@app.route('/prediction', methods=['GET', 'POST'])
@login_required
def prediction():
    result = None

    if request.method == 'POST':
        car = int(request.form.get('car', 0))
        bike = int(request.form.get('bike', 0))
        bus = int(request.form.get('bus', 0))
        truck = int(request.form.get('truck', 0))
        hour = int(request.form.get('hour', 12))
        day = request.form.get('day', 'Wednesday')

        total = car + bike + bus + truck
        situation = predict_traffic(hour, day, car, bike, bus, truck)

        history = PredictionHistory(
            user_id=session['user_id'],
            car_count=car,
            bike_count=bike,
            bus_count=bus,
            truck_count=truck,
            total=total,
            traffic_situation=situation
        )

        db.session.add(history)
        db.session.commit()

        result = {
            'car': car,
            'bike': bike,
            'bus': bus,
            'truck': truck,
            'total': total,
            'situation': situation
        }

    return render_template('prediction.html', result=result)


@app.route('/api/predict', methods=['POST'])
def api_predict():
    data = request.get_json()

    car = int(data.get('car', 0))
    bike = int(data.get('bike', 0))
    bus = int(data.get('bus', 0))
    truck = int(data.get('truck', 0))
    hour = int(data.get('hour', 12))
    day = data.get('day', 'Wednesday')

    total = car + bike + bus + truck
    situation = predict_traffic(hour, day, car, bike, bus, truck)

    return jsonify({
        'total': total,
        'situation': situation
    })


@app.route('/sign-in', methods=['GET', 'POST'])
def sign_in():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):
            session['user_id'] = user.id
            flash('Signed in successfully.')
            return redirect(url_for('home'))

        flash('Invalid email or password.')

    return render_template('sign_in.html')


@app.route('/sign-up', methods=['GET', 'POST'])
def sign_up():
    if request.method == 'POST':
        first_name = request.form['first_name'].strip()
        last_name = request.form['last_name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']

        if User.query.filter_by(email=email).first():
            flash('Email already exists.')
            return redirect(url_for('sign_up'))

        user = User(
            first_name=first_name,
            last_name=last_name,
            email=email
        )

        user.set_password(password)

        db.session.add(user)
        db.session.commit()

        session['user_id'] = user.id

        flash('Account created successfully.')
        return redirect(url_for('home'))

    return render_template('sign_up.html')


@app.route('/history')
@login_required
def history():
    records = PredictionHistory.query.filter_by(
        user_id=session['user_id']
    ).order_by(PredictionHistory.predicted_at.desc()).all()

    return render_template('history.html', records=records)


@app.route('/sign-out')
def sign_out():
    session.pop('user_id', None)
    flash('Signed out successfully.')
    return redirect(url_for('home'))

# -------------------------------------------------
# Run app
# -------------------------------------------------

if __name__ == '__main__':
    with app.app_context():
        db.create_all()

    app.run(debug=True)