from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookingReviewView,
    BookingViewSet,
    AdminRegistrationView,
    AdminVoicePhraseCheckView,
    AdminVoicePhraseSetupView,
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
from .workflow_views import (
    AdminReportView,
    AdminSellerListView,
    AuditLogListView,
    BillingOrderView,
    CommissionViewSet,
    InvoiceViewSet,
    ListingPlanViewSet,
    PaymentRecordViewSet,
    PaymentVerifyView,
    PropertyEnquiryViewSet,
    PropertyTransactionViewSet,
    SellerProfileView,
    SellerActivationView,
    SellerSubscriptionViewSet,
    SellerVerificationDocumentContentView,
    SellerVerificationReviewView,
    SiteVisitViewSet,
)
from .bond_views import (
    AdminCommissionBondDocumentView,
    AdminCommissionBondListView,
    AdminCommissionBondReviewView,
    BondReminderDueView,
    SellerCommissionBondDocumentView,
    SellerCommissionBondView,
)

router = DefaultRouter()
router.register('properties', PropertyViewSet, basename='property')
router.register('favorites', FavoriteViewSet, basename='favorite')
router.register('bookings', BookingViewSet, basename='booking')
router.register('notifications', NotificationViewSet, basename='notification')
router.register('enquiries', PropertyEnquiryViewSet, basename='enquiry')
router.register('site-visits', SiteVisitViewSet, basename='site-visit')
router.register('plans', ListingPlanViewSet, basename='listing-plan')
router.register('payments', PaymentRecordViewSet, basename='payment')
router.register('seller/subscriptions', SellerSubscriptionViewSet, basename='seller-subscription')
router.register('transactions', PropertyTransactionViewSet, basename='property-transaction')
router.register('invoices', InvoiceViewSet, basename='invoice')
router.register('admin/commissions', CommissionViewSet, basename='commission')

urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/password-reset/', PasswordResetRequestView.as_view(), name='password-reset'),
    path(
        'auth/password-reset/confirm/',
        PasswordResetConfirmView.as_view(),
        name='password-reset-confirm',
    ),
    path('auth/me/', MeView.as_view(), name='me'),
    path('auth/admin-voice-check/', AdminVoicePhraseCheckView.as_view(), name='admin-voice-check'),
    path('admin/voice-phrase/', AdminVoicePhraseSetupView.as_view(), name='admin-voice-phrase'),
    path('admin/users/', AdminRegistrationView.as_view(), name='admin-user-register'),
    path('seller/profile/', SellerProfileView.as_view(), name='seller-profile'),
    path('seller/activate/', SellerActivationView.as_view(), name='seller-activate'),
    path('seller/bond/', SellerCommissionBondView.as_view(), name='seller-commission-bond'),
    path('seller/bond/reminders/due/', BondReminderDueView.as_view(), name='seller-commission-bond-reminders'),
    path('seller/bond/document/', SellerCommissionBondDocumentView.as_view(), name='seller-commission-bond-document'),
    path('admin/seller-bonds/', AdminCommissionBondListView.as_view(), name='admin-commission-bond-list'),
    path('admin/seller-bonds/<int:pk>/review/', AdminCommissionBondReviewView.as_view(), name='admin-commission-bond-review'),
    path('admin/seller-bonds/<int:pk>/document/', AdminCommissionBondDocumentView.as_view(), name='admin-commission-bond-document'),
    path(
        'seller/verification-documents/<int:pk>/content/',
        SellerVerificationDocumentContentView.as_view(),
        name='seller-verification-document',
    ),
    path('admin/sellers/', AdminSellerListView.as_view(), name='admin-seller-list'),
    path(
        'admin/sellers/<int:pk>/review/',
        SellerVerificationReviewView.as_view(),
        name='seller-verification-review',
    ),
    path('payments/orders/', BillingOrderView.as_view(), name='payment-order'),
    path('payments/verify/', PaymentVerifyView.as_view(), name='payment-verify'),
    path('admin/reports/', AdminReportView.as_view(), name='admin-reports'),
    path('audit-logs/', AuditLogListView.as_view(), name='audit-log-list'),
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
