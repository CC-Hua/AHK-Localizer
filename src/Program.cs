// AutoHotkey一键汉化工具 - 单文件零依赖版（C# WinForms / .NET Framework 4.8 系统自带）
// 所有汉化资源以 ZIP 数据内嵌在 exe 中，运行时不释放临时文件；
// 仅首次备份时在 exe 同目录生成 backup\ 目录。
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("AutoHotkey一键汉化工具")]
[assembly: AssemblyDescription("AutoHotkey 一键汉化工具（单文件零依赖版）")]
[assembly: AssemblyProduct("AutoHotkey一键汉化工具")]
[assembly: AssemblyVersion("2.0.35.0")]
[assembly: AssemblyFileVersion("2.0.35.0")]
[assembly: AssemblyInformationalVersion("v2.0.35")]

namespace AhkLocalizer
{
    internal static class Res
    {
        private static readonly object Sync = new object();
        private static ZipArchive _zip;
        private static Stream _stream;

        private static void Ensure()
        {
            if (_zip != null) return;
            _stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("AHKResources.zip");
            if (_stream == null) throw new InvalidOperationException("内置资源缺失");
            _zip = new ZipArchive(_stream, ZipArchiveMode.Read, false);
        }

        public static bool Exists(string path)
        {
            lock (Sync)
            {
                Ensure();
                return _zip.GetEntry(path) != null;
            }
        }

        public static byte[] ReadBytes(string path)
        {
            lock (Sync)
            {
                Ensure();
                ZipArchiveEntry e = _zip.GetEntry(path);
                if (e == null) return null;
                using (Stream s = e.Open())
                using (MemoryStream ms = new MemoryStream())
                {
                    s.CopyTo(ms);
                    return ms.ToArray();
                }
            }
        }

        public static string ReadText(string path)
        {
            byte[] b = ReadBytes(path);
            if (b == null) return null;
            return Encoding.UTF8.GetString(b).TrimStart('\uFEFF');
        }

        public static bool ExtractTo(string path, string dest)
        {
            lock (Sync)
            {
                Ensure();
                ZipArchiveEntry e = _zip.GetEntry(path);
                if (e == null) return false;
                using (Stream s = e.Open())
                using (FileStream fs = new FileStream(dest, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    s.CopyTo(fs);
                }
                return true;
            }
        }
    }

    internal class LogEntry
    {
        public string Text;
        public Color? Fore;
        public Color? Back;
        public bool Bold;
    }

    internal class ManifestItem
    {
        public string SrcName;
        public string Rel;
        public ManifestItem(string src, string rel) { SrcName = src; Rel = rel; }
    }

    internal class Module
    {
        public string Key;
        public string Label;
        public string ResSub;
        public List<ManifestItem> Items = new List<ManifestItem>();
        public Module(string key, string label, string resSub)
        {
            Key = key; Label = label; ResSub = resSub;
        }
    }

    internal class OrderedTotals
    {
        private readonly List<string> _keys = new List<string>();
        private readonly Dictionary<string, int> _map = new Dictionary<string, int>();

        public int Count { get { return _keys.Count; } }

        public void Add(string k, int v)
        {
            if (!_map.ContainsKey(k)) { _keys.Add(k); _map[k] = 0; }
            _map[k] += v;
        }

        public void Merge(OrderedTotals other)
        {
            if (other == null) return;
            foreach (string k in other._keys) Add(k, other._map[k]);
        }

        public string Format()
        {
            List<string> parts = new List<string>();
            foreach (string k in _keys) parts.Add(k + " " + _map[k]);
            return string.Join("，", parts.ToArray());
        }
    }

    internal static class MenuReg
    {
        private const string SHELL = @"Software\Classes\AutoHotkeyScript\shell";
        private const string PARENT = "AHKMenu";
        private const string SUBKEY = PARENT + @"\ExtendedSubCommandsKey\Shell";

        private static readonly string[][] VERBS = new string[][]
        {
            new string[] { "UIAccess", "使用 UI 访问权限运行", "1" },
            new string[] { "edit", "编辑脚本", "2" },
            new string[] { "Compile", "编译脚本", "3" },
            new string[] { "Compile-Gui", "编译脚本（GUI）...", "4" },
        };

        private static readonly string[][] KEEP = new string[][]
        {
            new string[] { "Open", "运行脚本" },
            new string[] { "RunAs", null },
        };

        private static readonly string[] STALE_SIDS = new string[]
        {
            "1", "2", "3", "4", "Open", "RunAs", "UIAccess", "Edit", "Compile", "CompileGui", "Run", "Admin"
        };

        [DllImport("shell32.dll")]
        private static extern void SHChangeNotify(int eventId, int flags, IntPtr item1, IntPtr item2);

        private static void Notify()
        {
            try { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); } catch { }
        }

        private static string CmdOf(string verb)
        {
            try
            {
                using (RegistryKey k = Registry.ClassesRoot.OpenSubKey(@"AutoHotkeyScript\shell\" + verb + @"\command"))
                {
                    if (k == null) return null;
                    object v = k.GetValue("");
                    return v as string;
                }
            }
            catch { return null; }
        }

        public static bool IsZh()
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(SHELL + "\\" + PARENT))
                {
                    return k != null;
                }
            }
            catch { return false; }
        }

        private static void DeleteTree(string subkey)
        {
            try { Registry.CurrentUser.DeleteSubKeyTree(subkey, false); } catch { }
        }

        private static void DeleteValueIfExists(string subkey, string name)
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(subkey, true))
                {
                    if (k != null) k.DeleteValue(name, false);
                }
            }
            catch { }
        }

        public static bool Backup(string backupReg)
        {
            string dir = Path.GetDirectoryName(backupReg);
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            StringBuilder sb = new StringBuilder();
            sb.Append("Windows Registry Editor Version 5.00\r\n\r\n");
            sb.Append("[-HKEY_CURRENT_USER\\" + SHELL + "\\" + PARENT + "]\r\n");
            foreach (string sid in STALE_SIDS)
            {
                sb.Append("[-HKEY_CURRENT_USER\\" + SHELL + "\\AHKMenu_" + sid + "]\r\n");
            }
            sb.Append("\r\n");
            List<string> allVerbs = new List<string>();
            foreach (string[] v in VERBS) allVerbs.Add(v[0]);
            foreach (string[] v in KEEP) allVerbs.Add(v[0]);
            foreach (string verb in allVerbs)
            {
                sb.Append("[HKEY_CURRENT_USER\\" + SHELL + "\\" + verb + "]\r\n");
                sb.Append("\"ProgrammaticAccessOnly\"=-\r\n\r\n");
            }
            sb.Append("[HKEY_CURRENT_USER\\" + SHELL + "\\Open]\r\n");
            sb.Append("\"MUIVerb\"=-\r\n\r\n");
            File.WriteAllText(backupReg, sb.ToString(), Encoding.Unicode);
            return true;
        }

        public static KeyValuePair<bool, string> ApplyZh()
        {
            try
            {
                // 0) 清理旧结构：删除 AHKMenu_* 残留键与 AHKMenu 整键
                try
                {
                    using (RegistryKey sk = Registry.CurrentUser.OpenSubKey(SHELL))
                    {
                        if (sk != null)
                        {
                            foreach (string name in sk.GetSubKeyNames())
                            {
                                if (name.StartsWith("AHKMenu_", StringComparison.Ordinal))
                                    DeleteTree(SHELL + "\\" + name);
                            }
                        }
                    }
                }
                catch { }
                DeleteTree(SHELL + "\\" + PARENT);

                // 1) 隐藏折叠 verb
                foreach (string[] v in VERBS)
                {
                    using (RegistryKey k = Registry.CurrentUser.CreateSubKey(SHELL + "\\" + v[0]))
                    {
                        k.SetValue("ProgrammaticAccessOnly", "", RegistryValueKind.String);
                    }
                }

                // 1b) 顶层保留 verb：清除 ProgrammaticAccessOnly；Open 另设 MUIVerb 汉化
                foreach (string[] v in KEEP)
                {
                    DeleteValueIfExists(SHELL + "\\" + v[0], "ProgrammaticAccessOnly");
                    if (v[1] != null)
                    {
                        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(SHELL + "\\" + v[0]))
                        {
                            k.SetValue("MUIVerb", v[1], RegistryValueKind.String);
                        }
                    }
                }

                // 2) 父级联菜单
                string parent = SHELL + "\\" + PARENT;
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(parent))
                {
                    k.SetValue("MUIVerb", "AutoHotkey 脚本", RegistryValueKind.String);
                    k.SetValue("Icon", @"C:\Program Files\AutoHotkey\UX\AutoHotkeyUX.exe,0", RegistryValueKind.String);
                    k.SetValue("ExtendedSubCommandsKey",
                        SHELL.Replace("Software\\Classes\\", "") + "\\" + PARENT + "\\ExtendedSubCommandsKey",
                        RegistryValueKind.String);
                }

                // 3) ExtendedSubCommandsKey 子键树
                foreach (string[] v in VERBS)
                {
                    string verb = v[0], zh = v[1], sid = v[2];
                    string cmd = CmdOf(verb);
                    string sub = SHELL + "\\" + SUBKEY + "\\" + sid;
                    using (RegistryKey k = Registry.CurrentUser.CreateSubKey(sub))
                    {
                        k.SetValue("MUIVerb", zh, RegistryValueKind.String);
                    }
                    if (!string.IsNullOrEmpty(cmd))
                    {
                        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(sub + "\\command"))
                        {
                            k.SetValue("", cmd, RegistryValueKind.String);
                        }
                    }
                }
                Notify();
                return new KeyValuePair<bool, string>(true,
                    "右键菜单已汉化：「运行脚本」「以管理员身份运行」置顶，其余 4 项折叠按顺序排列");
            }
            catch (Exception e)
            {
                return new KeyValuePair<bool, string>(false, e.Message);
            }
        }

        public static KeyValuePair<bool, string> Restore(string backupReg)
        {
            if (string.IsNullOrEmpty(backupReg) || !File.Exists(backupReg))
                return new KeyValuePair<bool, string>(false, "没有注册表备份文件");
            try
            {
                DeleteTree(SHELL + "\\" + PARENT);
                foreach (string sid in STALE_SIDS) DeleteTree(SHELL + "\\AHKMenu_" + sid);
                foreach (string[] v in VERBS) DeleteValueIfExists(SHELL + "\\" + v[0], "ProgrammaticAccessOnly");
                foreach (string[] v in KEEP) DeleteValueIfExists(SHELL + "\\" + v[0], "ProgrammaticAccessOnly");
                DeleteValueIfExists(SHELL + "\\Open", "MUIVerb");
                Notify();
                return new KeyValuePair<bool, string>(true, "右键菜单注册表已还原");
            }
            catch (Exception e)
            {
                return new KeyValuePair<bool, string>(false, e.Message);
            }
        }
    }

    internal class FlatButton : Button
    {
        public FlatButton(string text)
        {
            Text = text;
            FlatStyle = FlatStyle.Flat;
            FlatAppearance.BorderSize = 1;
            FlatAppearance.BorderColor = Color.FromArgb(217, 222, 229);
            FlatAppearance.MouseOverBackColor = Color.FromArgb(234, 242, 251);
            FlatAppearance.MouseDownBackColor = Color.FromArgb(214, 230, 248);
            BackColor = Color.White;
            ForeColor = Color.FromArgb(31, 41, 55);
            Font = new Font("Microsoft YaHei UI", 11F);
            Cursor = Cursors.Hand;
            UseVisualStyleBackColor = false;
        }
    }

    internal class CardButton : Control
    {
        private readonly string _title;
        private readonly string _subtitle;
        private readonly string _symbol;
        private readonly Color _color;
        private readonly Font _titleFont = new Font("Microsoft YaHei UI", 12F, FontStyle.Bold);
        private readonly Font _subFont = new Font("Microsoft YaHei UI", 9F);
        private readonly Font _symFont = new Font("Segoe UI Symbol", 23F, FontStyle.Bold);
        private bool _hover;
        private readonly Action _click;

        public CardButton(string title, string subtitle, Color color, string symbol, Action click)
        {
            _title = title; _subtitle = subtitle; _color = color; _symbol = symbol; _click = click;
            BackColor = Color.FromArgb(244, 246, 249);
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            Cursor = Cursors.Hand;
            TabStop = true;
        }

        private static GraphicsPath RoundRect(RectangleF r, float radius)
        {
            float d = radius * 2F;
            GraphicsPath p = new GraphicsPath();
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.Clear(BackColor);

            RectangleF card = new RectangleF(1.5F, 1.5F, Width - 4F, Height - 4F);
            using (GraphicsPath p = RoundRect(card, 11F))
            using (SolidBrush fill = new SolidBrush(Color.White))
            using (Pen border = new Pen(_hover ? _color : Color.FromArgb(227, 230, 234), 1F))
            {
                g.FillPath(fill, p);
                g.DrawPath(border, p);
            }

            RectangleF icon = new RectangleF(15F, 17F, 50F, 50F);
            using (GraphicsPath ip = RoundRect(icon, 13F))
            using (SolidBrush ib = new SolidBrush(_color))
            {
                g.FillPath(ib, ip);
            }
            using (StringFormat sf = new StringFormat())
            using (SolidBrush wb = new SolidBrush(Color.White))
            {
                sf.Alignment = StringAlignment.Center;
                sf.LineAlignment = StringAlignment.Center;
                g.DrawString(_symbol, _symFont, wb, new RectangleF(15F, 16F, 50F, 50F), sf);
            }

            using (StringFormat sf = new StringFormat())
            using (SolidBrush tb = new SolidBrush(Color.FromArgb(31, 41, 55)))
            using (SolidBrush sb = new SolidBrush(Color.FromArgb(138, 148, 163)))
            {
                sf.Alignment = StringAlignment.Near;
                sf.LineAlignment = StringAlignment.Center;
                sf.Trimming = StringTrimming.EllipsisCharacter;
                sf.FormatFlags = StringFormatFlags.NoWrap;
                g.DrawString(_title, _titleFont, tb, new RectangleF(79F, 12F, Math.Max(10F, Width - 90F), 28F), sf);
                g.DrawString(_subtitle, _subFont, sb, new RectangleF(79F, 40F, Math.Max(10F, Width - 90F), 22F), sf);
            }
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            _hover = true; Invalidate(); base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            _hover = false; Invalidate(); base.OnMouseLeave(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Left && _click != null) _click();
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            if ((e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space) && _click != null)
            {
                e.Handled = true;
                _click();
            }
        }
    }

    internal class MainForm : Form
    {
        private const string AppVersion = "v2.0.35";
        private static readonly string[] Markers = new string[]
        {
            @"UX\AutoHotkeyUX.exe", @"v2\AutoHotkey64.exe", @"Compiler\Ahk2Exe.exe",
            @"v2\AutoHotkey32.exe", @"v2\AutoHotkey64_UIA.exe",
            @"v1.1.37.02\AutoHotkeyU64.exe", @"v1.1.37.02\AutoHotkeyU32.exe"
        };

        private readonly string _appDir;
        private readonly List<Module> _modules = new List<Module>();
        private readonly ConcurrentQueue<LogEntry> _msgq = new ConcurrentQueue<LogEntry>();
        private readonly Font _font = new Font("Microsoft YaHei UI", 11F);
        private readonly Font _fontBold = new Font("Microsoft YaHei UI", 11F, FontStyle.Bold);
        private readonly Font _fontTitle = new Font("Microsoft YaHei UI", 17F, FontStyle.Bold);
        private readonly Font _fontTarget = new Font("Microsoft YaHei UI", 13F);
        private readonly Font _fontTargetBold = new Font("Microsoft YaHei UI", 13F, FontStyle.Bold);
        private readonly Font _fontVersion = new Font("Microsoft YaHei UI", 9F);
        private readonly Font _fontLog = new Font("Consolas", 11F);
        private readonly Font _fontLogBold = new Font("Consolas", 11F, FontStyle.Bold);

        private TextBox _targetBox;
        private RichTextBox _logBox;
        private Label _versionLabel;
        private Panel _cardsPanel;
        private Panel _dirRow;
        private Panel _btnRow;
        private Panel _logPanel;
        private System.Windows.Forms.Timer _pollTimer;
        private System.Windows.Forms.Timer _startupTimer;
        private volatile bool _busy;

        public MainForm()
        {
            _appDir = Path.GetDirectoryName(Application.ExecutablePath);
            Text = "AutoHotkey一键汉化工具";
            BackColor = Color.FromArgb(244, 246, 249);
            Font = _font;
            AutoScaleMode = AutoScaleMode.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(860, 600);
            MinimumSize = new Size(760, 560);
            try
            {
                Icon ico = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                if (ico != null) Icon = ico;
            }
            catch { }

            LoadManifests();
            BuildUi();

            _pollTimer = new System.Windows.Forms.Timer();
            _pollTimer.Interval = 100;
            _pollTimer.Tick += delegate { PollLog(); };
            _pollTimer.Start();

            _startupTimer = new System.Windows.Forms.Timer();
            _startupTimer.Interval = 300;
            _startupTimer.Tick += delegate
            {
                _startupTimer.Stop();
                StartupLocate();
            };
            _startupTimer.Start();

            Resize += delegate { LayoutChildren(); };
            LayoutChildren();
            SetStatus("状态：就绪，请点击上方操作");
        }

        private void LoadManifests()
        {
            _modules.Add(new Module("gui", "GUI脚本", "gui"));
            _modules.Add(new Module("tray", "托盘菜单", "tray"));
            _modules.Add(new Module("help", "帮助文档", "help"));
            foreach (Module m in _modules)
            {
                string txt = Res.ReadText(m.ResSub + "/manifest.txt");
                if (txt == null) { m.Items = new List<ManifestItem>(); continue; }
                foreach (string raw in txt.Split(new char[] { '\n' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    string line = raw.Trim();
                    if (line.Length == 0) continue;
                    int p = line.IndexOf('|');
                    if (p >= 0)
                        m.Items.Add(new ManifestItem(line.Substring(0, p).Trim(), line.Substring(p + 1).Trim()));
                    else
                        m.Items.Add(new ManifestItem(Path.GetFileName(line), line));
                }
            }
        }

        private void BuildUi()
        {
            // ---- 顶部标题 ----
            Label title = new Label();
            title.Text = "AutoHotkey一键汉化工具";
            title.AutoSize = true;
            title.Font = _fontTitle;
            title.ForeColor = Color.FromArgb(31, 41, 55);
            title.BackColor = BackColor;
            title.Location = new Point(14, 8);
            Controls.Add(title);

            Label subtitle = new Label();
            subtitle.Text = "扁平化控制面板 · 一键完成备份 / 注入 / 回滚 / 校验（含右键菜单）";
            subtitle.AutoSize = true;
            subtitle.Font = _font;
            subtitle.ForeColor = Color.FromArgb(122, 132, 148);
            subtitle.BackColor = BackColor;
            subtitle.Location = new Point(14, title.Location.Y + title.PreferredHeight + 4);
            Controls.Add(subtitle);

            // ---- 卡片式操作区 ----
            int cardsY = subtitle.Location.Y + subtitle.PreferredHeight + 10;
            _cardsPanel = new Panel();
            _cardsPanel.BackColor = BackColor;
            _cardsPanel.Location = new Point(14, cardsY);
            _cardsPanel.Size = new Size(832, 168);
            _cardsPanel.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Controls.Add(_cardsPanel);

            TableLayoutPanel cards = new TableLayoutPanel();
            cards.Dock = DockStyle.Fill;
            cards.BackColor = BackColor;
            cards.ColumnCount = 2;
            cards.RowCount = 2;
            cards.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            cards.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50F));
            cards.RowStyles.Add(new RowStyle(SizeType.Absolute, 84F));
            cards.RowStyles.Add(new RowStyle(SizeType.Absolute, 84F));
            _cardsPanel.Controls.Add(cards);

            string[][] specs = new string[][]
            {
                new string[] { "1 一键备份", "保存原版，可随时回滚", "46", "134", "222", "⬇", "backup", "10", "8" },
                new string[] { "2 一键注入", "写入汉化，注入前查备份", "39", "174", "96", "✓", "inject", "0", "8" },
                new string[] { "3 一键回滚", "还原原版，撤销汉化", "243", "156", "18", "⬆", "rollback", "10", "0" },
                new string[] { "4 一键校验", "比对当前文件状态", "142", "68", "173", "◎", "verify", "0", "0" },
            };
            for (int i = 0; i < specs.Length; i++)
            {
                string[] s = specs[i];
                string act = s[6];
                CardButton card = new CardButton(s[0], s[1],
                    Color.FromArgb(int.Parse(s[2]), int.Parse(s[3]), int.Parse(s[4])), s[5],
                    delegate { RunAction(act); });
                card.Margin = new Padding(int.Parse(s[7]), 0, int.Parse(s[8]), 8);
                card.Dock = DockStyle.Fill;
                cards.Controls.Add(card, i % 2, i / 2);
            }

            // ---- 目标目录 ----
            _dirRow = new Panel();
            _dirRow.BackColor = BackColor;
            _dirRow.Location = new Point(14, _cardsPanel.Bottom + 4);
            _dirRow.Size = new Size(832, 38);
            _dirRow.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Controls.Add(_dirRow);

            TableLayoutPanel dirLayout = new TableLayoutPanel();
            dirLayout.Dock = DockStyle.Fill;
            dirLayout.ColumnCount = 2;
            dirLayout.RowCount = 1;
            dirLayout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            dirLayout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F));
            dirLayout.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
            Label dirLabel = new Label();
            dirLabel.Text = "目标目录：";
            dirLabel.AutoSize = true;
            dirLabel.Font = _fontTargetBold;
            dirLabel.ForeColor = Color.FromArgb(31, 41, 55);
            dirLabel.BackColor = BackColor;
            dirLabel.Anchor = AnchorStyles.Left;
            dirLabel.Margin = new Padding(0, 0, 4, 0);
            dirLayout.Controls.Add(dirLabel, 0, 0);

            _targetBox = new TextBox();
            _targetBox.Font = _fontTarget;
            _targetBox.BorderStyle = BorderStyle.FixedSingle;
            _targetBox.Dock = DockStyle.Fill;
            _targetBox.Margin = new Padding(0, 3, 0, 3);
            _targetBox.Text = Environment.GetEnvironmentVariable("AHK_TARGET") ?? @"C:\Program Files\AutoHotkey";
            dirLayout.Controls.Add(_targetBox, 1, 0);
            _dirRow.Controls.Add(dirLayout);

            // ---- 功能按钮行 ----
            _btnRow = new Panel();
            _btnRow.BackColor = BackColor;
            _btnRow.Location = new Point(14, _dirRow.Bottom + 4);
            _btnRow.Size = new Size(832, 36);
            _btnRow.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Controls.Add(_btnRow);

            TableLayoutPanel btns = new TableLayoutPanel();
            btns.Dock = DockStyle.Fill;
            btns.ColumnCount = 4;
            btns.RowCount = 1;
            for (int i = 0; i < 4; i++) btns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 25F));
            btns.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
            string[] btnTexts = new string[] { "刷新日志", "关于", "自动定位", "选择目录…" };
            for (int i = 0; i < 4; i++)
            {
                int idx = i;
                FlatButton b = new FlatButton(btnTexts[i]);
                b.Dock = DockStyle.Fill;
                b.Margin = new Padding(0, 0, i < 3 ? 6 : 0, 0);
                b.Click += delegate
                {
                    if (idx == 0) LogOverview();
                    else if (idx == 1) ShowAbout();
                    else if (idx == 2) AutoLocate(false);
                    else ChooseTarget();
                };
                btns.Controls.Add(b, i, 0);
            }
            _btnRow.Controls.Add(btns);

            // ---- 日志标题 ----
            Label logTitle = new Label();
            logTitle.Text = "日志（初始化概览 / 执行详情 / 结果报告）";
            logTitle.AutoSize = true;
            logTitle.Font = _fontBold;
            logTitle.ForeColor = Color.FromArgb(31, 41, 55);
            logTitle.BackColor = BackColor;
            logTitle.Location = new Point(14, _btnRow.Bottom + 6);
            Controls.Add(logTitle);

            // ---- 深色日志区 ----
            _logPanel = new Panel();
            _logPanel.BackColor = Color.FromArgb(32, 36, 43);
            _logPanel.Location = new Point(14, logTitle.Location.Y + logTitle.PreferredHeight + 4);
            _logPanel.Size = new Size(832, 190);
            _logPanel.Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right;
            _logPanel.Padding = new Padding(8, 6, 4, 6);
            Controls.Add(_logPanel);

            _logBox = new RichTextBox();
            _logBox.Dock = DockStyle.Fill;
            _logBox.BackColor = Color.FromArgb(32, 36, 43);
            _logBox.ForeColor = Color.FromArgb(215, 222, 232);
            _logBox.BorderStyle = BorderStyle.None;
            _logBox.Font = _fontLog;
            _logBox.ReadOnly = true;
            _logBox.WordWrap = false;
            _logBox.DetectUrls = false;
            _logBox.ScrollBars = RichTextBoxScrollBars.Both;
            _logBox.ShortcutsEnabled = true;
            _logPanel.Controls.Add(_logBox);

            // ---- 右下角版本号 ----
            _versionLabel = new Label();
            _versionLabel.Text = AppVersion;
            _versionLabel.AutoSize = true;
            _versionLabel.Font = _fontVersion;
            _versionLabel.ForeColor = Color.FromArgb(154, 163, 176);
            _versionLabel.BackColor = BackColor;
            Controls.Add(_versionLabel);
            _versionLabel.BringToFront();
        }

        private void LayoutChildren()
        {
            int w = ClientSize.Width;
            int h = ClientSize.Height;
            _cardsPanel.Width = Math.Max(100, w - 28);
            _dirRow.Width = Math.Max(100, w - 28);
            _btnRow.Width = Math.Max(100, w - 28);
            _logPanel.Width = Math.Max(100, w - 28);
            _logPanel.Height = Math.Max(100, h - _logPanel.Top - 34);
            _versionLabel.Location = new Point(w - 18 - _versionLabel.Width, h - 24);
        }

        // ---------- 资源路径 ----------
        private string AppDirPath { get { return _appDir; } }
        private string BackupDirPath { get { return Path.Combine(_appDir, "backup"); } }
        private string MenuBackupPath { get { return Path.Combine(BackupDirPath, "_menu_registry.reg"); } }

        private string BackupPath(Module m, string rel)
        {
            return Path.Combine(BackupDirPath, rel);
        }

        private string SrcResPath(Module m, string srcName, string rel)
        {
            if (m.Key == "gui") return m.ResSub + "/localized/" + rel.Replace('\\', '/');
            if (m.Key == "help") return m.ResSub + "/localized/" + srcName;
            return m.ResSub + "/patched/" + srcName;
        }

        private string TargetPath(string target, string rel)
        {
            return Path.Combine(target, rel);
        }

        // ---------- 通用文件操作 ----------
        private static string Sha256Hex(string path)
        {
            using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            using (SHA256 sha = SHA256.Create())
            {
                byte[] h = sha.ComputeHash(fs);
                return BitConverter.ToString(h).Replace("-", "").ToLowerInvariant();
            }
        }

        private static void CopyFilePreserve(string src, string dst)
        {
            string parent = Path.GetDirectoryName(dst);
            if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
            using (FileStream sfs = new FileStream(src, FileMode.Open, FileAccess.Read, FileShare.Read))
            using (FileStream dfs = new FileStream(dst, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                sfs.CopyTo(dfs);
            }
            try { File.SetLastWriteTimeUtc(dst, File.GetLastWriteTimeUtc(src)); } catch { }
            try { File.SetCreationTimeUtc(dst, File.GetCreationTimeUtc(src)); } catch { }
        }

        private int ScoreInstall(string dir)
        {
            try
            {
                if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir)) return 0;
                int n = 0;
                foreach (string mk in Markers)
                {
                    if (File.Exists(Path.Combine(dir, mk))) n++;
                }
                return n;
            }
            catch { return 0; }
        }

        private List<KeyValuePair<string, int>> FindAhkInstalls()
        {
            Dictionary<string, int> found = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            Action<string> consider = delegate(string d)
            {
                try
                {
                    if (string.IsNullOrEmpty(d)) return;
                    string full = Path.GetFullPath(d.Trim());
                    if (Directory.Exists(full))
                    {
                        int s = ScoreInstall(full);
                        if (s > 0) found[full] = s;
                    }
                }
                catch { }
            };

            // 1) 注册表
            try
            {
                RegistryHive[] hives = new RegistryHive[] { RegistryHive.LocalMachine, RegistryHive.CurrentUser };
                RegistryView[] views = new RegistryView[] { RegistryView.Registry64, RegistryView.Registry32 };
                foreach (RegistryHive hive in hives)
                {
                    foreach (RegistryView view in views)
                    {
                        try
                        {
                            using (RegistryKey baseKey = RegistryKey.OpenBaseKey(hive, view))
                            using (RegistryKey k = baseKey.OpenSubKey(@"SOFTWARE\AutoHotkey"))
                            {
                                if (k != null)
                                {
                                    string val = k.GetValue("InstallDir") as string;
                                    if (!string.IsNullOrEmpty(val)) consider(val);
                                }
                            }
                        }
                        catch { }
                    }
                }
            }
            catch { }

            // 2) 常见固定位置
            string pf = Environment.GetEnvironmentVariable("ProgramFiles") ?? @"C:\Program Files";
            string pf86 = Environment.GetEnvironmentVariable("ProgramFiles(x86)") ?? @"C:\Program Files (x86)";
            string lad = Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "";
            consider(Path.Combine(pf, "AutoHotkey"));
            consider(Path.Combine(pf86, "AutoHotkey"));
            if (!string.IsNullOrEmpty(lad)) consider(Path.Combine(lad, "Programs", "AutoHotkey"));
            consider(@"C:\Program Files\AutoHotkey");

            // 3) 扫一层 Program Files 下的 AutoHotkey* 目录
            HashSet<string> roots = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            roots.Add(pf); roots.Add(pf86);
            foreach (string rootDir in roots)
            {
                try
                {
                    if (!Directory.Exists(rootDir)) continue;
                    foreach (string name in Directory.GetDirectories(rootDir))
                    {
                        string leaf = Path.GetFileName(name);
                        if (leaf.StartsWith("AutoHotkey", StringComparison.OrdinalIgnoreCase)) consider(name);
                    }
                }
                catch { }
            }

            List<KeyValuePair<string, int>> list = new List<KeyValuePair<string, int>>(found);
            list.Sort(delegate(KeyValuePair<string, int> a, KeyValuePair<string, int> b)
            {
                return b.Value.CompareTo(a.Value);
            });
            return list;
        }

        // ---------- 日志 ----------
        private void LogLine(string text)
        {
            _msgq.Enqueue(new LogEntry { Text = text ?? "" });
        }

        private void LogHighlight(string text, Color fore, Color back)
        {
            _msgq.Enqueue(new LogEntry
            {
                Text = text ?? "",
                Fore = fore,
                Back = back,
                Bold = true
            });
        }

        private void LogReport(string text)
        {
            LogHighlight(text, Color.FromArgb(255, 214, 102), Color.FromArgb(62, 54, 34));
        }

        private void PollLog()
        {
            LogEntry entry;
            bool any = false;
            while (_msgq.TryDequeue(out entry))
            {
                try
                {
                    _logBox.SelectionStart = _logBox.TextLength;
                    _logBox.SelectionLength = 0;
                    _logBox.SelectionFont = entry.Bold ? _fontLogBold : _fontLog;
                    _logBox.SelectionColor = entry.Fore ?? Color.FromArgb(215, 222, 232);
                    _logBox.SelectionBackColor = entry.Back ?? Color.FromArgb(32, 36, 43);
                    _logBox.AppendText(entry.Text + "\n");
                    any = true;
                }
                catch { }
            }
            if (any)
            {
                try
                {
                    _logBox.SelectionStart = _logBox.TextLength;
                    _logBox.SelectionLength = 0;
                    _logBox.SelectionFont = _fontLog;
                    _logBox.SelectionColor = Color.FromArgb(215, 222, 232);
                    _logBox.SelectionBackColor = Color.FromArgb(32, 36, 43);
                    _logBox.ScrollToCaret();
                }
                catch { }
            }
        }

        private void SetStatus(string text)
        {
            if (IsDisposed) return;
            LogLine(text);
        }

        private string ActionName(string action)
        {
            switch (action)
            {
                case "backup": return "备份";
                case "inject": return "注入";
                case "rollback": return "回滚";
                case "verify": return "校验";
            }
            return action;
        }

        // ---------- 启动定位 / 按钮 ----------
        private void StartupLocate()
        {
            string cur = _targetBox.Text.Trim();
            if (!Directory.Exists(cur) || ScoreInstall(cur) == 0)
            {
                LogLine("[定位] 默认目录无效或不完整，自动扫描安装目录…");
                if (!AutoLocate(true))
                {
                    LogLine("[定位] 自动扫描未找到，请手动选择目录");
                    LogOverview();
                }
                return;
            }
            LogLine("[定位] 默认目录有效：" + _targetBox.Text.Trim());
            LogOverview();
        }

        private bool AutoLocate(bool silent)
        {
            List<KeyValuePair<string, int>> results = FindAhkInstalls();
            if (results.Count == 0)
            {
                if (!silent)
                {
                    MessageBox.Show(this,
                        "未能自动定位 AutoHotkey 安装目录。\n" +
                        "已检查：注册表、Program Files、%LOCALAPPDATA%\\Programs。\n" +
                        "请手动点击「选择目录…」指定。",
                        "未找到 AutoHotkey", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                return false;
            }
            string best = results[0].Key;
            int score = results[0].Value;
            string cur = _targetBox.Text.Trim();
            bool same = false;
            try { same = string.Equals(Path.GetFullPath(cur).TrimEnd('\\'), best.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase); }
            catch { same = false; }
            if (same)
            {
                LogLine("[定位] 当前目录已是最佳匹配：" + best + "（命中 " + score + " 项）");
                return true;
            }
            _targetBox.Text = best;
            if (results.Count > 1)
            {
                List<string> others = new List<string>();
                for (int i = 1; i < results.Count && i <= 3; i++)
                    others.Add(results[i].Key + "（" + results[i].Value + "）");
                LogLine("[定位] 找到 " + results.Count + " 个候选，已选 " + best + "（命中 " + score + " 项）；其他：" + string.Join("、", others.ToArray()));
            }
            else
            {
                LogLine("[定位] 已定位 AutoHotkey 安装目录：" + best + "（命中 " + score + " 项）");
            }
            LogOverview();
            return true;
        }

        private void ChooseTarget()
        {
            using (FolderBrowserDialog dlg = new FolderBrowserDialog())
            {
                dlg.Description = "选择 AutoHotkey 安装目录";
                dlg.ShowNewFolderButton = false;
                string cur = _targetBox.Text.Trim();
                if (Directory.Exists(cur)) dlg.SelectedPath = cur;
                if (dlg.ShowDialog(this) == DialogResult.OK)
                {
                    string picked = dlg.SelectedPath;
                    try { picked = Path.GetFullPath(picked); } catch { }
                    _targetBox.Text = picked;
                    LogLine("[目标] 已切换为：" + _targetBox.Text.Trim());
                    LogOverview();
                }
            }
        }

        // ---------- 关于 ----------
        private void ShowAbout()
        {
            using (AboutForm f = new AboutForm())
            {
                f.Icon = Icon;
                f.ShowDialog(this);
            }
        }

        // ---------- 统一操作 ----------
        private void RunAction(string action)
        {
            if (_busy) return;
            string target = _targetBox.Text.Trim();
            if (!Directory.Exists(target))
            {
                MessageBox.Show(this,
                    "目标目录不存在：\n" + target + "\n请点击“选择目录”。",
                    "目标目录无效", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }

            if (action == "inject")
            {
                List<string> missing = new List<string>();
                foreach (Module m in _modules)
                {
                    foreach (ManifestItem it in m.Items)
                    {
                        if (!File.Exists(BackupPath(m, it.Rel)))
                            missing.Add("[" + m.Label + "] " + it.Rel);
                    }
                }
                if (missing.Count > 0)
                {
                    int n = missing.Count;
                    IEnumerable<string> head = n > 6 ? missing.Take(6) : missing;
                    string preview = string.Join("\n", head.ToArray()) + (n > 6 ? "\n…" : "");
                    MessageBox.Show(this,
                        "以下 " + n + " 个文件还没有备份：\n\n" + preview + "\n\n" +
                        "为防止无法还原，请先点击 [1 一键备份] 生成备份，再进行注入。",
                        "缺少备份，注入已停止", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    SetStatus("状态：注入已停止（缺少备份）");
                    LogLine("[阻止] 缺少备份，注入已停止：");
                    foreach (string r in missing) LogLine("        - " + r);
                    return;
                }
            }

            _busy = true;
            string name = ActionName(action);
            SetStatus("状态：正在" + name + "…");
            Thread t = new Thread(delegate() { Worker(action, target); });
            t.IsBackground = true;
            t.Start();
        }

        private void Worker(string action, string target)
        {
            OrderedTotals totals = new OrderedTotals();
            try
            {
                foreach (Module m in _modules)
                {
                    OrderedTotals r;
                    if (action == "backup") r = DoBackup(m, target);
                    else if (action == "inject") r = DoInject(m, target);
                    else if (action == "rollback") r = DoRollback(m, target);
                    else r = DoVerify(m, target);
                    totals.Merge(r);
                }
                OrderedTotals mr = DoMenu(action);
                if (mr != null) totals.Merge(mr);
                if (totals.Count > 0)
                {
                    LogLine("");
                    LogReport("===== 执行报告 [" + ActionName(action) + "]：模块 " + _modules.Count +
                              "，" + totals.Format() + " =====");
                }
            }
            catch (Exception e)
            {
                LogLine("[异常] " + action + " 失败：" + e.Message);
            }
            finally
            {
                try
                {
                    BeginInvoke((Action)delegate
                    {
                        _busy = false;
                        SetStatus("状态：" + ActionName(action) + "完成");
                        LogOverview();
                    });
                }
                catch { _busy = false; }
            }
        }

        // ---------- 右键菜单 ----------
        private OrderedTotals DoMenu(string action)
        {
            string bk = MenuBackupPath;
            LogLine("\n===== [右键菜单] " + action + " =====");
            OrderedTotals t = new OrderedTotals();
            try
            {
                if (action == "backup")
                {
                    if (File.Exists(bk))
                    {
                        LogLine("[跳过] 右键菜单已备份：_menu_registry.reg");
                        t.Add("菜单跳过", 1);
                        return t;
                    }
                    if (MenuReg.Backup(bk))
                    {
                        LogLine("[成功] 右键菜单注册表已备份：_menu_registry.reg");
                        t.Add("菜单备份", 1);
                        return t;
                    }
                    LogLine("[失败] 右键菜单注册表备份失败");
                    t.Add("菜单失败", 1);
                    return t;
                }
                if (action == "inject")
                {
                    if (!File.Exists(bk))
                    {
                        LogLine("[跳过] 无右键菜单备份，跳过菜单汉化（请先点 [1 一键备份]）");
                        t.Add("菜单跳过", 1);
                        return t;
                    }
                    KeyValuePair<bool, string> r = MenuReg.ApplyZh();
                    LogLine((r.Key ? "[成功] " : "[失败] ") + r.Value);
                    t.Add(r.Key ? "菜单汉化" : "菜单失败", 1);
                    return t;
                }
                if (action == "rollback")
                {
                    if (!File.Exists(bk))
                    {
                        LogLine("[跳过] 无右键菜单备份，跳过菜单还原");
                        t.Add("菜单跳过", 1);
                        return t;
                    }
                    KeyValuePair<bool, string> r = MenuReg.Restore(bk);
                    LogLine((r.Key ? "[成功] " : "[失败] ") + r.Value);
                    t.Add(r.Key ? "菜单还原" : "菜单失败", 1);
                    return t;
                }
                if (action == "verify")
                {
                    bool zh = MenuReg.IsZh();
                    LogLine((zh ? "[汉化] " : "[原版] ") + "右键菜单" +
                        (zh ? "（已折叠为「AutoHotkey 脚本」子菜单）" : "（未折叠，显示英文）"));
                    t.Add(zh ? "菜单汉化" : "菜单原版", 1);
                    return t;
                }
            }
            catch (Exception e)
            {
                LogLine("[异常] 右键菜单 " + action + " 失败：" + e.Message);
                t.Add("菜单失败", 1);
                return t;
            }
            return t;
        }

        // ---------- 三个文件模块操作 ----------
        private OrderedTotals DoBackup(Module m, string target)
        {
            LogLine("\n===== [" + m.Label + "] 备份 =====");
            int ok = 0, skip = 0, miss = 0;
            foreach (ManifestItem it in m.Items)
            {
                string s = TargetPath(target, it.Rel);
                string d = BackupPath(m, it.Rel);
                if (!File.Exists(s)) { LogLine("[缺失] " + it.Rel); miss++; continue; }
                if (File.Exists(d)) { LogLine("[跳过] 已备份 " + it.Rel); skip++; continue; }
                try
                {
                    CopyFilePreserve(s, d);
                    LogLine("[成功] " + it.Rel);
                    ok++;
                }
                catch (Exception e)
                {
                    LogLine("[失败] " + it.Rel + "：" + e.Message);
                    miss++;
                }
            }
            LogLine("完成：备份 " + ok + "，跳过 " + skip + "，缺失 " + miss);
            OrderedTotals t = new OrderedTotals();
            t.Add("备份", ok); t.Add("跳过", skip); t.Add("缺失", miss);
            return t;
        }

        private OrderedTotals DoInject(Module m, string target)
        {
            LogLine("\n===== [" + m.Label + "] 注入 =====");
            List<string> nobk = new List<string>();
            foreach (ManifestItem it in m.Items)
            {
                if (!File.Exists(BackupPath(m, it.Rel))) nobk.Add(it.Rel);
            }
            if (nobk.Count > 0)
            {
                LogLine("[阻止] 缺少备份，注入取消：");
                foreach (string r in nobk) LogLine("        - " + r);
                OrderedTotals tb = new OrderedTotals();
                tb.Add("注入", 0); tb.Add("阻止", nobk.Count);
                return tb;
            }
            int ok = 0, fail = 0;
            foreach (ManifestItem it in m.Items)
            {
                string resPath = SrcResPath(m, it.SrcName, it.Rel);
                string d = TargetPath(target, it.Rel);
                if (!Res.Exists(resPath))
                {
                    LogLine("[缺失] 汉化源：" + it.SrcName);
                    fail++;
                    continue;
                }
                try
                {
                    string parent = Path.GetDirectoryName(d);
                    if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
                    bool okw = Res.ExtractTo(resPath, d);
                    if (!okw) throw new IOException("写入失败");
                    LogLine("[成功] " + it.Rel);
                    ok++;
                }
                catch (Exception e)
                {
                    LogLine("[失败] " + it.Rel + "：" + e.Message);
                    fail++;
                }
            }
            LogLine("完成：注入 " + ok + "，失败 " + fail);
            OrderedTotals t = new OrderedTotals();
            t.Add("注入", ok); t.Add("失败", fail);
            return t;
        }

        private OrderedTotals DoRollback(Module m, string target)
        {
            LogLine("\n===== [" + m.Label + "] 回滚 =====");
            if (!Directory.Exists(BackupDirPath))
            {
                LogLine("[失败] 没有备份目录：" + BackupDirPath);
                OrderedTotals t0 = new OrderedTotals();
                t0.Add("还原", 0); t0.Add("失败", m.Items.Count);
                return t0;
            }
            int ok = 0, fail = 0;
            foreach (ManifestItem it in m.Items)
            {
                string s = BackupPath(m, it.Rel);
                string d = TargetPath(target, it.Rel);
                if (!File.Exists(s))
                {
                    LogLine("[缺失] 备份：" + it.Rel);
                    fail++;
                    continue;
                }
                try
                {
                    CopyFilePreserve(s, d);
                    LogLine("[成功] " + it.Rel);
                    ok++;
                }
                catch (Exception e)
                {
                    LogLine("[失败] " + it.Rel + "：" + e.Message);
                    fail++;
                }
            }
            LogLine("完成：还原 " + ok + "，失败 " + fail);
            OrderedTotals t = new OrderedTotals();
            t.Add("还原", ok); t.Add("失败", fail);
            return t;
        }

        private OrderedTotals DoVerify(Module m, string target)
        {
            LogLine("\n===== [" + m.Label + "] 校验 =====");
            int orig = 0, zh = 0, other = 0, miss = 0;
            foreach (ManifestItem it in m.Items)
            {
                string tPath = TargetPath(target, it.Rel);
                string bPath = BackupPath(m, it.Rel);
                string resPath = SrcResPath(m, it.SrcName, it.Rel);
                if (!File.Exists(tPath))
                {
                    LogLine("[缺失] 目标：" + it.Rel); miss++; continue;
                }
                if (!File.Exists(bPath))
                {
                    LogLine("[警告] 无备份：" + it.Rel); miss++; continue;
                }
                try
                {
                    string state;
                    string th = Sha256Hex(tPath);
                    if (th == Sha256Hex(bPath)) state = "原版";
                    else if (Res.Exists(resPath) && th == Sha256HexFromRes(resPath)) state = "汉化";
                    else state = "其他";
                    if (state == "原版") orig++;
                    else if (state == "汉化") zh++;
                    else other++;
                    LogLine("[" + state + "] " + it.Rel);
                }
                catch (Exception e)
                {
                    LogLine("[错误] " + it.Rel + "：" + e.Message); other++;
                }
            }
            LogLine("汇总：原版 " + orig + "，汉化 " + zh + "，其他 " + other + "，缺失 " + miss);
            OrderedTotals t = new OrderedTotals();
            t.Add("原版", orig); t.Add("汉化", zh); t.Add("其他", other); t.Add("缺失", miss);
            return t;
        }

        private static string Sha256HexFromRes(string resPath)
        {
            byte[] data = Res.ReadBytes(resPath);
            if (data == null) throw new FileNotFoundException(resPath);
            using (SHA256 sha = SHA256.Create())
            {
                byte[] h = sha.ComputeHash(data);
                return BitConverter.ToString(h).Replace("-", "").ToLowerInvariant();
            }
        }

        // ---------- 概览 ----------
        private void LogOverview()
        {
            string target = _targetBox.Text.Trim();
            int n = 0, nbk = 0, nsrc = 0;
            int orig = 0, zh = 0, other = 0, miss = 0;
            foreach (Module m in _modules)
            {
                foreach (ManifestItem it in m.Items)
                {
                    n++;
                    string b = BackupPath(m, it.Rel);
                    string rp = SrcResPath(m, it.SrcName, it.Rel);
                    bool hasBk = File.Exists(b);
                    bool hasSrc = Res.Exists(rp);
                    if (hasBk) nbk++;
                    if (hasSrc) nsrc++;
                    string t = TargetPath(target, it.Rel);
                    if (!Directory.Exists(target) || !File.Exists(t)) { miss++; continue; }
                    try
                    {
                        string th = Sha256Hex(t);
                        if (hasBk && th == Sha256Hex(b)) orig++;
                        else if (hasSrc && th == Sha256HexFromRes(rp)) zh++;
                        else other++;
                    }
                    catch { other++; }
                }
            }
            LogLine("[定位] 目标目录：" + target + "（命中 " + ScoreInstall(target) + " 项）");
            LogLine("[提示] 注入前会检查备份；请先点 [1 一键备份] 生成备份");
            LogLine("[备份状态] 已备份 " + nbk + "/" + n + "，缺备份 " + (n - nbk));
            LogLine("[汉化源状态] 已就绪 " + nsrc + "/" + n + "，缺失 " + (n - nsrc));
            LogLine("[安装目录汉化状态] 原版 " + orig + "，汉化 " + zh + "，其他 " + other + "，缺失 " + miss);
            bool mzh = MenuReg.IsZh();
            LogLine("[右键菜单状态] " + (mzh ? "已汉化并折叠" : "未汉化（英文原版）") +
                    "（备份 " + (File.Exists(MenuBackupPath) ? "有" : "无") + "）");
            // 最后一行高亮显示汉化是否成功
            bool success = (n > 0 && zh == n && mzh);
            if (success)
            {
                LogHighlight("===== 汉化成功：" + zh + "/" + n + " 个文件已汉化，右键菜单已汉化 =====",
                    Color.FromArgb(126, 231, 135), Color.FromArgb(23, 58, 41));
            }
            else
            {
                LogHighlight("===== 汉化未成功：汉化 " + zh + "/" + n + "（原版 " + orig + "，其他 " +
                    other + "，缺失 " + miss + "），右键菜单" + (mzh ? "已汉化" : "未汉化") + " =====",
                    Color.FromArgb(255, 138, 128), Color.FromArgb(74, 31, 31));
            }
        }
    }

    internal class AboutForm : Form
    {
        public AboutForm()
        {
            Text = "关于";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.CenterParent;
            BackColor = Color.White;
            AutoScaleMode = AutoScaleMode.None;
            Font = new Font("Microsoft YaHei UI", 11F);

            int padX = 24, y = 20;
            int maxW = 640;
            Font fTitle = new Font("Microsoft YaHei UI", 15F, FontStyle.Bold);
            Font fNorm = new Font("Microsoft YaHei UI", 11F);
            Font fBold = new Font("Microsoft YaHei UI", 11F, FontStyle.Bold);

            Label title = AddLine("AutoHotkey一键汉化工具", fTitle, Color.FromArgb(26, 26, 26), padX, ref y, maxW);
            y += 6;

            string[] lines = new string[]
            {
                "",
                "功能说明",
                "· 单页操作：备份 / 注入 / 回滚 / 校验 一次处理全部 32 个文件",
                "· 帮助文档：v1/v2 的 AutoHotkey.chm 替换为官方社区简体中文版",
                "· 右键菜单：同步汉化并折叠为「AutoHotkey 脚本」子菜单",
                "· Compiler\\Ahk2Exe.exe 为界面 + 托盘超集汉化版",
                "  （基于官方 1.1.37.02a2 源码重编译）",
                "· 自动定位安装目录；注入前强制检查备份，保证可回滚",
                "· 仅修改所选目录内的受控文件；备份保存在程序目录 backup\\ 下",
                "",
                "适配版本",
                "· AutoHotkey v2.0.35（UX 启动器 / v2 主程序与 UIA / 32 位版 / 托盘菜单）",
                "· AutoHotkey v1.1.37.02（U64 / U32 / A32 及其 UIA 版托盘菜单）",
                "· Compiler\\Ahk2Exe.exe 1.1.37.02a2（界面 + 托盘汉化）",
                "· 17 个汉化脚本（7 个 ui-* GUI + 10 个安装/启动/关联脚本）",
                "· 帮助文档：v1 中文 CHM=1.1.37.02；v2 中文 CHM=2.0.19（社区翻译版，略滞后）",
            };
            foreach (string t in lines)
            {
                if (t.Length == 0) { y += 8; continue; }
                bool isHead = (t == "功能说明");
                AddLine(t, isHead ? fBold : fNorm, isHead ? Color.FromArgb(26, 26, 26) : Color.FromArgb(51, 51, 51), padX, ref y, maxW);
            }

            y += 6;
            Panel sep = new Panel();
            sep.BackColor = Color.FromArgb(220, 220, 220);
            sep.Location = new Point(padX, y);
            sep.Size = new Size(maxW, 1);
            Controls.Add(sep);
            y += 10;

            string[] dis = new string[]
            {
                "免责声明",
                "· 本工具为非官方第三方辅助程序，与 AutoHotkey 官方无关；",
                "· 汉化会修改目标目录内的原版文件并使 exe 数字签名失效，",
                "  可能触发杀毒软件提示或影响自动更新，风险请自行评估；",
                "· 注入前请务必确认已生成备份（工具会在缺备份时阻止注入）；",
                "· 因使用本工具造成的任何数据丢失或软件异常，由使用者自行承担；",
                "· 右键菜单汉化/还原写入 HKCU 注册表（免管理员权限），随备份一并保存，可回滚；",
                "· 如需恢复，请使用 [3 回滚] 从 backup\\ 目录还原原版文件与右键菜单。",
            };
            foreach (string t in dis)
            {
                bool isHead = (t == "免责声明");
                AddLine(t, isHead ? fBold : fNorm, isHead ? Color.FromArgb(26, 26, 26) : Color.FromArgb(138, 74, 0), padX, ref y, maxW);
            }

            y += 14;
            FlatButton ok = new FlatButton("确定");
            ok.Size = new Size(100, 32);
            ok.Location = new Point((maxW + padX * 2 - 100) / 2, y);
            ok.Click += delegate { Close(); };
            Controls.Add(ok);

            ClientSize = new Size(maxW + padX * 2, y + 32 + 24);
            AcceptButton = ok;
            CancelButton = ok;
        }

        private Label AddLine(string text, Font font, Color color, int x, ref int y, int maxW)
        {
            Label lbl = new Label();
            lbl.AutoSize = true;
            lbl.MaximumSize = new Size(maxW, 0);
            lbl.Text = text;
            lbl.Font = font;
            lbl.ForeColor = color;
            lbl.BackColor = Color.White;
            lbl.Location = new Point(x, y);
            Controls.Add(lbl);
            y += lbl.PreferredSize.Height + 3;
            return lbl;
        }
    }

    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                Application.Run(new MainForm());
            }
            catch (Exception ex)
            {
                MessageBox.Show("程序启动失败：\n" + ex.Message, "AutoHotkey一键汉化工具",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }
    }
}
