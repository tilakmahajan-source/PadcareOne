"""Initialize the PadCareOne ERP database (schema + security + demo seed).

Usage:
    python -m server.seed            # create if missing, keep existing data
    python -m server.seed --reset    # delete the SQLite database and rebuild from scratch
    python -m server.seed --no-demo  # schema + security only (no demo data)
"""
import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from server import db, orm
    from server.addons import base, security_data, demo_seed
else:
    from . import db, orm
    from .addons import base, security_data, demo_seed


def delete_db_file():
    p = db.db_path()
    for suffix in ("", "-wal", "-shm"):
        f = Path(str(p) + suffix)
        if f.exists():
            f.unlink()


def bootstrap(seed=True, reset=False):
    """Create schema, install security and (optionally) demo data. Returns True if seeded."""
    if reset:
        delete_db_file()
    conn = db.connect()
    try:
        orm.init_schema(conn)
        base.ensure_aux_tables(conn)
        su = orm.Env(conn, 1, True)
        if not security_data.security_installed(conn):
            security_data.install_security(su)
            conn.commit()
        seeded = False
        if seed and conn.execute("SELECT COUNT(*) FROM padcare_logo").fetchone()[0] == 0:
            summary = demo_seed.seed_demo(conn)
            conn.commit()
            seeded = True
            print("Demo data seeded:", summary)
    finally:
        conn.close()
    return seeded


def main(argv=None):
    ap = argparse.ArgumentParser(description="PadCareOne ERP seeder")
    ap.add_argument("--reset", action="store_true", help="delete the database file and rebuild it")
    ap.add_argument("--no-demo", action="store_true", help="do not seed demo data")
    args = ap.parse_args(argv)
    seeded = bootstrap(seed=not args.no_demo, reset=args.reset)
    print("Database:", db.db_path())
    print("Seeded:", seeded)
    print("Login as admin / onboarding / legal / cs / finance / ceo  ·  password padcare@123")


if __name__ == "__main__":
    main()
