"""Start Mini QGIS in its existing virtual environment from the PyCharm project."""
from pathlib import Path
import subprocess
import sys


# Uruchamia główny przebieg programu.
def main():
    project = Path(__file__).resolve().parent
    candidates = [
        project / '.venv' / 'Scripts' / 'python.exe',
        project / '.venv' / 'bin' / 'python',
        Path.home() / '.venvs' / 'PSIP_MiniQGIS' / 'Scripts' / 'python.exe',
        Path(sys.executable),
    ]
    interpreter = next(path for path in candidates if path.is_file())
    return subprocess.run([str(interpreter), '-m', 'mini_qgis.main', *sys.argv[1:]], cwd=str(project)).returncode


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__ == '__main__':
    raise SystemExit(main())
