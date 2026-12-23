# Player for speak.py. Plays 000.mp3, 001.mp3, ... ("wav" mode: 000.wav, ...) from the queue folder
# until an "end" file appears. "sapi" mode reads lines.txt ("voice<TAB>text") with Windows voices.
# A key pressed while a terminal or editor window has focus stops it (exit 3). From any window:
#   Ctrl+Alt+P pause / go on, Ctrl+Alt+Right next part, Ctrl+Alt+Left this part again, twice: the previous one.
# "speak.py pause|next|back" does the same through a "cmd" file. A "paused" file tells listen.py about a pause.
param([string]$dir, [string]$mode = "mp3", [int]$sapiRate = 2)

Add-Type -AssemblyName PresentationCore
Add-Type @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
public static class Kb {
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    static readonly string[] Terms = { "WindowsTerminal", "OpenConsole", "conhost", "Code", "Cursor",
                                       "wezterm-gui", "alacritty", "mintty", "Tabby", "Hyper" };
    [StructLayout(LayoutKind.Sequential)]
    struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam, lParam; public uint time; public int x, y; }
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h, int id, uint mods, uint vk);
    [DllImport("user32.dll")] static extern int GetMessage(out MSG m, IntPtr h, uint min, uint max);
    const uint MOD_ALT = 1, MOD_CONTROL = 2, MOD_NOREPEAT = 0x4000, WM_HOTKEY = 0x312;
    static readonly int[] Keys = { 0x50, 0x27, 0x25 };  // P, right, left
    static readonly string[] Cmds = { "pause", "next", "back" };
    static volatile string cmd;
    static volatile int held;  // the key of the last shortcut: it must not count as "any key" until it is up
    static bool Down(int v) { return (GetAsyncKeyState(v) & 0x8000) != 0; }
    public static void WatchHotkeys() {
        var t = new Thread(() => {
            for (int i = 0; i < Keys.Length; i++)  // a shortcut taken by another program simply does not work here
                RegisterHotKey(IntPtr.Zero, i, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, (uint)Keys[i]);
            MSG m;
            while (GetMessage(out m, IntPtr.Zero, 0, 0) > 0)
                if (m.message == WM_HOTKEY) { held = Keys[(int)m.wParam]; cmd = Cmds[(int)m.wParam]; }
        });
        t.IsBackground = true; t.Start();
    }
    public static string TakeCmd() { string c = cmd; cmd = null; return c; }
    static bool Skip(int v) {
        // mouse buttons and modifiers alone (Shift, Ctrl, Alt, Win, CapsLock) do not stop it
        return v <= 6 || v == 0x10 || v == 0x11 || v == 0x12 || v == 0x14 ||
               v == 0x5B || v == 0x5C || (v >= 0xA0 && v <= 0xA5);
    }
    public static bool AnyKeyInTerminal() {
        bool down = false, chord = Down(0x11) && Down(0x12);
        if (held != 0 && !Down(held)) held = 0;
        for (int v = 8; v < 255; v++)
            if (!Skip(v) && v != held && !(chord && Array.IndexOf(Keys, v) >= 0) && Down(v)) { down = true; break; }
        if (!down) return false;
        uint pid; GetWindowThreadProcessId(GetForegroundWindow(), out pid);
        try {
            string n = Process.GetProcessById((int)pid).ProcessName;
            return Array.IndexOf(Terms, n) >= 0;
        } catch { return false; }
    }
}
"@

[Kb]::WatchHotkeys()

$cmdFile = Join-Path $dir "cmd"
$pausedFile = Join-Path $dir "paused"
$script:pausedAt = $null

# "", "stop", "pause", "next" or "back". Ordinary keys do not stop a paused reading: you may type meanwhile.
function Read-Cmd {
    $c = [Kb]::TakeCmd()
    if (-not $c -and (Test-Path $cmdFile)) {
        try { $c = [IO.File]::ReadAllText($cmdFile).Trim(); Remove-Item $cmdFile } catch { $c = "" }
    }
    if ($c -eq "pause") {
        if ($script:pausedAt) { $script:pausedAt = $null; Remove-Item $pausedFile -ErrorAction SilentlyContinue }
        else { $script:pausedAt = Get-Date; New-Item $pausedFile -ItemType File -Force | Out-Null }
    }
    if ($script:pausedAt) {
        if (((Get-Date) - $script:pausedAt).TotalMinutes -gt 30) { return "stop" }  # forgotten
    } elseif (-not $c -and [Kb]::AnyKeyInTerminal()) { return "stop" }
    return "$c"
}

if ($mode -eq "sapi") {
    Add-Type -AssemblyName System.Speech
    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $s.Rate = [Math]::Max(-10, [Math]::Min(10, $sapiRate))
    $lines = [IO.File]::ReadAllLines((Join-Path $dir "lines.txt"))
}

$i = 0
while ($true) {
    $f = Join-Path $dir ("{0:D3}.$mode" -f $i)
    # wait until this part is ready and nothing is paused
    while ($true) {
        if ($mode -eq "sapi") { if ($i -ge $lines.Count) { exit 0 }; $ready = $true }
        else {
            $end = Test-Path (Join-Path $dir "end")  # before the file: the last part may land just before "end"
            $ready = Test-Path $f
            if (-not $ready -and $end) { exit 0 }
        }
        $c = Read-Cmd
        if ($c -eq "stop") { exit 3 }
        if ($c -eq "back" -and $i -gt 0) { $i--; $f = Join-Path $dir ("{0:D3}.$mode" -f $i); continue }
        if ($ready -and -not $script:pausedAt) { break }
        Start-Sleep -Milliseconds 50
    }
    if ($mode -eq "sapi") {
        $v, $t = $lines[$i].Split([char]9, 2)
        try { $s.SelectVoice($v) } catch {}
        $said = $s.SpeakAsync($t)
    } else {
        if ($mode -eq "wav") {
            # Piper WAV: data (minus the 44-byte header) / bytes per second from the header
            $b = [IO.File]::ReadAllBytes($f)
            $ms = [int](($b.Length - 44) * 1000 / [BitConverter]::ToInt32($b, 28)) + 150
        } else {
            # edge-tts gives 48 kbit/s CBR MP3, so the length follows from the file size
            $ms = [int]((Get-Item $f).Length * 8 / 48) + 150
        }
        $p = New-Object System.Windows.Media.MediaPlayer
        $p.Open([Uri]$f); $p.Volume = 1.0
        Start-Sleep -Milliseconds 120
        $p.Play()
    }
    $sw = [Diagnostics.Stopwatch]::StartNew()  # time actually played, without pauses
    $c = ""
    while ($true) {
        if ($mode -eq "sapi") { if ($said.IsCompleted) { break } } elseif ($sw.ElapsedMilliseconds -ge $ms) { break }
        $c = Read-Cmd
        if ($c -eq "pause") {
            if ($script:pausedAt) { $sw.Stop(); if ($mode -eq "sapi") { $s.Pause() } else { $p.Pause() } }
            else { $sw.Start(); if ($mode -eq "sapi") { $s.Resume() } else { $p.Play() } }
        } elseif ($c) { break }
        Start-Sleep -Milliseconds 50
    }
    if ($mode -eq "sapi") { $s.SpeakAsyncCancelAll(); if ($s.State -eq "Paused") { $s.Resume() } }
    else { $p.Stop(); $p.Close() }
    if ($c -eq "stop") { exit 3 }
    if ($c -in "next", "back" -and $script:pausedAt) {  # skipping also ends the pause
        $script:pausedAt = $null; Remove-Item $pausedFile -ErrorAction SilentlyContinue
    }
    if ($c -ne "back") { $i++ } elseif ($sw.ElapsedMilliseconds -lt 2000 -and $i -gt 0) { $i-- }
}
