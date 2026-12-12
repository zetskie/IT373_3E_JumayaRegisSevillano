# Entity-relationship diagram

Open [`erd.drawio`](erd.drawio) in [draw.io](https://app.diagrams.net/) to edit the diagram. The figure below is the same model and renders on GitHub.

```mermaid
erDiagram
    AUTH_USER ||--o{ BILLING_CUSTOMER : owns
    BILLING_CUSTOMER ||--o{ BILLING_INVOICE : billed_to
    BILLING_INVOICE ||--|{ BILLING_INVOICEITEM : contains

    AUTH_USER {
        int id PK
        varchar(128) password
        datetime last_login "nullable"
        boolean is_superuser
        varchar(150) username UK
        varchar(150) first_name
        varchar(150) last_name
        varchar(254) email
        boolean is_staff
        boolean is_active
        datetime date_joined
    }

    BILLING_CUSTOMER {
        bigint id PK
        int owner_id FK
        varchar(120) name
        varchar(254) email
        varchar(30) phone
        text address
        datetime created_at
    }

    BILLING_INVOICE {
        bigint id PK
        bigint customer_id FK
        varchar(20) number UK
        varchar(120) billing_name "Copied from customer"
        varchar(254) billing_email "Copied from customer"
        text billing_address "Copied from customer"
        date issue_date
        date due_date
        varchar(10) status
        decimal(5,2) tax_rate
        text notes
        datetime created_at
        datetime updated_at
    }

    BILLING_INVOICEITEM {
        bigint id PK
        bigint invoice_id FK
        varchar(200) description
        decimal(8,2) quantity
        varchar(20) unit "Dropdown, defaults to No unit; PCS and blank quantities are whole numbers, other units allow decimals"
        decimal(10,2) unit_price
    }
```

These are the four database tables used by billing: `auth_user`, `billing_customer`, `billing_invoice`, and `billing_invoiceitem`. `auth_user` shows Django's full built-in user columns: `username` is unique, but `email` is not. `billing_invoice.number` is globally unique.

`billing_customer.owner_id` cascades when the user is deleted. `billing_invoice.customer_id` uses `PROTECT`, so a customer with invoices cannot be deleted. Deleting an invoice cascades to its line items. The database permits an invoice with no line items, but the invoice form requires at least one. Bill-to name, email, and address are snapshots; phone remains on the customer.
