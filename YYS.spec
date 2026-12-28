# -*- mode: python ; coding: utf-8 -*-

import os

runtime_hooks = []
build_version = os.environ.get('YYS_VERSION')
if build_version:
    hook_dir = os.path.join(SPECPATH, 'build')
    os.makedirs(hook_dir, exist_ok=True)
    version_hook = os.path.join(hook_dir, 'yys_version_runtime.py')
    with open(version_hook, 'w', encoding='utf-8') as hook_file:
        hook_file.write(
            "import os\n"
            f"os.environ['YYS_VERSION'] = {build_version!r}\n"
        )
    runtime_hooks = [version_hook]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('main.ui', '.'),
        ('release/config.ini', '.'),
        ('icon.png', '.'),
        ('yys', 'yys'),
        ('nsh', 'nsh'),
        ('extra', 'extra'),
    ],
    hiddenimports=['yys', 'nsh'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=runtime_hooks,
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
    name='YYS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
