from django.conf import settings
from django.db import OperationalError, ProgrammingError

from .models import Village


def village_context(request):
    try:
        villages = list(Village.objects.all()[:50])
    except (OperationalError, ProgrammingError):
        villages = []
    user = getattr(request, "user", None)
    can_lead = bool(
        user
        and user.is_authenticated
        and (user.is_staff or user.groups.filter(name="Village Leader").exists())
    )
    return {
        "nav_villages": villages,
        "currency": settings.UMUGANDA_CURRENCY,
        "default_fine": settings.UMUGANDA_FINE,
        "can_lead": can_lead,
        "sms_backend": getattr(settings, "SMS_BACKEND", "console"),
    }
