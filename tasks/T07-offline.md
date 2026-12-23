# T07 — Build the Offline Deliverable

**Prerequisites:** T06.

## Work

- Build a simple program for the selected method that accepts at least one WAV file and writes speech intervals with times in seconds to JSON or CSV.
- Specify dependency versions and, if needed, the local model file. Distinguish initial installation from offline execution. If installation also needs to work offline, prepare local installation materials in accordance with the applicable licenses.
- Verify that the program runs with the internet disconnected and without relying on the user's model cache. Invalid input or a missing model or required dependency must produce a readable error.

**Suggested deliverables:** The program, the command to run it, sample input and output, and evidence of offline testing.

**Acceptance criteria:** In the target environment, with the documented prerequisites in place and the network disconnected, the sample input produces valid output. If a model file is required, the program reads it from the documented local path and does not download it at runtime.
