from datetime import timedelta
from unittest.mock import Mock, patch

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking_Request, LSA_Profile, Parent
from bookings.services import initiate_payment

pytestmark = pytest.mark.django_db


@pytest.fixture
def booking():
    parent = Parent.objects.create(name="Jane Doe", email="jane2@example.com")
    lsa = LSA_Profile.objects.create(
        name="Alex LSA", email="alex2@example.com", skills="adhd", rating=4.5
    )
    start = timezone.now() + timedelta(days=1)
    return Booking_Request.objects.create(
        parent=parent, lsa=lsa, scheduled_start=start, scheduled_end=start + timedelta(hours=1)
    )


def test_webhook_marks_booking_paid_on_success(booking):
    client = APIClient()
    resp = client.post(
        reverse("payment-webhook"),
        {"booking_id": booking.id, "event": "payment.succeeded", "transaction_id": "txn_1"},
        format="json",
    )
    assert resp.status_code == 200
    booking.refresh_from_db()
    assert booking.status == Booking_Request.Status.PAID


def test_webhook_marks_booking_failed_on_failure(booking):
    client = APIClient()
    resp = client.post(
        reverse("payment-webhook"),
        {"booking_id": booking.id, "event": "payment.failed", "transaction_id": "txn_2"},
        format="json",
    )
    assert resp.status_code == 200
    booking.refresh_from_db()
    assert booking.status == Booking_Request.Status.PAYMENT_FAILED


def test_webhook_rejects_unknown_booking():
    client = APIClient()
    resp = client.post(
        reverse("payment-webhook"),
        {"booking_id": 999999, "event": "payment.succeeded"},
        format="json",
    )
    assert resp.status_code == 404


@patch("bookings.services.requests.post")
def test_initiate_payment_returns_transaction_id_on_success(mock_post, booking):
    mock_post.return_value = Mock(
        status_code=200, json=lambda: {"transaction_id": "txn_mock_123"}
    )
    mock_post.return_value.raise_for_status = lambda: None

    txn_id = initiate_payment(booking)

    assert txn_id == "txn_mock_123"
    mock_post.assert_called_once()


@patch("bookings.services.requests.post", side_effect=Exception("network down"))
def test_initiate_payment_handles_gateway_failure_gracefully(mock_post, booking):
    # Should not raise -- a flaky gateway must never crash booking creation.
    import requests

    with patch(
        "bookings.services.requests.post",
        side_effect=requests.exceptions.ConnectionError("boom"),
    ):
        result = initiate_payment(booking)
    assert result is None
