"""Create, check and safely copy SQLite database backups.

Examples:
    python -m labels_app.backup backup labels.db backups/labels-2026-11-27.db
    python -m labels_app.backup verify backups/labels-2026-11-27.db
    python -m labels_app.backup restore-copy backups/labels-2026-11-27.db labels-restored.db
"""
import argparse

from .db import DataError, backup_database, restore_database, validate_database


def main():
    parser = argparse.ArgumentParser(
        description="Safely back up, validate and restore label history databases.")
    commands = parser.add_subparsers(dest="command", required=True)

    backup = commands.add_parser("backup", help="Create a consistent live database snapshot.")
    backup.add_argument("source", help="Active SQLite database file.")
    backup.add_argument("destination", help="Path for the backup file.")

    verify = commands.add_parser("verify", help="Check a database before using it.")
    verify.add_argument("database", help="SQLite database file to check.")

    restore = commands.add_parser(
        "restore-copy", help="Restore a validated backup to a new, unused file.")
    restore.add_argument("backup", help="Validated backup file.")
    restore.add_argument("destination", help="New path for the restored copy.")

    args = parser.parse_args()
    try:
        if args.command == "backup":
            result = backup_database(args.source, args.destination)
            print(f"Backup created and validated: {result}")
        elif args.command == "verify":
            validate_database(args.database)
            print(f"Database is valid: {args.database}")
        else:
            result = restore_database(args.backup, args.destination)
            print(f"Validated restore copy created: {result}")
    except DataError as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
