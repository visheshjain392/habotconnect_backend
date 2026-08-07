import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Booking_Request

logger = logging.getLogger("bookings")

VALID_EVENTS = {"payment.succeeded", "payment.failed"}


class PaymentWebhookView(APIView):
    """
    POST /api/payments/webhook/

    Listens for asynchronous payment success/failure events from the
    (mocked) payment gateway and transitions the corresponding booking's
    status. This is the "automated, mistake-proof" (Poka-Yoke) piece: the
    booking's paid/failed state is driven entirely by the gateway's source
    of truth, not by a human manually flipping a status in an admin panel.

    Expected payload:
        {
            "booking_id": 123,
            "event": "payment.succeeded" | "payment.failed",
            "transaction_id": "txn_abc123"
        }
    """

    def post(self, request, *args, **kwargs):
        payload = request.data
        booking_id = payload.get("booking_id")
        event = payload.get("event")

        if not booking_id or event not in VALID_EVENTS:
            return Response(
                {"detail": "booking_id and a valid event are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            booking = Booking_Request.objects.get(pk=booking_id)
        except Booking_Request.DoesNotExist:
            return Response(
                {"detail": f"No booking with id {booking_id}."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if event == "payment.succeeded":
            booking.status = Booking_Request.Status.PAID
        else:
            booking.status = Booking_Request.Status.PAYMENT_FAILED

        booking.save(update_fields=["status", "updated_at"])
        logger.info(
            "Webhook %s -> booking %s is now %s", event, booking.id, booking.status
        )

        return Response(
            {"booking_id": booking.id, "status": booking.status},
            status=status.HTTP_200_OK,
        )
