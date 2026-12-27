from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from services.models import Service, ServiceCategory, ServicePricing
from spare_parts.models import SparePart, SparePartBrand, SparePartCategory
from subscriptions.models import Plan, Subscription
from vehicles.models import VehicleBrand, VehicleModel, VehicleType

User = get_user_model()


class QARegressionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.mechanic = User.objects.create_user(
            username='qa_mech_unit',
            email='qa_mech_unit@example.com',
            password='pw',
            is_staff=True,
            is_manager=False,
        )
        self.manager = User.objects.create_user(
            username='qa_mgr_unit',
            email='qa_mgr_unit@example.com',
            password='pw',
            is_staff=True,
            is_manager=True,
        )
        self.vt = VehicleType.objects.create(name='Scooter')
        self.vb = VehicleBrand.objects.create(name='Honda', vehicle_type=self.vt)
        self.vm = VehicleModel.objects.create(name='Activa', vehicle_brand=self.vb)
        self.cat = ServiceCategory.objects.create(name='General')
        self.srv = Service.objects.create(service_category=self.cat, name='Oil Service')
        ServicePricing.objects.create(service=self.srv, vehicle_model=self.vm, price=Decimal('399.00'))

        self.sp_cat = SparePartCategory.objects.create(name='Brakes', slug='brakes')
        self.sp_brand = SparePartBrand.objects.create(name='Bosch', slug='bosch')
        self.part = SparePart.objects.create(
            category=self.sp_cat,
            brand=self.sp_brand,
            name='Brake Pad',
            slug='brake-pad-qa',
            sku='QA-BP-1',
            mrp=Decimal('200.00'),
            sale_price=Decimal('150.00'),
            stock_qty=5,
            in_stock=True,
        )

    def test_mechanic_blocked_from_manager_only_endpoints(self):
        self.client.force_authenticate(user=self.mechanic)
        for path in [
            '/api/auth/customers/',
            '/api/auth/staff-directory/',
            '/api/payments/payments/',
            '/api/staff/reports/?range=30d',
        ]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN, msg=f'Expected 403 on {path}')

        self.client.force_authenticate(user=self.manager)
        for path in [
            '/api/auth/customers/',
            '/api/auth/staff-directory/',
            '/api/payments/payments/',
            '/api/staff/reports/?range=30d',
        ]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, status.HTTP_200_OK, msg=f'Expected 200 for manager on {path}')

    def test_walk_in_booking_creation_and_reports(self):
        self.client.force_authenticate(user=self.manager)
        bad = self.client.post('/api/bookings/quick-service/', {'phone': '123', 'service_ids': [self.srv.id]}, format='json')
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        ok = self.client.post(
            '/api/bookings/quick-service/',
            {'phone': '+919000000055', 'service_ids': [self.srv.id], 'vehicle_type': 'scooter'},
            format='json',
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        self.assertFalse(ok.data['error'])
        self.assertIn('id', ok.data['data'])

        rep = self.client.get('/api/staff/reports/?range=7d')
        self.assertEqual(rep.status_code, status.HTTP_200_OK)
        self.assertIn('summary', rep.data['data'])
        self.assertEqual(rep.data['data']['summary']['total_bookings'], 1)

    def test_quick_service_phone_validation(self):
        headers = {'HTTP_X_GUEST_ID': '11111111-1111-1111-1111-111111111111'}
        bad = self.client.post(
            '/api/quick-service/requests/',
            {'name': 'Test', 'phone_number': 'abc'},
            format='json',
            **headers,
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        ok = self.client.post(
            '/api/quick-service/requests/',
            {'name': 'Valid User', 'phone_number': '+91 90000-00088'},
            format='json',
            **headers,
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)

    def test_cart_add_and_update_enforce_stock_qty(self):
        over = self.client.post(
            '/api/spare-parts/cart/add/',
            {'session_id': 'qa_cart_s1', 'spare_part_id': self.part.id, 'quantity': 99},
            format='json',
        )
        self.assertEqual(over.status_code, status.HTTP_400_BAD_REQUEST)

        ok = self.client.post(
            '/api/spare-parts/cart/add/',
            {'session_id': 'qa_cart_s1', 'spare_part_id': self.part.id, 'quantity': 3},
            format='json',
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        item_id = ok.data['data']['items'][0]['id']

        over_accum = self.client.post(
            '/api/spare-parts/cart/add/',
            {'session_id': 'qa_cart_s1', 'spare_part_id': self.part.id, 'quantity': 3},
            format='json',
        )
        self.assertEqual(over_accum.status_code, status.HTTP_400_BAD_REQUEST)

        over_update = self.client.patch(
            '/api/spare-parts/cart/update_item/',
            {'session_id': 'qa_cart_s1', 'item_id': item_id, 'quantity': 6},
            format='json',
        )
        self.assertEqual(over_update.status_code, status.HTTP_400_BAD_REQUEST)

    def test_subscriptions_public_plans_and_auth_purchase(self):
        plan = Plan.objects.create(
            name='Gold Plan',
            price=Decimal('999.00'),
            billing_period='monthly',
            included_visits=2,
            active=True,
        )
        cust1 = User.objects.create_user(
            username='sub_c1', email='sub_c1@example.com', password='pw',
            is_staff=False, is_manager=False,
        )
        cust2 = User.objects.create_user(
            username='sub_c2', email='sub_c2@example.com', password='pw',
            is_staff=False, is_manager=False,
        )
        other_sub = Subscription.objects.create(user=cust2, plan=plan, status='pending')

        # Anonymous user can view plans, cannot view or create subscriptions
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/subscriptions/plans/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get('/api/subscriptions/subscriptions/').status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            self.client.post('/api/subscriptions/subscriptions/', {'plan': plan.id}, format='json').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Authenticated customer sees only own subscriptions (cannot bypass via query params)
        self.client.force_authenticate(user=cust1)
        list_resp = self.client.get(f'/api/subscriptions/subscriptions/?user_id={cust2.id}')
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data['data'], [])
        self.assertEqual(
            self.client.get(f'/api/subscriptions/subscriptions/{other_sub.id}/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Authenticated purchase binds user=request.user and forces status='pending'
        buy_resp = self.client.post(
            '/api/subscriptions/subscriptions/',
            {
                'plan': plan.id,
                'contact_phone': '+91 98765 43210',
                'status': 'active',
                'user': cust2.id,
            },
            format='json',
        )
        self.assertEqual(buy_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(buy_resp.data['data']['status'], 'pending')
        self.assertEqual(buy_resp.data['data']['user'], cust1.id)

        # Manager sees all subscriptions
        self.client.force_authenticate(user=self.manager)
        mgr_list = self.client.get('/api/subscriptions/subscriptions/')
        self.assertEqual(mgr_list.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mgr_list.data['data']), 2)

    def test_walkin_rejects_inactive_service_and_booking_phone_formats(self):
        inactive_srv = Service.objects.create(
            service_category=self.cat, name='Disabled Service', active=False
        )
        self.client.force_authenticate(user=self.manager)
        resp_inactive = self.client.post(
            '/api/bookings/quick-service/',
            {'phone': '+919000000099', 'service_ids': [inactive_srv.id]},
            format='json',
        )
        self.assertEqual(resp_inactive.status_code, status.HTTP_400_BAD_REQUEST)

        # Normal booking creation accepts spaces in phone and saves customer_notes cleanly
        cust = User.objects.create_user(
            username='bk_c1', email='bk_c1@example.com', password='pw'
        )
        self.client.force_authenticate(user=cust)
        resp_bk = self.client.post(
            '/api/bookings/bookings/',
            {
                'customer_name': 'Book User',
                'customer_phone': '+91 98765 43210',
                'vehicle_model_id': self.vm.id,
                'service_ids': [self.srv.id],
                'service_location': 'shop',
                'appointment_date': timezone.localdate().isoformat(),
                'appointment_time': '11:00:00',
                'notes': 'Check chain noise',
            },
            format='json',
        )
        self.assertEqual(resp_bk.status_code, status.HTTP_201_CREATED)

    def test_mechanic_blocked_from_catalog_writes(self):
        self.client.force_authenticate(user=self.mechanic)
        for ep, payload in [
            ('/api/services/services/', {'name': 'Hack'}),
            ('/api/spare-parts/parts/', {'name': 'Hack'}),
            ('/api/cms/banners/', {'title': 'Hack'}),
            ('/api/subscriptions/plans/', {'name': 'Hack'}),
        ]:
            resp = self.client.post(ep, payload, format='json')
            self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN, msg=f'Expected 403 on {ep}')
