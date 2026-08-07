import logging

from django.db.models import Count, Q
from django.utils.dateparse import parse_datetime
from rest_framework import generics, status
from rest_framework.response import Response

from .models import Booking_Request, LSA_Profile
from .serializers import BookingRequestSerializer, LSAProfileSerializer

logger = logging.getLogger("bookings")


class BookingCreateView(generics.CreateAPIView):
    """
    POST /api/v1/bookings/

    Creates a booking after validating that it does not double-book the
    requested LSA for an overlapping time window (see serializer.validate).
    """

    queryset = Booking_Request.objects.select_related("parent", "lsa")
    serializer_class = BookingRequestSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.save(status=Booking_Request.Status.PENDING)
        logger.info("Created booking %s for LSA %s", booking.id, booking.lsa_id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class BookingListView(generics.ListAPIView):
    """
    GET /api/v1/bookings/

    Listing endpoint that demonstrates the same N+1 fix as the search
    endpoint below: select_related() pulls parent + lsa in the SAME query
    via SQL JOINs, instead of firing one extra query per row when the
    serializer accesses booking.parent / booking.lsa.
    """

    serializer_class = BookingRequestSerializer
    queryset = Booking_Request.objects.select_related("parent", "lsa").all()


class LSASearchView(generics.ListAPIView):
    """
    GET /api/v1/lsas/search/?skill=dyslexia&available=true

    Optimized LSA search.

    N+1 problem this avoids: a naive implementation would loop over each
    LSA and separately query `lsa.booking_requests.filter(...).count()`
    to show how busy each LSA currently is -- that's 1 query for the LSA
    list + N queries (one per LSA), i.e. N+1.

    Fix: `annotate(active_bookings_count=Count(...))` computes the count
    for every LSA in a single SQL query using a LEFT JOIN + GROUP BY,
    so the total query count stays at 1 regardless of how many LSAs match.
    """

    serializer_class = LSAProfileSerializer

    def get_queryset(self):
        queryset = LSA_Profile.objects.annotate(
            active_bookings_count=Count(
                "booking_requests",
                filter=Q(
                    booking_requests__status__in=Booking_Request.ACTIVE_STATUSES
                ),
            )
        )

        skill = self.request.query_params.get("skill")
        if skill:
            queryset = queryset.filter(skills__icontains=skill.strip())

        available = self.request.query_params.get("available")
        if available is not None:
            queryset = queryset.filter(is_available=available.lower() == "true")

        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        if start and end:
            start_dt, end_dt = parse_datetime(start), parse_datetime(end)
            if start_dt and end_dt:
                # Exclude LSAs who already have an overlapping active booking
                # in the requested window -- still a single query thanks to
                # the exclude/subquery below rather than per-LSA lookups.
                busy_lsa_ids = Booking_Request.objects.filter(
                    status__in=Booking_Request.ACTIVE_STATUSES,
                    scheduled_start__lt=end_dt,
                    scheduled_end__gt=start_dt,
                ).values_list("lsa_id", flat=True)
                queryset = queryset.exclude(id__in=busy_lsa_ids)

        return queryset.order_by("-rating")
