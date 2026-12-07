from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from . import sms
from .forms import (
    AnnouncementForm,
    HouseholdForm,
    IkiminaGroupForm,
    IkiminaTransactionForm,
    MembershipForm,
    ResidentForm,
    SMSComposeForm,
    UmugandaSessionForm,
    VillageForm,
)
from .models import (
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


def leader_required(view):
    """Allow staff/superusers and members of the 'Village Leader' group."""

    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_staff or user.groups.filter(name="Village Leader").exists()):
            raise PermissionDenied("Village leader access is required for this action.")
        return view(request, *args, **kwargs)

    return wrapper


def _money(value):
    return value or Decimal("0")


def dashboard(request):
    unpaid = Attendance.objects.filter(status=Attendance.ABSENT, fine_paid=False).aggregate(
        total=Sum("fine_amount")
    )["total"]
    context = {
        "village_count": Village.objects.count(),
        "household_count": Household.objects.count(),
        "resident_count": Resident.objects.filter(is_active=True).count(),
        "session_count": UmugandaSession.objects.count(),
        "group_count": IkiminaGroup.objects.filter(is_active=True).count(),
        "unpaid_fines": _money(unpaid),
        "recent_sessions": UmugandaSession.objects.select_related("village")[:5],
        "groups": IkiminaGroup.objects.select_related("village")[:5],
        "announcements": Announcement.objects.filter(is_published=True).select_related("village")[:4],
        "recent_sms": SMSMessage.objects.select_related("village", "resident")[:5],
    }
    return render(request, "village/dashboard.html", context)


# --- Villages ------------------------------------------------------------


def village_list(request):
    villages = Village.objects.annotate(
        households_total=Count("households", distinct=True),
        residents_total=Count("households__residents", filter=Q(households__residents__is_active=True), distinct=True),
    )
    return render(request, "village/village_list.html", {"villages": villages})


def village_detail(request, pk):
    village = get_object_or_404(Village, pk=pk)
    households = village.households.annotate(
        resident_total=Count("residents", filter=Q(residents__is_active=True))
    )
    sessions = village.umuganda_sessions.all()[:6]
    groups = village.ikimina_groups.all()
    unpaid = Attendance.objects.filter(
        session__village=village, status=Attendance.ABSENT, fine_paid=False
    ).aggregate(total=Sum("fine_amount"))["total"]
    context = {
        "village": village,
        "households": households,
        "sessions": sessions,
        "groups": groups,
        "unpaid_fines": _money(unpaid),
        "announcements": village.announcements.filter(is_published=True)[:3],
    }
    return render(request, "village/village_detail.html", context)


@leader_required
def village_create(request):
    form = VillageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        village = form.save()
        messages.success(request, f"Village {village.name} created.")
        return redirect(village)
    return render(request, "village/form.html", {"form": form, "title": "Add village"})


@leader_required
def village_edit(request, pk):
    village = get_object_or_404(Village, pk=pk)
    form = VillageForm(request.POST or None, instance=village)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Village updated.")
        return redirect(village)
    return render(request, "village/form.html", {"form": form, "title": f"Edit {village.name}"})


# --- Households ----------------------------------------------------------


def household_list(request):
    households = Household.objects.select_related("village").annotate(
        resident_total=Count("residents", filter=Q(residents__is_active=True))
    )
    village_id = request.GET.get("village")
    if village_id:
        households = households.filter(village_id=village_id)
    return render(
        request,
        "village/household_list.html",
        {"households": households, "selected_village": village_id},
    )


def household_detail(request, pk):
    household = get_object_or_404(Household.objects.select_related("village"), pk=pk)
    return render(
        request,
        "village/household_detail.html",
        {"household": household, "residents": household.residents.all()},
    )


@leader_required
def household_create(request):
    initial = {}
    if request.GET.get("village"):
        initial["village"] = request.GET["village"]
    form = HouseholdForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        household = form.save()
        messages.success(request, f"Household {household.code} added.")
        return redirect(household)
    return render(request, "village/form.html", {"form": form, "title": "Add household"})


@leader_required
def household_edit(request, pk):
    household = get_object_or_404(Household, pk=pk)
    form = HouseholdForm(request.POST or None, instance=household)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Household updated.")
        return redirect(household)
    return render(request, "village/form.html", {"form": form, "title": f"Edit household {household.code}"})


# --- Residents -----------------------------------------------------------


def resident_list(request):
    residents = Resident.objects.select_related("household", "household__village").filter(is_active=True)
    query = (request.GET.get("q") or "").strip()
    village_id = request.GET.get("village")
    if village_id:
        residents = residents.filter(household__village_id=village_id)
    if query:
        residents = residents.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(phone__icontains=query)
            | Q(household__code__icontains=query)
        )
    return render(
        request,
        "village/resident_list.html",
        {"residents": residents[:300], "query": query, "selected_village": village_id, "total": residents.count()},
    )


def resident_detail(request, pk):
    resident = get_object_or_404(
        Resident.objects.select_related("household", "household__village"), pk=pk
    )
    context = {
        "resident": resident,
        "attendances": resident.attendances.select_related("session")[:12],
        "memberships": resident.memberships.select_related("group"),
        "sms_messages": resident.sms_messages.all()[:6],
    }
    return render(request, "village/resident_detail.html", context)


@leader_required
def resident_create(request):
    initial = {}
    if request.GET.get("household"):
        initial["household"] = request.GET["household"]
    form = ResidentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        resident = form.save()
        messages.success(request, f"{resident.full_name} added.")
        return redirect(resident)
    return render(request, "village/form.html", {"form": form, "title": "Add resident"})


@leader_required
def resident_edit(request, pk):
    resident = get_object_or_404(Resident, pk=pk)
    form = ResidentForm(request.POST or None, instance=resident)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Resident updated.")
        return redirect(resident)
    return render(request, "village/form.html", {"form": form, "title": f"Edit {resident.full_name}"})


# --- Umuganda ------------------------------------------------------------


def session_list(request):
    sessions = UmugandaSession.objects.select_related("village").annotate(
        present_total=Count("attendances", filter=Q(attendances__status=Attendance.PRESENT)),
        absent_total=Count("attendances", filter=Q(attendances__status=Attendance.ABSENT)),
    )
    village_id = request.GET.get("village")
    if village_id:
        sessions = sessions.filter(village_id=village_id)
    return render(
        request,
        "village/session_list.html",
        {"sessions": sessions, "selected_village": village_id},
    )


def session_detail(request, pk):
    session = get_object_or_404(UmugandaSession.objects.select_related("village"), pk=pk)

    if request.method == "POST":
        if not (request.user.is_staff or request.user.groups.filter(name="Village Leader").exists()):
            raise PermissionDenied("Village leader access is required to update the register.")
        action = request.POST.get("action", "save")
        if action == "sync":
            added = session.sync_attendance()
            messages.success(request, f"Register synced, {added} new row(s) added.")
        else:
            rows = {row.resident_id: row for row in session.attendances.all()}
            updated = 0
            for resident_id, attendance in rows.items():
                status = request.POST.get(f"status_{resident_id}")
                if status in dict(Attendance.STATUS_CHOICES):
                    attendance.status = status
                if attendance.status == Attendance.ABSENT:
                    attendance.fine_paid = request.POST.get(f"paid_{resident_id}") == "on"
                attendance.save()
                updated += 1
            messages.success(request, f"Attendance saved for {updated} resident(s).")
        return redirect(session)

    session.sync_attendance()
    attendances = session.attendances.select_related("resident", "resident__household").order_by(
        "resident__household__code", "resident__last_name"
    )
    context = {
        "session": session,
        "attendances": attendances,
        "present": session.present_count,
        "absent": session.absent_count,
        "excused": session.excused_count,
    }
    return render(request, "village/session_detail.html", context)


@leader_required
def session_create(request):
    initial = {"date": timezone.localdate()}
    if request.GET.get("village"):
        initial["village"] = request.GET["village"]
    form = UmugandaSessionForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        session = form.save()
        messages.success(request, "Umuganda session created with a full register.")
        return redirect(session)
    return render(request, "village/form.html", {"form": form, "title": "Add umuganda session"})


def session_register(request, pk):
    session = get_object_or_404(UmugandaSession.objects.select_related("village"), pk=pk)
    attendances = session.attendances.select_related("resident", "resident__household").order_by(
        "resident__household__code", "resident__last_name"
    )
    return render(
        request,
        "village/session_register.html",
        {"session": session, "attendances": attendances},
    )


# --- Ikimina -------------------------------------------------------------


def ikimina_list(request):
    groups = IkiminaGroup.objects.select_related("village").annotate(
        member_total=Count("memberships", filter=Q(memberships__is_active=True))
    )
    village_id = request.GET.get("village")
    if village_id:
        groups = groups.filter(village_id=village_id)
    return render(
        request,
        "village/ikimina_list.html",
        {"groups": groups, "selected_village": village_id},
    )


def ikimina_detail(request, pk):
    group = get_object_or_404(IkiminaGroup.objects.select_related("village"), pk=pk)
    memberships = group.memberships.select_related("resident").filter(is_active=True)
    context = {
        "group": group,
        "memberships": memberships,
        "transactions": group.transactions.select_related("member", "member__resident")[:25],
        "balance": group.balance,
    }
    return render(request, "village/ikimina_detail.html", context)


@leader_required
def ikimina_create(request):
    initial = {}
    if request.GET.get("village"):
        initial["village"] = request.GET["village"]
    form = IkiminaGroupForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        group = form.save()
        messages.success(request, f"Ikimina group {group.name} created.")
        return redirect(group)
    return render(request, "village/form.html", {"form": form, "title": "Add ikimina group"})


@leader_required
def membership_create(request, pk):
    group = get_object_or_404(IkiminaGroup, pk=pk)
    form = MembershipForm(request.POST or None, group=group)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Member added to the group.")
        return redirect(group)
    return render(
        request,
        "village/form.html",
        {"form": form, "title": f"Add member to {group.name}"},
    )


@leader_required
def transaction_create(request, pk):
    group = get_object_or_404(IkiminaGroup, pk=pk)
    form = IkiminaTransactionForm(request.POST or None, group=group)
    if request.method == "POST" and form.is_valid():
        transaction = form.save(commit=False)
        transaction.group = group
        transaction.recorded_by = request.user
        transaction.save()
        messages.success(request, "Transaction recorded.")
        return redirect(group)
    return render(
        request,
        "village/form.html",
        {"form": form, "title": f"Record transaction for {group.name}"},
    )


def ikimina_statement(request, pk):
    group = get_object_or_404(IkiminaGroup.objects.select_related("village"), pk=pk)
    return render(
        request,
        "village/ikimina_statement.html",
        {
            "group": group,
            "memberships": group.memberships.select_related("resident").filter(is_active=True),
            "transactions": group.transactions.select_related("member", "member__resident"),
            "balance": group.balance,
        },
    )


# --- Announcements -------------------------------------------------------


def announcement_list(request):
    announcements = Announcement.objects.select_related("village").all()
    village_id = request.GET.get("village")
    if village_id:
        announcements = announcements.filter(village_id=village_id)
    return render(
        request,
        "village/announcement_list.html",
        {"announcements": announcements, "selected_village": village_id},
    )


@leader_required
def announcement_create(request):
    initial = {"published_on": timezone.localdate()}
    if request.GET.get("village"):
        initial["village"] = request.GET["village"]
    form = AnnouncementForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        announcement = form.save(commit=False)
        announcement.created_by = request.user
        announcement.save()
        messages.success(request, "Announcement published.")
        return redirect("announcement_list")
    return render(request, "village/form.html", {"form": form, "title": "New announcement"})


# --- SMS -----------------------------------------------------------------


def sms_outbox(request):
    messages_qs = SMSMessage.objects.select_related("village", "resident")
    status = request.GET.get("status")
    if status in dict(SMSMessage.STATUS_CHOICES):
        messages_qs = messages_qs.filter(status=status)
    return render(
        request,
        "village/sms_outbox.html",
        {"sms_messages": messages_qs[:200], "status": status},
    )


def _sms_recipients(form):
    village = form.cleaned_data["village"]
    audience = form.cleaned_data["audience"]
    session = form.cleaned_data.get("session")
    base = Resident.objects.filter(household__village=village, is_active=True).select_related("household")
    if audience == "household_heads":
        base = base.filter(relationship__iexact="head")
    elif audience == "unpaid_fines":
        base = base.filter(attendances__status=Attendance.ABSENT, attendances__fine_paid=False).distinct()
    elif audience == "session_absentees" and session:
        base = base.filter(attendances__session=session, attendances__status=Attendance.ABSENT)
    seen = set()
    recipients = []
    for resident in base:
        if resident.pk in seen:
            continue
        seen.add(resident.pk)
        phone = sms.normalize_phone(resident.contact_phone)
        if phone:
            recipients.append((resident, phone))
    return recipients


@leader_required
def sms_compose(request):
    form = SMSComposeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        recipients = _sms_recipients(form)
        if not recipients:
            messages.warning(request, "No residents matched that audience or none have a phone number.")
            return redirect("sms_compose")
        sent = failed = 0
        for resident, phone in recipients:
            message = SMSMessage.objects.create(
                village=form.cleaned_data["village"],
                resident=resident,
                phone=phone,
                body=form.cleaned_data["body"],
            )
            if sms.send(message):
                sent += 1
            else:
                failed += 1
        if failed:
            messages.warning(request, f"{sent} message(s) sent, {failed} failed. Check the outbox for details.")
        else:
            messages.success(request, f"{sent} message(s) sent.")
        return redirect("sms_outbox")
    return render(request, "village/sms_compose.html", {"form": form})


# --- Reports -------------------------------------------------------------


def report_overview(request):
    villages = Village.objects.prefetch_related("households__residents", "umuganda_sessions", "ikimina_groups")
    rows = []
    totals = {
        "residents": 0,
        "households": 0,
        "sessions": 0,
        "fines": Decimal("0"),
        "savings": Decimal("0"),
    }
    for village in villages:
        residents = Resident.objects.filter(household__village=village, is_active=True).count()
        unpaid = Attendance.objects.filter(
            session__village=village, status=Attendance.ABSENT, fine_paid=False
        ).aggregate(total=Sum("fine_amount"))["total"]
        savings = sum((group.balance for group in village.ikimina_groups.all()), Decimal("0"))
        rows.append(
            {
                "village": village,
                "residents": residents,
                "households": village.households.count(),
                "sessions": village.umuganda_sessions.count(),
                "fines": _money(unpaid),
                "savings": savings,
            }
        )
        totals["residents"] += residents
        totals["households"] += village.households.count()
        totals["sessions"] += village.umuganda_sessions.count()
        totals["fines"] += _money(unpaid)
        totals["savings"] += savings
    return render(request, "village/report_overview.html", {"rows": rows, "totals": totals})
