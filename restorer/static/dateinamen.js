// Erledigte Einträge verschwinden sofort, die nächsten rücken nach oben. Ohne dieses Skript lädt die Seite neu.
(() => {
  'use strict';
  const liste = document.querySelector('ul.namen'), ruhig = matchMedia('(prefers-reduced-motion: reduce)');
  if (!liste) return;

  // Der eigene Name lässt sich erst übernehmen, wenn er vom jetzigen abweicht (auch per Eingabetaste)
  const pruefen = feld => {
    const n = feld.value.trim();
    feld.form.querySelectorAll('[data-eigen]').forEach(k => { k.disabled = !n || n === feld.dataset.jetzt; });
  };
  const alle = () => liste.querySelectorAll('[data-jetzt]').forEach(pruefen);
  liste.addEventListener('input', e => { if (e.target.dataset.jetzt !== undefined) pruefen(e.target); });
  addEventListener('pageshow', alle);          // nach "Zurück" steht der eigene Text noch im Feld
  alle();

  const melden = (text, art) => {
    const t = document.createElement('div'), s = document.createElement('span'), x = document.createElement('button');
    t.className = 'toast toast-' + art;
    t.setAttribute('role', art === 'danger' ? 'alert' : 'status');
    s.textContent = text;
    x.type = 'button'; x.className = 'ib'; x.setAttribute('aria-label', T('Dismiss message'));
    x.innerHTML = '<svg class="ico" aria-hidden="true"><use href="#i-x"/></svg>';
    x.addEventListener('click', () => t.remove());
    t.append(s, x);
    document.querySelectorAll('#toasts .toast').forEach(a => a.remove());      // nur die neueste Meldung, sonst stapeln sie sich
    document.getElementById('toasts').append(t);
    if (art !== 'danger') setTimeout(() => t.remove(), 15000);
  };

  const weg = async li => {
    const naechster = li.nextElementSibling || li.previousElementSibling, fokus = li.contains(document.activeElement);
    li.inert = true;
    if (!ruhig.matches && li.animate) {
      const h = li.offsetHeight, luft = parseFloat(getComputedStyle(liste).rowGap) || 0;
      li.style.overflow = 'hidden';
      await li.animate([
        { height: h + 'px', opacity: 1 },
        { height: h + 'px', opacity: 0, offset: .35 },
        { height: 0, opacity: 0, paddingTop: 0, paddingBottom: 0, borderWidth: 0, marginBottom: -luft + 'px' },
      ], { duration: 380, easing: 'ease-in-out', fill: 'forwards' }).finished.catch(() => {});
    }
    li.remove();
    if (fokus && naechster) naechster.querySelector('a')?.focus({ preventScroll: true });
    if (!liste.children.length) location.reload();                             // weitere Einträge oder "Nichts hier"
  };

  liste.addEventListener('submit', async e => {
    const form = e.target, li = form.closest('li');
    e.preventDefault();
    if (li.dataset.laeuft) return;
    li.dataset.laeuft = '1';
    li.setAttribute('aria-busy', 'true');
    let d;
    try {
      const a = await fetch(form.action, { method: 'POST', body: new FormData(form, e.submitter), headers: { Accept: 'application/json' } });
      d = await a.json();
    } catch { d = { ok: false, text: T('No connection to the program. Please try again.') }; }
    li.removeAttribute('aria-busy');
    if (!d.ok) { delete li.dataset.laeuft; melden(d.text, 'danger'); return; }
    for (const [k, n] of Object.entries(d.zahlen)) { const z = document.querySelector(`.reiter [data-tab="${k}"] .zahl`); if (z) z.textContent = n; }
    if (d.text) melden(d.text, 'success');
    weg(li);
  });
})();
