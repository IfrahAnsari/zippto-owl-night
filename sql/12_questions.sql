-- Zippto Night Owl: 12 Business Questions (SQLite SQL)
-- Definitions:
--   Night = 00:00 to 04:00 IST (is_night = 1)
--   Since launch = created_at_ist >= '2026-09-28 00:00:00' (since_launch = 1)
--   Cleaned delivered orders = non-test, deduplicated by order_id, status = 'DELIVERED'

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    city_clean AS city,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunds,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM delivered_orders
WHERE since_launch = 1
GROUP BY city_clean
ORDER BY net_gmv DESC;

-- Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM delivered_orders
WHERE since_launch = 1;

-- Q4: Average order value (GMV) of night orders and of day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM delivered_orders
WHERE since_launch = 1
GROUP BY is_night;

-- Q5: On-time % (delivered within the promised minutes) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    ROUND(100.0 * AVG(on_time), 2) AS on_time_pct
FROM delivered_orders
WHERE since_launch = 1
GROUP BY is_night;

-- Q6: Contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders).
WITH night_store_cost AS (
    SELECT
        (SELECT COUNT(*) FROM stores WHERE night_enabled = 1)
        * (SELECT COUNT(DISTINCT date_ist) FROM delivered_orders WHERE since_launch = 1 AND is_night = 1)
        * 2300.0 AS total_night_store_cost
)
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    COUNT(*) AS orders,
    ROUND(
        (SUM(cm_pre_store) - CASE WHEN is_night = 1 THEN (SELECT total_night_store_cost FROM night_store_cost) ELSE 0.0 END)
        / COUNT(*),
        2
    ) AS contribution_margin_per_order
FROM delivered_orders
WHERE since_launch = 1
GROUP BY is_night;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_night_stores AS (
    SELECT city, COUNT(*) AS night_stores
    FROM stores
    WHERE night_enabled = 1
    GROUP BY city
),
night_days AS (
    SELECT COUNT(DISTINCT date_ist) AS n_nights
    FROM delivered_orders
    WHERE since_launch = 1 AND is_night = 1
)
SELECT
    d.city_clean AS city,
    COUNT(*) AS night_orders,
    ROUND((SUM(d.cm_pre_store) - (c.night_stores * n.n_nights * 2300.0)) / COUNT(*), 2) AS night_cm_per_order
FROM delivered_orders d
JOIN city_night_stores c ON d.city_clean = c.city
CROSS JOIN night_days n
WHERE d.since_launch = 1 AND d.is_night = 1
GROUP BY d.city_clean
ORDER BY night_cm_per_order ASC;

-- Q8: Night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_1plus_night_order,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(-refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(-refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM delivered_orders
WHERE since_launch = 1
GROUP BY is_night;

-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE source_system = 'legacy_pos';

-- Q12: Experiment: night orders per assigned user in free-delivery vs control since launch, and % lift.
WITH grp_users AS (
    SELECT experiment_group, COUNT(DISTINCT customer_id) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
grp_orders AS (
    SELECT experiment_group, COUNT(*) AS night_orders
    FROM delivered_orders
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY experiment_group
),
rates AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        1.0 * o.night_orders / u.assigned_users AS orders_per_user
    FROM grp_users u
    JOIN grp_orders o ON u.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(orders_per_user, 4) AS night_orders_per_assigned_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN orders_per_user END) OVER ()
            - MAX(CASE WHEN experiment_group = 'control' THEN orders_per_user END) OVER ()
        ) / MAX(CASE WHEN experiment_group = 'control' THEN orders_per_user END) OVER (),
        2
    ) AS pct_lift_free_vs_control
FROM rates;
