from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookingReviewView,
    BookingViewSet,
    AdminRegistrationView,
    FavoriteViewSet,
    MeView,
    NotificationReadView,
    NotificationViewSet,
    PropertyReviewView,
    PropertyMediaContentView,
    PropertyViewSet,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
)

router = DefaultRouter()
router.register('properties', PropertyViewSet, basename='property')
router.register('favorites', FavoriteViewSet, basename='favorite')
router.register('bookings', BookingViewSet, basename='booking')
router.register('notifications', NotificationViewSet, basename='notification')

urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/password-reset/', PasswordResetRequestView.as_view(), name='password-reset'),
    path(
        'auth/password-reset/confirm/',
        PasswordResetConfirmView.as_view(),
        name='password-reset-confirm',
    ),
    path('auth/me/', MeView.as_view(), name='me'),
    path('admin/users/', AdminRegistrationView.as_view(), name='admin-user-register'),
    path(
        'property-media/<int:pk>/content/',
        PropertyMediaContentView.as_view(),
        name='property-media-content',
    ),
    path('properties/<int:pk>/review/', PropertyReviewView.as_view(), name='property-review'),
    path('bookings/<int:pk>/review/', BookingReviewView.as_view(), name='booking-review'),
    path('notifications/<int:pk>/read/', NotificationReadView.as_view(), name='notification-read'),
    path('', include(router.urls)),
]
