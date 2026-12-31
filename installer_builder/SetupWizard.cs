using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Printing All Pro Setup")]
[assembly: AssemblyDescription("معالج تثبيت برنامج Printing All Pro")]
[assembly: AssemblyProduct("Printing All Pro")]
[assembly: AssemblyCompany("Printing All Pro")]
[assembly: AssemblyVersion("2.0.0.0")]

namespace PrintingAllSetup
{
    static class Program
    {
        [STAThread]
        static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool silent = false;
            bool relaunch = false;
            string customDir = null;
            foreach (string a in args)
            {
                if (string.Equals(a, "/SILENT", StringComparison.OrdinalIgnoreCase))
                    silent = true;
                else if (string.Equals(a, "/RELAUNCH", StringComparison.OrdinalIgnoreCase))
                    relaunch = true;
                else if (a.StartsWith("/DIR=", StringComparison.OrdinalIgnoreCase))
                    customDir = a.Substring(5).Trim('"');
            }

            string defaultDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                @"Programs\PrintingAllPro"
            );
            string targetDir = string.IsNullOrEmpty(customDir) ? defaultDir : customDir;

            if (!Environment.Is64BitOperatingSystem)
            {
                if (!silent)
                {
                    MessageBox.Show(
                        "هذا الإصدار من برنامج Printing All Pro يتطلب نظام ويندوز 64-بت (Windows 10 / Windows 11 64-bit).",
                        "توافق النظام — Printing All Pro",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning
                    );
                }
                return 1;
            }

            if (silent)
            {
                SetupEngine.RunInstall(targetDir, true, true, true, null);
                if (relaunch)
                {
                    string mainExe = Path.Combine(targetDir, "PrintingAllPro.exe");
                    if (File.Exists(mainExe))
                    {
                        try
                        {
                            Process.Start(new ProcessStartInfo(mainExe)
                            {
                                WorkingDirectory = targetDir,
                                UseShellExecute = true
                            });
                        }
                        catch { }
                    }
                }
                return 0;
            }

            Application.Run(new SetupForm(targetDir));
            return 0;
        }
    }

    public static class SetupEngine
    {
        [DllImport("shell32.dll")]
        private static extern void SHChangeNotify(int wEventId, uint uFlags, IntPtr dwItem1, IntPtr dwItem2);

        public static void RunInstall(
            string installDir,
            bool desktopShortcut,
            bool startMenuShortcut,
            bool contextMenu,
            Action<int, string> onProgress)
        {
            // 1. Gently close running instance before updating files
            if (onProgress != null) onProgress(3, "التحقق من العمليات المفتوحة...");
            try
            {
                foreach (Process p in Process.GetProcessesByName("PrintingAllPro"))
                {
                    try { p.Kill(); p.WaitForExit(3000); } catch { }
                }
            }
            catch { }

            Directory.CreateDirectory(installDir);

            // Clean up any legacy '_internal' directory or loose DLLs/icons from older installs
            try
            {
                string legacyInternal = Path.Combine(installDir, "_internal");
                if (Directory.Exists(legacyInternal))
                {
                    Directory.Delete(legacyInternal, true);
                }
                foreach (string oldFile in Directory.GetFiles(installDir))
                {
                    string ext = Path.GetExtension(oldFile).ToLowerInvariant();
                    if (ext == ".dll" || ext == ".pyd" || ext == ".ico")
                    {
                        try { File.SetAttributes(oldFile, FileAttributes.Normal); File.Delete(oldFile); } catch { }
                    }
                }
            }
            catch { }

            long totalExtractedBytes = 0;

            // 2. Extract embedded sealed payload (PrintingAllPro.exe + Uninstall.exe ONLY)
            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream resStream = asm.GetManifestResourceStream("PrintingAllPro.Payload.zip"))
            {
                if (resStream == null)
                    throw new InvalidOperationException("حزمة التثبيت المدمجة غير موجودة.");

                using (ZipArchive archive = new ZipArchive(resStream, ZipArchiveMode.Read))
                {
                    long totalBytesExpected = 1;
                    foreach (ZipArchiveEntry e in archive.Entries)
                    {
                        totalBytesExpected += Math.Max(0L, e.Length);
                    }

                    byte[] buffer = new byte[65536];
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        string fullDest = Path.Combine(installDir, entry.FullName.Replace('/', '\\'));
                        if (string.IsNullOrEmpty(entry.Name))
                        {
                            Directory.CreateDirectory(fullDest);
                            continue;
                        }
                        string parent = Path.GetDirectoryName(fullDest);
                        if (!string.IsNullOrEmpty(parent))
                            Directory.CreateDirectory(parent);

                        if (File.Exists(fullDest))
                        {
                            try { File.SetAttributes(fullDest, FileAttributes.Normal); } catch { }
                        }
                        using (Stream inStream = entry.Open())
                        using (FileStream outStream = new FileStream(fullDest, FileMode.Create, FileAccess.Write, FileShare.None))
                        {
                            int read;
                            int chunkCount = 0;
                            while ((read = inStream.Read(buffer, 0, buffer.Length)) > 0)
                            {
                                outStream.Write(buffer, 0, read);
                                totalExtractedBytes += read;
                                chunkCount++;
                                if (onProgress != null && (chunkCount % 16 == 0))
                                {
                                    int pct = 5 + (int)Math.Min(83L, (totalExtractedBytes * 83L) / totalBytesExpected);
                                    onProgress(pct, "جاري تثبيت البرنامج: " + entry.Name);
                                }
                            }
                        }
                    }
                }
            }

            string mainExe = Path.Combine(installDir, "PrintingAllPro.exe");
            string uninstallExe = Path.Combine(installDir, "Uninstall.exe");
            string iconPath = mainExe + ",0";

            // 3. Create Shortcuts
            if (onProgress != null) onProgress(90, "إنشاء اختصارات النظام...");
            if (desktopShortcut)
            {
                string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                CreateShortcut(Path.Combine(desktop, "Printing All Pro.lnk"), mainExe, "", installDir, iconPath, "منصة الطباعة المجمّعة Printing All Pro");
            }

            if (startMenuShortcut)
            {
                string programs = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    @"Microsoft\Windows\Start Menu\Programs\Printing All Pro"
                );
                Directory.CreateDirectory(programs);
                CreateShortcut(Path.Combine(programs, "Printing All Pro.lnk"), mainExe, "", installDir, iconPath, "تشغيل Printing All Pro");
                if (File.Exists(uninstallExe))
                {
                    CreateShortcut(Path.Combine(programs, "إلغاء تثبيت Printing All Pro.lnk"), uninstallExe, "", installDir, uninstallExe, "إزالة تثبيت البرنامج");
                }
            }

            // 4. Register Windows Right-Click Context Menu & SendTo (Win 8/10/11 compatible + MultiSelectModel=Player!)
            if (contextMenu)
            {
                if (onProgress != null) onProgress(94, "تفعيل قائمة كليك يمين الويندوز...");
                string cmd = "\"" + mainExe + "\" \"%1\"";
                RegisterContextVerb(@"Software\Classes\*\shell\PrintingAll", "طباعة عبر Printing All Pro", mainExe + ",0", cmd);
                RegisterContextVerb(@"Software\Classes\Directory\shell\PrintingAll", "إضافة المجلد إلى Printing All Pro", mainExe + ",0", cmd);

                string sendTo = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    @"Microsoft\Windows\SendTo\Printing All - طباعة مجمعة.lnk"
                );
                CreateShortcut(sendTo, mainExe, "", installDir, iconPath, "إرسال الملفات للطباعة في Printing All Pro");
            }

            // 5. Register in Windows Settings -> Apps & Features / Add-Remove Programs
            if (onProgress != null) onProgress(98, "تسجيل البرنامج في الويندوز...");
            using (RegistryKey uk = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\PrintingAllPro"))
            {
                if (uk != null)
                {
                    uk.SetValue("DisplayName", "Printing All Pro — نظام الطباعة المجمّعة الذكي");
                    uk.SetValue("DisplayVersion", "2.0.0");
                    uk.SetValue("Publisher", "Printing All Pro");
                    uk.SetValue("DisplayIcon", mainExe + ",0");
                    uk.SetValue("InstallLocation", installDir);
                    uk.SetValue("UninstallString", "\"" + uninstallExe + "\"");
                    uk.SetValue("QuietUninstallString", "\"" + uninstallExe + "\" /SILENT");
                    uk.SetValue("InstallDate", DateTime.Now.ToString("yyyyMMdd"));
                    int sizeKb = (int)Math.Max(1024L, totalExtractedBytes / 1024L);
                    uk.SetValue("EstimatedSize", sizeKb, RegistryValueKind.DWord);
                    uk.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    uk.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }

            try { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); } catch { }

            if (onProgress != null) onProgress(100, "اكتمل تثبيت البرنامج بنجاح!");
        }

        private static void RegisterContextVerb(string regPath, string title, string icon, string command)
        {
            using (RegistryKey k = Registry.CurrentUser.CreateSubKey(regPath))
            {
                if (k != null)
                {
                    k.SetValue("", title);
                    k.SetValue("Icon", icon);
                    k.SetValue("MultiSelectModel", "Player");
                }
            }
            using (RegistryKey ck = Registry.CurrentUser.CreateSubKey(regPath + @"\command"))
            {
                if (ck != null) ck.SetValue("", command);
            }
        }

        public static void CreateShortcut(string lnkPath, string target, string args, string workDir, string icon, string desc)
        {
            try
            {
                string dir = Path.GetDirectoryName(lnkPath);
                if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                Type shellType = Type.GetTypeFromProgID("WScript.Shell");
                object shell = Activator.CreateInstance(shellType);
                object sc = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
                Type scType = sc.GetType();
                scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, sc, new object[] { target });
                scType.InvokeMember("Arguments", BindingFlags.SetProperty, null, sc, new object[] { args ?? "" });
                scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, sc, new object[] { workDir });
                scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, sc, new object[] { icon });
                scType.InvokeMember("Description", BindingFlags.SetProperty, null, sc, new object[] { desc });
                scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
            }
            catch { }
        }
    }

    public class SetupForm : Form
    {
        private TextBox _dirBox;
        private CheckBox _agreeChk;
        private CheckBox _deskChk;
        private CheckBox _startChk;
        private CheckBox _ctxChk;
        private CheckBox _launchAfterChk;
        private Button _browseBtn;
        private Button _installBtn;
        private Button _closeBtn;
        private ProgressBar _progBar;
        private Label _statusLbl;
        private Panel _optionsPanel;
        private Panel _donePanel;
        private string _installedExePath;

        public SetupForm(string defaultDir)
        {
            this.AutoScaleMode = AutoScaleMode.None;
            this.Text = "تثبيت برنامج Printing All Pro v2.0";
            this.RightToLeft = RightToLeft.Yes;
            this.RightToLeftLayout = true;
            this.Size = new Size(560, 445);
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.BackColor = Color.FromArgb(11, 17, 32);
            this.ForeColor = Color.White;
            this.Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);

            try { this.Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            // Header Banner
            Panel hdr = new Panel();
            hdr.Dock = DockStyle.Top;
            hdr.Height = 82;
            hdr.BackColor = Color.FromArgb(30, 27, 75);

            Label hTitle = new Label();
            hTitle.Text = "تثبيت برنامج Printing All Pro";
            hTitle.Font = new Font("Segoe UI", 14f, FontStyle.Bold);
            hTitle.ForeColor = Color.White;
            hTitle.AutoSize = true;
            hTitle.Location = new Point(22, 14);
            hdr.Controls.Add(hTitle);

            Label hSub = new Label();
            hSub.Text = "منصة الطباعة المجمّعة الذكية، ضبط الهوامش، ودمج البطاقة الشخصية — متوافق مع كافة نسخ الويندوز";
            hSub.Font = new Font("Segoe UI", 8.8f, FontStyle.Regular);
            hSub.ForeColor = Color.FromArgb(199, 210, 254);
            hSub.AutoSize = true;
            hSub.Location = new Point(22, 48);
            hdr.Controls.Add(hSub);
            this.Controls.Add(hdr);

            // Options Panel (Step 1)
            _optionsPanel = new Panel();
            _optionsPanel.Location = new Point(20, 94);
            _optionsPanel.Size = new Size(505, 250);

            Label dirLbl = new Label();
            dirLbl.Text = "مسار تثبيت البرنامج على الجهاز:";
            dirLbl.AutoSize = true;
            dirLbl.ForeColor = Color.FromArgb(148, 163, 184);
            dirLbl.Location = new Point(4, 4);
            _optionsPanel.Controls.Add(dirLbl);

            _dirBox = new TextBox();
            _dirBox.Text = defaultDir;
            _dirBox.Location = new Point(4, 28);
            _dirBox.Size = new Size(395, 27);
            _dirBox.BackColor = Color.FromArgb(17, 24, 39);
            _dirBox.ForeColor = Color.White;
            _dirBox.BorderStyle = BorderStyle.FixedSingle;
            _optionsPanel.Controls.Add(_dirBox);

            _browseBtn = new Button();
            _browseBtn.Text = "تغيير...";
            _browseBtn.Location = new Point(408, 26);
            _browseBtn.Size = new Size(88, 29);
            _browseBtn.BackColor = Color.FromArgb(30, 41, 59);
            _browseBtn.ForeColor = Color.White;
            _browseBtn.FlatStyle = FlatStyle.Flat;
            _browseBtn.Click += OnBrowseDir;
            _optionsPanel.Controls.Add(_browseBtn);

            _deskChk = MakeChk("إنشاء أيقونة اختصار للبرنامج على سطح المكتب (Desktop)", 72, true);
            _startChk = MakeChk("إضافة البرنامج وأداة إزالة التثبيت (Uninstall) في قائمة ابدأ", 102, true);
            _ctxChk = MakeChk("دمج البرنامج في قائمة كليك يمين الويندوز وقائمة (إرسال إلى)", 132, true);
            _agreeChk = MakeChk("أوافق على اتفاقية الترخيص وشروط استخدام البرنامج", 172, true);
            _agreeChk.ForeColor = Color.FromArgb(52, 211, 153);
            _agreeChk.CheckedChanged += (s, e) => { _installBtn.Enabled = _agreeChk.Checked; };

            Label note = new Label();
            note.Text = "ملاحظة: لو البرنامج مثبت عندك من قبل، سيتم تحديثه مع الحفاظ على تسجيل دخولك وإعداداتك.";
            note.ForeColor = Color.FromArgb(251, 191, 36);
            note.Font = new Font("Segoe UI", 8.3f, FontStyle.Regular);
            note.Location = new Point(4, 206);
            note.Size = new Size(495, 36);
            _optionsPanel.Controls.Add(note);

            _optionsPanel.Controls.Add(_deskChk);
            _optionsPanel.Controls.Add(_startChk);
            _optionsPanel.Controls.Add(_ctxChk);
            _optionsPanel.Controls.Add(_agreeChk);
            this.Controls.Add(_optionsPanel);

            // Done Panel (Step 3)
            _donePanel = new Panel();
            _donePanel.Location = new Point(20, 98);
            _donePanel.Size = new Size(505, 220);
            _donePanel.Visible = false;

            Label okTitle = new Label();
            okTitle.Text = "✓ اكتمل تثبيت برنامج Printing All Pro بنجاح!";
            okTitle.Font = new Font("Segoe UI", 13f, FontStyle.Bold);
            okTitle.ForeColor = Color.FromArgb(16, 185, 129);
            okTitle.AutoSize = true;
            okTitle.Location = new Point(10, 20);
            _donePanel.Controls.Add(okTitle);

            Label okDesc = new Label();
            okDesc.Text = "تم إنشاء الاختصارات وتفعيل قائمة كليك يمين الويندوز وإضافة أداة إزالة التثبيت (Uninstall) في إعدادات تطبيقات الويندوز.";
            okDesc.ForeColor = Color.FromArgb(203, 213, 225);
            okDesc.Location = new Point(10, 62);
            okDesc.Size = new Size(480, 48);
            _donePanel.Controls.Add(okDesc);

            _launchAfterChk = new CheckBox();
            _launchAfterChk.Text = "تشغيل برنامج Printing All Pro الآن";
            _launchAfterChk.Checked = true;
            _launchAfterChk.Font = new Font("Segoe UI", 10f, FontStyle.Bold);
            _launchAfterChk.ForeColor = Color.White;
            _launchAfterChk.Location = new Point(10, 125);
            _launchAfterChk.Size = new Size(360, 28);
            _donePanel.Controls.Add(_launchAfterChk);
            this.Controls.Add(_donePanel);

            // Progress & Bottom Action Bar
            _statusLbl = new Label();
            _statusLbl.Text = "جاهز للتثبيت.";
            _statusLbl.ForeColor = Color.FromArgb(148, 163, 184);
            _statusLbl.Location = new Point(24, 346);
            _statusLbl.Size = new Size(495, 20);
            this.Controls.Add(_statusLbl);

            _progBar = new ProgressBar();
            _progBar.Location = new Point(24, 369);
            _progBar.Size = new Size(495, 14);
            _progBar.Minimum = 0;
            _progBar.Maximum = 100;
            this.Controls.Add(_progBar);

            _installBtn = new Button();
            _installBtn.Text = "تثبيت البرنامج الآن";
            _installBtn.Location = new Point(24, 392);
            _installBtn.Size = new Size(190, 36);
            _installBtn.BackColor = Color.FromArgb(16, 185, 129);
            _installBtn.ForeColor = Color.White;
            _installBtn.FlatStyle = FlatStyle.Flat;
            _installBtn.FlatAppearance.BorderSize = 0;
            _installBtn.Font = new Font("Segoe UI", 10f, FontStyle.Bold);
            _installBtn.Click += OnInstallClicked;
            this.Controls.Add(_installBtn);

            _closeBtn = new Button();
            _closeBtn.Text = "إلغاء";
            _closeBtn.Location = new Point(226, 392);
            _closeBtn.Size = new Size(105, 36);
            _closeBtn.BackColor = Color.FromArgb(30, 41, 59);
            _closeBtn.ForeColor = Color.White;
            _closeBtn.FlatStyle = FlatStyle.Flat;
            _closeBtn.Click += OnCloseClicked;
            this.Controls.Add(_closeBtn);
        }

        private CheckBox MakeChk(string text, int y, bool isChecked)
        {
            CheckBox c = new CheckBox();
            c.Text = text;
            c.Checked = isChecked;
            c.Location = new Point(4, y);
            c.Size = new Size(490, 26);
            c.ForeColor = Color.FromArgb(241, 245, 249);
            return c;
        }

        private void OnBrowseDir(object sender, EventArgs e)
        {
            using (FolderBrowserDialog fbd = new FolderBrowserDialog())
            {
                fbd.Description = "اختر مجلد تثبيت برنامج Printing All Pro";
                if (fbd.ShowDialog(this) == DialogResult.OK)
                {
                    _dirBox.Text = Path.Combine(fbd.SelectedPath, "PrintingAllPro");
                }
            }
        }

        private void OnInstallClicked(object sender, EventArgs e)
        {
            if (_donePanel.Visible)
            {
                if (_launchAfterChk.Checked && File.Exists(_installedExePath))
                {
                    try { Process.Start(_installedExePath); } catch { }
                }
                this.Close();
                return;
            }

            string targetDir = _dirBox.Text.Trim();
            if (string.IsNullOrEmpty(targetDir)) return;

            bool desk = _deskChk.Checked;
            bool startM = _startChk.Checked;
            bool ctx = _ctxChk.Checked;

            _optionsPanel.Enabled = false;
            _installBtn.Enabled = false;
            _closeBtn.Enabled = false;

            ThreadPool.QueueUserWorkItem(_ =>
            {
                try
                {
                    SetupEngine.RunInstall(targetDir, desk, startM, ctx, (pct, msg) =>
                    {
                        try
                        {
                            this.BeginInvoke((MethodInvoker)delegate
                            {
                                _progBar.Value = Math.Min(100, Math.Max(0, pct));
                                _statusLbl.Text = msg;
                            });
                        }
                        catch { }
                    });

                    this.Invoke((MethodInvoker)delegate
                    {
                        _installedExePath = Path.Combine(targetDir, "PrintingAllPro.exe");
                        _optionsPanel.Visible = false;
                        _donePanel.Visible = true;
                        _installBtn.Text = "إنهاء وتشغيل";
                        _installBtn.Enabled = true;
                        _closeBtn.Visible = false;
                    });
                }
                catch (Exception ex)
                {
                    this.Invoke((MethodInvoker)delegate
                    {
                        _optionsPanel.Enabled = true;
                        _installBtn.Enabled = true;
                        _closeBtn.Enabled = true;
                        MessageBox.Show(this, "حدث خطأ أثناء التثبيت:\n" + ex.Message, "خطأ",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
                    });
                }
            });
        }

        private void OnCloseClicked(object sender, EventArgs e)
        {
            this.Close();
        }
    }
}
