/* Page Carte : marque les clics sur ses liens (statistiques de l'admin, sans rien sur le visiteur).
   Le clic pose un cookie de une minute ; le serveur le compte quand la page visée s'affiche.
   Un cookie survit au changement de page, là où certains téléphones abandonnent les envois. */
(function () {
  'use strict';
  var zone = document.querySelector('main') || document.body;
  function marquer(evenement) {
    var lien = evenement.target.closest && evenement.target.closest('a[href]');
    if (!lien || lien.origin !== window.location.origin) return;
    var origine = lien.closest('.leaflet-popup') ? 'carte'
      : lien.closest('.lo-lieux__liste') ? 'liste'
      : lien.closest('[data-annonce-jeu]') ? 'annonce' : 'autre';
    document.cookie = 'carte_clic=' + origine + '; path=/; max-age=60; samesite=lax'
      + (window.location.protocol === 'https:' ? '; secure' : '');
  }
  zone.addEventListener('click', marquer, true);
  zone.addEventListener('auxclick', marquer, true);
})();
