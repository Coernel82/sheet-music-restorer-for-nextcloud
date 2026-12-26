<?php
\OCP\Util::addStyle('sheet_music_restorer', 'suche');
?>
<div id="sheet_music_restorer">
	<div class="nb-seite">
		<h2><?php p($l->t('Sheet music')); ?></h2>
		<p class="nb-leer" role="alert"><?php p($_['text']); ?></p>
	</div>
</div>
