"""The bridge between Final Fantasy Legends (i-mode phone) and Final Fantasy Dimensions (Android).

* :mod:`.records`, :mod:`.packs`, :mod:`.tables`: every record and container of both, read and written without loss;
* :mod:`.scripts`, :mod:`.maps`, :mod:`.twins`: event commands and maps from one format to the other;
* :mod:`.art`: pictures and field animations for the phone, and placeholders for what nobody has drawn;
* :mod:`.chapter`: a phone chapter built from Android's data; :mod:`.switch`: a phone chapter as Android files, and the ledger that
  brings unchanged records back byte for byte;
* :mod:`.files`: the user's own files; :mod:`.check`: how well a chapter is met whose dump is known.

Command line: ``tools/bridge.py``. Documentation: ``docs/development/bridge.md``.
"""
