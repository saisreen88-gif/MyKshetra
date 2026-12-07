import os
import joblib
import pandas as pd
import mysql.connector


from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from mysql.connector.errors import IntegrityError

from zoneinfo import ZoneInfo
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta
from threading import Lock
import bcrypt

load_dotenv()

# =====================================================
# APP INITIALIZATION
# =====================================================

app = FastAPI(title="KSHETRA Crop Stress Prediction")
# Prevent repeated weather API requests
weather_refresh_lock = Lock()

weather_retry_after = {
    "Hyderabad": None,
    "Rangareddy": None
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "null",
    "http://127.0.0.1:5500",
    "http://localhost:5500",
     "https://mykhetra-frontend.onrender.com"
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# =====================================================
# LOAD TRAINED ML MODEL
# =====================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

bundle = joblib.load(
    os.path.join(BASE_DIR, "crop_stress_model.pkl")
) 
# os.path.join: It combines the directory and filename to create the complete file path.

model = bundle["model"]
FEATURES = bundle["features"]


# =====================================================
# MYSQL DATABASE CONNECTION
# =====================================================

def get_db_connection():

    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME", "kshetra"),
        ssl_disabled=False
    )
class SignupInput(BaseModel):
    name: str
    email: str
    password: str


class LoginInput(BaseModel):
    email: str
    password: str
@app.post("/auth/signup")
def signup(user: SignupInput):

    name = user.name.strip()
    email = user.email.strip().lower()
    password = user.password

    if not name or not email or not password:
        raise HTTPException(
            status_code=400,
            detail="All fields are required"
        )

    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 8 characters"
        )

    hashed_password = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT user_id FROM users WHERE email = %s",
            (email,)
        )

        if cursor.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Email already registered"
            )

        cursor.execute(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (name, email, hashed_password)
        )

        db.commit()

        return {
            "message": "Account created successfully",
            "user_id": cursor.lastrowid
        }

    finally:
        cursor.close()
        db.close()

@app.post("/auth/login")
def login(user: LoginInput):

    email = user.email.strip().lower()
    password = user.password

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT user_id, name, email, password_hash
            FROM users
            WHERE email = %s
            """,
            (email,)
        )

        existing_user = cursor.fetchone()

        if not existing_user:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        password_matches = bcrypt.checkpw(
            password.encode("utf-8"),
            existing_user["password_hash"].encode("utf-8")
        )

        if not password_matches:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        return {
            "message": "Login successful",
            "user_id": existing_user["user_id"],
            "name": existing_user["name"],
            "email": existing_user["email"]
        }

    finally:
        cursor.close()
        db.close()
# =====================================================
# INPUT DATA MODEL
# =====================================================

class CropInput(BaseModel):

    crop_type: str
    soil_type: str
    growth_stage: str
    irrigation_source: str

    days_since_last_irrigation: int
    past_stress_events: int
    soil_moisture_pct: float

    temperature_c: float
    humidity_pct: float

    rainfall_last_7d_mm: float
    rainfall_forecast_3d_mm: float


class FieldActionInput(BaseModel):
    field_id: str
    action_type: str
    remarks: str = ""


# =====================================================
# HOME ENDPOINT
# =====================================================

@app.get("/")
def home():

    return {
        "project": "KSHETRA",
        "message": "Crop Stress Prediction API is running"
    }


# =====================================================
# MODEL INFORMATION
# =====================================================

@app.get("/model-info")
def model_info():

    return {
        "algorithm": "Random Forest Classifier",
        "input_features": FEATURES,
        "accuracy": round(bundle["accuracy"] * 100, 2),
        "classes": bundle["classes"]
    }


# =====================================================
# INDIVIDUAL CROP PREDICTION
# =====================================================

@app.post("/predict")
def predict(data: CropInput):

    input_data = pd.DataFrame([data.model_dump()])
    input_data = input_data[FEATURES]

    prediction = model.predict(input_data)[0]

    probabilities = model.predict_proba(input_data)[0]

    probability_output = {
        str(label): round(float(prob) * 100, 2)
        for label, prob in zip(model.classes_, probabilities)
    }

    if prediction == "High":
        priority = "High"

    elif prediction == "Medium":
        priority = "Moderate"

    else:
        priority = "Low"

    return {
        "predicted_stress_level": str(prediction),
        "probabilities": probability_output,
        "irrigation_priority": priority
    }


# =====================================================
# DATABASE CONNECTION TEST
# =====================================================

@app.get("/db-test")
def db_test():

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("SELECT COUNT(*) FROM Predictions")

        count = cursor.fetchone()[0]

        return {
            "database": "Connected successfully",
            "total_predictions": count
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()


# =====================================================
# DASHBOARD SUMMARY
# =====================================================

@app.post("/dashboard/field-action")
def save_field_action(data: FieldActionInput):

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO field_actions
            (field_id, action_type, remarks)
            VALUES (%s, %s, %s)
        """, (
            data.field_id,
            data.action_type,
            data.remarks
        ))

        db.commit()

        return {
            "message": "Action saved successfully",
            "field_id": data.field_id,
            "action_type": data.action_type
        }

    except Exception as e:
        if db:
            db.rollback()

        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()

@app.get("/dashboard/summary")
def dashboard_summary():

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                COUNT(*) AS total_fields,
                SUM(CASE
                    WHEN p.predicted_risk = 'High'
                    THEN 1 ELSE 0
                END) AS high_risk,
                SUM(CASE
                    WHEN p.predicted_risk = 'Medium'
                    THEN 1 ELSE 0
                END) AS medium_risk,
                SUM(CASE
                    WHEN p.predicted_risk = 'Low'
                    THEN 1 ELSE 0
                END) AS low_risk
            FROM Predictions p
        """)

        result = cursor.fetchone()

        return result

    except Exception as e:

        raise HTTPException(status_code=500, detail=str(e))

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()





# =====================================================
# FIELD-WISE PREDICTIONS - DISTRICT SPECIFIC
# =====================================================

@app.get("/dashboard/fields")
def dashboard_fields(district: str):

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Check whether district exists
        cursor.execute("""
            SELECT district_id, district_name
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            )

        # Fetch latest prediction and previous
        # High-risk probability for each field
        cursor.execute("""
            SELECT
                f.field_id,
                f.field_area_acres,

                o.crop_type,
                o.soil_type,
                o.soil_moisture_pct,
                o.temperature_c,
                o.humidity_pct,
                o.water_available_kl,

                p.predicted_risk,
                p.low_probability,
                p.medium_probability,
                p.high_probability,
                p.irrigation_priority,
                p.predicted_at,

                (
                    SELECT previous_p.high_probability
                    FROM Field_Observations previous_o

                    JOIN Predictions previous_p
                        ON previous_p.observation_id =
                           previous_o.observation_id

                    WHERE previous_o.field_id = o.field_id

                    AND (
                        previous_o.observed_at < o.observed_at
                        OR (
                            previous_o.observed_at = o.observed_at
                            AND previous_o.observation_id < o.observation_id
                        )
                    )

                    ORDER BY
                        previous_o.observed_at DESC,
                        previous_o.observation_id DESC

                    LIMIT 1
                ) AS previous_high_probability

            FROM Districts d

            JOIN Villages v
                ON d.district_id = v.district_id

            JOIN Fields f
                ON v.village_id = f.village_id

            JOIN Field_Observations o
                ON f.field_id = o.field_id

            JOIN Predictions p
                ON o.observation_id = p.observation_id

            WHERE d.district_id = %s

            AND NOT EXISTS (
                SELECT 1
                FROM Field_Observations newer
                WHERE newer.field_id = o.field_id
                AND (
                    newer.observed_at > o.observed_at
                    OR (
                        newer.observed_at = o.observed_at
                        AND newer.observation_id > o.observation_id
                    )
                )
            )

            ORDER BY
                CASE p.irrigation_priority 
                    WHEN 'High' THEN 1
                    WHEN 'Moderate' THEN 2
                    WHEN 'Low' THEN 3
                    ELSE 4
                END,
                p.high_probability DESC
        """, (district_record["district_id"],))

        records = cursor.fetchall()

        return {
            "district": district_record["district_name"],
            "total_records": len(records),
            "fields": records
        }

    except HTTPException:
        raise

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()


# =====================================================
# WATER AVAILABILITY OVERVIEW - DISTRICT SPECIFIC
# =====================================================


@app.get("/dashboard/water-availability")
def dashboard_water_availability(district: str):

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Get district and its total water capacity
        cursor.execute("""
            SELECT
                district_id,
                district_name,
                total_water_capacity_kl
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            )

        district_id = district_record["district_id"]
        total_capacity = district_record["total_water_capacity_kl"]

        # Get latest water availability for each field
        cursor.execute("""
            WITH RankedObservations AS (
                SELECT
                    observation_id,
                    field_id,
                    water_available_kl,
                    ROW_NUMBER() OVER (
                        PARTITION BY field_id
                        ORDER BY observed_at DESC, observation_id DESC
                    ) AS rn
                FROM Field_Observations
            )

            SELECT
                COUNT(DISTINCT f.field_id) AS total_fields,

                COUNT(DISTINCT CASE
                    WHEN o.water_available_kl IS NOT NULL
                    THEN f.field_id
                END) AS fields_with_water_data,

                ROUND(SUM(o.water_available_kl), 2)
                    AS total_available_water_kl,

                ROUND(AVG(o.water_available_kl), 2)
                    AS average_water_per_field_kl

            FROM Villages v

            JOIN Fields f
                ON f.village_id = v.village_id

            LEFT JOIN RankedObservations o
                ON o.field_id = f.field_id
                AND o.rn = 1

            WHERE v.district_id = %s
        """, (district_id,))
        result = cursor.fetchone()

        available_water = float(
            result["total_available_water_kl"] or 0
        )

        available_percentage = None
        shortage_percentage = None

        # Calculate percentages only when a valid capacity exists
        if total_capacity is not None and float(total_capacity) > 0:

            available_percentage = round(
                (available_water / float(total_capacity)) * 100, 2
            )

            shortage_percentage = round(
                100 - available_percentage, 2
            )

        return {
    "district": district_record["district_name"],
    "total_fields": result["total_fields"] or 0,
    "fields_with_water_data": result["fields_with_water_data"] or 0,
    "total_available_water_kl": available_water,
    "average_water_per_field_kl": float(
        result["average_water_per_field_kl"] or 0
    ),
    "total_water_capacity_kl": (
        float(total_capacity)
        if total_capacity is not None else None
    ),
    "available_water_percentage": available_percentage,
    "shortage_percentage": shortage_percentage
}

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()

# =====================================================
# IRRIGATION PRIORITY LIST
# =====================================================

@app.get("/dashboard/priorities")
def dashboard_priorities():

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                f.field_id,
                f.field_area_acres,
                o.crop_type,
                o.soil_moisture_pct,
                o.water_available_kl,
                p.predicted_risk,
                p.high_probability,
                p.irrigation_priority

            FROM Predictions p

            JOIN Field_Observations o
                ON p.observation_id = o.observation_id

            JOIN Fields f
                ON o.field_id = f.field_id

            ORDER BY
                CASE p.irrigation_priority
                    WHEN 'High' THEN 1
                    WHEN 'Moderate' THEN 2
                    WHEN 'Low' THEN 3
                    ELSE 4
                END,
                p.high_probability DESC
        """)

        records = cursor.fetchall()

        return {
            "total_priorities": len(records),
            "priorities": records
        }

    except Exception as e:

        raise HTTPException(status_code=500, detail=str(e))

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()


# =====================================================
# CROP-WISE RISK SUMMARY
# =====================================================

@app.get("/dashboard/crops")
def dashboard_crops():

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                o.crop_type,
                p.predicted_risk,
                COUNT(*) AS total_fields

            FROM Predictions p

            JOIN Field_Observations o
                ON p.observation_id = o.observation_id

            GROUP BY
                o.crop_type,
                p.predicted_risk

            ORDER BY o.crop_type
        """)

        records = cursor.fetchall()

        return {
            "crop_risk_summary": records
        }

    except Exception as e:

        raise HTTPException(status_code=500, detail=str(e))

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()




# =====================================================
# SOIL MOISTURE DASHBOARD - DISTRICT SPECIFIC
# =====================================================

@app.get("/dashboard/moisture")
def dashboard_moisture(district: str):

    db = None
    cursor = None

    try:

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # ---------------------------------------------
        # CHECK DISTRICT
        # ---------------------------------------------

        cursor.execute("""
            SELECT district_id, district_name
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            ) 

        district_id = district_record["district_id"]

        # ---------------------------------------------
        # CURRENT AVERAGE SOIL MOISTURE
        # Latest observation for each field
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                COUNT(*) AS total_fields,
                ROUND(AVG(o.soil_moisture_pct), 2)
                    AS average_soil_moisture

            FROM Villages v

            JOIN Fields f
                ON f.village_id = v.village_id

            JOIN Field_Observations o
                ON o.field_id = f.field_id

            WHERE v.district_id = %s

            AND NOT EXISTS (
                SELECT 1
                FROM Field_Observations newer
                WHERE newer.field_id = o.field_id
                AND (
                    newer.observed_at > o.observed_at
                    OR (
                        newer.observed_at = o.observed_at
                        AND newer.observation_id > o.observation_id
                    )
                )
            )
        """, (district_id,))

        summary = cursor.fetchone()

        # ---------------------------------------------
        # MOISTURE DISTRIBUTION BY RISK
        # Latest observation for each field
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                p.predicted_risk,
                COUNT(*) AS total_fields,
                ROUND(AVG(o.soil_moisture_pct), 2)
                    AS average_soil_moisture

            FROM Villages v

            JOIN Fields f
                ON f.village_id = v.village_id

            JOIN Field_Observations o
                ON o.field_id = f.field_id

            JOIN Predictions p
                ON p.observation_id = o.observation_id

            WHERE v.district_id = %s

            AND NOT EXISTS (
                SELECT 1
                FROM Field_Observations newer
                WHERE newer.field_id = o.field_id
                AND (
                    newer.observed_at > o.observed_at
                    OR (
                        newer.observed_at = o.observed_at
                        AND newer.observation_id > o.observation_id
                    )
                )
            )

            GROUP BY p.predicted_risk

            ORDER BY
                CASE p.predicted_risk
                    WHEN 'High' THEN 1
                    WHEN 'Medium' THEN 2
                    WHEN 'Low' THEN 3
                    ELSE 4
                END
        """, (district_id,))

        distribution = cursor.fetchall()

        # ---------------------------------------------
        # HISTORICAL MOISTURE TREND
        # Daily average using ALL observations
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                DATE(o.observed_at) AS observation_date,

                ROUND(
                    AVG(o.soil_moisture_pct), 2
                ) AS average_soil_moisture

            FROM Villages v

            JOIN Fields f
                ON f.village_id = v.village_id

            JOIN Field_Observations o
                ON o.field_id = f.field_id

            WHERE v.district_id = %s

            GROUP BY DATE(o.observed_at)

            ORDER BY observation_date DESC

            LIMIT 5
        """, (district_id,))

        trend = cursor.fetchall()

        # Chronological order for line graph
        trend.reverse()

        # ---------------------------------------------
        # RESPONSE
        # ---------------------------------------------

        return {
            "district": district_record["district_name"],

            "total_fields": summary["total_fields"] or 0,

            "average_soil_moisture":
                float(summary["average_soil_moisture"] or 0),

            "moisture_distribution": [
                {
                    "predicted_risk": record["predicted_risk"],
                    "total_fields": record["total_fields"],
                    "average_soil_moisture":
                        float(record["average_soil_moisture"] or 0)
                }
                for record in distribution
            ],

            "moisture_trend": [
                {
                    "date": str(record["observation_date"]),
                    "average_soil_moisture":
                        float(record["average_soil_moisture"] or 0)
                }
                for record in trend
            ]
        }

    except HTTPException:
        raise

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()

# =====================================================
# VILLAGE-WISE RISK DISTRIBUTION
# =====================================================

@app.get("/dashboard/village-risk")
def dashboard_village_risk(district: str):

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Check whether the district exists
        cursor.execute("""
            SELECT district_id, district_name
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            )

        # Get the latest observation and prediction
        # for every field in each village
        cursor.execute("""
    SELECT
        d.district_name,
        v.village_id,
        v.village_name,

        COUNT(DISTINCT f.field_id) AS total_fields,

        COUNT(DISTINCT CASE
            WHEN p.predicted_risk = 'High'
            THEN f.field_id
        END) AS high_risk,

        COUNT(DISTINCT CASE
            WHEN p.predicted_risk = 'Medium'
            THEN f.field_id
        END) AS medium_risk,

        COUNT(DISTINCT CASE
            WHEN p.predicted_risk = 'Low'
            THEN f.field_id
        END) AS low_risk

    FROM Districts d

    JOIN Villages v
        ON d.district_id = v.district_id

    LEFT JOIN Fields f
        ON v.village_id = f.village_id

    LEFT JOIN (
        SELECT
            fo.field_id,
            MAX(fo.observation_id) AS observation_id
        FROM Field_Observations fo

        JOIN (
            SELECT
                field_id,
                MAX(observed_at) AS latest_time
            FROM Field_Observations
            GROUP BY field_id
        ) latest
            ON fo.field_id = latest.field_id
            AND fo.observed_at = latest.latest_time

        GROUP BY fo.field_id
    ) latest_o
        ON latest_o.field_id = f.field_id

    LEFT JOIN Predictions p
        ON p.observation_id = latest_o.observation_id

    WHERE d.district_id = %s

    GROUP BY
        d.district_id,
        d.district_name,
        v.village_id,
        v.village_name

    ORDER BY v.village_id
""", (district_record["district_id"],))
        records = cursor.fetchall()

        return {
            "district": district_record["district_name"],
            "total_villages": len(records),
            "villages": records
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()



# =====================================================
# LIVE WEATHER DASHBOARD - DISTRICT SPECIFIC
# =====================================================

import requests
def fetch_weatherapi_backup(location):

    api_key = os.getenv("WEATHERAPI_KEY")

    if not api_key:
        raise ValueError("WeatherAPI key is missing.")

    response = requests.get(
        "https://api.weatherapi.com/v1/forecast.json",
        params={
            "key": api_key,
            "q": f'{location["latitude"]},{location["longitude"]}',
            "days": 3,
            "aqi": "no",
            "alerts": "no"
        },
        timeout=15
    )

    response.raise_for_status()

    return response.json()

@app.get("/dashboard/weather")
def dashboard_weather(district: str):

    db = None
    cursor = None

    try:

        # ---------------------------------------------
        # 1. CONNECT TO DATABASE
        # ---------------------------------------------

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # ---------------------------------------------
        # 2. FIND DISTRICT
        # ---------------------------------------------

        cursor.execute("""
            SELECT district_id
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            )

        district_id = district_record["district_id"]

        # ---------------------------------------------
        # 3. GET LATEST SAVED WEATHER
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                o.temperature_c,
                o.humidity_pct,
                o.rainfall_last_7d_mm,
                o.rainfall_forecast_3d_mm,
                o.weather_code,
                o.observed_at

            FROM Field_Observations o

            JOIN Fields f
                ON o.field_id = f.field_id

            JOIN Villages v
                ON f.village_id = v.village_id

            WHERE v.district_id = %s
            AND o.data_source LIKE 'LIVE_WEATHER_%'

            ORDER BY
                o.observed_at DESC,
                o.observation_id DESC

            LIMIT 1
        """, (district_id,))

        weather = cursor.fetchone()

        if not weather:
            raise HTTPException(
                status_code=404,
                detail="No saved weather data found. Refresh predictions first."
            )

        # ---------------------------------------------
        # 4. RETURN WEATHER DETAILS
        # ---------------------------------------------

        return {
            "district": district,

            "temperature": float(
                weather["temperature_c"]
            ),

            "humidity": float(
                weather["humidity_pct"]
            ),

            "weather_code": weather["weather_code"],

            "rainfall_last_7d": float(
                weather["rainfall_last_7d_mm"]
            ),

            "rainfall_forecast_3d": float(
                weather["rainfall_forecast_3d_mm"]
            ),

            "last_updated": weather["observed_at"].isoformat()
        }

    except HTTPException:
        raise

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()
# =====================================================
# LIVE WEATHER-BASED FIELD PREDICTIONS
# =====================================================


@app.post("/dashboard/refresh-predictions")
def refresh_weather_predictions(district: str):

    db = None
    cursor = None

    locations = {
        "Hyderabad": {
            "latitude": 17.3660,
            "longitude": 78.4760
        },
        "Rangareddy": {
            "latitude": 17.1996,
            "longitude": 78.5492
        }
    }

    if district not in locations:
        raise HTTPException(
            status_code=404,
            detail="District not supported"
        )

    # Allow only one weather refresh at a time
    if not weather_refresh_lock.acquire(timeout=30):
        raise HTTPException(
            status_code=503,
            detail="Another weather refresh is in progress. Please try again."
        )

    try:

        # ---------------------------------------------
        # 1. FETCH LIVE WEATHER
        # ---------------------------------------------
                 # ---------------------------------------------
        # 1. CONNECT TO DATABASE
        # ---------------------------------------------

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT district_id
            FROM Districts
            WHERE district_name = %s
        """, (district,))

        district_record = cursor.fetchone()

        if not district_record:
            raise HTTPException(
                status_code=404,
                detail="District not found"
            )

        district_id = district_record["district_id"]

        # ---------------------------------------------
        # 2. CHECK WEATHER IN DATABASE
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                o.temperature_c,
                o.humidity_pct,
                o.rainfall_last_7d_mm,
                o.rainfall_forecast_3d_mm,
                o.weather_code,
                o.observed_at,
                o.data_source

            FROM Field_Observations o

            JOIN Fields f
                ON o.field_id = f.field_id

            JOIN Villages v
                ON f.village_id = v.village_id

            WHERE v.district_id = %s
            AND o.data_source LIKE 'LIVE_WEATHER_%'

            ORDER BY
                o.observed_at DESC,
                o.observation_id DESC

            LIMIT 1
        """, (district_id,))

        cached_weather = cursor.fetchone()

        now = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).replace(tzinfo=None)

        use_cache = False

        if cached_weather:

            required_values = [
                cached_weather["temperature_c"],
                cached_weather["humidity_pct"],
                cached_weather["rainfall_last_7d_mm"],
                cached_weather["rainfall_forecast_3d_mm"],
                cached_weather["weather_code"]
            ]

            if (
                cached_weather["observed_at"]
                and all(value is not None for value in required_values)
            ):

                age = now - cached_weather["observed_at"]

                if timedelta(0) <= age < timedelta(hours=2):
                    use_cache = True

        # ---------------------------------------------
        # 3. USE DATABASE WEATHER OR FETCH NEW WEATHER
        # ---------------------------------------------

        if use_cache:

            temperature = float(
                cached_weather["temperature_c"]
            )

            humidity = float(
                cached_weather["humidity_pct"]
            )

            rainfall_7d = float(
                cached_weather["rainfall_last_7d_mm"]
            )

            rainfall_3d = float(
                cached_weather["rainfall_forecast_3d_mm"]
            )

            source_tag = cached_weather["data_source"]
            weather_code = int(cached_weather["weather_code"])

        else:

            location = locations[district]

            current_time = datetime.now(
                ZoneInfo("Asia/Kolkata")
            )

            open_meteo_success = False

            # ---------------------------------------------
            # TRY OPEN-METEO FIRST
            # ---------------------------------------------

            retry_time = weather_retry_after[district]

            try:

                # Skip Open-Meteo if it is in cooldown
                if retry_time and current_time < retry_time:
                    raise Exception("Open-Meteo is in cooldown.")

                response = requests.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": location["latitude"],
                        "longitude": location["longitude"],
                        "current": "temperature_2m,relative_humidity_2m,weather_code",
                        "daily": "precipitation_sum",
                        "past_days": 7,
                        "forecast_days": 7,
                        "timezone": "Asia/Kolkata"
                    },
                    timeout=15
                )

                if response.status_code == 429:

                    weather_retry_after[district] = (
                        datetime.now(ZoneInfo("Asia/Kolkata"))
                        + timedelta(minutes=15)
                    )

                    raise Exception("Open-Meteo rate limit reached.")

                response.raise_for_status()

                weather = response.json()

                current = weather["current"]
                daily = weather["daily"]

                today = current["time"][:10]

                past_rainfall = [
                    amount
                    for date, amount in zip(
                        daily["time"],
                        daily["precipitation_sum"]
                    )
                    if date < today
                ][-7:]

                future_rainfall = [
                    amount
                    for date, amount in zip(
                        daily["time"],
                        daily["precipitation_sum"]
                    )
                    if date > today
                ][:3]

                if len(past_rainfall) < 7 or len(future_rainfall) < 3:
                    raise ValueError("Open-Meteo returned incomplete rainfall data.")

                temperature = float(current["temperature_2m"])
                humidity = float(current["relative_humidity_2m"])
                weather_code = int(current["weather_code"])

                rainfall_7d = round(
                    sum(x or 0 for x in past_rainfall), 2
                )

                rainfall_3d = round(
                    sum(x or 0 for x in future_rainfall), 2
                )

                weather_time = datetime.fromisoformat(
                    current["time"]
                )

                source_tag = (
                    "LIVE_WEATHER_"
                    + weather_time.strftime("%Y%m%d_%H%M")
                )

                weather_retry_after[district] = None

                open_meteo_success = True
                print("Open-Meteo successful.")
            except Exception as open_meteo_error:

                print(
                    "Open-Meteo failed. Trying WeatherAPI:",
                    str(open_meteo_error)
                )

            # ---------------------------------------------
            # WEATHERAPI BACKUP
            # ---------------------------------------------

            if not open_meteo_success:

                try:

                    # Use previously saved 7-day rainfall
                    if (
                        not cached_weather
                        or cached_weather["rainfall_last_7d_mm"] is None
                    ):
                        raise ValueError(
                            "No saved 7-day rainfall data is available. "
                            "Cannot generate predictions safely."
                        )

                    rainfall_7d = float(
                        cached_weather["rainfall_last_7d_mm"]
                    )

                    backup_weather = fetch_weatherapi_backup(location)

                    backup_current = backup_weather["current"]

                    forecast_days = backup_weather["forecast"]["forecastday"]

                    if len(forecast_days) < 3:
                        raise ValueError(
                            "WeatherAPI returned incomplete forecast data."
                        )

                    temperature = float(
                        backup_current["temp_c"]
                    )

                    humidity = float(
                        backup_current["humidity"]
                    )

                    # WeatherAPI condition code is different from WMO.
                    # Convert common conditions to approximate WMO codes.
                    condition_code = backup_current["condition"]["code"]

                    if condition_code == 1000:
                        weather_code = 0
                    elif condition_code == 1003:
                        weather_code = 2
                    elif condition_code in [1006, 1009]:
                        weather_code = 3
                    elif condition_code in [1030, 1135, 1147]:
                        weather_code = 45
                    elif condition_code in [1087, 1273, 1276, 1279, 1282]:
                        weather_code = 95
                    elif condition_code in [1063, 1150, 1153, 1180, 1183]:
                        weather_code = 61
                    elif condition_code in [1186, 1189, 1192, 1195]:
                        weather_code = 63
                    elif condition_code in [1210, 1213, 1216, 1219, 1222, 1225]:
                        weather_code = 71
                    else:
                        weather_code = 3

                    # WeatherAPI free forecast gives today + next two days.
                    # Sum the three available daily rainfall values.
                    rainfall_3d = round(
                        sum(
                            float(day["day"]["totalprecip_mm"])
                            for day in forecast_days[:3]
                        ),
                        2
                    )

                    weather_time = datetime.strptime(
                        backup_current["last_updated"],
                        "%Y-%m-%d %H:%M"
                    )

                    source_tag = (
                        "LIVE_WEATHER_API_"
                        + weather_time.strftime("%Y%m%d_%H%M")
                    )

                    print("WeatherAPI backup successful.")

                except Exception as backup_error:

                    raise HTTPException(
                        status_code=503,
                        detail=(
                            "Both weather providers failed. "
                            "Previous saved data was preserved. "
                            + str(backup_error)
                        )
                    )
        # ---------------------------------------------
        # 3. GET LATEST OBSERVATION FOR EACH FIELD
        # ---------------------------------------------

        cursor.execute("""
            SELECT
                f.field_id,
                o.crop_type,
                o.soil_type,
                o.growth_stage,
                o.irrigation_source,
                o.days_since_last_irrigation,
                o.past_stress_events,
                o.soil_moisture_pct,
                o.temperature_c,
                o.humidity_pct,
                o.rainfall_last_7d_mm,
                o.rainfall_forecast_3d_mm,
                o.water_available_kl

            FROM Districts d

            JOIN Villages v
                ON d.district_id = v.district_id

            JOIN Fields f
                ON v.village_id = f.village_id

            JOIN Field_Observations o
                ON f.field_id = o.field_id

            WHERE d.district_id = %s

            AND NOT EXISTS (
                SELECT 1
                FROM Field_Observations newer
                WHERE newer.field_id = o.field_id
                AND (
                    newer.observed_at > o.observed_at
                    OR (
                        newer.observed_at = o.observed_at
                        AND newer.observation_id > o.observation_id
                    )
                )
            )
        """, (district_id,))

        fields = cursor.fetchall()

        if not fields:
            raise HTTPException(
                status_code=404,
                detail="No fields found in this district"
            )

        # ---------------------------------------------
        # 4. PREVENT DUPLICATE WEATHER SNAPSHOTS
        # ---------------------------------------------

        cursor.execute("""
            SELECT field_id
            FROM Field_Observations
            WHERE data_source = %s
        """, (source_tag,))

        already_processed = {
            row["field_id"]
            for row in cursor.fetchall()
        }

        new_fields = [
            field for field in fields
            if field["field_id"] not in already_processed
        ]
        
        if not new_fields:

            if cached_weather and cached_weather["observed_at"]:
                saved_timestamp = cached_weather["observed_at"].isoformat(
                    timespec="minutes"
                )
            else:
                saved_timestamp = datetime.now(
                    ZoneInfo("Asia/Kolkata")
                ).isoformat(timespec="minutes")

            return {
                "message": "This weather snapshot has already been processed.",
                "district": district,
                "updated": False,
                "refreshed_at": saved_timestamp,
                "processed_fields": 0,
                "skipped_fields": len(fields),
                "weather": {
                    "temperature": temperature,
                    "humidity": humidity,
                    "rainfall_last_7d": rainfall_7d,
                    "rainfall_forecast_3d": rainfall_3d
                }
            }
        # ---------------------------------------------
        # 5. UPDATE WEATHER FEATURES
        # ---------------------------------------------

        feature_rows = []

        for field in new_fields:

            field["temperature_c"] = temperature
            field["humidity_pct"] = humidity
            field["rainfall_last_7d_mm"] = rainfall_7d
            field["rainfall_forecast_3d_mm"] = rainfall_3d

            feature_rows.append({
                feature: field[feature]
                for feature in FEATURES
            })

        input_data = pd.DataFrame(
            feature_rows,
            columns=FEATURES
        )

        if input_data.isnull().any().any():
            raise ValueError(
                "Some fields have missing model features. "
                "Prediction refresh cancelled."
            )

        # ---------------------------------------------
        # 6. GENERATE NEW PREDICTIONS
        # ---------------------------------------------

        predicted_classes = model.predict(input_data)

        probabilities = model.predict_proba(input_data)

        # ---------------------------------------------
        # 7. SAVE OBSERVATIONS AND PREDICTIONS
        # ---------------------------------------------

        observation_columns = [
            "field_id"
        ] + FEATURES + [
            "water_available_kl",
            "observed_at",
            "data_source",
            "weather_code"
        ]

        insert_observation_sql = f"""
            INSERT INTO Field_Observations
            ({", ".join(observation_columns)})
            VALUES ({", ".join(["%s"] * len(observation_columns))})
        """

        insert_prediction_sql = """
            INSERT INTO Predictions (
                observation_id,
                predicted_risk,
                low_probability,
                medium_probability,
                high_probability,
                irrigation_priority
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        now = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).replace(tzinfo=None, microsecond=0)
        processed_count = 0
        for index, field in enumerate(new_fields):

            prediction = str(predicted_classes[index])

            probability_map = {
                str(label): float(prob)
                for label, prob in zip(
                    model.classes_,
                    probabilities[index]
                )
            }

            if prediction == "High":
                priority = "High"
            elif prediction == "Medium":
                priority = "Moderate"
            else:
                priority = "Low"

            observation_values = [
                field["field_id"]
            ] + [
                field[feature]
                for feature in FEATURES
            ] + [
                field["water_available_kl"],
                now,
                source_tag,
                weather_code
            ]

            try:
                cursor.execute(
                    insert_observation_sql,
                    observation_values
                )

            except IntegrityError as e:
                if e.errno == 1062:
                    continue
                raise

            observation_id = cursor.lastrowid

            cursor.execute(
                insert_prediction_sql,
                (
                    observation_id,
                    prediction,
                    round(probability_map.get("Low", 0) * 100, 2),
                    round(probability_map.get("Medium", 0) * 100, 2),
                    round(probability_map.get("High", 0) * 100, 2),
                    priority
                )
            )
            processed_count += 1

        db.commit()

        refresh_timestamp = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).isoformat(timespec="minutes")

        return {
            "message": "Weather-based predictions updated successfully",
            "updated": processed_count > 0,
            "refreshed_at": refresh_timestamp if processed_count > 0 else None,
            "district": district,
            "processed_fields": processed_count,
            "skipped_fields": len(fields) - processed_count,
            "weather": {
                "temperature": temperature,
                "humidity": humidity,
                "rainfall_last_7d": rainfall_7d,
                "rainfall_forecast_3d": rainfall_3d
            }
        }
    except HTTPException:
        if db and db.is_connected():
            db.rollback()
        raise

    except Exception as e:

        if db and db.is_connected():
            db.rollback()

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:

        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()
        weather_refresh_lock.release()
