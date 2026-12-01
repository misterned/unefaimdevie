import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from core.models import Post
from core.models_email import EmailSubscriber
from core.notify import notify_new_post
from core.tests.helpers import cat


@pytest.mark.django_db
def test_notify_sends_one_email_per_subscriber(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    user = get_user_model().objects.create_user("auteur", password="x")
    post = Post.objects.create(title="Fête <du> port", body="b", category=cat("Culture"), author=user)
    EmailSubscriber.objects.create(email="a@example.com")
    EmailSubscriber.objects.create(email="b@example.com")
    EmailSubscriber.objects.create(email="c@example.com", subscribed=False)

    assert notify_new_post(post) == 2

    assert len(mail.outbox) == 2
    assert sorted(m.to[0] for m in mail.outbox) == ["a@example.com", "b@example.com"]
    for message in mail.outbox:
        assert len(message.to) == 1
        assert not message.cc and not message.bcc
        html = message.alternatives[0][0]
        assert "Fête &lt;du&gt; port" in html
