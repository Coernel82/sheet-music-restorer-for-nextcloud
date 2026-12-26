<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Controller;

use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\SucheService;
use OCP\AppFramework\Controller;
use OCP\AppFramework\Http\Attribute\FrontpageRoute;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\Attribute\NoCSRFRequired;
use OCP\AppFramework\Http\DataDisplayResponse;
use OCP\AppFramework\Http\DataDownloadResponse;
use OCP\AppFramework\Http\DataResponse;
use OCP\AppFramework\Http\Response;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\IL10N;
use OCP\IRequest;
use OCP\IURLGenerator;

/** Noten abspielen: liest nur, was der PC unter _SheetMusicRestorer/abspielen ablegt */
class AbspielenController extends Controller {
	public function __construct(
		IRequest $request,
		private ?string $userId,
		private SucheService $suche,
		private IURLGenerator $url,
		private IL10N $l,
	) {
		parent::__construct('sheet_music_restorer', $request);
	}

	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/abspielen')]
	public function liste(mixed $innen = null): TemplateResponse {
		try {
			$stuecke = $this->suche->abspielliste((string)$this->userId);
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		foreach ($stuecke as &$s) {
			$s['link'] = $this->url->linkToRoute('sheet_music_restorer.abspielen.player', ['stueck' => $s['id']] + ($innen !== null ? ['innen' => 1] : []));
			$s['bild'] = $this->url->linkToRoute('sheet_music_restorer.abspielen.datei', ['stueck' => $s['id'], 'name' => 'seite_1.webp']);
		}
		return new TemplateResponse('sheet_music_restorer', 'abspielliste', ['stuecke' => $stuecke, 'innen' => $innen !== null, 'zurueck' => $this->url->linkToRoute('sheet_music_restorer.page.index')]);
	}

	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/abspielen/{stueck}', requirements: ['stueck' => '\d+'])]
	public function player(int $stueck, mixed $innen = null): TemplateResponse {
		try {
			$s = $this->suche->spielstueck((string)$this->userId, $stueck);
			$zugaben = $this->suche->zugaben((string)$this->userId, $stueck);
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		$dateien = [];
		foreach (['akkordpdf' => $this->l->t('PDF with chords'), 'musicxml' => 'MusicXML', 'mid' => 'MIDI'] as $art => $name) {
			if (isset($zugaben[$art])) {
				// In der Android-App öffnet ein Download den Browser; dort führt der Link im Rahmen zur Datei in „Dateien“
				$dateien[] = ['art' => $name, 'link' => $innen !== null
					? $this->url->linkToRoute('files.View.showFile', ['fileid' => $zugaben[$art]->getId(), 'openfile' => 'false'])
					: $this->url->linkToRoute('sheet_music_restorer.abspielen.export', ['stueck' => $stueck, 'art' => $art])];
			}
		}
		return new TemplateResponse('sheet_music_restorer', 'abspielen', [
			'akkorde' => isset($zugaben['akkorde']) ? $this->url->linkToRoute('sheet_music_restorer.abspielen.datei', ['stueck' => $stueck, 'name' => 'akkorde.json']) : null,
			'dateien' => $dateien,
			'titel' => $s['titel'],
			'spiel' => $this->url->linkToRoute('sheet_music_restorer.abspielen.datei', ['stueck' => $stueck, 'name' => 'spiel.json']),
			'bilder' => str_replace('seite_1.', 'seite_NUMMER.', $this->url->linkToRoute('sheet_music_restorer.abspielen.datei', ['stueck' => $stueck, 'name' => 'seite_1.webp'])),
			'klang' => preg_replace('#QUELLEN\.txt.*$#', '', $this->url->linkTo('sheet_music_restorer', 'klang/QUELLEN.txt')),
			'zurueck' => $this->url->linkToRoute('sheet_music_restorer.page.index'),
			'innen' => $innen !== null,
		], TemplateResponse::RENDER_AS_BASE);
	}

	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/abspielen/{stueck}/{name}', requirements: ['stueck' => '\d+', 'name' => 'spiel\.json|akkorde\.json|seite_\d{1,3}\.webp'])]
	public function datei(int $stueck, string $name): Response {
		try {
			$datei = $this->suche->spieldatei((string)$this->userId, $stueck, $name);
			$inhalt = $datei->getContent();
		} catch (Hinweis $e) {
			return new DataResponse(['fehler' => $e->getMessage()], $e->getCode());
		}
		$bild = str_ends_with($name, '.webp');
		$antwort = new DataDisplayResponse($inhalt, 200, ['Content-Type' => $bild ? 'image/webp' : 'application/json; charset=utf-8', 'X-Content-Type-Options' => 'nosniff']);
		if ($bild) {
			$antwort->cacheFor(7 * 86400);   // die Adresse trägt den Stand der Spieldaten
		}
		return $antwort;
	}

	/** Akkord-PDF, MusicXML oder MIDI, wie der PC sie abgelegt hat */
	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/abspielen/{stueck}/export/{art}', requirements: ['stueck' => '\d+', 'art' => 'akkordpdf|musicxml|mid'])]
	public function export(int $stueck, string $art): Response {
		try {
			$datei = $this->suche->zugaben((string)$this->userId, $stueck)[$art]
				?? throw new Hinweis($this->l->t('This file does not exist for the piece, or you may not download it.'), 404);
			// akkorde.pdf heißt auf der Nextcloud bei jedem Stück gleich; heruntergeladen trägt sie den Titel
			$name = $art !== 'akkordpdf' ? $datei->getName()
				: trim(preg_replace('#[\\\\/:*?"<>|\x00-\x1f]+#', ' ', $this->suche->spielstueck((string)$this->userId, $stueck)['titel'])) . ' (' . $this->l->t('Chords') . ').pdf';
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		return new DataDownloadResponse($datei->getContent(), $name, match ($art) { 'akkordpdf' => 'application/pdf', 'mid' => 'audio/midi', default => 'application/vnd.recordare.musicxml+xml' });
	}

	private function hinweis(Hinweis $e): TemplateResponse {
		$antwort = new TemplateResponse('sheet_music_restorer', 'hinweis', ['text' => $e->getMessage()]);
		$antwort->setStatus($e->getCode());
		return $antwort;
	}
}
