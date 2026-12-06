Set WshShell = CreateObject("WScript.Shell")
strPath = "C:\Users\siddu\.gemini\antigravity\scratch\safegrid"
WshShell.CurrentDirectory = strPath
WshShell.Run "python run_247_service.py", 0, False
Set WshShell = Nothing
