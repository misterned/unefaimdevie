# Une faim de vie au Croisic — Carte du projet

Ce document récapitule **tous les services utilisés**, comment ils sont reliés et où se connecter.
Il ne contient **aucun secret** : seulement des noms de variables et de comptes.

Dernière mise à jour : 01/12/2026.

## 1. Vue d'ensemble

```
                         ┌──────────────────────────┐
  Visiteur ──► DNS OVH ──►  Azure App Service       │──► Base SQLite (/home/site/wwwroot/db.sqlite3)
  (navigateur)  (ns14.ovh.net)│  "unefaimdevie"     │──► Azure Blob Storage (images, vidéos, notebooks)
                         │  Django + gunicorn       │──► Brevo SMTP (newsletter hebdomadaire)
                         └──────────▲───────────────┘
                                    │ déploiement à chaque push sur main
  Stéphane ──► git push ──► GitHub (misterned/unefaimdevie) ──► GitHub Actions
                                                            (CI + déploiement Azure)

  Navigateur ──► Azure Application Insights (temps de chargement, live metrics)
  Navigateur ──► Google Fonts, CDN Bootstrap, CDN Quill.js
  Navigateur ──► IGN data.geopf.fr (fonds de la carte des lieux)
```

## 2. Les services, un par un

| Service | À quoi il sert | Où se connecter | Dans le code |
|---|---|---|---|
| **GitHub** — dépôt `misterned/unefaimdevie` | Code source, historique, GitHub Actions (CI + déploiement) | github.com | `.github/workflows/` |
| **Azure App Service** — app `unefaimdevie` (région France Central, Linux, Python) | Héberge le site Django | portal.azure.com → App Services | `deploy/azure/startup.sh`, `Procfile` |
| **Azure Blob Storage** — compte `unefaimdeviemedia`, conteneur `media` | Stocke les fichiers envoyés (images d'articles, publicités, vidéos, notebooks) | portal.azure.com → Comptes de stockage | `croisicwebzine/settings.py` (django-storages) |
| **Google Search Console** | Référencement : requêtes Google, pages indexées, plan du site (`/sitemap.xml`). Balises de partage et données structurées : `core/seo.py` ; flux RSS : `core/feeds.py` | search.google.com/search-console (propriété Domaine, validée par un CNAME chez OVH — à ne pas supprimer) | `core/seo.py`, `core/sitemaps.py` |
| **Azure Application Insights** | Mesures : pages vues et temps de chargement côté navigateur, live metrics. Son historique (90 jours) a servi à initialiser le compteur de lectures du site (« Les préférés des affamés », `core/lectures.py`), qui compte ensuite seul | portal.azure.com → Application Insights | `core/templates/base.html` (script JS) |
| **Base de données SQLite** (pas de `DATABASE_URL` en prod) | Articles, commentaires, publicités, abonnés. Fichier `/home/site/wwwroot/db.sqlite3` | Azure → App Service → Outils avancés (Kudu) | `croisicwebzine/settings.py` |
| **Sauvegardes de la base** — conteneur Blob privé `backups/db/` | Copie compressée quotidienne de la base, 30 dernières conservées | portal.azure.com → compte de stockage → conteneur `backups` | `core/management/commands/backup_db.py`, `deploy/azure/startup.sh` |
| **OVH** | Nom de domaine `unefaimdevie.fr` et ses DNS (`ns14.ovh.net` / `dns14.ovh.net`). Un ancien hébergement mutualisé existe peut-être encore | ovh.com → Espace client → Domaines | `deploy/ovh/`, `.github/workflows/deploy-ovh.yml` |
| **Brevo** (ex-Sendinblue) | Envoi de la newsletter hebdomadaire aux abonnés (`smtp-relay.brevo.com`, port 587) | app.brevo.com → SMTP & API | `core/newsletter.py`, `croisicwebzine/settings.py` |
| **API Claude** (Anthropic) — espace de travail `unefaimdevie` | Rédige le résumé de chaque article pour la newsletter (modèle Claude Opus 5.5, ~1 à 2 centimes par article). Facturé à part de l'abonnement claude.ai, sur crédit prépayé | platform.claude.com → Workspaces / API keys / Billing | `core/summarize.py` |
| Yahoo Mail (ancien) | Ancien serveur SMTP, remplacé par Brevo en mai 2026 | — | historique git uniquement |
| Google Fonts | Polices DM Serif Display et Lora | — | `core/templates/base.html` |
| Bootstrap 5 (CDN) | Mise en page | — | `core/templates/base.html` |
| IGN Géoplateforme (`data.geopf.fr`) | Fonds de la carte des lieux : plan, photos aériennes actuelles et de 1950-1965. Sans clé ni compte. Le navigateur du visiteur y télécharge les images, donc l'IGN reçoit son adresse IP | geoservices.ign.fr | `core/static/core/js/carte.js` |
| Leaflet 1.9.4 et Leaflet.markercluster 1.5.3 (copies dans le dépôt) | Affichage de la carte, regroupement des repères proches | — | `core/static/core/vendor/` |
| Quill.js 1.3.7 (CDN) | Éditeur de texte enrichi des articles et publicités | — | `core/forms.py`, `core/static/core/js/quill-init.js` |

### État DNS (mis à jour le 02/12/2026)

| Nom | Pointe vers | Résultat |
|---|---|---|
| `unefaimdevie.fr` | `20.111.1.6` (Azure) | OK, site servi par gunicorn en HTTPS |
| `www.unefaimdevie.fr` | CNAME → `unefaimdevie-g4cwb3d8hsc9htb9.francecentral-01.azurewebsites.net` (+ TXT `asuid.www` pour la validation Azure) | OK : domaine personnalisé Azure avec certificat managé ; le site redirige vers `unefaimdevie.fr` (`RedirectWwwMiddleware`) |

## 3. Déploiement

1. `git push` sur `main`.
2. GitHub Actions lance en parallèle :
   - `ci.yml` : `manage.py check`, migrations, tests ;
   - `main_unefaimdevie.yml` : construit le paquet, le déploie sur Azure (profil de publication), puis vérifie que la page d'accueil répond.
3. Au démarrage, Azure exécute `deploy/azure/startup.sh` (commande de démarrage configurée dans Azure) : `pip install -r requirements.txt` (car `SCM_DO_BUILD_DURING_DEPLOYMENT=false`), `collectstatic`, `migrate`, lancement de la sauvegarde quotidienne, puis gunicorn.

Déploiement OVH : workflow manuel `deploy-ovh.yml` (rsync), probablement plus utilisé.

## 4. Secrets GitHub (Settings → Secrets and variables → Actions)

| Secret | Utilisé par |
|---|---|
| `AZURE_WEBAPP_PUBLISH_PROFILE` | déploiement Azure |
| `OVH_SSH_KEY`, `OVH_HOST`, `OVH_USER`, `OVH_PATH` | déploiement OVH (manuel) |

## 5. Variables d'environnement (Azure → App Service → Variables d'environnement)

| Variable | Rôle |
|---|---|
| `DJANGO_SECRET_KEY` | clé secrète Django (obligatoire sur Azure : le site refuse de démarrer sans) |
| `DEBUG` | `False` par défaut sur Azure (détecté via `WEBSITE_SITE_NAME`), `True` en local |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | domaines supplémentaires autorisés |
| `DATABASE_URL` (ou `POSTGRES_*`) | base PostgreSQL ; si absente → SQLite dans `/home/site/wwwroot` |
| `USE_AZURE_BLOB_MEDIA`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_CONTAINER`, `AZURE_STORAGE_CONNECTION_STRING` (ou `AZURE_STORAGE_ACCOUNT_KEY`), `AZURE_STORAGE_CUSTOM_DOMAIN` | stockage des médias |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | Application Insights |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | envoi d'emails via Brevo |
| `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS` | sécurité HTTPS : activés par défaut dès que `DEBUG` est faux (HSTS 1 an, sans sous-domaines) ; une variable ne sert qu'à les désactiver |
| `WEB_CONCURRENCY` | nombre de workers gunicorn (optionnel) |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `false` : Azure ne construit rien, les dépendances sont installées par `startup.sh` |
| `AZURE_BACKUP_CONTAINER`, `DB_BACKUP_ENABLED` | conteneur des sauvegardes (défaut `backups`) ; `false` pour désactiver |
| `NOTIFICATION_ADMIN_EMAIL` | adresse qui reçoit les alertes (commentaire à modérer, nouvel abonné) ; défaut `nedelec.stephane@yahoo.fr`, vide = désactivé |
| `ANTHROPIC_API_KEY` | clé de l'API Claude pour les résumés ; absente → la newsletter utilise le début de l'article |
| `NEWSLETTER_JOUR`, `NEWSLETTER_HEURE`, `NEWSLETTER_ENABLED` | créneau d'envoi hebdomadaire (défaut `4` = vendredi, `18` h, heure de Paris) ; `false` pour désactiver |

## 6. Checklist « où me connecter »

- [ ] GitHub — dépôt `misterned/unefaimdevie`
- [ ] Azure — portal.azure.com (abonnement « Azure subscription 1 »)
- [ ] OVH — espace client (domaine `unefaimdevie.fr`)
- [ ] Brevo — app.brevo.com (clé SMTP)
- [ ] API Claude — platform.claude.com (clé API, crédit, limite de dépense)
- [ ] Admin Django — https://unefaimdevie.fr/admin/
- [ ] Espace animateur — https://unefaimdevie.fr/espace-animateur/connexion/
