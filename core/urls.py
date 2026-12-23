from django.urls import path

from .urls_email import urlpatterns as email_urlpatterns
from .views import (
    AdvertisementCreateView,
    AdvertisementListView,
    AdvertisementModerationActionView,
    AdvertisementModerationListView,
    AvisArretView,
    CarteClicView,
    CarteView,
    CommentCreateView,
    CommentModerationActionView,
    CommentModerationListView,
    PostCreateView,
    PostDetailView,
    PostListView,
    PostUpdateView,
)
from .views_editor import EditorImageUploadView
from .views_jeu import JeuView

urlpatterns = [
    path("editeur/image/", EditorImageUploadView.as_view(), name="editor-image-upload"),
    path("carte/", CarteView.as_view(), name="carte"),
    path("carte/clic/", CarteClicView.as_view(), name="carte-clic"),
    path("commentaires/avis/<str:jeton>/", AvisArretView.as_view(), name="avis-arret"),
    path("jeu/<slug:slug>/", JeuView.as_view(), name="jeu"),
    path("posts/", PostListView.as_view(), name="post-list"),
    path("post/create/", PostCreateView.as_view(), name="post-create"),
    path("post/<int:pk>/", PostDetailView.as_view(), name="post-detail-court"),
    path("post/<int:pk>/edit/", PostUpdateView.as_view(), name="post-update"),
    path("post/<int:pk>/comment/", CommentCreateView.as_view(), name="post-comment"),
    path(
        "post/<int:pk>/comment/<int:parent_pk>/",
        CommentCreateView.as_view(),
        name="post-comment-reply",
    ),
    path("moderation/comments/", CommentModerationListView.as_view(), name="moderation-comments"),
    path(
        "moderation/comments/<int:pk>/<str:action>/",
        CommentModerationActionView.as_view(),
        name="moderation-comment-action",
    ),
    path("ads/", AdvertisementListView.as_view(), name="ad-list"),
    path("ads/submit/", AdvertisementCreateView.as_view(), name="ad-submit"),
    path("moderation/ads/", AdvertisementModerationListView.as_view(), name="moderation-ads"),
    path(
        "moderation/ads/<int:pk>/<str:action>/",
        AdvertisementModerationActionView.as_view(),
        name="moderation-ad-action",
    ),
    # En dernier : /post/<pk>/edit/ et /post/<pk>/comment/ doivent passer avant.
    path("post/<int:pk>/<str:slug>/", PostDetailView.as_view(), name="post-detail"),
    # Lien abîmé, p. ex. « …/partie-2/👇 » collé sur Facebook : redirigé vers l'article.
    path("post/<int:pk>/<str:slug>/<path:reste>", PostDetailView.as_view()),
]
urlpatterns += email_urlpatterns
