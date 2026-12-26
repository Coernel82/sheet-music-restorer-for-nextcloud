'use strict';
(function () {
  const feld = document.getElementById('melodie');
  const liste = () => feld.value.trim().split(/\s+/).filter(Boolean);
  // Tonnamen: Server und Adresse bleiben deutsch (b = B♭, h = B). Nur hier wird fuers Englische umgerechnet.
  const en = window.SPRACHE === 'en';
  const ZEICHEN = { is: '♯', '#': '♯', '♯': '♯', es: '♭', s: '♭', b: '♭', '♭': '♭', isis: '♯♯', eses: '♭♭' };
  const anzeige = t => !en ? t : t.replace(/(^|[\s,;|\-–])([a-h])(isis|eses|is|es|s|#|b|♯|♭)?(?=['’\d]*(?:$|[\s,;|\-–]))/gi, (m, vor, n, v) => {
    const gross = n !== n.toLowerCase(), k = n.toLowerCase();
    const name = k === 'h' ? 'b' : k === 'b' ? 'b♭' : k;
    return vor + (gross ? name[0].toUpperCase() : name[0]) + name.slice(1) + (v ? ZEICHEN[v.toLowerCase()] : '');
  });
  const intern = t => !en ? t : t.toLowerCase().replace(/♯|sharp/g, '#').replace(/♭|flat/g, 'b')
    .replace(/(^|[\s,;|\-–])b(b?)/g, (m, vor, tief) => vor + (tief ? 'b' : 'h'));
  if (en) {
    const roh = feld.defaultValue;
    feld.value = anzeige(roh);
    feld.form.addEventListener('formdata', e => e.formData.set('melodie', intern(feld.value)));
    document.querySelectorAll('.klavier [data-ton]').forEach(t => {
      const name = anzeige(t.dataset.ton);
      t.textContent = name[0].toUpperCase() + name.slice(1);
    });
    document.querySelectorAll('.treffer .melodie').forEach(e => { e.textContent = anzeige(e.textContent); });
    if (roh) document.querySelectorAll('.chip').forEach(c => {
      const alt = T('Melody: {notes}', { notes: roh });
      if (c.firstChild.textContent.trim() !== alt.trim()) return;
      const neu = T('Melody: {notes}', { notes: anzeige(roh) });
      c.firstChild.textContent = neu + ' ';
      c.querySelector('a').setAttribute('aria-label', T('Remove filter: {filter}', { filter: neu }));
    });
  }
  document.querySelectorAll('.klavier [data-ton]').forEach(t =>
    t.addEventListener('click', () => { feld.value = liste().concat(anzeige(t.dataset.ton)).join(' '); }));
  document.getElementById('ton-loeschen').addEventListener('click', () => { feld.value = liste().slice(0, -1).join(' '); });
  document.getElementById('toene-leeren').addEventListener('click', () => { feld.value = ''; });
})();
(function () {
  const offen = () => document.querySelector('dialog[open]');
  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.repeat || offen() || e.target.matches('input, textarea, select')) return;
    if (e.key === '/') { document.getElementById('q').focus(); e.preventDefault(); }
    else if (e.key === 'f' || e.key === 'F') window.panelZeigen(!window.panelOffen());
  });
})();
