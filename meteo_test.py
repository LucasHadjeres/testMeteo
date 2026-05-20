#!/usr/bin/env python3
import argparse
import sys
from datetime import date, datetime, timedelta

try:
    import requests
except ImportError:
    print("Erreur: le module 'requests' est requis. Installez-le avec: pip install requests")
    sys.exit(1)


FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = "temperature_2m,precipitation,windspeed_10m,weathercode"
DAILY_VARS = "temperature_2m_max,temperature_2m_min,precipitation_sum,windspeed_10m_max,weathercode"

WMO_CODES = {
    0: "Ciel dégagé",
    1: "Principalement dégagé",
    2: "Partiellement nuageux",
    3: "Couvert",
    45: "Brouillard",
    48: "Brouillard givrant",
    51: "Bruine légère",
    53: "Bruine modérée",
    55: "Bruine dense",
    61: "Pluie légère",
    63: "Pluie modérée",
    65: "Pluie forte",
    71: "Neige légère",
    73: "Neige modérée",
    75: "Neige forte",
    80: "Averses légères",
    81: "Averses modérées",
    82: "Averses violentes",
    95: "Orage",
    96: "Orage avec grêle légère",
    99: "Orage avec grêle forte",
}


def parse_date(date_str: str) -> date:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    print(f"Erreur: format de date invalide '{date_str}'. Utilisez YYYY-MM-DD ou DD/MM/YYYY.")
    sys.exit(1)


def fetch_weather(lat: float, lon: float, target_date: date) -> dict:
    today = date.today()
    # L'API historique couvre jusqu'à hier, la prévision couvre aujourd'hui + 16 jours
    use_historical = target_date < today

    if use_historical:
        url = HISTORICAL_URL
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": target_date.isoformat(),
            "end_date": target_date.isoformat(),
            "hourly": HOURLY_VARS,
            "daily": DAILY_VARS,
            "timezone": "auto",
        }
    else:
        max_forecast = today + timedelta(days=16)
        if target_date > max_forecast:
            print(f"Erreur: les prévisions ne dépassent pas 16 jours ({max_forecast.isoformat()}).")
            sys.exit(1)
        url = FORECAST_URL
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": target_date.isoformat(),
            "end_date": target_date.isoformat(),
            "hourly": HOURLY_VARS,
            "daily": DAILY_VARS,
            "timezone": "auto",
        }

    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    return response.json()


def display_weather(data: dict, target_date: date, lat: float, lon: float):
    daily = data.get("daily", {})
    hourly = data.get("hourly", {})
    timezone = data.get("timezone", "inconnue")

    wmo = daily.get("weathercode", [None])[0]
    condition = WMO_CODES.get(wmo, f"Code {wmo}")
    t_max = daily.get("temperature_2m_max", [None])[0]
    t_min = daily.get("temperature_2m_min", [None])[0]
    precip = daily.get("precipitation_sum", [None])[0]
    wind_max = daily.get("windspeed_10m_max", [None])[0]

    print(f"\n{'='*50}")
    print(f"  Météo du {target_date.strftime('%d/%m/%Y')}")
    print(f"  Coordonnées : {lat:.4f}°N, {lon:.4f}°E")
    print(f"  Fuseau horaire : {timezone}")
    print(f"{'='*50}")
    print(f"  Conditions    : {condition}")
    print(f"  Temp. max     : {t_max} °C")
    print(f"  Temp. min     : {t_min} °C")
    print(f"  Précipitations: {precip} mm")
    print(f"  Vent max      : {wind_max} km/h")

    # Affichage horaire toutes les 3h
    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    winds = hourly.get("windspeed_10m", [])
    precips = hourly.get("precipitation", [])

    print(f"\n  Détail horaire (toutes les 3h) :")
    print(f"  {'Heure':<8} {'Temp':>7} {'Vent':>10} {'Pluie':>8}")
    print(f"  {'-'*38}")
    for i, t in enumerate(times):
        hour = t[11:16]  # HH:MM
        if int(hour[:2]) % 3 == 0:
            temp_h = f"{temps[i]} °C" if i < len(temps) else "—"
            wind_h = f"{winds[i]} km/h" if i < len(winds) else "—"
            prec_h = f"{precips[i]} mm" if i < len(precips) else "—"
            print(f"  {hour:<8} {temp_h:>7} {wind_h:>10} {prec_h:>8}")

    print()


def main():
    parser = argparse.ArgumentParser(
        description="Obtenir la météo pour une date et des coordonnées données.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Exemples:
        python3 meteo.py --date 2024-07-14 --ville "CORNATE D'ADDA" --pays Italie
        python3 meteo.py --date 2024-07-14 --ville "KALLO" --pays France
        python3 meteo.py --date-debut 2020-01-01 --date-fin 2024-12-31 --ville "Cornate d'Adda" --pays Italy --csv
        """,
    )
    parser.add_argument("--date", "-d", required=True, help="Date (YYYY-MM-DD ou DD/MM/YYYY)")
    parser.add_argument("--lat", "-a", required=True, type=float, help="Latitude (ex: 48.8566)")
    parser.add_argument("--lon", "-o", required=True, type=float, help="Longitude (ex: 2.3522)")

    args = parser.parse_args()

    if not (-90 <= args.lat <= 90):
        print("Erreur: latitude invalide (doit être entre -90 et 90).")
        sys.exit(1)
    if not (-180 <= args.lon <= 180):
        print("Erreur: longitude invalide (doit être entre -180 et 180).")
        sys.exit(1)

    target_date = parse_date(args.date)

    print(f"Récupération des données météo...")
    try:
        data = fetch_weather(args.lat, args.lon, target_date)
    except requests.exceptions.ConnectionError:
        print("Erreur: impossible de se connecter à l'API. Vérifiez votre connexion internet.")
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        print(f"Erreur API: {e}")
        sys.exit(1)

    display_weather(data, target_date, args.lat, args.lon)


if __name__ == "__main__":
    main()

#  python3 meteo.py --date 2024-07-14 --ville "CORNATE D'ADDA" --pays Italie
#  python3 meteo.py --date 2024-07-14 --ville "KALLO" --pays France
#  python3 meteo.py --date-debut 2020-01-01 --date-fin 2024-12-31 --ville "Cornate d'Adda" --pays Italy --csv
