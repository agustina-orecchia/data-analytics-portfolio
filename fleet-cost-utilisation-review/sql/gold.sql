-- Gold: a star schema for reporting (dim_* and fact_*), ready for Power BI.
-- Business rules (working days, exception thresholds) are applied here, once.

-- Calendar ---------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_date AS
SELECT
    d::DATE                                              AS calendar_date,
    year(d)                                              AS year,
    month(d)                                             AS month,
    strftime(d, '%Y-%m')                                 AS year_month,
    date_trunc('week', d)::DATE                          AS week_start,
    isodow(d)                                            AS iso_dow,
    e.reason                                             AS exception_reason,
    isodow(d) <= 5 AND e.reason IS NULL                  AS is_working_day
FROM generate_series(DATE '2025-12-01', DATE '2026-11-30', INTERVAL 1 DAY) t(d)
LEFT JOIN ref_calendar_exceptions e ON e.calendar_date = d::DATE;

-- Vehicles ----------------------------------------------------------------------
CREATE OR REPLACE TABLE dim_vehicle AS
SELECT
    v.*,
    2026 - v.build_year                                  AS age_years,
    CASE WHEN 2026 - v.build_year <= 3 THEN '0-3 yrs'
         WHEN 2026 - v.build_year <= 7 THEN '4-7 yrs'
         ELSE '8+ yrs' END                               AS age_band,
    d.depot_name,
    c.annual_holding_cost,
    c.idle_burn_lph,
    c.service_interval_km,
    c.service_interval_months,
    c.benchmark_l_per_100km,
    -- Rough disposal value: new price declining by a fixed rate per year
    round(c.typical_resale_new * pow(1 - c.resale_decline_per_year, 2026 - v.build_year), -2) AS est_resale_value
FROM silver_vehicle v
JOIN ref_depots d ON d.depot_code = v.home_depot
JOIN ref_class c USING (vehicle_class);

CREATE OR REPLACE TABLE dim_driver AS
SELECT * FROM silver_driver;

-- One row per vehicle per day, including days the vehicle did not move -----------
CREATE OR REPLACE TABLE fact_vehicle_day AS
WITH spine AS (
    SELECT v.vehicle_id, d.calendar_date, d.is_working_day
    FROM dim_vehicle v CROSS JOIN dim_date d
),
workshop AS (  -- days off the road for a work order
    SELECT DISTINCT s.vehicle_id, s.calendar_date
    FROM spine s
    JOIN silver_work_order w
      ON w.vehicle_id = s.vehicle_id
     AND NOT w.is_credit_note
     AND s.calendar_date >= w.opened_date
     AND s.calendar_date <  coalesce(w.closed_date, DATE '2026-12-01')
),
fuel AS (
    SELECT vehicle_id, transaction_date AS calendar_date, sum(litres) AS fuel_litres, count(*) AS fuel_txns
    FROM silver_fuel_txn GROUP BY ALL
),
base AS (
    SELECT
        s.vehicle_id,
        s.calendar_date,
        s.is_working_day,
        t.driver_id,
        coalesce(t.distance_km, 0)                       AS distance_km,
        coalesce(t.engine_hours, 0)                      AS engine_hours,
        coalesce(t.idle_hours, 0)                        AS idle_hours,
        coalesce(t.pto_hours, 0)                         AS pto_hours,
        coalesce(t.fuel_used_l, 0)                       AS ecu_fuel_l,
        coalesce(t.harsh_brake_events, 0)                AS harsh_brake_events,
        coalesce(t.harsh_accel_events, 0)                AS harsh_accel_events,
        coalesce(t.speeding_events, 0)                   AS speeding_events,
        t.odometer_end_km,
        t.vehicle_id IS NOT NULL                         AS has_telematics,
        coalesce(t.distance_km, 0) > 0                   AS is_used,
        w.vehicle_id IS NOT NULL                         AS in_workshop,
        coalesce(f.fuel_litres, 0)                       AS fuel_litres,
        coalesce(f.fuel_txns, 0)                         AS fuel_txns
    FROM spine s
    LEFT JOIN silver_telematics t ON t.vehicle_id = s.vehicle_id AND t.activity_date = s.calendar_date
    LEFT JOIN workshop w ON w.vehicle_id = s.vehicle_id AND w.calendar_date = s.calendar_date
    LEFT JOIN fuel f ON f.vehicle_id = s.vehicle_id AND f.calendar_date = s.calendar_date
)
SELECT
    *,
    -- Fuel is bought on at least two working days but the device has reported nothing for
    -- a week either side: the vehicle is probably working and the telematics unit is offline.
    NOT bool_or(has_telematics) OVER w14
        AND sum((fuel_txns > 0 AND is_working_day)::INT) OVER w14 >= 2 AS device_offline_suspected
FROM base
WINDOW w14 AS (PARTITION BY vehicle_id ORDER BY calendar_date
               ROWS BETWEEN 7 PRECEDING AND 7 FOLLOWING);

-- Fuel transactions with exception rules -------------------------------------------
CREATE OR REPLACE TABLE fact_fuel_txn AS
WITH enriched AS (
    SELECT
        f.*,
        v.vehicle_class,
        v.home_depot,
        v.fuel_type,
        v.tank_capacity_l,
        vd.is_used                                       AS vehicle_used_that_day,
        vd.device_offline_suspected,
        vd.odometer_end_km                               AS telematics_odometer_km,
        -- great-circle distance from the vehicle's home depot to the fuel site
        round(2 * 6371 * asin(sqrt(
              pow(sin(radians(s.lat - d.lat) / 2), 2)
            + cos(radians(d.lat)) * cos(radians(s.lat)) * pow(sin(radians(s.lon - d.lon) / 2), 2))), 1)
                                                         AS km_from_home_depot
    FROM silver_fuel_txn f
    JOIN dim_vehicle v USING (vehicle_id)
    JOIN ref_depots d ON d.depot_code = v.home_depot
    JOIN ref_fuel_sites s ON s.site_id = f.site_id
    LEFT JOIN fact_vehicle_day vd ON vd.vehicle_id = f.vehicle_id AND vd.calendar_date = f.transaction_date
),
flagged AS (
    SELECT
        *,
        litres > tank_capacity_l * 1.05                  AS flag_over_tank_capacity,
        product <> fuel_type                             AS flag_wrong_fuel_product,
        NOT vehicle_used_that_day
            AND NOT device_offline_suspected             AS flag_vehicle_not_used,
        km_from_home_depot > 100                         AS flag_far_from_base,
        -- Data quality only: driver-keyed odometer far from what the vehicle reported
        abs(odometer_entered - telematics_odometer_km) > 1000 AS dq_odometer_mismatch
    FROM enriched
)
SELECT
    *,
    flag_over_tank_capacity::INT + flag_wrong_fuel_product::INT
        + flag_vehicle_not_used::INT + flag_far_from_base::INT AS exception_count,
    concat_ws(', ',
        CASE WHEN flag_over_tank_capacity THEN 'Over tank capacity' END,
        CASE WHEN flag_wrong_fuel_product THEN 'Wrong fuel product' END,
        CASE WHEN flag_vehicle_not_used   THEN 'Vehicle not used that day' END,
        CASE WHEN flag_far_from_base      THEN 'Over 100 km from base' END) AS exception_reasons
FROM flagged;

-- Work orders -----------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_work_order AS
SELECT
    w.*,
    v.vehicle_class,
    v.home_depot,
    v.age_years,
    coalesce(w.closed_date, DATE '2026-12-01') - w.opened_date AS downtime_days
FROM silver_work_order w
JOIN dim_vehicle v USING (vehicle_id);

-- Service compliance: how far past the interval was each service done? -------------
CREATE OR REPLACE TABLE fact_service_event AS
WITH s AS (
    SELECT
        w.vehicle_id, w.home_depot, w.vehicle_class, w.opened_date, w.odometer_km, w.provider,
        lag(w.odometer_km) OVER (PARTITION BY w.vehicle_id ORDER BY w.opened_date) AS prev_odometer_km,
        lag(w.opened_date) OVER (PARTITION BY w.vehicle_id ORDER BY w.opened_date) AS prev_service_date
    FROM fact_work_order w
    WHERE w.wo_type = 'Scheduled service'
)
SELECT
    s.*,
    s.odometer_km - s.prev_odometer_km                   AS km_since_prev_service,
    s.opened_date - s.prev_service_date                  AS days_since_prev_service,
    c.service_interval_km,
    -- Late if the vehicle ran more than 10% past either the km or the time interval
    (s.odometer_km - s.prev_odometer_km) > c.service_interval_km * 1.10
        OR (s.opened_date - s.prev_service_date) > c.service_interval_months * 30.4 * 1.10 AS is_late
FROM s
JOIN ref_class c USING (vehicle_class)
WHERE s.prev_odometer_km IS NOT NULL;
