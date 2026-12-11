"""Textes de présentation des rubriques et catégories (référencement sur « Le Croisic »).

Ne remplit que les présentations encore vides : un texte retouché dans l'admin est gardé.
"""
from django.db import migrations

RUBRIQUES = {
    "Vie locale": (
        "La vie au Croisic, côté quotidien : la météo qui décoiffe, les travaux qui font "
        "trembler le Pré-Brûlé, la santé, le sport et les oiseaux du Traict. Les nouvelles "
        "de la presqu'île, racontées avec humour."
    ),
    "Culture": (
        "Cinéma, lecture, peinture, musique et conférences au Croisic. Et l'histoire de la "
        "cité, du sel à la Muse bretonne, sans oublier les bêtises du Gogo."
    ),
    "Mer": (
        "Le Croisic côté mer : la pêche et la criée, le port et ses bateaux, la voile et le "
        "Traict. Des histoires d'écume, de goélands et de marins."
    ),
}

CATEGORIES = {
    "Faune": (
        "Les oiseaux et animaux du Croisic : sterne caugek, tournepierre à collier, aigrette "
        "garzette, grand cormoran, goéland marin… Portraits des habitants à plumes du Traict, "
        "de la côte et du golf."
    ),
    "Histoire": (
        "L'histoire du Croisic racontée autrement : le sel, les Croisicais d'autrefois, le "
        "feuilleton de la Muse bretonne et les petits secrets de la presqu'île."
    ),
    "Gogo": (
        "Les aventures du Gogo au Croisic : godille, golf de la Pointe, éclipse, Mont-Esprit, "
        "Noël… Les bêtises d'un personnage qui ne fait jamais rien comme tout le monde."
    ),
    "Cinéma": (
        "Le cinéma au Croisic : les critiques de films du Gogo, le festival du film et les "
        "séances qui font parler sur la presqu'île."
    ),
    "Travaux": (
        "Les travaux au Croisic vus de près : rues refaites, jetée fermée, gros tuyaux et "
        "sous-sol du Pré-Brûlé. Ce qui se passe sous nos pieds, et pourquoi."
    ),
    "Pêche": (
        "La pêche au Croisic : le port et sa criée, le Traict, les pêcheurs et leurs prises, "
        "saison après saison."
    ),
    "Lecture": (
        "Livres, auteurs et rencontres littéraires au Croisic, des Cerfs-Volants aux bords "
        "de l'océan."
    ),
    "Météo": (
        "Coups de vent, chaleur et tempêtes : la météo du Croisic racontée par ceux qui la "
        "subissent."
    ),
    "Sport": "Courses sous le soleil, flèches et compétitions : le sport au Croisic.",
    "Voile": (
        "Voile, carénage et concours photo au Croisic : la vie des bateaux et de ceux qui "
        "les mènent."
    ),
    "Peinture": (
        "La peinture au Croisic : artistes, expositions et paysages de la presqu'île, du "
        "Tréhic à la côte sauvage."
    ),
    "Sculpture": "La sculpture au Croisic : œuvres et artistes qui peuplent la cité.",
    "Musique": "La musique au Croisic : concerts, swing et festivals sur la presqu'île.",
    "Conférence": (
        "Conférences et rencontres au Croisic : des invités passionnés, des idées à emporter."
    ),
    "Santé": (
        "La santé au Croisic : médecins, soins et services pour les habitants de la "
        "presqu'île."
    ),
    "Mer": (
        "L'océan autour du Croisic : marées, tempêtes, nuits agitées et histoires de large."
    ),
}


def remplir(apps, schema_editor):
    for modele, textes in (("Rubrique", RUBRIQUES), ("Categorie", CATEGORIES)):
        Modele = apps.get_model("core", modele)
        for nom, texte in textes.items():
            Modele.objects.filter(nom=nom, presentation="").update(presentation=texte)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0009_presentation_rubriques"),
    ]

    operations = [
        migrations.RunPython(remplir, migrations.RunPython.noop),
    ]
