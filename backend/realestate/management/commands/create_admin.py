from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = 'Create the first regular staff administrator without superuser privileges.'

    def handle(self, *args, **options):
        User = get_user_model()
        if User.objects.filter(is_staff=True, is_superuser=False).exists():
            raise CommandError(
                'A regular administrator already exists. Sign in and register additional admins from the app.'
            )

        username = input('Username: ').strip()
        email = input('Email: ').strip()
        first_name = input('First name (optional): ').strip()
        last_name = input('Last name (optional): ').strip()
        if not username or not email:
            raise CommandError('Username and email are required.')
        if User.objects.filter(username=username).exists():
            raise CommandError('That username is already in use.')
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError('That email address is already in use.')

        password = getpass('Password: ')
        confirmation = getpass('Confirm password: ')
        if password != confirmation:
            raise CommandError('The passwords do not match.')

        candidate = User(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
        )
        try:
            validate_password(password, candidate)
        except ValidationError as error:
            raise CommandError('; '.join(error.messages)) from error

        with transaction.atomic():
            if User.objects.filter(is_staff=True, is_superuser=False).exists():
                raise CommandError(
                    'A regular administrator was created while this command was running.'
                )
            admin = User.objects.create_user(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                password=password,
                is_staff=True,
                is_superuser=False,
            )
        self.stdout.write(self.style.SUCCESS(f'Administrator "{admin.username}" created.'))
