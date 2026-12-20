/* Chasse au trésor : le joueur choisit un point sur la carte ; le serveur juge. */
document.addEventListener('DOMContentLoaded', function () {
  'use strict';
  var boite = document.getElementById('jeu-carte');
  if (!boite) return;
  var donnees = JSON.parse(document.getElementById('jeu-donnees').textContent);
  var form = document.getElementById('jeu-essai');
  var VUE = 'jeu-vue:' + window.location.pathname;
  var TROUVES = 'jeu-trouves:' + window.location.pathname;

  /* Vrai si une étape vient de se terminer (trouvée ou donnée) depuis l'affichage précédent. */
  function vientDeFinir() {
    try {
      var avant = sessionStorage.getItem(TROUVES);
      sessionStorage.setItem(TROUVES, donnees.trouves.length);
      return avant !== null && donnees.trouves.length > Number(avant);
    } catch (e) { return false; }
  }

  window.loCarte.charger(boite.dataset).then(function () {
    var carte = window.loCarte.creer(boite);
    if (window.matchMedia('(pointer: coarse)').matches) document.getElementById('jeu-aide').hidden = false;

    /* La page se recharge à chaque essai : on garde le cadrage choisi par le joueur. */
    try {
      var vue = JSON.parse(sessionStorage.getItem(VUE));
      if (vue) carte.setView([vue[0], vue[1]], vue[2]);
    } catch (e) { /* stockage indisponible : cadrage par défaut */ }
    carte.on('moveend', function () {
      var c = carte.getCenter();
      try { sessionStorage.setItem(VUE, JSON.stringify([c.lat, c.lng, carte.getZoom()])); } catch (e) { /* idem */ }
    });

    var dernier = null;
    donnees.trouves.forEach(function (lieu) {
      var nom = document.createElement('strong');
      nom.textContent = lieu.nom;
      dernier = L.marker([lieu.lat, lieu.lon], { icon: window.loCarte.repere(), title: lieu.nom, alt: lieu.nom })
        .bindPopup(nom).addTo(carte);
    });
    /* Le cadrage gardé peut laisser la réponse hors champ : on la montre, avec son nom. */
    if (vientDeFinir() && dernier) {
      carte.setView(dernier.getLatLng(), 16);
      dernier.openPopup();
    }
    if (!form) return;

    boite.classList.add('lo-jeu__jouable');
    var icone = L.divIcon({ className: 'lo-repere lo-repere--essai', iconSize: [22, 22], iconAnchor: [0, 22] });
    var choix = null;
    function poser(p) {
      if (choix) choix.setLatLng(p);
      else choix = L.marker(p, { icon: icone, keyboard: false, interactive: false }).addTo(carte);
    }
    function choisir(p) {
      p = p.wrap();
      poser(p);
      form.elements.lat.value = p.lat.toFixed(6);
      form.elements.lon.value = p.lng.toFixed(6);
      document.getElementById('jeu-valider').disabled = false;
      document.getElementById('jeu-consigne').textContent = 'Point choisi. Vous pouvez encore le déplacer, ou valider.';
    }
    if (donnees.essai) poser(donnees.essai); // l'essai précédent, pour se repérer
    carte.on('click', function (e) { choisir(e.latlng); });
    document.getElementById('jeu-centre').addEventListener('click', function () { choisir(carte.getCenter()); });
  }, function () {
    boite.textContent = 'La carte ne se charge pas. Vérifiez la connexion, puis rechargez la page.';
  });
});
