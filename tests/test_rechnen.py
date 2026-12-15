"""Rechenkern der WP-Schnellauslegung: Excel-Referenzwerte und Gleichheit Python ↔ HTML (node)."""
import copy
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from wp import daten as D
from wp import projekt as P
from wp import rechnen as R

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent


def e_mit(**aend):
    """Test-Grundfall: 10 kW Heizlast, 4 Personen (das Tool selbst startet leer)."""
    e = P.neu()
    e["heizlast"]["vorgabe_kw"], e["heizlast"]["flaeche_m2"], e["tww"]["personen"] = 10.0, 150.0, 4
    for pfad, wert in aend.items():
        ziel = e
        teile = pfad.split("__")
        for t in teile[:-1]:
            ziel = ziel[t]
        ziel[teile[-1]] = wert
    return e


def szenarien():
    return [
        {"name": "vorgabe_efh", "eingaben": e_mit(heizlast__vorgabe_kw=6.34, klima__nat=-11.5, tww__aktiv=False, vl=50,
                                                  kuehlung__last_kw=5, kuehlung__vl=18, kuehlung__t_aussen=28)},
        {"name": "excel_verbrauch", "eingaben": e_mit(heizlast__methode="verbrauch", heizlast__menge=8830, heizlast__heizwert=10.42,
                                                      tww__personen=5, tww__bezug="personen", tww__qwb=1.1, tww__td=4)},
        {"name": "flaeche_sperrzeit", "eingaben": e_mit(heizlast__methode="flaeche", heizlast__flaeche_m2=180, heizlast__spez_w_m2=70,
                                                        sperrzeit_h=4, tww__kw_person=0.25, vl=55)},
        {"name": "huelle_monovalent", "eingaben": e_mit(heizlast__methode="huelle", heizlast__huell_a_m2=420, heizlast__ht=0.45,
                                                        heizlast__volumen_m3=480, auslegung="monovalent", vl=35, klima__nat=-14)},
        {"name": "mfh_gross_5001", "eingaben": e_mit(heizlast__vorgabe_kw=95, tww__personen=40, vl=65, serien=["CS5001", "CS8800"],
                                                     kuehlung__last_kw=40, kuehlung__vl=7, kuehlung__t_aussen=32.5)},
        {"name": "hybrid", "eingaben": e_mit(heizlast__vorgabe_kw=30, auslegung="hybrid", vl=60,
                                             schall__abstand_m=3.5, schall__aufstellung="ecke", kosten__alt="oel", kosten__preis_alt=0.105,
                                             kosten__eta_alt=0.82, kosten__strom_wp=0.25, kosten__strom_hs=0.4)},
        {"name": "manuell_kaskade", "eingaben": e_mit(heizlast__vorgabe_kw=18, heizkreise=[{"typ": "hk"}, {"typ": "fbh"}, {"typ": "konvektor"}], auswahl__geraet="CS8800iAW 11 O-T", auswahl__anzahl=2,
                                                      sperrzeit_h=6, tww__bezug="flaeche", tww__qwb=0.0343, tww__flaeche_m2=200,
                                                      tww__methode="nachheizzeit", tww__td=3)},
        {"name": "vl_zu_hoch", "eingaben": e_mit(heizlast__vorgabe_kw=12, vl=70, auswahl__geraet="CS3800iAW 7 O-S")},
        {"name": "leer", "eingaben": e_mit(heizlast__vorgabe_kw=0, tww__aktiv=False)},
        {"name": "sole_monovalent", "eingaben": e_mit(heizlast__vorgabe_kw=11, waermequelle="sole", auslegung="monovalent", vl=45,
                                                      tww__system="friwa", tww__zapftemp=50, tww__liter_p=60)},
        {"name": "sole_gross", "eingaben": e_mit(heizlast__vorgabe_kw=40, waermequelle="sole", auslegung="monovalent", vl=35)},
        {"name": "liter_grossanlage", "eingaben": e_mit(heizlast__vorgabe_kw=60, tww__personen=30, tww__liter_p=40,
                                                        aufstellung__entfernung_m=25, vl=50)},
        {"name": "mfh_bivalent_oel", "eingaben": e_mit(heizlast__vorgabe_kw=45, auslegung="hybrid", vl=55, zweiter="oel",
                                                       mfh__art="mfh", mfh__system="bivalent", kosten__preis_kessel=0.10, kosten__eta_kessel=0.9)},
        {"name": "mfh_hybrid_pellet", "eingaben": e_mit(heizlast__vorgabe_kw=25, auslegung="hybrid", vl=55, zweiter="pellet",
                                                        mfh__art="mfh", mfh__system="hybrid")},
        {"name": "din18599_personen", "eingaben": e_mit(heizlast__vorgabe_kw=8, tww__bezug="personen", tww__qwb=1.1,
                                                        tww__methode="auto", aufstellung__entfernung_m=0)},
    ]


def sz(name):
    return next(s["eingaben"] for s in szenarien() if s["name"] == name)


def rechne(e):
    return R.rechne(e, D.geraete(), D.katalog())


def test_excel_heizlast_nach_verbrauch():
    """Excel-Blatt „DIN EN 12831 Heizlast nach Verbrauch“: 8830 m³ Gas, 5 Personen → 42,86 kW / 44,23 kW."""
    r = rechne(szenarien()[1]["eingaben"])
    h = r["heizlast"]
    assert h["eg_kwh"] == pytest.approx(92008.6)
    assert h["ew_kwh"] == pytest.approx(2007.5)
    assert h["ehg_kwh"] == pytest.approx(90001.1)
    assert round(r["qh"], 2) == 42.86
    assert round(h["oh_in_kw"], 2) == 44.23
    assert round(r["qges"], 2) == 44.23


def test_excel_huelle_und_sperrzeit():
    e = e_mit(heizlast__methode="huelle", heizlast__huell_a_m2=400, heizlast__ht=0.5, heizlast__volumen_m3=500,
              sperrzeit_h=2, tww__personen=4, tww__methode="personen", tww__kw_person=0.1, klima__nat=-12)
    r = rechne(e)
    assert r["heizlast"]["transmission_kw"] == pytest.approx(32 * 400 * 0.5 / 1000)
    assert r["heizlast"]["lueftung_kw"] == pytest.approx(1.8)   # AUFRUNDEN(1,728; 1)
    assert r["qsperr"] == pytest.approx((6.4 + 1.8 + 0.4) * 0.05)


def test_kurven_wie_excel():
    """Leistung bei A-7/W55 wie Excel-Blatt A-7_W55."""
    g = D.geraet("CS3800iAW 6 O-S")
    assert R.kurve_bei_vl(g["max"], 55)[0](-7) == pytest.approx(5.84, abs=0.01)
    assert R.kurve_bei_vl(D.geraet("CS5001 AW42")["max"], 55)[0](-7) == pytest.approx(41.48)
    assert R.kurve_bei_vl(D.geraet("CS8800iAW 15 O-T")["max"], 55)[0](-7) == pytest.approx(14.39, abs=0.01)


def test_empfehlung_efh_wie_hpa():
    """6,34 kW bei −11,5 °C, 50 °C: Heat Pump Advisor schlägt CS3800iAW 6 O-S vor."""
    r = rechne(szenarien()[0]["eingaben"])
    assert r["empfehlung"] == "CS3800iAW 6 O-S|1"
    g = r["gewaehlt"]
    assert g["ok"] and g["bivalenz_art"] == "punkt" and -10 < g["bivalenz"] < -7
    assert g["deckung"] >= 0.98


def test_kaskaden_wie_excel_navigation():
    """CS3800 und CS7400 sind nicht kaskadierbar; CS5800/6800, CS7000 als 2er-Kaskade, CS8800 mit HPC800i C bis 3
    (MFH-Musterlösungen), CS5001 bis 14."""
    km = {s["id"]: s["kaskade_max"] for s in D.geraete()["serien"]}
    assert km["CS3800"] == 1 and km["CS7400"] == 1
    assert km["CS5800"] == km["CS7000"] == 2 and km["CS8800"] == 3 and km["CS5001"] == 14
    r = rechne(e_mit(heizlast__vorgabe_kw=14, serien=["CS3800"]))
    assert all(c["n"] == 1 for c in r["kandidaten"])


def test_kurven_gegen_katalog():
    """Max. Heizleistung A-7/W35 der Kurven = Katalogwert (±6 %)."""
    for gid, k in D.katalog()["geraete"].items():
        g = D.geraet(gid)
        if g and k.get("a_7w35_max") and D.serie(g["serie"])["quelle"] == "luft":
            assert R.kurve_bei_vl(g["max"], 35)[0](-7) == pytest.approx(k["a_7w35_max"], rel=0.06), gid


def test_kennlinien_nur_im_datenbereich():
    r = rechne(e_mit(heizlast__vorgabe_kw=9, klima__nat=-16, serien=["CS5800"]))
    k, ts = r["kennlinien"], r["kennlinien"]["t"]
    assert k["max"][ts.index(-17.0)] is None and k["max"][ts.index(-15.0)] is not None


def test_tww_liter_und_friwa():
    e = e_mit(tww__liter_p=50, tww__personen=4, tww__system="friwa", tww__zapftemp=45)
    r = rechne(e)
    assert r["tww"]["qwb_person"] == pytest.approx(50 * 1.163 * 35 / 1000)
    assert r["tww"]["t_speicher"] == 55 and r["tww"]["vl_tww"] == 60
    assert r["qtw"] == pytest.approx(4 * 0.2)


def test_verbrauch_mit_tww_wie_excel_blatt():
    """Beim Jahresverbrauch ergibt QGES = Øh,in des Excel-Blatts (Zuschlag automatisch über Nachheizzeit)."""
    r = rechne(szenarien()[1]["eingaben"])
    assert r["tww"]["methode"] == "nachheizzeit"
    assert r["qges"] == pytest.approx(r["heizlast"]["oh_in_kw"])


def test_sole():
    r = rechne(sz("sole_gross"))
    assert r["gewaehlt"]["serie"] in ("CS7800LW", "SupraecoT") and r["gewaehlt"]["ok"]
    assert r["erdreich"]["sondenlaenge_m"] > 100
    assert all(D.serie(c["serie"])["quelle"] == "sole" for c in r["kandidaten"])


def test_leitung():
    l_ = rechne(sz("liter_grossanlage"))["leitung"]
    assert l_["v_ms"] <= 1.0 and l_["r_pa_m"] <= 200


def test_grossanlage_kaskade():
    r = rechne(szenarien()[4]["eingaben"])
    g = r["gewaehlt"]
    assert g["serie"] == "CS5001" and g["n"] >= 2 and g["ok"]
    assert all(not c["moeglich"] for c in r["kandidaten"] if c["serie"] == "CS8800") is False  # 8800 kann 65 °C


def test_vorlauf_ueber_datenbereich():
    r = rechne(szenarien()[7]["eingaben"])
    assert not r["gewaehlt"]["moeglich"]
    assert "Vorlauf" in r["gewaehlt"]["grund"]


def test_projektdatei_rundlauf():
    e = szenarien()[2]["eingaben"]
    assert P.loads(P.dumps(e)) == e


def test_plz():
    assert D.plz_suche("70563") == ("Stuttgart", -12.0)
    assert D.plz_suche("1067")[0] == "Dresden"


def test_html_daten_aktuell():
    """In index.html eingebettete Daten = daten/*.json (sonst: tools/excel_import.py --nur-einbetten)."""
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for name, datei in (("GERAETE_DATEN", "geraete.json"), ("KATALOG_DATEN", "katalog.json"), ("KLIMA_DATEN", "klima.json")):
        teil = html.split(f"const {name} = ", 1)[1].split(";\n", 1)[0]
        assert json.loads(teil) == json.loads((ROOT / "daten" / datei).read_text(encoding="utf-8")), name


def gleich(py, js, pfad=""):
    if isinstance(js, dict):
        assert isinstance(py, dict), pfad
        for k in set(py) | set(js):
            assert k in py and k in js, f"{pfad}.{k} fehlt ({'Python' if k not in py else 'HTML'})"
            gleich(py[k], js[k], f"{pfad}.{k}")
    elif isinstance(js, list):
        assert len(py) == len(js), pfad
        for i, (a, b) in enumerate(zip(py, js)):
            gleich(a, b, f"{pfad}[{i}]")
    elif isinstance(js, bool) or js is None or isinstance(py, bool) or py is None:
        assert py == js, f"{pfad}: {py!r} != {js!r}"
    elif isinstance(js, (int, float)):
        assert math.isclose(py, js, rel_tol=1e-9, abs_tol=1e-9), f"{pfad}: {py!r} != {js!r}"
    else:
        assert py == js, f"{pfad}: {py!r} != {js!r}"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_python_gleich_html(tmp_path):
    sz = szenarien()
    datei = tmp_path / "sz.json"
    datei.write_text(json.dumps(sz, ensure_ascii=False), encoding="utf-8")
    out = subprocess.run(["node", str(HIER / "rechne_html.js"), str(ROOT / "index.html"), str(datei)],
                         capture_output=True, text=True, check=True).stdout
    js = json.loads(out)
    for s, j in zip(sz, js):
        r = rechne(copy.deepcopy(s["eingaben"]))
        py = json.loads(json.dumps({**r, "_ablesen": [R.ablesen(r, t) for t in (None, -5, -10.5, 3, 40)]}))
        gleich(py, j, s["name"])


def test_pdf_alle_szenarien():
    from wp import bericht as B
    for s in szenarien():
        e = s["eingaben"]
        e["preise_drucken"] = True
        pdf = B.pdf_bytes(e, rechne(e), D.geraete(), D.katalog())
        assert pdf[:5] == b"%PDF-" and len(pdf) > 5000, s["name"]


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext nicht installiert")
def test_pdf_ohne_leerseiten(tmp_path):
    """Python-PDF: keine Seiten mit nur Kopf, Fuß und einzelnen abgerissenen Zeilen."""
    from wp import bericht as B
    for s in szenarien():
        e = s["eingaben"]
        e["preise_drucken"] = True
        datei = tmp_path / "a.pdf"
        datei.write_bytes(B.pdf_bytes(e, rechne(e), D.geraete(), D.katalog()))
        seiten = subprocess.run(["pdftotext", "-layout", str(datei), "-"], capture_output=True, text=True).stdout.split("\f")[:-1]
        haupt = [p for p in seiten if "Anhang: Elektroverdrahtung" not in p]   # Anhang: Pläne als Bild, kaum Text
        zeilen = [len([z for z in p.splitlines() if z.strip()]) for p in haupt]
        assert len(haupt) <= 7 and min(zeilen) >= 6, (s["name"], zeilen)


def test_heizkreise():
    from wp import texte as T
    e = e_mit(heizkreise=[{"typ": "hk"}, {"typ": "fbh"}])
    k = T.heizkreis_liste(e)
    assert [h["gemischt"] for h in k] == [False, True]
    alt = P.neu()
    del alt["heizkreise"]
    alt["verteilung"] = "beides"
    assert [h["typ"] for h in P.ergaenzen(alt)["heizkreise"]] == ["hk", "fbh"]


def test_bilder_vorhanden():
    k = D.katalog()
    for g in D.geraete()["geraete"]:
        assert (D.DATEN / "bilder" / f"{k['bilder'][g['id']]}.jpg").exists(), g["id"]


SCHEMA_FAELLE = [
    {}, {"heizkreise": [{"typ": "hk"}, {"typ": "fbh"}, {"typ": "konvektor"}]},
    {"heizkreise": [{"typ": "hk"}, {"typ": "fbh"}, {"typ": "fbh"}, {"typ": "konvektor"}]},
    {"heizlast": {"vorgabe_kw": 20}, "auswahl": {"geraet": "CS8800iAW 13 O-T", "anzahl": 2, "inneneinheit": ""}},
    {"heizlast": {"vorgabe_kw": 95}, "tww": {"personen": 40}},
    {"tww": {"system": "friwa"}}, {"tww": {"aktiv": False}},
    {"auswahl": {"geraet": "CS3800iAW 7 O-S", "anzahl": 1, "inneneinheit": "AWMi"}},
    {"auswahl": {"geraet": "CS5800/6800iAW 7 OR-S", "anzahl": 1, "inneneinheit": "CS6800iAW 12 MB"}},
    {"waermequelle": "sole", "auslegung": "monovalent"},
    {"waermequelle": "sole", "auslegung": "monovalent", "tww": {"system": "friwa"}, "heizkreise": [{"typ": "hk"}, {"typ": "fbh"}]},
    {"auslegung": "hybrid", "heizlast": {"vorgabe_kw": 22.0}},
    {"auslegung": "hybrid", "heizlast": {"vorgabe_kw": 22.0}, "tww": {"system": "friwa"}},
    {"mfh": {"art": "mfh", "we": 12, "ww": "hiu"}, "heizlast": {"vorgabe_kw": 44.0}, "tww": {"system": "friwa", "personen": 42}},
    {"mfh": {"art": "mfh", "we": 8, "ww": "hiu"}, "auslegung": "hybrid", "heizlast": {"vorgabe_kw": 29.0}, "tww": {"system": "friwa", "personen": 28}},
    {"mfh": {"art": "mfh", "we": 10, "ww": "dle"}, "heizlast": {"vorgabe_kw": 24.0}, "tww": {"aktiv": False}}
]


def _mische(ziel, quelle):
    for k, v in quelle.items():
        if isinstance(v, dict) and isinstance(ziel.get(k), dict):
            _mische(ziel[k], v)
        else:
            ziel[k] = copy.deepcopy(v)
    return ziel


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_schema_python_gleich_html(tmp_path):
    from wp import mfh as M
    from wp import schema as S
    from wp import texte as T
    faelle = []
    for aend in SCHEMA_FAELLE:
        e = _mische(_mische(P.neu(), {"heizlast": {"vorgabe_kw": 10.0}, "tww": {"personen": 4}}), aend)
        r = json.loads(json.dumps(M.rechne(e, D.geraete(), D.katalog(), D.mfh())))
        faelle.append({"r": r, "ie": T.inneneinheit(e, r, D.katalog()), "kreise": T.heizkreis_liste(e), "farben": S.FARBEN_DRUCK})
    datei = tmp_path / "f.json"
    datei.write_text(json.dumps(faelle, ensure_ascii=False), encoding="utf-8")
    js = json.loads(subprocess.run(["node", str(HIER / "schema_html.js"), str(ROOT / "index.html"), str(datei)],
                                   capture_output=True, text=True, check=True).stdout)
    assert all(j.startswith("<svg") for j in js), "jeder Fall muss ein Schema ergeben"
    for f_, j in zip(faelle, js):
        py = S.schema_svg(f_["r"], f_["ie"], f_["kreise"], S.FARBEN_DRUCK)
        assert py == j


def _playwright_da() -> bool:
    if shutil.which("node") is None:
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _playwright_da(), reason="node/playwright nicht installiert")
def test_schema_ohne_ueberschneidungen():
    """Alle Schema-Varianten: kein Text auf Rohrleitungen, kein Text über Text (tools/schema_pruefen.js)."""
    out = subprocess.run(["node", str(ROOT / "tools" / "schema_pruefen.js"), str(ROOT / "index.html")],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr


@pytest.mark.skipif(not _playwright_da(), reason="node/playwright nicht installiert")
def test_druckseiten_ohne_ueberlauf():
    """Druck (index.html und prototyp.html): auf keiner Seite läuft Inhalt in die Fußzeile (tools/druck_pruefen.js)."""
    for datei in ("index.html", "prototyp.html"):
        out = subprocess.run(["node", str(ROOT / "tools" / "druck_pruefen.js"), str(ROOT / datei)],
                             capture_output=True, text=True, timeout=180)
        assert out.returncode == 0, datei + ": " + out.stdout + out.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht installiert")
def test_pakete_python_gleich_html(tmp_path):
    """Systempakete: gleiche Auswahl und Reihenfolge in Python (texte.pakete_fuer) und HTML (paketeFuer)."""
    from wp import texte as T
    faelle = []
    for aend in ({}, {"heizlast": {"vorgabe_kw": 6.3}}, {"auswahl": {"geraet": "CS8800iAW 13 O-T", "anzahl": 1, "inneneinheit": "AWMBi D"}},
                 {"auswahl": {"geraet": "CS5800/6800iAW 7 OR-S", "anzahl": 1, "inneneinheit": "CS6800iAW 12 M"}},
                 {"waermequelle": "sole", "auslegung": "monovalent"}, {"heizlast": {"vorgabe_kw": 95}}):
        e = _mische(_mische(P.neu(), {"heizlast": {"vorgabe_kw": 10.0}, "tww": {"personen": 4}}), aend)
        r = json.loads(json.dumps(rechne(e)))
        ie = T.inneneinheit(e, r, D.katalog())
        faelle.append({"r": r, "ie": ie, "py": [p["paket"] + str(p["passt"]) for p in T.pakete_fuer(r, ie, D.pakete())]})
    datei = tmp_path / "p.json"
    datei.write_text(json.dumps(faelle, ensure_ascii=False), encoding="utf-8")
    skript = tmp_path / "p.js"
    skript.write_text("""
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const block = id => html.match(new RegExp('<script id="' + id + '">([\\\\s\\\\S]*?)</script>'))[1];
const ctx = {}; vm.createContext(ctx);
vm.runInContext(block('daten') + ';this.PAKETE_DATEN=PAKETE_DATEN;', ctx);
const src = html.match(/\\/\\/ Systempakete zur gewählten Wärmepumpe[\\s\\S]*?\\n}\\n/)[0];
vm.runInContext(src + ';this.paketeFuer=paketeFuer;', ctx);
const f = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
process.stdout.write(JSON.stringify(f.map(x => ctx.paketeFuer(x.r, x.ie).map(p => p.paket + (p.passt ? 'True' : 'False')))));
""", encoding="utf-8")
    js = json.loads(subprocess.run(["node", str(skript), str(ROOT / "index.html"), str(datei)], capture_output=True, text=True, check=True).stdout)
    for f_, j in zip(faelle, js):
        assert f_["py"] == j
    assert any(faelle[1]["py"]) and not faelle[5]["py"]          # EFH mit Paketen, Kaskade ohne


def test_prototyp_aktuell_und_ohne_preise():
    """prototyp.html = tools/prototyp.py aus index.html, enthält keine Preise."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("prototyp", ROOT / "tools" / "prototyp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    soll = mod.baue()
    assert (ROOT / "prototyp.html").read_text(encoding="utf-8") == soll, "python tools/prototyp.py ausführen"
    for feld in ("uvp", "ep", "summe"):   # keine Preise im Prototyp (auch nicht im MFH-Bestellvorschlag)
        assert not __import__("re").search(rf'"{feld}":\s*\d', soll), feld
    assert '"uvp":null' in soll


def test_schall_und_kosten():
    """TA Lärm A.2.4.3: Lp = LWA + 10·lg n + DΩ − 20·lg s − 11; Kosten WP + Heizstab gegen bisheriges System."""
    from wp import hydraulik as HY
    from wp import mfh as M
    L = next(x for x in D.hydraulik()["loesungen"] if x["id"] == "2.1.3.6")      # 2 × CS8800 AW15 (LWA 50 dB)
    e = HY.uebernehmen(P.neu(), L)
    e["schall"] = {"abstand_m": 5.0, "aufstellung": "wand"}
    r = M.rechne(e, D.geraete(), D.katalog(), D.mfh())
    s = r["schall"]
    assert s["lw_db"] == 50 and abs(s["lp_db"] - (50 + 10 * math.log10(2) + 6 - 20 * math.log10(5) - 11)) < 1e-9
    assert [g["nacht_ok"] for g in s["gebiete"]][3] == (s["lp_db"] <= 40)
    k, en = r["kosten"], r["energie"]
    assert abs(k["neu_eur"] - (en["strom_wp_kwh"] * 0.28 + en["strom_heizstab_kwh"] * 0.35)) < 1e-6
    assert abs(k["alt_eur"] - en["waerme_kwh"] / 0.90 * 0.12) < 1e-6 and abs(k["ersparnis_eur"] - (k["alt_eur"] - k["neu_eur"])) < 1e-9


def test_zweiter_waermeerzeuger():
    """Hybrid / bivalent: Restwärme liefert der Kessel (nicht der Heizstab) – Kosten mit Brennstoffpreis und Nutzungsgrad."""
    r = rechne(sz("mfh_bivalent_oel"))
    en, k = r["energie"], r["kosten"]
    assert r["zweiter"] == "oel" and en["strom_heizstab_kwh"] == 0
    assert abs(en["kessel_kwh"] - en["waerme_kwh"] * (1 - r["gewaehlt"]["deckung"])) < 1e-6
    assert abs(k["kessel_eur"] - en["kessel_kwh"] / 0.9 * 0.10) < 1e-6 and abs(k["neu_eur"] - k["wp_eur"] - k["kessel_eur"]) < 1e-9
    r2 = rechne(e_mit(heizlast__vorgabe_kw=45, auslegung="hybrid", mfh__art="mfh", mfh__system="mono"))   # Kriterium allein: kein Kessel
    assert r2["zweiter"] is None and r2["energie"]["kessel_kwh"] == 0


def test_kuehlung():
    """Kühlbetrieb: Kennlinie CS5001 (interpoliert, Kaskade × n), A35-Wert CS5800/6800, keine Daten CS8800."""
    def k(geraet, n=1, **kw):
        e = e_mit(heizlast__vorgabe_kw=20, auswahl__geraet=geraet, auswahl__anzahl=n, **{f"kuehlung__{a}": b for a, b in kw.items()})
        return rechne(e)["kuehlung"]
    a = k("CS5001 AW22", vl=18, t_aussen=35)
    assert a["kurve"] and abs(a["q_kw"] - 17.55) < 1e-9 and abs(a["eer"] - 3.69) < 1e-9 and abs(a["q_min_kw"] - 11.19) < 1e-9
    b = k("CS5001 AW22", 2, vl=7, t_aussen=32.5, last_kw=30)
    assert abs(b["q_geraet_kw"] - (13.31 + 12.94) / 2) < 1e-9 and abs(b["q_kw"] - 2 * b["q_geraet_kw"]) < 1e-9 and b["ok"] is False
    c = k("CS5800/6800iAW 12 OR-T", vl=7, t_aussen=28, last_kw=6)
    assert not c["kurve"] and c["t"] == 35.0 and c["q_kw"] == 7.59 and c["eer"] == 2.30 and c["ok"] is True and c["nom_kw"] is None
    assert k("CS5800/6800iAW 12 OR-T", vl=18)["nom_kw"] == 6.16
    assert k("CS8800iAW 13 O-T") is None


def test_monovalent_ohne_bivalenzpunkt():
    """Kein Bivalenzpunkt nur dann, wenn die Wärmepumpe bei θe voll deckt (Diagramm: „monovalent“)."""
    assert not R.monovalent(None)
    assert R.monovalent({"moeglich": True, "bivalenz_art": "unter", "abdeckung": 1.02})
    assert not R.monovalent({"moeglich": True, "bivalenz_art": "unter", "abdeckung": 0.9})
    assert not R.monovalent({"moeglich": True, "bivalenz_art": "punkt", "abdeckung": 1.2})
