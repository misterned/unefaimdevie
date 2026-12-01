"""
Configuration de l'interface d'administration Django pour les modèles principaux.
"""
import logging

from django import forms
from django.contrib import admin
from django.db.models import Count

from .forms import QuillWidget
from .models import Advertisement, Categorie, Comment, Post, Rubrique
from .models_email import EmailSubscriber

_log = logging.getLogger(__name__)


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
    fields = ("nom", "ordre")
    extra = 1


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
    list_display = ("title", "author", "category", "status", "created_at")
    search_fields = ("title", "body", "category__nom")
    list_filter = ("status", "category__rubrique", "category", "created_at")
    list_select_related = ("author", "category")
    prepopulated_fields = {"slug": ("title",)}
    actions = ["envoyer_notification"]

    @admin.action(description="Envoyer la notification email aux abonnés")
    def envoyer_notification(self, request, queryset):
        from core.notify import notify_new_post
        from django.contrib import messages as dj_messages
        sent, skipped, errors = 0, 0, 0
        for post in queryset:
            if post.status != Post.Status.PUBLISHED:
                skipped += 1
                continue
            try:
                notify_new_post(post)
                sent += 1
            except Exception as e:
                _log.error("Erreur notify_new_post (action admin) : %s", e, exc_info=True)
                errors += 1
        if sent:
            self.message_user(request, f"Notification envoyée pour {sent} article(s).", dj_messages.SUCCESS)
        if skipped:
            self.message_user(request, f"{skipped} article(s) ignoré(s) (non publié).", dj_messages.WARNING)
        if errors:
            self.message_user(request, f"{errors} erreur(s) — vérifier les logs.", dj_messages.ERROR)

    def save_model(self, request, obj, form, change):
        """Notifie les abonnés email lors du passage brouillon → publié."""
        old_status = Post.objects.filter(pk=obj.pk).values_list("status", flat=True).first() if change else None
        super().save_model(request, obj, form, change)
        if obj.status == Post.Status.PUBLISHED and old_status != Post.Status.PUBLISHED:
            try:
                from core.notify import notify_new_post
                notify_new_post(obj)
            except Exception as e:
                _log.error("Erreur notify_new_post (admin) : %s", e, exc_info=True)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Admin pour le modèle Comment."""
    list_display = ("post", "display_author", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("post__title", "author__username", "author_name", "author_email", "content")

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
