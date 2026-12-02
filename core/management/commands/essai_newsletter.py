"""
Banc d'essai de la newsletter : rédige les résumés IA et un aperçu de la lettre
hebdomadaire pour quelques articles, SANS rien envoyer aux abonnés ni modifier la base.

Exemples :
    python manage.py essai_newsletter --derniers 5
    python manage.py essai_newsletter --ids 86 85
    python manage.py essai_newsletter --local --derniers 3
    python manage.py essai_newsletter --ids 86 --envoyer-a moi@exemple.fr
"""
import html
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.newsletter import article_depuis_post, construire_newsletter, envoyer_essai
from core.summarize import extrait_article, resumer_article

VIDES = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
         "source", "track", "wbr"}


class _Extracteur(HTMLParser):
    """Récupère le contenu HTML des éléments portant certaines classes CSS."""

    def __init__(self, classes):
        super().__init__(convert_charrefs=False)
        self.classes = set(classes)
        self.resultats = {}
        self.images = []
        self._pile = []  # [classe, profondeur, morceaux]

    def _classe(self, attrs):
        for nom in (dict(attrs).get("class") or "").split():
            if nom in self.classes and nom not in self.resultats:
                return nom
        return None

    def handle_starttag(self, tag, attrs):
        if tag == "img" and any(c[0] == "lo-article__hero" for c in self._pile):
            self.images.append(dict(attrs).get("src", ""))
        for entree in self._pile:
            entree[2].append(self.get_starttag_text())
            if tag not in VIDES:
                entree[1] += 1
        classe = self._classe(attrs)
        if classe and tag not in VIDES:
            self._pile.append([classe, 0, []])

    def handle_endtag(self, tag):
        if tag in VIDES:
            return
        for entree in list(self._pile):
            if entree[1] == 0:
                self._pile.remove(entree)
                self.resultats[entree[0]] = "".join(entree[2]).strip()
            else:
                entree[1] -= 1
                entree[2].append(f"</{tag}>")

    def _texte(self, morceau):
        for entree in self._pile:
            entree[2].append(morceau)

    def handle_data(self, data):
        self._texte(data)

    def handle_entityref(self, name):
        self._texte(f"&{name};")

    def handle_charref(self, name):
        self._texte(f"&#{name};")


def _telecharger(url):
    requete = urllib.request.Request(url, headers={"User-Agent": "essai-newsletter"})
    with urllib.request.urlopen(requete, timeout=30) as reponse:
        return reponse.read().decode("utf-8")


def _texte_brut(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment or "")).strip()


def article_du_site(post_id):
    url = f"{settings.SITE_URL}/post/{post_id}/"
    parseur = _Extracteur(["lo-article__title", "lo-article__cat", "lo-article__body",
                           "lo-article__hero"])
    parseur.feed(_telecharger(url))
    if "lo-article__body" not in parseur.resultats:
        raise CommandError(f"Article {post_id} introuvable ou illisible ({url}).")
    image = parseur.images[0] if parseur.images else ""
    return {
        "id": post_id,
        "titre": _texte_brut(parseur.resultats.get("lo-article__title")),
        "url": url,
        "image_url": f"{settings.SITE_URL}{image}" if image.startswith("/") else image,
        "categorie": _texte_brut(parseur.resultats.get("lo-article__cat")),
        "body": parseur.resultats["lo-article__body"],
    }


def derniers_ids_du_site(nombre):
    ids = []
    for post_id in re.findall(r'href="/post/(\d+)/"', _telecharger(f"{settings.SITE_URL}/posts/")):
        if post_id not in ids:
            ids.append(post_id)
    return ids[:nombre]


class Command(BaseCommand):
    help = "Essai de la newsletter (résumé IA + aperçu HTML), sans envoi aux abonnés."

    def add_arguments(self, parser):
        parser.add_argument("--ids", nargs="+", help="Numéros des articles (ex. 86 85).")
        parser.add_argument("--derniers", type=int, default=0,
                            help="Prendre les N derniers articles publiés.")
        parser.add_argument("--local", action="store_true",
                            help="Lire les articles dans la base locale au lieu du site.")
        parser.add_argument("--dossier", default="apercus_newsletter",
                            help="Dossier de l'aperçu HTML (défaut : apercus_newsletter).")
        parser.add_argument("--envoyer-a", dest="envoyer_a",
                            help="Envoyer aussi la lettre de test à cette adresse (une seule).")

    def handle(self, *args, **options):
        # Console Windows : remplacer les caractères non affichables au lieu de planter.
        for flux in (sys.stdout, sys.stderr):
            if hasattr(flux, "reconfigure"):
                flux.reconfigure(errors="replace")
        articles = self._articles(options)
        if not articles:
            raise CommandError("Aucun article : indiquer --ids ou --derniers N.")

        cout_total = 0.0
        for article in articles:
            self.stdout.write(self.style.MIGRATE_HEADING(f"\n#{article['id']} {article['titre']}"))
            if article.get("resume"):
                self.stdout.write(f"(résumé écrit à la main) {article['resume']}")
                continue
            resume = resumer_article(article["titre"], article["body"])
            if resume:
                article["resume"] = resume.texte
                cout_total += resume.cout_dollars
                self.stdout.write(resume.texte)
                self.stdout.write(self.style.HTTP_INFO(
                    f"{resume.tokens_entree} tokens lus, {resume.tokens_sortie} écrits, "
                    f"~{resume.cout_dollars:.4f} $"))
            else:
                article["resume"] = extrait_article(article["body"])
                self.stdout.write(self.style.WARNING(
                    "Pas de résumé IA : extrait du début de l'article."))
                self.stdout.write(article["resume"])

        _, _, corps_html = construire_newsletter(articles)
        dossier = Path(options["dossier"])
        dossier.mkdir(parents=True, exist_ok=True)
        fichier = dossier / "newsletter.html"
        fichier.write_text(corps_html, encoding="utf-8")

        if options["envoyer_a"]:
            envoyer_essai(options["envoyer_a"], articles)
            envoye = f"Lettre de test envoyée à {options['envoyer_a']}"
            self.stdout.write(self.style.SUCCESS(envoye))

        self.stdout.write(self.style.SUCCESS(
            f"\nAperçu de la newsletter : {fichier.resolve()}"
            + (f" — coût total estimé : ~{cout_total:.4f} $." if cout_total else "")
        ))

    def _articles(self, options):
        if options["local"]:
            from core.models import Post

            posts = Post.objects.filter(status=Post.Status.PUBLISHED).select_related("category")
            posts = posts.filter(pk__in=options["ids"]) if options["ids"] else posts.order_by(
                "-created_at")[: options["derniers"] or 3]
            return [{"id": p.pk, **article_depuis_post(p)} for p in posts]
        ids = options["ids"] or derniers_ids_du_site(options["derniers"])
        return [article_du_site(i) for i in ids]
