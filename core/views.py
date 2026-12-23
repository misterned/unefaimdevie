"""
Vues principales du site (listes, détails, création, édition, permissions).
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from .alertes import alerter_nouveau_commentaire
from .avis import email_du_jeton as avis_email_du_jeton
from .discussions import fils_de_discussion
from .forms import AdvertisementForm, CommentForm, PostForm
from .lectures import articles_preferes, compter_lecture
from .lieux import lieux_de_la_carte
from .models import (
    Advertisement,
    Categorie,
    Comment,
    Lieu,
    Parcours,
    Post,
    RefusAvis,
    Rubrique,
)
from .search import articles_lies, rechercher
from .seo import contexte_accueil, contexte_article, url_absolue
from .services import (
    can_manage_post,
    can_moderate_comment,
    get_user_identifier,
    user_is_admin,
    user_is_animateur,
)
from .statistiques import compter_clic_carte, compter_visite_carte


class AnimateurRequiredMixin(UserPassesTestMixin):
    """Mixin de permission : accès réservé aux animateurs/admins."""
    def test_func(self):
        return user_is_animateur(self.request.user)


class HomeView(ListView):
    """Vue d'accueil : hero, grille des derniers articles et mosaïque."""
    model = Post
    template_name = "home.html"
    context_object_name = "posts"

    def get_queryset(self):
        return Post.objects.filter(status=Post.Status.PUBLISHED)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        posts = list(
            Post.objects.filter(status=Post.Status.PUBLISHED)
            .select_related("category")
            .order_by("-created_at")[:9]
        )
        context["hero_post"] = posts[0] if posts else None
        context["recent_posts"] = posts[:5]
        context["mosaic_posts"] = posts[5:9]
        context["preferes"] = articles_preferes()
        context["derniers_commentaires"] = (
            Comment.objects.filter(status=Comment.Status.APPROVED,
                                   post__status=Post.Status.PUBLISHED)
            .select_related("post", "author").order_by("-created_at")[:5]
        )
        context["featured_ad"] = Advertisement.objects.filter(
            status=Advertisement.Status.APPROVED, featured=True
        ).first()
        context.update(contexte_accueil())
        return context


class PostListView(ListView):
    """Vue liste des posts publiés, avec filtrage par catégorie et recherche (?q=)."""
    model = Post
    template_name = "posts/post_list.html"
    context_object_name = "posts"
    paginate_by = 9

    def get_queryset(self):
        qs = Post.objects.filter(status=Post.Status.PUBLISHED).select_related("category")
        self.rubrique = Rubrique.objects.filter(slug=self.request.GET.get("groupe", "")).first()
        categorie = self.request.GET.get("categorie", "").strip()
        if self.rubrique:
            qs = qs.filter(category__rubrique=self.rubrique)
        self.categorie = None
        if categorie:
            qs = qs.filter(category__nom__iexact=categorie)
            self.categorie = Categorie.objects.filter(nom__iexact=categorie).first()
        self.recherche = self.request.GET.get("q", "").strip()
        if self.recherche:
            qs = rechercher(qs, self.recherche)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["current_category"] = self.request.GET.get("categorie", "")
        context["current_group"] = self.rubrique.slug if self.rubrique else ""
        context["current_rubrique"] = self.rubrique
        context["group_categories"] = (
            list(self.rubrique.categories.all()) if self.rubrique else []
        )
        context["recherche"] = self.recherche
        # Filtres à conserver dans les liens de pagination.
        params = self.request.GET.copy()
        params.pop("page", None)
        context["filtres_url"] = params.urlencode()
        # Référencement : une page par rubrique/catégorie ; les recherches ne sont pas indexées.
        get = self.request.GET
        canonique = {k: get[k] for k in ("groupe", "categorie", "page")
                     if get.get(k) and not (k == "page" and get[k] == "1")}
        if self.recherche:
            context["page_robots"] = "noindex,follow"
            canonique = {}
        else:
            # Présentation de la catégorie, sinon de la rubrique : affichée et reprise par Google.
            source = self.categorie if get.get("categorie", "").strip() else self.rubrique
            presentation = " ".join((source.presentation if source else "").split())
            if presentation:
                context["presentation"] = presentation
                context["page_description"] = presentation
        query = urlencode(canonique)
        context["page_canonical"] = url_absolue(self.request.path + (f"?{query}" if query else ""))
        titre = context["current_category"] or (self.rubrique.nom if self.rubrique else "")
        context["page_title"] = f"{titre} — Une faim de vie au Croisic" if titre else (
            "Tous les articles — Une faim de vie au Croisic")
        return context


class PostDetailView(DetailView):
    """Vue détail d'un post, affiche les commentaires validés et la navigation."""
    model = Post
    template_name = "posts/post_detail.html"
    context_object_name = "post"

    def get_queryset(self):
        """Les brouillons ne sont visibles que des animateurs et admins (404 pour les autres)."""
        if user_is_animateur(self.request.user):
            return Post.objects.all()
        return Post.objects.filter(status=Post.Status.PUBLISHED)

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        adresse = self.object.get_absolute_url()
        if request.path != adresse:  # ancienne adresse /post/87/ ou titre modifié
            query = request.META.get("QUERY_STRING")
            return HttpResponsePermanentRedirect(f"{adresse}?{query}" if query else adresse)
        context = self.get_context_data(object=self.object)
        response = self.render_to_response(context)
        return compter_lecture(request, response, self.object)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["fils"] = fils_de_discussion(self.object)
        context["can_edit_post"] = can_manage_post(self.request.user, self.object)
        published = Post.objects.filter(status=Post.Status.PUBLISHED).order_by("-created_at")
        context["previous_post"] = (
            published.filter(created_at__lt=self.object.created_at).first()
        )
        context["next_post"] = (
            published.filter(created_at__gt=self.object.created_at).order_by("created_at").first()
        )
        context["articles_lies"] = articles_lies(self.object)
        context["lieux"] = lieux_de_la_carte(self.object.lieux)
        context.update(contexte_article(self.object))
        if self.object.status != Post.Status.PUBLISHED:
            context["page_robots"] = "noindex,nofollow"
        return context


class CarteView(TemplateView):
    """Carte de tous les lieux visibles, avec les articles publiés qui en parlent."""
    template_name = "carte.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["lieux"] = lieux_de_la_carte(Lieu.objects)
        context["jeux"] = Parcours.objects.filter(publie=True)
        context["page_title"] = "La carte des lieux — Une faim de vie au Croisic"
        context["page_description"] = (
            "Les lieux du Croisic et de la presqu'île racontés dans Une faim de vie, sur une "
            "carte : aujourd'hui et vus du ciel dans les années 1950-1965."
        )
        if not context["lieux"]:
            context["page_robots"] = "noindex,follow"
        return context

    def get(self, request, *args, **kwargs):
        return compter_visite_carte(request, super().get(request, *args, **kwargs))


# Envoyé par navigator.sendBeacon, sans jeton CSRF : la vue ne fait que compter.
@method_decorator(csrf_exempt, name="dispatch")
class CarteClicView(View):
    """Clic sur un lien de la page Carte (statistiques de l'admin)."""

    def post(self, request, *args, **kwargs):
        compter_clic_carte(request)
        return HttpResponse(status=204)


@method_decorator(csrf_exempt, name="dispatch")  # le jeton signé tient lieu de protection
class AvisArretView(View):
    """Arrêt des avis de réponse, depuis le lien de l'email."""

    def dispatch(self, request, *args, **kwargs):
        self.email = avis_email_du_jeton(kwargs["jeton"])
        if self.email is None:
            return render(request, "avis_arret.html", {"invalide": True}, status=400)
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return render(request, "avis_arret.html", {"email": self.email})

    def post(self, request, *args, **kwargs):
        RefusAvis.objects.get_or_create(email=self.email)
        if request.POST.get("List-Unsubscribe") == "One-Click":
            return HttpResponse("Avis arrêtés.")
        return render(request, "avis_arret.html", {"email": self.email, "fait": True})


class PostCreateView(AnimateurRequiredMixin, CreateView):
    """Vue création d'un post (réservée animateur/admin)."""
    form_class = PostForm
    model = Post
    template_name = "posts/post_form.html"

    def form_valid(self, form):
        """Assigne l'auteur et affiche un message de succès (la newsletter part chaque semaine)."""
        form.instance.author = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, "Article créé avec succès.")
        return response


class PostUpdateView(AnimateurRequiredMixin, UpdateView):
    """Vue édition d'un post (réservée animateur/admin)."""
    form_class = PostForm
    model = Post
    template_name = "posts/post_form.html"

    def test_func(self):
        """Vérifie que l'utilisateur peut éditer ce post."""
        return can_manage_post(self.request.user, self.get_object())

    def form_valid(self, form):
        """Affiche un message de succès à la modification."""
        response = super().form_valid(form)
        messages.success(self.request, "Article modifié avec succès.")
        return response


class CommentCreateView(CreateView):
    """Vue création d'un commentaire sur un post, ou d'une réponse à un commentaire validé."""
    model = Comment
    form_class = CommentForm
    template_name = "posts/comment_form.html"

    def dispatch(self, request, *args, **kwargs):
        """Charge l'article cible avant de traiter la requête."""
        self.article = get_object_or_404(Post, pk=self.kwargs["pk"], status=Post.Status.PUBLISHED)
        self.parent = None
        if "parent_pk" in self.kwargs:
            self.parent = get_object_or_404(
                self.article.comments.select_related("author"),
                pk=self.kwargs["parent_pk"],
                status=Comment.Status.APPROVED,
            )
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Ajoute le post au contexte du formulaire de commentaire."""
        context = super().get_context_data(**kwargs)
        context["post"] = self.article
        context["parent"] = self.parent
        if self.parent:
            context["page_robots"] = "noindex,nofollow"
        return context

    def get_initial(self):
        """Initialise les valeurs du formulaire de commentaire."""
        initial = super().get_initial()
        if self.request.user.is_authenticated:
            initial.setdefault("author_name", get_user_identifier(self.request.user))
            initial.setdefault("author_email", self.request.user.email)
        return initial

    def form_valid(self, form):
        form.instance.post = self.article
        form.instance.parent = self.parent
        form.instance.status = Comment.Status.PENDING
        if self.request.user.is_authenticated:
            form.instance.author = self.request.user
            form.instance.author_name = (
                form.cleaned_data["author_name"]
                or get_user_identifier(self.request.user)
            )
            form.instance.author_email = (
                form.cleaned_data["author_email"]
                or self.request.user.email
            )
        messages.info(
            self.request,
            "Commentaire soumis. Il sera publié après validation par un modérateur."
        )
        response = super().form_valid(form)
        alerter_nouveau_commentaire(self.object)
        return response

    def get_success_url(self):
        return self.article.get_absolute_url()


class CommentModerationListView(AnimateurRequiredMixin, ListView):
    model = Comment
    template_name = "posts/moderation_comments.html"
    context_object_name = "comments"

    def get_queryset(self):
        queryset = Comment.objects.filter(status=Comment.Status.PENDING).select_related(
            "post",
            "author",
            "post__author",
            "parent__author",
        )
        if not user_is_admin(self.request.user):
            queryset = queryset.filter(post__author=self.request.user)
        return queryset


class CommentModerationActionView(AnimateurRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        comment = get_object_or_404(
            Comment.objects.select_related("post", "post__author"),
            pk=kwargs["pk"]
        )
        if not can_moderate_comment(request.user, comment):
            raise PermissionDenied(
                "Vous ne pouvez modérer que les commentaires de vos propres articles."
            )
        action = kwargs["action"]
        if action == "approve":
            comment.status = Comment.Status.APPROVED
            message = "Commentaire validé."
        else:
            comment.status = Comment.Status.REJECTED
            message = "Commentaire rejeté."
        comment.save(update_fields=["status"])
        messages.success(request, message)
        return redirect("moderation-comments")


class AdvertisementListView(ListView):
    model = Advertisement
    template_name = "ads/ad_list.html"
    context_object_name = "ads"

    def get_queryset(self):
        return Advertisement.objects.filter(status=Advertisement.Status.APPROVED)


class AdvertisementCreateView(CreateView):
    model = Advertisement
    form_class = AdvertisementForm
    template_name = "ads/ad_form.html"
    success_url = reverse_lazy("ad-list")

    def form_valid(self, form):
        form.instance.status = Advertisement.Status.PENDING
        messages.info(
            self.request,
            "Votre publicité a été soumise et sera publiée après validation."
        )
        return super().form_valid(form)


class AdvertisementModerationListView(AnimateurRequiredMixin, ListView):
    model = Advertisement
    template_name = "ads/moderation_ads.html"
    context_object_name = "ads"

    def get_queryset(self):
        return Advertisement.objects.filter(status=Advertisement.Status.PENDING)


class AdvertisementModerationActionView(AnimateurRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        ad = get_object_or_404(Advertisement, pk=kwargs["pk"])
        action = kwargs["action"]
        if action == "approve":
            ad.status = Advertisement.Status.APPROVED
            messages.success(request, "Publicité validée.")
        else:
            ad.status = Advertisement.Status.REJECTED
            messages.success(request, "Publicité rejetée.")
        ad.save(update_fields=["status"])
        return redirect("moderation-ads")
