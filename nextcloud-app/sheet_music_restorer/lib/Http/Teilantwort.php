<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Http;

use OCP\AppFramework\Http;
use OCP\AppFramework\Http\ICallbackResponse;
use OCP\AppFramework\Http\IOutput;
use OCP\AppFramework\Http\Response;
use OCP\Files\File;

/**
 * Ein PDF mit "Accept-Ranges" und Range-Anfragen. WebDAV meldet das beim normalen GET nicht,
 * deshalb lädt der Betrachter Sammelbände von dort immer ganz, bevor er eine Seite zeigt.
 */
class Teilantwort extends Response implements ICallbackResponse {
	private int $von = 0;
	private int $laenge;

	public function __construct(
		private File $datei,
		string $range,
	) {
		parent::__construct();
		$groesse = (int)$datei->getSize();
		$this->laenge = $groesse;
		$this->addHeader('Content-Type', 'application/pdf');
		$this->addHeader('Content-Disposition', 'inline');
		$this->addHeader('Accept-Ranges', 'bytes');
		$this->cacheFor(0);
		// nur ein einzelner Bereich, alles andere bekommt die ganze Datei
		if (preg_match('/^bytes=(\d*)-(\d*)$/D', $range, $m) === 1 && ($m[1] !== '' || $m[2] !== '')) {
			$von = $m[1] === '' ? max(0, $groesse - (int)$m[2]) : (int)$m[1];
			$bis = $m[1] === '' || $m[2] === '' ? $groesse - 1 : min($groesse - 1, (int)$m[2]);
			if ($von > $bis) {
				$this->setStatus(Http::STATUS_REQUEST_RANGE_NOT_SATISFIABLE);
				$this->addHeader('Content-Range', "bytes */$groesse");
				$this->laenge = 0;
			} else {
				$this->von = $von;
				$this->laenge = $bis - $von + 1;
				$this->setStatus(Http::STATUS_PARTIAL_CONTENT);
				$this->addHeader('Content-Range', "bytes $von-$bis/$groesse");
			}
		}
		$this->addHeader('Content-Length', (string)$this->laenge);
	}

	public function callback(IOutput $output): void {
		if ($this->laenge === 0) {
			return;
		}
		$f = $this->datei->fopen('r');
		if ($f === false) {
			return;
		}
		if ($this->von > 0 && fseek($f, $this->von) !== 0) {
			fclose($f);
			return;
		}
		for ($rest = $this->laenge; $rest > 0 && !feof($f) && !connection_aborted(); $rest -= strlen($teil)) {
			$teil = (string)fread($f, min(65536, $rest));
			$output->setOutput($teil);
		}
		fclose($f);
	}
}
