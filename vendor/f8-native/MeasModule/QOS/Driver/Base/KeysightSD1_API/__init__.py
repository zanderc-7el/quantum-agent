import os
import sys

if sys.version_info.major >= 3 and sys.version_info.minor >= 8:
    if os.name == 'nt':
        try:
            os.add_dll_directory('C:\\Program Files\\Keysight\\SD1\\shared')
        except:
            print("WARNING: os.add_dll_directory('C:\\Program Files\\Keysight\\SD1\\shared') error and pass")
    else:
        pass
