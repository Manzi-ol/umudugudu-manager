from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Attendance, Resident, UmugandaSession


@receiver(post_save, sender=UmugandaSession)
def create_attendance_rows(sender, instance, created, **kwargs):
    """Every active resident starts on the register as present."""
    if not created:
        return
    existing = set(instance.attendances.values_list("resident_id", flat=True))
    rows = [
        Attendance(session=instance, resident=resident)
        for resident in Resident.objects.filter(household__village=instance.village, is_active=True)
        if resident.pk not in existing
    ]
    if rows:
        Attendance.objects.bulk_create(rows, ignore_conflicts=True)
