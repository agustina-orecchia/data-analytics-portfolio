-- Gold: calendar, line dimension and the daily fact with a demand baseline.

CREATE OR REPLACE TABLE dim_date AS
WITH d AS (
    SELECT CAST(t.d AS DATE) AS service_date
    FROM generate_series(DATE '2023-01-01', DATE '2024-12-31', INTERVAL 1 DAY) t(d)
),
network AS (
    SELECT service_date, sum(boardings) AS network_boardings FROM silver_line_day GROUP BY 1
),
with_baseline AS (
    SELECT d.service_date, n.network_boardings,
           -- Baseline: median of the same weekday over the 3 weeks either side
           (SELECT median(n2.network_boardings) FROM network n2
             WHERE isodow(n2.service_date) = isodow(d.service_date)
               AND n2.service_date <> d.service_date
               AND abs(n2.service_date - d.service_date) <= 21) AS network_baseline
    FROM d LEFT JOIN network n USING (service_date)
)
SELECT
    service_date,
    year(service_date)                                        AS year,
    month(service_date)                                       AS month,
    strftime(service_date, '%Y-%m')                           AS year_month,
    isodow(service_date)                                      AS iso_dow,
    CASE WHEN isodow(service_date) <= 5 THEN 'Weekday'
         WHEN isodow(service_date) = 6 THEN 'Saturday' ELSE 'Sunday' END AS day_type,
    network_boardings,
    network_baseline,
    network_boardings / network_baseline                      AS network_vs_baseline,
    -- A weekday carrying less than 70% of a normal one: public holiday, strike or other disruption
    isodow(service_date) <= 5 AND network_boardings < 0.70 * network_baseline AS is_disrupted_weekday,
    isodow(service_date) <= 5 AND network_boardings >= 0.70 * network_baseline AS is_normal_weekday
FROM with_baseline;

CREATE OR REPLACE TABLE dim_line AS
WITH sube AS (
    SELECT line_id,
           min(service_date) AS first_date, max(service_date) AS last_date,
           count(DISTINCT service_date) AS days_reported,
           arg_max(operators, service_date) AS current_operator,
           count(DISTINCT operators) AS operator_labels
    FROM silver_line_day GROUP BY 1
)
SELECT
    coalesce(s.line_id, r.line_id)                            AS line_id,
    s.current_operator,
    s.first_date, s.last_date, s.days_reported,
    s.operator_labels > 1                                     AS operator_changed,
    r.branches, r.corridor_km, r.longest_branch_km, r.overlap_share, r.top_partner, r.partner_share,
    s.line_id IS NOT NULL                                     AS in_sube,
    r.line_id IS NOT NULL                                     AS in_cnrt_routes
FROM sube s FULL OUTER JOIN ref_route_metrics r USING (line_id);

CREATE OR REPLACE TABLE fact_line_day AS
SELECT
    f.service_date,
    f.line_id,
    f.boardings,
    f.has_alt_code_rows,
    d.day_type,
    d.year,
    d.year_month,
    d.is_normal_weekday,
    d.is_disrupted_weekday
FROM silver_line_day f
JOIN dim_date d USING (service_date);
