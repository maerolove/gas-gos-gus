# One workspace, many executors

> **Design note · not a release announcement.** [What works today](02-status-roadmap.md) · [Run the prototype](../README.md#quick-start) · [Читать по-русски](11-workspace.ru.md)

Imagine reviewing a change on a train. You have a phone, a PC at home with a private checkout, and a server with a build environment. You ask: **“Check the change and build the app.”** The interesting part is deciding what each machine should receive, what it may do, and what happens when it disconnects.

```text
Phone       request · approve · follow progress · retrieve build
               │                                      ▲
Workspace   permissions → placement → task → result + receipt
                              │                  ▲
Home PC                 check revision ──► build server
                        private files       approved inputs only
```

This is the **target**. The local demo currently queues an echo task in one process. It does not perform this build.

## Three questions, three parts

| Question | Part | Example decision |
| --- | --- | --- |
| What should happen? | **GOS** interprets intent and proposes typed actions. | A known command takes the direct path. A model may propose a plan for an ambiguous request, but cannot grant itself permission. |
| Who may do it, where, and for how long? | **GAS** connects participants, resources and work. | Only the selected server gets an approved source snapshot, with a time limit. |
| What actually runs it? | **GUS** is the proposed compute unit and its execution contract. | A runtime profile describes what a unit can start. A modular hardware unit with its own controller and persistent memory is a research goal. |

GAS is the protocol under development. GOS includes a small intent classifier and an action registry. The GUS concept is independent of any one OS or inference engine. A browser worker can help exercise the execution contract without being a physical GUS prototype.

## Owning a resource is different from sharing it

**A user is not a device.** One person may sign in on a phone and a laptop. Those sessions should see the same permitted work, while the two executors have separate keys, liveness and limits. A Telegram identifier alone cannot tell us which machine performed a task.

| Term | Example | What it does not mean |
| --- | --- | --- |
| **Manifest** | “This PC reports eight logical CPUs.” | The report proves neither capacity nor permission. |
| **Offer** | “My team may use up to two workers for builds.” | No one has reserved them yet. |
| **Lease** | “Build 42 may use one worker until 18:30.” | A scheduler promise is not a hardware quota. The runtime must enforce or reject the requested limit. |
| **Deed** | “This key signed a receipt linking the task, inputs and result.” | A valid signature does not prove that the output is correct. |

The offer and lease model is proposed. For a browser, report only capabilities the browser exposes. A worker count is not a count of reserved physical cores. If the page is suspended, stop assigning it new work once its lease expires. Never silently move a private job to a different machine.

**Data follows permission.** A private checkout can stay on the PC while an approved snapshot travels to the build server. A team can share a specification without publishing every prompt, credential or personal file. Synchronizing a user's own devices does not require a global ledger.

## Shared inference: route the job before splitting the model

Three different goals lead to three different designs:

| Goal | First experiment | Measure |
| --- | --- | --- |
| Serve more independent requests | Route requests to separate model instances. | Completed requests per minute, failures, cost and p95 latency. |
| Run a model that does not fit on one host | Partition model stages across compatible machines. | Memory per node, bytes crossing each link, time to first token and tokens/s. |
| Finish one project faster | Split review, build and verification into independent tasks. | Time to an accepted result, reruns and data disclosed. |

For a phone and a remote server, moving an independent task is usually the first experiment worth running. Splitting a single generation introduces communication on its critical path. More aggregate memory can make a larger model fit without making one answer faster.

**References, not bundled integrations:** [EXO](https://github.com/exo-explore/exo) and [Petals](https://github.com/bigscience-workshop/petals) for partitioning; [vLLM](https://github.com/vllm-project/vllm) and [Dynamo](https://github.com/ai-dynamo/dynamo) for serving and routing; [WebLLM](https://github.com/mlc-ai/web-llm) for browser inference; [llm.asm](https://github.com/alesha-pro/llm.asm) for low-level execution. See the [project catalogue](03-projects.md).

## Shared development: hand over a task, not a chat history

1. **Specify** a Git revision, expected behavior, permitted files, data scope, time limit and acceptance command.
2. **Assign** an executor an isolated working copy. An implementation and its independent verification are separate jobs.
3. **Return** a patch, test evidence and artifact digests. Keep large files and private inputs off the shared history unless explicitly approved.
4. **Review** the result against the original revision. A failed check returns to the same task with a bounded retry count. A conflict requires review, not an automatic overwrite.

Git tracks the specification and changes. GAS would track the assignment, resource limits and receipts. [MCP](https://modelcontextprotocol.io/) can expose tools and [A2A](https://github.com/A2AProject/A2A) can connect agents. Neither substitutes for the owner's authorization. [Compatibility notes](compat/herness-provider.md) are a proposal, not a live federation.

## The first demonstration that would count

Submit a job from a phone. Watch a separate machine accept it and sign the result. Reopen the workspace on a laptop and verify the signer and artifact digest. Repeat with the selected machine offline: the workspace must show the interruption, not secretly run the job on the coordinator. Repeat as another user: private inputs must remain unavailable.

Until that works, [the roadmap](02-status-roadmap.md) stays a roadmap.
