#!/usr/bin/env python3
"""Erzeugt tage/MM-TT.json für alle 366 Tage aus der Wikipedia-Auswahl "An diesem Tag".

Quelle: Wikipedia (deutsch), Lizenz CC BY-SA 4.0. Die erzeugten Dateien stehen
unter derselben Lizenz. Für das Kumiki-Widget "Heute in der Geschichte".
"""
import datetime
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request

MAX_EREIGNISSE = 5
MAX_BYTES = 280
UA = "kumiki-geschichte/1.0 (https://github.com/BjoernIronside1981/kumiki-geschichte)"
QUELLEN = [
    "https://api.wikimedia.org/feed/v1/wikipedia/de/onthisday/{typ}/{m:02d}/{d:02d}",
    "https://de.wikipedia.org/api/rest_v1/feed/onthisday/{typ}/{m:02d}/{d:02d}",
]

# Zeichen, die das Kumiki-Display nicht kennt, durch einfache ersetzen
ERSATZ = {
    "„": '"', "“": '"', "”": '"', "»": '"', "«": '"', "‚": "'", "‘": "'", "’": "'",
    "›": "'", "‹": "'", "–": "-", "—": "-", "‑": "-", "−": "-", "…": "...",
    " ": " ", " ": " ", " ": " ", "·": "-", "•": "-", "×": "x",
    "€": "EUR", "£": "GBP", "$": "$", "°": " Grad", "²": "2", "³": "3", "½": "1/2",
    "ʻ": "'", "ʼ": "'", "´": "'", "`": "'",
    "Ø": "O", "ø": "o", "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "Æ": "Ae", "æ": "ae",
    "Œ": "Oe", "œ": "oe", "ı": "i", "Þ": "Th", "þ": "th", "ð": "d", "ẞ": "SS",
}
BEHALTEN = set("äöüÄÖÜß")


BILD = re.compile(r"\s*\((?:Bild|Bilder|Foto|Fotos|Abb\.?|Abbildung)(?:\s+(?:links|rechts|oben|unten|Mitte))?\)", re.IGNORECASE)


def saeubern(text):
    text = BILD.sub("", text)  # Hinweise auf Startseiten-Bilder entfernen
    text = text.replace("°C", " Grad Celsius").replace("°F", " Grad Fahrenheit")
    raus = []
    for c in text:
        if c in ERSATZ:
            raus.append(ERSATZ[c])
        elif ord(c) < 128 or c in BEHALTEN:
            raus.append(c)
        else:
            # Akzente entfernen (é -> e), Unbekanntes weglassen
            basis = "".join(z for z in unicodedata.normalize("NFKD", c)
                            if not unicodedata.combining(z) and ord(z) < 128)
            raus.append(basis)
    s = "".join(raus)
    s = " ".join(s.split())  # Zeilenumbrüche und Doppel-Leerzeichen raus
    return s


def kuerzen(text):
    if len(text.encode("utf-8")) <= MAX_BYTES:
        return text
    woerter = text.split(" ")
    raus = ""
    for w in woerter:
        probe = (raus + " " + w).strip()
        if len((probe + " ...").encode("utf-8")) > MAX_BYTES:
            break
        raus = probe
    return raus.rstrip(",;:") + " ..."


def holen(typ, m, d):
    letzter_fehler = None
    for vorlage in QUELLEN:
        url = vorlage.format(typ=typ, m=m, d=d)
        for versuch in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r).get(typ, [])
            except urllib.error.HTTPError as e:
                letzter_fehler = e
                if e.code == 404:
                    break
                time.sleep(2 + versuch * 3)
            except Exception as e:  # Netzwerkfehler
                letzter_fehler = e
                time.sleep(2 + versuch * 3)
    print(f"  Warnung {m:02d}-{d:02d} {typ}: {letzter_fehler}", file=sys.stderr)
    return []


def auswahl(eintraege, schon):
    raus = []
    for e in eintraege:
        jahr = e.get("year")
        text = e.get("text") or ""
        if not isinstance(jahr, int) or not text.strip():
            continue
        t = kuerzen(saeubern(text))
        if t and (jahr, t) not in schon:
            raus.append({"y": jahr, "t": t})
            schon.add((jahr, t))
    return raus


def main():
    os.makedirs("tage", exist_ok=True)
    tag = datetime.date(2024, 1, 1)  # Schaltjahr, damit der 29.02. dabei ist
    zaehler = {"ok": 0, "leer": 0}
    while tag.year == 2024:
        m, d = tag.month, tag.day
        schon = set()
        ereignisse = auswahl(holen("selected", m, d), schon)
        if len(ereignisse) < 3:
            # Zu wenig Auswahl: mit allgemeinen Ereignissen auffüllen, gleichmäßig über die Zeit verteilt
            weitere = auswahl(holen("events", m, d), schon)
            weitere.sort(key=lambda e: e["y"])
            fehlen = MAX_EREIGNISSE - len(ereignisse)
            if weitere and fehlen > 0:
                schritt = max(1, len(weitere) // fehlen)
                ereignisse += weitere[::schritt][:fehlen]
        ereignisse = sorted(ereignisse, key=lambda e: e["y"])
        if len(ereignisse) > MAX_EREIGNISSE:
            # gleichmäßig über die Jahrhunderte verteilt auswählen
            n = len(ereignisse)
            ereignisse = [ereignisse[round(i * (n - 1) / (MAX_EREIGNISSE - 1))] for i in range(MAX_EREIGNISSE)]
        daten = {"m": m, "d": d, "e": ereignisse, "q": "Wikipedia, CC BY-SA 4.0"}
        with open(f"tage/{m:02d}-{d:02d}.json", "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, separators=(",", ":"))
        zaehler["ok" if ereignisse else "leer"] += 1
        print(f"{m:02d}-{d:02d}: {len(ereignisse)} Ereignisse")
        tag += datetime.timedelta(days=1)
        time.sleep(0.3)
    print(f"Fertig: {zaehler['ok']} Tage mit Ereignissen, {zaehler['leer']} leere Tage")
    if zaehler["ok"] < 300:
        sys.exit("Zu viele leere Tage - bitte Log prüfen.")


if __name__ == "__main__":
    main()
