<?php
\OCP\Util::addScript('sheet_music_restorer', 'sprache');
\OCP\Util::addScript('sheet_music_restorer', 'abspielliste');
\OCP\Util::addScript('sheet_music_restorer', 'listenfilter');
\OCP\Util::addStyle('sheet_music_restorer', 'suche');
?>
<div id="sheet_music_restorer">
	<div class="nb-seite">
		<?php if (!$_['innen']) { ?><a class="nb-zurueck" href="<?php p($_['zurueck']); ?>">‹ <?php p($l->t('Search')); ?></a><?php } ?>

		<h2><?php p($l->t('Play sheet music')); ?></h2>
		<p class="nb-leise"><?php p($l->t('A cursor moves along the page as it plays.')); ?> <?php p(count($_['stuecke']) === 1 ? $l->t('One piece is ready so far.') : $l->t('%s pieces are ready so far.', [count($_['stuecke'])])); ?></p>
		<?php if ($_['stuecke']) { ?>
		<input type="search" id="filter-q" aria-label="<?php p($l->t('Search by title or composer')); ?>" placeholder="<?php p($l->t('Search by title or composer')); ?>" autocomplete="off" enterkeyhint="search">
		<p id="filter-leer" class="nb-leise" role="status" hidden><?php p($l->t('No playable piece matches.')); ?></p>
		<?php } ?>
		<div id="nb-treffer"><div id="filter-liste">
			<?php foreach ($_['stuecke'] as $s) { ?>
				<article class="nb-karte">
					<img class="nb-bild" src="<?php p($s['bild']); ?>" alt="" loading="lazy">
					<div class="nb-text">
						<a class="nb-titel" href="<?php p($s['link']); ?>"><?php p($s['titel'] !== '' ? $s['titel'] : $l->t('(untitled)')); ?></a>
						<div><?php p($s['komponist']); ?></div>
						<div class="nb-leise"><?php p($s['seiten'] === 1 ? $l->t('%s page', [$s['seiten']]) : $l->t('%s pages', [$s['seiten']])); ?></div>
					</div>
				</article>
			<?php } ?>
		</div></div>
	</div>
</div>
