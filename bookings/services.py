"""
Third-party integration layer.

In production this would call a real payment gateway (Stripe, Razorpay,
etc). Since no real gateway is available in this assessment environment,
`initiate_payment` calls a mock endpoint via `requests`. Network/timeout
errors are caught and logged rather than raised, so a flaky third-party
service can never take down the booking flow itself (Poka-Yoke: booking
creation should never be silently lost because of a downstream outage).
"""

import logging

import requests
from django.conf import settings

logger = logging.getLogger("bookings")


class PaymentGatewayError(Exception):
    """Raised when the payment gateway call fails in an unrecoverable way."""


def initiate_payment(booking):
    """
    Ask the (mocked) payment gateway to start a payment for a booking.

    Returns the gateway's transaction reference on success, or None if the
    call failed. The gateway is expected to call back to
    POST /api/payments/webhook/ asynchronously once payment succeeds/fails.
    """
    url = f"{settings.PAYMENT_GATEWAY_BASE_URL}/charges"
    payload = {
        "booking_id": booking.id,
        "amount_cents": 5000,  # flat mock session fee
        "currency": "usd",
        "webhook_url": "/api/payments/webhook/",
    }

    try:
        response = requests.post(url, json=payload, timeout=5)
        response.raise_for_status()
        data = response.json()
        return data.get("transaction_id")
    except requests.exceptions.RequestException as exc:
        logger.exception("Payment gateway call failed for booking %s: %s", booking.id, exc)
        return None
