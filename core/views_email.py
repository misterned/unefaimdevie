from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt

from .alertes import alerter_nouvel_abonne
from .forms_email import EmailSubscribeForm, EmailUnsubscribeForm
from .models_email import EmailSubscriber
from .newsletter import email_du_jeton


@csrf_exempt  # le jeton signé tient lieu de protection ; requis pour le « un clic » des messageries
def email_desinscription(request, jeton):
    """Désinscription depuis le lien de la newsletter (sans retaper son adresse)."""
    email = email_du_jeton(jeton)
    if email is None:
        return render(request, "email_desinscription.html", {"invalide": True}, status=400)
    if request.method == "POST":
        EmailSubscriber.objects.filter(email=email).update(subscribed=False)
        if request.POST.get("List-Unsubscribe") == "One-Click":
            return HttpResponse("Désinscription enregistrée.")
        return render(request, "email_desinscription.html", {"email": email, "fait": True})
    return render(request, "email_desinscription.html", {"email": email})

def email_subscribe(request):
    if request.method == 'POST':
        form = EmailSubscribeForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            sub, created = EmailSubscriber.objects.get_or_create(email=email)
            nouvel_abonne = created or not sub.subscribed
            sub.subscribed = True
            sub.save()
            if nouvel_abonne:  # pas d'alerte si l'adresse était déjà abonnée
                alerter_nouvel_abonne(email)
            messages.success(
                request, "Inscription enregistrée : vous recevrez la lettre chaque vendredi.")
            return redirect('home')
    else:
        form = EmailSubscribeForm()
    return render(request, 'email_subscribe.html', {'form': form})

def email_unsubscribe(request):
    if request.method == 'POST':
        form = EmailUnsubscribeForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            try:
                sub = EmailSubscriber.objects.get(email=email)
                sub.subscribed = False
                sub.save()
                messages.success(request, "Vous êtes désinscrit des notifications email.")
            except EmailSubscriber.DoesNotExist:
                messages.error(request, "Adresse non trouvée.")
            return redirect('home')
    else:
        form = EmailUnsubscribeForm()
    return render(request, 'email_unsubscribe.html', {'form': form})
