"""Sparsame Akkordsymbole fuer Noten ohne Akkorde, so wie sie in einem Songbook stehen.
vorschlag() sieht nur Noten, Takte, Vorzeichen und, wenn bekannt, das Tempo. Gewaehlt wird ueber das ganze Stueck: eine Kette von Abschnitten,
jeder Wechsel kostet, und was nur die Melodie tut, zaehlt wenig. Wie dicht Wechsel liegen koennen, sagt die Musik selbst: je Takt und seinen
Nachbarn wird eine harmonische Einheit E gemessen (so viele Anschlaege, dass ein Dreiklang dasteht). Alle Laengen und Kosten zaehlen in E,
deshalb ergibt dieselbe Musik in halbierten Notenwerten dasselbe.
python akkorde.py <Ordner mit neu_<n>.musicxml> ...  zeigt die Vorschlaege"""
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as X

import numpy as np

# Art -> (Intervalle zum Grundton, Aufschlag je Schlag, Ton der erst den Zusatz belegt)
ARTEN = {"": ((0, 4, 7), 0, None), "m": ((0, 3, 7), 0, None), "7": ((0, 4, 7, 10), .08, 10), "maj7": ((0, 4, 7, 11), .14, 11),
         "m7": ((0, 3, 7, 10), .1, 10), "sus4": ((0, 5, 7), .12, 5), "7sus4": ((0, 5, 7, 10), .18, 10), "sus2": ((0, 2, 7), .2, 2),
         "dim": ((0, 3, 6), .06, 6), "m7♭5": ((0, 3, 6, 10), .1, 10), "dim7": ((0, 3, 6, 9), .14, 9), "aug": ((0, 4, 8), .15, 8)}
NAMEN = list(ARTEN)
# Sextakkorde klingen wie m7 / m7b5: die Kette sucht sie nicht, sie entstehen erst beim Umdeuten aus Bass und Zusammenhang
SEXTEN = {"6": ((0, 4, 7, 9), 0, 9), "m6": ((0, 3, 7, 9), 0, 9)}
AKKORDE = [(g, a) for a in NAMEN for g in range(12)]
# Platz im Quintenzirkel relativ zum Grundton: so wird der Slash-Bass als Terz, Quinte ... geschrieben und nicht als Enharmonie
QUINTE = {0: 0, 1: -5, 2: 2, 3: -3, 4: 4, 5: -1, 6: -6, 7: 1, 8: 8, 9: 3, 10: -2, 11: 5}

# Gewichte der Stimmen und der Verzierungen
SINGSTIMME, DOPPLUNG, OBERLINIE, BASS = .3, .4, .5, 1.6
# Wechselkosten in E: Taktanfang, naechstgroessere Einheit (Taktmitte), Grenze von E, feiner als E
WECHSEL = (.4, .55, .8, 1.7)
# Feinheiten: Anteil der Einheiten eines Akkords, in denen der Ton erklingen muss (eine falsche Feinheit ist schlimmer als keine)
FEIN_BEGL = {"maj7": .5, "7": .5, "m7": .5, "7mel": .75, "sus4": .75, "7sus4": .75, "sus2": .75, "terz": .25}
# klingt die reine Quarte so viel vom Akkord, ist die grosse Septime keine: ueber dem Grundton steht dann die Dominante (D7 ueber G)
MAJ7_QUARTE = .25
# Tonart je Takt: Abzug je Quinte Abstand zu den gedruckten Vorzeichen, Kosten eines Wechsels (fest + je Quinte), Dur <-> Parallele
VORZ, TA_WECHSEL, TA_QUINTE, TA_PARALLEL = .25, 2., .3, 1.2
BELEG = .2                  # Nachlass je zusaetzlichem Beleg am Wechsel: neuer Bass, mehrere neue Begleittoene
KEINS = .2                  # so gut muss ein Akkord je Einheit passen, sonst lieber kein Symbol
ZU_SCHNELL = .5             # Sekunden, bei bekanntem Tempo: schneller liest niemand Symbole mit (Setzung, nicht gemessen)


def name(k):
    """Platz im Quintenzirkel (C = 0, G = 1, F = -1) -> Notenname"""
    while not -8 <= k <= 12:                        # Doppelvorzeichen schreibt kein Songbook
        k += 12 if k < 0 else -12
    stufe, alt = "FCGDAEB"[(k + 1) % 7], (k + 1) // 7
    return stufe + ("♯" * alt if alt > 0 else "♭" * -alt)


def symbol(grund, art, bass, fuenfe, k=None):
    """Grundton nach Tonart (oder Platz k im Quintenzirkel, wenn schon entschieden), Bass nach seinem Abstand zum Grundton"""
    if k is None:
        k = lage(grund, art, fuenfe)
    s = name(k) + art
    if bass != grund:
        iv = (bass - grund) % 12
        s += "/" + name(k + (-9 if art == "dim7" and iv == 9 else QUINTE[iv]))     # die verminderte Septime ist keine Sexte
    return s


def lage(grund, art, fuenfe):
    """Platz im Quintenzirkel nur nach den Vorzeichen, ohne Zusammenhang"""
    tief = fuenfe - 4 + (2 if art.startswith("dim") or art == "m7♭5" else 0)        # verminderte Akkorde sind meist Leittonakkorde: Kreuz
    k = tief + (7 * grund - tief) % 12
    if not -6 <= k <= 10:                           # Fes, Ces, Eis, His als Grundton liest niemand
        k += -12 if k > 0 else 12
    return k


def quart(art):
    """Geschlecht einer Akkordart fuer die Tonartsuche: dur, moll, verm"""
    return "verm" if art.startswith("dim") or art == "m7♭5" else "moll" if art in ("m", "m7", "m6") else "dur"


# leitereigene Stufen (Halbtoene ueber der Tonika) und ihr Geschlecht; Moll mit beiden Dominanten
STUFEN = ({(0, "dur"), (2, "moll"), (4, "moll"), (5, "dur"), (7, "dur"), (9, "moll"), (11, "verm")},
          {(0, "moll"), (2, "verm"), (3, "dur"), (5, "moll"), (7, "moll"), (7, "dur"), (8, "dur"), (10, "dur"), (11, "verm")})
LEITER = (np.array([1. if x in (0, 2, 4, 5, 7, 9, 11) else -1. for x in range(12)]),
          np.array([1. if x in (0, 2, 3, 5, 7, 8, 10, 11) else 0. if x == 9 else -1. for x in range(12)]))
TONARTEN = [(s, m) for m in (0, 1) for s in range(-7, 8)]                     # (Vorzeichen, 0 = Dur / 1 = Moll)


def tonika(s, moll):
    return 7 * (s + 3 * moll) % 12


def tonarten(P, akkorde, F):
    """oertliche Tonart je Takt (Viterbi): P = Tongewichte je Takt, akkorde = [(Takt, Grundton, Art)], F = gedruckte Vorzeichen je Takt
    -> [(Vorzeichen, Moll)]"""
    n = len(F)
    E = np.zeros((n, len(TONARTEN)))
    for z, (s, moll) in enumerate(TONARTEN):
        t = tonika(s, moll)
        for i in range(n):
            summe = P[i].sum()
            p = P[i] / summe if summe > 1e-6 else P[i]
            E[i, z] = float(p @ np.roll(LEITER[moll], t)) - VORZ * abs(s - F[i])
        davor = None
        for k, (i, g, art) in enumerate(akkorde):
            stufe, q = (g - t) % 12, quart(art)
            if (stufe, q) in STUFEN[moll]:
                E[i, z] += .3 + .2 * (stufe == 0)
            if stufe == 7 and art == "7":                                   # der Dominantseptakkord zeigt die Tonart am deutlichsten
                E[i, z] += .4
            if davor == (7, "dur") and stufe == 0 and q == ("moll" if moll else "dur"):
                E[i, z] += .8                                               # Kadenz V - I
            if stufe == 0 and q == ("moll" if moll else "dur"):             # Anfang und vor allem Schluss stehen auf der Tonika
                E[i, z] += .5 * (k == 0) + 1.5 * (k == len(akkorde) - 1)
            davor = (stufe, q)
    W = np.array([[0 if a == b else TA_PARALLEL if a[0] == b[0] else TA_WECHSEL + TA_QUINTE * abs(a[0] - b[0]) for b in TONARTEN]
                  for a in TONARTEN], float)
    C, zurueck = E[0].copy(), np.zeros((n, len(TONARTEN)), int)
    for i in range(1, n):
        V = C[:, None] - W
        zurueck[i] = V.argmax(0)
        C = V.max(0) + E[i]
    z = int(C.argmax())
    weg = [z]
    for i in range(n - 1, 0, -1):
        z = int(zurueck[i, z])
        weg.append(z)
    return [TONARTEN[z] for z in weg[::-1]]


def umdeuten(g, art, bass, naechst, ton):
    """gleiche Tonmenge, anderer Name: entschieden nach Bass, naechstem Akkord und oertlicher Tonart -> (Grundton, Art)
    naechst = Grundton des folgenden Akkords oder None"""
    s, moll = ton
    hin = lambda x: naechst is not None and (naechst - x) % 12 == 5            # x ist Dominante (oder ii) zum Folgenden
    if art in ("m7", "m7♭5"):
        c = (g + 3) % 12
        if bass == c and not hin(g):                                            # Am7/C vor D: ii - V; sonst C6 auf C
            return c, "6" if art == "m7" else "m6"
    elif art == "sus2":
        q = (g + 7) % 12
        if bass == q or (naechst == q and bass == g):                           # Csus2 = Gsus4: was aufgeloest wird, ist Grundton
            return q, "sus4"
    elif art == "sus4":
        q = (g + 5) % 12
        if bass == q and naechst != g:
            return q, "sus2"
    elif art == "dim7":
        K = [(g + x) % 12 for x in (0, 3, 6, 9)]
        for d in (-1, 1, 0):                                                    # Leitton, chromatisch fallend, Wechselklang
            if naechst is not None and (naechst + d) % 12 in K:
                return (naechst + d) % 12, art
        return (bass if bass in K else g), art
    elif art == "aug":
        K = [(g + x) % 12 for x in (0, 4, 8)]
        x = next((x for x in K if hin(x)), None)
        return (x if x is not None else bass if bass in K else g), art
    return g, art


def platz(g, art, ton, naechst):
    """Platz im Quintenzirkel fuer den Grundton aus Tonart und Funktion -> (k, funktional)
    naechst = (Grundton, k) des folgenden Akkords oder None"""
    s, moll = ton
    von = s - (3 if moll else 4)                    # Fenster aus 12 Quinten: Dur mit bVI bIII bVII und #IV, Moll mit Leitton und bII
    k = von + (7 * g - von) % 12
    leiter = s - 1 <= k <= s + 5
    funktion = False
    if naechst is not None:
        g2, k2 = naechst
        d = (g2 - g) % 12
        if art in ("7", "7sus4", "aug") or (art == "" and not leiter):
            if d == 5:
                k, funktion = k2 + 1, True                                      # Zwischendominante: eine Quinte ueber dem Ziel
            elif d == 11 and art != "aug":
                k, funktion = k2 - 5, True                                      # Tritonusersatz und bVI - V
        elif art.startswith("dim") and d in (1, 11):
            k, funktion = k2 + (5 if d == 1 else -5), True                      # steigend Kreuz, fallend b
        elif not leiter and d in (1, 11):
            k, funktion = k2 + (5 if d == 1 else -5), True
    if not -6 <= k <= 10:
        k += -12 if k > 0 else 12
    if quart(art) == "moll" and k <= -5 and s > -4:                             # Des-Moll, As-Moll nur in b-Tonarten
        k += 12
    elif quart(art) == "dur" and k >= 8 and s < 4 and not funktion:             # Gis-Dur, Dis-Dur nur als Zwischendominante
        k -= 12
    return k, funktion


def einheitlich(K):
    """ohne Tonartwechsel nie zwei Schreibweisen desselben Akkords: K = [((Abschnitt, Grundton, vermindert), k, funktional)] -> [k]"""
    stimmen = {}
    for key, k, funktion in K:
        d = stimmen.setdefault(key, {})
        d[k] = d.get(k, 0) + (3 if funktion else 1)                             # die Funktion wiegt mehr als die Gewohnheit
    return [max(stimmen[key], key=lambda x: (stimmen[key][x], x == k)) for key, k, _ in K]


def klang(gew, slots, i, j):
    """je Tonklasse des Abschnitts (ohne Durchgaenge): Anteil der Einheiten E, in denen sie erklingt, und Anteil der Zeit
    -> (Einheiten Begleitung, Einheiten alle, Zeit alle)"""
    t0, t1, e = slots[i][1], slots[j - 1][1] + slots[j - 1][2], slots[i][5]
    n = max(1, int(round((t1 - t0) / e)))
    A, B = np.zeros((n, 12), bool), np.zeros((n, 12), bool)
    D, bis = np.zeros(12), np.full(12, t0)
    for b, ende, h, _, _, begl, orn in sorted(gew):
        if orn < .5 or ende <= t0 + 1e-3 or b >= t1 - 1e-3:
            continue
        D[h % 12] += max(0., min(ende, t1) - max(b, bis[h % 12]))               # nach Beginn sortiert: Doppelungen zaehlen einmal
        bis[h % 12] = max(bis[h % 12], min(ende, t1))
        for u in range(n):
            if min(ende, t0 + (u + 1) * (t1 - t0) / n) - max(b, t0 + u * (t1 - t0) / n) > 1e-3:
                B[u, h % 12] = True
                A[u, h % 12] |= begl
    return A.mean(0), B.mean(0), D / (t1 - t0)


def feinheit(g, art, A, B, D, dia):
    """eine Feinheit bleibt nur, wenn der Klang der ganzen Dauer sie traegt -> Art"""
    ton = lambda X, x: X[(g + x) % 12]
    grund = "m" if (ton(B, 3), dia[(g + 3) % 12]) > (ton(B, 4), dia[(g + 4) % 12]) else ""
    terz = max(ton(B, 3), ton(B, 4))
    if art in ("sus4", "7sus4", "sus2"):
        x = 2 if art == "sus2" else 5
        if terz > FEIN_BEGL["terz"] or ton(A, x) < FEIN_BEGL[art]:
            art7 = art == "7sus4" and ton(B, 10) >= FEIN_BEGL["7"]
            return (grund + "7" if art7 else grund)
    elif art == "maj7" and (ton(A, 11) < FEIN_BEGL["maj7"] or ton(D, 5) > MAJ7_QUARTE):
        return ""
    elif art in ("7", "m7") and ton(A, 10) < FEIN_BEGL[art] and ton(B, 10) < FEIN_BEGL["7mel"]:
        return art[:-1]
    return art




def stufen(laenge, art):
    """metrische Unterteilungen eines Taktes in Vierteln, groesste zuerst: Takt, Haelfte, Schlag, halber Schlag ..."""
    z, n = map(int, (art or "4/4").split("/"))
    drei = n >= 8 and z % 3 == 0 and z > 3
    schlag = (3 if drei else 1) * 4 / n
    zahl = z // 3 if drei else z
    L = [z * 4 / n]
    if zahl % 2 == 0 and zahl >= 4:
        L.append(L[0] / 2)
    if schlag < L[-1] - 1e-6:
        L.append(schlag)
    t = schlag / (3 if drei else 2)
    while t > .06 * 4 / n:
        L.append(t)
        t /= 2
    return L


def einheiten(noten, mel, takte, tempo):
    """je Takt die kleinste Einheit E, auf der ein Wechsel plausibel ist -> [(E, Stufen)]"""
    anschlag = {}                                               # Beginn -> (Tonklassen, Begleitung dabei)
    for (b, _, h, _), m in zip(noten, mel):
        a = anschlag.setdefault(round(b, 3), [set(), False])
        a[0].add(h % 12)
        a[1] |= not m
    Z = sorted(anschlag)
    aus = []
    for i, (b, laenge, art) in enumerate(takte):
        von = takte[max(0, i - 1)][0]                           # Takt mit seinen Nachbarn: der Abschnitt
        bis = sum(takte[min(len(takte) - 1, i + 1)][:2])
        hier = [t for t in Z if von - 1e-3 <= t < bis - 1e-3]
        begl = [t for t in hier if anschlag[t][1]]
        folge_ = begl if len(begl) > 2 else hier
        S = stufen(laenge, art)
        if len(folge_) < 2:
            aus.append((S[0], S))
            continue
        puls = float(np.percentile(np.diff(folge_), 25))        # die schnellste durchlaufende Bewegung, ohne Ausreisser
        k = float(np.mean([len(anschlag[t][0]) for t in folge_]))
        noetig = max(1, int(np.ceil(3 / k - .25))) * puls       # so viele Anschlaege, bis ein Dreiklang dasteht
        e = next((n for n in range(len(S) - 1, -1, -1) if S[n] >= noetig - 1e-3), 0)
        t = tempo[i] if isinstance(tempo, (list, tuple)) else tempo
        while t and e and S[e] * 60 / t < ZU_SCHNELL:
            e -= 1
        aus.append((S[e], S))
    return aus


def gerade(art):
    """hat der Takt eine Mitte: gerade Zahl von Schlaegen"""
    z, n = map(int, (art or "4/4").split("/"))
    return (z // 3 if n >= 8 and z % 3 == 0 and z > 3 else z) % 2 == 0


def raster(takte, E):
    """Zeitfelder, eine Stufe feiner als E -> [(Takt ab 0, Beginn, Laenge, Zaehlzeit ab 1, Rang fuer WECHSEL, E)]"""
    aus = []
    for i, ((b, laenge, art), (e, S)) in enumerate(zip(takte, E)):
        n = next(k for k, x in enumerate(S) if x <= e + 1e-6)
        fein = S[min(n + 1, len(S) - 1)]
        z, nenner = map(int, (art or "4/4").split("/"))
        schlag = (3 if nenner >= 8 and z % 3 == 0 and z > 3 else 1) * 4 / nenner
        auf = lambda t, x: abs(t / x - round(t / x)) < 1e-3
        t = 0.
        while t < laenge - 1e-6:
            rang = 0 if t < 1e-6 else 1 if abs(t - S[0] / 2) < 1e-3 and len(S) > 1 and auf(t, S[n]) and gerade(art) else 2 if auf(t, S[n]) else 3
            aus.append((i, b + t, min(fein, laenge - t), round(t / schlag + 1, 3), rang, e))
            t += fein
    return aus


def vorziehen(noten, mel, takte, E):
    """Synkope: ein Klang, der kurz vor der Einheit angeschlagen und ueber sie hinweg gehalten wird, gehoert harmonisch schon zu ihr.
    -> Noten mit auf die Einheit geschobenem Beginn (das Symbol steht damit auf der Zeit)"""
    je = {}
    for k, ((b, *_), m) in enumerate(zip(noten, mel)):
        if not m:                                               # die Melodie allein nimmt keinen Akkord vorweg
            je.setdefault(round(b, 3), []).append(k)
    noten = list(noten)
    anfaenge = [t[0] for t in takte]
    for t in sorted(je):
        i = max(0, int(np.searchsorted(anfaenge, t + 1e-3, "right")) - 1)
        b, laenge, _ = takte[i]
        e = E[i][0]
        g = b + min(laenge, (np.floor((t - b) / e + 1e-3) + 1) * e)
        if abs((t - b) / e - round((t - b) / e)) < 1e-3 or g - t > e / 2 + 1e-3:
            continue
        if any(t + 1e-3 < x <= g + 1e-3 for x in je):           # auf der Zeit wird neu angeschlagen: kein Vorziehen
            continue
        halten = [k for k in je[t] if noten[k][0] + noten[k][1] > g + 1e-3]
        if len({noten[k][2] % 12 for k in halten}) < 2:
            continue
        g = float(g)
        for k, (nb, d, h, st) in enumerate(noten):
            if abs(nb - t) < 2e-3 and nb + d > g + 1e-3:
                noten[k] = (g, nb + d - g, h, st)
    return noten


def stimmfuehrung(noten, melodie):
    """-> (je Note: ist Melodie, Gewicht der Melodie, {(Beginn, Ton)} der Melodie)"""
    oben = min((n[3] for n in noten), default=0)
    if melodie:
        mel, eigen = [st in melodie for *_, st in noten], SINGSTIMME
    else:
        # ohne Singstimme: die oberste Linie des obersten Systems
        O = [n for n in noten if n[3] == oben]
        mel = [n[3] == oben and not any(a[2] > n[2] and a[0] <= n[0] + 1e-3 < a[0] + a[1] for a in O) for n in noten]
        eigen = OBERLINIE
    return mel, eigen, {(round(b, 2), h) for (b, _, h, _), m in zip(noten, mel) if m}


def gewichten(noten, slots, mel, eigen, linie):
    """-> je Note (beginn, ende, midi, stimme, Gewicht, ist Begleitung, Verzierungsfaktor)"""
    starts = np.array([s[1] for s in slots])
    enden, anfaenge = {}, {}
    for b, d, h, st in noten:
        enden.setdefault((st, round(b + d, 2)), []).append(h)
        anfaenge.setdefault((st, round(b, 2)), []).append(h)
    aus = []
    for (b, d, h, st), m in zip(noten, mel):
        i = max(0, int(np.searchsorted(starts, b + 1e-3, "right")) - 1)
        _, sb, _, _, rang, e = slots[i]
        aufe = abs(b - sb) <= 1e-3 and rang < 3                 # Beginn einer Einheit
        vor = any(0 < abs(h - a) <= 2 for a in enden.get((st, round(b, 2)), []))
        nach = any(0 < abs(h - a) <= 2 for a in anfaenge.get((st, round(b + d, 2)), []))
        g = 1.
        if not aufe and d <= .5 * e + 1e-3:                     # kurz neben der Einheit, schrittweise: Durchgang, Wechselnote
            g = .2 if vor and nach else .45 if vor or nach else 1.
        elif rang >= 2 and d <= e + 1e-3 and vor and nach:      # Durchgang auf leichter Zeit (gehender Bass)
            g = .4
        elif d <= .5 * e + 1e-3 and nach and not vor and any(n[2] < h and n[0] <= b + 1e-3 < n[0] + n[1] for n in noten):   # kurzer Vorhalt, nie im Bass
            g = .5
        doppelt = not m and (round(b, 2), h) in linie
        aus.append((b, b + d, h, st, g * (eigen if m else DOPPLUNG if doppelt else 1.), not (m or doppelt), g))
    return aus


def schlaege(noten, slots):
    """je Grundschlag: Gewicht der zwoelf Toene, Begleitanteil, Zeit je Ton in der Begleitung / insgesamt, tiefster Begleitton"""
    n = len(slots)
    W, A, Z, M = (np.zeros((n, 12)) for _ in range(4))
    bass = [None] * n
    ende = np.array([s[1] + s[2] for s in slots])
    je = [None] * n                                             # Basston je Einheit E, an deren erstem Feld
    tiefste = [[] for _ in range(n)]
    for b, e, h, st, g, begl, orn in noten:
        i = int(np.searchsorted(ende, b + 1e-3, "right"))
        while i < n and slots[i][1] < e - 1e-3:
            _, sb, sl, _, _, E = slots[i]
            ue = (min(e, sb + sl) - max(b, sb)) / sl
            if ue > 1e-3:
                pc = h % 12
                W[i, pc] += ue * g * (1.15 if abs(b - sb) < 1e-3 else 1.)
                if begl:
                    A[i, pc] += ue * g
                    if orn >= .5:
                        Z[i, pc] += ue * sl / E
                    if orn > .5:
                        tiefste[i].append((h, max(b, sb), g))
                elif orn >= .5:
                    M[i, pc] += ue * sl / E
            i += 1
    for i, t in enumerate(tiefste):
        if t:
            h = min(t)[0]
            bass[i] = h
        a = i                                                   # Anfang der Einheit E, zu der das Feld gehoert
        while a and slots[a][4] == 3:
            a -= 1
        z = i + 1
        while z < n and slots[z][4] == 3:
            z += 1
        unten = min((h for u in tiefste[a:z] for h, *_ in u), default=None)
        if i == a:
            je[i] = unten
        if t and bass[i] == unten:
            W[i, bass[i] % 12] *= BASS
        s = W[i].sum()
        if s > 1:                                               # jeder Schlag zaehlt gleich viel, auch ein dicht besetzter
            W[i] /= s
    # zusaetzliche Belege fuer einen Wechsel am Feldanfang: neuer Basston, mehrere neu angeschlagene Begleittoene
    neu = [set() for _ in range(n)]
    starts = [s[1] for s in slots]
    for b, _, h, _, _, begl, orn in noten:
        i = int(np.searchsorted(starts, b + 1e-3, "right")) - 1
        if begl and orn > .5 and i >= 0 and abs(b - starts[i]) < 1e-3:
            neu[i].add(h % 12)
    nachlass, davor = [], None
    bass = je
    for i in range(n):
        anders = bass[i] is not None and davor is not None and bass[i] % 12 != davor % 12 and any(h == bass[i] % 12 for h in neu[i])
        nachlass.append(1 - BELEG * anders - BELEG * (len(neu[i]) > 1))
        davor = davor if bass[i] is None else bass[i]
    return W, A, Z, M, bass, nachlass


def guete(slots, W, A, Z, M, bass, i, j, dia):
    """Abschnitt i..j-1 -> (Schlaege mit Toenen, Guete je Schlag (Akkorde, 2) fuer Grundstellung / mit Slash, Slash-Bass)"""
    w = W[i:j].sum(0)
    summe = w.sum()
    masse = sum(slots[k][2] / slots[k][5] for k in range(i, j) if W[k].sum() > 1e-6)
    leer = np.full((len(AKKORDE), 2), -9.)
    # ein Akkord braucht eine Begleitung und zwei verschiedene Toene: eine einzelne Linie bleibt ohne Symbol
    if summe < 1e-6 or A[i:j].sum() < 1e-6 or (w > .04 * summe).sum() < 2:
        return masse, leer, None
    p = w / summe
    da = p > .04
    # steht eine Begleitung mit zwei Toenen, muss sie auch den Grundton spielen: die Melodie allein gibt keinen
    begl = A[i:j].sum(0) > .04 * A[i:j].sum()
    wurzel = begl if begl.sum() > 1 else da
    z, m = Z[i:j].sum(0), M[i:j].sum(0)
    belegt = (z >= .45) & (p > .07) | (m >= 1.8)                # Zusaetze nur mit ausgehaltenen Toenen
    # der Bass zaehlt je Einheit: ein langer Abschnitt darf sich den Grundton im Bass nicht nur vom Anfang leihen
    L = [bass[k] % 12 for k in range(i, j) if bass[k] is not None]
    erste = next((bass[k] for k in range(i, j) if bass[k] is not None), None)
    b = None if erste is None else erste % 12
    # Slash nur, wenn der erste Bass der tiefste des Abschnitts bleibt und der Abschnitt nicht zu kurz ist
    haelt = erste is not None and all(bass[k] is None or bass[k] >= erste - 1 or bass[k] % 12 == b for k in range(i, j))
    Q = leer
    for n, (g, art) in enumerate(AKKORDE):
        iv, auf, zusatz = ARTEN[art]
        toene = [(g + x) % 12 for x in iv]
        if zusatz is not None and not belegt[(g + zusatz) % 12]:
            continue
        innen = p[toene].sum()
        fehlt = (0 if wurzel[g] else .3) + (0 if len(iv) < 2 or da[toene[1]] else .18) + (0 if da[toene[2]] else .05)
        basis = 2 * innen - 1 - fehlt - auf + (.04 if all(dia[t] for t in toene) else 0)
        Q[n, 0] = basis + (sum(.3 if x == g else 0 if x in toene else -.2 for x in L) / len(L) if L else 0)
        if haelt and b != g:
            if b in toene:
                Q[n, 1] = basis + sum(.2 if x == b else 0 if x in toene else -.2 for x in L) / len(L)
            elif art in ("", "m") and da[g] and da[toene[1]] and (b - g) % 12 in (2, 10):   # A/G, C/D: der Basston ist der Zusatz
                Q[n, 1] = 2 * (innen + p[b]) - 1 - fehlt - auf + .05
    return masse, Q, b


def folge(slots, G, nachlass):
    """dynamische Programmierung -> [(i, j, Zustand)]; Zustand = Akkord * 13 + Bass (12 = Grundstellung), letzter = kein Akkord"""
    n, z = len(slots), len(AKKORDE) * 13 + 1
    C = np.full((n + 1, z), -1e9)
    C[0, -1] = 0
    Wj = np.zeros((n + 1, z, 2), int)                           # (Beginn des Abschnitts, Zustand davor)
    reihe = np.arange(len(AKKORDE)) * 13
    anfang = [next(k for k, t in enumerate(slots) if t[0] == s[0]) for s in slots]
    for j in range(1, n + 1):
        for i in range(anfang[j - 1], j):                # ein Abschnitt bleibt im Takt, laenger wird er durch gleiche Nachbarn
            masse, Q, b = G(i, j)
            S = np.full(z, -1e9)
            S[reihe + 12] = masse * Q[:, 0]
            if b is not None:
                S[reihe + b] = np.where(Q[:, 1] > -8, masse * Q[:, 1], -1e9)
            S[-1] = masse * KEINS
            kosten = WECHSEL[slots[i][4]] * nachlass[i] if i else 0
            beste = int(np.argmax(C[i]))
            neu = C[i, beste] - kosten
            bleibt = C[i] >= neu
            vor = np.where(bleibt, np.arange(z), beste)
            wert = np.where(bleibt, C[i], neu) + S
            # Art wechselt auf gleichem Grundton (sus4 -> Dreiklang): kleinerer Schritt als ein neuer Akkord
            T = C[i, :-1].reshape(len(NAMEN), 12, 13)
            a = T.argmax(0)
            gleich = (T.max(0) - .7 * kosten)[None].repeat(len(NAMEN), 0).ravel()
            von = (a * 12 + np.arange(12)[:, None]) * 13 + np.arange(13)
            besser = gleich + S[:-1] > wert[:-1]
            wert[:-1] = np.where(besser, gleich + S[:-1], wert[:-1])
            vor[:-1] = np.where(besser, von[None].repeat(len(NAMEN), 0).ravel(), vor[:-1])
            m = wert > C[j]
            C[j][m] = wert[m]
            Wj[j][m] = np.stack([np.full(m.sum(), i), vor[m]], 1)
    aus, j, s = [], n, int(np.argmax(C[n]))
    while j:
        i, v = Wj[j, s]
        aus.append((int(i), j, s))
        j, s = int(i), int(v)
    aus.reverse()
    ganz = []
    for i, j, s in aus:                                         # gleiche Nachbarn sind ein Akkord
        if ganz and ganz[-1][2] == s:
            ganz[-1] = (ganz[-1][0], j, s)
        else:
            ganz.append((i, j, s))
    return ganz


def vorschlag(noten, takte, fuenfe=0, melodie=None, unsicher=(), tempo=None):
    """noten = [(Beginn in Vierteln ab Stueckanfang, Dauer, MIDI, Stimme)], Haltebogen bereits zusammengefasst; Stimme 0 = oberstes System;
    takte = [(Beginn, Laenge, 'Z/N')]; fuenfe = Vorzeichen (eine Zahl oder je Takt); melodie = Stimmen, die nur Melodie sind (Gesang);
    unsicher = Takte (ab 0), deren Notenwerte nicht aufgehen; tempo = Viertel je Minute (eine Zahl oder je Takt), None = unbekannt
    -> [(Takt ab 1, Zaehlzeit ab 1, Symbol, Sicherheit 0..1)], nur dort, wo sich das Symbol aendert"""
    if not noten or not takte:
        return []
    noten = sorted(noten)
    mel, eigen, linie = stimmfuehrung(noten, set(melodie or ()))
    E = einheiten(noten, mel, takte, tempo)
    slots = raster(takte, E)
    F = list(fuenfe) if isinstance(fuenfe, (list, tuple)) else [fuenfe] * len(takte)
    D = [np.array([(7 * pc - f + 1) % 12 < 7 for pc in range(12)]) for f in F]          # leitereigene Toene
    gew = gewichten(vorziehen(noten, mel, takte, E), slots, mel, eigen, linie)
    W, A, Z, M, bass, nachlass = schlaege(gew, slots)
    merk = {}

    def G(i, j):
        if (i, j) not in merk:
            merk[i, j] = guete(slots, W, A, Z, M, bass, i, j, D[slots[i][0]])
        return merk[i, j]

    K = []                                                      # [i, j, Grundton, Art, Bass, Index in der Kette]
    for i, j, s in folge(slots, G, nachlass):
        if s == len(AKKORDE) * 13:
            continue
        n, b = divmod(s, 13)
        g, art = AKKORDE[n]
        bs = g if b == 12 else b
        art = feinheit(g, art, *klang(gew, slots, i, j), D[slots[i][0]])
        # ein Vorhalt, der kuerzer als die Einheit ist, bekommt kein eigenes Symbol: gleich der Zielakkord
        if K and K[-1][3] in ("sus4", "7sus4", "sus2") and K[-1][2] == g and art in ("", "m", "7", "m7") and K[-1][1] == i \
                and slots[i][1] - slots[K[-1][0]][1] < slots[K[-1][0]][5] - 1e-3:
            i = K.pop()[0]
        K.append([i, j, g, art, bs, n])
    if not K:
        return []
    P = np.zeros((len(takte), 12))
    for k, t in enumerate(slots):
        P[t[0]] += W[k]
    ton = tonarten(P, [(slots[x[0]][0], x[2], x[3]) for x in K], F)
    for m, x in enumerate(K):
        naechst = next((y[2] for y in K[m + 1:] if (y[2], y[3]) != (x[2], x[3])), None)
        x[2], x[3] = umdeuten(x[2], x[3], x[4], naechst, ton[slots[x[0]][0]])
        # Septime im Bass schreibt das Songbook als Slash: G/F# statt Gmaj7/F#, A/G statt A7/G, Am/G statt Am7/G
        if (x[3], (x[4] - x[2]) % 12) in (("maj7", 11), ("7", 10), ("m7", 10)):
            x[3] = x[3].replace("maj7", "").replace("7", "")
    # von hinten: die Schreibweise haengt am Ziel
    abschnitt, a = [], 0
    for i in range(len(takte)):
        a += i > 0 and ton[i][0] != ton[i - 1][0]                  # die Paralleltonart ist kein Wechsel der Schreibweise
        abschnitt.append(a)
    orte, ziel = [None] * len(K), None
    for m in range(len(K) - 1, -1, -1):
        i, _, g, art, *_ = K[m]
        nach = ziel if ziel is None or ziel[0] != g else None
        k, funktion = platz(g, art, ton[slots[i][0]], nach)
        orte[m] = ((abschnitt[slots[i][0]], g, art.startswith("dim")), k, funktion)
        ziel = (g, k)
    orte = einheitlich(orte)

    aus, letztes = [], None
    for (i, j, g, art, bs, n), ort in zip(K, orte):
        takt, _, _, zeit, _, _ = slots[i]
        sym = symbol(g, art, bs, F[takt], ort)
        if sym == letztes:
            continue
        letztes = sym
        # Sicherheit: wie gut passt er und wie weit liegt der naechstbeste andere Akkord dahinter
        k = min(j, next((x for x in range(i + 1, len(slots)) if slots[x][0] != takt), len(slots)))     # im ersten Takt beurteilt
        Q = G(i, k)[1]
        eigen = Q[n, 0 if bs == AKKORDE[n][0] else 1]
        rest = np.delete(Q.max(1), n).max()
        sicher = np.clip(eigen, 0, 1) * (.5 + .5 * np.clip((eigen - rest) / .25, 0, 1))
        if not W[i:k, (g + (ARTEN.get(art) or SEXTEN[art])[0][1]) % 12].sum():
            sicher *= .7
        if takt in unsicher:
            sicher *= .7
        aus.append((takt + 1, zeit, sym, round(float(sicher), 2)))
    return aus


def aus_musicxml(dateien):
    """neu_<n>.musicxml eines Stuecks -> Eingaben fuer vorschlag()"""
    sys.path.insert(0, str(pathlib.Path(__file__).parent / "aufbereitung"))
    import spieldaten                                           # erst hier: braucht cv2
    seiten, F, f = [], [], 0
    for d in dateien:
        T, stimmen = spieldaten.lesen(d)
        kopf = X.parse(d).getroot().findall("part")[0].findall("measure")
        for i, _ in enumerate(T):
            x = kopf[i].findtext("attributes/key/fifths") if i < len(kopf) else None
            f = f if x is None else int(x)
            F.append(f)
        seiten.append((T, stimmen))
    viele = max((s for _, s in seiten), key=len)
    noten, takte, unsicher, offen, beginn, soll, art = [], [], set(), {}, 0., 4., "4/4"
    for T, stimmen in seiten:
        ab = len(viele) - len(stimmen)                          # weniger Systeme: von unten zuordnen, wie im Player
        for t in T:
            art = t["takt"] or art
            laenge = t["soll"] if t["laenge"] <= t["soll"] + 1e-6 and t["laenge"] > .5 * t["soll"] else t["laenge"]
            if abs(t["laenge"] - t["soll"]) > 1e-6:
                unsicher.add(len(takte))
            for v, d, h, st, _, bogen in t["noten"]:
                if h is None:
                    continue
                n = offen.pop((h, st + ab), None) if "stop" in bogen else None
                if n is not None and abs(noten[n][0] + noten[n][1] - beginn - v) < .05:
                    noten[n][1] += d
                else:
                    n = len(noten)
                    noten.append([beginn + v, d, h, st + ab])
                if "start" in bogen:
                    offen[h, st + ab] = n
            takte.append((beginn, laenge, art))
            beginn += laenge
    tempo, spiel = None, pathlib.Path(dateien[0]).parent / "spiel.json"
    if spiel.is_file():                                         # Tempo, soweit im Druck gelesen; gilt bis zur naechsten Angabe
        je = [t.get("tempo") for s in json.loads(spiel.read_text("utf-8"))["seiten"] for t in s["takte"]]
        if len(je) == len(takte) and any(je):
            tempo = []
            for x in je:
                tempo.append(x or (tempo[-1] if tempo else next(v for v in je if v)))
    gesang = {i for i, (nm, _) in enumerate(viele) if re.search(r"(?i)voice|vocal|gesang|sopran|solo", nm or "")}
    if len(gesang) == len(viele):                               # nur "Voice": der Name sagt dann nichts
        gesang = set()
    return dict(noten=[tuple(n) for n in noten], takte=takte, fuenfe=F, melodie=gesang, unsicher=unsicher, tempo=tempo)


if __name__ == "__main__":
    for o in sys.argv[1:]:
        D = sorted(pathlib.Path(o).glob("neu_*.musicxml"), key=lambda p: int(p.stem.split("_")[1]))
        print(o)
        for takt, zeit, s, sicher in vorschlag(**aus_musicxml(D)):
            print(f"  Takt {takt:3d} Zeit {zeit}  {s:10s} {sicher:.2f}")
