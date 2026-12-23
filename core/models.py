"""
Modèles de données principaux : Post, Comment, Advertisement.
"""
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils.text import slugify

from .sanitize import clean_ad_html, clean_post_html, clean_powerbi_embed
from .services import get_user_identifier


AIDE_PRESENTATION = (
    "Quelques lignes affichées en haut de la page de liste et reprises par Google sous le "
    "titre. Nommez « Le Croisic » et les sujets précis (lieux, oiseaux…). "
    "La première phrase compte le plus : Google en montre environ 160 caractères."
)


class Rubrique(models.Model):
    """Grande rubrique du menu (Vie locale, Culture, Mer…)."""

    nom = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(
        max_length=70, unique=True, help_text="Utilisé dans l'adresse : ?groupe=<slug>"
    )
    ordre = models.PositiveSmallIntegerField(default=0, help_text="Position dans le menu")
    dans_menu = models.BooleanField("Afficher dans le menu", default=True)
    presentation = models.TextField("Présentation", blank=True, help_text=AIDE_PRESENTATION)

    class Meta:
        ordering = ["ordre", "nom"]

    def __str__(self):
        return self.nom

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nom)
        super().save(*args, **kwargs)


class CategorieManager(models.Manager):
    def get_by_natural_key(self, nom):
        return self.get(nom=nom)


class Categorie(models.Model):
    """Catégorie d'article (Météo, Peinture, Voile…), rattachée à une rubrique."""

    nom = models.CharField(max_length=80, unique=True)
    rubrique = models.ForeignKey(
        Rubrique,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="categories",
    )
    ordre = models.PositiveSmallIntegerField(default=0)
    presentation = models.TextField("Présentation", blank=True, help_text=AIDE_PRESENTATION)

    objects = CategorieManager()

    class Meta:
        ordering = ["rubrique__ordre", "ordre", "nom"]
        verbose_name = "catégorie"

    def __str__(self):
        return self.nom

    def natural_key(self):
        return (self.nom,)


class Post(models.Model):
    """Modèle représentant un article/post du site."""
    class Status(models.TextChoices):
        DRAFT = "draft", "Brouillon"
        PUBLISHED = "published", "Publié"

    title = models.CharField("Titre", max_length=150)
    slug = models.SlugField(unique=True, max_length=170)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="posts",
    )
    body = models.TextField("Corps")
    image = models.ImageField(upload_to="posts/images/", blank=True, null=True)
    category = models.ForeignKey(
        Categorie,
        verbose_name="Catégorie",
        on_delete=models.PROTECT,
        null=True,
        related_name="posts",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    notebook_html = models.FileField(
        upload_to="posts/notebooks/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["html", "htm"])],
        help_text="HTML pré-généré depuis un notebook (nbconvert).",
    )
    powerbi_embed_code = models.TextField(blank=True, help_text="Code iframe Power BI")
    video_url = models.URLField(blank=True, help_text="URL YouTube/Vimeo")
    video_file = models.FileField(
        upload_to="posts/videos/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(["mp4", "webm", "ogg"])],
    )
    resume = models.TextField(
        "Résumé (newsletter)",
        blank=True,
        help_text="2 à 4 phrases pour la newsletter. Laisser vide : rédigé par l'IA "
        "au moment de l'envoi.",
    )
    newsletter_envoyee_le = models.DateTimeField(
        "Envoyé dans la newsletter le", null=True, blank=True, editable=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @staticmethod
    def _normalize_media_name(name: str) -> str:
        """Nettoie et normalise le nom d'un fichier média (image, vidéo, etc.).

        Args:
            name (str): Nom du fichier.
        Returns:
            str: Nom normalisé.
        """
        if not name:
            return name

        normalized = name.strip()

        if normalized.startswith("http://") or normalized.startswith("https://"):
            parsed = urlparse(normalized)
            normalized = parsed.path or normalized

        if normalized.startswith("/media/"):
            normalized = normalized[len("/media/") :]
        elif normalized.startswith("media/"):
            normalized = normalized[len("media/") :]

        return normalized

    def __str__(self):
        """Retourne le titre du post (affichage admin)."""
        return self.title

    def save(self, *args, **kwargs):
        """Sauvegarde le post, génère le slug et normalise le nom de l'image."""
        if not self.slug:
            self.slug = slugify(self.title)

        if self.image and getattr(self.image, "name", None):
            self.image.name = self._normalize_media_name(self.image.name)

        self.body = clean_post_html(self.body)
        self.powerbi_embed_code = clean_powerbi_embed(self.powerbi_embed_code)

        nouvelle_image = bool(self.image) and not getattr(self.image, "_committed", True)
        super().save(*args, **kwargs)
        if nouvelle_image:
            from .images import optimiser_champ
            optimiser_champ(self)

    def clean(self):
        """Validation personnalisée du post (type vidéo, etc.)."""
        super().clean()
        if self.video_file and hasattr(self.video_file, "file"):
            content_type = getattr(self.video_file.file, "content_type", "")
            if content_type and not content_type.startswith("video/"):
                raise ValidationError({"video_file": "Le fichier doit être un média vidéo valide."})

    def get_absolute_url(self):
        """Retourne l'URL absolue du post (pour reverse)."""
        slug = self.slug or slugify(self.title) or "article"
        if slug in ("edit", "comment"):  # réservés à d autres pages
            slug += "-article"
        return reverse("post-detail", kwargs={"pk": self.pk, "slug": slug})


class Comment(models.Model):
    """Modèle représentant un commentaire sur un post."""
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        APPROVED = "approved", "Validé"
        REJECTED = "rejected", "Rejeté"

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    # Commentaire auquel celui-ci répond. S'il est supprimé, l'identifiant est gardé exprès
    # (DO_NOTHING, sans contrainte) : les réponses restent groupées sous « commentaire retiré ».
    # L'objet visé peut donc ne plus exister : le lire avec select_related("parent").
    parent = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        related_name="reponses",
        verbose_name="En réponse à",
        blank=True,
        null=True,
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="comments",
        blank=True,
        null=True,
    )
    author_name = models.CharField("Nom", max_length=120, default="")
    author_email = models.EmailField("Email", blank=True)
    content = models.TextField(max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    # Date de l'email qui a prévenu les auteurs du fil de cette réponse (une seule fois).
    reponse_avisee_le = models.DateTimeField("Auteurs prévenus le", null=True, blank=True,
                                             editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Commentaire de {self.display_author} sur {self.post}"

    def save(self, *args, **kwargs):
        if self.pk and self.reponse_avisee_le is None:
            # Un objet chargé avant l'avis ne doit pas l'effacer en s'enregistrant.
            self.reponse_avisee_le = (Comment.objects.filter(pk=self.pk)
                                      .values_list("reponse_avisee_le", flat=True).first())
        super().save(*args, **kwargs)
        # Une réponse validée prévient les auteurs du fil, une fois la base enregistrée.
        if (self.parent_id and self.status == self.Status.APPROVED
                and self.reponse_avisee_le is None):
            from .avis import aviser_reponse
            pk = self.pk
            transaction.on_commit(lambda: aviser_reponse(pk))

    @property
    def display_author(self):
        if self.author_id:
            return get_user_identifier(self.author)
        if self.author_name:
            return self.author_name
        return "Visiteur"


class Advertisement(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Brouillon"
        APPROVED = "approved", "Visible"
        REJECTED = "rejected", "Archivée"

    title = models.CharField(max_length=150)
    merchant = models.CharField(max_length=120)
    image = models.ImageField(upload_to="ads/images/", blank=True, null=True)
    text = models.TextField(max_length=1200)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    featured = models.BooleanField("À la une", default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.merchant})"

    def save(self, *args, **kwargs):
        self.text = clean_ad_html(self.text)
        if self.featured:
            Advertisement.objects.filter(featured=True).exclude(pk=self.pk).update(featured=False)
        nouvelle_image = bool(self.image) and not getattr(self.image, "_committed", True)
        super().save(*args, **kwargs)
        if nouvelle_image:
            from .images import optimiser_champ
            optimiser_champ(self)


class LectureJour(models.Model):
    """Nombre de lectures d'un article sur une journée (pour « Les préférés des affamés »)."""

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="lectures",
                             verbose_name="Article")
    jour = models.DateField("Jour", db_index=True)
    nb = models.PositiveIntegerField("Lectures", default=0)

    class Meta:
        ordering = ["-jour", "-nb"]
        constraints = [
            models.UniqueConstraint(fields=["post", "jour"], name="lecture_unique_par_jour"),
        ]
        verbose_name = "lecture d'article"
        verbose_name_plural = "lectures des articles"

    def __str__(self):
        return f"{self.post} — {self.jour:%d/%m/%Y} : {self.nb}"


class Lieu(models.Model):
    """Lieu évoqué dans un ou plusieurs articles, placé sur la carte du site."""

    class Precision(models.TextChoices):
        EXACTE = "exacte", "Emplacement exact"
        RUE = "rue", "À la rue près"
        QUARTIER = "quartier", "Au quartier près"

    class Acces(models.TextChoices):
        PUBLIC = "public", "Lieu public"
        RUE = "rue", "Visible depuis la rue"
        PRIVE = "prive", "Propriété privée"

    nom = models.CharField(max_length=120)
    slug = models.SlugField(max_length=130, unique=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        help_text="Cliquer sur la carte ci-dessous remplit les deux champs.",
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    precision = models.CharField(
        "Précision", max_length=10, choices=Precision.choices, default=Precision.EXACTE
    )
    acces = models.CharField(
        "Accès", max_length=10, choices=Acces.choices, default=Acces.PUBLIC
    )
    epoque = models.CharField(
        "Époque", max_length=60, blank=True, help_text="Facultatif : « 1790 », « vers 1900 »…"
    )
    description = models.TextField(max_length=500, blank=True, help_text="Une ou deux phrases.")
    publie = models.BooleanField("Visible sur la carte", default=False)
    articles = models.ManyToManyField(
        Post, related_name="lieux", blank=True,
        help_text="Un brouillon peut être relié : il n'apparaîtra qu'une fois publié.",
    )

    class Meta:
        ordering = ["nom"]
        verbose_name_plural = "lieux"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(publie=False)
                | models.Q(latitude__isnull=False, longitude__isnull=False),
                name="lieu_publie_avec_coordonnees",
                violation_error_message="Placez le lieu sur la carte avant de le rendre visible.",
            ),
        ]

    def __str__(self):
        return self.nom


class Parcours(models.Model):
    """Chasse au trésor : des énigmes à résoudre dans l'ordre en cliquant sur la carte."""

    titre = models.CharField(max_length=120)
    slug = models.SlugField(max_length=130, unique=True)
    introduction = models.TextField(blank=True)
    conclusion = models.TextField(blank=True, help_text="Affichée quand tout est trouvé.")
    publie = models.BooleanField(
        "Publié", default=False,
        help_text="Décoché : seuls les animateurs et admins voient le jeu, pour l'essayer.",
    )

    class Meta:
        ordering = ["titre"]
        verbose_name_plural = "parcours"

    def __str__(self):
        return self.titre

    def get_absolute_url(self):
        return reverse("jeu", kwargs={"slug": self.slug})


class Etape(models.Model):
    """Une énigme d'un parcours. Rien de la réponse ne part au navigateur avant la réussite."""

    parcours = models.ForeignKey(Parcours, on_delete=models.CASCADE, related_name="etapes")
    ordre = models.PositiveSmallIntegerField()
    lieu = models.ForeignKey(
        Lieu, on_delete=models.PROTECT, related_name="etapes",
        help_text="Lieu à trouver. Le laisser masqué sur la carte tant que le jeu dure.",
    )
    reponse = models.CharField(
        "Réponse", max_length=120, help_text="Nom affiché une fois l'étape terminée."
    )
    enigme = models.TextField("Énigme")
    enigme_corsee = models.TextField("Version corsée", blank=True)
    indice_1 = models.CharField(max_length=300, blank=True)
    indice_2 = models.CharField(max_length=300, blank=True)
    reussite = models.TextField("Texte de réussite")
    image = models.ImageField(
        upload_to="jeu/", blank=True, null=True,
        help_text="Éviter un nom de fichier qui donne la réponse : il est visible des joueurs.",
    )
    image_credit = models.CharField("Crédit de l'image", max_length=300, blank=True)
    image_apres = models.BooleanField("Image après la réussite seulement", default=True)
    # PROTECT : supprimer l'article ouvrirait l'étape avant l'heure.
    article = models.ForeignKey(
        Post, on_delete=models.PROTECT, related_name="etapes", null=True, blank=True,
        help_text="L'étape reste fermée tant que cet article n'est pas publié.",
    )
    ouverte_le = models.DateTimeField("Ouverte le", null=True, blank=True)
    rayon = models.PositiveSmallIntegerField(
        "Rayon (m)", default=60, validators=[MinValueValidator(10), MaxValueValidator(1000)],
        help_text="Distance à laquelle un clic est accepté.",
    )
    ton_grave = models.BooleanField(
        default=False, help_text="Sans plaisanterie ni points affichés."
    )
    prete = models.BooleanField(
        "Prête", default=False, help_text="Décochée : l'étape reste fermée aux joueurs."
    )

    class Meta:
        ordering = ["ordre"]
        verbose_name = "étape"
        constraints = [
            models.UniqueConstraint(fields=["parcours", "ordre"], name="etape_ordre_unique"),
        ]

    def __str__(self):
        return f"{self.parcours} — étape {self.ordre}"

    def clean(self):
        super().clean()
        erreurs = {}
        if self.prete and self.lieu_id and None in (self.lieu.latitude, self.lieu.longitude):
            erreurs["lieu"] = "Ce lieu n'a pas de coordonnées : placez-le d'abord sur la carte."
        if self.image and not self.image_credit:
            erreurs["image_credit"] = "Indiquez l'auteur ou la source de l'image."
        if erreurs:
            raise ValidationError(erreurs)

    def save(self, *args, **kwargs):
        nouvelle_image = bool(self.image) and not getattr(self.image, "_committed", True)
        super().save(*args, **kwargs)
        if nouvelle_image:
            from .images import optimiser_champ
            optimiser_champ(self)


class FaussePiste(models.Model):
    """Erreur attendue dans une énigme : cliquer près de ce lieu donne une réponse sur mesure."""

    etape = models.ForeignKey(
        Etape, on_delete=models.CASCADE, related_name="fausses_pistes", verbose_name="Étape"
    )
    lieu = models.ForeignKey(
        Lieu, on_delete=models.PROTECT, related_name="fausses_pistes",
        help_text="Mauvaise réponse prévue. Le lieu peut rester masqué sur la carte.",
    )
    rayon = models.PositiveSmallIntegerField(
        "Rayon (m)", default=60, validators=[MinValueValidator(10), MaxValueValidator(1000)]
    )
    message = models.CharField(
        max_length=300, help_text="Affiché au joueur. Ne pas donner la réponse."
    )

    class Meta:
        ordering = ["etape", "pk"]
        verbose_name = "fausse piste"
        verbose_name_plural = "fausses pistes"

    def __str__(self):
        return f"{self.etape} : {self.lieu}"

    def clean(self):
        super().clean()
        if self.lieu_id and None in (self.lieu.latitude, self.lieu.longitude):
            raise ValidationError(
                {"lieu": "Ce lieu n'a pas de coordonnées : placez-le d'abord sur la carte."}
            )


# ---------------------------------------------------------------- statistiques et avis


class StatEtape(models.Model):
    """Compteurs anonymes d'une étape du jeu (les animateurs et admins ne comptent pas)."""

    etape = models.OneToOneField(Etape, on_delete=models.CASCADE, primary_key=True,
                                 related_name="stat")
    joueurs = models.PositiveIntegerField("Joueurs", default=0)
    essais = models.PositiveIntegerField("Clics sur la carte", default=0)
    fausses_pistes = models.PositiveIntegerField("Tombés dans un piège", default=0)
    trouvees = models.PositiveIntegerField("Trouvée", default=0)
    solutions = models.PositiveIntegerField("Solution demandée", default=0)
    indices = models.PositiveIntegerField("Indices demandés", default=0)

    class Meta:
        verbose_name = "statistique d'étape"
        verbose_name_plural = "statistiques des étapes"

    def __str__(self):
        return f"Statistiques de {self.etape}"


class PartieFinie(models.Model):
    """Une partie menée jusqu'au bout, sans rien sur le joueur."""

    parcours = models.ForeignKey(Parcours, on_delete=models.CASCADE, related_name="parties")
    finie_le = models.DateTimeField("Finie le", auto_now_add=True)
    score = models.PositiveIntegerField("Score")

    class Meta:
        ordering = ["-finie_le"]
        verbose_name = "partie finie"
        verbose_name_plural = "parties finies"


class VisiteCarteJour(models.Model):
    """Visiteurs de la page Carte sur une journée (un par navigateur et par jour)."""

    jour = models.DateField("Jour", unique=True)
    visites = models.PositiveIntegerField("Visiteurs", default=0)

    class Meta:
        ordering = ["-jour"]
        verbose_name = "visite de la page Carte"
        verbose_name_plural = "statistiques de la page Carte"

    def __str__(self):
        return f"Carte — {self.jour:%d/%m/%Y} : {self.visites}"


class ClicCarteJour(models.Model):
    """Clics sur un lien de la page Carte, par jour, cible et endroit de la page."""

    class Origine(models.TextChoices):
        CARTE = "carte", "Bulle d'un repère"
        LISTE = "liste", "Liste des lieux"
        ANNONCE = "annonce", "Annonce du jeu"
        AUTRE = "autre", "Autre lien de la page"

    jour = models.DateField("Jour", db_index=True)
    cible = models.CharField("Lien", max_length=200)
    origine = models.CharField("Endroit", max_length=10, choices=Origine.choices)
    nb = models.PositiveIntegerField("Clics", default=0)

    class Meta:
        ordering = ["-jour", "-nb"]
        constraints = [models.UniqueConstraint(fields=["jour", "cible", "origine"],
                                               name="clic_carte_unique_par_jour")]
        verbose_name = "clic sur la page Carte"
        verbose_name_plural = "clics sur la page Carte"


class RefusAvis(models.Model):
    """Adresse qui ne veut plus être prévenue des réponses à ses commentaires."""

    email = models.EmailField("Email", unique=True)
    cree_le = models.DateTimeField("Depuis le", auto_now_add=True)

    class Meta:
        verbose_name = "refus des avis de réponse"
        verbose_name_plural = "refus des avis de réponse"

    def __str__(self):
        return self.email
