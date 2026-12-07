"""Interactive installation administration."""
import argparse
import asyncio
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from app.core.identity import create_owner


def main():
    """Prompt for the initial owner credentials and create the owner account."""
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["create-owner"])
    parser.parse_args()
    login = input("Owner login: ")
    password = getpass("Owner password: ")
    if not 12 <= len(password) <= 256 or password != getpass("Confirm password: "):
        parser.error("Use matching passwords of 12–256 characters")
    try:
        asyncio.run(create_owner(login, password))
    except (IntegrityError, ValueError):
        parser.error("An owner already exists or the login is invalid")


if __name__ == "__main__":
    main()
