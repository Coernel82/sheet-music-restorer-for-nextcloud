/* Anschlussstelle für einen externen Songkatalog. In dieser Fassung ist keiner angebunden: alles leer. */
window.nbKatalog = {
	leer: () => ({}),
	ausAdresse: () => ({}),
	parameter() {},
	chips: () => [],
	zeigen() {},
	marken: () => [],
	arten(ort) { ort.hidden = true; },
	artMarke: () => '',
	aufbauen() {},
};
