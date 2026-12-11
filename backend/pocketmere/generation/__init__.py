"""Generation (M6, DR-0013).

Two generators behind one interface:

- ``analog-enumerator`` (Tier L): RDKit single-site analog enumeration
  around a seed molecule. Runs on the ASUS CPU. Classical
  matched-molecular-pair-style enumeration — labelled exactly that,
  never as de novo AI generation.
- ``reinvent4`` (Tier P): adapter for an externally installed
  REINVENT4. Absent ⇒ reported plainly (503 pattern), never faked.

Every generated candidate is permanently labelled model output with
generator name/version/tier, seed, parameters, and parent provenance
(design doc §3.3, DR-0013 decision 3).
"""
