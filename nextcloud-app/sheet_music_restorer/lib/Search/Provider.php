<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Search;

use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\SucheService;
use OCP\IL10N;
use OCP\IURLGenerator;
use OCP\IUser;
use OCP\Search\IProvider;
use OCP\Search\ISearchQuery;
use OCP\Search\SearchResult;
use OCP\Search\SearchResultEntry;
use OCP\Server;
use Psr\Log\LoggerInterface;

class Provider implements IProvider {
	public function __construct(
		private IL10N $l,
	) {
	}

	public function getId(): string {
		return 'sheet_music_restorer';
	}

	public function getName(): string {
		return $this->l->t('Sheet music');
	}

	public function getOrder(string $route, array $routeParameters): ?int {
		return str_starts_with($route, 'sheet_music_restorer.') ? -1 : 40;
	}

	public function search(IUser $user, ISearchQuery $query): SearchResult {
		// Darf die globale Suche nie stören, deshalb alles (auch den Aufbau) abfangen
		try {
			$term = trim($query->getTerm());
			if (mb_strlen($term) < 3) {
				return SearchResult::complete($this->getName(), []);
			}
			$limit = max(1, min(5, $query->getLimit()));
			$r = Server::get(SucheService::class)->suchen($user->getUID(), [
				'q' => mb_substr($term, 0, 100), 'limit' => $limit, 'offset' => max(0, (int)$query->getCursor()),
			]);
			$url = Server::get(IURLGenerator::class);
			$icon = $url->getAbsoluteURL($url->imagePath('sheet_music_restorer', 'app-dark.svg'));
			$eintraege = [];
			foreach ($r['treffer'] as $t) {
				$lied = $t['seite'] !== null;
				$eintrag = new SearchResultEntry(
					$t['vorschau'] !== '' ? $url->getAbsoluteURL($t['vorschau']) : '',
					$t['titel'] !== '' ? $t['titel'] : $this->l->t('(untitled)'),
					$lied ? $this->l->t('Page %1$s in %2$s', [$t['seite'], $t['sammelband']]) : (string)($t['komponist'] ?? ''),
					$t['link'],
					$icon,
				);
				// Mit fileId und path öffnet die Android-App die Datei selbst; Lieder gehen auf die Seite
				if (!$lied) {
					$eintrag->addAttribute('fileId', (string)$t['datei_id']);
					$eintrag->addAttribute('path', '/' . $t['datei']);
				}
				$eintraege[] = $eintrag;
			}
			return $r['mehr']
				? SearchResult::paginated($this->getName(), $eintraege, $r['naechster'])
				: SearchResult::complete($this->getName(), $eintraege);
		} catch (Hinweis) {
			return SearchResult::complete($this->getName(), []);
		} catch (\Throwable $e) {
			Server::get(LoggerInterface::class)->warning('Notensuche fehlgeschlagen', ['app' => 'sheet_music_restorer', 'exception' => $e]);
			return SearchResult::complete($this->getName(), []);
		}
	}
}
