-- Run after the Phase 2 migration. Existing balance amounts are preserved.
SET @seed_year = COALESCE(@seed_year, YEAR(CONVERT_TZ(UTC_TIMESTAMP(), '+00:00', '+05:30')));

START TRANSACTION;

INSERT INTO employees (employee_code, name, email, department, role, demo_login_enabled)
VALUES
    ('EMP005', 'Vikram', 'vikram@example.com', 'Management', 'admin', TRUE),
    ('EMP001', 'Aarav', 'aarav@example.com', 'Engineering', 'employee', TRUE),
    ('EMP002', 'Priya', 'priya@example.com', 'HR', 'employee', TRUE),
    ('EMP003', 'Rahul', 'rahul@example.com', 'IT', 'employee', TRUE),
    ('EMP004', 'Sneha', 'sneha@example.com', 'Operations', 'employee', TRUE)
ON DUPLICATE KEY UPDATE id = employees.id;

UPDATE employees AS report
JOIN employees AS manager
    ON manager.employee_code = CASE report.employee_code
        WHEN 'EMP001' THEN 'EMP005'
        WHEN 'EMP002' THEN 'EMP005'
        WHEN 'EMP003' THEN 'EMP004'
        WHEN 'EMP004' THEN 'EMP005'
    END
SET report.manager_id = manager.id
WHERE report.manager_id IS NULL;

INSERT INTO leave_balances (employee_id, leave_type, leave_year, total_days, used_days)
SELECT employees.id, balances.leave_type, @seed_year, balances.total_days,
    balances.total_days - CASE balances.leave_type
        WHEN 'casual' THEN samples.casual_days
        WHEN 'sick' THEN samples.sick_days
        ELSE samples.earned_days
    END
FROM employees
JOIN (
    SELECT 'EMP001' AS code, 8 AS casual_days, 5 AS sick_days, 12 AS earned_days
    UNION ALL SELECT 'EMP002', 4, 7, 10
    UNION ALL SELECT 'EMP003', 2, 3, 8
    UNION ALL SELECT 'EMP004', 10, 6, 15
    UNION ALL SELECT 'EMP005', 6, 4, 9
) AS samples ON samples.code = employees.employee_code
CROSS JOIN (
    SELECT 'casual' AS leave_type, 12 AS total_days
    UNION ALL SELECT 'sick', 8
    UNION ALL SELECT 'earned', 18
) AS balances
WHERE TRUE
ON DUPLICATE KEY UPDATE reserved_days = leave_balances.reserved_days;

COMMIT;
