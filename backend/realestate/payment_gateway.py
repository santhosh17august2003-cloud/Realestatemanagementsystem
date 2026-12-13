import base64
import hashlib
import hmac
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import re

from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError


class PaymentGatewayError(APIException):
    status_code = 502
    default_detail = 'The payment provider could not complete the request.'
    default_code = 'payment_gateway_error'


class PaymentConfigurationError(APIException):
    status_code = 503
    default_detail = 'The payment provider is not configured.'
    default_code = 'payment_provider_not_configured'


def _credentials():
    key_id = settings.RAZORPAY_KEY_ID
    key_secret = settings.RAZORPAY_KEY_SECRET
    if not key_id or not key_secret:
        raise PaymentConfigurationError(
            'Razorpay test credentials are not configured. Add RAZORPAY_KEY_ID and '
            'RAZORPAY_KEY_SECRET to backend/.env.',
        )
    if settings.RAZORPAY_TEST_MODE and not key_id.startswith('rzp_test_'):
        raise PaymentConfigurationError(
            'Test mode is enabled. Use a Razorpay test key beginning with rzp_test_.',
        )
    return key_id, key_secret


def _request(path, *, method='GET', payload=None):
    key_id, key_secret = _credentials()
    body = json.dumps(payload).encode('utf-8') if payload is not None else None
    token = base64.b64encode(f'{key_id}:{key_secret}'.encode('utf-8')).decode('ascii')
    request = Request(
        f'https://api.razorpay.com/v1/{path.lstrip("/")}',
        data=body,
        headers={
            'Authorization': f'Basic {token}',
            'Content-Type': 'application/json',
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read()
    except HTTPError as error:
        response_body = error.read()
        try:
            detail = json.loads(response_body).get('error', {}).get('description')
        except (json.JSONDecodeError, AttributeError):
            detail = None
        raise PaymentGatewayError(detail or 'The payment provider rejected the request.')
    except URLError:
        raise PaymentGatewayError('The payment provider is unreachable. Please try again.')
    try:
        return json.loads(response_body)
    except (json.JSONDecodeError, TypeError):
        raise PaymentGatewayError('The payment provider returned an invalid response.')


def create_order(*, amount_minor, currency, receipt):
    return _request(
        'orders',
        method='POST',
        payload={
            'amount': amount_minor,
            'currency': currency,
            'receipt': receipt,
            'payment_capture': 1,
        },
    )


def fetch_payment(payment_id):
    if not re.fullmatch(r'pay_[A-Za-z0-9]+', payment_id or ''):
        raise ValidationError({'razorpay_payment_id': 'Payment ID is invalid.'})
    return _request(f'payments/{payment_id}')


def create_refund(payment_id, amount_minor, reason):
    if not re.fullmatch(r'pay_[A-Za-z0-9]+', payment_id or ''):
        raise ValidationError({'payment_id': 'Payment ID is invalid.'})
    return _request(
        f'payments/{payment_id}/refund',
        method='POST',
        payload={
            'amount': amount_minor,
            'notes': {'reason': reason[:200]},
        },
    )


def verify_checkout_signature(*, order_id, payment_id, signature):
    if not re.fullmatch(r'order_[A-Za-z0-9]+', order_id or ''):
        raise ValidationError({'razorpay_order_id': 'Order ID is invalid.'})
    if not re.fullmatch(r'pay_[A-Za-z0-9]+', payment_id or ''):
        raise ValidationError({'razorpay_payment_id': 'Payment ID is invalid.'})
    if not re.fullmatch(r'[A-Fa-f0-9]{64}', signature or ''):
        raise ValidationError({'razorpay_signature': 'Payment signature is invalid.'})
    _, key_secret = _credentials()
    expected = hmac.new(
        key_secret.encode('utf-8'),
        f'{order_id}|{payment_id}'.encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()
    if not signature or not hmac.compare_digest(expected, signature):
        raise ValidationError({'razorpay_signature': 'Payment signature is invalid.'})
