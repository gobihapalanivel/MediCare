from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncHour
from django.utils import timezone

from clinic.models import Appointment, Patient


def get_peak_hours(start_date=None, end_date=None):
    queryset = Appointment.objects.filter(status__in=["scheduled", "arrived", "completed"])
    if start_date is not None:
        queryset = queryset.filter(scheduled_at__date__gte=start_date)
    if end_date is not None:
        queryset = queryset.filter(scheduled_at__date__lte=end_date)

    return (
        queryset.annotate(hour=TruncHour("scheduled_at"))
        .values("hour")
        .annotate(total=Count("id"))
        .order_by("hour")
    )


def get_follow_up_patients(days_without_visit=30):
    cutoff = timezone.now() - timedelta(days=days_without_visit)
    return Patient.objects.filter(last_visit_at__lt=cutoff).order_by("last_visit_at")
