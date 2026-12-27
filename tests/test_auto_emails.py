from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from bookings.models import Booking, BookingService, Customer
from services.models import Service, ServiceCategory
from spare_parts.models import Order, OrderItem, SparePart, SparePartBrand, SparePartCategory
from staff.models import CashSession
from subscriptions.models import Plan, PlanBenefit, Subscription
from vehicles.models import VehicleBrand, VehicleModel, VehicleType

User = get_user_model()


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AutoConfirmationEmailTests(APITestCase):
    def setUp(self):
        mail.outbox.clear()
        self.manager = User.objects.create_user(
            username='mgr_email',
            email='mgr@repairmybike.in',
            password='Password123!',
            is_staff=True,
            is_manager=True,
        )
        self.customer_user = User.objects.create_user(
            username='ramesh_email',
            email='ramesh@repairmybike.in',
            password='Password123!',
            phone_number='+919810000001',
            first_name='Ramesh',
            last_name='Sharma',
        )
        self.customer = Customer.objects.create(
            name='Ramesh Sharma',
            phone='+919810000001',
            email='ramesh@repairmybike.in',
        )

    def test_subscription_approval_sends_confirmation_email_with_services_left(self):
        sc = ServiceCategory.objects.create(name='Maintenance')
        svc = Service.objects.create(service_category=sc, name='General Bike Inspection')
        plan = Plan.objects.create(
            name='Basic Care Quarterly',
            price=Decimal('999.00'),
            billing_period='quarterly',
            included_visits=3,
            active=True,
        )
        plan.included_services.add(svc)
        PlanBenefit.objects.create(plan=plan, text='Priority booking slots', is_active=True)

        sub = Subscription.objects.create(
            user=self.customer_user,
            plan=plan,
            contact_email='ramesh@repairmybike.in',
            contact_phone='+919810000001',
            status='pending',
        )

        self.client.force_authenticate(user=self.manager)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(f'/api/subscriptions/subscriptions/{sub.id}/approve/', {}, format='json')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ['ramesh@repairmybike.in'])
        self.assertIn('Subscription Confirmed', sent.subject)
        self.assertIn('3 of 3 visits remaining', sent.body)
        self.assertIn('General Bike Inspection', sent.body)
        self.assertIn('Priority booking slots', sent.body)
        pdf_atts = [a for a in sent.attachments if isinstance(a, tuple) and a[2] == 'application/pdf']
        self.assertEqual(len(pdf_atts), 1)
        fname, content, mime = pdf_atts[0]
        self.assertTrue(fname.endswith('.pdf'))
        self.assertEqual(mime, 'application/pdf')
        self.assertTrue(content.startswith(b'%PDF'))

    def test_booking_cash_collection_sends_receipt_email(self):
        vt = VehicleType.objects.create(name='Bike')
        vb = VehicleBrand.objects.create(vehicle_type=vt, name='Royal Enfield')
        vm = VehicleModel.objects.create(vehicle_brand=vb, name='Classic 350')
        sc = ServiceCategory.objects.create(name='Maintenance')
        svc = Service.objects.create(service_category=sc, name='General Service')

        booking = Booking.objects.create(
            customer=self.customer,
            vehicle_model=vm,
            service_location='shop',
            appointment_date=timezone.now().date(),
            appointment_time='10:00:00',
            total_amount=Decimal('350.00'),
            payment_method='cash',
            payment_status='pending',
        )
        BookingService.objects.create(booking=booking, service=svc, price=Decimal('350.00'))
        CashSession.objects.create(
            staff=self.manager,
            date=timezone.now().date(),
            opening_balance=Decimal('0.00'),
            status='open',
        )

        self.client.force_authenticate(user=self.manager)
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(
                '/api/staff/payments/collect/',
                {'booking_id': booking.id, 'amount': '350.00'},
                format='json',
            )

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ['ramesh@repairmybike.in'])
        self.assertIn('Cash Payment Receipt', sent.subject)
        self.assertIn('General Service', sent.body)
        self.assertIn('350.00', sent.body)
        pdf_atts = [a for a in sent.attachments if isinstance(a, tuple) and a[2] == 'application/pdf']
        self.assertEqual(len(pdf_atts), 1)
        fname, content, mime = pdf_atts[0]
        self.assertTrue(fname.endswith('.pdf'))
        self.assertEqual(mime, 'application/pdf')
        self.assertTrue(content.startswith(b'%PDF'))

    def test_order_confirm_and_cash_paid_send_confirmation_emails(self):
        cat = SparePartCategory.objects.create(name='Filters', slug='filters')
        brand = SparePartBrand.objects.create(name='Bosch', slug='bosch')
        part = SparePart.objects.create(
            category=cat,
            brand=brand,
            name='Oil Filter',
            slug='oil-filter',
            sku='OF-100',
            mrp=Decimal('250.00'),
            sale_price=Decimal('200.00'),
            stock_qty=10,
            in_stock=True,
        )
        order = Order.objects.create(
            session_id='ord-email-1',
            user=self.customer_user,
            customer_name='Ramesh Sharma',
            phone='+919810000001',
            address='Sector 14, Gurgaon',
            amount_total=Decimal('400.00'),
            payment_method='cash',
            payment_status='cash_due',
            status='created',
        )
        OrderItem.objects.create(
            order=order,
            spare_part=part,
            quantity=2,
            unit_price=Decimal('200.00'),
        )

        self.client.force_authenticate(user=self.manager)
        with self.captureOnCommitCallbacks(execute=True):
            r1 = self.client.post(
                f'/api/spare-parts/orders/{order.id}/transition-status/',
                {'status': 'confirmed'},
                format='json',
            )
            r2 = self.client.post(
                f'/api/spare-parts/orders/{order.id}/mark-cash-paid/',
                {'amount_received': '400.00'},
                format='json',
            )

        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any('Confirmed' in s for s in subjects), subjects)
        paid_msgs = [m for m in mail.outbox if 'Paid in Cash' in m.subject]
        self.assertGreaterEqual(len(paid_msgs), 1, subjects)
        self.assertIn('Oil Filter', paid_msgs[0].body)
        self.assertIn('400.00', paid_msgs[0].body)
        pdf_atts = [a for a in paid_msgs[0].attachments if isinstance(a, tuple) and a[2] == 'application/pdf']
        self.assertEqual(len(pdf_atts), 1)
        fname, content, mime = pdf_atts[0]
        self.assertTrue(fname.endswith('.pdf'))
        self.assertEqual(mime, 'application/pdf')
        self.assertTrue(content.startswith(b'%PDF'))
