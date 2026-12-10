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


def _train_admet(backend: str, endpoints: list[str] | None) -> int:
    from .ml.base import ENDPOINTS
    eps = endpoints or list(ENDPOINTS)
    if backend == "baseline":
        from .ml.baseline import train_endpoint
        for e in eps:
            print(f"training baseline/{e} ...", flush=True)
            s = train_endpoint(e)
            print(f"  done: n_train={s['n_train']} task={s['task']}")
    elif backend == "chemprop":
        from .ml.chemprop_backend import train_endpoint  # M2-4
        for e in eps:
            print(f"training chemprop/{e} ...", flush=True)
            s = train_endpoint(e)
            print(f"  done: n_train={s['n_train']} members={s['n_members']} task={s['task']}")
    else:
        print(f"unknown backend {backend!r}")
        return 2
    return 0


def _eval_admet(backend: str, endpoints: list[str] | None) -> int:
    import json
    from .ml.base import ENDPOINTS
    from .ml.evaluate import evaluate_backend
    from .ml.registry import get_predictor
    eps = endpoints or list(ENDPOINTS)
    predictor = get_predictor(backend)
    results = [evaluate_backend(predictor, e) for e in eps]
    print(json.dumps(results, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pocketmere", description="Pocketmere local molecular modeling (M1).")
    sub = parser.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="Run the local app (backend + built frontend).")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)

    sub.add_parser("doctor", help="Self-check the install (no server).")

    p_train = sub.add_parser("train-admet", help="Train baseline ADMET models on frozen TDC splits.")
    p_train.add_argument("--backend", default="baseline")
    p_train.add_argument("--endpoints", nargs="*", default=None)

    p_eval = sub.add_parser("eval-admet", help="Evaluate a backend on frozen held-out TDC test splits.")
    p_eval.add_argument("--backend", default="baseline")
    p_eval.add_argument("--endpoints", nargs="*", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "serve":
        return _serve(args.host, args.port)
    if args.cmd == "doctor":
        return _doctor()
    if args.cmd == "train-admet":
        return _train_admet(args.backend, args.endpoints)
    if args.cmd == "eval-admet":
        return _eval_admet(args.backend, args.endpoints)
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
