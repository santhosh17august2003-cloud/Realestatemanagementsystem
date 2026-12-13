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

- **Buyer:** browse and search listings, filter by budget, property type, bedrooms, and area, see sold listings marked as SOLD, save available properties to a watchlist, submit viewing requests, and follow request status.
- **Seller:** before listing, upload a PNG/JPG signature for the generated commission agreement. Listings stay blocked until an administrator accepts the bond. The signed PDF is then available in the seller dashboard. On a Haven-facilitated sale, the accepted commission percentage is added to the seller's agreed amount for the buyer total; the seller receives the full agreed amount and the commission is tracked separately. New agreements default to 1%. Seller payment status is notified in English in-app and by email when email delivery is configured.
- **Admin:** review and download signed seller commission bonds, accept or reject them, then review property submissions and buyer requests. Sale confirmation records commission and net proceeds. Accepted bonds generate a commission/payment-status reminder every two days until the commission and seller payout are settled.

Passwords are stored using Django's password hashing. API access uses short-lived JWT access tokens and refresh tokens. The frontend keeps tokens in the browser's session storage. Role checks and object ownership are enforced by the API, not only by frontend navigation.

## API overview

- `POST /api/auth/register/`, `POST /api/auth/token/`, `POST /api/auth/token/refresh/`, `GET /api/auth/me/`
- `POST /api/admin/users/` (authenticated admins only)
- `POST /api/auth/password-reset/`, `POST /api/auth/password-reset/confirm/`
- `GET /api/properties/` (public approved and sold listings); seller-owned property CRUD at `/api/properties/`, `/api/properties/mine/`
- `POST /api/properties/{id}/mark-sold/` (listing owner or admin; requires an approved buyer request and the final `sale_amount` in INR)
- `GET /api/property-media/{id}/content/` (approved/sold images publicly; documents only to the listing seller or admin)
- Admin property review: `POST /api/properties/{id}/review/` with `status: approved|rejected`
- Buyer watchlist: `/api/favorites/`
- Buyer requests: `/api/bookings/`; admin review: `POST /api/bookings/{id}/review/`
- User-specific notifications: `/api/notifications/`, mark read with `POST /api/notifications/{id}/read/`
- Seller commission bond: `GET/POST /api/seller/bond/`; admin register/review/download at `/api/admin/seller-bonds/` and `/api/admin/seller-bonds/{id}/...`

Property files accept JPG, JPEG, PNG, WebP images and PDF, DOC, DOCX documents, up to 10 MB per file.
Files are returned through permission-checked API URLs; the previous public development `/media/` route is no longer used.

The default seller commission rate is 1% for newly signed seller bonds. Each signed bond keeps its own agreed rate; changing the default does not rewrite existing signed terms. Buyer contact details unlock after an administrator approves a buyer request; no buyer Razorpay premium is charged. The buyer-facing price includes the seller's bond commission, while the seller's original agreed amount is tracked as net proceeds. The Django backend starts a bond reminder scheduler with the server process. It checks every 15 minutes by default and sends only when a bond's saved two-day due time has arrived. Configure `BOND_REMINDER_SCHEDULER_ENABLED=false` to disable it or set `BOND_REMINDER_CHECK_INTERVAL_SECONDS` to change the polling interval. The management command `python manage.py send_bond_reminders` remains available for a manual run. Sold listings are archived from customer pages after seven days. After deployment, configure a daily Hostinger hPanel Cron Job to run `python manage.py archive_old_sold_properties` from the backend directory. Cancelling a sale archives the listing immediately and waives its unsettled commission and payout; the accounting record remains available to admins. Email messages use Django's configured email backend; the default development backend prints messages to the backend console.

## Checks

```powershell
cd backend
python manage.py test
python manage.py check
cd ..\frontend
npm test -- --watchAll=false
npm run build
```
