// In der Android-App: „In Dateien“ ersetzt den Rahmeninhalt, damit „‹ Suche“ weiterhin in einem Schritt zurückführt
document.querySelectorAll('a[data-ersetzen]').forEach(a => a.addEventListener('click', ev => { ev.preventDefault(); location.replace(a.href); }));
