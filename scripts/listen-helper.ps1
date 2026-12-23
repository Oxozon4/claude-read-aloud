# Windows side of listen.py. Reads commands from stdin, one per line:
#   fg       -> prints 1 when the active window is a terminal or editor, else 0
#   hold     -> starts holding the space bar (repeated presses, like key autorepeat)
#   release  -> lets the space bar go
#   beep_on / beep_off -> short sound at the start / end of dictation
#   hot      -> prints 1 when Ctrl+Alt+H was pressed since the last question, else 0
Add-Type @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
public static class Lh {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    static readonly string[] Terms = { "WindowsTerminal", "OpenConsole", "conhost", "Code", "Cursor",
                                       "wezterm-gui", "alacritty", "mintty", "Tabby", "Hyper" };
    const byte VK_SPACE = 0x20; const byte SCAN_SPACE = 0x39; const uint KEYUP = 0x2;
    [StructLayout(LayoutKind.Sequential)]
    struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam, lParam; public uint time; public int x, y; }
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h, int id, uint mods, uint vk);
    [DllImport("user32.dll")] static extern int GetMessage(out MSG m, IntPtr h, uint min, uint max);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
    const uint MOD_ALT = 1, MOD_CONTROL = 2, MOD_NOREPEAT = 0x4000, WM_HOTKEY = 0x312;
    const int VK_CONTROL = 0x11, VK_MENU = 0x12, VK_H = 0x48;
    static volatile bool hot;
    static bool Down(int v) { return (GetAsyncKeyState(v) & 0x8000) != 0; }
    public static void WatchHotkey() {
        var t = new Thread(() => {
            if (!RegisterHotKey(IntPtr.Zero, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, (uint)VK_H)) {
                Console.Error.WriteLine("listen-helper: Ctrl+Alt+H is taken by another program");
                return;
            }
            MSG m;
            while (GetMessage(out m, IntPtr.Zero, 0, 0) > 0) {
                if (m.message != WM_HOTKEY) continue;
                holding = false;  // while dictating the shortcut ends it: let the space bar go at once
                // wait until the keys are up: space with Ctrl down would be Ctrl+Space
                while (Down(VK_CONTROL) || Down(VK_MENU) || Down(VK_H)) Thread.Sleep(20);
                hot = true;
            }
        });
        t.IsBackground = true; t.Start();
    }
    public static bool TakeHot() { bool h = hot; hot = false; return h; }
    static volatile bool holding;
    static Thread th;
    public static bool Fg() {
        uint pid; GetWindowThreadProcessId(GetForegroundWindow(), out pid);
        try { return Array.IndexOf(Terms, Process.GetProcessById((int)pid).ProcessName) >= 0; }
        catch { return false; }
    }
    public static void Hold() {
        if (holding) return;
        holding = true;
        th = new Thread(() => {
            keybd_event(VK_SPACE, SCAN_SPACE, 0, UIntPtr.Zero);
            Thread.Sleep(300);
            while (holding) {
                if (!Down(VK_CONTROL) && !Down(VK_MENU)) keybd_event(VK_SPACE, SCAN_SPACE, 0, UIntPtr.Zero);  // no Ctrl+Space while the shortcut is being pressed
                Thread.Sleep(33);
            }
            keybd_event(VK_SPACE, SCAN_SPACE, KEYUP, UIntPtr.Zero);
        });
        th.IsBackground = true; th.Start();
    }
    public static void Release() { holding = false; if (th != null) th.Join(500); }
    public static void Beep(int a, int b) {
        new Thread(() => { try { Console.Beep(a, 90); Console.Beep(b, 110); } catch {} }) { IsBackground = true }.Start();
    }
}
"@
[Lh]::WatchHotkey()
[Console]::Out.WriteLine("ready"); [Console]::Out.Flush()
while ($null -ne ($l = [Console]::In.ReadLine())) {
    switch ($l.Trim()) {
        "fg"       { [Console]::Out.WriteLine($(if ([Lh]::Fg()) { "1" } else { "0" })); [Console]::Out.Flush() }
        "hot"      { [Console]::Out.WriteLine($(if ([Lh]::TakeHot()) { "1" } else { "0" })); [Console]::Out.Flush() }
        "hold"     { [Lh]::Hold() }
        "release"  { [Lh]::Release() }
        "beep_on"  { [Lh]::Beep(660, 990) }
        "beep_off" { [Lh]::Beep(990, 550) }
    }
}
[Lh]::Release()
