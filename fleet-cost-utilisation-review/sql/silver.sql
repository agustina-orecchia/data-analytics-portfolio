-- Silver: typed, cleaned and conformed versions of each source extract.
-- Rule: silver fixes formats and removes duplicates. It never drops a real event.

-- Fleet register --------------------------------------------------------------
CREATE OR REPLACE TABLE silver_vehicle AS
SELECT
    v.vehicle_id,
    v.rego,
    upper(replace(v.rego, ' ', ''))          AS rego_key,
    v.vehicle_class,
    c.class_label,
    v.make_model,
    CAST(v.build_year AS INTEGER)            AS build_year,
    CAST(v.acquired_date AS DATE)            AS acquired_date,
    v.home_depot,
    v.fuel_type,
    CAST(v.tank_capacity_l AS DOUBLE)        AS tank_capacity_l
FROM bronze_fleet_register v
LEFT JOIN ref_class c USING (vehicle_class);

CREATE OR REPLACE TABLE silver_driver AS
SELECT driver_id, home_depot, CAST(start_date AS DATE) AS start_date
FROM bronze_drivers;

-- Telematics daily summary ----------------------------------------------------
CREATE OR REPLACE TABLE silver_telematics AS
SELECT
    vehicle_id,
    CAST(activity_date AS DATE)              AS activity_date,
    NULLIF(trim(driver_tag), '')             AS driver_id,     -- no tag swipe = unknown driver
    CAST(distance_km AS DOUBLE)              AS distance_km,
    CAST(engine_hours AS DOUBLE)             AS engine_hours,
    CAST(idle_hours AS DOUBLE)               AS idle_hours,
    CAST(pto_hours AS DOUBLE)                AS pto_hours,
    CAST(fuel_used_l AS DOUBLE)              AS fuel_used_l,   -- engine-reported (ECU)
    CAST(harsh_brake_events AS INTEGER)      AS harsh_brake_events,
    CAST(harsh_accel_events AS INTEGER)      AS harsh_accel_events,
    CAST(speeding_events AS INTEGER)         AS speeding_events,
    CAST(odometer_end_km AS DOUBLE)          AS odometer_end_km
FROM bronze_telematics_daily;

-- Fuel card transactions ------------------------------------------------------
-- The provider sometimes resends a transaction under a new ID. Same card, same
-- minute, same litres and amount = one purchase. Keep the first ID, log the rest.
CREATE OR REPLACE TABLE silver_fuel_duplicates AS
WITH ranked AS (
    SELECT *,
           row_number() OVER (PARTITION BY card_number, transaction_ts, litres, amount
                              ORDER BY transaction_id) AS rn
    FROM bronze_fuel_transactions
)
SELECT * EXCLUDE (rn) FROM ranked WHERE rn > 1;

CREATE OR REPLACE TABLE silver_fuel_txn AS
WITH dedup AS (
    SELECT * FROM bronze_fuel_transactions
    WHERE transaction_id NOT IN (SELECT transaction_id FROM silver_fuel_duplicates)
)
SELECT
    f.transaction_id,
    f.card_number,
    -- Vehicle comes from the card register first; rego is a fallback because it is free text
    coalesce(c.vehicle_id, v.vehicle_id)     AS vehicle_id,
    CASE WHEN c.vehicle_id IS NOT NULL THEN 'card'
         WHEN v.vehicle_id IS NOT NULL THEN 'rego'
         ELSE 'unmatched' END                AS vehicle_match_source,
    upper(replace(f.rego, ' ', ''))          AS rego_key,
    CAST(f.transaction_ts AS TIMESTAMP)      AS transaction_ts,
    CAST(f.transaction_ts AS DATE)           AS transaction_date,
    f.site_id,
    f.site_town,
    f.product,
    CAST(f.litres AS DOUBLE)                 AS litres,
    CAST(f.unit_price AS DOUBLE)             AS unit_price,
    CAST(f.amount AS DOUBLE)                 AS amount,
    CAST(f.odometer_entered AS DOUBLE)       AS odometer_entered
FROM dedup f
LEFT JOIN bronze_fuel_cards c USING (card_number)
LEFT JOIN silver_vehicle v ON v.rego_key = upper(replace(f.rego, ' ', ''));

-- Work orders -----------------------------------------------------------------
CREATE OR REPLACE TABLE silver_work_order AS
SELECT
    wo_number,
    vehicle_id,
    CAST(opened_date AS DATE)                AS opened_date,
    CAST(NULLIF(closed_date, '') AS DATE)    AS closed_date,
    wo_type,
    CASE WHEN wo_type IN ('Scheduled service', 'Tyres') THEN 'Planned' ELSE 'Unplanned' END AS work_category,
    description,
    CAST(odometer_km AS DOUBLE)              AS odometer_km,
    CAST(parts_cost AS DOUBLE)               AS parts_cost,
    CAST(labour_cost AS DOUBLE)              AS labour_cost,
    CAST(parts_cost AS DOUBLE) + CAST(labour_cost AS DOUBLE) AS total_cost,
    wo_number LIKE '%-CR'                    AS is_credit_note,
    provider
FROM bronze_work_orders;
