"""
Configuration de l'interface d'administration Django pour les modèles principaux.
"""
from datetime import timedelta

from django import forms
from django.contrib import admin, messages
from django.db.models import Avg, Count, Max, Sum
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import Resolver404, path, resolve
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from .forms import QuillWidget
from .models import (
    Advertisement,
    Categorie,
    ClicCarteJour,
    Comment,
    Etape,
    FaussePiste,
    LectureJour,
    Lieu,
    Parcours,
    PartieFinie,
    Post,
    RefusAvis,
    Rubrique,
    StatEtape,
    VisiteCarteJour,
)
from .models_email import EmailSubscriber, NewsletterEnvoi


class PostAdminForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = '__all__'
        widgets = {
            'body': QuillWidget(toolbar='rich'),
        }


class AdvertisementAdminForm(forms.ModelForm):
    class Meta:
        model = Advertisement
        fields = '__all__'
        widgets = {
            'text': QuillWidget(toolbar='simple'),
        }


class CategorieInline(admin.TabularInline):
    model = Categorie
    fields = ("nom", "ordre", "presentation")
    extra = 1

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        champ = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "presentation":
            champ.widget.attrs.update(rows=3, cols=60)
        return champ


@admin.register(Rubrique)
class RubriqueAdmin(admin.ModelAdmin):
    """Rubriques du menu, avec leurs catégories modifiables sur la même page."""
    list_display = ("nom", "slug", "ordre", "dans_menu")
    list_editable = ("ordre", "dans_menu")
    prepopulated_fields = {"slug": ("nom",)}
    inlines = [CategorieInline]


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ("nom", "rubrique", "ordre", "nb_articles")
    list_editable = ("rubrique", "ordre")
    list_filter = ("rubrique",)
    search_fields = ("nom",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_nb_articles=Count("posts"))

    @admin.display(description="Articles", ordering="_nb_articles")
    def nb_articles(self, obj):
        return obj._nb_articles


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    """Admin pour le modèle Post."""
    form = PostAdminForm
    list_display = ("title", "author", "category", "status", "etat_newsletter", "created_at")
    search_fields = ("title", "body", "category__nom")
    list_filter = ("status", "category__rubrique", "category", "created_at")
    list_select_related = ("author", "category")
    prepopulated_fields = {"slug": ("title",)}
    readonly_fields = ("newsletter_envoyee_le",)
    actions = ["rediger_resume", "retirer_de_la_newsletter", "remettre_dans_la_newsletter"]

    @admin.display(description="Newsletter", ordering="newsletter_envoyee_le")
    def etat_newsletter(self, obj):
        if obj.newsletter_envoyee_le:
            return f"envoyé le {timezone.localtime(obj.newsletter_envoyee_le):%d/%m/%Y}"
        return "prochaine lettre" if obj.status == Post.Status.PUBLISHED else "—"

    @admin.action(description="Rédiger le résumé IA (articles sans résumé)")
    def rediger_resume(self, request, queryset):
        from .newsletter import completer_resume

        rediges = sum(1 for post in queryset if completer_resume(post))
        ignores = queryset.count() - rediges
        if rediges:
            self.message_user(request, f"{rediges} résumé(s) rédigé(s) : à relire dans l'article.",
                              messages.SUCCESS)
        if ignores:
            self.message_user(request, f"{ignores} article(s) ignoré(s) : résumé déjà écrit, "
                              "ou IA indisponible (clé ANTHROPIC_API_KEY ?).", messages.WARNING)

    @admin.action(description="Ne pas mettre dans la prochaine newsletter")
    def retirer_de_la_newsletter(self, request, queryset):
        n = queryset.filter(newsletter_envoyee_le__isnull=True).update(
            newsletter_envoyee_le=timezone.now())
        self.message_user(request, f"{n} article(s) retiré(s) de la prochaine newsletter.")

    @admin.action(description="Remettre dans la prochaine newsletter")
    def remettre_dans_la_newsletter(self, request, queryset):
        n = queryset.update(newsletter_envoyee_le=None)
        self.message_user(request, f"{n} article(s) ajouté(s) à la prochaine newsletter.")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Admin pour le modèle Comment."""
    list_display = ("post", "display_author", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("post__title", "author__username", "author_name", "author_email", "content")
    readonly_fields = ("parent", "reponse_avisee_le")

    @admin.display(description="Auteur")
    def display_author(self, obj):
        """Affiche le nom de l'auteur du commentaire."""
        return obj.display_author


@admin.register(Advertisement)
class AdvertisementAdmin(admin.ModelAdmin):
    """Admin pour le modèle Advertisement."""
    form = AdvertisementAdminForm
    list_display = ("title", "merchant", "featured", "status", "price", "created_at")
    list_editable = ["featured", "status"]
    list_filter = ("featured", "status", "created_at")
    search_fields = ("title", "merchant", "text")


@admin.register(EmailSubscriber)
class EmailSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "subscribed", "created_at")
    list_filter = ("subscribed", "created_at")
    search_fields = ("email",)


@admin.register(NewsletterEnvoi)
class NewsletterEnvoiAdmin(admin.ModelAdmin):
    """Historique des newsletters envoyées (lecture seule)."""
    list_display = ("creneau", "envoyee_le", "nb_articles", "nb_destinataires")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class ImportLecturesForm(forms.Form):
    fichier = forms.FileField(label="Export CSV d'Application Insights")


@admin.register(LectureJour)
class LectureJourAdmin(admin.ModelAdmin):
    """Lectures des articles par jour (comptées par le site ou importées d'Azure)."""
    list_display = ("jour", "post", "nb")
    list_filter = ("jour",)
    search_fields = ("post__title",)
    list_select_related = ("post",)
    date_hierarchy = "jour"
    change_list_template = "admin/core/lecturejour/change_list.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path("importer/", self.admin_site.admin_view(self.importer),
                 name="core_lecturejour_importer"),
            path("statistiques/", self.admin_site.admin_view(self.statistiques),
                 name="core_lecturejour_statistiques"),
        ] + super().get_urls()

    def statistiques(self, request):
        from .lectures import statistiques

        if not request.user.is_staff:
            return redirect("admin:index")
        contexte = {**self.admin_site.each_context(request), "opts": self.model._meta,
                    "title": "Statistiques de lecture",
                    **statistiques(tri=request.GET.get("tri", "-l30"))}
        return TemplateResponse(request, "admin/core/lecturejour/statistiques.html", contexte)

    def importer(self, request):
        from .lectures import importer_csv

        if not request.user.is_staff:
            return redirect("admin:index")
        form = ImportLecturesForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            try:
                importees, ignorees = importer_csv(form.cleaned_data["fichier"].read())
            except (UnicodeDecodeError, ValueError):
                self.message_user(request, "Fichier illisible : exporter les résultats en CSV.",
                                  messages.ERROR)
            else:
                self.message_user(
                    request, f"{importees} ligne(s) importée(s), {ignorees} ignorée(s).",
                    messages.SUCCESS if importees else messages.WARNING)
                return redirect("admin:core_lecturejour_changelist")
        contexte = {**self.admin_site.each_context(request), "form": form,
                    "opts": self.model._meta, "title": "Importer les lectures depuis Azure"}
        return TemplateResponse(request, "admin/core/lecturejour/import.html", contexte)


@admin.register(Lieu)
class LieuAdmin(admin.ModelAdmin):
    """Lieux de la carte ; un clic sur la carte du formulaire remplit les coordonnées."""
    list_display = ("nom", "epoque", "precision", "acces", "publie")
    list_filter = ("publie", "acces")
    search_fields = ("nom", "description", "articles__title")
    prepopulated_fields = {"slug": ("nom",)}
    autocomplete_fields = ("articles",)

    class Media:
        css = {"all": ("core/vendor/leaflet/leaflet.css", "core/css/carte.css")}
        js = ("core/vendor/leaflet/leaflet.js", "core/js/carte.js", "core/js/carte-admin.js")


class EtapeInline(admin.StackedInline):
    model = Etape
    extra = 0
    autocomplete_fields = ("lieu", "article")
    fields = (
        ("ordre", "prete", "ton_grave"), "lieu", "reponse", "enigme", "enigme_corsee",
        "indice_1", "indice_2", "reussite", "image", ("image_credit", "image_apres"),
        "article", ("ouverte_le", "rayon"),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        champ = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ("enigme", "enigme_corsee", "reussite"):
            champ.widget.attrs.update(rows=3)
        return champ


@admin.register(Parcours)
class ParcoursAdmin(admin.ModelAdmin):
    """Chasses au trésor, avec leurs étapes sur la même page."""
    list_display = ("titre", "nb_etapes", "publie")
    prepopulated_fields = {"slug": ("titre",)}
    inlines = [EtapeInline]
    readonly_fields = ("statistiques",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_nb=Count("etapes"))

    @admin.display(description="Statistiques des joueurs")
    def statistiques(self, obj):
        """Tableau des compteurs anonymes (ni animateurs, ni admins, ni robots)."""
        if not obj.pk:
            return "—"
        stats = {s.etape_id: s for s in StatEtape.objects.filter(etape__parcours=obj)}
        lignes = []
        for etape in obj.etapes.all():
            s = stats.get(etape.pk) or StatEtape(etape=etape)
            moyenne = f"{s.essais / s.joueurs:.1f}".replace(".", ",") if s.joueurs else "—"
            lignes.append((etape.ordre, s.joueurs, s.trouvees, s.solutions, moyenne, s.indices,
                           s.fausses_pistes))
        parties = obj.parties.aggregate(n=Count("pk"), moy=Avg("score"), max=Max("score"))
        resume = (f"{parties['n']} partie(s) finie(s), score moyen "
                  f"{round(parties['moy'])}, meilleur score {parties['max']}."
                  if parties["n"] else "Aucune partie finie pour l'instant.")
        return format_html(
            '<table><thead><tr><th>Étape</th><th>Joueurs</th><th>Trouvée</th>'
            "<th>Solution demandée</th><th>Clics par joueur</th><th>Indices</th>"
            "<th>Pièges</th></tr></thead><tbody>{}</tbody></table><p>{}</p>"
            "<p>Joueurs : visiteurs qui ont joué au moins un coup sur l'étape. Les animateurs "
            "et les admins ne comptent pas. Un joueur qui recommence compte deux fois.</p>",
            format_html_join("", "<tr>" + "<td>{}</td>" * 7 + "</tr>", lignes), resume)

    @admin.display(description="Étapes", ordering="_nb")
    def nb_etapes(self, obj):
        return obj._nb


@admin.register(FaussePiste)
class FaussePisteAdmin(admin.ModelAdmin):
    """Erreurs attendues, avec la réponse de Gogo."""
    list_display = ("etape", "lieu", "rayon", "message")
    list_filter = ("etape__parcours",)
    list_select_related = ("etape__parcours", "lieu")
    autocomplete_fields = ("lieu",)


@admin.register(PartieFinie)
class PartieFinieAdmin(admin.ModelAdmin):
    """Parties menées jusqu'au bout (lecture seule)."""
    list_display = ("finie_le", "parcours", "score")
    list_filter = ("parcours",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


def _nom_de_la_cible(chemin):
    """Titre de l'article ou du jeu visé par un lien de la carte."""
    try:
        trouve = resolve(chemin)
    except Resolver404:
        return chemin
    if "pk" in trouve.kwargs:
        post = Post.objects.filter(pk=trouve.kwargs["pk"]).only("title").first()
        return post.title if post else chemin
    if "slug" in trouve.kwargs and trouve.url_name == "jeu":
        jeu = Parcours.objects.filter(slug=trouve.kwargs["slug"]).first()
        return f"Jeu : {jeu.titre}" if jeu else chemin
    return chemin


@admin.register(VisiteCarteJour)
class VisiteCarteJourAdmin(admin.ModelAdmin):
    """Visiteurs de la page Carte par jour, avec les liens les plus cliqués."""
    list_display = ("jour", "visites")
    date_hierarchy = "jour"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        aujourdhui = timezone.localdate()

        def visites(jours):
            debut = aujourdhui - timedelta(days=jours - 1)
            return (VisiteCarteJour.objects.filter(jour__gte=debut)
                    .aggregate(n=Sum("visites"))["n"] or 0)

        debut = aujourdhui - timedelta(days=29)
        clics = (ClicCarteJour.objects.filter(jour__gte=debut).values("cible")
                 .annotate(n=Sum("nb")).order_by("-n")[:20])
        endroits = dict(ClicCarteJour.Origine.choices)
        par_endroit = (ClicCarteJour.objects.filter(jour__gte=debut).values("origine")
                       .annotate(n=Sum("nb")).order_by("-n"))
        extra_context = {
            **(extra_context or {}),
            "resume_carte": {
                "sept": visites(7), "trente": visites(30),
                "total": VisiteCarteJour.objects.aggregate(n=Sum("visites"))["n"] or 0,
                "clics": [{"nom": _nom_de_la_cible(c["cible"]), "cible": c["cible"],
                           "n": c["n"]} for c in clics],
                "endroits": [{"nom": endroits.get(e["origine"], e["origine"]), "n": e["n"]}
                             for e in par_endroit],
            },
        }
        return super().changelist_view(request, extra_context)


@admin.register(ClicCarteJour)
class ClicCarteJourAdmin(admin.ModelAdmin):
    """Détail des clics sur les liens de la page Carte."""
    list_display = ("jour", "nom_de_la_cible", "origine", "nb")
    list_filter = ("origine",)
    date_hierarchy = "jour"

    @admin.display(description="Lien")
    def nom_de_la_cible(self, obj):
        return _nom_de_la_cible(obj.cible)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(RefusAvis)
class RefusAvisAdmin(admin.ModelAdmin):
    """Adresses qui ne veulent plus être prévenues des réponses à leurs commentaires."""
    list_display = ("email", "cree_le")
    search_fields = ("email",)
