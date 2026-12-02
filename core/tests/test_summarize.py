from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from core.summarize import CONSIGNE, MODELE, extrait_article, resumer_article, texte_article

BODY = "<p>Le 27 novembre, &laquo; conférence &raquo; salle Jeanne d'Arc.</p><p>Gogo était là.</p>"


class FauxClient:
    """Imite client.beta.messages.create et garde la requête envoyée."""

    def __init__(self, reponse=None, erreur=None):
        self.requete, self._reponse, self._erreur = None, reponse, erreur
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requete = kwargs
        if self._erreur:
            raise self._erreur
        return self._reponse


def _reponse(texte="Un résumé.", stop="end_turn"):
    return SimpleNamespace(
        stop_reason=stop,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=texte),
        ],
        usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
    )


def test_texte_article_garde_les_paragraphes_et_decode_les_entites():
    attendu = "Le 27 novembre, « conférence » salle Jeanne d'Arc.\n\nGogo était là."
    assert texte_article(BODY) == attendu


def test_extrait_coupe_en_fin_de_phrase():
    body = "<p>" + "Phrase courte. " * 40 + "</p>"
    extrait = extrait_article(body, longueur=100)
    assert extrait.endswith(".") and len(extrait) <= 100


def test_resume_envoie_l_article_entier_et_lit_le_texte():
    client = FauxClient(_reponse("  Gogo assiste à une conférence.  "))
    resume = resumer_article("Le Croisic en bouée", BODY, client=client)

    assert resume.texte == "Gogo assiste à une conférence."
    assert resume.cout_dollars == pytest.approx((1000 * 4 + 100 * 20) / 1e6)
    req = client.requete
    assert req["model"] == MODELE and req["system"] == CONSIGNE
    assert "thinking" not in req and req["fallbacks"] == "default"
    contenu = req["messages"][0]["content"]
    assert "Le Croisic en bouée" in contenu and "Gogo était là." in contenu and "<p>" not in contenu


def test_resume_none_sans_cle(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert resumer_article("Titre", BODY) is None


def test_resume_none_si_refus():
    assert resumer_article("Titre", BODY, client=FauxClient(_reponse(stop="refusal"))) is None


def test_resume_none_si_erreur_api():
    requete = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    erreur = anthropic.APIConnectionError(request=requete)
    assert resumer_article("Titre", BODY, client=FauxClient(erreur=erreur)) is None


def test_resume_none_si_article_vide():
    assert resumer_article("Titre", "<p> </p>", client=FauxClient(_reponse())) is None
