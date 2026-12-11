# Real Estate Management System

The project has a React single-page frontend in `frontend/` and a Django REST Framework API in `backend/`. Buyer and Seller accounts are created from the frontend. Create the first regular staff admin with `python manage.py create_admin`; further admins can be added by a signed-in admin from **Dashboard → Register admin**.

## Requirements

- Python 3.10+
- Node.js 18+
- MySQL 8+ for a persistent MySQL deployment (SQLite is the default for quick local development)

## Backend setup

In PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python manage.py migrate
python manage.py runserver
```

The API is served at `http://localhost:8000/api/`. Property images and documents are stored in the database as binary BLOB data; database storage and backups will grow with uploaded files.
Edit `backend/.env` to maintain database, Django, and email settings. Restart Django after changing it. The checked-in `.env.example` is a safe template; `.env` is ignored by Git.

### Configure MySQL

Create a database named `realestate` with `utf8mb4`, then edit `backend/.env`:

```dotenv
DB_ENGINE=mysql
DB_NAME=realestate
DB_USER=root
DB_PASSWORD=your-local-password
DB_HOST=127.0.0.1
DB_PORT=3306
```

Then run `python manage.py migrate` from `backend`. For deployment, set `DJANGO_SECRET_KEY` to a unique secret, set `DJANGO_DEBUG=false`, and configure `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` as comma-separated values. Protect database backups and use HTTPS at deployment.

## Frontend setup

In a second PowerShell terminal:

```powershell
cd frontend
npm install
npm start
```

The frontend runs at `http://localhost:3000` and uses `http://localhost:8000/api` by default. Override the API base URL with `REACT_APP_API_URL` before starting/building the frontend if the API is hosted elsewhere.

## Admin registration and password recovery

- If no regular staff admin exists, run `python manage.py create_admin` in `backend/`. It prompts for the initial admin's username, email, and password and creates a regular staff account, not a Django superuser.
- **Admin → Register admin account** requires an existing admin to sign in before showing the registration form. After signing in, use **Dashboard → Register admin** to create additional staff accounts. Buyer/Seller public registration cannot grant admin privileges.
- Buyer/Seller login and Admin login both link to **Forgot password?**. Reset requests return the same response whether or not an account exists. Reset tokens expire and can be used once.
- In local development, reset emails are printed in the backend console. To send real email, update the email settings in `backend/.env`: use `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` and fill `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`, and `FRONTEND_URL`. Do not commit mail credentials.

## Roles and workflow

- **Buyer:** browse approved listings, see sold listings marked as SOLD, save available properties to a watchlist, submit viewing requests, and follow request status.
- **Seller:** create/edit/manage only their own listings and attach photos/documents. Each listing receives an immutable `HAVEN001`-style property code automatically. New and edited listings return to Pending until reviewed. Sellers can mark their approved listings as sold; sold listings cannot be edited or deleted. Sellers can only see buyer contact information for approved requests on their own listings.
- **Admin:** sign in with an administrator account, review property submissions and buyer requests, view approved listings in a separate table, and receive in-app notifications. Approval/rejection updates the relevant dashboard and notifies the affected users.

Passwords are stored using Django's password hashing. API access uses short-lived JWT access tokens and refresh tokens. The frontend keeps tokens in the browser's session storage. Role checks and object ownership are enforced by the API, not only by frontend navigation.

## API overview

- `POST /api/auth/register/`, `POST /api/auth/token/`, `POST /api/auth/token/refresh/`, `GET /api/auth/me/`
- `POST /api/admin/users/` (authenticated admins only)
- `POST /api/auth/password-reset/`, `POST /api/auth/password-reset/confirm/`
- `GET /api/properties/` (public approved and sold listings); seller-owned property CRUD at `/api/properties/`, `/api/properties/mine/`
- `POST /api/properties/{id}/mark-sold/` (listing owner only; approved listings only)
- `GET /api/property-media/{id}/content/` (approved/sold images publicly; documents only to the listing seller or admin)
- Admin property review: `POST /api/properties/{id}/review/` with `status: approved|rejected`
- Buyer watchlist: `/api/favorites/`
- Buyer requests: `/api/bookings/`; admin review: `POST /api/bookings/{id}/review/`
- User-specific notifications: `/api/notifications/`, mark read with `POST /api/notifications/{id}/read/`

Property files accept JPG, JPEG, PNG, WebP images and PDF, DOC, DOCX documents, up to 10 MB per file.
Files are returned through permission-checked API URLs; the previous public development `/media/` route is no longer used.

## Checks

```powershell
cd backend
python manage.py test
python manage.py check
cd ..\frontend
npm test -- --watchAll=false
npm run build
```
