using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

namespace JingJingPetLauncher
{
    internal static class Program
    {
        [STAThread]
        private static void Main(string[] args)
        {
            try
            {
                string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
                string mainPy = Path.Combine(baseDir, "main.py");
                if (!File.Exists(mainPy))
                {
                    MessageBox.Show(
                        "未找到主程序文件：\n" + mainPy,
                        "鲸鲸桌宠启动失败",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return;
                }

                string pythonw = FindPythonW(baseDir);
                if (string.IsNullOrEmpty(pythonw))
                {
                    MessageBox.Show(
                        "未找到可用的 Pythonw 运行环境（已检查本地 .venv / Conda / 系统 PATH）。\n请先安装 Python 3.10+ 并执行：pip install -r requirements.txt",
                        "鲸鲸桌宠启动失败",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return;
                }

                string tempDir = Path.Combine(baseDir, "data", "tmp");
                try { Directory.CreateDirectory(tempDir); } catch { }

                var psi = new ProcessStartInfo();
                psi.FileName = pythonw;
                string extraArgs = "";
                if (args != null && args.Length > 0)
                {
                    foreach (string a in args)
                    {
                        extraArgs += " \"" + a.Replace("\"", "\\\"") + "\"";
                    }
                }
                psi.Arguments = "\"" + mainPy + "\"" + extraArgs;
                psi.WorkingDirectory = baseDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.WindowStyle = ProcessWindowStyle.Hidden;

                // Ensure Anaconda DLL directories and UTF-8 / non-C temp paths are set cleanly
                string pyDir = Path.GetDirectoryName(pythonw) ?? "";
                string curPath = Environment.GetEnvironmentVariable("PATH") ?? "";
                string extraPath = string.Join(";", new[]
                {
                    pyDir,
                    Path.Combine(pyDir, "Library", "mingw-w64", "bin"),
                    Path.Combine(pyDir, "Library", "usr", "bin"),
                    Path.Combine(pyDir, "Library", "bin"),
                    Path.Combine(pyDir, "Scripts")
                });
                psi.EnvironmentVariables["PATH"] = extraPath + ";" + curPath;
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                if (Directory.Exists(tempDir))
                {
                    psi.EnvironmentVariables["TEMP"] = tempDir;
                    psi.EnvironmentVariables["TMP"] = tempDir;
                }

                Process proc = Process.Start(psi);
                if (proc == null)
                {
                    MessageBox.Show("无法启动鲸鲸进程。", "鲸鲸桌宠", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return;
                }

                // Wait briefly to catch any immediate startup error (single-instance handoff exits with code 0)
                if (proc.WaitForExit(1800) && proc.ExitCode != 0)
                {
                    string crashLog = Path.Combine(baseDir, "data", "crash.log");
                    string details = File.Exists(crashLog) ? File.ReadAllText(crashLog) : ("退出代码：" + proc.ExitCode);
                    if (details.Length > 900) details = details.Substring(0, 900) + "...";
                    MessageBox.Show(
                        "鲸鲸启动时遇到错误：\n\n" + details,
                        "鲸鲸桌宠诊断",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning
                    );
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "启动器异常：\n" + ex.Message,
                    "鲸鲸桌宠启动失败",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
            }
        }

        private static string FindPythonW(string baseDir)
        {
            // 1. Prefer project-local virtual environment (.venv / venv)
            string[] localVenvs = new[]
            {
                Path.Combine(baseDir, ".venv", "Scripts", "pythonw.exe"),
                Path.Combine(baseDir, "venv", "Scripts", "pythonw.exe"),
            };
            foreach (string v in localVenvs)
            {
                if (File.Exists(v)) return v;
            }

            // 2. Active virtual / conda environment
            foreach (string envVar in new[] { "VIRTUAL_ENV", "CONDA_PREFIX" })
            {
                string envDir = Environment.GetEnvironmentVariable(envVar) ?? "";
                if (!string.IsNullOrEmpty(envDir))
                {
                    string p1 = Path.Combine(envDir, "Scripts", "pythonw.exe");
                    if (File.Exists(p1)) return p1;
                    string p2 = Path.Combine(envDir, "pythonw.exe");
                    if (File.Exists(p2)) return p2;
                }
            }

            // 3. System PATH (skip WindowsApps stub & LibreOffice bundled Python)
            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string dir in pathEnv.Split(';'))
            {
                try
                {
                    string d = dir.Trim();
                    if (string.IsNullOrEmpty(d)) continue;
                    string low = d.ToLowerInvariant();
                    if (low.Contains("windowsapps") || low.Contains("libreoffice")) continue;
                    string p = Path.Combine(d, "pythonw.exe");
                    if (File.Exists(p)) return p;
                }
                catch { }
            }

            // 4. Common Windows Python / Anaconda / Miniconda install locations
            string userProfile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            try
            {
                string pyBase = Path.Combine(localApp, "Programs", "Python");
                if (Directory.Exists(pyBase))
                {
                    string[] dirs = Directory.GetDirectories(pyBase, "Python3*");
                    Array.Sort(dirs);
                    Array.Reverse(dirs);
                    foreach (string pd in dirs)
                    {
                        string p = Path.Combine(pd, "pythonw.exe");
                        if (File.Exists(p)) return p;
                    }
                }
            }
            catch { }

            string[] common = new[]
            {
                Path.Combine(userProfile, "anaconda3", "pythonw.exe"),
                Path.Combine(userProfile, "miniconda3", "pythonw.exe"),
                @"C:\ProgramData\Anaconda3\pythonw.exe",
                @"C:\ProgramData\miniconda3\pythonw.exe",
                @"D:\Anaconda\pythonw.exe",
                @"D:\Anaconda3\pythonw.exe",
                @"D:\Miniconda3\pythonw.exe",
            };
            foreach (string c in common)
            {
                if (File.Exists(c)) return c;
            }
            return "";
        }
    }
}
