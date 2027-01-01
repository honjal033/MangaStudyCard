using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;

internal static class UpdateLauncher
{
    // The installed Python and viewer must both be unlocked during replacement.
    internal static void Start(string command)
    {
        if (!Regex.IsMatch(command, @"\A[0-9a-f]{64}:(restart|exit)\z"))
            throw new InvalidOperationException("업데이트 정보가 올바르지 않습니다.");
        string root = AppDomain.CurrentDomain.BaseDirectory;
        if (File.Exists(Path.Combine(root, "Source", "build-reader.ps1")) ||
            Directory.Exists(Path.Combine(root, ".git")))
            throw new InvalidOperationException("개발 소스에는 적용하지 않습니다.");
        bool packed = File.Exists(Path.Combine(root, "System", "App.zip"));
        if (packed) root = Path.Combine(root, "System");
        string folder = Path.Combine(root, "Temp", "Updates");
        if (!File.Exists(Path.Combine(folder,"portable.zip")))
            throw new FileNotFoundException("업데이트 파일을 찾지 못했습니다.");
        string worker = Path.Combine(folder, "runner-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(worker);
        foreach (string path in Directory.GetFiles(Path.Combine(root, "Runtime")))
            File.Copy(path, Path.Combine(worker, Path.GetFileName(path)));
        if (packed) {
            File.Copy(Path.Combine(root, "App.zip"), Path.Combine(worker, "App.zip"));
            File.WriteAllText(Path.Combine(worker, "python312._pth"), "python312.zip\n.\nApp.zip\n");
        }
        var args = command.Split(':');
        var start = new ProcessStartInfo(Path.Combine(worker, "python.exe"),
            (packed ? "-I -B -X utf8 -m app.updates " : "-I -B -X utf8 \"Source\\app\\updates.py\" ") + Process.GetCurrentProcess().Id + " " + args[0] + " " + args[1]);
        start.UseShellExecute = false;
        start.WorkingDirectory = root;
        start.CreateNoWindow = true;
        Process.Start(start);
    }
}
