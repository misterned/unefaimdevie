from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from core.models import Post
from core.models_email import EmailSubscriber, NewsletterEnvoi
from core.newsletter import (
    article_depuis_post,
    construire_newsletter,
    creneau_de_la_semaine,
    email_du_jeton,
    envoyer_newsletter,
    lien_desinscription,
)
from core.summarize import Resume
from core.tests.helpers import cat

PARIS = ZoneInfo("Europe/Paris")
MERCREDI = datetime(2026, 12, 2, 10, 0, tzinfo=PARIS)
SAMEDI = datetime(2026, 12, 5, 9, 0, tzinfo=PARIS)

ARTICLE = {
    "titre": "Gogo & <la bouée>",
    "url": "https://unefaimdevie.fr/post/84/",
    "image_url": "https://exemple.blob.core.windows.net/media/gogo.png",
    "categorie": "Gogo",
    "body": "<p>Début de l'article. Suite.</p>",
    "resume": "Résumé <b>gras</b> ?",
}


@pytest.fixture
def boite(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"


@pytest.fixture
def ia(monkeypatch):
    """Remplace l'appel à Claude : chaque résumé rédigé est compté."""
    appels = []

    def faux(titre, body, client=None):
        appels.append(titre)
        return Resume(f"Résumé IA de {titre}.", 1000, 80)

    monkeypatch.setattr("core.newsletter.resumer_article", faux)
    return appels


def _post(titre, status=Post.Status.PUBLISHED, **kwargs):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    return Post.objects.create(title=titre, slug=titre.lower().replace(" ", "-"), author=auteur,
                               body=f"<p>Texte de {titre}.</p>", category=cat("Mer"),
                               status=status, **kwargs)


# ------------------------------------------------------------------ gabarit

@pytest.mark.django_db
def test_gabarit_echappe_le_html_et_contient_les_liens():
    sujet, texte, html = construire_newsletter([ARTICLE], "https://x/desinscription/abc/")

    assert sujet == "Cette semaine au Croisic : Gogo & <la bouée>"
    assert "Gogo &amp; &lt;la bouée&gt;" in html and "<la bouée>" not in html
    assert "&lt;b&gt;gras&lt;/b&gt;" in html
    assert 'href="https://unefaimdevie.fr/post/84/"' in html and ARTICLE["image_url"] in html
    assert "https://x/desinscription/abc/" in html
    assert "Gogo & <la bouée>" in texte
    assert "Lire l'article : https://unefaimdevie.fr/post/84/" in texte


@pytest.mark.django_db
def test_gabarit_plusieurs_articles_et_extrait_si_pas_de_resume():
    autre = {**ARTICLE, "titre": "Le marché", "resume": "", "image_url": ""}
    sujet, _, html = construire_newsletter([ARTICLE, autre, {**autre, "titre": "La plage"}])
    assert sujet.endswith("et 2 autres articles")
    assert "3 nouveaux articles" in html
    assert "Début de l&#x27;article." in html  # extrait automatique pour l'article sans résumé


# ------------------------------------------------------------------ désinscription

def test_jeton_de_desinscription():
    lien = lien_desinscription("a@example.com")
    jeton = lien.rstrip("/").rsplit("/", 1)[1]
    assert email_du_jeton(jeton) == "a@example.com"
    assert email_du_jeton(jeton[:-2] + "xx") is None


@pytest.mark.django_db
def test_desinscription_en_un_clic(client):
    EmailSubscriber.objects.create(email="a@example.com")
    lien = lien_desinscription("a@example.com").removeprefix("https://unefaimdevie.fr")

    page = client.get(lien)
    assert page.status_code == 200 and "a@example.com" in page.content.decode()
    assert EmailSubscriber.objects.get().subscribed  # un simple affichage ne désinscrit pas

    assert client.post(lien).status_code == 200
    assert not EmailSubscriber.objects.get().subscribed


@pytest.mark.django_db
def test_desinscription_un_clic_depuis_la_messagerie(client):
    EmailSubscriber.objects.create(email="a@example.com")
    lien = lien_desinscription("a@example.com").removeprefix("https://unefaimdevie.fr")
    reponse = client.post(lien, {"List-Unsubscribe": "One-Click"})
    assert reponse.status_code == 200
    assert not EmailSubscriber.objects.get().subscribed


@pytest.mark.django_db
def test_desinscription_jeton_invalide(client):
    assert client.get("/email/desinscription/faux-jeton/").status_code == 400


# ------------------------------------------------------------------ envoi hebdomadaire

def test_creneau_vendredi_18h_par_defaut(monkeypatch):
    monkeypatch.delenv("NEWSLETTER_JOUR", raising=False)
    monkeypatch.delenv("NEWSLETTER_HEURE", raising=False)
    assert creneau_de_la_semaine(MERCREDI) == datetime(2026, 12, 4, 18, 0, tzinfo=PARIS)
    monkeypatch.setenv("NEWSLETTER_JOUR", "0")
    monkeypatch.setenv("NEWSLETTER_HEURE", "8")
    assert creneau_de_la_semaine(SAMEDI) == datetime(2026, 11, 30, 8, 0, tzinfo=PARIS)


@pytest.mark.django_db
def test_rien_avant_le_creneau(boite, ia):
    _post("Le port")
    EmailSubscriber.objects.create(email="a@example.com")
    assert "Pas encore" in envoyer_newsletter(MERCREDI)
    assert not mail.outbox and not NewsletterEnvoi.objects.exists()


@pytest.mark.django_db
def test_envoi_hebdomadaire_une_seule_fois(boite, ia):
    deja = _post("Ancien")
    Post.objects.filter(pk=deja.pk).update(newsletter_envoyee_le=MERCREDI)
    _post("Brouillon", status=Post.Status.DRAFT)
    manuel = _post("Le port", resume="Mon résumé à moi.")
    _post("La plage")
    EmailSubscriber.objects.create(email="a@example.com")
    EmailSubscriber.objects.create(email="b@example.com")
    EmailSubscriber.objects.create(email="c@example.com", subscribed=False)

    message = envoyer_newsletter(SAMEDI)

    assert "2 article(s) envoyé(s) à 2/2 abonné(s)" in message
    assert sorted(m.to[0] for m in mail.outbox) == ["a@example.com", "b@example.com"]
    email = mail.outbox[0]
    assert len(email.to) == 1 and not email.cc and not email.bcc
    html = email.alternatives[0][0]
    assert "Mon résumé à moi." in html and "Résumé IA de La plage." in html
    assert "Ancien" not in html and "Brouillon" not in html
    assert email.extra_headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    jeton = email.extra_headers["List-Unsubscribe"].strip("<>/").rsplit("/", 1)[1]
    assert email_du_jeton(jeton) == email.to[0]

    assert ia == ["La plage"]  # le résumé écrit à la main n'est pas remplacé
    assert Post.objects.get(title="La plage").resume == "Résumé IA de La plage."
    manuel.refresh_from_db()
    assert manuel.newsletter_envoyee_le is not None
    envoi = NewsletterEnvoi.objects.get()
    assert (envoi.creneau, envoi.nb_articles, envoi.nb_destinataires) == ("2026-S49", 2, 2)

    # Deuxième passage la même semaine (ex. redémarrage du serveur) : rien ne repart.
    _post("Publié après l'envoi")
    assert "déjà envoyée" in envoyer_newsletter(SAMEDI.replace(hour=20))
    assert len(mail.outbox) == 2


@pytest.mark.django_db
def test_semaine_sans_article(boite, ia):
    EmailSubscriber.objects.create(email="a@example.com")
    assert "aucun nouvel article" in envoyer_newsletter(SAMEDI)
    assert not mail.outbox
    assert NewsletterEnvoi.objects.filter(creneau="2026-S49").exists()


@pytest.mark.django_db
def test_envoi_force(boite, ia):
    _post("Le port")
    EmailSubscriber.objects.create(email="a@example.com")
    assert "1 article(s)" in envoyer_newsletter(MERCREDI, forcer=True)
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_sans_ia_l_extrait_est_utilise(boite, monkeypatch):
    monkeypatch.setattr("core.newsletter.resumer_article", lambda *a, **k: None)
    _post("Le port")
    EmailSubscriber.objects.create(email="a@example.com")
    envoyer_newsletter(SAMEDI)
    assert "Texte de Le port." in mail.outbox[0].alternatives[0][0]
    assert Post.objects.get().resume == ""  # rien d'enregistré : l'IA réessaiera plus tard


@pytest.mark.django_db
def test_publier_n_envoie_plus_d_email_immediat(boite, admin_client):
    EmailSubscriber.objects.create(email="a@example.com")
    post = _post("Brouillon", status=Post.Status.DRAFT)
    admin_client.post(f"/post/{post.pk}/edit/", {
        "title": "Brouillon", "slug": "brouillon", "body": "<p>x</p>",
        "category": post.category_id, "status": Post.Status.PUBLISHED,
    })
    post.refresh_from_db()
    assert post.status == Post.Status.PUBLISHED and not mail.outbox


@pytest.mark.django_db
def test_article_depuis_post():
    post = _post("Le port")
    article = article_depuis_post(post)
    assert article["url"] == f"https://unefaimdevie.fr{post.get_absolute_url()}"
    assert article["categorie"] == "Mer" and article["image_url"] == ""


@pytest.mark.django_db
def test_migration_marque_les_articles_deja_publies():
    from importlib import import_module

    from django.apps import apps

    migration = import_module("core.migrations.0007_newsletter_hebdo")
    publie = _post("Publié")
    brouillon = _post("Brouillon", status=Post.Status.DRAFT)
    migration.marquer_deja_publies(apps, None)
    publie.refresh_from_db()
    brouillon.refresh_from_db()
    assert publie.newsletter_envoyee_le is not None and brouillon.newsletter_envoyee_le is None
