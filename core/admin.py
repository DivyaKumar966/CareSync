from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth import get_user_model
from django.db import transaction

from .models import (
    User,
    PatientProfile,
    DoctorProfile,
    Appointment,
    Prescription,
    MedicalRecord,
    Notification,
    DoctorAttendance,
    DataImportBatch,
    ImportedAppointment,
)


User = get_user_model()


# ---------------------------------------------------------------------------
# CareSync Django Admin branding
# ---------------------------------------------------------------------------
admin.site.site_header = "CareSync Hospital Administration"
admin.site.site_title = "CareSync Admin"
admin.site.index_title = "Hospital Management Center"


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("CareSync access", {"fields": ("role", "phone")} ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("CareSync access", {"fields": ("role", "phone")} ),
    )
    list_display = (
        "username", "get_full_name", "email", "role", "phone", "is_active", "is_staff"
    )
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "first_name", "last_name", "email", "phone")
    ordering = ("username",)


class DoctorAdminForm(forms.ModelForm):
    """Create/edit the doctor login and DoctorProfile from one admin screen."""

    first_name = forms.CharField(max_length=150, label="First name")
    last_name = forms.CharField(max_length=150, required=False, label="Last name")
    username = forms.CharField(max_length=150, label="Login username")
    email = forms.EmailField(required=False, label="Email address")
    phone = forms.CharField(max_length=20, required=False, label="Phone")
    password = forms.CharField(
        required=False,
        label="Temporary password",
        widget=forms.PasswordInput(render_value=False),
        help_text="Required when creating a new doctor account.",
    )

    class Meta:
        model = DoctorProfile
        exclude = ["user"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user_id:
            user = self.instance.user
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
            self.fields["username"].initial = user.username
            self.fields["email"].initial = user.email
            self.fields["phone"].initial = user.phone

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        qs = User.objects.filter(username=username)
        if self.instance and self.instance.pk and self.instance.user_id:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError("This username is already in use. Choose another username.")
        return username

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if not self.instance.pk and not password:
            raise forms.ValidationError("A temporary password is required for a new doctor.")
        return password

    def save(self, commit=True):
        return super().save(commit=commit)


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    form = DoctorAdminForm
    list_display = (
        "doctor_name", "specialization", "qualification", "experience_years",
        "consultation_fee", "is_available", "doctor_email",
    )
    list_filter = ("specialization", "is_available")
    search_fields = (
        "user__first_name", "user__last_name", "user__username",
        "user__email", "specialization", "license_number",
    )
    ordering = ("user__first_name", "user__last_name")
    list_per_page = 20

    fieldsets = (
        ("Doctor account", {
            "description": "Create the doctor's login and professional profile from one screen.",
            "fields": (
                "first_name", "last_name", "username", "email", "phone", "password",
            ),
        }),
        ("Professional details", {
            "fields": (
                "specialization", "qualification", "license_number",
                "experience_years", "consultation_fee",
            ),
        }),
        ("Availability", {
            "fields": ("is_available", "available_days", "available_time", "bio"),
        }),
    )

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        """Persist the doctor account and profile as one atomic admin action."""
        user = obj.user if change else User()
        user.username = form.cleaned_data["username"]
        user.first_name = form.cleaned_data["first_name"]
        user.last_name = form.cleaned_data["last_name"]
        user.email = form.cleaned_data["email"]
        user.phone = form.cleaned_data["phone"]
        user.role = "doctor"

        if not change:
            user.is_active = True
            user.set_password(form.cleaned_data["password"])
        elif form.cleaned_data.get("password"):
            user.set_password(form.cleaned_data["password"])

        user.save()
        obj.user = user
        super().save_model(request, obj, form, change)

    @admin.display(description="Doctor", ordering="user__first_name")
    def doctor_name(self, obj):
        return f"Dr. {obj.user.get_full_name() or obj.user.username}"

    @admin.display(description="Email")
    def doctor_email(self, obj):
        return obj.user.email or "—"


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ("patient_name", "email", "phone", "blood_group", "gender", "created_at")
    list_filter = ("gender", "blood_group")
    search_fields = (
        "user__first_name", "user__last_name", "user__username", "user__email", "user__phone"
    )
    ordering = ("-created_at",)
    list_per_page = 20

    fieldsets = (
        ("Patient account", {"fields": ("user",)}),
        ("Personal & medical details", {
            "fields": (
                "date_of_birth", "gender", "blood_group", "address",
                "emergency_contact", "emergency_phone", "allergies",
            )
        }),
    )

    @admin.display(description="Patient", ordering="user__first_name")
    def patient_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    @admin.display(description="Email")
    def email(self, obj):
        return obj.user.email or "—"

    @admin.display(description="Phone")
    def phone(self, obj):
        return obj.user.phone or "—"


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = (
        "id", "patient_name", "doctor_name", "appointment_date", "appointment_time",
        "status", "fee", "created_at",
    )
    list_filter = ("status", "appointment_date", "doctor__specialization")
    search_fields = (
        "patient__user__first_name", "patient__user__last_name", "patient__user__username",
        "doctor__user__first_name", "doctor__user__last_name", "reason",
    )
    date_hierarchy = "appointment_date"
    ordering = ("-appointment_date", "-appointment_time")
    list_per_page = 25

    @admin.display(description="Patient")
    def patient_name(self, obj):
        return obj.patient.user.get_full_name() or obj.patient.user.username

    @admin.display(description="Doctor")
    def doctor_name(self, obj):
        return f"Dr. {obj.doctor.user.get_full_name() or obj.doctor.user.username}"


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "patient_name", "doctor_name", "diagnosis", "follow_up_date", "created_at")
    list_filter = ("follow_up_date", "created_at")
    search_fields = (
        "patient__user__first_name", "patient__user__last_name",
        "doctor__user__first_name", "doctor__user__last_name", "diagnosis", "medicines",
    )
    ordering = ("-created_at",)

    @admin.display(description="Patient")
    def patient_name(self, obj):
        return obj.patient.user.get_full_name() or obj.patient.user.username

    @admin.display(description="Doctor")
    def doctor_name(self, obj):
        return f"Dr. {obj.doctor.user.get_full_name() or obj.doctor.user.username}"


@admin.register(MedicalRecord)
class MedicalRecordAdmin(admin.ModelAdmin):
    list_display = ("title", "patient_name", "doctor_name", "record_date", "created_at")
    list_filter = ("record_date",)
    search_fields = (
        "title", "details", "patient__user__first_name", "patient__user__last_name",
        "doctor__user__first_name", "doctor__user__last_name",
    )
    date_hierarchy = "record_date"
    ordering = ("-record_date", "-created_at")

    @admin.display(description="Patient")
    def patient_name(self, obj):
        return obj.patient.user.get_full_name() or obj.patient.user.username

    @admin.display(description="Doctor")
    def doctor_name(self, obj):
        return f"Dr. {obj.doctor.user.get_full_name() or obj.doctor.user.username}"


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("title", "message", "user__username", "user__first_name", "user__last_name")
    ordering = ("-created_at",)


@admin.register(DoctorAttendance)
class DoctorAttendanceAdmin(admin.ModelAdmin):
    list_display = ('doctor', 'date', 'status', 'updated_at')
    list_filter = ('status', 'date', 'doctor__specialization')
    search_fields = ('doctor__user__first_name', 'doctor__user__last_name', 'doctor__user__username')
    ordering = ('-date', 'doctor__user__first_name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(DataImportBatch)
class DataImportBatchAdmin(admin.ModelAdmin):
    list_display = ('file_name', 'status', 'total_rows', 'loaded_rows', 'duplicate_rows', 'invalid_rows', 'uploaded_by', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('file_name', 'uploaded_by__username')
    readonly_fields = ('created_at', 'completed_at', 'error_report')


@admin.register(ImportedAppointment)
class ImportedAppointmentAdmin(admin.ModelAdmin):
    list_display = ('patient_name', 'doctor_name', 'appointment_date', 'status', 'fee', 'batch')
    list_filter = ('status', 'appointment_date')
    search_fields = ('patient_name', 'doctor_name')
    readonly_fields = ('record_hash', 'imported_at')
