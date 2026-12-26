<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Service;

use PDO;

/**
 * Suche in bestand.sqlite, ohne Nextcloud-Abhängigkeiten (Portierung von sheet_music_restorer/suche.py).
 * Zeilenweise lesen, erst filtern; vollständig geladen werden nur die ausgegebenen Treffer.
 */
final class Suche {
	/** @var array<string,string> */
	private array $gefaltet = [];

	public function __construct(private PDO $db, private ?\Closure $l = null) {
	}

	/** Ohne Nextcloud (Vergleichstest) bleibt der englische Text stehen */
	private function t(string $text, array $werte = []): string {
		return $this->l ? ($this->l)($text, $werte) : vsprintf($text, $werte);
	}

	/** wie texte.falten: klein, ohne Akzente, ß = ss, nur Buchstaben und Ziffern */
	public static function falten(?string $t): string {
		$t = (string)$t;
		if (preg_match('/[\x80-\xFF]/', $t) !== 1) {
			return trim((string)preg_replace('/[^a-z0-9]+/', ' ', strtolower($t)), ' ');
		}
		$t = str_replace(['ß', 'ẞ'], 'ss', $t);
		if (class_exists(\Normalizer::class)) {
			$t = \Normalizer::normalize($t, \Normalizer::FORM_KD) ?: $t;
		}
		$t = (string)preg_replace('/\p{Mn}+/u', '', mb_strtolower($t));
		return trim((string)preg_replace('/[^\p{L}\p{N}]+/u', ' ', $t), ' ');
	}

	/**
	 * @param array{q?:string,melodie?:string,tonart_egal?:bool,takt?:string,vorzeichen?:?int,tags?:list<string>,schwierigkeit?:?int,nur?:?array{s:list<int>,l:list<int>},auch?:array{s?:list<int>,l?:list<int>}} $p  auch = trifft die Wörter über den Songkatalog
	 * @return list<array{0:float,1:string,2:string,3:int,4:list<string>,5:?int}> sortiert: Rang, Name, Art (s/l), Id, Trefferarten, Stimme
	 */
	public function finden(array $p): array {
		$worte = array_slice(preg_split('/ /', self::falten($p['q'] ?? ''), -1, PREG_SPLIT_NO_EMPTY), 0, 12);
		$mus = Melodie::toene($p['melodie'] ?? '', $this->l);
		if ($mus && count($mus) < 3) {
			throw new \InvalidArgumentException($this->t('Please enter at least three notes, preferably six or more.'));
		}
		if (count($mus) > Melodie::MAX) {
			throw new \InvalidArgumentException($this->t('At most %s notes, please shorten.', [Melodie::MAX]));
		}
		$melodien = $mus ? $this->melodien($mus, $p['tonart_egal'] ?? true) : null;
		$erg = [];
		$nur = $p['nur'] ?? null;
		foreach (['s', 'l'] as $art) {
			if (($melodien !== null && empty($melodien[$art])) || ($nur !== null && !$nur[$art])) {
				continue;
			}
			$this->teil($art, $p, $worte, $melodien[$art] ?? null, $erg);
		}
		usort($erg, static fn ($a, $b) => ($a[0] <=> $b[0]) ?: strcmp($a[1], $b[1]) ?: strcmp($a[2], $b[2]) ?: ($a[3] <=> $b[3]));
		return $erg;
	}

	/** @return array{s:array<int,array>,l:array<int,array>} je Stück/Lied die beste Stimme [Fehler, Ende, Stimme], nur innerhalb der Toleranz */
	private function melodien(array $mus, bool $egal): array {
		$ziel = Melodie::folge($mus, $egal);
		$erlaubt = intdiv(strlen($ziel), 5);
		$bits = Melodie::bits($ziel);
		$erg = ['s' => [], 'l' => []];
		$vorher = null;
		$k = 0;
		foreach ($this->db->query('SELECT art, ref, toene FROM anfang ORDER BY art, ref, stimme', PDO::FETCH_NUM) as [$art, $ref, $toene]) {
			$wer = $art . $ref;
			$k = $wer === $vorher ? $k + 1 : 0;
			$vorher = $wer;
			$a = Melodie::abstand($ziel, $bits, Melodie::folge(preg_split('/ /', (string)$toene, -1, PREG_SPLIT_NO_EMPTY), $egal), $erlaubt);
			if ($a === null) {
				continue;
			}
			$neu = [$a[0], $a[1], $k];
			$alt = $erg[$art][(int)$ref] ?? null;
			if ($alt === null || $neu < $alt) {
				$erg[$art][(int)$ref] = $neu;
			}
		}
		foreach (['s', 'l'] as $art) {
			foreach ($erg[$art] as &$e) {
				$e[] = strlen($ziel);
			}
			unset($e);
		}
		return $erg;
	}

	private function teil(string $art, array $p, array $worte, ?array $melodie, array &$erg): void {
		$lied = $art === 'l';
		$t = $lied ? 'l' : 's';
		$wo = [];
		$werte = [];
		$auch = $worte ? ($p['auch'][$art] ?? []) : [];
		if ($worte) {
			$alle = [];
			foreach ($worte as $w) {
				$alle[] = $lied ? '(l.suchtext LIKE ? OR s.suchtext LIKE ?)' : 's.suchtext LIKE ?';
				array_push($werte, ...array_fill(0, $lied ? 2 : 1, "% $w%"));
			}
			$alle = implode(' AND ', $alle);
			if ($auch) {
				$alle = "(($alle) OR $t.id IN (SELECT value FROM json_each(?)))";
				$werte[] = json_encode($auch);
				$auch = array_fill_keys($auch, true);
			}
			$wo[] = $alle;
		}
		foreach ([['takt', $p['takt'] ?? ''], ['vorzeichen', $p['vorzeichen'] ?? null]] as [$spalte, $wert]) {
			if ($wert !== null && $wert !== '') {
				$wo[] = "EXISTS(SELECT 1 FROM anfang a WHERE a.art='$art' AND a.ref=$t.id AND a.$spalte=?)";
				$werte[] = $wert;
			}
		}
		if ($melodie !== null) {
			// nur die Zeilen holen, deren Melodie passt
			$wo[] = "$t.id IN (SELECT value FROM json_each(?))";
			$werte[] = json_encode(array_keys($melodie));
		}
		if (($p['nur'] ?? null) !== null) {
			$wo[] = "$t.id IN (SELECT value FROM json_each(?))";
			$werte[] = json_encode($p['nur'][$art]);
		}
		foreach ($p['tags'] ?? [] as $tag) {
			$wo[] = "EXISTS(SELECT 1 FROM schlagwort w WHERE w.name=? AND w.art='$art' AND w.ref=$t.id)";
			$werte[] = $tag;
		}
		if (($p['schwierigkeit'] ?? null) !== null) {
			$wo[] = "$t.schwierigkeit <= CAST(? AS INTEGER)";
			$werte[] = $p['schwierigkeit'];
		}
		$spalten = $lied
			? "l.id, NULL datei, l.titel gedruckt, l.komponist, l.arrangeur, s.ordner, s.titel band, " . ($worte ? 'l.text' : 'NULL text')
			: "s.id, s.titel datei, s.gedruckt, s.komponist, s.arrangeur, s.ordner, NULL band, " . ($worte ? 's.text' : 'NULL text');
		$sql = "SELECT $spalten FROM " . ($lied ? 'lied l JOIN stueck s ON s.id=l.stueck' : 'stueck s') . ($wo ? ' WHERE ' . implode(' AND ', $wo) : '');
		$q = $this->db->prepare($sql);
		$q->execute($werte);
		while ($z = $q->fetch(PDO::FETCH_ASSOC)) {
			$id = (int)$z['id'];
			$rang = 0;
			$treffer = [];
			if ($worte) {
				// Reihenfolge zählt: das erste Feld mit dem Wort bestimmt den Rang
				$felder = [
					[$this->t('Title'), ($z['gedruckt'] ?? '') . ' ' . ($z['datei'] ?? ''), 0],
					[$this->t('Person'), ($z['komponist'] ?? '') . ' ' . ($z['arrangeur'] ?? ''), 1],
					[$this->t('Lyrics'), $z['text'] ?? '', 2],
					[$this->t('Folder'), $z['ordner'] ?? '', 3],
				];
				if ($lied) {
					$felder[] = [$this->t('Collection'), $z['band'] ?? '', 2.5];
				}
				$gefaltet = [];
				$summe = 0;
				$namen = [];
				$fehlt = false;
				foreach ($worte as $w) {
					foreach ($felder as $i => [$name, $text, $gewicht]) {
						$gefaltet[$i] ??= $i === 2 ? ' ' . self::falten($text) : ($this->gefaltet[$text] ??= ' ' . self::falten($text));
						if (str_contains($gefaltet[$i], " $w")) {
							$summe += $gewicht;
							$namen[$name] = true;
							continue 2;
						}
					}
					if (!isset($auch[$id])) {
						continue 2;
					}
					$fehlt = true;
				}
				if ($fehlt) {
					$summe = .5 * count($worte);
					$namen = [$this->t('Catalog entry') => true]; // etwa ein anderssprachiger Titel, der nur im Songkatalog steht
				}
				$rang += $summe / count($worte);
				$treffer = array_keys($namen);
				sort($treffer, SORT_STRING);
			}
			$stimme = null;
			if ($melodie !== null) {
				[$fehler, $ende, $stimme, $laenge] = $melodie[$id];
				$amAnfang = $ende <= $laenge + 1;
				$rang += 4 * $fehler + ($amAnfang ? 0 : 1.5) + .1 * $stimme;
				$treffer[] = $this->melodieTreffer($amAnfang, $fehler);
			}
			$erg[] = [(float)$rang, mb_strtolower((string)(($z['gedruckt'] ?? '') !== '' ? $z['gedruckt'] : $z['datei'])), $art, $id, $treffer, $stimme];
		}
	}

	private function melodieTreffer(bool $amAnfang, int $fehler): string {
		if ($fehler === 0) {
			return $amAnfang ? $this->t('Melody at the start') : $this->t('Melody a bit later');
		}
		if ($fehler === 1) {
			return $amAnfang ? $this->t('Melody at the start, %s difference', [$fehler]) : $this->t('Melody a bit later, %s difference', [$fehler]);
		}
		return $amAnfang ? $this->t('Melody at the start, %s differences', [$fehler]) : $this->t('Melody a bit later, %s differences', [$fehler]);
	}

	/** Volle Angaben zu einem Treffer aus finden() */
	public function zeile(array $e): array {
		[, , $art, $id, $treffer, $stimme] = $e;
		$q = $this->db->prepare($art === 'l'
			? 'SELECT l.titel, NULL gedruckt, l.komponist, l.arrangeur, l.sprache, l.text, l.schwierigkeit, l.seite, s.titel band, s.pfad, s.art, s.id stueck FROM lied l JOIN stueck s ON s.id=l.stueck WHERE l.id=?'
			: 'SELECT titel, gedruckt, komponist, arrangeur, sprache, text, schwierigkeit, NULL seite, NULL band, pfad, art, id stueck FROM stueck WHERE id=?');
		$q->execute([$id]);
		$z = $q->fetch(PDO::FETCH_ASSOC);
		$q = $this->db->prepare('SELECT toene, vorzeichen, takt FROM anfang WHERE art=? AND ref=? ORDER BY stimme');
		$q->execute([$art, $id]);
		$stimmen = $q->fetchAll(PDO::FETCH_ASSOC);
		$a = $stimmen[$stimme ?? 0] ?? null;
		$q = $this->db->prepare('SELECT name FROM schlagwort WHERE art=? AND ref=? ORDER BY name');
		$q->execute([$art, $id]);
		return [
			'art' => $art,
			'id' => $id,
			'stueck' => (int)$z['stueck'],
			'dateiart' => $z['art'],
			'pfad' => $z['pfad'],
			'titel' => (string)(($z['titel'] ?? '') !== '' ? $z['titel'] : $z['gedruckt']),
			'gedruckt' => $z['gedruckt'],
			'komponist' => $z['komponist'],
			'arrangeur' => $z['arrangeur'],
			'sprache' => $z['sprache'],
			'seite' => $z['seite'] === null ? null : (int)$z['seite'],
			'sammelband' => $z['band'],
			'schwierigkeit' => $z['schwierigkeit'] === null ? null : (int)$z['schwierigkeit'],
			'textanfang' => mb_substr(trim((string)preg_replace('/\s+/u', ' ', (string)$z['text'])), 0, 160),
			'melodie' => $a ? Melodie::namen((string)$a['toene']) : null,
			'tonart' => $a ? Melodie::tonart($a['vorzeichen']) : null,
			'takt' => $a ? $a['takt'] : null,
			'schlagworte' => $q->fetchAll(PDO::FETCH_COLUMN),
			'treffer' => $treffer,
		];
	}
}
