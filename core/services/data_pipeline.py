"""CSV ETL service for anonymized hospital appointment analytics data."""
from __future__ import annotations

import hashlib
import math
from decimal import Decimal

import pandas as pd
from django.db import transaction
from django.utils import timezone

from core.models import DataImportBatch, ImportedAppointment

REQUIRED_COLUMNS = {
    'patient_name', 'doctor_name', 'appointment_date', 'status', 'fee'
}
VALID_STATUSES = {'requested', 'accepted', 'rejected', 'completed', 'cancelled'}
MAX_ROWS = 20000
ERROR_SAMPLE_LIMIT = 100


class PipelineInputError(ValueError):
    """Raised when an uploaded CSV cannot be processed safely."""


def _record_hash(patient_name, doctor_name, appointment_date, status, fee):
    canonical = '|'.join([
        patient_name.casefold(), doctor_name.casefold(),
        appointment_date.isoformat(), status, format(fee, '.2f'),
    ])
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def run_appointment_pipeline(uploaded_file, user):
    """Extract, validate/clean, transform and load appointment rows.

    The pipeline writes to ImportedAppointment, a separate analytics table. It
    never changes operational patient or appointment records.
    """
    batch = DataImportBatch.objects.create(
        uploaded_by=user,
        file_name=uploaded_file.name[:255],
        status=DataImportBatch.Status.FAILED,
    )

    try:
        # EXTRACT: read the uploaded CSV into a Pandas DataFrame.
        uploaded_file.seek(0)
        frame = pd.read_csv(uploaded_file, dtype=str, keep_default_na=False)
        frame.columns = [str(column).strip().lower() for column in frame.columns]
        missing_columns = sorted(REQUIRED_COLUMNS - set(frame.columns))
        if missing_columns:
            raise PipelineInputError(
                'Missing required column(s): ' + ', '.join(missing_columns)
            )
        if len(frame.index) > MAX_ROWS:
            raise PipelineInputError(f'CSV cannot contain more than {MAX_ROWS:,} rows.')

        batch.total_rows = int(len(frame.index))
        if frame.empty:
            raise PipelineInputError('The CSV contains a header but no data rows.')

        # TRANSFORM: normalize strings, dates and numeric values, then validate.
        cleaned = frame[list(REQUIRED_COLUMNS)].copy()
        for column in ('patient_name', 'doctor_name', 'status', 'appointment_date', 'fee'):
            cleaned[column] = cleaned[column].astype(str).str.strip()
        cleaned['status'] = cleaned['status'].str.lower()
        cleaned['appointment_date_parsed'] = pd.to_datetime(
            cleaned['appointment_date'], format='%Y-%m-%d', errors='coerce'
        )
        cleaned['fee_parsed'] = pd.to_numeric(cleaned['fee'], errors='coerce')

        valid_rows = []
        errors = []
        duplicate_count = 0
        invalid_count = 0
        seen_hashes = set()

        # Check hashes already loaded in earlier pipeline runs to make imports idempotent.
        candidate_hashes = []
        for row in cleaned.itertuples(index=True):
            patient = row.patient_name
            doctor = row.doctor_name
            date_value = row.appointment_date_parsed
            fee_value = row.fee_parsed
            status = row.status
            if patient and doctor and not pd.isna(date_value) and not pd.isna(fee_value) and math.isfinite(float(fee_value)) and float(fee_value) >= 0 and status in VALID_STATUSES:
                date_obj = date_value.date()
                fee_obj = Decimal(str(round(float(fee_value), 2)))
                candidate_hashes.append(_record_hash(patient, doctor, date_obj, status, fee_obj))

        existing_hashes = set(
            ImportedAppointment.objects.filter(record_hash__in=candidate_hashes)
            .values_list('record_hash', flat=True)
        ) if candidate_hashes else set()

        for position, row in enumerate(cleaned.itertuples(index=True), start=2):
            row_errors = []
            patient = row.patient_name
            doctor = row.doctor_name
            status = row.status
            date_value = row.appointment_date_parsed
            fee_value = row.fee_parsed

            if not patient:
                row_errors.append('patient_name is required')
            if not doctor:
                row_errors.append('doctor_name is required')
            if len(patient) > 150:
                row_errors.append('patient_name must be 150 characters or fewer')
            if len(doctor) > 150:
                row_errors.append('doctor_name must be 150 characters or fewer')
            if pd.isna(date_value):
                row_errors.append('appointment_date must use YYYY-MM-DD')
            if status not in VALID_STATUSES:
                row_errors.append('status must be requested, accepted, rejected, completed or cancelled')
            if pd.isna(fee_value) or not math.isfinite(float(fee_value)) or float(fee_value) < 0 or float(fee_value) > 99999999.99:
                row_errors.append('fee must be between 0 and 99,999,999.99')

            if row_errors:
                invalid_count += 1
                if len(errors) < ERROR_SAMPLE_LIMIT:
                    errors.append({'row': position, 'reason': '; '.join(row_errors)})
                continue

            appointment_date = date_value.date()
            fee = Decimal(str(round(float(fee_value), 2)))
            fingerprint = _record_hash(patient, doctor, appointment_date, status, fee)
            if fingerprint in seen_hashes or fingerprint in existing_hashes:
                duplicate_count += 1
                continue
            seen_hashes.add(fingerprint)
            valid_rows.append(ImportedAppointment(
                batch=batch,
                patient_name=patient[:150],
                doctor_name=doctor[:150],
                appointment_date=appointment_date,
                status=status,
                fee=fee,
                source_row=position,
                record_hash=fingerprint,
            ))

        # LOAD: persist validated analytics rows in a single database transaction.
        with transaction.atomic():
            ImportedAppointment.objects.bulk_create(valid_rows, batch_size=500)
            batch.valid_rows = len(valid_rows)
            batch.duplicate_rows = duplicate_count
            batch.invalid_rows = invalid_count
            batch.loaded_rows = len(valid_rows)
            batch.error_report = errors
            batch.status = (
                DataImportBatch.Status.COMPLETED_WITH_ERRORS
                if invalid_count or duplicate_count
                else DataImportBatch.Status.COMPLETED
            )
            batch.completed_at = timezone.now()
            batch.save(update_fields=[
                'valid_rows', 'duplicate_rows', 'invalid_rows', 'loaded_rows',
                'error_report', 'status', 'completed_at',
            ])
        return batch

    except Exception as exc:
        batch.status = DataImportBatch.Status.FAILED
        batch.error_report = [{'row': 0, 'reason': str(exc)[:500]}]
        batch.completed_at = timezone.now()
        batch.save(update_fields=['status', 'error_report', 'completed_at'])
        raise
