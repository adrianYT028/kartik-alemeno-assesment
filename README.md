# Credit Approval System

Django REST API for credit approval with loan eligibility checking.

## Tech Stack
- Django 4.2 + DRF
- PostgreSQL
- Celery + Redis
- Docker

## Quick Start

1. Add `customer_data.xlsx` and `loan_data.xlsx` to `data/` folder
2. Run: `docker-compose up --build`
3. API available at `http://localhost:8000`

## API Endpoints

### POST /register
Register new customer.
```json
{
    "first_name": "John",
    "last_name": "Doe",
    "phone_number": "9876543210",
    "monthly_income": 50000
}
```

### POST /check-eligibility
Check loan eligibility.
```json
{
    "customer_id": 1,
    "loan_amount": 500000,
    "interest_rate": 10.5,
    "tenure": 24
}
```

### POST /create-loan
Create new loan.
```json
{
    "customer_id": 1,
    "loan_amount": 500000,
    "interest_rate": 10.5,
    "tenure": 24
}
```

### GET /view-loan/{loan_id}
Get loan details.

### GET /view-loans/{customer_id}
Get all loans for customer.

## Credit Score Rules
- Score > 50: Approve at requested rate
- Score 30-50: Min 12% interest
- Score 10-30: Min 16% interest
- Score <= 10: Reject

## Running Tests
```bash
docker-compose exec web python manage.py test loans
```
