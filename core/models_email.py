from django.db import models


class EmailSubscriber(models.Model):
    email = models.EmailField(unique=True)
    subscribed = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email


class NewsletterEnvoi(models.Model):
    """Journal des newsletters : une ligne par créneau, ce qui empêche tout double envoi."""

    creneau = models.CharField("Créneau", max_length=32, unique=True)
    envoyee_le = models.DateTimeField("Envoyée le", auto_now_add=True)
    nb_articles = models.PositiveIntegerField("Articles", default=0)
    nb_destinataires = models.PositiveIntegerField("Destinataires", default=0)

    class Meta:
        ordering = ["-envoyee_le"]
        verbose_name = "envoi de newsletter"
        verbose_name_plural = "envois de newsletter"

    def __str__(self):
        return f"Newsletter {self.creneau}"
