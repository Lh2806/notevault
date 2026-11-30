"""Start the NoteVault desktop app.

In VS Code: open this file and click the Run (triangle) button, or run
    python run_app.py
from the top folder of the project.

Your notes are kept in the notevault_data folder next to this file.
Delete that folder to start over with the sample notes.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from notevault.app import main  # noqa: E402

if __name__ == "__main__":
    main()
