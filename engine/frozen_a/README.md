# engine/frozen_a

A fixed, earlier version of the fxsim engine (its Python path only). It is not a standalone engine: do not run
it directly. It is used only by `engine/recorded_restore.py`, which hands it a request when the design is exactly one
of the designs listed in `engine/recorded_restore.json`. Every other request gets the current engine's own answer or
refusal. Its behaviour is kept fixed on purpose; fixes go into the current engine.
