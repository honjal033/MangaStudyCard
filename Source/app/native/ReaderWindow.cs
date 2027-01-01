using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

public sealed class ReaderWindow : Form
{
    private static readonly object logLock = new object();
    private static string DataFolder {
        get {
            string root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
            string file = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MangaStudyCard", "paths.json");
            if (File.Exists(file)) {
                var paths = new JavaScriptSerializer().Deserialize<Dictionary<string, string>>(File.ReadAllText(file));
                foreach (string key in new [] { "app", "portable" }) {
                    if (paths.ContainsKey(key) && String.Equals(root.TrimEnd(Path.DirectorySeparatorChar),
                        Path.GetFullPath(paths[key]).TrimEnd(Path.DirectorySeparatorChar), StringComparison.OrdinalIgnoreCase)
                        && Path.IsPathRooted(paths["data"])) return paths["data"];
                }
            }
            return Path.Combine(Launcher.Base, "Data");
        }
    }
    private static string LogFolder {
        get {
            string folder = Path.Combine(DataFolder, "logs");
            try { Directory.CreateDirectory(folder); return folder; }
            catch { folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MangaStudyCard", "logs"); Directory.CreateDirectory(folder); return folder; }
        }
    }
    private static void Log(string message) {
        try { lock(logLock) {
            string path = Path.Combine(LogFolder,"launcher.log");
            if(File.Exists(path) && new FileInfo(path).Length > 2097152) { File.Copy(path,path+".1",true); File.Delete(path); }
            File.AppendAllText(path,DateTimeOffset.Now.ToString("o")+" "+message+Environment.NewLine);
        } } catch { }
    }
    private readonly WebView2 view = new WebView2();
    private readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private readonly string initialPath;
    private Process backend;
    private string home;
    private bool ready, closing, requestingClose, full;
    private const string CloseRequestScript = "(() => { const app = window.ReaderApp; if (!app || !app.lifecycle) return false; app.lifecycle.requestClose(); return true; })()";
    private FormWindowState previousState;
    private Form libraryForm;
    private readonly Dictionary<string, CorrectionWindow> correctionForms = new Dictionary<string, CorrectionWindow>();

    private void OpenCorrections(string book)
    {
        CorrectionWindow window;
        if (correctionForms.TryGetValue(book, out window) && !window.IsDisposed) {
            if (window.WindowState == FormWindowState.Minimized) window.WindowState = FormWindowState.Normal;
            window.Activate(); return;
        }
        window = new CorrectionWindow(home, book, view.CoreWebView2.Environment);
        correctionForms[book] = window;
        window.FormClosed += delegate { correctionForms.Remove(book); };
        window.Show(this);
    }

    private void PickFolder(CoreWebView2 core, Form owner, string initial)
    {
        string selected = ExplorerFolderPicker.Pick(owner.Handle, initial);
        if (selected != null)
            core.PostWebMessageAsJson(json.Serialize(new { pickedFolder = selected }));
    }

    private bool HandleSourceMessage(CoreWebView2 core, Form owner, string action, CoreWebView2WebMessageReceivedEventArgs e)
    {
        string source;
        if (action.StartsWith("open-native:")) {
            source = ExplorerFolderPicker.Pick(owner.Handle, action.Substring(12), true);
            if (source == null) { core.PostWebMessageAsJson("{\"sourceCancelled\":true}"); return true; }
        } else if (action == "drop") {
            var dropped = e.AdditionalObjects.OfType<CoreWebView2File>().SingleOrDefault();
            if (dropped == null) throw new IOException("폴더 또는 만화 파일을 끌어 놓으세요.");
            source = dropped.Path;
        } else return false;
        // Reply to the originating window, including the separate library window.
        core.PostWebMessageAsJson(json.Serialize(new { source = Path.GetFullPath(source) }));
        return true;
    }

    private void PickCardFile(CoreWebView2 core, Form owner, string request)
    {
        var args = json.Deserialize<Dictionary<string, string>>(request);
        bool save = args["action"] == "save_as";
        using (FileDialog dialog = save ? (FileDialog)new SaveFileDialog() : new OpenFileDialog()) {
            dialog.Title = save ? "카드 파일 다른 이름으로 저장" : "카드 파일 열기";
            dialog.Filter = "Manga Study Card|*.mscd";
            dialog.DefaultExt = "mscd";
            dialog.AddExtension = true;
            string initial;
            if (args.TryGetValue("path", out initial) && !String.IsNullOrWhiteSpace(initial)) {
                string folder = Path.GetDirectoryName(initial);
                if (Directory.Exists(folder)) dialog.InitialDirectory = folder;
                if (save) dialog.FileName = Path.GetFileName(initial);
            }
            if (dialog.ShowDialog(owner) == DialogResult.OK)
                core.PostWebMessageAsJson(json.Serialize(new { cardFile = new { book = args["book"], path = dialog.FileName, action = args["action"] } }));
        }
    }

    private Form progressForm;
    private async Task OpenProgress(string mode, Form owner)
    {
        string address = home + "progress#" + mode;
        if (progressForm != null && !progressForm.IsDisposed) {
            progressForm.Tag = address;
            var oldView = (WebView2)progressForm.Controls[0];
            if (oldView.CoreWebView2 != null) oldView.CoreWebView2.Navigate(address);
            if (progressForm.WindowState == FormWindowState.Minimized) progressForm.WindowState = FormWindowState.Normal;
            progressForm.BringToFront();
            progressForm.Activate();
            return;
        }
        var window = new Form { Icon = this.Icon, Text = "AI 작업 진행", Width = 520, Height = 320, StartPosition = FormStartPosition.CenterParent, Tag = address };
        var browser = new WebView2 { Dock = DockStyle.Fill };
        window.Controls.Add(browser);
        progressForm = window;
        window.Show(owner);
        try {
            await browser.EnsureCoreWebView2Async(view.CoreWebView2.Environment);
            if (window.IsDisposed) return;
            var core = browser.CoreWebView2;
            core.WebMessageReceived += (s,e) => {
                if (e.Source == (string)window.Tag && e.TryGetWebMessageAsString() == "progress-complete")
                    window.Close();
            };
            core.Navigate((string)window.Tag);
        } catch(Exception error) { window.Close(); MessageBox.Show(this,error.Message,"작업 진행"); }
    }

    private async Task OpenLibrary()
    {
        if (libraryForm != null && !libraryForm.IsDisposed) { libraryForm.Activate(); return; }
        var window = new Form { Icon = this.Icon, Text = "만화 목록", Width = 850, Height = 700, StartPosition = FormStartPosition.CenterParent };
        var browser = new WebView2 { Dock = DockStyle.Fill };
        window.Controls.Add(browser);
        libraryForm = window;
        window.FormClosed += delegate {
            libraryForm = null;
            if (!view.IsDisposed && view.CoreWebView2 != null)
                view.CoreWebView2.PostWebMessageAsJson("{\"refreshLibrary\":true}");
        };
        window.Show(this);
        try {
            await browser.EnsureCoreWebView2Async(view.CoreWebView2.Environment);
            if (window.IsDisposed) return;
            var core = browser.CoreWebView2;
            string address = home + "#library";
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.NavigationStarting += (s,e) => { if(e.Uri != address) e.Cancel = true; };
            core.NewWindowRequested += (s,e) => { e.Handled = true; };
            core.WebMessageReceived += async (s,e) => {
                if(e.Source != address && e.Source != home) return;
                try {
                    string action = e.TryGetWebMessageAsString();
                    if (action.StartsWith("cache:")) { await ViewerCache.Handle(core, action); return; }
                    if (HandleSourceMessage(core, window, action, e)) return;
                    if(action=="progress-batch") { await OpenProgress("batch", window); return; }
                    if(action.StartsWith("corrections:")) { OpenCorrections(action.Substring(12)); return; }
                    if(action.StartsWith("pick-folder:")) {
                        PickFolder(core, window, action.Substring(12));
                        return;
                    }
                    if(action.StartsWith("load:")) {
                        view.CoreWebView2.PostWebMessageAsJson(json.Serialize(new { loadBook = action.Substring(5) }));
                        Activate();
                    }
                } catch (Exception error) {
                    core.PostWebMessageAsJson(json.Serialize(new { error = error.Message }));
                }
            };
            core.Navigate(address);
        } catch(Exception error) { window.Close(); MessageBox.Show(this,error.Message,"만화 목록"); }
    }

    public ReaderWindow(string path)
    {
        initialPath = path;
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Text = "Manga Study Card · " + ReleaseInfo.DisplayVersion;
        Width = 1280;
        Height = 860;
        StartPosition = FormStartPosition.CenterScreen;
        view.Dock = DockStyle.Fill;
        Controls.Add(view);
        Shown += async delegate {
            try { await StartReader(); }
            catch (Exception e) {
                Log("Startup failed: " + e);
                if (IsDisposed || Disposing) return;
                MessageBox.Show(this, e.Message + "\n\n로그 위치: " + LogFolder + "\n로그 폴더를 열겠습니다. launcher.log를 개발자에게 보내 주세요.", "Manga Study Card 실행 오류");
                try { Process.Start("explorer.exe", LogFolder); } catch { }
                Close();
            }
        };
        FormClosed += delegate {
            if (backend != null) {
                if (!backend.HasExited) backend.Kill();
                backend.Dispose();
            }
        };
        FormClosing += async delegate(object sender, FormClosingEventArgs e) {
            if (!ready || closing) return;
            if (view.IsDisposed || view.CoreWebView2 == null) return;
            e.Cancel = true;
            if (requestingClose) return;
            requestingClose = true;
            try {
                string accepted = await view.ExecuteScriptAsync(CloseRequestScript);
                if (accepted != "true") throw new IOException("화면의 종료 처리를 준비하지 못했습니다.");
            } catch (Exception error) {
                // A fast save can deliver the native close message before WebView2 returns the script result.
                if (closing || IsDisposed || Disposing) return;
                requestingClose = false;
                Log("Close request failed: " + error);
                MessageBox.Show(this, error.Message, "종료 처리 오류");
            }
        };
    }

    private async Task StartReader()
    {
        string runtime = Environment.GetEnvironmentVariable("MANGA_DEV_RUNTIME") ?? Path.Combine(Launcher.Base, "runtime");
        var start = new ProcessStartInfo(Path.Combine(runtime, "python.exe"), Launcher.Packed ? "-I -B -m reader --serve" : "-I -B reader.py --serve");
        start.WorkingDirectory = Environment.GetEnvironmentVariable("MANGA_DEV_SOURCE") ?? (Launcher.Packed ? Launcher.Base : Path.Combine(Launcher.Base, "Source"));
        start.UseShellExecute = false;
        string temporary = Path.Combine(Launcher.Base, "Temp", "Runtime");
        Directory.CreateDirectory(temporary);
        start.EnvironmentVariables["TEMP"] = temporary;
        start.EnvironmentVariables["TMP"] = temporary;
        start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
        start.CreateNoWindow = true;
        start.RedirectStandardOutput = true;
        start.RedirectStandardError = true;
        // Use one event-based reader for the startup address and later output.
        // StandardOutput.ReadLineAsync cannot be mixed with BeginOutputReadLine.
        var addressReady = new TaskCompletionSource<string>();
        backend = new Process { StartInfo = start };
        backend.OutputDataReceived += (sender, e) => {
            if (!addressReady.TrySetResult(e.Data) && e.Data != null)
                Log("Backend output: " + e.Data);
        };
        backend.ErrorDataReceived += (sender, e) => { if(e.Data != null) Log("Backend: " + e.Data); };
        backend.Start();
        backend.BeginOutputReadLine();
        backend.BeginErrorReadLine();
        var address = addressReady.Task;
        if (await Task.WhenAny(address, Task.Delay(15000)) != address)
            throw new IOException("저장소를 여는 시간이 초과되었습니다.");
        home = await address;
        if (IsDisposed || Disposing) return;
        Uri uri;
        if (!Uri.TryCreate(home, UriKind.Absolute, out uri) || uri.Host != "127.0.0.1")
            throw new IOException("로컬 저장소를 열 수 없습니다.");
        string profile = Environment.GetEnvironmentVariable("MANGA_DEV_PROFILE") ?? Path.Combine(DataFolder, "library", "Window");
        var env = await CoreWebView2Environment.CreateAsync(null, profile);
        if (IsDisposed || Disposing || view.IsDisposed) return;
        await view.EnsureCoreWebView2Async(env);
        if (IsDisposed || Disposing || view.IsDisposed) return;
        var core = view.CoreWebView2;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.Settings.IsZoomControlEnabled = false;
        core.NavigationStarting += (s, e) => { if (e.Uri != home) e.Cancel = true; };
        core.NewWindowRequested += (s, e) => { e.Handled = true; };
        core.ProcessFailed += (sender, e) => Log("WebView2 process failed: " + e.ProcessFailedKind);
        core.WebMessageReceived += OnMessage;
        core.ContainsFullScreenElementChanged += delegate {
            bool next = core.ContainsFullScreenElement;
            if (next == full) return;
            full = next;
            if (full) {
                previousState = WindowState;
                FormBorderStyle = FormBorderStyle.None;
                WindowState = FormWindowState.Maximized;
            } else {
                FormBorderStyle = FormBorderStyle.Sizable;
                WindowState = previousState;
            }
        };
        core.Navigate(home);
    }

    private async void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (e.Source != home) return;
        try {
            string action = e.TryGetWebMessageAsString();
            if (action.StartsWith("cache:")) { await ViewerCache.Handle(view.CoreWebView2, action); return; }
            if(action.StartsWith("card-pick:")) { PickCardFile(view.CoreWebView2, this, action.Substring(10)); return; }
            if(action.StartsWith("corrections:")) { OpenCorrections(action.Substring(12)); return; }
            if(action.StartsWith("pick-folder:")) {
                PickFolder(view.CoreWebView2, this, action.Substring(12));
                return;
            }
            string path = null;
            if (HandleSourceMessage(view.CoreWebView2, this, action, e)) return;
            string update = null;
            if (action.StartsWith("close-update:")) {
                update = action.Substring("close-update:".Length);
                action = "close";
            }
            switch (action) {
                case "progress-batch": await OpenProgress("batch", this); return;
                case "progress-translation": await OpenProgress("translation", this); return;
                case "progress-ocr": await OpenProgress("ocr", this); return;
                case "library":
                    await OpenLibrary();
                    return;
                case "ready":
                    if (!ready) path = initialPath;
                    ready = true;
                    break;
                case "close-failed":
                    requestingClose = false;
                    return;
                case "close":
                    try {
                        foreach (var editor in correctionForms.Values.ToArray())
                            if (!await editor.RequestCloseAsync()) return;
                        if (update != null) UpdateLauncher.Start(update);
                        closing = true;
                        Close();
                    } finally { requestingClose = false; }
                    return;
                case "folder":
                    using (var dialog = new FolderBrowserDialog()) {
                        dialog.ShowNewFolderButton = false;
                        if (dialog.ShowDialog(this) == DialogResult.OK) path = dialog.SelectedPath;
                    }
                    break;
                case "file":
                    using (var dialog = new OpenFileDialog()) {
                        dialog.Filter = "만화 파일|*.epub;*.cbz;*.zip;*.jpg;*.jpeg;*.png;*.webp";
                        if (dialog.ShowDialog(this) == DialogResult.OK) path = dialog.FileName;
                    }
                    break;
            }
            if (path != null)
                view.CoreWebView2.PostWebMessageAsJson(json.Serialize(new { source = Path.GetFullPath(path) }));
        } catch (Exception error) {
            view.CoreWebView2.PostWebMessageAsJson(json.Serialize(new { error = error.Message }));
        }
    }

    public static void RunReader(string[] args)
    {
        Log("Launcher started; OS=" + Environment.OSVersion + "; CLR=" + Environment.Version + "; 64bit=" + Environment.Is64BitProcess);
        Application.ThreadException += (sender,e) => { Log("UI exception: " + e.Exception); MessageBox.Show(e.Exception.Message + "\n로그 위치: " + LogFolder, "Manga Study Card 오류"); };
        AppDomain.CurrentDomain.UnhandledException += (sender,e) => Log("Unhandled: " + e.ExceptionObject);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new ReaderWindow(args.FirstOrDefault()));
    }
}
