from django.contrib import admin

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


class HouseholdInline(admin.TabularInline):
    model = Household
    extra = 0


class ResidentInline(admin.TabularInline):
    model = Resident
    extra = 0
    fields = ("first_name", "last_name", "sex", "relationship", "phone", "is_active")


class AttendanceInline(admin.TabularInline):
    model = Attendance
    extra = 0
    autocomplete_fields = ("resident",)


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ("resident",)


@admin.register(Village)
class VillageAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "sector", "district", "leader_name", "household_count", "resident_count")
    search_fields = ("name", "code", "sector", "district")
    inlines = [HouseholdInline]


@admin.register(Household)
class HouseholdAdmin(admin.ModelAdmin):
    list_display = ("code", "head_name", "village", "phone", "resident_count")
    list_filter = ("village",)
    search_fields = ("code", "head_name", "phone")
    inlines = [ResidentInline]


@admin.register(Resident)
class ResidentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "household", "sex", "relationship", "phone", "is_active")
    list_filter = ("sex", "is_active", "household__village")
    search_fields = ("first_name", "last_name", "phone", "national_id", "household__code")
    autocomplete_fields = ("household",)


@admin.register(UmugandaSession)
class UmugandaSessionAdmin(admin.ModelAdmin):
    list_display = ("date", "village", "activity", "fine_amount", "present_count", "absent_count")
    list_filter = ("village",)
    search_fields = ("activity", "village__name")
    date_hierarchy = "date"
    inlines = [AttendanceInline]


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("resident", "session", "status", "fine_amount", "fine_paid")
    list_filter = ("status", "fine_paid", "session__village")
    search_fields = ("resident__first_name", "resident__last_name")
    autocomplete_fields = ("resident", "session")


@admin.register(IkiminaGroup)
class IkiminaGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "village", "share_value", "meeting_day", "member_count", "is_active")
    list_filter = ("village", "is_active")
    search_fields = ("name", "village__name")
    inlines = [MembershipInline]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("resident", "group", "shares", "joined_at", "is_active")
    list_filter = ("group", "is_active")
    search_fields = ("resident__first_name", "resident__last_name", "group__name")
    autocomplete_fields = ("resident", "group")


@admin.register(IkiminaTransaction)
class IkiminaTransactionAdmin(admin.ModelAdmin):
    list_display = ("group", "kind", "member", "amount", "date")
    list_filter = ("kind", "group", "date")
    search_fields = ("note", "group__name")
    date_hierarchy = "date"
    autocomplete_fields = ("group", "member")


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "village", "published_on", "is_published")
    list_filter = ("is_published", "village")
    search_fields = ("title", "body")


@admin.register(SMSMessage)
class SMSMessageAdmin(admin.ModelAdmin):
    list_display = ("phone", "resident", "village", "status", "provider", "created_at")
    list_filter = ("status", "provider", "village")
    search_fields = ("phone", "body", "resident__first_name", "resident__last_name")
    readonly_fields = ("created_at", "sent_at", "error", "provider")
