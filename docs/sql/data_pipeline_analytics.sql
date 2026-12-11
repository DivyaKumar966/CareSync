-- Run these examples in PostgreSQL after at least one CSV ETL import.
-- Django's default table name for ImportedAppointment is core_importedappointment.

-- 1. Total imported appointments by doctor
SELECT
    doctor_name,
    COUNT(*) AS total_appointments
FROM core_importedappointment
GROUP BY doctor_name
ORDER BY total_appointments DESC;

-- 2. Monthly appointment volume
SELECT
    DATE_TRUNC('month', appointment_date)::date AS appointment_month,
    COUNT(*) AS total_appointments
FROM core_importedappointment
GROUP BY DATE_TRUNC('month', appointment_date)
ORDER BY appointment_month;

-- 3. Revenue from accepted and completed appointments
SELECT
    SUM(fee) AS recorded_revenue
FROM core_importedappointment
WHERE status IN ('accepted', 'completed');

-- 4. Appointment status distribution
SELECT
    status,
    COUNT(*) AS record_count
FROM core_importedappointment
GROUP BY status
ORDER BY record_count DESC;

-- 5. Doctor-wise recorded revenue
SELECT
    doctor_name,
    COUNT(*) AS appointment_count,
    SUM(CASE WHEN status IN ('accepted', 'completed') THEN fee ELSE 0 END) AS recorded_revenue
FROM core_importedappointment
GROUP BY doctor_name
ORDER BY recorded_revenue DESC;
