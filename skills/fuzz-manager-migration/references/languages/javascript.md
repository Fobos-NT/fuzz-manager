# JavaScript

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder-javascript`

## Harness (Jazzer.js)

```js
export function fuzz(data) {
    parse(data);
}
```

## build.sh

Use the provided helper:

```bash
compile_javascript_fuzzer "$SRC/assets/<target>/<target>_fuzz.js"
```

## Notes

- Runtime dependencies (`node_modules`) must be installed in the image or
  shipped into `$OUT`.
- The wrapper script must contain `LLVMFuzzerTestOneInput` for detection.
