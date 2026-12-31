<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/db.php';

$settings = SubscriptionDB::DEFAULT_SETTINGS;
$latestRelease = null;
$allReleases = [];
try {
    $db = new SubscriptionDB();
    $settings = $db->getSettings();
    $latestRelease = $db->getLatestActiveRelease();
    $allReleases = $db->listReleases(true);
} catch (Throwable $e) {
    // Graceful fallback to defaults if DB isn't configured yet
}

function fmtSizeMB(int $bytes): string
{
    if ($bytes <= 0) {
        return '';
    }
    return number_format($bytes / 1048576, 1) . ' MB';
}

$waDigits = pa_clean_wa_digits((string)($settings['whatsapp_number'] ?? ''));
function h(string $s): string
{
    return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}
?>
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title><?= h($settings['brand_name']) ?> — الاشتراكات وأرقام التواصل</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #070b14; --card: #111827; --border: #24324d;
      --text: #f8fafc; --muted: #94a3b8; --accent: #6366f1; --emerald: #10b981;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Cairo', sans-serif; }
    body { background: radial-gradient(circle at top, #17203a 0%, var(--bg) 55%); color: var(--text); line-height: 1.65; min-height: 100vh; }
    a { text-decoration: none; color: inherit; }
    .announce { background: linear-gradient(90deg, #312e81, #4f46e5, #059669); text-align: center; padding: 8px 16px; font-size: 0.9rem; font-weight: 700; color: #fff; }
    .container { max-width: 1140px; margin: 0 auto; padding: 0 20px; }
    header { display: flex; align-items: center; justify-content: space-between; padding: 18px 0; border-bottom: 1px solid rgba(255,255,255,0.08); flex-wrap: wrap; gap: 10px; }
    .brand { display: flex; align-items: center; gap: 10px; font-size: 1.35rem; font-weight: 900; }
    .pro-badge { background: rgba(245,158,11,0.18); color: #fbbf24; border: 1px solid rgba(245,158,11,0.5); padding: 1px 9px; border-radius: 8px; font-size: 0.78rem; }
    .nav-links { display: flex; gap: 16px; align-items: center; font-weight: 700; font-size: 0.95rem; }
    .nav-links a:hover { color: #818cf8; }
    .btn { display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 10px 20px; border-radius: 10px; font-weight: 800; cursor: pointer; transition: 0.2s; border: none; }
    .btn-wa { background: linear-gradient(135deg, #059669, #10b981); color: #fff; box-shadow: 0 6px 20px rgba(16,185,129,0.28); }
    .btn-wa:hover { transform: translateY(-2px); filter: brightness(1.07); }
    .btn-primary { background: linear-gradient(135deg, #4f46e5, #6366f1); color: #fff; }
    .btn-primary:hover { transform: translateY(-2px); }
    .btn-ghost { background: rgba(255,255,255,0.06); border: 1px solid var(--border); color: #cbd5e1; padding: 7px 14px; font-size: 0.85rem; }
    .hero { text-align: center; padding: 54px 0 40px; }
    .hero h1 { font-size: 2.3rem; font-weight: 900; margin-bottom: 12px; background: linear-gradient(90deg, #fff, #a5b4fc); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .hero p { color: var(--muted); max-width: 720px; margin: 0 auto 24px; font-size: 1.04rem; }
    .hero-actions { display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; }
    .features-strip { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; margin: 20px 0 48px; }
    .feat-box { background: rgba(17,24,39,0.85); border: 1px solid var(--border); border-radius: 14px; padding: 18px; }
    .feat-box h3 { font-size: 1.02rem; color: #a5b4fc; margin-bottom: 5px; }
    .feat-box p { font-size: 0.88rem; color: var(--muted); }
    .section-title { text-align: center; font-size: 1.65rem; font-weight: 900; margin-bottom: 8px; }
    .section-sub { text-align: center; color: var(--muted); margin-bottom: 28px; font-size: 0.96rem; }
    .plans-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 20px; margin-bottom: 56px; }
    .plan-card { background: var(--card); border: 1px solid var(--border); border-radius: 18px; padding: 26px; display: flex; flex-direction: column; position: relative; }
    .plan-card.popular { border: 2px solid var(--accent); background: linear-gradient(180deg, #171e38 0%, var(--card) 100%); }
    .pop-tag { position: absolute; top: -13px; left: 22px; background: var(--accent); color: #fff; font-size: 0.78rem; font-weight: 800; padding: 2px 12px; border-radius: 99px; }
    .plan-name { font-size: 1.25rem; font-weight: 800; margin-bottom: 4px; }
    .plan-price { font-size: 1.7rem; font-weight: 900; color: #34d399; margin: 8px 0 14px; }
    .plan-list { list-style: none; margin-bottom: 22px; flex: 1; }
    .plan-list li { font-size: 0.9rem; color: #cbd5e1; margin-bottom: 8px; }
    .contact-section { background: linear-gradient(135deg, #111827, #1e1b4b); border: 1px solid #3730a3; border-radius: 20px; padding: 34px; margin-bottom: 50px; }
    .contact-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px; margin-top: 22px; }
    .contact-item { background: rgba(7, 11, 20, 0.55); border: 1px solid rgba(255,255,255,0.1); border-radius: 14px; padding: 18px; }
    .contact-item .lbl { font-size: 0.82rem; color: var(--muted); font-weight: 700; }
    .contact-item .val { font-size: 1.12rem; font-weight: 800; color: #fff; margin-top: 4px; direction: ltr; text-align: right; }
    .updates-section { background: linear-gradient(135deg, #0f172a, #1e1b4b); border: 1px solid #4338ca; border-radius: 20px; padding: 30px; margin-bottom: 50px; }
    .rel-card { background: rgba(7, 11, 20, 0.58); border: 1px solid rgba(99,102,241,0.35); border-radius: 16px; padding: 22px; margin-top: 16px; }
    .rel-header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 12px; }
    .rel-ver-badge { display: inline-flex; align-items: center; gap: 6px; background: rgba(99,102,241,0.22); color: #c7d2fe; border: 1px solid #6366f1; padding: 4px 12px; border-radius: 99px; font-weight: 900; font-size: 0.92rem; direction: ltr; }
    .rel-mand-badge { display: inline-flex; align-items: center; background: rgba(239,68,68,0.18); color: #fca5a5; border: 1px solid rgba(239,68,68,0.45); padding: 3px 10px; border-radius: 99px; font-size: 0.78rem; font-weight: 800; }
    .rel-rec-badge { display: inline-flex; align-items: center; background: rgba(16,185,129,0.16); color: #6ee7b7; border: 1px solid rgba(16,185,129,0.4); padding: 3px 10px; border-radius: 99px; font-size: 0.78rem; font-weight: 800; }
    .rel-notes { background: rgba(15,23,42,0.8); border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 14px 16px; font-size: 0.9rem; color: #e2e8f0; margin: 12px 0 16px; line-height: 1.75; }
    .rel-meta { display: flex; gap: 16px; flex-wrap: wrap; font-size: 0.82rem; color: var(--muted); align-items: center; }
    .rel-prev-list { margin-top: 16px; border-top: 1px solid rgba(255,255,255,0.08); padding-top: 14px; display: grid; gap: 8px; }
    .rel-prev-row { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.07); border-radius: 10px; padding: 10px 14px; font-size: 0.85rem; }
    footer { text-align: center; padding: 22px 0 36px; color: var(--muted); font-size: 0.85rem; border-top: 1px solid rgba(255,255,255,0.06); }
  </style>
</head>
<body>
  <?php if (!empty($settings['announcement'])): ?>
    <div class="announce"><?= h($settings['announcement']) ?></div>
  <?php endif; ?>

  <div class="container">
    <header>
      <div class="brand">
        <span>🖨 <?= h($settings['brand_name']) ?></span>
        <span class="pro-badge">CLOUD PRO</span>
      </div>
      <nav class="nav-links">
        <a href="#updates">التحديثات والتحميل</a>
        <a href="#plans">باقات الاشتراك</a>
        <a href="#contact">أرقام التواصل والدفع</a>
        <a href="admin.php" class="btn btn-ghost">لوحة الإدارة</a>
      </nav>
    </header>

    <section class="hero">
      <h1>أسرع نظام للطباعة المجمّعة ودمج البطاقات في مصر</h1>
      <p><?= h($settings['company_tagline']) ?> — اطبع عشرات ملفات PDF و Word و PowerPoint والصور والأرشيفات المضغوطة بضغطة كليك يمين واحدة، مع استوديو ذكي لدمج البطاقة الشخصية.</p>
      <div class="hero-actions">
        <a class="btn btn-wa" target="_blank"
           href="https://wa.me/<?= h($waDigits) ?>?text=<?= rawurlencode('السلام عليكم، أرغب في طلب حساب تجريبي لمدة ' . $settings['trial_days'] . ' أيام لبرنامج Printing All Pro') ?>">
          💬 اطلب تجربة مجانية (<?= h($settings['trial_days']) ?> أيام) عبر واتساب
        </a>
        <a class="btn btn-primary" href="#plans">استعراض باقات الاشتراك</a>
      </div>
    </section>

    <section class="features-strip">
      <div class="feat-box">
        <h3>⚡ طباعة مجمّعة بكليك يمين</h3>
        <p>حدد أي عدد من الملفات أو ملفات ZIP/RAR في الويندوز واطبعها بالترتيب مع حساب دقيق للورق والتكلفة.</p>
      </div>
      <div class="feat-box">
        <h3>🪪 استوديو دمج البطاقة الشخصية</h3>
        <p>قص واستعدال تلقائي لصور البطاقة من الواتساب وتصفية الخلفية وتكرار حتى 8 نسخ في ورقة A4.</p>
      </div>
      <div class="feat-box">
        <h3>📊 سجل الإيرادات وحاسبة المكتبات</h3>
        <p>تسعير منفصل للألوان والأبيض والأسود ومتابعة يومية لإجمالي الورق المطبوع والإيرادات.</p>
      </div>
      <div class="feat-box">
        <h3>🛡 حساب سحابي محمي خاص بك</h3>
        <p>حساب مخصص باسمك ومربوط بجهازك لضمان أعلى استقرار وحماية وتحديثات فورية مستمرة.</p>
      </div>
    </section>

    <section id="updates" class="updates-section">
      <h2 class="section-title" style="text-align:right;">🚀 ركن التحديثات وتحميل أحدث إصدار</h2>
      <p style="color:#cbd5e1; font-size:0.95rem;">يحصل برنامج Printing All Pro على التحديثات تلقائياً من هذا الخادم — ويمكنك أيضاً تحميل أحدث نسخة مباشرة من هنا:</p>

      <?php if ($latestRelease !== null): ?>
        <div class="rel-card">
          <div class="rel-header">
            <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
              <span class="rel-ver-badge">v<?= h($latestRelease['version']) ?></span>
              <strong style="font-size:1.15rem;"><?= h($latestRelease['title'] ?: ('الإصدار ' . $latestRelease['version'])) ?></strong>
              <?php if ($latestRelease['is_mandatory']): ?>
                <span class="rel-mand-badge">تحديث إجباري ومهم</span>
              <?php else: ?>
                <span class="rel-rec-badge">أحدث إصدار رسمي</span>
              <?php endif; ?>
            </div>
            <a class="btn btn-wa" href="api.php?route=updates/download&amp;id=<?= (int)$latestRelease['id'] ?>">
              ⬇ تحميل الإصدار الأحدث (v<?= h($latestRelease['version']) ?>)
            </a>
          </div>

          <div class="rel-meta">
            <span>📅 تاريخ النشر: <?= h(substr($latestRelease['published_at'], 0, 10)) ?></span>
            <?php $szLabel = fmtSizeMB((int)$latestRelease['file_size_bytes']); if ($szLabel !== ''): ?>
              <span>📦 الحجم: <?= h($szLabel) ?></span>
            <?php endif; ?>
            <span>⬇ مرات التحميل: <?= (int)$latestRelease['downloads_count'] ?></span>
            <?php if (!empty($latestRelease['sha256'])): ?>
              <span style="direction:ltr; font-family:monospace; font-size:0.78rem; color:#94a3b8;" title="<?= h($latestRelease['sha256']) ?>">
                SHA-256: <?= h(substr($latestRelease['sha256'], 0, 16)) ?>...
              </span>
            <?php endif; ?>
          </div>

          <?php if (!empty($latestRelease['release_notes'])): ?>
            <div class="rel-notes"><?= nl2br(h($latestRelease['release_notes'])) ?></div>
          <?php endif; ?>

          <?php
          $prevReleases = array_values(array_filter(
              $allReleases,
              static fn(array $r): bool => (int)$r['id'] !== (int)$latestRelease['id']
          ));
          if (count($prevReleases) > 0):
          ?>
            <div class="rel-prev-list">
              <div style="font-size:0.86rem; font-weight:800; color:#a5b4fc; margin-bottom:2px;">الإصدارات السابقة:</div>
              <?php foreach (array_slice($prevReleases, 0, 5) as $pr): ?>
                <div class="rel-prev-row">
                  <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
                    <span class="rel-ver-badge" style="font-size:0.78rem; padding:2px 9px;">v<?= h($pr['version']) ?></span>
                    <strong><?= h($pr['title'] ?: ('الإصدار ' . $pr['version'])) ?></strong>
                    <span style="color:var(--muted); font-size:0.78rem;"><?= h(substr($pr['published_at'], 0, 10)) ?></span>
                  </div>
                  <a class="btn btn-ghost" style="padding:4px 12px; font-size:0.8rem;" href="api.php?route=updates/download&amp;id=<?= (int)$pr['id'] ?>">⬇ تحميل</a>
                </div>
              <?php endforeach; ?>
            </div>
          <?php endif; ?>
        </div>
      <?php else: ?>
        <div class="rel-card" style="text-align:center; color:var(--muted); padding:26px;">
          لا توجد تحديثات منشورة بعد — ستظهر أحدث الإصدارات وروابط التحميل هنا فور نشرها من لوحة الإدارة.
        </div>
      <?php endif; ?>
    </section>

    <section id="plans">
      <h2 class="section-title">باقات الاشتراك المتاحة</h2>
      <p class="section-sub">ابدأ بتجربة مجانية لمدة <?= h($settings['trial_days']) ?> أيام بكامل المميزات، ثم اختر الباقة المناسبة لعملك</p>

      <div class="plans-grid">
        <div class="plan-card">
          <div class="plan-name">الباقة التجريبية</div>
          <div style="color:var(--muted); font-size:0.86rem;">مخصصة لتجربة كافة إمكانيات البرنامج</div>
          <div class="plan-price">مجاناً / <?= h($settings['trial_days']) ?> أيام</div>
          <ul class="plan-list">
            <li>✓ تفعيل كامل لجميع مميزات الطباعة المجمّعة</li>
            <li>✓ استوديو دمج البطاقة الشخصية وفلاتر السكانر</li>
            <li>✓ دمج في قائمة كليك يمين الويندوز</li>
            <li>✓ يوزر خاص باسمك للتجربة الفورية</li>
          </ul>
          <a class="btn btn-ghost" style="width:100%;" target="_blank"
             href="https://wa.me/<?= h($waDigits) ?>?text=<?= rawurlencode('السلام عليكم، أرغب في تفعيل اشتراك تجريبي (' . $settings['trial_days'] . ' أيام)') ?>">
            طلب حساب تجريبي الآن
          </a>
        </div>

        <div class="plan-card popular">
          <span class="pop-tag">الأكثر طلباً للمكتبات</span>
          <div class="plan-name">الاشتراك الأساسي الشهري</div>
          <div style="color:var(--muted); font-size:0.86rem;">ترخيص كامل لمدة 30 يوماً قابلة للتجديد</div>
          <div class="plan-price"><?= h($settings['price_monthly']) ?></div>
          <ul class="plan-list">
            <li>✓ طباعة عدد غير محدود من الملفات والأرشيفات</li>
            <li>✓ استوديو البطاقات + حاسبة الإيرادات اليومية</li>
            <li>✓ دعم فني مباشر عبر الواتساب طوال الشهر</li>
            <li>✓ تفعيل فوري لليوزر الخاص بك</li>
          </ul>
          <a class="btn btn-primary" style="width:100%;" target="_blank"
             href="https://wa.me/<?= h($waDigits) ?>?text=<?= rawurlencode('السلام عليكم، أرغب في الاشتراك في الباقة الشهرية لبرنامج Printing All Pro') ?>">
            اشترك في الباقة الشهرية
          </a>
        </div>

        <div class="plan-card">
          <div class="plan-name">الاشتراك الأساسي السنوي</div>
          <div style="color:var(--muted); font-size:0.86rem;">أفضل توفير للمكتبات والشركات لمدة 365 يوماً</div>
          <div class="plan-price"><?= h($settings['price_yearly']) ?></div>
          <ul class="plan-list">
            <li>✓ جميع مميزات الباقة الاحترافية لمدة عام كامل</li>
            <li>✓ أولوية قصوى في الدعم الفني والتحديثات</li>
            <li>✓ إمكانية نقل الترخيص عند تغيير الجهاز مجاناً</li>
            <li>✓ توفير كبير مقارنة بالاشتراك الشهري</li>
          </ul>
          <a class="btn btn-wa" style="width:100%;" target="_blank"
             href="https://wa.me/<?= h($waDigits) ?>?text=<?= rawurlencode('السلام عليكم، أرغب في الاشتراك في الباقة السنوية لبرنامج Printing All Pro') ?>">
            اشترك في الباقة السنوية
          </a>
        </div>
      </div>
    </section>

    <section id="contact" class="contact-section">
      <h2 class="section-title" style="text-align:right;">📞 أرقام التواصل وتفعيل الاشتراكات</h2>
      <p style="color:#cbd5e1; font-size:0.95rem;">تواصل معنا في أي وقت لاستلام اسم المستخدم وكلمة المرور الخاصة بك أو لتجديد باقتك فوراً:</p>

      <div class="contact-grid">
        <div class="contact-item">
          <div class="lbl">💬 واتساب الدعم والتفعيل المباشر</div>
          <div class="val"><?= h($settings['whatsapp_number']) ?></div>
          <div style="margin-top:8px;">
            <a class="btn btn-wa" style="padding:6px 14px; font-size:0.83rem;" target="_blank"
               href="https://wa.me/<?= h($waDigits) ?>">مراسلة عبر واتساب</a>
          </div>
        </div>

        <div class="contact-item">
          <div class="lbl">📱 رقم الهاتف والمبيعات</div>
          <div class="val"><?= h($settings['support_phone']) ?></div>
          <?php if (!empty($settings['secondary_phone'])): ?>
            <div class="val" style="font-size:0.98rem; color:#cbd5e1;"><?= h($settings['secondary_phone']) ?></div>
          <?php endif; ?>
        </div>

        <div class="contact-item">
          <div class="lbl">💳 التحويل والدفع (فودافون كاش / إنستاباي)</div>
          <div class="val" style="direction:rtl;"><?= h($settings['payment_wallet']) ?></div>
        </div>

        <div class="contact-item">
          <div class="lbl">🕒 مواعيد العمل والدعم الفني</div>
          <div class="val" style="direction:rtl; font-size:0.98rem;"><?= h($settings['working_hours']) ?></div>
          <?php if (!empty($settings['support_email'])): ?>
            <div style="color:var(--muted); font-size:0.82rem; margin-top:4px;"><?= h($settings['support_email']) ?></div>
          <?php endif; ?>
        </div>
      </div>
    </section>

    <footer>
      جميع الحقوق محفوظة © <?= h($settings['brand_name']) ?> — نظام إدارة الطباعة المجمّعة والاشتراكات السحابية (PHP Edition)
    </footer>
  </div>
</body>
</html>
