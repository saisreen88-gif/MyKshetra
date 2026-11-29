
import requests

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

for district, location in locations.items():

    print(f"\n========== {district} WEATHER ==========")

    url = "https://api.open-meteo.com/v1/forecast"

    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "current": "temperature_2m,relative_humidity_2m,precipitation",
        "daily": "precipitation_sum",
        "past_days": 7,
        "forecast_days": 3,
        "timezone": "Asia/Kolkata"
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()

    data = response.json()

    current = data["current"]

    print("Temperature:", current["temperature_2m"], "°C")
    print("Humidity:", current["relative_humidity_2m"], "%")
    print("Current precipitation:", current["precipitation"], "mm")

    print("\nDaily rainfall:")
    for date, rainfall in zip(
        data["daily"]["time"],
        data["daily"]["precipitation_sum"]
    ):
        print(date, ":", rainfall, "mm")
