# Scope and Requirements for the Undergraduate VAD Project — T01

**Requirements source:** Two images of the project brief shared by the user in the conversation. The user requested a paper and staged delivery; the supplied brief does not specify the paper's format.

## Problem and Goal

Voice activity detection (VAD) separates portions of an audio input that contain speech from those that do not. Environmental noise without speech must be classified as non-speech. The project has two parts: study and compare methods, then select one and run it offline. The method will not be selected until after the comparison.

## Requirements Traceability

| Requirement | Tasks | Acceptance Evidence |
|---|---|---|
| Study VAD principles and different methods | T02, T08 | Review of verifiable sources and an explanation of the methods' principles in the paper |
| Examine the features, advantages, and limitations of WebRTC VAD and Silero VAD | T02, T05, T08 | Comparison table supported by sources, with versions and settings recorded |
| Compare speech detection accuracy and robustness to noise | T02–T06 | Report using the same input for both methods, with separate results for clean speech, noisy speech, and noise without speech |
| Compare processing latency and resource requirements | T04–T06 | Processing time, CPU time, and peak memory measured on documented hardware |
| Select one method based on the comparison and run it without internet access | T06, T07, T09 | Rationale for the selection and a successful run of the delivered version with the network disconnected |
| Measure FPR: silence or noise incorrectly detected as speech | T03, T04, T06, T07 | Report `FP/(FP+TN)` and verify that the evaluated configuration of the selected method matches the delivered version |
| Measure FNR: speech incorrectly detected as non-speech | T03, T04, T06, T07 | Report `FN/(FN+TP)` for samples with reference speech; report the value as unavailable if the denominator is zero |
| Measure speech onset and offset latency | T03–T07 | Reference timestamps, separate onset and offset latency results, and counts of missed boundaries; distinguish estimated boundary times from decision times and processing speed |
| Write a professional paper based on actual results (user request) | T02, T06, T08, T09 | Editable paper and PDF, with tables traceable to experimental output and reproducible from it |

## Technical Proposal, Not an Instructor Requirement

- Minimum deliverable: a command-line program that takes a WAV file and returns speech intervals in JSON or CSV, with instructions and an example.
- **Provisional assumption confirmed by the user:** The comparison may use existing versions of WebRTC and Silero, and the offline program we build may use the selected library or model. The user's confirmation does not imply instructor approval.
- Offline execution with local prerequisites is required. It is not known whether downloads are allowed during initial installation. The program must not download the model or any dependencies at runtime.
- The programming language, target operating system, tool versions, and test hardware specifications have not been decided. Once the scope is clarified, the proposed starting point is Python running locally on an available computer, if this meets the instructor's requirements.
- Outside the base scope: a graphical interface, model training from scratch, an online service, and live microphone processing. These remain optional unless the instructor requires them. Frame-by-frame measurement of decision times using a local file remains in scope.

## Open Decisions and Questions

1. **Implementation scope:** The user confirmed the provisional assumption, satisfying the condition for closing T01. The instructor's final decision on using a library in the deliverable, any need for reimplementation, and which dependencies are permitted remains open.
2. The submission deadline, paper format and page limit, and whether slides or a defense demo are required have not been announced.
3. The target operating system, CPU/RAM and available hardware, and whether installation must work without internet access have not been announced.

Suggested question for the instructor:

> For the offline implementation, is it acceptable to compare existing versions of WebRTC and Silero and build a standalone offline program using the selected method? Or must we implement part of the algorithm itself from scratch? If so, please specify which part and which dependencies are permitted. Does only execution need to work offline, or must the initial installation also work without internet access?

If the instructor requires reimplementation, a separate task will be added to the plan before T05 starts, and the plan will specify how the reimplemented version fits into the evaluation.
