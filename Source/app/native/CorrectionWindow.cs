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

internal sealed class CorrectionWindow : Form
{
    private readonly WebView2 browser = new WebView2 { Dock = DockStyle.Fill };
    private bool allowClose;
    private TaskCompletionSource<bool> pendingClose;
    private readonly string editorAddress;
    public CorrectionWindow(string home, string book, CoreWebView2Environment environment)
    {
        Text = book.StartsWith("common:") ? "공통 교정" : "작품 교정";
        Width = 760; Height = 640;
        MinimumSize = new System.Drawing.Size(380, 300);
        StartPosition = FormStartPosition.CenterParent;
        FormBorderStyle = FormBorderStyle.Sizable;
        Controls.Add(browser);
        string address = home + "correction-editor#" + Uri.EscapeDataString(book);
        editorAddress = address;
        Shown += async delegate {
            try {
                await browser.EnsureCoreWebView2Async(environment);
                if (IsDisposed) return;
                var core = browser.CoreWebView2;
                core.Settings.AreDefaultContextMenusEnabled = false;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.IsZoomControlEnabled = false;
                core.NavigationStarting += (s,e) => { if (e.Uri != address) e.Cancel = true; };
                core.NewWindowRequested += (s,e) => { e.Handled = true; };
                core.WebMessageReceived += (s,e) => {
                    if (e.Source != address) return;
                    string action = e.TryGetWebMessageAsString();
                    if (action.StartsWith("editor-title:")) { Text = action.Substring(13); }
                    else if (action == "editor-close") {
                        allowClose = true;
                        var pending = pendingClose; pendingClose = null;
                        Close(); if (pending != null) pending.TrySetResult(true);
                    } else if (action == "editor-close-failed") {
                        var pending = pendingClose; pendingClose = null;
                        if (pending != null) pending.TrySetResult(false);
                    }
                };
                core.Navigate(address);
            } catch (Exception error) {
                MessageBox.Show(this, error.Message, "작품 교정 MD");
                allowClose = true; Close();
            }
        };
        FormClosing += async (s,e) => {
            if (allowClose) return;
            e.Cancel = true;
            await RequestCloseAsync();
        };
    }

    public async Task<bool> RequestCloseAsync()
    {
        if (allowClose || IsDisposed) return true;
        if (pendingClose != null) return await pendingClose.Task;
        if (browser.CoreWebView2 == null || browser.CoreWebView2.Source != editorAddress) { allowClose = true; Close(); return true; }
        var request = new TaskCompletionSource<bool>(); pendingClose = request;
        try {
            await browser.ExecuteScriptAsync("if(window.closeWithSave){closeWithSave();}else{window.chrome.webview.postMessage('editor-close');}");
        } catch (Exception error) {
            pendingClose = null;
            MessageBox.Show(this, error.Message, "교정문 저장 실패");
            request.TrySetResult(false);
        }
        return await request.Task;
    }
}
