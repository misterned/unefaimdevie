/* Admin des lieux : un clic sur la carte, ou le repère déplacé, remplit latitude et longitude. */
document.addEventListener('DOMContentLoaded', function () {
  'use strict';
  var lat = document.getElementById('id_latitude');
  var lon = document.getElementById('id_longitude');
  if (!lat || !lon) return; // page de liste

  var boite = document.createElement('div');
  boite.className = 'lo-carte';
  boite.style.margin = '12px 0';
  lon.closest('.form-row').after(boite);

  var carte = window.loCarte.creer(boite);
  var repere = null;

  function placer(position) {
    if (repere) { repere.setLatLng(position); return; }
    repere = L.marker(position, { icon: window.loCarte.repere(), draggable: true }).addTo(carte);
    repere.on('dragend', function () { remplir(repere.getLatLng()); });
  }
  function remplir(position) {
    lat.value = position.lat.toFixed(6);
    lon.value = position.lng.toFixed(6);
  }
  function depuisLesChamps() {
    var p = [parseFloat(lat.value), parseFloat(lon.value)];
    if (isNaN(p[0]) || isNaN(p[1])) return;
    placer(p);
    carte.setView(p, 17);
  }

  carte.on('click', function (e) { var p = e.latlng.wrap(); placer(p); remplir(p); });
  lat.addEventListener('change', depuisLesChamps);
  lon.addEventListener('change', depuisLesChamps);
  depuisLesChamps();
});
