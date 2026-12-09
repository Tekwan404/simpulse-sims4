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
        private readonly string _bridgeToken = Environment.GetEnvironmentVariable("SIMPULSE_BRIDGE_TOKEN");
        private readonly string _captureDir = Environment.GetEnvironmentVariable("SIMPULSE_CAPTURE_DIR");
        private readonly int _targetPid;
        private static bool IsBridgeUri(string value, bool documentOnly)
        {
            Uri u;
            return Uri.TryCreate(value, UriKind.Absolute, out u) && u.Scheme == "http" &&
                u.Host == "127.0.0.1" && u.Port == 41937 && u.UserInfo.Length == 0 &&
                (!documentOnly || (u.AbsolutePath == "/ui/index.html" && u.Query.Length == 0));
        }
        private readonly string _userDataDir;
        private readonly bool _standalone;

        private WebView2 _webView;
        private IntPtr _targetHwnd = IntPtr.Zero;
        private System.Windows.Forms.Timer _syncTimer;
        private System.Windows.Forms.Timer _clickWatchTimer;
        private string _lastRectsKey = "";
        private readonly List<HitRect> _currentHitRects = new List<HitRect>();
        private bool _simMenuOpen = false;
        private bool _lbtnWasDown = false;
        private bool _rbtnWasDown = false;
        private bool _overlayVisible = true;
        private Rectangle _lastClientRect = Rectangle.Empty;
        private bool _webViewReady = false;
        private bool _shuttingDown = false;
        private bool _escapeWasDown = false;
        private int _hideMissCount = 0;
        private readonly Dictionary<uint, string> _pidNameCache = new Dictionary<uint, string>();
        private readonly uint _myPid;

        // Win32 Constants
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int RGN_OR = 2;
        private const int SW_HIDE = 0;
        private const int SW_SHOWNOACTIVATE = 4;
        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_SHOWWINDOW = 0x0040;
        private const uint GA_ROOT = 2;
        private const uint GA_ROOTOWNER = 3;
        private const uint GW_OWNER = 4;
        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);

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

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);

        [DllImport("dwmapi.dll")]
        private static extern int DwmExtendFrameIntoClientArea(IntPtr hWnd, ref MARGINS pMarInset);

        [DllImport("gdi32.dll")]
        private static extern IntPtr CreateRectRgn(int nLeftRect, int nTopRect, int nRightRect, int nBottomRect);

        [DllImport("gdi32.dll")]
        private static extern IntPtr CreateEllipticRgn(int nLeftRect, int nTopRect, int nRightRect, int nBottomRect);

        [DllImport("gdi32.dll")]
        private static extern IntPtr CreateRoundRectRgn(int nLeftRect, int nTopRect, int nRightRect, int nBottomRect, int nWidthEllipse, int nHeightEllipse);

        [DllImport("gdi32.dll")]
        private static extern int CombineRgn(IntPtr hrgnDest, IntPtr hrgnSrc1, IntPtr hrgnSrc2, int fnCombineMode);

        [DllImport("gdi32.dll")]
        private static extern bool DeleteObject(IntPtr hObject);

        [DllImport("user32.dll")]
        private static extern int SetWindowRgn(IntPtr hWnd, IntPtr hRgn, bool bRedraw);

        [DllImport("user32.dll")]
        private static extern bool GetClientRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll")]
        private static extern bool ClientToScreen(IntPtr hWnd, ref POINT lpPoint);

        [DllImport("user32.dll")]
        private static extern bool ScreenToClient(IntPtr hWnd, ref POINT lpPoint);

        [DllImport("user32.dll")]
        private static extern bool GetCursorPos(out POINT lpPoint);

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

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

        [DllImport("user32.dll")]
        private static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);

        [DllImport("user32.dll")]
        private static extern IntPtr GetAncestor(IntPtr hWnd, uint gaFlags);

        [DllImport("user32.dll")]
        private static extern bool IsChild(IntPtr hWndParent, IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern IntPtr GetWindow(IntPtr hWnd, uint uCmd);

        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        public OverlayForm(string uiUrl, int targetPid, string userDataDir, bool standalone)
        {
            _uiUrl = uiUrl;
            _targetPid = targetPid;
            _userDataDir = userDataDir;
            _standalone = standalone;
            _myPid = (uint)Process.GetCurrentProcess().Id;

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
            }
            else
            {
                this.Bounds = Screen.PrimaryScreen.Bounds;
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
                    cp.ExStyle |= WS_EX_TOOLWINDOW;
                }
                return cp;
            }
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

                // Start with an empty region until JS reports exact visible widget rects
                if (!_standalone)
                {
                    IntPtr emptyRgn = CreateRectRgn(0, 0, 0, 0);
                    SetWindowRgn(this.Handle, emptyRgn, true);
                }

                Directory.CreateDirectory(_userDataDir);
                if (!IsBridgeUri(_uiUrl, true)) throw new InvalidOperationException("Unexpected overlay URL");
                var env = await CoreWebView2Environment.CreateAsync(null, _userDataDir);
                await _webView.EnsureCoreWebView2Async(env);

                _webView.DefaultBackgroundColor = Color.Transparent;
                _webView.CoreWebView2.Settings.IsStatusBarEnabled = false;
                _webView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
                _webView.CoreWebView2.Settings.AreDevToolsEnabled = false;
                _webView.CoreWebView2.Settings.IsZoomControlEnabled = false;

                var core = _webView.CoreWebView2;
                core.NavigationStarting += delegate(object obj, CoreWebView2NavigationStartingEventArgs ev)
                {
                    if (!IsBridgeUri(ev.Uri, true)) ev.Cancel = true;
                    _webViewReady = false;
                };
                core.FrameNavigationStarting += delegate(object obj, CoreWebView2NavigationStartingEventArgs ev) { ev.Cancel = true; };
                core.NewWindowRequested += delegate(object obj, CoreWebView2NewWindowRequestedEventArgs ev) { ev.Handled = true; };
                core.PermissionRequested += delegate(object obj, CoreWebView2PermissionRequestedEventArgs ev) { ev.State = CoreWebView2PermissionState.Deny; };
                core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
                core.WebResourceRequested += delegate(object obj, CoreWebView2WebResourceRequestedEventArgs ev)
                {
                    if (!IsBridgeUri(ev.Request.Uri, false)) {
                        ev.Response = env.CreateWebResourceResponse(null, 403, "Forbidden", "");
                        return;
                    }
                    var path = new Uri(ev.Request.Uri).AbsolutePath;
                    if (path == "/api/overlay/heartbeat" && !_standalone &&
                        (!_overlayVisible || _targetHwnd == IntPtr.Zero || IsIconic(_targetHwnd) || !IsWindow(_targetHwnd) ||
                         !_webViewReady || _currentHitRects.Count == 0 || !IsRelatedForeground(GetForegroundWindow(), (uint)_targetPid))) {
                        ev.Response = env.CreateWebResourceResponse(null, 503, "Not ready", "");
                        return;
                    }
                    if (path.StartsWith("/api/", StringComparison.Ordinal) && !string.IsNullOrEmpty(_bridgeToken))
                        ev.Request.Headers.SetHeader("X-SimPulse-Bridge", _bridgeToken);
                };
                _webView.CoreWebView2.WebMessageReceived += CoreWebView2_WebMessageReceived;
                _webView.CoreWebView2.NavigationCompleted += CoreWebView2_NavigationCompleted;
                _webView.CoreWebView2.Navigate(_uiUrl);

                if (!_standalone)
                {
                    // Lightweight 150ms sync timer (zero cursor polling, zero WS_EX_TRANSPARENT toggling!)
                    _syncTimer = new System.Windows.Forms.Timer { Interval = 150 };
                    _syncTimer.Tick += SyncTimer_Tick;
                    _syncTimer.Start();

                    // Active ONLY while radial Sim menu is open: detects clicks outside menu rects on first click
                    _clickWatchTimer = new System.Windows.Forms.Timer { Interval = 40 };
                    _clickWatchTimer.Tick += ClickWatchTimer_Tick;
                }
            }
            catch (Exception ex)
            {
                LogError("WebView2 init failed: " + ex);
            }
        }

        private void CoreWebView2_NavigationCompleted(object sender, CoreWebView2NavigationCompletedEventArgs e)
        {
            _webViewReady = e.IsSuccess && IsBridgeUri(_webView.CoreWebView2.Source, true);
            if (_webViewReady && _webView.CoreWebView2 != null)
            {
                try { _webView.CoreWebView2.PostWebMessageAsString("HOST_READY"); } catch { }
                int w = _lastClientRect.Width > 0 ? _lastClientRect.Width : this.Width;
                int h = _lastClientRect.Height > 0 ? _lastClientRect.Height : this.Height;
                if (w > 200 && h > 150)
                {
                    try { _webView.CoreWebView2.PostWebMessageAsString("VIEWPORT:" + w + "x" + h); } catch { }
                }
            }
        }

        private void OverlayForm_FormClosing(object sender, FormClosingEventArgs e)
        {
            _shuttingDown = true;
            if (_clickWatchTimer != null)
            {
                _clickWatchTimer.Stop();
                _clickWatchTimer.Dispose();
            }
            if (_syncTimer != null)
            {
                _syncTimer.Stop();
                _syncTimer.Dispose();
            }
        }

        private void SetOverlayVisibleNoActivate(bool visible)
        {
            if (!this.IsHandleCreated) return;
            if (visible)
            {
                if (!_overlayVisible)
                {
                    ShowWindow(this.Handle, SW_SHOWNOACTIVATE);
                    SetWindowPos(this.Handle, HWND_TOPMOST, this.Left, this.Top, this.Width, this.Height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
                    _overlayVisible = true;
                }
            }
            else
            {
                if (_overlayVisible)
                {
                    ShowWindow(this.Handle, SW_HIDE);
                    _overlayVisible = false;
                }
            }
        }

        private bool IsClientPointInHitRects(int x, int y)
        {
            for (int i = 0; i < _currentHitRects.Count; i++)
            {
                HitRect r = _currentHitRects[i];
                if (x >= r.Left && x <= r.Right && y >= r.Top && y <= r.Bottom)
                {
                    return true;
                }
            }
            return false;
        }

        private void ClickWatchTimer_Tick(object sender, EventArgs e)
        {
            if (_shuttingDown || !_simMenuOpen || !_overlayVisible || _standalone) return;
            bool lDown = (GetAsyncKeyState(0x01) & 0x8000) != 0;
            bool rDown = (GetAsyncKeyState(0x02) & 0x8000) != 0;
            bool clicked = (lDown && !_lbtnWasDown) || (rDown && !_rbtnWasDown);
            _lbtnWasDown = lDown;
            _rbtnWasDown = rDown;

            if (!clicked) return;

            POINT screenPt;
            if (!GetCursorPos(out screenPt)) return;

            if (_lastClientRect != Rectangle.Empty && !_lastClientRect.Contains(screenPt.X, screenPt.Y))
            {
                return;
            }

            POINT clientPt = screenPt;
            ScreenToClient(this.Handle, ref clientPt);
            if (!IsClientPointInHitRects(clientPt.X, clientPt.Y))
            {
                if (_webViewReady && _webView.CoreWebView2 != null)
                {
                    try { _webView.CoreWebView2.PostWebMessageAsString("WORLD_CLICK_OUTSIDE"); } catch { }
                }
            }
        }

        private void ApplyWindowRegion(string body)
        {
            if (_standalone || _shuttingDown || !this.IsHandleCreated) return;
            if (body == _lastRectsKey) return;
            _lastRectsKey = body;

            IntPtr combined = CreateRectRgn(0, 0, 0, 0);
            _currentHitRects.Clear();
            int count = 0;

            if (!string.IsNullOrWhiteSpace(body))
            {
                string[] parts = body.Split(';');
                foreach (string p in parts)
                {
                    if (count >= 512) break;
                    if (string.IsNullOrWhiteSpace(p)) continue;
                    char shape = 'R';
                    string coords = p;
                    if (p.Length > 2 && p[1] == ':')
                    {
                        shape = p[0];
                        coords = p.Substring(2);
                    }
                    string[] nums = coords.Split(',');
                    if (nums.Length == 4)
                    {
                        int l, t, r, b;
                        if (int.TryParse(nums[0], out l) &&
                            int.TryParse(nums[1], out t) &&
                            int.TryParse(nums[2], out r) &&
                            int.TryParse(nums[3], out b) &&
                            l >= 0 && t >= 0 && r <= 32768 && b <= 32768 && r > l && b > t)
                        {
                            IntPtr part;
                            if (shape == 'E')
                            {
                                part = CreateEllipticRgn(l, t, r, b);
                            }
                            else if (shape == 'P')
                            {
                                int h = b - t;
                                part = CreateRoundRectRgn(l, t, r, b, h, h);
                            }
                            else if (shape == 'F')
                            {
                                part = CreateRectRgn(l, t, r, b);
                            }
                            else
                            {
                                int rad = (r - l) <= 80 ? 22 : 44;
                                part = CreateRoundRectRgn(l, t, r, b, rad, rad);
                            }
                            CombineRgn(combined, combined, part, RGN_OR);
                            DeleteObject(part);
                            _currentHitRects.Add(new HitRect { Left = l, Top = t, Right = r, Bottom = b });
                            count++;
                        }
                    }
                }
            }

            if (SetWindowRgn(this.Handle, combined, true) == 0) DeleteObject(combined);
        }

        private void CoreWebView2_WebMessageReceived(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                if (!_webViewReady || !IsBridgeUri(e.Source, true) || !IsBridgeUri(_webView.CoreWebView2.Source, true)) return;
                string msg = e.TryGetWebMessageAsString();
                if (string.IsNullOrEmpty(msg) || msg.Length > 32768) return;

                if (msg.StartsWith("RECTS:"))
                {
                    ApplyWindowRegion(msg.Substring(6));
                }
                else if (msg == "SIM_MENU_OPEN:1")
                {
                    _simMenuOpen = true;
                    _lbtnWasDown = (GetAsyncKeyState(0x01) & 0x8000) != 0;
                    _rbtnWasDown = (GetAsyncKeyState(0x02) & 0x8000) != 0;
                    if (_clickWatchTimer != null && !_standalone) _clickWatchTimer.Start();
                }
                else if (msg == "SIM_MENU_OPEN:0")
                {
                    _simMenuOpen = false;
                    if (_clickWatchTimer != null) _clickWatchTimer.Stop();
                }
                else if (msg == "FOCUS_OVERLAY")
                {
                    if (!_standalone && _overlayVisible && this.IsHandleCreated)
                    {
                        SetForegroundWindow(this.Handle);
                        _webView.Focus();
                    }
                }
                else if (msg == "REFOCUS_GAME")
                {
                    if (!_standalone && _targetHwnd != IntPtr.Zero && IsWindow(_targetHwnd))
                    {
                        SetForegroundWindow(_targetHwnd);
                    }
                }
                else if (msg.StartsWith("CAPTURE:"))
                {
                    string payload = msg.Substring(8).Trim();
                    CaptureGamePhoto(payload);
                }
                else if (msg == "TOGGLE_TS4_TAB_CAM")
                {
                    if (!_standalone && _targetHwnd != IntPtr.Zero && IsWindow(_targetHwnd))
                    {
                        SetForegroundWindow(_targetHwnd);
                        Thread.Sleep(40);
                        if (GetForegroundWindow() != _targetHwnd) return;
                        keybd_event(0x09, 0, 0, UIntPtr.Zero);
                        Thread.Sleep(25);
                        keybd_event(0x09, 0, 0x0002, UIntPtr.Zero);
                    }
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

        private IntPtr FindTargetWindow()
        {
            if (_targetPid > 0)
            {
                try
                {
                    var proc = Process.GetProcessById(_targetPid);
                    if (proc.HasExited) return IntPtr.Zero;
                }
                catch { return IntPtr.Zero; }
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

        private string GetProcessNameCached(uint pid)
        {
            if (pid == 0) return "";
            string cached;
            if (_pidNameCache.TryGetValue(pid, out cached)) return cached;
            if (_pidNameCache.Count > 128) _pidNameCache.Clear();
            string name = "";
            try
            {
                using (Process p = Process.GetProcessById((int)pid))
                {
                    name = p.ProcessName ?? "";
                }
            }
            catch { }
            _pidNameCache[pid] = name;
            return name;
        }

        private bool IsRelatedForeground(IntPtr fg, uint ts4Pid)
        {
            if (fg == IntPtr.Zero) return true;
            if (fg == _targetHwnd || fg == this.Handle) return true;

            uint fgPid = 0;
            GetWindowThreadProcessId(fg, out fgPid);
            if (fgPid == _myPid || (ts4Pid != 0 && fgPid == ts4Pid)) return true;

            if (this.IsHandleCreated)
            {
                if (IsChild(this.Handle, fg)) return true;
                if (GetAncestor(fg, GA_ROOT) == this.Handle) return true;
                if (GetAncestor(fg, GA_ROOTOWNER) == this.Handle) return true;
                if (GetWindow(fg, GW_OWNER) == this.Handle) return true;
            }

            string pname = GetProcessNameCached(fgPid);
            if (string.Equals(pname, "msedgewebview2", StringComparison.OrdinalIgnoreCase)) return true;
            if (pname.StartsWith("ts4", StringComparison.OrdinalIgnoreCase)) return true;

            return false;
        }

        private void SyncTimer_Tick(object sender, EventArgs e)
        {
            if (_shuttingDown) return;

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
                            if (p.HasExited) { this.Close(); return; }
                        }
                        catch { this.Close(); return; }
                    }
                    if (_overlayVisible) { SetOverlayVisibleNoActivate(false); }
                    return;
                }
            }

            bool minimized = IsIconic(_targetHwnd) || !IsWindowVisible(_targetHwnd);
            IntPtr fg = GetForegroundWindow();
            uint ts4Pid = 0;
            GetWindowThreadProcessId(_targetHwnd, out ts4Pid);

            if (minimized)
            {
                _hideMissCount = 10;
                SetOverlayVisibleNoActivate(false);
                return;
            }

            bool related = IsRelatedForeground(fg, ts4Pid);
            if (related)
            {
                _hideMissCount = 0;
                SetOverlayVisibleNoActivate(true);
            }
            else
            {
                _hideMissCount++;
                if (_hideMissCount >= 6 && _overlayVisible)
                {
                    SetOverlayVisibleNoActivate(false);
                    return;
                }
            }

            if (!_overlayVisible) return;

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
                            try { _webView.CoreWebView2.PostWebMessageAsString("VIEWPORT:" + w + "x" + h); } catch { }
                        }
                    }
                }
            }

            // Only forward Escape when the game itself has focus (WebView2 already handles DOM Escape when focused)
            if (fg == _targetHwnd)
            {
                bool escDown = (GetAsyncKeyState(0x1B) & 0x8000) != 0;
                if (escDown && !_escapeWasDown)
                {
                    if (_webViewReady && _webView.CoreWebView2 != null)
                    {
                        try { _webView.CoreWebView2.PostWebMessageAsString("KEY:Escape"); } catch { }
                    }
                }
                _escapeWasDown = escDown;
            }
            else
            {
                _escapeWasDown = false;
            }
        }

        private void CaptureGamePhoto(string payload)
        {
            try
            {
                string fileName = payload;
                double rx = 0.0, ry = 0.0, rw = 1.0, rh = 1.0;
                bool hasCrop = false;
                if (!string.IsNullOrEmpty(payload) && payload.IndexOf('|') >= 0)
                {
                    string[] parts = payload.Split('|');
                    fileName = parts[0].Trim();
                    if (parts.Length >= 5)
                    {
                        double pRx, pRy, pRw, pRh;
                        var inv = System.Globalization.CultureInfo.InvariantCulture;
                        if (double.TryParse(parts[1], System.Globalization.NumberStyles.Float, inv, out pRx) &&
                            double.TryParse(parts[2], System.Globalization.NumberStyles.Float, inv, out pRy) &&
                            double.TryParse(parts[3], System.Globalization.NumberStyles.Float, inv, out pRw) &&
                            double.TryParse(parts[4], System.Globalization.NumberStyles.Float, inv, out pRh))
                        {
                            rx = Math.Max(0.0, Math.Min(0.95, pRx));
                            ry = Math.Max(0.0, Math.Min(0.95, pRy));
                            rw = Math.Max(0.05, Math.Min(1.0 - rx, pRw));
                            rh = Math.Max(0.05, Math.Min(1.0 - ry, pRh));
                            hasCrop = true;
                        }
                    }
                }

                if (!System.Text.RegularExpressions.Regex.IsMatch(fileName ?? "", @"\Acap_[0-9a-f]{32}\.jpg\z") ||
                    string.IsNullOrEmpty(_captureDir) || !Path.IsPathRooted(_captureDir))
                    throw new InvalidOperationException("Неверная сессия камеры.");
                uint pid;
                RECT rc;
                if (_standalone || _targetPid <= 0 || !IsWindow(_targetHwnd) || IsIconic(_targetHwnd) ||
                    !IsWindowVisible(_targetHwnd) || GetWindowThreadProcessId(_targetHwnd, out pid) == 0 || pid != (uint)_targetPid ||
                    !GetClientRect(_targetHwnd, out rc))
                    throw new InvalidOperationException("Окно игры недоступно.");
                int width = rc.Right - rc.Left, height = rc.Bottom - rc.Top;
                if (width < 100 || height < 100 || (long)width * height > 40000000)
                    throw new InvalidOperationException("Некорректный размер окна игры.");
                Directory.CreateDirectory(_captureDir);
                string outPath = Path.Combine(_captureDir, fileName);
                // Ask *only the game window* to draw itself. Never sample the desktop,
                // or hide the overlay: unsupported/exclusive renderers fail closed.
                using (Bitmap raw = new Bitmap(width, height))
                {
                    using (Graphics g = Graphics.FromImage(raw))
                    {
                        IntPtr dc = g.GetHdc();
                        try {
                            if (!PrintWindow(_targetHwnd, dc, 3)) throw new InvalidOperationException("Игра не вернула кадр.");
                        } finally { g.ReleaseHdc(dc); }
                    }
                    Rectangle source = new Rectangle(0, 0, width, height);
                    if (hasCrop) source = Rectangle.Intersect(source, new Rectangle((int)(rx * width), (int)(ry * height),
                        Math.Max(1, (int)(rw * width)), Math.Max(1, (int)(rh * height))));
                    if (source.IsEmpty) throw new InvalidOperationException("Область кадра пуста.");
                    bool hasImage = false;
                    for (int y = source.Top; y < source.Bottom && !hasImage; y += Math.Max(1, source.Height / 32))
                        for (int x = source.Left; x < source.Right; x += Math.Max(1, source.Width / 32))
                        {
                            Color c = raw.GetPixel(x, y);
                            if (c.R > 2 || c.G > 2 || c.B > 2) { hasImage = true; break; }
                        }
                    if (!hasImage) throw new InvalidOperationException("Игра вернула пустой кадр.");
                    double scale = Math.Min(1.0, 1280.0 / Math.Max(source.Width, source.Height));
                    using (Bitmap resized = new Bitmap(Math.Max(1, (int)(source.Width * scale)), Math.Max(1, (int)(source.Height * scale))))
                    {
                        using (Graphics gr = Graphics.FromImage(resized)) {
                            gr.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                            gr.DrawImage(raw, new Rectangle(0, 0, resized.Width, resized.Height), source, GraphicsUnit.Pixel);
                        }
                        using (var stream = new FileStream(outPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                            resized.Save(stream, System.Drawing.Imaging.ImageFormat.Jpeg);
                    }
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
