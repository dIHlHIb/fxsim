# engine/frozen_b

A fixed earlier version of the fxsim engine (its Python path only, with the files that path uses). It is not a
standalone engine and is not meant to be run directly.

`engine/recorded_restore.py` runs it only for the exact designs listed in `engine/recorded_restore.json`; every other
request is answered or refused by the current engine in `engine/`. The files here are kept unchanged in behaviour.
