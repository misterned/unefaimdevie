from django import forms
from django.urls import reverse

from .models import Advertisement, Comment, Post


class QuillWidget(forms.Textarea):
    """Textarea remplacé par l'éditeur Quill au rendu."""

    def __init__(self, toolbar='simple', *args, **kwargs):
        self.toolbar = toolbar
        super().__init__(*args, **kwargs)

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs['data-quill'] = self.toolbar
        if self.toolbar == 'rich':
            attrs['data-upload-url'] = reverse('editor-image-upload')
        return attrs

    class Media:
        css = {'all': ('https://cdn.quilljs.com/1.3.7/quill.snow.css',)}
        js = (
            'https://cdn.quilljs.com/1.3.7/quill.min.js',
            'core/js/quill-init.js',
        )


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = [
            "title",
            "slug",
            "body",
            "resume",
            "image",
            "category",
            "status",
            "notebook_html",
            "powerbi_embed_code",
            "video_url",
            "video_file",
        ]
        widgets = {
            "body": QuillWidget(toolbar='rich'),
            "resume": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) > 150:
            raise forms.ValidationError("Le titre ne doit pas dépasser 150 caractères.")
        return title


class AdvertisementForm(forms.ModelForm):
    class Meta:
        model = Advertisement
        fields = ["title", "merchant", "image", "text", "price"]
        widgets = {
            "text": QuillWidget(toolbar='simple'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["text"].max_length = None


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["author_name", "author_email", "content"]
        labels = {
            "author_name": "Votre nom",
            "author_email": "Votre e-mail",
            "content": "Votre message",
        }
        help_texts = {
            "author_email": (
                "Facultatif, jamais publié. Il sert à vous prévenir quand on vous répond."
            )
        }
        widgets = {
            "author_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "author_email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "content": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["author_email"].required = False



