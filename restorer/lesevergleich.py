"""Zwei Fassungen desselben Stuecks kontrollieren sich gegenseitig: Transposition je Abschnitt, Uebereinstimmung, Abweichungen.

Nur Anzeige: aendert weder Punktzahl noch Aussortieren. Liest nur. Eingabe je Fassung: Liste der gelesenen Seiten in Reihenfolge, jede ein
abdruck-dict (st, sl, takte, vorz) mit 'seite' (Nummer). Optional aus aus_musicxml(): 'taktnr' (je Note) und 'taktfehler'.

vergleiche(a, b) -> dict(vergleichbar, grund, halbtoene, grad, abschnitte, abweichungen, passagen)
Braucht restorer/ im Suchpfad (abdruck, fassungen, konfig, sprache)."""
from collections import Counter
from difflib import SequenceMatcher

import abdruck as A
import konfig as K
from fassungen import intervall
from sprache import TONNAMEN as NAMEN, T

LAUF = 8              # erst so viele Noten (rund zwei Takte) mit neuem Abstand sind ein Tonartwechsel, weniger sind Einzelstellen
VERGLEICHBAR = .80    # gemessen: fremde Stuecke bleiben weit darunter (Stand-Datei); darunter anderes Arrangement, nichts melden
MELDEN = K.GLEICH     # "fast ueberall gleich": nur in solchen Stimmen ist eine einzelne Abweichung ein Hinweis
OHNE_PARTNER = .25    # eine von hoechstens vier Chorstimmen ohne Gegenstueck = anderer Satz
KONTEXT = 2           # so viele gleiche Noten muessen eine Stelle beidseits einrahmen, sonst ist die Zuordnung selbst unsicher
STELLE = 4            # Lesefehler treffen einzelne Noten; mehr ungleiche Noten am Stueck (ein Takt Viertel) sind eine Passage
LUECKE = 16           # ein fehlender Takt bis Sechzehntel; laengere Luecken sind Kuerzung oder anderer Umbruch
UMFELD = 3            # Noten davor und danach, an denen eine Wiederholung derselben Stelle erkannt wird
MINDESTNOTEN = K.MIN_NOTEN
WERTNAMEN = {0: T("breve"), 1: T("whole"), 2: T("half"), 4: T("quarter"), 8: T("eighth"), 16: T("16th"), 32: T("32nd"), 64: T("64th"), -1: "?"}
LEITER = (0, 2, 4, 5, 7, 9, 11)


def name(p):
    return f"{NAMEN[p % 12]}{p // 12 - 1}"


def in_tonart(p, vorz):
    return (p - 7 * vorz) % 12 in LEITER


# ---- Eingabe ----------------------------------------------------------------

def aus_musicxml(root):
    """wie abdruck.aus_musicxml, dazu je Note die Taktnummer und die Takte, deren Dauer nicht zur Taktart passt"""
    ab = A.aus_musicxml(root)
    nummern, falsch = [], []
    for p in root.findall("part"):
        ms, teil, je, soll = p.findall("measure"), {}, {}, None
        div, zt = 1, None
        for i, m in enumerate(ms):
            div = int(m.findtext("attributes/divisions") or div)
            if m.find("attributes/time") is not None:
                zt = int(m.findtext("attributes/time/beats")), int(m.findtext("attributes/time/beat-type"))
            soll = zt and div * 4 * zt[0] / zt[1]
            dauer = Counter()
            for n in m.findall("note"):
                nr = n.findtext("staff", "1")
                s = teil.setdefault(nr, [])
                if n.find("chord") is None and n.find("grace") is None:
                    dauer[nr, n.findtext("voice", "1")] += int(n.findtext("duration") or 0)
                if n.find("pitch") is None or n.find("grace") is not None:
                    continue
                if any(t.get("type") == "stop" for t in list(n.findall("tie")) + list(n.iter("tied"))):
                    continue
                s.append(i + 1)
            # Auftakt und Schlusstakt duerfen kuerzer sein; zu lang ist immer falsch
            for nr in {k[0] for k in dauer}:
                laengste = max(v for k, v in dauer.items() if k[0] == nr)
                if soll and (laengste > soll or laengste < soll and 0 < i < len(ms) - 1):
                    je.setdefault(nr, set()).add(i + 1)
        for nr in sorted(teil):
            nummern.append(teil[nr])
            falsch.append(sorted(je.get(nr, ())))
    return dict(ab, taktnr=nummern, taktfehler=falsch)


def _stimmen(seiten):
    """Seiten je Notensystem aneinanderhaengen -> [(schluessel, [note])]; note = dict(p, w, seite, stimme, nr, takt, ...)"""
    zahl = max((len(s["st"]) for s in seiten), default=0)
    sl = next((s["sl"] for s in seiten if len(s["st"]) == zahl), [])
    r = [(x, []) for x in sl]
    for s in seiten:
        k = 0
        for i, st in enumerate(s["st"]):
            # fehlt auf einer Seite ein System (leer oder verschmolzen), nach dem Schluessel einordnen, ohne Ueberkreuzung
            frei = zahl - (len(s["st"]) - i)
            ziel = next((j for j in range(k, frei + 1) if sl[j][:1] == s["sl"][i][:1]), k)
            k = ziel + 1
            takte, n = s.get("takte") or 0, len(st) // 2
            for m in range(n):
                nr = s["taktnr"][i][m] if "taktnr" in s else None
                r[ziel][1].append(dict(
                    p=st[2 * m], w=st[2 * m + 1], seite=s.get("seite"), stimme=i + 1, nr=m + 1, von=n, vorz=s.get("vorz"),
                    takt=nr or (takte and int(m * takte / n) + 1) or None, takt_genau=nr is not None,
                    taktfehler=nr is not None and nr in s["taktfehler"][i]))
    return r


# ---- Ausrichtung ------------------------------------------------------------

def _anker(a, b):
    """Notenpaare unabhaengig von der Tonart ueber (Tonschritt, Notenwert)"""
    t = lambda s: [(s[i]["p"] - s[i - 1]["p"], s[i]["w"]) for i in range(1, len(s))]
    ta, tb = t(a), t(b)
    r = {}
    ops = SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes()
    for gleich in (True, False):
        for art, i1, i2, j1, j2 in ops:
            # gleich lange Luecken Note fuer Note: ein falscher Ton aendert zwei Tonschritte
            if (art == "equal") == gleich and (gleich or art == "replace" and i2 - i1 == j2 - j1):
                for k in range(i2 - i1 + 1):
                    r.setdefault(i1 + k, j1 + k)
    out, letzt = [], -1
    for i in sorted(r):
        if letzt < r[i] < len(b) and i < len(a):
            out.append((i, r[i]))
            letzt = r[i]
    return out


def abschnitte(a, b):
    """-> [(ab_index_a, halbtoene b - a)]: ueberwiegender Abstand, ein neuer erst nach LAUF Noten in Folge"""
    p = _anker(a, b)
    if not p:
        return []
    d = [b[j]["p"] - a[i]["p"] for i, j in p]
    laeufe = []
    for k, x in enumerate(d):
        if laeufe and laeufe[-1][0] == x:
            laeufe[-1][2] += 1
        else:
            laeufe.append([x, k, 1])
    fest = [l for l in laeufe if l[2] >= LAUF] or [[Counter(d).most_common(1)[0][0], 0, len(d)]]
    r = []
    for x, k, _ in fest:
        if not r or r[-1][1] != x:
            r.append((p[k][0] if r else 0, x))
    return r


def _fein(x, y):
    """kleine Ersetzung Note fuer Note aufloesen -> [(i oder None, j oder None)] mit kleinstem Aufwand"""
    kosten = lambda u, v: 0 if u == v else .6 if u[0] == v[0] or u[1] == v[1] else 1.2
    n, m = len(x), len(y)
    D = [[.7 * (i + j) if not i or not j else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j - 1] + kosten(x[i - 1], y[j - 1]), D[i - 1][j] + .7, D[i][j - 1] + .7)
    i, j, r = n, m, []
    while i or j:
        if i and j and D[i][j] == D[i - 1][j - 1] + kosten(x[i - 1], y[j - 1]):
            i, j = i - 1, j - 1
            r.append((i, j))
        elif i and D[i][j] == D[i - 1][j] + .7:
            i -= 1
            r.append((i, None))
        else:
            j -= 1
            r.append((None, j))
    return r[::-1]


def _ausrichten(a, b):
    """-> dict(ab, ops, x, y, gut, spanne_a, spanne_b) fuer ein Stimmenpaar oder None"""
    ab = abschnitte(a, b)
    if not ab:
        return None
    d, k = [], 0
    for i in range(len(a)):
        while k + 1 < len(ab) and i >= ab[k + 1][0]:
            k += 1
        d.append(ab[k][1])
    x = [(n["p"] + d[i], n["w"]) for i, n in enumerate(a)]      # A in die Tonart von B gebracht
    y = [(n["p"], n["w"]) for n in b]
    ops = SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
    # Toene (ohne Wert) zaehlen fuer den Grad: andere Balkung oder Haelse sind kein anderes Stueck
    bl = [m for m in SequenceMatcher(None, [p for p, _ in x], [p for p, _ in y], autojunk=False).get_matching_blocks() if m.size]
    if not bl:
        return None
    gut = sum(m.size for m in bl)
    # nur den gemeinsamen Bereich werten: andere Seitenumbrueche und fehlende Seiten sind keine Abweichung
    sa = bl[-1].a + bl[-1].size - bl[0].a
    sb = bl[-1].b + bl[-1].size - bl[0].b
    return dict(ab=ab, d=d, ops=ops, x=x, y=y, gut=gut, spanne_a=sa, spanne_b=sb, grad=2 * gut / (sa + sb))


def _zuordnen(A_, B_):
    """Stimmen ohne Ueberkreuzung, moeglichst viele gleiche Noten -> [(i, j, ausrichtung)]"""
    na, nb = len(A_), len(B_)
    S = {}
    for i in range(na):
        for j in range(nb):
            if A_[i][1] and B_[j][1]:
                S[i, j] = _ausrichten(A_[i][1], B_[j][1])
    best = [[(0, [])] * (nb + 1) for _ in range(na + 1)]
    for i in range(1, na + 1):
        for j in range(1, nb + 1):
            e = S.get((i - 1, j - 1))
            w, l = best[i - 1][j - 1]
            nimm = (w + e["gut"] * e["grad"], l + [(i - 1, j - 1, e)]) if e else (w, l)
            best[i][j] = max(nimm, best[i - 1][j], best[i][j - 1], key=lambda t: t[0])
    return best[na][nb][1]


# ---- Abweichungen -----------------------------------------------------------

def _stellen(e):
    """ungleiche Bereiche, zwischen denen weniger als KONTEXT gleiche Noten stehen, sind eine Stelle
    -> [(i1, i2, j1, j2)], nur beidseits von gleichen Noten eingerahmte"""
    r = []
    for art, i1, i2, j1, j2 in e["ops"]:
        if art == "equal":
            continue
        if r and i1 - r[-1][1] < KONTEXT:
            r[-1][1], r[-1][3] = i2, j2
        else:
            r.append([i1, i2, j1, j2])
    n, m = len(e["x"]), len(e["y"])
    return [s for s in r if s[0] >= KONTEXT and s[2] >= KONTEXT and n - s[1] >= KONTEXT and m - s[3] >= KONTEXT]


def _umgestellt(e, i1, i2, j1, j2):
    """dieselben Noten in anderer Reihenfolge = Akkord von oben statt von unten gelesen, kein Fehler. Die Ausrichtung
    zeigt das als 'eine Note hier weg, dort dazu', deshalb mit den Nachbarn vergleichen."""
    for v in range(0, STELLE):
        for h in range(0, STELLE):
            x, y = e["x"][max(0, i1 - v):i2 + h], e["y"][max(0, j1 - v):j2 + h]
            if x and Counter(x) == Counter(y):
                return True
    return False


def _wiederholung(seq, anders, k1, k2):
    """Was steht an anderen Stellen derselben Stimme zwischen demselben Umfeld? -> Zaehler {(noten,...): wie oft}"""
    vor, nach = tuple(seq[k1 - UMFELD:k1]), tuple(seq[k2:k2 + UMFELD])
    r = Counter()
    if len(vor) < UMFELD or len(nach) < UMFELD:
        return r
    for s, eigen in ((seq, True), (anders, False)):
        for i in range(UMFELD, len(s) - UMFELD + 1):
            if tuple(s[i - UMFELD:i]) != vor or eigen and i == k1:
                continue
            for laenge in range(0, STELLE + 1):
                if tuple(s[i + laenge:i + laenge + UMFELD]) == nach:
                    r[tuple(s[i:i + laenge])] += 1
                    break
    return r


def _urteil(e, a, b, i1, i2, j1, j2, art):
    """-> (falsch: 'A' | 'B' | 'offen', gruende). Jedes Indiz hat ein Gewicht; Gleichstand bleibt offen."""
    punkte, gruende = Counter(), []
    # 1. Taktdauer: rechnerisch falsch, staerkstes Indiz (nur mit taktnr aus MusicXML)
    fa = any(n["taktfehler"] for n in a[i1:i2] or a[max(0, i1 - 1):i1 + 1])
    fb = any(n["taktfehler"] for n in b[j1:j2] or b[max(0, j1 - 1):j1 + 1])
    if fa != fb:
        punkte["A" if fa else "B"] += 3
        gruende.append(T("bar length in {v} is wrong", v="A" if fa else "B"))
    # 2. Wiederholung im selben Stueck (beide Fassungen): die Lesart, die sonst an dieser Stelle steht, gilt.
    # Die Stelle selbst zaehlt nicht, die Gegenfassung nur an anderen Orten.
    x, y = e["x"], e["y"]
    fuer_a = fuer_b = 0
    for seq, k1, k2, anders, m1 in ((x, i1, i2, y, j1), (y, j1, j2, x, i1)):
        w = _wiederholung(seq, anders, k1, k2)
        dort = tuple(anders[m1:m1 + (j2 - j1 if seq is x else i2 - i1)])
        if dort in w and seq[k1:k2] != list(dort):
            w[dort] -= 1                                        # die Gegenstelle selbst
        fuer_a += w[tuple(x[i1:i2])]
        fuer_b += w[tuple(y[j1:j2])]
    if fuer_a != fuer_b:
        f = "B" if fuer_a > fuer_b else "A"
        punkte[f] += 2
        gruende.append(T("a repetition has the reading of {v}", v="A" if f == "B" else "B"))
    # 3. Ton ausserhalb der eigenen Vorzeichnung: chromatische Toene gibt es, deshalb schwach
    if art in ("Ton", "Vorzeichen") and i2 - i1 == 1 == j2 - j1 and a[i1]["vorz"] is not None and b[j1]["vorz"] is not None:
        oa, ob = not in_tonart(a[i1]["p"], a[i1]["vorz"]), not in_tonart(b[j1]["p"], b[j1]["vorz"])
        if oa != ob:
            punkte["A" if oa else "B"] += 1
            gruende.append(T("the note in {v} is outside the key", v="A" if oa else "B"))
    if not punkte or punkte["A"] == punkte["B"]:
        return "offen", gruende
    return ("A" if punkte["A"] > punkte["B"] else "B"), gruende


def _ort(noten):
    return None if noten is None else {k: noten[k] for k in ("seite", "stimme", "nr", "von", "takt", "takt_genau")}


def _text(n):
    return f"{name(n['p'])} {WERTNAMEN.get(n['w'], '?')}"


def _art(e, i, j, nb):
    if i is None:
        return "zusätzlich"
    if j is None:
        return "fehlt"
    (p, v), (q, w) = e["x"][i], e["y"][j]
    if p == q:
        return "Notenwert"
    vorz = nb[j]["vorz"]
    # Halbton, und einer der beiden Toene ist leiterfremd: Vorzeichen; E/F oder H/C dagegen ist eine andere Linie
    if abs(p - q) == 1 and vorz is not None and not (in_tonart(p, vorz) and in_tonart(q, vorz)):
        return "Vorzeichen"
    return "Ton"


def _abweichungen(e, a, b, ia, ib):
    r, passagen = [], 0
    for i1, i2, j1, j2 in _stellen(e):
        m, n = i2 - i1, j2 - j1
        if _umgestellt(e, i1, i2, j1, j2):
            continue
        if min(m, n) == 0:
            if max(m, n) > LUECKE:
                passagen += 1
                continue
            gruppen = [("fehlt" if m else "zusätzlich", i1, i2, j1, j2)]
        elif max(m, n) > STELLE:
            passagen += 1
            continue
        else:
            gruppen = []
            for i, j in _fein(e["x"][i1:i2], e["y"][j1:j2]):
                i, j = None if i is None else i1 + i, None if j is None else j1 + j
                if i is not None and j is not None and e["x"][i] == e["y"][j]:
                    continue
                vi = i if i is not None else (gruppen[-1][2] if gruppen else i1)
                vj = j if j is not None else (gruppen[-1][4] if gruppen else j1)
                gruppen.append((_art(e, i, j, b), vi, vi + (i is not None), vj, vj + (j is not None)))
        for art, k1, k2, l1, l2 in gruppen:
            falsch, gruende = _urteil(e, a, b, k1, k2, l1, l2, art)
            na = a[k1] if k1 < k2 else a[min(k1, len(a) - 1)]
            nb = b[l1] if l1 < l2 else b[min(l1, len(b) - 1)]
            r.append(dict(art=art, stimme_a=ia + 1, stimme_b=ib + 1, ort_a=_ort(na), ort_b=_ort(nb),
                          a=[_text(x) for x in a[k1:k2]], b=[_text(x) for x in b[l1:l2]],
                          halbtoene=e["d"][min(k1, len(a) - 1)], falsch=falsch, gruende=gruende,
                          a_in_b=[name(x["p"] + e["d"][k1 + n]) for n, x in enumerate(a[k1:k2])]))
    return r, passagen


# ---- Gesamtvergleich --------------------------------------------------------

def vergleiche(noten_a, noten_b):
    A_, B_ = _stimmen(noten_a), _stimmen(noten_b)
    leer = dict(vergleichbar=False, halbtoene=None, grad=0.0, abschnitte=[], abweichungen=[], passagen=0)
    z = _zuordnen(A_, B_)
    if not z:
        return dict(leer, grund=T("no comparable notes"))
    n = sum(min(e["spanne_a"], e["spanne_b"]) for _, _, e in z)
    if n < MINDESTNOTEN:
        return dict(leer, grund=T("too few notes"))
    # Gesamtabstand ohne Oktaven (Tenorschluessel, 8va sind keine andere Tonart)
    gew = Counter()
    for _, _, e in z:
        for d in e["d"]:
            gew[(d + 5) % 12 - 5] += e["grad"] ** 4       # schlecht passende Stimmen sollen nicht mitbestimmen
    d = gew.most_common(1)[0][0]
    # eine Stimme, die in einer anderen Tonart "passt", passt nicht
    gilt = [(i, j, e) for i, j, e in z if (Counter(e["d"]).most_common(1)[0][0] - d) % 12 == 0]
    grad = sum(e["gut"] for _, _, e in gilt) * 2 / sum(e["spanne_a"] + e["spanne_b"] for _, _, e in z)
    teile = []
    for i, j, e in gilt:
        for k, (start, h) in enumerate(e["ab"]):
            x = A_[i][1][start]
            teile.append(dict(stimme_a=i + 1, stimme_b=j + 1, seite=x["seite"], takt=x["takt"], note=x["nr"], halbtoene=h,
                              wechsel=k > 0))
    erg = dict(leer, halbtoene=d, grad=round(grad, 3), abschnitte=teile, noten=n)
    frei = 0
    for s, k in ((A_, 0), (B_, 1)):
        dabei = {t[k] for t in gilt}
        frei = max(frei, sum(len(v) for i, (_, v) in enumerate(s) if i not in dabei and len(v) >= MINDESTNOTEN)
                   / max(1, sum(len(v) for _, v in s)))
    if grad < VERGLEICHBAR:
        return dict(erg, grund=T("too little agreement (different arrangement or different piece)"))
    if frei >= OHNE_PARTNER:
        return dict(erg, grund=T("one version has additional parts (different setting)"))
    stellen, passagen = [], 0
    for i, j, e in gilt:
        if e["grad"] >= MELDEN:
            r, p = _abweichungen(e, A_[i][1], B_[j][1], i, j)
            stellen += r
            passagen += p
    return dict(erg, vergleichbar=True, grund="", abweichungen=stellen, passagen=passagen,
                stimmen_geprueft=sum(e["grad"] >= MELDEN for _, _, e in gilt), stimmen=(len(A_), len(B_)))


# ---- Anzeige in der Paar-Ansicht --------------------------------------------

HOECHSTENS = 10       # mehr liest beim Pruefen niemand; die mit Urteil stehen vorn


def laden(c, nr):
    """alle gelesenen Seiten eines Stuecks in Reihenfolge"""
    r = c.execute("SELECT nr,abdruck FROM seite WHERE stueck=? AND abdruck IS NOT NULL ORDER BY nr", (nr,))
    return [dict(A.laden(t), seite=seite) for seite, t in r]


def _tonart(erg):
    d = erg["halbtoene"]
    if d == 0:
        satz = T("Both versions are in the same key.")
    elif abs(d) == 6:
        satz = T("Version B is shifted by a tritone.")
    else:
        satz = T("Version B is {interval}.", interval=intervall(d))
    if any(t["wechsel"] and (t["halbtoene"] - d) % 12 for t in erg["abschnitte"]):
        satz += " " + T("In places the interval differs (a key change in only one version).")
    return satz


def _ortstext(o):
    w = dict(page=o["seite"], staff=o["stimme"], note=o["nr"], total=o["von"], bar=o["takt"])
    if not o["takt"]:
        return T("Page {page}, staff {staff} (note {note} of {total})", **w)
    if o["takt_genau"]:
        return T("Page {page}, staff {staff}, bar {bar} (note {note} of {total})", **w)
    return T("Page {page}, staff {staff}, around bar {bar} (note {note} of {total})", **w)


def _was(x):
    a, b = ", ".join(x["a"]), ", ".join(x["b"])
    if x["art"] == "fehlt":
        return T("Only in version A: {notes}", notes=a)
    if x["art"] == "zusätzlich":
        return T("Only in version B: {notes}", notes=b)
    art = {"Ton": T("Different note"), "Vorzeichen": T("Different accidental"), "Notenwert": T("Different note value")}[x["art"]]
    # bei anderer Tonart sonst nicht zu erkennen, was eigentlich dastehen sollte
    in_b = " " + T("(in the key of B: {notes})", notes=", ".join(x["a_in_b"])) if x["halbtoene"] % 12 and x["art"] != "Notenwert" else ""
    return f"{art}: A {a}{in_b}, B {b}"


def _falschtext(x):
    if x["falsch"] == "offen":
        return T("Open which version was read wrongly.")
    return T("Version {v} was probably read wrongly: {reasons}.", v=x["falsch"], reasons="; ".join(x["gruende"]))


def anzeige(erg):
    """Ergebnis von vergleiche() -> dict(saetze, stellen=[dict(ort_a, ort_b, was, falsch)]) mit fertigen Texten"""
    if not erg["vergleichbar"]:
        return dict(saetze=[T("Not comparable: {reason}.", reason=erg["grund"])], stellen=[])
    alle = sorted(erg["abweichungen"], key=lambda x: (x["falsch"] == "offen", x["ort_a"]["seite"], x["stimme_a"], x["ort_a"]["nr"]))
    saetze = [_tonart(erg)]
    if not erg["stimmen_geprueft"]:
        saetze.append(T("No staff matches well enough to check individual notes."))
    elif not alle:
        saetze.append(T("No individual differing notes found."))
    elif len(alle) > HOECHSTENS:
        saetze.append(T("{shown} of {total} places:", shown=HOECHSTENS, total=len(alle)))
    if erg["passagen"]:
        saetze.append(T("Longer differing sections, not listed here: {n}.", n=erg["passagen"]))
    return dict(saetze=saetze, stellen=[dict(ort_a=_ortstext(x["ort_a"]), ort_b=_ortstext(x["ort_b"]), was=_was(x),
                                             falsch=_falschtext(x)) for x in alle[:HOECHSTENS]])
