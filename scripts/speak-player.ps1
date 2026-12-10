# Player for speak.py. Plays 000.mp3, 001.mp3, ... ("wav" mode: 000.wav, ...) from the queue folder
# until an "end" file appears. "sapi" mode reads lines.txt ("voice<TAB>text") with Windows voices.
# Stops (exit 3) when a key is pressed while a terminal or editor window has focus.
param([string]$dir, [string]$mode = "mp3", [int]$sapiRate = 2)

Add-Type -AssemblyName PresentationCore
Add-Type @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
public static class Kb {
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int v);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    static readonly string[] Terms = { "WindowsTerminal", "OpenConsole", "conhost", "Code", "Cursor",
                                       "wezterm-gui", "alacritty", "mintty", "Tabby", "Hyper" };
    static bool Skip(int v) {
        // mouse buttons and modifiers alone (Shift, Ctrl, Alt, Win, CapsLock) do not stop it
        return v <= 6 || v == 0x10 || v == 0x11 || v == 0x12 || v == 0x14 ||
               v == 0x5B || v == 0x5C || (v >= 0xA0 && v <= 0xA5);
    }
    public static bool AnyKeyInTerminal() {
        bool down = false;
        for (int v = 8; v < 255; v++)
            if (!Skip(v) && (GetAsyncKeyState(v) & 0x8000) != 0) { down = true; break; }
        if (!down) return false;
        uint pid; GetWindowThreadProcessId(GetForegroundWindow(), out pid);
        try {
            string n = Process.GetProcessById((int)pid).ProcessName;
            return Array.IndexOf(Terms, n) >= 0;
        } catch { return false; }
    }
}
"@

function Wait-Ms([int]$ms) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $ms) {
        if ([Kb]::AnyKeyInTerminal()) { return $false }
        Start-Sleep -Milliseconds 50
    }
    return $true
}

if ($mode -eq "sapi") {
    Add-Type -AssemblyName System.Speech
    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $s.Rate = [Math]::Max(-10, [Math]::Min(10, $sapiRate))
    foreach ($l in [IO.File]::ReadAllLines((Join-Path $dir "lines.txt"))) {
        $v, $t = $l.Split([char]9, 2)
        try { $s.SelectVoice($v) } catch {}
        $s.SpeakAsync($t) | Out-Null
        while ($s.State -eq "Speaking") {
            if ([Kb]::AnyKeyInTerminal()) { $s.SpeakAsyncCancelAll(); exit 3 }
            Start-Sleep -Milliseconds 50
        }
    }
    exit 0
}

$i = 0
while ($true) {
    $f = Join-Path $dir ("{0:D3}.$mode" -f $i)
    while (-not (Test-Path $f)) {
        if (Test-Path (Join-Path $dir "end")) { exit 0 }
        if ([Kb]::AnyKeyInTerminal()) { exit 3 }
        Start-Sleep -Milliseconds 50
    }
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
    $ok = Wait-Ms $ms
    $p.Stop(); $p.Close()
    if (-not $ok) { exit 3 }
    $i++
}
