# data

Third-party datasets used by this project. A file is copied here only when its
licence allows redistribution. Anything without such a licence is linked to its
official source instead, never copied.

## timermicroadjust.txt

- Origin: `CONTENT/RESEARCH/FINDINGS/timermicroadjust.txt` in djdallmann's
  GamingPCSetup repository (https://github.com/djdallmann/GamingPCSetup).
- Content: 1001 requested-to-granted timer resolution pairs, from 5000 to 6000
  hundred-nanoseconds, measured on one machine. The author first posted the data
  on Overclock.net in February 2020 under the alias Timecard.
- This copy is byte for byte identical to the upstream file.
  SHA-256 `5ab34b2b2563e3f5df97f8a7600791c02e8a86bdeaa21ff74794a19d47d6e4e5`.
- Licence: MIT, Copyright (c) 2025 djdallmann. The notice is in
  `timermicroadjust.LICENSE.txt` next to this file.
- Use in this project: the granting rule in the README and in
  `tools/timer_resolution_model.py` was fitted against this dataset. It is one
  machine of unknown build, CPU and harness, so it is a reference point, not a
  general law.

## Not copied: ERNW CmControlVector dump

The CmControlVector table dump for Windows 11 LTSC 24H2 (563 entries) and its
extractor carry no licence in their source repository, so they are linked, not
redistributed:

- Data: `CmControlVector/CmControlVectorData.json` in
  https://github.com/ernw/insinuator-snippets
- Extractor: `CmControlVector/extractBootValues.py` in the same repository
- Write-up: https://insinuator.net/2026/04/windows-early-boot-configuration-the-cmcontrolvector-and-pspsystemmitigationoptions/

That dump is Windows 11 LTSC 24H2, not the build measured here (26300.9457). To
reproduce on your own build, use WinObjEx64 (https://github.com/hfiref0x/WinObjEx64),
Extras, CmControlVector.

Full provenance and evidence tiers for every source are in `../SOURCES.md`.
