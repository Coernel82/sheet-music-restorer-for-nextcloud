"""Passt die Zahl der gelesenen Systeme nicht zur Zahl der gezeichneten, wird jede Stimme (part) fuer sich den gezeichneten Systemen
zugeordnet: homr setzt die Systemwechsel je Stimme und verliert in einer auch mal einen Takt oder ein System. Ein System zaehlt nur,
wenn in JEDER Stimme genau eine beste Zuordnung zu Taktzahl und Lage der Noten passt; sonst bleibt es weg (lieber eine Luecke als
der Laufstrich im falschen System)."""
import io
import xml.etree.ElementTree as X

import numpy as np

KURZ = .25          # schmaeler als dieser Anteil der ueblichen Notenzeile: ein Griffbild (gemessen 0,08; echte Zeilen ab 0,91)
NEBEN = 1.0         # so viele Linienabstaende darf die Mitte der Noten eines Takts neben ihm liegen (887 Takte: 884 genau darin)


def echte(linien):
    """Linien aus lage_<n>.json ohne Fundstellen in Griffbildern"""
    if not linien:
        return linien
    breit = float(np.median([s[1] - s[0] for s in linien]))
    return [s for s in linien if s[1] - s[0] >= KURZ * breit]


def gezeichnet(bild, li, n, q, verbunden):
    """Notenzeilen zu Systemen allein nach dem Bild -> Liste oder None; n = Zeilen eines vollen Systems"""
    if not li:
        return None
    fest = [verbunden(bild, a, b, q) for a, b in zip(li, li[1:])]
    if len(li) % n == 0 and not any(fest[i] for i in range(n - 1, len(li) - 1, n)):     # volle Systeme, keins mit dem naechsten verbunden
        return [li[i:i + n] for i in range(0, len(li), n)]
    s = [[li[0]]]
    for f, b in zip(fest, li[1:]):
        if f:
            s[-1].append(b)
        else:
            s.append([b])
    return s if max(map(len, s)) <= n else None


def zuordnen(gruppen, J, passt):
    """gruppen = Takte je gelesenem System einer Stimme, J = Zahl der gezeichneten, passt(j, ab, bis) = diese Takte koennen System j sein
    -> je gezeichnetem System (ab, bis) in den Takten der Stimme oder None (nicht sicher)"""
    grenze = [0]
    for g in gruppen:
        grenze.append(grenze[-1] + g)
    K = len(gruppen)
    wege = {}                                                                   # (j, k) -> [(Kosten, Ziel, [(System, Takte)])]
    for j in range(J + 1):
        for k in range(K + 1):
            w = wege[j, k] = []
            if j < J:
                w.append((1., (j + 1, k), [(j, None)]))                         # gezeichnetes System ohne Gelesenes
            if k < K:
                w.append((1., (j, k + 1), []))                                  # ueberzaehlig gelesen
            if j == J or k == K:
                continue
            for b in range(k + 1, K + 1):                                       # ein System, auch in mehrere Teile zerlesen
                if passt(j, grenze[k], grenze[b]):
                    w.append((.1 * (b - k - 1), (j + 1, b), [(j, (grenze[k], grenze[b]))]))

            w.append((1., (j + 1, k + 1), [(j, None)]))                         # gehoert zusammen, ist aber beschaedigt

            def teilen(i, ab, teile):                                           # mehrere Systeme ohne Trennung gelesen
                for bis in range(ab + 1, grenze[k + 1] + 1):
                    if passt(i, ab, bis):
                        t = teile + [(i, (ab, bis))]
                        if bis == grenze[k + 1]:
                            if len(t) > 1:
                                w.append((.1 * (len(t) - 1), (i + 1, k + 1), t))
                        elif i + 1 < J:
                            teilen(i + 1, bis, t)
            teilen(j, grenze[k], [])
    vor = dict.fromkeys(wege, 1e9)
    vor[0, 0] = 0.
    for z in sorted(wege):
        for c, ziel, _ in wege[z]:
            vor[ziel] = min(vor[ziel], vor[z] + c)
    nach = dict.fromkeys(wege, 1e9)
    nach[J, K] = 0.
    for z in sorted(wege, reverse=True):
        for c, ziel, _ in wege[z]:
            nach[z] = min(nach[z], c + nach[ziel])
    da = [set() for _ in range(J)]
    for z in wege:
        for c, ziel, teile in wege[z]:
            if vor[z] + c + nach[ziel] <= vor[J, K] + 1e-6:                    # liegt auf einem besten Weg
                for j, r in teile:
                    da[j].add(r)
    return [next(iter(s)) if len(s) == 1 else None for s in da]


def stimmweise(musicxml, lesen):
    """lesen() je part -> [(takte, stimmen)]"""
    r = X.parse(musicxml, X.XMLParser(target=X.TreeBuilder(insert_comments=True))).getroot()
    teile = r.findall("part")
    aus = []
    for p in teile:
        for x in teile:
            r.remove(x)
        r.append(p)
        aus.append(lesen(io.BytesIO(X.tostring(r))))
        r.remove(p)
        for x in teile:
            r.append(x)
    return aus


def richten(musicxml, systeme, grenzen, lesen, q):
    """grenzen(system, Zahl der Takte) -> [linker Rand, Strich, ...] -> (Takte je gezeichnetem System, leer = nicht sicher; stimmen)"""
    S = stimmweise(musicxml, lesen)
    stimmen = [s for _, st in S for s in st]
    wahl = []
    for T, _ in S:
        anfang = [i for i, t in enumerate(T) if t["neu"] or not i] + [len(T)]

        def passt(j, ab, bis):
            x = grenzen(systeme[j], bis - ab)
            if len(x) != bis - ab + 1:
                return False
            for t, a, b in zip(T[ab:bis], x, x[1:]):
                v = [n[4] for n in t["noten"] if n[4] is not None]
                # ein Takt nur aus Pausen sagt nichts ueber den Ort: deren x setzt homr beliebig
                if v and any(n[2] is not None for n in t["noten"]) and not a - NEBEN * q <= np.median(v) <= b + NEBEN * q:
                    return False
            return True
        wahl.append(zuordnen([b - a for a, b in zip(anfang, anfang[1:])], len(systeme), passt))
    aus = []
    for j, s in enumerate(systeme):
        if not S or any(w[j] is None for w in wahl) or len({w[j][1] - w[j][0] for w in wahl}) != 1:
            aus.append([])
            continue
        G, ab = [], 0
        for (T, st), w in zip(S, wahl):
            for k, t in enumerate(T[w[j][0]:w[j][1]]):
                noten = [(*a[:3], a[3] + ab, *a[4:]) for a in t["noten"]]
                if k == len(G):
                    G.append(dict(t, noten=noten, soll_je=[t["soll"]]))
                    continue
                g = G[k]
                g["noten"] += noten
                g["soll_je"].append(t["soll"])
                g["laenge"] = max(g["laenge"], t["laenge"])
                g["wdh"] += "".join(c for c in t["wdh"] if c not in g["wdh"])
                g["takt"] = g["takt"] or t["takt"]
            ab += len(st)
        for g in G:                                        # hat eine Stimme den Taktwechsel verpasst, gilt die Angabe, die aufgeht
            je = g.pop("soll_je")
            g["soll"] = next((v for v in je if abs(v - g["laenge"]) < 1e-6), je[0])
        # mehr Stimmen als gezeichnete Zeilen: die Gruppierung stimmt nicht
        da = {a[3] for g in G for a in g["noten"] if a[2] is not None}
        aus.append(G if len(s) >= len(stimmen) or len(da) <= len(s) else [])
    return aus, stimmen


def bericht(seiten):
    """seiten = je Seite (Zahl der Systeme, fehlende Nummern ab 1) -> Texte fuer den Nutzer"""
    return [f"Seite {i}" if len(f) == n else f"Seite {i} System {', '.join(map(str, f))}" for i, (n, f) in enumerate(seiten, 1) if f]
