<?php
declare(strict_types=1);

require_once __DIR__ . '/includes/db.php';

$brandName = 'Printing All Pro';
try {
    $db = new SubscriptionDB();
    $s = $db->getSettings();
    $brandName = $s['brand_name'] ?? $brandName;
} catch (Throwable $e) {
}
?>
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>لوحة تحكم الإدارة — <?= htmlspecialchars($brandName, ENT_QUOTES, 'UTF-8') ?></title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #070b14; --rail: #0b1120; --card: #111827; --elev: #1a2336;
      --border: #23314b; --text: #f8fafc; --muted: #94a3b8;
      --accent: #6366f1; --emerald: #10b981; --amber: #f59e0b; --danger: #ef4444;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Cairo', sans-serif; }
    body { background: var(--bg); color: var(--text); min-height: 100vh; font-size: 14px; }
    .hidden { display: none !important; }
    .login-wrap { min-height: 100vh; display: flex; align-items: center; justify-content: center; background: radial-gradient(circle at top, #1e1b4b, var(--bg) 60%); padding: 16px; }
    .login-card { width: 100%; max-width: 410px; background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 28px; box-shadow: 0 20px 50px rgba(0,0,0,0.5); }
    .login-card h2 { font-size: 1.35rem; font-weight: 800; margin-bottom: 4px; }
    .login-card p { color: var(--muted); font-size: 0.86rem; margin-bottom: 18px; }
    input, select, textarea { width: 100%; background: #0b1120; color: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 8px 11px; font-size: 0.88rem; outline: none; }
    input:focus, select:focus, textarea:focus { border-color: var(--accent); }
    label { display: block; font-size: 0.82rem; font-weight: 700; color: #cbd5e1; margin-bottom: 4px; }
    .field { margin-bottom: 11px; }
    .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 7px 13px; border-radius: 8px; border: 1px solid transparent; font-weight: 700; font-size: 0.83rem; cursor: pointer; transition: 0.15s; color: #fff; text-decoration: none; }
    .btn-accent { background: var(--accent); }
    .btn-accent:hover { background: #4f46e5; }
    .btn-emerald { background: var(--emerald); }
    .btn-emerald:hover { background: #059669; }
    .btn-amber { background: rgba(245,158,11,0.16); color: #fbbf24; border-color: rgba(245,158,11,0.4); }
    .btn-danger { background: rgba(239,68,68,0.15); color: #f87171; border-color: rgba(239,68,68,0.4); }
    .btn-danger:hover { background: var(--danger); color: #fff; }
    .btn-ghost { background: var(--elev); border-color: var(--border); color: #cbd5e1; }
    .btn-ghost:hover { border-color: var(--accent); color: #fff; }
    .btn-xs { padding: 3px 8px; font-size: 0.76rem; border-radius: 6px; }
    .topbar { background: var(--rail); border-bottom: 1px solid var(--border); padding: 12px 22px; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
    .tabs-bar { display: flex; gap: 8px; flex-wrap: wrap; }
    .tab-btn { background: transparent; color: var(--muted); border: 1px solid transparent; padding: 6px 14px; border-radius: 8px; cursor: pointer; font-weight: 700; font-size: 0.86rem; }
    .tab-btn.active { background: rgba(99,102,241,0.2); color: #fff; border-color: #6366f1; }
    .main-wrap { max-width: 1360px; margin: 0 auto; padding: 18px 20px 40px; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; margin-bottom: 18px; }
    .kpi-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 13px 15px; }
    .kpi-card .num { font-size: 1.5rem; font-weight: 900; }
    .kpi-card .cap { font-size: 0.78rem; color: var(--muted); font-weight: 700; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px; margin-bottom: 16px; }
    .toolbar { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
    .filter-pills { display: flex; gap: 5px; flex-wrap: wrap; }
    .pill-filter { background: var(--elev); color: var(--muted); border: 1px solid var(--border); padding: 4px 11px; border-radius: 99px; font-size: 0.78rem; font-weight: 700; cursor: pointer; }
    .pill-filter.active { background: var(--accent); color: #fff; border-color: var(--accent); }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    th { background: var(--elev); color: var(--muted); text-align: right; padding: 9px 10px; font-weight: 800; white-space: nowrap; }
    td { padding: 9px 10px; border-bottom: 1px solid rgba(255,255,255,0.05); vertical-align: middle; }
    tr:hover td { background: rgba(255,255,255,0.02); }
    .badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 99px; font-size: 0.75rem; font-weight: 800; white-space: nowrap; }
    .b-active { background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid rgba(16,185,129,0.4); }
    .b-trial { background: rgba(99,102,241,0.18); color: #a5b4fc; border: 1px solid rgba(99,102,241,0.45); }
    .b-expired { background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid rgba(245,158,11,0.4); }
    .b-banned { background: rgba(239,68,68,0.18); color: #f87171; border: 1px solid rgba(239,68,68,0.45); }
    .b-online { background: rgba(16,185,129,0.22); color: #10b981; }
    .modal-backdrop { position: fixed; inset: 0; background: rgba(0,0,0,0.72); display: flex; align-items: center; justify-content: center; z-index: 50; padding: 14px; }
    .modal { background: var(--card); border: 1px solid var(--border); border-radius: 15px; width: 100%; max-width: 600px; max-height: 92vh; overflow-y: auto; padding: 22px; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    @media (max-width: 640px) { .grid-2 { grid-template-columns: 1fr; } }
    .toast { position: fixed; bottom: 20px; left: 20px; background: #1e293b; color: #fff; border: 1px solid #6366f1; padding: 10px 18px; border-radius: 10px; font-weight: 700; z-index: 100; box-shadow: 0 10px 30px rgba(0,0,0,0.5); }
  </style>
</head>
<body>

  <!-- 1. Admin Login View -->
  <div id="loginView" class="login-wrap hidden">
    <div class="login-card">
      <h2>🛡 لوحة تحكم الاشتراكات (PHP)</h2>
      <p>سجّل الدخول لإدارة المشتركين، الباقات التجريبية والأساسية، وحماية النظام</p>
      <form onsubmit="doAdminLogin(event)">
        <div class="field">
          <label>اسم مستخدم المدير</label>
          <input id="admUser" type="text" value="admin" required />
        </div>
        <div class="field">
          <label>كلمة المرور</label>
          <input id="admPass" type="password" placeholder="••••••••" required />
        </div>
        <div id="loginErr" style="color:#f87171; font-size:0.82rem; margin-bottom:10px;"></div>
        <button type="submit" class="btn btn-accent" style="width:100%; padding:10px;">تسجيل الدخول للوحة الإدارة</button>
      </form>
      <div style="margin-top:14px; text-align:center;">
        <a href="index.php" style="color:var(--muted); font-size:0.82rem;">← العودة للموقع الرئيسي وصفحة التواصل</a>
      </div>
    </div>
  </div>

  <!-- 2. Main Admin Portal View -->
  <div id="portalView" class="hidden">
    <div class="topbar">
      <div style="display:flex; align-items:center; gap:14px;">
        <strong style="font-size:1.1rem;">🖨 Printing All Pro — إدارة السيرفر</strong>
        <a href="index.php" target="_blank" class="btn btn-ghost btn-xs">🌐 عرض الموقع العام</a>
      </div>
      <div class="tabs-bar">
        <button class="tab-btn active" onclick="switchTab('subs', this)">👥 المشتركون واليوزرات</button>
        <button class="tab-btn" onclick="switchTab('updates', this)">🚀 ركن التحديثات</button>
        <button class="tab-btn" onclick="switchTab('security', this)">🚨 كشف التلاعب والحظر</button>
        <button class="tab-btn" onclick="switchTab('settings', this)">📞 صفحة التواصل والباقات</button>
        <button class="tab-btn" onclick="switchTab('account', this)">🔑 حساب المدير</button>
      </div>
      <div style="display:flex; gap:8px;">
        <a href="api.php?route=admin/backup" class="btn btn-ghost btn-xs" title="تحميل نسخة احتياطية كاملة للمشتركين">💾 نسخة احتياطية</a>
        <button class="btn btn-ghost btn-xs" onclick="loadOverview()">🔄 تحديث حي</button>
        <button class="btn btn-danger btn-xs" onclick="doAdminLogout()">خروج</button>
      </div>
    </div>

    <div class="main-wrap">
      <div class="kpi-grid">
        <div class="kpi-card"><div class="num" id="stTotal">0</div><div class="cap">إجمالي المشتركين</div></div>
        <div class="kpi-card"><div class="num" id="stOnline" style="color:#10b981;">0</div><div class="cap">متصلون بالبرنامج الآن ●</div></div>
        <div class="kpi-card"><div class="num" id="stActive" style="color:#6366f1;">0</div><div class="cap">اشتراكات نشطة</div></div>
        <div class="kpi-card"><div class="num" id="stTrials" style="color:#a5b4fc;">0</div><div class="cap">تجريبي نشط (4 أيام)</div></div>
        <div class="kpi-card"><div class="num" id="stExpired" style="color:#fbbf24;">0</div><div class="cap">اشتراكات منتهية</div></div>
        <div class="kpi-card"><div class="num" id="stBanned" style="color:#f87171;">0</div><div class="cap">محظورون / تلاعب</div></div>
      </div>

      <!-- TAB 1: SUBSCRIBERS -->
      <div id="tab-subs">
        <div class="card">
          <div class="toolbar">
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <input id="searchBox" type="text" placeholder="🔍 بحث بالاسم، اليوزر، الموبايل، المكتبة، أو بصمة الجهاز..."
                     style="width:290px;" oninput="renderSubscribers()" />
              <div class="filter-pills">
                <button class="pill-filter active" onclick="setFilter('all', this)">الكل</button>
                <button class="pill-filter" onclick="setFilter('online', this)">متصل الآن ●</button>
                <button class="pill-filter" onclick="setFilter('active', this)">نشط</button>
                <button class="pill-filter" onclick="setFilter('trial_4d', this)">تجريبي 4 أيام</button>
                <button class="pill-filter" onclick="setFilter('expired', this)">منتهي</button>
                <button class="pill-filter" onclick="setFilter('banned', this)">محظور</button>
              </div>
            </div>
            <button class="btn btn-emerald" onclick="openCreateModal()">➕ إصدار يوزر واشتراك جديد</button>
          </div>

          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>بيانات المشترك</th>
                  <th>بيانات الدخول (اليوزر)</th>
                  <th>الباقة والصلاحية</th>
                  <th>الحالة والاتصال</th>
                  <th>بصمة الجهاز المربوط</th>
                  <th>تمديد سريع</th>
                  <th>إدارة وحظر</th>
                </tr>
              </thead>
              <tbody id="subsTbody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TAB 1.5: APP UPDATES & RELEASES -->
      <div id="tab-updates" class="hidden">
        <div class="kpi-grid" style="grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));">
          <div class="kpi-card">
            <div class="num" id="relLatestVer" style="color:#34d399;">—</div>
            <div class="cap">أحدث إصدار منشور للبرنامج</div>
          </div>
          <div class="kpi-card">
            <div class="num" id="relTotalCount" style="color:#a5b4fc;">0</div>
            <div class="cap">إجمالي الإصدارات المسجلة</div>
          </div>
          <div class="kpi-card">
            <div class="num" id="relTotalDownloads" style="color:#fbbf24;">0</div>
            <div class="cap">إجمالي مرات تحميل التحديثات</div>
          </div>
          <div class="kpi-card">
            <div class="num" id="relUploadCap" style="color:#60a5fa; font-size:1.25rem;">—</div>
            <div class="cap">حد الرفع المباشر على الاستضافة</div>
          </div>
        </div>

        <div class="card">
          <div class="toolbar">
            <div>
              <h3 style="font-size:1.02rem; margin-bottom:3px;">🚀 إدارة تحديثات وإصدارات برنامج Printing All Pro</h3>
              <div style="font-size:0.8rem; color:var(--muted);">
                رابط فحص التحديثات التلقائي:
                <code id="updateApiUrlBox" style="color:#a5b4fc; direction:ltr; display:inline-block;">api.php?route=updates/latest</code>
                <button type="button" class="btn btn-ghost btn-xs" style="margin-right:6px;" onclick="copyUpdateApiUrl()">📋 نسخ الرابط</button>
              </div>
            </div>
            <button class="btn btn-emerald" onclick="openCreateReleaseModal()">➕ نشر تحديث / إصدار جديد</button>
          </div>

          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>الإصدار والتاريخ</th>
                  <th>عنوان وملاحظات التحديث</th>
                  <th>المصدر والحجم و SHA-256</th>
                  <th>نوع التحديث</th>
                  <th>الحالة</th>
                  <th>التحميلات</th>
                  <th>إدارة</th>
                </tr>
              </thead>
              <tbody id="releasesTbody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TAB 2: SECURITY & TAMPER LOGS -->
      <div id="tab-security" class="hidden">
        <div class="grid-2" style="margin-bottom:16px;">
          <div class="card" style="margin-bottom:0;">
            <h3 style="margin-bottom:8px; font-size:1rem;">🚫 حظر بصمة جهاز كمبيوتر نهائياً (Hardware Ban)</h3>
            <p style="color:var(--muted); font-size:0.8rem; margin-bottom:10px;">الجهاز المحظور لن يتمكن من فتح البرنامج حتى لو حصل على يوزر تجريبي جديد.</p>
            <div style="display:flex; gap:8px;">
              <input id="manualHwid" placeholder="PA-XXXX-XXXX-XXXX" style="max-width:210px;" />
              <input id="manualHwidReason" placeholder="سبب الحظر (مثال: تلاعب متكرر)" />
              <button class="btn btn-danger" onclick="banDeviceManual()">حظر الجهاز</button>
            </div>
          </div>

          <div class="card" style="margin-bottom:0;">
            <h3 style="margin-bottom:8px; font-size:1rem;">🔒 الأجهزة المحظورة حالياً (<span id="hwBanCount">0</span>)</h3>
            <div id="bannedDevsList" style="max-height:110px; overflow-y:auto; font-size:0.82rem;"></div>
          </div>
        </div>

        <div class="card">
          <div class="toolbar">
            <h3>🚨 سجل الأمان ومحاولات التلاعب والدخول</h3>
            <button class="btn btn-danger btn-xs" onclick="clearSecurityLogs()">مسح السجل</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>التوقيت (UTC)</th>
                  <th>الحدث</th>
                  <th>اليوزر</th>
                  <th>بصمة الجهاز</th>
                  <th>IP</th>
                  <th>التفاصيل</th>
                  <th>الإجراء المتخذ</th>
                </tr>
              </thead>
              <tbody id="logsTbody"></tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- TAB 3: CONTACT PAGE & PLANS SETTINGS -->
      <div id="tab-settings" class="hidden">
        <div class="card">
          <h3 style="margin-bottom:12px;">📞 إعدادات صفحة أرقام التواصل والباقات وقواعد الحماية</h3>
          <form onsubmit="saveSiteSettings(event)">
            <div class="grid-2">
              <div class="field"><label>اسم المنصة / العلامة التجارية</label><input id="st_brand_name" /></div>
              <div class="field"><label>وصف المنصة بالموقع</label><input id="st_company_tagline" /></div>
              <div class="field"><label>رقم واتساب التفعيل والاشتراكات (بكود الدولة مثال 2010...)</label><input id="st_whatsapp_number" /></div>
              <div class="field"><label>رقم الهاتف الأساسي للدعم والمبيعات</label><input id="st_support_phone" /></div>
              <div class="field"><label>رقم هاتف إضافي (اختياري)</label><input id="st_secondary_phone" /></div>
              <div class="field"><label>رقم الدفع والتحويل (فودافون كاش / إنستاباي)</label><input id="st_payment_wallet" /></div>
              <div class="field"><label>مواعيد العمل والدعم</label><input id="st_working_hours" /></div>
              <div class="field"><label>البريد الإلكتروني للدعم</label><input id="st_support_email" /></div>
              <div class="field"><label>مدة الباقة التجريبية (بالأيام — الافتراضي 4)</label><input id="st_trial_days" type="number" min="1" max="30" /></div>
              <div class="field"><label>سعر الاشتراك الأساسي الشهري المعروض</label><input id="st_price_monthly" /></div>
              <div class="field"><label>سعر الاشتراك الأساسي السنوي المعروض</label><input id="st_price_yearly" /></div>
              <div class="field">
                <label>الحظر التلقائي الفوري عند التلاعب (تغيير الساعة / مشاركة اليوزر)</label>
                <select id="st_auto_ban_on_tamper">
                  <option value="1">مفعّل — حظر المتلاعب تلقائياً عند تكرار المخالفة</option>
                  <option value="0">تنبيه ومنع الدخول فقط بدون حظر دائم</option>
                </select>
              </div>
              <div class="field"><label>عدد مخالفات التلاعب قبل الحظر التلقائي</label><input id="st_max_tamper_strikes" type="number" min="1" max="10" /></div>
              <div class="field"><label>أقصى فرق مسموح في ساعة الجهاز (بالدقائق)</label><input id="st_clock_skew_max_minutes" type="number" min="5" max="180" /></div>
            </div>
            <div class="field">
              <label>شريط الإعلان أو التنبيه العام (يظهر في الموقع وفي البرنامج لكل المشتركين)</label>
              <input id="st_announcement" />
            </div>
            <button type="submit" class="btn btn-emerald">💾 حفظ وتحديث الموقع والبرنامج فوراً</button>
          </form>
        </div>
      </div>

      <!-- TAB 4: ADMIN CREDENTIALS -->
      <div id="tab-account" class="hidden">
        <div class="card" style="max-width:480px;">
          <h3 style="margin-bottom:12px;">🔑 تغيير اسم المستخدم وكلمة مرور المدير</h3>
          <form onsubmit="saveAdminCreds(event)">
            <div class="field"><label>اسم مستخدم المدير الجديد</label><input id="newAdmUser" required /></div>
            <div class="field"><label>كلمة المرور الجديدة (6 أحرف على الأقل)</label><input id="newAdmPass" type="password" required /></div>
            <button type="submit" class="btn btn-accent">تحديث بيانات المدير</button>
          </form>
        </div>
      </div>
    </div>
  </div>

  <!-- Create / Edit Subscriber Modal -->
  <div id="subModal" class="modal-backdrop hidden">
    <div class="modal">
      <h3 id="modalTitle" style="margin-bottom:12px;">➕ إصدار حساب مشترك جديد</h3>
      <form onsubmit="submitSubscriberForm(event)">
        <input type="hidden" id="editSubId" value="" />
        <div class="grid-2">
          <div class="field"><label>اسم المشترك الثلاثي *</label><input id="f_full_name" required placeholder="مثال: أحمد محمد علي" /></div>
          <div class="field"><label>اسم المكتبة / الشركة / الجهة</label><input id="f_business_name" placeholder="مثال: مكتبة النور للطباعة" /></div>
          <div class="field"><label>رقم الهاتف / الواتساب</label><input id="f_phone" placeholder="010xxxxxxxx" /></div>
          <div class="field"><label>الرقم القومي أو كود العميل</label><input id="f_nat_code" placeholder="اختياري لتوثيق العميل" /></div>
          <div class="field"><label>المحافظة / العنوان</label><input id="f_city" placeholder="القاهرة / الجيزة ..." /></div>
          <div class="field"><label>عدد الأجهزة المسموحة لليوزر</label><input id="f_max_devices" type="number" min="1" max="20" value="1" /></div>
        </div>

        <div class="grid-2" style="background:var(--elev); padding:12px; border-radius:10px; margin-bottom:11px;">
          <div class="field" style="margin-bottom:0;">
            <label>اسم المستخدم (Username) *</label>
            <div style="display:flex; gap:5px;">
              <input id="f_username" required placeholder="ahmed_print" />
              <button type="button" class="btn btn-ghost btn-xs" onclick="genRandomCreds()">توليد</button>
            </div>
          </div>
          <div class="field" style="margin-bottom:0;">
            <label id="passLbl">كلمة المرور (Password) *</label>
            <input id="f_password" placeholder="كلمة المرور" />
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label>نوع باقة الاشتراك</label>
            <select id="f_plan_type" onchange="toggleCustomDays()">
              <option value="trial_4d">🎁 اشتراك تجريبي (4 أيام)</option>
              <option value="monthly">⭐ اشتراك أساسي شهري (30 يوم)</option>
              <option value="yearly">👑 اشتراك أساسي سنوي (365 يوم)</option>
              <option value="custom">⚙ مدة مخصصة بالأيام</option>
            </select>
          </div>
          <div class="field" id="customDaysWrap">
            <label id="daysOrExpLbl">مدة الاشتراك بالأيام</label>
            <input id="f_custom_days" type="number" min="1" max="3650" value="4" />
            <input id="f_expires_at" class="hidden" placeholder="YYYY-MM-DD HH:MM:SS" />
          </div>
        </div>

        <div class="field">
          <label>ملاحظات إدارية عن المشترك (مدفوعات / تفاصيل إضافية)</label>
          <textarea id="f_notes" rows="2" placeholder="أي ملاحظات خاصة بالإدارة..."></textarea>
        </div>

        <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:10px;">
          <button type="button" class="btn btn-ghost" onclick="closeSubModal()">إلغاء</button>
          <button type="submit" class="btn btn-emerald">حفظ وتفعيل الحساب</button>
        </div>
      </form>
    </div>
  </div>

  <!-- Create / Edit Release Modal -->
  <div id="releaseModal" class="modal-backdrop hidden">
    <div class="modal" style="max-width:650px;">
      <h3 id="relModalTitle" style="margin-bottom:12px;">🚀 نشر تحديث جديد للبرنامج</h3>
      <form onsubmit="submitReleaseForm(event)">
        <input type="hidden" id="editRelId" value="" />
        <div class="grid-2">
          <div class="field">
            <label>رقم الإصدار (مثال: 2.1.0) *</label>
            <input id="r_version" required placeholder="2.1.0" style="direction:ltr;" />
          </div>
          <div class="field">
            <label>عنوان التحديث</label>
            <input id="r_title" placeholder="مثال: تحديث الأداء وإصلاح الطباعة المزدوجة" />
          </div>
        </div>

        <div class="field">
          <label>ملاحظات وما الجديد في هذا الإصدار (Changelog)</label>
          <textarea id="r_notes" rows="4" placeholder="- تحسين سرعة دمج البطاقات&#10;- إصلاح خطأ بسيط في المعاينة&#10;- إضافة ميزة جديدة..."></textarea>
        </div>

        <div style="background:var(--elev); border:1px solid var(--border); padding:12px; border-radius:10px; margin-bottom:12px;">
          <div class="field">
            <label>مصدر ملف التحديث</label>
            <select id="r_source_type" onchange="toggleReleaseSourceUI()">
              <option value="url">🌐 رابط خارجي مباشر (موصى به — GitHub Releases / Google Drive / Dropbox / رابط مباشر)</option>
              <option value="upload">📤 رفع مباشر من جهازك إلى السيرفر (للملفات ضمن حد الاستضافة)</option>
              <option value="ftp">📁 ملف مرفوع مسبقاً عبر FTP داخل مجلد updates/</option>
            </select>
          </div>

          <div id="r_src_url_wrap" class="field" style="margin-bottom:6px;">
            <label>رابط التحميل المباشر (http:// أو https://)</label>
            <input id="r_download_url" placeholder="https://github.com/.../PrintingAllPro_Setup.exe" style="direction:ltr;" />
            <div style="font-size:0.75rem; color:var(--muted); margin-top:4px;">
              يدعم تلقائياً تحويل روابط مشاركة Google Drive و Dropbox إلى روابط تحميل مباشر.
            </div>
          </div>

          <div id="r_src_upload_wrap" class="hidden" style="margin-bottom:6px;">
            <div style="font-size:0.78rem; color:#fbbf24; margin-bottom:6px;" id="r_upload_limit_note"></div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <input id="r_file_input" type="file" accept=".exe,.zip,.msi" style="flex:1;" />
              <button type="button" class="btn btn-accent" id="r_upload_btn" onclick="uploadReleaseFile()">📤 رفع الملف وحساب SHA-256</button>
            </div>
            <div id="r_upload_prog_wrap" class="hidden" style="margin-top:8px;">
              <div style="background:#0b1120; border:1px solid var(--border); border-radius:99px; height:10px; overflow:hidden;">
                <div id="r_upload_prog_bar" style="background:var(--emerald); height:100%; width:0%; transition:width 0.15s;"></div>
              </div>
              <div id="r_upload_prog_txt" style="font-size:0.78rem; color:#34d399; margin-top:4px;">0%</div>
            </div>
          </div>

          <div id="r_src_ftp_wrap" class="hidden" style="margin-bottom:6px;">
            <div style="display:flex; gap:8px; align-items:center;">
              <select id="r_ftp_select" onchange="onSelectFtpFile()" style="flex:1;">
                <option value="">— اضغط فحص لقراءة الملفات داخل updates/ —</option>
              </select>
              <button type="button" class="btn btn-ghost" onclick="scanFtpUpdates()">🔄 فحص مجلد updates/</button>
            </div>
          </div>

          <input type="hidden" id="r_local_file" value="" />
          <div class="grid-2" style="margin-top:8px;">
            <div class="field" style="margin-bottom:0;">
              <label>حجم الملف بالبايت (اختياري / تلقائي للرفع)</label>
              <input id="r_file_size" type="number" min="0" placeholder="تلقائي أو مثال: 113156608" style="direction:ltr;" />
            </div>
            <div class="field" style="margin-bottom:0;">
              <label>بصمة SHA-256 (اختياري / للتحقق الأمني)</label>
              <input id="r_sha256" placeholder="64 حرفاً (يُحسب تلقائياً عند الرفع)" style="direction:ltr; font-family:monospace; font-size:0.78rem;" />
            </div>
          </div>
        </div>

        <div class="grid-2">
          <div class="field">
            <label>أهمية التحديث</label>
            <select id="r_is_mandatory">
              <option value="0">اختياري — يُنصح به مع إمكانية التأجيل</option>
              <option value="1">إجباري — يمنع الاستخدام قبل التحديث</option>
            </select>
          </div>
          <div class="field">
            <label>أقل إصدار مسموح به (اختياري)</label>
            <input id="r_min_ver" placeholder="مثال: 2.0.0" style="direction:ltr;" />
          </div>
        </div>

        <div class="field">
          <label style="display:inline-flex; align-items:center; gap:8px; cursor:pointer;">
            <input id="r_is_active" type="checkbox" checked style="width:auto;" />
            <span>نشر وتفعيل التحديث فوراً للموقع والبرنامج</span>
          </label>
        </div>

        <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:10px;">
          <button type="button" class="btn btn-ghost" onclick="closeReleaseModal()">إلغاء</button>
          <button type="submit" class="btn btn-emerald">💾 حفظ ونشر الإصدار</button>
        </div>
      </form>
    </div>
  </div>

  <div id="toast" class="toast hidden"></div>

  <script>
    // Uses api.php?route=... directly with POST/GET so it works on 100% of all free PHP hosts!
    let STATE = { subscribers: [], security_logs: [], banned_devices: [], settings: {}, releases: [], upload_limits: {}, filter: 'all' };

    function showToast(msg) {
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.classList.remove('hidden');
      setTimeout(() => t.classList.add('hidden'), 3400);
    }

    async function api(route, opts = {}) {
      const res = await fetch('api.php?route=' + encodeURIComponent(route), {
        headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
        ...opts,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || data.message || 'حدث خطأ');
      return data;
    }

    async function loadOverview() {
      try {
        const data = await api('admin/overview');
        document.getElementById('loginView').classList.add('hidden');
        document.getElementById('portalView').classList.remove('hidden');
        STATE.subscribers = data.subscribers || [];
        STATE.security_logs = data.security_logs || [];
        STATE.banned_devices = data.banned_devices || [];
        STATE.settings = data.settings || {};
        STATE.releases = data.releases || [];
        STATE.upload_limits = data.upload_limits || {};
        document.getElementById('newAdmUser').value = data.admin_username || 'admin';

        const s = data.stats;
        document.getElementById('stTotal').textContent = s.total_subscribers;
        document.getElementById('stOnline').textContent = s.online_now;
        document.getElementById('stActive').textContent = s.active_subscribers;
        document.getElementById('stTrials').textContent = s.active_trials;
        document.getElementById('stExpired').textContent = s.expired_subscribers;
        document.getElementById('stBanned').textContent = s.banned_subscribers + ' (' + s.tamper_alerts + ' تنبيه)';

        renderSubscribers();
        renderReleases();
        renderSecurity();
        populateSettingsForm();
      } catch (err) {
        document.getElementById('portalView').classList.add('hidden');
        document.getElementById('loginView').classList.remove('hidden');
      }
    }

    async function doAdminLogin(e) {
      e.preventDefault();
      document.getElementById('loginErr').textContent = '';
      try {
        await api('admin/login', {
          method: 'POST',
          body: JSON.stringify({
            username: document.getElementById('admUser').value,
            password: document.getElementById('admPass').value,
          }),
        });
        document.getElementById('admPass').value = '';
        await loadOverview();
      } catch (err) {
        document.getElementById('loginErr').textContent = err.message;
      }
    }

    async function doAdminLogout() {
      await api('admin/logout', { method: 'POST' });
      location.reload();
    }

    function switchTab(name, btn) {
      for (const id of ['subs', 'updates', 'security', 'settings', 'account']) {
        document.getElementById('tab-' + id).classList.toggle('hidden', id !== name);
      }
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }

    function setFilter(f, btn) {
      STATE.filter = f;
      document.querySelectorAll('.pill-filter').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderSubscribers();
    }

    function renderSubscribers() {
      const q = (document.getElementById('searchBox').value || '').trim().toLowerCase();
      const tbody = document.getElementById('subsTbody');
      const rows = STATE.subscribers.filter(s => {
        if (STATE.filter === 'online' && !s.is_online) return false;
        if (STATE.filter === 'active' && s.effective_status !== 'active') return false;
        if (STATE.filter === 'trial_4d' && s.plan_type !== 'trial_4d') return false;
        if (STATE.filter === 'expired' && s.effective_status !== 'expired') return false;
        if (STATE.filter === 'banned' && s.status !== 'banned') return false;
        if (!q) return true;
        const hay = `${s.full_name} ${s.business_name} ${s.username} ${s.phone} ${s.bound_hwid} ${s.city}`.toLowerCase();
        return hay.includes(q);
      });

      if (!rows.length) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:var(--muted); padding:26px;">لا يوجد مشتركون مطابقون للبحث. اضغط (إصدار يوزر واشتراك جديد) للبدء.</td></tr>';
        return;
      }

      tbody.innerHTML = rows.map(s => {
        let stBadge = '';
        if (s.status === 'banned') stBadge = `<span class="badge b-banned">🚫 محظور</span>`;
        else if (s.effective_status === 'expired') stBadge = `<span class="badge b-expired">⌛ منتهي</span>`;
        else stBadge = `<span class="badge b-active">● نشط</span>`;

        const onlineTag = s.is_online ? `<div style="margin-top:4px;"><span class="badge b-online">● متصل الآن</span></div>` : '';
        const planClass = s.plan_type === 'trial_4d' ? 'b-trial' : 'b-active';
        const remTxt = s.effective_status === 'expired'
          ? 'انتهت المدة'
          : `متبقي ${s.remaining_days} يوم و ${s.remaining_hours} س`;

        const devHtml = s.bound_hwid
          ? `<div style="font-family:monospace; font-size:0.78rem; color:#a5b4fc;">${esc(s.bound_hwid)}</div>
             <div style="font-size:0.75rem; color:var(--muted);">${esc(s.bound_hostname || '')} (${(s.devices||[]).length}/${s.max_devices})</div>`
          : `<span style="color:var(--muted); font-size:0.78rem;">لم يرتبط بجهاز بعد</span>`;

        const strikesHtml = s.tamper_strikes > 0
          ? `<div style="color:#fbbf24; font-size:0.74rem; font-weight:700;">⚠ مخالفات تلاعب: ${s.tamper_strikes}</div>`
          : '';

        return `<tr>
          <td>
            <div style="font-weight:800;">${esc(s.full_name)}</div>
            <div style="font-size:0.78rem; color:var(--muted);">${esc(s.business_name || '—')} | ${esc(s.phone || 'بدون هاتف')}</div>
            ${s.city ? `<div style="font-size:0.74rem; color:#64748b;">📍 ${esc(s.city)}</div>` : ''}
          </td>
          <td>
            <div style="font-weight:800; color:#e2e8f0;">👤 ${esc(s.username)}</div>
            <div style="font-size:0.78rem; color:#94a3b8;">🔑 ${esc(s.password_plain || '••••••')}</div>
            <button class="btn btn-ghost btn-xs" style="margin-top:4px;" onclick="copyWhatsappCard(${s.id})">📋 نسخ رسالة التفعيل</button>
          </td>
          <td>
            <span class="badge ${planClass}">${esc(s.plan_label_ar)}</span>
            <div style="font-size:0.78rem; margin-top:4px; font-weight:700;">${remTxt}</div>
            <div style="font-size:0.73rem; color:var(--muted);">ينتهي: ${String(s.expires_at||'').slice(0, 16)}</div>
          </td>
          <td>${stBadge}${onlineTag}${strikesHtml}${s.ban_reason ? `<div style="font-size:0.72rem; color:#f87171; max-width:160px;">${esc(s.ban_reason)}</div>` : ''}</td>
          <td>${devHtml}</td>
          <td>
            <div style="display:flex; gap:4px; flex-wrap:wrap;">
              <button class="btn btn-ghost btn-xs" onclick="quickExtend(${s.id}, 'trial_4d')" title="تمديد 4 أيام">+4ي</button>
              <button class="btn btn-ghost btn-xs" onclick="quickExtend(${s.id}, 'monthly')" title="تجديد شهر">+شهر</button>
              <button class="btn btn-ghost btn-xs" onclick="quickExtend(${s.id}, 'yearly')" title="تجديد سنة">+سنة</button>
            </div>
          </td>
          <td>
            <div style="display:flex; gap:4px; flex-wrap:wrap;">
              <button class="btn btn-ghost btn-xs" onclick="openEditModal(${s.id})">✏ تعديل</button>
              <button class="btn btn-amber btn-xs" onclick="resetDevice(${s.id})" title="فك ربط الجهاز للسماح بجهاز جديد">🔓 فك الجهاز</button>
              ${s.status === 'banned'
                ? `<button class="btn btn-emerald btn-xs" onclick="toggleBan(${s.id}, false)">فك الحظر</button>`
                : `<button class="btn btn-danger btn-xs" onclick="toggleBan(${s.id}, true)">🚫 حظر</button>`
              }
              <button class="btn btn-danger btn-xs" onclick="deleteSub(${s.id})" title="حذف نهائي">🗑</button>
            </div>
          </td>
        </tr>`;
      }).join('');
    }

    function renderSecurity() {
      document.getElementById('hwBanCount').textContent = STATE.banned_devices.length;
      const bList = document.getElementById('bannedDevsList');
      if (!STATE.banned_devices.length) {
        bList.innerHTML = '<div style="color:var(--muted);">لا توجد أجهزة محظورة حالياً.</div>';
      } else {
        bList.innerHTML = STATE.banned_devices.map(d => `
          <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 0; border-bottom:1px solid rgba(255,255,255,0.06);">
            <div><strong style="color:#f87171; font-family:monospace;">${esc(d.hwid)}</strong> — ${esc(d.reason)}</div>
            <button class="btn btn-ghost btn-xs" onclick="unbanDevice('${esc(d.hwid)}')">رفع الحظر</button>
          </div>
        `).join('');
      }

      const lBody = document.getElementById('logsTbody');
      lBody.innerHTML = STATE.security_logs.map(l => {
        const sevClass = l.severity === 'critical' ? 'b-banned' : (l.severity === 'warning' ? 'b-expired' : 'b-trial');
        return `<tr>
          <td style="white-space:nowrap; font-size:0.78rem; color:var(--muted);">${esc(l.created_at)}</td>
          <td><span class="badge ${sevClass}">${esc(l.event_type)}</span></td>
          <td style="font-weight:700;">${esc(l.username || '—')}</td>
          <td style="font-family:monospace; font-size:0.78rem;">${esc(l.hwid || '—')}</td>
          <td style="font-size:0.78rem;">${esc(l.ip_address || '—')}</td>
          <td>${esc(l.details)}</td>
          <td style="font-weight:700;">${esc(l.action_taken)}</td>
        </tr>`;
      }).join('');
    }

    function populateSettingsForm() {
      const fields = [
        'brand_name','company_tagline','whatsapp_number','support_phone','secondary_phone',
        'payment_wallet','working_hours','support_email','trial_days','price_monthly',
        'price_yearly','auto_ban_on_tamper','max_tamper_strikes','clock_skew_max_minutes','announcement'
      ];
      for (const k of fields) {
        const el = document.getElementById('st_' + k);
        if (el && STATE.settings[k] !== undefined) el.value = STATE.settings[k];
      }
    }

    function genRandomCreds() {
      const rnd = Math.floor(1000 + Math.random() * 9000);
      if (!document.getElementById('f_username').value) {
        document.getElementById('f_username').value = 'user' + rnd;
      }
      document.getElementById('f_password').value = 'PA' + Math.random().toString(36).slice(2, 8).toUpperCase();
    }

    function toggleCustomDays() {
      if (document.getElementById('editSubId').value) return;
      const pt = document.getElementById('f_plan_type').value;
      const inp = document.getElementById('f_custom_days');
      if (pt === 'trial_4d') inp.value = STATE.settings.trial_days || 4;
      else if (pt === 'monthly') inp.value = 30;
      else if (pt === 'yearly') inp.value = 365;
    }

    function openCreateModal() {
      document.getElementById('editSubId').value = '';
      document.getElementById('modalTitle').textContent = '➕ إصدار يوزر واشتراك جديد';
      document.getElementById('f_full_name').value = '';
      document.getElementById('f_business_name').value = '';
      document.getElementById('f_phone').value = '';
      document.getElementById('f_nat_code').value = '';
      document.getElementById('f_city').value = '';
      document.getElementById('f_notes').value = '';
      document.getElementById('f_max_devices').value = '1';
      document.getElementById('f_username').value = '';
      document.getElementById('f_username').disabled = false;
      document.getElementById('f_password').required = true;
      document.getElementById('passLbl').textContent = 'كلمة المرور (Password) *';
      genRandomCreds();
      document.getElementById('f_plan_type').value = 'trial_4d';
      document.getElementById('daysOrExpLbl').textContent = 'مدة الاشتراك بالأيام';
      document.getElementById('f_custom_days').classList.remove('hidden');
      document.getElementById('f_expires_at').classList.add('hidden');
      toggleCustomDays();
      document.getElementById('subModal').classList.remove('hidden');
    }

    function openEditModal(id) {
      const s = STATE.subscribers.find(x => x.id === id);
      if (!s) return;
      document.getElementById('editSubId').value = s.id;
      document.getElementById('modalTitle').textContent = '✏ تعديل بيانات المشترك: ' + s.full_name;
      document.getElementById('f_full_name').value = s.full_name;
      document.getElementById('f_business_name').value = s.business_name || '';
      document.getElementById('f_phone').value = s.phone || '';
      document.getElementById('f_nat_code').value = s.national_id_or_code || '';
      document.getElementById('f_city').value = s.city || '';
      document.getElementById('f_notes').value = s.notes || '';
      document.getElementById('f_max_devices').value = s.max_devices || 1;
      document.getElementById('f_username').value = s.username;
      document.getElementById('f_username').disabled = true;
      document.getElementById('f_password').value = '';
      document.getElementById('f_password').required = false;
      document.getElementById('passLbl').textContent = 'كلمة مرور جديدة (اتركها فارغة للإبقاء على الحالية)';
      document.getElementById('f_plan_type').value = s.plan_type;
      document.getElementById('daysOrExpLbl').textContent = 'تاريخ الانتهاء (UTC)';
      document.getElementById('f_custom_days').classList.add('hidden');
      document.getElementById('f_expires_at').classList.remove('hidden');
      document.getElementById('f_expires_at').value = s.expires_at;
      document.getElementById('subModal').classList.remove('hidden');
    }

    function closeSubModal() { document.getElementById('subModal').classList.add('hidden'); }

    async function submitSubscriberForm(e) {
      e.preventDefault();
      const editId = document.getElementById('editSubId').value;
      try {
        if (!editId) {
          const res = await api('admin/subscribers', {
            method: 'POST',
            body: JSON.stringify({
              full_name: document.getElementById('f_full_name').value,
              business_name: document.getElementById('f_business_name').value,
              phone: document.getElementById('f_phone').value,
              national_id_or_code: document.getElementById('f_nat_code').value,
              city: document.getElementById('f_city').value,
              notes: document.getElementById('f_notes').value,
              max_devices: parseInt(document.getElementById('f_max_devices').value || '1'),
              username: document.getElementById('f_username').value,
              password: document.getElementById('f_password').value,
              plan_type: document.getElementById('f_plan_type').value,
              custom_days: parseInt(document.getElementById('f_custom_days').value || '4'),
            }),
          });
          showToast(res.message);
        } else {
          const res = await api('admin/subscribers/' + editId + '/update', {
            method: 'POST',
            body: JSON.stringify({
              full_name: document.getElementById('f_full_name').value,
              business_name: document.getElementById('f_business_name').value,
              phone: document.getElementById('f_phone').value,
              national_id_or_code: document.getElementById('f_nat_code').value,
              city: document.getElementById('f_city').value,
              notes: document.getElementById('f_notes').value,
              max_devices: parseInt(document.getElementById('f_max_devices').value || '1'),
              plan_type: document.getElementById('f_plan_type').value,
              expires_at: document.getElementById('f_expires_at').value,
              new_password: document.getElementById('f_password').value,
            }),
          });
          showToast(res.message);
        }
        closeSubModal();
        await loadOverview();
      } catch (err) {
        alert(err.message);
      }
    }

    async function quickExtend(id, planType) {
      const res = await api(`admin/subscribers/${id}/extend`, {
        method: 'POST',
        body: JSON.stringify({ plan_type: planType }),
      });
      showToast(res.message);
      await loadOverview();
    }

    async function toggleBan(id, ban) {
      let reason = '';
      let banHw = false;
      if (ban) {
        reason = prompt('اكتب سبب حظر المشترك (سيظهر له في شاشة البرنامج):', 'تم رصد تلاعب أو مخالفة لشروط الاشتراك');
        if (reason === null) return;
        banHw = confirm('هل تريد أيضاً حظر جهاز الكمبيوتر الخاص به نهائياً (Hardware Ban)؟\nاضغط OK لحظر اليوزر والجهاز معاً، أو Cancel لحظر اليوزر فقط.');
      }
      const res = await api(`admin/subscribers/${id}/ban`, {
        method: 'POST',
        body: JSON.stringify({ banned: ban, reason: reason, ban_hardware: banHw }),
      });
      showToast(res.message);
      await loadOverview();
    }

    async function resetDevice(id) {
      if (!confirm('هل تريد فك ربط الجهاز القديم لهذا المشترك ليتمكن من التفعيل على جهاز جديد؟')) return;
      const res = await api(`admin/subscribers/${id}/reset-device`, { method: 'POST' });
      showToast(res.message);
      await loadOverview();
    }

    async function deleteSub(id) {
      if (!confirm('هل أنت متأكد من حذف هذا المشترك نهائياً؟')) return;
      const res = await api(`admin/subscribers/${id}/delete`, { method: 'POST' });
      showToast(res.message);
      await loadOverview();
    }

    function copyWhatsappCard(id) {
      const s = STATE.subscribers.find(x => x.id === id);
      if (!s) return;
      const msg = `مرحباً ${s.full_name} 🌟\nتم تفعيل اشتراكك في برنامج *${STATE.settings.brand_name || 'Printing All Pro'}*\n\n` +
                  `📦 الباقة: ${s.plan_label_ar}\n👤 اسم المستخدم: ${s.username}\n🔑 كلمة المرور: ${s.password_plain}\n` +
                  `📅 صالح حتى: ${String(s.expires_at||'').slice(0, 10)}\n\nللدعم الفني: ${STATE.settings.support_phone || ''}`;
      navigator.clipboard.writeText(msg);
      showToast('تم نسخ رسالة التفعيل كاملة لإرسالها للعميل على الواتساب!');
    }

    async function banDeviceManual() {
      const hwid = document.getElementById('manualHwid').value.trim();
      const reason = document.getElementById('manualHwidReason').value.trim() || 'حظر يدوي من الإدارة';
      if (!hwid) return;
      const res = await api('admin/devices/ban', {
        method: 'POST',
        body: JSON.stringify({ hwid, reason }),
      });
      document.getElementById('manualHwid').value = '';
      showToast(res.message);
      await loadOverview();
    }

    async function unbanDevice(hwid) {
      const res = await api('admin/devices/unban', {
        method: 'POST',
        body: JSON.stringify({ hwid }),
      });
      showToast(res.message);
      await loadOverview();
    }

    async function clearSecurityLogs() {
      if (!confirm('مسح سجل الأحداث الأمنية بالكامل؟')) return;
      await api('admin/security-logs/clear', { method: 'POST' });
      await loadOverview();
    }

    async function saveSiteSettings(e) {
      e.preventDefault();
      const fields = [
        'brand_name','company_tagline','whatsapp_number','support_phone','secondary_phone',
        'payment_wallet','working_hours','support_email','trial_days','price_monthly',
        'price_yearly','auto_ban_on_tamper','max_tamper_strikes','clock_skew_max_minutes','announcement'
      ];
      const payload = {};
      for (const k of fields) payload[k] = document.getElementById('st_' + k).value;
      const res = await api('admin/settings', { method: 'POST', body: JSON.stringify(payload) });
      showToast(res.message);
      await loadOverview();
    }

    async function saveAdminCreds(e) {
      e.preventDefault();
      try {
        const res = await api('admin/credentials', {
          method: 'POST',
          body: JSON.stringify({
            new_username: document.getElementById('newAdmUser').value,
            new_password: document.getElementById('newAdmPass').value,
          }),
        });
        document.getElementById('newAdmPass').value = '';
        showToast(res.message);
      } catch (err) {
        alert(err.message);
      }
    }

    function formatBytesMB(bytes) {
      const b = Number(bytes || 0);
      if (b <= 0) return 'غير محدد';
      if (b >= 1048576) return (b / 1048576).toFixed(1) + ' MB';
      if (b >= 1024) return (b / 1024).toFixed(1) + ' KB';
      return b + ' B';
    }

    function compareVersionsJs(a, b) {
      const pa = String(a || '').replace(/^v/i, '').split('.').map(x => parseInt(x, 10) || 0);
      const pb = String(b || '').replace(/^v/i, '').split('.').map(x => parseInt(x, 10) || 0);
      const len = Math.max(pa.length, pb.length);
      for (let i = 0; i < len; i++) {
        const da = pa[i] || 0;
        const db = pb[i] || 0;
        if (da !== db) return da - db;
      }
      return 0;
    }

    function renderReleases() {
      const list = STATE.releases || [];
      const activeList = list.filter(r => r.is_active);
      activeList.sort((a, b) => compareVersionsJs(b.version, a.version) || (b.id - a.id));
      const latest = activeList[0] || null;
      const totalDl = list.reduce((acc, r) => acc + Number(r.downloads_count || 0), 0);

      document.getElementById('relLatestVer').textContent = latest ? ('v' + latest.version) : 'لا يوجد';
      document.getElementById('relTotalCount').textContent = String(list.length);
      document.getElementById('relTotalDownloads').textContent = String(totalDl);

      const lim = STATE.upload_limits || {};
      const limTxt = lim.effective_max_mb ? `${lim.effective_max_mb} MB` : 'غير معروف';
      document.getElementById('relUploadCap').textContent = limTxt;
      document.getElementById('r_upload_limit_note').textContent =
        `حد الرفع المباشر على هذا الخادم: ${limTxt} (upload_max_filesize=${lim.upload_max_filesize || '—'}, post_max_size=${lim.post_max_size || '—'}). للملفات الأكبر استخدم رابط خارجي أو FTP لمجلد updates/.`;

      const apiUrl = location.origin + location.pathname.replace(/[^/]*$/, '') + 'api.php?route=updates/latest';
      document.getElementById('updateApiUrlBox').textContent = apiUrl;

      const tbody = document.getElementById('releasesTbody');
      if (!list.length) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:var(--muted); padding:26px;">لم يتم نشر أي تحديث بعد. اضغط (نشر تحديث / إصدار جديد) لإضافة أول إصدار.</td></tr>';
        return;
      }

      tbody.innerHTML = list.map(r => {
        const srcBadge = r.source_type === 'upload'
          ? '<span class="badge b-active">📤 مرفوع محلياً</span>'
          : (r.source_type === 'ftp' ? '<span class="badge b-trial">📁 FTP updates/</span>' : '<span class="badge b-trial">🌐 رابط خارجي</span>');
        const mandBadge = r.is_mandatory
          ? '<span class="badge b-banned">⚠ إجباري</span>'
          : '<span class="badge b-active">اختياري</span>';
        const statusBadge = r.is_active
          ? '<span class="badge b-active">● منشور</span>'
          : '<span class="badge b-expired">موقوف</span>';
        const notesPrev = String(r.release_notes || '').slice(0, 80) + (String(r.release_notes || '').length > 80 ? '...' : '');
        const shaShort = r.sha256 ? `<div style="font-family:monospace; font-size:0.71rem; color:#64748b;" title="${esc(r.sha256)}">SHA: ${esc(r.sha256.slice(0, 14))}...</div>` : '';
        const minTag = r.min_supported_version ? `<div style="font-size:0.72rem; color:var(--muted); margin-top:3px;">أقل إصدار: v${esc(r.min_supported_version)}</div>` : '';

        return `<tr>
          <td>
            <div style="font-weight:900; font-size:0.95rem; color:#a5b4fc; direction:ltr; text-align:right;">v${esc(r.version)}</div>
            <div style="font-size:0.74rem; color:var(--muted);">${esc(String(r.published_at || '').slice(0, 16))}</div>
          </td>
          <td>
            <div style="font-weight:800;">${esc(r.title || 'تحديث للبرنامج')}</div>
            <div style="font-size:0.76rem; color:var(--muted); max-width:260px;">${esc(notesPrev || '—')}</div>
          </td>
          <td>
            ${srcBadge}
            <div style="font-size:0.77rem; margin-top:3px;">الحجم: ${formatBytesMB(r.file_size_bytes)}</div>
            ${shaShort}
          </td>
          <td>${mandBadge}${minTag}</td>
          <td>${statusBadge}</td>
          <td style="font-weight:900; color:#fbbf24;">${Number(r.downloads_count || 0)}</td>
          <td>
            <div style="display:flex; gap:4px; flex-wrap:wrap;">
              <button class="btn btn-ghost btn-xs" onclick="openEditReleaseModal(${r.id})">✏ تعديل</button>
              <button class="btn btn-amber btn-xs" onclick="toggleRelease(${r.id}, ${r.is_active ? 'false' : 'true'})">${r.is_active ? 'إيقاف' : 'نشر'}</button>
              <a class="btn btn-ghost btn-xs" href="api.php?route=updates/download&id=${r.id}" target="_blank">⬇ تحميل</a>
              <button class="btn btn-danger btn-xs" onclick="deleteRelease(${r.id})">🗑</button>
            </div>
          </td>
        </tr>`;
      }).join('');
    }

    function copyUpdateApiUrl() {
      const txt = document.getElementById('updateApiUrlBox').textContent;
      navigator.clipboard.writeText(txt);
      showToast('تم نسخ رابط فحص التحديثات بنجاح.');
    }

    function toggleReleaseSourceUI() {
      const t = document.getElementById('r_source_type').value;
      document.getElementById('r_src_url_wrap').classList.toggle('hidden', t !== 'url');
      document.getElementById('r_src_upload_wrap').classList.toggle('hidden', t !== 'upload');
      document.getElementById('r_src_ftp_wrap').classList.toggle('hidden', t !== 'ftp');
      if (t === 'ftp') scanFtpUpdates();
    }

    function openCreateReleaseModal() {
      document.getElementById('editRelId').value = '';
      document.getElementById('relModalTitle').textContent = '🚀 نشر تحديث / إصدار جديد';
      document.getElementById('r_version').value = '';
      document.getElementById('r_title').value = '';
      document.getElementById('r_notes').value = '';
      document.getElementById('r_source_type').value = 'url';
      document.getElementById('r_download_url').value = '';
      document.getElementById('r_local_file').value = '';
      document.getElementById('r_file_size').value = '';
      document.getElementById('r_sha256').value = '';
      document.getElementById('r_is_mandatory').value = '0';
      document.getElementById('r_min_ver').value = '';
      document.getElementById('r_is_active').checked = true;
      document.getElementById('r_upload_prog_wrap').classList.add('hidden');
      document.getElementById('r_file_input').value = '';
      toggleReleaseSourceUI();
      document.getElementById('releaseModal').classList.remove('hidden');
    }

    function openEditReleaseModal(id) {
      const r = (STATE.releases || []).find(x => x.id === id);
      if (!r) return;
      document.getElementById('editRelId').value = String(r.id);
      document.getElementById('relModalTitle').textContent = '✏ تعديل الإصدار v' + r.version;
      document.getElementById('r_version').value = r.version || '';
      document.getElementById('r_title').value = r.title || '';
      document.getElementById('r_notes').value = r.release_notes || '';
      document.getElementById('r_source_type').value = r.source_type || 'url';
      document.getElementById('r_download_url').value = (r.source_type === 'url' ? (r.direct_url || '') : '');
      document.getElementById('r_local_file').value = r.local_file || '';
      document.getElementById('r_file_size').value = r.file_size_bytes || '';
      document.getElementById('r_sha256').value = r.sha256 || '';
      document.getElementById('r_is_mandatory').value = r.is_mandatory ? '1' : '0';
      document.getElementById('r_min_ver').value = r.min_supported_version || '';
      document.getElementById('r_is_active').checked = !!r.is_active;
      document.getElementById('r_upload_prog_wrap').classList.add('hidden');
      document.getElementById('r_file_input').value = '';
      toggleReleaseSourceUI();
      document.getElementById('releaseModal').classList.remove('hidden');
    }

    function closeReleaseModal() {
      document.getElementById('releaseModal').classList.add('hidden');
    }

    async function scanFtpUpdates() {
      const sel = document.getElementById('r_ftp_select');
      const currentLocal = document.getElementById('r_local_file').value;
      sel.innerHTML = '<option value="">جاري الفحص...</option>';
      try {
        const res = await api('admin/releases/scan-ftp');
        const files = res.files || [];
        if (!files.length) {
          sel.innerHTML = '<option value="">لا توجد ملفات (.exe/.zip/.msi) داخل مجلد updates/</option>';
          return;
        }
        sel.innerHTML = '<option value="">— اختر ملف التحديث —</option>' + files.map(f =>
          `<option value="${esc(f.local_file)}" data-size="${f.file_size_bytes}" ${f.local_file === currentLocal ? 'selected' : ''}>${esc(f.name)} (${formatBytesMB(f.file_size_bytes)})</option>`
        ).join('');
      } catch (err) {
        sel.innerHTML = '<option value="">فشل فحص المجلد</option>';
      }
    }

    function onSelectFtpFile() {
      const sel = document.getElementById('r_ftp_select');
      const opt = sel.options[sel.selectedIndex];
      document.getElementById('r_local_file').value = sel.value || '';
      if (opt && opt.dataset && opt.dataset.size) {
        document.getElementById('r_file_size').value = opt.dataset.size;
      }
    }

    function uploadReleaseFile() {
      const inp = document.getElementById('r_file_input');
      const file = inp.files && inp.files[0];
      if (!file) {
        alert('يرجى اختيار ملف التحديث (.exe أو .zip أو .msi) أولاً.');
        return;
      }
      const maxBytes = Number((STATE.upload_limits || {}).effective_max_bytes || 0);
      if (maxBytes > 0 && file.size > maxBytes) {
        alert(`حجم الملف (${formatBytesMB(file.size)}) أكبر من حد الرفع المباشر على الاستضافة (${formatBytesMB(maxBytes)}).\nيرجى رفعه على GitHub Releases أو Google Drive ووضع الرابط المباشر، أو رفعه عبر FTP لمجلد updates/.`);
        return;
      }

      const progWrap = document.getElementById('r_upload_prog_wrap');
      const progBar = document.getElementById('r_upload_prog_bar');
      const progTxt = document.getElementById('r_upload_prog_txt');
      const btn = document.getElementById('r_upload_btn');
      progWrap.classList.remove('hidden');
      progBar.style.width = '0%';
      progTxt.textContent = 'جاري الرفع... 0%';
      btn.disabled = true;

      const fd = new FormData();
      fd.append('release_file', file);

      const xhr = new XMLHttpRequest();
      xhr.open('POST', 'api.php?route=' + encodeURIComponent('admin/releases/upload'), true);
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) {
          const pct = Math.round((ev.loaded / ev.total) * 100);
          progBar.style.width = pct + '%';
          progTxt.textContent = `جاري الرفع... ${pct}% (${formatBytesMB(ev.loaded)} / ${formatBytesMB(ev.total)})`;
        }
      };
      xhr.onload = () => {
        btn.disabled = false;
        let data = {};
        try { data = JSON.parse(xhr.responseText || '{}'); } catch (e) {}
        if (xhr.status >= 200 && xhr.status < 300 && data.ok) {
          document.getElementById('r_local_file').value = data.local_file || '';
          document.getElementById('r_file_size').value = data.file_size_bytes || '';
          document.getElementById('r_sha256').value = data.sha256 || '';
          progBar.style.width = '100%';
          progTxt.textContent = `✓ تم الرفع وحساب البصمة: ${data.filename}`;
          showToast(data.message || 'تم رفع ملف التحديث بنجاح.');
        } else {
          progTxt.textContent = '✕ فشل الرفع: ' + (data.detail || xhr.statusText);
          alert(data.detail || 'فشل رفع ملف التحديث.');
        }
      };
      xhr.onerror = () => {
        btn.disabled = false;
        progTxt.textContent = '✕ انقطع الاتصال أثناء الرفع.';
      };
      xhr.send(fd);
    }

    async function submitReleaseForm(e) {
      e.preventDefault();
      const editId = document.getElementById('editRelId').value;
      const srcType = document.getElementById('r_source_type').value;
      const payload = {
        version: document.getElementById('r_version').value.trim(),
        title: document.getElementById('r_title').value.trim(),
        release_notes: document.getElementById('r_notes').value,
        download_url: srcType === 'url' ? document.getElementById('r_download_url').value.trim() : '',
        local_file: srcType === 'url' ? '' : document.getElementById('r_local_file').value.trim(),
        file_size_bytes: parseInt(document.getElementById('r_file_size').value || '0', 10) || 0,
        sha256: document.getElementById('r_sha256').value.trim(),
        is_mandatory: document.getElementById('r_is_mandatory').value === '1',
        min_supported_version: document.getElementById('r_min_ver').value.trim(),
        is_active: document.getElementById('r_is_active').checked,
      };

      if (srcType !== 'url' && !payload.local_file) {
        alert(srcType === 'upload' ? 'يرجى رفع ملف التحديث أولاً قبل الحفظ.' : 'يرجى اختيار ملف من مجلد updates/.');
        return;
      }

      try {
        const route = editId ? `admin/releases/${editId}/update` : 'admin/releases';
        const res = await api(route, { method: 'POST', body: JSON.stringify(payload) });
        showToast(res.message);
        closeReleaseModal();
        await loadOverview();
      } catch (err) {
        alert(err.message);
      }
    }

    async function toggleRelease(id, active) {
      try {
        const res = await api(`admin/releases/${id}/toggle`, {
          method: 'POST',
          body: JSON.stringify({ is_active: active }),
        });
        showToast(res.message);
        await loadOverview();
      } catch (err) {
        alert(err.message);
      }
    }

    async function deleteRelease(id) {
      if (!confirm('هل أنت متأكد من حذف هذا الإصدار نهائياً؟')) return;
      try {
        const res = await api(`admin/releases/${id}/delete`, { method: 'POST' });
        showToast(res.message);
        await loadOverview();
      } catch (err) {
        alert(err.message);
      }
    }

    function esc(s) {
      return String(s || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    loadOverview();
    setInterval(() => {
      if (!document.getElementById('portalView').classList.contains('hidden')) loadOverview();
    }, 20000);
  </script>
</body>
</html>
