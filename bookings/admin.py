from django.contrib import admin

from .models import Booking_Request, LSA_Profile, Parent


@admin.register(Parent)
class ParentAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "phone", "created_at")
    search_fields = ("name", "email")


@admin.register(LSA_Profile)
class LSAProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "skills", "rating", "is_available")
    list_filter = ("is_available",)
    search_fields = ("name", "email", "skills")


@admin.register(Booking_Request)
class BookingRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "parent",
        "lsa",
        "scheduled_start",
        "scheduled_end",
        "status",
    )
    list_filter = ("status",)
    autocomplete_fields = ()
