"""Entscheidungen des Menschen ausfuehren. Es wird nur verschoben (nach Noten/_Duplicates), nie geloescht oder ueberschrieben."""
import os
import time

import db
import kennung
import konfig as K
from sprache import T


def _frei(ziel):
    n, basis = 1, ziel
    while ziel.exists():
        ziel = basis.with_name(f"{basis.stem} ({n}){basis.suffix}")
        n += 1
    return ziel


def entscheiden(c, paar, was):
    if was not in ("a", "b", "beide", "verschieden"):
        raise ValueError(T("Unknown decision"))
    c.execute("BEGIN IMMEDIATE")
    getan = []
    try:
        p = c.execute("SELECT * FROM paar WHERE id=?", (paar,)).fetchone()
        if p is None:
            raise ValueError(T("This pair no longer exists."))
        if p["entscheidung"]:
            raise ValueError(T("A decision on this pair has already been made."))
        text = {"beide": T("Both versions stay."), "verschieden": T("Marked as different, both stay.")}.get(was)
        if was in "ab":
            bleibt, weg = (p["a"], p["b"]) if was == "a" else (p["b"], p["a"])
            sb, sw = (c.execute("SELECT * FROM stueck WHERE id=?", (x,)).fetchone() for x in (bleibt, weg))
            fb, fw = ([r[0] for r in c.execute("SELECT pfad FROM datei WHERE stueck=? ORDER BY nr", (x,))] for x in (bleibt, weg))
            if not fb or not all((K.NOTEN / f).is_file() for f in fb):
                raise ValueError(T("The version to keep is gone. Nothing was moved."))
            if not fw or not all((K.NOTEN / f).is_file() for f in fw):
                raise ValueError(T("The other version is gone. There is nothing to move."))
            c.execute("UPDATE stueck SET status='verschoben' WHERE id=?", (weg,))
            c.execute("DELETE FROM datei WHERE stueck=?", (weg,))
            kennung.merken(c, sw["sha1"], bleibt, "aussortiert")
            c.execute("DELETE FROM paar WHERE (a=? OR b=?) AND id<>? AND entscheidung IS NULL", (weg, weg, paar))
            for f in fw:
                ziel = _frei(K.NOTEN / K.DUPLIKATE / f)
                ziel.parent.mkdir(parents=True, exist_ok=True)
                os.rename(K.NOTEN / f, ziel)
                getan.append((K.NOTEN / f, ziel))
                c.execute("INSERT INTO verschoben(paar,stueck,von,nach,am) VALUES(?,?,?,?,?)",
                          (paar, weg, f, str(ziel.relative_to(K.NOTEN)), time.time()))
            text = T("“{title}” stays in {folder}. The other version is now in {target}.", title=sb["titel"], folder=sb["ordner"] or T("Sheet music"), target=f"{K.DUPLIKATE}\\{sw['ordner']}")
        c.execute("UPDATE paar SET entscheidung=?,entschieden=?,ki_status=CASE ki_status WHEN 'wartet' THEN NULL ELSE ki_status END WHERE id=?",
                  (was, time.time(), paar))
        c.commit()
    except Exception as e:
        c.rollback()
        for von, nach in reversed(getan):
            os.rename(nach, von)
        if isinstance(e, OSError):
            raise ValueError(T("Moving failed, everything is as before: {error}", error=e)) from e
        raise
    db.ereignis(c, "entschieden", text)
    return text


def rueckgaengig(c, paar):
    c.execute("BEGIN IMMEDIATE")
    getan = []
    try:
        p = c.execute("SELECT * FROM paar WHERE id=?", (paar,)).fetchone()
        if p is None or not p["entscheidung"]:
            raise ValueError(T("There is nothing to undo here."))
        l = c.execute("SELECT * FROM verschoben WHERE paar=? AND zurueck IS NULL ORDER BY id", (paar,)).fetchall()
        for v in l:
            if not (K.NOTEN / v["nach"]).is_file():
                raise ValueError(T("The file {file} is gone.", file=v["nach"]))
            if (K.NOTEN / v["von"]).exists():
                raise ValueError(T("There is already a file at the old location again: {file}", file=v["von"]))
        for nr, v in enumerate(l, 1):
            von, nach = K.NOTEN / v["von"], K.NOTEN / v["nach"]
            von.parent.mkdir(parents=True, exist_ok=True)
            os.rename(nach, von)
            getan.append((nach, von))
            s = von.stat()
            c.execute("INSERT OR REPLACE INTO datei VALUES(?,?,?,?,?,NULL)", (v["von"], v["stueck"], nr, s.st_size, s.st_mtime))
            c.execute("UPDATE verschoben SET zurueck=? WHERE id=?", (time.time(), v["id"]))
        c.execute("UPDATE komplett SET gesperrt=1,auto=0 WHERE paar=?", (paar,))
        if l:
            c.execute("DELETE FROM kennung WHERE was='aussortiert' AND sha1=(SELECT sha1 FROM stueck WHERE id=?)", (l[0]["stueck"],))
        if l:
            c.execute("UPDATE stueck SET status=CASE WHEN gelesen IS NULL THEN 'offen' ELSE 'gelesen' END WHERE id=?", (l[0]["stueck"],))
        c.execute("UPDATE paar SET entscheidung=NULL,entschieden=NULL,ki_status=CASE WHEN urteil='grenzfall' AND ki_status IS NULL THEN 'wartet' ELSE ki_status END WHERE id=?", (paar,))
        c.commit()
    except Exception as e:
        c.rollback()
        for nach, von in reversed(getan):
            os.rename(von, nach)
        if isinstance(e, OSError):
            raise ValueError(T("Restoring failed, everything is as before: {error}", error=e)) from e
        raise
    if l:                                                               # Paare mit Dritten sind beim Verschieben weggefallen
        db.setze(c, "neu_vergleichen", sorted(set(db.hole(c, "neu_vergleichen", []) + [l[0]["stueck"]])))
    db.ereignis(c, "rueckgaengig", T("Pair {pair}: decision undone", pair=paar))
    return T("Undone, the files are back where they were.") if l else T("Undone.")
