"""Baut l10n/ der Nextcloud-App:   py -3.12 nextcloud-app/l10n_bauen.py [--pruefen]

Quelle ist l10n-quelle/de.json ({englisch: deutsch}); die Texte von player.js und akkorde.js kommen aus dem Programm am PC
(sprachen/de/oberflaeche.json). --pruefen schreibt nichts und meldet auch veraltete l10n-Dateien.
"""
import json
import pathlib
import re
import sys

HIER = pathlib.Path(__file__).resolve().parent
APP = next(HIER.glob("*/appinfo/info.xml")).parent.parent      # ohne festen Namen: die oeffentliche Fassung heisst anders
KENNUNG = re.search(r"<id>(.+?)</id>", (APP / "appinfo/info.xml").read_text("utf-8"))[1]
PC = HIER.parent / "restorer/sprachen/de/oberflaeche.json"
VOM_PC = {"player.js", "akkorde.js"}
PLURAL = "nplurals=2; plural=(n != 1);"
TEXT = r"""('(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")"""
PHP = re.compile(r"(?:->t\(|self::t\(\$l,)\s*" + TEXT)
JS = re.compile(r"(?<![\w.])T\(\s*" + TEXT)
PLATZ = re.compile(r"%(?:\d+\$)?s|\{\w+\}")


def wert(literal):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), literal[1:-1])


def benutzt():
    """(Texte der App, Texte aus player.js/akkorde.js), je {Text: Datei}"""
    eigen, pc = {}, {}
    for p in sorted([*APP.glob("lib/**/*.php"), *APP.glob("templates/*.php"), *APP.glob("js/*.js")]):
        ziel = pc if p.name in VOM_PC else eigen
        for m in (JS if p.suffix == ".js" else PHP).finditer(p.read_text("utf-8")):
            ziel.setdefault(wert(m[1]), p.name)
    return eigen, pc


def katalog():
    """-> (Katalog, Fehler, Hinweise)"""
    de = json.loads((HIER / "l10n-quelle/de.json").read_text("utf-8"))
    vom_pc = json.loads(PC.read_text("utf-8")) if PC.exists() else {}
    eigen, pc = benutzt()
    fehler, hinweise = [], []
    if not PC.exists():
        hinweise.append(f"{PC.name} fehlt noch: die Texte von player.js/akkorde.js bleiben englisch")
    k = dict(de)
    for t, datei in pc.items():
        if t in vom_pc:
            if k.setdefault(t, vom_pc[t]) != vom_pc[t]:
                fehler.append(f"zwei Uebersetzungen fuer {t!r}: App {k[t]!r}, PC {vom_pc[t]!r}")
        elif t not in k:
            (fehler if PC.exists() else hinweise).append(f"{datei}: kein Deutsch fuer {t!r}")
    fehler += [f"{d}: kein Deutsch fuer {t!r}" for t, d in eigen.items() if t not in de]
    fehler += [f"unbenutzt in de.json: {t!r}" for t in de if t not in eigen and t not in pc]
    fehler += [f"Platzhalter ungleich: {t!r} / {d!r}" for t, d in k.items() if sorted(PLATZ.findall(t)) != sorted(PLATZ.findall(d))]
    return dict(sorted(k.items())), fehler, hinweise


def dateien(k):
    als_json = json.dumps({"translations": k, "pluralForm": PLURAL}, ensure_ascii=False, indent=1) + "\n"
    als_js = "OC.L10N.register(\n    %s,\n    %s,\n%s);\n" % (json.dumps(KENNUNG), json.dumps(k, ensure_ascii=False, indent=1), json.dumps(PLURAL))
    return {APP / "l10n" / f"{s}.{art}": t for s in ("de", "de_DE") for art, t in (("json", als_json), ("js", als_js))}


def main(nur_pruefen):
    k, fehler, hinweise = katalog()
    for p, t in dateien(k).items():
        if nur_pruefen:
            if not p.exists() or p.read_text("utf-8") != t:
                fehler.append(f"veraltet: {p.name} (l10n_bauen.py ausfuehren)")
        else:
            p.parent.mkdir(exist_ok=True)
            p.write_text(t, "utf-8", newline="\n")
    print(*hinweise, *fehler, f"{len(k)} Texte, {len(fehler)} Fehler, {len(hinweise)} Hinweise", sep="\n")
    return bool(fehler)


if __name__ == "__main__":
    sys.exit(main("--pruefen" in sys.argv[1:]))
