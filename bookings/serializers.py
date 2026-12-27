from rest_framework import serializers
from django.utils import timezone
from datetime import datetime
from .models import Customer, Booking, BookingService, BookingPart, Feedback


class BookingPartSerializer(serializers.ModelSerializer):
    part_name = serializers.CharField(source='spare_part.name', read_only=True)
    sku = serializers.CharField(source='spare_part.sku', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True)
    
    class Meta:
        model = BookingPart
        fields = [
            'id',
            'spare_part',
            'part_name',
            'sku',
            'quantity',
            'unit_price',
            'total_price',
            'approval_status',
            'approved_by',
            'approved_by_name',
            'approved_at',
            'price_locked_at',
            'created_at',
        ]
        read_only_fields = ['id', 'total_price', 'approved_by', 'approved_at', 'price_locked_at', 'created_at']


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ['id', 'name', 'phone', 'email', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class BookingServiceSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service.name', read_only=True)
    category_name = serializers.CharField(source='service.service_category.name', read_only=True)
    
    class Meta:
        model = BookingService
        fields = ['id', 'service', 'service_name', 'category_name', 'price', 'created_at']
        read_only_fields = ['id', 'created_at']


class BookingCreateSerializer(serializers.Serializer):
    # Customer Info
    customer_name = serializers.CharField(max_length=100)
    customer_phone = serializers.CharField(max_length=17)
    customer_email = serializers.EmailField(required=False, allow_blank=True)
    
    # Vehicle Info
    vehicle_model_id = serializers.IntegerField(required=False, allow_null=True)
    
    # Service Info
    service_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1
    )
    
    # Booking Details
    service_location = serializers.ChoiceField(choices=['home', 'shop'])
    address = serializers.CharField(required=False, allow_blank=True)
    appointment_date = serializers.DateField()
    appointment_time = serializers.TimeField()
    
    # Payment
    payment_method = serializers.ChoiceField(choices=['cash', 'razorpay'], default='cash')
    notes = serializers.CharField(required=False, allow_blank=True)
    # Optional subscription linkage for consuming visits
    subscription_id = serializers.IntegerField(required=False)
    
    def validate_customer_phone(self, value):
        import re
        cleaned = re.sub(r'[\s\-()]', '', (value or '').strip())
        if not re.fullmatch(r'\+?\d{10,15}', cleaned):
            raise serializers.ValidationError("Invalid phone number format")
        return cleaned
    
    def validate_appointment_date(self, value):
        if value < timezone.now().date():
            raise serializers.ValidationError("Appointment date cannot be in the past")
        return value
    
    def validate(self, data):
        # Validate address for home service
        if data['service_location'] == 'home' and not data.get('address'):
            raise serializers.ValidationError({"address": "Address is required for home service"})
        
        return data


class BookingListSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    booking_services = BookingServiceSerializer(many=True, read_only=True)
    booking_parts = BookingPartSerializer(many=True, read_only=True)
    vehicle_model_name = serializers.CharField(source='vehicle_model.name', read_only=True)
    vehicle_brand_name = serializers.CharField(source='vehicle_model.vehicle_brand.name', read_only=True)

    mechanic_id = serializers.IntegerField(read_only=True)
    mechanic_name = serializers.CharField(source='mechanic.get_full_name', read_only=True)

    subscription_remaining_visits = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Booking
        fields = [
            'id', 'customer', 'mechanic', 'mechanic_id', 'mechanic_name', 'vehicle_model', 'vehicle_model_name', 'vehicle_brand_name',
            'service_location', 'address', 'appointment_date',
            'appointment_time', 'total_amount', 'payment_method', 'payment_status',
            'booking_status', 'stock_deducted', 'subscription', 'subscription_remaining_visits',
            'customer_notes', 'internal_notes', 'staff_notes', 'booking_services', 'booking_parts', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_subscription_remaining_visits(self, obj):
        try:
            if not obj.subscription:
                return None
            included = obj.subscription.plan.included_visits or 0
            consumed = obj.subscription.visits_consumed or 0
            return max(0, included - consumed)
        except Exception:
            return None


class BookingDetailSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    booking_services = BookingServiceSerializer(many=True, read_only=True)
    booking_parts = BookingPartSerializer(many=True, read_only=True)
    vehicle_model_name = serializers.CharField(source='vehicle_model.name', read_only=True)
    vehicle_brand_name = serializers.CharField(source='vehicle_model.vehicle_brand.name', read_only=True)
    vehicle_type_name = serializers.CharField(source='vehicle_model.vehicle_brand.vehicle_type.name', read_only=True)
    mechanic_id = serializers.IntegerField(read_only=True)
    mechanic_name = serializers.CharField(source='mechanic.get_full_name', read_only=True)
    subscription_remaining_visits = serializers.SerializerMethodField(read_only=True)
    
    class Meta:
        model = Booking
        fields = [
            'id', 'customer', 'mechanic', 'mechanic_id', 'mechanic_name', 'vehicle_model', 'vehicle_model_name', 'vehicle_brand_name',
            'vehicle_type_name', 'service_location', 'address', 'appointment_date',
            'appointment_time', 'total_amount', 'payment_method', 'payment_status',
            'booking_status', 'stock_deducted', 'subscription', 'subscription_remaining_visits',
            'customer_notes', 'internal_notes', 'staff_notes', 'booking_services', 'booking_parts', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_subscription_remaining_visits(self, obj):
        try:
            if not obj.subscription:
                return None
            included = obj.subscription.plan.included_visits or 0
            consumed = obj.subscription.visits_consumed or 0
            return max(0, included - consumed)
        except Exception:
            return None


class FeedbackSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='booking.customer.name', read_only=True)
    booking_id_display = serializers.IntegerField(source='booking.id', read_only=True)

    class Meta:
        model = Feedback
        fields = [
            'id', 'user', 'booking', 'booking_id_display', 'customer_name', 
            'rating', 'comment', 'category', 'status', 'created_at'
        ]
        read_only_fields = ['id', 'user', 'created_at']

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5")
        return value
