// Nur für die Nextcloud-App (Android): deren eigene Leiste reicht
document.documentElement.classList.toggle('nb-app', /Nextcloud-android/i.test(navigator.userAgent));
