# 11 - Orchestration & Durable Execution

> **The force:** Flexibility <-> Reliability, for long-running processes. Ch. 10 said agentic work is
> an event-driven saga; this chapter is *how you actually run it* so it survives crashes, restarts,
> and hours-long waits. The key distinction - **workflow vs agent** at the execution layer - and the
> tool that makes long-running LLM processes reliable: **durable execution**.

## The pattern / the force

A long-running agentic process must survive: the worker crashing mid-run, a deploy restarting the
service, a multi-hour wait on a human (ch. 09) or a slow tool. A normal program loses its stack and
state on crash. **Durable execution** (Temporal, Kestra-style, LangGraph's persistence/checkpoints)
makes the execution state *persistent and replayable* - the process resumes exactly where it stopped,
as if nothing happened.

```
NORMAL execution                          DURABLE execution
   state in memory                          state checkpointed after every step
   crash ─▶ everything lost                 crash ─▶ replay from last checkpoint ─▶ resume
   restart ─▶ start over                    restart ─▶ continue mid-process
   15-min wait ─▶ holds a thread            hours-long wait ─▶ process is dehydrated, costs nothing
```

The orthogonal axis - **workflow vs agent** at the execution layer:
- **Workflow** - *you* define the steps and control flow; the engine runs them durably. Predictable,
  testable, the steps are code. (Tier 3, ch. 01.)
- **Agent** - *the model* decides the steps at runtime; the engine durably runs whatever it decides.
  Flexible, the path is discovered. (Tier 4.)

**Architect tip:** "durable execution" and "agent vs workflow" are independent axes people
conflate. You can have a *durable workflow* (fixed steps, crash-proof) or a *durable agent* (model-
chosen steps, crash-proof). Durability is about *surviving failure*; agent-vs-workflow is about *who
decides the steps*. The strongest production pattern is **a durable workflow whose steps are mostly
fixed, with a bounded durable agent embedded at the one genuinely open-ended step** (ch. 01's
synthesis, made executable).

---

## System design

Durable execution of an agentic process:

```
   ┌─ durable execution engine (Temporal / Kestra / LangGraph persistence) ──┐
   │  workflow definition (your code) drives steps:                           │
   │    step = call_activity(classify)        ─▶ checkpoint                    │
   │    step = call_activity(extract_llm)      ─▶ checkpoint   ← survives crash │
   │    if uncertain: await human_signal()     ─▶ dehydrate    ← waits hours,   │
   │    step = call_activity(decide)           ─▶ checkpoint      free, durable  │
   │                                                                            │
   │  activities (the actual work) are: retried, timed-out, idempotent (ch.10) │
   └────────────────────────────────────────────────────────────────────────────┘
         every state transition persisted ▶ crash anywhere ▶ resume from last checkpoint
```

Decision matrix - execution approach by process shape:

| Process shape | Execution | Why |
|---|---|---|
| Short, synchronous, stateless | plain request/response | durability is overkill |
| Long-running, must survive crashes | **durable workflow** | checkpointing, resume |
| Long wait on human/external | **durable workflow** (dehydrate) | costs nothing while waiting |
| Fixed steps, predictable | durable **workflow** | testable, auditable |
| Open-ended, model-decided steps | durable **agent** (bounded, ch. 05) | flexibility + recovery |
| Mixed | **durable workflow + embedded bounded agent** | best of both |

What the engine gives you (and why it matters more for LLMs):
- **Checkpointing** - resume after crash without re-doing expensive LLM calls (each one costs money).
- **Retries with backoff** - built-in (ch. 14), per-activity, with idempotency (ch. 10).
- **Timeouts** - per step and overall; a wedged LLM call doesn't hang the process forever.
- **Dehydration** - a process waiting on a human (ch. 09) consumes no resources until the signal.
- **Replay-based debugging** - re-run the exact history to reproduce a non-deterministic failure.

---

## Architectural discussion: durable workflow engine vs agent-framework persistence

A real 2026 build decision.

**Use a general durable-execution engine (Temporal, etc.).** Battle-tested, language-agnostic,
handles retries/timeouts/versioning/dehydration at industrial scale, and treats the LLM call as just
another activity. You get decades of distributed-systems reliability engineering for free. But it's
heavier infra, and the LLM/agent concepts (the loop, tool calls, context) aren't first-class -
you build them on top.

**Use the agent framework's own persistence (LangGraph checkpoints, etc.).** LLM-native: the agent
loop, state graph, tool calls, and human-in-the-loop interrupts are first-class, and persistence/
resume is built around them. Less to assemble for an agent specifically. But it's younger, less
proven at extreme scale/duration, and you may outgrow its durability guarantees for truly long-lived,
high-reliability processes.

**The synthesis:** **let the durability tier match the stakes.** For a chat agent that should survive
a deploy - the agent framework's persistence is plenty. For a multi-day, multi-system, regulated
process where a lost or double-executed step is a serious incident - a real durable-execution engine,
with the agent as a bounded activity inside it. The pattern that scales: **the durable engine owns
the saga (ch. 10); the agent framework owns the agentic step**. Don't make a battle-grade durable
engine learn agent loops, and don't make an agent framework carry multi-day regulated reliability.

| | Durable engine (Temporal) | Agent-framework persistence |
|---|---|---|
| Reliability maturity | very high | improving |
| LLM/agent concepts | build on top | first-class |
| Duration / scale | days, massive | sessions, moderate |
| Infra weight | heavier | lighter |
| Best for | regulated multi-system sagas | the agentic step, chat agents |

**Architect tip:** the question "what happens to an in-flight process when we deploy?" separates
toy agent demos from production systems. With durable execution, a deploy is a non-event - processes
checkpoint and resume on the new code (mind workflow *versioning* so in-flight runs don't break on a
changed definition). Without it, every deploy either drops in-flight work or blocks deploys until the
queue drains. For anything long-running, durable execution isn't a feature - it's the deploy story.

---
