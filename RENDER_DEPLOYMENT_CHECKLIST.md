# Render deployment checklist

- [ ] GitHub repository contains the contents of this folder (the folder with `manage.py`).
- [ ] No `.env`, real credentials, `.git` internals, or real patient data committed.
- [ ] Render PostgreSQL database created.
- [ ] Web Service connected to GitHub in the same region.
- [ ] Build command: `pip install -r requirements.txt && bash build.sh`
- [ ] Start command: `gunicorn medicare.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
- [ ] Health check path: `/health/`
- [ ] `DATABASE_URL` = Render PostgreSQL Internal Database URL.
- [ ] `SECRET_KEY` = generated random secret.
- [ ] `DEBUG` = `False`.
- [ ] Deployment succeeds; `/health/` returns `ok`.
- [ ] Create a production superuser through Render Shell.
- [ ] Verify login, roles, static files, admin pages, and ETL using synthetic data.
