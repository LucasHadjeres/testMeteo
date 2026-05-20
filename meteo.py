#!/usr/bin/env python3
import argparse
import csv
import re
import sys
from datetime import date, datetime, timedelta

try:
    import requests
except ImportError:
    print("Erreur: le module 'requests' est requis. Installez-le avec: pip install requests")
    sys.exit(1)


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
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


def geocode(ville: str, pays: str | None) -> tuple[float, float, str]:
    params = {"name": ville, "count": 5, "language": "fr", "format": "json"}
    response = requests.get(GEOCODING_URL, params=params, timeout=10)
    response.raise_for_status()
    results = response.json().get("results", [])

    if not results:
        print(f"Erreur: ville '{ville}' introuvable.")
        sys.exit(1)

    if pays:
        pays_norm = pays.strip().lower()
        filtered = [
            r for r in results
            if r.get("country", "").lower() == pays_norm
            or r.get("country_code", "").lower() == pays_norm
        ]
        if not filtered:
            params_en = {"name": ville, "count": 5, "language": "en", "format": "json"}
            resp_en = requests.get(GEOCODING_URL, params=params_en, timeout=10)
            resp_en.raise_for_status()
            results_en = resp_en.json().get("results", [])
            filtered = [
                r for r in results_en
                if r.get("country", "").lower() == pays_norm
                or r.get("country_code", "").lower() == pays_norm
            ]
        if not filtered:
            pays_liste = ", ".join(r.get("country", "?") for r in results)
            print(f"Erreur: '{ville}' non trouvé en '{pays}'. Pays disponibles : {pays_liste}.")
            sys.exit(1)
        result = filtered[0]
    else:
        result = results[0]

    lat = result["latitude"]
    lon = result["longitude"]
    nom = result.get("name", ville)
    country = result.get("country", "")
    admin = result.get("admin1", "")
    label = f"{nom}{', ' + admin if admin else ''}, {country}"
    return lat, lon, label


def fetch_weather(lat: float, lon: float, date_debut: date, date_fin: date) -> dict:
    today = date.today()
    max_forecast = today + timedelta(days=16)

    if date_fin > max_forecast:
        print(f"Erreur: les prévisions ne dépassent pas 16 jours ({max_forecast.isoformat()}).")
        sys.exit(1)

    # Plage mixte passé+futur : on fait deux appels et on fusionne
    if date_debut < today <= date_fin:
        data_hist = _api_call(HISTORICAL_URL, lat, lon, date_debut, today - timedelta(days=1))
        data_fore = _api_call(FORECAST_URL, lat, lon, today, date_fin)
        return _merge(data_hist, data_fore)

    url = HISTORICAL_URL if date_fin < today else FORECAST_URL
    return _api_call(url, lat, lon, date_debut, date_fin)


def _api_call(url: str, lat: float, lon: float, debut: date, fin: date) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": debut.isoformat(),
        "end_date": fin.isoformat(),
        "daily": DAILY_VARS,
        "timezone": "auto",
    }
    # Requête horaire seulement pour un seul jour (trop de données sur une longue plage)
    if debut == fin:
        params["hourly"] = HOURLY_VARS
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def _merge(a: dict, b: dict) -> dict:
    merged = {k: v for k, v in a.items() if k not in ("daily", "hourly")}
    for section in ("daily", "hourly"):
        if section not in a and section not in b:
            continue
        sa = a.get(section, {})
        sb = b.get(section, {})
        merged[section] = {
            key: (sa.get(key) or []) + (sb.get(key) or [])
            for key in set(sa) | set(sb)
        }
    return merged


def display_single_day(data: dict, target_date: date, label: str):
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
    print(f"  Lieu : {label}")
    print(f"  Fuseau horaire : {timezone}")
    print(f"{'='*50}")
    print(f"  Conditions    : {condition}")
    print(f"  Temp. max     : {t_max} °C")
    print(f"  Temp. min     : {t_min} °C")
    print(f"  Précipitations: {precip} mm")
    print(f"  Vent max      : {wind_max} km/h")

    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    winds = hourly.get("windspeed_10m", [])
    precips = hourly.get("precipitation", [])

    print(f"\n  Détail horaire (toutes les 3h) :")
    print(f"  {'Heure':<8} {'Temp':>7} {'Vent':>10} {'Pluie':>8}")
    print(f"  {'-'*38}")
    for i, t in enumerate(times):
        hour = t[11:16]
        if int(hour[:2]) % 3 == 0:
            temp_h = f"{temps[i]} °C" if i < len(temps) else "—"
            wind_h = f"{winds[i]} km/h" if i < len(winds) else "—"
            prec_h = f"{precips[i]} mm" if i < len(precips) else "—"
            print(f"  {hour:<8} {temp_h:>7} {wind_h:>10} {prec_h:>8}")

    print()


def display_range(data: dict, date_debut: date, date_fin: date, label: str):
    daily = data.get("daily", {})
    timezone = data.get("timezone", "inconnue")
    nb_jours = (date_fin - date_debut).days + 1

    dates = daily.get("time", [])
    t_maxs = daily.get("temperature_2m_max", [])
    t_mins = daily.get("temperature_2m_min", [])
    precips = daily.get("precipitation_sum", [])
    winds = daily.get("windspeed_10m_max", [])
    wmos = daily.get("weathercode", [])

    print(f"\n{'='*62}")
    print(f"  Météo du {date_debut.strftime('%d/%m/%Y')} au {date_fin.strftime('%d/%m/%Y')}  ({nb_jours} jours)")
    print(f"  Lieu : {label}")
    print(f"  Fuseau horaire : {timezone}")
    print(f"{'='*62}")
    print(f"  {'Date':<12} {'T.max':>6} {'T.min':>6} {'Pluie':>8} {'Vent':>9}  Conditions")
    print(f"  {'-'*60}")

    for i, d in enumerate(dates):
        date_fmt = datetime.strptime(d, "%Y-%m-%d").strftime("%d/%m/%Y")
        t_max = f"{t_maxs[i]}°C" if i < len(t_maxs) else "—"
        t_min = f"{t_mins[i]}°C" if i < len(t_mins) else "—"
        precip = f"{precips[i]} mm" if i < len(precips) else "—"
        wind = f"{winds[i]} km/h" if i < len(winds) else "—"
        wmo = wmos[i] if i < len(wmos) else None
        cond = WMO_CODES.get(wmo, f"Code {wmo}") if wmo is not None else "—"
        print(f"  {date_fmt:<12} {t_max:>6} {t_min:>6} {precip:>8} {wind:>9}  {cond}")

    # Résumé statistique
    valid_max = [v for v in t_maxs if v is not None]
    valid_min = [v for v in t_mins if v is not None]
    valid_precip = [v for v in precips if v is not None]
    if valid_max:
        print(f"\n  Résumé sur la période :")
        print(f"    T. max moyenne  : {sum(valid_max)/len(valid_max):.1f} °C  (max: {max(valid_max)} °C)")
        print(f"    T. min moyenne  : {sum(valid_min)/len(valid_min):.1f} °C  (min: {min(valid_min)} °C)")
        print(f"    Précipitations  : {sum(valid_precip):.1f} mm au total")

    print()


def export_csv(data: dict, label: str, single_day: bool) -> str:
    ville = label.split(",")[0].strip()
    ville_slug = re.sub(r"[^\w]", "_", ville)
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{ville_slug}_{horodatage}.csv"

    daily = data.get("daily", {})
    hourly = data.get("hourly", {})

    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if single_day and hourly:
            writer.writerow(["heure", "temperature_c", "vent_kmh", "precipitation_mm", "condition"])
            times = hourly.get("time", [])
            temps = hourly.get("temperature_2m", [])
            winds = hourly.get("windspeed_10m", [])
            precips = hourly.get("precipitation", [])
            wmos = hourly.get("weathercode", [])
            for i, t in enumerate(times):
                cond = WMO_CODES.get(wmos[i] if i < len(wmos) else None, "")
                writer.writerow([
                    t[11:16],
                    temps[i] if i < len(temps) else "",
                    winds[i] if i < len(winds) else "",
                    precips[i] if i < len(precips) else "",
                    cond,
                ])
        else:
            writer.writerow(["date", "temp_max_c", "temp_min_c", "precipitation_mm", "vent_max_kmh", "condition"])
            dates = daily.get("time", [])
            t_maxs = daily.get("temperature_2m_max", [])
            t_mins = daily.get("temperature_2m_min", [])
            precips = daily.get("precipitation_sum", [])
            winds = daily.get("windspeed_10m_max", [])
            wmos = daily.get("weathercode", [])
            for i, d in enumerate(dates):
                wmo = wmos[i] if i < len(wmos) else None
                cond = WMO_CODES.get(wmo, "")
                writer.writerow([
                    d,
                    t_maxs[i] if i < len(t_maxs) else "",
                    t_mins[i] if i < len(t_mins) else "",
                    precips[i] if i < len(precips) else "",
                    winds[i] if i < len(winds) else "",
                    cond,
                ])

    return filename


def main():
    parser = argparse.ArgumentParser(
        description="Obtenir la météo pour une ville et une date ou une plage de dates.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Exemples:
  # Jour unique
  python3 meteo.py --date 2024-07-14 --ville Paris --pays France

  # Plage de dates (un seul appel API)
  python3 meteo.py --date-debut 2020-01-01 --date-fin 2024-12-31 --ville Lyon
  python3 meteo.py --date-debut 01/01/2015 --date-fin 31/12/2024 --ville "Cornate d'Adda" --pays Italy
        """,
    )
    parser.add_argument("--ville", "-v", required=True, help="Nom de la ville")
    parser.add_argument("--pays", "-p", default=None, help="Pays (optionnel)")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--date", "-d", help="Jour unique (YYYY-MM-DD ou DD/MM/YYYY)")
    group.add_argument("--date-debut", metavar="DATE", help="Début de la plage")

    parser.add_argument("--date-fin", metavar="DATE", help="Fin de la plage (requis avec --date-debut)")
    parser.add_argument("--csv", action="store_true", help="Exporter les données dans un fichier CSV")

    args = parser.parse_args()

    if args.date_debut and not args.date_fin:
        parser.error("--date-fin est requis quand --date-debut est utilisé.")

    print(f"Recherche de '{args.ville}'...")
    try:
        lat, lon, label = geocode(args.ville, args.pays)
        print(f"Lieu trouvé : {label}")
        print(f"Récupération des données météo...")

        if args.date:
            target = parse_date(args.date)
            data = fetch_weather(lat, lon, target, target)
            display_single_day(data, target, label)
            if args.csv:
                filename = export_csv(data, label, single_day=True)
                print(f"CSV exporté : {filename}")
        else:
            debut = parse_date(args.date_debut)
            fin = parse_date(args.date_fin)
            if fin < debut:
                print("Erreur: --date-fin doit être après --date-debut.")
                sys.exit(1)
            data = fetch_weather(lat, lon, debut, fin)
            display_range(data, debut, fin, label)
            if args.csv:
                filename = export_csv(data, label, single_day=False)
                print(f"CSV exporté : {filename}")

    except requests.exceptions.ConnectionError:
        print("Erreur: impossible de se connecter à l'API. Vérifiez votre connexion internet.")
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        print(f"Erreur API: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
