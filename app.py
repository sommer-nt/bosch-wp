"""Bosch WP-Schnellauslegung (Streamlit) – gleicher Rechenweg wie index.html.

Start:  streamlit run app.py
"""
from __future__ import annotations

import copy
import os
import sys
from datetime import date
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
st.set_page_config(page_title="Bosch WP-Schnellauslegung", page_icon="♨️", layout="wide")

from wp import bericht as B  # noqa: E402
from wp import daten as D  # noqa: E402
from wp import export as X  # noqa: E402
from wp import hydraulik as HY  # noqa: E402
from wp import mfh as M  # noqa: E402
from wp import projekt as P  # noqa: E402
from wp import rechnen as R  # noqa: E402
from wp import schema as S  # noqa: E402
from wp import texte as T  # noqa: E402

BLAU, ROT, VIOLETT = "#007BC0", "#ED0007", "#7a3e9d"
ss = st.session_state

# ------------------------------------------------------------------ Zugang (optional, wie Bosch Flow)
_pw = os.environ.get("APP_PASSWORT", "").strip()
if _pw and not ss.get("angemeldet"):
    st.title("Bosch WP-Schnellauslegung")
    if st.text_input("Passwort", type="password") == _pw:
        ss.angemeldet = True
        st.rerun()
    st.stop()

if "e" not in ss:
    ss.e = P.neu()
E = ss.e
for _k, _v in ss.pop("_vorbelegen", {}).items():   # vorgemerkte Feldwerte (siehe neu_setzen) vor dem Zeichnen setzen
    ss[_k] = _v
# Ein-/Zweifamilienhaus vorerst aus (Hydrauliken in Arbeit): immer Mehrfamilienhaus – wie nurMfh() in index.html.
# Leere Eingaben bleiben leer, geladene Projekte behalten ihre Heizlast.
EFH_AKTIV = False
if not EFH_AKTIV and E["mfh"].get("art") != "mfh":
    _leer = not (E["heizlast"].get("vorgabe_kw") or E["heizlast"].get("flaeche_m2") or E["heizlast"].get("menge")
                 or E["heizlast"].get("huell_a_m2") or E["projekt"].get("name") or E["projekt"].get("plz"))
    E["mfh"]["art"] = "mfh"
    if _leer:
        M.eingaben_folgen(E, "mfh.art")
        E["mfh"]["we"], E["heizlast"]["flaeche_m2"], E["tww"]["personen"] = "", 0.0, 0
DATEN, KAT = D.geraete(), D.katalog()

# Bosch-Gestaltung wie index.html: Tokens des Bosch Frontend-Kits (blue-50 #007BC0, gray-95 #EFF1F2, green-50, red-50,
# yellow-85), eckige Kanten ohne Schatten, Bosch Sans falls installiert (keine Google Fonts)
st.markdown("""<style>
html,body,[class*="css"],.stMarkdown,.stButton button,input,select,textarea{font-family:"Bosch Sans","BoschSans",Arial,Helvetica,sans-serif}
.block-container{padding-top:3rem}
*{border-radius:0!important}
.stButton button,.stDownloadButton button{border:1px solid #007BC0;color:#007BC0;background:#fff;font-weight:400;min-height:40px}
.stButton button:hover,.stDownloadButton button:hover{background:#E8F1FF;color:#00629A;border-color:#00629A}
.stButton button[kind="primary"]{background:#007BC0;color:#fff}
.stTextInput input,.stNumberInput input,.stSelectbox div[data-baseweb="select"]>div{background:#E0E2E5;border:0;border-bottom:1px solid #000}
.stNumberInput input{text-align:right}
.stTabs [data-baseweb="tab"][aria-selected="true"]{color:#007BC0}
.stTabs [data-baseweb="tab-highlight"]{background-color:#007BC0}
.kpi{border:1px solid #E0E2E5;padding:8px 12px;background:#fff;margin-bottom:8px}
.kpi .t{font-size:11px;color:#43464A;text-transform:uppercase}.kpi .v{font-size:21px;font-weight:700;color:#000}
.kpi .s{font-size:11px;color:#71767C}.kpi.ok{border-left:4px solid #00884A}.kpi.warn{border-left:4px solid #FFCF00}.kpi.bad{border-left:4px solid #ED0007}
</style>""", unsafe_allow_html=True)
st.markdown(f"<span style='color:{ROT};font-weight:800;font-size:22px'>BOSCH</span> "
            "<span style='font-size:20px;font-weight:400'>WP-Schnellauslegung</span> "
            "<span style='color:#4a5866'>· Luft/Wasser- und Sole/Wasser-Wärmepumpen · Heizlast, Bivalenzpunkt, Geräteauswahl</span> "
            "<span style='font-size:12px;color:#4a5866;background:#E0E2E5;padding:3px 6px;"
            "margin-left:8px'>Entwickelt von <b style='color:#007BC0'>Daniel Sommer</b> · HC/SDE3-PSD</span>",
            unsafe_allow_html=True)


def erkl(text: str) -> None:
    """Erklärtext (Rechenweg, Norm, Lesehilfe) nur im Expertenmodus – wie .erkl in index.html."""
    if E.get("experte"):
        st.caption(text)


def zahl(label, pfad, **kw):
    teile = pfad.split(".")
    ziel = E
    for t in teile[:-1]:
        ziel = ziel[t]
    k = "n_" + pfad
    if "format" not in kw:
        st_ = kw.get("step", 0.01)
        kw["format"] = "%.0f" if st_ >= 1 else ("%.1f" if st_ >= 0.1 else "%.2f")
    # Feld mit Schlüssel im Session State: Wert kommt von dort (Browser hält ihn fest) – kein zweiter Vorgabewert
    if k in ss:
        ziel[teile[-1]] = st.number_input(label, key=k, **kw)
    else:
        ziel[teile[-1]] = st.number_input(label, value=float(ziel[teile[-1]]), key=k, **kw)


def wahl(label, pfad, optionen: dict, horizontal=True, radio=True, help=None):
    """Auswahl (Radio als Segment) für E[pfad]; liefert True bei Änderung."""
    teile = pfad.split(".")
    ziel = E
    for t in teile[:-1]:
        ziel = ziel[t]
    alt = ziel[teile[-1]]
    liste = list(optionen)
    idx = liste.index(alt) if alt in liste else 0
    k = "w_" + pfad
    if k in ss and ss[k] not in liste:
        del ss[k]
    extra = {} if k in ss else {"index": idx}
    if radio:
        neu_ = st.radio(label, liste, format_func=optionen.get, horizontal=horizontal, key=k, help=help, **extra)
    else:
        neu_ = st.selectbox(label, liste, format_func=optionen.get, key=k, help=help, **extra)
    ziel[teile[-1]] = neu_
    return neu_ != alt


def _feld_setzen(k, v):
    """Wert eines Eingabefelds setzen. Löschen allein genügt nicht: der Browser schickt sonst seinen alten Wert zurück.
    Ist das Feld in diesem Lauf schon gezeichnet, wird der Wert zu Beginn des nächsten Laufs gesetzt."""
    try:
        ss[k] = v
    except st.errors.StreamlitAPIException:
        ss.setdefault("_vorbelegen", {})[k] = v


def neu_setzen(*pfade):
    """Nach automatischer Vorbelegung die Eingabefelder auf die Werte aus E setzen."""
    for p_ in pfade:
        ziel = E
        for t in p_.split(".")[:-1]:
            ziel = ziel.get(t, {})
        v = ziel.get(p_.split(".")[-1])
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            _feld_setzen("n_" + p_, float(v))
            _feld_setzen("w_" + p_, v)          # auch als Auswahlliste möglich (z. B. Gebäudestandard)
        elif v is not None:
            _feld_setzen("w_" + p_, v)


KESSEL_NAME = {"gas": "Gaskessel", "oel": "Ölkessel", "pellet": "Pelletkessel"}


def kennzahlen_html(r: dict, e: dict) -> str:
    """Blaue Kennzahlen-Kachel wie energieHtml() in index.html."""
    en, g = r["energie"], r["gewaehlt"]
    q = en["waerme_kwh"] or 0
    pz = lambda x: x / q * 100 if q > 0 else 0   # noqa: E731
    t_ = "font-size:12px;opacity:.9"
    v_ = "font-size:28px;font-weight:700;line-height:1.25"
    s_ = "font-size:12px;opacity:.85"
    herk = "aus dem Verbrauch" if r["heizlast"]["methode"] == "verbrauch" else f"QH · {T.f(e['heizlast']['vbh'], 0)} h/a"
    biv = "ohne Heizstab" if g.get("bivalenz") is None else f"Bivalenzpunkt {T.ft(g['bivalenz'])} °C"
    kopf = [("Jahreswärme Heizung + Warmwasser", f"{T.f(q, 0)} <small style='font-size:13px;font-weight:400'>kWh/Jahr</small>",
             f"{herk} + Warmwasser {T.f(en['ww_kwh'], 0)} kWh"),
            ("Deckungsanteil Wärmepumpe", f"{T.f(g['deckung'] * 100, 1)} <small style='font-size:13px;font-weight:400'>%</small>",
             f"VDI 4650 · {biv}")]
    if en.get("scop"):
        kopf.append(("Saisonale Leistungszahl SCOP", T.f(en["scop"], 2), f"EN 14825, mittleres Klima · Vorlauf {T.f(r['vl'], 0)} °C"))
    h = ("<div style='background:#007BC0;color:#fff;padding:20px 24px;margin-bottom:8px'>"
         "<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px'>")
    h += "".join(f"<div><div style='{t_}'>{a}</div><div style='{v_}'>{b}</div><div style='{s_}'>{c}</div></div>" for a, b, c in kopf)
    h += "</div>"
    if en.get("scop"):
        teile = [("WP-Strom", en["strom_wp_kwh"], "#FFFFFF"),
                 (KESSEL_NAME[r["zweiter"]], en["kessel_kwh"], "#FFCF00") if r.get("zweiter") else ("Heizstab", en["strom_heizstab_kwh"], "#FFCF00"),
                 ("Erdwärme" if r["waermequelle"] == "sole" else "Umweltwärme", en["umwelt_kwh"], "#00884A")]
        h += "<div style='margin-top:16px;display:grid;gap:6px'>"
        for n_, v, c in teile:
            h += (f"<div style='display:grid;grid-template-columns:120px 1fr 190px;gap:10px;align-items:center;font-size:13px'>"
                  f"<span><i style='display:inline-block;width:10px;height:10px;margin-right:6px;border:1px solid #fff;background:{c}'></i>{n_}</span>"
                  f"<span style='height:10px;background:rgba(255,255,255,.25)'><b style='display:block;height:100%;width:{pz(v):.1f}%;background:{c}'></b></span>"
                  f"<span style='text-align:right'>{T.f(v, 0)} kWh/Jahr · {T.f(pz(v), 1)} %</span></div>")
        h += f"</div><div style='{t_};margin-top:14px'>Energiebilanz – woher die Wärme kommt</div>"
        h += "<div style='display:flex;height:16px;background:rgba(255,255,255,.25);margin-top:4px'>"
        h += "".join(f"<b style='display:block;height:100%;width:{pz(v):.2f}%;background:{c}' title='{n_}'></b>" for n_, v, c in teile)
        h += "</div>"
    return h + "</div>"


ALLTAG = ((30, "Flüstern"), (40, "Bibliothek"), (50, "Kühlschrank"), (60, "Gespräch"), (70, "Staubsauger"))


def schall_skala(lp: float) -> str:
    """Skala der Alltagsgeräusche mit Markierung der Wärmepumpe (wie schallSkala() in index.html)."""
    x = lambda d: 20 + (min(80, max(20, d)) - 20) / 60 * 720   # noqa: E731
    xl = x(lp)
    sv = ("<svg viewBox='0 0 760 86' width='100%' style='max-width:760px;display:block;margin:12px 0 6px'>"
          "<defs><linearGradient id='skalaVerlauf'><stop offset='0' stop-color='#00884A'/><stop offset='.5' stop-color='#FFCF00'/>"
          "<stop offset='1' stop-color='#ED0007'/></linearGradient></defs><rect x='20' y='36' width='720' height='8' fill='url(#skalaVerlauf)'/>")
    for d, t in ALLTAG:
        sv += (f"<line x1='{x(d)}' x2='{x(d)}' y1='32' y2='48' stroke='currentColor'/>"
               f"<text x='{x(d)}' y='62' text-anchor='middle' font-size='12' fill='currentColor'>{d} dB</text>"
               f"<text x='{x(d)}' y='78' text-anchor='middle' font-size='11' fill='currentColor'>{t}</text>")
    sv += (f"<polygon points='{xl - 7},18 {xl + 7},18 {xl},32' fill='#007BC0'/><text x='{min(690, max(70, xl))}' y='13' "
           f"text-anchor='middle' font-size='12' font-weight='700' fill='currentColor'>Wärmepumpe {T.f(lp, 1)} dB(A)</text></svg>")
    return sv


def schall_bereich(r: dict, e: dict) -> None:
    st.markdown("**Berechneter Geräuschpegel**", help=T.GLOSSAR["schall"])
    if r["waermequelle"] == "sole":
        st.caption("Sole/Wasser-Wärmepumpen stehen im Gebäude – es gibt kein Außengeräusch für die Nachbarschaft. "
                   "Schallschutz im Aufstellraum beachten.")
        return
    e.setdefault("schall", {"abstand_m": 5.0, "aufstellung": "frei"})
    c = st.columns(2)
    with c[0]:
        zahl("Abstand Außeneinheit – Immissionsort [m]", "schall.abstand_m", min_value=1.0, step=0.5)
    with c[1]:
        wahl("Aufstellung der Außeneinheit", "schall.aufstellung",
             {"frei": "frei auf dem Boden", "wand": "vor einer Wand", "ecke": "in einer Ecke"}, radio=False)
    s_ = r["schall"] = R.schall(e, r, KAT)   # Eingaben stehen unter dem Ergebnis – hier nachrechnen
    if not s_:
        st.caption(f"Für {r['gewaehlt']['geraet']} ist im Katalog noch kein Schallleistungspegel (ErP) hinterlegt – Wert aus dem Datenblatt ergänzen.")
        return
    g = r["gewaehlt"]
    auf = {"frei": "frei aufgestellt", "wand": "vor einer Wand", "ecke": "in einer Ecke"}[s_["aufstellung"]]
    nachts = [x for x in s_["gebiete"] if x["nacht_ok"]]
    wohn = next(x for x in s_["gebiete"] if x["gebiet"] == "allgemeines Wohngebiet")
    k = st.columns(3)
    k[0].metric("Schallleistung LWA (ErP)", f"{T.f(s_['lw_db'], 0)} dB(A)",
                help=f"{g['n']} Geräte zusammen {T.f(s_['lw_gesamt_db'], 1)} dB(A)" if g["n"] > 1 else "Katalogwert der Außeneinheit")
    k[1].metric(f"Schalldruckpegel in {T.f(s_['abstand_m'], 1)} m", f"{T.f(s_['lp_db'], 1)} dB(A)",
                help=f"{auf} (DΩ = {T.f(s_['domega_db'], 0)} dB)")
    k[2].metric("Nachts eingehalten bis", nachts[-1]["gebiet"] if nachts else "kein Gebiet",
                help=f"allgemeines Wohngebiet nachts {wohn['nacht']} dB(A): " + ("eingehalten" if wohn["nacht_ok"] else "überschritten"))
    st.markdown(schall_skala(s_["lp_db"]), unsafe_allow_html=True)
    zeichen = lambda ok: " ✓" if ok else " ✗"   # noqa: E731
    st.dataframe([{"Gebiet (Immissionsrichtwerte TA Lärm 6.1)": x["gebiet"],
                   "Tag 6–22 Uhr": f"{x['tag']} dB(A){zeichen(x['tag_ok'])}",
                   "Nacht 22–6 Uhr": f"{x['nacht']} dB(A){zeichen(x['nacht_ok'])}"} for x in s_["gebiete"]], hide_index=True)
    erkl("Vereinfachte Abschätzung nach TA Lärm A.2.4.3 mit dem Schallleistungspegel nach ErP (Katalog), ohne Zuschläge für "
               "Tonhaltigkeit, weitere Reflexionen und Vorbelastung. Für Bauantrag und Nachbarschaft den Höchstwert aus dem "
               "Datenblatt ansetzen und die Landesbauordnung (Abstandsflächen) beachten.")


def kuehl_bereich(r: dict, e: dict) -> None:
    """Kühlbetrieb der gewählten Wärmepumpe und Kühldaten aller Geräte (wie kuehlHtml()/kuehlTabelle() in index.html)."""
    st.markdown("**Kühlbetrieb der gewählten Wärmepumpe**", help=T.GLOSSAR["kuehlung"])
    g = r.get("gewaehlt")
    e.setdefault("kuehlung", {"last_kw": 0.0, "vl": 18, "t_aussen": 35.0})
    c = st.columns(3)
    with c[0]:
        vl = st.selectbox("Kühlwasser", [18, 7], index=0 if int(e["kuehlung"].get("vl") or 18) != 7 else 1,
                          format_func={18: "18 °C · Flächenkühlung", 7: "7 °C · Gebläsekonvektoren"}.get, key="k_vl")
        e["kuehlung"]["vl"] = vl
    with c[1]:
        zahl("Außentemperatur [°C]", "kuehlung.t_aussen", min_value=10.0, max_value=45.0, step=1.0)
    with c[2]:
        zahl("Kühllast (optional) [kW]", "kuehlung.last_kw", min_value=0.0, step=0.5)
    if not g:
        st.caption("–")
    elif r["waermequelle"] == "sole":
        st.caption("Sole/Wasser: Kühlen passiv über die Erdsonde – keine Kühlleistung nach EN 14511 hinterlegt.")
    else:
        k = r["kuehlung"] = R.kuehlung(e, r, KAT)   # Eingaben stehen unter dem Ergebnis – hier nachrechnen
        if not k:
            st.caption(f"Für {g['geraet']} liegen noch keine Kühldaten vor.")
        else:
            anz = f"{k['n']} × " if k["n"] > 1 else ""
            m = st.columns(4)
            m[0].metric(f"Kühlleistung A{T.f(k['t'], 0)}/W{k['vl']}" + (" (max.)" if k["kurve"] else ""), f"{T.f(k['q_kw'], 2)} kW",
                        help=(f"{anz}{T.f(k['q_geraet_kw'], 2)} kW · min. {T.f(k['q_min_kw'], 1)} kW je Gerät" if k["kurve"]
                              else "nur Wert bei A35 vorhanden"))
            m[1].metric("EER", T.f(k["eer"], 2))
            if k["nom_kw"] is not None:
                m[2].metric("Nominell A35/W18", f"{T.f(k['nom_kw'], 2)} kW")
            if k["last_kw"] > 0:
                m[3].metric(f"Kühllast {T.f(k['last_kw'], 1)} kW", f"{T.f(k['abdeckung'] * 100, 0)} %",
                            delta="gedeckt" if k["ok"] else "nicht gedeckt", delta_color="normal" if k["ok"] else "inverse")
            kv = (KAT["geraete"][g["geraet"]]["kuehlung"].get("kurven") or {}).get(str(k["vl"])) if k["kurve"] else None
            if kv:
                fk = go.Figure()
                fk.add_scatter(x=kv["t"], y=[q * k["n"] for q in kv["max"]], name=f"{anz}max.", mode="lines", line=dict(color=BLAU, width=3))
                fk.add_scatter(x=kv["t"], y=kv["min"], name="min. (1 Gerät)", mode="lines", line=dict(color=BLAU, width=2, dash="dash"))
                if k["last_kw"] > 0:
                    fk.add_hline(y=k["last_kw"], line_color="black", annotation_text="Kühllast")
                fk.add_vline(x=k["t"], line_color=VIOLETT)
                fk.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), xaxis_title="Außentemperatur [°C]",
                                 yaxis_title="Kühlleistung [kW]", yaxis_rangemode="tozero", legend=dict(orientation="h"))
                st.plotly_chart(fk, width="stretch")
            else:
                st.caption("Nur Herstellerwert bei A35 – eine Kennlinie über der Außentemperatur liegt für dieses Gerät nicht vor.")
            st.caption(("Flächenkühlung nur oberhalb des Taupunkts (Taupunktwächter)." if k["vl"] == 18 else
                        "Gebläsekonvektoren mit Kondensatablauf; Leitungen diffusionsdicht dämmen.") + f" Quelle: {k['quelle']}.")
    st.markdown("**Kühldaten aller Wärmepumpen** – EN 14511, A35 = Außenluft 35 °C")
    zeilen = []
    for d in DATEN["geraete"]:
        if D.serie(d["serie"]).get("quelle", "luft") != "luft":
            continue
        kd = KAT["geraete"].get(d["id"], {}).get("kuehlung")
        z_ = lambda x: T.f(x, 2) if x is not None else "–"   # noqa: E731  deutsche Schreibweise wie index.html
        kd_ = kd or {}
        zeilen.append({"Wärmepumpe": d["id"] + (" ◀" if g and g["geraet"] == d["id"] else ""),
                       "A35/W7 kW": z_(kd_.get("a35w7")), "EER W7": z_(kd_.get("eer_a35w7")), "A35/W18 kW": z_(kd_.get("a35w18")),
                       "EER W18": z_(kd_.get("eer_a35w18")), "A35/W18 nominell": z_(kd_.get("a35w18_nom")),
                       "EER nominell": z_(kd_.get("eer_a35w18_nom")),
                       "Kennlinie": ("10–45 °C" if kd.get("kurven") else "nur A35") if kd else "keine Kühldaten"})
    st.dataframe(zeilen, hide_index=True, width="stretch")


def kosten_bereich(r: dict, e: dict) -> None:
    st.markdown("**Geschätzte Energiekosten und Einsparung**", help=T.GLOSSAR["kosten"])
    e.setdefault("kosten", {"strom_wp": 0.28, "strom_hs": 0.35, "alt": "gas", "preis_alt": 0.12, "eta_alt": 0.90})
    c = st.columns(5)
    with c[0]:
        if wahl("Bisherige Heizung", "kosten.alt", {"gas": "Erdgas", "oel": "Heizöl", "strom": "Strom-Direktheizung"}, radio=False):
            e["kosten"]["preis_alt"], e["kosten"]["eta_alt"] = R.KOSTEN_ALT[e["kosten"]["alt"]]
            neu_setzen("kosten.preis_alt", "kosten.eta_alt")
    with c[1]:
        zahl("Preis bisher [€/kWh]", "kosten.preis_alt", min_value=0.0, step=0.01, format="%.2f")
    with c[2]:
        zahl("Nutzungsgrad η bisher", "kosten.eta_alt", min_value=0.3, max_value=1.1, step=0.01, format="%.2f")
    with c[3]:
        zahl("Strom WP-Tarif [€/kWh]", "kosten.strom_wp", min_value=0.0, step=0.01, format="%.2f")
    with c[4]:
        zahl("Strom Heizstab [€/kWh]", "kosten.strom_hs", min_value=0.0, step=0.01, format="%.2f")
    if r.get("zweiter"):
        e["kosten"].setdefault("preis_kessel", R.KESSEL[r["zweiter"]][0])
        e["kosten"].setdefault("eta_kessel", R.KESSEL[r["zweiter"]][1])
        c2 = st.columns(5)
        with c2[0]:
            zahl("Brennstoff 2. WE [€/kWh]", "kosten.preis_kessel", min_value=0.0, step=0.01, format="%.2f")
        with c2[1]:
            zahl("Nutzungsgrad η 2. WE", "kosten.eta_kessel", min_value=0.3, max_value=1.1, step=0.01, format="%.2f")
    k = r["kosten"] = R.kosten(e, r)   # Eingaben stehen unter dem Ergebnis – hier nachrechnen
    if not k:
        st.caption(f"Für {r['gewaehlt']['geraet']} ist im Katalog noch kein SCOP hinterlegt – ohne SCOP keine Strom- und Kostenschätzung.")
        return
    alt = {"gas": "Erdgas", "oel": "Heizöl", "strom": "Strom-Direktheizung"}[k["alt"]]
    spar = k["ersparnis_eur"] >= 0
    m = st.columns(3)
    m[0].metric("Wärmepumpe pro Jahr", f"{T.f(k['neu_eur'], 0)} €",
                help=f"WP-Strom {T.f(k['wp_eur'], 0)} € + " + (f"{KESSEL_NAME[k['zweiter']]} {T.f(k['kessel_eur'], 0)} €" if k.get("zweiter")
                                                               else f"Heizstab {T.f(k['hs_eur'], 0)} €"))
    m[1].metric(f"Bisher ({alt}) pro Jahr", f"{T.f(k['alt_eur'], 0)} €",
                help=f"{T.f(k['alt_kwh'], 0)} kWh · {T.f(k['preis_alt'], 2)} €/kWh · η {T.f(k['eta_alt'], 2)}")
    anteil = f"{T.f(abs(k['ersparnis_eur']) / k['alt_eur'] * 100, 0)} %" if k["alt_eur"] > 0 else None
    m[2].metric("Einsparung pro Jahr" if spar else "Mehrkosten pro Jahr", f"{T.f(abs(k['ersparnis_eur']), 0)} €",
                delta=(f"−{anteil}" if spar else f"+{anteil}") if anteil else None, delta_color="inverse")
    erkl("Schätzung ohne Grund- und Zählergebühren, Wartung, Preisentwicklung und Förderung. "
               "Bisheriger Bedarf = Jahreswärme / Nutzungsgrad; Heizöl: 1 l ≈ 10 kWh.")


@st.cache_data(show_spinner=False)
def hyd_bild_voll(sid: str) -> str:
    """Hydraulikbild in voller Auflösung (2600 px) als <img> – st.image würde es auf 1460 px verkleinern, und bei Bildern
    mit Farbpalette rechnet Pillow dabei nur „nächster Nachbar“: dünne Linien und Schrift werden unscharf."""
    import base64
    b64 = base64.b64encode(D.hydraulik_bild(sid).read_bytes()).decode()
    return (f"<img src='data:image/png;base64,{b64}' alt='Hydraulikschema {sid}' "
            "style='width:100%;height:auto;background:#fff;border:1px solid #E0E2E5'>")


@st.cache_data(show_spinner=False)
def hyd_vorschau(sid: str, breite: int = 1000) -> bytes:
    """Vorschaubild: in Vollfarbe umwandeln und mit Lanczos verkleinern (scharf, kleiner als Streamlits Grenze)."""
    import io
    from PIL import Image
    with Image.open(D.hydraulik_bild(sid)) as im:
        im = im.convert("RGB")
        im.thumbnail((breite, breite), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90, optimize=True)
        return buf.getvalue()


def stueckliste_bereich(lid: str | None, k: str) -> None:
    """Stückliste des Bestellvorschlags zum Aufklappen, mit CSV für Excel (wie stuecklisteHtml() in index.html)."""
    sl = D.stueckliste(lid)
    if not sl:
        return
    n = sum(1 for g in sl["gruppen"] for p in g["pos"] if not T.stueckliste_art(p))
    alt = any(T.stueckliste_art(p) for g in sl["gruppen"] for p in g["pos"])
    with st.expander(f"Stückliste Bestellvorschlag {sl['bv_nr']} · {n} Positionen" + (" + Alternativen/Bedarfspositionen" if alt else "")):
        st.download_button("Stückliste als CSV (Excel)", T.stueckliste_csv(sl, True).encode("utf-8"), f"Stueckliste_{sl['bv_nr']}.csv",
                           "text/csv", key="stl_" + k, on_click="ignore")
        st.dataframe([{"Gruppe": g["titel"] + (" · Bedarfs-Titel" if g.get("bedarf") else ""), "Pos.": p["pos"], "Menge": T.f(p["menge"], 2 if p["menge"] % 1 else 0) + (" m" if p["einheit"] == "m" else ""),
                       "Bezeichnung": p["text"] + (" · " + T.stueckliste_art(p) if T.stueckliste_art(p) else ""), "Typ": p["typ"], "TTNR": p["ttnr"],
                       "Einzelpreis [€]": p["ep"], "Summe [€]": p["summe"]} for g in sl["gruppen"] for p in g["pos"]],
                     hide_index=True, width="stretch",
                     column_config={"Einzelpreis [€]": st.column_config.NumberColumn(format="%.2f"),
                                    "Summe [€]": st.column_config.NumberColumn(format="%.2f")})
        if sl.get("summe") is not None:
            st.caption(f"Nettowert Bestellvorschlag {T.euro2(sl['summe'])} (ohne Alternativen und Bedarfspositionen) · "
                       "Quelle: Bestellvorschlag (PDF), Kurzübersicht")


def mfh_bereich(r: dict, e: dict) -> None:
    v, MD = r["mfh"], D.mfh()
    a_ = MD["annahmen"][v["tabelle"]]
    st.markdown("**MFH-Musterlösung** – Musterlösungen Bosch · Kostenübersicht 20.08.2026")
    st.caption(f"{'Neubau' if v['tabelle'] == 'neubau' else 'Bestand'} · {MD['systeme'][v['system']]} · {M.WW_TEXT[v['ww']]} · "
               f"{v['we']} WE · Heizlast QH {T.f(v['qh'], 1)} kW · Musterannahmen: {a_['flaeche_we']} m² und "
               f"{T.f(a_['personen_we'], 1)} Personen je WE, {a_['spez_w_m2']} W/m²")
    if not v["zellen"]:
        st.info("Die Musterlösungen sind mit Luft/Wasser-Wärmepumpen geplant – für Sole/Wasser gibt es keine. Die Wärmepumpe wird frei aus den Sole-Geräten ausgelegt." if v.get("waermequelle") == "sole"
                else "Für diese Kombination gibt es noch keine Musterlösung.")
        return
    ids = [z_["id"] for z_ in v["zellen"]]
    gew = {a["zelle"]["id"] for a in v["auswahl"]}
    beschr = {z_["id"]: f"{z_['we']} WE · {z_['kw']} kW" + (f" · {z_['komponenten'][0]}" if z_["system"] != "mono" else "")
              for z_ in v["zellen"]}
    wahl_ = st.radio("Musterlösung", ["auto"] + ids, horizontal=True, key="mfh_zelle",
                     index=(ids.index(e["mfh"]["zelle"]) + 1) if e["mfh"].get("zelle") in ids else 0,
                     format_func=lambda x: "automatisch (" + " / ".join(beschr[i_] for i_ in ids if i_ in gew) + ")" if x == "auto" else beschr[x])
    if (wahl_ if wahl_ != "auto" else "") != (e["mfh"].get("zelle") or ""):
        e["mfh"]["zelle"] = "" if wahl_ == "auto" else wahl_
        st.rerun()
    if v["ausserhalb"]:
        st.warning("Heizlast bzw. Wohneinheiten liegen über den Musterlösungen – größte Musterlösung angezeigt, Anlage individuell planen.")
    g_ = r["gewaehlt"]
    for a in v["auswahl"]:
        z_ = a["zelle"]
        st.markdown(f"<div style='font-size:12px;font-weight:700;color:#4a5866;text-transform:uppercase;margin-top:8px'>"
                    f"{MD['systeme'][z_['system']]} · {z_['we']} WE / {z_['kw']} kW{' · ' + z_['komponenten'][0] if z_['system'] != 'mono' else ''}</div>"
                    f"<b>{' · '.join(z_['komponenten'])}</b> · Summe netto {T.euro(z_['summe'])}", unsafe_allow_html=True)
        bv_ = D.bv_nr(z_.get("loesung"))
        c_bv1, c_bv2 = st.columns([2, 1])
        c_bv1.markdown(f"Musterlösung **{z_.get('loesung') or '–'}** · Bestellvorschlag-Nr.:")
        if bv_:
            c_bv2.code(bv_, language=None)   # mit Kopier-Symbol
        st.caption(f"Muster-Heizlast {z_['we']} WE · {a_['flaeche_we']} m² · {a_['spez_w_m2']} W/m² = {T.f(a['muster_qh'], 1)} kW · "
                   f"Prüfung mit Ihren Eingaben: {M.pruef_text(a, r)}")
        if g_ and g_["geraet"] == z_["geraet"] and g_["n"] == z_["n"]:
            st.caption("✓ als Wärmepumpe gewählt")
        elif st.button("Wärmepumpe übernehmen", key="mfh_ueb_" + z_["id"]):
            e["auswahl"].update(geraet=z_["geraet"], anzahl=z_["n"], inneneinheit="")
            st.rerun()
        stueckliste_bereich(z_.get("loesung"), z_["id"])
    erkl("Die passende Hydraulik zur Musterlösung wählen Sie im Reiter „Hydraulik“. Musterlösungen ersetzen keine Fachplanung.")


STUFE_ZEICHEN = {"passt": "✅", "vorlage": "🟡", "prinzip": "❌"}


def hydraulik_bereich(r: dict, e: dict) -> None:
    """Hydraulik-Auswahl aus den Musterlösungen – wie hydHtml() in index.html."""
    lib, g_ = D.hydraulik(), r["gewaehlt"]
    st.markdown("**Hydraulik auswählen** – Hydraulikschemata der Musterlösungen")
    if not g_:
        st.caption("Erst eine Wärmepumpe auslegen – dann erscheinen hier die passenden Hydrauliken zur Auswahl.")
        return
    liste = HY.schemata(e, r, lib)
    passend = [x for x in liste if x["passend"]]
    gew = HY.gewaehlt(e, r, lib)
    st.caption(f"Maschine: {(str(g_['n']) + ' × ') if g_['n'] > 1 else ''}{g_['geraet']} · {HY.WW_TEXT[HY.ww_art(e, r)]} · "
               f"{HY.SYSTEM_TEXT[HY.system_art(e, lib)]}"
               + (f" · {len(passend)} passende Hydraulik(en) aus den Musterlösungen." if passend else "."))
    for t_ in HY.hinweise(e, r, lib):
        st.warning(t_)
    erkl("Ampel: ✅ passt direkt = Schema 1 : 1 verwendbar · 🟡 Vorlage = gleiche Baureihe, die genannten Punkte ergänzen · "
               "❌ Prinzip = andere Baureihe, nur zur Orientierung.")

    def stufe(x: dict) -> str:
        return f"{STUFE_ZEICHEN[x['stufe']]} {HY.STUFE_TEXT[x['stufe']]}"

    if gew:
        st.markdown(f"**{'Ausgewählt' if gew['manuell'] else 'Vorgeschlagen'}: {gew['titel']}** · {stufe(gew)}")
        if gew["anpassen"]:
            st.markdown("**Anpassen:**\n" + "\n".join("- " + t_ for t_ in gew["anpassen"]))
        st.markdown(hyd_bild_voll(gew["id"]), unsafe_allow_html=True)
        st.caption("Musterlösungen mit diesem Schema: " + ", ".join(D.mit_bv(n_) for n_ in gew["loesungen"])
)
        vd_ = D.verdrahtung(gew["id"])
        if vd_:
            with st.expander(f"Elektroverdrahtung ({len(vd_)} {'Seiten' if len(vd_) > 1 else 'Seite'})"):
                for v_ in vd_:
                    st.markdown(hyd_bild_voll(v_), unsafe_allow_html=True)
    alle = st.toggle(f"Alle {len(liste)} Hydrauliken zeigen", key="hyd_alle")
    zeigen = liste if alle else (passend or liste[:4])
    for x in zeigen:
        c_b, c_t = st.columns([1, 2])
        c_b.image(hyd_vorschau(x["id"]), width="stretch")
        c_t.markdown(f"**{x['titel']}** · {stufe(x)}  \n" + " · ".join(f"{'✅' if x['passt'][k] else '❌'} {t}" for k, t, _ in HY.MERKMALE)
                     + "".join("  \n– " + t_ for t_ in x["anpassen"])
                     + f"  \nMusterlösungen: {', '.join(D.mit_bv(n_) for n_ in x['loesungen'])}")
        aktiv = gew and gew["id"] == x["id"] and gew["manuell"]
        if c_t.button("Auswahl aufheben" if aktiv else "Diese Hydraulik wählen", key="hyd_" + x["id"]):
            e["hydraulik"] = {**(e.get("hydraulik") or {}), "schema": "" if aktiv else x["id"]}
            st.rerun()
    ls = HY.loesungen(e, r, lib)
    if ls:
        st.markdown("**Musterlösungen mit Excel-Auslegung zu dieser Maschine**")
        erkl("„Auslegung übernehmen“ setzt die Eingaben der Excel-Auslegung (PLZ, Heizlast, Warmwasser, Vorlauf, Kriterium, "
                   "Wärmepumpe) – der Rechenkern prüft die Musterlösung dann nach.")
        for L in ls:
            a = L["auslegung"]
            c_a, c_b = st.columns([4, 1])
            c_a.caption(f"{L['id']}{' · Bestellvorschlag-Nr. ' + L['bv_nr'] if L.get('bv_nr') else ''} · {'Neubau' if L['gebaeude'] == 'neubau' else 'Bestand'} · {L['we'] or '–'} WE · "
                        f"{(str(L['n']) + ' × ') if L['n'] > 1 else ''}{L['geraet']} · QGES {T.f(a['qges'], 1)} kW · Vorlauf "
                        f"{T.f(a['vl'], 0)} °C{' (angenommen)' if a.get('vl_angenommen') else ''} · "
                        f"{ {'hybrid': 'GEG-Hybrid (0,3 · Q)', 'monoenergetisch': 'monoenergetisch', 'monovalent': 'monovalent'}.get(a['auslegung'], '–')} · "
                        f"PLZ {a['plz']} (θe {T.ft(a['nat'])} °C)" + ("" if L["schemata"] else " · ohne eigenes Schema"))
            if c_b.button("Auslegung übernehmen", key="ausl_" + L["id"]):
                ss.e = HY.uebernehmen(e, L)
                for k_ in [k_ for k_ in ss if str(k_).startswith(("n_", "w_", "hk_", "mfh_"))]:
                    del ss[k_]
                st.rerun()


kopf_l, kopf_r = st.columns([3, 1])
with kopf_r:
    E["experte"] = st.toggle("Expertenmodus", E.get("experte", False),
                             help="Zusätzlich: Gebäudehülle, Heizwert, Nutzungsgrad, Vollbenutzungsstunden, Warmwasser nach "
                                  "DIN V 18599, Lastprofil/Nachheizzeit, Sperrzeit, Betriebsweise, Baureihen")
EX = E["experte"]
# gewählte Baureihe immer in der Liste (Filter erweitern), wie index.html
if E["auswahl"]["geraet"] and E.get("serien"):
    _sid = (D.geraet(E["auswahl"]["geraet"]) or {}).get("serie")
    if _sid and _sid not in E["serien"]:
        E["serien"].append(_sid)
links, rechts = st.columns([1, 2.2], gap="large")

# ================================================================== Eingaben (Reihenfolge der Schnellauslegung)
with links:
    with st.expander("① Gebäude & Standort", expanded=True, key="ex_1"):
        if wahl("Gebäude · Mehrfamilienhaus", "gebaeude.typ", {"neubau": "Neubau", "sanierung": "Sanierung / Bestand"},
                help=None if EFH_AKTIV else "Ein-/Zweifamilienhaus folgt (Hydrauliken in Arbeit)."):
            neubau = E["gebaeude"]["typ"] == "neubau"
            E["klima"]["heizgrenze"] = 12.0 if neubau else 15.0
            E["heizkreise"] = [{"typ": "fbh" if neubau else "hk"}]
            E["vl"] = float(T.VERTEILUNG_VL["fbh" if neubau else "hk"])
            for k_ in [k_ for k_ in ss if str(k_).startswith("hk_")]:
                del ss[k_]
            E["heizlast"]["spez_w_m2"] = float(T.SPEZ[E["gebaeude"]["typ"]][1][0])
            M.eingaben_folgen(E, "gebaeude.typ")
            neu_setzen("klima.heizgrenze", "vl", "heizlast.methode", "heizlast.spez_w_m2", "heizlast.flaeche_m2", "heizlast.gebaeudeart", "heizlast.vbh", "tww.personen", "tww.system")
            st.rerun()
        # Mehrfamilienhaus: Wohneinheiten und Warmwasserbereitung gleich zu Beginn (MFH-Musterbestellvorschläge)
        if EFH_AKTIV:
            if wahl("Gebäudegröße", "mfh.art", {"efh": "Ein-/Zweifamilienhaus", "mfh": "Mehrfamilienhaus"}):
                M.eingaben_folgen(E, "mfh.art")
                neu_setzen("heizlast.methode", "heizlast.spez_w_m2", "heizlast.flaeche_m2", "heizlast.gebaeudeart", "heizlast.vbh", "tww.personen", "tww.system")
                st.rerun()
        if E["mfh"]["art"] == "mfh":
            # Startwert 8 nur angezeigt (Plus/Minus sofort nutzbar – ein leeres Feld sperrt sie); übernommen wird erst eine Änderung
            we_start = int(E["mfh"]["we"]) if E["mfh"]["we"] else 8
            we_neu = st.number_input("Wohneinheiten [WE]", 2, 40, we_start, key="mfh_we",
                                     help=None if E["mfh"]["we"] else "Mit + / − oder Eingabe wählen – erst dann rechnet das Tool.")
            if we_neu is not None and (we_neu != we_start or E["mfh"]["we"]) and we_neu != E["mfh"]["we"]:
                E["mfh"]["we"] = int(we_neu)
                M.eingaben_folgen(E, "mfh.we")
                neu_setzen("heizlast.methode", "heizlast.spez_w_m2", "heizlast.flaeche_m2", "heizlast.gebaeudeart", "heizlast.vbh", "tww.personen", "tww.system")
                st.rerun()
            if wahl("Warmwasserbereitung", "mfh.ww", {"friwa": "Zentral · FriWa", "hiu": "Dezentral · HIU", "dle": "Ohne · DLE",
                                                      "speicher": "Speicher · bis 4 WE"}, help="Je WE 80 m² und 3,5 Personen. Zentral: Frischwasserstation mit eigenem Puffer. Dezentral: Wohnungsstationen (HIU, 2-Leiter). Ohne: Durchlauferhitzer je Wohnung. Speicher: nur bis NL 4 (etwa 4 WE)."):
                M.eingaben_folgen(E, "mfh.ww")
                neu_setzen("heizlast.methode", "heizlast.spez_w_m2", "heizlast.flaeche_m2", "heizlast.gebaeudeart", "heizlast.vbh", "tww.personen", "tww.system")
                st.rerun()
            anl = {"mono": "Monoenergetisch", "hybrid": "Hybrid · MH200", "bivalent": "Bivalent · CC8000"}
            anl_akt = HY.system_art(E, D.hydraulik())   # ohne Wahl: aus der Betriebsweise
            anl_neu = st.radio("Anlagenart", list(anl), index=list(anl).index(anl_akt), format_func=anl.get, horizontal=True,
                               key=f"anl_{anl_akt}", help="Monoenergetisch: Wärmepumpe mit Heizstab. Hybrid: Gas-Brennwertgerät + CS5800/6800 über MH200 (6–8 WE). Bivalent: Kessel + CS5001 über CC8000 (ab 10 WE). Hybrid und bivalent nach GEG-Hybrid-Kriterium.")
            if anl_neu != anl_akt:
                E["mfh"]["system"] = anl_neu
                M.eingaben_folgen(E, "mfh.system")
                neu_setzen("auslegung")
                st.rerun()
            # nur Kesselarten, für die Bosch-Geräte in den Daten stehen; bei nur einer Art keine Auswahl
            zw_arten = [k_ for k_, v_ in D.mfh().get("zweiter", {"gas": ["GC"]}).items() if v_] or ["gas"]
            if E.get("zweiter") not in zw_arten:
                E["zweiter"] = zw_arten[0]
                E["kosten"]["preis_kessel"], E["kosten"]["eta_kessel"] = R.KESSEL[E["zweiter"]]
            if anl_akt != "mono" and len(zw_arten) > 1:
                zw_txt = {"gas": "Gas-Brennwert", "oel": "Öl-Brennwert", "pellet": "Pellet"}
                if wahl("Zweiter Wärmeerzeuger", "zweiter", {k_: zw_txt[k_] for k_ in zw_arten}, radio=False):
                    E["kosten"]["preis_kessel"], E["kosten"]["eta_kessel"] = R.KESSEL[E["zweiter"]]
                    neu_setzen("kosten.preis_kessel", "kosten.eta_kessel")
                    st.rerun()
        arten = {a: a for a in R.VOLLBENUTZUNGSSTUNDEN}
        c_ga, c_ti = st.columns(2)
        with c_ga:
            if wahl("Gebäudeart", "heizlast.gebaeudeart", arten, radio=False):
                E["heizlast"]["vbh"] = float(R.VOLLBENUTZUNGSSTUNDEN[E["heizlast"]["gebaeudeart"]])
                neu_setzen("heizlast.vbh")
        with c_ti:
            zahl("Raumtemperatur θi [°C]", "klima.innen", step=1.0)
        c_plz, c_ort = st.columns([1, 2])
        plz = c_plz.text_input("PLZ", E["projekt"]["plz"], max_chars=5)
        if plz != E["projekt"]["plz"]:
            E["projekt"]["plz"] = plz
            treffer = D.plz_suche(plz) if len(plz) >= 4 else None
            if treffer:
                E["projekt"]["ort"], E["klima"]["nat"] = treffer
                neu_setzen("klima.nat")
                st.rerun()
        E["projekt"]["ort"] = c_ort.text_input("Ort", E["projekt"]["ort"])
        c1, c2 = st.columns(2)
        with c1:
            zahl("Norm-Außentemp. θe [°C]", "klima.nat", step=0.5, help="Über die PLZ vorbelegt (DIN/TS 12831-1)")
        with c2:
            zahl("Heizgrenztemperatur [°C]", "klima.heizgrenze", step=1.0, help="Neubau 12 °C, Bestand 15 °C")

    with st.expander("② Wärmebedarf", expanded=True, key="ex_2"):
        h = E["heizlast"]
        methoden = {"vorgabe": "Heizlast kW", "flaeche": "W/m²", "verbrauch": "Jahresverbrauch"}
        if EX or h["methode"] == "huelle":
            methoden["huelle"] = "Gebäudehülle"
        wahl("Methode", "heizlast.methode", methoden)
        if h["methode"] == "vorgabe":
            zahl("Heizlast (Berechnung DIN EN 12831) [kW]", "heizlast.vorgabe_kw", min_value=0.0, step=0.1)
        elif h["methode"] == "flaeche":
            zahl("Beheizte Wohnfläche [m²]", "heizlast.flaeche_m2", min_value=0.0, step=1.0)
            standards = {float(v): t for v, t in T.SPEZ[E["gebaeude"]["typ"]]}
            if h["spez_w_m2"] in standards or not EX:
                if h["spez_w_m2"] not in standards:
                    h["spez_w_m2"] = next(iter(standards))
                wahl("Gebäudestandard", "heizlast.spez_w_m2", standards, radio=False)
            if EX:
                zahl("Spezifischer Wärmebedarf [W/m²]", "heizlast.spez_w_m2", min_value=0.0, step=1.0)
        elif h["methode"] == "huelle":
            zahl("Gebäudehüllfläche A [m²]", "heizlast.huell_a_m2", min_value=0.0)
            zahl("H'T [W/m²K]", "heizlast.ht", min_value=0.0, step=0.01)
            zahl("Luftvolumen V (Ve · 0,76) [m³]", "heizlast.volumen_m3", min_value=0.0)
            zahl("Luftwechsel n [1/h]", "heizlast.luftwechsel", min_value=0.0, step=0.1)
        else:
            traeger = {"gas": "Erdgas", "oel": "Heizöl", "pellet": "Pellets", "kwh": "kWh (Fernwärme, Strom …)"}
            if wahl("Energieträger", "heizlast.energietraeger", traeger, radio=False):
                h["heizwert"] = R.HEIZWERT[h["energietraeger"]][0]
                neu_setzen("heizlast.heizwert")
            einheit = R.HEIZWERT[h["energietraeger"]][1]
            zahl(f"Jahres-Gesamtverbrauch [{einheit}]", "heizlast.menge", min_value=0.0, step=10.0)
            h["ww_im_verbrauch"] = st.checkbox("Warmwasser im Verbrauch enthalten", h["ww_im_verbrauch"])
            if EX:
                zahl(f"Heizwert Hu [kWh/{einheit}]", "heizlast.heizwert", min_value=0.0, step=0.01)
                zahl("Vollbenutzungsstunden th (VDI 2067) [h/a]", "heizlast.vbh", min_value=1.0, step=50.0)
                zahl("Jahresnutzungsgrad Altanlage η", "heizlast.nutzungsgrad", min_value=0.5, max_value=1.1, step=0.01,
                     help="1,0 = Rechenweg Excel (ohne Umrechnungsfaktoren und Gradtage)")
            erkl("Excel-Blatt „DIN EN 12831 Heizlast nach Verbrauch mit TWW“: Øh,in = Øh,g + Ew,g,in / (td · 365). "
                       "Der Warmwasser-Zuschlag läuft dabei automatisch über die Nachheizzeit.")

    hk_kurz = T.heizkreis_liste(E)
    with st.expander(f"③ Heizkreise · {len(hk_kurz)} Kreis{'e' if len(hk_kurz) > 1 else ''} · Vorlauf {T.f(E['vl'], 0)} °C",
                     expanded=False, key="ex_3"):
        kreise = T.heizkreis_liste(E)
        neu_kreise = []
        for h_ in kreise:
            typ = st.selectbox(f"Heizkreis {h_['nr']} · {'gemischt' if h_['gemischt'] else 'ungemischt'} · {h_['vl']} °C",
                               list(T.HK_TYP), index=list(T.HK_TYP).index(h_["typ"]), format_func=T.HK_TYP.get, key=f"hk_{h_['nr']}")
            neu_kreise.append({"typ": typ})
        b1, b2 = st.columns(2)
        if b1.button("+ Heizkreis", disabled=len(kreise) >= T.HK_MAX, width="stretch"):
            neu_kreise.append({"typ": "hk" if any(k_["typ"] == "fbh" for k_ in neu_kreise) else "fbh"})
        if b2.button("− Heizkreis", disabled=len(kreise) <= 1, width="stretch"):
            neu_kreise.pop()
            ss.pop(f"hk_{len(kreise)}", None)
        if neu_kreise != [{"typ": h_["typ"]} for h_ in kreise]:
            E["heizkreise"] = neu_kreise
            E["vl"] = float(max(T.VERTEILUNG_VL[k_["typ"]] for k_ in neu_kreise))
            neu_setzen("vl")
            st.rerun()
        zahl("Max. erforderliche Vorlauftemperatur [°C]", "vl", min_value=30.0, max_value=70.0, step=1.0,
             help="Vorschlag aus dem Heizkreis mit dem höchsten Vorlauf: FBH 35 °C, Konvektoren 45 °C, Heizkörper 55 °C. "
                  "Kreise mit niedrigerem Vorlauf werden gemischt.")

    tw_kurz = (f"{T.f(E['tww']['personen'], 0)} P · {T.f(E['tww']['zapftemp'], 0)} °C" if E["tww"].get("aktiv")
               else "nicht über die Wärmepumpe")
    with st.expander(f"④ Warmwasser · {tw_kurz}", expanded=False, key="ex_4"):
        t = E["tww"]
        ist_mfh = E["mfh"]["art"] == "mfh"
        if ist_mfh:
            st.caption(f"Mehrfamilienhaus: Warmwasserbereitung „{M.WW_TEXT[E['mfh']['ww']]}“ (Karte ①).")
        t["aktiv"] = st.checkbox("Warmwasser über die Wärmepumpe", t["aktiv"], disabled=ist_mfh)
        zahl("Anzahl Personen", "tww.personen", min_value=0.0, step=1.0)
        if ist_mfh:
            st.caption("System: " + ("Speichersystem" if t["system"] == "speicher" else "Frischwasserstation / Wohnungsstation mit Puffer"))
        else:
            wahl("System", "tww.system", {"speicher": "Speichersystem", "friwa": "Frischwasserstation"})
        zahl("Zapftemperatur [°C]", "tww.zapftemp", min_value=35.0, max_value=65.0, step=1.0)
        if t.get("bezug", "liter") == "liter":
            zahl("Warmwassermenge je Person bei 45 °C [l/(P·d)]", "tww.liter_p", min_value=0.0, step=5.0)
        if EX:
            st.markdown("**Experte · Warmwasser**")
            wahl("Leistungszuschlag QTW", "tww.methode",
                 {"auto": "automatisch", "personen": "Personen × Lastprofil", "nachheizzeit": "Jahresbedarf / Nachheizzeit"}, radio=False)
            if t["methode"] == "personen":
                wahl("Lastprofil", "tww.kw_person", {0.1: "Standard 0,10 kW/P", 0.2: "Standard Plus 0,20 kW/P",
                                                     0.25: "Regendusche 0,25 kW/P"}, radio=False)
            wahl("Nachheizzeit td", "tww.td", {4: "Standard · 4 h/d", 3: "Gehobener Standard · 3 h/d", 2: "Luxus · 2 h/d"}, radio=False)
            zahl("Kaltwassertemperatur [°C]", "tww.t_kw", min_value=5.0, max_value=20.0, step=1.0)
            bezug = {"liter": "Liter je Person (45 °C)", "personen": "DIN V 18599-10 je Person", "flaeche": "DIN V 18599-10 je m²"}
            alt_n = t["nutzung"]
            geaendert = wahl("Bedarf nach", "tww.bezug", bezug, radio=False)
            if t["bezug"] != "liter":
                wahl("Nutzung (DIN V 18599-10)", "tww.nutzung", {n: n for n in R.TWW_BEDARF}, radio=False)
                if geaendert or alt_n != t["nutzung"]:
                    t["qwb"] = R.TWW_BEDARF[t["nutzung"]][1 if t["bezug"] == "flaeche" else 0]
                    neu_setzen("tww.qwb")
                    st.rerun()
                zahl("Qw,b [kWh/(m²·d)]" if t["bezug"] == "flaeche" else "Qw,b [kWh/(P·d)]", "tww.qwb",
                     min_value=0.0, step=0.0001, format="%.4f")
                if t["bezug"] == "flaeche":
                    zahl("Nutzfläche ANGF [m²]", "tww.flaeche_m2", min_value=0.0)

    wq_kurz = "Luft/Wasser" if E["waermequelle"] == "luft" else "Sole/Wasser"
    with st.expander(f"⑤ Wärmequelle · {wq_kurz}" + (" · Expertenwerte" if EX else ""), expanded=EX, key="ex_5"):
        if wahl("Wärmequelle", "waermequelle", {"luft": "Luft/Wasser", "sole": "Sole/Wasser"}):
            E["auslegung"] = "monovalent" if E["waermequelle"] == "sole" else "monoenergetisch"
            E["auswahl"].update(geraet="", anzahl=1, inneneinheit="")
            neu_setzen("auslegung")
            st.rerun()
        if E["waermequelle"] == "luft":
            st.caption("Außenaufstellung der Außeneinheit (Monoblock) – R290-Sicherheitsbereich und Schall beachten.")
            zahl("Entfernung Außeneinheit – Gebäude [m]", "aufstellung.entfernung_m", min_value=0.0, step=1.0)
        else:
            st.caption("Innenaufstellung; Wärmequelle Erdwärmesonde/Flächenkollektor (Sole ≈ 0 °C). Üblich: monovalent.")
        if EX:
            st.markdown("**Experte · Auslegung**")
            if wahl("Betriebsweise", "auslegung", {"monoenergetisch": "monoenergetisch (0,7 · QGES bei A-7 = −7 °C Außenluft)",
                                                   "monovalent": "monovalent (QGES bei θe)",
                                                   "hybrid": "GEG-Hybrid (0,3 · QH bei A-7 = −7 °C Außenluft)"}, radio=False):
                M.eingaben_folgen(E, "auslegung")
            wahl("Sperrzeit Energieversorger", "sperrzeit_h", {0: "keine", 2: "2 h → +5 %", 4: "4 h → +10 %", 6: "6 h → +15 %"}, radio=False)
            if E["waermequelle"] == "luft":
                zahl("Spreizung Verbindungsleitung [K]", "aufstellung.spreizung", min_value=3.0, max_value=10.0, step=1.0)
            else:
                zahl("Spez. Entzugsleistung Erdsonde [W/m]", "aufstellung.entzug_w_m", min_value=10.0, max_value=100.0, step=5.0)
            quelle_ids = [s_["id"] for s_ in DATEN["serien"] if s_.get("quelle", "luft") == E["waermequelle"]]
            andere = [x for x in (E["serien"] or [s_["id"] for s_ in DATEN["serien"]]) if x not in quelle_ids]
            gew = st.multiselect("Baureihen", quelle_ids, default=[x for x in (E["serien"] or quelle_ids) if x in quelle_ids],
                                 format_func=lambda x: D.serie(x)["name"].replace("Compress ", ""))
            alle_ids = andere + gew
            E["serien"] = [] if set(alle_ids) == {s_["id"] for s_ in DATEN["serien"]} else alle_ids

    pw_kurz = ((f"{E['auswahl']['anzahl']} × " if E["auswahl"]["anzahl"] > 1 else "") + E["auswahl"]["geraet"]) if E["auswahl"]["geraet"] \
        else "Beste Lösung"
    with st.expander(f"⑥ Produktwahl · {pw_kurz}", expanded=False, key="ex_6"):
        R_ = R.rechne(E, DATEN, KAT)
        modus = st.radio("Auswahl", ["auto", "manuell"], horizontal=True, index=1 if E["auswahl"]["geraet"] else 0,
                         format_func={"auto": "Beste Lösung", "manuell": "Produkt wählen"}.get)
        if modus == "auto" and E["auswahl"]["geraet"]:
            E["auswahl"].update(geraet="", anzahl=1, inneneinheit="")
            st.rerun()
        if modus == "manuell":
            ok = {c["geraet"]: c for c in R_["kandidaten"]}
            optionen = [g_["id"] for g_ in DATEN["geraete"] if D.serie(g_["serie"]).get("quelle", "luft") == E["waermequelle"]]
            vorher = E["auswahl"]["geraet"] or (R_["gewaehlt"]["geraet"] if R_["gewaehlt"] else optionen[0])
            gw = st.selectbox("Wärmepumpe", optionen, index=optionen.index(vorher) if vorher in optionen else 0,
                              format_func=lambda x: x + (" ✓" if ok.get(x, {}).get("ok") else ""))
            if gw != E["auswahl"]["geraet"]:
                E["auswahl"].update(geraet=gw, anzahl=ok[gw]["n"] if gw in ok else 1, inneneinheit="")
                st.rerun()
            smax = D.serie(D.geraet(gw)["serie"])["kaskade_max"]
            if smax > 1:
                n = st.number_input("Anzahl (Kaskade)", 1, smax, min(int(E["auswahl"]["anzahl"]), smax))
                if n != E["auswahl"]["anzahl"]:
                    E["auswahl"]["anzahl"] = n
                    st.rerun()
            else:
                E["auswahl"]["anzahl"] = 1
                st.caption("Diese Baureihe ist nicht kaskadierbar.")
        R_ = R.rechne(E, DATEN, KAT)
        ies = T.inneneinheiten(R_, KAT)
        if ies:
            typen = [i_["typ"] for i_ in ies]
            akt = E["auswahl"]["inneneinheit"] if E["auswahl"]["inneneinheit"] in typen else typen[0]
            E["auswahl"]["inneneinheit"] = st.selectbox("Inneneinheit / Regelung", typen, index=typen.index(akt),
                                                        format_func=lambda x: x + " – " + next(i_["art"] for i_ in ies if i_["typ"] == x))
        E["preise_drucken"] = st.checkbox("Preise (UVP) im PDF – intern", E["preise_drucken"])
        E["projekt"]["notiz"] = st.text_area("Notiz", E["projekt"]["notiz"], height=70)
        R_ = R.rechne(E, DATEN, KAT)

    with st.expander("Projektangaben für Ausdruck" + (f" · {E['projekt']['name']}" if E["projekt"]["name"] else ""),
                     expanded=False, key="ex_projekt"):
        c_p1, c_p2 = st.columns(2)
        E["projekt"]["name"] = c_p1.text_input("Projekt / Bauvorhaben", E["projekt"]["name"])
        E["projekt"]["kunde"] = c_p2.text_input("Kunde / Interessent", E["projekt"]["kunde"])
        c_s1, c_s2 = st.columns([3, 1])
        E["projekt"]["strasse"] = c_s1.text_input("Straße", E["projekt"].get("strasse", ""))
        E["projekt"]["hausnr"] = c_s2.text_input("Nr.", E["projekt"].get("hausnr", ""))
        if EX:
            E["projekt"]["bearbeiter"] = st.text_input("Bearbeiter", E["projekt"]["bearbeiter"])
    st.divider()
    if not E["projekt"]["datum"]:
        E["projekt"]["datum"] = date.today().isoformat()
    name = (E["projekt"]["name"] or "Projekt").replace(" ", "_")
    c_s, c_r = st.columns(2)
    c_s.download_button("💾 Projekt speichern (.json)", P.dumps(E), f"WP-Auslegung_{name}.json", "application/json",
                        width="stretch")
    if c_r.button("↺ Zurücksetzen", width="stretch", help="Alle Eingaben auf leer zurücksetzen (vorher speichern!)"):
        ss.e = P.neu()
        for k_ in [k_ for k_ in ss if str(k_).startswith(("n_", "w_", "hk_", "mfh_"))]:
            del ss[k_]
        st.rerun()
    datei = st.file_uploader("Projekt öffnen (.json, auch aus der HTML-Version)", type="json")
    if datei is not None and ss.get("geladen") != datei.file_id:
        try:
            ss.e = P.loads(datei.getvalue().decode("utf-8"))
            ss.geladen = datei.file_id
            for k in [k for k in ss if str(k).startswith("n_")]:
                del ss[k]
            st.rerun()
        except ValueError as fehler:
            st.error(str(fehler))

# ================================================================== Ergebnisse
r = M.rechne(E, DATEN, KAT, D.mfh())   # MFH: Wärmepumpe der Musterlösung bei „Beste Lösung“
g = r["gewaehlt"]
ie = T.inneneinheit(E, r, KAT)
with rechts:
    bestell_titel = "Musterlösung" if r.get("mfh") else "Systempakete"
    t_ueb, t_leis, t_kuehl, t_ger, t_hyd, t_best, t_rech = st.tabs(["Überblick", "Leistung & Heizkurve", "Kühlung", "Geräteauswahl",
                                                           "Hydraulik & Warmwasser", bestell_titel, "Rechenweg"])
    with t_ueb:
        st.markdown("**Auf einen Blick**")
        # neutrale Sätze ohne zusätzliches Symbol (sonst „• •“ mit dem Listenpunkt)
        st.markdown("\n".join(f"- {(T.STATUS_ICON[x['status']] + ' ') if x['status'] else ''}{x['text']}" for x in T.klartext(E, r, KAT)))
        for m in T.meldungen(E, r, KAT):
            st.warning(m)
        abw = [] if EX else T.experten_abweichungen(E)
        if abw:
            c_a, c_b = st.columns([4, 1])
            c_a.warning("Experteneinstellungen aktiv: " + ", ".join(abw) + ".")
            if c_b.button("Auf Standard zurücksetzen"):
                T.experten_zuruecksetzen(E)
                for k_ in [k_ for k_ in ss if str(k_).startswith(("w_", "n_"))]:
                    del ss[k_]
                st.rerun()
        ks = [("Gesamtheizlast QGES", f"{T.f(r['qges'], 2)} kW", f"QH {T.f(r['qh'], 2)} + QTW {T.f(r['qtw'], 2)} + QSperr {T.f(r['qsperr'], 2)}", ""),
              ("Mindestleistung WP", f"{T.f(r['mindestleistung'], 2)} kW", T.KRITERIUM[r["kriterium"]], "")]
        if g and g["moeglich"]:
            ks += [("Bivalenzpunkt", T.biv_text(g), "Schnitt mit Gebäudekennlinie", "ok" if g["ok"] else "bad"),
                   ("Leistung bei θe", f"{T.f(g['q_nat'], 2)} kW", f"Abdeckung {T.f(g['abdeckung'] * 100, 0)} %", "ok" if g["abdeckung"] >= 1 else "warn"),
                   ("Kessel bei θe", f"{T.f(g['heizstab_kw'], 2)} kW", KESSEL_NAME[r["zweiter"]], "") if r.get("zweiter") else
                   ("Heizstab bei θe", f"{T.f(g['heizstab_kw'], 2)} kW",
                    f"verfügbar {T.f(g['heizstab_max_kw'], 0)} kW" if g["heizstab_max_kw"] is not None else "bauseits",
                    "ok" if g["heizstab_kw"] <= 0 else "warn"),
                   ("WP-Deckungsanteil", f"{T.f(g['deckung'] * 100, 1)} %", f"VDI 4650 ({'Sole' if r['waermequelle'] == 'sole' else 'Luft'}/Wasser, parallel)", "ok" if g["deckung"] >= 0.98 else "warn")]
        spalten = st.columns(3)
        for i, (a, b, c, klasse) in enumerate(ks):
            tip = T.GLOSSAR.get(T.KPI_GLOSSAR.get(a, ""), "").replace("'", "&#39;")
            spalten[i % 3].markdown(f"<div class='kpi {klasse}' title='{tip}'><div class='t'>{a}{' ⓘ' if tip else ''}</div><div class='v'>{b}</div>"
                                    f"<div class='s'>{c}</div></div>", unsafe_allow_html=True)

        if g:
            k = KAT["geraete"].get(g["geraet"], {})
            s = D.serie(g["serie"])
            bilder = [(KAT.get("bilder", {}).get(g["geraet"]), g["geraet"]), ((ie or {}).get("bild"), (ie or {}).get("typ"))]
            bilder = [(D.DATEN / "bilder" / f"{b_}.jpg", t_) for b_, t_ in bilder if b_ and (D.DATEN / "bilder" / f"{b_}.jpg").exists()]
            if bilder:
                st.image([str(b_) for b_, _ in bilder], caption=[t_ for _, t_ in bilder], width=150)
            st.subheader(("{} × ".format(g["n"]) if g["n"] > 1 else "") + g["geraet"])
            st.caption(f"{s['name']} · {s['bauart']} · {('aus MFH-Musterlösung' if r.get('mfh_wp') else 'Empfehlung') if not E['auswahl']['geraet'] else 'manuell gewählt'}"
                       + (f" · mit {ie['typ']} ({ie['art']})" if ie else ""))
            d = st.columns(4)
            d[0].metric("Bestell-Nr. Außeneinheit", k.get("artnr") or "–")
            d[1].metric("Bestell-Nr. Inneneinheit", (ie or {}).get("artnr") or "–")
            d[2].metric(f"Max. Leistung {'B0' if r['waermequelle'] == 'sole' else 'A-7'}/W{T.f(r['vl'], 0)}", f"{T.f(g.get('q_a7'), 2)} kW")
            d[3].metric("Taktgrenze", f"≈ {T.ft(g['taktgrenze'])} °C" if g.get("taktgrenze") is not None else "–")
            st.caption(f"SCOP 35/55 °C: {T.f(k.get('scop35'), 2)} / {T.f(k.get('scop55'), 2)} · Schallleistung ErP: "
                       f"{k.get('lw_db', '–')} dB(A) · {k.get('masse', '')} · UVP (intern): {T.euro(k['uvp'] * g['n']) if k.get('uvp') else '–'}"
                       + (f" + {T.euro(ie['uvp'])}" if ie and ie.get("uvp") else ""))

        if r.get("kennlinien"):
            kl = r["kennlinien"]
            fig = go.Figure()
            # Modulationsbereich zwischen Mindest- und Maximalleistung (wie index.html)
            if kl["min"]:
                fig.add_scatter(x=kl["t"], y=kl["min"], mode="lines", line=dict(width=0), hoverinfo="skip", showlegend=False)
                fig.add_scatter(x=kl["t"], y=kl["max"], mode="lines", line=dict(width=0), fill="tonexty",
                                fillcolor="rgba(0,123,192,0.08)", hoverinfo="skip", showlegend=False)
            for d_ in DATEN["geraete"]:
                if d_["serie"] == g["serie"] and d_["id"] != g["geraet"]:
                    kk = R.kurve_bei_vl(d_["max"], r["vl"])
                    if kk:
                        fig.add_scatter(x=kl["t"], y=R.werte_im_bereich(kk, kl["t"], g["n"]), name=d_["kurz"], mode="lines",
                                        line=dict(color="#a0aab5", width=1, dash="dot"))
            if kl["min"]:
                fig.add_scatter(x=kl["t"], y=kl["min"], name="Mindestleistung (1 Gerät)", mode="lines", line=dict(color=BLAU, dash="dash"))
            fig.add_scatter(x=kl["t"], y=kl["last"], name="Gebäudekennlinie", mode="lines", line=dict(color="#141e29", width=2.5))
            fig.add_scatter(x=kl["t"], y=kl["max"], name=(f"{g['n']} × " if g["n"] > 1 else "") + g["geraet"] + " (max.)", mode="lines",
                            line=dict(color=BLAU, width=3.5))
            t0_, t1_ = kl["t"][0], kl["t"][-1]
            marken = [(r["nat"], f"θe {T.ft(r['nat'])} °C · Auslegungsgrenze", "#4a5866")]
            if R.monovalent(g):
                marken.append((r["nat"], "<b>kein Bivalenzpunkt – WP deckt bis θe allein (monovalent)</b>", "#1E8449"))
            if g["bivalenz_art"] == "punkt":
                fig.add_vrect(x0=g["bivalenz"] - 0.8, x1=g["bivalenz"] + 0.8, fillcolor="#f28c28", opacity=0.22, line_width=0)
                qb = R.last(g["bivalenz"], r["qh"] + r["qsperr"], r["qtw"], r["nat"], r["heizgrenze"])
                fig.add_scatter(x=[g["bivalenz"]], y=[qb], mode="markers", marker=dict(size=12, color="#f28c28", line=dict(color="white", width=2)),
                                name="Bivalenzpunkt", hoverinfo="skip")
                marken.append((g["bivalenz"], f"<b>Bivalenzpunkt {T.ft(g['bivalenz'])} °C</b>", "#B35C00"))
            if g.get("taktgrenze") is not None and r["nat"] < g["taktgrenze"] <= t1_:
                qt = R.last(g["taktgrenze"], r["qh"] + r["qsperr"], r["qtw"], r["nat"], r["heizgrenze"])
                fig.add_scatter(x=[g["taktgrenze"]], y=[qt], mode="markers", marker=dict(size=9, color="white", line=dict(color=BLAU, width=2)),
                                name="Taktgrenze", hoverinfo="skip")
                marken.append((g["taktgrenze"], f"Taktgrenze ≈ {T.ft(g['taktgrenze'])} °C", BLAU))
            fig.add_vline(x=r["nat"], line_dash="dot", line_color="#78889a")
            # Ablese-Linie (verschiebbar, Standard θe) – Werte stehen unter dem Diagramm
            tm_ = (E.get("ansicht") or {}).get("t_marke")
            ab_ = R.ablesen(r, tm_)
            if ab_:
                fig.add_vline(x=ab_["t"], line_color=VIOLETT, line_width=2)
                fig.add_scatter(x=[ab_["t"]] * (2 if ab_["wp_max"] is not None else 1),
                                y=[ab_["bedarf"]] + ([ab_["wp_max"]] if ab_["wp_max"] is not None else []), mode="markers",
                                marker=dict(size=9, color=["#141e29", BLAU][:2 if ab_["wp_max"] is not None else 1]), showlegend=False)
                if abs(ab_["t"] - r["nat"]) > 1e-9:
                    marken.append((ab_["t"], f"<b>Ablesen {T.ft(ab_['t'])} °C</b>", VIOLETT))
            # Beschriftungsband über dem Diagramm: Marken nach x sortiert, bei Platzmangel in die nächste Zeile
            spanne = max(1e-9, t1_ - t0_)
            reihen = []
            for x_, txt_, farbe_ in sorted(marken):
                w_ = (len(txt_.replace("<b>", "").replace("</b>", "")) * 7.0 + 10) / 900 * spanne
                xm_ = min(max(x_, t0_ + w_ / 2), t1_ - w_ / 2)
                ri_ = next((i_ for i_, re_ in enumerate(reihen) if all(xm_ + w_ / 2 < u_ or xm_ - w_ / 2 > v_ for u_, v_ in re_)), None)
                if ri_ is None:
                    reihen.append([])
                    ri_ = len(reihen) - 1
                reihen[ri_].append((xm_ - w_ / 2, xm_ + w_ / 2))
                fig.add_annotation(x=xm_, y=1, xref="x", yref="paper", yanchor="bottom", yshift=4 + 18 * (len(marken) and ri_), text=txt_,
                                   showarrow=False, font=dict(size=12, color=farbe_))
            fig.update_layout(height=430 + 18 * len(reihen), margin=dict(l=10, r=10, t=14 + 20 * len(reihen), b=10),
                              xaxis_title="Außentemperatur in °C", yaxis_title="Heizleistung in kW", yaxis_rangemode="tozero",
                              legend=dict(orientation="h", y=-0.18), template="plotly_white")
            st.plotly_chart(fig, width="stretch")
            if ab_:
                c_s, c_b = st.columns([4, 1])
                t_neu = c_s.slider("Ablese-Linie bei Außentemperatur [°C]", float(kl["t"][0]), float(kl["t"][-1]), float(ab_["t"]), 0.5,
                                   key="t_marke", help="Zur Veranschaulichung verschiebbar (z. B. −5 °C oder tiefer, je nach Gebiet) – "
                                                       "ändert die Auslegung nicht. Standard: Norm-Außentemperatur θe.")
                if c_b.button("auf θe", key="t_marke_nat"):
                    E.setdefault("ansicht", {})["t_marke"] = None
                    ss.pop("t_marke", None)
                    st.rerun()
                if abs(t_neu - ab_["t"]) > 1e-9:
                    E.setdefault("ansicht", {})["t_marke"] = t_neu
                    st.rerun()
                st.caption(f"Bei {T.ft(ab_['t'])} °C{' (θe)' if abs(ab_['t'] - r['nat']) < 1e-9 else ''}: Bedarf {T.f(ab_['bedarf'], 1)} kW · "
                           f"Wärmepumpe max. {T.f(ab_['wp_max'], 1) + ' kW' if ab_['wp_max'] is not None else '–'}"
                           + (f" (min. {T.f(ab_['wp_min'], 1)} kW je Gerät)" if ab_["wp_min"] is not None else "") + " · "
                           + (f"Heizstab {T.f(ab_['heizstab'], 1)} kW" if ab_["heizstab"] else
                              ("Wärmepumpe deckt allein" if ab_["wp_max"] is not None else "außerhalb der Herstellerdaten")))
            st.caption(T.min_hinweis(r))

    with t_leis:
        hkv = r.get("heizkurve")
        if hkv:
            st.markdown("**Heizkurve** – Vorlauf- und Rücklauftemperatur über der Außentemperatur (DIN EN 442)")
            fh = go.Figure()
            fh.add_scatter(x=hkv["t"], y=hkv["vl"], name="Vorlauf", mode="lines", line=dict(color=ROT, width=3))
            fh.add_scatter(x=hkv["t"], y=hkv["rl"], name="Rücklauf", mode="lines", line=dict(color=BLAU, width=2, dash="dash"))
            pk = hkv["punkte"]
            fh.add_scatter(x=[float(t_) for t_ in pk], y=list(pk.values()), mode="markers+text", showlegend=False,
                           text=[f"A{t_}: {T.f(v_, 1)} °C" for t_, v_ in pk.items()], textposition="top right", marker=dict(size=9, color=ROT))
            if g and g.get("vl_max_geraet"):
                fh.add_hline(y=g["vl_max_geraet"], line_dash="dash", line_color="#78889a",
                             annotation_text=f"max. Vorlauf WP {T.f(g['vl_max_geraet'], 0)} °C")
            fh.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), xaxis_title="Außentemperatur in °C",
                             yaxis_title="Temperatur in °C", legend=dict(orientation="h", y=1.15), template="plotly_white")
            st.plotly_chart(fh, width="stretch")
            erkl(f"Maßgebend: {T.HK_TYP.get(hkv['typ'], hkv['typ'])} (Exponent n = {T.f(hkv['exponent'], 1)}, Spreizung "
                       f"{T.f(hkv['spreizung'], 0)} K bei θe) · {T.f(r['vl'], 0)} °C Vorlauf bei θe {T.ft(r['nat'])} °C bis zur Heizgrenze "
                       f"{T.ft(r['heizgrenze'])} °C. Bei milderen Außentemperaturen sinkt der Vorlauf – die Wärmepumpe arbeitet dann effizienter "
                       f"und mit mehr Leistung als im Diagramm oben (dort konstant {T.f(r['vl'], 0)} °C wie Excel-Werkzeug).")

        if r.get("eheizer"):
            st.markdown(f"**E-Heizer je Baugröße** – QGES {T.f(r['qges'], 2)} kW − Heizleistung bei θe {T.ft(r['nat'])} °C "
                        f"und {T.f(r['vl'], 0)} °C Vorlauf (wie Excel-Werkzeug)")
            st.dataframe([{"Bild": D.bild_uri(KAT.get("bilder", {}).get(x["geraet"])),
                           "Wärmepumpe": (f"{x['n']} × " if x["n"] > 1 else "") + x["geraet"] + (" (gewählt)" if x["geraet"] == g["geraet"] else ""),
                           f"Leistung bei θe": x["text_q"], "E-Heizer": x["text_eh"], "in Watt": x["text_w"], "Bewertung": x["bewertung"]}
                          for x in T.eheizer_zeilen(r)], hide_index=True, width="stretch",
                         column_config={"Bild": st.column_config.ImageColumn("", width="small")})
            vb = r.get("vdi_bivalenz")
            tab = {"ϑBiv in °C": ["Leistungsanteil μ", "αH,a bivalent-parallel", "αH,a bivalent-alternativ"]}
            for i_, t_ in enumerate(R.VDI_BIV_T):
                tab[("+" if t_ > 0 else "") + str(t_)] = [R.VDI_BIV_MU[i_], R.VDI_BIV_PAR[i_], R.VDI_BIV_ALT[i_]]
            naechst = min(R.VDI_BIV_T, key=lambda t_: abs(t_ - vb["t_biv"])) if vb else None
            st.markdown("**Deckungsanteil nach Bivalenzpunkt** (DIN V 4701-10 / VDI 4650)")
            import pandas as pd
            df = pd.DataFrame(tab)
            spalte = ("+" if naechst and naechst > 0 else "") + str(naechst) if vb else None
            st.dataframe(df.style.format({c_: "{:.2f}" for c_ in df.columns[1:]}).set_properties(
                subset=[spalte] if spalte else [], **{"background-color": "#007BC0", "color": "white", "font-weight": "bold"}),
                hide_index=True, width="stretch")
            if vb:
                st.caption(f"Bivalenzpunkt {T.ft(g['bivalenz'])} °C: αH,a parallel ≈ {T.f(vb['alpha_parallel'], 2)}, "
                           f"alternativ ≈ {T.f(vb['alpha_alternativ'], 2)} (linear interpoliert).")

        if r.get("energie") and g:
            st.markdown("**Alle Kennzahlen auf einen Blick**", help=T.GLOSSAR["scop"])
            st.markdown(kennzahlen_html(r, E), unsafe_allow_html=True)
            erkl("Grobe Schätzung: Strom = Wärme · Deckungsanteil / SCOP (EN 14825, mittleres Klima, zwischen 35 und 55 °C "
                       "interpoliert); Restwärme = Wärme · (1 − Deckungsanteil) über Heizstab bzw. Kessel (Hybrid / bivalent). Ohne SCOP im Katalog nur Jahreswärme und Deckungsanteil.")
        if g:
            schall_bereich(r, E)
            kosten_bereich(r, E)

    with t_kuehl:
        kuehl_bereich(r, E)

    with t_ger:
        st.markdown("**Mögliche Wärmepumpen** – kleinste passende Größe je Gerät (★ kleinste der Baureihe)")
        emp = set(r["empfehlung_je_serie"])
        zeilen = []
        # gewählte Baureihe zuerst, darunter die Alternativen aus anderen Baureihen (wie index.html)
        # ungeeignete Geräte (reichen auch als Kaskade nicht) nur auf Wunsch und dann am Ende; die gewählte bleibt sichtbar
        def ungeeignet(c):
            return not (c["moeglich"] and c["ok"]) and not (g and c["geraet"] == g["geraet"])
        n_ung = sum(1 for c in r["kandidaten"] if ungeeignet(c))
        alle_k = st.toggle(f"Nicht geeignete Geräte zeigen ({n_ung})", value=True, key="kand_alle") if n_ung else False
        liste = sorted([c for c in r["kandidaten"] if alle_k or not ungeeignet(c)],
                       key=lambda c: (1 if ungeeignet(c) else 0, 0 if g and c["serie"] == g["serie"] else 1))
        for c in liste:
            zeilen.append({"": "🟢" if c["ok"] else ("⚪" if not c["moeglich"] else "🔴"),
                           "Gruppe": "nicht geeignet" if ungeeignet(c) else ("gewählte Baureihe" if g and c["serie"] == g["serie"]
                                                                              else "Alternative"),
                           "Bild": D.bild_uri(KAT.get("bilder", {}).get(c["geraet"])),
                           "Wärmepumpe": c["geraet"] + (" ★" if f"{c['geraet']}|{c['n']}" in emp else ""), "Anz.": c["n"],
                           f"{'B0' if r['waermequelle'] == 'sole' else 'A-7'}/W{T.f(r['vl'], 0)} [kW]": round(c["q_a7"], 2) if c["moeglich"] else None,
                           "bei θe [kW]": round(c["q_nat"], 2) if c["moeglich"] else None,
                           "Abdeckung [%]": round(c["abdeckung"] * 100) if c["moeglich"] else None,
                           "Bivalenzpunkt": T.biv_text(c), "Heizstab [kW]": round(c["heizstab_kw"], 1) if c["moeglich"] else None,
                           "Deckung [%]": round(c["deckung"] * 100, 1) if c["moeglich"] else None,
                           "UVP [€]": KAT["geraete"].get(c["geraet"], {}).get("uvp", 0) * c["n"] or None,
                           "Hinweis": c["grund"] or ("überdimensioniert" if c.get("ueberdimensioniert") else "")})
        st.dataframe(zeilen, hide_index=True, width="stretch",
                     column_config={"Bild": st.column_config.ImageColumn("", width="small"),
                                    "Gruppe": st.column_config.TextColumn("Gruppe", width=150),            # „gewählte Baureihe“ ganz lesbar
                                    "Wärmepumpe": st.column_config.TextColumn("Wärmepumpe", width=190)})
        erkl("A-7/W.. = Heizleistung bei −7 °C Außenluft und Auslegungsvorlauf (Prüfpunkt nach EN 14511, Bezug der Mindestleistung); "
                   "B0/W.. bei Sole/Wasser = Sole 0 °C. θe = Norm-Außentemperatur.")

    with t_hyd:
        hydraulik_bereich(r, E)
        if g:
            st.markdown("**Vereinfachte Prinzipskizze** – Übersicht zur Auslegung")
            svg = S.schema_svg(r, ie, T.heizkreis_liste(E), S.FARBEN_DRUCK).replace('width="900" height="470"', 'width="100%"')
            st.markdown("<div style='background:#fff;border:1px solid #d3dce5;border-radius:12px;padding:8px'>" + svg + "</div>",
                        unsafe_allow_html=True)
            erkl("Vereinfachte Prinzipdarstellung der Auslegung. Maßgeblich ist die oben ausgewählte Hydraulik der Musterlösung.")
        kacheln = T.anbindung(E, r)
        if kacheln:
            st.markdown("**Warmwasser & Anbindung**")
            sp_ = st.columns(len(kacheln) if len(kacheln) <= 4 else 3)
            for i_, (a_, b_, c_) in enumerate(kacheln):
                sp_[i_ % len(sp_)].markdown(f"<div class='kpi'><div class='t'>{a_}</div><div class='v'>{b_}</div><div class='s'>{c_}</div></div>",
                                            unsafe_allow_html=True)
    with t_best:
        # ---- MFH-Musterlösung – wie mfhHtml() in index.html
        if r["mfh"]:
            mfh_bereich(r, E)

        # ---- Passende Systempakete (BOPA) – wie index.html
        if g and not r["mfh"]:
            PK = D.pakete()
            st.markdown("**Passende Systempakete (BOPA)** – Komplettpaket mit Speicher und Zubehör · Preisvorteil 6 %")
            if g["n"] > 1:
                st.caption("Für Kaskaden gibt es keine Komplettpakete – Zubehör und Speicher in der Planung festlegen.")
            else:
                pl = T.pakete_fuer(r, ie, PK)
                if not pl:
                    st.caption(f"Für {g['geraet']} sind im Produktkatalog keine Systempakete aufgeführt.")
                if pl and r["tww"]["system"] == "friwa" and r["tww"]["aktiv"]:
                    st.caption("Hinweis: Die Pakete enthalten Warmwasserspeicher – für eine Frischwasserstation Paket ohne Speicher wählen.")
                titel = []
                for p_ in pl:
                    if p_["titel"] not in titel:
                        titel.append(p_["titel"])
                for t_ in titel:
                    gruppe = [p_ for p_ in pl if p_["titel"] == t_]
                    st.markdown(f"<div style='font-size:12px;font-weight:700;color:#4a5866;text-transform:uppercase;margin-top:6px'>{t_}</div>",
                                unsafe_allow_html=True)
                    st.dataframe([{"Paket": p_["paket"] + (" ★" if p_["passt"] else ""), "Variante": p_["variante"],
                                   "WW-Speicher [l]": p_["ww_l"], "Puffer [l]": p_["puffer_l"], "Bestell-Nr.": p_["artnr"],
                                   "UVP [€]": p_["uvp"]} for p_ in gruppe], hide_index=True, width="stretch")
                    with st.expander("Paketinhalt"):
                        st.markdown("\n".join("- " + x_ for x_ in gruppe[0]["inhalt"]))
                if pl:
                    erkl(f"★ passt zur gewählten Inneneinheit{' (' + ie['typ'] + ')' if ie else ''}. "
                               "Quelle: Produktkatalog Klima-, Lüftungs- und Wärmepumpen-Sortiment, März 2026.")
                zub = T.zubehoer_fuer(r, PK)
                if zub:
                    with st.expander(f"Empfohlenes Zubehör zur Baureihe ({len(zub)})"):
                        st.dataframe([{"Zubehör": z_["text"], "Bestell-Nr.": z_["artnr"], "UVP [€]": z_["uvp"]} for z_ in zub],
                                     hide_index=True, width="stretch")
                        hk_ = T.heizkreis_liste(E)
                        erkl(f"Heizkreise laut Eingabe: {sum(not x['gemischt'] for x in hk_)} ungemischt, "
                                   f"{sum(x['gemischt'] for x in hk_)} gemischt – Heizkreispaket BOPA HK HP je Heizkreis berücksichtigen.")

        if not r.get("mfh") and not g:
            st.caption("Heizlast eingeben – dann erscheinen hier die passenden Systempakete.")
    with t_rech:
        st.markdown("**So rechnet die Schnellauslegung**")
        st.markdown("\n".join(f"{i_ + 1}. **{a_}** – {b_}" for i_, (a_, b_) in enumerate(T.RECHENWEG)))
        st.markdown("**Grundlagen und Datenstand**")
        st.dataframe([{"Kennzahl": a, "Grundlage": b, "Daten · Stand": c} for a, b, c in T.quellen(r, DATEN, KAT, D.klima(), D.mfh())],
                     hide_index=True, width="stretch")
        st.markdown("**Herleitung Heizlast**")
        if True:
            st.table([{"Größe": a, "Formel": b, "Wert": c} for a, b, c in T.herleitung(E, r)])

    # PDF und Projektmappe erst beim Klick erzeugen (nicht bei jeder Eingabe) – Stand der Eingaben von jetzt
    e_pdf, r_pdf = copy.deepcopy(E), copy.deepcopy(r)

    def _pdf():
        return B.pdf_bytes(e_pdf, r_pdf, DATEN, KAT)

    def _mappe():
        return X.mappe_bytes(e_pdf, r_pdf, KAT, _pdf())

    c_p, c_m = st.columns(2)
    c_p.download_button("📄 Auslegung als PDF", _pdf, f"WP-Auslegung_{name}{'_intern' if E['preise_drucken'] else ''}.pdf",
                        "application/pdf", type="primary", width="stretch", on_click="ignore")
    c_m.download_button("🗂 Projektmappe (.zip)", _mappe, f"WP-Auslegung_{X.dateiname(E)}.zip",
                        "application/zip", width="stretch", on_click="ignore", help="Projektdatei, Kurzbericht, PDF der Auslegung und Bild der gewählten Hydraulik")
    st.caption(f"Entwickelt von Daniel Sommer · HC/SDE3-PSD · Leistungsdaten: {DATEN['quelle']} · Katalog: Gesamtkatalog März 2026 · "
               "Ergebnis ersetzt keine Fachplanung.")
