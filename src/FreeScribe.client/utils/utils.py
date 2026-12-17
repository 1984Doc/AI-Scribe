import ctypes
import os
import subprocess
import sys
from utils.file_utils import get_file_path
from utils.log_config import logger

# Define the mutex name and error code
MUTEX_NAME = 'Global\\FreeScribe_Instance'
ERROR_ALREADY_EXISTS = 183

# Global variable to store the mutex handle
mutex = None

# function to check if another instance of the application is already running
def window_has_running_instance() -> bool:
    """
    Check if another instance of the application is already running.
    Returns:
        bool: True if another instance is running, False otherwise
    """
    global mutex

    # Create a named mutex
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS

def bring_to_front(app_name: str):
    """
    Bring the window with the given handle to the front.
    Parameters:
        app_name (str): The name of the application window to bring to the front
    """

    # TODO - Check platform and handle for different platform
    U32DLL = ctypes.WinDLL('user32')
    SW_SHOW = 5
    hwnd = U32DLL.FindWindowW(None, app_name)
    U32DLL.ShowWindow(hwnd, SW_SHOW)
    U32DLL.SetForegroundWindow(hwnd)


_source_version = None


def get_application_version():
    """The version from the ``__version__`` file release builds include; when running from source (no such
    file) the git tag of the checkout, marked "(from source)"."""
    global _source_version
    try:
        with open(get_file_path('__version__'), 'r') as file:
            return file.read().strip()
    except OSError:
        if getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS"):
            logger.exception("Failed to read version file")     # a release build should always have it
            return "vx.x.x.alpha"
    if _source_version is None:
        _source_version = "development version"
        try:
            here = os.path.dirname(os.path.abspath(__file__))
            tag = subprocess.run(["git", "describe", "--tags", "--always"], cwd=here, capture_output=True,
                                 text=True, timeout=5).stdout.strip()
            if tag:
                _source_version = f"{tag} (from source)"
        except (OSError, subprocess.SubprocessError):
            pass
        logger.info(f"Running from source: version {_source_version}")
    return _source_version
