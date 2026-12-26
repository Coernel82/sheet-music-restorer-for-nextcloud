'use strict';
// Design: folgt dem System, außer man wählt Hell oder Dunkel. Läuft im <head>, damit beim ersten Zeichnen schon alles stimmt.
(function () {
  var KEY = 'restorer_theme', root = document.documentElement;
  var query = window.matchMedia('(prefers-color-scheme: light)');
  var wahl = 'auto';
  try { var v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark') wahl = v; } catch (e) { /* privater Modus */ }
  function anwenden() {
    root.setAttribute('data-theme', wahl === 'auto' ? (query.matches ? 'light' : 'dark') : wahl);
    root.setAttribute('data-pref', wahl);
  }
  window.setTheme = function (neu) {
    wahl = neu === 'light' || neu === 'dark' ? neu : 'auto';
    try { if (wahl === 'auto') localStorage.removeItem(KEY); else localStorage.setItem(KEY, wahl); } catch (e) { /* gilt nur für diese Seite */ }
    anwenden();
  };
  query.addEventListener('change', anwenden);
  anwenden();
})();
