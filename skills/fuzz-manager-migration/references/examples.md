# Example projects

fuzz-manager ships working examples under `<fuzz-manager>/test_projects/`.
Use them as the source of truth for layout and conventions.

| Example | Language | Notes |
| --- | --- | --- |
| `json-parser` | C | `assets/json_parse/` with fuzzer source, dictionary, seed corpus and `json_parse-sydr.toml` |
| `fastcsv` | JVM | `assets/CsvReaderFuzzer/` with a `.java` harness and seed corpus; `build.sh` creates the Jazzer wrapper and bundles a JDK in `$OUT` |
| `flask-jwt-extended` | Python | Atheris-based harness in `assets/` |
| `connect-ip-go` | Go | Native Go fuzz function |

When converting a new project, first open the example that matches the target
language and mirror its `Dockerfile` + `build.sh` shape:

- `json-parser` for C/C++ linking via `$LIB_FUZZING_ENGINE`;
- `fastcsv` for the JVM/Jazzer wrapper pattern (`jazzer_driver`,
  `jazzer_agent_deploy.jar`, `--target_class`, seed corpus, `JAVA_HOME`);
- `flask-jwt-extended` for Python/Atheris;
- `connect-ip-go` for Go native fuzzing.

All examples are in the fuzz-manager repository itself, so there is no need to
rely on any external project as a reference.
