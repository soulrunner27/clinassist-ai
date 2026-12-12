# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for ClinAssist AI (Windows 10/11, windowed, --onedir).
# Build with:  build.bat   (or: pyinstaller --noconfirm --clean build_windows.spec)
# Output:      dist\ClinicalAIAssistant\ClinicalAIAssistant.exe
#
# --onedir is used deliberately (docs/DEPLOYMENT.md): it starts much faster than
# --onefile for CustomTkinter apps and triggers fewer antivirus false positives.

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = SPECPATH  # noqa: F821 - provided by PyInstaller

ctk_datas, ctk_binaries, ctk_hidden = collect_all("customtkinter")  # themes + assets
mu_datas, mu_binaries, mu_hidden = collect_all("pymupdf")           # MuPDF native libs

hiddenimports = (
    ctk_hidden + mu_hidden + collect_submodules("src")
    + ["sqlite3", "_sqlite3", "requests", "certifi"]
)

a = Analysis(  # noqa: F821
    ["src/main.py"],
    pathex=[ROOT],
    binaries=ctk_binaries + mu_binaries,
    datas=ctk_datas + mu_datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # Dev/test-only packages are never shipped in the executable.
    excludes=["pytest", "_pytest", "ruff", "pre_commit", "tests", "scripts",
              "pymupdf4llm", "pymupdf_layout", "IPython", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ClinicalAIAssistant",
    console=False,          # windowed (--noconsole)
    disable_windowed_traceback=False,
    upx=False,              # UPX increases antivirus false positives
    debug=False,
    strip=False,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ClinicalAIAssistant",
)
