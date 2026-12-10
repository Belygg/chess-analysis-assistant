# PyInstaller recipe for the installed app. Run packaging\build.ps1 instead of calling this directly.
# Output: build\dist\ChessAssistant\ (ChessAssistant.exe + _internal\, Python included).

import os

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[os.path.join(SPECPATH, "..")],
    # pynput picks its Windows backend at runtime, so PyInstaller can't see these imports.
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    excludes=["pytest", "tkinter", "chess_assistant.tools"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ChessAssistant",
    console=False,        # no black console window; messages go to data\chess_assistant.log
)
coll = COLLECT(exe, a.binaries, a.datas, name="ChessAssistant")
