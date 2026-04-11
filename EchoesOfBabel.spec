# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[('C:\\Users\\jlhal\\AppData\\Local\\Programs\\Python\\Python312\\Lib\\site-packages\\vosk\\libvosk.dll', 'vosk'), ('C:\\Users\\jlhal\\AppData\\Local\\Programs\\Python\\Python312\\Lib\\site-packages\\vosk\\libgcc_s_seh-1.dll', 'vosk'), ('C:\\Users\\jlhal\\AppData\\Local\\Programs\\Python\\Python312\\Lib\\site-packages\\vosk\\libstdc++-6.dll', 'vosk'), ('C:\\Users\\jlhal\\AppData\\Local\\Programs\\Python\\Python312\\Lib\\site-packages\\vosk\\libwinpthread-1.dll', 'vosk')],
    datas=[('img', 'img'), ('model', 'model'), ('menu_theme.mp3', '.'), ('echoes_save.db', '.')],
    hiddenimports=['vosk', 'vosk.vosk_cffi'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EchoesOfBabel',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['img\\echoes-of-babel.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EchoesOfBabel',
)
