// Dialog „Teilen“: nutzt die Freigaben der Nextcloud (files_sharing), immer nur lesend, nur für diese eine Datei, mit Ablaufdatum
window.nbTeilen = (t, wurzel) => {
	'use strict';
	const TAGE = 14;
	const [KONTO, LINK, MAIL] = [0, 3, 4];
	const basis = new URL(wurzel.dataset.suche, location.href).pathname.split('/apps/sheet_music_restorer/')[0] + '/apps/files_sharing/api/v1/';
	const el = (tag, klasse, text) => {
		const e = document.createElement(tag);
		if (klasse) {
			e.className = klasse;
		}
		if (text) {
			e.textContent = text;
		}
		return e;
	};
	const knopf = (text, tun, klasse) => {
		const b = el('button', klasse, text);
		b.type = 'button';
		b.addEventListener('click', tun);
		return b;
	};
	// Ortszeit, nicht UTC: sonst fehlt kurz nach Mitternacht ein Tag
	const inTagen = n => {
		const d = new Date();
		d.setDate(d.getDate() + n);
		return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(x => String(x).padStart(2, '0')).join('-');
	};
	const datumAnzeige = d => !d ? '' : SPRACHE === 'de' ? d.slice(0, 10).split('-').reverse().join('.')
		: new Date(d.slice(0, 10) + 'T00:00').toLocaleDateString(SPRACHE, { dateStyle: 'medium' });

	async function ruf(methode, pfad, werte) {
		const p = new URLSearchParams({ format: 'json' });
		const rumpf = methode === 'POST' ? new URLSearchParams(werte) : undefined;
		if (!rumpf) {
			Object.entries(werte || {}).forEach(([k, w]) => p.set(k, w));
		}
		let antwort;
		try {
			antwort = await fetch(basis + pfad + '?' + p, { method: methode, body: rumpf, headers: { 'OCS-APIRequest': 'true', Accept: 'application/json' } });
		} catch {
			// nicht von selbst wiederholen: die Freigabe könnte schon angelegt sein
			throw new Error(T("No connection to Nextcloud. Please check below whether the share already exists."));
		}
		const o = (await antwort.json().catch(() => null))?.ocs;
		if (!antwort.ok || !o || o.meta.status !== 'ok') {
			throw new Error(o?.meta.message || T("Sharing failed (error {status}).", { status: antwort.status }));
		}
		return o.data;
	}

	const d = el('dialog');
	d.id = 'nb-teilen';
	d.setAttribute('aria-labelledby', 'nb-teilen-titel');
	const kopf = el('div', 'nb-filterkopf');
	const h = el('h3', '', T("Share"));
	h.id = 'nb-teilen-titel';
	const zu = knopf('×', () => d.close());
	zu.setAttribute('aria-label', T("Close sharing"));
	kopf.append(h, zu);
	const was = el('p', '', t.datei.split('/').pop());
	const band = t.seite ? el('p', 'nb-hinweis', T("The whole file is shared, i.e. the complete collection, not just this song.")) : '';

	const wahl = el('div', 'nb-feld');
	const wer = el('input');
	wer.type = 'text';
	wer.id = 'nb-wer';
	wer.autocomplete = 'off';
	wer.autocapitalize = 'off';
	wer.spellcheck = false;
	wer.placeholder = T("Name or email address");
	const werText = el('label', '', T("With whom?"));
	werText.htmlFor = wer.id;
	const liste = el('div', 'nb-vorschlaege');
	wahl.append(werText, wer, liste);

	const frist = el('div', 'nb-feld');
	const datum = el('input');
	datum.type = 'date';
	datum.id = 'nb-frist';
	datum.required = true;
	datum.min = inTagen(1);
	datum.value = inTagen(TAGE);
	const datumText = el('label', '', T("Expires on"));
	datumText.htmlFor = datum.id;
	frist.append(datumText, datum);

	const meldung = el('p', 'nb-teilmeldung');
	meldung.setAttribute('role', 'status');
	const vorhanden = el('div');
	const melden = (text, schlecht) => {
		meldung.textContent = text;
		meldung.classList.toggle('nb-schlecht', Boolean(schlecht));
	};

	let gewaehlt = null;
	const senden = knopf(T("Grant access"), () => anlegen(gewaehlt), 'primary');
	senden.disabled = true;
	const link = knopf(T("Create link"), () => anlegen({ art: LINK }));
	const knoepfe = el('div', 'nb-zeile nb-teilknoepfe');
	knoepfe.append(senden, link);

	// ---- Vorschläge: Konten und Adressbuch kommen aus der Empfängersuche der Nextcloud
	let uhr = 0;
	let lauf = 0;
	const waehlen = v => {
		gewaehlt = v;
		wer.value = v.name;
		liste.replaceChildren();
		senden.disabled = false;
		senden.textContent = v.art === MAIL ? T("Send by email") : T("Grant access");
		melden(v.art === MAIL ? T("Nextcloud will send a link to {wer}.", { wer: v.wert }) : '');
	};
	wer.addEventListener('input', () => {
		gewaehlt = null;
		senden.disabled = true;
		melden('');
		clearTimeout(uhr);
		const text = wer.value.trim();
		const nr = ++lauf;
		if (text.length < 2) {
			liste.replaceChildren();
			return;
		}
		uhr = setTimeout(async () => {
			let r = { exact: {} };
			try {
				r = await ruf('GET', 'sharees', { search: text, itemType: 'file', perPage: 8, lookup: 'false' });
			} catch (e) {
				if (nr === lauf) {
					melden(e.message, true);
				}
			}
			if (nr !== lauf) {
				return;
			}
			const funde = new Map();
			const dazu = (eintraege, art) => (eintraege || []).forEach(x => {
				const wert = x.value.shareWith;
				if (Number(x.value.shareType) === art && !funde.has(art + wert.toLowerCase())) {
					funde.set(art + wert.toLowerCase(), { art, wert, name: x.name || x.label || wert });
				}
			});
			dazu(r.exact.users, KONTO);
			dazu(r.users, KONTO);
			dazu(r.exact.emails, MAIL);
			dazu(r.emails, MAIL);
			if (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(text) && !funde.has(MAIL + text.toLowerCase())) {
				funde.set(MAIL + text.toLowerCase(), { art: MAIL, wert: text, name: text });
			}
			liste.replaceChildren(...[...funde.values()].slice(0, 8).map(v => {
				const b = knopf('', () => waehlen(v));
				b.append(el('span', '', v.name), el('small', '', v.art === KONTO ? T("Nextcloud account") : v.name === v.wert ? T("by email") : v.wert));
				return b;
			}));
			if (!funde.size) {
				liste.append(el('p', 'nb-leise', T("Nobody found. You can also type a full email address.")));
			}
		}, 300);
	});

	async function anlegen(ziel) {
		if (!ziel || !datum.reportValidity()) {
			return;
		}
		const werte = { path: '/' + t.datei, shareType: ziel.art, permissions: 1, expireDate: datum.value };
		if (ziel.art !== LINK) {
			werte.shareWith = ziel.wert;
		}
		if (ziel.art === MAIL) {
			werte.sendMail = 'true';
		}
		senden.disabled = link.disabled = true;
		melden(T("Sharing …"));
		try {
			const neu = await ruf('POST', 'shares', werte);
			melden(ziel.art === LINK ? T("Link created.") : ziel.art === MAIL ? T("The email to {wer} is on its way.", { wer: ziel.wert }) : T("Shared with {wer}.", { wer: ziel.name }));
			wer.value = '';
			gewaehlt = null;
			await auflisten(neu.id);
		} catch (e) {
			melden(e.message, true);
			senden.disabled = !gewaehlt;
			auflisten();
		}
		link.disabled = false;
	}

	async function kopieren(text, b) {
		let gut = false;
		try {
			await navigator.clipboard.writeText(text);
			gut = true;
		} catch {
			const f = el('textarea');
			f.value = text;
			d.append(f);
			f.select();
			gut = document.execCommand('copy');
			f.remove();
		}
		b.textContent = gut ? T("Copied") : T("Please copy by hand");
		setTimeout(() => { b.textContent = T("Copy"); }, 2500);
	}

	async function auflisten(neu) {
		let alle;
		try {
			alle = await ruf('GET', 'shares', { path: '/' + t.datei });
		} catch {
			return;
		}
		alle = alle.filter(x => [KONTO, LINK, MAIL].includes(Number(x.share_type))).sort((x, y) => Number(y.id) - Number(x.id)); // neueste oben
		vorhanden.replaceChildren(...(alle.length ? [el('h4', '', T("This file is shared"))] : []), ...alle.map(x => {
			const z = el('div', 'nb-freigabe' + (String(x.id) === String(neu) ? ' nb-neu' : ''));
			const art = Number(x.share_type);
			const text = el('div', 'nb-freitext');
			text.append(el('span', '', art === LINK ? T("Link") : x.share_with_displayname || x.share_with),
				el('small', '', x.expiration ? T("expires on {datum}", { datum: datumAnzeige(x.expiration) }) : T("no expiry date")));
			z.append(text);
			if (x.url && art !== KONTO) {
				const feld = el('input');
				feld.type = 'text';
				feld.readOnly = true;
				feld.value = x.url;
				feld.setAttribute('aria-label', T("Link address"));
				feld.addEventListener('focus', () => feld.select());
				const k = knopf(T("Copy"), () => kopieren(x.url, k));
				z.append(k);
				text.append(feld);
			}
			z.append(knopf(T("Stop sharing"), async ev => {
				ev.target.disabled = true;
				try {
					await ruf('DELETE', 'shares/' + encodeURIComponent(x.id));
					z.remove();
					melden(T("Sharing stopped."));
				} catch (e) {
					melden(e.message, true);
				}
				auflisten();
			}));
			return z;
		}));
	}

	d.append(kopf, was, band, wahl, frist, knoepfe, meldung, vorhanden);
	d.addEventListener('click', ev => { if (ev.target === d) { d.close(); } });
	wurzel.append(d);
	d.showModal();
	auflisten();
	return d;
};
