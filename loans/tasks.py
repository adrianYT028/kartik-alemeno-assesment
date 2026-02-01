import os
import logging
from decimal import Decimal
from celery import shared_task
from django.conf import settings
import pandas as pd

logger = logging.getLogger(__name__)


def round_to_nearest_lakh(amount):
    lakh = Decimal('100000')
    return (Decimal(str(amount)) / lakh).quantize(Decimal('1')) * lakh


def read_data_file(file_path_without_ext):
    xlsx_path = f"{file_path_without_ext}.xlsx"
    if os.path.exists(xlsx_path):
        return pd.read_excel(xlsx_path)
    
    csv_path = f"{file_path_without_ext}.csv"
    if os.path.exists(csv_path):
        return pd.read_csv(csv_path)
    
    return None


@shared_task(bind=True, max_retries=3)
def ingest_customer_data(self):
    from loans.models import Customer
    
    try:
        file_path_base = os.path.join(settings.DATA_DIR, 'customer_data')
        df = read_data_file(file_path_base)
        
        if df is None:
            logger.error(f"Customer data file not found: {file_path_base}")
            return {"status": "error", "message": "File not found"}
        
        logger.info("Reading customer data")
        df.columns = df.columns.str.lower().str.strip().str.replace(' ', '_')
        
        customers_created = 0
        customers_updated = 0
        
        for _, row in df.iterrows():
            customer_id = int(row.get('customer_id'))
            
            customer_data = {
                'first_name': str(row.get('first_name', '')).strip(),
                'last_name': str(row.get('last_name', '')).strip(),
                'phone_number': str(row.get('phone_number', '')).strip(),
                'monthly_salary': Decimal(str(row.get('monthly_salary', 0))),
                'approved_limit': Decimal(str(row.get('approved_limit', 0))),
                'current_debt': Decimal(str(row.get('current_debt', 0))) if pd.notna(row.get('current_debt')) else Decimal('0'),
            }
            
            customer, created = Customer.objects.update_or_create(
                customer_id=customer_id,
                defaults=customer_data
            )
            
            if created:
                customers_created += 1
            else:
                customers_updated += 1
        
        result = {
            "status": "success",
            "customers_created": customers_created,
            "customers_updated": customers_updated,
            "total_processed": customers_created + customers_updated
        }
        logger.info(f"Customer data ingestion complete: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Error ingesting customer data: {str(e)}")
        raise self.retry(exc=e, countdown=60)


@shared_task(bind=True, max_retries=3)
def ingest_loan_data(self):
    from loans.models import Customer, Loan
    
    try:
        file_path_base = os.path.join(settings.DATA_DIR, 'loan_data')
        df = read_data_file(file_path_base)
        
        if df is None:
            logger.error(f"Loan data file not found: {file_path_base}")
            return {"status": "error", "message": "File not found"}
        
        logger.info("Reading loan data")
        df.columns = df.columns.str.lower().str.strip().str.replace(' ', '_')
        
        loans_created = 0
        loans_updated = 0
        errors = []
        
        for _, row in df.iterrows():
            try:
                customer_id = int(row.get('customer_id'))
                loan_id = int(row.get('loan_id'))
                
                try:
                    customer = Customer.objects.get(customer_id=customer_id)
                except Customer.DoesNotExist:
                    errors.append(f"Customer {customer_id} not found for loan {loan_id}")
                    continue
                
                start_date = pd.to_datetime(row.get('start_date')).date() if pd.notna(row.get('start_date')) else None
                end_date = pd.to_datetime(row.get('end_date')).date() if pd.notna(row.get('end_date')) else None
                
                loan_data = {
                    'customer': customer,
                    'loan_amount': Decimal(str(row.get('loan_amount', 0))),
                    'tenure': int(row.get('tenure', 12)),
                    'interest_rate': Decimal(str(row.get('interest_rate', 0))),
                    'monthly_repayment': Decimal(str(row.get('monthly_repayment', 0))),
                    'emis_paid_on_time': int(row.get('emis_paid_on_time', 0)),
                    'start_date': start_date,
                    'end_date': end_date,
                    'is_approved': True,
                }
                
                loan, created = Loan.objects.update_or_create(
                    loan_id=loan_id,
                    defaults=loan_data
                )
                
                if created:
                    loans_created += 1
                else:
                    loans_updated += 1
                    
            except Exception as row_error:
                errors.append(f"Error processing loan row: {str(row_error)}")
                continue
        
        result = {
            "status": "success",
            "loans_created": loans_created,
            "loans_updated": loans_updated,
            "total_processed": loans_created + loans_updated,
            "errors": errors[:10] if errors else []
        }
        logger.info(f"Loan data ingestion complete: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Error ingesting loan data: {str(e)}")
        raise self.retry(exc=e, countdown=60)


@shared_task
def ingest_all_data():
    from celery import chain
    
    workflow = chain(ingest_customer_data.s(), ingest_loan_data.s())
    result = workflow.apply_async()
    
    return {
        "status": "started",
        "message": "Data ingestion started",
        "task_id": result.id
    }
