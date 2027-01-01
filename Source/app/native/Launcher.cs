using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

internal static class Launcher
{
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    internal static readonly bool Packed = File.Exists(Path.Combine(Root, "System", "App.zip"));
    internal static readonly string Base = Packed ? Path.Combine(Root, "System") : Root;

    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr LoadLibrary(string file);

    // Register managed and native dependencies before the JIT loads ReaderWindow.
    [STAThread]
    public static void Main(string[] args)
    {
        if (Packed) {
            AppDomain.CurrentDomain.AssemblyResolve += (sender, e) => {
                string name = new AssemblyName(e.Name).Name;
                if (name != "Microsoft.Web.WebView2.WinForms" && name != "Microsoft.Web.WebView2.Core") return null;
                return Assembly.LoadFrom(Path.Combine(Base, name + ".dll"));
            };
            if (LoadLibrary(Path.Combine(Base, "WebView2Loader.dll")) == IntPtr.Zero)
                throw new System.ComponentModel.Win32Exception();
        }
        Start(args);
    }

    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static void Start(string[] args) { ReaderWindow.RunReader(args); }
}
