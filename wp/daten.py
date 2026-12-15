"""Gerätedaten (Leistungskurven), Katalogdaten und Klimadaten (PLZ → Norm-Außentemperatur)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATEN = Path(__file__).resolve().parent.parent / "daten"


@lru_cache(maxsize=None)
def geraete() -> dict:
    return json.loads((DATEN / "geraete.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def katalog() -> dict:
    return json.loads((DATEN / "katalog.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def pakete() -> dict:
    datei = DATEN / "pakete.json"
    return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {"pakete": [], "zubehoer": {}, "zubehoerpakete": []}


@lru_cache(maxsize=None)
def klima() -> dict:
    return json.loads((DATEN / "klima.json").read_text(encoding="utf-8"))


def plz_suche(plz: str) -> tuple[str, float] | None:
    """(Ort, Norm-Außentemperatur) zur fünfstelligen PLZ oder None."""
    p = "".join(c for c in str(plz) if c.isdigit())
    if len(p) == 4:
        p = "0" + p
    t = klima()["plz"].get(p)
    return (t[0], float(t[1])) if t else None


@lru_cache(maxsize=None)
def bild_uri(name: str | None) -> str | None:
    """Produktbild als data-URI (für Tabellen in Streamlit)."""
    import base64
    if not name:
        return None
    datei = DATEN / "bilder" / f"{name}.jpg"
    return "data:image/jpeg;base64," + base64.b64encode(datei.read_bytes()).decode() if datei.exists() else None


def geraet(gid: str) -> dict | None:
    return next((g for g in geraete()["geraete"] if g["id"] == gid), None)


def serie(sid: str) -> dict | None:
    return next((s for s in geraete()["serien"] if s["id"] == sid), None)


@lru_cache(maxsize=None)
def mfh() -> dict:
    """MFH-Musterlösungen: Kostenübersicht Bestand/Neubau (mfh_matrix.json)."""
    return json.loads((DATEN / "mfh_matrix.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def hydraulik() -> dict:
    """Hydraulik-Bibliothek aus den Musterlösungen (hydrauliken.json, Bilder in daten/hydrauliken/)."""
    datei = DATEN / "hydrauliken.json"
    return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {"schemata": [], "loesungen": []}


def hydraulik_bild(sid: str):
    return DATEN / "hydrauliken" / f"{sid}.png"


def bv_nr(loesung: str | None) -> str:
    """Bestellvorschlag-Nr. (10-stellig, 4000…) einer Musterlösung, sonst ''."""
    return next((L.get("bv_nr") or "" for L in hydraulik()["loesungen"] if L["id"] == loesung), "") if loesung else ""


def mit_bv(loesung: str) -> str:
    """Musterlösung mit Bestellvorschlag-Nr. (wie mitBv() in index.html)."""
    nr = bv_nr(loesung)
    return f"{loesung} (Bestellvorschlag-Nr. {nr})" if nr else loesung


@lru_cache(maxsize=None)
def stuecklisten() -> dict:
    """Stücklisten der Musterlösungen aus den Bestellvorschlägen (stuecklisten.json, tools/stueckliste_import.py)."""
    datei = DATEN / "stuecklisten.json"
    return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {"loesungen": {}}


def stueckliste(loesung: str | None) -> dict | None:
    """Stückliste einer Musterlösung (bv_nr, summe, gruppen[titel, pos[]]) oder None."""
    return stuecklisten()["loesungen"].get(loesung) if loesung else None


def verdrahtung(sid: str | None) -> list[str]:
    """Bild-IDs der Elektroverdrahtung zu einem Hydraulikschema (daten/hydrauliken/<id>_vd<n>.png), sonst []."""
    s = next((x for x in hydraulik()["schemata"] if x["id"] == sid), None) if sid else None
    return [v for v in (s or {}).get("verdrahtung", []) if hydraulik_bild(v).exists()]
