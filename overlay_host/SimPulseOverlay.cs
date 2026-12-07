using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SimPulseOverlay
{
    public struct HitRect
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    public class OverlayForm : Form
    {
        private readonly string _uiUrl;
        private readonly int _targetPid;
        private readonly string _userDataDir;
        private readonly bool _standalone;

        private WebView2 _webView;
        private IntPtr _targetHwnd = IntPtr.Zero;
        private System.Windows.Forms.Timer _syncTimer;
        private readonly object _rectLock = new object();
        private List<HitRect> _hitRects = new List<HitRect>();
        private bool _isTransparent = true;
        private bool _inputFocused = false;
        private bool _overlayVisible = true;
        private Rectangle _lastClientRect = Rectangle.Empty;
        private bool _webViewReady = false;
        private bool _shuttingDown = false;

        // Win32 Constants
        private const int GWL_EXSTYLE = -20;
        private const int WS_EX_LAYERED = 0x00080000;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int WS_EX_NOACTIVATE = 0x08000000;
        private const int WM_MOUSEACTIVATE = 0x0021;
        private const int MA_NOACTIVATE = 3;
        private const int MA_ACTIVATE = 1;
        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_NOMOVE = 0x0002;
        private const uint SWP_NOSIZE = 0x0001;
        private const uint SWP_SHOWWINDOW = 0x0040;
        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        private static readonly IntPtr HWND_NOTOPMOST = new IntPtr(-2);

        [StructLayout(LayoutKind.Sequential)]
        private struct MARGINS
        {
            public int cxLeftWidth;
            public int cxRightWidth;
            public int cyTopHeight;
            public int cyBottomHeight;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT
        {
            public int Left;
            public int Top;
            public int Right;
            public int Bottom;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct POINT
        {
            public int X;
            public int Y;
        }

        [DllImport("dwmapi.dll")]
        private static extern int DwmExtendFrameIntoClientArea(IntPtr hWnd, ref MARGINS pMarInset);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern int GetWindowLong(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern int SetWindowLong(IntPtr hWnd, int nIndex, int dwNewLong);

        [DllImport("user32.dll")]
        private static extern bool GetClientRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll")]
        private static extern bool ClientToScreen(IntPtr hWnd, ref POINT lpPoint);

        [DllImport("user32.dll")]
        private static extern bool GetCursorPos(out POINT lpPoint);

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool IsIconic(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool IsWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll")]
        private static extern short GetAsyncKeyState(int vKey);

        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        public OverlayForm(string uiUrl, int targetPid, string userDataDir, bool standalone)
        {
            _uiUrl = uiUrl;
            _targetPid = targetPid;
            _userDataDir = userDataDir;
            _standalone = standalone;

            this.Text = "SimPulse Overlay";
            this.FormBorderStyle = FormBorderStyle.None;
            this.ShowInTaskbar = _standalone;
            this.TopMost = true;
            this.StartPosition = FormStartPosition.Manual;
            this.BackColor = Color.Black;
            this.DoubleBuffered = true;

            if (_standalone)
            {
                this.Bounds = new Rectangle(60, 40, 1536, 864);
                _isTransparent = false;
            }
            else
            {
                Rectangle screen = Screen.PrimaryScreen.Bounds;
                this.Bounds = screen;
            }

            _webView = new WebView2
            {
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = Color.Transparent
            };
            this.Controls.Add(_webView);

            this.Load += OverlayForm_Load;
            this.FormClosing += OverlayForm_FormClosing;
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                if (!_standalone)
                {
                    cp.ExStyle |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT;
                }
                return cp;
            }
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_MOUSEACTIVATE && !_standalone && !_inputFocused)
            {
                m.Result = new IntPtr(MA_NOACTIVATE);
                return;
            }
            base.WndProc(ref m);
        }

        private async void OverlayForm_Load(object sender, EventArgs e)
        {
            try
            {
                MARGINS margins = new MARGINS
                {
                    cxLeftWidth = -1,
                    cxRightWidth = -1,
                    cyTopHeight = -1,
                    cyBottomHeight = -1
                };
                DwmExtendFrameIntoClientArea(this.Handle, ref margins);

                Directory.CreateDirectory(_userDataDir);
                var envOptions = new CoreWebView2EnvironmentOptions("--disable-web-security --allow-file-access-from-files");
                var env = await CoreWebView2Environment.CreateAsync(null, _userDataDir, envOptions);
                await _webView.EnsureCoreWebView2Async(env);

                _webView.DefaultBackgroundColor = Color.Transparent;
                _webView.CoreWebView2.Settings.IsStatusBarEnabled = false;
                _webView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
                _webView.CoreWebView2.Settings.AreDevToolsEnabled = true;
                _webView.CoreWebView2.Settings.IsZoomControlEnabled = false;

                _webView.CoreWebView2.WebMessageReceived += CoreWebView2_WebMessageReceived;
                _webViewReady = true;

                _webView.CoreWebView2.Navigate(_uiUrl);

                if (!_standalone)
                {
                    _syncTimer = new System.Windows.Forms.Timer { Interval = 16 };
                    _syncTimer.Tick += SyncTimer_Tick;
                    _syncTimer.Start();
                }
            }
            catch (Exception ex)
            {
                LogError("WebView2 init failed: " + ex);
            }
        }

        private void OverlayForm_FormClosing(object sender, FormClosingEventArgs e)
        {
            _shuttingDown = true;
            if (_syncTimer != null)
            {
                _syncTimer.Stop();
                _syncTimer.Dispose();
            }
        }

        private void CoreWebView2_WebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                string msg = e.TryGetWebMessageAsString();
                if (string.IsNullOrEmpty(msg)) return;

                if (msg.StartsWith("RECTS:"))
                {
                    // Format: RECTS:l,t,r,b;l,t,r,b;...
                    string body = msg.Substring(6);
                    var list = new List<HitRect>();
                    if (!string.IsNullOrWhiteSpace(body))
                    {
                        string[] parts = body.Split(';');
                        foreach (string p in parts)
                        {
                            if (string.IsNullOrWhiteSpace(p)) continue;
                            string[] nums = p.Split(',');
                            if (nums.Length == 4)
                            {
                                int l, t, r, b;
                                if (int.TryParse(nums[0], out l) &&
                                    int.TryParse(nums[1], out t) &&
                                    int.TryParse(nums[2], out r) &&
                                    int.TryParse(nums[3], out b))
                                {
                                    list.Add(new HitRect { Left = l, Top = t, Right = r, Bottom = b });
                                }
                            }
                        }
                    }
                    lock (_rectLock)
                    {
                        _hitRects = list;
                    }
                }
                else if (msg == "FOCUS:1")
                {
                    SetInputFocus(true);
                }
                else if (msg == "FOCUS:0")
                {
                    SetInputFocus(false);
                }
                else if (msg == "REFOCUS_GAME")
                {
                    SetInputFocus(false);
                    if (_targetHwnd != IntPtr.Zero && IsWindow(_targetHwnd))
                    {
                        SetForegroundWindow(_targetHwnd);
                    }
                }
                else if (msg.StartsWith("CAPTURE:"))
                {
                    string fileName = msg.Substring(8).Trim();
                    CaptureGamePhoto(fileName);
                }
                else if (msg == "QUIT")
                {
                    this.Close();
                }
            }
            catch (Exception ex)
            {
                LogError("Message error: " + ex.Message);
            }
        }

        private void SetInputFocus(bool focused)
        {
            if (_standalone) return;
            _inputFocused = focused;
            int ex = GetWindowLong(this.Handle, GWL_EXSTYLE);
            if (focused)
            {
                ex &= ~WS_EX_NOACTIVATE;
                ex &= ~WS_EX_TRANSPARENT;
                SetWindowLong(this.Handle, GWL_EXSTYLE, ex);
                _isTransparent = false;
                SetForegroundWindow(this.Handle);
                _webView.Focus();
            }
            else
            {
                ex |= WS_EX_NOACTIVATE;
                SetWindowLong(this.Handle, GWL_EXSTYLE, ex);
                if (_targetHwnd != IntPtr.Zero && IsWindow(_targetHwnd))
                {
                    SetForegroundWindow(_targetHwnd);
                }
            }
        }

        private IntPtr FindTargetWindow()
        {
            if (_targetPid > 0)
            {
                try
                {
                    var proc = Process.GetProcessById(_targetPid);
                    if (proc.HasExited) return IntPtr.Zero;
                }
                catch
                {
                    return IntPtr.Zero;
                }
            }

            IntPtr found = IntPtr.Zero;
            EnumWindows((hWnd, lParam) =>
            {
                if (!IsWindowVisible(hWnd)) return true;
                uint pid;
                GetWindowThreadProcessId(hWnd, out pid);
                if (_targetPid > 0 && pid != (uint)_targetPid) return true;

                StringBuilder title = new StringBuilder(256);
                GetWindowText(hWnd, title, 256);
                string t = title.ToString();
                if (t.IndexOf("The Sims", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    RECT rc;
                    GetClientRect(hWnd, out rc);
                    if ((rc.Right - rc.Left) > 300 && (rc.Bottom - rc.Top) > 200)
                    {
                        found = hWnd;
                        return false;
                    }
                }
                return true;
            }, IntPtr.Zero);

            return found;
        }

        private bool _escapeWasDown = false;

        private void SyncTimer_Tick(object sender, EventArgs e)
        {
            if (_shuttingDown) return;

            // Check target window
            if (_targetHwnd == IntPtr.Zero || !IsWindow(_targetHwnd))
            {
                _targetHwnd = FindTargetWindow();
                if (_targetHwnd == IntPtr.Zero)
                {
                    if (_targetPid > 0)
                    {
                        try
                        {
                            var p = Process.GetProcessById(_targetPid);
                            if (p.HasExited)
                            {
                                this.Close();
                                return;
                            }
                        }
                        catch
                        {
                            this.Close();
                            return;
                        }
                    }
                    if (_overlayVisible)
                    {
                        this.Hide();
                        _overlayVisible = false;
                    }
                    return;
                }
            }

            // Check foreground & minimized
            bool minimized = IsIconic(_targetHwnd) || !IsWindowVisible(_targetHwnd);
            IntPtr fg = GetForegroundWindow();
            uint fgPid = 0;
            if (fg != IntPtr.Zero) GetWindowThreadProcessId(fg, out fgPid);
            uint myPid = (uint)Process.GetCurrentProcess().Id;
            uint ts4Pid = 0;
            GetWindowThreadProcessId(_targetHwnd, out ts4Pid);

            bool shouldShow = !minimized && (fg == _targetHwnd || fgPid == myPid || fgPid == ts4Pid);

            if (shouldShow && !_overlayVisible)
            {
                this.Show();
                SetWindowPos(this.Handle, HWND_TOPMOST, this.Left, this.Top, this.Width, this.Height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
                _overlayVisible = true;
            }
            else if (!shouldShow && _overlayVisible)
            {
                this.Hide();
                _overlayVisible = false;
                return;
            }

            if (!_overlayVisible) return;

            // Sync client rect of Sims 4
            RECT rc;
            if (GetClientRect(_targetHwnd, out rc))
            {
                POINT pt = new POINT { X = 0, Y = 0 };
                ClientToScreen(_targetHwnd, ref pt);
                int w = rc.Right - rc.Left;
                int h = rc.Bottom - rc.Top;
                if (w > 200 && h > 150)
                {
                    Rectangle targetRect = new Rectangle(pt.X, pt.Y, w, h);
                    if (targetRect != _lastClientRect)
                    {
                        _lastClientRect = targetRect;
                        SetWindowPos(this.Handle, HWND_TOPMOST, targetRect.X, targetRect.Y, targetRect.Width, targetRect.Height, SWP_NOACTIVATE);
                        if (_webViewReady && _webView.CoreWebView2 != null)
                        {
                            try
                            {
                                _webView.CoreWebView2.PostWebMessageAsString("VIEWPORT:" + w + "x" + h);
                            }
                            catch { }
                        }
                    }
                }
            }

            // Escape key forwarding when TS4 or overlay is active
            bool escDown = (GetAsyncKeyState(0x1B) & 0x8000) != 0;
            if (escDown && !_escapeWasDown)
            {
                if (_webViewReady && _webView.CoreWebView2 != null)
                {
                    try { _webView.CoreWebView2.PostWebMessageAsString("KEY:Escape"); } catch { }
                }
            }
            _escapeWasDown = escDown;

            // Dynamic hit-test for WS_EX_TRANSPARENT
            if (_inputFocused)
            {
                if (_isTransparent) SetClickThrough(false);
                return;
            }

            POINT cur;
            if (GetCursorPos(out cur))
            {
                int relX = cur.X - this.Left;
                int relY = cur.Y - this.Top;
                bool hit = false;
                lock (_rectLock)
                {
                    for (int i = 0; i < _hitRects.Count; i++)
                    {
                        HitRect r = _hitRects[i];
                        if (relX >= r.Left && relX <= r.Right && relY >= r.Top && relY <= r.Bottom)
                        {
                            hit = true;
                            break;
                        }
                    }
                }

                if (hit && _isTransparent)
                {
                    SetClickThrough(false);
                }
                else if (!hit && !_isTransparent)
                {
                    SetClickThrough(true);
                }
            }
        }

        private void SetClickThrough(bool clickThrough)
        {
            int ex = GetWindowLong(this.Handle, GWL_EXSTYLE);
            if (clickThrough)
                ex |= WS_EX_TRANSPARENT;
            else
                ex &= ~WS_EX_TRANSPARENT;
            SetWindowLong(this.Handle, GWL_EXSTYLE, ex);
            _isTransparent = clickThrough;
        }

        private void CaptureGamePhoto(string fileName)
        {
            try
            {
                if (string.IsNullOrEmpty(fileName) || fileName.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                    fileName = "shot_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".jpg";

                string docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
                string photosDir = Path.Combine(docs, "Electronic Arts", "The Sims 4", "SimPulseData", "photos");
                Directory.CreateDirectory(photosDir);
                string outPath = Path.Combine(photosDir, fileName);

                Rectangle bounds = _lastClientRect != Rectangle.Empty ? _lastClientRect : this.Bounds;
                if (bounds.Width < 100 || bounds.Height < 100) bounds = Screen.PrimaryScreen.Bounds;

                // Briefly hide overlay so the camera shot captures clean game world
                bool wasVis = this.Visible;
                if (wasVis) this.Hide();
                Application.DoEvents();
                Thread.Sleep(55);

                using (Bitmap raw = new Bitmap(bounds.Width, bounds.Height))
                {
                    using (Graphics g = Graphics.FromImage(raw))
                    {
                        g.CopyFromScreen(bounds.Left, bounds.Top, 0, 0, bounds.Size);
                    }
                    int outW = 960;
                    int outH = Math.Max(360, (int)(outW * ((double)bounds.Height / bounds.Width)));
                    using (Bitmap resized = new Bitmap(outW, outH))
                    {
                        using (Graphics gr = Graphics.FromImage(resized))
                        {
                            gr.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                            gr.DrawImage(raw, 0, 0, outW, outH);
                        }
                        resized.Save(outPath, System.Drawing.Imaging.ImageFormat.Jpeg);
                    }
                }

                if (wasVis)
                {
                    this.Show();
                    SetWindowPos(this.Handle, HWND_TOPMOST, this.Left, this.Top, this.Width, this.Height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
                }

                if (_webViewReady && _webView.CoreWebView2 != null)
                {
                    _webView.CoreWebView2.PostWebMessageAsString("CAPTURED:" + fileName);
                }
            }
            catch (Exception ex)
            {
                LogError("Capture failed: " + ex.Message);
                if (_webViewReady && _webView.CoreWebView2 != null)
                {
                    try { _webView.CoreWebView2.PostWebMessageAsString("CAPTURED_ERR:" + ex.Message); } catch { }
                }
            }
        }

        private static void LogError(string msg)
        {
            try
            {
                string logPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "simpulse_overlay.log");
                File.AppendAllText(logPath, DateTime.Now.ToString("s") + " " + msg + Environment.NewLine);
            }
            catch { }
        }
    }

    static class Program
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        static void Main(string[] args)
        {
            // Single-instance mutex
            bool createdNew;
            using (var mutex = new Mutex(true, "Local\\SimPulseOverlay_SingleInstance_Mutex", out createdNew))
            {
                if (!createdNew) return;

                try { SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                string uiUrl = "http://127.0.0.1:41937/ui/index.html";
                int targetPid = 0;
                string userDataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SimPulseOverlay", "WebView2Data");
                bool standalone = false;

                for (int i = 0; i < args.Length; i++)
                {
                    if (args[i] == "--url" && i + 1 < args.Length) uiUrl = args[++i];
                    else if (args[i] == "--pid" && i + 1 < args.Length) int.TryParse(args[++i], out targetPid);
                    else if (args[i] == "--userdata" && i + 1 < args.Length) userDataDir = args[++i];
                    else if (args[i] == "--standalone") standalone = true;
                }

                Application.Run(new OverlayForm(uiUrl, targetPid, userDataDir, standalone));
            }
        }
    }
}
