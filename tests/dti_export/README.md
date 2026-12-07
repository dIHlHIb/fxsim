# Export-width check

Run from the repository root after building the C cores (`sh engine/build.sh`). Give a new output directory under `runs/`:

```sh
python3 -B tests/dti_export/export_lock.py . runs/fxsim-width-probes
```

The check creates synthetic real, vector, complex and mixed-port models, exports them, and compares the serialized port descriptors, element and part identities, tool metadata, output words and file digests. Five packages with inconsistent manifest widths and one with a missing imaginary part are negative controls, each with its expected failure in `plan.json`; each keeps its positive control's checker and SLX. On success it prints `Verified 27 package fixtures including 6 negative controls` and exits 0.

Each generated directory is an ordinary export package. With MATLAB, Simulink and Fixed-Point Designer you can run a package's own check (`r = check_<name>`) from its directory and read `r.verdict`, as for any export ([export guide](../../docs/en/EXPORT.md)); the negative controls are expected to fail.
