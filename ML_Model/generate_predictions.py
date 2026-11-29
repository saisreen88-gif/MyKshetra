
import os
import joblib
import pandas as pd
import mysql.connector

# Database connection
db = mysql.connector.connect(
    host=os.getenv("DB_HOST", "localhost"),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME", "kshetra")
)

cursor = db.cursor(dictionary=True)

print("Connected to KSHETRA database!")

try:
    # Load trained model
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    model_path = os.path.join(BASE_DIR, "crop_stress_model.pkl")

    bundle = joblib.load(model_path)
    model = bundle["model"]
    FEATURES = bundle["features"]

    print("Trained model loaded successfully!")

    # Fetch only observations without predictions
    query = """
        SELECT o.*
        FROM Field_Observations o
        LEFT JOIN Predictions p
            ON o.observation_id = p.observation_id
        WHERE p.observation_id IS NULL
        ORDER BY o.observation_id
    """

    cursor.execute(query)
    records = cursor.fetchall()

    if not records:
        print("No new observations to predict.")
        print("All observations already have predictions.")

    else:
        df = pd.DataFrame(records)

        print("New observations fetched:", len(df))

        # Prepare model input
        X = df[FEATURES]

        # Generate predictions
        predictions = model.predict(X)
        probabilities = model.predict_proba(X)
        classes = list(model.classes_)

        prediction_data = []

        for i, prediction in enumerate(predictions):

            probability_dict = {
                str(label): float(prob)
                for label, prob in zip(classes, probabilities[i])
            }

            low_prob = probability_dict.get("Low", 0) * 100
            medium_prob = probability_dict.get("Medium", 0) * 100
            high_prob = probability_dict.get("High", 0) * 100

            if prediction == "High":
                priority = "High"
            elif prediction == "Medium":
                priority = "Moderate"
            else:
                priority = "Low"

            prediction_data.append((
                int(df.iloc[i]["observation_id"]),
                str(prediction),
                round(low_prob, 2),
                round(medium_prob, 2),
                round(high_prob, 2),
                priority
            ))

        # Store only new predictions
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

        cursor.executemany(insert_query, prediction_data)
        db.commit()

        print("New predictions stored:", len(prediction_data))

        print("\n========== NEW PREDICTION SUMMARY ==========")

        summary = pd.Series(predictions).value_counts()

        for risk, count in summary.items():
            print(f"{risk}: {count}")

        print("============================================")

except Exception:
    db.rollback()
    raise

finally:
    cursor.close()
    db.close()
    print("\nDatabase connection closed.")
