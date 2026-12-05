Set shell = CreateObject("WScript.Shell")
shell.CurrentDirectory = "D:\ultron"
shell.Run """D:\ultron\.venv\Scripts\pythonw.exe"" ""D:\ultron\main.py"" --mode hud", 0, False
