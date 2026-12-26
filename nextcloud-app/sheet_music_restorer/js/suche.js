(() => {
	'use strict';
	const wurzel = document.getElementById('sheet_music_restorer');
	if (!wurzel || !wurzel.dataset.suche) {
		return;
	}
	const $ = id => document.getElementById('nb-' + id);
	const el = (tag, klasse, text) => {
		const e = document.createElement(tag);
		if (klasse) {
			e.className = klasse;
		}
		if (text !== undefined && text !== null) {
			e.textContent = text;
		}
		return e;
	};
	// ---- Tonnamen: intern und an die Schnittstelle immer deutsch (h = H, b = B); auf Englisch wird nur hier umgerechnet
	const englisch = SPRACHE === 'en';
	function tonAnzeige(name) {
		const m = englisch && name.match(/^([a-h])(is|es|s)?$/i);
		if (!m) {
			return name;
		}
		let ton = m[1].toLowerCase();
		let vorzeichen = m[2] ? (m[2].toLowerCase() === 'is' ? '♯' : '♭') : '';
		if (ton === 'h') {
			ton = 'b';
		} else if (ton === 'b') {
			vorzeichen = '♭';
		}
		return (m[1] === ton.toUpperCase() || m[1] === m[1].toUpperCase() ? ton.toUpperCase() : ton) + vorzeichen;
	}
	// eingetippt auf Englisch: b = H, bb/b♭/bflat = B
	const tonEingabe = text => (englisch ? text.split(/([\s,;|\-–]+)/).map(w =>
		w.replace(/^b(flat|♭|b)?(sharp|♯|#)?(?=['’\d]*$)/i, (_, tief, hoch) => (tief ? 'b' : hoch ? 'h#' : 'h'))).join('') : text);
	const melodieAnzeige = m => m.split(' ').map(tonAnzeige).join(' ');
	function tonartAnzeige(tonart) {
		const m = englisch && tonart.match(/^(\S+)-Dur \/ (\S+)-Moll$/);
		if (!m) {
			return tonart;
		}
		const gross = n => { const a = tonAnzeige(n); return a.charAt(0).toUpperCase() + a.slice(1); };
		return T("{dur} major / {moll} minor", { dur: gross(m[1]), moll: gross(m[2]) });
	}

	// ---- Schlagworte und ihre Gruppen: nur die Anzeige wird übersetzt, abgefragt wird mit dem deutschen Wert
	const WORTE = {
		'Stil': T("Style"), 'Charakter': T("Character"), 'Anlass': T("Occasion"), 'Besetzung': T("Scoring"), 'Stimmlage': T("Voice type"),
		'Technik': T("Technique"), 'Sprache': T("Language"), 'Art': T("Type"),
		'Klassik': T("Classical"), 'Film': T("Film"), 'Uptempo': T("Up-tempo"), 'Ballade': T("Ballad"), 'Ecken und Kanten': T("Rough edges"),
		'Weihnachten': T("Christmas"), 'Hochzeit': T("Wedding"), 'Vorspiel': T("Recital"), 'Vorsingen': T("Audition"),
		'Chor': T("Choir"), 'Klavier': T("Piano"), 'Duett': T("Duet"), 'Sopran': T("Soprano"), 'Mezzosopran': T("Mezzo-soprano"),
		'Alt': T("Alto"), 'Bariton': T("Baritone"), 'Bass': T("Bass"), 'Sprechqualität': T("Speech quality"), 'Kopfstimme': T("Head voice"),
		'Bruststimme': T("Chest voice"), 'Mixstimme': T("Mixed voice"), 'Deutsch': T("German"), 'Englisch': T("English"),
		'Französisch': T("French"), 'Italienisch': T("Italian"), 'Spanisch': T("Spanish"), 'Latein': T("Latin"), 'Sammelband': T("Collection"),
	};
	const wort = w => (Object.hasOwn(WORTE, w) ? WORTE[w] : w);
	const zahlText = n => Number(n || 0).toLocaleString(SPRACHE);

	const FELDER = ['q', 'melodie', 'takt', 'vorzeichen', 'schwierigkeit', 'vorhanden'];
	const leer = () => ({ q: '', melodie: '', takt: '', vorzeichen: '', schwierigkeit: '', vorhanden: '', egal: true, tags: [], katalog: window.nbKatalog.leer() });
	let stand = leer();
	let uhr = 0;
	let abbruch = null;
	let naechster = 0;
	let gezeigt = 0;
	let vonSelbstOffen = false; // Schlagworte hat die Seite geöffnet, nicht der Nutzer

	// ---- Zustand <-> Adresse
	function ausAdresse() {
		const p = new URLSearchParams(location.search);
		const s = leer();
		FELDER.forEach(n => { s[n] = p.get(n) || ''; });
		s.egal = p.get('tonart_egal') !== '0';
		s.tags = p.getAll('tags');
		s.katalog = window.nbKatalog.ausAdresse(p);
		return s;
	}
	function parameter(s) {
		const p = new URLSearchParams();
		FELDER.forEach(n => { if (s[n]) { p.set(n, s[n]); } });
		if (s.melodie && !s.egal) {
			p.set('tonart_egal', '0');
		}
		s.tags.forEach(t => p.append('tags', t));
		window.nbKatalog.parameter(s.katalog, p);
		return p;
	}
	// Tippen ersetzt den Verlaufseintrag, sobald einmal ein neuer angelegt ist
	function merken(getippt) {
		const p = parameter(stand).toString();
		const ziel = location.pathname + (p ? '?' + p : '');
		if (ziel === location.pathname + location.search) {
			return;
		}
		if (getippt && history.state && history.state.getippt) {
			history.replaceState({ getippt }, '', ziel);
		} else {
			history.pushState({ getippt }, '', ziel);
		}
	}
	function anzeigen() {
		$('q').value = stand.q;
		$('melodie').value = stand.melodie;
		$('egal').checked = stand.egal;
		['takt', 'vorzeichen', 'schwierigkeit'].forEach(n => {
			const w = $(n);
			if (stand[n] && ![...w.options].some(o => o.value === stand[n])) {
				w.append(new Option(stand[n], stand[n]));
			}
			w.value = stand[n];
		});
		aktiveFilter();
	}

	function aktiveFilter() {
		const chips = [];
		const chip = (text, weg) => chips.push([text, weg]);
		if (stand.melodie) {
			chip(T("Melody: {melodie}", { melodie: stand.melodie }), () => { stand.melodie = ''; });
		}
		if (stand.melodie && !stand.egal) {
			chip(T("Exact key"), () => { stand.egal = true; });
		}
		if (stand.takt) {
			chip(T("Time signature {takt}", { takt: stand.takt }), () => { stand.takt = ''; });
		}
		['vorzeichen', 'schwierigkeit'].forEach(n => {
			if (stand[n]) {
				const o = $(n).selectedOptions[0];
				const wert = o ? o.textContent.trim() : stand[n];
				chip(n === 'vorzeichen' ? T("Key signature: {wert}", { wert }) : T("Difficulty: {wert}", { wert }), () => { stand[n] = ''; });
			}
		});
		window.nbKatalog.chips(stand.katalog).forEach(([text, weg]) => chip(text, weg));
		window.nbKatalog.zeigen(stand.katalog);
		stand.tags.forEach(t => chip(wort(t), () => { stand.tags = stand.tags.filter(x => x !== t); }));
		$('aktiv').replaceChildren(...chips.map(([text, weg]) => {
			const c = el('span', 'nb-chip', text);
			const x = el('button', '', '×');
			x.type = 'button';
			x.setAttribute('aria-label', T("Remove filter: {filter}", { filter: text }));
			x.addEventListener('click', () => { weg(); geaendert(); });
			c.append(x);
			return c;
		}));
		const zahl = chips.length - stand.tags.length;
		$('filterzahl').hidden = !zahl;
		$('filterzahl').textContent = zahl;
		document.querySelectorAll('#nb-gruppen [data-tag]').forEach(b =>
			b.setAttribute('aria-pressed', stand.tags.includes(b.dataset.tag) ? 'true' : 'false'));
	}

	function geaendert(getippt = false) {
		clearTimeout(uhr);
		anzeigen();
		merken(getippt);
		suchen(false);
	}
	function spaeter() {
		clearTimeout(uhr);
		uhr = setTimeout(() => {
			stand.q = $('q').value;
			stand.melodie = $('melodie').value;
			aktiveFilter();
			merken(true);
			suchen(false);
		}, 300);
	}

	// ---- Abfragen
	async function holen(adresse, signal) {
		// ohne Rechnernamen: gilt auch, wenn die Nextcloud unter einer anderen Adresse geöffnet ist
		const a = new URL(adresse, location.href);
		let antwort;
		for (let versuch = 0; !antwort; versuch++) {
			try {
				antwort = await fetch(a.pathname + a.search, { signal, headers: { 'OCS-APIRequest': 'true', Accept: 'application/json' } });
			} catch (e) {
				if (e.name === 'AbortError') {
					throw e;
				}
				if (versuch === 2) {
					throw Object.assign(new Error(T("No connection to Nextcloud.")), { netz: true });
				}
				await new Promise(r => setTimeout(r, 800 * (versuch + 1)));
			}
		}
		let inhalt = null;
		try {
			inhalt = await antwort.json();
		} catch (e) {
			if (e.name === 'AbortError') {
				throw e;
			}
		}
		if (!antwort.ok || !inhalt || !inhalt.ocs) {
			const text = inhalt && inhalt.ocs && inhalt.ocs.meta.message;
			// Eingabefehler sind erwartbar, der Rest nicht
			throw new Error(text || (antwort.status === 429 ? T("Too many requests, please wait a moment.") : T("Search is not available right now.")));
		}
		return inhalt.ocs.data;
	}

	async function suchen(weiter) {
		if (abbruch) {
			abbruch.abort();
		}
		const meine = abbruch = new AbortController();
		const p = parameter(stand);
		const leereSuche = !p.toString();
		const meldung = $('meldung');
		meldung.classList.remove('nb-fehler');
		$('mehr').hidden = true;
		if (!weiter) {
			naechster = gezeigt = 0;
		}
		if (leereSuche) {
			$('treffer').replaceChildren();
			window.nbKatalog.arten($('arten'), null);
			meldung.textContent = T("Enter a search term or pick a tag. Melody, time signature and more are under “Filters”.");
			vonSelbstOffen = vonSelbstOffen || !$('stoebern').open;
			$('stoebern').open = true;
			$('hin').hidden = true;
			return;
		}
		if (!weiter && !stand.tags.length && vonSelbstOffen) {
			// Textsuche: sonst lägen die Treffer unter den Schlagworten. Beim Auswählen bleiben sie offen
			$('stoebern').open = false;
		}
		if (stand.tags.length) {
			vonSelbstOffen = false;
		}
		meldung.textContent = T("Searching …");
		wurzel.setAttribute('aria-busy', 'true');
		if (p.has('melodie')) {
			p.set('melodie', tonEingabe(p.get('melodie')));
		}
		p.set('offset', naechster);
		p.set('limit', 30);
		p.set('komplett', '1');
		p.set('format', 'json');
		try {
			const d = await holen(wurzel.dataset.suche + '?' + p, meine.signal);
			if (!weiter) {
				$('treffer').replaceChildren();
			}
			window.nbKatalog.arten($('arten'), d.arten || null, stand.vorhanden, art => { stand.vorhanden = art; geaendert(); });
			$('treffer').append(...d.treffer.map(t => (t.vorhanden === 'datensatz' ? datensatz(t) : karte(t))));
			naechster = d.naechster;
			gezeigt += d.treffer.length;
			const n = zahlText(d.gesamt);
			meldung.textContent = d.gesamt === 0 ? T("Nothing found. Try fewer words or filters.")
				: d.mehr ? T("{n} results, {gezeigt} shown", { n, gezeigt })
					: d.gesamt === 1 ? T("{n} result", { n }) : T("{n} results", { n });
			$('mehr').hidden = !d.mehr;
			$('hin').textContent = d.gesamt === 0 ? T("No results") : d.gesamt === 1 ? T("View {n} result ↓", { n }) : T("View {n} results ↓", { n });
			$('hin').disabled = d.gesamt === 0;
			$('hin').hidden = !stand.tags.length;
		} catch (e) {
			if (e.name === 'AbortError') {
				return;
			}
			if (!weiter) {
				$('treffer').replaceChildren();
				window.nbKatalog.arten($('arten'), null);
			}
			fehlerZeigen(e);
		}
		wurzel.removeAttribute('aria-busy');
	}

	function platzhalter(t) {
		const p = el('div', 'nb-bild nb-platz', t.seite ? T("p. {seite}", { seite: t.seite }) : '♪');
		p.setAttribute('aria-hidden', 'true');
		return p;
	}

	// ---- In der Nextcloud-App (Android): jeder normale Link öffnet dort den Browser, ein Rahmen in dieser Seite nicht
	const inApp = /Nextcloud-android/i.test(navigator.userAgent);
	function warnungAus() {
		// Nextcloud hält die Kennung der Android-App für einen veralteten Browser und leitet sonst auf eine Warnseite um;
		// dieser Eintrag entspricht dort dem Knopf „Trotzdem fortfahren“ (gelesen erst nach DOMContentLoaded)
		try {
			localStorage.setItem('nextcloud_vol_' + btoa('core') + '_unsupported-browser-ignore', 'true');
		} catch { /* ohne Speicher bleibt es bei der Warnseite */ }
	}
	if (inApp) {
		warnungAus();
	}
	document.documentElement.classList.toggle('nb-app', inApp);
	// Auch „In Dateien“ bleibt im Rahmen: /f/<id> kann die App zwar, Android ab 12 gibt den Link aber immer dem Browser
	let geschlossen = 0;
	if (inApp) {
		$('abspielliste').addEventListener('click', ev => { ev.preventDefault(); blattZeigen({ titel: T("Play sheet music"), abspielen: ev.currentTarget.getAttribute('href') }, false, true); });
		$('hilfe').addEventListener('click', ev => { ev.preventDefault(); blattZeigen({ titel: T("Help"), abspielen: ev.currentTarget.getAttribute('href') }, false, true); });
	}
	function teilenZeigen(t) {
		const d = window.nbTeilen(t, wurzel);
		history.pushState({ blatt: true }, '');
		d.addEventListener('close', () => {
			d.remove();
			if (!d.dataset.zurueck) {
				geschlossen = Date.now();
				history.back();
			}
		});
	}
	function blattZeigen(t, dateien, spielen = false) {
		const blatt = el('div');
		blatt.id = 'nb-blatt';
		const kopf = el('header');
		const zurueck = el('button', '', '‹ ' + T("Search"));
		zurueck.type = 'button';
		// sofort schließen: „Dateien“ legt im Rahmen eigene Verlaufseinträge an, history.back() allein bliebe darin hängen
		zurueck.addEventListener('click', () => {
			blatt.remove();
			geschlossen = Date.now();
			history.back();
		});
		kopf.append(zurueck, el('strong', '', t.titel || ''));
		const rahmen = el('iframe');
		rahmen.title = t.titel || T("Sheet music");
		const quelle = dateien => {
			const a = new URL(dateien ? t.zeigen : t.link, location.href);
			if (!dateien) {
				a.searchParams.set('innen', '1');
			} else if (dateien !== 'oeffnen') {
				a.searchParams.set('openfile', 'false'); // nur den Ordner mit markierter Datei
			}
			return a.pathname + a.search;
		};
		if (inApp) {
			warnungAus(); // kurz nach der Anmeldung leert Nextcloud den Speicher noch einmal
		}
		rahmen.src = spielen ? t.abspielen + '?innen=1' : quelle(dateien);
		rahmen.allow = 'autoplay';
		const teilen = el('button', '', T("Share"));
		teilen.type = 'button';
		teilen.addEventListener('click', () => teilenZeigen(t));
		if (t.datei_id) { // die Liste der abspielbaren Stücke ist keine Datei
			kopf.append(teilen);
		}
		if (!dateien && !spielen) {
			const zeigen = el('button', '', T("In Files"));
			zeigen.type = 'button';
			// ersetzen statt neu laden, damit „zurück“ weiterhin zur Trefferliste führt
			zeigen.addEventListener('click', () => { rahmen.contentWindow.location.replace(quelle(true)); zeigen.remove(); });
			kopf.append(zeigen);
		}
		blatt.append(kopf, rahmen);
		wurzel.append(blatt);
		history.pushState({ blatt: true }, '');
	}

	// Song aus dem Katalog, zu dem es keine Noten gibt: nichts zu öffnen, nur Angaben
	function datensatz(t) {
		const k = el('article', 'nb-karte nb-ohne');
		const bild = el('div', 'nb-bild nb-platz', '–');
		bild.setAttribute('aria-hidden', 'true');
		const text = el('div', 'nb-text');
		text.append(el('strong', 'nb-titel', t.titel || T("(untitled)")), window.nbKatalog.artMarke('datensatz'));
		[[t.auch.length && T("Also: {titel}", { titel: t.auch.join(', ') })], [t.komponist], [[t.aus, t.katalog.jahr].filter(Boolean).join(', '), 'nb-leise']].forEach(([inhalt, klasse]) => {
			if (inhalt) {
				text.append(el('div', klasse, inhalt));
			}
		});
		const marken = el('div', 'nb-marken');
		marken.append(...[...t.schlagworte.map(wort), ...window.nbKatalog.marken(t.katalog)].map(x => el('span', 'nb-marke', x)));
		text.append(marken);
		k.append(bild, text);
		return k;
	}

	function karte(t) {
		const k = el('article', 'nb-karte');
		let bild;
		if (t.vorschau) {
			bild = el('img', 'nb-bild');
			bild.loading = 'lazy';
			bild.alt = '';
			bild.addEventListener('error', () => bild.replaceWith(platzhalter(t)));
			bild.src = t.vorschau;
		} else {
			bild = platzhalter(t);
		}
		const text = el('div', 'nb-text');
		const titel = el('a', 'nb-titel', t.titel || T("(untitled)"));
		titel.href = t.link;
		if (inApp) {
			titel.addEventListener('click', ev => { ev.preventDefault(); blattZeigen(t, /\.pdf$/i.test(t.datei) ? false : 'oeffnen'); });
		}
		if (t.aufbereitet) {
			const ns = 'http://www.w3.org/2000/svg', bild = document.createElementNS(ns, 'svg'), form = document.createElementNS(ns, 'path');
			bild.setAttribute('viewBox', '0 0 24 24');
			form.setAttribute('d', 'M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z');
			bild.append(form);
			const zeichen = el('span', 'nb-aufbereitet');
			zeichen.title = T("Restored");
			zeichen.setAttribute('role', 'img');
			zeichen.setAttribute('aria-label', T("Restored"));
			zeichen.append(bild);
			titel.append(' ', zeichen);
		}
		text.append(titel);
		if (t.vorhanden) {
			text.append(window.nbKatalog.artMarke(t.vorhanden));
		}
		const zeile = (inhalt, klasse) => { if (inhalt) { text.append(el('div', klasse, inhalt)); } };
		if (t.gedruckt && t.gedruckt.toLowerCase() !== (t.titel || '').toLowerCase()) {
			zeile(T("Printed title: {titel}", { titel: t.gedruckt }));
		}
		zeile(t.komponist);
		zeile(t.arrangeur && T("Arr. {name}", { name: t.arrangeur }));
		zeile(t.seite ? T("Page {seite} in {band}", { seite: t.seite, band: t.sammelband }) : t.datei.split('/').slice(0, -1).join('/'), 'nb-leise');
		zeile(t.melodie && '♪ ' + melodieAnzeige(t.melodie), 'nb-noten');
		zeile([t.tonart && tonartAnzeige(t.tonart), t.takt && T("Time signature {takt}", { takt: t.takt })].filter(Boolean).join(' · '), 'nb-klein');
		zeile(t.textanfang, 'nb-leise nb-anfang');
		const marken = el('div', 'nb-marken');
		marken.append(...t.treffer.map(x => el('span', 'nb-marke nb-fund', x)), ...t.schlagworte.map(x => el('span', 'nb-marke', wort(x))));
		if (t.katalog) {
			marken.append(...window.nbKatalog.marken(t.katalog).map(x => el('span', 'nb-marke', x)));
		} else if (t.schwierigkeit) {
			marken.append(el('span', 'nb-marke', T("Difficulty {stufe}", { stufe: t.schwierigkeit })));
		}
		if (marken.childElementCount) {
			text.append(marken);
		}
		const zeigen = el('a', 'nb-zeigen', T("Show in Files"));
		zeigen.href = t.zeigen;
		if (inApp) {
			zeigen.addEventListener('click', ev => { ev.preventDefault(); blattZeigen(t, true); });
		}
		const teilen = el('button', 'nb-zeigen nb-teilen', T("Share"));
		teilen.type = 'button';
		teilen.addEventListener('click', () => teilenZeigen(t));
		const tun = el('div', 'nb-tun');
		tun.append(zeigen, teilen);
		if (t.abspielen) {
			const spiel = el('a', 'nb-zeigen nb-spielen', '▶\uFE0E ' + T("Play"));
			spiel.href = t.abspielen;
			if (inApp) {
				spiel.addEventListener('click', ev => { ev.preventDefault(); blattZeigen(t, false, true); });
			}
			tun.prepend(spiel);
		}
		text.append(tun);
		k.append(bild, text);
		return k;
	}

	async function stoebern() {
		try {
			const d = await holen(wurzel.dataset.schlagworte + '?format=json');
			$('gruppen').replaceChildren(...d.gruppen.map(g => {
				const abschnitt = el('section');
				const reihe = el('div', 'nb-chips');
				reihe.append(...g.tags.map(t => {
					const b = el('button', 'nb-tag', wort(t.name));
					b.type = 'button';
					b.dataset.tag = t.name;
					b.append(el('small', '', zahlText(t.anzahl)));
					b.addEventListener('click', () => {
						stand.tags = stand.tags.includes(t.name) ? stand.tags.filter(x => x !== t.name) : [...stand.tags, t.name];
						geaendert();
					});
					return b;
				}));
				abschnitt.append(el('h4', '', wort(g.name)), reihe);
				return abschnitt;
			}));
			d.takte.forEach(t => { if (![...$('takt').options].some(o => o.value === t)) { $('takt').append(new Option(t, t)); } });
			statusZeigen(d.stand, d.status);
			$('schwer-alt').hidden = Boolean(d.katalog); // sonst gäbe es zwei Skalen
			window.nbKatalog.aufbauen($('katalog'), d.katalog, wurzel, () => stand.katalog, geaendert, () => { stoebern(); });
			anzeigen();
		} catch (e) {
			fehlerZeigen(e);
		}
	}

	// ---- Verbindung weg: Knopf, und von selbst neu, sobald sie wieder da ist oder der Tab wieder nach vorn kommt
	let ohneNetz = false;
	function fehlerZeigen(e) {
		$('meldung').textContent = e.message + ' ';
		$('meldung').classList.add('nb-fehler');
		$('hin').hidden = true;
		ohneNetz = Boolean(e.netz);
		if (ohneNetz) {
			const b = el('button', '', T("Try again"));
			b.type = 'button';
			b.addEventListener('click', nochmal);
			$('meldung').append(b);
		}
	}
	function nochmal() {
		if (!ohneNetz) {
			return;
		}
		ohneNetz = false;
		if (!$('gruppen').childElementCount) {
			stoebern();
		}
		suchen(false);
	}
	window.addEventListener('online', nochmal);
	document.addEventListener('visibilitychange', () => { if (!document.hidden) { nochmal(); } });

	function statusZeigen(am, s) {
		const teile = [];
		if (am) {
			teile.push(T("As of {zeit}", { zeit: new Date(am * 1000).toLocaleString(SPRACHE, { dateStyle: 'medium', timeStyle: 'short' }) }));
		}
		if (s.einzel !== undefined) {
			teile.push(T("{fertig} of {alle} single pieces read", { fertig: zahlText(s.einzel_fertig), alle: zahlText(s.einzel) }));
		}
		if (s.baende !== undefined) {
			teile.push(T("{fertig} of {alle} collections read", { fertig: zahlText(s.baende_fertig), alle: zahlText(s.baende) }));
		}
		if (s.lieder !== undefined) {
			teile.push(T("{n} songs from collections", { n: zahlText(s.lieder) }));
		}
		$('status').querySelector('p').textContent = teile.join(', ') + '.';
		$('status').hidden = !teile.length;
	}

	// ---- Bedienung
	function filterZeigen(auf) {
		$('filter').hidden = !auf;
		$('filterknopf').setAttribute('aria-expanded', auf ? 'true' : 'false');
		wurzel.classList.toggle('nb-offen', auf);
	}
	$('filterknopf').addEventListener('click', () => filterZeigen($('filter').hidden));
	$('zu').addEventListener('click', () => filterZeigen(false));
	$('fertig').addEventListener('click', () => {
		filterZeigen(false);
		if (stand.melodie !== $('melodie').value) {
			stand.melodie = $('melodie').value;
			geaendert(true);
		}
	});
	document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('filter').hidden) { filterZeigen(false); } });
	$('form').addEventListener('submit', e => {
		e.preventDefault();
		stand.q = $('q').value;
		geaendert(true);
		$('q').blur();
	});
	$('q').addEventListener('input', spaeter);
	$('melodie').addEventListener('input', spaeter);
	document.querySelectorAll('#nb-filter [data-ton]').forEach(t => { t.textContent = tonAnzeige(t.textContent); });
	document.querySelectorAll('#nb-filter [data-ton]').forEach(t => t.addEventListener('click', () => {
		$('melodie').value = ($('melodie').value.trim() + ' ' + tonAnzeige(t.dataset.ton)).trim();
		spaeter();
	}));
	$('ton-weg').addEventListener('click', () => {
		$('melodie').value = $('melodie').value.trim().split(/\s+/).slice(0, -1).join(' ');
		spaeter();
	});
	$('toene-leer').addEventListener('click', () => { $('melodie').value = ''; spaeter(); });
	$('egal').addEventListener('change', () => { stand.egal = $('egal').checked; geaendert(); });
	['takt', 'vorzeichen', 'schwierigkeit'].forEach(n => $(n).addEventListener('change', () => { stand[n] = $(n).value; geaendert(); }));
	$('leeren').addEventListener('click', () => { stand = Object.assign(leer(), { q: $('q').value }); geaendert(); });
	$('mehr').addEventListener('click', () => suchen(true));
	$('hin').addEventListener('click', () => $('meldung').scrollIntoView({ behavior: 'smooth' }));
	window.addEventListener('popstate', () => {
		if (Date.now() - geschlossen < 1000) {
			geschlossen = 0;
			return;
		}
		const teilen = $('teilen');
		const blatt = $('blatt');
		if (teilen) {
			teilen.dataset.zurueck = '1';
			teilen.close();
			return;
		}
		if (blatt) {
			blatt.remove();
			return; // die Trefferliste steht noch darunter
		}
		clearTimeout(uhr);
		stand = ausAdresse();
		anzeigen();
		suchen(false);
	});

	stand = ausAdresse();
	anzeigen();
	suchen(false);
	stoebern();
})();
