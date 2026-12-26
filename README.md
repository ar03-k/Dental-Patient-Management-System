# Patient Management System

A private website for the doctor to add patients, upload their documents, and search/view records.
It works in any browser on PC, Android and iOS, and can be **installed like an app** from the browser
(Add to Home screen). All pages require a login.

- **Home** – "Add Patient" and "View Patients" buttons
- **Add Patient** – details plus Diagnosis / Treatment / Medication / Other documents (the "+ Add" buttons add more files)
- **Patient Records** – search by name, phone, email or diagnosis; view, edit, delete
- **Patient page** – "Edit Patient" (change any detail, remove or add documents) and "Add Visit"
- **Visits** – follow-up visits with their own date, diagnosis, treatment, medication, notes and documents; each can be edited or deleted
- Documents are private: they can only be opened by a signed-in user, never by a public link

## 1. Try it on your own computer (optional)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DJANGO_DEBUG=1                                   # Windows (cmd): set DJANGO_DEBUG=1
python manage.py migrate
python manage.py createsuperuser                        # this is the doctor's login
python manage.py runserver
```

Open http://127.0.0.1:8000. Do not double-click the `.html` files: they are Django templates and
only work when the server renders them (that is why `{% ... %}` text appeared in your screenshots).

## 2. Put it online (no localhost)

Any host that runs Python/Django works. What matters:

1. **A persistent disk.** Patient documents and the database file are stored in `DATA_DIR`
   (default `./data`). On hosts whose disk is wiped on every restart, your records would be lost,
   so use a host with a persistent disk/volume, or set `DATABASE_URL` to a managed PostgreSQL and
   keep documents on a persistent volume.
2. **HTTPS.** The hosts below provide it automatically; the app forces it.

### Render (example)
1. Put this folder in a private GitHub repository.
2. Render → New → **Web Service** → pick the repo.
   - Build command: `./build.sh`
   - Start command: `gunicorn config.wsgi`
3. Add a **Disk** (mount path `/var/data`) and set `DATA_DIR=/var/data`.
4. Environment variables (see `.env.example`): `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
   `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`, `DJANGO_SUPERUSER_EMAIL`, `DATA_DIR`.
5. Deploy. The first deploy creates the doctor's login automatically. Visit your `https://…onrender.com` address.

### PythonAnywhere (example)
Upload the folder, create a virtualenv with `pip install -r requirements.txt`, add a Django web app
pointing at `config.wsgi`, set the same environment variables in the WSGI file, run
`python manage.py migrate collectstatic createsuperuser`, and map `/static/` to `staticfiles/`.
Their disk persists, so SQLite and uploads are safe there.

Plans and prices change; check each host's current terms before choosing.

## 3. Install as an app

- **Android (Chrome):** menu → *Install app* / *Add to Home screen*
- **iPhone/iPad (Safari):** Share → *Add to Home Screen*
- **PC (Chrome/Edge):** the install icon in the address bar

## Looking after the data

This holds health information. Use a long unique password, keep the repository private, and
**back up regularly**: copy `DATA_DIR` (it contains `db.sqlite3` and `uploads/`), or use your host's backup feature.
Extra accounts (e.g. a receptionist) can be added at `/admin/`.

## Changing things

- Colours: `patients/static/patients/css/app.css` (variables at the top)
- Logo: replace `logo.png` and the four icon PNGs in `patients/static/patients/img/` (the logo also appears as the page watermark)
- Patient fields: `patients/models.py`, then `python manage.py makemigrations && python manage.py migrate`
- Tests: `python manage.py test`

## Updating the live site after changes

1. Upload the new files (or the new zip) to PythonAnywhere and run `unzip -o <zip>` in your home folder. The `data` folder is never touched.
2. In a Bash console: `workon pmsenv`, `cd ~/patientms`, set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`, then
   `python manage.py migrate` (only needed when the database changed) and `python manage.py collectstatic --noinput`.
3. Web tab, **Reload**.
