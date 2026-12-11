from django.http import HttpResponse
from functools import wraps
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .forms import LoginForm, PatientRegistrationForm, PatientProfileForm, AppointmentForm, DoctorDecisionForm, PrescriptionForm, MedicalRecordForm, ReassignAppointmentForm, AppointmentCSVUploadForm
from .models import User, PatientProfile, DoctorProfile, Appointment, Prescription, MedicalRecord, Notification, DoctorAttendance, DataImportBatch, ImportedAppointment
from .services.data_pipeline import run_appointment_pipeline

def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request,*args,**kwargs):
            if request.user.role not in roles and not request.user.is_superuser:
                return render(request,'core/denied.html',status=403)
            return view_func(request,*args,**kwargs)
        return wrapper
    return decorator

def notify(user,title,message):
    Notification.objects.create(user=user,title=title,message=message)


def attendance_state(doctor, date=None):
    """Template-friendly attendance state used consistently across dashboards."""
    record = doctor.attendance_for(date or timezone.localdate())
    if not record:
        return 'not_marked'
    return record.status


def doctor_rows(date=None):
    date = date or timezone.localdate()
    doctors = DoctorProfile.objects.select_related('user').all()
    rows = []
    for doctor in doctors:
        state = attendance_state(doctor, date)
        rows.append({
            'doctor': doctor,
            'attendance': state,
            'available': doctor.is_bookable_on(date),
            'appointment_count': doctor.appointments.filter(appointment_date=date).count(),
        })
    return rows


def home(request):
    return render(request, 'core/home.html')


def about(request):
    return render(request, 'core/about.html')


def contact(request):
    return render(request, 'core/contact.html')

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        return redirect('dashboard')
    return render(request,'registration/login.html',{'form':form})

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = PatientRegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request,user)
        messages.success(request,'Patient account created successfully.')
        return redirect('patient_dashboard')
    return render(request,'registration/register.html',{'form':form})

def logout_view(request):
    logout(request)
    return redirect('home')

@login_required
def dashboard(request):
    if request.user.is_superuser or request.user.role == 'admin': return redirect('admin_dashboard')
    if request.user.role == 'doctor': return redirect('doctor_dashboard')
    return redirect('patient_dashboard')

@role_required('patient')
def patient_dashboard(request):
    patient = get_object_or_404(PatientProfile,user=request.user)
    appointments = patient.appointments.select_related('doctor__user')[:5]
    prescriptions = patient.prescriptions.select_related('doctor__user').order_by('-created_at')[:5]
    return render(request,'core/patient_dashboard.html',{'patient':patient,'appointments':appointments,'prescriptions':prescriptions,'unread':request.user.notifications.filter(is_read=False).count()})

@role_required('patient')
def patient_profile(request):
    patient = get_object_or_404(PatientProfile,user=request.user)
    form = PatientProfileForm(request.POST or None, instance=patient)
    if request.method == 'POST' and form.is_valid():
        form.save(); messages.success(request,'Profile updated.'); return redirect('patient_profile')
    return render(request,'core/patient_profile.html',{'form':form,'patient':patient})

@role_required('patient')
def appointment_create(request):
    patient = get_object_or_404(PatientProfile,user=request.user)
    form = AppointmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        appt=form.save(commit=False); appt.patient=patient; appt.status='requested'; appt.fee=0; appt.save()
        notify(appt.doctor.user,'New appointment request',f'{patient} requested an appointment on {appt.appointment_date}.')
        messages.success(request,'Appointment request sent to the doctor.'); return redirect('patient_appointments')
    return render(request,'core/appointment_form.html',{
        'form':form, 'title':'Request an appointment', 'doctor_rows':doctor_rows(),
    })

@role_required('patient')
def patient_appointments(request):
    patient=get_object_or_404(PatientProfile,user=request.user)
    return render(request,'core/appointments.html',{'appointments':patient.appointments.select_related('doctor__user'),'title':'My appointments','patient_view':True})

@role_required('patient')
def patient_prescriptions(request):
    patient=get_object_or_404(PatientProfile,user=request.user)
    return render(request,'core/prescriptions.html',{'prescriptions':patient.prescriptions.select_related('doctor__user','appointment'),'title':'My prescriptions'})

@role_required('patient')
def patient_history(request):
    patient=get_object_or_404(PatientProfile,user=request.user)
    records=patient.medical_records.select_related('doctor__user','appointment')
    completed=patient.appointments.filter(status='completed').select_related('doctor__user')
    return render(request,'core/history.html',{'patient':patient,'records':records,'completed':completed})

@role_required('patient')
def patient_notifications(request):
    notes=request.user.notifications.all()
    notes.update(is_read=True)
    return render(request,'core/notifications.html',{'notifications':notes})

@role_required('doctor')
def doctor_dashboard(request):
    doctor=get_object_or_404(DoctorProfile,user=request.user)
    qs=doctor.appointments.select_related('patient__user')
    today = timezone.localdate()
    attendance = doctor.attendance_for(today)
    return render(request,'core/doctor_dashboard.html',{
        'doctor':doctor, 'pending':qs.filter(status='requested').count(),
        'today':qs.filter(status='accepted', appointment_date=today).count(),
        'total':qs.count(), 'appointments':qs[:8], 'attendance':attendance,
        'attendance_state': attendance.status if attendance else 'not_marked',
        'available_today':doctor.is_bookable_on(today),
    })


@role_required('doctor')
def mark_attendance(request):
    if request.method != 'POST':
        return redirect('doctor_dashboard')
    status = request.POST.get('status')
    if status not in DoctorAttendance.Status.values:
        messages.error(request, 'Please choose a valid attendance status.')
        return redirect('doctor_dashboard')
    doctor = get_object_or_404(DoctorProfile, user=request.user)
    attendance, created = DoctorAttendance.objects.update_or_create(
        doctor=doctor, date=timezone.localdate(), defaults={'status':status},
    )
    messages.success(request, f"Today's attendance is marked {attendance.get_status_display()}.")
    return redirect('doctor_dashboard')

@role_required('doctor')
def doctor_appointments(request):
    doctor=get_object_or_404(DoctorProfile,user=request.user)
    return render(request,'core/appointments.html',{'appointments':doctor.appointments.select_related('patient__user'),'title':'Appointment requests','doctor_view':True})

@role_required('doctor')
def appointment_decision(request,pk):
    doctor=get_object_or_404(DoctorProfile,user=request.user)
    appt=get_object_or_404(Appointment,pk=pk,doctor=doctor)
    form=DoctorDecisionForm(request.POST or None,instance=appt)
    if request.method=='POST' and form.is_valid():
        selected_status = form.cleaned_data['status']
        if selected_status == 'accepted' and appt.appointment_date == timezone.localdate() and not doctor.is_bookable_on(appt.appointment_date):
            messages.error(request, "Please mark attendance as present before accepting today's appointments.")
            return redirect('doctor_appointments')
        obj=form.save()
        notify(obj.patient.user,'Appointment updated',f'Your appointment on {obj.appointment_date} is now {obj.get_status_display()}. Fee: ₹{obj.fee}.')
        messages.success(request,'Appointment updated.'); return redirect('doctor_appointments')
    return render(request,'core/appointment_decision.html',{'form':form,'appointment':appt})

@role_required('doctor')
def prescription_create(request,appointment_id):
    doctor=get_object_or_404(DoctorProfile,user=request.user)
    appt=get_object_or_404(Appointment,pk=appointment_id,doctor=doctor)
    if appt.status not in ('accepted','completed'):
        messages.error(request,'Prescription is available after the appointment is accepted.'); return redirect('doctor_appointments')
    form=PrescriptionForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        p=form.save(commit=False); p.appointment=appt; p.patient=appt.patient; p.doctor=doctor; p.save();
        if appt.status=='accepted': appt.status='completed'; appt.save(update_fields=['status','updated_at'])
        notify(appt.patient.user,'New prescription added','Your doctor has added a prescription to your appointment.')
        messages.success(request,'Prescription saved and shared with the patient.'); return redirect('doctor_appointments')
    return render(request,'core/prescription_form.html',{'form':form,'appointment':appt})

@role_required('doctor')
def doctor_profile(request):
    doctor=get_object_or_404(DoctorProfile,user=request.user)
    if request.method=='POST':
        doctor.user.first_name=request.POST.get('first_name','').strip(); doctor.user.last_name=request.POST.get('last_name','').strip(); doctor.user.phone=request.POST.get('phone','').strip(); doctor.user.save()
        for field in ['specialization','qualification','license_number','experience_years','consultation_fee','available_days','available_time','bio']:
            if field in request.POST: setattr(doctor,field,request.POST.get(field))
        doctor.save(); messages.success(request,'Doctor profile updated.'); return redirect('doctor_profile')
    return render(request,'core/doctor_profile.html',{'doctor':doctor})

@role_required('admin')
def admin_dashboard(request):
    patients=PatientProfile.objects.select_related('user')
    doctors=DoctorProfile.objects.select_related('user')
    appointments=Appointment.objects.select_related('patient__user','doctor__user')
    today = timezone.localdate()
    rows = doctor_rows(today)
    absent_ids = [row['doctor'].id for row in rows if row['attendance'] == DoctorAttendance.Status.ABSENT]
    reassignment_required = appointments.filter(doctor_id__in=absent_ids, appointment_date=today).exclude(status__in=['rejected','cancelled','completed'])
    stats={
        'patients':patients.count(), 'doctors':doctors.count(), 'appointments':appointments.count(),
        'today_appointments':appointments.filter(appointment_date=today).count(),
        'pending':appointments.filter(status='requested').count(),
        'confirmed':appointments.filter(status='accepted').count(),
        'completed':appointments.filter(status='completed').count(),
        'present':sum(row['attendance'] == DoctorAttendance.Status.PRESENT for row in rows),
        'absent':sum(row['attendance'] == DoctorAttendance.Status.ABSENT for row in rows),
        'not_marked':sum(row['attendance'] == 'not_marked' for row in rows),
        'reassignment_required':reassignment_required.count(),
        'revenue':appointments.filter(status__in=['accepted','completed']).aggregate(v=Sum('fee'))['v'] or 0,
    }
    return render(request,'core/admin_dashboard.html',{
        'stats':stats,'patients':patients[:8],'doctors':doctors[:8], 'appointments':appointments[:10],
        'doctor_rows':rows, 'reassignment_required':reassignment_required,
    })

@role_required('admin')
def admin_patients(request):
    return render(request,'core/admin_patients.html',{'patients':PatientProfile.objects.select_related('user')})

@role_required('admin')
def admin_doctors(request):
    return render(request,'core/admin_doctors.html',{'doctors':DoctorProfile.objects.select_related('user')})

@role_required('admin')
def admin_appointments(request):
    return render(request,'core/admin_appointments.html',{'appointments':Appointment.objects.select_related('patient__user','doctor__user')})


@role_required('admin')
def reassign_appointment(request, pk):
    appointment = get_object_or_404(
        Appointment.objects.select_related('patient__user', 'doctor__user'), pk=pk,
    )
    form = ReassignAppointmentForm(request.POST or None, appointment=appointment)
    if request.method == 'POST':
        if not form.fields['doctor'].queryset.exists():
            messages.error(request, 'No available doctor is present today. Please reschedule the appointment.')
            return redirect('admin_dashboard')
        if form.is_valid():
            new_doctor = form.cleaned_data['doctor']
            appointment.doctor = new_doctor
            appointment.save(update_fields=['doctor', 'updated_at'])
            notify(new_doctor.user, 'Appointment reassigned', f'You have a reassigned appointment on {appointment.appointment_date}.')
            notify(appointment.patient.user, 'Appointment reassigned', f'Your appointment has been reassigned to Dr. {new_doctor.user.get_full_name() or new_doctor.user.username}.')
            messages.success(request, f'Appointment successfully reassigned to Dr. {new_doctor.user.get_full_name() or new_doctor.user.username}.')
            return redirect('admin_appointments')
    return render(request, 'core/reassign_appointment.html', {'appointment': appointment, 'form': form})

@role_required('admin')
def admin_prescriptions(request):
    return render(request,'core/admin_prescriptions.html',{'prescriptions':Prescription.objects.select_related('patient__user','doctor__user','appointment')})

@role_required('admin')
def admin_delete_patient(request,pk):
    patient=get_object_or_404(PatientProfile,pk=pk)
    if request.method=='POST': patient.user.delete(); messages.success(request,'Patient removed.'); return redirect('admin_patients')
    return render(request,'core/confirm_delete.html',{'object':patient,'type':'patient'})

@role_required('admin')
def admin_delete_doctor(request,pk):
    doctor=get_object_or_404(DoctorProfile,pk=pk)
    if request.method=='POST': doctor.user.delete(); messages.success(request,'Doctor removed.'); return redirect('admin_doctors')
    return render(request,'core/confirm_delete.html',{'object':doctor,'type':'doctor'})


@role_required('admin')
def admin_data_pipeline(request):
    """Admin-only CSV ETL upload and analytics dashboard."""
    form = AppointmentCSVUploadForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        try:
            batch = run_appointment_pipeline(form.cleaned_data['csv_file'], request.user)
            messages.success(
                request,
                f"Pipeline finished: {batch.loaded_rows} rows loaded, "
                f"{batch.duplicate_rows} duplicates skipped, {batch.invalid_rows} invalid rows."
            )
            return redirect('admin_data_pipeline')
        except Exception as exc:
            messages.error(request, f'Pipeline could not complete: {exc}')

    records = ImportedAppointment.objects.all()
    batch_stats = DataImportBatch.objects.aggregate(
        duplicates=Sum('duplicate_rows'), invalid=Sum('invalid_rows'), loaded=Sum('loaded_rows')
    )
    stats = {
        'records': records.count(),
        'batches': DataImportBatch.objects.count(),
        'duplicates': batch_stats['duplicates'] or 0,
        'invalid': batch_stats['invalid'] or 0,
        'revenue': records.filter(status__in=['accepted', 'completed']).aggregate(total=Sum('fee'))['total'] or 0,
    }
    doctor_stats = records.values('doctor_name').annotate(
        total=Count('id'), revenue=Sum('fee', filter=Q(status__in=['accepted', 'completed']))
    ).order_by('-total', 'doctor_name')[:10]
    monthly_stats = records.annotate(month=TruncMonth('appointment_date')).values('month').annotate(
        total=Count('id'), revenue=Sum('fee', filter=Q(status__in=['accepted', 'completed']))
    ).order_by('month')
    return render(request, 'core/admin_data_pipeline.html', {
        'form': form,
        'stats': stats,
        'doctor_stats': doctor_stats,
        'monthly_stats': monthly_stats,
        'batches': DataImportBatch.objects.select_related('uploaded_by')[:10],
        'recent_records': records[:10],
    })


@role_required('admin')
def admin_data_pipeline_batch(request, pk):
    batch = get_object_or_404(DataImportBatch.objects.select_related('uploaded_by'), pk=pk)
    return render(request, 'core/admin_data_pipeline_batch.html', {
        'batch': batch,
        'records': batch.records.all()[:200],
    })


def appointment_csv_template(request):
    """Download a synthetic-data CSV template; never exports real patient data."""
    content = (
        'patient_name,doctor_name,appointment_date,status,fee\n'
        'Sample Patient One,Dr Sample,2026-12-10,completed,500.00\n'
        'Sample Patient Two,Dr Sample,2026-12-11,accepted,650.00\n'
        'Sample Patient Three,Dr Example,2026-12-12,requested,400.00\n'
    )
    response = HttpResponse(content, content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="medicare_appointment_template.csv"'
    return response


def health_check(request):
    """Lightweight process health endpoint for the hosting platform."""
    return HttpResponse('ok', content_type='text/plain')
