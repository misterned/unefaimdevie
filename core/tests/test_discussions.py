from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from core.discussions import fils_de_discussion
from core.models import Comment, Post
from core.tests.helpers import cat

pytestmark = pytest.mark.django_db
VALIDE, REJETE = Comment.Status.APPROVED, Comment.Status.REJECTED


@pytest.fixture
def article():
    auteur = get_user_model().objects.create_superuser("auteur", password="x")
    return Post.objects.create(title="Le port", slug="le-port", author=auteur, body="<p>x</p>",
                               category=cat("Mer"), status=Post.Status.PUBLISHED)


def commenter(article, nom, minute, parent=None, status=VALIDE):
    c = Comment.objects.create(post=article, author_name=nom, content=f"texte de {nom}",
                               parent=parent, status=status)
    Comment.objects.filter(pk=c.pk).update(
        created_at=timezone.now() - timedelta(days=1) + timedelta(minutes=minute))
    return c


def resume(article):
    return [
        (f["depart"] and f["depart"].author_name,
         [(r["commentaire"].author_name, r["en_reponse_a"]) for r in f["reponses"]])
        for f in fils_de_discussion(article)
    ]


def test_ordre_des_fils_et_des_reponses(article):
    ancien = commenter(article, "Ancien", 0)
    commenter(article, "Recent", 1)
    marie = commenter(article, "Marie", 2, ancien)
    commenter(article, "Jean", 3, marie)
    commenter(article, "Paul", 4, ancien)
    commenter(article, "EnAttente", 5, ancien, Comment.Status.PENDING)
    assert resume(article) == [
        ("Recent", []),
        ("Ancien", [("Marie", None), ("Jean", "Marie"), ("Paul", None)]),
    ]


@pytest.mark.parametrize("supprime", [True, False])
def test_depart_retire_garde_ses_reponses(client, article, supprime):
    depart = commenter(article, "Depart", 0)
    commenter(article, "Marie", 1, depart)
    commenter(article, "Jean", 2, depart)
    if supprime:
        depart.delete()
    else:
        Comment.objects.filter(pk=depart.pk).update(status=REJETE)
    assert resume(article) == [(None, [("Marie", None), ("Jean", None)])]
    page = client.get(article.get_absolute_url()).content.decode()
    assert "Commentaire retiré" in page and "texte de Depart" not in page


def test_reponse_retiree_au_milieu_du_fil(article):
    depart = commenter(article, "Depart", 0)
    marie = commenter(article, "Marie", 1, depart, REJETE)
    commenter(article, "Jean", 2, marie)
    assert resume(article) == [("Depart", [("Jean", "un commentaire retiré")])]


def test_commentaire_retire_sans_reponse_disparait(article):
    commenter(article, "Depart", 0, status=REJETE)
    assert resume(article) == []


def test_repondre_puis_valider(client, article, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.NOTIFICATION_ADMIN_EMAIL = "admin@example.com"
    depart = commenter(article, "Marie", 0)
    url = reverse("post-comment-reply", args=[article.pk, depart.pk])
    assert url in client.get(article.get_absolute_url()).content.decode()
    formulaire = client.get(url).content.decode()
    assert "Répondre à Marie" in formulaire and "noindex" in formulaire

    client.post(url, {"author_name": "Jean", "content": "Je réponds"})
    reponse = Comment.objects.get(author_name="Jean")
    assert reponse.parent_id == depart.pk and reponse.status == Comment.Status.PENDING
    assert "En réponse à Marie" in mail.outbox[0].body
    assert resume(article) == [("Marie", [])]

    client.force_login(article.author)
    assert "En réponse à Marie" in client.get(reverse("moderation-comments")).content.decode()
    client.post(reverse("moderation-comment-action", args=[reponse.pk, "approve"]))
    assert resume(article) == [("Marie", [("Jean", None)])]


def test_repondre_refuse_si_non_valide_ou_autre_article(client, article):
    autre = Post.objects.create(title="B", slug="b", author=article.author, body="x",
                                category=article.category, status=Post.Status.PUBLISHED)
    attente = commenter(article, "Marie", 0, status=Comment.Status.PENDING)
    valide = commenter(article, "Jean", 1)
    for post, parent in [(article, attente), (autre, valide)]:
        assert client.get(
            reverse("post-comment-reply", args=[post.pk, parent.pk])).status_code == 404


def test_moderation_et_admin_si_le_parent_est_supprime(client, article):
    depart = commenter(article, "Marie", 0)
    reponse = commenter(article, "Jean", 1, depart, Comment.Status.PENDING)
    client.force_login(article.author)
    r = client.post(reverse("admin:core_comment_delete", args=[depart.pk]), {"post": "yes"})
    assert r.status_code == 302
    page = client.get(reverse("moderation-comments")).content.decode()
    assert "En réponse à un commentaire retiré" in page
    fiche = reverse("admin:core_comment_change", args=[reponse.pk])
    assert client.get(fiche).status_code == 200
    client.post(fiche, {"post": article.pk, "author_name": "Jean", "content": "ok",
                        "status": VALIDE})
    reponse.refresh_from_db()
    assert reponse.status == VALIDE and reponse.parent_id == depart.pk


def test_supprimer_un_article_supprime_ses_fils(article):
    commenter(article, "Jean", 1, commenter(article, "Marie", 0))
    article.delete()
    assert not Comment.objects.exists()
