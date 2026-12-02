"""
Résumé d'article pour la newsletter, généré par Claude (API Anthropic).

Sans clé API ou en cas d'erreur, `resumer_article` renvoie None et l'appelant
utilise `extrait_article` (premières phrases de l'article) : la newsletter part
toujours.
"""
import html
import logging
import os
import re
from dataclasses import dataclass

from django.utils.html import strip_tags

logger = logging.getLogger(__name__)

MODELE = "claude-opus-5-5"
# Tarifs Claude Opus 5.5, en dollars par million de tokens (pour l'estimation affichée).
PRIX_ENTREE, PRIX_SORTIE = 4.00, 20.00

CONSIGNE = """Tu rédiges le résumé d'un article du webzine « Une faim de vie au Croisic », \
un média local et associatif du Croisic (Loire-Atlantique). Ce résumé est placé dans \
l'email envoyé aux abonnés pour leur donner envie de lire l'article.

Règles :
- 2 à 4 phrases, environ 60 mots, en français.
- Ton chaleureux et simple, comme un voisin qui raconte la nouvelle ; pas de style publicitaire.
- N'invente rien : uniquement des informations présentes dans l'article (noms, dates, lieux exacts).
- Ne répète pas le titre, pas de formule d'appel ni de conclusion du type « À lire ! ».
- Texte brut uniquement : ni Markdown, ni guillemets autour du résumé, ni emoji.
Réponds seulement avec le résumé."""


@dataclass
class Resume:
    texte: str
    tokens_entree: int = 0
    tokens_sortie: int = 0

    @property
    def cout_dollars(self):
        return (self.tokens_entree * PRIX_ENTREE + self.tokens_sortie * PRIX_SORTIE) / 1_000_000


def texte_article(body_html):
    """Texte lisible d'un corps HTML (paragraphes séparés par des lignes vides)."""
    body = re.sub(r"(?i)<br\s*/?>", "\n", body_html or "")
    body = re.sub(r"(?i)</?(p|h[1-6]|li|blockquote|div)(\s[^>]*)?>", "\n\n", body)
    texte = html.unescape(strip_tags(body))
    lignes = [re.sub(r"[ \t\xa0]+", " ", ligne).strip() for ligne in texte.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()


def extrait_article(body_html, longueur=300):
    """Repli sans IA : début de l'article, coupé proprement en fin de phrase ou de mot."""
    texte = " ".join(texte_article(body_html).split())
    if len(texte) <= longueur:
        return texte
    coupe = texte[:longueur]
    fin_phrase = max(coupe.rfind(". "), coupe.rfind("! "), coupe.rfind("? "))
    if fin_phrase > longueur // 2:
        return coupe[: fin_phrase + 1]
    return coupe.rsplit(" ", 1)[0] + "…"


def resumer_article(titre, body_html, client=None):
    """Renvoie un `Resume` généré par Claude, ou None (pas de clé, erreur, refus)."""
    texte = texte_article(body_html)
    if not texte:
        return None
    import anthropic

    if client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            logger.info("ANTHROPIC_API_KEY absente : résumé IA désactivé.")
            return None
        client = anthropic.Anthropic(timeout=60.0)

    try:
        reponse = client.beta.messages.create(
            model=MODELE,
            max_tokens=16000,
            output_config={"effort": "low"},
            system=CONSIGNE,
            messages=[{"role": "user", "content": f"Titre : {titre}\n\nArticle :\n{texte}"}],
            # En cas de refus du modèle, l'API relance automatiquement sur un modèle de repli.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        logger.error("Clé ANTHROPIC_API_KEY refusée : résumé IA ignoré.")
        return None
    except anthropic.RateLimitError:
        logger.warning("API Claude saturée (429) : résumé IA ignoré.")
        return None
    except anthropic.APIStatusError as e:
        logger.error("Erreur API Claude %s : %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError as e:
        logger.error("API Claude injoignable : %s", e)
        return None

    if reponse.stop_reason != "end_turn":
        logger.warning("Résumé IA non utilisé (stop_reason=%s).", reponse.stop_reason)
        return None
    resume = "".join(b.text for b in reponse.content if b.type == "text").strip()
    if not resume:
        return None
    return Resume(resume, reponse.usage.input_tokens, reponse.usage.output_tokens)
