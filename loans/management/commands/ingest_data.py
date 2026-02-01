from django.core.management.base import BaseCommand
from loans.tasks import ingest_customer_data, ingest_loan_data


class Command(BaseCommand):
    help = 'Ingest data from Excel/CSV files'

    def add_arguments(self, parser):
        parser.add_argument('--sync', action='store_true')
        parser.add_argument('--customers-only', action='store_true')
        parser.add_argument('--loans-only', action='store_true')

    def handle(self, *args, **options):
        sync_mode = options['sync']
        customers_only = options['customers_only']
        loans_only = options['loans_only']

        if sync_mode:
            self.stdout.write('Running sync ingestion...')
            
            if not loans_only:
                result = ingest_customer_data()
                self.stdout.write(self.style.SUCCESS(f'Customers: {result}'))
            
            if not customers_only:
                result = ingest_loan_data()
                self.stdout.write(self.style.SUCCESS(f'Loans: {result}'))
        else:
            self.stdout.write('Queueing Celery tasks...')
            
            if not loans_only:
                task = ingest_customer_data.delay()
                self.stdout.write(f'Customer task: {task.id}')
            
            if not customers_only:
                task = ingest_loan_data.delay()
                self.stdout.write(f'Loan task: {task.id}')
            
            self.stdout.write(self.style.SUCCESS('Done!'))
