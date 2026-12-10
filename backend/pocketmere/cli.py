"""Command-line entry point: ``pocketmere serve`` (and ``pocketmere doctor``).

Local-first: binds to 127.0.0.1 only. No network exposure (design doc §4).
"""

from __future__ import annotations

import argparse
import sys

from . import chem, config


def _serve(host: str, port: int) -> int:
    import uvicorn

    ds = config.disk_status()
    print(f"Pocketmere {config.code_version()} | RDKit {chem.RDKIT_VERSION}")
    print(f"Project home : {config.project_home()}")
    print(f"Database     : {config.db_path()}")
    print(f"Disk free    : {ds.free_gb:.2f} GB at {ds.path}")
    print(f"Serving      : http://{host}:{port}  (local only)")
    uvicorn.run("pocketmere.app:app", host=host, port=port, log_level="info")
    return 0


def _doctor() -> int:
    """Self-check: RDKit import, a descriptor calc, DB connectivity, disk."""
    ok = True
    print(f"Pocketmere {config.code_version()}")
    print(f"RDKit        : {chem.RDKIT_VERSION}")
    try:
        parsed = chem.parse("smiles", "CC(=O)Oc1ccccc1C(=O)O")
        items = chem.descriptors(parsed.mol)
        mw = next(i["value"] for i in items if i["endpoint"] == "molecular_weight")
        print(f"Aspirin MW   : {mw} g/mol (expected ~180.159)")
    except Exception as exc:  # pragma: no cover
        ok = False
        print(f"RDKit check FAILED: {exc}")
    try:
        from . import store

        conn = store.connect()
        store.init_db(conn)
        conn.close()
        print(f"Database     : OK ({config.db_path()})")
    except Exception as exc:  # pragma: no cover
        ok = False
        print(f"Database check FAILED: {exc}")
    ds = config.disk_status()
    print(f"Disk free    : {ds.free_gb:.2f} GB at {ds.path}")
    print("RESULT       :", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pocketmere", description="Pocketmere local molecular modeling (M1).")
    sub = parser.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="Run the local app (backend + built frontend).")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)

    sub.add_parser("doctor", help="Self-check the install (no server).")

    args = parser.parse_args(argv)
    if args.cmd == "serve":
        return _serve(args.host, args.port)
    if args.cmd == "doctor":
        return _doctor()
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
