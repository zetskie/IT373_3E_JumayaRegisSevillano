# Simple Invoice and Billing Record Manager

IT 373 | Web Systems and Technologies 2 | Final Project (Title 34)
Section: 3E

Group members:

1. Hart Niño Regis (Member A: Data and Access)
2. Anthony Jumaya (Member B: Logic and Features)
3. Marianne Joy Sevillano (Member C: Interface and Quality)

A Django web application for keeping customers, invoices and payment status in one place.
It runs completely on a local computer: no GitHub, no external API, no payment processing.
Bootstrap 5 and Chart.js are loaded from a CDN, so the pages need an internet connection
to look styled. Everything else works offline.

## Features

- Register, log in and log out (`django.contrib.auth`), with different menus for logged-in and logged-out visitors
- Customer CRUD (create, read, update, delete) with a delete confirmation page
- Invoices with issue date, due date, tax rate and any number of line items
- Unit-of-measurement dropdown defaults to No unit; No unit and Pieces (PCS) quantities must be whole numbers, while other measurements allow fractional quantities
- Subtotal, tax amount and total calculated automatically (live in the form, verified on the server)
- Status tracking: draft, unpaid, paid, overdue. Unpaid invoices past their due date become overdue automatically
- "Mark as paid", "Mark as unpaid" and "Issue invoice" buttons on the invoice page
- Print-friendly invoice detail page (use the Print button, the menus are hidden when printing)
- Invoice history with search in a specific field (number, customer, notes, or line item), status, customer, due window, notes, date, and amount filters, plus pagination (8 per page)
- Customer directory with search in a specific field (name, email, phone, or address), invoice count, contact info, and date added filters
- Dashboard with counts, amounts per status, outstanding balance and a Chart.js chart
- Two roles: **Admin** and **User** (see below)
- Django admin with customised lists, search and filters
- Responsive layout (Bootstrap grid) and a light/dark mode switch
- Automated tests (`python manage.py test`)

## Roles and permissions

| Role  | How it is set                       | What the person can do                                   |
|-------|-------------------------------------|----------------------------------------------------------|
| User  | Anyone who registers on the site    | Sees, edits and deletes only their own customers and invoices |
| Admin | `is_staff` ticked (or a superuser)  | Sees and manages every record, and can open the Django admin site |

A User who tries to open another person's customer or invoice (even by typing the URL) gets a 404 page.
Invoices can only be created for customers the person is allowed to see.

## Setup (Windows PowerShell)

Only Python 3.10 or newer is required.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

If PowerShell blocks the activate script, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, then activate again.

On macOS or Linux, activate with `source venv/bin/activate` instead.

Open http://127.0.0.1:8000/ in a browser.

`python manage.py seed_data` loads the demo data: 3 accounts, 12 customers and 17 invoices in every status.
It does nothing if the data is already there. If a `db.sqlite3` file with sample data was
included in the zip, you can skip `migrate` and `seed_data` and go straight to `runserver`.

## Test accounts

| Role  | Username | Password     |
|-------|----------|--------------|
| Admin | admin    | admin        |
| User  | maria    | Maria@12345  |
| User  | juan     | Juan@12345   |

The Django admin site is at http://127.0.0.1:8000/admin/ (log in as `admin` / `admin`).
If you are already logged in as another account (for example `nin`), log out first.

To create your own admin account instead: `python manage.py createsuperuser`.

## Permission example for the demo

1. Log in as `maria` and open any invoice. Note the number in the address bar, for example `/invoices/3/`.
2. Log out, log in as `juan` and type that same address. The page shows 404 because the invoice belongs to Maria.
3. Log in as `admin` and open the same address. The invoice opens because Admins see everything.

## Running the tests

```powershell
python manage.py test
```

## Project structure

```
config/        project settings and main urls.py
accounts/      register, login, logout, profile
billing/       models, forms, views, urls, admin, tests, seed_data command
templates/     base.html, partials/, accounts/, billing/
static/        css/style.css, js/app.js, js/dashboard.js
media/         (unused, no uploads in this project)
requirements.txt
```

## Data model

- **Customer**: owner (User), name, email, phone, address, created_at
- **Invoice**: customer, number (INV-00001 style, globally unique), billing_name, billing_email, billing_address, issue_date, due_date, status, tax_rate, notes
- **InvoiceItem**: invoice, description, quantity, measurement unit (defaults to No unit; decimals allowed for non-PCS units), unit_price (line total is calculated)

An invoice does not have its own owner. It belongs to whoever owns its customer. Bill-to name, email, and address are copied onto the invoice when it is created, while it is still a draft, and again if the billed customer changes. Editing the customer later does not change issued invoices. A customer cannot be deleted while it still has invoices (protected relation). Deleting an invoice deletes its line items.

## ERD

See the [entity relationship diagram](ERD.md). GitHub renders its Mermaid diagram
directly, so no additional Python packages or Graphviz installation are needed.
The same diagram is in [erd.drawio](erd.drawio) for draw.io.
Keep the diagram in sync with `billing/models.py` when the data model changes.

## Task distribution (Section 3 of the guide)

| Member | Layer | Files |
|--------|-------|-------|
| A | Data and Access | `billing/models.py`, `billing/migrations/`, `billing/admin.py`, `accounts/`, `billing/management/commands/seed_data.py`, `scoped()` in `billing/views.py` |
| B | Logic and Features | `billing/views.py`, `billing/forms.py` (validation, formset, search, filter, status rules) |
| C | Interface and Quality | `templates/`, `static/`, `billing/tests.py`, `accounts/tests.py`, this README |

Record the real contributions in the Individual Contribution Matrix.

## Notes and limits

- No payment processing. Invoices are billing records only and make no claim of official tax compliance.
- The tax field is a percentage typed in by the user.
- Currency is shown as Philippine peso (the symbol is written in the templates).
