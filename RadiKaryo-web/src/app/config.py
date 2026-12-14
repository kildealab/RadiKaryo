from dotenv import dotenv_values
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
config = dotenv_values(ROOT_DIR / '.env')                   # Settings for this machine, see .env.example

TEMP_FOLDER = Path(config.get('TEMP_FOLDER', '/tmp/radikaryo-web'))      # Each run gets its own folder in here
PORT = int(config.get('PORT', '5001'))                                  # Only used by `python main.py`
RADIKARYO_PATH = BASE_DIR / "RadiKaryo" / "executable" / "radikaryo"

KEEP_MINUTES = int(config.get('KEEP_MINUTES', '60'))         # A run's viewer and summary can be opened for this long
MAX_INPUT_MB = int(config.get('MAX_INPUT_MB', '50'))         # Largest upload or paste
TIMEOUT_SECONDS = int(config.get('TIMEOUT_SECONDS', '300'))  # A radikaryo run taking longer is stopped
MAX_JOBS = int(config.get('MAX_JOBS', '2'))                  # radikaryo runs at the same time, per gunicorn worker
SECRET_KEY = config.get('SECRET_KEY')                        # Signs the session cookie with the CSRF token; set it on the server

# Development (your own computer): `python main.py` starts FastHTML's test server on http://localhost:PORT and
# reloads when a file changes. Production (the VPS, the default): `python main.py` starts gunicorn on a unix socket
# that nginx forwards visitors to. Set DEVELOPMENT=true in the .env of your own computer.
DEVELOPMENT = config.get('DEVELOPMENT', 'false').strip().lower() in ('1', 'true', 'yes')
SOCKET_PATH = config.get('SOCKET_PATH', '/run/radikaryo-web/radikaryo-web.sock')    # Production only
WORKERS = int(config.get('WORKERS', '2'))                    # Production only: gunicorn worker processes
