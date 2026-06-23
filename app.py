"""
DecodeLabs - Project 4: Third-Party API Integration (Weather)
Goal: Fetch data from an external API, reformat it, and serve it
FREE API KEY: https://openweathermap.org/api (sign up for the free plan)
"""

import os
import jwt
import bcrypt
import requests
import datetime
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///project4.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

JWT_SECRET      = os.getenv('JWT_SECRET_KEY', 'decodelabs-secret-2026')
WEATHER_API_KEY = os.getenv('WEATHER_API_KEY', '')   # .env mein daalo

db = SQLAlchemy(app)


# ── USER MODEL ───────────────────────────────────────────────
class User(db.Model):
    __tablename__ = 'users'
    id       = db.Column(db.Integer, primary_key=True)
    email    = db.Column(db.String(255), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    age      = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

with app.app_context():
    db.create_all()


# ── JWT MIDDLEWARE ───────────────────────────────────────────
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ')[1]
        if not token:
            return jsonify({'error': 'Token required - please login first'}), 401
        try:
            data         = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
            current_user = User.query.get(data['user_id'])
        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token has expired'}), 401
        except Exception as e:
            return jsonify({'error': 'Token invalid', 'detail': str(e)}), 401
        return f(current_user, *args, **kwargs)
    return decorated


# ── QUICK REGISTER/LOGIN (copied from P3) ───────────────────────
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    hashed = bcrypt.hashpw(data['password'].encode(), bcrypt.gensalt()).decode()
    try:
        u = User(email=data['email'], password=hashed, age=data.get('age'))
        db.session.add(u)
        db.session.commit()
        return jsonify({'message': 'Registered!', 'id': u.id}), 201
    except:
        db.session.rollback()
        return jsonify({'error': 'Email already exists'}), 409

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    user = User.query.filter_by(email=data['email']).first()
    if not user or not bcrypt.checkpw(data['password'].encode(), user.password.encode()):
        return jsonify({'error': 'Invalid credentials'}), 401
    token = jwt.encode(
        {'user_id': user.id, 'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=1)},
        JWT_SECRET, algorithm='HS256'
    )
    return jsonify({'token': token, 'expires': '1 ghanta'}), 200


# ── WEATHER ROUTE (Protected) ── GET /weather/<city> ────────
@app.route('/weather/<string:city>', methods=['GET'])
@token_required
def get_weather(current_user, city):
    """
    This route performs three tasks:
    1. THE VAULT    → loads the API key from .env so it never gets exposed
    2. THE MESSENGER → calls the external API with a timeout
    3. THE TRANSLATOR → reformats raw JSON into clean data
    """

    # ── VAULT: API key check ──
    if not WEATHER_API_KEY:
        return jsonify({
            'error': 'WEATHER_API_KEY missing',
            'fix':   'Add WEATHER_API_KEY=<your_key> to your .env file'
        }), 503

    try:
        # ── MESSENGER: External API call ──
        response = requests.get(
            'https://api.openweathermap.org/data/2.5/weather',
            params={
                'q':     city,
                'appid': WEATHER_API_KEY,
                'units': 'metric'   # Celsius
            },
            timeout=5   # 5 seconds se zyada wait nahi
        )

        if response.status_code == 404:
            return jsonify({'error': f'City "{city}" not found'}), 404

        if response.status_code != 200:
            return jsonify({'error': 'Weather API returned an error', 'detail': response.text}), 502

        raw = response.json()

        # ── TRANSLATOR: Raw data reformat karo ──
        clean_data = {
            'city':        raw['name'],
            'country':     raw['sys']['country'],
            'temperature': {
                'current':    f"{raw['main']['temp']}°C",
                'feels_like': f"{raw['main']['feels_like']}°C",
                'min':        f"{raw['main']['temp_min']}°C",
                'max':        f"{raw['main']['temp_max']}°C"
            },
            'condition':   raw['weather'][0]['description'].capitalize(),
            'humidity':    f"{raw['main']['humidity']}%",
            'wind_speed':  f"{raw['wind']['speed']} m/s",
            'fetched_by':  current_user.email,
            'fetched_at':  datetime.datetime.utcnow().isoformat() + 'Z'
        }

        return jsonify({
            'message': f'Weather data for {city} is ready',
            'data':    clean_data
        }), 200

    except requests.Timeout:
        return jsonify({'error': 'Weather API ne response nahi diya (timeout)'}), 504
    except Exception as e:
        return jsonify({'error': 'Unexpected error', 'detail': str(e)}), 500


if __name__ == '__main__':
    print("P4 Weather Running → http://localhost:5000/weather/Karachi")
    print("Please add WEATHER_API_KEY to your .env file before using the app")
    app.run(debug=True, port=5000)