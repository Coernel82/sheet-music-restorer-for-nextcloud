<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Controller;

use OCA\SheetMusicRestorer\Http\Teilantwort;
use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\SucheService;
use OCP\AppFramework\Controller;
use OCP\AppFramework\Http\Attribute\FrontpageRoute;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\Attribute\NoCSRFRequired;
use OCP\AppFramework\Http\ContentSecurityPolicy;
use OCP\AppFramework\Http\RedirectResponse;
use OCP\AppFramework\Http\Response;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\IL10N;
use OCP\IRequest;
use OCP\IURLGenerator;

class PageController extends Controller {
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
	#[FrontpageRoute(verb: 'GET', url: '/')]
	public function index(): TemplateResponse {
		try {
			$this->suche->noten((string)$this->userId);
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		$antwort = new TemplateResponse('sheet_music_restorer', 'seite', [
			'suche' => $this->url->linkToOCSRouteAbsolute('sheet_music_restorer.api.suche'),
			'schlagworte' => $this->url->linkToOCSRouteAbsolute('sheet_music_restorer.api.schlagworte'),
			'abspielliste' => $this->url->linkToRoute('sheet_music_restorer.abspielen.liste'),
			'hilfe' => $this->url->linkToRoute('sheet_music_restorer.page.hilfe'),
		]);
		$csp = new ContentSecurityPolicy();
		$csp->addAllowedFrameDomain("'self'");
		$antwort->setContentSecurityPolicy($csp);
		return $antwort;
	}

	/** Was das Programm tut, wie Noten hinzukommen, was aussortiert wird */
	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/hilfe')]
	public function hilfe(mixed $innen = null): TemplateResponse {
		return new TemplateResponse('sheet_music_restorer', 'hilfe', ['innen' => $innen !== null, 'zurueck' => $this->url->linkToRoute('sheet_music_restorer.page.index')]);
	}

	/** Liste der Treffer und globale Suche verlinken hierher; verlangt die Anmeldung und ändert nichts */
	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/oeffnen/{fileid}', requirements: ['fileid' => '\d+'])]
	public function oeffnen(int $fileid, mixed $seite = 1, mixed $innen = null): Response {
		try {
			$ziel = $this->suche->oeffnen((string)$this->userId, $fileid, is_scalar($seite) ? (int)$seite : 1);
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		if ($ziel['pdf'] === null) {
			return new RedirectResponse($ziel['zeigen']);
		}
		// Der PDF-Betrachter läuft nur in einem Rahmen (allein geöffnet springt er zur Startseite)
		$antwort = new TemplateResponse('sheet_music_restorer', 'oeffnen', $ziel + [
			'zurueck' => $this->url->linkToRoute('sheet_music_restorer.page.index'),
			'innen' => $innen !== null,
		], TemplateResponse::RENDER_AS_BASE);
		$csp = new ContentSecurityPolicy();
		$csp->addAllowedFrameDomain("'self'");
		$antwort->setContentSecurityPolicy($csp);
		return $antwort;
	}

	/** Das PDF für den Betrachter, stückweise; der Name am Ende dient nur der Anzeige */
	#[NoAdminRequired]
	#[NoCSRFRequired]
	#[FrontpageRoute(verb: 'GET', url: '/pdf/{fileid}/{name}', requirements: ['fileid' => '\d+', 'name' => '[^/]+'])]
	public function pdf(int $fileid, string $name): Response {
		try {
			$datei = $this->suche->ausOrdner((string)$this->userId, $fileid);
		} catch (Hinweis $e) {
			return $this->hinweis($e);
		}
		if ($datei->getMimetype() !== 'application/pdf' || !$this->suche->ladbar($datei)) {
			return $this->hinweis(new Hinweis($this->l->t('This file cannot be shown here.'), 403));
		}
		return new Teilantwort($datei, $this->request->getHeader('Range'));
	}

	private function hinweis(Hinweis $e): TemplateResponse {
		$antwort = new TemplateResponse('sheet_music_restorer', 'hinweis', ['text' => $e->getMessage()]);
		$antwort->setStatus($e->getCode());
		return $antwort;
	}
}
