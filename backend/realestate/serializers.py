import mimetypes
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.urls import reverse
from django.utils.encoding import force_str
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from .models import (
    AuditLog,
    Booking,
    Commission,
    Favorite,
    Invoice,
    ListingPlan,
    Notification,
    PaymentRecord,
    Profile,
    Property,
    PropertyEnquiry,
    PropertyMedia,
    PropertyStatusHistory,
    PropertyTransaction,
    SellerSubscription,
    SellerVerificationDocument,
    SellerCommissionBond,
    SiteVisit,
)
from .permissions import has_role, has_seller_contact_access

User = get_user_model()


def validate_password_value(password, user=None, field='password'):
    try:
        validate_password(password, user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages})


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    seller_verified = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name', 'role', 'phone',
            'seller_verified',
        ]

    def get_role(self, user):
        if user.is_staff or user.is_superuser:
            return 'admin'
        return getattr(getattr(user, 'profile', None), 'role', 'buyer')

    def get_phone(self, user):
        if self._can_view_contact(user):
            return getattr(getattr(user, 'profile', None), 'phone', '')
        return ''

    def get_email(self, user):
        return user.email if self._can_view_contact(user) else ''

    def get_seller_verified(self, user):
        return (
            getattr(getattr(user, 'profile', None), 'verification_status', None)
            == Profile.VerificationStatus.VERIFIED
        )

    def _can_view_contact(self, user):
        request = self.context.get('request')
        viewer = getattr(request, 'user', None)
        if bool(
            viewer
            and viewer.is_authenticated
            and (viewer.is_staff or viewer.is_superuser or viewer.pk == user.pk)
        ):
            return True
        prop = self.context.get('contact_property')
        return bool(prop and prop.seller_id == user.pk and has_seller_contact_access(viewer, prop))


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=Profile.Role.choices, write_only=True)
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=30,
        write_only=True,
    )
    seller_type = serializers.ChoiceField(
        choices=Profile.SellerType.choices,
        required=False,
        write_only=True,
    )
    organization_name = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=180,
        write_only=True,
    )
    business_address = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        write_only=True,
    )

    class Meta:
        model = User
        fields = [
            'username', 'email', 'password', 'first_name', 'last_name', 'role',
            'phone', 'seller_type', 'organization_name', 'business_address',
        ]

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate(self, attrs):
        if attrs.get('role') == Profile.Role.BUYER and any(
            attrs.get(field)
            for field in ('organization_name', 'business_address')
        ):
            raise serializers.ValidationError(
                'Seller business details can only be supplied for seller accounts.',
            )
        validate_password_value(attrs['password'])
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        role = validated_data.pop('role')
        phone = validated_data.pop('phone', '')
        seller_type = validated_data.pop('seller_type', Profile.SellerType.INDIVIDUAL)
        organization_name = validated_data.pop('organization_name', '')
        business_address = validated_data.pop('business_address', '')
        user = User.objects.create_user(**validated_data)
        Profile.objects.update_or_create(
            user=user,
            defaults={
                'role': role,
                'phone': phone,
                'seller_type': seller_type,
                'organization_name': organization_name,
                'business_address': business_address,
            },
        )
        return user


class AdminRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name', 'password']

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate(self, attrs):
        candidate = User(
            username=attrs.get('username', ''),
            email=attrs.get('email', ''),
            first_name=attrs.get('first_name', ''),
            last_name=attrs.get('last_name', ''),
        )
        validate_password_value(attrs['password'], candidate)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(
            password=password,
            is_staff=True,
            is_superuser=False,
            **validated_data,
        )


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        try:
            user_id = force_str(urlsafe_base64_decode(attrs['uid']))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise serializers.ValidationError({
                'detail': 'This password reset link is invalid or expired.',
            })

        if not default_token_generator.check_token(user, attrs['token']):
            raise serializers.ValidationError({
                'detail': 'This password reset link is invalid or expired.',
            })
        validate_password_value(attrs['new_password'], user, field='new_password')
        attrs['user'] = user
        return attrs

    def save(self, **kwargs):
        user = self.validated_data['user']
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class PropertyMediaSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyMedia
        fields = ['id', 'file_name', 'url', 'media_type', 'uploaded_at']
        read_only_fields = fields

    def get_url(self, media):
        request = self.context.get('request')
        url = reverse('property-media-content', kwargs={'pk': media.pk})
        return request.build_absolute_uri(url) if request else url


class PropertySerializer(serializers.ModelSerializer):
    seller = serializers.SerializerMethodField()
    media = serializers.SerializerMethodField()
    commission_rate_percent = serializers.SerializerMethodField()
    buyer_total_price = serializers.SerializerMethodField()
    uploaded_files = serializers.ListField(
        child=serializers.FileField(),
        write_only=True,
        required=False,
    )
    media_types = serializers.ListField(
        child=serializers.ChoiceField(choices=PropertyMedia.MediaType.choices),
        write_only=True,
        required=False,
    )
    history = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'property_code', 'seller', 'title', 'description', 'property_type', 'address',
            'city', 'price', 'currency', 'area', 'area_unit', 'listing_type',
            'commission_rate_percent', 'buyer_total_price',
            'rent_frequency', 'locality', 'state', 'pincode', 'country', 'land_area',
            'land_area_unit', 'built_up_area', 'built_up_area_unit', 'bedrooms',
            'bathrooms', 'furnishing', 'parking_spaces', 'possession_date',
            'latitude', 'longitude', 'amenities', 'is_featured', 'featured_until',
            'listing_fee_paid',
            'status', 'rejection_reason', 'media', 'uploaded_files', 'media_types',
            'history', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'property_code', 'seller', 'status', 'rejection_reason', 'media',
            'is_featured', 'featured_until', 'listing_fee_paid', 'history',
            'created_at', 'updated_at',
        ]

    def get_seller(self, prop):
        context = dict(self.context)
        if context.get('include_seller_contact'):
            context['contact_property'] = prop
        return UserSerializer(prop.seller, context=context).data

    def get_commission_rate_percent(self, prop):
        rates = self.context.setdefault('_commission_rate_by_seller', {})
        if prop.seller_id not in rates:
            rate = SellerCommissionBond.objects.filter(
                seller_id=prop.seller_id,
                status=SellerCommissionBond.Status.ACCEPTED,
            ).values_list('commission_rate_percent', flat=True).first()
            if rate is None:
                rate = settings.MARKETPLACE_COMMISSION_RATE_PERCENT
            try:
                rate = Decimal(str(rate))
            except (InvalidOperation, TypeError, ValueError):
                rate = Decimal('1.00')
            rates[prop.seller_id] = rate
        return rates[prop.seller_id]

    def get_buyer_total_price(self, prop):
        rate = self.get_commission_rate_percent(prop)
        return (prop.price * (Decimal('100') + rate) / Decimal('100')).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP,
        )

    def get_history(self, prop):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return []
        can_view = request.user.is_staff or request.user.is_superuser or prop.seller_id == request.user.id
        if not can_view:
            return []
        return PropertyStatusHistorySerializer(
            prop.status_history.all()[:10],
            many=True,
        ).data

    def get_media(self, prop):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        can_view_documents = user and user.is_authenticated and (
            user.is_staff or user.is_superuser or prop.seller_id == user.id
        )
        media = getattr(prop, 'media_metadata', None)
        if media is None:
            media = list(prop.media.all().defer('blob'))
        if not can_view_documents:
            media = [
                item for item in media
                if item.media_type == PropertyMedia.MediaType.IMAGE
            ]
        return PropertyMediaSerializer(media, many=True, context=self.context).data

    def validate(self, attrs):
        files = attrs.get('uploaded_files', [])
        media_types = attrs.get('media_types', [])
        if len(files) != len(media_types):
            raise serializers.ValidationError({
                'media_types': 'Provide one media type for every uploaded file.',
            })
        existing_images = 0
        if self.instance:
            existing_images = self.instance.media.filter(
                media_type=PropertyMedia.MediaType.IMAGE,
            ).count()
        uploaded_images = sum(
            media_type == PropertyMedia.MediaType.IMAGE
            for media_type in media_types
        )
        if existing_images + uploaded_images < 5:
            remaining = 5 - existing_images - uploaded_images
            raise serializers.ValidationError({
                'uploaded_files': f'Upload at least 5 property images. Add {remaining} more image(s).',
            })
        property_type = attrs.get(
            'property_type',
            getattr(self.instance, 'property_type', None),
        )
        if property_type in [Property.PropertyType.LAND, Property.PropertyType.BUILDING]:
            has_existing_patta = bool(self.instance and self.instance.media.filter(
                media_type=PropertyMedia.MediaType.DOCUMENT,
                file_name__iendswith='.pdf',
            ).exists())
            has_uploaded_patta = any(
                media_type == PropertyMedia.MediaType.DOCUMENT
                and Path(file.name).suffix.lower() == '.pdf'
                for file, media_type in zip(files, media_types)
            )
            if not has_existing_patta and not has_uploaded_patta:
                raise serializers.ValidationError({
                    'uploaded_files': 'Land and building listings require a patta or ownership document in PDF format.',
                })
        allowed = {
            'image': {'.jpg', '.jpeg', '.png', '.webp'},
            'document': {'.pdf', '.doc', '.docx'},
        }
        for file, media_type in zip(files, media_types):
            if file.size > 10 * 1024 * 1024:
                raise serializers.ValidationError({
                    'uploaded_files': 'Files must be 10 MB or smaller.',
                })
            if Path(file.name).suffix.lower() not in allowed[media_type]:
                raise serializers.ValidationError({
                    'uploaded_files': 'Unsupported file type for the selected media type.',
                })
        listing_type = attrs.get(
            'listing_type',
            getattr(self.instance, 'listing_type', Property.ListingType.SALE),
        )
        rent_frequency = attrs.get(
            'rent_frequency',
            getattr(self.instance, 'rent_frequency', ''),
        )
        if listing_type == Property.ListingType.RENT and not rent_frequency:
            raise serializers.ValidationError({
                'rent_frequency': 'Choose the rental payment frequency for rental listings.',
            })
        if listing_type == Property.ListingType.SALE and rent_frequency:
            raise serializers.ValidationError({
                'rent_frequency': 'Rental frequency is only used for rental listings.',
            })
        if attrs.get('price', getattr(self.instance, 'price', 0)) <= 0:
            raise serializers.ValidationError({'price': 'Price must be greater than zero.'})
        if attrs.get('area', getattr(self.instance, 'area', 0)) <= 0:
            raise serializers.ValidationError({'area': 'Area must be greater than zero.'})
        amenities = attrs.get('amenities', getattr(self.instance, 'amenities', []))
        if not isinstance(amenities, list) or len(amenities) > 40 or any(
            not isinstance(item, str) or not item.strip() or len(item) > 80
            for item in amenities
        ):
            raise serializers.ValidationError({
                'amenities': 'Provide up to 40 non-empty amenity names, each 80 characters or fewer.',
            })
        latitude = attrs.get('latitude', getattr(self.instance, 'latitude', None))
        longitude = attrs.get('longitude', getattr(self.instance, 'longitude', None))
        if latitude is not None and not -90 <= latitude <= 90:
            raise serializers.ValidationError({'latitude': 'Latitude must be between -90 and 90.'})
        if longitude is not None and not -180 <= longitude <= 180:
            raise serializers.ValidationError({'longitude': 'Longitude must be between -180 and 180.'})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        files = validated_data.pop('uploaded_files', [])
        media_types = validated_data.pop('media_types', [])
        prop = Property.objects.create(**validated_data)
        self._create_media(prop, files, media_types)
        return prop

    @transaction.atomic
    def update(self, instance, validated_data):
        files = validated_data.pop('uploaded_files', [])
        media_types = validated_data.pop('media_types', [])
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.status = Property.Status.PENDING
        instance.rejection_reason = ''
        instance.save()
        self._create_media(instance, files, media_types)
        return instance

    @staticmethod
    def _create_media(prop, files, media_types):
        for file, media_type in zip(files, media_types):
            PropertyMedia.objects.create(
                property=prop,
                file_name=Path(file.name).name,
                content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream',
                blob=file.read(),
                media_type=media_type,
            )


class FavoriteSerializer(serializers.ModelSerializer):
    property = PropertySerializer(read_only=True)
    property_id = serializers.PrimaryKeyRelatedField(
        queryset=Property.objects.filter(status=Property.Status.APPROVED),
        source='property',
        write_only=True,
    )

    class Meta:
        model = Favorite
        fields = ['id', 'property', 'property_id', 'collection', 'created_at']
        read_only_fields = ['id', 'created_at']


class BookingSerializer(serializers.ModelSerializer):
    property = serializers.SerializerMethodField()
    property_id = serializers.PrimaryKeyRelatedField(
        queryset=Property.objects.filter(status=Property.Status.APPROVED),
        source='property',
        write_only=True,
    )
    buyer = UserSerializer(read_only=True)
    buyer_contact = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            'id', 'property', 'property_id', 'buyer', 'buyer_contact', 'message',
            'status', 'created_at', 'reviewed_at',
        ]
        read_only_fields = ['id', 'buyer', 'status', 'created_at', 'reviewed_at']

    def get_property(self, booking):
        context = dict(self.context)
        request = context.get('request')
        if (
            request
            and request.user.is_authenticated
            and request.user.pk == booking.buyer_id
            and booking.status == Booking.Status.APPROVED
        ):
            context['include_seller_contact'] = True
        return PropertySerializer(booking.property, context=context).data

    def get_buyer_contact(self, booking):
        request = self.context.get('request')
        if not request:
            return None
        user = request.user
        can_view = user.is_staff or (
            booking.status == Booking.Status.APPROVED
            and booking.property.seller_id == user.id
        )
        if not can_view:
            return None
        return {
            'name': booking.buyer.get_full_name() or booking.buyer.username,
            'email': booking.buyer.email,
            'phone': getattr(getattr(booking.buyer, 'profile', None), 'phone', ''),
        }


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            'id', 'message', 'booking_id', 'property_id', 'event_type', 'related_url',
            'read_at', 'created_at',
        ]
        read_only_fields = fields


class PropertyStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyStatusHistory
        fields = ['id', 'status', 'reason', 'created_at']
        read_only_fields = fields


class SellerVerificationDocumentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = SellerVerificationDocument
        fields = ['id', 'file_name', 'url', 'uploaded_at']
        read_only_fields = fields

    def get_url(self, document):
        request = self.context.get('request')
        url = reverse('seller-verification-document', kwargs={'pk': document.pk})
        return request.build_absolute_uri(url) if request else url


class SellerCommissionBondSerializer(serializers.ModelSerializer):
    seller = UserSerializer(read_only=True)
    document_url = serializers.SerializerMethodField()
    terms_accepted_at = serializers.DateTimeField(source='submitted_at', read_only=True)

    class Meta:
        model = SellerCommissionBond
        fields = [
            'id', 'seller', 'commission_rate_percent', 'signature_file_name',
            'terms_accepted_at', 'status', 'review_note', 'submitted_at', 'reviewed_at', 'accepted_at',
            'document_url',
        ]
        read_only_fields = fields

    def get_document_url(self, bond):
        request = self.context.get('request')
        if not request:
            return ''
        if has_role(request.user, 'admin') or (
            bond.seller_id == request.user.pk and bond.status == SellerCommissionBond.Status.ACCEPTED
        ):
            name = 'admin-commission-bond-document' if has_role(request.user, 'admin') else 'seller-commission-bond-document'
            kwargs = {'pk': bond.pk} if name.startswith('admin-') else {}
            return request.build_absolute_uri(reverse(name, kwargs=kwargs))
        return ''


class SellerProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    documents = SellerVerificationDocumentSerializer(
        source='verification_documents',
        many=True,
        read_only=True,
    )
    uploaded_files = serializers.ListField(
        child=serializers.FileField(),
        write_only=True,
        required=False,
    )

    class Meta:
        model = Profile
        fields = [
            'id', 'user', 'phone', 'seller_type', 'organization_name', 'business_address',
            'verification_status', 'verification_submitted_at', 'verification_reviewed_at',
            'verification_notes', 'documents', 'uploaded_files',
        ]
        read_only_fields = [
            'id', 'user', 'verification_status', 'verification_submitted_at',
            'verification_reviewed_at', 'verification_notes', 'documents',
        ]

    def validate_uploaded_files(self, files):
        allowed = {'.pdf', '.jpg', '.jpeg', '.png'}
        for file in files:
            if file.size > 5 * 1024 * 1024:
                raise serializers.ValidationError('Verification files must be 5 MB or smaller.')
            if Path(file.name).suffix.lower() not in allowed:
                raise serializers.ValidationError('Use PDF, JPG, JPEG, or PNG verification files.')
        return files

    def validate(self, attrs):
        if (
            self.instance
            and self.instance.verification_status in {
                Profile.VerificationStatus.UNVERIFIED,
                Profile.VerificationStatus.REJECTED,
            }
            and not attrs.get('uploaded_files')
        ):
            raise serializers.ValidationError({
                'uploaded_files': 'Upload at least one identity document to submit your seller verification request.',
            })
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        files = validated_data.pop('uploaded_files', [])
        verification_fields = ('seller_type', 'organization_name', 'business_address')
        details_changed = any(
            field in validated_data and getattr(instance, field) != validated_data[field]
            for field in verification_fields
        )
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if files or details_changed:
            instance.verification_status = Profile.VerificationStatus.PENDING
            instance.verification_submitted_at = timezone.now()
            instance.verification_reviewed_at = None
            instance.verification_notes = ''
        instance.save()
        for file in files:
            SellerVerificationDocument.objects.create(
                profile=instance,
                file_name=Path(file.name).name,
                content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream',
                blob=file.read(),
            )
        return instance


class PropertyEnquirySerializer(serializers.ModelSerializer):
    property = PropertySerializer(read_only=True)
    property_id = serializers.PrimaryKeyRelatedField(
        queryset=Property.objects.filter(status=Property.Status.APPROVED),
        source='property',
        write_only=True,
    )
    buyer = UserSerializer(read_only=True)
    buyer_contact = serializers.SerializerMethodField()

    class Meta:
        model = PropertyEnquiry
        fields = [
            'id', 'property', 'property_id', 'buyer', 'buyer_contact', 'message', 'status',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'property', 'buyer', 'buyer_contact', 'status', 'created_at', 'updated_at',
        ]

    def get_buyer_contact(self, enquiry):
        request = self.context.get('request')
        if not request:
            return None
        can_view = request.user.is_staff or (
            enquiry.status in [PropertyEnquiry.Status.CONTACTED, PropertyEnquiry.Status.CLOSED]
            and enquiry.property.seller_id == request.user.id
        )
        if not can_view:
            return None
        return {
            'name': enquiry.buyer.get_full_name() or enquiry.buyer.username,
            'email': enquiry.buyer.email,
            'phone': getattr(getattr(enquiry.buyer, 'profile', None), 'phone', ''),
        }


class SiteVisitSerializer(serializers.ModelSerializer):
    property = PropertySerializer(read_only=True)
    property_id = serializers.PrimaryKeyRelatedField(
        queryset=Property.objects.filter(status=Property.Status.APPROVED),
        source='property',
        write_only=True,
    )
    buyer = UserSerializer(read_only=True)
    buyer_contact = serializers.SerializerMethodField()

    class Meta:
        model = SiteVisit
        fields = [
            'id', 'property', 'property_id', 'buyer', 'buyer_contact', 'requested_for',
            'message', 'status', 'review_note', 'created_at', 'reviewed_at',
        ]
        read_only_fields = [
            'id', 'property', 'buyer', 'buyer_contact', 'status', 'review_note',
            'created_at', 'reviewed_at',
        ]

    def validate_requested_for(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError('Choose a future date and time for the site visit.')
        return value

    def get_buyer_contact(self, visit):
        request = self.context.get('request')
        if not request:
            return None
        user = request.user
        can_view = user.is_staff or (
            visit.status == SiteVisit.Status.APPROVED
            and visit.property.seller_id == user.id
        )
        if not can_view:
            return None
        return {
            'name': visit.buyer.get_full_name() or visit.buyer.username,
            'email': visit.buyer.email,
            'phone': getattr(getattr(visit.buyer, 'profile', None), 'phone', ''),
        }


class ListingPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingPlan
        fields = [
            'id', 'name', 'plan_type', 'description', 'amount', 'currency',
            'duration_days', 'property_limit', 'is_active',
        ]

    def validate(self, attrs):
        amount = attrs.get('amount', getattr(self.instance, 'amount', None))
        currency = attrs.get('currency', getattr(self.instance, 'currency', 'INR'))
        plan_type = attrs.get('plan_type', getattr(self.instance, 'plan_type', None))
        duration_days = attrs.get(
            'duration_days',
            getattr(self.instance, 'duration_days', 0),
        )
        if amount is None or amount <= 0:
            raise serializers.ValidationError({'amount': 'Plan price must be greater than zero.'})
        if currency != 'INR':
            raise serializers.ValidationError({'currency': 'Only INR plans are supported.'})
        if plan_type in [ListingPlan.PlanType.SUBSCRIPTION, ListingPlan.PlanType.FEATURED] and duration_days < 1:
            raise serializers.ValidationError({
                'duration_days': 'Subscription and featured plans need a positive duration.',
            })
        if plan_type == ListingPlan.PlanType.SUBSCRIPTION and attrs.get(
            'property_limit',
            getattr(self.instance, 'property_limit', 0),
        ) < 1:
            raise serializers.ValidationError({
                'property_limit': 'Subscription plans must include at least one listing.',
            })
        return attrs

class SellerSubscriptionSerializer(serializers.ModelSerializer):
    plan = ListingPlanSerializer(read_only=True)
    payment_status = serializers.CharField(source='payment.status', read_only=True)

    class Meta:
        model = SellerSubscription
        fields = ['id', 'plan', 'payment_status', 'starts_at', 'ends_at', 'status']
        read_only_fields = fields


class PaymentRecordSerializer(serializers.ModelSerializer):
    plan = ListingPlanSerializer(read_only=True)
    property_id = serializers.IntegerField(read_only=True)
    property = serializers.SerializerMethodField()
    payer = UserSerializer(source='user', read_only=True)
    buyer = serializers.SerializerMethodField()
    seller = serializers.SerializerMethodField()
    invoice_number = serializers.SerializerMethodField()

    class Meta:
        model = PaymentRecord
        fields = [
            'id', 'plan', 'property_id', 'property', 'payer', 'buyer', 'seller',
            'amount', 'currency', 'status',
            'gateway_order_id', 'gateway_payment_id', 'gateway_refund_id',
            'receipt', 'failure_reason', 'refund_reason', 'created_at',
            'paid_at', 'invoice_number',
        ]
        read_only_fields = fields

    def get_invoice_number(self, payment):
        return getattr(getattr(payment, 'invoice', None), 'invoice_number', None)

    def _user_details(self, user):
        if user is None:
            return None
        return UserSerializer(user, context=self.context).data

    def get_buyer(self, payment):
        if payment.plan.plan_type == ListingPlan.PlanType.CONTACT:
            return self._user_details(payment.user)
        return None

    def get_seller(self, payment):
        if payment.property_id:
            context = dict(self.context)
            if payment.plan.plan_type == ListingPlan.PlanType.CONTACT:
                context['contact_property'] = payment.property
            return UserSerializer(payment.property.seller, context=context).data
        if getattr(getattr(payment.user, 'profile', None), 'role', None) == Profile.Role.SELLER:
            return self._user_details(payment.user)
        return None

    def get_property(self, payment):
        prop = payment.property
        if prop is None:
            return None
        return {
            'id': prop.pk,
            'property_code': prop.property_code,
            'title': prop.title,
            'city': prop.city,
            'status': prop.status,
        }


class PropertyTransactionSerializer(serializers.ModelSerializer):
    booking = BookingSerializer(read_only=True)
    property_id = serializers.IntegerField(source='booking.property_id', read_only=True)
    commission_id = serializers.SerializerMethodField()
    commission_rate = serializers.SerializerMethodField()
    commission_amount = serializers.SerializerMethodField()
    seller_net_amount = serializers.SerializerMethodField()
    seller_payout_status = serializers.SerializerMethodField()
    seller_paid_at = serializers.SerializerMethodField()

    class Meta:
        model = PropertyTransaction
        fields = [
            'id', 'booking', 'property_id', 'status', 'agreed_amount', 'notes',
            'created_at', 'updated_at', 'completed_at', 'commission_id',
            'commission_rate', 'commission_amount', 'seller_net_amount',
            'seller_payout_status', 'seller_paid_at',
        ]
        read_only_fields = ['id', 'booking', 'property_id', 'created_at', 'updated_at', 'completed_at']

    def _commission(self, transaction):
        return getattr(transaction, 'commission', None)

    def get_commission_id(self, transaction):
        commission = self._commission(transaction)
        return commission.pk if commission else None

    def get_commission_rate(self, transaction):
        commission = self._commission(transaction)
        return commission.rate_percent if commission else None

    def get_commission_amount(self, transaction):
        commission = self._commission(transaction)
        return commission.amount_due if commission else None

    def get_seller_net_amount(self, transaction):
        commission = self._commission(transaction)
        return commission.seller_net_amount if commission else None

    def get_seller_payout_status(self, transaction):
        commission = self._commission(transaction)
        return commission.seller_payout_status if commission else None

    def get_seller_paid_at(self, transaction):
        commission = self._commission(transaction)
        return commission.seller_paid_at if commission else None


class CommissionSerializer(serializers.ModelSerializer):
    transaction = PropertyTransactionSerializer(read_only=True)

    class Meta:
        model = Commission
        fields = [
            'id', 'transaction', 'rate_percent', 'amount_due', 'currency',
            'seller_net_amount', 'seller_payout_status', 'seller_paid_at',
            'status', 'created_at', 'settled_at',
        ]
        read_only_fields = fields


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ['invoice_number', 'amount', 'currency', 'created_at']
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor = UserSerializer(read_only=True)

    class Meta:
        model = AuditLog
        fields = ['id', 'actor', 'action', 'entity_type', 'entity_id', 'summary', 'created_at']
        read_only_fields = fields
