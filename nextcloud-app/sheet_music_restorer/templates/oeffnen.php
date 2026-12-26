<?php
\OCP\Util::addStyle('sheet_music_restorer', 'oeffnen');
?>
<div id="nb-rahmen">
	<?php if (!$_['innen']) { ?><header>
		<a href="<?php p($_['zurueck']); ?>" id="nb-zurueck">‹ <?php p($l->t('Search')); ?></a>
		<strong><?php p($_['name']); ?></strong>
		<a href="<?php p($_['zeigen']); ?>"><?php p($l->t('Show in Files')); ?></a>
	</header><?php } ?>
	<iframe src="<?php p($_['pdf']); ?>" title="<?php p($_['name']); ?>" allow="fullscreen"></iframe>
</div>
