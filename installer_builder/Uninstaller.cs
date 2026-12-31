using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Printing All Pro Uninstaller")]
[assembly: AssemblyProduct("Printing All Pro")]
[assembly: AssemblyCompany("Printing All Pro")]
[assembly: AssemblyVersion("2.0.0.0")]

namespace PrintingAllUninstaller
{
    static class Program
    {
        [DllImport("shell32.dll")]
        private static extern void SHChangeNotify(int wEventId, uint uFlags, IntPtr dwItem1, IntPtr dwItem2);

        [STAThread]
        static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool silent = false;
            bool wipeUserData = false;
            foreach (string a in args)
            {
                if (string.Equals(a, "/SILENT", StringComparison.OrdinalIgnoreCase))
                    silent = true;
                if (string.Equals(a, "/WIPE", StringComparison.OrdinalIgnoreCase))
                    wipeUserData = true;
            }

            string installDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);

            if (silent)
            {
                PerformUninstall(installDir, wipeUserData);
                return 0;
            }

            Application.Run(new UninstallForm(installDir));
            return 0;
        }

        public static void PerformUninstall(string installDir, bool wipeUserData)
        {
            // 1. Stop running PrintingAllPro processes
            try
            {
                foreach (Process p in Process.GetProcessesByName("PrintingAllPro"))
                {
                    try { p.Kill(); p.WaitForExit(3000); } catch { }
                }
            }
            catch { }

            // 2. Remove Right-Click Context Menu Registry entries
            string[] regPaths = new string[]
            {
                @"Software\Classes\*\shell\PrintingAll\command",
                @"Software\Classes\*\shell\PrintingAll",
                @"Software\Classes\Directory\shell\PrintingAll\command",
                @"Software\Classes\Directory\shell\PrintingAll",
                @"Software\Microsoft\Windows\CurrentVersion\Uninstall\PrintingAllPro"
            };
            foreach (string rp in regPaths)
            {
                try { Registry.CurrentUser.DeleteSubKeyTree(rp, false); } catch { }
            }

            // 3. Remove SendTo, Desktop, and Start Menu shortcuts
            try
            {
                string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
                string sendTo1 = Path.Combine(appData, @"Microsoft\Windows\SendTo\Printing All - طباعة مجمعة.lnk");
                string sendTo2 = Path.Combine(appData, @"Microsoft\Windows\SendTo\Printing All Pro.lnk");
                if (File.Exists(sendTo1)) File.Delete(sendTo1);
                if (File.Exists(sendTo2)) File.Delete(sendTo2);

                string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                foreach (string lnkName in new[] { "Printing All Pro.lnk", "Printing All Pro - طباعة الكل.lnk", "Printing All - طباعة الكل.lnk" })
                {
                    string dp = Path.Combine(desktop, lnkName);
                    if (File.Exists(dp)) File.Delete(dp);
                }

                string startMenuDir = Path.Combine(appData, @"Microsoft\Windows\Start Menu\Programs\Printing All Pro");
                if (Directory.Exists(startMenuDir))
                    Directory.Delete(startMenuDir, true);
            }
            catch { }

            try { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); } catch { }

            // 4. Optional wipe of saved login/settings in %LOCALAPPDATA%\PrintingAllPro
            if (wipeUserData)
            {
                try
                {
                    string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                    string dataDir = Path.Combine(localAppData, "PrintingAllPro");
                    if (Directory.Exists(dataDir) && !string.Equals(Path.GetFullPath(dataDir).TrimEnd('\\'), Path.GetFullPath(installDir).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                    {
                        Directory.Delete(dataDir, true);
                    }
                }
                catch { }
            }

            // 5. Delete installed files & schedule self-deletion of installDir after process exit
            if (!string.IsNullOrEmpty(installDir) && Directory.Exists(installDir))
            {
                string selfExe = Assembly.GetExecutingAssembly().Location;
                foreach (string f in Directory.GetFiles(installDir, "*", SearchOption.AllDirectories))
                {
                    if (string.Equals(f, selfExe, StringComparison.OrdinalIgnoreCase)) continue;
                    try { File.SetAttributes(f, FileAttributes.Normal); File.Delete(f); } catch { }
                }

                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo("cmd.exe",
                        "/C ping 127.0.0.1 -n 3 > nul & rmdir /S /Q \"" + installDir + "\"");
                    psi.WindowStyle = ProcessWindowStyle.Hidden;
                    psi.CreateNoWindow = true;
                    psi.UseShellExecute = false;
                    Process.Start(psi);
                }
                catch { }
            }
        }
    }

    public class UninstallForm : Form
    {
        private string _installDir;
        private CheckBox _wipeDataChk;
        private Button _uninstallBtn;
        private Button _cancelBtn;
        private Label _statusLbl;
        private ProgressBar _bar;

        public UninstallForm(string installDir)
        {
            _installDir = installDir;
            this.AutoScaleMode = AutoScaleMode.None;
            this.Text = "إزالة تثبيت برنامج Printing All Pro";
            this.RightToLeft = RightToLeft.Yes;
            this.RightToLeftLayout = true;
            this.Size = new Size(470, 290);
            this.FormBorderStyle = FormBorderStyle.FixedDialog;
            this.MaximizeBox = false;
            this.MinimizeBox = false;
            this.StartPosition = FormStartPosition.CenterScreen;
            this.BackColor = Color.FromArgb(15, 23, 42);
            this.ForeColor = Color.White;
            this.Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);

            try { this.Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            Panel header = new Panel();
            header.Dock = DockStyle.Top;
            header.Height = 64;
            header.BackColor = Color.FromArgb(30, 27, 75);

            Label title = new Label();
            title.Text = "إلغاء تثبيت Printing All Pro";
            title.Font = new Font("Segoe UI", 13f, FontStyle.Bold);
            title.ForeColor = Color.White;
            title.AutoSize = true;
            title.Location = new Point(20, 18);
            header.Controls.Add(title);
            this.Controls.Add(header);

            _statusLbl = new Label();
            _statusLbl.Text = "سيتم إزالة البرنامج واختصارات سطح المكتب وقائمة كليك يمين الويندوز من جهازك.";
            _statusLbl.Location = new Point(22, 82);
            _statusLbl.Size = new Size(415, 42);
            _statusLbl.ForeColor = Color.FromArgb(203, 213, 225);
            this.Controls.Add(_statusLbl);

            _wipeDataChk = new CheckBox();
            _wipeDataChk.Text = "حذف بيانات تسجيل الدخول والإعدادات المحفوظة أيضاً";
            _wipeDataChk.Location = new Point(22, 130);
            _wipeDataChk.Size = new Size(410, 26);
            _wipeDataChk.ForeColor = Color.FromArgb(248, 250, 252);
            this.Controls.Add(_wipeDataChk);

            _bar = new ProgressBar();
            _bar.Location = new Point(22, 168);
            _bar.Size = new Size(415, 16);
            _bar.Visible = false;
            this.Controls.Add(_bar);

            _uninstallBtn = new Button();
            _uninstallBtn.Text = "إزالة التثبيت الآن";
            _uninstallBtn.Location = new Point(22, 202);
            _uninstallBtn.Size = new Size(165, 36);
            _uninstallBtn.BackColor = Color.FromArgb(220, 38, 38);
            _uninstallBtn.ForeColor = Color.White;
            _uninstallBtn.FlatStyle = FlatStyle.Flat;
            _uninstallBtn.FlatAppearance.BorderSize = 0;
            _uninstallBtn.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            _uninstallBtn.Click += OnUninstallClick;
            this.Controls.Add(_uninstallBtn);

            _cancelBtn = new Button();
            _cancelBtn.Text = "إلغاء";
            _cancelBtn.Location = new Point(200, 202);
            _cancelBtn.Size = new Size(100, 36);
            _cancelBtn.BackColor = Color.FromArgb(30, 41, 59);
            _cancelBtn.ForeColor = Color.White;
            _cancelBtn.FlatStyle = FlatStyle.Flat;
            _cancelBtn.Click += (s, e) => this.Close();
            this.Controls.Add(_cancelBtn);
        }

        private void OnUninstallClick(object sender, EventArgs e)
        {
            _uninstallBtn.Enabled = false;
            _cancelBtn.Enabled = false;
            _wipeDataChk.Enabled = false;
            _bar.Visible = true;
            _bar.Style = ProgressBarStyle.Marquee;
            _statusLbl.Text = "جاري إزالة الملفات وتنظيف الاختصارات...";

            bool wipe = _wipeDataChk.Checked;
            ThreadPool.QueueUserWorkItem(_ =>
            {
                Program.PerformUninstall(_installDir, wipe);
                this.Invoke((MethodInvoker)delegate
                {
                    _bar.Style = ProgressBarStyle.Blocks;
                    _bar.Value = 100;
                    MessageBox.Show(this, "تمت إزالة تثبيت برنامج Printing All Pro بنجاح.", "اكتمل الإلغاء",
                        MessageBoxButtons.OK, MessageBoxIcon.Information);
                    this.Close();
                });
            });
        }
    }
}
