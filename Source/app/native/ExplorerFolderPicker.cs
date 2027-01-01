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

public static class ExplorerFolderPicker
{
    [ComImport, Guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")]
    private class FileOpenDialog { }

    [ComImport, Guid("42F85136-DB7E-439C-85F1-E4075D135FC8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileDialog
    {
        [PreserveSig] int Show(IntPtr owner);
        void SetFileTypes(uint count, IntPtr types);
        void SetFileTypeIndex(uint index);
        void GetFileTypeIndex(out uint index);
        void Advise(IFileDialogEvents sink, out uint cookie);
        void Unadvise(uint cookie);
        void SetOptions(uint options);
        void GetOptions(out uint options);
        void SetDefaultFolder(IShellItem folder);
        void SetFolder(IShellItem folder);
        void GetFolder(out IShellItem folder);
        void GetCurrentSelection(out IShellItem item);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetFileName(out IntPtr name);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string text);
        void GetResult(out IShellItem item);
        void AddPlace(IShellItem item, uint alignment);
        void SetDefaultExtension([MarshalAs(UnmanagedType.LPWStr)] string extension);
        void Close(int result);
    }

    [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IShellItem
    {
        void BindToHandler(IntPtr context, ref Guid handler, ref Guid iid, out IntPtr result);
        void GetParent(out IShellItem parent);
        void GetDisplayName(uint kind, out IntPtr name);
        void GetAttributes(uint mask, out uint attributes);
        void Compare(IShellItem item, uint hint, out int order);
    }


    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    private struct FilterSpec {
        [MarshalAs(UnmanagedType.LPWStr)] public string Name;
        [MarshalAs(UnmanagedType.LPWStr)] public string Spec;
    }
    [ComImport, Guid("E6FDD21A-163F-4975-9C8C-A69F1BA37034"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileDialogCustomize {
        void EnableOpenDropDown(uint id);
        void AddMenu(uint id, [MarshalAs(UnmanagedType.LPWStr)] string label);
        void AddPushButton(uint id, [MarshalAs(UnmanagedType.LPWStr)] string label);
    }
    [ComVisible(true), Guid("973510DB-7D7F-452B-8975-74A85828D354"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileDialogEvents {
        [PreserveSig] int OnFileOk(IFileDialog dialog);
        [PreserveSig] int OnFolderChanging(IFileDialog dialog, IShellItem item);
        [PreserveSig] int OnFolderChange(IFileDialog dialog);
        [PreserveSig] int OnSelectionChange(IFileDialog dialog);
        [PreserveSig] int OnShareViolation(IFileDialog dialog, IShellItem item, out uint response);
        [PreserveSig] int OnTypeChange(IFileDialog dialog);
        [PreserveSig] int OnOverwrite(IFileDialog dialog, IShellItem item, out uint response);
    }
    [ComVisible(true), Guid("36116642-D713-4B97-9B83-7484A9D00433"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IFileDialogControlEvents {
        [PreserveSig] int OnItemSelected(IFileDialogCustomize dialog, uint id, uint item);
        [PreserveSig] int OnButtonClicked(IFileDialogCustomize dialog, uint id);
        [PreserveSig] int OnCheckButtonToggled(IFileDialogCustomize dialog, uint id, [MarshalAs(UnmanagedType.Bool)] bool value);
        [PreserveSig] int OnControlActivating(IFileDialogCustomize dialog, uint id);
    }
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public class FolderEvents : IFileDialogEvents, IFileDialogControlEvents {
        private readonly IFileDialog dialog;
        public string Path;
        public FolderEvents(IFileDialog value) { dialog = value; }
        public int OnButtonClicked(IFileDialogCustomize sender, uint id) {
            if(id != 2001) return 0;
            IShellItem item = null;
            try {
                try { dialog.GetCurrentSelection(out item); } catch(COMException) { }
                uint attributes = 0;
                if(item != null) item.GetAttributes(0x20000000, out attributes);
                if(item == null || (attributes & 0x20000000) == 0) {
                    if(item != null) Marshal.ReleaseComObject(item);
                    item = null; dialog.GetFolder(out item);
                }
                IntPtr text; item.GetDisplayName(0x80058000, out text);
                try { Path = Marshal.PtrToStringUni(text); } finally { Marshal.FreeCoTaskMem(text); }
                dialog.Close(0);
            } catch(COMException) { Path = null; }
            finally { if(item != null) Marshal.ReleaseComObject(item); }
            return 0;
        }
        public int OnFileOk(IFileDialog d) { return 0; }
        public int OnFolderChanging(IFileDialog d, IShellItem i) { return 0; }
        public int OnFolderChange(IFileDialog d) { return 0; }
        public int OnSelectionChange(IFileDialog d) { return 0; }
        public int OnShareViolation(IFileDialog d, IShellItem i, out uint r) { r=0; return 0; }
        public int OnTypeChange(IFileDialog d) { return 0; }
        public int OnOverwrite(IFileDialog d, IShellItem i, out uint r) { r=0; return 0; }
        public int OnItemSelected(IFileDialogCustomize d, uint id, uint item) { return 0; }
        public int OnCheckButtonToggled(IFileDialogCustomize d, uint id, bool v) { return 0; }
        public int OnControlActivating(IFileDialogCustomize d, uint id) { return 0; }
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    private static extern void SHCreateItemFromParsingName(string path, IntPtr context, ref Guid iid,
        [MarshalAs(UnmanagedType.Interface)] out IShellItem item);

    public static string Pick(IntPtr owner, string initial, bool files = false)
    {
        var dialog = (IFileDialog)new FileOpenDialog();
        uint cookie = 0; bool advised = false; FolderEvents events = null;
        try {
            uint options; dialog.GetOptions(out options);
            dialog.SetOptions(options | (files ? 0x1000u : 0x20u) | 0x40u | 0x800u | 0x8u);
            dialog.SetTitle(files ? "만화 파일 또는 폴더 열기" : "폴더 위치 선택");
            dialog.SetOkButtonLabel(files ? "열기" : "이 폴더 선택");
            if(files) {
                ((IFileDialogCustomize)dialog).AddPushButton(2001, "선택 폴더 / 현재 폴더 열기");
                events = new FolderEvents(dialog);
                dialog.Advise(events, out cookie); advised = true;
                var filters = new FilterSpec[] { new FilterSpec { Name = "만화 및 이미지", Spec = "*.epub;*.cbz;*.zip;*.jpg;*.jpeg;*.png;*.webp" } };
                IntPtr filter = Marshal.AllocCoTaskMem(Marshal.SizeOf(typeof(FilterSpec)));
                try { Marshal.StructureToPtr(filters[0], filter, false); dialog.SetFileTypes(1, filter); }
                finally { Marshal.DestroyStructure(filter, typeof(FilterSpec)); Marshal.FreeCoTaskMem(filter); }
            }
            string initialFile = files && File.Exists(initial) ? Path.GetFileName(initial) : null;
            if (File.Exists(initial)) initial = Path.GetDirectoryName(initial);
            if (Directory.Exists(initial)) {
                Guid iid = typeof(IShellItem).GUID;
                IShellItem folder;
                SHCreateItemFromParsingName(Path.GetFullPath(initial), IntPtr.Zero, ref iid, out folder);
                try { dialog.SetFolder(folder); }
                finally { Marshal.ReleaseComObject(folder); }
            }
            if(initialFile != null)dialog.SetFileName(initialFile);
            int status = dialog.Show(owner);
            if (status == unchecked((int)0x800704C7)) return null;
            Marshal.ThrowExceptionForHR(status);
            if(events != null && events.Path != null) return events.Path;
            IShellItem result; dialog.GetResult(out result);
            try {
                IntPtr path; result.GetDisplayName(0x80058000, out path);
                try { return Marshal.PtrToStringUni(path); }
                finally { Marshal.FreeCoTaskMem(path); }
            } finally { Marshal.ReleaseComObject(result); }
        } finally { if(advised)dialog.Unadvise(cookie); Marshal.ReleaseComObject(dialog); }
    }
}


// A native, independently movable/resizable editor. No card edit-history calls.
