# Undergraduate Project Plan — Voice Activity Detection (VAD)

Goal: Compare **WebRTC VAD** and **Silero VAD** experimentally for accuracy, noise robustness, latency, and resource use. Select one based on the results, deliver an offline application, and write a research paper supported by the experimental evidence.

## How to work through the plan

- To start a task, say “Run `T01`” or provide the appropriate task ID.
- Only the requested task is executed. If a prerequisite or decision is missing, it is reported rather than starting another task automatically.
- After execution, check the deliverables and evidence and update the status on this page.
- Write new project artifacts in English, except for the final research paper, which must be in Persian.

## Task queue

| ID | Task | Prerequisites | Status |
|---|---|---|---|
| [T01](tasks/T01-scope.md) | Confirm the scope and instructor requirements | — | Complete with a [provisional assumption approved by the user](docs/scope.md) |
| [T02](tasks/T02-research-and-protocol.md) | Review the literature and design the experiment | T01 | Complete: [references](docs/references.md) and [protocol](docs/evaluation-protocol.md) |
| [T03](tasks/T03-dataset.md) | Build and validate the dataset | T02 | Complete: [reviewed and frozen dataset](data/README.md), 246 files |
| [T04](tasks/T04-evaluation.md) | Build the shared evaluator and test the metrics | T02 | Complete: [evaluator and verification](docs/evaluator.md) |
| [T05](tasks/T05-engines.md) | Prepare WebRTC and Silero for comparison | T01, T02, T04 | Complete: [local adapters, presets, and smoke tests](docs/engines.md) |
| [T06](tasks/T06-experiments.md) | Run the final experiment and select a detector | T03, T04, T05 | Complete: [Silero, threshold 0.35](docs/selection.md) |
| [T07](tasks/T07-offline.md) | Build and verify the offline application | T06 | Complete: [Windows release and offline evidence](docs/offline.md) |
| [T08](tasks/T08-paper.md) | Write and review the paper | T02, T06, T07 | Ready on request |
| [T09](tasks/T09-delivery.md) | Reproduce the results and package the deliverables | T07, T08 | Not started |

T03 and T04 do not depend on each other once the protocol is fixed. The table shows the recommended order when running one task at a time.

## Scope and deliverables

- Planning assumption: use existing detector implementations for comparison and build our own offline application around the selected detector. If the instructor requires a from-scratch implementation, revise the scope and tasks in T01.
- A graphical interface for the final application, new model training, and an online service are out of scope unless the instructor requires them.
- Final package: source code and tests, README, dependencies and any required local files subject to their licenses, a redistributable audio sample and sample output, experiment reproduction commands, results, and the final paper.

## Subagent use

The `plan-reviewer` provided an independent review of the plan. Source verification, metric and test reviews, and paper editing may be delegated as bounded independent tasks. Execution and acceptance of each task remain coordinated in the main conversation.
