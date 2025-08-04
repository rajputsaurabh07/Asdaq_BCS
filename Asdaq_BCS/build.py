# build.py
import re
import subprocess
import sys

# 1. Read the version from the single source of truth
with open('app/_version.py', 'r') as f:
    version_file_content = f.read()

version_match = re.search(r"^__version__ = ['\"]([^'\"]*)['\"]", version_file_content, re.M)
if not version_match:
    raise RuntimeError("Unable to find version string.")

version = version_match.group(1)
print(f"Project Version: {version}")

# 2. Create an Inno Setup preprocessor file with the version
ispp_content = f'#define MyAppVersion "{version}"\n'
with open('version.ispp', 'w') as f:
    f.write(ispp_content)

print("Created version.ispp for Inno Setup.")

# 3. (Optional but Recommended) Run PyInstaller
print("\nRunning PyInstaller...")
subprocess.run([sys.executable, "-m", "PyInstaller", "DLMSMeterReader.spec", "--clean"], check=True)

# 4. (Optional but Recommended) Compile the Inno Setup script
# Make sure 'ISCC.exe' is in your system's PATH
# The path might be 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
print("\nRunning Inno Setup Compiler...")
try:
    subprocess.run(["iscc", "ASDAQ BCS.isis"], check=True)
    print("\nBuild complete! Installer created.")
except FileNotFoundError:
    print("\nWARNING: 'iscc.exe' not found in PATH. Please compile 'ASDAQ BCS.isis' manually.")