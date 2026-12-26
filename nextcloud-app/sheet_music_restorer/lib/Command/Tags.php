<?php

declare(strict_types=1);

namespace OCA\SheetMusicRestorer\Command;

use OCA\SheetMusicRestorer\Service\Hinweis;
use OCA\SheetMusicRestorer\Service\TagService;
use OCP\IL10N;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;

class Tags extends Command {
	public function __construct(
		private TagService $tags,
		private IL10N $l,
	) {
		parent::__construct();
	}

	protected function configure(): void {
		$this->setName('sheet_music_restorer:tags')
			->setDescription($this->l->t('Add the tags of single pieces to their files as system tags'))
			->addOption('probe', null, InputOption::VALUE_NONE, $this->l->t('only show what would happen'));
	}

	protected function execute(InputInterface $input, OutputInterface $output): int {
		$probe = (bool)$input->getOption('probe');
		try {
			$r = $this->tags->abgleichen($probe);
		} catch (Hinweis $e) {
			$output->writeln('<error>' . $e->getMessage() . '</error>');
			return self::FAILURE;
		}
		$output->writeln($probe ? $this->l->t('Dry run, nothing will be changed:') : $this->l->t('Synced:'));
		foreach (['setzen' => $this->l->t('assignments to add'), 'entfernen' => $this->l->t('assignments to remove'), 'von_hand_entfernt' => $this->l->t('newly found as removed by hand'),
			'schon_vorhanden' => $this->l->t('already set by hand'), 'unveraendert' => $this->l->t('unchanged'), 'fehlende_dateien' => $this->l->t('files not found')] as $k => $text) {
			$output->writeln("  $text: {$r[$k]}");
		}
		if ($r['neue_tags']) {
			$output->writeln('  ' . $this->l->t('new tags: %s', [implode(', ', $r['neue_tags'])]));
		}
		if ($r['gesperrte_namen']) {
			$output->writeln('  ' . $this->l->t('skipped because a restricted tag has this name: %s', [implode(', ', $r['gesperrte_namen'])]));
		}
		foreach ($r['je_tag'] as $name => $n) {
			$output->writeln("    $name: +$n");
		}
		return self::SUCCESS;
	}
}
