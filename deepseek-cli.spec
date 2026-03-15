# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the DeepSeek CLI executable."""

block_cipher = None

a = Analysis(
    ['src/cli_tools/main.py'],
    pathex=['.'],
    binaries=[],
    datas=[],
    hiddenimports=[
        # httpx and its transport layer
        'httpx',
        'httpx._transports',
        'httpx._transports.default',
        'httpcore',
        'httpcore._sync',
        'httpcore._sync.connection_pool',
        'httpcore._sync.http_proxy',
        'httpcore._sync.http11',
        'httpcore._sync.connection',
        'httpcore._sync.interfaces',
        'httpcore._async',
        'httpcore._backends',
        'httpcore._backends.sync',
        # HTTP/1.1 protocol
        'h11',
        'h11._connection',
        'h11._events',
        'h11._state',
        # SSL / certificates
        'certifi',
        'ssl',
        # YAML config
        'yaml',
        # Encoding support
        'encodings',
        'encodings.idna',
        # Project modules
        'src',
        'src.api_client',
        'src.api_client.client',
        'src.api_client.async_client',
        'src.api_client.models',
        'src.api_client.exceptions',
        'src.utils',
        'src.utils.config',
        'src.utils.formatting',
        'src.utils.tokens',
        'src.cli_tools',
        'src.cli_tools.main',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'streamlit',
        'pytest',
        'black',
        'ruff',
        'mypy',
        'tkinter',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    a.zipfiles,
    name='deepseek',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
)
