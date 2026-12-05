# Entity Relationship Diagram

This diagram covers the application's business tables and their relationships to
Django's built-in user model. GitHub renders the Mermaid diagram automatically.

```mermaid
erDiagram
    AUTH_USER {
        int id PK
        string username UK
        string email
    }

    CUSTOMER {
        int id PK
        int owner_id FK
        string name
        string email
        string phone
        text address
        datetime created_at
    }

    INVOICE {
        int id PK
        int owner_id FK
        int customer_id FK
        string number UK
        date issue_date
        date due_date
        string status
        decimal tax_rate
        text notes
        datetime created_at
        datetime updated_at
    }

    INVOICE_ITEM {
        int id PK
        int invoice_id FK
        string description
        decimal quantity
        decimal unit_price
    }

    AUTH_USER ||--o{ CUSTOMER : owns
    AUTH_USER ||--o{ INVOICE : owns
    CUSTOMER ||--o{ INVOICE : billed_to
    INVOICE ||--o{ INVOICE_ITEM : contains
```

`INVOICE.customer_id` uses `PROTECT`, so a customer with invoices cannot be
deleted. Deleting an invoice cascades to its line items.
