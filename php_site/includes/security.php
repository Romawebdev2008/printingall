<?php
declare(strict_types=1);

function pa_get_config(): array
{
    static $cfg = null;
    if ($cfg === null) {
        $cfg = require __DIR__ . '/../config.php';
    }
    return $cfg;
}

function pa_ensure_storage_dir(): string
{
    $dir = __DIR__ . '/../storage';
    if (!is_dir($dir)) {
        @mkdir($dir, 0750, true);
    }
    $ht = $dir . '/.htaccess';
    if (!file_exists($ht)) {
        @file_put_contents($ht, "Order allow,deny\nDeny from all\n<IfModule mod_authz_core.c>\nRequire all denied\n</IfModule>\n");
    }
    $idx = $dir . '/index.html';
    if (!file_exists($idx)) {
        @file_put_contents($idx, '');
    }
    return $dir;
}

function pa_get_server_secret(): string
{
    $cfg = pa_get_config();
    if (!empty($cfg['server_secret_override']) && strlen($cfg['server_secret_override']) >= 24) {
        return (string)$cfg['server_secret_override'];
    }
    $dir = pa_ensure_storage_dir();
    $secretFile = $dir . '/.server_secret';
    if (file_exists($secretFile)) {
        $raw = trim((string)@file_get_contents($secretFile));
        if (strlen($raw) >= 32) {
            return $raw;
        }
    }
    $generated = bin2hex(random_bytes(32));
    @file_put_contents($secretFile, $generated);
    return $generated;
}

function pa_hash_password(string $password): string
{
    return password_hash($password, PASSWORD_BCRYPT);
}

function pa_verify_password(string $password, string $storedHash): bool
{
    if ($storedHash === '') {
        return false;
    }
    return password_verify($password, $storedHash);
}

function pa_base64url_encode(string $data): string
{
    return rtrim(strtr(base64_encode($data), '+/', '-_'), '=');
}

function pa_base64url_decode(string $data): string|false
{
    $pad = strlen($data) % 4;
    if ($pad > 0) {
        $data .= str_repeat('=', 4 - $pad);
    }
    return base64_decode(strtr($data, '-_', '+/'), true);
}

function pa_create_signed_token(array $payload, int $ttlSeconds = 604800): string
{
    $payload['iat'] = time();
    $payload['exp'] = time() + $ttlSeconds;
    $json = json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    $b64 = pa_base64url_encode((string)$json);
    $sig = hash_hmac('sha256', $b64, pa_get_server_secret());
    return $b64 . '.' . $sig;
}

/**
 * @return array{0: ?array, 1: string} [payloadOrNull, errorCode]
 */
function pa_verify_signed_token(string $token): array
{
    if ($token === '' || !str_contains($token, '.')) {
        return [null, 'malformed'];
    }
    $pos = strrpos($token, '.');
    $b64 = substr($token, 0, $pos);
    $providedSig = substr($token, $pos + 1);

    $expectedSig = hash_hmac('sha256', $b64, pa_get_server_secret());
    if (!hash_equals($expectedSig, $providedSig)) {
        return [null, 'invalid_signature'];
    }
    $decoded = pa_base64url_decode($b64);
    if ($decoded === false) {
        return [null, 'malformed'];
    }
    $data = json_decode($decoded, true);
    if (!is_array($data)) {
        return [null, 'malformed'];
    }
    if ((int)($data['exp'] ?? 0) < time()) {
        return [null, 'expired'];
    }
    return [$data, ''];
}

function pa_compute_client_signature(string $username, string $deviceId, int $tsUtc): string
{
    $cfg = pa_get_config();
    $msg = strtolower(trim($username)) . '|' . strtoupper(trim($deviceId)) . '|' . $tsUtc;
    return hash_hmac('sha256', $msg, (string)$cfg['client_protocol_key']);
}

function pa_verify_client_signature(string $username, string $deviceId, int $tsUtc, string $sig): bool
{
    if ($sig === '') {
        return false;
    }
    $expected = pa_compute_client_signature($username, $deviceId, $tsUtc);
    return hash_equals($expected, $sig);
}

function pa_client_ip(): string
{
    if (!empty($_SERVER['HTTP_X_FORWARDED_FOR'])) {
        $parts = explode(',', (string)$_SERVER['HTTP_X_FORWARDED_FOR']);
        return trim($parts[0]);
    }
    return (string)($_SERVER['REMOTE_ADDR'] ?? '127.0.0.1');
}

function pa_clean_wa_digits(string $phone): string
{
    $digits = preg_replace('/\D+/', '', $phone) ?? '';
    if (str_starts_with($digits, '01') && strlen($digits) === 11) {
        $digits = '2' . $digits;
    }
    return $digits !== '' ? $digits : '201000000000';
}
