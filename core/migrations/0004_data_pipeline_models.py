# Generated for the MediCare analytics ETL module.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0003_doctorattendance'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='DataImportBatch',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('file_name', models.CharField(max_length=255)),
                ('status', models.CharField(choices=[('completed', 'Completed'), ('completed_with_errors', 'Completed with errors'), ('failed', 'Failed')], default='failed', max_length=32)),
                ('total_rows', models.PositiveIntegerField(default=0)),
                ('valid_rows', models.PositiveIntegerField(default=0)),
                ('duplicate_rows', models.PositiveIntegerField(default=0)),
                ('invalid_rows', models.PositiveIntegerField(default=0)),
                ('loaded_rows', models.PositiveIntegerField(default=0)),
                ('error_report', models.JSONField(blank=True, default=list)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('uploaded_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='data_import_batches', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='ImportedAppointment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('patient_name', models.CharField(max_length=150)),
                ('doctor_name', models.CharField(max_length=150)),
                ('appointment_date', models.DateField()),
                ('status', models.CharField(max_length=20)),
                ('fee', models.DecimalField(decimal_places=2, max_digits=10)),
                ('source_row', models.PositiveIntegerField()),
                ('record_hash', models.CharField(max_length=64, unique=True)),
                ('imported_at', models.DateTimeField(auto_now_add=True)),
                ('batch', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='records', to='core.dataimportbatch')),
            ],
            options={'ordering': ['-appointment_date', 'doctor_name']},
        ),
        migrations.AddIndex(
            model_name='importedappointment',
            index=models.Index(fields=['appointment_date'], name='core_import_app_date_2bdbef_idx'),
        ),
        migrations.AddIndex(
            model_name='importedappointment',
            index=models.Index(fields=['doctor_name', 'appointment_date'], name='core_import_doctor_8f1f3a_idx'),
        ),
        migrations.AddIndex(
            model_name='importedappointment',
            index=models.Index(fields=['status'], name='core_import_status_4d3a9c_idx'),
        ),
    ]
