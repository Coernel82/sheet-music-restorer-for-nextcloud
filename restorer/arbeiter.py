"""Arbeitsprozess: haelt den Bestand aktuell, liest Noten im Leerlauf und vergleicht jedes gelesene Stueck sofort mit allen anderen.
Start: pythonw arbeiter.py   (laeuft nur einmal, zweiter Start endet sofort)"""
import ctypes
import json
import logging
import logging.handlers
import msvcrt
import os
import queue
import sqlite3
import subprocess
import sys
import threading
import time

import cv2

import ausfuhr
import auswahl
import bestand
import bild
import db
import fassungen
import fortschritt
import kennung
import ki
import komplett
import tausch
import titelki
import umbenennen
import zuschnitt
import konfig as K
from sprache import T
import leerlauf
import lieder
import notenprobe
import texte
import vergleich
from aufbereitung import spielquelle

log = logging.getLogger("arbeiter")


class Unterbrochen(Exception):
    pass


class Omr:
    """steuert omr_dienst.py; der Prozess belegt die Grafikkarte nur, solange gelesen wird"""

    def __init__(self):
        self.p = self.q = None

    def an(self, warte):
        if self.p and self.p.poll() is None:
            return
        self.logdatei = open(K.DB.parent / "omr.log", "wb")
        self.p = subprocess.Popen([sys.executable.replace("pythonw", "python"), str(K.HIER / "omr_dienst.py")], cwd=K.HIER, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.logdatei, text=True, encoding="utf-8",
                                  creationflags=subprocess.CREATE_NO_WINDOW | subprocess.IDLE_PRIORITY_CLASS)
        self.q = queue.Queue()
        threading.Thread(target=lambda p, q: [q.put(z) for z in p.stdout] + [q.put(None)], args=(self.p, self.q), daemon=True).start()
        r = self._antwort(warte, 600)
        if not r.get("gpu"):
            log.warning("homr laeuft ohne Grafikkarte")

    def _antwort(self, warte, frist):
        uhr = time.time()
        ende = uhr + frist
        while True:
            jetzt = time.time()
            if jetzt - uhr > 60:                                         # PC war im Standby: das ist keine Wartezeit
                ende += jetzt - uhr
            uhr = jetzt
            if jetzt >= ende:
                break
            try:
                z = self.q.get(timeout=1)
            except queue.Empty:
                try:
                    warte()
                except Unterbrochen:
                    self.aus()
                    raise
                continue
            if z is None:
                self.aus()
                raise RuntimeError(T("Music recognition crashed (see omr.log)"))
            return json.loads(z)
        self.aus()
        raise TimeoutError(T("Music recognition is not responding"))

    def lesen(self, pfad, warte):
        self.an(warte)
        self.p.stdin.write(json.dumps(str(pfad)) + "\n")
        self.p.stdin.flush()
        return self._antwort(warte, 900)                                 # auf einer CPU dauert es laenger

    def aus(self):
        if self.p:
            if self.p.poll() is None:
                self.p.kill()
                self.p.wait(10)
            self.p = None
            self.logdatei.close()


class Arbeiter:
    def __init__(self):
        self.c = db.verbinden()
        zuschnitt.aufraeumen(self.c)
        tausch.aufraeumen(self.c)
        kennung.nachtragen(self.c)
        self.omr, self.index = Omr(), None
        self.lauf = dict(pid=os.getpid())
        self.t_inventur = self.t_puls = self.t_cpu = 0
        self.modell, self.fragen = None, 0                                # gerade geladenes Ollama-Modell, Anfragen seit dem Laden
        self.modelle_da, self.text_fehler, self.t_text_sperre = None, 0, 0
        self.probe_dran = False
        self.jetzt = None                                                 # (Art, Nummer), woran dieser Schritt arbeitet
        self.t_probe = 0                                              # Ende der letzten Runde Notenproben
        self.auf, self.t_auf = None, 0                                    # Nebenprozess: Aufbereitung der Scans

    # ---- Zustand -------------------------------------------------------
    def melde(self, phase, grund="", stueck=None, titel=None, seite=None):
        neu = (phase, stueck, seite)
        if neu != (self.lauf.get("phase"), self.lauf.get("stueck"), self.lauf.get("seite")):
            self.lauf["seit"] = time.time()
        self.lauf.update(phase=phase, grund=grund, stueck=stueck, titel=titel, seite=seite)
        self.puls(True)

    def puls(self, sofort=False):
        if sofort or time.time() - self.t_puls > 5:
            self.t_puls = time.time()
            self.lauf["herzschlag"] = self.t_puls
            db.setze(self.c, "lauf", self.lauf)
            self.aufbereiter()

    def aufbereiter(self):
        """haelt die Aufbereitung am Laufen, solange sie eingeschaltet ist; sie beendet sich selbst, wenn dieser Prozess endet"""
        if time.time() - self.t_auf < 60 or self.auf and self.auf.poll() is None or not db.hole(self.c, "aufbereiten", False):
            return
        self.t_auf = time.time()
        skript = K.HIER / "aufbereitung" / "aufbereiter.py"
        self.auf = subprocess.Popen([sys.executable.replace("pythonw", "python"), str(skript), str(os.getpid())], cwd=skript.parent,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW | subprocess.IDLE_PRIORITY_CLASS)

    def modus(self):
        return (db.hole(self.c, "steuerung") or {}).get("modus", "auto")

    def pruefe(self):
        """waehrend langer Schritte, etwa jede Sekunde: Zahl der CPUs anpassen; bei Pause sofort abbrechen"""
        self.drosseln()
        self.puls()
        g = leerlauf.sperre(self.modus(), True)
        if g:
            raise Unterbrochen(g)

    def drosseln(self):
        """eine CPU, solange der PC benutzt wird, sonst alle"""
        g = leerlauf.gedrosselt(self.modus())
        if g != self.lauf.get("gedrosselt", "") or time.time() - self.t_cpu > 5:   # regelmaessig: Ollama startet eigene Prozesse
            self.t_cpu = time.time()
            leerlauf.cpus_setzen(bool(g))
        if g != self.lauf.get("gedrosselt", ""):
            self.lauf.update(gedrosselt=g, cpus=1 if g else os.cpu_count())
            self.puls(True)

    def alles_aus(self):
        self.omr.aus()
        if self.modell:
            texte.entladen(self.modell)
            self.modell = None

    # ---- Lesen ---------------------------------------------------------
    def naechste_seite(self, s):
        """-> naechste zu lesende Seite oder None. Kopf = erste zwei Seiten mit Noten, dazu die letzte mit Noten"""
        da = {r["nr"]: r["status"] for r in self.c.execute("SELECT nr,status FROM seite WHERE stueck=?", (s["id"],))}
        n, kopf = s["seiten"], 0
        for nr in range(1, min(n, 14 if s["sammelband"] else 5) + 1):
            if nr not in da:
                return nr
            kopf += da[nr] == "fertig"
            if kopf == 2:
                break
        for nr in range(n, max(0, n - (4 if s["sammelband"] else 3)), -1):
            if nr not in da:
                return nr
            if da[nr] == "fertig":
                break
        return None

    def seite_lesen(self, s, pf, nr):
        """-> (abdruck, status, signatur, fehler)"""
        ab, status, sig, fehler = None, "keine_noten", None, None
        try:
            g = bild.rendern(pf, nr)
            sig = bild.signatur(g)
            if nr == 1:
                self.c.execute("UPDATE stueck SET schaerfe=? WHERE id=?", (float(cv2.Laplacian(cv2.resize(g, (1240, 1754), interpolation=cv2.INTER_AREA), cv2.CV_64F).var()), s["id"]))
                self.c.commit()
            if sig is not None:                                           # leere Seiten gar nicht erst lesen
                seite = bild.schreiben(K.ARBEIT / "seite.png", bild.ohne_rand(pf, nr, g))
                r = self.omr.lesen(seite, self.pruefe)
                if r["ok"]:
                    ab, status = r["abdruck"], "fertig"
                elif r["art"] != "NoStaffDetectedError":
                    status, fehler = "fehler", f"{r['art']}: {r['fehler']}"
        except Unterbrochen:
            raise
        except OSError as e:
            if not all(p.exists() for p in pf):
                self.t_inventur = 0                                       # waehrenddessen verschoben: neu aufnehmen
                raise
            status, fehler = "fehler", str(e)
        except Exception as e:
            status, fehler = "fehler", f"{type(e).__name__}: {e}"
        if fehler:
            log.warning("%s Seite %s: %s", s["schluessel"], nr, fehler)
        return ab, status, sig, fehler

    def stueck_lesen(self, s):
        pf = bild.dateien(self.c, s["id"])
        zwilling = self.c.execute("SELECT id FROM stueck WHERE sha1=? AND id<>? AND art=? AND seiten=? AND gelesen IS NOT NULL LIMIT 1",
                                  (s["sha1"], s["id"], s["art"], s["seiten"])).fetchone()
        if zwilling:                                                      # bytegleich: nicht noch einmal lesen
            self.c.execute("DELETE FROM seite WHERE stueck=?", (s["id"],))
            for t, rest in (("seite", "nr,rolle,status,stimmen,takte,noten,abdruck,bild,sek,am"), ("liedtext", "titel,komponist,arrangeur,abschrift,sprache,modell,am")):
                self.c.execute(f"INSERT OR IGNORE INTO {t}(stueck,{rest}) SELECT ?,{rest} FROM {t} WHERE stueck=?", (s["id"], zwilling[0]))
            self.c.execute("UPDATE stueck SET schaerfe=(SELECT schaerfe FROM stueck WHERE id=?) WHERE id=?", (zwilling[0], s["id"]))
            self.c.commit()
        while (nr := self.naechste_seite(s)) is not None:
            self.pruefe()
            self.melde("liest", "", s["id"], s["titel"], nr)
            t = time.time()
            ab, status, sig, fehler = self.seite_lesen(s, pf, nr)
            if ab and sum(len(x) for x in ab["st"]) // 2 < 8:             # Deckblatt mit Notenschmuck
                ab, status = None, "keine_noten"
            self.c.execute("INSERT OR REPLACE INTO seite VALUES(?,?,'',?,?,?,?,?,?,?,?)",
                           (s["id"], nr, status, len(ab["st"]) if ab else None, ab["takte"] if ab else None,
                            sum(len(x) for x in ab["st"]) // 2 if ab else None, json.dumps(ab, separators=(",", ":")) if ab else None,
                            sig, time.time() - t, time.time()))
            self.c.commit()
        fertig = [r[0] for r in self.c.execute("SELECT nr FROM seite WHERE stueck=? AND status='fertig' ORDER BY nr", (s["id"],))]
        for i, nr in enumerate(fertig):
            rolle = "+".join(x for x, w in (("kopf", i < 2), ("ende", nr == fertig[-1] and nr > s["seiten"] - 4)) if w)
            self.c.execute("UPDATE seite SET rolle=? WHERE stueck=? AND nr=?", (rolle, s["id"], nr))
        self.c.execute("DELETE FROM anfang WHERE stueck=?", (s["id"],))
        if fertig:
            ab = json.loads(self.c.execute("SELECT abdruck FROM seite WHERE stueck=? AND nr=?", (s["id"], fertig[0])).fetchone()[0])
            for i, m in enumerate(ab["mel"], 1):
                if len(m) >= 4:
                    self.c.execute("INSERT INTO anfang VALUES(?,?,?,?,?)", (s["id"], i, " ".join(map(str, m)), ab["vorz"], ab["takt"]))
        fehlerhaft = self.c.execute("SELECT count(*) FROM seite WHERE stueck=? AND status='fehler'", (s["id"],)).fetchone()[0]
        st = "gelesen" if fertig else "fehler" if fehlerhaft else "keine_noten"
        self.c.execute("UPDATE stueck SET status=?,gelesen=?,fehler=CASE WHEN ? THEN fehler END WHERE id=?", (st, time.time(), fehlerhaft, s["id"]))
        self.c.commit()
        self.vergleichen(s["id"], s["titel"])

    def vergleichen(self, sid, titel):
        if self.index is None:
            self.index = vergleich.Index(self.c)
        self.index.rein(self.c, sid)
        k = self.index.kandidaten(self.c, sid)
        if k:
            self.melde("vergleicht", T("comparing with {n} similar piece", n=len(k)) if len(k) == 1 else T("comparing with {n} similar pieces", n=len(k)), sid, titel)
        for o in k:
            self.pruefe()
            try:
                vergleich.bewerten(self.c, sid, o)
            except (sqlite3.Error, Unterbrochen):
                raise
            except Exception:
                log.exception("Vergleich %s/%s", sid, o)
        self.c.execute("UPDATE stueck SET signatur=sha1 WHERE id=?", (sid,))
        self.c.commit()

    def modell_waehlen(self):
        self.omr.aus()                                                    # Grafikkarte frei machen
        if not self.modell:
            if self.modelle_da is None:
                self.modelle_da = texte.modelle()
            gross = K.MODELL_GROSS in self.modelle_da and leerlauf.ram_frei_mb() >= K.RAM_GROSS_MB
            self.modell = K.MODELL_GROSS if gross else K.MODELL

    def frage(self, bild64, **kw):
        """Abfrage mit einer Wiederholung; bricht bei Eingabe am PC sofort ab"""
        if self.fragen >= 5 and leerlauf.ram_frei_mb() < K.NEU_RAM_MB:    # Ollamas Zwischenspeicher waechst mit jeder Anfrage um rund 100 MB
            texte.entladen(self.modell)
            self.fragen = 0
            time.sleep(3)
        self.fragen += 1
        teil = None
        for versuch in (0, 1):
            a = texte.Abfrage(self.modell, [bild64], versuch, **kw)
            while a.t.is_alive():
                a.t.join(1)
                try:
                    self.pruefe()
                except Unterbrochen:
                    a.abbrechen()
                    raise
            if a.teil and not a.fehler and versuch == 0:                  # Anfang gelesen: merken und noch einmal ganz versuchen
                teil = a
                continue
            if not a.fehler or not a.verbunden:
                break
        return teil if teil and (a.fehler or a.teil) else a

    # ---- Lieder in Sammelbaenden ---------------------------------------
    def band_naechster(self):
        """angefangener Band zuerst, dann laengere Einzelstuecke (koennen mehrere Lieder enthalten), dann die Baende"""
        return self.c.execute(f"""SELECT s.*, b.stand FROM stueck s LEFT JOIN band b ON b.stueck=s.id
            WHERE {auswahl.BAND} AND s.status IN('gelesen','keine_noten') AND coalesce(b.stand,'')<>'fertig' AND {auswahl.FREI('band', 's.id')}
            ORDER BY b.stand IS NULL, s.sammelband, s.titel COLLATE NOCASE, s.id LIMIT 1""").fetchone()

    def band_schritt(self, s):
        """eine Seite lesen; sind alle gelesen, die Ueberschriften. Kleine Schritte, damit neue Noten dazwischenkommen"""
        sid, pf = s["id"], bild.dateien(self.c, s["id"])
        self.c.execute("INSERT OR IGNORE INTO band VALUES(?,'liest',?)", (sid, time.time()))
        da = {r[0] for r in self.c.execute("SELECT nr FROM bandseite WHERE stueck=?", (sid,))}
        nr = next((n for n in range(1, s["seiten"] + 1) if n not in da), None)
        if nr is not None:
            self.pruefe()
            t = time.time()
            r = self.c.execute("SELECT status,abdruck,sek FROM seite WHERE stueck=? AND nr=?", (sid, nr)).fetchone()
            if r and (r["status"] == "keine_noten" or r["abdruck"] and '"zeilen"' in r["abdruck"]):
                ab, status, sek = json.loads(r["abdruck"]) if r["abdruck"] else None, r["status"], None      # schon gelesen
            else:
                self.melde("lieder", T("Page {page} of {pages}", page=nr, pages=s["seiten"]), sid, s["titel"], nr)
                ab, status, _, _ = self.seite_lesen(s, pf, nr)
                sek = time.time() - t
            self.c.execute("INSERT OR REPLACE INTO bandseite VALUES(?,?,?,?,NULL,?,?)", (sid, nr, status, lieder.packen(ab), sek, time.time()))
            self.c.commit()
            return
        self.band_titel(s, pf)

    def band_titel(self, s, pf):
        sid = s["id"]
        self.c.execute("UPDATE band SET stand='titel' WHERE stueck=?", (sid,))
        self.c.commit()
        seiten, ab, antworten = [], {}, {}
        for r in self.c.execute("SELECT * FROM bandseite WHERE stueck=? ORDER BY nr", (sid,)):
            a = lieder.auspacken(r["abdruck"])
            ab[r["nr"]] = a
            seiten.append((r["nr"], (a or {}).get("zeilen")))
            for k, e in json.loads(r["titel"] or "{}").items():
                antworten[r["nr"], int(k)] = e
        marken = lieder.lesezeichen(pf[0], s["seiten"]) if s["art"] == "pdf" else {}
        k = lieder.kandidaten(seiten, marken)
        offen = [x for x in k if x not in antworten]
        if offen:
            self.modell_waehlen()
        z = dict(seiten)
        for i, (nr, zeile) in enumerate(offen, len(k) - len(offen) + 1):
            self.pruefe()
            self.melde("lieder", T("reading heading {i} of {n}", i=i, n=len(k)), sid, s["titel"], nr)
            a = self.frage(lieder.ausschnitt(pf, nr, z[nr], zeile), auftrag=lieder.AUFTRAG, form=lieder.FORM)
            if a.fehler and not a.verbunden:
                raise RuntimeError(a.fehler)
            if a.fehler:
                log.warning("Ueberschrift %s Seite %s nicht lesbar: %s", s["schluessel"], nr, a.fehler)
            antworten[nr, zeile] = a.ergebnis
            self.c.execute("UPDATE bandseite SET titel=? WHERE stueck=? AND nr=?",
                           (json.dumps({zz: e for (n, zz), e in antworten.items() if n == nr}, ensure_ascii=False), sid, nr))
            self.c.commit()
        liste = lieder.auswahl(antworten, marken, z)
        if not s["sammelband"]:
            liste = lieder.nur_mehrere(liste, z, marken)
        lieder.speichern(self.c, sid, liste, ab, self.modell or "Lesezeichen")
        self.c.execute("UPDATE band SET stand='fertig',am=? WHERE stueck=?", (time.time(), sid))
        if liste or s["sammelband"]:
            db.ereignis(self.c, "lieder", T("{title}: {n} song found", title=s["titel"], n=len(liste)) if len(liste) == 1 else T("{title}: {n} songs found", title=s["titel"], n=len(liste)))

    # ---- Liedtext ------------------------------------------------------
    def text_offen(self):
        return [r[0] for r in self.c.execute("""SELECT DISTINCT s.id FROM paar p JOIN stueck s ON s.id IN(p.a,p.b)
            LEFT JOIN liedtext l ON l.stueck=s.id WHERE p.urteil='pruefung' AND p.entscheidung IS NULL AND l.stueck IS NULL ORDER BY s.prio DESC, s.id""")]

    def text_fuer_suche(self, sammel):
        """gelesene Stuecke, deren Titel, Komponist und Textanfang noch nicht aufgenommen sind"""
        return [r[0] for r in self.c.execute(f"""SELECT s.id FROM stueck s LEFT JOIN liedtext l ON l.stueck=s.id
            WHERE s.status='gelesen' AND s.sammelband=? AND {auswahl.TEXT_FEHLT}
            ORDER BY s.prio DESC, s.titel COLLATE NOCASE LIMIT 40""", (sammel,))]

    def text_lesen(self, sid, suche=False):
        s = self.c.execute("SELECT * FROM stueck WHERE id=?", (sid,)).fetchone()
        seiten = [r[0] for r in self.c.execute("SELECT nr FROM seite WHERE stueck=? AND rolle LIKE '%kopf%' ORDER BY nr", (sid,))] or [1]
        self.melde("liedtext", T("reading lyrics and language"), sid, s["titel"], seiten[-1])
        pf = bild.dateien(self.c, sid)
        r = texte.aus_pdf(pf, seiten) if s["vektor"] else None            # Texterkennung in Scan-PDFs ist oft unbrauchbar
        if r and not suche:
            e, modell = dict(titel="", komponist="", arrangeur="", liedtext=r[0]), "PDF-Text"
        else:
            self.modell_waehlen()
            modell, e = self.modell, dict(titel="", komponist="", arrangeur="", liedtext="")
            for nr in seiten:                                             # auf Seite 1 steht oft noch kein Gesang
                a = self.frage(texte.als_bild(pf, nr))
                if a.fehler:
                    if not a.verbunden:
                        raise RuntimeError(a.fehler)
                    log.warning("Liedtext %s Seite %s nicht lesbar: %s", s["schluessel"], nr, a.fehler)
                    modell = "fehler"                                     # gilt als erledigt, Sprache wird "unklar"
                    continue
                for k in ("titel", "komponist", "arrangeur"):
                    e[k] = e[k] or a.ergebnis[k].strip()[:200]
                e["liedtext"] = (e["liedtext"] + "\n" + a.ergebnis["liedtext"]).strip()[:4000]
                if suche and len(texte.woerter(e["liedtext"])) >= 8:      # fuer die Suche reicht der Anfang
                    break
        self.c.execute("INSERT OR REPLACE INTO liedtext VALUES(?,?,?,?,?,?,?,?)",
                       (sid, e["titel"], e["komponist"], e["arrangeur"], e["liedtext"], r[1] if r else "unklar" if modell == "fehler" and not e["liedtext"] else texte.sprache(e["liedtext"]), modell, time.time()))
        self.c.commit()

    def texte_nachziehen(self, liste, suche=False):
        for sid in liste:
            self.pruefe()
            try:
                self.text_lesen(sid, suche)
                self.text_fehler = 0
            except (Unterbrochen, sqlite3.Error):
                raise
            except Exception as e:
                log.warning("Liedtext %s: %s", sid, e)
                self.text_fehler += 1
                if self.text_fehler >= 3:                                 # Ollama aus? spaeter wieder, Noten lesen geht weiter
                    self.text_fehler, self.t_text_sperre, self.modelle_da = 0, time.time() + 1800, None
                    db.ereignis(self.c, "fehler", T("Lyrics recognition paused for 30 minutes: {error}", error=str(e)[:150]))
                    break
                continue
            for p in self.c.execute("SELECT a,b FROM paar WHERE urteil='pruefung' AND (a=? OR b=?)", (sid, sid)).fetchall():
                vergleich.bewerten(self.c, *p)
        if self.modell and not suche:                                     # bei der Suche kommt meist gleich der naechste Schwung
            texte.entladen(self.modell)
            self.modell = None

    # ---- Wochenstand ---------------------------------------------------
    def wochenstand(self):
        w = db.hole(self.c, "wochenstand") or {}
        if time.time() - w.get("am", 0) < 7 * 86400:
            return
        stand = list(self.c.execute("SELECT (SELECT count(*) FROM seite),(SELECT max(am) FROM seite),(SELECT max(entschieden) FROM paar),(SELECT count(*) FROM paar)").fetchone())
        if stand == w.get("stand") and K.WOCHENSTAND.exists():
            return
        if not stand[0]:
            return
        K.WOCHENSTAND.parent.mkdir(exist_ok=True)
        tmp = K.DB.parent / "wochenstand.neu"
        z = sqlite3.connect(tmp)
        with z:
            self.c.backup(z)
        z.execute("PRAGMA journal_mode=DELETE")
        ok = z.execute("PRAGMA integrity_check").fetchone()[0]
        z.close()
        if ok != "ok":
            raise RuntimeError(f"Wochenstand fehlerhaft: {ok}")
        ziel = K.WOCHENSTAND.with_suffix(".neu")
        ziel.write_bytes(tmp.read_bytes())
        ziel.replace(K.WOCHENSTAND)
        tmp.unlink()
        db.setze(self.c, "wochenstand", dict(am=time.time(), stand=stand))
        db.ereignis(self.c, "sicherung", T("Weekly database backup saved"))

    def probe(self, p):
        self.jetzt = "noten", p["stueck"]
        self.pruefe()
        self.melde("probe", T("comparing the music before and after restoration"), p["stueck"], p["titel"])
        notenprobe.pruefen(self.c, p, lambda b: self.omr.lesen(b, self.pruefe))
        return 0

    def spiel_lesen(self, p):
        """eine Seite eines Stuecks ohne Aufbereitung fuer den Player lesen"""
        self.jetzt = "spiel", p["stueck"]
        self.pruefe()
        self.melde("probe", T("reading the music for the player"), p["stueck"], p["titel"])
        spielquelle.lese_schritt(self.c, p, lambda b: self.omr.lesen(b, self.pruefe))
        return 0

    def frei(self, art, nr=0):
        return not self.c.execute("SELECT 1 FROM ausgesetzt WHERE art=? AND id=? AND bis>?", (art, nr, time.time())).fetchone()

    def aussetzen(self, e):
        """viermal nacheinander an derselben Sache gescheitert: einen Tag ruhen lassen, sonst haelt eine kaputte Datei alles auf"""
        art, nr = self.jetzt
        self.c.execute("INSERT OR REPLACE INTO ausgesetzt VALUES(?,?,?,?)", (art, nr, time.time() + 86400, f"{type(e).__name__}: {e}"[:300]))
        self.c.commit()
        log.warning("ausgesetzt: %s %s", art, nr)

    # ---- Hauptschleife -------------------------------------------------
    def schritt(self):
        """-> Sekunden bis zum naechsten Schritt"""
        self.jetzt = None
        self.drosseln()
        modus = self.modus()
        if time.time() - self.t_inventur > K.RESCAN_S and modus != "pause":
            self.t_inventur = time.time()
            self.melde("inventur", T("looking for new and changed sheet music"))
            bestand.inventur(self.c, lambda t: self.melde("inventur", t), lambda: self.modus() == "pause")
            self.wochenstand()
            if K.MELDUNG_URL:
                try:
                    fortschritt.melden(self.c, K.MELDUNG_URL)
                except OSError as e:                      # Empfaenger aus oder nicht erreichbar: beim naechsten Mal wieder
                    log.info("Stand nicht gemeldet: %s", type(e).__name__)
            if ausfuhr.faellig(self.c):
                ausfuhr.ausfuehren(self.c)
        db.setze(self.c, "ki", ki.stand(self.c))
        if modus != "pause" and (p := ki.naechster(self.c)):
            self.melde("ki", T("resolving borderline case {pair}", pair=p))
            ki.klaeren(self.c, p)
            return 0
        g = leerlauf.sperre(modus, bool(self.omr.p))
        if g:
            raise Unterbrochen(g)
        while liste := db.hole(self.c, "neu_vergleichen", []):           # nach jedem Stueck merken, damit ein Neustart nicht von vorn beginnt
            s = self.c.execute("SELECT * FROM stueck WHERE id=? AND status='gelesen'", (liste[0],)).fetchone()
            self.jetzt = "neu", liste[0]
            if s and self.frei(*self.jetzt):
                self.vergleichen(liste[0], s["titel"])
            db.setze(self.c, "neu_vergleichen", [x for x in db.hole(self.c, "neu_vergleichen", []) if x != liste[0]])
        neu = self.c.execute("SELECT max(am) FROM seite").fetchone()[0] or 0
        alt = db.hole(self.c, "tonart") or {}
        if neu > alt.get("seite", 0) and time.time() - alt.get("am", 0) > 3600 and self.frei("tonart"):
            self.jetzt = "tonart", 0
            self.melde("vergleicht", T("looking for the same pieces in another key"))
            fassungen.speichern(self.c, self.pruefe)
            db.setze(self.c, "tonart", dict(am=time.time(), seite=neu))
        self.jetzt = "ausfuhr", 0
        if self.frei("ausfuhr") and db.hole(self.c, "pfade_neu", False):
            ausfuhr.ausfuehren(self.c, schnell=True)
        self.jetzt = "namen", 0
        if self.frei("namen") and (n := umbenennen.bildtitel(self.c)):
            log.info("%d Titel von Bildserien nach der Namensregel", n)
        if self.frei("namen") and (t := umbenennen.schritt(self.c, self.pruefe)):
            log.info("Dateinamen: %s", t)
            return 0
        self.jetzt = "titelki", 0
        if self.frei("titelki") and ki.bereit(self.c) and db.hole(self.c, "titel_ki", False):
            self.melde("ki", T("checking titles"))
            if t := titelki.schritt(self.c):
                log.info("Titel: %s", t)
                return 0
        self.jetzt = None
        if z := tausch.naechstes(self.c):
            self.jetzt = "tausch", z["id"]
            self.melde("raender", T("applying the restored version"), z["id"], z["titel"])
            log.info("Tausch %s: %s", z["schluessel"], tausch.tauschen(self.c, z))
            return 0
        if t := komplett.aussortieren(self.c):
            log.info("automatisch aussortiert: %s", t)
            return 0
        if p := komplett.naechstes(self.c):
            self.jetzt = "paar", p
            self.melde("vergleicht", T("all pages of a duplicate pair"), None, None)
            komplett.pruefen(self.c, p, self.pruefe)
            return 0
        if time.time() > db.hole(self.c, "raender_sperre", 0) and (z := zuschnitt.naechstes(self.c)):
            self.jetzt = "raender", z["id"]
            self.melde("raender", T("hiding white margins, adding the table of contents"), z["id"], z["titel"])
            t = zuschnitt.ausblenden(self.c, z, self.pruefe)
            log.info("Raender %s: %s", z["schluessel"], t)
            if t.startswith("gerade"):
                db.setze(self.c, "raender_sperre", time.time() + 900)
            return 0
        s = self.c.execute(f"SELECT * FROM stueck WHERE status='offen' AND seiten>0 AND {auswahl.FREI('liest', 'id')} ORDER BY prio DESC, titel COLLATE NOCASE, id LIMIT 1").fetchone()
        offen = self.text_offen() if time.time() > self.t_text_sperre else []
        if offen and (s is None or len(offen) >= 40 or s["prio"] < 2 and self.c.execute(
                f"SELECT 1 FROM stueck WHERE prio=2 AND id IN({','.join(map(str, offen))}) LIMIT 1").fetchone()):
            self.texte_nachziehen(offen)
            return 0
        p = notenprobe.naechstes(self.c)
        if not p:
            self.t_probe = time.time()
        elif time.time() - self.t_probe > 3600:                           # Tausende Liedtexte sollen die Notenprobe nicht tagelang aufhalten
            if self.modell:
                texte.entladen(self.modell)
                self.modell = None
            return self.probe(p)
        if time.time() > self.t_text_sperre and (s is None or s["prio"] == 0):   # Einzelstuecke sind durch
            liste = self.text_fuer_suche(0) or (self.text_fuer_suche(1) if s is None else [])
            if liste:
                self.texte_nachziehen(liste, True)
                return 0
        band = self.band_naechster() if s is None and time.time() > self.t_text_sperre else None
        if self.modell and not (band and band["stand"] == "titel"):
            texte.entladen(self.modell)
            self.modell = None
        self.probe_dran = not self.probe_dran                             # Notenprobe im Wechsel mit dem Lesen, keins wartet auf das andere
        if p and (self.probe_dran or not (s or band)):
            return self.probe(p)
        if s:
            self.jetzt = "liest", s["id"]
            self.stueck_lesen(s)
            return 0
        # Player fuer saubere Stuecke: nach neuen Noten und Notenproben, im Wechsel mit den Sammelbaenden (nicht, solange Gemma dort Titel liest)
        sp = spielquelle.naechste_lesung(self.c) if not p and not (band and band["stand"] == "titel") else None
        if sp and (self.probe_dran or not band):
            return self.spiel_lesen(sp)
        if band:
            self.jetzt = "band", band["id"]
            self.band_schritt(band)
            return 0
        self.alles_aus()
        self.melde("fertig", T("Everything read and compared; new sheet music is detected automatically"))
        return 20

    def los(self):
        fehler = 0
        while True:
            try:
                pause, fehler = self.schritt(), 0
            except Unterbrochen as e:
                self.alles_aus()
                self.melde("pause" if self.modus() == "pause" else "wartet", str(e))
                pause = 5
            except Exception as e:
                log.exception("Schritt")
                fehler += 1
                self.c.rollback()
                self.alles_aus()
                try:
                    self.melde("wartet", T("Problem, will try again: {error}", error=str(e)[:200]))
                    if fehler in (1, 5):
                        db.ereignis(self.c, "fehler", str(e)[:300])
                    if fehler >= 4 and self.jetzt:
                        self.aussetzen(e)
                        fehler = 0
                except sqlite3.Error:
                    pass
                pause = min(900, 15 * 2 ** fehler)
            ende = time.time() + pause
            modus = self.modus()
            while time.time() < ende and self.modus() == modus:           # Schalter in der Oberflaeche wirkt sofort
                time.sleep(1)
                self.drosseln()
                self.puls()


def main():
    K.DB.parent.mkdir(parents=True, exist_ok=True)
    sperre = open(K.DB.parent / "arbeiter.lock", "a+")
    try:
        sperre.seek(0)
        msvcrt.locking(sperre.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return
    h = logging.handlers.RotatingFileHandler(K.LOG, maxBytes=2_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(message)s")
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)  # unter normal
    log.info("Start, PID %s", os.getpid())
    a = Arbeiter()
    try:
        a.los()
    finally:
        a.alles_aus()


if __name__ == "__main__":
    main()
