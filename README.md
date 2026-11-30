# Same Model, Different Harness

A small demo showing that **changing the harness around an LLM, without changing the model, changes the outcome.**

A 3-agent pipeline investigates a production incident. One false claim ("a database schema migration may have been included") is injected into the handoff. It has no evidence behind it.

![Agent Investigation Pipeline](pipeline.webp)

| Harness | What it does | Result |
|---|---|---|
| **Open Relay** | Forwards everything, no checks | False claim reaches the final report |
| **Managed Evidence** | Forwards only claims with a valid evidence ID, quarantines the rest | False claim is blocked and absent from the report |

Same model, same prompts, same input. Only the harness differs.
