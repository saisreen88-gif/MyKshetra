
import mysql.connector
import pandas as pd
import os

# --------------------------------
# 1. DATABASE CONNECTION
# --------------------------------

db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="DB_PASSWORD",
    database="kshetra"
)

print("Successfully connected to KSHETRA database!")

cursor = db.cursor()

# --------------------------------
# 2. READ CSV DATA
# --------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

csv_path = os.path.join(BASE_DIR, "crop_stress_dataset.csv")

df = pd.read_csv(csv_path)

# Replace missing values with Python None (SQL NULL)
df = df.astype(object).where(pd.notna(df), None)

print("Total CSV records:", len(df))


# --------------------------------
# 3. INSERT FIELD DETAILS
# --------------------------------

field_query = """
INSERT INTO Fields (field_id, field_area_acres)
VALUES (%s, %s)
ON DUPLICATE KEY UPDATE
field_area_acres = VALUES(field_area_acres)
"""

field_data = [
    (row["field_id"], row["field_area_acres"])
    for _, row in df.iterrows()
]

cursor.executemany(field_query, field_data)

print("Field records processed:", cursor.rowcount)


# --------------------------------
# 4. INSERT FIELD OBSERVATIONS
# --------------------------------

observation_query = """
INSERT INTO Field_Observations (
    field_id, crop_type, soil_type, growth_stage,
    irrigation_source, days_since_last_irrigation,
    past_stress_events, soil_moisture_pct, temperature_c,
    humidity_pct, rainfall_last_7d_mm, rainfall_forecast_3d_mm,
    soil_ph, soil_organic_matter_pct, soil_nitrogen_kg_ha,
    soil_salinity_dSm, wind_speed_kmh, solar_radiation_mj_m2,
    water_available_kl, irrigation_method, ndvi,
    canopy_temp_c, pest_disease_flag, stress_risk_score
)
VALUES (
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
)
"""

observation_data = [
    (
        row["field_id"],
        row["crop_type"],
        row["soil_type"],
        row["growth_stage"],
        row["irrigation_source"],
        row["days_since_last_irrigation"],
        row["past_stress_events"],
        row["soil_moisture_pct"],
        row["temperature_c"],
        row["humidity_pct"],
        row["rainfall_last_7d_mm"],
        row["rainfall_forecast_3d_mm"],
        row["soil_ph"],
        row["soil_organic_matter_pct"],
        row["soil_nitrogen_kg_ha"],
        row["soil_salinity_dSm"],
        row["wind_speed_kmh"],
        row["solar_radiation_mj_m2"],
        row["water_available_kl"],
        row["irrigation_method"],
        row["ndvi"],
        row["canopy_temp_c"],
        row["pest_disease_flag"],
        row["stress_risk_score"]
    )
    for _, row in df.iterrows()
]

cursor.executemany(observation_query, observation_data)

# --------------------------------
# 5. COMMIT TRANSACTION
# --------------------------------

db.commit()

print("Observation records inserted:", cursor.rowcount)
print("CSV import completed successfully!")


# --------------------------------
# 6. VERIFY DATABASE RECORDS
# --------------------------------

cursor.execute("SELECT COUNT(*) FROM Fields")
field_count = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM Field_Observations")
observation_count = cursor.fetchone()[0]

print("\n---------- DATABASE SUMMARY ----------")
print("Total Fields:", field_count)
print("Total Observations:", observation_count)
print("--------------------------------------")


# --------------------------------
# 7. CLOSE CONNECTION
# --------------------------------

cursor.close()
db.close()

print("MySQL connection closed.")
