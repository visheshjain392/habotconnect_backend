# HabotConnect — LSA Booking Backend

Production-ready backend prototype for the HabotConnect LSA (Learning Support
Assistant) booking platform. Built with **Django 5 + Django REST Framework**.

## Table of Contents
- [Architecture & Design Choices](#architecture--design-choices)
- [Database Schema](#database-schema)
- [Setup Instructions](#setup-instructions)
- [API Endpoints](#api-endpoints)
- [Query Optimization Notes](#query-optimization-notes)
- [Testing](#testing)
- [CI/CD](#cicd)

---

## Architecture & Design Choices

### Why Django + DRF (MVC vs MVT)
Django itself follows the **MVT** (Model–View–Template) pattern. For a pure
JSON API, though, there is no HTML template layer — DRF **serializers** take
over that responsibility, converting model instances into JSON and
validating incoming payloads. So the practical mapping in this codebase is:

| Traditional MVC | This project              |
|------------------|---------------------------|
| Model            | `bookings/models.py`      |
| Controller       | `bookings/views.py`       |
| View (presentation) | `bookings/serializers.py` |

DRF's class-based `generics.CreateAPIView` / `ListAPIView` were chosen over
raw `APIView` for the two core CRUD-style endpoints because they give free
pagination, consistent error formatting, and less boilerplate — while the
webhook endpoint uses a plain `APIView` since it doesn't fit the
list/create/retrieve mould.

### Poka-Yoke (mistake-proofing) decisions
- **Double-booking is prevented at the data layer, not just the UI.** The
  overlap check in `BookingRequestSerializer.validate()` runs a single
  indexed query (`scheduled_start__lt=end, scheduled_end__gt=start`) against
  only *active* bookings (`pending`, `confirmed`, `paid`) for that LSA — a
  cancelled or failed booking can never block a new one.
- **Payment state is driven only by the gateway webhook**, never by manual
  status edits — see `PaymentWebhookView`. This keeps `Booking_Request.status`
  as a single source of truth that always reflects reality.
- **A flaky payment gateway can never break booking creation** —
  `services.initiate_payment()` catches `requests.exceptions.RequestException`
  and logs + returns `None` rather than raising, so booking creation and
  payment initiation are decoupled failure domains.

### Why SQLite by default
The project defaults to SQLite so `git clone && pip install && pytest` works
with zero external setup (matches the "self-screening, no hand-holding"
spirit of this assessment). Swapping to PostgreSQL/MySQL in production is a
one-line change to `config/settings.py DATABASES` — the ORM code is
DB-agnostic.

---

## Database Schema

```
Parent                     LSA_Profile                  Booking_Request
------                     -----------                  ---------------
id (PK)                    id (PK)                       id (PK)
name                       name                           parent_id (FK -> Parent)
email (unique, indexed)    email (unique, indexed)        lsa_id (FK -> LSA_Profile)
phone                      skills (indexed, CSV tags)      scheduled_start (indexed)
created_at                 rating                          scheduled_end (indexed)
                           is_available (indexed)          status (indexed, enum)
                           created_at                       notes
                                                             created_at / updated_at
```

**Relationships:** `Parent 1---N Booking_Request N---1 LSA_Profile`
(a booking always belongs to exactly one parent and one LSA).

**Indexes:**
- `LSA_Profile(is_available, skills)` composite index — speeds up the search
  endpoint's most common filter combination.
- `Booking_Request(lsa, scheduled_start, scheduled_end)` composite index —
  speeds up the overlap-detection query used by both the double-booking
  guard and the search endpoint's availability filter.

---

## Setup Instructions

```bash
# 1. Clone and enter the repo
git clone <your-repo-url>
cd habotconnect_backend

# 2. Create a virtual environment (recommended)
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Apply migrations
python manage.py migrate

# 5. (Optional) create an admin user
python manage.py createsuperuser

# 6. Run the dev server
python manage.py runserver
```

The API is now available at `http://127.0.0.1:8000/api/v1/...`

### Environment variables (all optional, sensible defaults provided)
| Variable | Purpose | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | Django secret key | dev key (change in prod!) |
| `DJANGO_DEBUG` | Debug mode | `True` |
| `PAYMENT_GATEWAY_BASE_URL` | Mock payment gateway base URL | `https://mock-payments.example.com/api` |
| `PAYMENT_WEBHOOK_SECRET` | Shared secret for verifying webhook calls | `dev-webhook-secret` |

---

## API Endpoints

### `POST /api/v1/bookings/`
Create a booking. Rejects overlapping (double-booked) sessions for the same LSA.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/bookings/ \
  -H "Content-Type: application/json" \
  -d '{
        "parent": 1,
        "lsa": 2,
        "scheduled_start": "2026-08-10T09:00:00Z",
        "scheduled_end": "2026-08-10T10:00:00Z"
      }'
```
`201 Created` on success. `400 Bad Request` with a `non_field_errors` message
if the requested window overlaps an existing active booking for that LSA.

### `GET /api/v1/lsas/search/`
Search available LSAs. Query params (all optional, combinable):

| Param | Example | Meaning |
|---|---|---|
| `skill` | `?skill=dyslexia` | Case-insensitive substring match on skills |
| `available` | `?available=true` | Filter by `is_available` |
| `start` / `end` | `?start=2026-08-10T09:00:00Z&end=2026-08-10T10:00:00Z` | Excludes LSAs already booked in that window |

Returns each LSA plus an `active_bookings_count` field (see
[Query Optimization Notes](#query-optimization-notes)).

### `GET /api/v1/bookings/list/`
Lists all bookings with parent/LSA details pre-joined.

### `POST /api/payments/webhook/`
Mock payment gateway calls this to report success/failure.

```bash
curl -X POST http://127.0.0.1:8000/api/payments/webhook/ \
  -H "Content-Type: application/json" \
  -d '{"booking_id": 1, "event": "payment.succeeded", "transaction_id": "txn_123"}'
```

---

## Query Optimization Notes

**The N+1 problem this project explicitly solves:** a naive LSA search that
shows "how many active bookings does each LSA currently have" would run
1 query to fetch the LSA list, then loop and run 1 more query per LSA to
count their bookings — `N+1` queries total, which gets slower linearly as
the LSA table grows.

**Fix used here** (`bookings/views.py::LSASearchView.get_queryset`):
```python
LSA_Profile.objects.annotate(
    active_bookings_count=Count(
        "booking_requests",
        filter=Q(booking_requests__status__in=Booking_Request.ACTIVE_STATUSES),
    )
)
```
This produces a single SQL query with a `LEFT JOIN` + `GROUP BY`, so the
query count stays constant (1) no matter how many LSAs or bookings exist.
`test_lsa_search_returns_active_bookings_count_without_n_plus_1` asserts
this directly using `django_assert_max_num_queries`.

The same principle (`select_related`) is applied to `BookingListView` and
`BookingCreateView` so that serializing `parent` / `lsa` on a booking never
triggers a second query per row.

---

## Testing

```bash
python -m pytest -v
```

12 tests covering:
- Model behavior (skill parsing, overlap detection)
- Booking creation success/failure paths
- **Double-booking rejection** and the boundary case (back-to-back bookings
  that touch but don't overlap should succeed)
- LSA search filtering and its N+1-free query count
- Payment webhook success/failure transitions and unknown-booking handling
- Payment gateway integration resilience (mocked network failure)

## CI/CD

`.github/workflows/ci.yml` runs on every push/PR: installs dependencies,
checks for missing migrations, and runs the full pytest suite on
Python 3.12.
