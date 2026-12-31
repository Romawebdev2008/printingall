-- =====================================================================
-- Printing All Pro — MySQL Schema (اختياري)
-- ملاحظة: الموقع ينشئ هذه الجداول تلقائياً عند أول تشغيل بدون الحاجة لاستيراد الملف،
-- وهذا الملف متوفر فقط لو رغبت في استيراده يدوياً عبر phpMyAdmin.
-- =====================================================================

CREATE TABLE IF NOT EXISTS admins (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(120) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS subscribers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(120) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    password_plain VARCHAR(120) DEFAULT '',
    full_name VARCHAR(190) NOT NULL,
    business_name VARCHAR(190) DEFAULT '',
    phone VARCHAR(60) DEFAULT '',
    national_id_or_code VARCHAR(80) DEFAULT '',
    city VARCHAR(120) DEFAULT '',
    notes TEXT,
    plan_type VARCHAR(40) NOT NULL DEFAULT 'trial_4d',
    starts_at VARCHAR(32) NOT NULL,
    expires_at VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    ban_reason TEXT,
    max_devices INT NOT NULL DEFAULT 1,
    bound_hwid VARCHAR(80) DEFAULT '',
    bound_hostname VARCHAR(160) DEFAULT '',
    bound_os VARCHAR(160) DEFAULT '',
    active_session_id VARCHAR(96) DEFAULT '',
    last_seen_at VARCHAR(32) DEFAULT '',
    last_ip VARCHAR(64) DEFAULT '',
    total_logins INT NOT NULL DEFAULT 0,
    tamper_strikes INT NOT NULL DEFAULT 0,
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS subscriber_devices (
    id INT AUTO_INCREMENT PRIMARY KEY,
    subscriber_id INT NOT NULL,
    hwid VARCHAR(80) NOT NULL,
    hostname VARCHAR(160) DEFAULT '',
    os_info VARCHAR(160) DEFAULT '',
    first_seen_at VARCHAR(32) NOT NULL,
    last_seen_at VARCHAR(32) NOT NULL,
    last_ip VARCHAR(64) DEFAULT '',
    UNIQUE(subscriber_id, hwid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS banned_devices (
    hwid VARCHAR(80) PRIMARY KEY,
    reason TEXT NOT NULL,
    related_username VARCHAR(120) DEFAULT '',
    banned_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS security_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    created_at VARCHAR(32) NOT NULL,
    username VARCHAR(120) DEFAULT '',
    hwid VARCHAR(80) DEFAULT '',
    ip_address VARCHAR(64) DEFAULT '',
    event_type VARCHAR(80) NOT NULL,
    severity VARCHAR(24) NOT NULL DEFAULT 'info',
    details TEXT,
    action_taken VARCHAR(190) DEFAULT ''
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS site_settings (
    setting_key VARCHAR(100) PRIMARY KEY,
    setting_val TEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS app_releases (
    id INT AUTO_INCREMENT PRIMARY KEY,
    version VARCHAR(40) NOT NULL,
    title VARCHAR(190) NOT NULL DEFAULT '',
    release_notes TEXT,
    download_url TEXT NOT NULL,
    local_file VARCHAR(255) DEFAULT '',
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    sha256 VARCHAR(64) DEFAULT '',
    is_mandatory INT NOT NULL DEFAULT 0,
    is_active INT NOT NULL DEFAULT 1,
    min_supported_version VARCHAR(40) DEFAULT '',
    downloads_count INT NOT NULL DEFAULT 0,
    published_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
