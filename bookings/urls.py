from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import BookingViewSet, QuickServiceWalkInView

router = DefaultRouter()
# Standardize on /api/bookings/bookings/ for all actions
router.register(r'bookings', BookingViewSet, basename='booking')

urlpatterns = [
    path('quick-service/', QuickServiceWalkInView.as_view(), name='booking-quick-service'),
    path('', include(router.urls)),
]