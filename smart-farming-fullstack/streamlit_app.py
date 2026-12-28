"""Smart Farming Assistant — Streamlit App."""
import contextlib
import datetime as dt
import json
import os
import random
import re
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import streamlit as st
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = BASE_DIR / "backend" if (BASE_DIR / "backend" / "models").exists() else BASE_DIR
MODELS_DIR = BACKEND_DIR / "models"
DB_PATH = BACKEND_DIR / "farm.db"
TOOLS_JS_PATH = BACKEND_DIR / "frontend" / "js" / "tools-data.js"

WEATHER_STATIONS = {
    "keralam": {
        "name": "Keralam (Regional)",
        "icon": "⛅",
        "temp": 31.0,
        "feels_like": 33.0,
        "condition": "Mostly Cloudy",
        "humidity": 50.0,
        "rainfall": 95.0,
        "wind": "2 mph NW",
        "rain_chance": 9,
        "advisory": "Dry, warm daytime conditions—suitable for foliar spraying and fertilizer application.",
    },
    "palakkad": {
        "name": "Palakkad, Kerala",
        "icon": "☀️",
        "temp": 33.0,
        "feels_like": 35.0,
        "condition": "Partly Sunny",
        "humidity": 46.0,
        "rainfall": 70.0,
        "wind": "4 mph W",
        "rain_chance": 5,
        "advisory": "High daytime evaporation—schedule paddy irrigation for early morning or late evening.",
    },
    "mandya": {
        "name": "Mandya, Karnataka",
        "icon": "🌤️",
        "temp": 28.0,
        "feels_like": 29.0,
        "condition": "Clear & Breezy",
        "humidity": 54.0,
        "rainfall": 110.0,
        "wind": "6 mph NE",
        "rain_chance": 10,
        "advisory": "Ideal temperature window for sugarcane intercultural operations and weed scouting.",
    },
    "thanjavur": {
        "name": "Thanjavur, Tamil Nadu",
        "icon": "⛅",
        "temp": 30.0,
        "feels_like": 32.0,
        "condition": "Scattered Clouds",
        "humidity": 62.0,
        "rainfall": 145.0,
        "wind": "5 mph NE",
        "rain_chance": 15,
        "advisory": "Moderate humidity—monitor lower paddy leaves for early fungal spots.",
    },
}

SOIL_PRESETS = {
    "Monsoon Paddy": {"N": 88, "P": 46, "K": 42, "ph": 6.4, "temperature": 26.5, "humidity": 82.0, "rainfall": 215.0},
    "Cool Winter Wheat": {"N": 65, "P": 52, "K": 38, "ph": 6.8, "temperature": 18.0, "humidity": 58.0, "rainfall": 75.0},
    "High-NPK Cotton": {"N": 115, "P": 48, "K": 55, "ph": 7.2, "temperature": 29.0, "humidity": 64.0, "rainfall": 95.0},
    "Moderate Maize": {"N": 75, "P": 45, "K": 35, "ph": 6.3, "temperature": 24.5, "humidity": 68.0, "rainfall": 125.0},
}

STATE_DISTRICTS = {
    "Kerala": ["Palakkad", "Thrissur", "Wayanad", "Alappuzha"],
    "Karnataka": ["Mandya", "Belagavi", "Mysuru", "Dharwad"],
    "Tamil Nadu": ["Thanjavur", "Coimbatore", "Erode", "Madurai"],
}

FALLBACK_TOOLS = [
    {"id": "T01", "name": "Carbon Steel Sickle", "category": "Hand Tools", "price": 320, "stock": 28, "description": "Serrated high-carbon harvesting sickle with ergonomic hardwood grip.", "image": "🗡️", "mode": "buy", "rentPerDay": 0, "rating": 4.7},
    {"id": "T02", "name": "Forged Garden Hoe", "category": "Hand Tools", "price": 540, "stock": 16, "description": "Heavy-duty weeding and soil-ridging hoe for row crops.", "image": "⛏️", "mode": "buy", "rentPerDay": 0, "rating": 4.5},
    {"id": "T03", "name": "Deep Trenching Spade", "category": "Hand Tools", "price": 690, "stock": 4, "description": "Reinforced steel blade spade for bund repair and drainage channels.", "image": "🪏", "mode": "buy", "rentPerDay": 0, "rating": 4.6},
    {"id": "T04", "name": "Rotary Sprinkler Set", "category": "Irrigation", "price": 2450, "stock": 12, "description": "4-head brass/polymer sprinkler kit covering up to 0.5 acres evenly.", "image": "🚿", "mode": "buy", "rentPerDay": 0, "rating": 4.8},
    {"id": "T05", "name": "Micro Drip Irrigation Kit", "category": "Irrigation", "price": 4200, "stock": 3, "description": "Complete lateral pipe, emitter, and filter assembly for vegetables.", "image": "💧", "mode": "both", "rentPerDay": 180, "rating": 4.9},
    {"id": "T06", "name": "1HP Centrifugal Water Pump", "category": "Irrigation", "price": 6800, "stock": 7, "description": "High-head transfer pump for farm ponds, wells, and tanks.", "image": "🚰", "mode": "both", "rentPerDay": 320, "rating": 4.6},
    {"id": "T07", "name": "16L Battery Knapsack Sprayer", "category": "Sprayers", "price": 2890, "stock": 19, "description": "Dual-motor rechargeable sprayer with brass lance and mist nozzles.", "image": "🧴", "mode": "both", "rentPerDay": 140, "rating": 4.7},
    {"id": "T08", "name": "7.5HP Diesel Power Tiller", "category": "Machinery for booking", "price": 88000, "stock": 5, "description": "Compact rotary tiller ideal for wet paddy puddling and dry inter-cultivation.", "image": "🚜", "mode": "book", "rentPerDay": 1450, "rating": 4.9},
    {"id": "T09", "name": "Mini Orchard Tractor (24HP)", "category": "Machinery for booking", "price": 410000, "stock": 2, "description": "Narrow-track tractor suited for coconut groves, plantations, and haulage.", "image": "🚛", "mode": "book", "rentPerDay": 2600, "rating": 4.8},
    {"id": "T10", "name": "Compact Paddy Harvester", "category": "Machinery for booking", "price": 620000, "stock": 2, "description": "Crawler-mounted reaper-binder for fast harvesting on small plots.", "image": "🌾", "mode": "book", "rentPerDay": 3800, "rating": 4.7},
    {"id": "T11", "name": "Multi-Crop Seed Drill", "category": "Machinery for booking", "price": 54000, "stock": 4, "description": "Precision row seeder with fertilizer metering hopper.", "image": "🌱", "mode": "book", "rentPerDay": 850, "rating": 4.5},
    {"id": "T12", "name": "Chemical Spray Safety Kit", "category": "Safety gear", "price": 1150, "stock": 22, "description": "Coverall, nitrile gloves, anti-fog goggles, and respirator cartridge set.", "image": "🦺", "mode": "buy", "rentPerDay": 0, "rating": 4.8},
]


def get_secret(key: str, default: str) -> str:
    """Read config from Streamlit secrets or environment variables."""
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.environ.get(key, default)


ADMIN_USER = get_secret("ADMIN_USER", "admin")
ADMIN_HASH = generate_password_hash(get_secret("ADMIN_PASSWORD", "arjun@123"))


@st.cache_resource
def load_tabular_models():
    """Load scikit-learn crop, yield, and weed classifier models."""
    crop_m = joblib.load(MODELS_DIR / "crop.joblib")
    yld = joblib.load(MODELS_DIR / "yield.joblib")
    weed_m = joblib.load(MODELS_DIR / "weed.joblib")
    return crop_m, yld, weed_m


@st.cache_resource
def load_weed_cnn():
    """Load MobileNet feature extractor using TensorFlow or Keras JAX backend."""
    try:
        import tensorflow as tf
        return tf.keras.models.load_model(MODELS_DIR / "mobilenet.keras")
    except ModuleNotFoundError:
        os.environ.setdefault("KERAS_BACKEND", "jax")
        import keras
        return keras.models.load_model(MODELS_DIR / "mobilenet.keras")


def seed_tools():
    if TOOLS_JS_PATH.exists():
        js = TOOLS_JS_PATH.read_text(encoding="utf8")
        js = js[js.index("= [") + 2 : js.rindex("]") + 1]
        return json.loads(re.sub(r"([{,]\s*)(\w+):", r'\1"\2":', js))
    return [dict(item) for item in FALLBACK_TOOLS]


def fresh_db_state():
    return {"tools": seed_tools(), "orders": [], "bookings": [], "farmers": []}


@contextlib.contextmanager
def db():
    conn = sqlite3.connect(str(DB_PATH), timeout=10, isolation_level=None)
    try:
        conn.execute("create table if not exists s(v text)")
        conn.execute("begin immediate")
        row = conn.execute("select v from s").fetchone()
        data = json.loads(row[0]) if row else fresh_db_state()
        yield data
        conn.execute("delete from s")
        conn.execute("insert into s values(?)", (json.dumps(data),))
        conn.execute("commit")
    finally:
        conn.close()


def booking_days(start_date: str, num_days: int) -> set[str]:
    start = dt.date.fromisoformat(start_date)
    return {str(start + dt.timedelta(days=i)) for i in range(int(num_days))}


def next_id(prefix: str, rows: list[dict]) -> str:
    nums = [int(r["id"][3:]) for r in rows if str(r.get("id", "")).startswith(prefix + "-")]
    return f"{prefix}-{max(nums or [1000]) + 1}"


def predict_crop(params: dict) -> list[dict]:
    crop_m, _, _ = load_tabular_models()
    row = np.asarray([[float(params[k]) for k in crop_m.feature_names_in_]], dtype=float)
    probs = crop_m.predict_proba(row)[0]
    return [
        {
            "name": str(crop_m.classes_[i]).title(),
            "probability": round(float(probs[i]) * 100),
            "note": "Ranked by the trained model from your soil and climate values.",
        }
        for i in probs.argsort()[::-1][:3]
    ]


def predict_yield(district: str, crop_name: str, season: str, year: int, area: float) -> dict:
    _, yld, _ = load_tabular_models()
    dist = {"Belagavi": "BELGAUM", "Mysuru": "MYSORE"}.get(district, district.upper())
    crop = {"Cotton": "Cotton(lint)"}.get(crop_name, crop_name)
    mapped_season = {"Zaid": "Summer"}.get(season, season)

    def find_cat(col: int, val: str) -> str:
        return next((c for c in yld["enc"].categories_[col] if c.lower().strip() == val.lower()), val)

    dist, crop = find_cat(0, dist), find_cat(2, crop)
    have = sorted(s for x, s, c in yld["combos"] if x == dist and c == crop)
    if not have:
        grown = {c.strip().lower() for x, _, c in yld["combos"] if x == dist}
        ok = [
            n
            for n in ("Rice", "Wheat", "Maize", "Coconut", "Sugarcane", "Cotton")
            if ("cotton(lint)" if n == "Cotton" else n.lower()) in grown
        ]
        raise ValueError(
            f"No {crop_name} records exist for {district} in the training dataset. Try: {', '.join(ok) or 'another district'}."
        )
    if mapped_season not in have:
        alt = {"Kharif": "Autumn", "Rabi": "Winter"}.get(mapped_season)
        mapped_season = alt if alt in have else ("Whole Year" if "Whole Year" in have else have[0])

    features = np.column_stack(
        [yld["enc"].transform(np.array([[dist, mapped_season, crop]], dtype=object)), [int(year)], [np.log(area)]]
    )
    y = float(np.expm1(yld["model"].predict(features)[0]))
    unit = "tonnes"
    if crop_name == "Cotton":
        y *= 0.17
    if crop_name == "Coconut":
        unit = "nuts"
    return {
        "yieldPerHa": round(y, 2),
        "total": round(y * area, 2),
        "unit": unit,
        "season": mapped_season,
    }


def predict_weed(uploaded_file) -> dict:
    _, _, weed_m = load_tabular_models()
    im = Image.open(uploaded_file)
    if im.format not in ("JPEG", "PNG", "WEBP"):
        raise ValueError("Upload a valid JPG, PNG, or WebP image.")
    arr = np.asarray(im.convert("RGB").resize((224, 224)), dtype="float32") / 127.5 - 1.0
    cnn = load_weed_cnn()
    features = np.asarray(cnn(arr[None], training=False))
    probs = weed_m.predict_proba(features)[0]
    idx = int(probs.argmax())
    labels = [
        ("Healthy Crop (Sorghum)", "No weed detected. Continue your normal schedule."),
        ("Grassy Weed", "Inspect field borders and apply selective spot control."),
        ("Broadleaf Weed", "Remove by hoeing before it flowers."),
    ]
    label, advice = labels[idx]
    if probs[idx] < 0.6:
        advice = "Low confidence — retake a close, well-lit photo. " + advice
    return {"label": label, "confidence": round(float(probs[idx]) * 100), "advice": advice}


def init_session_state():
    if "weather" not in st.session_state:
        st.session_state.weather = {
            "station_key": "keralam",
            "temp": WEATHER_STATIONS["keralam"]["temp"],
            "humidity": WEATHER_STATIONS["keralam"]["humidity"],
            "rainfall": WEATHER_STATIONS["keralam"]["rainfall"],
            "updated_at": dt.datetime.now().strftime("%I:%M %p"),
        }
    if "crop_inputs" not in st.session_state:
        w = st.session_state.weather
        st.session_state.crop_inputs = {
            "N": 85,
            "P": 45,
            "K": 40,
            "ph": 6.5,
            "temperature": w["temp"],
            "humidity": w["humidity"],
            "rainfall": w["rainfall"],
        }
    if "user" not in st.session_state:
        st.session_state.user = None
    if "cart" not in st.session_state:
        st.session_state.cart = {}


def set_station(station_key: str, micro_variation: bool = False):
    data = WEATHER_STATIONS[station_key]
    temp = data["temp"] + (random.choice([0.0, 1.0]) if micro_variation else 0.0)
    hum = min(100.0, max(14.0, data["humidity"] + (random.randint(-1, 1) if micro_variation else 0)))
    rain = min(300.0, max(20.0, data["rainfall"] + (random.randint(-2, 2) if micro_variation else 0)))
    st.session_state.weather = {
        "station_key": station_key,
        "temp": temp,
        "humidity": hum,
        "rainfall": rain,
        "updated_at": dt.datetime.now().strftime("%I:%M %p"),
    }


def render_sidebar() -> str:
    st.sidebar.title("🌾 Smart Farming Assistant")
    page = st.sidebar.radio(
        "Navigation",
        [
            "🏠 Home & Weather",
            "🌱 Crop Recommendation",
            "📊 Yield Prediction",
            "🔍 Weed Detection",
            "🛠️ Tool Store",
            "📦 My Orders & Bookings",
            "⚙️ Admin Panel",
            "ℹ️ About & Metrics",
        ],
    )

    st.sidebar.divider()
    st.sidebar.subheader("📡 Weather Station")
    station_keys = list(WEATHER_STATIONS.keys())
    cur_key = st.session_state.weather["station_key"]
    selected = st.sidebar.selectbox(
        "Station",
        station_keys,
        index=station_keys.index(cur_key),
        format_func=lambda k: f"{WEATHER_STATIONS[k]['icon']} {WEATHER_STATIONS[k]['name']}",
    )
    if selected != cur_key:
        set_station(selected, False)
        st.rerun()

    w = st.session_state.weather
    st.sidebar.caption(f"{w['temp']}°C • {w['humidity']}% RH • {w['rainfall']} mm rain")

    st.sidebar.divider()
    st.sidebar.subheader("👤 Account")
    user = st.session_state.user
    if user:
        st.sidebar.success(f"{user['name']} ({user['role']})")
        if st.sidebar.button("Sign Out", use_container_width=True):
            st.session_state.user = None
            st.rerun()
    else:
        tab_login, tab_reg = st.sidebar.tabs(["Sign In", "Register"])
        with tab_login:
            role = st.radio("Role", ["farmer", "admin"], horizontal=True, key="login_role")
            ident = st.text_input("Email or Admin Username", key="login_ident")
            pw = st.text_input("Password", type="password", key="login_pw")
            if st.button("Sign In", use_container_width=True, key="btn_login"):
                clean_ident = ident.strip().lower()
                if role == "admin":
                    if clean_ident == ADMIN_USER and check_password_hash(ADMIN_HASH, pw):
                        st.session_state.user = {"name": "Store Admin", "email": clean_ident, "role": "admin"}
                        st.rerun()
                    else:
                        st.error("Wrong admin username or password.")
                else:
                    with db() as d:
                        farmer = next((f for f in d["farmers"] if f["email"] == clean_ident), None)
                    if not farmer or not farmer.get("pw") or not check_password_hash(farmer["pw"], pw):
                        st.error("Wrong email or password. Register first if new.")
                    elif not farmer.get("active", True):
                        st.error("This farmer account is inactive.")
                    else:
                        st.session_state.user = {"name": farmer["name"], "email": clean_ident, "role": "farmer"}
                        st.rerun()
        with tab_reg:
            r_name = st.text_input("Full Name", key="reg_name")
            r_email = st.text_input("Email", key="reg_email")
            r_phone = st.text_input("10-digit Phone", key="reg_phone")
            r_village = st.text_input("Village", key="reg_village")
            r_pw = st.text_input("Password (min 6 chars)", type="password", key="reg_pw")
            if st.button("Create Farmer Account", use_container_width=True, key="btn_reg"):
                email_clean = r_email.strip().lower()
                if not r_name.strip() or not r_village.strip() or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email_clean) or not re.fullmatch(r"\d{10}", r_phone.strip()):
                    st.error("Enter name, village, valid email, and 10-digit phone.")
                elif len(r_pw) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    with db() as d:
                        existing = next((f for f in d["farmers"] if f["email"] == email_clean), None)
                        if existing and existing.get("pw"):
                            st.error("This email is already registered.")
                        elif existing and existing["phone"] != r_phone.strip():
                            st.error("Use the phone number added by the admin.")
                        else:
                            if not existing:
                                num = max([int(x["id"][3:]) for x in d["farmers"]] or [100]) + 1
                                existing = {
                                    "id": f"FM-{num}",
                                    "name": r_name.strip(),
                                    "email": email_clean,
                                    "phone": r_phone.strip(),
                                    "village": r_village.strip(),
                                    "active": True,
                                }
                                d["farmers"].insert(0, existing)
                            existing["pw"] = generate_password_hash(r_pw)
                            st.success("Registered! You can sign in now.")
    return page


def page_home():
    st.title("🌾 Smart Farming Assistant")
    st.write("Crop recommendation, regional yield forecasting, leaf weed detection, and farm equipment store.")

    w = st.session_state.weather
    station = WEATHER_STATIONS[w["station_key"]]
    st.subheader(f"{station['icon']} Live Field Weather — {station['name']}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Temperature", f"{w['temp']}°C", station["condition"])
    c2.metric("Humidity", f"{w['humidity']}%")
    c3.metric("Rainfall", f"{w['rainfall']} mm")
    c4.metric("Wind / Rain Chance", station["wind"], f"{station['rain_chance']}% rain")

    st.info(f"**Field Advisory:** {station['advisory']} *(Updated at {w['updated_at']})*")
    if st.button("🔄 Refresh Weather Telemetry"):
        set_station(w["station_key"], micro_variation=True)
        st.rerun()

    st.divider()
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("### 🌱 Crop Recommendation")
        st.write("Rank the top 3 crops from soil NPK, pH, and live climate readings.")
    with col2:
        st.markdown("### 📊 Yield Prediction")
        st.write("Forecast per-hectare and total harvest production by state, district, and season.")
    with col3:
        st.markdown("### 🔍 Weed Detection")
        st.write("Classify leaf photos into healthy crop, grassy weed, or broadleaf weed.")


def page_crop():
    st.title("🌱 Crop Recommendation")
    st.write("Auto-syncs climate readings from the active weather station or lets you pick a soil preset.")

    preset_cols = st.columns(5)
    for idx, (label, vals) in enumerate(SOIL_PRESETS.items()):
        if preset_cols[idx].button(label, use_container_width=True):
            st.session_state.crop_inputs = dict(vals)
            st.rerun()
    if preset_cols[4].button("📡 Re-sync Weather", use_container_width=True):
        w = st.session_state.weather
        st.session_state.crop_inputs["temperature"] = w["temp"]
        st.session_state.crop_inputs["humidity"] = w["humidity"]
        st.session_state.crop_inputs["rainfall"] = w["rainfall"]
        st.rerun()

    ci = st.session_state.crop_inputs
    with st.form("crop_form"):
        c1, c2 = st.columns(2)
        n_val = c1.number_input("Nitrogen (N) [kg/ha]", min_value=0.0, max_value=140.0, value=float(ci["N"]), step=1.0)
        p_val = c2.number_input("Phosphorus (P) [kg/ha]", min_value=5.0, max_value=145.0, value=float(ci["P"]), step=1.0)
        k_val = c1.number_input("Potassium (K) [kg/ha]", min_value=5.0, max_value=205.0, value=float(ci["K"]), step=1.0)
        ph_val = c2.number_input("Soil pH", min_value=3.5, max_value=9.5, value=float(ci["ph"]), step=0.1)
        temp_val = c1.number_input("Temperature (°C)", min_value=8.0, max_value=45.0, value=float(ci["temperature"]), step=0.1)
        hum_val = c2.number_input("Humidity (%)", min_value=14.0, max_value=100.0, value=float(ci["humidity"]), step=0.5)
        rain_val = st.number_input("Rainfall (mm)", min_value=20.0, max_value=300.0, value=float(ci["rainfall"]), step=0.5)
        submitted = st.form_submit_button("Analyze Soil & Recommend", type="primary")

    if submitted:
        payload = {
            "N": n_val,
            "P": p_val,
            "K": k_val,
            "ph": ph_val,
            "temperature": temp_val,
            "humidity": hum_val,
            "rainfall": rain_val,
        }
        st.session_state.crop_inputs = payload
        with st.spinner("Evaluating NPK balance and climate compatibility..."):
            results = predict_crop(payload)
        best = results[0]
        st.success(f"**Best Match: {best['name']}** ({best['probability']}% confidence)")
        st.caption(best["note"])
        st.subheader("Top 3 Crop Probabilities")
        for item in results:
            st.write(f"**{item['name']}** — {item['probability']}%")
            st.progress(max(0, min(100, int(item["probability"]))))


def page_yield():
    st.title("📊 Yield Prediction")
    st.write("Select location, cropping season, crop variety, and cultivated area to estimate harvest production.")

    c1, c2 = st.columns(2)
    state = c1.selectbox("State", list(STATE_DISTRICTS.keys()))
    district = c2.selectbox("District", STATE_DISTRICTS[state])

    with st.form("yield_form"):
        f1, f2 = st.columns(2)
        season = f1.selectbox("Season", ["Kharif", "Rabi", "Zaid", "Whole Year"])
        crop_name = f2.selectbox("Crop", ["Rice", "Wheat", "Maize", "Coconut", "Sugarcane", "Cotton"])
        year = f1.number_input("Crop Year", min_value=2000, max_value=2030, value=2026, step=1)
        area = f2.number_input("Cultivated Area (hectares)", min_value=0.1, max_value=10000.0, value=2.5, step=0.1)
        submitted = st.form_submit_button("Estimate Harvest Yield", type="primary")

    if submitted:
        try:
            with st.spinner("Running regional yield regression model..."):
                res = predict_yield(district, crop_name, season, int(year), float(area))
            m1, m2, m3 = st.columns(3)
            m1.metric("Predicted Yield Rate", f"{res['yieldPerHa']} {res['unit']} / ha")
            m2.metric("Estimated Total Production", f"{res['total']} {res['unit']}")
            m3.metric("Matched Dataset Season", res["season"])
        except ValueError as exc:
            st.warning(str(exc))


def page_weed():
    st.title("🔍 Weed Detection")
    st.write("Upload a clear field photo (JPG, PNG, or WebP, max 5 MB) to classify healthy crop vs. weed species.")

    uploaded = st.file_uploader("Plant / Leaf Photo", type=["jpg", "jpeg", "png", "webp"])
    if uploaded is None:
        return
    if uploaded.size > 5 * 1024 * 1024:
        st.error("File is too large. Maximum allowed size is 5 MB.")
        return

    col_img, col_res = st.columns(2)
    col_img.image(uploaded, caption=f"{uploaded.name} ({round(uploaded.size / 1024)} KB)", use_container_width=True)

    if col_res.button("Classify Image", type="primary"):
        try:
            with st.spinner("Scanning leaf texture and venation patterns..."):
                uploaded.seek(0)
                res = predict_weed(uploaded)
            col_res.success(f"**Predicted Class:** {res['label']}")
            col_res.info(res["advice"])
            col_res.write(f"**Model Confidence:** {res['confidence']}%")
            col_res.progress(max(0, min(100, int(res["confidence"]))))
        except Exception as exc:
            col_res.error(f"Prediction failed: {exc}")


def page_store():
    st.title("🛠️ Tool Store & Equipment Booking")
    user = st.session_state.user

    with db() as d:
        tools = d["tools"]
        bookings = d["bookings"]

    cats = ["All"] + sorted({t["category"] for t in tools})
    f1, f2 = st.columns([2, 1])
    query = f1.text_input("Search tools or machinery")
    cat = f2.selectbox("Category", cats)

    filtered = [
        t
        for t in tools
        if (cat == "All" or t["category"] == cat)
        and (not query.strip() or query.lower() in t["name"].lower() or query.lower() in t["description"].lower())
    ]

    for tool in filtered:
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1.5, 2])
            c1.markdown(f"### {tool['image']} {tool['name']}")
            c1.caption(f"{tool['category']} • Rating ⭐ {tool.get('rating', 4.5)} • Stock: {tool['stock']}")
            c1.write(tool["description"])
            if tool["mode"] in ("buy", "both"):
                c2.metric("Buy Price", f"₹{tool['price']:,}")
            if tool["mode"] in ("book", "both"):
                c2.metric("Rent / Day", f"₹{tool['rentPerDay']:,}")

            with c3:
                if not user:
                    st.caption("Sign in via the sidebar to buy or book.")
                else:
                    if tool["mode"] in ("buy", "both"):
                        if st.button("Add to Cart", key=f"cart_{tool['id']}", disabled=tool["stock"] <= 0):
                            cur_qty = st.session_state.cart.get(tool["id"], 0)
                            if cur_qty + 1 > tool["stock"]:
                                st.warning(f"Only {tool['stock']} in stock.")
                            else:
                                st.session_state.cart[tool["id"]] = cur_qty + 1
                                st.success("Added to cart.")
                    if tool["mode"] in ("book", "both"):
                        with st.expander("Book Rental"):
                            s_date = st.date_input("Start Date", min_value=dt.date.today(), key=f"sd_{tool['id']}")
                            n_days = st.number_input("Days", min_value=1, max_value=60, value=2, key=f"nd_{tool['id']}")
                            deliv = st.selectbox("Delivery", ["Pickup", "Delivery"], key=f"dl_{tool['id']}")
                            addr = st.text_input("Address (if Delivery)", key=f"ad_{tool['id']}")
                            if st.button("Confirm Booking", key=f"bk_{tool['id']}", disabled=tool["stock"] <= 0):
                                wanted = booking_days(s_date.isoformat(), int(n_days))
                                clash = any(
                                    x["toolId"] == tool["id"]
                                    and x["status"] in ("Pending", "Approved")
                                    and bool(booking_days(x["startDate"], x["days"]) & wanted)
                                    for x in bookings
                                )
                                if clash:
                                    st.error("One or more selected dates are already booked.")
                                else:
                                    rent = tool["rentPerDay"] * int(n_days)
                                    dep = round(rent * 0.2)
                                    fee = 250 if deliv == "Delivery" else 0
                                    with db() as d_w:
                                        bk = {
                                            "id": next_id("BK", d_w["bookings"]),
                                            "farmerEmail": user["email"],
                                            "toolId": tool["id"],
                                            "toolName": tool["name"],
                                            "date": dt.datetime.now(dt.timezone.utc).isoformat(),
                                            "startDate": s_date.isoformat(),
                                            "days": int(n_days),
                                            "deliveryOption": deliv,
                                            "address": addr.strip(),
                                            "rentPerDay": tool["rentPerDay"],
                                            "rentSubtotal": rent,
                                            "deposit": dep,
                                            "deliveryFee": fee,
                                            "total": rent + dep + fee,
                                            "status": "Pending",
                                            "rejectReason": "",
                                        }
                                        d_w["bookings"].insert(0, bk)
                                    st.success(f"Booking {bk['id']} submitted (₹{bk['total']:,}).")

    if user and st.session_state.cart:
        st.divider()
        st.subheader("🛒 Shopping Cart")
        tool_map = {t["id"]: t for t in tools}
        subtotal = 0
        for tid, qty in list(st.session_state.cart.items()):
            t = tool_map.get(tid)
            if not t:
                continue
            line = t["price"] * qty
            subtotal += line
            cc1, cc2, cc3 = st.columns([3, 1, 1])
            cc1.write(f"**{t['name']}** × {qty}")
            cc2.write(f"₹{line:,}")
            if cc3.button("Remove", key=f"rm_{tid}"):
                del st.session_state.cart[tid]
                st.rerun()
        fee = 0 if subtotal > 2000 else 120
        st.write(f"Subtotal: **₹{subtotal:,}** | Delivery: **₹{fee}** | Total: **₹{subtotal + fee:,}**")
        with st.form("checkout_form"):
            c_name = st.text_input("Recipient Name", value=user["name"])
            c_phone = st.text_input("Phone")
            c_addr = st.text_input("Address")
            c_village = st.text_input("Village / Town")
            c_pay = st.selectbox("Payment Method", ["Cash on Delivery", "UPI"])
            if st.form_submit_button("Place Order", type="primary"):
                with db() as d_w:
                    items = []
                    ok = True
                    for tid, qty in st.session_state.cart.items():
                        t = next((x for x in d_w["tools"] if x["id"] == tid), None)
                        if not t or t["stock"] < qty:
                            st.error(f"Insufficient stock for {tid}.")
                            ok = False
                            break
                        t["stock"] -= qty
                        items.append({"toolId": t["id"], "name": t["name"], "price": t["price"], "qty": qty, "lineTotal": qty * t["price"]})
                    if ok and items:
                        sub = sum(i["lineTotal"] for i in items)
                        d_fee = 0 if sub > 2000 else 120
                        order = {
                            "id": next_id("OD", d_w["orders"]),
                            "farmerEmail": user["email"],
                            "date": dt.datetime.now(dt.timezone.utc).isoformat(),
                            "items": items,
                            "subtotal": sub,
                            "deliveryCharge": d_fee,
                            "total": sub + d_fee,
                            "paymentMethod": c_pay,
                            "customer": {"name": c_name, "phone": c_phone, "address": c_addr, "village": c_village},
                            "status": "Placed",
                        }
                        d_w["orders"].insert(0, order)
                        st.session_state.cart = {}
                        st.success(f"Order {order['id']} placed!")
                        st.rerun()


def page_orders():
    st.title("📦 My Orders & Bookings")
    user = st.session_state.user
    if not user:
        st.info("Please sign in from the sidebar to view your orders and equipment bookings.")
        return

    with db() as d:
        orders = [o for o in d["orders"] if user["role"] == "admin" or o["farmerEmail"] == user["email"]]
        bookings = [b for b in d["bookings"] if user["role"] == "admin" or b["farmerEmail"] == user["email"]]

    st.subheader("Tool Orders")
    if not orders:
        st.caption("No orders yet.")
    for o in orders:
        with st.container(border=True):
            st.write(f"**{o['id']}** • Status: `{o['status']}` • Total: **₹{o['total']:,}**")
            st.caption(", ".join(f"{i['name']} × {i['qty']}" for i in o["items"]))
            if o["status"] == "Placed" and st.button("Cancel Order", key=f"cancel_od_{o['id']}"):
                with db() as d_w:
                    target = next((x for x in d_w["orders"] if x["id"] == o["id"]), None)
                    if target and target["status"] == "Placed":
                        for it in target["items"]:
                            t = next((x for x in d_w["tools"] if x["id"] == it["toolId"]), None)
                            if t:
                                t["stock"] += it["qty"]
                        target["status"] = "Cancelled"
                st.rerun()

    st.subheader("Equipment Bookings")
    if not bookings:
        st.caption("No bookings yet.")
    for b in bookings:
        with st.container(border=True):
            st.write(f"**{b['id']}** — {b['toolName']} • `{b['status']}` • Total: **₹{b['total']:,}**")
            st.caption(f"Start: {b['startDate']} ({b['days']} days) • {b['deliveryOption']}")
            if b["status"] in ("Pending", "Approved") and st.button("Cancel Booking", key=f"cancel_bk_{b['id']}"):
                with db() as d_w:
                    target = next((x for x in d_w["bookings"] if x["id"] == b["id"]), None)
                    if target and target["status"] in ("Pending", "Approved"):
                        if target["status"] == "Approved":
                            t = next((x for x in d_w["tools"] if x["id"] == target["toolId"]), None)
                            if t:
                                t["stock"] += 1
                        target["status"] = "Cancelled"
                st.rerun()


def page_admin():
    st.title("⚙️ Admin Panel")
    user = st.session_state.user
    if not user or user["role"] != "admin":
        st.warning("Sign in as Store Admin in the sidebar to access admin controls.")
        return

    with db() as d:
        tools, orders, bookings, farmers = d["tools"], d["orders"], d["bookings"], d["farmers"]

    t1, t2, t3 = st.tabs(["Stock", "Bookings & Orders", "Farmers"])
    with t1:
        for t in tools:
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.write(f"{t['image']} **{t['name']}** (`{t['id']}`)")
            new_stock = c2.number_input("Stock", min_value=0, value=int(t["stock"]), key=f"adm_st_{t['id']}")
            if c3.button("Save", key=f"adm_sv_{t['id']}"):
                with db() as d_w:
                    item = next((x for x in d_w["tools"] if x["id"] == t["id"]), None)
                    if item:
                        item["stock"] = int(new_stock)
                st.success(f"Updated {t['name']} stock.")
        if st.button("Reset Demo Store Data"):
            with db() as d_w:
                d_w.update({k: v for k, v in fresh_db_state().items() if k != "farmers"})
            st.rerun()

    with t2:
        st.subheader("Bookings")
        for b in bookings:
            with st.container(border=True):
                st.write(f"**{b['id']}** • {b['toolName']} • {b['farmerEmail']} • `{b['status']}`")
                if b["status"] == "Pending":
                    b1, b2 = st.columns(2)
                    if b1.button("Approve", key=f"ap_{b['id']}"):
                        with db() as d_w:
                            bk = next((x for x in d_w["bookings"] if x["id"] == b["id"]), None)
                            t = next((x for x in d_w["tools"] if x["id"] == b["toolId"]), None)
                            if bk and t and t["stock"] > 0:
                                t["stock"] -= 1
                                bk["status"] = "Approved"
                        st.rerun()
                    if b2.button("Reject", key=f"rj_{b['id']}"):
                        with db() as d_w:
                            bk = next((x for x in d_w["bookings"] if x["id"] == b["id"]), None)
                            if bk:
                                bk["status"] = "Rejected"
                                bk["rejectReason"] = "Rejected by admin"
                        st.rerun()
        st.subheader("Orders")
        for o in orders:
            st.write(f"**{o['id']}** • {o['farmerEmail']} • ₹{o['total']:,} • `{o['status']}`")

    with t3:
        for f in farmers:
            st.write(f"**{f['id']}** — {f['name']} ({f['email']}) • {f['village']} • Active: {f.get('active', True)}")


def page_about():
    st.title("ℹ️ About Smart Farming Assistant")
    st.write(
        "Unified decision-support app combining Crop Recommendation, Regional Yield Forecasting, "
        "MobileNetV2 Weed Detection, and an Equipment Store."
    )
    metrics_path = MODELS_DIR / "metrics.json"
    if metrics_path.exists():
        metrics = json.loads(metrics_path.read_text(encoding="utf8"))
        c1, c2, c3 = st.columns(3)
        c1.metric("Crop Classifier Accuracy", f"{metrics.get('crop_accuracy', 0) * 100:.2f}%")
        c2.metric("Yield Regressor R² (log)", f"{metrics.get('yield_r2_log', 0):.4f}")
        c3.metric("Weed Detector Accuracy", f"{metrics.get('weed_accuracy', 0) * 100:.2f}%")


def main():
    st.set_page_config(page_title="Smart Farming Assistant", page_icon="🌾", layout="wide")
    init_session_state()
    page = render_sidebar()
    routes = {
        "🏠 Home & Weather": page_home,
        "🌱 Crop Recommendation": page_crop,
        "📊 Yield Prediction": page_yield,
        "🔍 Weed Detection": page_weed,
        "🛠️ Tool Store": page_store,
        "📦 My Orders & Bookings": page_orders,
        "⚙️ Admin Panel": page_admin,
        "ℹ️ About & Metrics": page_about,
    }
    routes[page]()


if __name__ == "__main__":
    main()
