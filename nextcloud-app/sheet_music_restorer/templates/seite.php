<?php
\OCP\Util::addScript('sheet_music_restorer', 'sprache');
\OCP\Util::addScript('sheet_music_restorer', 'teilen');
\OCP\Util::addScript('sheet_music_restorer', 'katalog');
\OCP\Util::addScript('sheet_music_restorer', 'suche');
\OCP\Util::addStyle('sheet_music_restorer', 'suche');
?>
<div id="sheet_music_restorer"
	data-suche="<?php p($_['suche']); ?>" data-schlagworte="<?php p($_['schlagworte']); ?>">
	<div class="nb-seite">
		<h2 class="hidden-visually"><?php p($l->t('Search sheet music')); ?></h2>
		<form id="nb-form" role="search">
			<div class="nb-zeile">
				<input type="search" id="nb-q" aria-label="<?php p($l->t('Title, composer, lyrics, folder')); ?>" placeholder="<?php p($l->t('Title, composer, lyrics …')); ?>" autocomplete="off" enterkeyhint="search">
				<button type="button" id="nb-filterknopf" aria-expanded="false" aria-controls="nb-filter"><?php p($l->t('Filters')); ?><span id="nb-filterzahl" hidden></span></button>
			</div>
		</form>
		<div id="nb-aktiv" class="nb-chips"></div>

		<aside id="nb-filter" aria-label="<?php p($l->t('Melody and filters')); ?>" hidden>
			<div class="nb-filterkopf"><h3><?php p($l->t('Melody and filters')); ?></h3><button type="button" id="nb-zu" aria-label="<?php p($l->t('Close filters')); ?>">×</button></div>
			<div class="nb-filterinhalt">
				<label for="nb-melodie"><?php p($l->t('Opening melody')); ?></label>
				<p class="nb-leise"><?php p($l->t('Note names, e.g. g g a g c b (b is B, bb is B♭)')); ?></p>
				<input type="text" id="nb-melodie" autocomplete="off" autocapitalize="off" spellcheck="false">
				<div class="nb-klavier" role="group" aria-label="<?php p($l->t('Piano keyboard')); ?>">
					<?php foreach ([['C', 'Cis'], ['D', 'Es'], ['E', null], ['F', 'Fis'], ['G', 'As'], ['A', 'B'], ['H', null]] as [$weiss, $schwarz]) { ?>
						<div class="nb-taste">
							<button type="button" class="nb-weiss" data-ton="<?php p(strtolower($weiss)); ?>"><?php p($weiss); ?></button>
							<?php if ($schwarz !== null) { ?><button type="button" class="nb-schwarz" data-ton="<?php p(strtolower($schwarz)); ?>"><?php p($schwarz); ?></button><?php } ?>
						</div>
					<?php } ?>
				</div>
				<div class="nb-zeile">
					<button type="button" id="nb-ton-weg">⌫ <?php p($l->t('Last note')); ?></button>
					<button type="button" id="nb-toene-leer"><?php p($l->t('Clear notes')); ?></button>
				</div>
				<label class="nb-haken"><input type="checkbox" id="nb-egal" checked> <?php p($l->t('Relative key: only the intervals count, c d e f g also finds d e f♯ g a')); ?></label>
				<div class="nb-felder">
					<label><?php p($l->t('Time signature')); ?><select id="nb-takt"><option value=""><?php p($l->t('any')); ?></option></select></label>
					<label><?php p($l->t('Key signature')); ?><select id="nb-vorzeichen"><option value=""><?php p($l->t('any')); ?></option>
						<?php for ($v = -7; $v <= 7; $v++) { ?>
							<option value="<?php p($v); ?>"><?php p($v === 0 ? $l->t('none') : ($v < 0 ? abs($v) . ' ♭' : ($v === 1 ? $l->t('%s sharp', [$v]) : $l->t('%s sharps', [$v])))); ?></option>
						<?php } ?>
					</select></label>
					<label id="nb-schwer-alt"><?php p($l->t('Difficulty')); ?><select id="nb-schwierigkeit"><option value=""><?php p($l->t('any')); ?></option>
						<?php for ($s = 1; $s <= 5; $s++) { ?><option value="<?php p($s); ?>"><?php p($l->t('at most %s', [$s])); ?></option><?php } ?>
					</select></label>
				</div>
				<section id="nb-katalog" aria-labelledby="nb-katalog-titel" hidden></section>
			</div>
			<div class="nb-filterfuss">
				<button type="button" id="nb-leeren"><?php p($l->t('Reset')); ?></button>
				<button type="button" class="primary" id="nb-fertig"><?php p($l->t('Show results')); ?></button>
			</div>
		</aside>

		<a id="nb-abspielliste" class="nb-zeigen" href="<?php p($_['abspielliste']); ?>">▶&#xFE0E; <?php p($l->t('Sheet music to play')); ?></a>
		<a id="nb-hilfe" class="nb-zeigen" href="<?php p($_['hilfe']); ?>"><?php p($l->t('Help')); ?></a>
		<details id="nb-stoebern"><summary><?php p($l->t('Tags')); ?></summary><div id="nb-gruppen"></div><button type="button" class="primary" id="nb-hin" hidden></button></details>
		<div id="nb-arten" class="nb-chips" role="group" aria-label="<?php p($l->t('What is available')); ?>" hidden></div>
		<p id="nb-meldung" class="nb-leise" role="status" aria-live="polite"></p>
		<div id="nb-treffer"></div>
		<button type="button" id="nb-mehr" hidden><?php p($l->t('Load more')); ?></button>
		<details id="nb-status" hidden><summary><?php p($l->t('Library status')); ?></summary><p></p></details>
	</div>
</div>
