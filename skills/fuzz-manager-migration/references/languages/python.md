# Python

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder-python`

## Harness (Atheris)

```python
import atheris

with atheris.instrument_imports():
    import mylib

def TestOneInput(data):
    mylib.parse(data)

atheris.Setup([], TestOneInput)
atheris.Fuzz()
```

## build.sh

Use the provided helper so the sanitizer/fuzzer runtime is wired correctly:

```bash
compile_python_fuzzer "$SRC/assets/<target>/<target>_fuzz.py"
```

Install every Python dependency into the image (`pip install ...` in the
Dockerfile), not during `build.sh`.

## Notes

- The target `.py` must be executable and contain `LLVMFuzzerTestOneInput` /
  `TestOneInput` so it is detected.
- Native extensions should be built with the sanitizer flags; Atheris handles
  the `asan_with_fuzzer.so` preload for C extensions.
