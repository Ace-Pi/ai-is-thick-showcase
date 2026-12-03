import argparse
from dataclasses import asdict

from app.config import get_config
from app.db import Database
from app.services.seed_service import SeedValidationError, seed_database


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Is Thick As Shit maintenance commands")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("seed", help="Validate and load repository seed data")
    args = parser.parse_args()

    if args.command == "seed":
        config = get_config()
        database = Database(config.database_url)
        try:
            with database.session() as session:
                result = seed_database(session, config)
        except SeedValidationError as error:
            print(f"Seed failed: {error}")
            return 1
        finally:
            database.dispose()

        for field, value in asdict(result).items():
            print(f"{field}: {value}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
