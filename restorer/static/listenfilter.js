// Liste beim Tippen eingrenzen: alle Wörter müssen vorkommen, Akzente, Groß- und Kleinschreibung sind egal
(() => {
  'use strict';
  const feld = document.getElementById('filter-q'), liste = document.getElementById('filter-liste'), leer = document.getElementById('filter-leer');
  if (!feld || !liste) return;
  const glatt = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/['’`´]/g, '').toLowerCase();
  const karten = [...liste.children].map(e => [e, glatt(e.textContent)]);
  const filtern = () => {
    const worte = glatt(feld.value).split(/\s+/).filter(Boolean);
    let n = 0;
    for (const [e, text] of karten) { const da = worte.every(w => text.includes(w)); e.hidden = !da; n += da; }
    leer.hidden = n > 0;
  };
  feld.addEventListener('input', filtern);
  addEventListener('pageshow', filtern);       // nach "Zurück" steht der Suchtext noch im Feld
  filtern();
})();
