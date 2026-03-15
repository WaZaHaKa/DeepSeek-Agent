# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the DeepSeek Agent GUI (pywebview + HTML/CSS/JS)."""

import os

block_cipher = None

frontend_src = os.path.join('src', 'gui', 'frontend')

a = Analysis(
    ['src/gui/app.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        # Bundle the entire frontend directory (HTML, CSS, JS, vendor libs)
        (frontend_src, os.path.join('frontend')),
    ],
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
        # pywebview and rendering backends
        'webview',
        'webview.platforms',
        'webview.platforms.edgechromium',
        'webview.platforms.winforms',
        'webview.platforms.cef',
        'clr',
        'clr_loader',
        'pythonnet',
        'System',
        'System.Windows.Forms',
        'System.Drawing',
        'System.Threading',
        # bottle (used internally by pywebview for js_api)
        'bottle',
        # proxy / socket
        'proxy',
        'socket',
        'http.server',
        'socketserver',
        # Project modules
        'src',
        'src.agent',
        'src.agent.runtime',
        'src.agent.types',
        'src.agent.tools',
        'src.agent.approval',
        'src.agent.profiles',
        'src.api_client',
        'src.api_client.client',
        'src.api_client.async_client',
        'src.api_client.models',
        'src.api_client.exceptions',
        'src.utils',
        'src.utils.config',
        'src.utils.formatting',
        'src.utils.tokens',
        'src.gui',
        'src.gui.app',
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
    name='deepseek-agent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
