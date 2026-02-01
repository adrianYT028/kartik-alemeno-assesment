from decimal import Decimal, ROUND_HALF_UP
from datetime import date
from dateutil.relativedelta import relativedelta
from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response

from .models import Customer, Loan
from .serializers import (
    CustomerRegistrationSerializer,
    CustomerResponseSerializer,
    CheckEligibilityRequestSerializer,
    CheckEligibilityResponseSerializer,
    CreateLoanRequestSerializer,
    CreateLoanResponseSerializer,
    LoanDetailSerializer,
    LoanListSerializer,
)


def round_to_nearest_lakh(amount):
    lakh = Decimal('100000')
    return (amount / lakh).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * lakh


def calculate_emi(principal, annual_rate, tenure_months):
    # EMI = P * r * (1+r)^n / ((1+r)^n - 1)
    if annual_rate == 0:
        return principal / Decimal(str(tenure_months))
    
    monthly_rate = Decimal(str(annual_rate)) / Decimal('12') / Decimal('100')
    n = tenure_months
    compound_factor = (1 + monthly_rate) ** n
    emi = principal * monthly_rate * compound_factor / (compound_factor - 1)
    
    return emi.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def calculate_credit_score(customer):
    loans = Loan.objects.filter(customer=customer)
    
    if not loans.exists():
        return 50  # new customer gets moderate score
    
    total_loans = loans.count()
    current_year = timezone.now().year
    
    # component 1: EMIs paid on time (max 25 pts)
    total_emis = sum(loan.tenure for loan in loans)
    emis_paid_on_time = sum(loan.emis_paid_on_time for loan in loans)
    
    if total_emis > 0:
        on_time_ratio = Decimal(str(emis_paid_on_time)) / Decimal(str(total_emis))
        score_component_1 = float(on_time_ratio * 25)
    else:
        score_component_1 = 0
    
    # component 2: number of loans (max 20 pts)
    if total_loans <= 3:
        score_component_2 = total_loans * 6
    elif total_loans <= 6:
        score_component_2 = 15
    else:
        score_component_2 = max(0, 20 - (total_loans - 6) * 2)
    
    # component 3: loan activity current year (max 20 pts)
    current_year_loans = loans.filter(start_date__year=current_year).count()
    if current_year_loans <= 2:
        score_component_3 = 20
    elif current_year_loans <= 4:
        score_component_3 = 15
    else:
        score_component_3 = max(0, 20 - (current_year_loans - 2) * 3)
    
    # component 4: loan volume vs limit (max 20 pts)
    total_loan_volume = loans.aggregate(total=Sum('loan_amount'))['total'] or Decimal('0')
    if customer.approved_limit > 0:
        volume_ratio = float(total_loan_volume / customer.approved_limit)
        if volume_ratio <= 0.5:
            score_component_4 = 20
        elif volume_ratio <= 0.75:
            score_component_4 = 15
        elif volume_ratio <= 1.0:
            score_component_4 = 10
        else:
            score_component_4 = max(0, 10 - (volume_ratio - 1) * 10)
    else:
        score_component_4 = 10
    
    # component 5: active loans (max 15 pts)
    active_loans = [loan for loan in loans if loan.is_active]
    if len(active_loans) == 0:
        score_component_5 = 15
    elif len(active_loans) <= 2:
        score_component_5 = 12
    elif len(active_loans) <= 4:
        score_component_5 = 8
    else:
        score_component_5 = 5
    
    credit_score = score_component_1 + score_component_2 + score_component_3 + score_component_4 + score_component_5
    return max(0, min(100, int(credit_score)))


def check_loan_eligibility(customer, loan_amount, interest_rate, tenure):
    credit_score = calculate_credit_score(customer)
    
    active_loans = Loan.objects.filter(
        customer=customer,
        is_approved=True,
        end_date__gte=timezone.now().date()
    )
    current_total_emi = sum(loan.monthly_repayment for loan in active_loans)
    current_loan_sum = sum(loan.loan_amount for loan in active_loans)
    
    if current_loan_sum + loan_amount > customer.approved_limit:
        return False, interest_rate, "Total loan amount exceeds approved limit"
    
    new_emi = calculate_emi(loan_amount, interest_rate, tenure)
    total_emi_with_new = current_total_emi + new_emi
    
    if total_emi_with_new > customer.monthly_salary * Decimal('0.5'):
        return False, interest_rate, "Total EMIs would exceed 50% of monthly salary"
    
    corrected_rate = interest_rate
    
    if credit_score > 50:
        return True, corrected_rate, "Loan approved"
    elif credit_score > 30:
        corrected_rate = max(interest_rate, Decimal('12.00'))
        return True, corrected_rate, "Loan approved with corrected interest rate (min 12%)"
    elif credit_score > 10:
        corrected_rate = max(interest_rate, Decimal('16.00'))
        return True, corrected_rate, "Loan approved with corrected interest rate (min 16%)"
    else:
        return False, interest_rate, "Credit score too low for loan approval"


class RegisterCustomerView(APIView):
    def post(self, request):
        serializer = CustomerRegistrationSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid input", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        data = serializer.validated_data
        monthly_salary = data['monthly_income']
        
        approved_limit = round_to_nearest_lakh(Decimal('36') * monthly_salary)
        
        customer = Customer.objects.create(
            first_name=data['first_name'],
            last_name=data['last_name'],
            phone_number=data['phone_number'],
            monthly_salary=monthly_salary,
            approved_limit=approved_limit,
            current_debt=Decimal('0.00')
        )
        
        response_serializer = CustomerResponseSerializer(customer)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)


class CheckEligibilityView(APIView):
    def post(self, request):
        serializer = CheckEligibilityRequestSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid input", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        data = serializer.validated_data
        
        try:
            customer = Customer.objects.get(customer_id=data['customer_id'])
        except Customer.DoesNotExist:
            return Response(
                {"error": f"Customer with ID {data['customer_id']} not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        loan_amount = data['loan_amount']
        interest_rate = data['interest_rate']
        tenure = data['tenure']
        
        approval, corrected_rate, message = check_loan_eligibility(
            customer, loan_amount, interest_rate, tenure
        )
        
        monthly_installment = calculate_emi(loan_amount, corrected_rate, tenure)
        
        response_data = {
            'customer_id': customer.customer_id,
            'approval': approval,
            'interest_rate': interest_rate,
            'corrected_interest_rate': corrected_rate,
            'tenure': tenure,
            'monthly_installment': monthly_installment,
            'message': message
        }
        
        response_serializer = CheckEligibilityResponseSerializer(data=response_data)
        response_serializer.is_valid()
        
        return Response(response_data, status=status.HTTP_200_OK)


class CreateLoanView(APIView):
    def post(self, request):
        serializer = CreateLoanRequestSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid input", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        data = serializer.validated_data
        
        try:
            customer = Customer.objects.get(customer_id=data['customer_id'])
        except Customer.DoesNotExist:
            return Response(
                {"error": f"Customer with ID {data['customer_id']} not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        loan_amount = data['loan_amount']
        interest_rate = data['interest_rate']
        tenure = data['tenure']
        
        approval, corrected_rate, message = check_loan_eligibility(
            customer, loan_amount, interest_rate, tenure
        )
        
        if not approval:
            response_data = {
                'loan_id': None,
                'customer_id': customer.customer_id,
                'loan_approved': False,
                'message': message,
                'monthly_installment': None
            }
            return Response(response_data, status=status.HTTP_200_OK)
        
        monthly_installment = calculate_emi(loan_amount, corrected_rate, tenure)
        
        start_date = date.today()
        end_date = start_date + relativedelta(months=tenure)
        
        loan = Loan.objects.create(
            customer=customer,
            loan_amount=loan_amount,
            tenure=tenure,
            interest_rate=corrected_rate,
            monthly_repayment=monthly_installment,
            emis_paid_on_time=0,
            start_date=start_date,
            end_date=end_date,
            is_approved=True
        )
        
        customer.current_debt += loan_amount
        customer.save()
        
        response_data = {
            'loan_id': loan.loan_id,
            'customer_id': customer.customer_id,
            'loan_approved': True,
            'message': message,
            'monthly_installment': monthly_installment
        }
        
        return Response(response_data, status=status.HTTP_201_CREATED)


class ViewLoanView(APIView):
    def get(self, request, loan_id):
        try:
            loan = Loan.objects.select_related('customer').get(loan_id=loan_id)
        except Loan.DoesNotExist:
            return Response(
                {"error": f"Loan with ID {loan_id} not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        serializer = LoanDetailSerializer(loan)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ViewLoansView(APIView):
    def get(self, request, customer_id):
        try:
            customer = Customer.objects.get(customer_id=customer_id)
        except Customer.DoesNotExist:
            return Response(
                {"error": f"Customer with ID {customer_id} not found"},
                status=status.HTTP_404_NOT_FOUND
            )
        
        loans = Loan.objects.filter(
            customer=customer,
            is_approved=True
        )
        
        serializer = LoanListSerializer(loans, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
