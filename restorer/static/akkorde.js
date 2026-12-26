// Vorgeschlagene Akkordsymbole über den Notenzeilen, nur auf Wunsch und nur, wo keine gedruckt sind
(() => {
  'use strict';
  const haken = document.getElementById('akkorde'), hinweis = document.getElementById('akkordhinweis'), blaetter = document.getElementById('blaetter');
  let da = null;
  const sage = t => { hinweis.textContent = t; hinweis.hidden = !t; };
  // in der Nextcloud-App baut player.js die Blaetter erst nach dem Laden der Spieldaten
  const malen = () => !blaetter.children.length ? setTimeout(() => haken.checked && malen(), 200) : da.akkorde.forEach(a => {
    const s = document.createElement('span');
    s.className = 'akkord' + (a.sicher < .6 ? ' unsicher' : '');
    s.textContent = a.text; s.title = a.sicher < .6 ? T('Suggestion, uncertain') : T('Suggestion');
    s.style.left = a.x * 100 + '%'; s.style.top = a.y * 100 + '%';
    blaetter.children[a.seite].append(s);
  });
  haken.addEventListener('change', async () => {
    document.querySelectorAll('.akkord').forEach(x => x.remove());
    if (!haken.checked) return sage('');
    if (!da) {
      haken.disabled = true; sage(T('Checking whether chords are already printed …'));
      try { const r = await fetch(haken.dataset.quelle); if (!r.ok) throw new Error(r.status); da = await r.json(); }
      catch { haken.checked = false; return sage(T('The chords cannot be calculated right now.')); }
      finally { haken.disabled = false; }
      const pdf = document.getElementById('akkordpdf');
      if (pdf) pdf.hidden = da.gedruckt === 'ja' || !da.akkorde.length;
      if (!haken.checked) return sage('');
    }
    if (da.gedruckt === 'ja') return sage(T('This piece already has printed chords.'));
    if (!da.akkorde.length) return sage(T('There is no suggestion for this piece.'));
    malen();
    sage((da.gedruckt === 'unsicher' ? T('Chords may already be printed.') + ' ' : '') + T('Suggestions from the recognised music, please check them. Brown ones are uncertain. They apply to the printed key.'));
  });
})();
