# Documentation utilisateur - Une faim de vie au Croisic

## Visiteur

- Accède à la page d'accueil et aux articles publiés.
- Consulte les publicités validées.
- Peut déposer un commentaire sans créer de compte.
- Peut proposer une publicité sans créer de compte.
- Peut rechercher dans les articles : loupe du menu ou champ en haut de `/posts/`. Les accents et majuscules sont ignorés ; tous les mots tapés doivent figurer dans l'article (titre, catégorie, résumé ou texte).
- En bas de chaque article, « À lire aussi » propose 3 articles : même catégorie d'abord, puis même rubrique, puis les plus récents.

### Explorer la carte
- `/carte/` montre les lieux évoqués dans les articles ; un clic sur un repère donne les articles liés. Le lien « Carte » du menu apparaît dès qu'un premier lieu est visible.
- Trois fonds au choix : plan, photo aérienne actuelle, photo aérienne des années 1950-1965.
- Les repères proches sont regroupés sous un rond avec leur nombre : cliquer dessus zoome. La liste complète se déplie sous la carte.
- Sur téléphone, un doigt fait défiler la page, deux doigts déplacent la carte.

### Ajouter un commentaire
1. Ouvrir un article.
2. Cliquer sur **Commenter**.
3. Renseigner son nom, éventuellement son email, puis le message.
4. Valider.
5. Le commentaire est placé en **en attente** de modération.

### Répondre à un commentaire
1. Sous le commentaire, cliquer sur **Répondre**.
2. Remplir le même formulaire ; la réponse attend aussi la modération.
3. Une fois validée, elle s'affiche en retrait dans le fil. Les fils vont du plus récent au plus ancien ; dans un fil, les réponses se lisent de la plus ancienne à la plus récente.
4. Si un commentaire est rejeté ou supprimé après coup, ses réponses restent visibles sous la mention « Commentaire retiré ».

### Proposer une publicité commerçant
1. Aller sur `/ads/submit/`.
2. Compléter titre, commerçant, image (optionnelle), texte et tarif.
3. Envoyer.
4. La publicité est en **en attente**.

## Animateur

### Accéder à l'espace animateur
1. Utiliser l'URL de connexion transmise par l'administration : `/espace-animateur/connexion/`.
2. Se connecter avec un compte animateur/admin.

### Publier un article
1. Se connecter avec un compte animateur/admin.
2. Aller sur `/post/create/`.
3. Renseigner les champs principaux.
4. Choisir l'état : brouillon ou publié.

### Modifier un article
1. Ouvrir l'article concerné.
2. Cliquer sur **Modifier l'article**.
3. Les animateurs ne modèrent que les commentaires de leurs propres articles.

### Ajouter des médias avancés à un article

- Notebook Python : uploader un fichier HTML pré-généré.
- Power BI : coller le code iframe d'embed.
- Vidéo : URL YouTube/Vimeo ou fichier vidéo.

### Modérer les commentaires

1. Ouvrir `/moderation/comments/`.
2. Seuls les commentaires des articles de l'animateur sont affichés.
3. Cliquer sur **Valider** ou **Rejeter**.

### Modérer les publicités

1. Ouvrir `/moderation/ads/`.
2. Cliquer sur **Valider** ou **Rejeter**.

## Administrateur

- Dispose de toutes les permissions via `/admin/`.
- Peut gérer utilisateurs, groupes, contenus et modération globale.

### Les préférés des affamés (accueil)
- En bas de l'accueil, au-dessus de l'inscription à la lettre : les 3 articles les plus lus des **30 derniers jours** (section masquée tant qu'aucune lecture n'est comptée).
- Une lecture = un visiteur qui ouvre un article publié, **une fois par jour et par article**. Ne comptent pas : les robots (Google, aperçus Facebook…), les animateurs et admins connectés.
- Détail jour par jour : `/admin/` → **Lectures des articles**.
- **Importer l'historique d'Azure** (90 derniers jours, à faire une fois) : `/admin/` → Lectures des articles → **Importer un export Azure (CSV)** ; la page donne la requête à coller dans Azure → Application Insights → Journaux, puis Exporter → CSV. Réimporter le même fichier ne double pas les chiffres.
- **Statistiques de lecture** : `/admin/` → Lectures des articles → **Statistiques de lecture** : totaux sur 7, 30 et 90 jours et depuis le début, lectures par semaine (26 semaines), démarrage des 6 derniers articles (7 premiers jours), et tableau de tous les articles triable par colonne.

### Alertes par email
- Un email est envoyé à l'administrateur (`nedelec.stephane@yahoo.fr`, réglable avec la variable Azure `NOTIFICATION_ADMIN_EMAIL`) :
  - à chaque **commentaire déposé** (tous attendent une validation) : auteur, texte, lien vers `/moderation/comments/` ; « Répondre » écrit directement à l'auteur s'il a laissé son email ;
  - à chaque **nouvel abonné** à la newsletter (pas pour une adresse déjà abonnée), avec le nombre total d'abonnés.

### Gérer les rubriques et catégories (menu du site)
1. Aller dans `/admin/` → **Rubriques** (Vie locale, Culture, Mer…).
2. Ouvrir une rubrique : ses catégories sont listées en bas de page. Ajouter une ligne pour créer une catégorie, régler l'**ordre** d'affichage, puis **Enregistrer**.
3. Une nouvelle rubrique apparaît dans le menu du site (décocher **Afficher dans le menu** pour la masquer).
4. Depuis un article, le bouton **+** à côté du champ Catégorie crée une catégorie sans quitter la page.
5. **Catégories** liste toutes les catégories et leur nombre d'articles ; une catégorie sans rubrique n'apparaît dans aucun filtre de rubrique : lui en attribuer une.
6. Une catégorie utilisée par des articles ne peut pas être supprimée (changer d'abord la catégorie des articles).

### Placer un lieu sur la carte
1. `/admin/` → **Lieux** → **Ajouter** : donner un nom, puis cliquer sur la carte à l'endroit voulu (le repère se déplace aussi à la souris).
2. Relier un ou plusieurs articles : la mini-carte apparaît en bas de ces articles. Un brouillon relié ne se voit pas avant sa publication.
3. Indiquer l'**accès** : pour une propriété privée, la carte rappelle de regarder depuis la voie publique. Placer alors le repère sur la rue.
4. Cocher **Visible sur la carte**. Sans coordonnées, l'enregistrement est refusé.

### Créer une chasse au trésor
1. `/admin/` → **Parcours** → **Ajouter** : titre, introduction, conclusion, puis une étape par énigme.
2. Chaque étape vise un **lieu** (rubrique Lieux). Le laisser masqué sur la carte pendant le jeu, sinon les joueurs y lisent la réponse.
3. Une étape s'ouvre si elle est **prête**, si son **article** est publié et si sa **date** est passée. Article et date sont facultatifs.
4. **Essayer avant de publier** : ouvrir `/jeu/<slug>/` en étant connecté. Toutes les étapes sont ouvertes aux animateurs, même si le jeu n'est pas publié.
5. Cocher **Publié** : le jeu est annoncé sur la page Carte.
- Points : 100 par étape, − 10 par essai raté, − 15 par indice, 20 au minimum ; 0 si la réponse est demandée (possible après 5 essais ratés). **Ton grave** : ni plaisanterie ni points.
- La partie est gardée sur l'appareil du joueur pendant 6 mois, sans compte.
- **Fausses pistes** : `/admin/` → **Fausses pistes** associe à une étape un mauvais lieu prévisible et la réponse de Gogo. Un clic à cet endroit compte comme un essai raté.
- **Le dépôt GitHub est public** : ne jamais y écrire les vraies énigmes ni leurs réponses.

### Statistiques du jeu et de la page Carte

- **Jeu** : dans **Parcours**, ouvrir le jeu. Le tableau « Statistiques des joueurs » donne, pour chaque étape, les joueurs, les étapes trouvées, les solutions demandées, les clics par joueur, les indices et les pièges. En dessous : parties finies, score moyen et meilleur score. Rien n'identifie les joueurs.
- **Page Carte** : **Statistiques de la page Carte** donne les visiteurs sur 7 et 30 jours et les liens les plus cliqués (bulle d'un repère, liste des lieux ou annonce du jeu). Le détail jour par jour est dans **Clics sur la page Carte**.
- Ne comptent pas : les animateurs, les admins et les robots.

### Avis de réponse aux commentaires

Quand une réponse est validée, l'auteur du commentaire visé et celui du commentaire de départ reçoivent un email, s'ils ont laissé leur adresse. Personne n'est prévenu de sa propre réponse, et chaque réponse ne prévient qu'une fois. Un lien dans l'email arrête ces avis ; les adresses concernées sont dans **Refus des avis de réponse**.

### Newsletter hebdomadaire
- Chaque **vendredi à 18 h**, les abonnés reçoivent une lettre avec tous les articles publiés depuis la précédente (photo, résumé, lien). Publier un article n'envoie plus d'email immédiat.
- **Résumé** : champ « Résumé (newsletter) » de l'article. S'il est vide, l'IA (Claude) le rédige au moment de l'envoi ; pour le relire avant, utiliser l'action admin **« Rédiger le résumé IA »** sur les articles cochés, puis corriger le texte dans l'article. Un résumé écrit à la main n'est jamais remplacé.
- La colonne **Newsletter** de la liste des articles indique « prochaine lettre » ou la date d'envoi. Actions admin : **« Ne pas mettre dans la prochaine newsletter »** / **« Remettre dans la prochaine newsletter »**.
- Historique : `/admin/` → **Envois de newsletter** (date, nombre d'articles et de destinataires). Une semaine sans nouvel article, rien n'est envoyé.
- Désinscription : lien en bas de chaque lettre (un clic), ou `/email/unsubscribe/`.
- Chaque lettre se termine par un encadré « La carte du Croisic » qui rappelle à quoi sert la carte, avec le lien vers le jeu de Gogo quand un jeu est publié.
- Avant de modifier la mise en forme : `python manage.py essai_newsletter --derniers 5` crée un aperçu sans rien envoyer (`--envoyer-a adresse` pour recevoir un essai).

### Référencement (Google) et partage sur les réseaux

- **Adresses des articles** : `unefaimdevie.fr/post/87/titre-de-l-article/`. Les anciennes adresses (`/post/87/`) redirigent automatiquement (redirection permanente) : les liens déjà partagés continuent de marcher.
- **Description Google et aperçu de partage** (Facebook, WhatsApp, LinkedIn…) : titre de l'article, image de couverture et **champ « Résumé »**. Si le résumé est vide, ce sont les premières phrases de l'article. Soigner le résumé améliore donc à la fois la newsletter, Google et les partages.
- **Tester un aperçu** : LinkedIn Post Inspector (linkedin.com/post-inspector) ou Facebook « Outil de débogage du partage » ; ils permettent aussi de rafraîchir un aperçu après modification.
- **Flux RSS** : `unefaimdevie.fr/rss/` (20 derniers articles), lien en pied de page.
- **Plan du site** : `unefaimdevie.fr/sitemap.xml` (accueil, rubriques, articles), annoncé dans `robots.txt`.
- **Images de couverture** : allégées automatiquement à l'envoi (JPEG, 1600 px de large au plus, ~150–400 Ko) ; l'original est conservé dans le stockage, dans le même dossier. Les anciennes images sont rattrapées au démarrage du site (`python manage.py optimiser_images`, `--dry-run` pour lister sans rien changer).
- **Google Search Console** (search.google.com/search-console) : suivi des recherches qui mènent au site, pages indexées, erreurs. Propriété de type « Domaine » `unefaimdevie.fr`, validée par un enregistrement CNAME chez OVH (ne pas le supprimer : il conserve la validation ; OVH refuse un TXT sans sous-domaine dans son formulaire) ; plan du site soumis : `https://unefaimdevie.fr/sitemap.xml`.

## Compte de démonstration (seed)

Après exécution de `python manage.py seed_demo_data` :

- animateur

Mot de passe par défaut : `ChangeMe123!` (sauf si redéfini via `--password`).
