"""
Commentaires d'un article organisés en fils de discussion.

Un fil = un commentaire de départ et toutes ses réponses, sur un seul niveau de retrait.
Les fils vont du plus récent au plus ancien ; dans un fil, les réponses vont de la plus
ancienne à la plus récente. Un commentaire retiré (rejeté ou supprimé) garde sa place
tant qu'une réponse visible en dépend.
"""
from .models import Comment


def fils_de_discussion(post):
    """Renvoie [{"depart": Comment | None, "reponses": [{"commentaire", "en_reponse_a"}]}].

    `depart` vaut None si le commentaire de départ a été retiré. `en_reponse_a` n'est
    renseigné que si la réponse vise une autre réponse du fil.
    """
    tous = {
        c.pk: c for c in post.comments.select_related("author").order_by("created_at", "pk")
    }
    visibles = {pk: c for pk, c in tous.items() if c.status == Comment.Status.APPROVED}

    fils = {}
    for commentaire in visibles.values():
        racine_id = _racine(commentaire, tous)
        fil = fils.setdefault(
            racine_id, {"depart": visibles.get(racine_id), "reponses": []}
        )
        if commentaire.pk == racine_id:
            continue
        vise = None
        if commentaire.parent_id != racine_id:
            parent = visibles.get(commentaire.parent_id)
            vise = parent.display_author if parent else "un commentaire retiré"
        fil["reponses"].append({"commentaire": commentaire, "en_reponse_a": vise})

    def date_du_fil(element):
        racine_id, fil = element
        # Départ supprimé de la base : sa date est perdue, on prend celle de la 1re réponse.
        depart = tous.get(racine_id) or fil["reponses"][0]["commentaire"]
        return depart.created_at, racine_id

    return [fil for _, fil in sorted(fils.items(), key=date_du_fil, reverse=True)]


def _racine(commentaire, tous):
    """Identifiant du commentaire de départ (éventuellement supprimé de la base)."""
    vus = set()
    while commentaire.parent_id and commentaire.pk not in vus:
        vus.add(commentaire.pk)
        parent = tous.get(commentaire.parent_id)
        if parent is None:
            return commentaire.parent_id
        commentaire = parent
    return commentaire.pk
