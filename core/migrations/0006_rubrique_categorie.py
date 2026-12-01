"""
Catégories gérées depuis l'admin : crée Rubrique et Categorie, puis convertit
Post.category (texte libre) en clé étrangère vers Categorie, sans perte de données.
"""
import django.db.models.deletion
from django.db import migrations, models

# Contenu du dictionnaire GROUPS qui était écrit en dur dans core/views.py
RUBRIQUES = [
    ("Vie locale", "vie-locale", ["Météo", "Travaux", "Santé", "Conseil municipal", "Sport", "Faune"]),
    ("Culture", "culture", ["Peinture", "Sculpture", "Lecture", "Cinéma", "Histoire", "Théâtre",
                            "Conférence", "Musique", "SNSM", "Gogo"]),
    ("Mer", "mer", ["Voile", "Pêche", "Chantier naval"]),
]


def text_to_fk(apps, schema_editor):
    Rubrique = apps.get_model("core", "Rubrique")
    Categorie = apps.get_model("core", "Categorie")
    Post = apps.get_model("core", "Post")

    for r_ordre, (nom, slug, categories) in enumerate(RUBRIQUES, start=1):
        rubrique, _ = Rubrique.objects.get_or_create(
            slug=slug, defaults={"nom": nom, "ordre": r_ordre}
        )
        for c_ordre, cat in enumerate(categories, start=1):
            Categorie.objects.get_or_create(
                nom=cat, defaults={"rubrique": rubrique, "ordre": c_ordre}
            )

    for post in Post.objects.all():
        texte = (post.category_old or "").strip()
        if not texte:
            continue
        categorie = Categorie.objects.filter(nom__iexact=texte).first()
        if categorie is None:
            categorie = Categorie.objects.create(nom=texte)  # sans rubrique, à classer dans l'admin
        post.category = categorie
        post.save(update_fields=["category"])


def fk_to_text(apps, schema_editor):
    Post = apps.get_model("core", "Post")
    for post in Post.objects.select_related("category"):
        post.category_old = post.category.nom if post.category_id else ""
        post.save(update_fields=["category_old"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_emailsubscriber"),
    ]

    operations = [
        migrations.CreateModel(
            name="Rubrique",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nom", models.CharField(max_length=60, unique=True)),
                ("slug", models.SlugField(help_text="Utilisé dans l'adresse : ?groupe=<slug>", max_length=70, unique=True)),
                ("ordre", models.PositiveSmallIntegerField(default=0, help_text="Position dans le menu")),
                ("dans_menu", models.BooleanField(default=True, verbose_name="Afficher dans le menu")),
            ],
            options={"ordering": ["ordre", "nom"]},
        ),
        migrations.CreateModel(
            name="Categorie",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nom", models.CharField(max_length=80, unique=True)),
                ("ordre", models.PositiveSmallIntegerField(default=0)),
                ("rubrique", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="categories", to="core.rubrique")),
            ],
            options={"ordering": ["rubrique__ordre", "ordre", "nom"], "verbose_name": "catégorie"},
        ),
        migrations.RenameField(model_name="post", old_name="category", new_name="category_old"),
        migrations.AddField(
            model_name="post",
            name="category",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="posts", to="core.categorie", verbose_name="Catégorie"),
        ),
        migrations.RunPython(text_to_fk, fk_to_text),
        migrations.RemoveField(model_name="post", name="category_old"),
    ]
