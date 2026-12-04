# JVM (Java / Jazzer)

## Base image

`ghcr.io/fobos-nt/fuzz-manager/base-builder-jvm`

- Ships JDK 17 and Jazzer. Runtime `base-runner` is JDK 17.
- Check the bundled Jazzer version if you use annotations like `@ValuePool` or
  `@NotNull`; if they are missing, vendor a newer Jazzer into `$OUT/jazzer/`.

## Harness

```java
package fuzz;

import com.code_intelligence.jazzer.mutation.annotation.NotNull;

public class MyFuzzer {
    public static void fuzzerTestOneInput(@NotNull MyInput data) {
        // exercise the target
    }
}
```

- Structured inputs: protobuf messages or Jazzer annotations.
- Compile with the Jazzer API on the classpath (`$JAZZER_API_PATH` or a vendored
  jar), plus `protobuf-java` if protos are used.

## build.sh (wrapper)

Compile classes into a jar in `$OUT`, copy runtime jars next to the wrapper, then
emit a wrapper script that contains the `LLVMFuzzerTestOneInput` marker:

```bash
jar cf "$OUT/app-fuzz.jar" -C "$CLASSES" .
cp "$SRC/protobuf/protobuf-java.jar" "$OUT/"

cat > "$OUT/<target>" <<EOF
#!/bin/bash
# LLVMFuzzerTestOneInput for fuzzer detection.
this_dir=\$(dirname "\$0")
if [[ "\$@" =~ (^| )-runs=[0-9]+(\$| ) ]]; then
  mem_settings='-Xmx1900m:-Xss900k'
else
  mem_settings='-Xmx2048m:-Xss1024k'
fi
LD_LIBRARY_PATH="\${JVM_LD_LIBRARY_PATH:-}:\$this_dir" \\
\$this_dir/jazzer/bin/jazzer \\
--cp=\$this_dir/app-fuzz.jar:\$this_dir/protobuf-java.jar \\
--target_class=fuzz.MyFuzzer \\
--trace=all:gep -use_value_profile=1 \\
--instrumentation_includes='org.example.**' \\
--instrumentation_excludes='com.google.protobuf.**' \\
--jvm_args="\$mem_settings" \\
\$@
EOF
chmod u+x "$OUT/<target>"
```

## Notes

- Keep Jazzer and other helper jars in `$OUT` subdirectories so they are not
  mistaken for fuzz targets.
- If vendoring Jazzer, use `jazzer` launcher + `jazzer_standalone.jar`, and put
  annotation classes on the runtime classpath.
- Set `--instrumentation_includes` to project packages, not the JDK.
