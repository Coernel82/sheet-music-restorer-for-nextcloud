"""Welche Stuecke fuer welchen Arbeitsschritt in Frage kommen. Die Prozesse waehlen damit aus, die Statusseite zaehlt damit:
so stimmen beide ueberein. Nur Text und Zahlen, keine Abhaengigkeiten. s = stueck."""
import konfig as K

GILT_AB = 19        # Stuecke ab dieser Fassung bleiben fertig; nur bei echten Fehlern anheben, sonst faengt der ganze Bestand von vorn an
VERGLEICH_STAND = "#2"  # hochzaehlen, wenn sich der Seitenvergleich aendert: aeltere Freigaben gelten dann nicht mehr

NICHT_AUFBEREITET = "instr(s.titel,'(aufbereitet)')=0"
# als Liste statt EXISTS je Stueck: paar hat keinen Index auf b, die Statusseite zaehlt damit Tausende Stuecke
_OFFEN = "FROM paar WHERE urteil='duplikat' AND entscheidung IS NULL"
OHNE_OFFENES_DUPLIKAT = f"s.id NOT IN(SELECT a {_OFFEN} UNION ALL SELECT b {_OFFEN})"

# Aufbereitung: gescannte Einzelstuecke. Parameter: GILT_AB
SCAN = f"s.art IN('pdf','bild') AND s.status='gelesen' AND s.vektor=0 AND s.sammelband=0 AND {NICHT_AUFBEREITET}"
AUFBEREITUNG_VON = ("FROM stueck s LEFT JOIN auf_lauf a ON a.stueck=s.id AND a.sha1=s.sha1 AND a.fassung>=?"
                    " LEFT JOIN aufbereitung f ON f.stueck=s.id")
AUFBEREITUNG_OFFEN = "a.stueck IS NULL AND f.entscheidung IS NULL"

def FREI(art, spalte):
    """nicht ausgesetzt, siehe Arbeiter.aussetzen"""
    return f"{spalte} NOT IN(SELECT id FROM ausgesetzt WHERE art='{art}' AND bis>strftime('%s','now')+0)"


# weisse Raender; laengere Dateien erst, wenn ihre Lieder gesucht sind
RAENDER_VON = "FROM stueck s LEFT JOIN zuschnitt z ON z.stueck=s.id LEFT JOIN band b ON b.stueck=s.id"
RAENDER_ART = f"s.art='pdf' AND coalesce(s.ordner,'') NOT LIKE 'Eingang%' AND coalesce(s.ordner,'') NOT LIKE 'Inbox%' AND {NICHT_AUFBEREITET}"
RAENDER_LIEDER_DA = f"(b.stand='fertig' OR b.stand IS NULL AND s.sammelband=0 AND s.seiten<{K.LIEDER_AB})"

# Dateien, in denen mehrere Lieder stehen koennen
BAND = f"(s.sammelband=1 OR s.seiten>={K.LIEDER_AB}) AND {NICHT_AUFBEREITET}"

# Titel und Textanfang noch nicht aufgenommen; l = liedtext
TEXT_FEHLT = "(l.stueck IS NULL OR l.modell='PDF-Text')"

# Duplikatpaare; p = paar, k = komplett. Parameter: "%" + VERGLEICH_STAND
PAAR_ZU_PRUEFEN = ("p.urteil='duplikat' AND p.entscheidung IS NULL"
                   " AND (k.paar IS NULL OR k.am<p.am OR (k.sicher=1 AND k.gesperrt=0 AND k.sha NOT LIKE ?))"
                   " AND NOT EXISTS(SELECT 1 FROM stueck s WHERE s.id IN(p.a,p.b) AND instr(s.titel,'(aufbereitet)')>0)")
PAAR_SICHER = ("p.urteil='duplikat' AND p.entscheidung IS NULL AND k.sicher=1 AND k.gesperrt=0 AND k.am>=p.am AND k.sha LIKE ?"
               " AND NOT EXISTS(SELECT 1 FROM stueck s WHERE s.id IN(p.a,p.b) AND (instr(s.titel,'(aufbereitet)')>0 OR s.ordner LIKE 'Eingang%' OR s.ordner LIKE 'Inbox%'))")
