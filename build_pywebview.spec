# -*- mode: python ; coding: utf-8 -*-
# PyInstaller specification for Metadata Updater (pywebview version)
# This spec file configures PyInstaller to bundle the pywebview application

import sys

block_cipher = None

# Platform-appropriate icon: .ico for Windows EXE, .icns for macOS bundles
if sys.platform == 'win32':
    APP_ICON = 'assets/icon.ico'
elif sys.platform == 'darwin':
    APP_ICON = 'assets/icon.icns'
else:
    APP_ICON = None

# Analysis: define what gets bundled into the application
a = Analysis(
    ['src/main.py'],  # Entry point
    pathex=['src'],
    binaries=[],
    datas=[
        # Configuration and data files
        ('config/categorized_genres.json', 'config'),
        ('config/genre_characteristics.json', 'config'),
        # Application icon assets
        ('assets/icon.ico', 'assets'),
        ('assets/icon.icns', 'assets'),
        # Web UI files for pywebview
        ('web/index.html', 'web'),
        ('web/styles.css', 'web'),
        ('web/js/main.js', 'web/js'),
        ('web/js/state.js', 'web/js'),
        ('web/js/api.js', 'web/js'),
        ('web/js/utils.js', 'web/js'),
        ('web/js/modals.js', 'web/js'),
        ('web/js/fields.js', 'web/js'),
        ('web/js/files.js', 'web/js'),
        ('web/js/processing.js', 'web/js'),
        ('web/js/review.js', 'web/js'),
        ('web/js/settings.js', 'web/js'),
        ('web/js/buttons.js', 'web/js'),
    ],
    hiddenimports=[
        # PyWebView dependencies (package imports as 'webview')
        'webview',
        'webview.dom',
        # Audio processing
        'mutagen',
        'mutagen.mp3',
        'mutagen.mp4',
        'mutagen.id3',
        # API clients
        'requests',
        'requests.auth',
        'requests.exceptions',
        'musicbrainzngs',
        'openai',
        'rapidfuzz',
        # Web scraping (Riddim scraper)
        'httpx',
        'bs4',
        # Core modules
        'metadata_updater_webview',
        'api',
        'integration_helper',
        'simplified_metadata_searcher',
        'simplified_mb_integration',
        'simplified_spotify_integration',
        'artist_normalizer',
        'title_normalizer',
        'settings_manager',
        'rate_limiter',
        'unified_cache_manager',
        'resource_path',
        'enhanced_genre_detector',
        'audio_utilities',
        'riddim_scraper',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude PyQt6 completely
        'PyQt6',
        'PyQt6.QtCore',
        'PyQt6.QtWidgets',
        'PyQt6.QtGui',
        # Exclude other GUI frameworks not needed
        'tkinter',
        'wxPython',
        'PySide2',
        'PySide6',
        'PyQt5',
        # Exclude NLTK (unused, causes numpy compatibility issue in PyInstaller)
        'nltk',
        # Exclude RAG dependencies (causes numpy compatibility issues in PyInstaller)
        # App gracefully falls back to standard genre detection if RAG unavailable
        'langchain_community',
        'chromadb',
        'langchain_huggingface',
        'sentence_transformers',
    ],
    noarchive=False,
    optimize=2,  # Full optimization
)

# PYZ: create a Python archive
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# EXE: create the executable
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Metadata Updater',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # GUI application (no console)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[APP_ICON] if APP_ICON else None,
)

# BUNDLE: create macOS app bundle
app = BUNDLE(
    exe,
    name='Metadata Updater.app',
    icon='assets/icon.icns',
    bundle_identifier='com.djzrex.metadata-updater',
    info_plist={
        'NSPrincipalClass': 'NSApplication',
        'NSHighResolutionCapable': 'True',
    },
)
