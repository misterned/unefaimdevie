#!/usr/bin/env bash
set -euo pipefail
set -x

cd /home/site/wwwroot

echo "[startup] pwd=$(pwd)"
echo "[startup] PORT=${PORT:-unset}"

if [ -f "/home/site/wwwroot/antenv/bin/activate" ]; then
	echo "[startup] activating /home/site/wwwroot/antenv"
	# shellcheck disable=SC1091
	. /home/site/wwwroot/antenv/bin/activate
elif [ -f "/antenv/bin/activate" ]; then
	echo "[startup] activating /antenv"
	# shellcheck disable=SC1091
	. /antenv/bin/activate
else
	echo "[startup] no antenv virtual environment found"
fi

# Prefer python3 when available, fallback to python.
PYTHON_BIN="python3"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
	PYTHON_BIN="python"
fi

"$PYTHON_BIN" --version

# SCM_DO_BUILD_DURING_DEPLOYMENT=false : Azure n'installe pas requirements.txt au déploiement.
# On installe ici les dépendances manquantes (quasi instantané si tout est déjà présent).
"$PYTHON_BIN" -m pip install --disable-pip-version-check -q -r requirements.txt \
	|| echo "[startup] ATTENTION: pip install a échoué, dépendances possiblement manquantes"

"$PYTHON_BIN" manage.py collectstatic --noinput
"$PYTHON_BIN" manage.py migrate --noinput

# Sauvegarde quotidienne de la base SQLite vers Azure Blob (conteneur privé « backups ») :
# 5 min après le démarrage, puis toutes les 24 h. Désactivable avec DB_BACKUP_ENABLED=false.
if [ "${DB_BACKUP_ENABLED:-true}" != "false" ]; then
	(
		sleep 300
		while true; do
			"$PYTHON_BIN" manage.py backup_db || echo "[backup] échec de la sauvegarde"
			sleep 86400
		done
	) &
fi
# Newsletter hebdomadaire : vérification toutes les heures ; elle ne part qu'une fois le
# créneau de la semaine passé (NEWSLETTER_JOUR / NEWSLETTER_HEURE, défaut vendredi 18 h),
# et une seule fois par semaine. Désactivable avec NEWSLETTER_ENABLED=false.
if [ "${NEWSLETTER_ENABLED:-true}" != "false" ]; then
	(
		sleep 600
		while true; do
			"$PYTHON_BIN" manage.py envoyer_newsletter || echo "[newsletter] échec de l'envoi"
			sleep 3600
		done
	) &
fi
# Images de couverture allégées (JPEG 1600 px) : rattrape celles qui ne le sont pas encore,
# 2 min après le démarrage. Sans effet sur les images déjà traitées ; originaux conservés.
(
	sleep 120
	"$PYTHON_BIN" manage.py optimiser_images || echo "[images] échec de l'optimisation"
) &
# Nombre de workers : WEB_CONCURRENCY si défini, sinon 2×CPU+1 (min 3, max 8)
WORKERS=${WEB_CONCURRENCY:-$("$PYTHON_BIN" -c "import os; print(min(max(2*(os.cpu_count() or 1)+1, 3), 8))")}
echo "[startup] gunicorn workers: ${WORKERS}"

exec gunicorn croisicwebzine.wsgi:application \
    --bind=0.0.0.0:${PORT:-8000} \
    --workers=${WORKERS} \
    --timeout=60 \
    --max-requests=1000 \
    --max-requests-jitter=100 \
    --access-logfile - \
    --error-logfile - \
    --log-level info
