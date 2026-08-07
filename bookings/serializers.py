from rest_framework import serializers

from .models import Booking_Request, LSA_Profile, Parent


class ParentMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Parent
        fields = ["id", "name", "email"]


class LSAProfileSerializer(serializers.ModelSerializer):
    # Populated via annotate() in the view to avoid N+1 queries.
    active_bookings_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = LSA_Profile
        fields = [
            "id",
            "name",
            "email",
            "skills",
            "rating",
            "is_available",
            "active_bookings_count",
        ]


class BookingRequestSerializer(serializers.ModelSerializer):
    parent_detail = ParentMiniSerializer(source="parent", read_only=True)
    lsa_name = serializers.CharField(source="lsa.name", read_only=True)

    class Meta:
        model = Booking_Request
        fields = [
            "id",
            "parent",
            "parent_detail",
            "lsa",
            "lsa_name",
            "scheduled_start",
            "scheduled_end",
            "status",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["status", "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("scheduled_start")
        end = attrs.get("scheduled_end")
        lsa = attrs.get("lsa")

        if start and end and end <= start:
            raise serializers.ValidationError(
                {"scheduled_end": "Must be after scheduled_start."}
            )

        if not lsa.is_available:
            raise serializers.ValidationError(
                {"lsa": "This LSA is not currently available for bookings."}
            )

        # --- Double-booking guard (Poka-Yoke: make the invalid state
        # impossible to create, rather than relying on a human to notice) ---
        # A single indexed query checks for any existing ACTIVE booking for
        # this LSA whose window overlaps the requested window:
        #   existing.start < new.end  AND  existing.end > new.start
        overlapping = Booking_Request.objects.filter(
            lsa=lsa,
            status__in=Booking_Request.ACTIVE_STATUSES,
            scheduled_start__lt=end,
            scheduled_end__gt=start,
        )
        if self.instance is not None:
            overlapping = overlapping.exclude(pk=self.instance.pk)

        if overlapping.exists():
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "This LSA already has an overlapping booking in that "
                        "time window. Please choose a different slot."
                    ]
                }
            )

        return attrs
