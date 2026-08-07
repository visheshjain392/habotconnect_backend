from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking_Request, LSA_Profile, Parent

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def parent():
    return Parent.objects.create(name="Jane Doe", email="jane@example.com")


@pytest.fixture
def lsa():
    return LSA_Profile.objects.create(
        name="Alex LSA",
        email="alex@example.com",
        skills="dyslexia,adhd",
        rating=4.8,
        is_available=True,
    )


def test_create_booking_success(client, parent, lsa):
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=1)
    resp = client.post(
        reverse("booking-create"),
        {
            "parent": parent.id,
            "lsa": lsa.id,
            "scheduled_start": start.isoformat(),
            "scheduled_end": end.isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["status"] == "pending"
    assert Booking_Request.objects.count() == 1


def test_double_booking_is_rejected(client, parent, lsa):
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=1)
    Booking_Request.objects.create(
        parent=parent, lsa=lsa, scheduled_start=start, scheduled_end=end
    )

    # Overlapping window for the SAME lsa should be rejected.
    overlap_start = start + timedelta(minutes=30)
    overlap_end = overlap_start + timedelta(hours=1)
    resp = client.post(
        reverse("booking-create"),
        {
            "parent": parent.id,
            "lsa": lsa.id,
            "scheduled_start": overlap_start.isoformat(),
            "scheduled_end": overlap_end.isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 400
    assert "non_field_errors" in resp.data
    assert Booking_Request.objects.count() == 1


def test_non_overlapping_booking_for_same_lsa_is_allowed(client, parent, lsa):
    start = timezone.now() + timedelta(days=1)
    end = start + timedelta(hours=1)
    Booking_Request.objects.create(
        parent=parent, lsa=lsa, scheduled_start=start, scheduled_end=end
    )

    next_start = end  # starts right when the first one ends
    next_end = next_start + timedelta(hours=1)
    resp = client.post(
        reverse("booking-create"),
        {
            "parent": parent.id,
            "lsa": lsa.id,
            "scheduled_start": next_start.isoformat(),
            "scheduled_end": next_end.isoformat(),
        },
        format="json",
    )
    assert resp.status_code == 201
    assert Booking_Request.objects.count() == 2


def test_lsa_search_filters_by_skill(client):
    LSA_Profile.objects.create(
        name="Skilled LSA", email="a@example.com", skills="autism", rating=4
    )
    LSA_Profile.objects.create(
        name="Other LSA", email="b@example.com", skills="dyslexia", rating=5
    )
    resp = client.get(reverse("lsa-search"), {"skill": "autism"})
    assert resp.status_code == 200
    names = [r["name"] for r in resp.data["results"]]
    assert names == ["Skilled LSA"]


def test_lsa_search_returns_active_bookings_count_without_n_plus_1(
    client, django_assert_max_num_queries, parent
):
    lsa1 = LSA_Profile.objects.create(
        name="LSA One", email="one@example.com", skills="adhd", rating=4
    )
    lsa2 = LSA_Profile.objects.create(
        name="LSA Two", email="two@example.com", skills="adhd", rating=5
    )
    start = timezone.now() + timedelta(days=1)
    Booking_Request.objects.create(
        parent=parent,
        lsa=lsa1,
        scheduled_start=start,
        scheduled_end=start + timedelta(hours=1),
    )

    # Regardless of how many LSAs/bookings exist, the search should stay at
    # a small constant number of queries (no per-row N+1 lookups).
    with django_assert_max_num_queries(3):
        resp = client.get(reverse("lsa-search"))

    assert resp.status_code == 200
    counts = {r["name"]: r["active_bookings_count"] for r in resp.data["results"]}
    assert counts["LSA One"] == 1
    assert counts["LSA Two"] == 0
