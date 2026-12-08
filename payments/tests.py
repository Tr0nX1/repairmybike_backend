from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient
from bookings.models import Booking, Customer
from vehicles.models import VehicleType, VehicleBrand, VehicleModel

User = get_user_model()


class PaymentOwnershipTestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user_a = User.objects.create_user(
            username='pay_user_a',
            email='paya@example.com',
            phone_number='+919999000001',
            password='Password123!'
        )
        self.user_b = User.objects.create_user(
            username='pay_user_b',
            email='payb@example.com',
            phone_number='+919999000002',
            password='Password123!'
        )
        v_type = VehicleType.objects.create(name='Bike')
        v_brand = VehicleBrand.objects.create(name='Honda', vehicle_type=v_type)
        v_model = VehicleModel.objects.create(name='Shine', vehicle_brand=v_brand)
        self.customer_b = Customer.objects.create(
            name='Customer B',
            phone='+919999000002',
            email='payb@example.com'
        )
        self.booking_b = Booking.objects.create(
            customer=self.customer_b,
            vehicle_model=v_model,
            service_location='shop',
            appointment_date='2026-12-20',
            appointment_time='10:00:00',
            total_amount=Decimal('500.00'),
        )

    @override_settings(RAZORPAY_ENABLED=True, RAZORPAY_KEY_ID='rzp_test', RAZORPAY_KEY_SECRET='rzp_secret')
    def test_user_cannot_create_razorpay_order_for_other_users_booking(self):
        self.client.force_authenticate(user=self.user_a)
        res = self.client.post(
            '/api/payments/payments/razorpay/create-order/',
            {'booking_id': self.booking_b.id},
            format='json'
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
