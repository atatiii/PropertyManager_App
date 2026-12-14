-- PropertyManager_App SQL Server Schema (DDL Only)
-- All Persian text columns use NVARCHAR for full Unicode fidelity.
-- All currency columns use BIGINT storing integer values in Toman.

IF OBJECT_ID(N'dbo.units', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.units (
        id                      INT IDENTITY(1,1) PRIMARY KEY,
        complex_name            NVARCHAR(150) NOT NULL,
        unit_number             NVARCHAR(50)  NOT NULL,
        floor                   NVARCHAR(30)  NULL,
        unit_type               NVARCHAR(150) NULL,
        area_sqm                DECIMAL(8,2)  NULL,
        build_year              SMALLINT      NULL,
        has_parking             BIT           NOT NULL CONSTRAINT DF_units_has_parking DEFAULT (0),
        postal_code             NVARCHAR(20)  NULL,
        electricity_id          NVARCHAR(50)  NULL,
        water_id                NVARCHAR(50)  NULL,
        gas_id                  NVARCHAR(50)  NULL,
        phone_line              NVARCHAR(50)  NULL,
        estimated_price_per_sqm BIGINT        NULL,
        notes                   NVARCHAR(MAX) NULL,
        created_at              DATETIME2(0)  NOT NULL CONSTRAINT DF_units_created_at DEFAULT (SYSDATETIME()),
        updated_at              DATETIME2(0)  NOT NULL CONSTRAINT DF_units_updated_at DEFAULT (SYSDATETIME()),
        CONSTRAINT UQ_units_complex_unit UNIQUE (complex_name, unit_number)
    );
END;

IF OBJECT_ID(N'dbo.tenants', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.tenants (
        id                  INT IDENTITY(1,1) PRIMARY KEY,
        full_name           NVARCHAR(150) NOT NULL,
        father_name         NVARCHAR(100) NULL,
        national_id         NVARCHAR(20)  NULL,
        phone               NVARCHAR(30)  NULL,
        reliability_notes   NVARCHAR(MAX) NULL,
        created_at          DATETIME2(0)  NOT NULL CONSTRAINT DF_tenants_created_at DEFAULT (SYSDATETIME()),
        updated_at          DATETIME2(0)  NOT NULL CONSTRAINT DF_tenants_updated_at DEFAULT (SYSDATETIME())
    );
END;

IF OBJECT_ID(N'dbo.leases', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.leases (
        id                    INT IDENTITY(1,1) PRIMARY KEY,
        unit_id               INT           NOT NULL,
        tenant_id             INT           NOT NULL,
        start_date_jalali     NVARCHAR(20)  NOT NULL,
        end_date_jalali       NVARCHAR(20)  NOT NULL,
        start_date_gregorian  DATE          NOT NULL,
        end_date_gregorian    DATE          NOT NULL,
        due_day               TINYINT       NOT NULL,
        deposit_toman         BIGINT        NOT NULL CONSTRAINT DF_leases_deposit DEFAULT (0),
        monthly_rent_toman    BIGINT        NOT NULL CONSTRAINT DF_leases_rent DEFAULT (0),
        prior_debt_toman      BIGINT        NOT NULL CONSTRAINT DF_leases_prior_debt DEFAULT (0),
        status                NVARCHAR(20)  NOT NULL CONSTRAINT DF_leases_status DEFAULT (N'active'),
        contract_type         NVARCHAR(50)  NULL,
        has_sarghofli         BIT           NOT NULL CONSTRAINT DF_leases_sarghofli DEFAULT (0),
        daily_eviction_penalty_toman BIGINT NOT NULL CONSTRAINT DF_leases_penalty DEFAULT (0),
        contract_file_path    NVARCHAR(500) NULL,
        notes                 NVARCHAR(MAX) NULL,
        created_at            DATETIME2(0)  NOT NULL CONSTRAINT DF_leases_created_at DEFAULT (SYSDATETIME()),
        updated_at            DATETIME2(0)  NOT NULL CONSTRAINT DF_leases_updated_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_leases_units   FOREIGN KEY (unit_id)   REFERENCES dbo.units(id),
        CONSTRAINT FK_leases_tenants FOREIGN KEY (tenant_id) REFERENCES dbo.tenants(id),
        CONSTRAINT CK_leases_status  CHECK (status IN (N'active', N'renewed', N'vacated', N'legal')),
        CONSTRAINT CK_leases_due_day CHECK (due_day BETWEEN 1 AND 31)
    );
END;

IF COL_LENGTH(N'dbo.leases', N'contract_type') IS NULL
    ALTER TABLE dbo.leases ADD contract_type NVARCHAR(50) NULL;
IF COL_LENGTH(N'dbo.leases', N'has_sarghofli') IS NULL
    ALTER TABLE dbo.leases ADD has_sarghofli BIT NOT NULL CONSTRAINT DF_leases_sarghofli DEFAULT (0);
IF COL_LENGTH(N'dbo.leases', N'daily_eviction_penalty_toman') IS NULL
    ALTER TABLE dbo.leases ADD daily_eviction_penalty_toman BIGINT NOT NULL CONSTRAINT DF_leases_penalty DEFAULT (0);

IF OBJECT_ID(N'dbo.rent_payments', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.rent_payments (
        id                    INT IDENTITY(1,1) PRIMARY KEY,
        lease_id              INT           NOT NULL,
        month_index           TINYINT       NOT NULL,
        jalali_month_label    NVARCHAR(40)  NOT NULL,
        due_date_gregorian    DATE          NULL,
        expected_amount_toman BIGINT        NOT NULL CONSTRAINT DF_rp_expected DEFAULT (0),
        paid_amount_toman     BIGINT        NOT NULL CONSTRAINT DF_rp_paid DEFAULT (0),
        shortfall_toman       BIGINT        NOT NULL CONSTRAINT DF_rp_shortfall DEFAULT (0),
        status                NVARCHAR(60)  NOT NULL,
        paid_date_jalali      NVARCHAR(20)  NULL,
        receipt_file_path     NVARCHAR(500) NULL,
        notes                 NVARCHAR(MAX) NULL,
        created_at            DATETIME2(0)  NOT NULL CONSTRAINT DF_rp_created_at DEFAULT (SYSDATETIME()),
        updated_at            DATETIME2(0)  NOT NULL CONSTRAINT DF_rp_updated_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_rent_payments_leases FOREIGN KEY (lease_id) REFERENCES dbo.leases(id),
        CONSTRAINT CK_rent_payments_month  CHECK (month_index BETWEEN 1 AND 12),
        CONSTRAINT UQ_rent_payments_lease_month UNIQUE (lease_id, month_index)
    );
END;

IF OBJECT_ID(N'dbo.legal_cases', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.legal_cases (
        id                              INT IDENTITY(1,1) PRIMARY KEY,
        lease_id                        INT           NOT NULL,
        case_type                       NVARCHAR(100) NOT NULL,
        notice_number                   NVARCHAR(60)  NULL,
        notice_date_jalali              NVARCHAR(20)  NULL,
        notice_served_date_jalali       NVARCHAR(20)  NULL,
        lawsuit_tracking_code           NVARCHAR(60)  NULL,
        court_name                      NVARCHAR(150) NULL,
        branch_number                   NVARCHAR(50)  NULL,
        case_number                     NVARCHAR(60)  NULL,
        claimed_amount_toman            BIGINT        NOT NULL CONSTRAINT DF_lc_claimed DEFAULT (0),
        probable_damages_deposit_toman  BIGINT        NULL,
        probable_damages_refunded       BIT           NOT NULL CONSTRAINT DF_lc_refunded DEFAULT (0),
        status                          NVARCHAR(50)  NOT NULL,
        document_file_path              NVARCHAR(500) NULL,
        notes                           NVARCHAR(MAX) NULL,
        created_at                      DATETIME2(0)  NOT NULL CONSTRAINT DF_lc_created_at DEFAULT (SYSDATETIME()),
        updated_at                      DATETIME2(0)  NOT NULL CONSTRAINT DF_lc_updated_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_legal_cases_leases FOREIGN KEY (lease_id) REFERENCES dbo.leases(id)
    );
END;

IF COL_LENGTH(N'dbo.legal_cases', N'document_file_path') IS NULL
    ALTER TABLE dbo.legal_cases ADD document_file_path NVARCHAR(500) NULL;
IF COL_LENGTH(N'dbo.legal_cases', N'probable_damages_refunded') IS NULL
    ALTER TABLE dbo.legal_cases ADD probable_damages_refunded BIT NOT NULL CONSTRAINT DF_lc_refunded DEFAULT (0);

IF OBJECT_ID(N'dbo.legal_events', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.legal_events (
        id                  INT IDENTITY(1,1) PRIMARY KEY,
        legal_case_id       INT           NOT NULL,
        event_date_jalali   NVARCHAR(20)  NOT NULL,
        stage               NVARCHAR(100) NOT NULL,
        title               NVARCHAR(200) NOT NULL,
        notes               NVARCHAR(MAX) NULL,
        document_file_path  NVARCHAR(500) NULL,
        created_at          DATETIME2(0)  NOT NULL CONSTRAINT DF_le_created_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_legal_events_cases FOREIGN KEY (legal_case_id) REFERENCES dbo.legal_cases(id) ON DELETE CASCADE
    );
END;

IF OBJECT_ID(N'dbo.follow_up_notes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.follow_up_notes (
        id                INT IDENTITY(1,1) PRIMARY KEY,
        unit_id           INT           NOT NULL,
        lease_id          INT           NULL,
        note_date_jalali  NVARCHAR(20)  NOT NULL,
        category          NVARCHAR(50)  NOT NULL,
        content           NVARCHAR(MAX) NOT NULL,
        created_at        DATETIME2(0)  NOT NULL CONSTRAINT DF_fn_created_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_follow_up_notes_units  FOREIGN KEY (unit_id)  REFERENCES dbo.units(id),
        CONSTRAINT FK_follow_up_notes_leases FOREIGN KEY (lease_id) REFERENCES dbo.leases(id)
    );
END;

IF OBJECT_ID(N'dbo.municipal_fees', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.municipal_fees (
        id                INT IDENTITY(1,1) PRIMARY KEY,
        unit_id           INT           NOT NULL,
        fee_type          NVARCHAR(100) NOT NULL,
        jalali_year       NVARCHAR(30)  NOT NULL,
        amount_toman      BIGINT        NOT NULL CONSTRAINT DF_mf_amount DEFAULT (0),
        status            NVARCHAR(50)  NOT NULL,
        paid_date_jalali  NVARCHAR(20)  NULL,
        notes             NVARCHAR(MAX) NULL,
        created_at        DATETIME2(0)  NOT NULL CONSTRAINT DF_mf_created_at DEFAULT (SYSDATETIME()),
        updated_at        DATETIME2(0)  NOT NULL CONSTRAINT DF_mf_updated_at DEFAULT (SYSDATETIME()),
        CONSTRAINT FK_municipal_fees_units FOREIGN KEY (unit_id) REFERENCES dbo.units(id)
    );
END;
