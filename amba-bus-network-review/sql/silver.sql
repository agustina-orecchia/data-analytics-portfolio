-- Silver: one clean row per line per day for the metro area's national bus lines.

-- Line labels in the SUBE file are free text: 'LINEA 1', 'BSAS_LINEA_002', 'BSAS_LINEA_25',
-- 'LINEA_119_AMBA', 'Linea 8114'... The line number is the last group of digits.
-- Four-digit codes 8000-8199 appear only in May 2024 and always belong to the same operator
-- as line NNN, so they are treated as an alternative code for line NNN and flagged.
CREATE OR REPLACE TABLE silver_line_label AS
WITH labels AS (
    SELECT DISTINCT "LINEA" AS raw_label, "NOMBRE_EMPRESA" AS operator, "AMBA" AS amba
    FROM bronze_sube
),
parsed AS (
    SELECT *, CAST(regexp_extract(raw_label, '(\d+)[^\d]*$', 1) AS INTEGER) AS num
    FROM labels
)
SELECT
    raw_label,
    operator,
    amba = 'SI'                                               AS is_amba,
    CASE WHEN num BETWEEN 8000 AND 8199 THEN num - 8000 ELSE num END AS line_num,
    lpad(CAST(CASE WHEN num BETWEEN 8000 AND 8199 THEN num - 8000 ELSE num END AS VARCHAR), 3, '0') AS line_id,
    num BETWEEN 8000 AND 8199                                 AS is_alt_code
FROM parsed;

-- Lines that were absorbed into another are reported under the surviving line,
-- so a merger doesn't read as a jump in demand (ref/line_mergers.csv)
CREATE OR REPLACE TABLE silver_line_day AS
SELECT
    CAST(s."DIA_TRANSPORTE" AS DATE)                          AS service_date,
    coalesce(m.new_line_id, l.line_id)                        AS line_id,
    sum(CAST(s."CANTIDAD" AS BIGINT))                         AS boardings,
    count(*)                                                  AS source_rows,
    bool_or(l.is_alt_code)                                    AS has_alt_code_rows,
    string_agg(DISTINCT s."NOMBRE_EMPRESA", ' | ')            AS operators
FROM bronze_sube s
JOIN silver_line_label l ON l.raw_label = s."LINEA" AND l.operator = s."NOMBRE_EMPRESA"
LEFT JOIN ref_line_mergers m ON m.old_line_id = l.line_id
WHERE l.is_amba                    -- 9xx lines run in other provinces
GROUP BY ALL;

-- All national lines, AMBA or not, for reconciliation with CNRT published totals
CREATE OR REPLACE TABLE silver_national_month AS
SELECT strftime(CAST("DIA_TRANSPORTE" AS DATE), '%Y-%m') AS year_month,
       sum(CAST("CANTIDAD" AS BIGINT))                     AS boardings
FROM bronze_sube GROUP BY 1;
