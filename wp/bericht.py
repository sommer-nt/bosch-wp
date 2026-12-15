"""PDF-Ausdruck der Schnellauslegung (A4 hoch) – gleicher Aufbau wie „Drucken / PDF“ in index.html.

Seite 1: Projekt, gewählte Wärmepumpe, Kennzahlen, Auf einen Blick (Klartext), Herleitung der Heizlast
Seite 2: Heizleistung über der Außentemperatur, passende Wärmepumpen je Baureihe
Seite 3: Anlagenschema (Prinzip), Jahresbilanz, Haftungsausschluss
"""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path

from fpdf import FPDF

from . import daten as D
from . import hydraulik as HY
from . import mfh as M
from . import rechnen as R
from . import schema as S
from . import texte as T

ZWEITER = {"gas": "Gaskessel", "oel": "Ölkessel", "pellet": "Pelletkessel"}

BILDER = Path(__file__).resolve().parent.parent / "daten" / "bilder"
ENTWICKLER = "Entwickelt von Daniel Sommer · HC/SDE3-PSD"
ROT = (226, 0, 21)
VIOLETT = (122, 62, 157)
BLAU = (0, 86, 145)
INK = (20, 30, 41)
GRAU = (74, 88, 102)
HELL = (120, 136, 154)
LINIE = (201, 211, 220)
GRID = (227, 233, 239)
VL_F, RL_F, WW_F, KW_F = (226, 0, 21), (0, 86, 145), (233, 131, 0), (46, 154, 62)
BAND = [(169, 40, 46), (226, 0, 21), (185, 2, 118), (80, 35, 127), (28, 62, 133), (0, 142, 207), (0, 168, 176),
        (0, 136, 74), (120, 190, 32)]
SCHRIFTEN = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
]
ERSATZ = {"θ": "t", "−": "-", "≤": "<=", "≈": "~", "·": "x", "★": "*", "Ø": "O", "²": "2", "³": "3", "–": "-", "„": '"',
          "“": '"', "×": "x", "§": "Par.", "°": " Grad"}


class Ausdruck(FPDF):
    def __init__(self, projekt: str, datum: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.projekt, self.datum = projekt, datum
        self.unicode = False
        for normal, fett in SCHRIFTEN:
            if Path(normal).exists() and Path(fett).exists():
                self.add_font("Text", "", normal)
                self.add_font("Text", "B", fett)
                self.unicode = True
                break
        self.schrift = "Text" if self.unicode else "Helvetica"
        self.set_margins(13, 12, 13)
        self.set_auto_page_break(True, margin=16)
        self.alias_nb_pages()
        self.erste = True

    def t(self, s) -> str:
        s = str(s)
        if self.unicode:
            return s.replace("★", "*")
        for a, b in ERSATZ.items():
            s = s.replace(a, b)
        return s.encode("latin-1", "replace").decode("latin-1")

    def schrift_(self, groesse: float, fett: bool = False, farbe=INK):
        self.set_font(self.schrift, "B" if fett else "", groesse)
        self.set_text_color(*farbe)

    def header(self):
        if self.page_no() == 1:
            return
        self.schrift_(12, True, ROT)
        self.set_xy(13, 11)
        self.cell(40, 6, "BOSCH")
        self.schrift_(7.5, True)
        self.set_xy(110, 10.5)
        self.cell(87, 4, self.t("Wärmepumpen-Schnellauslegung"), align="R")
        self.schrift_(7, False, GRAU)
        self.set_xy(110, 14.5)
        self.cell(87, 4, self.t("Projekt " + self.projekt), align="R")
        self.set_draw_color(*LINIE)
        self.set_line_width(0.2)
        self.line(13, 20, 197, 20)
        self.set_y(25)

    def footer(self):
        self.set_draw_color(*LINIE)
        self.set_line_width(0.2)
        self.line(13, 283, 197, 283)
        self.schrift_(6.8, False, GRAU)
        self.set_xy(13, 284)
        self.cell(70, 4, self.t("© Bosch Thermotechnik GmbH · WP-Schnellauslegung"))
        self.cell(60, 4, self.t(ENTWICKLER), align="C")
        self.cell(24, 4, self.datum, align="C")
        self.cell(30, 4, f"{self.page_no()} / {{nb}}", align="R")

    def band(self, y: float, h: float = 7):
        b = (self.w - 0) / len(BAND)
        for i, c in enumerate(BAND):
            self.set_fill_color(*c)
            self.rect(i * b, y, b + 0.3, h, style="F")

    def titel(self, s: str):
        self.schrift_(17, False)
        self.cell(0, 9, self.t(s), new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def platz(self, mm: float) -> None:
        """Neue Seite, wenn ein Block von mm Höhe nicht mehr ganz auf die Seite passt (Blöcke nie zerreißen)."""
        if self.get_y() + mm > self.page_break_trigger:
            self.add_page()

    def h2(self, s: str):
        self.ln(2)
        self.schrift_(10.5, True)
        self.cell(0, 6, self.t(s), new_x="LMARGIN", new_y="NEXT")

    def box(self, x: float, y: float, w: float, kopf: str, zeilen: list[tuple[str, str]]) -> float:
        self.set_fill_color(215, 221, 227)
        self.set_draw_color(154, 167, 179)
        self.set_line_width(0.25)
        self.rect(x, y, w, 6, style="DF")
        self.schrift_(8.5, True)
        self.set_xy(x + 2.5, y + 1)
        self.cell(w - 5, 4, self.t(kopf))
        yy = y + 8
        for a, b in zeilen:
            self.schrift_(8, False, GRAU)
            self.set_xy(x + 2.5, yy)
            self.cell(w * 0.44, 4.6, self.t(a))
            self.schrift_(8, b.startswith("**"))
            zeilen_ = self.multi_cell(w * 0.56 - 4, 4.2, self.t(b.strip("*")), dry_run=True, output="LINES")
            for z_ in zeilen_:
                self.set_xy(x + 2.5 + w * 0.44, yy)
                self.cell(w * 0.56 - 4, 4.6, z_)
                yy += 4.0
            yy += 0.8
        self.rect(x, y, w, yy - y + 1.5)
        return yy + 1.5

    def tabelle(self, kopf, zeilen, breiten, rechts=(), fett=lambda z: False, bilder=None):
        self.set_draw_color(*LINIE)
        self.set_line_width(0.15)
        x0 = self.l_margin
        self.set_fill_color(233, 238, 242)
        self.schrift_(7, True, GRAU)
        x = x0
        y = self.get_y()
        for k, b in zip(kopf, breiten):
            self.set_xy(x, y)
            self.cell(b, 6, self.t(k), fill=True, align="R" if kopf.index(k) in rechts else "L")
            x += b
        self.set_y(y + 6)
        for z in zeilen:
            y = self.get_y()
            if y > 270:
                self.add_page()
                y = self.get_y()
            x = x0
            bild = bilder[zeilen.index(z)] if bilder else None
            if bild:
                self.image(str(bild), x=x0 + 0.5, y=y + 0.4, h=4.6)
            for i, (v, b) in enumerate(zip(z, breiten)):
                self.schrift_(7.6, fett(z))
                einzug = 8 if (i == 0 and bilder) else 0
                self.set_xy(x + einzug, y)
                self.cell(b - einzug, 5.4, self.t(v), align="R" if i in rechts else "L")
                x += b
            self.line(x0, y + 5.4, x0 + sum(breiten), y + 5.4)
            self.set_y(y + 5.4)


# ------------------------------------------------------------------------------------------------ Diagramm
def diagramm(pdf: Ausdruck, r: dict, daten: dict, x: float, y: float, w: float, h: float, t_marke: float | None = None):
    k, g = r["kennlinien"], r["gewaehlt"]
    if not k:
        return
    andere = []
    for d in daten["geraete"]:
        if d["serie"] == g["serie"] and d["id"] != g["geraet"]:
            kk = R.kurve_bei_vl(d["max"], r["vl"])
            if kk:
                andere.append((d["kurz"], R.werte_im_bereich(kk, k["t"], g["n"])))
    werte = [v for v in k["last"] + k["max"] + (k["min"] or []) + [q for _, a in andere for q in a] if v is not None]
    import math
    qmax = math.ceil(max(werte) * 1.08 / 2) * 2 or 2
    step = 20 if qmax > 60 else 10 if qmax > 30 else 5 if qmax > 12 else 2
    L, Rr, B = 12, 28, 10
    t0, t1 = k["t"][0], k["t"][-1]
    X = lambda t: x + L + (t - t0) / (t1 - t0) * (w - L - Rr)  # noqa: E731
    # Beschriftungen der senkrechten Marken in einem Band über dem Diagramm (wie index.html) – nie über Kurven
    ab = R.ablesen(r, t_marke)
    marken = [(r["nat"], "θe " + T.ft(r["nat"]) + " °C · Auslegungsgrenze", GRAU, False)]
    if R.monovalent(g):
        marken.append((r["nat"], "kein Bivalenzpunkt – WP deckt bis θe allein (monovalent)", (30, 132, 73), True))
    if g["bivalenz_art"] == "punkt":
        marken.append((g["bivalenz"], "Bivalenzpunkt " + T.ft(g["bivalenz"]) + " °C", (179, 92, 0), True))
    if g.get("taktgrenze") is not None and r["nat"] < g["taktgrenze"] <= t1:
        marken.append((g["taktgrenze"], "Taktgrenze ≈ " + T.ft(g["taktgrenze"]) + " °C", BLAU, False))
    if ab and abs(ab["t"] - r["nat"]) > 1e-9:
        marken.append((ab["t"], "Ablesen " + T.ft(ab["t"]) + " °C", VIOLETT, True))
    reihen, platz = [], []
    for mt, txt, farbe, fett in sorted(marken):
        pdf.schrift_(6.5, fett, farbe)
        bw = pdf.get_string_width(pdf.t(txt)) + 2
        xm = min(max(X(min(max(mt, t0), t1)), X(t0) + bw / 2), X(t1) - bw / 2)
        ri = next((i for i, re_ in enumerate(reihen) if all(xm + bw / 2 < u or xm - bw / 2 > v for u, v in re_)), None)
        if ri is None:
            reihen.append([])
            ri = len(reihen) - 1
        reihen[ri].append((xm - bw / 2, xm + bw / 2))
        platz.append((xm, bw, ri, txt, farbe, fett))
    band = 3.6 * len(reihen) + 1
    Y = lambda q: y + h - B - q / qmax * (h - B - 3 - band)  # noqa: E731
    pdf.set_line_width(0.15)
    pdf.set_draw_color(*GRID)
    pdf.schrift_(6.5, False, GRAU)
    q = 0
    while q <= qmax:
        pdf.line(X(t0), Y(q), X(t1), Y(q))
        pdf.set_xy(x, Y(q) - 2)
        pdf.cell(L - 2, 4, str(q), align="R")
        q += step
    ts = 4 if t1 - t0 > 30 else 2
    t = math.ceil(t0 / ts) * ts
    while t <= t1:
        pdf.line(X(t), Y(0), X(t), Y(qmax))
        pdf.set_xy(X(t) - 5, Y(0) + 1)
        pdf.cell(10, 4, pdf.t(str(t).replace("-", "−")), align="C")
        t += ts
    pdf.set_xy(X(t0), Y(0) + 5)
    pdf.cell(X(t1) - X(t0), 4, pdf.t("Außentemperatur in °C"), align="C")
    with pdf.rotation(90, x + 2, y + (h - B) / 2):
        pdf.set_xy(x + 2 - 20, y + (h - B) / 2 - 2)
        pdf.cell(40, 4, pdf.t("Heizleistung in kW"), align="C")
    # Bivalenzbereich (orange) wie im Excel-Diagramm
    if g["bivalenz_art"] == "punkt" and g["bivalenz"] > t0:
        pdf.set_fill_color(252, 228, 205)
        pdf.rect(X(g["bivalenz"] - 0.8), Y(qmax), X(g["bivalenz"] + 0.8) - X(g["bivalenz"] - 0.8), Y(0) - Y(qmax), style="F")
    # θe
    pdf.set_draw_color(*HELL)
    pdf.set_dash_pattern(0.6, 0.9)
    pdf.line(X(r["nat"]), Y(0), X(r["nat"]), Y(qmax))
    pdf.set_dash_pattern()

    def linie(qs, farbe, breite, strich=None):
        pdf.set_draw_color(*farbe)
        pdf.set_line_width(breite)
        if strich:
            pdf.set_dash_pattern(*strich)
        stueck: list = []
        for t, v in list(zip(k["t"], qs)) + [(None, None)]:   # Lücken (außerhalb der Herstellerdaten) nicht zeichnen
            if v is None:
                if len(stueck) > 1:
                    pdf.polyline(stueck)
                stueck = []
            else:
                stueck.append((X(t), Y(v)))
        pdf.set_dash_pattern()

    def letzter(qs):
        return next((v for v in reversed(qs) if v is not None), 0.0)

    enden = []
    for kurz, qs in andere:
        linie(qs, (150, 160, 172), 0.3, (0.6, 0.9))
        enden.append((letzter(qs), kurz, HELL, False))
    if k["min"]:
        linie(k["min"], BLAU, 0.4, (1.6, 1.0))
        enden.append((letzter(k["min"]), "Min.-Leistung", BLAU, False))
    linie(k["last"], INK, 0.6)
    enden.append((k["last"][-1], "Gebäudekennlinie", INK, True))
    linie(k["max"], BLAU, 0.9)
    enden.append((letzter(k["max"]), (f"{g['n']}× " if g["n"] > 1 else "") + g["kurz"], BLAU, True))
    yl = -1e9
    for qv, txt, farbe, fett in sorted(enden, key=lambda e: -e[0]):
        yy = max(Y(qv) - 1.6, yl + 3.4)
        yl = yy
        pdf.schrift_(6.5, fett, farbe)
        pdf.set_xy(X(t1) + 1.5, yy)
        pdf.cell(Rr - 2, 3.2, pdf.t(txt))
    pdf.set_line_width(0.3)
    if g["bivalenz_art"] == "punkt":
        qb = R.last(g["bivalenz"], r["qh"] + r["qsperr"], r["qtw"], r["nat"], r["heizgrenze"])
        pdf.set_fill_color(242, 140, 40)
        pdf.set_draw_color(255, 255, 255)
        pdf.ellipse(X(g["bivalenz"]) - 1.3, Y(qb) - 1.3, 2.6, 2.6, style="DF")
    if g.get("taktgrenze") is not None and r["nat"] < g["taktgrenze"] <= t1:
        qt = R.last(g["taktgrenze"], r["qh"] + r["qsperr"], r["qtw"], r["nat"], r["heizgrenze"])
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*BLAU)
        pdf.ellipse(X(g["taktgrenze"]) - 1, Y(qt) - 1, 2, 2, style="DF")
    # Ablese-Linie (violett, Standard θe – wie im HTML verschiebbar, hier die gewählte Stellung); Werte unter dem Diagramm
    if ab:
        pdf.set_draw_color(*VIOLETT)
        pdf.set_line_width(0.5)
        pdf.line(X(ab["t"]), Y(0), X(ab["t"]), Y(qmax))
        for q_, farbe in ((ab["bedarf"], (20, 30, 41)), (ab["wp_max"], BLAU)):
            if q_ is not None:
                pdf.set_fill_color(*farbe)
                pdf.ellipse(X(ab["t"]) - 1.1, Y(q_) - 1.1, 2.2, 2.2, style="F")
        pdf.set_line_width(0.2)
        satz = (f"Ablese-Linie bei {T.ft(ab['t'])} °C{' (θe)' if abs(ab['t'] - r['nat']) < 1e-9 else ''}: Bedarf {T.f(ab['bedarf'], 1)} kW"
                f" · Wärmepumpe max. {T.f(ab['wp_max'], 1) + ' kW' if ab['wp_max'] is not None else '–'} · "
                + (f"Heizstab {T.f(ab['heizstab'], 1)} kW" if ab["heizstab"] else
                   ("Wärmepumpe deckt allein" if ab["wp_max"] is not None else "außerhalb der Herstellerdaten")))
        pdf.schrift_(6.5, False, GRAU)
        pdf.set_xy(x + L, y + h + 0.5)
        pdf.cell(w - L - Rr, 3.5, pdf.t(satz))
    # Beschriftungsband
    for xm, bw, ri, txt, farbe, fett in platz:
        pdf.schrift_(6.5, fett, farbe)
        pdf.set_xy(xm - bw / 2, y + 0.3 + ri * 3.6)
        pdf.cell(bw, 3.4, pdf.t(txt), align="C")

def heizkurve(pdf: Ausdruck, r: dict, x: float, y: float, w: float, h: float):
    """Heizkurve (DIN EN 442) wie heizkurveSvg() in index.html."""
    import math
    hk, g = r.get("heizkurve"), r.get("gewaehlt")
    if not hk:
        return
    L, Rr, B = 12, 28, 10
    t0, t1 = math.floor(hk["t"][0]) - 1, math.ceil(hk["t"][-1]) + 1
    vmax = g.get("vl_max_geraet") if g else None
    ymin, ymax = 20, math.ceil(max(hk["vl"] + [vmax or 0]) / 10) * 10 + 5
    X = lambda t: x + L + (t - t0) / (t1 - t0) * (w - L - Rr)  # noqa: E731
    Y = lambda v: y + h - B - (v - ymin) / (ymax - ymin) * (h - B - 3)  # noqa: E731
    pdf.set_line_width(0.15)
    pdf.set_draw_color(*GRID)
    pdf.schrift_(6.5, False, GRAU)
    v = ymin
    while v <= ymax:
        pdf.line(X(t0), Y(v), X(t1), Y(v))
        pdf.set_xy(x, Y(v) - 2)
        pdf.cell(L - 2, 4, str(v), align="R")
        v += 10
    ts = 4 if t1 - t0 > 30 else 2
    t = math.ceil(t0 / ts) * ts
    while t <= t1:
        pdf.line(X(t), Y(ymin), X(t), Y(ymax))
        pdf.set_xy(X(t) - 5, Y(ymin) + 1)
        pdf.cell(10, 4, pdf.t(str(t).replace("-", "−")), align="C")
        t += ts
    pdf.set_xy(X(t0), Y(ymin) + 5)
    pdf.cell(X(t1) - X(t0), 4, pdf.t("Außentemperatur in °C"), align="C")
    with pdf.rotation(90, x + 2, y + (h - B) / 2):
        pdf.set_xy(x + 2 - 20, y + (h - B) / 2 - 2)
        pdf.cell(40, 4, pdf.t("Temperatur in °C"), align="C")
    enden = []
    if vmax:
        pdf.set_draw_color(*HELL)
        pdf.set_dash_pattern(1.6, 1.0)
        pdf.line(X(t0), Y(vmax), X(t1), Y(vmax))
        pdf.set_dash_pattern()
        enden.append((vmax, f"max. Vorlauf WP {T.f(vmax, 0)} °C", HELL, False))
    pdf.set_draw_color(*BLAU)
    pdf.set_line_width(0.4)
    pdf.set_dash_pattern(1.6, 1.0)
    pdf.polyline([(X(t_), Y(v_)) for t_, v_ in zip(hk["t"], hk["rl"])])
    pdf.set_dash_pattern()
    enden.append((hk["rl"][0], "Rücklauf", BLAU, False))
    pdf.set_draw_color(*ROT)
    pdf.set_line_width(0.7)
    pdf.polyline([(X(t_), Y(v_)) for t_, v_ in zip(hk["t"], hk["vl"])])
    enden.append((hk["vl"][0], "Vorlauf", ROT, True))
    for t_, v_ in hk["punkte"].items():
        pdf.set_fill_color(*ROT)
        pdf.set_draw_color(255, 255, 255)
        pdf.set_line_width(0.3)
        pdf.ellipse(X(float(t_)) - 1.1, Y(v_) - 1.1, 2.2, 2.2, style="DF")
        pdf.schrift_(6.5)
        pdf.set_xy(X(float(t_)) + 1.5, Y(v_) - 5)
        pdf.cell(26, 3.5, pdf.t(f"A{t_}: {T.f(v_, 1)} °C"))
    yl = -1e9
    for qv, txt, farbe, fett in sorted(enden, key=lambda e: -e[0]):
        yy = max(Y(qv) - 1.6, yl + 3.4)
        yl = yy
        pdf.schrift_(6.5, fett, farbe)
        pdf.set_xy(X(t1) + 1.5, yy)
        pdf.cell(Rr - 2, 3.2, pdf.t(txt))
    pdf.set_line_width(0.3)


# ------------------------------------------------------------------------------------------------ Schema
def schema(pdf: Ausdruck, e: dict, r: dict, ie: dict | None, x: float, y: float, w: float) -> float:
    """Anlagenschema: dieselbe SVG-Zeichnung wie index.html (wp/schema.py), als Vektorgrafik eingebettet."""
    svg = S.schema_svg(r, ie, T.heizkreis_liste(e), S.FARBEN_DRUCK)
    # Text in SVG-Grafiken setzt fpdf2 mit der Standardschrift (Latin-1): Sonderzeichen ersetzen
    svg = svg.replace("≥", "&gt;=").replace("−", "-").replace("–", "-")
    if not svg:
        return y
    h = w * 470 / 900
    pdf.image(io.BytesIO(svg.encode("utf-8")), x=x, y=y, w=w, h=h)
    return y + h + 2


# ------------------------------------------------------------------------------------------------ Bericht
def mfh_seite(pdf: Ausdruck, e: dict, r: dict, v: dict, preise: bool) -> None:
    """MFH-Musterlösung wie mfhHtml(r, preise, druck) in index.html."""
    MD = D.mfh()
    a_ = MD["annahmen"][v["tabelle"]]
    pdf.add_page()
    pdf.titel("MFH-Musterlösung")
    pdf.schrift_(7.6, False, GRAU)
    pdf.multi_cell(184, 3.8, pdf.t(f"{'Neubau' if v['tabelle'] == 'neubau' else 'Bestand'} · {MD['systeme'][v['system']]} · "
                                   f"{M.WW_TEXT[v['ww']]} · {v['we']} WE · Heizlast QH {T.f(v['qh'], 1)} kW · Musterannahmen: "
                                   f"{a_['flaeche_we']} m² und {T.f(a_['personen_we'], 1)} Personen je WE, {a_['spez_w_m2']} W/m²"),
                   new_x="LMARGIN", new_y="NEXT")
    if not v["zellen"]:
        pdf.multi_cell(184, 3.8, pdf.t("Die Musterlösungen sind mit Luft/Wasser-Wärmepumpen geplant – für Sole/Wasser gibt es keine. Die Wärmepumpe wird frei aus den Sole-Geräten ausgelegt." if v.get("waermequelle") == "sole"
                                       else "Für diese Kombination gibt es noch keine Musterlösung."), new_x="LMARGIN", new_y="NEXT")
        return
    if v["ausserhalb"]:
        pdf.multi_cell(184, 3.8, pdf.t("Heizlast bzw. Wohneinheiten liegen über den Musterlösungen – größte Musterlösung angezeigt, "
                                       "Anlage individuell planen."), new_x="LMARGIN", new_y="NEXT")
    for a in v["auswahl"]:
        z = a["zelle"]
        pdf.h2(f"{D.mfh()['systeme'][z['system']]} · {z['we']} WE / {z['kw']} kW" + (f" · {z['komponenten'][0]}" if z["system"] != "mono" else ""))
        pdf.schrift_(8.4, False)
        pdf.multi_cell(184, 4.2, pdf.t(f"Musterlösung {z.get('loesung') or '–'} · Bestellvorschlag-Nr. {D.bv_nr(z.get('loesung')) or '–'}"),
                       new_x="LMARGIN", new_y="NEXT")
        pdf.schrift_(8.4, True)
        pdf.multi_cell(184, 4.2, pdf.t(" · ".join(z["komponenten"]) + (f"   (Summe netto {T.euro(z['summe'])})" if preise else "")),
                       new_x="LMARGIN", new_y="NEXT")
        pdf.schrift_(7, False, GRAU)
        pdf.multi_cell(184, 3.5, pdf.t(f"Muster-Heizlast {z['we']} WE · {a_['flaeche_we']} m² · {a_['spez_w_m2']} W/m² = "
                                       f"{T.f(a['muster_qh'], 1)} kW · Prüfung mit Ihren Eingaben: {M.pruef_text(a, r)}"),
                       new_x="LMARGIN", new_y="NEXT")
    pdf.add_page()


def pdf_bytes(e: dict, r: dict, daten: dict, katalog: dict) -> bytes:
    p = e["projekt"]
    datum = ".".join(reversed((p.get("datum") or date.today().isoformat()).split("-")))
    pdf = Ausdruck(p.get("name") or "ohne Namen", datum)
    g = r.get("gewaehlt")
    ie = T.inneneinheit(e, r, katalog)
    kat = katalog["geraete"].get(g["geraet"], {}) if g else {}
    preise = bool(e.get("preise_drucken"))

    # ---- Seite 1
    pdf.add_page()
    pdf.schrift_(19, True)
    pdf.set_xy(13, 14)
    pdf.cell(130, 10, pdf.t("Wärmepumpen-Schnellauslegung"))
    pdf.schrift_(19, True, ROT)
    pdf.cell(54, 10, "BOSCH", align="R")
    pdf.band(29, 8)
    pdf.set_xy(13, 40)
    pdf.schrift_(11, True)
    pdf.cell(130, 6, pdf.t("Projekt: " + (p.get("name") or "ohne Namen")))
    pdf.schrift_(9)
    pdf.cell(54, 6, "Datum: " + datum, align="R")
    links = [("Projekt", p.get("name") or "ohne Namen")]
    if p.get("kunde"):
        links.append(("Kunde", p["kunde"]))
    links += [("PLZ / Ort", " ".join(x for x in (p.get("plz"), p.get("ort")) if x) or "–"),
              ("Norm-Außentemperatur", T.ft(r["nat"]) + " °C"),
              ("Heizgrenze / Innentemp.", T.ft(r["heizgrenze"]) + " / " + T.ft(r["innen"]) + " °C"),
              ("Gebäude", ("Neubau" if e["gebaeude"]["typ"] == "neubau" else "Sanierung / Bestand") + " · " + e["heizlast"]["gebaeudeart"]),
              ("Heizkreise", T.heizkreis_text(e) + " · max. " + T.f(r["vl"], 0) + " °C"),
              ("Warmwasser", (f"{T.f(e['tww']['personen'], 0)} P · " + ("Frischwasserstation" if r["tww"]["system"] == "friwa" else "Speichersystem")
                              + f" · {T.f(r['tww']['t_zapf'], 0)} °C") if r["tww"]["aktiv"] else "nicht über WP"),
              ("Wärmequelle", "Sole/Wasser (Innenaufstellung)" if r["waermequelle"] == "sole" else
               "Luft/Wasser (Außenaufstellung" + (f", {T.f(r['leitung']['laenge_m'], 0)} m" if r.get("leitung") else "") + ")"),
              ("Betriebsweise", T.BETRIEBSWEISE[r["kriterium"]])]
    if p.get("bearbeiter"):
        links.append(("Bearbeiter", p["bearbeiter"]))
    if g:
        rechts = [("Außeneinheit", "**" + (f"{g['n']} × " if g["n"] > 1 else "") + g["geraet"]),
                  ("Bestell-Nr.", kat.get("artnr") or "–"), ("Inneneinheit", ie["typ"] if ie else "–")]
        if ie and ie.get("artnr"):
            rechts.append(("Bestell-Nr.", ie["artnr"]))
        rechts += [("Bivalenzpunkt", T.biv_text(g)),
                   ("Abdeckung bei θe", T.f(g["abdeckung"] * 100, 0) + " %" if g["moeglich"] else "–")]
        if preise and kat.get("uvp"):
            summe = kat["uvp"] * g["n"] + ((ie.get("uvp") or 0) * (1 if ie.get("ab_anzahl") else g["n"]) if ie else 0)
            rechts.append(("UVP (netto)", T.euro(summe)))
    else:
        rechts = [("–", "keine Auswahl")]
    y1 = pdf.box(13, 51, 89, "Projekt und Gebäude", links)
    y2 = pdf.box(108, 51, 89, "Gewählte Wärmepumpe", rechts)
    y = max(y1, y2) + 4
    if g:
        bx = 13
        for name, titel in ((katalog.get("bilder", {}).get(g["geraet"]), g["geraet"]), ((ie or {}).get("bild"), (ie or {}).get("typ"))):
            datei = BILDER / f"{name}.jpg" if name else None
            if datei and datei.exists():
                info = pdf.image(str(datei), x=bx, y=y, h=26)
                pdf.schrift_(6, False, HELL)
                pdf.set_xy(bx, y + 26.5)
                pdf.cell(info.rendered_width, 3, pdf.t(titel), align="C")
                bx += info.rendered_width + 6
        if bx > 13:
            y += 32
    pdf.set_fill_color(*BLAU)
    pdf.rect(13, y, 184, 26, style="F")
    pdf.schrift_(11, True, (255, 255, 255))
    pdf.set_xy(18, y + 3)
    pdf.cell(0, 5, pdf.t("Kennzahlen auf einen Blick"))
    kp = [("Gesamtheizlast QGES", T.f(r["qges"], 2) + " kW")]
    if g and g["moeglich"]:
        kp += [("Bivalenzpunkt", T.biv_text(g)), (f"Leistung bei θe {T.ft(r['nat'])} °C", T.f(g["q_nat"], 2) + " kW"),
               ("WP-Deckungsanteil", T.f(g["deckung"] * 100, 1) + " %")]
    for i, (a, b) in enumerate(kp):
        pdf.schrift_(7, False, (220, 232, 242))
        pdf.set_xy(18 + i * 44, y + 11)
        pdf.cell(42, 4, pdf.t(a))
        pdf.schrift_(13, True, (255, 255, 255))
        pdf.set_xy(18 + i * 44, y + 16)
        pdf.cell(42, 6, pdf.t(b))
    pdf.set_y(y + 30)
    for m in T.meldungen(e, r, katalog):
        pdf.set_fill_color(255, 246, 229)
        pdf.set_draw_color(241, 211, 154)
        pdf.schrift_(7.8, False, (122, 75, 0))
        pdf.multi_cell(184, 4.5, pdf.t(m), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
    pdf.h2("Auf einen Blick")
    farben = {"ok": (24, 160, 88), "warn": (178, 106, 0), "bad": ROT, "": HELL}
    for x in T.klartext(e, r, katalog):
        yy = pdf.get_y()
        pdf.set_fill_color(*farben[x["status"]])
        pdf.ellipse(14, yy + 1.4, 1.8, 1.8, style="F")
        pdf.schrift_(7.8)
        pdf.set_xy(18, yy)
        pdf.multi_cell(179, 4.1, pdf.t(x["text"]), markdown=True, new_x="LMARGIN", new_y="NEXT")
        pdf.set_y(pdf.get_y() + 0.6)
    # Herleitung nur als geschlossener Block: passt sie nicht mehr auf Seite 1, folgt sie unter den Leistungsdaten
    herl = T.herleitung(e, r)
    herl_mm = 9 + 5 * len(herl)

    def herleitung_block():
        pdf.h2("Herleitung der Heizlast")
        for a, b, c in herl:
            fett = a.startswith("Gesamt")
            yy = pdf.get_y()
            pdf.schrift_(7.8, fett, INK if fett else GRAU)
            pdf.set_xy(13, yy)
            pdf.cell(62, 5, pdf.t(a))
            pdf.schrift_(7.8, False)
            pdf.set_xy(75, yy)
            pdf.cell(98, 5, pdf.t(b))
            pdf.schrift_(7.8, True)
            pdf.set_xy(173, yy)
            pdf.cell(24, 5, pdf.t(c), align="R")
            pdf.set_y(yy + 5)

    herl_offen = pdf.get_y() + herl_mm > pdf.page_break_trigger
    if not herl_offen:
        herleitung_block()
    if p.get("notiz"):
        pdf.h2("Notiz")
        pdf.schrift_(8.5)
        pdf.multi_cell(184, 4.5, pdf.t(p["notiz"]), new_x="LMARGIN", new_y="NEXT")

    # ---- Seite 2
    pdf.add_page()
    pdf.titel("Leistungsdaten")
    if r.get("kennlinien"):
        pdf.h2(f"Heizleistung über der Außentemperatur – Vorlauf {T.f(r['vl'], 0)} °C")
        pdf.schrift_(6.8, False, GRAU)
        pdf.multi_cell(184, 3.4, pdf.t(f"Blau: {(str(g['n']) + ' × ') if g['n'] > 1 else ''}{g['geraet']} (max., gestrichelt Mindestleistung) · "
                                       "grau: weitere Größen der Baureihe · schwarz: Gebäudekennlinie · orange: Bivalenzpunkt · "
                                       "violett: Ablese-Linie (Standard θe)"), new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 1
        diagramm(pdf, r, daten, 13, y, 184, 92, (e.get("ansicht") or {}).get("t_marke"))
        pdf.set_y(y + 100)
    if r.get("heizkurve"):
        hk = r["heizkurve"]
        pdf.h2("Heizkurve (DIN EN 442)")
        pdf.schrift_(6.8, False, GRAU)
        pdf.cell(0, 4, pdf.t(f"Maßgebend: {T.HK_TYP.get(hk['typ'], hk['typ'])} (n = {T.f(hk['exponent'], 1)}, Spreizung {T.f(hk['spreizung'], 0)} K) · "
                             f"Vorlauf sinkt bei milderen Außentemperaturen – Leistungsdiagramm oben konstant {T.f(r['vl'], 0)} °C (Excel-Werkzeug)"),
                 new_x="LMARGIN", new_y="NEXT")
        y = pdf.get_y() + 1
        heizkurve(pdf, r, 13, y, 184, 50)
        pdf.set_y(y + 53)
    if herl_offen:
        if pdf.get_y() + herl_mm > pdf.page_break_trigger:
            pdf.add_page()
        herleitung_block()
    pdf.add_page()
    pdf.h2("Passende Wärmepumpen je Baureihe (kleinste passende Größe) und gewählte Wärmepumpe")
    emp = set(r["empfehlung_je_serie"])
    zeilen, bilder_tab = [], []
    for c in sorted(r["kandidaten"], key=lambda c: 0 if g and c["serie"] == g["serie"] else 1):
        if not ((c["geraet"] + "|" + str(c["n"])) in emp or (g and c["geraet"] == g["geraet"])):
            continue
        k = katalog["geraete"].get(c["geraet"], {})
        b_ = katalog.get("bilder", {}).get(c["geraet"])
        bilder_tab.append(BILDER / f"{b_}.jpg" if b_ and (BILDER / f"{b_}.jpg").exists() else None)
        z = [("● " if c["ok"] else "○ ") + c["geraet"] + (" ★" if (c["geraet"] + "|" + str(c["n"])) in emp else ""), str(c["n"])]
        if c["moeglich"]:
            z += [T.f(c["q_a7"], 2), T.f(c["q_nat"], 2), T.f(c["abdeckung"] * 100, 0) + " %", T.biv_text(c),
                  T.f(c["heizstab_kw"], 1), T.f(c["deckung"] * 100, 1) + " %"]
        else:
            z += ["–"] * 6
        if preise:
            z.append(T.euro(k["uvp"] * c["n"]) if k.get("uvp") else "–")
        zeilen.append(z)
    kopf = ["Wärmepumpe", "Anz.", ("B0" if r["waermequelle"] == "sole" else "A-7") + f"/W{T.f(r['vl'], 0)}", "bei θe", "Abdeckung", "Bivalenzpunkt", "Heizstab", "Deckung"]
    breiten = [60, 10, 17, 15, 17, 23, 14, 16]
    if preise:
        kopf.append("UVP")
        breiten.append(22)
    gsel = (g["geraet"] if g else "")
    pdf.tabelle(kopf, zeilen, breiten, rechts=tuple(range(1, len(kopf))),
                fett=lambda z: gsel and gsel in z[0], bilder=bilder_tab)
    rest = len(r["kandidaten"]) - len(zeilen)
    if rest:
        pdf.schrift_(7, False, HELL)
        pdf.cell(0, 5, pdf.t(f"{rest} weitere Größen/Geräte siehe Werkzeug. ● erfüllt das Kriterium, ★ kleinste passende Größe der Baureihe."),
                 new_x="LMARGIN", new_y="NEXT")

    zeilen_eh = T.eheizer_zeilen(r)
    if zeilen_eh:
        pdf.h2("E-Heizer je Baugröße")
        pdf.schrift_(7, True, GRAU)
        y = pdf.get_y()
        for txt, xx, bb, al in (("Wärmepumpe", 26, 60, "L"), (f"Leistung bei θe {T.ft(r['nat'])} °C", 86, 34, "R"),
                                ("E-Heizer", 120, 20, "R"), ("in Watt", 140, 18, "R"), ("Bewertung", 162, 35, "L")):
            pdf.set_xy(xx, y)
            pdf.cell(bb, 5, pdf.t(txt), align=al)
        y += 6
        for x in zeilen_eh:
            bild = katalog.get("bilder", {}).get(x["geraet"])
            if bild and (BILDER / f"{bild}.jpg").exists():
                pdf.image(str(BILDER / f"{bild}.jpg"), x=13, y=y - 0.5, h=6)
            fett = g and x["geraet"] == g["geraet"]
            pdf.schrift_(7.4, fett)
            for txt, xx, bb, al in (((f"{x['n']} × " if x["n"] > 1 else "") + x["geraet"] + (" (gewählt)" if fett else ""), 26, 60, "L"),
                                    (x["text_q"], 86, 34, "R"), (x["text_eh"], 120, 20, "R"), (x["text_w"], 140, 18, "R"),
                                    (x["bewertung"], 162, 35, "L")):
                pdf.set_xy(xx, y)
                pdf.cell(bb, 5, pdf.t(txt), align=al)
            pdf.set_draw_color(*LINIE)
            pdf.set_line_width(0.15)
            pdf.line(13, y + 6, 197, y + 6)
            y += 7
        pdf.set_y(y + 1)
        pdf.schrift_(6.8, False, HELL)
        pdf.multi_cell(184, 3.5, pdf.t(f"E-Heizer bei Norm-Außentemperatur = QGES {T.f(r['qges'], 2)} kW − Heizleistung der Wärmepumpe bei "
                                       f"{T.ft(r['nat'])} °C und {T.f(r['vl'], 0)} °C Vorlauf (wie Excel-Werkzeug)."),
                       new_x="LMARGIN", new_y="NEXT")

    # ---- Seite 3
    pdf.add_page()
    pdf.titel("Hydraulik und Jahresbilanz")
    hg = HY.gewaehlt(e, r, D.hydraulik()) if g else None
    if hg and D.hydraulik_bild(hg["id"]).exists():
        pdf.schrift_(8.4, True)
        pdf.multi_cell(184, 4.2, pdf.t(f"Hydraulik: {hg['titel']} ({'ausgewählt' if hg['manuell'] else 'vorgeschlagen'}"
                                       f" · {HY.STUFE_TEXT[hg['stufe']]} · Musterlösungen {', '.join(D.mit_bv(n_) for n_ in hg['loesungen'])})"),
                       new_x="LMARGIN", new_y="NEXT")
        if hg["anpassen"]:
            pdf.schrift_(7.6)
            pdf.multi_cell(184, 3.6, pdf.t("Anpassen: " + " · ".join(hg["anpassen"])), new_x="LMARGIN", new_y="NEXT")
        from PIL import Image
        with Image.open(D.hydraulik_bild(hg["id"])) as im_:
            verh = im_.height / im_.width
        w_ = 184.0
        h_ = min(w_ * verh, 150.0)            # hohe Zeichnungen begrenzen
        w_ = h_ / verh
        y = pdf.get_y() + 1
        if y + h_ > pdf.page_break_trigger:   # Rest der Seite reicht nicht: verkleinern bis 110 mm, sonst neue Seite
            h_ = max(110.0, pdf.page_break_trigger - y)
            if y + h_ > pdf.page_break_trigger:
                pdf.add_page()
                y = pdf.get_y()
            w_ = min(184.0, h_ / verh)
            h_ = w_ * verh
        pdf.image(str(D.hydraulik_bild(hg["id"])), x=13 + (184 - w_) / 2, y=y, w=w_)
        pdf.set_y(y + h_ + 2)
    elif g:
        y = schema(pdf, e, r, ie, 13, pdf.get_y(), 184)
        pdf.set_y(y)
        pdf.schrift_(7, False, HELL)
        pdf.multi_cell(184, 3.8, pdf.t("Prinzipdarstellung der Auslegung – keine Hydraulik der Musterlösungen ausgewählt."),
                       new_x="LMARGIN", new_y="NEXT")
    vb = r.get("vdi_bivalenz")
    if g:
        pdf.platz(36)
        pdf.h2("Deckungsanteil nach Bivalenzpunkt (DIN V 4701-10 / VDI 4650)")
        ts = R.VDI_BIV_T
        naechst = min(ts, key=lambda t: abs(t - vb["t_biv"])) if vb else None
        y = pdf.get_y()
        for zi, (titel, werte) in enumerate((("Bivalenzpunkt ϑBiv in °C", ts), ("Leistungsanteil μ", R.VDI_BIV_MU),
                                             ("αH,a bivalent-parallel", R.VDI_BIV_PAR), ("αH,a bivalent-alternativ", R.VDI_BIV_ALT))):
            pdf.schrift_(6.6, zi == 0, INK if zi else GRAU)
            pdf.set_xy(13, y)
            pdf.cell(40, 5, pdf.t(titel))
            for i, (t, v) in enumerate(zip(ts, werte)):
                xx = 53 + i * 9
                if t == naechst:
                    pdf.set_fill_color(*BLAU)
                    pdf.rect(xx, y, 9, 5, style="F")
                    pdf.schrift_(6.6, True, (255, 255, 255))
                else:
                    pdf.schrift_(6.6, zi == 0, INK)
                pdf.set_xy(xx, y)
                txt = (("+" if t > 0 else "") + str(t)).replace("-", "−") if zi == 0 else T.f(v, 2)
                pdf.cell(9, 5, pdf.t(txt), align="C")
            y += 5.4
        pdf.set_y(y + 1)
        if vb:
            pdf.schrift_(6.8, False, HELL)
            pdf.cell(0, 4, pdf.t(f"Bivalenzpunkt {T.ft(g['bivalenz'])} °C: αH,a parallel ≈ {T.f(vb['alpha_parallel'], 2)}, "
                                 f"alternativ ≈ {T.f(vb['alpha_alternativ'], 2)} (linear interpoliert)."), new_x="LMARGIN", new_y="NEXT")
    mv = r.get("mfh") if "mfh" in r else M.vorschlag(e, r, D.mfh(), daten, katalog)
    if mv:
        mfh_seite(pdf, e, r, mv, preise)
    # Passende Systempakete (BOPA)
    if g and not mv:
        pl = T.pakete_fuer(r, ie, D.pakete()) if g["n"] == 1 else []
        pdf.h2("Passende Systempakete (BOPA)")
        if g["n"] > 1:
            pdf.schrift_(7.4, False, GRAU)
            pdf.cell(0, 4.5, pdf.t("Für Kaskaden gibt es keine Komplettpakete – Zubehör und Speicher in der Planung festlegen."), new_x="LMARGIN", new_y="NEXT")
        elif not pl:
            pdf.schrift_(7.4, False, GRAU)
            pdf.cell(0, 4.5, pdf.t(f"Für {g['geraet']} sind im Produktkatalog keine Systempakete aufgeführt."), new_x="LMARGIN", new_y="NEXT")
        else:
            kopf = ["Paket", "Variante", "WW-Speicher", "Puffer", "Bestell-Nr."] + (["UVP"] if preise else [])
            breiten = [26, 70, 22, 18, 26] + ([22] if preise else [])
            zeilen = [[p_["paket"] + (" ★" if p_["passt"] else ""), p_["variante"], f"{p_['ww_l']} l" if p_["ww_l"] else "–",
                       f"{p_['puffer_l']} l" if p_["puffer_l"] else "–", p_["artnr"]] + ([T.euro(p_["uvp"])] if preise else []) for p_ in pl]
            pdf.tabelle(kopf, zeilen, breiten, rechts=(2, 3, 4, 5), fett=lambda z: z[0].endswith("★"))
            pdf.schrift_(6.8, False, HELL)
            gruppen = []
            for p_ in pl:
                if p_["titel"] not in [x[0] for x in gruppen]:
                    gruppen.append((p_["titel"], p_["inhalt"]))
            for t_, inh in gruppen:
                pdf.multi_cell(184, 3.5, pdf.t(f"{t_}: {' · '.join(inh)}"), new_x="LMARGIN", new_y="NEXT")
            pdf.multi_cell(184, 3.5, pdf.t("★ passt zur gewählten Inneneinheit. Quelle: Produktkatalog Klima-, Lüftungs- und "
                                           "Wärmepumpen-Sortiment, März 2026."), new_x="LMARGIN", new_y="NEXT")
    kacheln = T.anbindung(e, r)
    if kacheln:
        pdf.platz(10 + ((len(kacheln) + 2) // 3) * 22)
        pdf.h2("Warmwasser und Anbindung")
        y = pdf.get_y()
        for i, (a, b, c) in enumerate(kacheln):
            x0, y0 = 13 + (i % 3) * 62, y + (i // 3) * 22
            pdf.set_fill_color(242, 245, 248)
            pdf.set_draw_color(*LINIE)
            pdf.rect(x0, y0, 60, 20, style="DF")
            pdf.schrift_(6.5, False, GRAU)
            pdf.set_xy(x0 + 2, y0 + 1.5)
            pdf.cell(56, 3.5, pdf.t(a))
            pdf.schrift_(10, True, BLAU)
            pdf.set_xy(x0 + 2, y0 + 5.5)
            pdf.cell(56, 5, pdf.t(b))
            pdf.schrift_(5.8, False, GRAU)
            pdf.set_xy(x0 + 2, y0 + 11)
            pdf.multi_cell(56, 2.8, pdf.t(c))
        pdf.set_y(y + ((len(kacheln) + 2) // 3) * 22 + 1)
    en = r.get("energie")
    if en:
        g = r["gewaehlt"]
        pdf.platz(10 + 3 * 17 + 12)
        pdf.h2("Kennzahlen (Schätzung)")
        werte = [("Jahreswärme Heizung + WW", T.f(en["waerme_kwh"], 0) + " kWh/a")]
        if g:
            werte.append(("Deckungsanteil Wärmepumpe", T.f(g["deckung"] * 100, 1) + " %"))
        if en.get("scop"):
            q_ = en["waerme_kwh"] or 1
            werte += [("Strom Wärmepumpe", f"{T.f(en['strom_wp_kwh'], 0)} kWh/a ({T.f(en['strom_wp_kwh'] / q_ * 100, 0)} %)"),
                      ((f"Wärme {ZWEITER[r['zweiter']]}", f"{T.f(en['kessel_kwh'], 0)} kWh/a ({T.f(en['kessel_kwh'] / q_ * 100, 0)} %)")
                       if r.get("zweiter") else
                       ("Strom Heizstab", f"{T.f(en['strom_heizstab_kwh'], 0)} kWh/a ({T.f(en['strom_heizstab_kwh'] / q_ * 100, 0)} %)")),
                      ("Umweltwärme", f"{T.f(en['umwelt_kwh'], 0)} kWh/a ({T.f(en['umwelt_kwh'] / q_ * 100, 0)} %)")]
        s_, k_ = r.get("schall"), r.get("kosten")
        if s_ and r["waermequelle"] != "sole":
            nachts = [x["gebiet"] for x in s_["gebiete"] if x["nacht_ok"]]
            werte.append((f"Schalldruck in {T.f(s_['abstand_m'], 1)} m (TA Lärm)",
                          f"{T.f(s_['lp_db'], 1)} dB(A)", ))
            werte.append(("Nachts eingehalten bis", nachts[-1] if nachts else "kein Gebiet"))
        ku_ = r.get("kuehlung")
        if ku_ and ku_["last_kw"] > 0:
            werte.append((f"Kühlleistung A{T.f(ku_['t'], 0)}/W{ku_['vl']} (EER {T.f(ku_['eer'], 2)})", T.f(ku_["q_kw"], 2) + " kW"))
            werte.append((f"Kühllast {T.f(ku_['last_kw'], 1)} kW", ("gedeckt " if ku_["ok"] else "nicht gedeckt ")
                          + T.f(ku_["abdeckung"] * 100, 0) + " %"))
        if k_:
            werte.append(("Energiekosten WP pro Jahr", T.f(k_["neu_eur"], 0) + " €"))
            werte.append(("Einsparung pro Jahr" if k_["ersparnis_eur"] >= 0 else "Mehrkosten pro Jahr",
                          T.f(abs(k_["ersparnis_eur"]), 0) + " €"))
        y = pdf.get_y()
        for i, (a, b) in enumerate(werte):
            x0, y0 = 13 + (i % 4) * 46.5, y + (i // 4) * 17
            pdf.set_fill_color(242, 245, 248)
            pdf.set_draw_color(*LINIE)
            pdf.rect(x0, y0, 44, 15, style="DF")
            pdf.schrift_(6.5, False, GRAU)
            pdf.set_xy(x0 + 2, y0 + 2)
            pdf.cell(40, 3.5, pdf.t(a))
            pdf.schrift_(11 if len(b) < 18 else (8.5 if len(b) < 21 else 7.2), True, BLAU)
            pdf.set_xy(x0 + 2, y0 + 7)
            pdf.cell(40, 5, pdf.t(b))
        pdf.set_y(y + ((len(werte) + 3) // 4) * 17)
        pdf.schrift_(7, False, HELL)
        txt = ("Strom = Wärme · Deckungsanteil / SCOP (EN 14825, mittleres Klima, zwischen 35 und 55 °C interpoliert, "
               f"SCOP ≈ {T.f(en['scop'], 2)})." if en.get("scop") else "Für dieses Gerät ist kein SCOP im Katalog hinterlegt.")
        if s_ and r["waermequelle"] != "sole":
            txt += (f" Geräuschpegel: Schallleistung {T.f(s_['lw_db'], 0)} dB(A) (ErP, Katalog), "
                    f"{ {'frei': 'frei aufgestellt', 'wand': 'vor einer Wand', 'ecke': 'in einer Ecke'}[s_['aufstellung']]}, "
                    "vereinfacht nach TA Lärm A.2.4.3 – für den Bauantrag den Höchstwert aus dem Datenblatt ansetzen.")
        if k_:
            alt_ = {"gas": "Erdgas", "oel": "Heizöl", "strom": "Strom-Direktheizung"}[k_["alt"]]
            txt += (f" Kosten: Strom {T.f(k_['strom_wp'], 2)} €/kWh ("
                    + (f"{ZWEITER[k_['zweiter']]} {T.f(k_['preis_kessel'], 2)} €/kWh, η {T.f(k_['eta_kessel'], 2)}" if k_.get("zweiter")
                       else f"Heizstab {T.f(k_['strom_hs'], 2)}") + f") gegen {alt_} "
                    f"{T.f(k_['preis_alt'], 2)} €/kWh bei η {T.f(k_['eta_alt'], 2)} = {T.f(k_['alt_eur'], 0)} €/a; "
                    "ohne Grundgebühren, Wartung und Förderung.")
        pdf.multi_cell(184, 3.8, pdf.t(txt), new_x="LMARGIN", new_y="NEXT")
    pdf.platz(60)
    pdf.h2("Grundlagen und Datenstand")
    pdf.schrift_(6.8, False, GRAU)
    pdf.multi_cell(184, 3.4, pdf.t(" · ".join(f"{a}: {b} ({c})" for a, b, c in T.quellen(r, daten, katalog, D.klima(), D.mfh()))),
                   new_x="LMARGIN", new_y="NEXT")
    pdf.h2("Haftungsausschluss")
    pdf.schrift_(7.4, False, GRAU)
    pdf.multi_cell(184, 3.8, pdf.t(T.HAFTUNG + (" Preise: unverbindliche Preisempfehlung ohne MwSt." if preise else "")),
                   align="J", new_x="LMARGIN", new_y="NEXT")
    # Anhang: Elektroverdrahtung zur gewählten Hydraulik, je zwei Pläne pro Seite (wie der Ausdruck in index.html)
    hv = HY.gewaehlt(e, r, D.hydraulik()) if g else None
    vd = D.verdrahtung(hv["id"]) if hv else []
    from PIL import Image
    for k in range(0, len(vd), 2):
        pdf.add_page()
        pdf.titel("Anhang: Elektroverdrahtung" + (f" ({k // 2 + 1}/{(len(vd) + 1) // 2})" if len(vd) > 2 else ""))
        for v in vd[k:k + 2]:
            with Image.open(D.hydraulik_bild(v)) as im_:
                verh = im_.height / im_.width
            h_ = min(184.0 * verh, 116.0)
            w_ = h_ / verh
            y = pdf.get_y() + 1
            pdf.image(str(D.hydraulik_bild(v)), x=13 + (184 - w_) / 2, y=y, w=w_)
            pdf.set_y(y + h_ + 3)
    return bytes(pdf.output())
