"""Ist eine Datei schon auf dem Nextcloud-Server angekommen? Gelesen aus einer Kopie des Merkbuchs, das der Nextcloud-Client fuehrt.

Wichtig vor jeder zweiten Aenderung: Aendert sich eine Datei im Inhalt und heisst sie vor dem Abgleich auch noch anders, haelt der Client sie fuer
eine neue Datei. Dann gingen Schlagworte und Freigaben verloren. Also: aendern, abgleichen lassen, umbenennen, abgleichen lassen."""
import os
import shutil
import sqlite3
import time

import konfig as K

_stand = [0.0, {}]


def _lesen():
    # der Notenordner kann selbst der abgeglichene Ordner sein oder irgendwo darin liegen
    wurzel, buch = next((w, max(b, key=lambda p: p.stat().st_mtime)) for w in (K.NOTEN, *K.NOTEN.parents) if (b := list(w.glob(".sync_*.db"))))
    vor = "".join(t + "/" for t in K.NOTEN.relative_to(wurzel).parts)
    ziel = K.TEMP / "abgleich"
    ziel.mkdir(parents=True, exist_ok=True)
    kopie = ziel / "merkbuch.db"
    for _ in range(3):                                                  # der Client haelt die Datei gesperrt, deshalb eine Kopie
        try:
            c = None
            for e in ("", "-wal"):
                q = wurzel / (buch.name + e)
                if q.exists():
                    shutil.copyfile(q, f"{kopie}{e}")
                else:
                    open(f"{kopie}{e}", "wb").close()
            c = sqlite3.connect(kopie)
            return {p[len(vor):].replace("/", "\\"): (m, g) for p, m, g in
                    c.execute("SELECT path,modtime,filesize FROM metadata WHERE substr(path,1,?)=?", (len(vor), vor))}
        except sqlite3.DatabaseError:                                   # mitten im Schreiben kopiert
            time.sleep(1)
        finally:
            if c:
                c.close()
    return {}


def angekommen(pfad, frisch=60):
    """pfad relativ zum Notenordner; im Zweifel nein"""
    if not K.NEXTCLOUD:                                                 # Test oder Ordner ohne Nextcloud
        return True
    if time.time() - _stand[0] > frisch:
        try:
            _stand[1] = _lesen()
        except (OSError, ValueError, StopIteration):
            _stand[1] = {}
        _stand[0] = time.time()
    m = _stand[1].get(pfad)
    try:
        s = os.stat(K.NOTEN / pfad)
    except OSError:
        return False
    return bool(m) and m[1] == s.st_size and abs(m[0] - s.st_mtime) < 2


def erstes(c, stuecke):
    """erstes Stueck, dessen Datei fertig abgeglichen ist, sonst None"""
    for s in stuecke:
        p = c.execute("SELECT pfad FROM datei WHERE stueck=?", (s["id"],)).fetchone()
        if p and angekommen(p[0]):
            return s
    return None
