"""Lesung nach Regeln der Notenschrift pruefen. Aendert nie eine Note; keine Harmonie- oder Stilregeln."""
from collections import Counter
from fractions import Fraction

from sprache import SPRACHE, TONNAMEN, T as text_

from .zusammenfuegen import partitur

# Klaviatur mit 88 Tasten (A2 bis c5); Singstimmen vom tiefen Bass-E bis zum hohen Sopran-C
UMFANG = dict(Voice=(40, 84))
KLAVIER = (21, 108)
# erst ab vier Toenen ist ein sonst gleicher Takt kein Zufall
KEHR_TOENE = 4


def _ton(h):
    return f"{TONNAMEN[h % 12]}{h // 12 - 1}"


def _v(x):
    """Viertel als lesbare Zahl"""
    z = f"{float(x):.3g}"
    return z.replace(".", ",") if SPRACHE == "de" else z


def stimmnamen(namen, T):
    aus = {}
    for p, name in enumerate(namen):
        systeme = sorted({n["system"] for t in T for n in t["teile"][p]["noten"]}) or [1]
        for s in systeme:
            if name == "Voice":
                wort = text_("Singing voice") if "Piano" in namen else text_("Voice")
                t = wort if namen.count("Voice") == 1 else f"{wort} {namen[:p + 1].count('Voice')}"
            elif len(systeme) == 2:
                t = f"{text_('Piano') if name == 'Piano' else name} {text_('right hand') if s == 1 else text_('left hand')}"
            else:
                t = name or f"Part {p + 1}"
            aus[p, s] = t
    return aus


def kurz_erlaubt(wurzel, T, ganz):
    """Takte (Index), die kuerzer als die Taktart sein duerfen: Auftakt, passender Schlusstakt, am Strich geteilter Takt"""
    erlaubt = set()
    auftakt = ganz[0] if T and ganz[0] < T[0]["soll"] else None
    if auftakt is not None:
        erlaubt.add(0)
        if ganz[-1] + auftakt == T[-1]["soll"]:
            erlaubt.add(len(T) - 1)
    parts = [part.findall("measure") for part in wurzel.findall("part")]
    for i in range(len(T) - 1):
        # an Wiederholungs- und Doppelstrichen darf ein Takt geteilt sein
        strich = any(b.find("repeat") is not None or b.findtext("bar-style") == "light-light"
                     for takte in parts for k in (i, i + 1) for b in takte[k].findall("barline")
                     if b.get("location", "right") == ("right" if k == i else "left"))
        if strich and ganz[i] < T[i]["soll"] and ganz[i] + ganz[i + 1] == T[i]["soll"]:
            erlaubt |= {i, i + 1}
    return erlaubt


def hinweise(wurzel, stueck=None):
    namen, T = partitur(wurzel)
    S = stimmnamen(namen, T)
    aus = []

    def melde(t, stimme, art, text):
        aus.append(dict(stueck=stueck, seite=t["seite"], takt=int(t["nr"]), stimme=stimme, art=art, text=text))

    # ---- Taktfuellung: Laenge je Notensystem; einzelne Zweitstimmen duerfen kuerzer sein (Pausen werden oft nicht gedruckt)
    L = []
    for t in T:
        je = {}
        for p, teil in enumerate(t["teile"]):
            for n in teil["noten"]:
                if not (n["vorschlag"] or n["ganzpause"] or n["fuell"]):
                    je[p, n["system"]] = max(je.get((p, n["system"]), 0), n["ab"] + n["dauer"])
        L.append(je)
    ganz = [max(je.values(), default=t["soll"]) for t, je in zip(T, L)]
    erlaubt = kurz_erlaubt(wurzel, T, ganz)
    for i, (t, je) in enumerate(zip(T, L)):
        soll = t["soll"]
        falsch = {k: v for k, v in je.items() if v != soll and not (i in erlaubt and v == ganz[i])}
        if not falsch:
            continue
        if len(je) > 1 and len(falsch) == len(je) and len(set(je.values())) == 1:
            melde(t, "alle", "taktlaenge", text_("All parts have {n} instead of {expected} quarter notes ({time}): check the time signature or note values.", n=_v(ganz[i]), expected=_v(soll), time=t["takt"]))
            continue
        for k, v in sorted(falsch.items()):
            andere = sorted({_v(w) for q, w in je.items() if q != k})
            melde(t, S.get(k, "?"), "takt_zu_voll" if v > soll else "takt_zu_kurz",
                  text_("{n} instead of {expected} quarter notes in {time} time", n=_v(v), expected=_v(soll), time=t["takt"])
                  + (text_("; the other parts have {list}.", list=", ".join(andere)) if andere else "."))

    # ---- Stimmen untereinander: in einer Partitur ohne transponierende Instrumente gelten gleiche Vorzeichen
    alt = None
    for t in T:
        toene = tuple(teil["ton"] for teil in t["teile"])
        if len(set(toene)) > 1 and toene != alt:
            melde(t, "alle", "vorzeichen", text_("From here on, the parts have different key signatures: {list} (circle of fifths).",
                                                 list=", ".join(f"{namen[p]} {int(v):+d}" for p, v in enumerate(toene))))
        alt = toene

    # ---- Haltebogen und Tonumfang
    fluss = {}
    # homr nennt jedes einzelne System "Voice"; nur neben einem Klavier ist es sicher eine Singstimme
    gesang = "Piano" in namen
    zeit = Fraction(0)
    for i, t in enumerate(T):
        for p, teil in enumerate(t["teile"]):
            for n in teil["noten"]:
                if n["hoehe"] is not None and not n["vorschlag"]:
                    fluss.setdefault((p, n["system"]), []).append((zeit + n["ab"], zeit + n["ab"] + n["dauer"], n, t, i))
                if n["hoehe"] is not None:
                    tief, hoch = UMFANG.get(namen[p], KLAVIER) if gesang else KLAVIER
                    if not tief <= n["hoehe"] <= hoch:
                        melde(t, S[p, n["system"]], "tonumfang", text_("Note {note} is outside {low} to {high}.", note=_ton(n["hoehe"]), low=_ton(tief), high=_ton(hoch)))
        zeit += ganz[i]
    for k, F in fluss.items():
        # Ende der Zweitstimme im Takt: was dort endet, bindet ueber den Taktstrich, auch wenn der Takt nicht aufgeht
        letzte = {}
        for ab, bis, n, _, i in F:
            letzte[i, n["stimme"]] = max(letzte.get((i, n["stimme"]), 0), bis)
        halt = [(ab, n, i) for ab, _, n, _, i in F if n["halt"]]
        gefunden, offen = set(), []
        for ab, bis, n, t, i in F:
            if not n["bindet"]:
                continue
            ziel = [m for a, m, j in halt if m["hoehe"] == n["hoehe"] and (a == bis or j == i + 1 and not m["ab"] and bis == letzte[i, n["stimme"]])]
            gefunden.update(id(m) for m in ziel)
            if not ziel:
                offen.append((n, t))
        for n, t in offen:
            melde(t, S[k], "haltebogen", text_("Weak hint: the tie from {note} does not end on the same note (possibly a slur).", note=_ton(n["hoehe"])))
        for _, _, n, t, _ in F:
            if n["halt"] and id(n) not in gefunden:
                melde(t, S[k], "haltebogen", text_("Weak hint: the tie to {note} does not start on the same note (possibly a slur).", note=_ton(n["hoehe"])))

    # ---- kehrende Stellen: Takt weicht in genau einem Ton von einer mindestens zweimal vorkommenden Gestalt ab
    for k, name in S.items():
        gestalt = {}
        for i, t in enumerate(T):
            g = tuple(sorted((n["ab"], n["dauer"], n["hoehe"]) for n in t["teile"][k[0]]["noten"]
                             if n["system"] == k[1] and n["hoehe"] is not None and not n["vorschlag"]))
            if len(g) >= KEHR_TOENE:
                gestalt[i] = g
        oft = Counter(gestalt.values())
        je_rhythmus = {}
        for g, n in oft.items():
            if n > 1:
                je_rhythmus.setdefault(tuple(x[:2] for x in g), []).append(g)
        for i, g in gestalt.items():
            if oft[g] > 1:
                continue
            for muster in je_rhythmus.get(tuple(x[:2] for x in g), []):
                anders = [(a, b) for a, b in zip(g, muster) if a != b]
                if len(anders) == 1:
                    wo = ", ".join(T[j]["nr"] for j, x in gestalt.items() if x == muster)
                    melde(T[i], name, "abweichung", text_("Like bar {bars}, but {note} instead of {other}.", bars=wo, note=_ton(anders[0][0][2]), other=_ton(anders[0][1][2])))
                    break
    return sorted(aus, key=lambda h: (h["takt"], h["stimme"], h["art"]))
