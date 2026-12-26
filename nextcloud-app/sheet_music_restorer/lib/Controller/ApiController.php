<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Controller;

use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\SucheService;
use OCP\AppFramework\Http\Attribute\ApiRoute;
use OCP\AppFramework\Http\Attribute\NoAdminRequired;
use OCP\AppFramework\Http\Attribute\UserRateLimit;
use OCP\AppFramework\Http\DataResponse;
use OCP\AppFramework\OCS\OCSBadRequestException;
use OCP\AppFramework\OCS\OCSException;
use OCP\AppFramework\OCSController;
use OCP\IRequest;

/** Nur lesend; auch für den MCP Connector. */
class ApiController extends OCSController {
	public function __construct(
		IRequest $request,
		private ?string $userId,
		private SucheService $suche,
	) {
		parent::__construct('sheet_music_restorer', $request);
	}

	#[NoAdminRequired]
	#[UserRateLimit(limit: 600, period: 600)]
	#[ApiRoute(verb: 'GET', url: '/api/v1/suche')]
	public function suche(): DataResponse {
		// Rohwerte selbst prüfen, damit falsche Typen eine 400 mit Meldung geben
		return $this->antwort(fn () => $this->suche->suchen((string)$this->userId, $this->request->getParams()));
	}

	#[NoAdminRequired]
	#[UserRateLimit(limit: 600, period: 600)]
	#[ApiRoute(verb: 'GET', url: '/api/v1/schlagworte')]
	public function schlagworte(): DataResponse {
		return $this->antwort(fn () => $this->suche->schlagworte((string)$this->userId));
	}

	private function antwort(callable $was): DataResponse {
		try {
			return new DataResponse($was());
		} catch (\InvalidArgumentException $e) {
			throw new OCSBadRequestException($e->getMessage());
		} catch (Hinweis $e) {
			throw new OCSException($e->getMessage(), $e->getCode());
		}
	}
}
