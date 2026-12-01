import pytest
from django.contrib.auth import get_user_model
from django.template import Context, Template

from core.models import Advertisement, Post
from core.sanitize import clean_ad_html, clean_post_html, clean_powerbi_embed
from core.tests.helpers import cat


def test_ad_html_strips_scripts_and_events():
    dirty = '<p onclick="x()">Promo <strong>-20%</strong></p><script>alert(1)</script>'
    assert clean_ad_html(dirty) == "<p>Promo <strong>-20%</strong></p>"


def test_ad_html_removes_images_and_javascript_links():
    cleaned = clean_ad_html('<img src=x onerror=alert(1)><a href="javascript:alert(1)">lien</a>')
    assert "<img" not in cleaned
    assert "javascript" not in cleaned


def test_post_html_keeps_editor_formatting_and_images():
    html = (
        '<h2>Titre</h2><p class="ql-align-center">Texte</p>'
        '<blockquote>Citation</blockquote>'
        '<img src="https://exemple.blob.core.windows.net/media/a.jpg" alt="port">'
    )
    cleaned = clean_post_html(html)
    assert "<h2>Titre</h2>" in cleaned
    assert 'class="ql-align-center"' in cleaned
    assert "<blockquote>" in cleaned
    assert 'src="https://exemple.blob.core.windows.net/media/a.jpg"' in cleaned


def test_powerbi_only_allows_powerbi_iframes():
    ok = "<iframe title='PB' src='https://app.powerbi.com/view?r=abc'></iframe>"
    assert 'src="https://app.powerbi.com/view?r=abc"' in clean_powerbi_embed(ok)
    bad = "<iframe src='https://evil.example/x'></iframe><script>alert(1)</script>"
    cleaned = clean_powerbi_embed(bad)
    assert "evil" not in cleaned and "script" not in cleaned


@pytest.mark.django_db
def test_models_sanitize_on_save():
    ad = Advertisement.objects.create(
        title="t", merchant="m", text="<p>ok</p><script>alert(1)</script>", price=1
    )
    assert ad.text == "<p>ok</p>"
    user = get_user_model().objects.create_user("auteur", password="x")
    post = Post.objects.create(
        title="t", body='<p onmouseover="x()">ok</p>', category=cat("Culture"), author=user
    )
    assert post.body == "<p>ok</p>"


def test_template_filter_cleans_existing_data():
    rendered = Template("{% load html_clean %}{{ v|clean_ad }}").render(
        Context({"v": "<b>ok</b><script>alert(1)</script>"})
    )
    assert rendered == "<b>ok</b>"
