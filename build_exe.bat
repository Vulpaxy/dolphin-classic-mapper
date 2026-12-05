@echo off
rem Builds dist\DolphinClassicMapper.exe (needs: pip install pyinstaller pygame)
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onefile --windowed --name DolphinClassicMapper ^
  --icon icon.ico --add-data "icon.png;." --add-data "icon.ico;." ^
  --hidden-import mapper_gui dolphin_classic_mapper.py
