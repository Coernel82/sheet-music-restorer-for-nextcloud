<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\BackgroundJob;

use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\TagService;
use OCP\AppFramework\Utility\ITimeFactory;
use OCP\BackgroundJob\TimedJob;
use Psr\Log\LoggerInterface;

class TagsJob extends TimedJob {
	public function __construct(
		ITimeFactory $time,
		private TagService $tags,
		private LoggerInterface $logger,
	) {
		parent::__construct($time);
		$this->setInterval(3600);
	}

	protected function run($argument): void {
		try {
			if ($this->tags->faellig()) {
				$this->tags->abgleichen();
			}
		} catch (Hinweis $e) {
			$this->logger->info('Schlagworte nicht abgeglichen: ' . $e->getMessage(), ['app' => 'sheet_music_restorer']);
		}
	}
}
