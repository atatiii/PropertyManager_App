-- PropertyManager_App — Beekeeper Studio Diagnostic Queries
-- Each query is standalone and safe to run independently.

-- ============================================================================
-- 1. Overdue Rents
-- ============================================================================
SELECT
    u.complex_name,
    u.unit_number,
    t.full_name AS tenant_name,
    t.phone,
    l.status AS lease_status,
    l.monthly_rent_toman,
    l.prior_debt_toman,
    SUM(CASE WHEN rp.status = N'پرداخت‌نشده' THEN 1 ELSE 0 END) AS unpaid_months,
    SUM(CASE WHEN rp.status = N'پرداخت‌ناقص' THEN 1 ELSE 0 END) AS partial_months,
    COALESCE(SUM(rp.shortfall_toman), 0) AS current_period_arrears_toman,
    l.prior_debt_toman + COALESCE(SUM(rp.shortfall_toman), 0) AS total_arrears_toman
FROM dbo.leases l
JOIN dbo.units u ON u.id = l.unit_id
JOIN dbo.tenants t ON t.id = l.tenant_id
LEFT JOIN dbo.rent_payments rp ON rp.lease_id = l.id
WHERE l.status IN (N'active', N'legal')
GROUP BY
    u.complex_name,
    u.unit_number,
    t.full_name,
    t.phone,
    l.status,
    l.monthly_rent_toman,
    l.prior_debt_toman
HAVING l.prior_debt_toman + COALESCE(SUM(rp.shortfall_toman), 0) > 0
ORDER BY total_arrears_toman DESC;


-- ============================================================================
-- 2. Expiring Leases (ordered by days remaining)
-- ============================================================================
SELECT
    u.complex_name,
    u.unit_number,
    t.full_name AS tenant_name,
    t.phone,
    l.status AS lease_status,
    l.start_date_jalali,
    l.end_date_jalali,
    l.end_date_gregorian,
    DATEDIFF(DAY, CAST(GETDATE() AS DATE), l.end_date_gregorian) AS days_remaining,
    l.deposit_toman,
    l.monthly_rent_toman
FROM dbo.leases l
JOIN dbo.units u ON u.id = l.unit_id
JOIN dbo.tenants t ON t.id = l.tenant_id
WHERE l.status IN (N'active', N'legal')
ORDER BY days_remaining ASC;


-- ============================================================================
-- 3. Active Legal Cases
-- ============================================================================
SELECT
    lc.id AS legal_case_id,
    u.complex_name,
    u.unit_number,
    t.full_name AS tenant_name,
    t.phone,
    lc.case_type,
    lc.notice_number,
    lc.notice_date_jalali,
    lc.notice_served_date_jalali,
    lc.lawsuit_tracking_code,
    lc.court_name,
    lc.branch_number,
    lc.case_number,
    lc.claimed_amount_toman,
    lc.probable_damages_deposit_toman,
    lc.status AS legal_status,
    lc.notes
FROM dbo.legal_cases lc
JOIN dbo.leases l ON l.id = lc.lease_id
JOIN dbo.units u ON u.id = l.unit_id
JOIN dbo.tenants t ON t.id = l.tenant_id
WHERE lc.status NOT IN (N'closed', N'settled', N'dismissed')
ORDER BY lc.id ASC;


-- ============================================================================
-- 4. Missing Unit Info (null area, postal code, or utilities)
-- ============================================================================
SELECT
    u.id AS unit_id,
    u.complex_name,
    u.unit_number,
    u.floor,
    u.area_sqm,
    u.postal_code,
    u.electricity_id,
    u.water_id,
    u.gas_id,
    u.phone_line,
    u.estimated_price_per_sqm
FROM dbo.units u
WHERE u.area_sqm IS NULL
   OR u.postal_code IS NULL
   OR u.electricity_id IS NULL
   OR u.water_id IS NULL
   OR u.gas_id IS NULL
ORDER BY u.complex_name, u.unit_number;
