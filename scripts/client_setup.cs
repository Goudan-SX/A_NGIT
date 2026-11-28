using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;

namespace GuardianAI
{
    public class InstallerForm : Form
    {
        private TextBox pathBox;
        private TextBox serverBox;
        private Label status;
        private Button installButton;

        public InstallerForm()
        {
            Text = "Guardian-AI 客户端安装";
            ClientSize = new Size(660, 350);
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            Font = new Font("Microsoft YaHei UI", 9F);
            AutoScaleMode = AutoScaleMode.Dpi;

            Label l1 = new Label();
            l1.Text = "安装目录";
            l1.SetBounds(24, 28, 95, 24);
            Controls.Add(l1);

            pathBox = new TextBox();
            pathBox.SetBounds(125, 25, 410, 28);
            string def = "D:\\Guardian-AI\\client";
            if (!Directory.Exists("D:\\")) def = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Guardian-AI");
            pathBox.Text = def;
            Controls.Add(pathBox);

            Button browse = new Button();
            browse.Text = "浏览…";
            browse.SetBounds(545, 24, 85, 30);
            browse.Click += delegate {
                FolderBrowserDialog d = new FolderBrowserDialog();
                if (d.ShowDialog() == DialogResult.OK) pathBox.Text = d.SelectedPath;
            };
            Controls.Add(browse);

            Label l2 = new Label();
            l2.Text = "服务器地址";
            l2.SetBounds(24, 82, 95, 24);
            Controls.Add(l2);

            serverBox = new TextBox();
            serverBox.SetBounds(125, 79, 505, 28);
            serverBox.Text = "https://goudan.tailf0dbf6.ts.net";
            Controls.Add(serverBox);

            Label note = new Label();
            note.Text = "填写管理员提供的公网地址。本客户端不安装数据库，所有数据统一保存在服务器。";
            note.SetBounds(125, 116, 505, 44);
            note.ForeColor = Color.FromArgb(90, 100, 115);
            Controls.Add(note);

            installButton = new Button();
            installButton.Text = "开始安装";
            installButton.SetBounds(125, 180, 150, 42);
            installButton.Click += Install;
            Controls.Add(installButton);

            status = new Label();
            status.Text = "选择安装位置并确认服务器地址";
            status.SetBounds(24, 250, 600, 50);
            Controls.Add(status);

            AcceptButton = installButton;
        }

        private void Install(object sender, EventArgs e)
        {
            try
            {
                string link = PerformInstall(pathBox.Text.Trim(), serverBox.Text.Trim().TrimEnd('/'));
                status.Text = "安装完成：" + link;
                DialogResult r = MessageBox.Show("安装完成，是否现在打开 Guardian-AI？", "Guardian-AI", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r == DialogResult.Yes)
                {
                    string browser = FindBrowser();
                    string url = serverBox.Text.Trim().TrimEnd('/');
                    if (browser.Length > 0) Process.Start(browser, "--app=\"" + url + "\"");
                    else Process.Start(url);
                }
            }
            catch (Exception ex)
            {
                status.Text = "安装失败：" + ex.Message;
                MessageBox.Show(ex.Message, "安装失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        public static string PerformInstall(string target, string url)
        {
            if (target == null || target.Length == 0) throw new Exception("请填写安装目录");
            if (url == null || url.Length == 0) throw new Exception("请填写服务器地址");
            Uri uri;
            if (!Uri.TryCreate(url, UriKind.Absolute, out uri) || (uri.Scheme != "http" && uri.Scheme != "https"))
                throw new Exception("服务器地址必须以 http:// 或 https:// 开头");

            Directory.CreateDirectory(target);

            string iconSrc = Path.Combine(Application.StartupPath, "guardian.ico");
            string iconDst = Path.Combine(target, "guardian.ico");
            if (File.Exists(iconSrc)) File.Copy(iconSrc, iconDst, true);

            string cfg = "{\r\n  \"server_url\": \"" + url.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\",\r\n  \"installed_at\": \"" + DateTime.Now.ToString("s") + "\"\r\n}\r\n";
            File.WriteAllText(Path.Combine(target, "client_config.json"), cfg, new UTF8Encoding(false));

            string browser = FindBrowser();
            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string link = Path.Combine(desktop, "Guardian-AI.lnk");
            CreateShortcut(link, browser, url, target, iconDst);
            string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
            if (programs.Length > 0) CreateShortcut(Path.Combine(programs, "Guardian-AI.lnk"), browser, url, target, iconDst);
            return link;
        }

        private static string FindBrowser()
        {
            string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
            string pf86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
            string[] list = new string[] {
                Path.Combine(pf86, "Microsoft\\Edge\\Application\\msedge.exe"),
                Path.Combine(pf, "Microsoft\\Edge\\Application\\msedge.exe"),
                Path.Combine(pf, "Google\\Chrome\\Application\\chrome.exe"),
                Path.Combine(pf86, "Google\\Chrome\\Application\\chrome.exe")
            };
            foreach (string p in list) if (File.Exists(p)) return p;
            return "";
        }

        private static void CreateShortcut(string link, string browser, string url, string workdir, string icon)
        {
            if (browser.Length == 0)
            {
                string u = link.Replace(".lnk", ".url");
                File.WriteAllText(u, "[InternetShortcut]\r\nURL=" + url + "\r\nIconFile=" + icon + "\r\nIconIndex=0\r\n", new UTF8Encoding(false));
                return;
            }
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            object shell = Activator.CreateInstance(t);
            object sc = t.InvokeMember("CreateShortcut", System.Reflection.BindingFlags.InvokeMethod, null, shell, new object[] { link });
            Type st = sc.GetType();
            st.InvokeMember("TargetPath", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { browser });
            st.InvokeMember("Arguments", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { "--app=\"" + url + "\"" });
            st.InvokeMember("WorkingDirectory", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { workdir });
            if (File.Exists(icon)) st.InvokeMember("IconLocation", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { icon + ",0" });
            st.InvokeMember("Description", System.Reflection.BindingFlags.SetProperty, null, sc, new object[] { "Guardian-AI" });
            st.InvokeMember("Save", System.Reflection.BindingFlags.InvokeMethod, null, sc, null);
        }
    }

    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            if (args.Length >= 2)
            {
                try { InstallerForm.PerformInstall(args[0], args[1]); }
                catch (Exception ex)
                {
                    try { File.WriteAllText(Path.Combine(Path.GetTempPath(), "guardian-client-install-error.log"), ex.ToString(), new UTF8Encoding(false)); } catch { }
                }
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm());
        }
    }
}
