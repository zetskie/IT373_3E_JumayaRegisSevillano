# IT 373 Final Project: Simple Invoice and Billing Record Manager

**Section:** 3E

**Project title:** 34

**Course:** Web Systems and Technologies 2

## 1. Project overview

The Simple Invoice and Billing Record Manager is a local Django application for small businesses to organize customers, prepare invoices, and track payment status.

### Project objectives

- Keep customer contact information and invoice records organized.
- Create itemized invoices with issue dates, due dates, tax rates, and calculated totals.
- Track invoices as draft, unpaid, paid, or overdue.
- Protect each user's customer and invoice records from access by other users.
- Provide searchable lists, a summary dashboard, and print-friendly invoice details.

The application uses Django and SQLite and does not connect to payment services or external APIs. Bootstrap 5 and Chart.js are loaded from a CDN, so an internet connection is needed for those libraries to load and style the pages. The application data and core Django functionality run locally.

## 2. Features by module

### Accounts and access

- Register, log in, log out, and manage a user profile.
- Regular users can access only their own customers and invoices.
- Admin users can manage records across the application and use Django admin.
- Attempts by a regular user to access another user's customer or invoice return a not-found page.

### Customer directory

- Create, view, update, and delete customers, with a delete confirmation page.
- Search by name, email, phone, or address.
- View contact information, invoice counts, and date-added information.
- Customers with invoices cannot be deleted.

### Invoice management

- Create, view, update, and delete invoices with one or more line items.
- Track issue date, due date, tax rate, and draft/unpaid/paid/overdue status.
- Calculate subtotal, tax amount, and total; calculations are checked on the server.
- Mark invoices as paid or unpaid and issue draft invoices.
- Print invoice details using the print-friendly page.
- Choose an optional measurement unit for each line item. **No unit** is the default; quantities for No unit and **PCS** must be whole numbers, while other units allow decimals.
- Search and filter invoice history by invoice number, customer, notes, line item, status, due window, dates, and amount. Results are paginated.

### Dashboard and administration

- View invoice counts, amounts by status, outstanding balance, and a Chart.js summary.
- Use Django admin to manage users, customers, invoices, and invoice items.
- Admin lists include customized display columns, search, and filters.

### Interface

- Responsive layouts for phone and desktop sizes.
- Light/dark theme switch.
- Shared navigation and footer.
- Measurement units display as abbreviations in invoice details.

## 3. User roles

- **User:** Anyone who registers. Users can manage only their own customers and invoices.
- **Admin:** A staff user or superuser. Admins can view and manage all records and access Django admin.

An invoice is associated with its customer's owner. The invoice stores a snapshot of the customer's billing name, email, and address so later customer edits do not change an issued invoice.

## 4. Tools and versions

Verified development environment:

- Python 3.13.1 (Python 3.10 or newer is required).
- Django 5.2.20 (the dependency range is Django 4.2 or newer and below 6.0).
- SQLite 3.45.3, using Django's default SQLite database.
- Bootstrap 5 and Chart.js, loaded from CDNs.
- `phonenumbers` for phone number formatting and validation.

Install the Python dependencies from `requirements.txt`. No external API keys or image-upload dependencies are required.

## 5. Setup and run

Run these commands from the project directory in Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate the environment again.

On macOS or Linux, activate the environment with `source venv/bin/activate`; the remaining `python` commands are the same.

Open <http://127.0.0.1:8000/> in a browser.

### Sample database note

The submitted `db.sqlite3` already contains sample records. For that database, run migrations if needed and start the server; do not run `seed_data` unless you intend to reset the demo admin password.

For a fresh database, `python manage.py seed_data` creates the demo users, 12 customers, and 17 invoices. The command sets the demo `admin` password to `admin` before checking whether invoices already exist. If invoices are already present, it does not add the sample invoices, but it still resets that demo admin password. Keep a backup before using it with an existing database.

## 6. Demonstration accounts

The seed command provides these presentation accounts:

- **Admin:** username `admin`, password `admin`.
- **User:** username `maria`, password `Maria@12345`.
- **User:** username `juan`, password `Juan@12345`.

The Django admin site is at <http://127.0.0.1:8000/admin/>. If logged in as another user, log out before switching accounts. Create a different administrator with `python manage.py createsuperuser`.

### Suggested permission demonstration

1. Log in as `maria` and open one of her invoices. Copy its URL.
2. Log out, log in as `juan`, and open the copied URL. Access should be denied with a not-found page.
3. Log in as `admin` and open the same URL. Admin can access the invoice.

## 7. Page and URL map

- `/` — Home page.
- `/accounts/register/` — Create an account.
- `/accounts/login/` — Log in.
- `/accounts/logout/` — Log out.
- `/accounts/profile/` — View or update the signed-in user's profile.
- `/dashboard/` — Invoice and balance summary.
- `/customers/` — Search and browse customers.
- `/customers/new/` — Create a customer.
- `/customers/<id>/` — View a customer.
- `/customers/<id>/edit/` — Update a customer.
- `/customers/<id>/delete/` — Confirm customer deletion.
- `/invoices/` — Search, filter, and browse invoices.
- `/invoices/new/` — Create an invoice.
- `/invoices/<id>/` — View and print invoice details.
- `/invoices/<id>/edit/` — Update an invoice.
- `/invoices/<id>/delete/` — Confirm invoice deletion.
- `/invoices/<id>/status/` — Update invoice status.
- `/admin/` — Django administration site.

Replace `<id>` with the numeric record ID. Private pages require authentication.

## 8. Running tests

Run the automated test suite from the project directory:

```powershell
python manage.py test
```

The tests cover accounts and permissions, customer and invoice workflows, form validation, search and filters, status handling, and unit measurements.

## 9. Data model and ERD

- **Customer:** owner, name, email, phone, address, and creation date.
- **Invoice:** customer, invoice number, billing information snapshot, issue and due dates, status, tax rate, notes, and timestamps.
- **Invoice item:** invoice, description, quantity, optional measurement unit, and unit price. Line totals are calculated.

The ERD is documented in [ERD.md](ERD.md) and is editable in [erd.drawio](erd.drawio). Keep both diagrams in sync with `billing/models.py` when the data model changes.

## 10. Project structure

```text
config/        Django settings and project URLs
accounts/      Registration, login, logout, and profile
billing/       Models, forms, views, URLs, admin, tests, and seed command
templates/     Shared, account, and billing templates
static/        CSS and JavaScript
media/         Unused; this project has no uploaded files
requirements.txt
db.sqlite3     SQLite database with sample data
```

Do not include the virtual environment (`venv/`) in the source-code ZIP package.

## 11. Team responsibilities

- **Hart Niño Regis — Member A: Data and Access.** Models, migrations, Django admin, authentication, permissions, and sample data.
- **Anthony Jumaya — Member B: Logic and Features.** Views, forms, validation, invoice business rules, search, and filters.
- **Marianne Joy Sevillano — Member C: Interface and Quality.** Templates, CSS, JavaScript, responsive layout, tests, and documentation.

The signed Individual Contribution Matrix is a separate presentation deliverable.

## 12. Scope and limitations

- Invoices are billing records only. The application does not process payments and does not claim official tax compliance.
- The tax rate is entered manually as a percentage.
- Currency is displayed in Philippine pesos.
- Bootstrap 5 and Chart.js require internet access to load from their CDNs.
