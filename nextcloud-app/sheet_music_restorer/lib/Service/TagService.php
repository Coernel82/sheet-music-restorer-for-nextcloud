<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Service;

use OCP\DB\QueryBuilder\IQueryBuilder;
use OCP\Files\Config\IUserMountCache;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IDBConnection;
use OCP\IL10N;
use OCP\SystemTag\ISystemTagManager;
use OCP\SystemTag\ISystemTagObjectMapper;
use PDO;

/**
 * Setzt die Schlagworte der Einzelstücke als System-Tags.
 *
 * Geschrieben wird direkt in systemtag_object_mapping: ISystemTagObjectMapper meldet jede Zuordnung als
 * TagAssignedEvent, und daraus schreibt die App "systemtags" je Datei und Nutzer einen Aktivitätseintrag.
 * Gelesen und angelegt wird über die öffentlichen Schnittstellen.
 */
class TagService {
	private const EIGEN = 1;
	private const VORHANDEN = 2;
	private const VON_HAND_ENTFERNT = 0;
	private const BLOCK = 500;

	public function __construct(
		private SucheService $suche,
		private IRootFolder $rootFolder,
		private IUserMountCache $mounts,
		private IAppConfig $appConfig,
		private IDBConnection $db,
		private ISystemTagManager $tags,
		private ISystemTagObjectMapper $zuordnungen,
		private IL10N $l,
	) {
	}

	/** Stündlich: nur wenn eingeschaltet und der Bestand neu ist */
	public function faellig(): bool {
		if ($this->appConfig->getValueString('sheet_music_restorer', 'tags', '0') !== '1') {
			return false;
		}
		return (string)$this->suche->info($this->suche->bestand($this->ordner()))['am'] !== $this->appConfig->getValueString('sheet_music_restorer', 'tags_am', '');
	}

	/** Der Noten-Ordner aus Sicht seines Besitzers */
	private function ordner(): Folder {
		$id = $this->suche->ordnerId();
		foreach ($id > 0 ? $this->mounts->getMountsForFileId($id) : [] as $mount) {
			$node = $this->rootFolder->getUserFolder($mount->getUser()->getUID())->getFirstNodeById($id);
			if ($node instanceof Folder) {
				$besitzer = $node->getOwner()?->getUID();
				$eigen = $besitzer !== null ? $this->rootFolder->getUserFolder($besitzer)->getFirstNodeById($id) : null;
				return $eigen instanceof Folder ? $eigen : $node;
			}
		}
		throw new Hinweis($this->l->t('The sheet music folder (app setting "ordner") was not found.'), 404);
	}

	/** @return array{wunsch:array<int,array<string,true>>,namen:list<string>,fehlend:int,am:int} */
	private function wunsch(Folder $noten, PDO $db): array {
		$info = $this->suche->info($db);
		$namen = [];
		foreach ($info['gruppen'] as $gruppe) {
			foreach ((array)$gruppe as $n) {
				if (is_string($n) && $n !== '' && mb_strlen($n) <= 64) {
					$namen[$n] = true;
				}
			}
		}
		$sql = "SELECT s.id, COALESCE(d.pfad, s.pfad) pfad, w.name FROM schlagwort w JOIN stueck s ON s.id=w.ref
			LEFT JOIN datei d ON d.stueck=s.id AND s.art='bilder' WHERE w.art='s' ORDER BY s.id";
		$wunsch = [];
		$ids = [];
		$fehlend = [];
		foreach ($db->query($sql, PDO::FETCH_NUM) as [, $pfad, $name]) {
			if (!isset($namen[$name])) {
				continue;
			}
			if (!array_key_exists($pfad, $ids)) {
				try {
					$node = $noten->get((string)$pfad);
					$ids[$pfad] = $node instanceof File ? $node->getId() : null;
				} catch (\Exception) {
					$ids[$pfad] = null;
				}
			}
			if ($ids[$pfad] === null) {
				$fehlend[$pfad] = true;
				continue;
			}
			$wunsch[$ids[$pfad]][$name] = true;
		}
		return ['wunsch' => $wunsch, 'namen' => array_keys($namen), 'fehlend' => count($fehlend), 'am' => $info['am']];
	}

	/** @return array<string,mixed> Zählwerte; bei $probe wird nichts verändert */
	public function abgleichen(bool $probe = false): array {
		$noten = $this->ordner();
		$db = $this->suche->bestand($noten);
		if (!$db->query('SELECT 1 FROM stueck LIMIT 1')->fetchColumn()) {
			throw new Hinweis($this->l->t('The library is empty, nothing will be changed.'), 409);
		}
		['wunsch' => $wunsch, 'namen' => $namen, 'fehlend' => $fehlend, 'am' => $am] = $this->wunsch($noten, $db);

		// Vorhandene Tags gleichen Namens mitbenutzen, aber nur sichtbare und zuweisbare
		$klein = [];
		foreach ($namen as $n) {
			$klein[mb_strtolower($n)] = $n;
		}
		$tagIds = [];
		$gesperrt = [];
		foreach ($this->tags->getAllTags(null) as $tag) {
			$n = $klein[mb_strtolower($tag->getName())] ?? null;
			if ($n === null) {
				continue;
			}
			if ($tag->isUserVisible() && $tag->isUserAssignable()) {
				$tagIds[$n] = (int)$tag->getId();
			} else {
				$gesperrt[$n] = true;
			}
		}
		$gesperrt = array_diff_key($gesperrt, $tagIds);

		$vorhanden = [];
		foreach ($tagIds as $id) {
			foreach ($this->zuordnungen->getObjectIdsForTags((string)$id, 'files') as $fid) {
				$vorhanden[$id][(int)$fid] = true;
			}
		}
		$q = $this->db->getQueryBuilder();
		$q->select('id', 'fileid', 'name', 'tagid', 'status')->from('smr_tags');
		$gemerkt = [];
		$r = $q->executeQuery();
		while ($z = $r->fetch()) {
			$gemerkt[(int)$z['fileid']][$z['name']] = [(int)$z['id'], (int)$z['tagid'], (int)$z['status']];
		}
		$r->closeCursor();

		$setzen = [];     // [fileid, name]
		$merken = [];     // [fileid, name]: hatte schon jemand gesetzt
		$entfernen = [];  // [merk-id, fileid, tagid, name]
		$hand = [];       // merk-ids
		$neu = [];
		$unveraendert = 0;
		foreach ($wunsch as $fid => $liste) {
			foreach (array_keys($liste) as $name) {
				if (isset($gesperrt[$name])) {
					continue;
				}
				$da = isset($tagIds[$name]) && isset($vorhanden[$tagIds[$name]][$fid]);
				$m = $gemerkt[$fid][$name] ?? null;
				if ($m === null) {
					if ($da) {
						$merken[] = [$fid, $name];
					} else {
						$setzen[] = [$fid, $name];
						if (!isset($tagIds[$name])) {
							$neu[$name] = true;
						}
					}
				} elseif ($m[2] !== self::VON_HAND_ENTFERNT && !$da) {
					$hand[] = $m[0];
				} else {
					$unveraendert++;
				}
			}
		}
		foreach ($gemerkt as $fid => $liste) {
			foreach ($liste as $name => [$mid, $tagid, $status]) {
				if (isset($wunsch[$fid][$name]) || $status === self::VON_HAND_ENTFERNT) {
					continue;
				}
				// Umbenannte oder nicht mehr verwaltete Tags nie anfassen
				if (($tagIds[$name] ?? null) !== $tagid) {
					continue;
				}
				if (!isset($vorhanden[$tagid][$fid])) {
					$hand[] = $mid;
				} elseif ($status === self::EIGEN) {
					$entfernen[] = [$mid, $fid, $tagid, $name];
				}
			}
		}

		$je = [];
		foreach ($setzen as [, $name]) {
			$je[$name] = ($je[$name] ?? 0) + 1;
		}
		$ergebnis = [
			'setzen' => count($setzen), 'entfernen' => count($entfernen), 'von_hand_entfernt' => count($hand),
			'schon_vorhanden' => count($merken), 'unveraendert' => $unveraendert, 'fehlende_dateien' => $fehlend,
			'neue_tags' => array_keys($neu), 'gesperrte_namen' => array_keys($gesperrt), 'je_tag' => $je,
		];
		if ($probe) {
			return $ergebnis;
		}

		foreach (array_keys($neu) as $name) {
			$tagIds[$name] = (int)$this->tags->createTag($name, true, true)->getId();
		}
		$geaendert = [];
		foreach (array_chunk($setzen, self::BLOCK) as $block) {
			$this->transaktion(function () use ($block, $tagIds, &$geaendert) {
				foreach ($block as [$fid, $name]) {
					$q = $this->db->getQueryBuilder();
					$q->insert('systemtag_object_mapping')->values([
						'objectid' => $q->createNamedParameter((string)$fid),
						'objecttype' => $q->createNamedParameter('files'),
						'systemtagid' => $q->createNamedParameter($tagIds[$name], IQueryBuilder::PARAM_INT),
					])->executeStatement();
					$this->merken($fid, $name, $tagIds[$name], self::EIGEN);
					$geaendert[$tagIds[$name]] = true;
				}
			});
		}
		foreach (array_chunk($entfernen, self::BLOCK) as $block) {
			$this->transaktion(function () use ($block, &$geaendert) {
				foreach ($block as [$mid, $fid, $tagid]) {
					$q = $this->db->getQueryBuilder();
					$q->delete('systemtag_object_mapping')
						->where($q->expr()->eq('objectid', $q->createNamedParameter((string)$fid)))
						->andWhere($q->expr()->eq('objecttype', $q->createNamedParameter('files')))
						->andWhere($q->expr()->eq('systemtagid', $q->createNamedParameter($tagid, IQueryBuilder::PARAM_INT)))
						->executeStatement();
					$q = $this->db->getQueryBuilder();
					$q->delete('smr_tags')->where($q->expr()->eq('id', $q->createNamedParameter($mid, IQueryBuilder::PARAM_INT)))->executeStatement();
					$geaendert[$tagid] = true;
				}
			});
		}
		$this->transaktion(function () use ($merken, $tagIds, $hand) {
			foreach ($merken as [$fid, $name]) {
				$this->merken($fid, $name, $tagIds[$name], self::VORHANDEN);
			}
			foreach ($hand as $mid) {
				$q = $this->db->getQueryBuilder();
				$q->update('smr_tags')->set('status', $q->createNamedParameter(self::VON_HAND_ENTFERNT, IQueryBuilder::PARAM_INT))
					->where($q->expr()->eq('id', $q->createNamedParameter($mid, IQueryBuilder::PARAM_INT)))->executeStatement();
			}
		});
		if ($geaendert) {
			// wie der Mapper von Nextcloud: Zwischenspeicher der Clients für diese Tags ungültig machen
			$q = $this->db->getQueryBuilder();
			$q->update('systemtag')->set('etag', $q->createNamedParameter(md5((string)microtime(true))))
				->where($q->expr()->in('id', $q->createNamedParameter(array_keys($geaendert), IQueryBuilder::PARAM_INT_ARRAY)))
				->executeStatement();
		}
		$this->appConfig->setValueString('sheet_music_restorer', 'tags_am', (string)$am);
		return $ergebnis;
	}

	private function merken(int $fid, string $name, int $tagid, int $status): void {
		$q = $this->db->getQueryBuilder();
		$q->insert('smr_tags')->values([
			'fileid' => $q->createNamedParameter($fid, IQueryBuilder::PARAM_INT),
			'name' => $q->createNamedParameter($name),
			'tagid' => $q->createNamedParameter($tagid, IQueryBuilder::PARAM_INT),
			'status' => $q->createNamedParameter($status, IQueryBuilder::PARAM_INT),
		])->executeStatement();
	}

	private function transaktion(callable $was): void {
		$this->db->beginTransaction();
		try {
			$was();
			$this->db->commit();
		} catch (\Throwable $e) {
			$this->db->rollBack();
			throw $e;
		}
	}
}
