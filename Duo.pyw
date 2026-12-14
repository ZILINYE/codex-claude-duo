"""Double-click to open the Duo window on Windows (runs with pythonw, no console)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duo_gui  # noqa: E402

duo_gui.main(sys.argv[1] if len(sys.argv) > 1 else None)
