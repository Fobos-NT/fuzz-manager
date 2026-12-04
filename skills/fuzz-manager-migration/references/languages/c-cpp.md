# C / C++

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder`

## Harness

```c
#include <stddef.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    // exercise the target
    return 0;
}
```

- Prefer static linking.
- Do not catch `...` or swallow all exceptions — sanitizers rely on crashes
  propagating.

## build.sh

```bash
$CXX $CXXFLAGS -I"$SRC/project" \
    "$SRC/assets/<target>/<target>_fuzz.cc" \
    -o "$OUT/<target>" \
    $LIB_FUZZING_ENGINE

cp "$SRC/assets/<target>/<target>.dict" "$OUT/"
zip -j "$OUT/<target>_seed_corpus.zip" "$SRC/assets/<target>/seed_corpus/"*
```

## Notes

- `$CC`/`$CXX` are already wrapped with the sanitizer flags via `$CFLAGS`/`$CXXFLAGS`.
- For C, use `$CC $CFLAGS ... $LIB_FUZZING_ENGINE`.
- Statically link if the target depends on extra static libs; otherwise ship
  shared libs in a custom run image or a `run` stage.
