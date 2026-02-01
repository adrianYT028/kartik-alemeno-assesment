from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from .models import Customer, Loan
from .views import calculate_emi, calculate_credit_score, round_to_nearest_lakh


class CustomerModelTest(TestCase):
    def test_create_customer(self):
        customer = Customer.objects.create(
            first_name="John",
            last_name="Doe",
            phone_number="1234567890",
            monthly_salary=Decimal("50000.00"),
            approved_limit=Decimal("1800000.00"),
            current_debt=Decimal("0.00")
        )
        self.assertEqual(customer.full_name, "John Doe")
        self.assertEqual(customer.monthly_salary, Decimal("50000.00"))


class LoanModelTest(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            first_name="Jane",
            last_name="Doe",
            phone_number="9876543210",
            monthly_salary=Decimal("60000.00"),
            approved_limit=Decimal("2200000.00")
        )
    
    def test_create_loan(self):
        loan = Loan.objects.create(
            customer=self.customer,
            loan_amount=Decimal("500000.00"),
            tenure=24,
            interest_rate=Decimal("10.00"),
            monthly_repayment=Decimal("23073.00"),
            start_date=date.today(),
            end_date=date.today() + timedelta(days=730),
            is_approved=True
        )
        self.assertEqual(loan.total_emis, 24)
        self.assertEqual(loan.emis_remaining, 24)


class HelperFunctionTests(TestCase):
    def test_round_to_nearest_lakh(self):
        self.assertEqual(round_to_nearest_lakh(Decimal("1850000")), Decimal("1900000"))
        self.assertEqual(round_to_nearest_lakh(Decimal("1840000")), Decimal("1800000"))
        self.assertEqual(round_to_nearest_lakh(Decimal("1850001")), Decimal("1900000"))
    
    def test_calculate_emi(self):
        principal = Decimal("100000")
        annual_rate = Decimal("12")
        tenure = 12
        
        emi = calculate_emi(principal, annual_rate, tenure)
        self.assertTrue(Decimal("8800") < emi < Decimal("9000"))
    
    def test_calculate_emi_zero_rate(self):
        principal = Decimal("120000")
        annual_rate = Decimal("0")
        tenure = 12
        
        emi = calculate_emi(principal, annual_rate, tenure)
        self.assertEqual(emi, Decimal("10000"))


class RegisterAPITest(APITestCase):
    def test_register_customer_success(self):
        data = {
            "first_name": "Test",
            "last_name": "User",
            "phone_number": "9876543210",
            "monthly_income": 50000
        }
        response = self.client.post('/register', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('customer_id', response.data)
        self.assertEqual(response.data['approved_limit'], '1800000.00')
    
    def test_register_customer_invalid_data(self):
        data = {
            "first_name": "Test",
        }
        response = self.client.post('/register', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class CheckEligibilityAPITest(APITestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            first_name="Test",
            last_name="Customer",
            phone_number="1234567890",
            monthly_salary=Decimal("100000.00"),
            approved_limit=Decimal("3600000.00")
        )
    
    def test_check_eligibility_success(self):
        data = {
            "customer_id": self.customer.customer_id,
            "loan_amount": 500000,
            "interest_rate": 10,
            "tenure": 24
        }
        response = self.client.post('/check-eligibility', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('approval', response.data)
        self.assertIn('monthly_installment', response.data)
    
    def test_check_eligibility_customer_not_found(self):
        data = {
            "customer_id": 99999,
            "loan_amount": 500000,
            "interest_rate": 10,
            "tenure": 24
        }
        response = self.client.post('/check-eligibility', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class CreateLoanAPITest(APITestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            first_name="Loan",
            last_name="Tester",
            phone_number="5555555555",
            monthly_salary=Decimal("100000.00"),
            approved_limit=Decimal("3600000.00")
        )
    
    def test_create_loan_success(self):
        data = {
            "customer_id": self.customer.customer_id,
            "loan_amount": 500000,
            "interest_rate": 10,
            "tenure": 24
        }
        response = self.client.post('/create-loan', data, format='json')
        
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_201_CREATED])
        self.assertIn('loan_approved', response.data)
    
    def test_create_loan_customer_not_found(self):
        data = {
            "customer_id": 99999,
            "loan_amount": 500000,
            "interest_rate": 10,
            "tenure": 24
        }
        response = self.client.post('/create-loan', data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ViewLoanAPITest(APITestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            first_name="View",
            last_name="Tester",
            phone_number="6666666666",
            monthly_salary=Decimal("80000.00"),
            approved_limit=Decimal("2900000.00")
        )
        self.loan = Loan.objects.create(
            customer=self.customer,
            loan_amount=Decimal("300000.00"),
            tenure=12,
            interest_rate=Decimal("10.00"),
            monthly_repayment=Decimal("26379.00"),
            start_date=date.today(),
            end_date=date.today() + timedelta(days=365),
            is_approved=True
        )
    
    def test_view_loan_success(self):
        response = self.client.get(f'/view-loan/{self.loan.loan_id}')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['loan_id'], self.loan.loan_id)
    
    def test_view_loan_not_found(self):
        response = self.client.get('/view-loan/99999')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ViewLoansAPITest(APITestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            first_name="Multiple",
            last_name="Loans",
            phone_number="7777777777",
            monthly_salary=Decimal("150000.00"),
            approved_limit=Decimal("5400000.00")
        )
        for i in range(3):
            Loan.objects.create(
                customer=self.customer,
                loan_amount=Decimal("200000.00"),
                tenure=12,
                interest_rate=Decimal("10.00"),
                monthly_repayment=Decimal("17586.00"),
                start_date=date.today(),
                end_date=date.today() + timedelta(days=365),
                is_approved=True
            )
    
    def test_view_loans_success(self):
        response = self.client.get(f'/view-loans/{self.customer.customer_id}')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 3)
    
    def test_view_loans_customer_not_found(self):
        response = self.client.get('/view-loans/99999')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
