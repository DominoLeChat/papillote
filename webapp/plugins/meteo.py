# -*- coding: utf-8 -*-
"""Météo façon app iOS : données Météo-France (AROME/ARPEGE via l'endpoint
dédié Open-Meteo /v1/meteofrance, sans clé). Heure par heure aujourd'hui,
lever/coucher, vent, humidité + tendance 7 jours (complétée en best-match
au-delà des 4 jours du modèle ARPEGE)."""
import os, math, datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote
from PIL import Image, ImageDraw
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, ALIGN_L, BOLD_ON, BOLD_OFF, \
                    DOUBLE, NORMAL, FEED_CUT, COLS
from plugins._commun import http_json

PLUGIN = {"id": "meteo", "categorie": "quotidien", "name": "Météo", "icon": "🌤",
          "desc": "Source Météo-France : aujourd'hui heure/heure + 7 jours",
          "params": [{"id": "ville", "label": "Ville", "type": "text",
                      "default": "Paris"}]}

JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
BOUSSOLE = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]

def _wmo(code):
    for seuils, val in [((0,), ("Ensoleillé", "soleil")),
                        ((1, 2), ("Éclaircies", "voile")),
                        ((3,), ("Couvert", "nuage")),
                        ((45, 48), ("Brouillard", "brume")),
                        (tuple(range(51, 68)) + tuple(range(80, 83)), ("Pluie", "pluie")),
                        (tuple(range(71, 78)) + (85, 86), ("Neige", "neige")),
                        ((95, 96, 99), ("Orage", "orage"))]:
        if code in seuils: return val
    return ("-", "nuage")

def _icone(genre, t=130):
    img = Image.new("L", (t, t), 255)
    d = ImageDraw.Draw(img)
    e = max(4, t // 20)
    if genre in ("soleil", "voile"):
        d.ellipse((t*.30, t*.30, t*.70, t*.70), outline=0, width=e)
        for a in range(8):
            x, y = math.cos(a*math.pi/4), math.sin(a*math.pi/4)
            d.line((t/2+x*t*.26, t/2+y*t*.26, t/2+x*t*.42, t/2+y*t*.42), fill=0, width=e)
    if genre in ("voile", "nuage", "pluie", "neige", "orage", "brume"):
        d.ellipse((t*.15, t*.45, t*.60, t*.80), outline=0, width=e, fill=255)
        d.ellipse((t*.40, t*.35, t*.85, t*.75), outline=0, width=e, fill=255)
        d.rectangle((t*.22, t*.60, t*.80, t*.72), fill=255)
        d.line((t*.20, t*.72, t*.80, t*.72), fill=0, width=e)
    if genre == "pluie":
        for i in range(3):
            x = t*.30 + i*t*.18
            d.line((x, t*.78, x - t*.06, t*.94), fill=0, width=e)
    if genre == "neige":
        for i in range(3):
            x = t*.30 + i*t*.18
            d.ellipse((x-3, t*.84-3, x+3, t*.84+3), fill=0)
    if genre == "orage":
        d.polygon([(t*.50, t*.72), (t*.38, t*.90), (t*.50, t*.88), (t*.44, t-2)],
                  outline=0, fill=0)
    if genre == "brume":
        for i in range(3):
            d.line((t*.20, t*.82+i*e*2, t*.80, t*.82+i*e*2), fill=0, width=e//2+1)
    return img

def build(params: dict) -> bytes:
    ville = (params.get("ville") or "Paris").strip()
    g = http_json("https://geocoding-api.open-meteo.com/v1/search?"
                  f"name={quote(ville)}&count=1&language=fr")
    if not g.get("results"):
        raise ValueError(f"Ville introuvable : {ville}")
    r0 = g["results"][0]
    lat, lon, nom = r0["latitude"], r0["longitude"], r0["name"]

    # Données Météo-France (AROME/ARPEGE) : actuel + heure par heure
    mf = http_json(f"https://api.open-meteo.com/v1/meteofrance?latitude={lat}"
        f"&longitude={lon}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
        "weather_code,wind_speed_10m,wind_direction_10m"
        "&hourly=temperature_2m,weather_code,precipitation_probability,wind_speed_10m"
        "&daily=sunrise,sunset&timezone=auto&forecast_days=2")
    # 7 jours (le modèle ARPEGE s'arrête à 4 j -> complément best-match)
    sem = http_json(f"https://api.open-meteo.com/v1/forecast?latitude={lat}"
        f"&longitude={lon}&daily=weather_code,temperature_2m_max,"
        "temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
        "&timezone=auto&forecast_days=7")

    cur = mf["current"]
    lib, genre = _wmo(cur["weather_code"])
    
    # --- Heure locale Française ---
    now_fr = datetime.datetime.now(ZoneInfo("Europe/Paris"))
    
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt(f"METEO {nom.upper()}") + b"\n" + NORMAL + BOLD_OFF
    doc += txt(now_fr.strftime("%A %d %B %H:%M").capitalize()) + b"\n"
    doc += tickets._raster(tickets._centrer_512(_icone(genre))) + b"\n"
    doc += DOUBLE + txt(f"{round(cur['temperature_2m'])}°C") + b"\n" + NORMAL
    doc += txt(f"{lib} - ressenti {round(cur['apparent_temperature'])}°C") + b"\n"
    doc += txt(f"Humidité {cur['relative_humidity_2m']}%   "
               f"Vent {round(cur['wind_speed_10m'])} km/h "
               f"{BOUSSOLE[round(cur['wind_direction_10m'] / 45) % 8]}") + b"\n"
    sr = mf["daily"]["sunrise"][0][-5:]
    ss = mf["daily"]["sunset"][0][-5:]
    doc += txt(f"Lever {sr}   Coucher {ss}") + b"\n"

    # --- Aujourd'hui, heure par heure (toutes les 2 h jusqu'à minuit) --------
    doc += ALIGN_L + txt("-" * tickets.COLS) + b"\n"
    doc += BOLD_ON + txt("AUJOURD'HUI (Météo-France AROME)") + BOLD_OFF + b"\n"
    hh = mf["hourly"]
    h_now = now_fr.hour
    for i in range(h_now, 24, 2):
        l, _ = _wmo(hh["weather_code"][i])
        pp = hh["precipitation_probability"][i]
        doc += txt(f"{i:02d}h  {round(hh['temperature_2m'][i]):>3}°  "
                   f"{l[:11]:<11} {(str(pp) + '%') if pp is not None else '  -':>4}  "
                   f"{round(hh['wind_speed_10m'][i]):>3}km/h") + b"\n"

    # --- Semaine --------------------------------------------------------------
    doc += txt("-" * tickets.COLS) + b"\n"
    doc += BOLD_ON + txt("7 PROCHAINS JOURS") + BOLD_OFF + b"\n"
    d7 = sem["daily"]
    for i in range(7):
        date = datetime.date.fromisoformat(d7["time"][i])
        l, _ = _wmo(d7["weather_code"][i])
        doc += txt(f"{JOURS[date.weekday()]} {date.strftime('%d/%m')} "
                   f"{round(d7['temperature_2m_min'][i]):>3}°/"
                   f"{round(d7['temperature_2m_max'][i]):<3}° "
                   f"{l[:10]:<10}{d7['precipitation_probability_max'][i] or 0:>3}%") + b"\n"
    doc += txt("-" * tickets.COLS) + b"\n" + tickets.FEED_CUT
    return bytes(doc)
