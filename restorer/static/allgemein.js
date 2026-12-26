'use strict';
// Klickbare Tabellenzeilen (data-href), ohne Pfade in JavaScript-Code einzubetten.
document.addEventListener('click', function (e) {
  if (e.target.closest('a, button, input, select, label, form')) return;
  const zeile = e.target.closest('[data-href]');
  if (zeile) window.location.href = zeile.dataset.href;
});
// Rueckfragen vor dem Absenden (data-frage).
document.addEventListener('submit', function (e) {
  const frage = e.target.dataset.frage;
  if (frage && !window.confirm(frage)) e.preventDefault();
});

// Kopfzeile, Menü, Tastenkürzel, Meldungen, Seitenpanel.
(function () {
  const $ = id => document.getElementById(id);

  // Fortschritt der Einzelstücke
  window.kopfFortschritt = function (w) {
    const box = $('fortschritt');
    if (!box || !w) return;
    const p = w.gesamt ? Math.floor(100 * w.erledigt / w.gesamt) : 0;
    const zahl = n => Number(n || 0).toLocaleString(SPRACHE);
    $('k-fuellung').style.width = p + '%';
    $('k-erledigt').textContent = zahl(w.erledigt);
    $('k-gesamt').textContent = zahl(w.gesamt);
    const b = $('k-balken');
    b.setAttribute('aria-valuenow', p);
    b.setAttribute('aria-valuetext', T('{done} of {total} single pieces read', { done: zahl(w.erledigt), total: zahl(w.gesamt) }));
    box.title = b.getAttribute('aria-valuetext');
    box.hidden = false;
  };
  if (!document.body.hasAttribute('data-status-live')) {     // die Statusseite hält ihn selbst aktuell
    fetch('/api/status', { cache: 'no-store' })
      .then(r => r.ok ? r.json() : null)
      .then(d => d && window.kopfFortschritt(d.einzel))
      .catch(() => { /* ohne Balken weiter */ });
  }

  // Menü
  const knopf = $('menueknopf'), menue = $('menue');
  function menueZeigen(auf) {
    menue.hidden = !auf;
    knopf.setAttribute('aria-expanded', String(auf));
  }
  knopf.addEventListener('click', () => menueZeigen(menue.hidden));
  document.addEventListener('click', e => { if (!menue.hidden && !e.target.closest('.menuhuelle')) menueZeigen(false); });
  menue.parentElement.addEventListener('focusout', e => {
    if (e.relatedTarget && !menue.parentElement.contains(e.relatedTarget)) menueZeigen(false);
  });

  // Design
  const designKnoepfe = document.querySelectorAll('[data-design]');
  const designZeigen = () => designKnoepfe.forEach(k =>
    k.setAttribute('aria-pressed', String(k.dataset.design === document.documentElement.dataset.pref)));
  designKnoepfe.forEach(k => k.addEventListener('click', () => { window.setTheme(k.dataset.design); designZeigen(); }));
  designZeigen();

  // Tastenkürzel
  const hilfe = $('hilfe');
  const hilfeZeigen = () => { menueZeigen(false); if (hilfe.open) hilfe.close(); else hilfe.showModal(); };
  $('hilfeknopf').addEventListener('click', hilfeZeigen);
  hilfe.addEventListener('click', e => { if (e.target === hilfe) hilfe.close(); });

  // Seitenpanel (rechts, auf schmalen Bildschirmen unten)
  const panel = document.querySelector('.panel');
  const panelKnoepfe = document.querySelectorAll('[data-panel-auf]');
  let vorher = null;
  window.panelZeigen = function (auf) {
    if (!panel || panel.classList.contains('show') === auf) return;
    panel.classList.toggle('show', auf);
    document.body.classList.toggle('panel-offen', auf);
    panelKnoepfe.forEach(k => k.setAttribute('aria-expanded', String(auf)));
    if (auf) { vorher = document.activeElement; panel.focus({ preventScroll: true }); }
    else if (vorher) vorher.focus({ preventScroll: true });
  };
  window.panelOffen = () => !!panel && panel.classList.contains('show');
  panelKnoepfe.forEach(k => k.addEventListener('click', () => window.panelZeigen(!window.panelOffen())));
  document.querySelectorAll('[data-panel-zu], #schleier').forEach(k => k.addEventListener('click', () => window.panelZeigen(false)));

  // Meldungen: Erfolg verschwindet von selbst (mindestens 15 s sichtbar), Warnungen bleiben.
  document.querySelectorAll('.toast').forEach(t => {
    t.querySelector('[data-toast-zu]').addEventListener('click', () => t.remove());
    if (!t.classList.contains('toast-success')) return;
    const weg = () => { if (t.matches(':hover, :focus-within')) setTimeout(weg, 3000); else t.remove(); };
    setTimeout(weg, 15000);
  });

  document.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.key === 'Escape') {
      if (hilfe.open || document.querySelector('dialog[open]')) return;
      if (!menue.hidden) { menueZeigen(false); knopf.focus(); e.preventDefault(); }
      else if (window.panelOffen()) { window.panelZeigen(false); e.preventDefault(); }
      return;
    }
    if (e.target.matches('input:not([type=checkbox]):not([type=radio]), textarea, select')) return;
    if (e.key === '?' && (hilfe.open || !document.querySelector('dialog[open]'))) { hilfeZeigen(); e.preventDefault(); }
  });
})();
