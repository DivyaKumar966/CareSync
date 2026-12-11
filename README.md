# MediCare Hospital Management System

A Django + PostgreSQL hospital management application with patient, doctor and admin workflows, plus an admin-only CSV ETL and analytics module.

## Main application

- **Patient:** register/login, maintain profile, request appointments, view doctor decisions, prescriptions and medical history.
- **Doctor:** manage profile, mark attendance, review appointments and create prescriptions.
- **Admin:** manage patients, doctors, appointments and prescriptions; view operational statistics.

## Data Engineering module

The admin-only **Data Pipeline** page adds a practical Extract → Transform → Load workflow:

1. Upload a CSV file containing appointment analytics data (maximum 5 MB and 20,000 rows).
2. Pandas extracts the CSV and normalizes text, dates and fee values.
3. Validation checks required fields, date format, status values, non-negative fees and duplicate rows.
4. Clean records are loaded into a separate PostgreSQL `ImportedAppointment` analytics table. The live patient and appointment tables are not modified.
5. The dashboard displays doctor-wise and month-wise counts/revenue, import history, duplicate counts and invalid-row details.

Use synthetic or anonymized data only. Do not upload real patient personal or medical information into the demo analytics pipeline.

### CSV format

Required headers (case-insensitive):

```csv
patient_name,doctor_name,appointment_date,status,fee
Sample Patient One,Dr Sample,2026-12-10,completed,500.00
Sample Patient Two,Dr Sample,2026-12-11,accepted,650.00
```

- `appointment_date` must use `YYYY-MM-DD`.
- `status` must be one of `requested`, `accepted`, `rejected`, `completed`, `cancelled`.
- `fee` must be a non-negative number.
- Exact repeated records are skipped, including records imported in earlier runs.
- A sample file is available from the Data Pipeline page.

## Stack

Django 5.2.17 · Python · Pandas · PostgreSQL · psycopg · HTML/CSS/JavaScript

## Setup

1. Create a PostgreSQL database named `medicare_db`.
2. Copy `.env.example` to `.env` and set your local database credentials.
3. Install dependencies: `python -m pip install -r requirements.txt`
4. Apply migrations: `python manage.py migrate`
5. Create an admin: `python manage.py createsuperuser`; set the user's `role` to `admin` in Django Admin.
6. Start the server: `python manage.py runserver`
7. Sign in as an admin and open **Data Pipeline** in the sidebar.

## Demo data

Run `python manage.py seed_demo` to create demo admin, doctor and patient accounts. Demo password: `Demo@12345`. Change these credentials before any shared or deployed use.

## Useful URLs

- `/login/` — login
- `/register/` — patient registration
- `/dashboard/` — role-based dashboard redirect
- `/admin-dashboard/data-pipeline/` — admin ETL and analytics workspace
- `/django-admin/` — Django administration

## Security notes

- `.env` is excluded from version control and distribution archives; create it locally from `.env.example`.
- Keep `DEBUG=False` and configure secure `ALLOWED_HOSTS`, HTTPS and strong password validation before production deployment.
- This is a learning/demo project, not a certified clinical records platform.

## SQL practice queries

Example PostgreSQL analytics queries for the ETL output table are included in `docs/sql/data_pipeline_analytics.sql` (doctor-wise counts, monthly volume, revenue and status distribution).

## Deploy to Render

This repository is prepared for a Render Python Web Service using Render PostgreSQL.

### 1. Push the project to GitHub

- Extract the ZIP.
- Open the `MediCare_Hospital` folder (the folder containing `manage.py`).
- Initialize/push this folder's contents to a GitHub repository.
- Do **not** upload `.env`, local database dumps, real patient records, or the `.git` folder from an old project copy.
- If you keep `MediCare_Hospital` as a subfolder in a larger repository, set Render's **Root Directory** to `MediCare_Hospital`.

### 2. Create a Render PostgreSQL database

1. In Render Dashboard, choose **New → PostgreSQL**.
2. Create a database in the same region as the web service.
3. Copy its **Internal Database URL**. Keep it private.

### 3. Create the Render Web Service

1. Choose **New → Web Service** and connect the GitHub repository.
2. Runtime / Language: **Python 3**.
3. Root Directory: leave blank if the repository root contains `manage.py`; otherwise set it to `MediCare_Hospital`.
4. Build Command:

   ```bash
   pip install -r requirements.txt && bash build.sh
   ```

5. Start Command:

   ```bash
   gunicorn medicare.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
   ```

6. Health Check Path: `/health/`.

### 4. Add environment variables

In the Render Web Service → **Environment**, add:

| Key | Value |
|---|---|
| `DATABASE_URL` | Internal Database URL copied from the Render PostgreSQL service |
| `SECRET_KEY` | Generate a long, random secret in Render |
| `DEBUG` | `False` |
| `WEB_CONCURRENCY` | `2` |

Render automatically supplies `RENDER_EXTERNAL_HOSTNAME`. The settings file uses it for `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

Do not add local `DB_NAME`, `DB_USER`, `DB_PASSWORD`, or `DB_HOST` when using `DATABASE_URL`.

### 5. Deploy and create the admin user

1. Click **Create Web Service**. Watch the build and deploy logs.
2. After deployment, open the service's **Shell** and run:

   ```bash
   python manage.py createsuperuser
   ```

3. Sign in to `/django-admin/` with that account.
4. Set the account's `role` to `admin` in the custom User record if it is not already set.
5. Open `/admin-dashboard/data-pipeline/` to test the ETL dashboard.

### 6. Verify after deployment

- Open `/health/`; it should return `ok`.
- Open `/login/` and test registration/login.
- Check `/django-admin/`.
- Check CSS/JS loading (static files are collected by `build.sh` and served by WhiteNoise).
- Upload only synthetic/anonymized CSV data and verify the ETL counts and analytics.
- Test patient, doctor, and admin permissions.

### Important deployment notes

- `build.sh` runs `collectstatic` and database migrations on each deploy. For a paid Render service, you can instead use a Pre-Deploy Command of `python manage.py migrate --noinput` and remove that migration command from the build script if you prefer migrations to run in Render's pre-deploy phase.
- Render's local filesystem is ephemeral. This app's ETL CSV is processed in memory and its results are stored in PostgreSQL, but any future profile photos or uploaded documents must use persistent object storage (for example S3 or Cloudinary) or a suitable persistent disk.
- A free web service may spin down when idle; the first request after inactivity can take longer. Check Render's current plan limits and database expiry/backup policy before choosing a plan.
- This is a learning/demo application, not a certified clinical records platform. Do not host real patient health information without a proper security, privacy, backup, and compliance review.
- Never run `python manage.py seed_demo` on a public production deployment. It creates known demo credentials.
