import os
import joblib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

bundle = joblib.load(
    os.path.join(BASE_DIR, "crop_stress_model.pkl")
)

print("\nMODEL FEATURES:")
for feature in bundle["features"]:
    print("-", feature)

print("\nTOTAL FEATURES:", len(bundle["features"]))