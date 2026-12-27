from decimal import Decimal
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from staff.models import CashSession, CashMovement, CashReconciliation
from bookings.models import Booking, Customer
from vehicles.models import VehicleModel, VehicleBrand, VehicleType

User = get_user_model()

class CashSessionTests(APITestCase):
    def setUp(self):
        self.staff_user = User.objects.create_user(
            username='staff_test',
            password='password123',
            is_staff=True
        )
        self.admin_user = User.objects.create_user(
            username='admin_test',
            password='password123',
            is_superuser=True
        )
        
        # Setup data for booking collection
        self.customer = Customer.objects.create(name='Test Customer', phone='+919999999999')
        self.vtype = VehicleType.objects.create(name='Test Type')
        self.brand = VehicleBrand.objects.create(name='Test Brand', vehicle_type=self.vtype)
        self.vmodel = VehicleModel.objects.create(name='Test Model', vehicle_brand=self.brand)
        
        self.booking = Booking.objects.create(
            customer=self.customer,
            vehicle_model=self.vmodel,
            service_location='shop',
            appointment_date=timezone.now().date(),
            appointment_time='10:00:00',
            total_amount=Decimal('500.00'),
            payment_method='cash',
            payment_status='pending'
        )

    def test_cannot_open_duplicate_session(self):
        """Same staff opening session twice same day returns 400"""
        self.client.force_authenticate(user=self.staff_user)
        url = reverse('cash-session-start')
        
        # First opening
        resp = self.client.post(url, {'opening_balance': 1000}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        
        # Second opening
        resp = self.client.post(url, {'opening_balance': 1000}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(resp.data.get('error'))

    def test_cash_collection_updates_booking_payment_status(self):
        """After collect, booking.payment_status == 'completed'"""
        self.client.force_authenticate(user=self.staff_user)
        # Open session
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        
        url = reverse('staff-payment-collect')
        data = {
            'booking_id': self.booking.id,
            'amount': 500.00
        }
        resp = self.client.post(url, data, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.payment_status, 'completed')

    def test_variance_over_100_sets_pending_approval(self):
        """Close session with variance >100 sets status='pending_approval'"""
        self.client.force_authenticate(user=self.staff_user)
        # Open with 0
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        
        # Collect 500
        self.client.post(reverse('staff-payment-collect'), {'booking_id': self.booking.id, 'amount': 500}, format='json')
        
        # Expected: 500. Actual: 700. Variance: 200 (> 100)
        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        url = reverse('cash-session-close', kwargs={'pk': session.id})
        resp = self.client.post(url, {'actual_closing_balance': 700}, format='json')
        
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'pending_approval')
        self.assertEqual(session.variance, Decimal('200.00'))

    def test_exact_zero_variance_auto_approves(self):
        """Close with exact ₹0.00 variance sets status='approved'"""
        self.client.force_authenticate(user=self.staff_user)
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        self.client.post(reverse('staff-payment-collect'), {'booking_id': self.booking.id, 'amount': 500}, format='json')

        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        url = reverse('cash-session-close', kwargs={'pk': session.id})
        resp = self.client.post(url, {'actual_closing_balance': 500}, format='json')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'approved')
        self.assertEqual(session.variance, Decimal('0.00'))

    def test_small_excess_variance_requires_manager_approval(self):
        """Close with even ₹1.00 excess sets status='pending_approval'"""
        self.client.force_authenticate(user=self.staff_user)
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        self.client.post(reverse('staff-payment-collect'), {'booking_id': self.booking.id, 'amount': 500}, format='json')

        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        url = reverse('cash-session-close', kwargs={'pk': session.id})
        resp = self.client.post(url, {'actual_closing_balance': 501}, format='json')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'pending_approval')
        self.assertEqual(session.variance, Decimal('1.00'))

    def test_small_shortage_variance_requires_manager_approval_and_can_be_flagged(self):
        """Close with ₹50.00 shortage goes to pending_approval and manager can flag it"""
        self.client.force_authenticate(user=self.staff_user)
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        self.client.post(reverse('staff-payment-collect'), {'booking_id': self.booking.id, 'amount': 500}, format='json')

        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        close_url = reverse('cash-session-close', kwargs={'pk': session.id})
        resp = self.client.post(close_url, {'actual_closing_balance': 450}, format='json')

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'pending_approval')
        self.assertEqual(session.variance, Decimal('-50.00'))

        # Staff cannot self-approve/flag
        approve_url = reverse('cash-session-approve', kwargs={'pk': session.id})
        resp_self = self.client.post(approve_url, {'approved': True}, format='json')
        self.assertEqual(resp_self.status_code, status.HTTP_403_FORBIDDEN)

        # Manager/Admin flags the ₹50 shortage with notes
        manager_user = User.objects.create_user(
            username='manager_cash_test',
            password='password123',
            is_staff=True,
            is_manager=True,
        )
        self.client.force_authenticate(user=manager_user)
        resp_flag = self.client.post(
            approve_url,
            {'approved': False, 'notes': '₹50 shortage - follow up'},
            format='json'
        )
        self.assertEqual(resp_flag.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'flagged')
        self.assertEqual(session.approved_by, manager_user)
        self.assertEqual(session.approval_notes, '₹50 shortage - follow up')

    def test_manager_can_approve_non_zero_excess_session(self):
        """Close with ₹50.00 excess goes to pending_approval and manager can approve it"""
        self.client.force_authenticate(user=self.staff_user)
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        self.client.post(reverse('staff-payment-collect'), {'booking_id': self.booking.id, 'amount': 500}, format='json')

        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        self.client.post(reverse('cash-session-close', kwargs={'pk': session.id}), {'actual_closing_balance': 550}, format='json')
        session.refresh_from_db()
        self.assertEqual(session.status, 'pending_approval')
        self.assertEqual(session.variance, Decimal('50.00'))

        manager_user = User.objects.create_user(
            username='manager_cash_approve',
            password='password123',
            is_staff=True,
            is_manager=True,
        )
        self.client.force_authenticate(user=manager_user)
        resp = self.client.post(
            reverse('cash-session-approve', kwargs={'pk': session.id}),
            {'approved': True, 'notes': 'Customer left ₹50 tip'},
            format='json'
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        session.refresh_from_db()
        self.assertEqual(session.status, 'approved')
        self.assertEqual(session.approved_by, manager_user)
        self.assertEqual(session.approval_notes, 'Customer left ₹50 tip')

    def test_cannot_add_movement_to_closed_session(self):
        """Adding movement after session closed returns 400"""
        self.client.force_authenticate(user=self.staff_user)
        # Open
        self.client.post(reverse('cash-session-start'), {'opening_balance': 0}, format='json')
        session = CashSession.objects.filter(staff=self.staff_user, status='open').first()
        
        # Close
        self.client.post(reverse('cash-session-close', kwargs={'pk': session.id}), {'actual_closing_balance': 0}, format='json')
        
        # Try to collect
        url = reverse('staff-payment-collect')
        # We need another booking to avoid "already collected" error if that's checked first
        booking2 = Booking.objects.create(
            customer=self.customer,
            vehicle_model=self.vmodel,
            service_location='shop',
            appointment_date=timezone.now().date(),
            appointment_time='11:00:00',
            total_amount=Decimal('100.00'),
            payment_method='cash'
        )
        
        resp = self.client.post(url, {'booking_id': booking2.id, 'amount': 100}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No open cash session', resp.data.get('message', ''))
