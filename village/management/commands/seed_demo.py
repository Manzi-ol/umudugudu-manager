import os
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from village.models import (
    Announcement,
    Attendance,
    Household,
    IkiminaGroup,
    IkiminaTransaction,
    Membership,
    Resident,
    SMSMessage,
    UmugandaSession,
    Village,
)

MALE_NAMES = [
    "Jean Bosco", "Emmanuel", "Eric", "Patrick", "Claude", "Olivier",
    "Innocent", "Fabrice", "Thierry", "Didier", "Aimable", "Theogene",
]
FEMALE_NAMES = [
    "Marie", "Claudine", "Josiane", "Immaculee", "Chantal", "Alice",
    "Grace", "Diane", "Solange", "Providence", "Vestine", "Sandrine",
]
SURNAMES = [
    "Habimana", "Uwimana", "Niyonsaba", "Mukamana", "Nkurunziza", "Uwamahoro",
    "Bizimana", "Hakizimana", "Mugisha", "Ingabire", "Kagabo", "Mutoni",
]
HOUSEHOLDS = [
    ("H-001", "Jean Bosco Habimana", "0788110001", "Near the water tank"),
    ("H-002", "Claudine Uwimana", "0788110002", "Behind the health post"),
    ("H-003", "Emmanuel Nkurunziza", "0788110003", "Gatenga road, plot 14"),
    ("H-004", "Josiane Mukamana", "0788110004", "Next to the school fence"),
    ("H-005", "Eric Hakizimana", "0788110005", "Lower cell, plot 7"),
    ("H-006", "Immaculee Uwamahoro", "", "Upper cell, plot 22"),
    ("H-007", "Patrick Mugisha", "0788110007", "Market side"),
    ("H-008", "Alice Ingabire", "0788110008", "Near the church"),
    ("H-009", "Fabrice Bizimana", "0788110009", "Gatenga centre"),
    ("H-010", "Providence Mutoni", "0788110010", "Behind the maize mill"),
]
RELATIONSHIPS = ["Spouse", "Child", "Child", "Child", "Parent", "Other"]


class Command(BaseCommand):
    help = "Create a demo village with households, umuganda, ikimina and announcements."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo village first.")
        parser.add_argument("--username", default="leader")
        parser.add_argument(
            "--password",
            default=os.environ.get("DEMO_PASSWORD", "umudugudu123"),
        )

    @transaction.atomic
    def handle(self, *args, **options):
        existing = Village.objects.filter(code="GAT-01").first()
        if existing and not options["reset"]:
            self.stdout.write(
                self.style.WARNING("Demo village already exists. Use --reset to rebuild it.")
            )
            return
        if existing:
            existing.delete()
            self.stdout.write("Removed the previous demo village.")

        village = Village.objects.create(
            name="Gatenga",
            code="GAT-01",
            sector="Gatenga",
            district="Kicukiro",
            leader_name="Jean Bosco Habimana",
            phone="0788110001",
        )

        residents = []
        for index, (code, head_name, phone, address) in enumerate(HOUSEHOLDS):
            household = Household.objects.create(
                village=village,
                code=code,
                head_name=head_name,
                phone=phone,
                address=address,
            )
            first, last = head_name.split(" ", 1)
            head = Resident.objects.create(
                household=household,
                first_name=first,
                last_name=last,
                sex="M" if index % 2 == 0 else "F",
                relationship="Head",
                phone=phone,
                date_of_birth=timezone.localdate() - timedelta(days=365 * (34 + index)),
            )
            residents.append(head)

            used = {(first, last)}
            extra = 2 + (index % 3)
            for position in range(extra):
                male = (index + position) % 2 == 0
                name = (MALE_NAMES if male else FEMALE_NAMES)[(index * 3 + position) % 12]
                surname = SURNAMES[(index + position) % 12]
                attempt = 0
                while (name, surname) in used and attempt < len(SURNAMES):
                    surname = SURNAMES[(SURNAMES.index(surname) + 1) % len(SURNAMES)]
                    attempt += 1
                used.add((name, surname))
                resident = Resident.objects.create(
                    household=household,
                    first_name=name,
                    last_name=surname,
                    sex="M" if male else "F",
                    relationship=RELATIONSHIPS[position % len(RELATIONSHIPS)],
                    phone=f"0788{(index * 10 + position + 100):06d}" if position < 2 else "",
                    date_of_birth=timezone.localdate()
                    - timedelta(days=365 * (6 + index + position * 4)),
                )
                residents.append(resident)

        today = timezone.localdate()
        session_specs = [
            (today - timedelta(days=58), "Road maintenance and drainage cleaning"),
            (today - timedelta(days=30), "Tree planting along the cell road"),
            (today - timedelta(days=2), "Cleaning the health post surroundings"),
        ]
        for offset, (session_date, activity) in enumerate(session_specs):
            session = UmugandaSession.objects.create(
                village=village,
                date=session_date,
                activity=activity,
                fine_amount=Decimal("1000"),
            )
            for index, attendance in enumerate(session.attendances.all()):
                if index % 9 == 0:
                    attendance.status = Attendance.ABSENT
                elif index % 13 == 0:
                    attendance.status = Attendance.EXCUSED
                else:
                    attendance.status = Attendance.PRESENT
                attendance.save()
                if attendance.status == Attendance.ABSENT and offset == 0 and index % 18 == 0:
                    attendance.fine_paid = True
                    attendance.save()

        group_specs = [
            ("Ubumwe Ikimina", "Saturday", Decimal("2000"), 0, 14),
            ("Terimbere Ikimina", "Sunday", Decimal("1000"), 14, 28),
        ]
        for name, meeting_day, share_value, start, end in group_specs:
            group = IkiminaGroup.objects.create(
                village=village,
                name=name,
                meeting_day=meeting_day,
                share_value=share_value,
                cycle_start=today - timedelta(days=120),
            )
            members = []
            for index, resident in enumerate(residents[start:end]):
                members.append(
                    Membership.objects.create(
                        group=group,
                        resident=resident,
                        shares=1 + (index % 3),
                        joined_at=today - timedelta(days=110 - index),
                    )
                )
            for index, membership in enumerate(members):
                IkiminaTransaction.objects.create(
                    group=group,
                    member=membership,
                    kind=IkiminaTransaction.CONTRIBUTION,
                    amount=share_value * membership.shares,
                    date=today - timedelta(days=60 - index),
                    note="Monthly contribution",
                )
                if index % 5 == 0:
                    IkiminaTransaction.objects.create(
                        group=group,
                        member=membership,
                        kind=IkiminaTransaction.CONTRIBUTION,
                        amount=share_value * membership.shares,
                        date=today - timedelta(days=20),
                        note="Second contribution",
                    )
            if members:
                IkiminaTransaction.objects.create(
                    group=group,
                    member=members[0],
                    kind=IkiminaTransaction.LOAN_OUT,
                    amount=Decimal("10000"),
                    date=today - timedelta(days=45),
                    note="School fees loan",
                )
                IkiminaTransaction.objects.create(
                    group=group,
                    member=members[0],
                    kind=IkiminaTransaction.LOAN_REPAYMENT,
                    amount=Decimal("4000"),
                    date=today - timedelta(days=10),
                    note="First instalment",
                )
                IkiminaTransaction.objects.create(
                    group=group,
                    kind=IkiminaTransaction.SOCIAL_FUND,
                    amount=Decimal("3000"),
                    date=today - timedelta(days=15),
                    note="Support for a bereaved family",
                )

        Announcement.objects.create(
            village=village,
            title="Umuganda this Saturday",
            body="We meet at the cell office at 8:00. Bring hoes and gloves. The health post path needs clearing.",
            published_on=today,
        )
        Announcement.objects.create(
            village=village,
            title="Ikimina contributions due",
            body="Ubumwe members should bring their monthly contribution to the Saturday meeting. Loans approved last month are due at the end of the month.",
            published_on=today - timedelta(days=6),
        )
        Announcement.objects.create(
            village=village,
            title="New household registration",
            body="Families who moved into the lower cell should visit the village office with their national IDs to be added to the registry.",
            published_on=today - timedelta(days=18),
        )

        for resident in residents[:2]:
            SMSMessage.objects.create(
                village=village,
                resident=resident,
                phone=resident.contact_phone,
                body="Reminder: umuganda this Saturday at 8:00 at the cell office.",
                status=SMSMessage.SENT,
                provider="console",
                sent_at=timezone.now() - timedelta(hours=20),
            )

        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=options["username"],
            defaults={"is_staff": True, "is_superuser": True, "first_name": "Village", "last_name": "Leader"},
        )
        user.is_staff = True
        user.is_superuser = True
        user.set_password(options["password"])
        user.save()
        leader_group, _ = Group.objects.get_or_create(name="Village Leader")
        user.groups.add(leader_group)

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"  Village: {village.name} ({village.code})")
        self.stdout.write(f"  Households: {village.household_count}")
        self.stdout.write(f"  Residents: {village.resident_count}")
        self.stdout.write(f"  Umuganda sessions: {village.umuganda_sessions.count()}")
        self.stdout.write(f"  Ikimina groups: {village.ikimina_groups.count()}")
        self.stdout.write(
            f"  Login: {options['username']} / {options['password']} "
            f"({'created' if created else 'password reset'})"
        )
