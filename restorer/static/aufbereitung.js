'use strict';
(function () {
  const $ = id => document.getElementById(id);
  const feld = $('wechsel'), lage = $('lage');
  const seiten = JSON.parse(feld.dataset.seiten);        // [{b, h, funde: [[x, y, b, h, art, groesse], …]}, …]
  const NAMEN = { kopf: T('Doubtful note head: the print does not show it clearly'), fehlt: T('Missing in the restoration'), neu: T('New in the restoration'), griff: T('Chord diagram unclear: print left unchanged'), zeichen: T('Accidental unclear: print left unchanged'), ergaenzt: T('Stem added: invisible in the print, confirmed by the beam'), hals: T('Beam end without a stem'), linie: T('Staff line added: missing in the print'), loch: T('Removed: punch hole'), klammer: T('Removed: staple'), knick: T('Removed: crease'), rand: T('Removed: paper edge') };
  const ARTEN = ['orig', 'neu', 'farbe'];
  let i = 0, modus = 'tick', dran = 'orig', s = 1, x = 0, y = 0, fund = -1, uhr = 0, eingepasst = true;
  const gesamt = seiten.reduce((n, p) => n + p.funde.filter(f => !['loch', 'rand'].includes(f[4])).length, 0);
  const alle = seiten.reduce((n, p) => n + p.funde.length, 0);
  const da = (k) => { const b = $('w-' + k); return b.complete && b.naturalWidth > 0; };

  $('fundzahl').textContent = gesamt ? (gesamt === 1 ? T('{n} finding', { n: gesamt }) : T('{n} findings', { n: gesamt })) : T('No findings');
  $('fundzahl').classList.add(gesamt ? 'bg-warning' : 'bg-success');
  $('fund').disabled = !alle;

  const passend = () => Math.min(feld.clientWidth / seiten[i].b, feld.clientHeight / seiten[i].h);
  function setzen() {                                    // x/y: Bildpunkt der Seite in der Mitte des Feldes
    s = Math.min(3, Math.max(passend(), s));
    eingepasst = s <= passend() * 1.001;
    const hb = feld.clientWidth / 2 / s, hh = feld.clientHeight / 2 / s, p = seiten[i];
    x = hb * 2 >= p.b ? p.b / 2 : Math.min(p.b - hb, Math.max(hb, x));
    y = hh * 2 >= p.h ? p.h / 2 : Math.min(p.h - hh, Math.max(hh, y));
    lage.style.transform = 'translate(' + (feld.clientWidth / 2 - x * s) + 'px,' + (feld.clientHeight / 2 - y * s) + 'px) scale(' + s + ')';
    lage.style.setProperty('--strich', 2 / s + 'px');
  }
  function hin(fx, fy, fb, fh) {                         // Stelle in die Mitte holen und vergroessern
    s = Math.min(1.5, feld.clientWidth / (fb + 500), feld.clientHeight / (fh + 350));
    x = fx + fb / 2; y = fy + fh / 2;
    setzen();
  }
  function ganz() { s = 0; setzen(); }
  function zoomen(f, px, py) {
    const r = feld.getBoundingClientRect();
    const dx = px === undefined ? 0 : px - r.left - r.width / 2, dy = py === undefined ? 0 : py - r.top - r.height / 2;
    const alt = s; s = Math.min(3, Math.max(passend(), s * f));
    x += dx / alt - dx / s; y += dy / alt - dy / s;
    setzen();
  }

  function zeigen() {
    const k = modus === 'tick' ? dran : modus;
    for (const a of ARTEN) $('w-' + a).style.visibility = a === k ? 'visible' : 'hidden';
    const m = $('wmarke');
    m.textContent = { orig: T('Original'), neu: T('Restored'), farbe: T('Colours') }[k];
    m.dataset.art = k;
  }
  function takt() {
    clearTimeout(uhr);
    if (modus !== 'tick' || document.hidden) return;
    uhr = setTimeout(() => {
      if (da('orig') && da('neu')) { dran = dran === 'orig' ? 'neu' : 'orig'; zeigen(); }
      takt();
    }, 2350 - Number($('tempo').value));                 // Regler nach rechts = schneller, hoechstens knapp 3 Wechsel je Sekunde
  }
  function waehlen(m) {
    modus = m;
    document.querySelectorAll('[data-modus]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.modus === m)));
    $('legende').hidden = m !== 'farbe';
    $('tempofeld').hidden = m !== 'tick';
    zeigen(); takt();
  }
  function seite(n) {
    i = n; fund = -1; $('fundtext').textContent = '';
    const p = seiten[i];
    lage.style.width = p.b + 'px'; lage.style.height = p.h + 'px';
    $('wfehler').hidden = true;
    for (const a of ARTEN) {
      const b = $('w-' + a);
      b.onerror = () => { $('wfehler').hidden = false; };
      b.src = feld.dataset.basis + '/bild/' + a + '/' + (i + 1) + '?v=' + encodeURIComponent(feld.dataset.stand);
    }
    $('funde').replaceChildren(...p.funde.map(f => {
      const d = document.createElement('div');
      d.className = 'fund ' + f[4];
      d.title = NAMEN[f[4]] || f[4];
      Object.assign(d.style, { left: f[0] - 14 + 'px', top: f[1] - 14 + 'px', width: f[2] + 28 + 'px', height: f[3] + 28 + 'px' });
      return d;
    }));
    const art = { sanft: T('Cleaned only, not redrawn'), original: T('Taken over unchanged') }[p.art];
    $('seitenart').hidden = !art; $('seitenart').textContent = art ? art + (p.grund ? ': ' + p.grund : '') : '';
    const pr = $('probe');                               // Notenprobe: Notenerkennung vorher und nachher
    pr.hidden = p.gleich === undefined;
    if (!pr.hidden) {
      const zusatz = p.probe ? ' (' + p.probe + ')' : '';
      pr.textContent = p.gleich === null ? T('Music check not possible') + zusatz
        : T('Music check: {p}% match', { p: Math.floor(p.gleich * 100) }) + zusatz + (p.gleich < Number(pr.dataset.grenze) ? ' – ' + T('please look closer') : '');
    }
    $('seitenzahl').textContent = T('Page {n} / {total}', { n: i + 1, total: seiten.length });
    $('zurueck').disabled = i === 0; $('vor').disabled = i === seiten.length - 1;
    ganz(); zeigen(); notenZeigen();
  }
  function blaettern(d) { const n = i + d; if (n >= 0 && n < seiten.length) seite(n); }
  function naechster() {
    if (!alle) return;
    let n = i, f = fund + 1;
    while (f >= seiten[n].funde.length) { n = (n + 1) % seiten.length; f = 0; }
    if (n !== i) seite(n);
    fund = f;
    hin(...seiten[i].funde[f].slice(0, 4));
    $('fundtext').textContent = NAMEN[seiten[i].funde[f][4]] || '';
    [...$('funde').children].forEach((d, j) => d.classList.toggle('dran', j === f));
  }

  let noten = null;                                      // Stellen zum Pruefen aus den gelesenen Noten, wird nachgeladen
  function notenZeigen() {                               // nur die der gezeigten Seite
    $('takt').hidden = true;
    // ohne gelesene Noten (Stueck oder Seite) oder ohne jeden Hinweis: nichts zeigen
    const da_ = !!noten && noten.hinweise.length > 0 && noten.seiten.includes(i + 1);
    $('noten').hidden = !da_;
    if (!da_) return;
    const hier = noten.hinweise.filter(h => h.seite === i + 1), andere = noten.hinweise.length - hier.length;
    $('notenzahl').textContent = hier.length ? (hier.length === 1 ? T('Music: {n} spot to check', { n: hier.length }) : T('Music: {n} spots to check', { n: hier.length }))
      : T('Music: nothing here, {n} on other pages', { n: andere });
    $('notenliste').replaceChildren(...hier.map(h => {
      const li = document.createElement('li'), e = document.createElement(h.ort ? 'button' : 'span'), wo = document.createElement('strong');
      wo.textContent = T('Bar {bar}', { bar: h.takt }) + (h.stimme !== 'alle' ? ', ' + h.stimme : '');
      e.append(wo, ': ' + h.text);
      if (h.ort) {
        e.type = 'button';
        e.title = h.genau ? T('Show bar in the image') : T('Show staff in the image (exact bar unknown)');
        e.addEventListener('click', () => {
          const p = seiten[i], [ox, oy, ob, oh] = h.ort, r = [ox * p.b, oy * p.h, ob * p.b, oh * p.h], t = $('takt');
          Object.assign(t.style, { left: r[0] + 'px', top: r[1] + 'px', width: r[2] + 'px', height: r[3] + 'px' });
          t.hidden = false;
          document.querySelectorAll('#notenliste button').forEach(b => b.setAttribute('aria-current', String(b === e)));
          hin(...r);
        });
      }
      li.append(e);
      return li;
    }));
  }

  document.querySelectorAll('[data-modus]').forEach(b => b.addEventListener('click', () => waehlen(b.dataset.modus)));
  $('tempo').addEventListener('input', takt);
  $('rahmen').addEventListener('change', e => { $('funde').hidden = !e.target.checked; });
  $('fund').addEventListener('click', naechster);
  $('zurueck').addEventListener('click', () => blaettern(-1));
  $('vor').addEventListener('click', () => blaettern(1));
  document.addEventListener('visibilitychange', takt);
  new ResizeObserver(() => eingepasst ? ganz() : setzen()).observe(feld);
  feld.addEventListener('wheel', e => { e.preventDefault(); zoomen(e.deltaY < 0 ? 1.25 : 0.8, e.clientX, e.clientY); }, { passive: false });
  feld.addEventListener('dblclick', e => s > passend() * 1.01 ? ganz() : zoomen(3, e.clientX, e.clientY));

  const finger = new Map();                              // Ziehen mit einem, Zoomen mit zwei Fingern
  feld.addEventListener('pointerdown', e => { if (e.button) return; finger.set(e.pointerId, [e.clientX, e.clientY]); feld.setPointerCapture(e.pointerId); });
  feld.addEventListener('pointermove', e => {
    const alt = finger.get(e.pointerId);
    if (!alt) return;
    const neu = [e.clientX, e.clientY];
    if (finger.size === 1) { x -= (neu[0] - alt[0]) / s; y -= (neu[1] - alt[1]) / s; setzen(); }
    else {
      const o = [...finger].find(([id]) => id !== e.pointerId)[1];
      zoomen(Math.hypot(neu[0] - o[0], neu[1] - o[1]) / Math.max(1, Math.hypot(alt[0] - o[0], alt[1] - o[1])), (neu[0] + o[0]) / 2, (neu[1] + o[1]) / 2);
    }
    finger.set(e.pointerId, neu);
  });
  for (const t of ['pointerup', 'pointercancel']) feld.addEventListener(t, e => finger.delete(e.pointerId));

  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('dialog[open]') || !$('menue').hidden) return;
    const eingabe = e.target.matches('input, select, textarea');
    if (eingabe && e.target.type === 'range' && e.key.startsWith('Arrow')) return;
    const knopf = document.querySelector('[data-taste="' + e.key + '"]');
    if (e.key === ' ') { if (e.target.matches('button, input, a, summary')) return; naechster(); }
    else if (e.key === 'ArrowLeft') blaettern(-1);
    else if (e.key === 'ArrowRight') blaettern(1);
    else if ('tfoa'.includes(e.key) && e.key.length === 1) waehlen({ t: 'tick', f: 'farbe', o: 'orig', a: 'neu' }[e.key]);
    else if (e.key === '+') zoomen(1.5);
    else if (e.key === '-') zoomen(1 / 1.5);
    else if (e.key === '0') ganz();
    else if (e.key === 'n' && $('weiter')) $('weiter').click();
    else if (e.key === 'Escape') location.href = feld.dataset.liste;
    else if (knopf && !e.repeat) knopf.click();
    else return;
    e.preventDefault();
  });

  seite(0); waehlen('tick');
  // neben der Seite ist Platz fuer die Liste, ueber ihr (schmal, hochkant) bleibt sie zugeklappt
  $('noten').open = matchMedia('(min-width: 900px) and (min-aspect-ratio: 1/1)').matches;
  fetch(feld.dataset.basis + '/hinweise.json').then(r => r.ok ? r.json() : null).then(d => { noten = d; notenZeigen(); }).catch(() => {});
})();
