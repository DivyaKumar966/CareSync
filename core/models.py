from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

class User(AbstractUser):
    ROLE_CHOICES = [('patient','Patient'), ('doctor','Doctor'), ('admin','Admin')]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='patient')
    phone = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.role})'

class PatientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='patient_profile')
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, blank=True)
    blood_group = models.CharField(max_length=5, blank=True)
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=100, blank=True)
    emergency_phone = models.CharField(max_length=20, blank=True)
    allergies = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username

class DoctorProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='doctor_profile')
    specialization = models.CharField(max_length=120)
    qualification = models.CharField(max_length=200, blank=True)
    license_number = models.CharField(max_length=100, blank=True)
    experience_years = models.PositiveIntegerField(default=0)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    available_days = models.CharField(max_length=200, blank=True)
    available_time = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return f'Dr. {self.user.get_full_name() or self.user.username}'

    def attendance_for(self, date=None):
        """Return this doctor's attendance for a date without creating data."""
        return self.attendance_records.filter(date=date or timezone.localdate()).first()

    def is_bookable_on(self, date):
        attendance = self.attendance_for(date)
        return bool(
            self.user.is_active and self.is_available and attendance
            and attendance.status == DoctorAttendance.Status.PRESENT
        )


class DoctorAttendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = 'present', 'Present'
        ABSENT = 'absent', 'Absent'

    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name='attendance_records')
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=10, choices=Status.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['doctor', 'date'], name='unique_doctor_attendance_per_date')]
        ordering = ['-date', 'doctor__user__first_name']

    def __str__(self):
        return f'{self.doctor} — {self.date}: {self.get_status_display()}'

class Appointment(models.Model):
    STATUS_CHOICES = [
        ('requested','Requested'), ('accepted','Accepted'), ('rejected','Rejected'),
        ('completed','Completed'), ('cancelled','Cancelled'),
    ]
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name='appointments')
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='requested')
    fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    doctor_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-appointment_date', '-appointment_time']

    def __str__(self):
        return f'{self.patient} → {self.doctor} on {self.appointment_date}'

class Prescription(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name='prescription')
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name='prescriptions')
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name='prescriptions')
    diagnosis = models.CharField(max_length=255)
    medicines = models.TextField(help_text='One medicine per line: name | dose | duration')
    instructions = models.TextField(blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Prescription #{self.pk} - {self.patient}'

class MedicalRecord(models.Model):
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name='medical_records')
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name='medical_records')
    appointment = models.ForeignKey(Appointment, on_delete=models.SET_NULL, null=True, blank=True, related_name='medical_records')
    title = models.CharField(max_length=200)
    details = models.TextField()
    record_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-record_date', '-created_at']

class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class DataImportBatch(models.Model):
    """Audit record for a CSV-to-PostgreSQL data pipeline run."""

    class Status(models.TextChoices):
        COMPLETED = 'completed', 'Completed'
        COMPLETED_WITH_ERRORS = 'completed_with_errors', 'Completed with errors'
        FAILED = 'failed', 'Failed'

    uploaded_by = models.ForeignKey(
        User, on_delete=models.PROTECT, related_name='data_import_batches'
    )
    file_name = models.CharField(max_length=255)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.FAILED)
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)
    loaded_rows = models.PositiveIntegerField(default=0)
    error_report = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.file_name} — {self.get_status_display()}'


class ImportedAppointment(models.Model):
    """Cleaned, non-clinical appointment data loaded by the demo ETL pipeline."""

    batch = models.ForeignKey(DataImportBatch, on_delete=models.CASCADE, related_name='records')
    patient_name = models.CharField(max_length=150)
    doctor_name = models.CharField(max_length=150)
    appointment_date = models.DateField()
    status = models.CharField(max_length=20)
    fee = models.DecimalField(max_digits=10, decimal_places=2)
    source_row = models.PositiveIntegerField()
    record_hash = models.CharField(max_length=64, unique=True)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-appointment_date', 'doctor_name']
        indexes = [
            models.Index(fields=['appointment_date']),
            models.Index(fields=['doctor_name', 'appointment_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.patient_name} — {self.appointment_date}'
