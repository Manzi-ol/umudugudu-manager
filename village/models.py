from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


def default_fine():
    return Decimal(getattr(settings, "UMUGANDA_FINE", 1000))


class Village(models.Model):
    name = models.CharField(max_length=120)
    sector = models.CharField(max_length=120, blank=True)
    district = models.CharField(max_length=120, blank=True)
    code = models.CharField(max_length=32, unique=True)
    leader_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("village_detail", args=[self.pk])

    @property
    def resident_count(self):
        return Resident.objects.filter(household__village=self, is_active=True).count()

    @property
    def household_count(self):
        return self.households.count()


class Household(models.Model):
    village = models.ForeignKey(Village, on_delete=models.CASCADE, related_name="households")
    code = models.CharField(max_length=32)
    head_name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True)
    address = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["village", "code"], name="unique_household_code_per_village")
        ]

    def __str__(self):
        return f"{self.code} - {self.head_name}"

    def get_absolute_url(self):
        return reverse("household_detail", args=[self.pk])

    @property
    def resident_count(self):
        return self.residents.filter(is_active=True).count()


class Resident(models.Model):
    SEX_CHOICES = [("F", "Female"), ("M", "Male")]

    household = models.ForeignKey(Household, on_delete=models.CASCADE, related_name="residents")
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    national_id = models.CharField(max_length=32, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    sex = models.CharField(max_length=1, choices=SEX_CHOICES, default="F")
    date_of_birth = models.DateField(null=True, blank=True)
    relationship = models.CharField(max_length=60, blank=True, default="Head")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "first_name", "last_name"],
                name="unique_resident_name_per_household",
            )
        ]

    def __str__(self):
        return self.full_name

    def get_absolute_url(self):
        return reverse("resident_detail", args=[self.pk])

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def village(self):
        return self.household.village

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    @property
    def contact_phone(self):
        return self.phone or self.household.phone

    @property
    def outstanding_fines(self):
        total = sum(
            (row.fine_due for row in self.attendances.all() if row.fine_due),
            Decimal("0"),
        )
        return total


class UmugandaSession(models.Model):
    village = models.ForeignKey(Village, on_delete=models.CASCADE, related_name="umuganda_sessions")
    date = models.DateField(default=timezone.localdate)
    activity = models.CharField(max_length=200, default="Community work")
    fine_amount = models.DecimalField(max_digits=10, decimal_places=0, default=default_fine)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["village", "date"], name="unique_umuganda_date_per_village")
        ]

    def __str__(self):
        return f"Umuganda {self.date} - {self.village.name}"

    def get_absolute_url(self):
        return reverse("session_detail", args=[self.pk])

    def sync_attendance(self):
        """Create a row for every active resident that has none yet."""
        existing = set(self.attendances.values_list("resident_id", flat=True))
        rows = [
            Attendance(session=self, resident=resident)
            for resident in Resident.objects.filter(household__village=self.village, is_active=True)
            if resident.pk not in existing
        ]
        Attendance.objects.bulk_create(rows, ignore_conflicts=True)
        return len(rows)

    @property
    def present_count(self):
        return self.attendances.filter(status=Attendance.PRESENT).count()

    @property
    def absent_count(self):
        return self.attendances.filter(status=Attendance.ABSENT).count()

    @property
    def excused_count(self):
        return self.attendances.filter(status=Attendance.EXCUSED).count()

    @property
    def fines_expected(self):
        return self.attendances.aggregate(total=models.Sum("fine_amount"))["total"] or Decimal("0")

    @property
    def fines_collected(self):
        return (
            self.attendances.filter(fine_paid=True).aggregate(total=models.Sum("fine_amount"))["total"]
            or Decimal("0")
        )

    @property
    def fines_outstanding(self):
        return self.fines_expected - self.fines_collected


class Attendance(models.Model):
    PRESENT = "present"
    ABSENT = "absent"
    EXCUSED = "excused"
    STATUS_CHOICES = [
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
        (EXCUSED, "Excused"),
    ]

    session = models.ForeignKey(UmugandaSession, on_delete=models.CASCADE, related_name="attendances")
    resident = models.ForeignKey(Resident, on_delete=models.CASCADE, related_name="attendances")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PRESENT)
    fine_amount = models.DecimalField(max_digits=10, decimal_places=0, default=0)
    fine_paid = models.BooleanField(default=False)
    fine_paid_on = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=200, blank=True)
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["resident__last_name", "resident__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["session", "resident"], name="unique_attendance_per_session")
        ]

    def __str__(self):
        return f"{self.resident} - {self.get_status_display()}"

    def save(self, *args, **kwargs):
        if self.status == self.ABSENT:
            self.fine_amount = self.session.fine_amount
        else:
            self.fine_amount = Decimal("0")
            self.fine_paid = False
            self.fine_paid_on = None
        if self.fine_paid and not self.fine_paid_on:
            self.fine_paid_on = timezone.localdate()
        super().save(*args, **kwargs)

    @property
    def fine_due(self):
        if self.fine_paid:
            return Decimal("0")
        return self.fine_amount


class IkiminaGroup(models.Model):
    village = models.ForeignKey(Village, on_delete=models.CASCADE, related_name="ikimina_groups")
    name = models.CharField(max_length=120)
    meeting_day = models.CharField(max_length=20, blank=True, default="Saturday")
    share_value = models.DecimalField(max_digits=10, decimal_places=0, default=1000)
    cycle_start = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["village", "name"], name="unique_ikimina_name_per_village")
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("ikimina_detail", args=[self.pk])

    @property
    def member_count(self):
        return self.memberships.filter(is_active=True).count()

    @property
    def balance(self):
        return sum((tx.signed_amount for tx in self.transactions.all()), Decimal("0"))

    @property
    def total_contributed(self):
        return (
            self.transactions.filter(kind=IkiminaTransaction.CONTRIBUTION).aggregate(
                total=models.Sum("amount")
            )["total"]
            or Decimal("0")
        )


class Membership(models.Model):
    group = models.ForeignKey(IkiminaGroup, on_delete=models.CASCADE, related_name="memberships")
    resident = models.ForeignKey(Resident, on_delete=models.CASCADE, related_name="memberships")
    shares = models.PositiveIntegerField(default=1)
    joined_at = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["resident__last_name", "resident__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "resident"], name="unique_membership_per_group")
        ]

    def __str__(self):
        return f"{self.resident} in {self.group}"

    @property
    def contributed(self):
        return (
            self.transactions.filter(kind=IkiminaTransaction.CONTRIBUTION).aggregate(
                total=models.Sum("amount")
            )["total"]
            or Decimal("0")
        )

    @property
    def loans_out(self):
        return (
            self.transactions.filter(kind=IkiminaTransaction.LOAN_OUT).aggregate(
                total=models.Sum("amount")
            )["total"]
            or Decimal("0")
        )

    @property
    def repaid(self):
        return (
            self.transactions.filter(kind=IkiminaTransaction.LOAN_REPAYMENT).aggregate(
                total=models.Sum("amount")
            )["total"]
            or Decimal("0")
        )

    @property
    def loan_balance(self):
        return max(self.loans_out - self.repaid, Decimal("0"))


class IkiminaTransaction(models.Model):
    CONTRIBUTION = "contribution"
    LOAN_OUT = "loan_out"
    LOAN_REPAYMENT = "loan_repayment"
    PAYOUT = "payout"
    SOCIAL_FUND = "social_fund"
    KIND_CHOICES = [
        (CONTRIBUTION, "Contribution"),
        (LOAN_OUT, "Loan given"),
        (LOAN_REPAYMENT, "Loan repayment"),
        (PAYOUT, "Payout / share out"),
        (SOCIAL_FUND, "Social fund"),
    ]
    SIGNS = {
        CONTRIBUTION: 1,
        LOAN_REPAYMENT: 1,
        LOAN_OUT: -1,
        PAYOUT: -1,
        SOCIAL_FUND: -1,
    }

    group = models.ForeignKey(IkiminaGroup, on_delete=models.CASCADE, related_name="transactions")
    member = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=CONTRIBUTION)
    amount = models.DecimalField(max_digits=12, decimal_places=0)
    date = models.DateField(default=timezone.localdate)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ikimina_transactions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} - {self.group}"

    @property
    def signed_amount(self):
        return Decimal(self.SIGNS.get(self.kind, 1)) * self.amount


class Announcement(models.Model):
    village = models.ForeignKey(Village, on_delete=models.CASCADE, related_name="announcements")
    title = models.CharField(max_length=160)
    body = models.TextField()
    published_on = models.DateField(default=timezone.localdate)
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="announcements",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-published_on", "-id"]

    def __str__(self):
        return self.title


class SMSMessage(models.Model):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"
    STATUS_CHOICES = [
        (QUEUED, "Queued"),
        (SENT, "Sent"),
        (FAILED, "Failed"),
    ]

    village = models.ForeignKey(
        Village,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sms_messages",
    )
    resident = models.ForeignKey(
        Resident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sms_messages",
    )
    phone = models.CharField(max_length=32)
    body = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=QUEUED)
    provider = models.CharField(max_length=40, blank=True)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.phone}: {self.body[:40]}"
