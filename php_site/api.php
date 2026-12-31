<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/db.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');

const PA_ADMIN_COOKIE = 'pa_admin_session';

function pa_json_out(array $payload, int $status = 200): never
{
    http_response_code($status);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function pa_read_json_body(): array
{
    $raw = (string)file_get_contents('php://input');
    if ($raw === '') {
        return $_POST ?: [];
    }
    $decoded = json_decode($raw, true);
    return is_array($decoded) ? $decoded : ($_POST ?: []);
}

function pa_resolve_route(): string
{
    if (!empty($_GET['route'])) {
        return trim((string)$_GET['route'], '/');
    }
    $uri = parse_url((string)($_SERVER['REQUEST_URI'] ?? ''), PHP_URL_PATH) ?: '';
    if (preg_match('#/api/v1/(.+)$#', $uri, $m)) {
        return trim($m[1], '/');
    }
    return '';
}

function pa_require_admin_user(): string
{
    $token = (string)($_COOKIE[PA_ADMIN_COOKIE] ?? '');
    if ($token === '') {
        $auth = (string)($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '');
        if (str_starts_with($auth, 'Bearer ')) {
            $token = trim(substr($auth, 7));
        }
    }
    [$payload, $err] = pa_verify_signed_token($token);
    if (!$payload || $err !== '' || ($payload['role'] ?? '') !== 'admin') {
        pa_json_out(['ok' => false, 'detail' => 'غير مصرح — يرجى تسجيل دخول المدير.'], 401);
    }
    return (string)($payload['username'] ?? 'admin');
}

function pa_set_admin_cookie(string $token, int $maxAge = 259200): void
{
    $secure = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off');
    setcookie(PA_ADMIN_COOKIE, $token, [
        'expires'  => time() + $maxAge,
        'path'     => '/',
        'secure'   => $secure,
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
}

function pa_contact_block(array $settings): array
{
    return [
        'whatsapp_number'    => $settings['whatsapp_number'] ?? '',
        'whatsapp_wa_digits' => pa_clean_wa_digits((string)($settings['whatsapp_number'] ?? '')),
        'support_phone'      => $settings['support_phone'] ?? '',
        'secondary_phone'    => $settings['secondary_phone'] ?? '',
        'payment_wallet'     => $settings['payment_wallet'] ?? '',
        'working_hours'      => $settings['working_hours'] ?? '',
        'announcement'       => $settings['announcement'] ?? '',
    ];
}

function pa_base_url(): string
{
    $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
        || ((string)($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https');
    $scheme = $https ? 'https' : 'http';
    $host = (string)($_SERVER['HTTP_HOST'] ?? $_SERVER['SERVER_NAME'] ?? '127.0.0.1');
    $scriptName = str_replace('\\', '/', (string)($_SERVER['SCRIPT_NAME'] ?? '/api.php'));
    $dir = rtrim(str_replace('\\', '/', dirname($scriptName)), '/');
    return $scheme . '://' . $host . ($dir === '.' ? '' : $dir);
}

function pa_format_release_for_client(array $rel): array
{
    $trackUrl = pa_base_url() . '/api.php?route=updates/download&id=' . (int)$rel['id'];
    $hasLocal = !empty($rel['local_file']);
    $directUrl = $hasLocal ? $trackUrl : (string)($rel['download_url'] ?? $trackUrl);
    $rel['track_download_url'] = $trackUrl;
    $rel['direct_url'] = $directUrl;
    $rel['download_url'] = $trackUrl;
    return $rel;
}

function pa_latest_update_summary(SubscriptionDB $db): ?array
{
    $latest = $db->getLatestActiveRelease();
    if ($latest === null) {
        return null;
    }
    return [
        'version'               => $latest['version'],
        'title'                 => $latest['title'],
        'is_mandatory'          => $latest['is_mandatory'],
        'min_supported_version' => $latest['min_supported_version'],
        'published_at'          => $latest['published_at'],
    ];
}

function pa_parse_ini_bytes(string $val): int
{
    $val = trim($val);
    if ($val === '') {
        return 0;
    }
    $last = strtolower($val[strlen($val) - 1]);
    $num = (float)$val;
    return match ($last) {
        'g' => (int)($num * 1024 * 1024 * 1024),
        'm' => (int)($num * 1024 * 1024),
        'k' => (int)($num * 1024),
        default => (int)$num,
    };
}

function pa_upload_limits(): array
{
    $upStr = (string)(ini_get('upload_max_filesize') ?: '2M');
    $postStr = (string)(ini_get('post_max_size') ?: '8M');
    $upBytes = pa_parse_ini_bytes($upStr);
    $postBytes = pa_parse_ini_bytes($postStr);
    $effective = ($upBytes > 0 && $postBytes > 0) ? min($upBytes, $postBytes) : max($upBytes, $postBytes);
    return [
        'upload_max_filesize' => $upStr,
        'post_max_size'       => $postStr,
        'effective_max_bytes' => $effective,
        'effective_max_mb'    => round($effective / (1024 * 1024), 1),
    ];
}

function pa_is_admin_logged_in(): bool
{
    $token = (string)($_COOKIE[PA_ADMIN_COOKIE] ?? '');
    if ($token === '') {
        $auth = (string)($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '');
        if (str_starts_with($auth, 'Bearer ')) {
            $token = trim(substr($auth, 7));
        }
    }
    [$payload, $err] = pa_verify_signed_token($token);
    return (bool)$payload && $err === '' && ($payload['role'] ?? '') === 'admin';
}

function pa_stream_local_file(string $filePath, string $downloadName): never
{
    $size = filesize($filePath);
    if ($size === false) {
        pa_json_out(['ok' => false, 'detail' => 'تعذر قراءة حجم ملف التحديث.'], 500);
    }

    while (ob_get_level() > 0) {
        @ob_end_clean();
    }
    @set_time_limit(0);

    $safeName = preg_replace('/[^A-Za-z0-9._-]/', '_', $downloadName) ?: 'PrintingAllPro_Update.exe';
    header_remove('Cache-Control');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="' . $safeName . '"');
    header('Accept-Ranges: bytes');
    header('Cache-Control: no-cache, must-revalidate');

    $start = 0;
    $end = $size - 1;
    $range = (string)($_SERVER['HTTP_RANGE'] ?? '');

    if ($range !== '' && preg_match('/bytes=(\d*)-(\d*)/i', $range, $m)) {
        if ($m[1] !== '') {
            $start = (int)$m[1];
        }
        if ($m[2] !== '') {
            $end = (int)$m[2];
        }
        if ($start > $end || $start >= $size) {
            http_response_code(416);
            header('Content-Range: bytes */' . $size);
            exit;
        }
        $end = min($end, $size - 1);
        http_response_code(206);
        header('Content-Range: bytes ' . $start . '-' . $end . '/' . $size);
    } else {
        http_response_code(200);
    }

    $length = $end - $start + 1;
    header('Content-Length: ' . $length);

    $fp = fopen($filePath, 'rb');
    if ($fp === false) {
        http_response_code(500);
        exit;
    }
    if ($start > 0) {
        fseek($fp, $start);
    }

    $remaining = $length;
    $chunkSize = 65536;
    while ($remaining > 0 && !feof($fp) && connection_status() === CONNECTION_NORMAL) {
        $readLen = min($chunkSize, $remaining);
        $buf = fread($fp, $readLen);
        if ($buf === false || $buf === '') {
            break;
        }
        echo $buf;
        flush();
        $remaining -= strlen($buf);
    }
    fclose($fp);
    exit;
}

try {
    $db = new SubscriptionDB();
} catch (Throwable $e) {
    pa_json_out([
        'ok'      => false,
        'code'    => 'db_error',
        'message' => 'خطأ في الاتصال بقاعدة البيانات: ' . $e->getMessage(),
    ], 500);
}

$method = strtoupper((string)($_SERVER['REQUEST_METHOD'] ?? 'GET'));
$route = pa_resolve_route();
$ip = pa_client_ip();

// ======================================================================
// 1. PUBLIC INFO ENDPOINT
// ======================================================================
if ($route === 'public/info') {
    $s = $db->getSettings();
    pa_json_out([
        'ok'                 => true,
        'server_online'      => true,
        'engine'             => 'php',
        'server_utc_ts'      => time(),
        'brand_name'         => $s['brand_name'] ?? 'Printing All Pro',
        'company_tagline'    => $s['company_tagline'] ?? '',
        'whatsapp_number'    => $s['whatsapp_number'] ?? '',
        'whatsapp_wa_digits' => pa_clean_wa_digits((string)($s['whatsapp_number'] ?? '')),
        'support_phone'      => $s['support_phone'] ?? '',
        'secondary_phone'    => $s['secondary_phone'] ?? '',
        'payment_wallet'     => $s['payment_wallet'] ?? '',
        'support_email'      => $s['support_email'] ?? '',
        'working_hours'      => $s['working_hours'] ?? '',
        'trial_days'         => (int)($s['trial_days'] ?? 4),
        'price_monthly'      => $s['price_monthly'] ?? '',
        'price_yearly'       => $s['price_yearly'] ?? '',
        'announcement'       => $s['announcement'] ?? '',
        'latest_update'      => pa_latest_update_summary($db),
    ]);
}

// ======================================================================
// 1.5 PUBLIC APP UPDATES ENDPOINTS (Check, List & Tracked Download)
// ======================================================================
if ($route === 'updates/latest' && in_array($method, ['GET', 'POST'], true)) {
    $body = $method === 'POST' ? pa_read_json_body() : [];
    $currentVersion = (string)($_GET['current_version'] ?? $body['current_version'] ?? '0.0.0');
    $res = $db->checkUpdateForClient($currentVersion);
    if (!empty($res['latest_release'])) {
        $res['latest_release'] = pa_format_release_for_client($res['latest_release']);
    }
    pa_json_out($res);
}

if ($route === 'updates/list' && $method === 'GET') {
    $releases = array_map('pa_format_release_for_client', $db->listReleases(true));
    pa_json_out([
        'ok'       => true,
        'releases' => $releases,
    ]);
}

if ($route === 'updates/download' && $method === 'GET') {
    $id = isset($_GET['id']) ? (int)$_GET['id'] : 0;
    $rel = $id > 0 ? $db->getReleaseById($id) : $db->getLatestActiveRelease();
    if (!$rel || (!$rel['is_active'] && !pa_is_admin_logged_in())) {
        pa_json_out(['ok' => false, 'detail' => 'الإصدار المطلوب غير متاح للتحميل.'], 404);
    }

    if (!empty($rel['local_file'])) {
        $resolvedPath = $db->resolveLocalReleasePath((string)$rel['local_file']);
        if ($resolvedPath === null) {
            pa_json_out(['ok' => false, 'detail' => 'ملف التحديث غير موجود على الخادم.'], 404);
        }
        $db->incrementReleaseDownloads($rel['id']);
        $ext = strtolower(pathinfo($resolvedPath, PATHINFO_EXTENSION)) ?: 'exe';
        $dlName = 'PrintingAllPro_Update_v' . $rel['version'] . '.' . $ext;
        pa_stream_local_file($resolvedPath, $dlName);
    }

    $extUrl = SubscriptionDB::normalizeDownloadUrl((string)$rel['download_url']);
    if ($extUrl === '' || !preg_match('#^https?://#i', $extUrl)) {
        pa_json_out(['ok' => false, 'detail' => 'رابط تحميل التحديث غير صالح.'], 400);
    }
    $db->incrementReleaseDownloads($rel['id']);
    header('Location: ' . $extUrl, true, 302);
    exit;
}

// ======================================================================
// 2. DESKTOP CLIENT STRICTLY-ONLINE LICENSING ENDPOINTS
// ======================================================================
if ($route === 'client/login' && $method === 'POST') {
    $body = pa_read_json_body();
    $username = (string)($body['username'] ?? '');
    $password = (string)($body['password'] ?? '');
    $deviceId = (string)($body['device_id'] ?? '');
    $hostname = (string)($body['hostname'] ?? '');
    $osInfo   = (string)($body['os_info'] ?? '');
    $clientTs = (int)($body['client_utc_ts'] ?? 0);
    $sig      = (string)($body['signature'] ?? '');

    if (!pa_verify_client_signature($username, $deviceId, $clientTs, $sig)) {
        $db->logSecurityEvent(
            'PROTOCOL_SIGNATURE_TAMPER',
            'critical',
            'محاولة تلاعب ببروتوكول الاتصال أو تزوير طلب الدخول',
            $username,
            $deviceId,
            $ip,
            'رفض الطلب فوراً'
        );
        pa_json_out([
            'ok'      => false,
            'code'    => 'tamper_detected',
            'message' => 'تم رصد تلاعب في بروتوكول الأمان ورفض الاتصال.',
        ], 403);
    }

    [$ok, $code, $msg, $data] = $db->authenticateClient(
        $username,
        $password,
        $deviceId,
        $hostname,
        $osInfo,
        $clientTs,
        $ip
    );
    $contact = pa_contact_block($db->getSettings());

    if (!$ok || !$data) {
        pa_json_out([
            'ok'      => false,
            'code'    => $code,
            'message' => $msg,
            'contact' => $contact,
        ], $code === 'invalid_credentials' ? 401 : 403);
    }

    $sub = $data['subscriber'];
    $signedToken = pa_create_signed_token([
        'role'     => 'client',
        'sub_id'   => $sub['id'],
        'username' => $sub['username'],
        'sid'      => $data['session_id'],
        'hwid'     => strtoupper(trim($deviceId)),
    ], 86400 * 30);

    pa_json_out([
        'ok'            => true,
        'code'          => 'ok',
        'message'       => $msg,
        'token'         => $signedToken,
        'subscriber'    => $sub,
        'contact'       => $contact,
        'latest_update' => pa_latest_update_summary($db),
        'server_utc_ts' => time(),
    ]);
}

if ($route === 'client/heartbeat' && $method === 'POST') {
    $body = pa_read_json_body();
    $token    = (string)($body['token'] ?? '');
    $deviceId = (string)($body['device_id'] ?? '');
    $clientTs = (int)($body['client_utc_ts'] ?? 0);
    $sig      = (string)($body['signature'] ?? '');

    $contact = pa_contact_block($db->getSettings());
    [$payload, $err] = pa_verify_signed_token($token);

    if (!$payload || $err !== '') {
        if ($err === 'invalid_signature') {
            $db->banDevice($deviceId, 'تزوير توكن الجلسة الأمني (Token Forgery Tamper)');
            $db->logSecurityEvent(
                'TOKEN_FORGERY_AUTO_BAN',
                'critical',
                'اكتشاف تلاعب بتوقيع التوكن الأمني — تم حظر الجهاز تلقائياً',
                '',
                $deviceId,
                $ip,
                'حظر الجهاز نهائياً'
            );
            pa_json_out([
                'ok'      => false,
                'code'    => 'tamper_banned',
                'message' => 'تم حظر الجهاز تلقائياً لثبوت التلاعب بملفات الجلسة الأمنية.',
                'contact' => $contact,
            ], 403);
        }
        pa_json_out([
            'ok'      => false,
            'code'    => 'session_expired',
            'message' => 'انتهت صلاحية الجلسة، يرجى إعادة تسجيل الدخول.',
            'contact' => $contact,
        ], 401);
    }

    $username = (string)($payload['username'] ?? '');
    if (!pa_verify_client_signature($username, $deviceId, $clientTs, $sig)) {
        $db->logSecurityEvent(
            'HEARTBEAT_SIGNATURE_TAMPER',
            'critical',
            'فشل توقيع الأمان لنبضة الاتصال الحية',
            $username,
            $deviceId,
            $ip,
            'قطع الجلسة'
        );
        pa_json_out([
            'ok'      => false,
            'code'    => 'tamper_detected',
            'message' => 'فشل التحقق الأمني من الجلسة. أعد تشغيل البرنامج.',
            'contact' => $contact,
        ], 403);
    }

    [$ok, $code, $msg, $sub] = $db->verifyClientHeartbeat(
        (int)$payload['sub_id'],
        (string)$payload['sid'],
        $deviceId,
        $clientTs,
        $ip
    );

    if (!$ok || !$sub) {
        pa_json_out([
            'ok'      => false,
            'code'    => $code,
            'message' => $msg,
            'contact' => $contact,
        ], 403);
    }

    pa_json_out([
        'ok'            => true,
        'code'          => 'ok',
        'message'       => $msg,
        'subscriber'    => $sub,
        'contact'       => $contact,
        'latest_update' => pa_latest_update_summary($db),
        'server_utc_ts' => time(),
    ]);
}

if ($route === 'client/logout' && $method === 'POST') {
    $body = pa_read_json_body();
    [$payload, $err] = pa_verify_signed_token((string)($body['token'] ?? ''));
    if ($payload && $err === '' && !empty($payload['sub_id'])) {
        $db->getPdo()->prepare("UPDATE subscribers SET active_session_id = '' WHERE id = ?")
            ->execute([(int)$payload['sub_id']]);
    }
    pa_json_out(['ok' => true]);
}

// ======================================================================
// 3. ADMIN AUTHENTICATION & MANAGEMENT ENDPOINTS (POST/GET Safe for Free Hosts!)
// ======================================================================
if ($route === 'admin/login' && $method === 'POST') {
    $body = pa_read_json_body();
    $user = trim((string)($body['username'] ?? ''));
    $pass = (string)($body['password'] ?? '');
    if (!$db->verifyAdmin($user, $pass)) {
        $db->logSecurityEvent(
            'ADMIN_LOGIN_FAILED',
            'warning',
            'محاولة دخول غير ناجحة للوحة تحكم الإدارة',
            $user,
            '',
            $ip,
            'رفض الدخول'
        );
        pa_json_out(['ok' => false, 'detail' => 'بيانات دخول المدير غير صحيحة.'], 401);
    }
    $token = pa_create_signed_token(['role' => 'admin', 'username' => $user], 86400 * 3);
    pa_set_admin_cookie($token, 86400 * 3);
    pa_json_out(['ok' => true, 'token' => $token, 'username' => $user]);
}

if ($route === 'admin/logout') {
    pa_set_admin_cookie('', -3600);
    pa_json_out(['ok' => true]);
}

// All routes below require authenticated Admin
$adminUser = pa_require_admin_user();

if ($route === 'admin/overview') {
    pa_json_out([
        'ok'             => true,
        'admin_username' => $adminUser,
        'stats'          => $db->dashboardStats(),
        'subscribers'    => $db->listSubscribers(),
        'security_logs'  => $db->listSecurityLogs(150),
        'banned_devices' => $db->listBannedDevices(),
        'settings'       => $db->getSettings(),
        'releases'       => array_map('pa_format_release_for_client', $db->listReleases(false)),
        'upload_limits'  => pa_upload_limits(),
    ]);
}

if ($route === 'admin/releases/scan-ftp' && $method === 'GET') {
    $updatesDir = __DIR__ . '/updates';
    if (!is_dir($updatesDir)) {
        @mkdir($updatesDir, 0750, true);
    }
    $allowed = ['exe', 'zip', 'msi', '7z', 'rar'];
    $files = [];
    foreach (@scandir($updatesDir) ?: [] as $entry) {
        if ($entry === '.' || $entry === '..' || str_starts_with($entry, '.')) {
            continue;
        }
        $full = $updatesDir . DIRECTORY_SEPARATOR . $entry;
        if (!is_file($full)) {
            continue;
        }
        $ext = strtolower(pathinfo($entry, PATHINFO_EXTENSION));
        if (!in_array($ext, $allowed, true)) {
            continue;
        }
        $files[] = [
            'name'            => $entry,
            'local_file'      => 'ftp:' . $entry,
            'file_size_bytes' => (int)(@filesize($full) ?: 0),
            'modified_at'     => gmdate('Y-m-d H:i:s', (int)(@filemtime($full) ?: time())),
        ];
    }
    pa_json_out(['ok' => true, 'files' => $files]);
}

if ($route === 'admin/releases/upload' && $method === 'POST') {
    if (empty($_FILES['release_file']) || !is_array($_FILES['release_file'])) {
        $limits = pa_upload_limits();
        pa_json_out([
            'ok'     => false,
            'detail' => "لم يتم استلام ملف التحديث. إذا كان حجم الملف كبيراً، الحد الأقصى على هذا الخادم هو {$limits['effective_max_mb']} ميجابايت — استخدم رابط خارجي أو FTP لمجلد updates/.",
        ], 400);
    }

    $f = $_FILES['release_file'];
    $errCode = (int)($f['error'] ?? UPLOAD_ERR_NO_FILE);
    if ($errCode !== UPLOAD_ERR_OK) {
        $errMap = [
            UPLOAD_ERR_INI_SIZE   => 'حجم الملف يتجاوز حد الخادم (upload_max_filesize).',
            UPLOAD_ERR_FORM_SIZE  => 'حجم الملف يتجاوز الحد المسموح.',
            UPLOAD_ERR_PARTIAL    => 'تم رفع جزء من الملف فقط، أعد المحاولة.',
            UPLOAD_ERR_NO_FILE    => 'لم يتم اختيار ملف.',
            UPLOAD_ERR_NO_TMP_DIR => 'مجلد الملفات المؤقتة غير متاح على الخادم.',
            UPLOAD_ERR_CANT_WRITE => 'تعذر حفظ الملف على القرص.',
        ];
        pa_json_out(['ok' => false, 'detail' => $errMap[$errCode] ?? "فشل رفع الملف (رمز {$errCode})."], 400);
    }

    $origName = (string)($f['name'] ?? 'update.exe');
    $ext = strtolower(pathinfo($origName, PATHINFO_EXTENSION));
    if (!in_array($ext, ['exe', 'zip', 'msi'], true)) {
        pa_json_out(['ok' => false, 'detail' => 'يُسمح فقط برفع ملفات بصيغة .exe أو .zip أو .msi.'], 400);
    }

    $baseName = pathinfo($origName, PATHINFO_FILENAME);
    $cleanBase = trim((string)preg_replace('/[^A-Za-z0-9._-]/', '_', $baseName), '_.-') ?: 'PrintingAllPro_Update';
    $safeName = $cleanBase . '_' . gmdate('Ymd_His') . '.' . $ext;

    $destDir = pa_ensure_storage_dir() . '/updates';
    if (!is_dir($destDir)) {
        @mkdir($destDir, 0750, true);
    }
    $ht = $destDir . '/.htaccess';
    if (!file_exists($ht)) {
        @file_put_contents($ht, "Order allow,deny\nDeny from all\n<IfModule mod_authz_core.c>\nRequire all denied\n</IfModule>\n");
    }
    $idx = $destDir . '/index.html';
    if (!file_exists($idx)) {
        @file_put_contents($idx, '');
    }

    $destPath = $destDir . '/' . $safeName;
    if (!move_uploaded_file((string)$f['tmp_name'], $destPath)) {
        pa_json_out(['ok' => false, 'detail' => 'فشل نقل الملف المرفوع إلى مجلد التخزين الآمن.'], 500);
    }

    $size = (int)(@filesize($destPath) ?: 0);
    $hash = (string)(@hash_file('sha256', $destPath) ?: '');

    pa_json_out([
        'ok'              => true,
        'message'         => 'تم رفع ملف التحديث وحساب البصمة الأمنية SHA-256 بنجاح.',
        'local_file'      => 'storage:' . $safeName,
        'filename'        => $safeName,
        'file_size_bytes' => $size,
        'sha256'          => $hash,
    ]);
}

if ($route === 'admin/releases' && $method === 'POST') {
    [$ok, $msg, $created] = $db->createRelease(pa_read_json_body());
    if (!$ok || !$created) {
        pa_json_out(['ok' => false, 'detail' => $msg], 400);
    }
    pa_json_out([
        'ok'      => true,
        'message' => $msg,
        'release' => pa_format_release_for_client($created),
    ]);
}

if (preg_match('#^admin/releases/(\d+)/(update|toggle|delete)$#', $route, $m)) {
    $relId = (int)$m[1];
    $action = $m[2];
    $body = pa_read_json_body();

    if ($action === 'update') {
        [$ok, $msg, $updated] = $db->updateRelease($relId, $body);
        if (!$ok || !$updated) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out([
            'ok'      => true,
            'message' => $msg,
            'release' => pa_format_release_for_client($updated),
        ]);
    }

    if ($action === 'toggle') {
        $activeArg = array_key_exists('is_active', $body) ? (bool)$body['is_active'] : null;
        [$ok, $msg, $updated] = $db->toggleReleaseActive($relId, $activeArg);
        if (!$ok || !$updated) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out([
            'ok'      => true,
            'message' => $msg,
            'release' => pa_format_release_for_client($updated),
        ]);
    }

    if ($action === 'delete') {
        [$ok, $msg] = $db->deleteRelease($relId);
        if (!$ok) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out(['ok' => true, 'message' => $msg]);
    }
}

if ($route === 'admin/backup') {
    $backup = $db->exportFullBackupArray();
    $fname = 'printing_all_backup_' . gmdate('Y-m-d') . '.json';
    header('Content-Disposition: attachment; filename="' . $fname . '"');
    echo json_encode($backup, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    exit;
}

if ($route === 'admin/subscribers' && $method === 'POST') {
    [$ok, $msg, $created] = $db->createSubscriber(pa_read_json_body());
    if (!$ok) {
        pa_json_out(['ok' => false, 'detail' => $msg], 400);
    }
    pa_json_out(['ok' => true, 'message' => $msg, 'subscriber' => $created]);
}

if (preg_match('#^admin/subscribers/(\d+)(?:/(update|extend|ban|reset-device|delete))?$#', $route, $m)) {
    $subId = (int)$m[1];
    $action = $m[2] ?? '';
    $body = pa_read_json_body();

    if ($action === 'update' || ($action === '' && $method === 'PUT')) {
        [$ok, $msg, $updated] = $db->updateSubscriber($subId, $body);
        if (!$ok) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out(['ok' => true, 'message' => $msg, 'subscriber' => $updated]);
    }

    if ($action === 'extend') {
        $pType = (string)($body['plan_type'] ?? 'monthly');
        $cDays = isset($body['custom_days']) ? (int)$body['custom_days'] : null;
        [$ok, $msg, $updated] = $db->extendSubscription($subId, $pType, $cDays);
        if (!$ok) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out(['ok' => true, 'message' => $msg, 'subscriber' => $updated]);
    }

    if ($action === 'ban') {
        [$ok, $msg] = $db->setBanState(
            $subId,
            (bool)($body['banned'] ?? true),
            (string)($body['reason'] ?? ''),
            (bool)($body['ban_hardware'] ?? false)
        );
        if (!$ok) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out(['ok' => true, 'message' => $msg]);
    }

    if ($action === 'reset-device') {
        [$ok, $msg] = $db->resetBoundDevices($subId);
        if (!$ok) {
            pa_json_out(['ok' => false, 'detail' => $msg], 400);
        }
        pa_json_out(['ok' => true, 'message' => $msg]);
    }

    if ($action === 'delete' || ($action === '' && $method === 'DELETE')) {
        [$ok, $msg] = $db->deleteSubscriber($subId);
        pa_json_out(['ok' => $ok, 'message' => $msg]);
    }
}

if ($route === 'admin/devices/ban' && $method === 'POST') {
    $body = pa_read_json_body();
    $db->banDevice((string)($body['hwid'] ?? ''), (string)($body['reason'] ?? 'حظر يدوي من الإدارة'));
    pa_json_out(['ok' => true, 'message' => 'تمت إضافة بصمة الجهاز لقائمة الحظر النهائي.']);
}

if ($route === 'admin/devices/unban' && $method === 'POST') {
    $body = pa_read_json_body();
    $db->unbanDevice((string)($body['hwid'] ?? ''));
    pa_json_out(['ok' => true, 'message' => 'تم رفع الحظر عن بصمة الجهاز.']);
}

if ($route === 'admin/security-logs/clear' || ($route === 'admin/security-logs' && $method === 'DELETE')) {
    $db->clearSecurityLogs();
    pa_json_out(['ok' => true, 'message' => 'تم مسح سجل الأحداث الأمنية.']);
}

if ($route === 'admin/settings' && in_array($method, ['POST', 'PUT'], true)) {
    $saved = $db->updateSettings(pa_read_json_body());
    pa_json_out([
        'ok'       => true,
        'message'  => 'تم حفظ إعدادات التواصل والباقات والحماية بنجاح.',
        'settings' => $saved,
    ]);
}

if ($route === 'admin/credentials' && in_array($method, ['POST', 'PUT'], true)) {
    $body = pa_read_json_body();
    [$ok, $msg] = $db->updateAdminCredentials(
        $adminUser,
        (string)($body['new_username'] ?? ''),
        (string)($body['new_password'] ?? '')
    );
    if (!$ok) {
        pa_json_out(['ok' => false, 'detail' => $msg], 400);
    }
    $newTok = pa_create_signed_token(['role' => 'admin', 'username' => trim((string)$body['new_username'])], 86400 * 3);
    pa_set_admin_cookie($newTok, 86400 * 3);
    pa_json_out(['ok' => true, 'message' => $msg]);
}

pa_json_out(['ok' => false, 'detail' => 'المسار غير موجود: ' . $route], 404);
