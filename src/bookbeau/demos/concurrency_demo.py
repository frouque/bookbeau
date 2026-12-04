"""Before/after demonstration of the reservation-slot race.

Run with PostgreSQL available:
    uv run python -m bookbeau.demos.concurrency_demo

The script isolates its tables in a temporary PostgreSQL schema, fires six
concurrent inserts for the same stylist and slot, and removes the schema.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from psycopg.errors import DeadlockDetected
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError

from bookbeau.core.config import settings

SCHEMA = "bookbeau_race_demo"


def _engine():
    database_url = os.getenv("TEST_DATABASE_URL") or settings.database_url
    return create_engine(database_url, pool_pre_ping=True)


def _prepare_schema(engine, protected: bool) -> None:
    with engine.begin() as db:
        db.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        db.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        db.execute(text(f"SET LOCAL search_path TO {SCHEMA}, public"))
        db.execute(
            text(
                """
                CREATE TABLE reservations (
                    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    stylist_id integer NOT NULL,
                    start_time timestamptz NOT NULL,
                    end_time timestamptz NOT NULL,
                    status text NOT NULL DEFAULT 'pending'
                )
                """
            )
        )
        if protected:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
            db.execute(
                text(
                    """
                    ALTER TABLE reservations ADD CONSTRAINT no_overlap
                    EXCLUDE USING gist (
                        stylist_id WITH =,
                        tstzrange(start_time, end_time) WITH &&
                    )
                    """
                )
            )


def _fire_concurrent_requests(engine, protected: bool, count: int = 6) -> list[int]:
    barrier = Barrier(count)

    def insert_one(_: int) -> int:
        barrier.wait()
        try:
            with engine.begin() as db:
                db.execute(text(f"SET LOCAL search_path TO {SCHEMA}, public"))
                db.execute(
                    text(
                        """
                        INSERT INTO reservations
                            (stylist_id, start_time, end_time)
                        VALUES
                            (42, '2026-12-10 10:00:00+00',
                             '2026-12-10 11:00:00+00')
                        """
                    )
                )
            return 201
        except IntegrityError:
            return 409
        except OperationalError as exc:
            # Inserts checking the constraint can wait on each other. Postgres then
            # aborts one of them, which has lost the slot too.
            if not isinstance(exc.orig, DeadlockDetected):
                raise
            return 409

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(insert_one, range(count)))


def run_demo() -> dict[str, list[int]]:
    engine = _engine()
    results: dict[str, list[int]] = {}
    try:
        _prepare_schema(engine, protected=False)
        results["without_protection"] = _fire_concurrent_requests(engine, protected=False)

        _prepare_schema(engine, protected=True)
        results["with_protection"] = _fire_concurrent_requests(engine, protected=True)
    finally:
        with engine.begin() as db:
            db.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        engine.dispose()
    return results


def main() -> None:
    results = run_demo()
    before = results["without_protection"]
    after = results["with_protection"]
    print("Without protection:")
    print(f"  HTTP-style results: {before}")
    print(f"  Wins: {before.count(201)} (expected 1)")
    print("With PostgreSQL exclusion constraint:")
    print(f"  HTTP-style results: {after}")
    print(f"  Wins: {after.count(201)} (expected 1)")

    if before.count(201) != 6:
        raise SystemExit(
            "Unexpected before-state result: this environment unexpectedly prevented the race."
        )
    if after.count(201) != 1 or after.count(409) != 5:
        raise SystemExit("Race protection failed: overlapping slots were not enforced.")


if __name__ == "__main__":
    main()
