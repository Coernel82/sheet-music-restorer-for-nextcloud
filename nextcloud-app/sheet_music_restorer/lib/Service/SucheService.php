<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Service;

use OCP\App\IAppManager;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IL10N;
use OCP\IPreview;
use OCP\IURLGenerator;
use PDO;

/** Gemeinsam für Seite, OCS-Schnittstelle und globale Suche: Zugriff, Bestand öffnen, Treffer ausgeben. */
class SucheService {
	/** Der zweite Ort gilt nur, bis der PC zum ersten Mal an den neuen geschrieben hat */
	private const DATEIEN = ['_SheetMusicRestorer/bestand.sqlite', 'Temp/SheetMusicRestorer/bestand.sqlite'];

	private const LISTE = 400;

	private ?array $spielbar = null;
	private ?array $aufbereitet = null;

	public function __construct(
		private IRootFolder $rootFolder,
		private IAppConfig $appConfig,
		private IURLGenerator $url,
		private IPreview $preview,
		private IAppManager $appManager,
		private IL10N $l,
	) {
	}

	public function ordnerId(): int {
		return (int)$this->appConfig->getValueString('sheet_music_restorer', 'ordner', '0');
	}

	/** Der Noten-Ordner, wie ihn dieser Nutzer sieht; nie über den Pfad, nur über die Datei-ID */
	public function noten(string $uid): Folder {
		$id = $this->ordnerId();
		$node = $id > 0 ? $this->rootFolder->getUserFolder($uid)->getFirstNodeById($id) : null;
		if (!$node instanceof Folder || !$node->isReadable()) {
			throw new Hinweis($this->l->t('No access: the sheet music folder is not shared with you.'), 403);
		}
		return $node;
	}

	public function bestand(Folder $noten): PDO {
		$node = null;
		foreach (self::DATEIEN as $datei) {
			try {
				$node = $noten->get($datei);
				break;
			} catch (\Exception) {
			}
		}
		if ($node === null) {
			throw new Hinweis($this->l->t('No library yet: the file %s is missing in the sheet music folder.', [self::DATEIEN[0]]), 409);
		}
		$kaputt = $this->l->t('The library file cannot be read. Your PC will replace it at the next sync.');
		$lokal = $node instanceof File ? $node->getStorage()->getLocalFile($node->getInternalPath()) : false;
		if (!is_string($lokal) || !is_file($lokal)) {
			throw new Hinweis($kaputt, 409);
		}
		$pfad = str_replace('\\', '/', $lokal);
		$uri = 'file:' . ($pfad[0] === '/' ? '' : '/') . str_replace(['%2F', '%3A'], ['/', ':'], rawurlencode($pfad)) . '?mode=ro&immutable=1';
		try {
			$db = new PDO('sqlite:' . $uri, null, null, [
				PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
				PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY,
			]);
			$fassung = $db->query("SELECT wert FROM info WHERE name='fassung'")->fetchColumn();
		} catch (\PDOException) {
			throw new Hinweis($kaputt, 409);
		}
		if ($fassung !== '1') {
			throw new Hinweis($this->l->t('The library file has a version this app does not know.'), 409);
		}
		return $db;
	}

	public function info(PDO $db): array {
		$i = $db->query('SELECT name, wert FROM info')->fetchAll(PDO::FETCH_KEY_PAIR);
		return [
			'am' => (int)($i['am'] ?? 0),
			'status' => json_decode((string)($i['status'] ?? ''), true) ?: [],
			'gruppen' => json_decode((string)($i['gruppen'] ?? ''), true) ?: [],
		];
	}

	/** Schlagworte zum Stöbern (nur vorhandene, mit Anzahl), Taktarten und Stand */
	public function schlagworte(string $uid): array {
		$db = $this->bestand($this->noten($uid));
		return $this->lesen(function () use ($db, $uid) {
			$info = $this->info($db);
			$anzahl = $db->query('SELECT name, count(*) FROM schlagwort GROUP BY name')->fetchAll(PDO::FETCH_KEY_PAIR);
			$gruppen = [];
			foreach ($info['gruppen'] as $gruppe => $namen) {
				$tags = [];
				foreach ((array)$namen as $n) {
					if (isset($anzahl[$n])) {
						$tags[] = ['name' => $n, 'anzahl' => (int)$anzahl[$n]];
					}
				}
				if ($tags) {
					$gruppen[] = ['name' => (string)$gruppe, 'tags' => $tags];
				}
			}
			$takte = $db->query("SELECT DISTINCT takt FROM anfang WHERE takt IS NOT NULL AND takt<>''")->fetchAll(PDO::FETCH_COLUMN);
			natsort($takte);
			return ['gruppen' => $gruppen, 'takte' => array_values($takte), 'stand' => $info['am'], 'status' => (object)$info['status']];
		});
	}

	/** Eingaben aus der Adresse prüfen; ungültig => InvalidArgumentException mit Meldung in der Sprache von $l */
	public static function eingaben(array $roh, ?IL10N $l = null): array {
		$text = static function (string $name, int $max) use ($roh, $l): string {
			$w = $roh[$name] ?? '';
			if (!is_scalar($w) || strlen((string)$w) > $max || !mb_check_encoding((string)$w, 'UTF-8')) {
				throw new \InvalidArgumentException($l?->t('Invalid input for “%s”.', [$name]) ?? "Invalid input for “{$name}”.");
			}
			return trim((string)$w);
		};
		$zahl = static function (string $name, int $von, int $bis) use ($text, $l): ?int {
			$w = $text($name, 12);
			if ($w === '') {
				return null;
			}
			if (preg_match('/^-?\d{1,9}$/D', $w) !== 1 || (int)$w < $von || (int)$w > $bis) {
				throw new \InvalidArgumentException($l?->t('“%1$s” must be a number from %2$s to %3$s.', [$name, $von, $bis]) ?? "“{$name}” must be a number from $von to $bis.");
			}
			return (int)$w;
		};
		$takt = $text('takt', 12);
		if ($takt !== '' && preg_match('#^\d{1,2}/\d{1,2}$#D', $takt) !== 1) {
			throw new \InvalidArgumentException($l?->t('A time signature looks like this: 3/4') ?? 'A time signature looks like this: 3/4');
		}
		$tags = $roh['tags'] ?? [];
		$tags = $tags === '' || $tags === null ? [] : (array)$tags;
		if (count($tags) > 20 || array_filter($tags, static fn ($t) => !is_string($t) || strlen($t) > 100)) {
			throw new \InvalidArgumentException($l?->t('Invalid tags.') ?? 'Invalid tags.');
		}
		return [
			'q' => $text('q', 500),
			'melodie' => $text('melodie', 300),
			'tonart_egal' => !in_array($roh['tonart_egal'] ?? true, ['0', 'false', 0, false], true),
			'takt' => $takt,
			'vorzeichen' => $zahl('vorzeichen', -7, 7),
			'schwierigkeit' => $zahl('schwierigkeit', 1, 5),
			'tags' => array_values(array_filter($tags, static fn ($t) => $t !== '')),
			'limit' => $zahl('limit', 1, 100) ?? 20,
			'offset' => $zahl('offset', 0, 1000000) ?? 0,
		];
	}

	public function suchen(string $uid, array $roh): array {
		$noten = $this->noten($uid);
		$p = self::eingaben($roh, $this->l);
		$db = $this->bestand($noten);
		return $this->lesen(function () use ($db, $noten, $uid, $p) {
			$am = $this->info($db)['am'];
			$leer = Suche::falten($p['q']) === '' && $p['melodie'] === '' && $p['takt'] === ''
				&& $p['vorzeichen'] === null && $p['schwierigkeit'] === null && !$p['tags'];
			$suche = new Suche($db, $this->uebersetzer());
			$liste = $leer ? [] : $suche->finden($p);
			$gesamt = count($liste);
			$treffer = [];
			// Nur die ausgegebenen Treffer prüfen; fehlende Dateien werden übersprungen
			for ($i = $p['offset']; $i < $gesamt && count($treffer) < $p['limit'] && $i < $p['offset'] + 5 * $p['limit']; $i++) {
				$z = $suche->zeile($liste[$i]);
				$t = $this->treffer($uid, $noten, $db, $z);
				if ($t !== null) {
					$treffer[] = $t;
				}
			}
			return ['treffer' => $treffer, 'gesamt' => $gesamt, 'mehr' => $i < $gesamt, 'naechster' => $i, 'stand' => $am];
		});
	}

	/** Die Datei eines Treffers: bei Bilder-Stücken das Bild der Seite, sonst die Datei selbst */
	private function datei(Folder $noten, PDO $db, array $z): ?File {
		$pfade = [$z['pfad']];
		if ($z['dateiart'] === 'bilder') {
			$q = $db->prepare('SELECT pfad FROM datei WHERE stueck=? ORDER BY nr LIMIT 1 OFFSET ' . max(0, ($z['seite'] ?? 1) - 1));
			$q->execute([$z['stueck']]);
			$pfade = $q->fetchAll(PDO::FETCH_COLUMN);
		}
		foreach ($pfade as $pfad) {
			try {
				$node = $noten->get((string)$pfad);
			} catch (\Exception) {
				continue;
			}
			if ($node instanceof File && $node->isReadable()) {
				return $node;
			}
		}
		return null;
	}

	private function treffer(string $uid, Folder $noten, PDO $db, array $z): ?array {
		$node = $this->datei($noten, $db, $z);
		if ($node === null) {
			return null;
		}
		$relativ = ltrim((string)$this->rootFolder->getUserFolder($uid)->getRelativePath($node->getPath()), '/');
		$id = $node->getId();
		$pdf = $node->getMimetype() === 'application/pdf';
		$params = ['fileid' => $id] + ($z['seite'] !== null && $pdf ? ['seite' => $z['seite']] : []);
		return [
			'titel' => $z['titel'],
			'gedruckt' => $z['gedruckt'],
			'komponist' => $z['komponist'],
			'arrangeur' => $z['arrangeur'],
			'datei' => $relativ,
			'datei_id' => $id,
			'seite' => $z['seite'],
			'sammelband' => $z['sammelband'],
			'tonart' => $z['tonart'],
			'takt' => $z['takt'],
			'melodie' => $z['melodie'],
			'sprache' => $z['sprache'],
			'schlagworte' => $z['schlagworte'],
			'schwierigkeit' => $z['schwierigkeit'],
			'textanfang' => $z['textanfang'],
			'link' => $this->url->linkToRouteAbsolute('sheet_music_restorer.page.oeffnen', $params),
			'treffer' => $z['treffer'],
			'zeigen' => $this->url->linkToRouteAbsolute('files.View.showFile', ['fileid' => $id]),
			'abspielen' => $z['art'] === 's' && isset($this->spielbar($db)[$z['stueck']])
				? $this->url->linkToRoute('sheet_music_restorer.abspielen.player', ['stueck' => $z['stueck']]) : '',
			'aufbereitet' => isset($this->aufbereitet($db)[$z['stueck']]),
			// Bei Liedern aus Bänden wäre das Vorschaubild das falsche Titelblatt
			'vorschau' => $z['seite'] === null && $this->preview->isMimeSupported($node->getMimetype())
				? $this->url->linkToRoute('core.Preview.getPreviewByFileId', ['fileId' => $id, 'x' => 192, 'y' => 272, 'a' => 1]) : '',
		];
	}

	/** @return array<int,int> Stück => Seiten; leer, solange der PC noch keine Spieldaten liefert */
	private function spielbar(PDO $db): array {
		if ($this->spielbar === null) {
			$da = $db->query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='spielbar'")->fetchColumn();
			$this->spielbar = $da ? $db->query('SELECT stueck, seiten FROM spielbar')->fetchAll(PDO::FETCH_KEY_PAIR) : [];
		}
		return $this->spielbar;
	}

	/** @return array<int,int> Stücke, deren Datei schon die aufbereitete Fassung ist; leer bei einem älteren Bestand */
	private function aufbereitet(PDO $db): array {
		if ($this->aufbereitet === null) {
			$da = $db->query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='aufbereitet'")->fetchColumn();
			$this->aufbereitet = $da ? array_flip($db->query('SELECT stueck FROM aufbereitet')->fetchAll(PDO::FETCH_COLUMN)) : [];
		}
		return $this->aufbereitet;
	}

	/** Alle abspielbaren Stücke, deren Noten dieser Nutzer lesen darf */
	public function abspielliste(string $uid): array {
		$noten = $this->noten($uid);
		$db = $this->bestand($noten);
		return $this->lesen(function () use ($noten, $db) {
			$suche = new Suche($db, $this->uebersetzer());
			$r = [];
			foreach ($this->spielbar($db) as $id => $seiten) {
				$z = $db->query('SELECT 1 FROM stueck WHERE id=' . (int)$id)->fetchColumn() ? $suche->zeile([0, '', 's', (int)$id, [], null]) : null;
				if ($z !== null && $this->datei($noten, $db, $z) !== null) {
					$r[] = ['id' => (int)$id, 'titel' => (string)$z['titel'], 'komponist' => (string)$z['komponist'], 'seiten' => (int)$seiten];
				}
			}
			usort($r, static fn ($a, $b) => strnatcasecmp($a['titel'], $b['titel']));
			return $r;
		});
	}

	/** Ein Stück zum Abspielen; nur, wenn der Nutzer auch die Noten selbst öffnen darf */
	public function spielstueck(string $uid, int $stueck): array {
		foreach ($this->abspielliste($uid) as $s) {
			if ($s['id'] === $stueck) {
				return $s;
			}
		}
		throw new Hinweis($this->l->t('This piece cannot be played yet.'), 404);
	}

	/** Spieldaten, Akkorde oder Seitenbild; $name kommt aus der Route und ist dort auf feste Muster begrenzt */
	public function spieldatei(string $uid, int $stueck, string $name): File {
		$this->spielstueck($uid, $stueck);
		try {
			$node = $this->noten($uid)->get('_SheetMusicRestorer/abspielen/' . $stueck . '/' . $name);
		} catch (\Exception) {
			$node = null;
		}
		if (!$node instanceof File || !$node->isReadable()) {
			throw new Hinweis($this->l->t('The playback data is not fully on Nextcloud yet.'), 404);
		}
		return $node;
	}

	/**
	 * Akkorde und Exportdateien eines Stücks, soweit schon auf der Nextcloud: ['akkorde' | 'akkordpdf' | 'musicxml' | 'mid' => File].
	 * Zum Herunterladen nur, wenn weder die Noten noch die Datei selbst mit Download-Verbot freigegeben sind.
	 */
	public function zugaben(string $uid, int $stueck): array {
		$this->spielstueck($uid, $stueck);
		$noten = $this->noten($uid);
		try {
			$ordner = $noten->get('_SheetMusicRestorer/abspielen/' . $stueck);
		} catch (\Exception) {
			return [];
		}
		if (!$ordner instanceof Folder) {
			return [];
		}
		$db = $this->bestand($noten);
		[$original] = $this->lesen(fn () => [$this->datei($noten, $db, (new Suche($db, $this->uebersetzer()))->zeile([0, '', 's', $stueck, [], null]))]);
		$laden = $original !== null && $this->ladbar($original);
		$r = [];
		foreach ($ordner->getDirectoryListing() as $node) {
			if (!$node instanceof File || !$node->isReadable()) {
				continue;
			}
			$art = match ($node->getName()) {
				'akkorde.json' => 'akkorde',
				'akkorde.pdf' => 'akkordpdf',
				default => pathinfo($node->getName(), PATHINFO_EXTENSION),
			};
			if ($art === 'akkorde' || (in_array($art, ['akkordpdf', 'musicxml', 'mid'], true) && $laden && $this->ladbar($node))) {
				$r[$art] = $node;
			}
		}
		return $r;
	}

	/** Eine Datei des Noten-Ordners über ihre ID, nie über einen Pfad aus der Adresse */
	public function ausOrdner(string $uid, int $fileid): File {
		$node = $this->noten($uid)->getFirstNodeById($fileid);
		if (!$node instanceof File || !$node->isReadable()) {
			throw new Hinweis($this->l->t('This file is not (or no longer) in the sheet music folder.'), 404);
		}
		return $node;
	}

	/** false, wenn eine Freigabe das Herunterladen verbietet */
	public function ladbar(File $node): bool {
		$speicher = $node->getStorage();
		if (!$speicher->instanceOfStorage('OCA\\Files_Sharing\\SharedStorage')) {
			return true;
		}
		/** @var \OCA\Files_Sharing\SharedStorage $speicher */
		return $speicher->getShare()->getAttributes()?->getAttribute('permissions', 'download') !== false;
	}

	/** Ziel zum Öffnen: ['pdf' => Adresse des Betrachters oder null, 'zeigen' => Files, 'name'] */
	public function oeffnen(string $uid, int $fileid, int $seite): array {
		$node = $this->ausOrdner($uid, $fileid);
		$zeigen = $this->url->linkToRoute('files.View.showFile', ['fileid' => $fileid]);
		$pdf = null;
		if ($node->getMimetype() === 'application/pdf' && $this->appManager->isEnabledForUser('files_pdfviewer') && $this->ladbar($node)) {
			// Unkodierter Pfad: den kodiert der Betrachter selbst
			$datei = $this->url->linkToRoute('sheet_music_restorer.page.pdf', ['fileid' => $fileid, 'name' => 'x']);
			$datei = substr($datei, 0, -1) . str_replace('/', '_', $node->getName());
			$pdf = $this->url->linkToRoute('files_pdfviewer.display.showPdfViewer') . '?file=' . rawurlencode($datei) . '#page=' . max(1, $seite);
		}
		return ['pdf' => $pdf, 'zeigen' => $zeigen, 'name' => $node->getName()];
	}

	/** Für Suche und Melodie, die ohne Nextcloud auskommen */
	private function uebersetzer(): \Closure {
		return fn (string $text, array $werte): string => $this->l->t($text, $werte);
	}

	/** Beschädigte Datei mitten im Lesen: Hinweis statt Ausnahme */
	private function lesen(callable $was): array {
		try {
			return $was();
		} catch (\PDOException) {
			throw new Hinweis($this->l->t('The library file is damaged. Your PC will replace it at the next sync.'), 409);
		}
	}
}
