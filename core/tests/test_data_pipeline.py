from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from core.models import DataImportBatch, ImportedAppointment
from core.services.data_pipeline import PipelineInputError, run_appointment_pipeline


class AppointmentPipelineTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='pipeline-admin', password='safe-test-password', role='admin'
        )

    def test_pipeline_loads_valid_rows_and_skips_duplicates_and_invalid_rows(self):
        content = (
            'patient_name,doctor_name,appointment_date,status,fee\n'
            'Sample One,Dr A,2026-12-10,completed,500.00\n'
            'Sample One,Dr A,2026-12-10,completed,500.00\n'
            ',Dr B,2026-12-11,accepted,300.00\n'
        )
        upload = SimpleUploadedFile('appointments.csv', content.encode(), content_type='text/csv')

        batch = run_appointment_pipeline(upload, self.user)

        self.assertEqual(batch.total_rows, 3)
        self.assertEqual(batch.loaded_rows, 1)
        self.assertEqual(batch.duplicate_rows, 1)
        self.assertEqual(batch.invalid_rows, 1)
        self.assertEqual(batch.status, DataImportBatch.Status.COMPLETED_WITH_ERRORS)
        self.assertEqual(ImportedAppointment.objects.count(), 1)

    def test_pipeline_rejects_csv_with_missing_headers(self):
        upload = SimpleUploadedFile(
            'bad.csv', b'patient_name,doctor_name\nSample,Doctor\n', content_type='text/csv'
        )
        with self.assertRaises(PipelineInputError):
            run_appointment_pipeline(upload, self.user)
        self.assertEqual(DataImportBatch.objects.count(), 1)
        self.assertEqual(DataImportBatch.objects.first().status, DataImportBatch.Status.FAILED)
