/* Page Carte : compte les clics sur ses liens (statistiques de l'admin, sans rien sur le visiteur). */
(function () {
  'use strict';
  var adresse = document.currentScript && document.currentScript.dataset.adresse;
  if (!adresse || !navigator.sendBeacon) return;
  var zone = document.querySelector('main') || document.body;
  zone.addEventListener('click', function (evenement) {
    var lien = evenement.target.closest && evenement.target.closest('a[href]');
    if (!lien || lien.origin !== window.location.origin) return;
    var origine = lien.closest('.leaflet-popup') ? 'carte'
      : lien.closest('.lo-lieux__liste') ? 'liste'
      : lien.closest('[data-annonce-jeu]') ? 'annonce' : 'autre';
    var donnees = new FormData();
    donnees.append('cible', lien.pathname);
    donnees.append('origine', origine);
    navigator.sendBeacon(adresse, donnees);
  });
})();
