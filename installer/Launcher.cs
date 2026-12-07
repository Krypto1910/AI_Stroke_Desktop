using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("AI Stroke")]
[assembly: AssemblyProduct("AI Stroke")]
[assembly: AssemblyVersion("0.1.0.0")]
[assembly: AssemblyFileVersion("0.1.0.0")]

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
            {
                using (var setupLock = new Mutex(false, @"Local\AIStrokeRuntimeSetup"))
                {
                    try
                    {
                        if (!setupLock.WaitOne(0))
                            return 0;
                    }
                    catch (AbandonedMutexException) { }
                    try
                    {
                        if (!File.Exists(python) || !File.Exists(ready))
                        {
                            if (File.Exists(ready)) File.Delete(ready);
                            if (!SetUp(app, runtime) || !File.Exists(python) || !File.Exists(ready))
                                throw new InvalidOperationException("Automatic setup could not finish. Reopen AI Stroke to retry.");
                        }
                    }
                    finally { setupLock.ReleaseMutex(); }
                }
            }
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

    private static bool SetUp(string app, string runtime)
    {
        Application.EnableVisualStyles();
        using (var dialog = new Form())
        using (var status = new Label())
        using (var progress = new ProgressBar())
        {
            dialog.Text = "AI Stroke Setup";
            dialog.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            dialog.StartPosition = FormStartPosition.CenterScreen;
            dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.MaximizeBox = false;
            dialog.ControlBox = false;
            dialog.ClientSize = new Size(420, 92);
            status.Text = "Preparing the first-time setup...";
            status.SetBounds(16, 16, 388, 23);
            progress.SetBounds(16, 50, 388, 16);
            progress.Style = ProgressBarStyle.Marquee;
            dialog.Controls.Add(status);
            dialog.Controls.Add(progress);
            var command = new ProcessStartInfo(
                Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" +
                Path.Combine(app, "installer", "runtime.ps1") + "\" -RuntimeRoot \"" + runtime + "\"")
            {
                WorkingDirectory = app,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true
            };
            bool succeeded = false;
            Exception failure = null;
            dialog.Shown += async (sender, args) =>
            {
                try
                {
                    succeeded = await Task.Run(() =>
                    {
                        using (Process process = Process.Start(command))
                        {
                            string line;
                            while ((line = process.StandardOutput.ReadLine()) != null)
                            {
                                if (!line.StartsWith("SETUP: ", StringComparison.Ordinal)) continue;
                                string message = line.Substring(7);
                                dialog.BeginInvoke(new Action(() => status.Text = message));
                            }
                            process.WaitForExit();
                            return process.ExitCode == 0;
                        }
                    });
                }
                catch (Exception error) { failure = error; }
                finally { dialog.Close(); }
            };
            Application.Run(dialog);
            if (failure != null) throw new InvalidOperationException(failure.Message, failure);
            return succeeded;
        }
    }
}
