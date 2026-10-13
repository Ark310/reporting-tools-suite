"""Dev-only: save the support-portal username (settings) and password (Credential Manager).

The password is read with getpass and is never echoed or written to a file.
"""
import getpass
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]),
                str(Path(__file__).resolve().parents[1] / "apps")]

from reporting_suite.settings import secrets, store  # noqa: E402


def main() -> None:
    username = input("Support portal username: ").strip()
    password = getpass.getpass("Support portal password: ")
    if not username or not password:
        print("Username and password are both required.")
        return

    d = store.load()
    d["support_username"] = username
    store.save(d)
    if secrets.save_password("support", username, password):
        print("Saved.")
    else:
        print("Could not save to Windows Credential Manager.")


if __name__ == "__main__":
    main()
