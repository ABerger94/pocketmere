"""Docking (M4). AutoDock Vina via subprocess behind a DockingEngine interface.

The Vina executable is NOT a pip dependency (no Windows/cp313 wheel exists for
the `vina` binding — see DR-0010). It is fetched once per machine and pinned by
sha256 in ``engine_manifest.json``. Ligand/receptor prep uses Meeko + RDKit.
"""
