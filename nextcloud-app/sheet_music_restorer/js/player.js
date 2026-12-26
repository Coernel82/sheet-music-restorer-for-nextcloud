// Spielt die gelesenen Noten mit echten Aufnahmen ab; der Strich läuft über die Notenseite.
(async () => {
  'use strict';
  const $ = id => document.getElementById(id);
  const blaetter = $('blaetter'), rolle = $('rolle'), knopf = $('start'), hinweis = $('hinweis');
  const HALB = { C: 0, Ds: 3, Fs: 6, A: 9, D: 2, F: 5, As: 10 };
  const KLANG = {
    klavier: ['A0', 'C1', 'Ds1', 'Fs1', 'A1', 'C2', 'Ds2', 'Fs2', 'A2', 'C3', 'Ds3', 'Fs3', 'A3', 'C4', 'Ds4', 'Fs4', 'A4', 'C5', 'Ds5', 'Fs5', 'A5', 'C6', 'Ds6', 'Fs6', 'A6', 'C7'],
    klarinette: ['D3', 'F3', 'As3', 'D4', 'F4', 'As4', 'D5', 'F5', 'As5', 'D6'],
  };
  const midi = n => { const [, t, o] = n.match(/^([A-G]s?)(\d)$/); return 12 * (+o + 1) + HALB[t]; };
  const merk = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('player-' + k)); localStorage.setItem('player-' + k, JSON.stringify(v)); } catch { return null; } };

  let daten;
  try {
    const r = await fetch(blaetter.dataset.spiel);
    if (!r.ok) throw new Error(r.status);
    daten = await r.json();
  } catch { knopf.classList.add('kaputt'); knopf.textContent = T('Not possible'); $('ort').textContent = hinweis.textContent = T('The recognised music cannot be loaded.'); return; }

  // In der Nextcloud-App stehen die Seiten nicht im HTML, sondern in den Spieldaten
  if (!blaetter.children.length) (daten.blaetter || []).forEach(([b, h], i) => {
    const d = document.createElement('div'), img = document.createElement('img');
    d.className = 'blatt'; d.dataset.nr = i; d.style.aspectRatio = b + ' / ' + h;
    img.alt = T('Page {n}', { n: i + 1 }); img.draggable = false; img.loading = i < 2 ? 'eager' : 'lazy';
    img.src = blaetter.dataset.bilder.replace('NUMMER', i + 1) + '?v=' + daten.stand;
    d.append(img); blaetter.append(d);
  });

  // ---- Zeitachse: gespielte Takte hintereinander, Zeit in Vierteln; Wiederholungen stehen mehrfach darin
  const OHNE_ANGABE = 92;
  const gedruckt = [];
  { let bpm = 0;
    daten.seiten.forEach((s, seite) => s.takte.forEach(t => { bpm = t.tempo || bpm; gedruckt.push({ ...t, seite, nr: gedruckt.length, bpm }); }));
    const erstes = gedruckt.find(t => t.bpm);
    gedruckt.forEach(t => { t.bpm ||= erstes ? erstes.bpm : OHNE_ANGABE; }); }
  const spruenge = daten.sprung || [];                       // D.C. und D.S.: von, nach, dazu ab/coda oder ende
  const hatWdh = spruenge.length > 0 || gedruckt.some(t => (t.wdh || '').includes('r')), hatTempo = gedruckt.some(t => t.tempo);
  const folge = mit => {
    if (!mit) return gedruckt.map(t => ({ ...t, mal: 1 }));
    const f = [];
    let ab = 0;
    for (const s of spruenge) {
      if (s.von < ab) continue;
      lauf(f, ab, s.von);
      // nach dem Sprung ohne Wiederholungen, gleich in den letzten Schluss
      const bis = s.ab ?? s.ende ?? s.von;
      for (let i = s.nach; i <= bis; i++) if (!gedruckt[i].schluss) f.push({ ...gedruckt[i], mal: 2 });
      if (s.ende !== undefined) return f;
      ab = s.coda ?? s.von + 1;
    }
    lauf(f, ab, gedruckt.length - 1);
    return f;
  };
  const lauf = (f, von, bis) => {
    const fertig = new Map();
    let anfang = von, mal = 1;
    for (let i = von; i <= bis;) {
      const t = gedruckt[i], w = t.wdh || '';
      if (w.includes('v') && i !== anfang) { anfang = i; mal = 1; }
      if (!(t.schluss && mal > letztes(i))) f.push({ ...t, mal });     // 1. Schluss entfällt beim letzten Mal
      if (w.includes('r')) {
        const n = fertig.get(i) || 0;
        if (n < (t.oft || 1)) { fertig.set(i, n + 1); mal = n + 2; i = anfang; continue; }
        mal = 1; anfang = i + 1;
      }
      i++;
    }
  };
  // wie oft der Schluss gilt, zu dem Takt i gehört: steht am Wiederholungszeichen ("1.2." = 2)
  const letztes = i => { while (i < gedruckt.length - 1 && !(gedruckt[i].wdh || '').includes('r')) i++; return gedruckt[i].oft || 1; };
  let takte = [], noten = [], schlaege = [], ende = 0;
  const aufbauen = mit => {
    takte = folge(mit); noten = []; schlaege = [];
    let zeit = 0, sek = 0;
    const offen = new Map();                                  // begonnene Haltebögen: Stimme/Ton -> Note
    takte.forEach((t, nr) => {
      t.ab = zeit; t.sek = sek;
      const da = new Set();
      t.noten.forEach(([v, d, h, st, halt, bindet]) => {
        const k = st + '/' + h, start = zeit + v;
        if (da.has(k + '/' + v)) return;
        da.add(k + '/' + v);
        const vor = halt && offen.get(k);
        if (vor && Math.abs(vor.ab + vor.dauer - start) < .02) { vor.dauer += d; if (!bindet) offen.delete(k); return; }
        const n = { ab: start, dauer: d, h, st, betont: v === 0, takt: nr };
        noten.push(n);
        if (bindet) offen.set(k, n); else offen.delete(k);
      });
      for (let v = 0; v < t.laenge - .01; v++) schlaege.push([zeit + v, !v]);
      zeit += t.laenge; sek += t.laenge * 60 / t.bpm;
    });
    noten.sort((a, b) => a.ab - b.ab);
    ende = zeit;
  };
  $('wdh').checked = hatWdh && merk('wdh') !== false;
  $('wdh').parentNode.hidden = !hatWdh;
  aufbauen($('wdh').checked);
  const unklar = gedruckt.filter(t => !t.passt).length;
  const taktNr = b => { let a = 0, z = takte.length - 1; while (a < z) { const m = (a + z + 1) >> 1; if (takte[m].ab <= b + 1e-6) a = m; else z = m - 1; } return a; };
  const taktBei = b => takte[taktNr(b)];
  const sekunden = b => { const t = taktBei(b); return t.sek + (b - t.ab) * 60 / t.bpm; };       // bei gedrucktem Tempo
  const viertel = s => {
    let a = 0, z = takte.length - 1;
    while (a < z) { const m = (a + z + 1) >> 1; if (takte[m].sek <= s + 1e-6) a = m; else z = m - 1; }
    return takte[a].ab + (s - takte[a].sek) * takte[a].bpm / 60;
  };

  // ---- Stimmen: Gesang bekommt ein eigenes Instrument
  const klavierSysteme = daten.stimmen.filter(s => s[0] !== 'Voice').length;
  let hand = 0;
  const stimmen = daten.stimmen.map(([name], i) => {
    const gesang = name === 'Voice';
    if (!gesang) hand++;
    return { name: gesang ? T('Vocals') : klavierSysteme === 2 ? (hand === 1 ? T('Piano right hand') : T('Piano left hand')) : T('Piano {n}', { n: hand }),
             instrument: gesang ? 'klarinette' : 'klavier', laut: merk('laut' + i) ?? (gesang ? 70 : 75) };
  });

  // ---- Ton
  const AC = window.AudioContext || window.webkitAudioContext;
  const ac = new AC({ latencyHint: 'playback' }), aus = ac.createDynamicsCompressor();
  aus.threshold.value = -14; aus.ratio.value = 3; aus.connect(ac.destination);
  const hall = ac.createConvolver(), hallMenge = ac.createGain();
  { // kleiner Raum, damit es nicht trocken klingt
    const n = Math.floor(ac.sampleRate * 1.5), b = ac.createBuffer(2, n, ac.sampleRate);
    for (let k = 0; k < 2; k++) { const x = b.getChannelData(k); for (let i = 0; i < n; i++) x[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3.2); }
    hall.buffer = b; hallMenge.gain.value = .11; hall.connect(hallMenge).connect(aus);
  }
  stimmen.forEach((s, i) => {
    s.gain = ac.createGain(); s.gain.gain.value = (s.laut / 100) ** 2; s.gain.connect(aus); s.gain.connect(hall);
    const l = document.createElement('label');
    l.className = 'regler';
    l.innerHTML = '<span></span><output></output><input type="range" min="0" max="100" step="5">';
    const [n, o, r] = l.children;
    n.textContent = s.name; r.value = s.laut;
    const zeig = () => { o.textContent = +r.value ? T('{p}%', { p: r.value }) : T('muted'); };
    r.addEventListener('input', () => { s.gain.gain.setTargetAtTime((r.value / 100) ** 2, ac.currentTime, .02); merk('laut' + i, +r.value); zeig(); });
    zeig(); $('stimmen').append(l);
  });

  const proben = {};
  const HOECHSTENS = 9;                                       // Sekunden; die vollen Aufnahmen belegen entpackt 160 MB, zu viel fürs Handy
  const kuerzen = b => {
    const n = Math.min(b.length, Math.floor(HOECHSTENS * b.sampleRate));
    if (n === b.length) return b;
    const k = ac.createBuffer(b.numberOfChannels, n, b.sampleRate), aus = Math.floor(.6 * b.sampleRate);
    for (let c = 0; c < b.numberOfChannels; c++) {
      const x = b.getChannelData(c).subarray(0, n), y = k.getChannelData(c);
      y.set(x);
      for (let i = 0; i < aus; i++) y[n - 1 - i] *= i / aus;
    }
    return k;
  };
  const laden = async () => {
    for (const ins of new Set(stimmen.map(s => s.instrument))) {
      // nur Aufnahmen, die dieses Stück braucht, auch wenn es bis zu 7 Halbtöne verschoben wird
      const h = noten.filter(n => stimmen[n.st].instrument === ins).map(n => n.h);
      if (!h.length) { proben[ins] = []; continue; }
      const alle = KLANG[ins].map(n => ({ n, h: midi(n) })), tief = Math.min(...h) - 7, hoch = Math.max(...h) + 7;
      const nah = x => alle.reduce((a, b) => Math.abs(b.h - x) < Math.abs(a.h - x) ? b : a).h;
      const von = nah(tief), bis = nah(hoch), noetig = alle.filter(a => a.h >= von && a.h <= bis);
      proben[ins] = [];
      for (let i = 0; i < noetig.length; i += 4) {            // in kleinen Gruppen, damit nie alles zugleich entpackt im Speicher liegt
        proben[ins].push(...await Promise.all(noetig.slice(i, i + 4).map(async ({ n, h }) => {
          const r = await fetch(`${blaetter.dataset.klang}${ins}/${n}.ogg`);
          if (!r.ok) throw new Error(n);
          return { h, b: kuerzen(await ac.decodeAudioData(await r.arrayBuffer())) };
        })));
      }
      proben[ins].sort((a, b) => a.h - b.h);
    }
  };

  let laufend = new Set();
  const ton = (n, wann, laenge) => {
    const s = stimmen[n.st], h = n.h + verschiebung, p = proben[s.instrument].reduce((a, b) => Math.abs(b.h - h) < Math.abs(a.h - h) ? b : a);
    const q = ac.createBufferSource(), g = ac.createGain(), klav = s.instrument === 'klavier';
    q.buffer = p.b; q.playbackRate.value = 2 ** ((h - p.h) / 12);
    const v = (klav ? .85 : .5) * (n.betont ? 1 : .86), an = klav ? .003 : .03, los = klav ? .28 : .09;
    const dauer = Math.max(.08, laenge - (klav ? 0 : .03));
    g.gain.setValueAtTime(0, wann); g.gain.linearRampToValueAtTime(v, wann + an);
    g.gain.setValueAtTime(v, wann + dauer); g.gain.exponentialRampToValueAtTime(.0008, wann + dauer + los);
    q.connect(g).connect(s.gain); q.start(wann); q.stop(wann + dauer + los + .02);
    const x = { q, g }; laufend.add(x); q.onended = () => laufend.delete(x);
  };
  const tick = (wann, eins) => {
    const o = ac.createOscillator(), g = ac.createGain();
    o.frequency.value = eins ? 1500 : 1000; g.gain.setValueAtTime(.18, wann); g.gain.exponentialRampToValueAtTime(.0005, wann + .05);
    o.connect(g).connect(aus); o.start(wann); o.stop(wann + .06);
    const x = { q: o, g }; laufend.add(x); o.onended = () => laufend.delete(x);
  };
  const still = () => {
    const t = ac.currentTime;
    laufend.forEach(({ q, g }) => { try { g.gain.cancelScheduledValues(t); g.gain.setTargetAtTime(0, t, .02); q.stop(t + .12); } catch { /* schon zu Ende */ } });
    laufend = new Set();
  };

  // ---- Ablauf
  let spielt = false, ort = 0, t0 = 0, b0 = 0, naechste = 0, schlag = 0, uhr = 0, verschiebung = 0;
  const regler = $('tempo');                                  // Anteil am gedruckten Tempo in Prozent
  regler.min = 30; regler.max = 200; regler.step = 5; regler.value = merk('anteil' + location.pathname) || 100;
  let anteil = regler.value / 100;
  const wann = b => t0 + (sekunden(b) - sekunden(b0)) / anteil;
  const nach = s => viertel(sekunden(b0) + s * anteil);       // s Sekunden nach dem Start
  const jetzt = () => spielt ? Math.min(ende, Math.max(b0, nach(ac.currentTime - t0))) : ort;
  const planen = () => {
    const bis = nach(ac.currentTime + (document.hidden ? 2.5 : .35) - t0);
    for (; naechste < noten.length && noten[naechste].ab < bis; naechste++) {
      const n = noten[naechste], w = wann(n.ab);
      ton(n, Math.max(ac.currentTime, w), wann(n.ab + n.dauer) - w);
    }
    for (; schlag < schlaege.length && schlaege[schlag][0] < bis; schlag++) if ($('klick').checked) tick(Math.max(ac.currentTime, wann(schlaege[schlag][0])), schlaege[schlag][1]);
    if (jetzt() >= ende - 1e-6) { halt(); ort = 0; zeichne(); }
  };
  const los = () => {
    if (ort >= ende - .01) ort = 0;
    b0 = ort; t0 = ac.currentTime + .12; spielt = true;
    naechste = noten.findIndex(n => n.ab >= b0 - .001); if (naechste < 0) naechste = noten.length;
    schlag = schlaege.findIndex(x => x[0] >= b0 - .001); if (schlag < 0) schlag = schlaege.length;
    planen(); clearInterval(uhr); uhr = setInterval(planen, 90);
    knopf.textContent = T('Pause'); knopf.classList.add('laeuft'); requestAnimationFrame(bild);
  };
  const halt = () => { ort = jetzt(); spielt = false; clearInterval(uhr); still(); knopf.textContent = T('Play'); knopf.classList.remove('laeuft'); };
  const umschalten = async () => { if (knopf.disabled) return; if (spielt) { halt(); zeichne(); } else { await ac.resume(); los(); } };
  const gehe = b => { const lief = spielt; if (lief) halt(); ort = Math.max(0, Math.min(ende, b)); zeichne(true); if (lief) los(); };

  // ---- Zeitleiste
  const lauf_ = $('lauf'), uhrzeit = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  let zieht = false, zeitText = '';
  const zeigZeit = s => {
    const ganz = sekunden(ende) / anteil, x = uhrzeit(s) + ' / ' + uhrzeit(ganz);
    if (!zieht) lauf_.value = 1000 * s / ganz;
    lauf_.style.setProperty('--teil', lauf_.value / 10 + '%');
    if (x !== zeitText) { zeitText = x; $('zeit').textContent = uhrzeit(s); $('dauer').textContent = uhrzeit(ganz); lauf_.setAttribute('aria-valuetext', x); }
  };
  lauf_.addEventListener('input', () => { zieht = true; zeigZeit(lauf_.value / 1000 * sekunden(ende) / anteil); });
  lauf_.addEventListener('change', () => { zieht = false; gehe(viertel(lauf_.value / 1000 * sekunden(ende))); });

  // ---- Strich
  const strich = document.createElement('div'), feld = document.createElement('div');
  strich.className = 'strich'; feld.className = 'taktfeld';
  let zeile = '', tempoText = '';
  const zeigTempo = t => {
    const x = T('{p}% · {bpm} quarter notes/min', { p: Math.round(anteil * 100), bpm: Math.round(t.bpm * anteil) });
    if (x !== tempoText) $('tempo-wert').textContent = tempoText = x;
  };
  const zeichne = springe => {
    const b = jetzt(), i = taktNr(b), t = takte[i], v = b - t.ab, p = t.punkte, blatt = blaetter.children[t.seite];
    let k = 0;
    while (k < p.length - 2 && p[k + 1][0] <= v) k++;
    const [v0, x0] = p[k], [v1, x1] = p[k + 1] || p[k], x = v1 > v0 ? x0 + (x1 - x0) * Math.min(1, Math.max(0, (v - v0) / (v1 - v0))) : x0;
    if (strich.parentNode !== blatt) blatt.append(feld, strich);
    strich.style.cssText = `left:${x * 100}%;top:${t.o * 100}%;height:${(t.u - t.o) * 100}%`;
    feld.style.cssText = `left:${p[0][1] * 100}%;top:${t.o * 100}%;width:${(p[p.length - 1][1] - p[0][1]) * 100}%;height:${(t.u - t.o) * 100}%`;
    $('ort').textContent = T('Page {page} of {pages} · bar {bar} of {bars}', { page: t.seite + 1, pages: daten.seiten.length, bar: t.nr + 1, bars: gedruckt.length }) + (t.mal > 1 ? ' · ' + T('repeat') : '');
    zeigTempo(t);
    if (!zieht) zeigZeit(sekunden(b) / anteil);
    const z = t.seite + '/' + t.system;
    if ((z !== zeile || springe) && $('folgen').checked) {
      const r = rolle.getBoundingClientRect(), bl = blatt.getBoundingClientRect(), oben = bl.top + t.o * bl.height - r.top, h = (t.u - t.o) * bl.height;
      const platz = Math.max(12, Math.min(r.height * .16, r.height - h - 12));
      if (zeile || springe) rolle.scrollTo({ top: rolle.scrollTop + oben - platz, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    }
    zeile = z;
  };
  const bild = () => { if (!spielt) return; zeichne(); requestAnimationFrame(bild); };

  blaetter.addEventListener('click', e => {
    const blatt = e.target.closest('.blatt'); if (!blatt) return;
    const r = blatt.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height, s = +blatt.dataset.nr;
    const hier = takte.filter(t => t.seite === s); if (!hier.length) return;
    const ab = t => y < t.o ? t.o - y : y > t.u ? y - t.u : 0, dy = Math.min(...hier.map(ab));
    const reihe = hier.filter(t => ab(t) === dy), t = reihe.find(t => x <= t.punkte[t.punkte.length - 1][1]) || reihe[reihe.length - 1];
    const v = t.punkte.slice(0, -1).reduce((a, p) => Math.abs(p[1] - x) < Math.abs(a[1] - x) ? p : a)[0];
    gehe(t.ab + v);
  });
  knopf.addEventListener('click', umschalten);
  $('anfang').addEventListener('click', () => gehe(0));
  regler.addEventListener('input', () => { const lief = spielt; if (lief) halt(); anteil = regler.value / 100; merk('anteil' + location.pathname, +regler.value); zeichne(); if (lief) los(); });
  $('wdh').addEventListener('change', () => {
    const lief = spielt; if (lief) halt();
    const t = taktBei(ort), v = ort - t.ab;
    merk('wdh', $('wdh').checked); aufbauen($('wdh').checked);
    ort = takte.find(x => x.nr === t.nr).ab + v; zeichne(); if (lief) los();
  });
  const zeigTon = () => { $('ton-wert').textContent = verschiebung ? (verschiebung > 0 ? '+' : '−') + (Math.abs(verschiebung) === 1 ? T('{n} semitone', { n: 1 }) : T('{n} semitones', { n: Math.abs(verschiebung) })) : T('as printed'); };
  $('ton').addEventListener('input', () => { const lief = spielt; if (lief) halt(); verschiebung = +$('ton').value; zeigTon(); if (lief) los(); });
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.target.matches('input[type=range],button,a') && e.key !== ' ') return;
    if (e.key === ' ' && !e.target.matches('button,a,input')) { e.preventDefault(); umschalten(); }
    else if (e.key === 'Home') { e.preventDefault(); gehe(0); }
    else if (e.key === 'ArrowLeft') { const b = jetzt(), i = taktNr(b); gehe(takte[Math.max(0, b - takte[i].ab < .6 ? i - 1 : i)].ab); }
    else if (e.key === 'ArrowRight') gehe(takte[Math.min(takte.length - 1, taktNr(jetzt()) + 1)].ab);
  });
  if (matchMedia('(max-width: 899px)').matches) $('mehr').open = false;      // am Handy zuerst die Noten
  zeigTon(); zeichne();
  if (!hatTempo) hinweis.textContent += ' ' + T('No tempo was recognised in the music, so it is only estimated.');
  if ((daten.unklar || []).length) hinweis.textContent += ' ' + T('The jump “{jump}” was not recognised reliably and is not played.', { jump: daten.unklar.join('“, „') });
  if ((daten.fehlt || []).length) hinweis.textContent += ' ' + T('Could not be assigned reliably and skipped: {list}.', { list: daten.fehlt.join('; ') });
  if (unklar) hinweis.textContent += ' ' + (unklar === 1 ? T('In {n} bar the count does not add up; it may sound wrong there.', { n: unklar }) : T('In {n} bars the count does not add up; it may sound wrong there.', { n: unklar }));
  try { await laden(); knopf.disabled = false; knopf.textContent = T('Play'); }
  catch { knopf.classList.add('kaputt'); knopf.textContent = T('Not possible'); $('ort').textContent = hinweis.textContent = T('The sounds cannot be loaded.'); }
  window.__player = { aus, jetzt: () => jetzt(), wann, get noten() { return noten; }, get takte() { return takte; }, gehe, ac, proben, spielt: () => spielt };   // für den Test
})();
