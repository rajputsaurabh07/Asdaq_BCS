# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_data_files

block_cipher = None

# --- Automatically collect data files from the gurux_dlms library ---
gurux_datas = collect_data_files('gurux_dlms')

a = Analysis(
    ['main_app.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('data', 'data'),
        ('icons', 'icons'),  # <-- ADD THIS LINE to bundle the icons
        ('icons/favicon.ico', '.'),  # Add this line
        ('sands_tool', 'sands_tool')
    ] + gurux_datas,
    hiddenimports=[
        'pyzipper',
        'serial.tools.list_ports',
        'matplotlib.backends.backend_tkagg',
        'reportlab',
        'reportlab.platypus',
        'reportlab.lib.pagesizes',
        'reportlab.lib.colors',
        'reportlab.lib.units',
        'reportlab.lib.enums',
        'reportlab.lib.styles',
        'Pillow' # It's good practice to add Pillow here as well
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ASDAQ BCS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,         # IMPORTANT: False for GUI (non-console) applications
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=r'D:\AnilSir_Development\dlms_meter_reader_python\Asdaq_BCS\icons\favicon.ico'
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DLMSMeterReader', # This will be the name of the output folder
)