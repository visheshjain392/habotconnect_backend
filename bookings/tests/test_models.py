from datetime import timedelta

import pytest
from django.utils import timezone

from bookings.models import Booking_Request, LSA_Profile, Parent

pytestmark = pytest.mark.django_db


def make_parent(**kwargs):
    defaults = dict(name="Jane Doe", email="jane@example.com", phone="123")
    defaults.update(kwargs)
    return Parent.objects.create(**defaults)


def make_lsa(**kwargs):
    defaults = dict(
        name="Alex LSA",
        email="alex@example.com",
        skills="dyslexia,adhd",
        rating=4.5,
        is_available=True,
    )
    defaults.update(kwargs)
    return LSA_Profile.objects.create(**defaults)


def test_lsa_skill_list_parses_csv():
    lsa = make_lsa(skills="Dyslexia, ADHD , autism")
    assert lsa.skill_list() == ["dyslexia", "adhd", "autism"]


def test_booking_overlaps_with_detects_overlap():
    now = timezone.now()
    parent = make_parent()
    lsa = make_lsa()
    booking = Booking_Request.objects.create(
        parent=parent,
        lsa=lsa,
        scheduled_start=now,
        scheduled_end=now + timedelta(hours=1),
    )
    # Overlapping window
    assert booking.overlaps_with(now + timedelta(minutes=30), now + timedelta(hours=2))
    # Non-overlapping window (starts exactly when the first ends)
    assert not booking.overlaps_with(
        now + timedelta(hours=1), now + timedelta(hours=2)
    )
