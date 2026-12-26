'use strict';
(function () {
  const PHASEN = {
    inventur: T('Taking inventory'), liest: T('Reading music'), vergleicht: T('Comparing pieces'), raender: T('Trimming white margins'), probe: T('Checking restored music'),
    liedtext: T('Reading lyrics'), lieder: T('Reading songs in collections'), ki: T('Asking the AI'), wartet: T('Waiting'), pause: T('Pause'), fertig: T('Finished')
  };
  const $ = id => document.getElementById(id);
  const setze = (id, text) => { const e = $(id); if (e.textContent !== text) e.textContent = text; };
  const zahl = n => (n === null || n === undefined) ? '–' : Number(n).toLocaleString(SPRACHE);

  function zeit(t) {
    if (typeof t !== 'number') return t ? String(t) : '–';
    const d = new Date(t * 1000);
    const uhr = d.toLocaleTimeString(SPRACHE, { hour: '2-digit', minute: '2-digit' });
    if (d.toDateString() === new Date().toDateString()) return T('today {time}', { time: uhr });
    return d.toLocaleDateString(SPRACHE, { day: '2-digit', month: '2-digit', year: 'numeric' }) + ' ' + uhr;
  }

  function dauer(s) {
    if (s === null || s === undefined) return '–';
    s = Math.max(0, Math.round(s));
    if (s < 60) return s + ' s';
    if (s < 3600) return Math.floor(s / 60) + ' min';
    if (s < 86400) return Math.floor(s / 3600) + ' h ' + Math.floor(s % 3600 / 60) + ' min';
    const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600);
    return d === 1 ? T('{d} day {h} h', { d, h }) : T('{d} days {h} h', { d, h });
  }

  function balken(name, w) {
    const b = $('b-' + name);
    b.max = w.gesamt || 1;
    b.value = w.erledigt;
    const p = w.gesamt ? Math.floor(100 * w.erledigt / w.gesamt) : 0;
    setze('t-' + name, T('{done} of {total} ({p}%)', { done: zahl(w.erledigt), total: zahl(w.gesamt), p }));
  }

  // Neuer Block; fehlt der Schlüssel im Server noch, bleibt er unsichtbar.
  function lieder(v) {
    $('lieder').hidden = !v;
    if (!v) return;
    const teil = (name, x, von) => {
      const b = $('b-' + name);
      b.max = von || 1;
      b.value = x || 0;
      setze('t-' + name, T('{done} of {total} ({p}%)', { done: zahl(x), total: zahl(von), p: von ? Math.floor(100 * x / von) : 0 }));
    };
    teil('lieder', v.baende_fertig, v.baende);
    teil('liederseiten', v.seiten, v.seiten_gesamt);
    setze('l-lieder', zahl(v.lieder));
    setze('l-rest', v.rest_sek === 0 ? T('nothing left') : dauer(v.rest_sek));
  }

  // Übersicht: Zeilen nur einmal anlegen, danach Werte ersetzen (Vorleseprogramme behalten ihre Stelle).
  const vorgaenge = {};
  function uebersicht(daten) {
    const namen = daten.map(v => v.id).join();
    const ul = $('vorgaenge');
    if (ul.dataset.namen !== namen) {
      ul.dataset.namen = namen;
      ul.replaceChildren(...daten.map(v => {
        const li = element('li');
        const t = vorgaenge[v.id] = {};
        const kopf = element('div', undefined, 'v-kopf');
        t.zeile = li;
        t.marke = element('span', T('Running'), 'v-marke');
        const name = element('span', undefined, 'v-name');
        name.append(element('b', v.name), t.marke);
        kopf.append(name, t.zahl = element('span', undefined, 'v-zahl'));
        t.balken = element('div', undefined, 'v-balken');
        t.balken.setAttribute('role', 'progressbar');
        t.balken.setAttribute('aria-label', v.name);
        t.balken.setAttribute('aria-valuemin', '0');
        t.balken.setAttribute('aria-valuemax', '100');
        t.balken.append(t.fuellung = element('i'));
        li.append(kopf, t.balken, t.jetzt = element('div', undefined, 'v-jetzt'), t.hinweis = element('div', undefined, 'small text-muted'));
        return li;
      }));
    }
    const text = (e, s) => { if (e.textContent !== s) e.textContent = s; };
    for (const v of daten) {
      const t = vorgaenge[v.id];
      const prozent = T('{p}%', { p: v.prozent === 0 && v.erledigt ? T('under 1') : v.prozent });
      const menge = T('{done} of {total} {unit}', { done: zahl(v.erledigt), total: zahl(v.gesamt), unit: v.einheit });
      t.zeile.classList.toggle('aktiv', !!v.aktiv);
      t.marke.hidden = !v.aktiv;
      text(t.zahl, prozent + ' · ' + menge);
      t.balken.setAttribute('aria-valuenow', v.prozent);
      t.balken.setAttribute('aria-valuetext', prozent + ', ' + menge);
      t.fuellung.style.width = (v.erledigt ? Math.max(0.5, 100 * v.erledigt / v.gesamt) : 0) + '%';
      text(t.jetzt, v.jetzt + (v.rest ? ' · ' + T('{time} of work left', { time: v.rest }) : ''));
      text(t.hinweis, v.hinweis);
    }
  }

  const stand = {};
  function liste(id, daten, leer, bauen) {
    const schluessel = JSON.stringify(daten);
    if (stand[id] === schluessel) return;   // nicht neu aufbauen: Scrollposition bleibt
    stand[id] = schluessel;
    const ul = $(id);
    ul.replaceChildren(...daten.map(bauen));
    if (!daten.length) ul.append(element('li', leer, 'text-muted'));
  }

  function element(name, text, klasse) {
    const e = document.createElement(name);
    if (text !== undefined) e.textContent = text;
    if (klasse) e.className = klasse;
    return e;
  }

  function modusZeigen(modus) {
    document.querySelectorAll('[data-modus]').forEach(k =>
      k.setAttribute('aria-pressed', String(k.dataset.modus === modus)));
  }

  function zeigen(d) {
    const l = d.lauf || {};
    uebersicht(d.fortschritt || []);
    modusZeigen(d.modus);
    $('warnung').hidden = d.laeuft;
    setze('warnung-text', l.herzschlag ? T('Last sign of life {time}.', { time: zeit(l.herzschlag) }) : T('No sign of life yet.'));
    setze('phase', d.laeuft ? (PHASEN[l.phase] || l.phase || T('Running')) : T('Stopped'));
    setze('grund', d.laeuft ? (l.grund || '') : '');
    // Wie viel Rechenleistung: fehlen die Angaben, bleibt das Schild weg.
    const schild = $('cpus');
    schild.hidden = !d.laeuft || l.gedrosselt === undefined || d.modus === 'pause';
    if (!schild.hidden) {
      setze('cpus', l.gedrosselt ? '1 CPU · ' + l.gedrosselt : T('all CPUs'));
      schild.title = l.gedrosselt ? T('Throttled: {reason}', { reason: l.gedrosselt }) : T('Not throttled');
      schild.classList.toggle('bg-warning', !!l.gedrosselt);
      schild.classList.toggle('bg-success', !l.gedrosselt);
    }
    const titel = d.laeuft && l.titel ? l.titel + (l.seite ? ' – ' + T('Page {n}', { n: l.seite }) : '') : '';
    setze('titel', titel);
    setze('seit', d.laeuft && l.seit ? T('since {time} ({duration})', { time: zeit(l.seit), duration: dauer(d.jetzt - l.seit) }) : '');

    const link = $('vorschau-link'), bild = $('vorschau');
    if (d.laeuft && Number.isInteger(l.stueck) && Number.isInteger(l.seite)) {
      const url = '/vorschau/' + l.stueck + '/' + l.seite + '?b=400';
      if (bild.getAttribute('src') !== url) {
        link.hidden = true;
        bild.onload = () => { link.hidden = false; };
        bild.onerror = () => { link.hidden = true; };
        bild.src = url;
        link.href = '/vorschau/' + l.stueck + '/' + l.seite + '?b=1400';
      }
    } else {
      link.hidden = true;
      bild.removeAttribute('src');
    }

    balken('einzel', d.einzel);
    window.kopfFortschritt(d.einzel);
    lieder(d.lieder);
    balken('sammel', d.sammel);
    setze('s-gesamt', zahl(d.seiten.gesamt));
    setze('s-stunde', zahl(d.seiten.stunde));
    setze('s-sek', d.sek_pro_seite ? d.sek_pro_seite.toLocaleString(SPRACHE, { maximumFractionDigits: 1 }) : '–');
    setze('s-rest', d.rest_sek === 0 ? T('nothing left') : dauer(d.rest_sek));
    const a = d.aufgenommen;
    setze('a-anfaenge', T('{done} of {total}', { done: zahl(a.anfaenge), total: zahl(a.gelesen) }));
    setze('a-texte', T('{done} of {total}', { done: zahl(a.texte), total: zahl(a.gelesen) }));
    for (const [k, v] of Object.entries(d.urteile)) setze('u-' + k, zahl(v));

    const inv = d.inventur;
    setze('i-inventur', inv ? T('{time} – {files} files, {pieces} pieces, {new} new', { time: zeit(inv.am), files: zahl(inv.dateien), pieces: zahl(inv.stuecke), new: zahl(inv.neu) }) : '–');
    setze('i-wochenstand', d.wochenstand ? zeit(d.wochenstand.am) : '–');
    setze('i-schluessel', d.ki.schluessel === undefined ? T('unknown') : (d.ki.schluessel ? T('yes') : T('no')));
    const usd = x => (x === undefined || x === null) ? '–'
      : Number(x).toLocaleString(SPRACHE, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' $';
    setze('i-kosten', T('{done} of {total}', { done: usd(d.ki.kosten || 0), total: usd(d.ki.limit) }));

    setze('fehler-zahl', zahl(d.fehler.anzahl));
    liste('fehler', d.fehler.liste, T('No errors.'), f => {
      const li = element('li');
      const a = element('a', f.titel || f.schluessel);
      a.href = '/datei/' + f.id;
      a.target = '_blank';
      a.rel = 'noopener';
      li.append(a, element('div', (f.ordner ? f.ordner + ': ' : '') + (f.fehler || ''), 'small text-muted'));
      return li;
    });
    liste('ereignisse', d.ereignisse, T('No events yet.'), e => {
      const li = element('li', undefined, 'ereignis' + (e.art === 'fehler' ? ' rot' : ''));
      li.append(element('time', zeit(e.am), 'text-muted'), element('span', e.text));
      return li;
    });
  }

  function melden(text) {
    const m = $('meldung');
    m.textContent = text;
    m.hidden = !text;
    clearTimeout(melden.t);
    melden.t = setTimeout(() => { m.hidden = true; }, 8000);
  }

  let timer;
  async function laden() {
    clearTimeout(timer);
    try {
      const r = await fetch('/api/status', { cache: 'no-store', signal: AbortSignal.timeout(15000) });
      if (!r.ok) throw new Error(r.status);
      zeigen(await r.json());
    } catch (e) {
      setze('phase', T('Server not reachable'));
      setze('grund', T('The display keeps trying.'));
    }
    clearTimeout(timer);
    timer = setTimeout(laden, 3000);
  }

  async function senden(url, daten) {
    try {
      const r = await fetch(url, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten || {})
      });
      const d = await r.json();
      if (d.meldung || d.fehler) melden(d.meldung || d.fehler);
    } catch (e) {
      melden(T('That did not work.'));
    }
    laden();
  }

  document.querySelectorAll('[data-modus]').forEach(k => k.addEventListener('click', () => {
    modusZeigen(k.dataset.modus);
    senden('/api/steuerung', { modus: k.dataset.modus });
  }));
  $('starten').addEventListener('click', () => senden('/api/arbeiter_start'));
  laden();
})();
