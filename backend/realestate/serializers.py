import mimetypes
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.urls import reverse
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from .models import Booking, Favorite, Notification, Profile, Property, PropertyMedia

User = get_user_model()


def validate_password_value(password, user=None, field='password'):
    try:
        validate_password(password, user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages})


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'phone']

    def get_role(self, user):
        if user.is_staff or user.is_superuser:
            return 'admin'
        return getattr(getattr(user, 'profile', None), 'role', 'buyer')

    def get_phone(self, user):
        return getattr(getattr(user, 'profile', None), 'phone', '')


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=Profile.Role.choices, write_only=True)
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=30,
        write_only=True,
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name', 'role', 'phone']

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return value

    def validate(self, attrs):
        validate_password_value(attrs['password'])
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        role = validated_data.pop('role')
        phone = validated_data.pop('phone', '')
        user = User.objects.create_user(**validated_data)
        Profile.objects.update_or_create(
            user=user,
            defaults={'role': role, 'phone': phone},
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
    seller = UserSerializer(read_only=True)
    media = serializers.SerializerMethodField()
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

    class Meta:
        model = Property
        fields = [
            'id', 'property_code', 'seller', 'title', 'description', 'property_type', 'address',
            'city', 'price', 'area', 'area_unit', 'bedrooms', 'bathrooms',
            'status', 'rejection_reason', 'media', 'uploaded_files', 'media_types',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'property_code', 'seller', 'status', 'rejection_reason', 'media',
            'created_at', 'updated_at',
        ]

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
        fields = ['id', 'property', 'property_id', 'created_at']
        read_only_fields = ['id', 'created_at']


class BookingSerializer(serializers.ModelSerializer):
    property = PropertySerializer(read_only=True)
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
        fields = ['id', 'message', 'booking_id', 'property_id', 'read_at', 'created_at']
        read_only_fields = fields
