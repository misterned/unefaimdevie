/* Carte des lieux : fonds IGN + repères. Leaflet n'est téléchargé que si la carte est visible. */
(function () {
  'use strict';

  var LE_CROISIC = [47.2925, -2.5135];
  var COMMUNE = [[47.2795, -2.549], [47.3085, -2.4985]]; // cadrage de /carte/ : Batz reste hors champ

  function fondIgn(couche, format, zoomNatif) {
    return L.tileLayer(
      'https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal' +
      '&TILEMATRIXSET=PM&LAYER=' + couche + '&FORMAT=' + format +
      '&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}',
      { attribution: '© <a href="https://www.ign.fr/">IGN</a>', maxZoom: 19, maxNativeZoom: zoomNatif }
    );
  }

  /* Crée la carte et ses trois fonds ; sert aussi à l'admin (carte-admin.js). */
  function creerCarte(element) {
    var tactile = window.matchMedia('(pointer: coarse)').matches;
    var carte = L.map(element, {
      center: LE_CROISIC,
      zoom: 14,
      zoomControl: false,      // remis plus bas, avec des libellés en français
      dragging: !tactile,      // un doigt fait défiler la page, deux doigts déplacent la carte
      scrollWheelZoom: false   // la molette fait défiler la page
    });
    carte.attributionControl.setPrefix(false);
    L.control.zoom({ zoomInTitle: 'Zoomer', zoomOutTitle: 'Dézoomer' }).addTo(carte);
    carte.on('popupopen', function (e) {
      var fermer = e.popup.getElement().querySelector('.leaflet-popup-close-button');
      if (fermer) fermer.setAttribute('aria-label', 'Fermer');
    });
    var plan = fondIgn('GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2', 'image/png', 19).addTo(carte);
    L.control.layers({
      'Plan': plan,
      'Vue du ciel': fondIgn('ORTHOIMAGERY.ORTHOPHOTOS', 'image/jpeg', 19),
      'Vue du ciel, 1950-1965': fondIgn('ORTHOIMAGERY.ORTHOPHOTOS.1950-1965', 'image/png', 18)
    }, null, { collapsed: element.clientWidth < 600 }).addTo(carte);
    element.querySelector('.leaflet-control-layers-toggle').title = 'Changer de fond de carte';
    return carte;
  }

  function repere() {
    return L.divIcon({ className: 'lo-repere', iconSize: [22, 22], iconAnchor: [0, 22], popupAnchor: [11, -22] });
  }

  /* Contenu en textContent : rien de ce qui est saisi dans l'admin n'est interprété en HTML. */
  function bulle(lieu) {
    var boite = document.createElement('div');
    function ajouter(balise, texte) {
      if (!texte) return null;
      var e = document.createElement(balise);
      e.textContent = texte;
      boite.appendChild(e);
      return e;
    }
    ajouter('strong', lieu.nom + (lieu.epoque ? ' (' + lieu.epoque + ')' : ''));
    ajouter('p', lieu.description);
    ajouter('p', lieu.note);
    lieu.articles.forEach(function (article) {
      if (article.url === window.location.pathname) return;
      var lien = document.createElement('a');
      lien.href = article.url;
      lien.textContent = article.titre;
      ajouter('p', ' ').appendChild(lien);
    });
    return boite;
  }

  /* Repères proches regroupés sous un rond portant leur nombre ; un clic zoome sur le groupe. */
  function groupe() {
    return L.markerClusterGroup({
      maxClusterRadius: 34,
      showCoverageOnHover: false,
      iconCreateFunction: function (g) {
        var n = g.getChildCount();
        return L.divIcon({
          className: 'lo-groupe',
          iconSize: [36, 36],
          html: '<span aria-hidden="true">' + n + '</span><span class="lo-visually-hidden">' + n + ' lieux, zoomer</span>'
        });
      }
    });
  }

  function afficher(element) {
    var lieux = JSON.parse(document.getElementById(element.dataset.carte).textContent);
    var carte = creerCarte(element);
    var reperes = groupe().addTo(carte);
    var points = lieux.map(function (lieu) {
      L.marker([lieu.lat, lieu.lon], { icon: repere(), title: lieu.nom, alt: lieu.nom })
        .bindPopup(bulle(lieu), { maxWidth: 260 }).addTo(reperes);
      return [lieu.lat, lieu.lon];
    });
    if ('commune' in element.dataset) carte.fitBounds(COMMUNE);
    else carte.fitBounds(points, { padding: [40, 40], maxZoom: 16 });
  }

  function feuille(url) {
    return new Promise(function (ok, ko) {
      var css = document.createElement('link');
      css.rel = 'stylesheet'; css.href = url; css.onload = ok; css.onerror = ko;
      document.head.appendChild(css);
    });
  }
  function script(url) {
    return new Promise(function (ok, ko) {
      var js = document.createElement('script');
      js.src = url; js.onload = ok; js.onerror = ko;
      document.head.appendChild(js);
    });
  }
  function chargerLeaflet(d) {
    return Promise.all([feuille(d.leafletCss), feuille(d.groupeCss), script(d.leafletJs)])
      .then(function () { return script(d.groupeJs); }); // greffon : après Leaflet
  }

  window.loCarte = { creer: creerCarte, repere: repere, charger: chargerLeaflet };

  document.querySelectorAll('[data-carte]').forEach(function (element) {
    element.hidden = false;
    if (window.matchMedia('(pointer: coarse)').matches) element.nextElementSibling.hidden = false;
    function lancer() {
      chargerLeaflet(element.dataset).then(function () { afficher(element); }, function () {
        element.hidden = true; // réseau coupé : la liste des lieux, elle, reste lisible
      });
    }
    if (!('IntersectionObserver' in window)) return lancer();
    var guet = new IntersectionObserver(function (entrees) {
      if (entrees.some(function (e) { return e.isIntersecting; })) { guet.disconnect(); lancer(); }
    }, { rootMargin: '200px' });
    guet.observe(element);
  });
})();
