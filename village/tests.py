from decimal import Decimal
import os
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (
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


class VillageTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.leader = user_model.objects.create_user("leader", password="secret123", is_staff=True)
        cls.member = user_model.objects.create_user("member", password="secret123")
        leader_group = Group.objects.create(name="Village Leader")
        cls.group_user = user_model.objects.create_user("chief", password="secret123")
        cls.group_user.groups.add(leader_group)

        cls.village = Village.objects.create(name="Gatenga", code="GAT-01", sector="Gatenga")
        cls.household = Household.objects.create(
            village=cls.village, code="H-001", head_name="Jean Habimana", phone="0788110001"
        )
        cls.resident_one = Resident.objects.create(
            household=cls.household, first_name="Jean", last_name="Habimana", sex="M", relationship="Head"
        )
        cls.resident_two = Resident.objects.create(
            household=cls.household, first_name="Claudine", last_name="Uwimana", sex="F", relationship="Spouse"
        )
        cls.resident_three = Resident.objects.create(
            household=cls.household, first_name="Eric", last_name="Nkurunziza", sex="M", relationship="Child"
        )
        cls.session = UmugandaSession.objects.create(
            village=cls.village, date="2026-01-31", activity="Road cleaning", fine_amount=Decimal("1000")
        )
        cls.ikimina = IkiminaGroup.objects.create(
            village=cls.village, name="Ubumwe", share_value=Decimal("2000")
        )
        cls.membership = Membership.objects.create(
            group=cls.ikimina, resident=cls.resident_one, shares=2
        )


class AttendanceTests(VillageTestData):
    def test_session_creates_register_rows(self):
        self.assertEqual(self.session.attendances.count(), 3)

    def test_absence_creates_fine(self):
        attendance = self.session.attendances.get(resident=self.resident_one)
        attendance.status = Attendance.ABSENT
        attendance.save()
        self.assertEqual(attendance.fine_amount, Decimal("1000"))
        self.assertEqual(attendance.fine_due, Decimal("1000"))
        self.assertEqual(self.session.fines_expected, Decimal("1000"))

    def test_paying_a_fine_clears_the_balance(self):
        attendance = self.session.attendances.get(resident=self.resident_one)
        attendance.status = Attendance.ABSENT
        attendance.save()
        attendance.fine_paid = True
        attendance.save()
        attendance.refresh_from_db()
        self.assertEqual(attendance.fine_due, Decimal("0"))
        self.assertEqual(self.session.fines_collected, Decimal("1000"))
        self.assertEqual(self.session.fines_outstanding, Decimal("0"))

    def test_marking_present_removes_fine(self):
        attendance = self.session.attendances.get(resident=self.resident_one)
        attendance.status = Attendance.ABSENT
        attendance.save()
        attendance.status = Attendance.PRESENT
        attendance.save()
        attendance.refresh_from_db()
        self.assertEqual(attendance.fine_amount, Decimal("0"))
        self.assertFalse(attendance.fine_paid)

    def test_absent_resident_outstanding_fines(self):
        attendance = self.session.attendances.get(resident=self.resident_one)
        attendance.status = Attendance.ABSENT
        attendance.save()
        self.assertEqual(self.resident_one.outstanding_fines, Decimal("1000"))


class IkiminaTests(VillageTestData):
    def test_balance_counts_contributions_loans_and_repayments(self):
        IkiminaTransaction.objects.create(
            group=self.ikimina, member=self.membership,
            kind=IkiminaTransaction.CONTRIBUTION, amount=Decimal("2000"),
        )
        IkiminaTransaction.objects.create(
            group=self.ikimina, member=self.membership,
            kind=IkiminaTransaction.LOAN_OUT, amount=Decimal("500"),
        )
        IkiminaTransaction.objects.create(
            group=self.ikimina, member=self.membership,
            kind=IkiminaTransaction.LOAN_REPAYMENT, amount=Decimal("200"),
        )
        IkiminaTransaction.objects.create(
            group=self.ikimina, kind=IkiminaTransaction.SOCIAL_FUND, amount=Decimal("100"),
        )
        self.assertEqual(self.ikimina.balance, Decimal("1600"))

    def test_membership_loan_balance(self):
        IkiminaTransaction.objects.create(
            group=self.ikimina, member=self.membership,
            kind=IkiminaTransaction.LOAN_OUT, amount=Decimal("500"),
        )
        IkiminaTransaction.objects.create(
            group=self.ikimina, member=self.membership,
            kind=IkiminaTransaction.LOAN_REPAYMENT, amount=Decimal("200"),
        )
        self.assertEqual(self.membership.loan_balance, Decimal("300"))
        self.assertEqual(self.membership.contributed, Decimal("0"))


class AccessTests(VillageTestData):
    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_leader_can_create_village(self):
        self.client.force_login(self.leader)
        response = self.client.post(
            reverse("village_create"),
            {"name": "Kicukiro", "code": "KIC-01", "sector": "Kicukiro", "district": "Kicukiro", "leader_name": "", "phone": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Village.objects.filter(code="KIC-01").exists())

    def test_group_member_counts_as_leader(self):
        self.client.force_login(self.group_user)
        response = self.client.get(reverse("village_create"))
        self.assertEqual(response.status_code, 200)

    def test_plain_user_cannot_create_village(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse("village_create"), {"name": "Nope", "code": "NO-1"})
        self.assertEqual(response.status_code, 403)

    def test_plain_user_cannot_change_attendance(self):
        self.client.force_login(self.member)
        attendance = self.session.attendances.get(resident=self.resident_one)
        response = self.client.post(
            reverse("session_detail", args=[self.session.pk]),
            {f"status_{attendance.resident_id}": "absent", "action": "save"},
        )
        self.assertEqual(response.status_code, 403)


class WorkflowTests(VillageTestData):
    def test_marking_attendance_through_the_view(self):
        self.client.force_login(self.leader)
        attendance = self.session.attendances.get(resident=self.resident_one)
        response = self.client.post(
            reverse("session_detail", args=[self.session.pk]),
            {
                f"status_{attendance.resident_id}": "absent",
                f"paid_{attendance.resident_id}": "on",
                f"status_{self.resident_two.pk}": "present",
                f"status_{self.resident_three.pk}": "excused",
                "action": "save",
            },
        )
        self.assertRedirects(response, reverse("session_detail", args=[self.session.pk]))
        attendance.refresh_from_db()
        self.assertEqual(attendance.status, Attendance.ABSENT)
        self.assertTrue(attendance.fine_paid)

    def test_sms_compose_records_messages(self):
        self.client.force_login(self.leader)
        response = self.client.post(
            reverse("sms_compose"),
            {"village": self.village.pk, "audience": "all", "body": "Umuganda Saturday 8:00"},
        )
        self.assertRedirects(response, reverse("sms_outbox"))
        messages = SMSMessage.objects.all()
        self.assertEqual(messages.count(), 3)
        self.assertTrue(all(m.status == SMSMessage.SENT for m in messages))

    def test_printable_pages_render(self):
        self.client.force_login(self.leader)
        for url in [
            reverse("dashboard"),
            reverse("village_detail", args=[self.village.pk]),
            reverse("resident_list"),
            reverse("session_detail", args=[self.session.pk]),
            reverse("session_register", args=[self.session.pk]),
            reverse("ikimina_detail", args=[self.ikimina.pk]),
            reverse("ikimina_statement", args=[self.ikimina.pk]),
            reverse("report_overview"),
            reverse("sms_outbox"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class SeedCommandTests(TestCase):
    def test_seed_demo_builds_a_usable_village(self):
        call_command("seed_demo", verbosity=0)
        village = Village.objects.get(code="GAT-01")
        self.assertGreater(village.household_count, 5)
        self.assertGreater(village.resident_count, 20)
        self.assertEqual(village.umuganda_sessions.count(), 3)
        self.assertEqual(village.ikimina_groups.count(), 2)
        self.assertTrue(
            get_user_model().objects.get(username="leader").check_password("umudugudu123")
        )


class EnsureSuperuserTests(TestCase):
    def test_creates_superuser_from_environment(self):
        env = {
            "DJANGO_SUPERUSER_USERNAME": "boss",
            "DJANGO_SUPERUSER_PASSWORD": "pass12345",
            "DJANGO_SUPERUSER_EMAIL": "boss@example.com",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            call_command("ensure_superuser", verbosity=0)
        user = get_user_model().objects.get(username="boss")
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("pass12345"))
        self.assertTrue(user.groups.filter(name="Village Leader").exists())

    def test_skips_without_credentials(self):
        with mock.patch.dict(
            os.environ,
            {"DJANGO_SUPERUSER_USERNAME": "", "DJANGO_SUPERUSER_PASSWORD": ""},
            clear=False,
        ):
            call_command("ensure_superuser", verbosity=0)
        self.assertFalse(get_user_model().objects.filter(username="").exists())
