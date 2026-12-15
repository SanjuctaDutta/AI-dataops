-- Optional: invented data, to try the assistant before connecting ADLS.
-- It REPLACES everything in DATAOPS.HR.EMPLOYEES.
--
-- Expected result: 6 rows, 1 duplicate ID row, 1 missing name and
-- 1 missing department.

USE ROLE ACCOUNTADMIN;
USE WAREHOUSE DATAOPS_WH;

INSERT OVERWRITE INTO DATAOPS.HR.EMPLOYEES
    (EMPLOYEE_ID, EMPLOYEE_NAME, DEPARTMENT, LOADED_AT)
SELECT COLUMN1, COLUMN2, COLUMN3, CURRENT_TIMESTAMP()
FROM VALUES
    ('E001', 'Sample One', 'Engineering'),
    ('E002', 'Sample Two', 'Finance'),
    ('E002', 'Sample Two', 'Finance'),
    ('E003', '', 'HR'),
    ('E004', 'Sample Four', NULL),
    ('E005', 'Sample Five', 'Engineering');
