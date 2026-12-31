<?php
declare(strict_types=1);

/**
 * Local development router for `php -S 127.0.0.1:8000 router.php`
 * Emulates Apache .htaccess clean URLs locally.
 */
$uri = parse_url((string)($_SERVER['REQUEST_URI'] ?? '/'), PHP_URL_PATH) ?: '/';

if (preg_match('#^/(storage|includes|updates)(/|$)#', $uri)) {
    http_response_code(403);
    echo '403 Forbidden';
    return true;
}

if ($uri === '/admin' || $uri === '/admin/') {
    require __DIR__ . '/admin.php';
    return true;
}

if ($uri === '/contact' || $uri === '/contact/') {
    require __DIR__ . '/index.php';
    return true;
}

if (preg_match('#^/api/v1/(.+)$#', $uri, $m)) {
    $_GET['route'] = $m[1];
    require __DIR__ . '/api.php';
    return true;
}

$fullFile = __DIR__ . $uri;
if ($uri !== '/' && is_file($fullFile)) {
    return false;
}

require __DIR__ . '/index.php';
return true;
