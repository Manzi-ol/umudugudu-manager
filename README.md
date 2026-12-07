# Umudugudu Manager

A Django application for Rwandan village leaders: the household registry, umuganda attendance and fines, ikimina savings groups, announcements, and SMS reminders in one place.

This is the successor to [UMUGANDA-SYSTEM](https://github.com/Manzi-ol/UMUGANDA-SYSTEM), the static offline-first PWA. The old app stays online; this one adds a real database, logins, server-side reporting, and SMS delivery.

## What it does

**Village registry**
- Villages, households and residents, with national ID, phone, sex, date of birth and relationship to the head of household.
- Search residents by name, phone or household code; filter everything by village.

**Umuganda**
- Record a community-work day and the app builds a register for every active resident.
- Mark each person present, absent or excused.
- An unexcused absence automatically creates a fine (`UMUGANDA_FINE`, 1,000 RWF by default).
- Track fines collected and outstanding, mark fines paid, and print the attendance sheet for signatures.

**Ikimina savings groups**
- Groups with share value, meeting day and cycle start.
- Memberships with shares, contributions, loans, repayments, payouts and social-fund spending.
- Live group balance plus per-member contribution and loan balances.
- Printable group statement.

**Announcements and SMS**
- Post village announcements.
- Send one message to all residents, household heads, residents with unpaid fines, or the absentees of a specific umuganda day.
- Console, Africa's Talking and Twilio backends; every message and provider error is kept in the outbox.
- Rwandan numbers are normalised to `+250`.

**Access and reports**
- Every page requires login. Staff/superusers and members of the `Village Leader` group can edit; other accounts get read-only access.
- Printable village summary report with households, residents, umuganda days, unpaid fines and ikimina balances.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open http://127.0.0.1:8000 and sign in with:

```
username: leader
password: umudugudu123
```

`seed_demo` creates the Gatenga demo village with 10 households, 39 residents, three umuganda days, two ikimina groups and announcements. Use `--reset` to rebuild it, or pass `--username` / `--password` (or `DEMO_PASSWORD`) to choose different credentials.

Without demo data, create the first account with:

```bash
python manage.py createsuperuser
```

## Configuration

All settings are environment variables with sensible development defaults. See `.env.example`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | dev key | Set a long random value in production. |
| `DEBUG` | `True` | Set `False` in production. |
| `ALLOWED_HOSTS` | `*` | Comma-separated hostnames. |
| `CSRF_TRUSTED_ORIGINS` | `https://*.onrender.com` when `DEBUG=False` | Comma-separated origins. |
| `DATABASE_PATH` | `db.sqlite3` | SQLite file location. |
| `UMUGANDA_FINE` | `1000` | Fine for an unexcused absence. |
| `UMUGANDA_CURRENCY` | `RWF` | Currency label in the UI. |
| `SMS_BACKEND` | `console` | `console`, `africastalking` or `twilio`. |
| `AFRICASTALKING_*` | empty | `USERNAME`, `API_KEY`, `SENDER_ID`. |
| `TWILIO_*` | empty | `ACCOUNT_SID`, `AUTH_TOKEN`, `FROM_NUMBER`. |
| `DJANGO_SUPERUSER_*` | empty | Used by `ensure_superuser` on first deploy. |

With the default `console` backend messages are stored as sent in the outbox but no SMS leaves the server, so the app is safe to demo.

## Tests

```bash
python manage.py test village
```

18 tests cover attendance and fine rules, ikimina balances, access control, the attendance and SMS workflows, printable pages, and the management commands.

## Deploy

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Manzi-ol/umudugudu-manager)

`render.yaml` provisions a free Python web service:

- build: install requirements and collect static files;
- start: migrate, create the admin from `DJANGO_SUPERUSER_*`, then run gunicorn;
- health check on `/login/`.

Set `DJANGO_SUPERUSER_USERNAME` and `DJANGO_SUPERUSER_PASSWORD` in the Render dashboard before the first deploy, then sign in at `/admin/` or `/login/`.

**SQLite persistence:** Render's free plan has an ephemeral filesystem, so the database is reset when the service redeploys or restarts. That is fine for a demo. For real village data, attach a persistent disk (paid) and point `DATABASE_PATH` at it, or swap in PostgreSQL.

A `Procfile` and `Dockerfile` are included for other hosts:

```bash
docker build -t umudugudu-manager .
docker run -p 8000:8000 -e SECRET_KEY=change-me umudugudu-manager
```

## Project layout

```
config/                 Django settings, URLs, WSGI/ASGI
village/
  models.py             Village, Household, Resident, UmugandaSession,
                        Attendance, IkiminaGroup, Membership,
                        IkiminaTransaction, Announcement, SMSMessage
  views.py              dashboard, registry, umuganda, ikimina, SMS, reports
  forms.py              model forms and the SMS audience form
  sms.py                console / Africa's Talking / Twilio delivery
  admin.py              Django admin with inlines and autocomplete
  management/commands/  seed_demo, ensure_superuser
  templates/            server-rendered UI and printable registers
  static/village/css/   styling and print styles
```

## License

MIT
