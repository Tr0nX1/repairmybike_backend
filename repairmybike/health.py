"""
Health check views for Railway deployment monitoring.
"""
import logging
from django.conf import settings
from django.http import JsonResponse
from django.db import connection, transaction

logger = logging.getLogger(__name__)

@transaction.non_atomic_requests
def health_check(request):
    """
    Health check endpoint for Railway deployment monitoring.
    Runs non-atomically so database connectivity issues do not trigger
    an unhandled 500 error from the global ATOMIC_REQUESTS wrapper.
    Exposes only safe status without internal network details or variable names.
    """
    db_connected = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_connected = True
    except Exception as e:
        logger.warning(f"Health check database query warning: {e}")
        db_connected = False

    return JsonResponse({
        'status': 'healthy' if db_connected else 'degraded',
        'database': 'connected' if db_connected else 'disconnected',
        'version': getattr(settings, 'APP_VERSION', '1.0.0'),
    }, status=200 if db_connected else 503)

@transaction.non_atomic_requests
def readiness_check(request):
    """
    Readiness check for Railway deployment.
    Runs non-atomically to verify application process liveness independently.
    """
    return JsonResponse({
        'status': 'ready',
        'message': 'Application is ready to serve requests'
    }, status=200)
