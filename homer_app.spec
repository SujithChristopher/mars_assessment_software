# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the unified HOMER app.

Build:  uv run pyinstaller homer_app.spec
Output: dist/homer_app.exe
"""
import os

from PyInstaller.utils.hooks import collect_data_files

# The S3 keys in .env end up inside the exe, as in mars_assessment.spec, and can
# be recovered from it. Use a least-privilege key.
datas = [
    ('mars_icon.png', '.'),
    # Each app looks for its files at the root of the bundle.
    ('homer_pluto/assets', 'assets'),
    ('homer_pdf/files', 'files'),
    ('homer_pdf/redcap/example/events.csv', 'redcap/example'),
]
for env_file, folder in (('.env', '.'), ('homer_pluto/.env', 'homer_pluto')):
    if os.path.exists(os.path.join(SPECPATH, env_file)):
        datas.append((env_file, folder))

# boto3 reads its service descriptions from disk at run time.
datas += collect_data_files('boto3') + collect_data_files('botocore')

a = Analysis(
    ['homer_app.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name='homer_app',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='mars_icon.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
