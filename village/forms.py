from django import forms

from .models import (
    Announcement,
    Household,
    IkiminaGroup,
    IkiminaTransaction,
    Membership,
    Resident,
    SMSMessage,
    UmugandaSession,
    Village,
)


class StyledModelForm(forms.ModelForm):
    """Apply consistent CSS classes without repeating widget config."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "checkbox")
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class VillageForm(StyledModelForm):
    class Meta:
        model = Village
        fields = ["name", "code", "sector", "district", "leader_name", "phone"]


class HouseholdForm(StyledModelForm):
    class Meta:
        model = Household
        fields = ["village", "code", "head_name", "phone", "address", "notes"]


class ResidentForm(StyledModelForm):
    class Meta:
        model = Resident
        fields = [
            "household",
            "first_name",
            "last_name",
            "sex",
            "date_of_birth",
            "relationship",
            "national_id",
            "phone",
            "is_active",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
        }


class UmugandaSessionForm(StyledModelForm):
    class Meta:
        model = UmugandaSession
        fields = ["village", "date", "activity", "fine_amount", "notes"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
        }


class IkiminaGroupForm(StyledModelForm):
    class Meta:
        model = IkiminaGroup
        fields = ["village", "name", "meeting_day", "share_value", "cycle_start", "is_active"]
        widgets = {
            "cycle_start": forms.DateInput(attrs={"type": "date"}),
        }


class MembershipForm(StyledModelForm):
    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.group = group
        if group is not None:
            self.fields["resident"].queryset = Resident.objects.filter(
                household__village=group.village, is_active=True
            ).select_related("household")
        self.fields["joined_at"].widget = forms.DateInput(attrs={"type": "date", "class": "form-control"})

    class Meta:
        model = Membership
        fields = ["resident", "shares", "joined_at", "is_active"]


class IkiminaTransactionForm(StyledModelForm):
    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.group = group
        if group is not None:
            self.fields["member"].queryset = Membership.objects.filter(
                group=group, is_active=True
            ).select_related("resident")
        self.fields["date"].widget = forms.DateInput(attrs={"type": "date", "class": "form-control"})

    class Meta:
        model = IkiminaTransaction
        fields = ["kind", "member", "amount", "date", "note"]

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        member = cleaned.get("member")
        if kind in {
            IkiminaTransaction.CONTRIBUTION,
            IkiminaTransaction.LOAN_OUT,
            IkiminaTransaction.LOAN_REPAYMENT,
        } and not member:
            self.add_error("member", "Choose the member this transaction belongs to.")
        return cleaned


class AnnouncementForm(StyledModelForm):
    class Meta:
        model = Announcement
        fields = ["village", "title", "body", "published_on", "is_published"]
        widgets = {
            "published_on": forms.DateInput(attrs={"type": "date"}),
            "body": forms.Textarea(attrs={"rows": 5}),
        }


class SMSComposeForm(forms.Form):
    AUDIENCE_CHOICES = [
        ("all", "All residents with a phone number"),
        ("household_heads", "Household heads"),
        ("unpaid_fines", "Residents with unpaid umuganda fines"),
        ("session_absentees", "Absentees of one umuganda session"),
    ]

    village = forms.ModelChoiceField(queryset=Village.objects.all(), widget=forms.Select(attrs={"class": "form-select"}))
    audience = forms.ChoiceField(choices=AUDIENCE_CHOICES, widget=forms.Select(attrs={"class": "form-select"}))
    session = forms.ModelChoiceField(
        queryset=UmugandaSession.objects.select_related("village").all(),
        required=False,
        help_text="Only needed for the absentees audience.",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    body = forms.CharField(
        max_length=480,
        widget=forms.Textarea(attrs={"rows": 4, "class": "form-control", "placeholder": "Umuganda is this Saturday at 8:00..."}),
    )

    def clean(self):
        cleaned = super().clean()
        audience = cleaned.get("audience")
        session = cleaned.get("session")
        if audience == "session_absentees":
            if not session:
                self.add_error("session", "Choose the umuganda session.")
            elif cleaned.get("village") and session.village_id != cleaned["village"].pk:
                self.add_error("session", "That session belongs to a different village.")
        return cleaned


class SMSMessageForm(StyledModelForm):
    class Meta:
        model = SMSMessage
        fields = ["village", "resident", "phone", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}
