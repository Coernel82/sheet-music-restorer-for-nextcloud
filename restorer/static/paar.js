'use strict';
(function () {
  const $ = id => document.getElementById(id);
  const w = $('werkzeug').dataset;
  const seiten = JSON.parse(w.seiten);
  let i = 0;   // seiten: Paare [Seite in A, Seite in B], null = fehlt
  let zeigtUnterschiede = false;
  let gesendet = false;
  const geladen = Date.now();

  const nummer = k => seiten[i][k === 'b' ? 1 : 0];
  const beide = () => { const [a, b] = seiten[i]; return a === b || b === null ? String(a) : a === null ? String(b) : a + ' / ' + b; };
  const adresse = (k, nr) => k === 'u' ? '/unterschied/' + w.paar + '/' + nr : '/vorschau/' + w[k] + '/' + nr + '?b=1400';

  function bildSetzen(bild, fehlt, url, da) {
    const huelle = bild.closest('button') || bild;
    fehlt.hidden = da;
    huelle.hidden = !da;
    if (!da) return;
    bild.onerror = () => { huelle.hidden = true; fehlt.hidden = false; };
    if (bild.getAttribute('src') !== url) bild.src = url;
    else if (bild.complete && !bild.naturalWidth) bild.onerror();
  }

  function zeigen() {
    const nr = beide();
    const mehrere = seiten.length > 1;
    const text = $('seitenzahl');
    text.replaceChildren(Object.assign(document.createElement('span'), { className: 'lang', textContent: T('Page {n}', { n: nr }) + (mehrere ? ' ' : '') }),
      mehrere ? '(' + (i + 1) + '/' + seiten.length + ')' : Object.assign(document.createElement('span'), { className: 'kurz', textContent: T('p. {n}', { n: nr }) }));
    $('zurueck').disabled = i === 0;
    $('vor').disabled = i === seiten.length - 1;
    $('vergleich').hidden = zeigtUnterschiede;
    $('ueberlagerung').hidden = !zeigtUnterschiede;
    for (const k of ['a', 'b']) $('original-' + k).href = '/datei/' + w[k] + '?seite=' + (nummer(k) || 1);
    if (zeigtUnterschiede) {
      bildSetzen($('bild-unterschied'), $('fehlt-unterschied'), adresse('u', nummer('a')), seiten[i].every(Boolean));
    } else {
      for (const k of ['a', 'b']) bildSetzen($('bild-' + k), $('fehlt-' + k), adresse(k, nummer(k)), Boolean(nummer(k)));
    }
    if ($('zoom').open) zoomBild();
  }

  function blaettern(d) {
    const neu = Math.min(seiten.length - 1, Math.max(0, i + d));
    if (neu !== i) { i = neu; zeigen(); }
  }
  function umschalten() {
    zeigtUnterschiede = !zeigtUnterschiede;
    $('unterschiede').setAttribute('aria-pressed', String(zeigtUnterschiede));
    zeigen();
  }

  $('zurueck').addEventListener('click', () => blaettern(-1));
  $('vor').addEventListener('click', () => blaettern(1));
  $('unterschiede').addEventListener('click', umschalten);

  // ---- Vergrößern: Rad/Klick zoomt, Ziehen verschiebt; Ausschnitt bleibt beim Wechsel A/B stehen
  const zoom = $('zoom'), flaeche = $('zflaeche'), zbild = $('zbild');
  const ORDNUNG = ['a', 'b', 'u'];
  let fassung = 'a', s = 1, x = 0, y = 0;

  function lage() {
    const mx = Math.max(0, (zbild.offsetWidth * s - flaeche.clientWidth) / 2);
    const my = Math.max(0, (zbild.offsetHeight * s - flaeche.clientHeight) / 2);
    x = Math.min(mx, Math.max(-mx, x));
    y = Math.min(my, Math.max(-my, y));
    zbild.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + s + ')';
    flaeche.classList.toggle('gross', s > 1);
  }
  function zoomen(neu, px, py) {                 // px/py: Punkt relativ zur Mitte, der stehen bleibt
    neu = Math.min(6, Math.max(1, neu));
    const f = neu / s;
    x = (px || 0) - ((px || 0) - x) * f;
    y = (py || 0) - ((py || 0) - y) * f;
    s = neu;
    lage();
  }
  function zoomBild() {
    const nr = fassung === 'u' ? nummer('a') : nummer(fassung);
    const da = fassung === 'u' ? seiten[i].every(Boolean) : Boolean(nr);
    zbild.hidden = !da;
    if (da && zbild.getAttribute('src') !== adresse(fassung, nr)) zbild.src = adresse(fassung, nr);
    const name = fassung === 'u' ? T('Red only in A, blue only in B') : T('Version {v}', { v: fassung.toUpperCase() });
    zbild.alt = name;
    $('zoomtitel').textContent = name + ' · ' + T('Page {n}', { n: nr || beide() }) + (da ? '' : ' ' + T('(not available)'));
    zoom.querySelectorAll('[data-fassung]').forEach(k => k.setAttribute('aria-pressed', String(k.dataset.fassung === fassung)));
  }
  function fassungWaehlen(k) { fassung = k; zoomBild(); }

  document.querySelectorAll('[data-zoom]').forEach(k => k.addEventListener('click', () => {
    s = 1; x = 0; y = 0; fassung = k.dataset.zoom;
    zoom.showModal();
    zoomBild();
    lage();
  }));
  zoom.querySelectorAll('[data-fassung]').forEach(k => k.addEventListener('click', () => fassungWaehlen(k.dataset.fassung)));
  zbild.addEventListener('load', lage);
  window.addEventListener('resize', () => { if (zoom.open) lage(); });
  $('groesser').addEventListener('click', () => zoomen(s * 1.5));
  $('kleiner').addEventListener('click', () => zoomen(s / 1.5));
  const punkt = e => {
    const r = flaeche.getBoundingClientRect();
    return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2];
  };
  flaeche.addEventListener('wheel', e => { e.preventDefault(); zoomen(s * (e.deltaY < 0 ? 1.25 : 0.8), ...punkt(e)); }, { passive: false });
  let zug = null;
  flaeche.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    zug = { px: e.clientX, py: e.clientY, x, y, weit: false };
    flaeche.setPointerCapture(e.pointerId);
  });
  flaeche.addEventListener('pointermove', e => {
    if (!zug) return;
    const dx = e.clientX - zug.px, dy = e.clientY - zug.py;
    if (Math.abs(dx) + Math.abs(dy) > 5) zug.weit = true;
    if (zug.weit) { x = zug.x + dx; y = zug.y + dy; lage(); }
  });
  flaeche.addEventListener('pointerup', e => {
    if (zug && !zug.weit) { if (s > 1) zoomen(1); else zoomen(2.5, ...punkt(e)); }
    zug = null;
  });
  flaeche.addEventListener('pointercancel', () => { zug = null; });

  // ---- Abweichungen beim Lesen: erst beim Aufklappen rechnen; Texte nur als textContent
  const lese = $('lesevergleich'), inhalt = $('lesevergleich-inhalt');
  let geholt = false;
  const el = (art, text) => Object.assign(document.createElement(art), { textContent: text });
  lese.addEventListener('toggle', async () => {
    if (!lese.open || geholt) return;
    geholt = true;
    inhalt.replaceChildren(el('p', T('Calculating …')));
    try {
      const antwort = await fetch(lese.dataset.url);
      if (!antwort.ok) throw new Error(antwort.status);
      const d = await antwort.json();
      const liste = el('ol', '');
      for (const s of d.stellen) {
        const punkt = el('li', '');
        punkt.append(el('strong', s.was), el('p', 'A: ' + s.ort_a), el('p', 'B: ' + s.ort_b), el('p', s.falsch));
        liste.append(punkt);
      }
      inhalt.replaceChildren(...d.saetze.map(t => el('p', t)), ...(d.stellen.length ? [liste] : []));
    } catch (e) {
      geholt = false;                      // erneutes Aufklappen versucht es wieder
      inhalt.replaceChildren(el('p', T('The comparison could not be loaded. Close and reopen this section to try again.')));
    }
  });

  // ---- Entscheiden
  const formular = $('entscheiden');
  if (formular) formular.addEventListener('submit', e => {
    if (gesendet) e.preventDefault();      // Doppelklick
    gesendet = true;
  });
  window.addEventListener('pageshow', () => { gesendet = false; });

  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.defaultPrevented) return;
    if (e.target.matches('input, textarea, select')) return;
    const taste = e.key.toLowerCase();
    if (zoom.open) {                       // hier wird nie entschieden
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        const d = e.key === 'ArrowLeft' ? 2 : 1;
        fassungWaehlen(ORDNUNG[(ORDNUNG.indexOf(fassung) + d) % 3]);
        e.preventDefault();
      } else if (e.key === '+') zoomen(s * 1.5);
      else if (e.key === '-') zoomen(s / 1.5);
      else if (e.key === '0') zoomen(1);
      return;
    }
    if (document.querySelector('dialog[open]')) return;
    if (e.key === 'ArrowLeft') { blaettern(-1); e.preventDefault(); }
    else if (e.key === 'ArrowRight') { blaettern(1); e.preventDefault(); }
    else if (e.repeat) return;             // gehaltene Taste
    else if (e.key === 'Escape') window.location.href = w.liste;
    else if (taste === 'u') umschalten();
    else if (taste === 'i') window.panelZeigen(!window.panelOffen());
    else if (taste === 'n' && $('weiter')) $('weiter').click();
    else if (formular && /^[1-4]$/.test(e.key)) {
      // Nachklapper vom vorigen Paar soll nichts entscheiden.
      if (gesendet || Date.now() - geladen < 700) return;
      formular.requestSubmit(formular.querySelector('[data-taste="' + e.key + '"]'));
    }
  });
  zeigen();
})();
