"""Create a private configuration for a new personal installation."""

import os
import secrets
import uuid
from pathlib import Path


def main():
    path = Path(__file__).resolve().parents[2] / ".env"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit(
            "Existing .env preserved. See GETTING_STARTED.md for existing installations."
        )
    with os.fdopen(fd, "w") as handle:
        handle.write(
            f"OWNER_USER_ID={uuid.uuid4()}\nOWNER_API_TOKEN={secrets.token_urlsafe(48)}\n"
            f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}\nSECRET_KEY={secrets.token_urlsafe(48)}\n"
        )
    print("Created private .env. Keep it with your database backup.")


if __name__ == "__main__":
    main()
