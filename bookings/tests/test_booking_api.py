from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()


class BookingAPITests(APITestCase):
    def test_booking_list_requires_authentication(self):
        url = reverse('booking-list')
        # Unauthenticated requests are rejected with 401
        unauth_resp = self.client.get(url)
        self.assertEqual(unauth_resp.status_code, 401)

        user = User.objects.create_user(username='bk_api_u1', email='bk_api_u1@example.com', password='pw')
        self.client.force_authenticate(user=user)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data.get('error'))
        self.assertEqual(data.get('data'), [])
