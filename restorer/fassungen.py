"""Dasselbe Stueck, auch in anderer Tonart, und Leseabweichungen zwischen beiden Fassungen. Liest nur, aendert nie etwas.

Verglichen werden Tonhoehen (nicht Vorzeichen). Ausgerichtet wird ueber (Tonschritt, Notenwert): das ist von der Tonart unabhaengig.
Danach bekommt jedes Notenpaar seinen Abstand b - a in Halbtoenen; gleiche Abstaende in Folge sind ein Abschnitt (Rueckung = neuer Abschnitt).
Stueck = abdruck-dict (st, sl, vorz) oder dict(kopf=abdruck, ende=abdruck|None), siehe stueck().

Aufruf:  python fassungen.py <bestand.db> <ausgabe.json>   (Datenbank wird nur lesend geoeffnet)
         python fassungen.py <bestand.db> <nr_a> <nr_b>"""
import json
import sys
import time
from collections import Counter, defaultdict
from difflib import SequenceMatcher

import abdruck as A
import konfig as K
from sprache import TONNAMEN as NAMEN, T

LAUF = 8          # so viele Noten (rund zwei Takte) mit gleichem neuem Abstand erst sind eine Rueckung, weniger sind Einzelstellen
EINTOENIG = .5     # besteht eine Stimme zur Haelfte aus demselben Schritt (Tonwiederholung, Begleitfigur), passt sie zu allem
# gemessen am Bestand (Stand-Datei): bekannte Duplikate / zufaellige Paare
SICHER = .80       # Mittel aller Stimmen am Anfang fuer "dasselbe Stueck"
FREMD = .35        # darunter anderes Stueck; zufaellige Paare bleiben darunter
MELODIE = .85      # eine Stimme passt so gut, der Rest nicht: anderes Arrangement
GRAMM = 6          # Tonschritte je Suchmerkmal
OHNE_PARTNER = .25  # eine von hoechstens vier Chorstimmen; darunter meist ein vom Lesen abgetrenntes System
HAEUFIG = 40       # Merkmale aus mehr Stuecken (Tonleitern, Dreiklaenge) unterscheiden nichts


def _mod(d):
    """Abstand ohne Oktaven, -5..+6 (Tenorschluessel und 8va sind keine andere Tonart)"""
    return (d + 5) % 12 - 5


def _teile(s):
    return s if "kopf" in s else dict(kopf=s, ende=None)


def _tokens(st):
    return [(st[i] - st[i - 2], st[i + 1]) for i in range(2, len(st), 2)]


def _eintoenig(st):
    t = _tokens(st)
    return bool(t) and Counter(t).most_common(1)[0][1] > EINTOENIG * len(t)


def _paare(a, b):
    """zugeordnete Notenpaare [(i, j)] zweier Stimmen"""
    ta, tb = _tokens(a), _tokens(b)
    r = {}
    ops = SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes()     # autojunk wuerfe haeufige Schritte weg
    for gleich in (True, False):
        for art, i1, i2, j1, j2 in ops:
            # gleich lange Luecken Note fuer Note: ein einzelner falscher Ton aendert zwei Schritte und fiele sonst ganz heraus
            if (art == "equal") == gleich and (gleich or art == "replace" and i2 - i1 == j2 - j1):
                for k in range(i2 - i1 + 1):
                    r.setdefault(i1 + k, j1 + k)
    out, letzt = [], -1
    for i in sorted(r):
        if r[i] > letzt:
            out.append((i, r[i]))
            letzt = r[i]
    return out


def _stimme(a, b):
    """-> Ergebnis fuer ein Stimmenpaar oder None, wenn nichts zuzuordnen ist"""
    p = _paare(a, b)
    if not p:
        return None
    d = [b[2 * j] - a[2 * i] for i, j in p]
    laeufe = []                                                          # [abstand, von, bis] in p
    for k, x in enumerate(d):
        if laeufe and laeufe[-1][0] == _mod(x):
            laeufe[-1][2] = k + 1
        else:
            laeufe.append([_mod(x), k, k + 1])
    fest = [l for l in laeufe if l[2] - l[1] >= LAUF] or [[Counter(map(_mod, d)).most_common(1)[0][0], 0, len(p)]]
    ab = []
    for l in fest:
        if ab and ab[-1][0] == l[0]:
            ab[-1][2] = l[2]
        else:
            ab.append(list(l))
    ab[0][1], ab[-1][2] = 0, len(p)
    for x, y in zip(ab, ab[1:]):                                          # Grenze dorthin, wo der neue Abstand beginnt
        x[2] = y[1]
    # Seitenumbrueche verschieden: nur den gemeinsamen Bereich werten, sonst saehe alles falsch aus
    spanne_a, spanne_b = p[-1][0] - p[0][0] + 1, p[-1][1] - p[0][1] + 1
    gut, abschnitte = 0, []
    for m, von, bis in ab:
        g = sum(_mod(x) == m for x in d[von:bis])
        gut += g
        oktave = Counter(x for x in d[von:bis] if _mod(x) == m).most_common(1)
        abschnitte.append(dict(abstand=m, halbtoene=oktave[0][0] if oktave else m, von=p[von][0] + 1, bis=p[bis - 1][0] + 1,
                               passend=g, anteil=g / (bis - von)))
    anteil = 2 * gut / (spanne_a + spanne_b)
    deckung = min(spanne_a, spanne_b) / min(len(a) // 2, len(b) // 2)
    haupt = max(abschnitte, key=lambda x: x["passend"])
    return dict(abstand=haupt["abstand"], anteil=anteil * min(1, 2 * deckung), passend=gut, noten=min(spanne_a, spanne_b),
                abschnitte=abschnitte, paare=p, d=d)


def _teil(x, y):
    """Stimmen ohne Ueberkreuzung zuordnen -> dict(stimmen=[(na, nb, ergebnis)]) oder None"""
    na, nb = len(x["st"]), len(y["st"])
    if na > nb:
        r = _teil(y, x)
        if r:                                                             # Richtung zurueckdrehen: Abstand immer b - a
            r["stimmen"] = [(j, i, _stimme(x["st"][j], y["st"][i])) for i, j, _ in r["stimmen"]]
            r["stimmen"] = [t for t in r["stimmen"] if t[2]]
        return r
    if not na:
        return None
    S = {(i, j): _stimme(x["st"][i], y["st"][j]) for i in range(na) for j in range(i, nb - na + i + 1)}
    best = [[(-1, [])] * (nb + 1) for _ in range(na + 1)]
    best[0] = [(0, [])] * (nb + 1)
    for i in range(1, na + 1):
        for j in range(i, nb - na + i + 1):
            w, l = best[i - 1][j - 1]
            e = S[i - 1, j - 1]
            best[i][j] = max((w + (e["anteil"] * e["passend"] if e else 0), l + [(i - 1, j - 1)]), best[i][j - 1], key=lambda t: t[0])
    return dict(stimmen=[(i, j, S[i, j]) for i, j in best[na][nb][1] if S[i, j]])


def _summe(teil, x, y):
    """Kennzahlen eines Teils (Anfang oder Schluss); kurze und eintoenige Stimmen entscheiden nicht mit"""
    s = [(i, j, e) for i, j, e in teil["stimmen"]
         if min(len(x["st"][i]), len(y["st"][j])) >= 12 and not (_eintoenig(x["st"][i]) or _eintoenig(y["st"][j]))]
    if not s:
        return None
    gew = Counter()
    for _, _, e in s:
        gew[e["abstand"]] += e["passend"]
    d = gew.most_common(1)[0][0]
    n = sum(e["noten"] for _, _, e in s)
    # eine Stimme mit anderem Abstand passt nicht zu dieser Transposition
    w = [(e["anteil"] if e["abstand"] == d else 0, e["noten"]) for _, _, e in s]
    return dict(abstand=d, mittel=sum(a * g for a, g in w) / n, schwach=min(a for a, _ in w), bester=max(a for a, _ in w),
                noten=n, stimmen=len(s), einig=all(e["abstand"] == d for _, _, e in s if e["anteil"] >= K.VERSCHIEDEN))


def abstand(a, b):
    """-> dict(abstand, anteil, noten, abschnitte, stellen, teile); abstand = Halbtoene b - a am Anfang (ohne Oktaven) oder None"""
    a, b = _teile(a), _teile(b)
    teile, abschnitte, stellen = {}, [], []
    for name in ("kopf", "ende"):
        x, y = a[name], b[name]
        if not x or not y:
            continue
        t = _teil(x, y)
        if not t:
            continue
        t["summe"] = _summe(t, x, y)
        teile[name] = t
        for i, j, e in t["stimmen"]:
            abschnitte += [dict(s, teil=name, stimme_a=i + 1, stimme_b=j + 1) for s in e["abschnitte"]]
            stellen += _stellen(name, i, j, e, x["st"][i], y["st"][j])
    s = (teile.get("kopf") or {}).get("summe")
    return dict(abstand=s and s["abstand"], anteil=s["mittel"] if s else 0, noten=s["noten"] if s else 0,
                abschnitte=abschnitte, stellen=stellen, teile=teile)


def _stellen(teil, i, j, e, x, y):
    """einzelne Noten, die aus dem Abstand fallen: beide Nachbarn passen genau, nur in gut passenden Stimmen"""
    if e["anteil"] < K.GLEICH:
        return []
    r, p, d = [], e["paare"], e["d"]
    for k in range(1, len(p) - 1):
        # reine Oktavabweichungen nicht: dieselbe Note, "D statt D" hilft niemandem
        if d[k - 1] == d[k + 1] and (d[k] - d[k - 1]) % 12 and all(p[k][q] - p[k - 1][q] == 1 == p[k + 1][q] - p[k][q] for q in (0, 1)):
            ia, ib = p[k]
            r.append(dict(teil=teil, stimme_a=i + 1, stimme_b=j + 1, note_a=ia + 1, note_b=ib + 1,
                          ton_a=x[2 * ia], ton_b=y[2 * ib], erwartet_b=x[2 * ia] + d[k - 1]))
    return r


def _ohne_gegenstueck(a, b, teil):
    """Anteil der Noten am Anfang, die in einer Stimme ohne Partner stehen (je Seite, der groessere zaehlt)"""
    r = []
    for k, s in enumerate((a["kopf"], b["kopf"])):
        dabei = {x[k] for x in teil["stimmen"]}
        frei = sum(len(v) // 2 for i, v in enumerate(s["st"]) if i not in dabei and len(v) // 2 >= K.MIN_NOTEN and not _eintoenig(v))
        r.append(frei / max(1, sum(len(v) // 2 for v in s["st"])))
    return max(r)


def _vorzeichen_passen(a, b, d):
    """Quintenzirkel: eine Transposition um d Halbtoene verschiebt die Vorzeichen um 7 d (mod 12)"""
    va, vb = a["kopf"].get("vorz"), b["kopf"].get("vorz")
    return va is None or vb is None or (7 * (vb - va) - d) % 12 == 0


def intervall(d):
    """"einen Halbton höher" usw. fuer 1 bis 6 Halbtoene"""
    hoch = [T("a semitone higher"), T("a whole tone higher"), T("a minor third higher"), T("a major third higher"), T("a fourth higher"), T("a tritone higher")]
    tief = [T("a semitone lower"), T("a whole tone lower"), T("a minor third lower"), T("a major third lower"), T("a fourth lower"), T("a tritone lower")]
    return (hoch if d > 0 else tief)[abs(d) - 1]


def art(a, b, erg=None):
    """-> (art, deutscher Satz)"""
    a, b = _teile(a), _teile(b)
    erg = erg or abstand(a, b)
    k = (erg["teile"].get("kopf") or {}).get("summe")
    e = (erg["teile"].get("ende") or {}).get("summe")
    if not k or k["noten"] < K.MIN_NOTEN:
        return "unklar", T("Too few meaningful notes were read to compare.")
    d, m = k["abstand"], k["mittel"]
    p = T("{n}%", n=f"{100 * m:.0f}")
    if m < FREMD and k["bester"] < MELODIE:
        return "anderes Stück", T("The note sequences have little in common (only {share} match).", share=p)
    if m < SICHER or k["schwach"] < K.VERSCHIEDEN or not k["einig"]:
        if k["bester"] >= MELODIE and k["stimmen"] > 1:
            v = " " + T("The matching part is {interval}.", interval=intervall(d)) if d else ""
            return "anderes Arrangement", T("One part matches, others do not (average {share}).", share=p) + v
        return "unklar", T("The music matches only partly (average {share}).", share=p)
    # eine ganze Stimme ohne Gegenstueck: gleiche Melodie, aber anderer Satz
    if _ohne_gegenstueck(a, b, erg["teile"]["kopf"]) >= OHNE_PARTNER:
        v = " " + T("The matching parts are {interval}.", interval=intervall(d)) if d else ""
        return "anderes Arrangement", T("The shared parts match ({share}), but one version has additional parts.", share=p) + v
    # nur ein Stimmenpaar traegt das Urteil: dann so streng wie beim Duplikatvergleich
    if k["stimmen"] == 1 and m < K.GLEICH:
        return "unklar", T("Only one part is comparable and it does not match reliably enough ({share}).", share=p)
    r = ""
    if e and e["noten"] >= K.MIN_NOTEN and e["bester"] < K.VERSCHIEDEN:
        # Schlussseiten weichen oft ab (anderer Umbruch, Anhang, Kuerzung). Nur ein deutlicher Anfang traegt dann allein,
        # und nicht bei sehr verschiedener Laenge: ein Liederheft beginnt wie sein erstes Lied.
        na, nb = a.get("seiten") or 1, b.get("seiten") or 1
        # beide muessen auch vorn gemeinsam beginnen: zwei Stuecke eines Hefts teilen sich sonst eine gescannte Seite
        vorn = all(max(x["paare"][0]) < LAUF for _, _, x in erg["teile"]["kopf"]["stimmen"] if x["anteil"] >= K.GLEICH)
        if not (vorn and m >= K.GLEICH and k["stimmen"] > 1 and k["noten"] >= 4 * K.MIN_NOTEN and max(na, nb) < 2 * min(na, nb)):
            return "unklar", T("The beginning matches ({share}), the end does not.", share=p)
        r = " " + T("The end differs (different page breaks, an appendix or a cut).")
    if e and e["noten"] >= K.MIN_NOTEN and e["mittel"] >= SICHER and e["abstand"] != d:
        x = _mod(e["abstand"] - d)
        r += " " + (T("At the end the interval differs ({n} semitone, a key change in only one version).", n=f"{x:+d}") if abs(x) == 1
                    else T("At the end the interval differs ({n} semitones, a key change in only one version).", n=f"{x:+d}"))
    # Rueckung schon auf den ersten Seiten: nur aus gut passenden Stimmen ablesen
    for _, _, x in erg["teile"]["kopf"]["stimmen"]:
        if x["anteil"] >= K.GLEICH and len(x["abschnitte"]) > 1:
            s = x["abschnitte"][1]
            y = _mod(s["abstand"] - d)
            r += " " + (T("From note {note} the interval differs ({n} semitone, a key change in only one version).", note=s["von"], n=f"{y:+d}") if abs(y) == 1
                        else T("From note {note} the interval differs ({n} semitones, a key change in only one version).", note=s["von"], n=f"{y:+d}"))
            break
    if d == 0:
        return "gleiche Tonart", T("The same music in the same key ({share} match).", share=p) + r
    if not _vorzeichen_passen(a, b, d):
        return "unklar", (T("The music matches when shifted by {n} semitone ({share}), but the key signatures do not fit.", n=f"{d:+d}", share=p) if abs(d) == 1
                          else T("The music matches when shifted by {n} semitones ({share}), but the key signatures do not fit.", n=f"{d:+d}", share=p))
    return "andere Tonart", T("The same music, the second version is {interval} ({share} match).", interval=intervall(d), share=p) + r


def abweichungen(a, b, erg=None):
    """einzelne abweichende Noten als Kandidaten fuer Lesefehler; nur melden. Ohne sicheres Urteil: nichts."""
    erg = erg or abstand(a, b)
    if art(a, b, erg)[0] not in ("gleiche Tonart", "andere Tonart"):
        return []
    return [dict(s, text=T("{where}, system {system}, note {note}: A {a}, B {b} instead of {expected}", where=T("Beginning") if s["teil"] == "kopf" else T("Last pages"),
                           system=s["stimme_a"], note=s["note_a"], a=NAMEN[s["ton_a"] % 12], b=NAMEN[s["ton_b"] % 12], expected=NAMEN[s["erwartet_b"] % 12]))
            for s in erg["stellen"]]


# ---- Bestand (nur lesen) ----------------------------------------------------

def stueck(c, nr):
    """-> dict(kopf, ende, seiten) aus den gelesenen Seiten oder None"""
    n = c.execute("SELECT seiten FROM stueck WHERE id=?", (nr,)).fetchone()
    r = c.execute("SELECT rolle,abdruck FROM seite WHERE stueck=? AND abdruck IS NOT NULL ORDER BY nr", (nr,)).fetchall()
    kopf = [A.laden(t) for rolle, t in r if "kopf" in (rolle or "")]
    if not kopf:
        return None
    ende = next((A.laden(t) for rolle, t in r if "ende" in (rolle or "")), None)
    zwei = A.zusammen(kopf[0], kopf[1] if len(kopf) > 1 else None)
    return dict(kopf=dict(zwei, vorz=kopf[0].get("vorz")) if zwei else kopf[0], ende=ende, seiten=n and n[0])      # zusammen() verliert die Vorzeichen


def merkmale(s):
    """Folgen von GRAMM Tonschritten mit Notenwerten je Stimme; Oktaven und Tonart fallen heraus"""
    r = set()
    for st in _teile(s)["kopf"]["st"]:
        t = _tokens(st)
        for i in range(len(t) - GRAMM + 1):
            g = tuple(t[i:i + GRAMM])
            if len({x for x, _ in g}) >= 3:
                r.add(g)
    return r


def paare_suchen(m, haeufig=HAEUFIG):
    """{nr: merkmale} -> Kandidatenpaare; ueber ein Verzeichnis, nicht alle gegen alle"""
    von = defaultdict(list)
    for s in sorted(m):
        for g in m[s]:
            von[g].append(s)
    z, zahl = Counter(), Counter()
    for l in von.values():
        if len(l) <= haeufig:
            zahl.update(l)
            z.update((x, y) for i, x in enumerate(l) for y in l[i + 1:])
    return {p for p, n in z.items() if n >= 5 and n >= .10 * min(zahl[p[0]], zahl[p[1]])}


def laden(c):
    """alle vergleichbaren Stuecke -> {nr: stueck}; verschobene und aufbereitete Fassungen nicht"""
    nrn = c.execute("SELECT id FROM stueck WHERE status='gelesen' AND instr(coalesce(titel,''),'(aufbereitet)')=0").fetchall()
    return {n: s for (n,) in nrn if (s := stueck(c, n))}


def kandidaten(c, stuecke=None):
    """-> Menge von Paaren (a, b), a < b"""
    stuecke = stuecke or laden(c)
    return paare_suchen({n: merkmale(s) for n, s in stuecke.items()})


def speichern(c, pruefe=lambda: None):
    s = laden(c)
    zeilen = []
    for x, y in sorted(kandidaten(c, s)):
        pruefe()
        e = abstand(s[x], s[y])
        u, grund = art(s[x], s[y], e)
        # auch Liedblatt gegen Chorsatz in anderer Tonart: fuer den Nutzer dasselbe Stueck
        if u == "andere Tonart" or u == "anderes Arrangement" and e["abstand"] and grund.startswith(T("The shared parts match ({share}), but one version has additional parts.").split("{share}")[0]):
            zeilen.append((x, y, e["abstand"], grund, json.dumps(abweichungen(s[x], s[y], e), ensure_ascii=False), time.time()))
    with c:
        c.execute("DELETE FROM tonart")
        c.executemany("INSERT INTO tonart VALUES(?,?,?,?,?,?)", zeilen)


def main(argv):
    import sqlite3
    from pathlib import Path
    c = sqlite3.connect(Path(argv[0]).resolve().as_uri() + "?mode=ro", uri=True)
    if len(argv) == 3 and argv[1].isdigit():
        a, b = (stueck(c, int(x)) for x in argv[1:])
        print(*art(a, b), sep=": ")
        print(*(x["text"] for x in abweichungen(a, b)), sep="\n")
        return
    t = time.time()
    s = laden(c)
    k = sorted(kandidaten(c, s))
    t1 = time.time()
    r = []
    for x, y in k:
        e = abstand(s[x], s[y])
        u, grund = art(s[x], s[y], e)
        kopf = (e["teile"].get("kopf") or {}).get("summe") or {}
        r.append(dict(a=x, b=y, art=u, grund=grund, abstand=e["abstand"], mittel=round(e["anteil"], 3), noten=e["noten"],
                      schwach=round(kopf.get("schwach", 0), 3), abweichungen=abweichungen(s[x], s[y], e)))
    aus = dict(stuecke=len(s), kandidaten=len(k), sek_vorauswahl=round(t1 - t, 1), sek_vergleich=round(time.time() - t1, 1), paare=r)
    Path(argv[1]).write_text(json.dumps(aus, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in aus.items() if k != "paare"}, Counter(p["art"] for p in r))


if __name__ == "__main__":
    main(sys.argv[1:])
