from io import BytesIO

from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Prefetch, Q
from django.db import transaction
from django.core.mail import send_mail
from django.http import FileResponse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Booking, Favorite, Notification, Property, PropertyMedia
from .permissions import IsAdmin, IsBuyer, IsSeller, has_role
from .serializers import (
    BookingSerializer,
    AdminRegistrationSerializer,
    FavoriteSerializer,
    NotificationSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PropertySerializer,
    RegistrationSerializer,
    UserSerializer,
)


def notify_admins(message, *, booking=None, prop=None):
    admin_users = get_user_model().objects.filter(Q(is_staff=True) | Q(is_superuser=True))
    Notification.objects.bulk_create([
        Notification(
            recipient=admin,
            booking=booking,
            property=prop,
            message=message,
        )
        for admin in admin_users
    ])


def property_media_prefetch(lookup='media'):
    return Prefetch(
        lookup,
        queryset=PropertyMedia.objects.defer('blob'),
        to_attr='media_metadata',
    )


class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [permissions.AllowAny]


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AdminRegistrationView(generics.CreateAPIView):
    serializer_class = AdminRegistrationSerializer
    permission_classes = [IsAdmin]

class PropertyMediaContentView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, pk):
        try:
            media = PropertyMedia.objects.select_related(
                'property',
                'property__seller',
            ).get(pk=pk)
        except PropertyMedia.DoesNotExist:
            raise NotFound('Property media not found.')

        is_admin = has_role(request.user, 'admin')
        is_owner = has_role(request.user, 'seller') and media.property.seller_id == request.user.id
        if not is_admin and not is_owner and (
            media.property.status not in [Property.Status.APPROVED, Property.Status.SOLD]
            or media.media_type == PropertyMedia.MediaType.DOCUMENT
        ):
            raise NotFound('Property media not found.')

        response = FileResponse(
            BytesIO(bytes(media.blob)),
            as_attachment=media.media_type == PropertyMedia.MediaType.DOCUMENT,
            filename=media.file_name,
            content_type=media.content_type,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        users = get_user_model().objects.filter(
            email__iexact=email,
            is_active=True,
        )
        for user in users:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = (
                f'{settings.FRONTEND_URL}/password-reset/confirm'
                f'?uid={uid}&token={token}'
            )
            send_mail(
                subject='Reset your Haven Properties password',
                message=(
                    f'Hello {user.first_name or user.username},\n\n'
                    f'Use this link to reset your password:\n{reset_url}\n\n'
                    'If you did not request a reset, you can ignore this email.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        return Response({
            'detail': 'If an account exists for this email, a password reset link has been sent.',
        })


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'password_reset_confirm'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Your password has been reset. You can now sign in.'})


class PropertyViewSet(viewsets.ModelViewSet):
    serializer_class = PropertySerializer

    def get_queryset(self):
        user = self.request.user
        queryset = Property.objects.select_related('seller').prefetch_related(
            property_media_prefetch(),
        )
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(seller=user)
        return queryset.filter(
            status__in=[Property.Status.APPROVED, Property.Status.SOLD],
        )

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [permissions.IsAuthenticated()]
        if self.action in ['mine', 'mark_sold']:
            return [IsSeller()]
        return [permissions.AllowAny()]

    def perform_create(self, serializer):
        if not has_role(self.request.user, 'seller'):
            raise PermissionDenied('Only seller accounts can submit properties.')
        prop = serializer.save(seller=self.request.user)
        notify_admins(f'New property submitted for review: {prop.title}', prop=prop)

    def perform_update(self, serializer):
        prop = self.get_object()
        if not has_role(self.request.user, 'seller') or prop.seller_id != self.request.user.id:
            raise PermissionDenied('You can only edit your own property.')
        if prop.status == Property.Status.SOLD:
            raise ValidationError('Sold properties cannot be edited.')
        prop = serializer.save()
        notify_admins(f'Updated property submitted for review: {prop.title}', prop=prop)

    def perform_destroy(self, instance):
        if not has_role(self.request.user, 'seller') or instance.seller_id != self.request.user.id:
            raise PermissionDenied('You can only remove your own property.')
        if instance.status in [Property.Status.APPROVED, Property.Status.SOLD]:
            raise ValidationError('Approved or sold properties cannot be deleted.')
        instance.delete()

    @action(detail=False, methods=['get'], permission_classes=[IsSeller], url_path='mine')
    def mine(self, request):
        queryset = Property.objects.filter(seller=request.user).prefetch_related(
            property_media_prefetch(),
        )
        return Response(self.get_serializer(queryset, many=True).data)

    @action(detail=True, methods=['post'], url_path='mark-sold')
    def mark_sold(self, request, pk=None):
        prop = self.get_object()
        if prop.seller_id != request.user.id:
            raise PermissionDenied('You can only mark your own property as sold.')
        if prop.status != Property.Status.APPROVED:
            raise ValidationError('Only approved properties can be marked as sold.')
        prop.status = Property.Status.SOLD
        prop.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(prop).data)


class PropertyReviewView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        try:
            prop = Property.objects.prefetch_related(property_media_prefetch()).get(pk=pk)
        except Property.DoesNotExist:
            return Response({'detail': 'Property not found.'}, status=status.HTTP_404_NOT_FOUND)

        decision = request.data.get('status')
        if decision not in [Property.Status.APPROVED, Property.Status.REJECTED]:
            raise ValidationError({'status': 'Choose approved or rejected.'})
        if prop.status != Property.Status.PENDING:
            raise ValidationError({'status': 'Only pending properties can be reviewed.'})
        prop.status = decision
        prop.rejection_reason = (
            str(request.data.get('reason', '')).strip()
            if decision == Property.Status.REJECTED
            else ''
        )
        prop.save(update_fields=['status', 'rejection_reason', 'updated_at'])
        Notification.objects.create(
            recipient=prop.seller,
            property=prop,
            message=f'Your property "{prop.title}" was {decision}.'
            + (f' Reason: {prop.rejection_reason}' if prop.rejection_reason else ''),
        )
        return Response(PropertySerializer(prop, context={'request': request}).data)


class FavoriteViewSet(viewsets.ModelViewSet):
    serializer_class = FavoriteSerializer
    permission_classes = [IsBuyer]
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    def get_queryset(self):
        return Favorite.objects.filter(
            buyer=self.request.user,
            property__status=Property.Status.APPROVED,
        ).select_related('property', 'property__seller').prefetch_related(
            property_media_prefetch('property__media'),
        )

    def perform_create(self, serializer):
        _, created = Favorite.objects.get_or_create(
            buyer=self.request.user,
            property=serializer.validated_data['property'],
        )
        if not created:
            raise ValidationError({'property_id': 'This property is already in your watchlist.'})


class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        queryset = Booking.objects.select_related(
            'property', 'property__seller', 'buyer', 'reviewed_by',
        ).prefetch_related(property_media_prefetch('property__media'))
        if has_role(user, 'admin'):
            return queryset
        if has_role(user, 'seller'):
            return queryset.filter(property__seller=user, status=Booking.Status.APPROVED)
        if has_role(user, 'buyer'):
            return queryset.filter(buyer=user)
        return queryset.none()

    def get_permissions(self):
        if self.action == 'create':
            return [IsBuyer()]
        return [permissions.IsAuthenticated()]

    def perform_create(self, serializer):
        booking = serializer.save(buyer=self.request.user)
        notify_admins(
            f'New booking request for {booking.property.title}.',
            booking=booking,
            prop=booking.property,
        )


class BookingReviewView(APIView):
    permission_classes = [IsAdmin]

    @transaction.atomic
    def post(self, request, pk):
        try:
            booking = Booking.objects.select_for_update().select_related(
                'buyer', 'property', 'property__seller',
            ).get(pk=pk)
        except Booking.DoesNotExist:
            return Response({'detail': 'Booking not found.'}, status=status.HTTP_404_NOT_FOUND)
        decision = request.data.get('status')
        if decision not in [Booking.Status.APPROVED, Booking.Status.REJECTED]:
            raise ValidationError({'status': 'Choose approved or rejected.'})
        if booking.status != Booking.Status.PENDING:
            raise ValidationError({'status': 'Only pending bookings can be reviewed.'})
        booking.status = decision
        booking.reviewed_by = request.user
        booking.reviewed_at = timezone.now()
        booking.save(update_fields=['status', 'reviewed_by', 'reviewed_at'])
        Notification.objects.create(
            recipient=booking.buyer,
            booking=booking,
            property=booking.property,
            message=f'Your request for "{booking.property.title}" was {decision}.',
        )
        if decision == Booking.Status.APPROVED:
            Notification.objects.create(
                recipient=booking.property.seller,
                booking=booking,
                property=booking.property,
                message=f'A booking for "{booking.property.title}" was approved.',
            )
        return Response(BookingSerializer(booking, context={'request': request}).data)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class NotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, recipient=request.user)
        except Notification.DoesNotExist:
            return Response({'detail': 'Notification not found.'}, status=status.HTTP_404_NOT_FOUND)
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
        return Response(NotificationSerializer(notification).data)
