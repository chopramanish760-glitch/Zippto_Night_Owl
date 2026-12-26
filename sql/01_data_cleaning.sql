-- Zippto Night Owl: Data Cleaning & Standardization Reference SQL
-- Source table: raw_orders (340,249 rows)

-- 1. Audit raw city spelling variants
SELECT
    city AS raw_city,
    TRIM(city) AS trimmed_city,
    CASE TRIM(city)
        WHEN 'Bengaluru' THEN 'Bengaluru'
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'Bangalore' THEN 'Bengaluru'
        WHEN 'BLR' THEN 'Bengaluru'
        WHEN 'Mumbai' THEN 'Mumbai'
        WHEN 'Bombay' THEN 'Mumbai'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'Gurugram' THEN 'Gurugram'
        WHEN 'Gurgaon' THEN 'Gurugram'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'Hyderabad' THEN 'Hyderabad'
        WHEN 'Hyd' THEN 'Hyderabad'
        WHEN 'hyderabad' THEN 'Hyderabad'
    END AS city_clean,
    COUNT(*) AS row_count
FROM raw_orders
GROUP BY raw_city
ORDER BY row_count DESC;

-- 2. Audit UTC vs IST source systems
SELECT
    source_system,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS ends_with_z
FROM raw_orders
GROUP BY source_system;

-- 3. Build standardized, deduplicated, non-test orders view
-- Note: SQLite datetime(..., '+5 hours', '+30 minutes') converts legacy_pos UTC timestamps to IST
WITH standardized AS (
    SELECT
        order_id,
        customer_id,
        store_id,
        rider_id,
        CASE TRIM(city)
            WHEN 'Bengaluru' THEN 'Bengaluru'
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'Bangalore' THEN 'Bengaluru'
            WHEN 'BLR' THEN 'Bengaluru'
            WHEN 'Mumbai' THEN 'Mumbai'
            WHEN 'Bombay' THEN 'Mumbai'
            WHEN 'mumbai' THEN 'Mumbai'
            WHEN 'Gurugram' THEN 'Gurugram'
            WHEN 'Gurgaon' THEN 'Gurugram'
            WHEN 'gurugram' THEN 'Gurugram'
            WHEN 'Hyderabad' THEN 'Hyderabad'
            WHEN 'Hyd' THEN 'Hyderabad'
            WHEN 'hyderabad' THEN 'Hyderabad'
        END AS city_clean,
        CASE
            WHEN source_system = 'legacy_pos' THEN datetime(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', ''), '+5 hours', '+30 minutes')
            ELSE datetime(created_at)
        END AS created_at_ist,
        source_system,
        status,
        gmv,
        discount,
        delivery_fee,
        promo_code,
        promised_minutes,
        delivered_minutes,
        is_test,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system, created_at) AS rn
    FROM raw_orders
)
SELECT
    COUNT(*) AS unique_non_test_rows,
    SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered_rows,
    SUM(CASE WHEN status = 'REFUNDED' THEN 1 ELSE 0 END) AS refund_rows,
    SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_rows
FROM standardized
WHERE rn = 1
  AND is_test = 0;
