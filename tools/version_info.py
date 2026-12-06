"""Файл с описанием версии для PyInstaller (--version-file): название, версия и автор
видны в свойствах .exe, а антивирусы реже принимают программу за подозрительную.

    python tools/version_info.py ПУТЬ"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pcc.config import APP_NAME, APP_VERSION  # noqa: E402

nums = [int(x) for x in APP_VERSION.split(".")[:4] if x.isdigit()]
nums += [0] * (4 - len(nums))
text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(nums)}, prodvers={tuple(nums)}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Chepuh1'),
      StringStruct('FileDescription', '{APP_NAME} — очистка и обслуживание ПК'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', '{APP_NAME}.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
out = sys.argv[1] if len(sys.argv) > 1 else "version_info.txt"
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, "w", encoding="utf-8") as f:
    f.write(text)
print(APP_VERSION)
