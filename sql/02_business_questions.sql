-- Zippto Night Owl: The 12 Business Questions
-- Executed against cleaned tables in data/processed/zippto.db
-- Definitions:
--   Night        = orders placed 00:00 to 03:59:59 IST (hour_ist BETWEEN 0 AND 3)
--   Day          = all other hours (04:00 to 23:59:59 IST)
--   Since launch = created_at_ist >= '2026-09-28 00:00:00'
--   Cleaned data = deduplicated by order_id, non-test, DELIVERED orders, refunds linked via base_order_id

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_16_weeks
FROM delivered_orders;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
WITH city_gmv AS (
    SELECT
        d.city_clean AS city,
        COUNT(*) AS delivered_orders,
        ROUND(SUM(d.gmv), 2) AS gross_gmv,
        ROUND(SUM(COALESCE(-r.gmv, 0.0)), 2) AS refunded_gmv,
        ROUND(SUM(d.gmv) - SUM(COALESCE(-r.gmv, 0.0)), 2) AS net_gmv
    FROM delivered_orders d
    LEFT JOIN refunds r
        ON d.order_id = r.base_order_id
    WHERE d.created_at_ist >= '2026-09-28 00:00:00'
    GROUP BY d.city_clean
)
SELECT
    RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    delivered_orders,
    gross_gmv,
    refunded_gmv,
    net_gmv
FROM city_gmv
ORDER BY city_rank;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 1 ELSE 0 END) AS night_orders,
    ROUND(
        100.0 * SUM(CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 1 ELSE 0 END) / COUNT(*),
        4
    ) AS night_order_share_pct
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28 00:00:00';

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28 00:00:00'
GROUP BY period
ORDER BY period DESC;

-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
SELECT
    CASE WHEN CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM delivered_orders
WHERE created_at_ist >= '2026-09-28 00:00:00'
GROUP BY period
ORDER BY period DESC;

-- Q6: What is the contribution margin per order for night and for day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
WITH post_orders AS (
    SELECT
        d.order_id,
        d.store_id,
        DATE(d.created_at_ist) AS order_date,
        CASE WHEN CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
        0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
        cr.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost
    FROM delivered_orders d
    JOIN cost_rider_by_hour cr
        ON CAST(strftime('%H', d.created_at_ist) AS INTEGER) = cr.hour
    WHERE d.created_at_ist >= '2026-09-28 00:00:00'
),
store_night_fixed AS (
    -- Include all night-enabled stores x all 56 nights since launch (even 0-order nights)
    SELECT
        SUM(fixed_store_cost) AS total_night_store_cost
    FROM store_nights
)
SELECT
    p.period,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(p.net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(p.rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(p.packaging_cost), 2) AS avg_packaging_cost,
    ROUND(
        CASE
            WHEN p.period = 'Night' THEN (SELECT total_night_store_cost FROM store_night_fixed) / COUNT(*)
            ELSE 0.0
        END,
        2
    ) AS avg_night_store_cost,
    ROUND(
        (
            SUM(p.net_revenue - p.rider_cost - p.packaging_cost)
            - CASE WHEN p.period = 'Night' THEN (SELECT total_night_store_cost FROM store_night_fixed) ELSE 0.0 END
        ) / COUNT(*),
        2
    ) AS contribution_margin_per_order
FROM post_orders p
GROUP BY p.period
ORDER BY p.period DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH night_orders AS (
    SELECT
        d.city_clean AS city,
        d.order_id,
        0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
        cr.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost
    FROM delivered_orders d
    JOIN cost_rider_by_hour cr
        ON CAST(strftime('%H', d.created_at_ist) AS INTEGER) = cr.hour
    WHERE d.created_at_ist >= '2026-09-28 00:00:00'
      AND CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3
),
city_store_costs AS (
    SELECT
        city,
        SUM(fixed_store_cost) AS total_night_store_cost
    FROM store_nights
    GROUP BY city
)
SELECT
    n.city,
    COUNT(*) AS night_orders,
    ROUND(AVG(n.net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(n.rider_cost + n.packaging_cost), 2) AS avg_var_cost,
    ROUND(c.total_night_store_cost / COUNT(*), 2) AS avg_store_cost,
    ROUND(
        (SUM(n.net_revenue - n.rider_cost - n.packaging_cost) - c.total_night_store_cost) / COUNT(*),
        2
    ) AS cm_per_night_order
FROM night_orders n
JOIN city_store_costs c
    ON n.city = c.city
GROUP BY n.city
ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM delivered_orders
    WHERE created_at_ist >= '2026-09-28 00:00:00'
      AND CAST(strftime('%H', created_at_ist) AS INTEGER) BETWEEN 0 AND 3
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
SELECT
    CASE WHEN CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS period,
    ROUND(SUM(d.gmv), 2) AS gross_gmv,
    ROUND(SUM(COALESCE(-r.gmv, 0.0)), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(COALESCE(-r.gmv, 0.0)) / SUM(d.gmv), 2) AS refund_rate_pct
FROM delivered_orders d
LEFT JOIN refunds r
    ON d.order_id = r.base_order_id
WHERE d.created_at_ist >= '2026-09-28 00:00:00'
GROUP BY period
ORDER BY period DESC;

-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed,
    SUM(CASE WHEN is_test = 0 THEN 1 ELSE 0 END) - COUNT(DISTINCT CASE WHEN is_test = 0 THEN order_id END) AS non_test_duplicate_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_utc_rows_by_source,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS raw_utc_rows_by_z_suffix
FROM raw_orders;

-- Q12: Experiment: night orders per assigned user in free_delivery and control since launch, and % lift?
WITH group_users AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
group_night_orders AS (
    SELECT
        e.experiment_group,
        COUNT(d.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN delivered_orders d
        ON e.customer_id = d.customer_id
       AND d.created_at_ist >= '2026-09-28 00:00:00'
       AND CAST(strftime('%H', d.created_at_ist) AS INTEGER) BETWEEN 0 AND 3
    GROUP BY e.experiment_group
),
summary AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        1.0 * o.night_orders / u.assigned_users AS night_orders_per_user
    FROM group_users u
    JOIN group_night_orders o
        ON u.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(
        100.0 * (
            (SELECT night_orders_per_user FROM summary WHERE experiment_group = 'free_delivery')
            / (SELECT night_orders_per_user FROM summary WHERE experiment_group = 'control')
            - 1.0
        ),
        2
    ) AS lift_pct
FROM summary
ORDER BY experiment_group;
