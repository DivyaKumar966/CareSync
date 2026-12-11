from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import PatientProfile, Appointment, Prescription, DoctorProfile, MedicalRecord, DoctorAttendance

User = get_user_model()

class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={'placeholder':'Username','class':'input'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder':'Password','class':'input'}))

class PatientRegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class':'input','placeholder':'Create a password'}), min_length=6)
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'class':'input','placeholder':'Confirm password'}))
    class Meta:
        model = User
        fields = ['first_name','last_name','username','email','phone']
        widgets = {f: forms.TextInput(attrs={'class':'input'}) for f in fields}
    def clean(self):
        data = super().clean()
        if data.get('password') != data.get('confirm_password'):
            raise forms.ValidationError('Passwords do not match.')
        return data
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = 'patient'
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
            PatientProfile.objects.create(user=user)
        return user

class PatientProfileForm(forms.ModelForm):
    class Meta:
        model = PatientProfile
        exclude = ['user','created_at']
        widgets = {'date_of_birth': forms.DateInput(attrs={'type':'date','class':'input'})}

class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['doctor','appointment_date','appointment_time','reason']
        widgets = {
            'appointment_date': forms.DateInput(attrs={'type':'date','class':'input'}),
            'appointment_time': forms.TimeInput(attrs={'type':'time','class':'input'}),
            'reason': forms.Textarea(attrs={'class':'input','rows':4,'placeholder':'Describe your reason for visit'}),
        }
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['doctor'].queryset = DoctorProfile.objects.filter(is_available=True, user__is_active=True).select_related('user')
        self.fields['doctor'].label_from_instance = lambda obj: f"Dr. {obj.user.get_full_name() or obj.user.username} — {obj.specialization}"

    def clean(self):
        data = super().clean()
        doctor = data.get('doctor')
        appointment_date = data.get('appointment_date')
        if not doctor or not appointment_date:
            return data
        if appointment_date < timezone.localdate():
            self.add_error('appointment_date', 'Please choose today or a future date.')
            return data
        if not doctor.user.is_active or not doctor.is_available:
            raise ValidationError('Doctor is unavailable today. Please choose another doctor.')
        attendance = DoctorAttendance.objects.filter(doctor=doctor, date=appointment_date).first()
        if not attendance or attendance.status != DoctorAttendance.Status.PRESENT:
            raise ValidationError('Doctor is unavailable today. Please choose another doctor.')
        return data


class ReassignAppointmentForm(forms.Form):
    doctor = forms.ModelChoiceField(queryset=DoctorProfile.objects.none(), label='Select new doctor')

    def __init__(self, *args, appointment=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.appointment = appointment
        if appointment:
            present_ids = DoctorAttendance.objects.filter(
                date=appointment.appointment_date,
                status=DoctorAttendance.Status.PRESENT,
            ).values_list('doctor_id', flat=True)
            self.fields['doctor'].queryset = DoctorProfile.objects.filter(
                id__in=present_ids, is_available=True, user__is_active=True,
            ).exclude(pk=appointment.doctor_id).select_related('user')
            self.fields['doctor'].label_from_instance = lambda obj: (
                f"Dr. {obj.user.get_full_name() or obj.user.username} — {obj.specialization}"
            )

    def clean_doctor(self):
        doctor = self.cleaned_data['doctor']
        if not self.appointment or not doctor.is_bookable_on(self.appointment.appointment_date):
            raise ValidationError('Selected doctor is unavailable for this appointment date.')
        return doctor

class DoctorDecisionForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['status','fee','doctor_note']
        widgets = {'doctor_note': forms.Textarea(attrs={'class':'input','rows':3})}

class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['diagnosis','medicines','instructions','follow_up_date']
        widgets = {
            'diagnosis': forms.TextInput(attrs={'class':'input'}),
            'medicines': forms.Textarea(attrs={'class':'input','rows':6,'placeholder':'Paracetamol | 500mg | 3 days'}),
            'instructions': forms.Textarea(attrs={'class':'input','rows':4}),
            'follow_up_date': forms.DateInput(attrs={'type':'date','class':'input'}),
        }

class MedicalRecordForm(forms.ModelForm):
    class Meta:
        model = MedicalRecord
        fields = ['title','details','record_date']
        widgets = {'details': forms.Textarea(attrs={'class':'input','rows':5}), 'record_date': forms.DateInput(attrs={'type':'date','class':'input'})}


class AppointmentCSVUploadForm(forms.Form):
    csv_file = forms.FileField(
        label='Appointment CSV file',
        widget=forms.ClearableFileInput(attrs={'class': 'input', 'accept': '.csv,text/csv'}),
        help_text='CSV up to 5 MB. Required columns: patient_name, doctor_name, appointment_date, status, fee.',
    )

    def clean_csv_file(self):
        uploaded = self.cleaned_data['csv_file']
        if not uploaded.name.lower().endswith('.csv'):
            raise ValidationError('Please upload a .csv file.')
        if uploaded.size > 5 * 1024 * 1024:
            raise ValidationError('CSV file must be 5 MB or smaller.')
        return uploaded
