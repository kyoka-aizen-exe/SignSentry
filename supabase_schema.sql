-- SignSentry PostgreSQL Schema for Supabase
-- Run in Supabase SQL Editor (or let Flask SQLAlchemy create_all() create them automatically)

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    business_name VARCHAR(150) NOT NULL,
    email VARCHAR(180) NOT NULL UNIQUE,
    phone VARCHAR(40),
    password_hash VARCHAR(256) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

CREATE TABLE IF NOT EXISTS registered_signs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sign_name VARCHAR(120) NOT NULL,
    description VARCHAR(300),
    reference_image_path VARCHAR(255) NOT NULL,
    reference_qr_content TEXT NOT NULL,
    reference_qr_hash VARCHAR(64) NOT NULL,
    qr_coordinates TEXT NOT NULL,
    image_metadata TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_registered_signs_user_id ON registered_signs (user_id);
CREATE INDEX IF NOT EXISTS ix_registered_signs_qr_hash ON registered_signs (reference_qr_hash);

CREATE TABLE IF NOT EXISTS scan_records (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sign_id INTEGER NOT NULL REFERENCES registered_signs(id) ON DELETE CASCADE,
    current_image_path VARCHAR(255) NOT NULL,
    aligned_image_path VARCHAR(255),
    difference_image_path VARCHAR(255),
    annotated_image_path VARCHAR(255),
    result VARCHAR(32) NOT NULL,
    similarity_score DOUBLE PRECISION,
    qr_match BOOLEAN,
    alignment_quality DOUBLE PRECISION,
    reasons TEXT NOT NULL DEFAULT '[]',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_scan_records_user_id ON scan_records (user_id);
CREATE INDEX IF NOT EXISTS ix_scan_records_sign_id ON scan_records (sign_id);
CREATE INDEX IF NOT EXISTS ix_scan_records_result ON scan_records (result);
CREATE INDEX IF NOT EXISTS ix_scan_records_created_at ON scan_records (created_at);
