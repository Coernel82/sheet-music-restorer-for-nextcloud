<?php
\OCP\Util::addScript('sheet_music_restorer', 'sprache');
\OCP\Util::addScript('sheet_music_restorer', 'player');
if ($_['akkorde'] !== null) {
	\OCP\Util::addScript('sheet_music_restorer', 'akkorde');
}
if ($_['innen']) {
	\OCP\Util::addScript('sheet_music_restorer', 'zugaben');
}
\OCP\Util::addStyle('sheet_music_restorer', 'player');
\OCP\Util::addStyle('sheet_music_restorer', 'abspielen');
?>
<div id="nb-player">
	<aside class="player" aria-label="<?php p($l->t('Playback')); ?>">
		<?php if (!$_['innen']) { ?><a class="nb-zurueck" href="<?php p($_['zurueck']); ?>">‹ <?php p($l->t('Search')); ?></a><?php } ?>
		<h1><?php p($_['titel']); ?></h1>
		<div class="geraet">
		<div class="tasten">
			<button type="button" class="haupt" id="start" disabled title="<?php p($l->t('Play and pause (space bar)')); ?>"><?php p($l->t('Loading …')); ?></button>
			<button type="button" id="anfang" title="<?php p($l->t('Back to the start (Home)')); ?>"><?php p($l->t('To the start')); ?></button>
		</div>
		<div class="zeitleiste"><span id="zeit">0:00</span><input type="range" id="lauf" min="0" max="1000" step="1" value="0" aria-label="<?php p($l->t('Position in the piece')); ?>"><span id="dauer">–:––</span></div>
		<p class="ort" id="ort" aria-live="off"><?php p($l->t('Loading …')); ?></p>
		</div>
		<details id="mehr" open>
			<summary><?php p($l->t('Tempo, key, volume')); ?></summary>
			<label class="regler"><span><?php p($l->t('Tempo')); ?></span><output id="tempo-wert"></output><input type="range" id="tempo" min="30" max="200" step="1" value="92"></label>
			<label class="regler"><span><?php p($l->t('Key')); ?></span><output id="ton-wert"></output><input type="range" id="ton" min="-7" max="7" step="1" value="0"></label>
			<div id="stimmen"></div>
			<label class="haken"><input type="checkbox" id="wdh"> <?php p($l->t('Play repeats')); ?></label>
			<label class="haken"><input type="checkbox" id="klick"> <?php p($l->t('Metronome')); ?></label>
			<label class="haken"><input type="checkbox" id="folgen" checked> <?php p($l->t('Scroll the page along')); ?></label>
			<?php if ($_['akkorde'] !== null) { ?>
			<label class="haken"><input type="checkbox" id="akkorde" data-quelle="<?php p($_['akkorde']); ?>"> <?php p($l->t('Suggest chords (experimental)')); ?></label>
			<p class="hinweis" id="akkordhinweis" role="status" hidden></p>
			<?php } ?>
			<p class="hinweis" id="hinweis" role="status"><?php p($l->t('Tap a note to start there.')); ?></p>
			<?php if ($_['dateien']) { ?>
			<p class="hinweis laden"><?php p($_['innen'] ? $l->t('Show in Files:') : $l->t('Download:')); ?>
				<?php foreach ($_['dateien'] as $i => $d) { ?>
				<?php if ($i) { ?>·<?php } ?>
				<a href="<?php p($d['link']); ?>"<?php if ($_['innen']) { ?> data-ersetzen<?php } else { ?> download<?php } ?>><?php p($d['art']); ?></a>
				<?php } ?>
				<?php if (in_array($l->t('PDF with chords'), array_column($_['dateien'], 'art'), true)) { ?><br><?php p($l->t('The chords in the PDF are suggestions, please check them. They apply to the printed key.')); ?><?php } ?>
				<br><?php p($l->t('MusicXML is for MuseScore.')); ?> <?php p($l->t('Uncertain bars are marked.')); ?></p>
			<?php } ?>
			<p class="quelle"><?php p($l->t('Sounds: Salamander Grand Piano (Alexander Holm) and tonejs-instruments,')); ?> <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener">CC BY 3.0</a></p>
		</details>
	</aside>
	<div class="buehne notenrolle" id="rolle" tabindex="-1">
		<div id="blaetter" data-spiel="<?php p($_['spiel']); ?>" data-bilder="<?php p($_['bilder']); ?>" data-klang="<?php p($_['klang']); ?>"></div>
	</div>
</div>
