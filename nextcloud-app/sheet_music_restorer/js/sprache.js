// Uebersetzung wie am PC, gleiche Signatur (Text, Platzhalter); Deutsch kommt aus l10n/. Ausgegeben wird als textContent, deshalb ohne Maskierung.
(() => {
	'use strict';
	window.SPRACHE = document.documentElement.lang.startsWith('de') ? 'de' : 'en';
	window.T = (s, w) => window.t('sheet_music_restorer', s, w, undefined, { escape: false, sanitize: false });
})();
