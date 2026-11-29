
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import joblib
import mysql.connector
import pandas as pd
import requests


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "crop_stress_model.pkl")

LOCAL_TIME = datetime.now(ZoneInfo("Asia/Kolkata"))

TODAY = LOCAL_TIME.date()

NOW = LOCAL_TIME.replace(
    tzinfo=None,
    microsecond=0
)

DEMO_SOURCE = "SIMULATED_DEMO"

DISTRICT_LOCATIONS = {
    "Hyderabad": {
        "latitude": 17.3660,
        "longitude": 78.4760
    },
    "Rangareddy": {
        "latitude": 17.1996,
        "longitude": 78.5492
    }
}


# ==========================================
# MODEL
# ==========================================

bundle = joblib.load(MODEL_PATH)

model = bundle["model"]
FEATURES = bundle["features"]


# ==========================================
# DATABASE CONNECTION
# ==========================================

DB_PASSWORD = os.getenv("DB_PASSWORD")

if not DB_PASSWORD:
    raise RuntimeError(
        "MySQL password not found. "
        "Set the DB_PASSWORD environment variable first."
    )

db = mysql.connector.connect(
    host=os.getenv("DB_HOST", "localhost"),
    user=os.getenv("DB_USER", "root"),
    password=DB_PASSWORD,
    database=os.getenv("DB_NAME", "kshetra")
)

cursor = db.cursor(dictionary=True)


# ==========================================
# FETCH WEATHER DATA
# ==========================================

def get_weather(district, location):

    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],

        "current": (
            "temperature_2m,"
            "relative_humidity_2m"
        ),

        "daily": "precipitation_sum",

        "past_days": 7,
        "forecast_days": 7,

        "timezone": "Asia/Kolkata"
    }

    response = requests.get(
        url,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    current = data["current"]
    daily = data["daily"]

    if (
        current.get("temperature_2m") is None
        or current.get("relative_humidity_2m") is None
    ):
        raise ValueError(
            f"Current weather data missing for {district}"
        )

    rainfall_by_date = {
        datetime.strptime(date, "%Y-%m-%d").date(): rainfall
        for date, rainfall in zip(
            daily["time"],
            daily["precipitation_sum"]
        )
    }

    # Last 7 days, including today.

    last_7_days = [
        TODAY - timedelta(days=i)
        for i in range(7)
    ]

    # Next 3 days, excluding today.

    next_3_days = [
        TODAY + timedelta(days=i)
        for i in range(1, 4)
    ]

    required_dates = last_7_days + next_3_days

    missing_dates = [
        date
        for date in required_dates
        if date not in rainfall_by_date
        or rainfall_by_date[date] is None
    ]

    if missing_dates:
        raise ValueError(
            f"Weather data missing for {district}: "
            f"{missing_dates}"
        )

    weather = {
        "temperature": current["temperature_2m"],

        "humidity": current["relative_humidity_2m"],

        "rainfall_last_7d": sum(
            rainfall_by_date[date]
            for date in last_7_days
        ),

        "rainfall_forecast_3d": sum(
            rainfall_by_date[date]
            for date in next_3_days
        ),

        "rainfall_today": rainfall_by_date[TODAY]
    }

    print(f"\nWeather fetched: {district}")

    print(
        "Temperature:",
        weather["temperature"],
        "°C"
    )

    print(
        "Humidity:",
        weather["humidity"],
        "%"
    )

    print(
        "Last 7 days rainfall:",
        weather["rainfall_last_7d"],
        "mm"
    )

    print(
        "Next 3 days forecast:",
        weather["rainfall_forecast_3d"],
        "mm"
    )

    return weather


# ==========================================
# FETCH LATEST OBSERVATION PER FIELD
# ==========================================

def get_latest_fields():

    query = """
        SELECT
            o.*,
            d.district_name

        FROM Fields f

        JOIN Villages v
            ON f.village_id = v.village_id

        JOIN Districts d
            ON v.district_id = d.district_id

        JOIN Field_Observations o
            ON f.field_id = o.field_id

        WHERE NOT EXISTS (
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

        AND NOT EXISTS (
            SELECT 1
            FROM Field_Observations existing

            WHERE existing.field_id = f.field_id

              AND DATE(existing.observed_at) = %s

              AND existing.data_source = %s
        )

        ORDER BY f.field_id
    """

    cursor.execute(
        query,
        (TODAY, DEMO_SOURCE)
    )

    return cursor.fetchall()


# ==========================================
# SIMULATE SOIL MOISTURE
# ==========================================

def update_soil_moisture(previous_moisture, weather):

    if previous_moisture is None:
        return None

    # Demonstration assumption only.
    # This is NOT a scientifically validated
    # soil-water calculation.

    rainfall_effect = (
        weather["rainfall_today"] * 0.30
    )

    temperature_effect = (
        max(weather["temperature"] - 20, 0) * 0.06
    )

    daily_drying = 0.20

    new_moisture = (
        previous_moisture
        + rainfall_effect
        - temperature_effect
        - daily_drying
    )

    new_moisture = max(
        5,
        min(60, new_moisture)
    )

    return round(new_moisture, 2)


# ==========================================
# OBSERVATION COLUMNS
# ==========================================

OBSERVATION_COLUMNS = [
    "field_id",
    "crop_type",
    "soil_type",
    "growth_stage",
    "irrigation_source",
    "days_since_last_irrigation",
    "past_stress_events",
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "rainfall_last_7d_mm",
    "rainfall_forecast_3d_mm",
    "soil_ph",
    "soil_organic_matter_pct",
    "soil_nitrogen_kg_ha",
    "soil_salinity_dSm",
    "wind_speed_kmh",
    "solar_radiation_mj_m2",
    "water_available_kl",
    "irrigation_method",
    "ndvi",
    "canopy_temp_c",
    "pest_disease_flag",
    "stress_risk_score",
    "observed_at",
    "data_source"
]


# ==========================================
# PREPARE OBSERVATION DATA
# ==========================================

def prepare_observations(records, weather_data):

    prepared = []

    for record in records:

        district = record["district_name"]

        weather = weather_data[district]

        new_record = {
            column: record.get(column)
            for column in OBSERVATION_COLUMNS
        }

        previous_moisture = record["soil_moisture_pct"]

        new_record["soil_moisture_pct"] = (
            update_soil_moisture(
                previous_moisture,
                weather
            )
        )

        days = record["days_since_last_irrigation"]

        if days is not None:
            days += 1

        new_record.update({

            "days_since_last_irrigation": days,

            "temperature_c": weather["temperature"],

            "humidity_pct": weather["humidity"],

            "rainfall_last_7d_mm": weather["rainfall_last_7d"],

            "rainfall_forecast_3d_mm": weather["rainfall_forecast_3d"],

            "observed_at": NOW,

            "data_source": DEMO_SOURCE

        })

        prepared.append(new_record)

    return prepared


# ==========================================
# VALIDATE MODEL INPUTS
# ==========================================

def validate_observations(records):

    valid_records = []

    invalid_records = []

    for record in records:

        missing = []

        for feature in FEATURES:

            value = record.get(feature)

            if value is None or pd.isna(value):
                missing.append(feature)

        if missing:

            invalid_records.append({
                "field_id": record["field_id"],
                "missing": missing
            })

        else:

            valid_records.append(record)

    if invalid_records:

        print("\nFields skipped due to missing model inputs:")

        for item in invalid_records:

            print(
                item["field_id"],
                "Missing:",
                ", ".join(item["missing"])
            )

    print("\nValid fields:", len(valid_records))

    print("Skipped fields:", len(invalid_records))

    return valid_records


# ==========================================
# INSERT OBSERVATIONS
# ==========================================

def insert_observations(records):

    if not records:
        return []

    placeholders = ", ".join(
        ["%s"] * len(OBSERVATION_COLUMNS)
    )

    columns = ", ".join(
        f"`{column}`"
        for column in OBSERVATION_COLUMNS
    )

    query = f"""
        INSERT INTO Field_Observations ({columns})
        VALUES ({placeholders})
    """

    values = [
        tuple(
            record[column]
            for column in OBSERVATION_COLUMNS
        )
        for record in records
    ]

    cursor.executemany(
        query,
        values
    )

    # Retrieve the newly inserted observations.

    field_ids = [
        record["field_id"]
        for record in records
    ]

    field_placeholders = ", ".join(
        ["%s"] * len(field_ids)
    )

    fetch_query = f"""
        SELECT *
        FROM Field_Observations

        WHERE field_id IN ({field_placeholders})

          AND observed_at = %s

          AND data_source = %s

        ORDER BY observation_id
    """

    cursor.execute(
        fetch_query,
        (*field_ids, NOW, DEMO_SOURCE)
    )

    inserted = cursor.fetchall()

    if len(inserted) != len(records):

        raise RuntimeError(
            "Inserted observation count does not match "
            "the number of prepared records."
        )

    return inserted


# ==========================================
# GENERATE AND STORE PREDICTIONS
# ==========================================

def generate_predictions(records):

    if not records:

        print("No observations available for prediction.")

        return

    df = pd.DataFrame(records)

    X = df[FEATURES]

    predictions = model.predict(X)

    probabilities = model.predict_proba(X)

    classes = list(model.classes_)

    prediction_data = []

    for i, prediction in enumerate(predictions):

        probability_dict = {
            str(label): float(probability)

            for label, probability in zip(
                classes,
                probabilities[i]
            )
        }

        low = probability_dict.get("Low", 0) * 100

        medium = probability_dict.get("Medium", 0) * 100

        high = probability_dict.get("High", 0) * 100

        if prediction == "High":

            priority = "High"

        elif prediction == "Medium":

            priority = "Moderate"

        else:

            priority = "Low"

        prediction_data.append((

            int(df.iloc[i]["observation_id"]),

            str(prediction),

            round(low, 2),

            round(medium, 2),

            round(high, 2),

            priority

        ))

    insert_query = """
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

    cursor.executemany(
        insert_query,
        prediction_data
    )

    print(
        "\nPredictions stored:",
        len(prediction_data)
    )

    summary = pd.Series(
        predictions
    ).value_counts()

    print("\n========== DAILY PREDICTION SUMMARY ==========")

    for risk, count in summary.items():

        print(f"{risk}: {count}")

    print("==============================================")


# ==========================================
# MAIN WORKFLOW
# ==========================================

try:

    print("Connected to KSHETRA database!")

    print("Demo observation date:", TODAY)

    # 1. Fetch weather for both districts.

    weather_data = {}

    for district, location in DISTRICT_LOCATIONS.items():

        weather_data[district] = get_weather(
            district,
            location
        )

    # 2. Find fields requiring today's observations.

    latest_records = get_latest_fields()

    print(
        "\nFields requiring new observations:",
        len(latest_records)
    )

    if not latest_records:

        print(
            "Today's demo observations already exist."
        )

    else:

        # 3. Prepare new observations.

        prepared = prepare_observations(
            latest_records,
            weather_data
        )

        # 4. Validate model features.

        valid_records = validate_observations(
            prepared
        )

        # 5. Insert observations and generate predictions.

        if valid_records:

            new_observations = insert_observations(
                valid_records
            )

            print(
                "\nNew simulated observations stored:",
                len(new_observations)
            )

            generate_predictions(
                new_observations
            )

        else:

            print(
                "\nNo observations inserted because "
                "no fields passed validation."
            )

    db.commit()

    print(
        "\nDaily demo workflow completed successfully!"
    )

except Exception as error:

    db.rollback()

    print("\nERROR:", error)

    raise

finally:

    cursor.close()

    db.close()

    print("\nDatabase connection closed.")
