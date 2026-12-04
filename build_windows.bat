@echo off
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --onefile --windowed --name "VN_Voice_Studio" --add-data "static;static" desktop.py
echo Build xong! File chay nam trong thu muc dist\VN_Voice_Studio.exe
pause
