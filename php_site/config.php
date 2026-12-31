<?php
declare(strict_types=1);

/**
 * =====================================================================
 * إعدادات موقع وسيرفر الاشتراكات — Printing All Pro (PHP Edition)
 * =====================================================================
 * يدعم العمل تلقائياً بقاعدة بيانات:
 *   1) 'sqlite' : تعمل فوراً بدون أي إعدادات بمجرد رفع الملفات (الافتراضي).
 *   2) 'mysql'  : للاستضافات المجانية (مثل Alwaysdata / AwardSpace / cPanel)
 *                 فقط غيّر db_driver إلى 'mysql' واكتب بيانات قاعدة البيانات بالأسفل.
 */

return [
    // نوع قاعدة البيانات: 'sqlite' أو 'mysql'
    'db_driver' => getenv('PA_DB_DRIVER') ?: 'sqlite',

    // إعدادات MySQL (تُستخدم فقط إذا كان db_driver = 'mysql')
    'mysql' => [
        'host'     => getenv('PA_DB_HOST') ?: 'localhost',
        'port'     => getenv('PA_DB_PORT') ?: '3306',
        'database' => getenv('PA_DB_NAME') ?: 'printing_all_db',
        'username' => getenv('PA_DB_USER') ?: 'root',
        'password' => getenv('PA_DB_PASS') ?: '',
    ],

    // مسار ملف SQLite (محمي داخل مجلد storage)
    'sqlite_path' => __DIR__ . '/storage/subscriptions.sqlite',

    // مفتاح التوقيع المشترك مع برنامج سطح المكتب (لا تغيّره إلا إذا غيّرته في البرنامج)
    'client_protocol_key' => 'PrintingAllPro_ClientProtocol_2026_v1_SecureKey',

    // مفتاح التشفير السري للسيرفر (يتولد تلقائياً ويُحفظ في storage/.server_secret)
    'server_secret_override' => getenv('PA_SERVER_SECRET') ?: '',
];
