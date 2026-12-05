"""Start the NoteVault desktop app.

In VS Code: open this file and click the Run (triangle) button, or run
    python run_app.py
from the top folder of the project.

Your notes are kept in the notevault_data folder next to this file.
Delete that folder to start over with the sample notes.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def venv_python():
    """The Python inside the project's .venv folder, or None if there is no .venv."""
    for path in (os.path.join(HERE, ".venv", "Scripts", "python.exe"),   # Windows
                 os.path.join(HERE, ".venv", "bin", "python")):           # Mac / Linux
        if os.path.exists(path):
            return path
    return None


def running_in_venv():
    return os.path.normcase(os.path.abspath(sys.prefix)) == \
        os.path.normcase(os.path.join(HERE, ".venv"))


if __name__ == "__main__":
    # The AI, PDF and Word packages are installed in .venv. If the app was started with
    # another Python (for example "python run_app.py" without activating .venv, or the
    # VS Code Run button), start it again with the .venv Python instead.
    target = venv_python()
    if target and not running_in_venv():
        sys.exit(subprocess.call([target, os.path.abspath(__file__), *sys.argv[1:]]))

    sys.path.insert(0, os.path.join(HERE, "src"))
    from notevault.app import main
    main()
