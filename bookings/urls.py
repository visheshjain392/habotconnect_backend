from django.urls import path

from .views import BookingCreateView, BookingListView, LSASearchView

urlpatterns = [
    path("bookings/", BookingCreateView.as_view(), name="booking-create"),
    path("bookings/list/", BookingListView.as_view(), name="booking-list"),
    path("lsas/search/", LSASearchView.as_view(), name="lsa-search"),
]
