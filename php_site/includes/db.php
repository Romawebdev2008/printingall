<?php
declare(strict_types=1);

require_once __DIR__ . '/security.php';

class SubscriptionDB
{
    private PDO $pdo;
    private string $driver;

    public const PLAN_DEFS = [
        'trial_4d' => ['label_ar' => 'اشتراك تجريبي (4 أيام)', 'days' => 4],
        'monthly'  => ['label_ar' => 'اشتراك أساسي شهري (30 يوم)', 'days' => 30],
        'yearly'   => ['label_ar' => 'اشتراك أساسي سنوي (365 يوم)', 'days' => 365],
        'custom'   => ['label_ar' => 'اشتراك بمدة مخصصة', 'days' => 30],
    ];

    public const DEFAULT_SETTINGS = [
        'brand_name'             => 'Printing All Pro',
        'company_tagline'        => 'منصة الطباعة المجمّعة الذكية ودمج البطاقات للمكتبات والشركات',
        'whatsapp_number'        => '201000000000',
        'support_phone'          => '01000000000',
        'secondary_phone'        => '',
        'payment_wallet'         => '01000000000 (فودافون كاش / إنستاباي)',
        'support_email'          => 'support@printingall.pro',
        'working_hours'          => 'يومياً من 9 صباحاً حتى 11 مساءً',
        'trial_days'             => '4',
        'price_monthly'          => '150 ج.م / شهرياً',
        'price_yearly'           => '1200 ج.م / سنوياً',
        'announcement'           => 'مرحباً بك في Printing All Pro — متاح الآن تجربة مجانية لمدة 4 أيام!',
        'auto_ban_on_tamper'     => '1',
        'max_tamper_strikes'     => '2',
        'clock_skew_max_minutes' => '20',
    ];

    public function __construct()
    {
        $cfg = pa_get_config();
        $this->driver = strtolower((string)($cfg['db_driver'] ?? 'sqlite'));

        if ($this->driver === 'mysql') {
            $m = $cfg['mysql'];
            $dsn = sprintf(
                'mysql:host=%s;port=%s;dbname=%s;charset=utf8mb4',
                $m['host'],
                $m['port'] ?? '3306',
                $m['database']
            );
            $this->pdo = new PDO($dsn, (string)$m['username'], (string)$m['password'], [
                PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            ]);
        } else {
            $this->driver = 'sqlite';
            pa_ensure_storage_dir();
            $sqlitePath = (string)$cfg['sqlite_path'];
            $this->pdo = new PDO('sqlite:' . $sqlitePath, null, null, [
                PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            ]);
            $this->pdo->exec('PRAGMA journal_mode=WAL;');
            $this->pdo->exec('PRAGMA foreign_keys=ON;');
        }

        $this->initSchema();
    }

    public function getPdo(): PDO
    {
        return $this->pdo;
    }

    private function utcNowStr(): string
    {
        return gmdate('Y-m-d H:i:s');
    }

    private function initSchema(): void
    {
        $isMysql = ($this->driver === 'mysql');
        $pk = $isMysql ? 'INT AUTO_INCREMENT PRIMARY KEY' : 'INTEGER PRIMARY KEY AUTOINCREMENT';
        $bigint = $isMysql ? 'BIGINT' : 'INTEGER';
        $engine = $isMysql ? ' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci' : '';

        $queries = [
            "CREATE TABLE IF NOT EXISTS admins (
                id {$pk},
                username VARCHAR(120) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                created_at VARCHAR(32) NOT NULL
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS subscribers (
                id {$pk},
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
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS subscriber_devices (
                id {$pk},
                subscriber_id INT NOT NULL,
                hwid VARCHAR(80) NOT NULL,
                hostname VARCHAR(160) DEFAULT '',
                os_info VARCHAR(160) DEFAULT '',
                first_seen_at VARCHAR(32) NOT NULL,
                last_seen_at VARCHAR(32) NOT NULL,
                last_ip VARCHAR(64) DEFAULT '',
                UNIQUE(subscriber_id, hwid)
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS banned_devices (
                hwid VARCHAR(80) PRIMARY KEY,
                reason TEXT NOT NULL,
                related_username VARCHAR(120) DEFAULT '',
                banned_at VARCHAR(32) NOT NULL
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS security_logs (
                id {$pk},
                created_at VARCHAR(32) NOT NULL,
                username VARCHAR(120) DEFAULT '',
                hwid VARCHAR(80) DEFAULT '',
                ip_address VARCHAR(64) DEFAULT '',
                event_type VARCHAR(80) NOT NULL,
                severity VARCHAR(24) NOT NULL DEFAULT 'info',
                details TEXT,
                action_taken VARCHAR(190) DEFAULT ''
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS site_settings (
                setting_key VARCHAR(100) PRIMARY KEY,
                setting_val TEXT NOT NULL
            ){$engine}",

            "CREATE TABLE IF NOT EXISTS app_releases (
                id {$pk},
                version VARCHAR(40) NOT NULL,
                title VARCHAR(190) NOT NULL DEFAULT '',
                release_notes TEXT,
                download_url TEXT NOT NULL,
                local_file VARCHAR(255) DEFAULT '',
                file_size_bytes {$bigint} NOT NULL DEFAULT 0,
                sha256 VARCHAR(64) DEFAULT '',
                is_mandatory INT NOT NULL DEFAULT 0,
                is_active INT NOT NULL DEFAULT 1,
                min_supported_version VARCHAR(40) DEFAULT '',
                downloads_count INT NOT NULL DEFAULT 0,
                published_at VARCHAR(32) NOT NULL
            ){$engine}",
        ];

        foreach ($queries as $sql) {
            $this->pdo->exec($sql);
        }

        // Seed default admin (admin / admin123)
        $cnt = (int)$this->pdo->query('SELECT COUNT(*) FROM admins')->fetchColumn();
        if ($cnt === 0) {
            $stmt = $this->pdo->prepare('INSERT INTO admins (username, password_hash, created_at) VALUES (?, ?, ?)');
            $stmt->execute(['admin', pa_hash_password('admin123'), $this->utcNowStr()]);
        }

        // Seed default settings
        $existingKeys = [];
        foreach ($this->pdo->query('SELECT setting_key FROM site_settings') as $r) {
            $existingKeys[$r['setting_key']] = true;
        }
        $insSetting = $this->pdo->prepare('INSERT INTO site_settings (setting_key, setting_val) VALUES (?, ?)');
        foreach (self::DEFAULT_SETTINGS as $k => $v) {
            if (!isset($existingKeys[$k])) {
                $insSetting->execute([$k, $v]);
            }
        }

        // Seed initial 4-day trial demo account if subscribers table is completely empty & never seeded
        if (!isset($existingKeys['_demo_seeded'])) {
            $subCnt = (int)$this->pdo->query('SELECT COUNT(*) FROM subscribers')->fetchColumn();
            if ($subCnt === 0) {
                $this->createSubscriber([
                    'username'      => 'demo',
                    'password'      => '123456',
                    'full_name'     => 'حساب تجريبي جاهز للتشغيل',
                    'business_name' => 'مكتبة الطباعة الذكية',
                    'phone'         => '01000000000',
                    'city'          => 'مصر',
                    'notes'         => 'حساب تجريبي مدته 4 أيام جاهز للتجربة',
                    'plan_type'     => 'trial_4d',
                    'max_devices'   => 1,
                ]);
            }
            $insSetting->execute(['_demo_seeded', '1']);
        }
    }

    // ------------------------------------------------------------------
    // Admin & Site Settings
    // ------------------------------------------------------------------
    public function verifyAdmin(string $username, string $password): bool
    {
        $stmt = $this->pdo->prepare('SELECT password_hash FROM admins WHERE LOWER(username) = LOWER(?)');
        $stmt->execute([trim($username)]);
        $row = $stmt->fetch();
        if (!$row) {
            return false;
        }
        return pa_verify_password($password, (string)$row['password_hash']);
    }

    public function updateAdminCredentials(string $currUser, string $newUser, string $newPass): array
    {
        if (strlen(trim($newPass)) < 6) {
            return [false, 'كلمة مرور المدير يجب ألا تقل عن 6 أحرف.'];
        }
        $stmt = $this->pdo->prepare('UPDATE admins SET username = ?, password_hash = ? WHERE LOWER(username) = LOWER(?)');
        $stmt->execute([trim($newUser), pa_hash_password(trim($newPass)), trim($currUser)]);
        return [true, 'تم تحديث بيانات دخول المدير بنجاح.'];
    }

    public function getSettings(): array
    {
        $out = self::DEFAULT_SETTINGS;
        foreach ($this->pdo->query('SELECT setting_key, setting_val FROM site_settings') as $row) {
            if (!str_starts_with((string)$row['setting_key'], '_')) {
                $out[$row['setting_key']] = (string)$row['setting_val'];
            }
        }
        return $out;
    }

    public function updateSettings(array $updates): array
    {
        $sel = $this->pdo->prepare('SELECT COUNT(*) FROM site_settings WHERE setting_key = ?');
        $upd = $this->pdo->prepare('UPDATE site_settings SET setting_val = ? WHERE setting_key = ?');
        $ins = $this->pdo->prepare('INSERT INTO site_settings (setting_key, setting_val) VALUES (?, ?)');

        foreach ($updates as $k => $v) {
            if (!array_key_exists($k, self::DEFAULT_SETTINGS)) {
                continue;
            }
            $valStr = trim((string)$v);
            $sel->execute([$k]);
            if ((int)$sel->fetchColumn() > 0) {
                $upd->execute([$valStr, $k]);
            } else {
                $ins->execute([$k, $valStr]);
            }
        }
        return $this->getSettings();
    }

    // ------------------------------------------------------------------
    // Security Logs & Hardware Ban List
    // ------------------------------------------------------------------
    public function logSecurityEvent(
        string $eventType,
        string $severity,
        string $details,
        string $username = '',
        string $hwid = '',
        string $ip = '',
        string $actionTaken = ''
    ): void {
        $stmt = $this->pdo->prepare(
            'INSERT INTO security_logs (created_at, username, hwid, ip_address, event_type, severity, details, action_taken)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
        );
        $stmt->execute([$this->utcNowStr(), $username, $hwid, $ip, $eventType, $severity, $details, $actionTaken]);
    }

    public function listSecurityLogs(int $limit = 150): array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM security_logs ORDER BY id DESC LIMIT ' . max(1, (int)$limit));
        $stmt->execute();
        return $stmt->fetchAll();
    }

    public function clearSecurityLogs(): void
    {
        $this->pdo->exec('DELETE FROM security_logs');
    }

    public function isDeviceBanned(string $hwid): ?array
    {
        $clean = strtoupper(trim($hwid));
        if ($clean === '') {
            return null;
        }
        $stmt = $this->pdo->prepare('SELECT * FROM banned_devices WHERE UPPER(hwid) = ?');
        $stmt->execute([$clean]);
        $row = $stmt->fetch();
        return $row ?: null;
    }

    public function banDevice(string $hwid, string $reason, string $relatedUser = ''): void
    {
        $clean = strtoupper(trim($hwid));
        if ($clean === '') {
            return;
        }
        $existing = $this->isDeviceBanned($clean);
        if ($existing) {
            $stmt = $this->pdo->prepare('UPDATE banned_devices SET reason = ?, related_username = ?, banned_at = ? WHERE UPPER(hwid) = ?');
            $stmt->execute([$reason, $relatedUser, $this->utcNowStr(), $clean]);
        } else {
            $stmt = $this->pdo->prepare('INSERT INTO banned_devices (hwid, reason, related_username, banned_at) VALUES (?, ?, ?, ?)');
            $stmt->execute([$clean, $reason, $relatedUser, $this->utcNowStr()]);
        }
    }

    public function unbanDevice(string $hwid): void
    {
        $stmt = $this->pdo->prepare('DELETE FROM banned_devices WHERE UPPER(hwid) = ?');
        $stmt->execute([strtoupper(trim($hwid))]);
    }

    public function listBannedDevices(): array
    {
        return $this->pdo->query('SELECT * FROM banned_devices ORDER BY banned_at DESC')->fetchAll();
    }

    // ------------------------------------------------------------------
    // Subscribers CRUD, Plans, Extensions & Device Binding
    // ------------------------------------------------------------------
    private function enrichSubscriber(array $row, int $nowTs): array
    {
        $expTs = strtotime((string)($row['expires_at'] ?? '') . ' UTC') ?: 0;
        $lastTs = !empty($row['last_seen_at']) ? (strtotime((string)$row['last_seen_at'] . ' UTC') ?: 0) : 0;

        $isExpired = ($expTs > 0 && $expTs < $nowTs);
        $remSec = $expTs > $nowTs ? ($expTs - $nowTs) : 0;
        $remDays = intdiv($remSec, 86400);
        $remHours = intdiv($remSec % 86400, 3600);

        $isOnline = (
            $lastTs > 0
            && ($nowTs - $lastTs) <= 95
            && !empty($row['active_session_id'])
            && ($row['status'] ?? '') === 'active'
            && !$isExpired
        );

        $planCode = (string)($row['plan_type'] ?? 'monthly');
        $planInfo = self::PLAN_DEFS[$planCode] ?? self::PLAN_DEFS['custom'];

        $effStatus = (string)($row['status'] ?? 'active');
        if ($effStatus === 'active' && $isExpired) {
            $effStatus = 'expired';
        }

        unset($row['password_hash']);
        $row['id'] = (int)$row['id'];
        $row['max_devices'] = (int)$row['max_devices'];
        $row['total_logins'] = (int)$row['total_logins'];
        $row['tamper_strikes'] = (int)$row['tamper_strikes'];
        $row['plan_label_ar'] = $planInfo['label_ar'];
        $row['is_expired'] = $isExpired;
        $row['effective_status'] = $effStatus;
        $row['remaining_days'] = $remDays;
        $row['remaining_hours'] = $remHours;
        $row['remaining_seconds'] = $remSec;
        $row['is_online'] = $isOnline;
        return $row;
    }

    public function listSubscribers(): array
    {
        $nowTs = time();
        $rows = $this->pdo->query('SELECT * FROM subscribers ORDER BY id DESC')->fetchAll();
        $devStmt = $this->pdo->prepare(
            'SELECT hwid, hostname, os_info, last_seen_at, last_ip FROM subscriber_devices WHERE subscriber_id = ? ORDER BY last_seen_at DESC'
        );
        $out = [];
        foreach ($rows as $r) {
            $d = $this->enrichSubscriber($r, $nowTs);
            $devStmt->execute([$r['id']]);
            $d['devices'] = $devStmt->fetchAll();
            $out[] = $d;
        }
        return $out;
    }

    public function getSubscriberById(int $subId): ?array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $row = $stmt->fetch();
        if (!$row) {
            return null;
        }
        $d = $this->enrichSubscriber($row, time());
        $devStmt = $this->pdo->prepare(
            'SELECT hwid, hostname, os_info, last_seen_at, last_ip FROM subscriber_devices WHERE subscriber_id = ?'
        );
        $devStmt->execute([$subId]);
        $d['devices'] = $devStmt->fetchAll();
        return $d;
    }

    public function createSubscriber(array $p): array
    {
        $fullName = trim((string)($p['full_name'] ?? ''));
        if ($fullName === '') {
            return [false, 'يرجى إدخال اسم المشترك.', null];
        }
        $username = trim((string)($p['username'] ?? ''));
        if ($username === '') {
            $username = 'user_' . bin2hex(random_bytes(3));
        }
        $password = trim((string)($p['password'] ?? ''));
        if ($password === '') {
            $password = strtoupper(bin2hex(random_bytes(3)));
        }

        // Check duplicate username
        $chk = $this->pdo->prepare('SELECT COUNT(*) FROM subscribers WHERE LOWER(username) = LOWER(?)');
        $chk->execute([$username]);
        if ((int)$chk->fetchColumn() > 0) {
            return [false, "اسم المستخدم '{$username}' مستخدم بالفعل لمشترك آخر.", null];
        }

        $planType = trim((string)($p['plan_type'] ?? 'trial_4d'));
        if (!isset(self::PLAN_DEFS[$planType])) {
            $planType = 'custom';
        }
        $settings = $this->getSettings();
        if ($planType === 'trial_4d') {
            $days = max(1, (int)($p['custom_days'] ?? $settings['trial_days'] ?? 4));
        } elseif ($planType === 'monthly') {
            $days = 30;
        } elseif ($planType === 'yearly') {
            $days = 365;
        } else {
            $days = max(1, (int)($p['custom_days'] ?? 30));
        }

        $nowTs = time();
        $startsAt = gmdate('Y-m-d H:i:s', $nowTs);
        $expiresAt = gmdate('Y-m-d H:i:s', $nowTs + ($days * 86400));
        $maxDevices = max(1, (int)($p['max_devices'] ?? 1));

        $stmt = $this->pdo->prepare(
            'INSERT INTO subscribers (
                username, password_hash, password_plain, full_name, business_name,
                phone, national_id_or_code, city, notes, plan_type,
                starts_at, expires_at, status, ban_reason, max_devices, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
        );
        $stmt->execute([
            $username,
            pa_hash_password($password),
            $password,
            $fullName,
            trim((string)($p['business_name'] ?? '')),
            trim((string)($p['phone'] ?? '')),
            trim((string)($p['national_id_or_code'] ?? '')),
            trim((string)($p['city'] ?? '')),
            trim((string)($p['notes'] ?? '')),
            $planType,
            $startsAt,
            $expiresAt,
            'active',
            '',
            $maxDevices,
            $startsAt,
        ]);

        $subId = (int)$this->pdo->lastInsertId();
        $created = $this->getSubscriberById($subId);
        $this->logSecurityEvent(
            'SUBSCRIBER_CREATED',
            'info',
            "إنشاء حساب جديد (" . self::PLAN_DEFS[$planType]['label_ar'] . " - {$days} يوم) باسم: {$fullName}",
            $username,
            '',
            pa_client_ip(),
            'تفعيل الحساب'
        );
        return [true, 'تم إنشاء حساب المشترك بنجاح!', $created];
    }

    public function updateSubscriber(int $subId, array $p): array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $ex = $stmt->fetch();
        if (!$ex) {
            return [false, 'المشترك غير موجود.', null];
        }

        $newPass = trim((string)($p['new_password'] ?? ''));
        $pwHash = $newPass !== '' ? pa_hash_password($newPass) : $ex['password_hash'];
        $pwPlain = $newPass !== '' ? $newPass : $ex['password_plain'];

        $upd = $this->pdo->prepare(
            'UPDATE subscribers SET
                full_name = ?, business_name = ?, phone = ?, national_id_or_code = ?,
                city = ?, notes = ?, max_devices = ?, plan_type = ?, expires_at = ?,
                password_hash = ?, password_plain = ?
             WHERE id = ?'
        );
        $upd->execute([
            trim((string)($p['full_name'] ?? $ex['full_name'])),
            trim((string)($p['business_name'] ?? $ex['business_name'])),
            trim((string)($p['phone'] ?? $ex['phone'])),
            trim((string)($p['national_id_or_code'] ?? $ex['national_id_or_code'])),
            trim((string)($p['city'] ?? $ex['city'])),
            trim((string)($p['notes'] ?? $ex['notes'])),
            max(1, (int)($p['max_devices'] ?? $ex['max_devices'])),
            trim((string)($p['plan_type'] ?? $ex['plan_type'])),
            trim((string)($p['expires_at'] ?? $ex['expires_at'])),
            $pwHash,
            $pwPlain,
            $subId,
        ]);

        return [true, 'تم حفظ تعديلات المشترك بنجاح.', $this->getSubscriberById($subId)];
    }

    public function extendSubscription(int $subId, string $planType, ?int $customDays = null): array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $row = $stmt->fetch();
        if (!$row) {
            return [false, 'المشترك غير موجود.', null];
        }

        if ($planType === 'trial_4d') {
            $days = $customDays ?: 4;
        } elseif ($planType === 'monthly') {
            $days = $customDays ?: 30;
        } elseif ($planType === 'yearly') {
            $days = $customDays ?: 365;
        } else {
            $days = max(1, (int)($customDays ?: 30));
        }

        $nowTs = time();
        $currExpTs = strtotime((string)$row['expires_at'] . ' UTC') ?: 0;
        $baseTs = ($currExpTs > $nowTs) ? $currExpTs : $nowTs;
        $newExp = gmdate('Y-m-d H:i:s', $baseTs + ($days * 86400));
        $newStatus = ($row['status'] !== 'banned') ? 'active' : 'banned';

        $upd = $this->pdo->prepare('UPDATE subscribers SET plan_type = ?, expires_at = ?, status = ? WHERE id = ?');
        $upd->execute([$planType, $newExp, $newStatus, $subId]);

        $this->logSecurityEvent(
            'SUBSCRIPTION_EXTENDED',
            'info',
            "تمديد الاشتراك +{$days} يوم حتى {$newExp}",
            (string)$row['username'],
            '',
            pa_client_ip(),
            'تمديد الصلاحية'
        );
        return [true, "تم تمديد الاشتراك ({$days} يوم) بنجاح!", $this->getSubscriberById($subId)];
    }

    public function setBanState(int $subId, bool $banned, string $reason = '', bool $banHardware = false): array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $row = $stmt->fetch();
        if (!$row) {
            return [false, 'المشترك غير موجود.'];
        }

        $devStmt = $this->pdo->prepare('SELECT hwid FROM subscriber_devices WHERE subscriber_id = ?');
        $devStmt->execute([$subId]);
        $devs = $devStmt->fetchAll();

        if ($banned) {
            $banMsg = trim($reason) !== '' ? trim($reason) : 'تم إيقاف الحساب بواسطة الإدارة لمخالفة شروط الاستخدام.';
            $upd = $this->pdo->prepare("UPDATE subscribers SET status = 'banned', ban_reason = ?, active_session_id = '' WHERE id = ?");
            $upd->execute([$banMsg, $subId]);
            if ($banHardware) {
                if (!empty($row['bound_hwid'])) {
                    $this->banDevice((string)$row['bound_hwid'], $banMsg, (string)$row['username']);
                }
                foreach ($devs as $dv) {
                    $this->banDevice((string)$dv['hwid'], $banMsg, (string)$row['username']);
                }
            }
        } else {
            $upd = $this->pdo->prepare("UPDATE subscribers SET status = 'active', ban_reason = '', tamper_strikes = 0 WHERE id = ?");
            $upd->execute([$subId]);
            if (!empty($row['bound_hwid'])) {
                $this->unbanDevice((string)$row['bound_hwid']);
            }
            foreach ($devs as $dv) {
                $this->unbanDevice((string)$dv['hwid']);
            }
        }

        $this->logSecurityEvent(
            $banned ? 'ADMIN_BAN' : 'ADMIN_UNBAN',
            $banned ? 'critical' : 'info',
            $reason !== '' ? $reason : ($banned ? 'حظر إداري' : 'فك الحظر الإداري'),
            (string)$row['username'],
            (string)($row['bound_hwid'] ?? ''),
            pa_client_ip(),
            $banned ? ('حظر الحساب' . ($banHardware ? ' والجهاز' : '')) : 'إعادة التفعيل'
        );
        return [true, $banned ? 'تم حظر المشترك وقطع جلسته فوراً.' : 'تم فك الحظر وإعادة تفعيل المشترك.'];
    }

    public function resetBoundDevices(int $subId): array
    {
        $stmt = $this->pdo->prepare('SELECT username FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $row = $stmt->fetch();
        if (!$row) {
            return [false, 'المشترك غير موجود.'];
        }
        $this->pdo->prepare(
            "UPDATE subscribers SET bound_hwid = '', bound_hostname = '', bound_os = '', active_session_id = '', tamper_strikes = 0 WHERE id = ?"
        )->execute([$subId]);
        $this->pdo->prepare('DELETE FROM subscriber_devices WHERE subscriber_id = ?')->execute([$subId]);

        $this->logSecurityEvent(
            'DEVICE_RESET',
            'info',
            'تم فك ربط الأجهزة القديمة للسماح للمشترك بالدخول من جهاز جديد',
            (string)$row['username'],
            '',
            pa_client_ip(),
            'تصفير بصمة الجهاز'
        );
        return [true, 'تم فك ربط الأجهزة القديمة للمشترك بنجاح.'];
    }

    public function deleteSubscriber(int $subId): array
    {
        $this->pdo->prepare('DELETE FROM subscriber_devices WHERE subscriber_id = ?')->execute([$subId]);
        $this->pdo->prepare('DELETE FROM subscribers WHERE id = ?')->execute([$subId]);
        return [true, 'تم حذف حساب المشترك.'];
    }

    public function dashboardStats(): array
    {
        $subs = $this->listSubscribers();
        $total = count($subs);
        $active = 0;
        $trials = 0;
        $expired = 0;
        $banned = 0;
        $online = 0;

        foreach ($subs as $s) {
            if ($s['effective_status'] === 'active') {
                $active++;
                if ($s['plan_type'] === 'trial_4d') {
                    $trials++;
                }
            } elseif ($s['effective_status'] === 'expired') {
                $expired++;
            }
            if ($s['status'] === 'banned') {
                $banned++;
            }
            if (!empty($s['is_online'])) {
                $online++;
            }
        }

        $tamperCnt = (int)$this->pdo->query(
            "SELECT COUNT(*) FROM security_logs WHERE severity IN ('warning', 'critical')"
        )->fetchColumn();
        $hwBans = (int)$this->pdo->query('SELECT COUNT(*) FROM banned_devices')->fetchColumn();

        return [
            'total_subscribers'    => $total,
            'active_subscribers'   => $active,
            'active_trials'        => $trials,
            'expired_subscribers'  => $expired,
            'banned_subscribers'   => $banned,
            'online_now'           => $online,
            'tamper_alerts'        => $tamperCnt,
            'banned_devices_count' => $hwBans,
        ];
    }

    // ------------------------------------------------------------------
    // Desktop Client Authentication, Heartbeat & Auto-Ban Anti-Tamper
    // ------------------------------------------------------------------
    private function recordTamperStrike(
        array $subRow,
        string $hwid,
        string $ip,
        string $eventType,
        string $details,
        bool $immediateCritical = false
    ): array {
        $settings = $this->getSettings();
        $autoBan = (($settings['auto_ban_on_tamper'] ?? '1') === '1');
        $maxStrikes = max(1, (int)($settings['max_tamper_strikes'] ?? 2));
        $newStrikes = (int)$subRow['tamper_strikes'] + 1;

        $shouldBan = $autoBan && ($immediateCritical || $newStrikes >= $maxStrikes);
        if ($shouldBan) {
            $banReason = 'حظر تلقائي بسبب اكتشاف تلاعب: ' . $details;
            $this->pdo->prepare(
                "UPDATE subscribers SET status = 'banned', ban_reason = ?, tamper_strikes = ?, active_session_id = '' WHERE id = ?"
            )->execute([$banReason, $newStrikes, $subRow['id']]);
        } else {
            $this->pdo->prepare('UPDATE subscribers SET tamper_strikes = ? WHERE id = ?')
                ->execute([$newStrikes, $subRow['id']]);
        }

        $actionTxt = $shouldBan
            ? 'حظر الحساب تلقائياً وقطع الجلسة'
            : "حجب العملية وتسجيل مخالفة ({$newStrikes}/{$maxStrikes})";

        $this->logSecurityEvent(
            $eventType,
            $shouldBan ? 'critical' : 'warning',
            $details,
            (string)$subRow['username'],
            $hwid,
            $ip,
            $actionTxt
        );

        if ($shouldBan) {
            return [true, "تم حظر الحساب تلقائياً لثبوت التلاعب ({$details}). يرجى التواصل مع الإدارة."];
        }
        return [false, "تنبيه أمني ({$details}) — تكرار التلاعب يؤدي لحظر الحساب تلقائياً!"];
    }

    public function authenticateClient(
        string $username,
        string $password,
        string $hwid,
        string $hostname,
        string $osInfo,
        int $clientUtcTs,
        string $ip
    ): array {
        $cleanUser = trim($username);
        $cleanHwid = strtoupper(trim($hwid));

        if ($cleanUser === '' || $password === '') {
            return [false, 'invalid_credentials', 'يرجى إدخال اسم المستخدم وكلمة المرور.', null];
        }
        if (strlen($cleanHwid) < 8) {
            return [false, 'invalid_device', 'تعذر التحقق من بصمة الجهاز الأمنية.', null];
        }

        // 1. Hardware Blacklist
        $hwBan = $this->isDeviceBanned($cleanHwid);
        if ($hwBan) {
            $this->logSecurityEvent(
                'BANNED_DEVICE_ATTEMPT',
                'critical',
                "محاولة دخول من جهاز محظور مسبقاً ({$hwBan['reason']})",
                $cleanUser,
                $cleanHwid,
                $ip,
                'رفض الدخول'
            );
            return [false, 'device_banned', "هذا الجهاز محظور من استخدام النظام ({$hwBan['reason']}). تواصل مع الدعم الفني.", null];
        }

        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE LOWER(username) = LOWER(?)');
        $stmt->execute([$cleanUser]);
        $row = $stmt->fetch();

        if (!$row || !pa_verify_password($password, (string)$row['password_hash'])) {
            $this->logSecurityEvent(
                'LOGIN_FAILED',
                'info',
                'بيانات دخول غير صحيحة (اسم المستخدم أو كلمة المرور)',
                $cleanUser,
                $cleanHwid,
                $ip,
                'رفض الدخول'
            );
            return [false, 'invalid_credentials', 'اسم المستخدم أو كلمة المرور غير صحيحة.', null];
        }

        if ($row['status'] === 'banned') {
            $r = $row['ban_reason'] ?: 'يرجى مراجعة الإدارة';
            return [false, 'banned', "تم حظر هذا الحساب: {$r}.", null];
        }
        if ($row['status'] !== 'active') {
            return [false, 'suspended', 'هذا الحساب موقوف مؤقتاً. تواصل مع الدعم الفني لتفعيله.', null];
        }

        // 2. Clock Skew Check
        $nowTs = time();
        $settings = $this->getSettings();
        $maxSkewSec = max(300, ((int)($settings['clock_skew_max_minutes'] ?? 20)) * 60);
        if ($clientUtcTs > 0 && abs($nowTs - $clientUtcTs) > $maxSkewSec) {
            [, $msg] = $this->recordTamperStrike(
                $row,
                $cleanHwid,
                $ip,
                'CLOCK_TAMPERING',
                'تلاعب بتاريخ وساعة الويندوز لتجاوز مدة الاشتراك',
                false
            );
            return [false, 'clock_tamper', $msg, null];
        }

        // 3. Subscription Expiry Check
        $expTs = strtotime((string)$row['expires_at'] . ' UTC') ?: 0;
        if ($expTs > 0 && $expTs < $nowTs) {
            $pLabel = (self::PLAN_DEFS[$row['plan_type']] ?? self::PLAN_DEFS['custom'])['label_ar'];
            $dOnly = substr((string)$row['expires_at'], 0, 10);
            return [false, 'expired', "انتهت صلاحية اشتراكك ({$pLabel}) بتاريخ {$dOnly}. تواصل معنا للتجديد الفوري!", null];
        }

        // 4. Device Binding / Sharing Check
        $devStmt = $this->pdo->prepare('SELECT hwid FROM subscriber_devices WHERE subscriber_id = ?');
        $devStmt->execute([$row['id']]);
        $knownHwids = [];
        foreach ($devStmt->fetchAll() as $dv) {
            $knownHwids[strtoupper((string)$dv['hwid'])] = true;
        }

        if (!isset($knownHwids[$cleanHwid]) && count($knownHwids) >= (int)$row['max_devices']) {
            [, $msg] = $this->recordTamperStrike(
                $row,
                $cleanHwid,
                $ip,
                'UNAUTHORIZED_DEVICE_SHARING',
                "محاولة فتح الحساب على جهاز غير مصرح ({$hostname} / {$cleanHwid}) تجاوز الحد ({$row['max_devices']})",
                false
            );
            return [false, 'device_mismatch', $msg, null];
        }

        // 5. Issue fresh active session & record device
        $sessionId = bin2hex(random_bytes(16));
        $nowStr = gmdate('Y-m-d H:i:s', $nowTs);

        if (isset($knownHwids[$cleanHwid])) {
            $this->pdo->prepare(
                'UPDATE subscriber_devices SET hostname = ?, os_info = ?, last_seen_at = ?, last_ip = ? WHERE subscriber_id = ? AND UPPER(hwid) = ?'
            )->execute([$hostname, $osInfo, $nowStr, $ip, $row['id'], $cleanHwid]);
        } else {
            $this->pdo->prepare(
                'INSERT INTO subscriber_devices (subscriber_id, hwid, hostname, os_info, first_seen_at, last_seen_at, last_ip) VALUES (?, ?, ?, ?, ?, ?, ?)'
            )->execute([$row['id'], $cleanHwid, $hostname, $osInfo, $nowStr, $nowStr, $ip]);
        }

        $boundHwid = !empty($row['bound_hwid']) ? $row['bound_hwid'] : $cleanHwid;
        $this->pdo->prepare(
            'UPDATE subscribers SET bound_hwid = ?, bound_hostname = ?, bound_os = ?, active_session_id = ?, last_seen_at = ?, last_ip = ?, total_logins = total_logins + 1 WHERE id = ?'
        )->execute([$boundHwid, $hostname, $osInfo, $sessionId, $nowStr, $ip, $row['id']]);

        $this->logSecurityEvent(
            'CLIENT_LOGIN_OK',
            'info',
            "تسجيل دخول ناجح من الجهاز ({$hostname})",
            (string)$row['username'],
            $cleanHwid,
            $ip,
            'السماح بالدخول'
        );

        $profile = $this->getSubscriberById((int)$row['id']);
        return [
            true,
            'ok',
            "مرحباً {$row['full_name']}! تم التحقق من الاشتراك بنجاح.",
            ['subscriber' => $profile, 'session_id' => $sessionId],
        ];
    }

    public function verifyClientHeartbeat(
        int $subId,
        string $sessionId,
        string $hwid,
        int $clientUtcTs,
        string $ip
    ): array {
        $cleanHwid = strtoupper(trim($hwid));
        $hwBan = $this->isDeviceBanned($cleanHwid);
        if ($hwBan) {
            return [false, 'device_banned', "تم حظر هذا الجهاز من الإدارة: {$hwBan['reason']}", null];
        }

        $stmt = $this->pdo->prepare('SELECT * FROM subscribers WHERE id = ?');
        $stmt->execute([$subId]);
        $row = $stmt->fetch();
        if (!$row) {
            return [false, 'deleted', 'لم يعد هذا الحساب موجوداً على الخادم.', null];
        }
        if ($row['status'] === 'banned') {
            $r = $row['ban_reason'] ?: 'مخالفة شروط الاستخدام';
            return [false, 'banned', "تم حظر الحساب من الإدارة: {$r}", null];
        }
        if ($row['status'] !== 'active') {
            return [false, 'suspended', 'تم إيقاف الحساب مؤقتاً بواسطة الإدارة.', null];
        }

        $nowTs = time();
        $expTs = strtotime((string)$row['expires_at'] . ' UTC') ?: 0;
        if ($expTs > 0 && $expTs < $nowTs) {
            return [false, 'expired', 'انتهت مدة اشتراكك الآن. يرجى التواصل مع الإدارة لتجديد الباقة.', null];
        }

        $settings = $this->getSettings();
        $maxSkewSec = max(300, ((int)($settings['clock_skew_max_minutes'] ?? 20)) * 60);
        if ($clientUtcTs > 0 && abs($nowTs - $clientUtcTs) > $maxSkewSec) {
            [, $msg] = $this->recordTamperStrike(
                $row,
                $cleanHwid,
                $ip,
                'CLOCK_TAMPERING_RUNTIME',
                'تغيير ساعة الجهاز أثناء تشغيل البرنامج',
                true
            );
            return [false, 'clock_tamper', $msg, null];
        }

        $devChk = $this->pdo->prepare('SELECT COUNT(*) FROM subscriber_devices WHERE subscriber_id = ? AND UPPER(hwid) = ?');
        $devChk->execute([$subId, $cleanHwid]);
        if ((int)$devChk->fetchColumn() === 0) {
            [, $msg] = $this->recordTamperStrike(
                $row,
                $cleanHwid,
                $ip,
                'TOKEN_DEVICE_SPOOF',
                'محاولة استخدام جلسة الدخول على جهاز مختلف بدون تصريح',
                true
            );
            return [false, 'tamper_banned', $msg, null];
        }

        if (empty($row['active_session_id']) || !hash_equals((string)$row['active_session_id'], $sessionId)) {
            return [false, 'session_replaced', 'تم إنهاء هذه الجلسة (لتسجيل دخول جديد أو تحديث إداري). أعد تسجيل الدخول.', null];
        }

        $nowStr = gmdate('Y-m-d H:i:s', $nowTs);
        $this->pdo->prepare('UPDATE subscribers SET last_seen_at = ?, last_ip = ? WHERE id = ?')
            ->execute([$nowStr, $ip, $subId]);
        $this->pdo->prepare('UPDATE subscriber_devices SET last_seen_at = ?, last_ip = ? WHERE subscriber_id = ? AND UPPER(hwid) = ?')
            ->execute([$nowStr, $ip, $subId, $cleanHwid]);

        return [true, 'ok', 'متصل ونشط', $this->getSubscriberById($subId)];
    }

    // ------------------------------------------------------------------
    // App Releases & Auto-Update Management
    // ------------------------------------------------------------------
    public static function normalizeVersion(string $version): string
    {
        return ltrim(trim($version), "vV \t\n\r\0\x0B");
    }

    public static function normalizeDownloadUrl(string $url): string
    {
        $trimmed = trim($url);
        if ($trimmed === '') {
            return '';
        }

        // Convert Google Drive share links to direct download links
        if (preg_match('#^https?://drive\.google\.com/file/d/([A-Za-z0-9_-]+)#i', $trimmed, $m)) {
            return 'https://drive.usercontent.google.com/download?id=' . $m[1] . '&export=download&confirm=t';
        }
        if (preg_match('#^https?://drive\.google\.com/(?:open|uc)\?.*?\bid=([A-Za-z0-9_-]+)#i', $trimmed, $m)) {
            return 'https://drive.usercontent.google.com/download?id=' . $m[1] . '&export=download&confirm=t';
        }

        // Convert Dropbox dl=0 links to dl=1
        if (preg_match('#^https?://(?:www\.)?dropbox\.com/#i', $trimmed)) {
            if (preg_match('#([?&])dl=0(&|$)#i', $trimmed)) {
                $trimmed = (string)preg_replace('#([?&])dl=0(&|$)#i', '$1dl=1$2', $trimmed);
            }
        }

        return $trimmed;
    }

    public function resolveLocalReleasePath(string $localFile): ?string
    {
        $clean = trim($localFile);
        if ($clean === '') {
            return null;
        }

        if (str_starts_with($clean, 'storage:')) {
            $baseDir = realpath(__DIR__ . '/../storage/updates');
            $fname = basename(substr($clean, 8));
        } elseif (str_starts_with($clean, 'ftp:')) {
            $baseDir = realpath(__DIR__ . '/../updates');
            $fname = basename(substr($clean, 4));
        } else {
            return null;
        }

        if ($baseDir === false || $fname === '' || $fname === '.' || $fname === '..') {
            return null;
        }

        $candidate = realpath($baseDir . DIRECTORY_SEPARATOR . $fname);
        if ($candidate === false || !is_file($candidate)) {
            return null;
        }

        $basePrefix = rtrim($baseDir, DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR;
        if (!str_starts_with($candidate, $basePrefix)) {
            return null;
        }

        return $candidate;
    }

    private function enrichRelease(array $row): array
    {
        $localFile = (string)($row['local_file'] ?? '');
        $sourceType = 'url';
        if (str_starts_with($localFile, 'storage:')) {
            $sourceType = 'upload';
        } elseif (str_starts_with($localFile, 'ftp:')) {
            $sourceType = 'ftp';
        } elseif ($localFile !== '' && $this->resolveLocalReleasePath('storage:' . $localFile) !== null) {
            $sourceType = 'upload';
        }

        $row['id'] = (int)$row['id'];
        $row['file_size_bytes'] = (int)($row['file_size_bytes'] ?? 0);
        $row['downloads_count'] = (int)($row['downloads_count'] ?? 0);
        $row['is_mandatory'] = ((int)($row['is_mandatory'] ?? 0)) === 1;
        $row['is_active'] = ((int)($row['is_active'] ?? 1)) === 1;
        $row['version'] = self::normalizeVersion((string)($row['version'] ?? ''));
        $row['title'] = (string)($row['title'] ?? '');
        $row['release_notes'] = (string)($row['release_notes'] ?? '');
        $row['download_url'] = (string)($row['download_url'] ?? '');
        $row['local_file'] = $localFile;
        $row['sha256'] = strtolower((string)($row['sha256'] ?? ''));
        $row['min_supported_version'] = self::normalizeVersion((string)($row['min_supported_version'] ?? ''));
        $row['published_at'] = (string)($row['published_at'] ?? '');
        $row['source_type'] = $sourceType;
        return $row;
    }

    public function listReleases(bool $activeOnly = false): array
    {
        $sql = $activeOnly
            ? 'SELECT * FROM app_releases WHERE is_active = 1 ORDER BY id DESC'
            : 'SELECT * FROM app_releases ORDER BY id DESC';
        $rows = $this->pdo->query($sql)->fetchAll();
        return array_map(fn(array $r): array => $this->enrichRelease($r), $rows);
    }

    public function getReleaseById(int $id): ?array
    {
        $stmt = $this->pdo->prepare('SELECT * FROM app_releases WHERE id = ?');
        $stmt->execute([$id]);
        $row = $stmt->fetch();
        return $row ? $this->enrichRelease($row) : null;
    }

    public function getLatestActiveRelease(): ?array
    {
        $active = $this->listReleases(true);
        if (!$active) {
            return null;
        }
        usort($active, static function (array $a, array $b): int {
            $cmp = version_compare($b['version'], $a['version']);
            if ($cmp !== 0) {
                return $cmp;
            }
            return $b['id'] <=> $a['id'];
        });
        return $active[0];
    }

    public function createRelease(array $p): array
    {
        $version = self::normalizeVersion((string)($p['version'] ?? ''));
        if ($version === '' || !preg_match('/^[0-9][0-9A-Za-z._-]{0,38}$/', $version)) {
            return [false, 'يرجى إدخال رقم إصدار صحيح (مثال: 2.1.0).', null];
        }

        $localFile = trim((string)($p['local_file'] ?? ''));
        $downloadUrl = self::normalizeDownloadUrl((string)($p['download_url'] ?? ''));

        if ($localFile === '' && $downloadUrl === '') {
            return [false, 'يرجى تحديد رابط تحميل مباشر أو رفع ملف التحديث.', null];
        }
        if ($localFile === '' && !preg_match('#^https?://#i', $downloadUrl)) {
            return [false, 'رابط التحميل يجب أن يبدأ بـ http:// أو https://.', null];
        }

        $fileSize = max(0, (int)($p['file_size_bytes'] ?? 0));
        $sha256 = strtolower(trim((string)($p['sha256'] ?? '')));

        if ($localFile !== '') {
            $resolved = $this->resolveLocalReleasePath($localFile);
            if ($resolved === null) {
                return [false, 'الملف المحلي المحدد غير موجود على الخادم.', null];
            }
            if ($fileSize === 0) {
                $fileSize = (int)(@filesize($resolved) ?: 0);
            }
            if ($sha256 === '') {
                $sha256 = (string)(@hash_file('sha256', $resolved) ?: '');
            }
        }

        if ($sha256 !== '' && !preg_match('/^[a-f0-9]{64}$/', $sha256)) {
            return [false, 'بصمة SHA-256 غير صالحة (يجب أن تكون 64 حرفاً ست عشرياً أو اتركها فارغة).', null];
        }

        $title = trim((string)($p['title'] ?? ''));
        $notes = trim((string)($p['release_notes'] ?? ''));
        $isMandatory = !empty($p['is_mandatory']) ? 1 : 0;
        $isActive = array_key_exists('is_active', $p) ? (!empty($p['is_active']) ? 1 : 0) : 1;
        $minVer = self::normalizeVersion((string)($p['min_supported_version'] ?? ''));
        $nowStr = $this->utcNowStr();

        $stmt = $this->pdo->prepare(
            'INSERT INTO app_releases (
                version, title, release_notes, download_url, local_file,
                file_size_bytes, sha256, is_mandatory, is_active,
                min_supported_version, downloads_count, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)'
        );
        $stmt->execute([
            $version,
            $title,
            $notes,
            $downloadUrl,
            $localFile,
            $fileSize,
            $sha256,
            $isMandatory,
            $isActive,
            $minVer,
            $nowStr,
        ]);

        $relId = (int)$this->pdo->lastInsertId();
        $created = $this->getReleaseById($relId);
        $this->logSecurityEvent(
            'RELEASE_PUBLISHED',
            'info',
            "نشر إصدار جديد v{$version}" . ($isMandatory ? ' (تحديث إجباري)' : ''),
            'admin',
            '',
            pa_client_ip(),
            $isActive ? 'متاح للتحديث' : 'محفوظ كمسودة'
        );
        return [true, "تم نشر الإصدار v{$version} بنجاح!", $created];
    }

    public function updateRelease(int $id, array $p): array
    {
        $ex = $this->getReleaseById($id);
        if (!$ex) {
            return [false, 'الإصدار غير موجود.', null];
        }

        $version = array_key_exists('version', $p)
            ? self::normalizeVersion((string)$p['version'])
            : $ex['version'];
        if ($version === '' || !preg_match('/^[0-9][0-9A-Za-z._-]{0,38}$/', $version)) {
            return [false, 'رقم الإصدار غير صالح.', null];
        }

        $localFile = array_key_exists('local_file', $p) ? trim((string)$p['local_file']) : $ex['local_file'];
        $downloadUrl = array_key_exists('download_url', $p)
            ? self::normalizeDownloadUrl((string)$p['download_url'])
            : $ex['download_url'];

        if ($localFile === '' && $downloadUrl === '') {
            return [false, 'يجب توفير رابط تحميل مباشر أو ملف مرفوع.', null];
        }
        if ($localFile === '' && !preg_match('#^https?://#i', $downloadUrl)) {
            return [false, 'رابط التحميل يجب أن يبدأ بـ http:// أو https://.', null];
        }

        $fileSize = array_key_exists('file_size_bytes', $p)
            ? max(0, (int)$p['file_size_bytes'])
            : $ex['file_size_bytes'];
        $sha256 = array_key_exists('sha256', $p)
            ? strtolower(trim((string)$p['sha256']))
            : $ex['sha256'];

        if ($localFile !== '' && $localFile !== $ex['local_file']) {
            $resolved = $this->resolveLocalReleasePath($localFile);
            if ($resolved === null) {
                return [false, 'الملف المحلي المحدد غير موجود على الخادم.', null];
            }
            if ($fileSize === 0 || !array_key_exists('file_size_bytes', $p)) {
                $fileSize = (int)(@filesize($resolved) ?: 0);
            }
            if ($sha256 === '' || !array_key_exists('sha256', $p)) {
                $sha256 = (string)(@hash_file('sha256', $resolved) ?: '');
            }
        }

        if ($sha256 !== '' && !preg_match('/^[a-f0-9]{64}$/', $sha256)) {
            return [false, 'بصمة SHA-256 غير صالحة.', null];
        }

        $title = array_key_exists('title', $p) ? trim((string)$p['title']) : $ex['title'];
        $notes = array_key_exists('release_notes', $p) ? trim((string)$p['release_notes']) : $ex['release_notes'];
        $isMandatory = array_key_exists('is_mandatory', $p) ? (!empty($p['is_mandatory']) ? 1 : 0) : ($ex['is_mandatory'] ? 1 : 0);
        $isActive = array_key_exists('is_active', $p) ? (!empty($p['is_active']) ? 1 : 0) : ($ex['is_active'] ? 1 : 0);
        $minVer = array_key_exists('min_supported_version', $p)
            ? self::normalizeVersion((string)$p['min_supported_version'])
            : $ex['min_supported_version'];

        $upd = $this->pdo->prepare(
            'UPDATE app_releases SET
                version = ?, title = ?, release_notes = ?, download_url = ?, local_file = ?,
                file_size_bytes = ?, sha256 = ?, is_mandatory = ?, is_active = ?, min_supported_version = ?
             WHERE id = ?'
        );
        $upd->execute([
            $version,
            $title,
            $notes,
            $downloadUrl,
            $localFile,
            $fileSize,
            $sha256,
            $isMandatory,
            $isActive,
            $minVer,
            $id,
        ]);

        return [true, "تم تحديث بيانات الإصدار v{$version} بنجاح.", $this->getReleaseById($id)];
    }

    public function toggleReleaseActive(int $id, ?bool $active = null): array
    {
        $ex = $this->getReleaseById($id);
        if (!$ex) {
            return [false, 'الإصدار غير موجود.', null];
        }
        $newState = $active === null ? (!$ex['is_active']) : $active;
        $this->pdo->prepare('UPDATE app_releases SET is_active = ? WHERE id = ?')
            ->execute([$newState ? 1 : 0, $id]);
        $msg = $newState
            ? "تم تفعيل ونشر الإصدار v{$ex['version']}."
            : "تم إيقاف الإصدار v{$ex['version']} مؤقتاً.";
        return [true, $msg, $this->getReleaseById($id)];
    }

    public function deleteRelease(int $id): array
    {
        $ex = $this->getReleaseById($id);
        if (!$ex) {
            return [false, 'الإصدار غير موجود.'];
        }
        $this->pdo->prepare('DELETE FROM app_releases WHERE id = ?')->execute([$id]);

        $localFile = (string)($ex['local_file'] ?? '');
        if (str_starts_with($localFile, 'storage:')) {
            $chk = $this->pdo->prepare('SELECT COUNT(*) FROM app_releases WHERE local_file = ?');
            $chk->execute([$localFile]);
            if ((int)$chk->fetchColumn() === 0) {
                $resolved = $this->resolveLocalReleasePath($localFile);
                if ($resolved !== null) {
                    @unlink($resolved);
                }
            }
        }
        return [true, "تم حذف الإصدار v{$ex['version']} بنجاح."];
    }

    public function incrementReleaseDownloads(int $id): void
    {
        $this->pdo->prepare('UPDATE app_releases SET downloads_count = downloads_count + 1 WHERE id = ?')
            ->execute([$id]);
    }

    public function checkUpdateForClient(string $currentVersion): array
    {
        $cleanCurrent = self::normalizeVersion($currentVersion);
        if ($cleanCurrent === '') {
            $cleanCurrent = '0.0.0';
        }
        $latest = $this->getLatestActiveRelease();
        if ($latest === null) {
            return [
                'ok'               => true,
                'current_version'  => $cleanCurrent,
                'update_available' => false,
                'force_update'     => false,
                'latest_release'   => null,
            ];
        }

        $updateAvailable = version_compare($latest['version'], $cleanCurrent, '>');
        $minVer = $latest['min_supported_version'];
        $belowMin = ($minVer !== '' && version_compare($cleanCurrent, $minVer, '<'));
        $forceUpdate = $updateAvailable && ($latest['is_mandatory'] || $belowMin);

        return [
            'ok'               => true,
            'current_version'  => $cleanCurrent,
            'update_available' => $updateAvailable,
            'force_update'     => $forceUpdate,
            'latest_release'   => $latest,
        ];
    }

    public function exportFullBackupArray(): array
    {
        return [
            'exported_at_utc'     => $this->utcNowStr(),
            'settings'            => $this->getSettings(),
            'subscribers'         => $this->pdo->query('SELECT * FROM subscribers ORDER BY id ASC')->fetchAll(),
            'subscriber_devices'  => $this->pdo->query('SELECT * FROM subscriber_devices ORDER BY id ASC')->fetchAll(),
            'banned_devices'      => $this->listBannedDevices(),
            'app_releases'        => $this->pdo->query('SELECT * FROM app_releases ORDER BY id ASC')->fetchAll(),
        ];
    }
}
