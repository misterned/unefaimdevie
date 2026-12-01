(function () {
  var toolbars = {
    rich: [
      [{ header: [2, 3, false] }],
      ['bold', 'italic', 'underline'],
      [{ list: 'ordered' }, { list: 'bullet' }],
      ['blockquote', 'link', 'image'],
      ['clean']
    ],
    simple: [
      ['bold', 'italic', 'underline'],
      [{ list: 'ordered' }, { list: 'bullet' }],
      ['link'],
      ['clean']
    ]
  };

  function csrfToken(form) {
    var input = form && form.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input) return input.value;
    var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  // Envoie l'image au serveur puis insère son URL (au lieu du base64 par défaut de Quill).
  function imageHandler(quill, uploadUrl, form) {
    return function () {
      var input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/jpeg,image/png,image/gif,image/webp';
      input.addEventListener('change', function () {
        var file = input.files && input.files[0];
        if (!file) return;
        var range = quill.getSelection(true);
        var index = range ? range.index : quill.getLength();
        quill.insertText(index, 'Envoi de l’image…', { italic: true }, 'user');
        var placeholderLength = 'Envoi de l’image…'.length;

        var data = new FormData();
        data.append('image', file);
        fetch(uploadUrl, {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken(form) },
          body: data,
          credentials: 'same-origin'
        })
          .then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (json) {
              if (!response.ok || !json.url) {
                throw new Error(json.error || ('Erreur ' + response.status));
              }
              return json.url;
            });
          })
          .then(function (url) {
            quill.deleteText(index, placeholderLength, 'user');
            quill.insertEmbed(index, 'image', url, 'user');
            quill.setSelection(index + 1, 0, 'user');
          })
          .catch(function (error) {
            quill.deleteText(index, placeholderLength, 'user');
            window.alert('Impossible d’envoyer l’image : ' + error.message);
          });
      });
      input.click();
    };
  }

  function initQuill() {
    document.querySelectorAll('textarea[data-quill]').forEach(function (textarea) {
      if (textarea._quillInitialized) return;
      textarea._quillInitialized = true;

      var mode = textarea.getAttribute('data-quill');
      var uploadUrl = textarea.getAttribute('data-upload-url');
      var form = textarea.closest('form');
      // Conteneur unique (barre d'outils + zone de texte) : dans l'admin Django le champ
      // est en flex horizontal, sinon la barre d'outils se place à gauche du texte.
      var outer = document.createElement('div');
      outer.style.flex = '1 1 auto';
      outer.style.minWidth = '0';
      var wrapper = document.createElement('div');
      outer.appendChild(wrapper);
      textarea.parentNode.insertBefore(outer, textarea);
      textarea.style.display = 'none';
      // Le champ caché ne doit pas bloquer l'envoi du formulaire (validation navigateur).
      textarea.removeAttribute('required');

      var quill = new Quill(wrapper, {
        theme: 'snow',
        modules: { toolbar: toolbars[mode] || toolbars.simple }
      });

      if (uploadUrl) {
        quill.getModule('toolbar').addHandler('image', imageHandler(quill, uploadUrl, form));
      }

      if (textarea.value) {
        quill.root.innerHTML = textarea.value;
      }

      form.addEventListener('submit', function () {
        var html = quill.root.innerHTML;
        textarea.value = (html === '<p><br></p>') ? '' : html;
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initQuill);
  } else {
    initQuill();
  }
})();
