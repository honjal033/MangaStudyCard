using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;

internal static class ViewerCache
{
    // The reader and library windows share a single WebView2 profile.
    static readonly SemaphoreSlim gate = new SemaphoreSlim(1, 1);

    static long Size(DirectoryInfo folder)
    {
        if (!folder.Exists || (folder.Attributes & FileAttributes.ReparsePoint) != 0) return 0;
        long total = 0;
        try {
            foreach (var entry in folder.EnumerateFileSystemInfos()) {
                try {
                    if ((entry.Attributes & FileAttributes.ReparsePoint) != 0) continue;
                    if (entry is DirectoryInfo) total += Size((DirectoryInfo)entry);
                    else total += ((FileInfo)entry).Length;
                } catch (FileNotFoundException) { } // The browser can evict entries during a scan.
            }
        } catch (DirectoryNotFoundException) { }
        return total;
    }

    static Task<long[]> Measure(string profile)
    {
        return Task.Run(() => new [] {
            Size(new DirectoryInfo(Path.Combine(profile, "Cache"))),
            Size(new DirectoryInfo(Path.Combine(profile, "Code Cache")))
        });
    }

    internal static async Task Handle(CoreWebView2 core, string message)
    {
        string[] parts = message.Split(':');
        int id, limit;
        if (parts.Length != 4 || !int.TryParse(parts[2], out id) ||
            !int.TryParse(parts[3], out limit) || limit < 0) return;
        string action = parts[1];
        if (action != "status" && action != "clear" && action != "check") return;
        await gate.WaitAsync();
        try {
            var profile = core.Profile;
            var path = profile.ProfilePath;
            var bytes = await Measure(path);
            long before = bytes[0] + bytes[1];
            bool clear = action == "clear" || (action == "check" && limit > 0 && before > limit * 1048576L);
            if (clear) {
                // Let WebView2 manage open files. Do not clear cookies, site storage or settings.
                await profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.DiskCache);
                bytes = await Measure(path);
            }
            core.PostWebMessageAsJson(new JavaScriptSerializer().Serialize(new {
                viewerCache = new { id, disk = bytes[0], code = bytes[1], cleared = clear, before }
            }));
        } catch (Exception) {
            try {
                core.PostWebMessageAsJson(new JavaScriptSerializer().Serialize(new {
                    viewerCache = new { id, error = "캐시 처리에 실패했습니다. 잠시 후 다시 시도해 주세요." }
                }));
            } catch (InvalidOperationException) { } // The window closed during the scan.
        } finally { gate.Release(); }
    }
}
