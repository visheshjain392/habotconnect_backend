from django.core.exceptions import ValidationError
from django.db import models


class Parent(models.Model):
    """A parent looking to book Learning Support Assistants for their child."""

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, db_index=True)
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} <{self.email}>"


class LSA_Profile(models.Model):
    """A Learning Support Assistant available for booking."""

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, db_index=True)
    # Comma-separated skill tags, e.g. "dyslexia,adhd,autism".
    # Indexed because GET /api/v1/lsas/search/ filters on this field.
    skills = models.CharField(max_length=255, db_index=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    is_available = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-rating"]
        indexes = [
            models.Index(fields=["is_available", "skills"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.skills})"

    def skill_list(self):
        return [s.strip().lower() for s in self.skills.split(",") if s.strip()]


class Booking_Request(models.Model):
    """A booking of an LSA by a Parent for a specific time window."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        PAID = "paid", "Paid"
        PAYMENT_FAILED = "payment_failed", "Payment Failed"
        CANCELLED = "cancelled", "Cancelled"

    parent = models.ForeignKey(
        Parent, on_delete=models.CASCADE, related_name="booking_requests"
    )
    lsa = models.ForeignKey(
        LSA_Profile, on_delete=models.CASCADE, related_name="booking_requests"
    )
    scheduled_start = models.DateTimeField(db_index=True)
    scheduled_end = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Statuses that "hold" a slot and therefore block double-booking.
    ACTIVE_STATUSES = [Status.PENDING, Status.CONFIRMED, Status.PAID]

    class Meta:
        ordering = ["scheduled_start"]
        indexes = [
            models.Index(fields=["lsa", "scheduled_start", "scheduled_end"]),
        ]

    def __str__(self):
        return f"Booking#{self.pk} {self.lsa} for {self.parent} @ {self.scheduled_start}"

    def clean(self):
        if self.scheduled_start and self.scheduled_end:
            if self.scheduled_end <= self.scheduled_start:
                raise ValidationError("scheduled_end must be after scheduled_start.")

    def overlaps_with(self, start, end):
        return self.scheduled_start < end and self.scheduled_end > start
