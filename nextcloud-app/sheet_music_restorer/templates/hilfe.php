<?php
\OCP\Util::addScript('sheet_music_restorer', 'sprache');
\OCP\Util::addScript('sheet_music_restorer', 'abspielliste');
\OCP\Util::addStyle('sheet_music_restorer', 'suche');
?>
<div id="sheet_music_restorer">
	<div class="nb-seite nb-hilfe">
		<?php if (!$_['innen']) { ?><a class="nb-zurueck" href="<?php p($_['zurueck']); ?>">‹ <?php p($l->t('Search')); ?></a><?php } ?>

		<h2><?php p($l->t('Help')); ?></h2>
		<?php print_unescaped(file_get_contents(__DIR__ . '/hilfetext.' . (str_starts_with($l->getLanguageCode(), 'de') ? 'de' : 'en') . '.html')); /* fester Text, derselbe wie am PC */ ?>
	</div>
</div>
