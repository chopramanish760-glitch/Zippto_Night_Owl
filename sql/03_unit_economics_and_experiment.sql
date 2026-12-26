-- Zippto Night Owl: Unit Economics & Experiment Readout SQL Queries

-- 1. Post-launch unit economics by hour band
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin
FROM delivered_orders
WHERE is_since_launch = 1
GROUP BY hour_band
ORDER BY MIN(hour_ist);

-- 2. Night unit economics by city and experiment group
SELECT
    city_clean AS city,
    experiment_group,
    COUNT(*) AS night_orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm
FROM delivered_orders
WHERE is_since_launch = 1
  AND is_night = 1
GROUP BY city_clean, experiment_group
ORDER BY city_clean, experiment_group;

-- 3. Weekly experiment readout (Weeks 9 to 16)
WITH group_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
)
SELECT
    d.week_num,
    d.experiment_group,
    COUNT(*) AS night_orders,
    COUNT(DISTINCT d.customer_id) AS ordering_users,
    ROUND(1.0 * COUNT(*) / g.assigned_users, 4) AS orders_per_assigned_user,
    ROUND(AVG(d.gmv), 2) AS aov,
    ROUND(AVG(d.contribution_margin), 2) AS cm_per_order
FROM delivered_orders d
JOIN group_sizes g
    ON d.experiment_group = g.experiment_group
WHERE d.is_since_launch = 1
  AND d.is_night = 1
GROUP BY d.week_num, d.experiment_group, g.assigned_users
ORDER BY d.week_num, d.experiment_group;
