using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace UltronWinControl
{
    class Program
    {
        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        private static string EscapeJson(string s)
        {
            if (s == null) return "";
            StringBuilder sb = new StringBuilder(s.Length + 8);
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                if (c == '"') sb.Append("\\\"");
                else if (c == '\\') sb.Append("\\\\");
                else if (c == '\n') sb.Append("\\n");
                else if (c == '\r') sb.Append("\\r");
                else if (c == '\t') sb.Append("\\t");
                else if ((int)c < 0x20) sb.Append("\\u" + ((int)c).ToString("x4"));
                else sb.Append(c);
            }
            return sb.ToString();
        }

        private static string ReadWindowTitle(IntPtr hWnd)
        {
            StringBuilder sb = new StringBuilder(512);
            int len = GetWindowText(hWnd, sb, sb.Capacity);
            if (len <= 0) return "";
            return sb.ToString().Trim();
        }

        private static void PrintHealth()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            sb.Append("\"language\":\"csharp\",");
            sb.Append("\"service\":\"ultron_wincontrol\",");
            sb.Append("\"execution_mode\":\"native_binary\",");
            sb.Append("\"native_win32\":true,");
            sb.Append("\"machine_name\":\"" + EscapeJson(Environment.MachineName) + "\",");
            sb.Append("\"os_version\":\"" + EscapeJson(Environment.OSVersion.ToString()) + "\",");
            sb.Append("\"processor_count\":" + Environment.ProcessorCount + ",");
            sb.Append("\"clr_version\":\"" + EscapeJson(Environment.Version.ToString()) + "\"");
            sb.Append("}");
            Console.WriteLine(sb.ToString());
        }

        private static void PrintActiveWindow()
        {
            IntPtr hWnd = GetForegroundWindow();
            string title = ReadWindowTitle(hWnd);
            uint pid = 0;
            if (hWnd != IntPtr.Zero)
            {
                GetWindowThreadProcessId(hWnd, out pid);
            }
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            sb.Append("\"language\":\"csharp\",");
            sb.Append("\"execution_mode\":\"native_binary\",");
            sb.Append("\"native_win32\":true,");
            sb.Append("\"hwnd\":" + hWnd.ToInt64() + ",");
            sb.Append("\"pid\":" + pid + ",");
            sb.Append("\"title\":\"" + EscapeJson(title) + "\"");
            sb.Append("}");
            Console.WriteLine(sb.ToString());
        }

        private static void PrintVisibleWindows()
        {
            List<string> items = new List<string>();
            EnumWindows(delegate(IntPtr hWnd, IntPtr lParam)
            {
                if (items.Count >= 20) return false;
                if (!IsWindowVisible(hWnd)) return true;
                string title = ReadWindowTitle(hWnd);
                if (title.Length == 0) return true;
                uint pid = 0;
                GetWindowThreadProcessId(hWnd, out pid);
                items.Add("{\"hwnd\":" + hWnd.ToInt64() + ",\"pid\":" + pid + ",\"title\":\"" + EscapeJson(title) + "\"}");
                return true;
            }, IntPtr.Zero);

            StringBuilder sb = new StringBuilder();
            sb.Append("{\"language\":\"csharp\",\"execution_mode\":\"native_binary\",\"native_win32\":true,\"count\":" + items.Count + ",\"windows\":[");
            for (int i = 0; i < items.Count; i++)
            {
                if (i > 0) sb.Append(",");
                sb.Append(items[i]);
            }
            sb.Append("]}");
            Console.WriteLine(sb.ToString());
        }

        private static void PrintTopProcesses()
        {
            Process[] all = Process.GetProcesses();
            List<Process> list = new List<Process>();
            for (int i = 0; i < all.Length; i++)
            {
                list.Add(all[i]);
            }
            list.Sort(delegate(Process a, Process b)
            {
                long ma = 0;
                long mb = 0;
                try { ma = a.WorkingSet64; } catch { }
                try { mb = b.WorkingSet64; } catch { }
                return mb.CompareTo(ma);
            });

            int limit = list.Count < 12 ? list.Count : 12;
            StringBuilder sb = new StringBuilder();
            sb.Append("{\"language\":\"csharp\",\"execution_mode\":\"native_binary\",\"native_win32\":true,\"processes\":[");
            for (int i = 0; i < limit; i++)
            {
                Process p = list[i];
                double mb = 0.0;
                try { mb = p.WorkingSet64 / (1024.0 * 1024.0); } catch { }
                if (i > 0) sb.Append(",");
                sb.Append("{\"pid\":" + p.Id + ",\"name\":\"" + EscapeJson(p.ProcessName) + "\",\"memory_mb\":" + mb.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + "}");
            }
            sb.Append("]}");
            Console.WriteLine(sb.ToString());
        }

        static int Main(string[] args)
        {
            string mode = (args != null && args.Length > 0) ? args[0].ToLowerInvariant() : "--health";
            if (mode == "--active-window")
            {
                PrintActiveWindow();
            }
            else if (mode == "--list-windows")
            {
                PrintVisibleWindows();
            }
            else if (mode == "--processes")
            {
                PrintTopProcesses();
            }
            else
            {
                PrintHealth();
            }
            return 0;
        }
    }
}
