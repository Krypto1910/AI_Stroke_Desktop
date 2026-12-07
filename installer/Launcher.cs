using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows.Forms;

[assembly: AssemblyTitle("AI Stroke")]
[assembly: AssemblyProduct("AI Stroke")]
[assembly: AssemblyVersion("0.1.1.0")]
[assembly: AssemblyFileVersion("0.1.1.0")]

internal static class Launcher
{
    [STAThread]
    private static int Main()
    {
        string app = AppDomain.CurrentDomain.BaseDirectory;
        string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AI_Stroke");
        try
        {
            string key = File.ReadAllText(Path.Combine(app, "installer", "runtime-key.txt")).Trim();
            if (!Regex.IsMatch(key, "^[a-f0-9]{16}$"))
                throw new InvalidDataException("The installed runtime identifier is invalid.");

            string runtime = Path.Combine(data, "runtimes", key);
            string python = Path.Combine(runtime, "Scripts", "pythonw.exe");
            string ready = Path.Combine(runtime, "ready.txt");
            if (!File.Exists(python) || !File.Exists(ready))
                throw new InvalidOperationException("The AI Stroke environment is incomplete. Run AI Stroke Setup again.");

            Process.Start(new ProcessStartInfo(python, "-m launcher.desktop_launcher")
            {
                WorkingDirectory = app,
                UseShellExecute = false,
                CreateNoWindow = true
            });
            return 0;
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message + "\n\nSetup log:\n" + Path.Combine(data, "logs", "setup.log"),
                "AI Stroke", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
