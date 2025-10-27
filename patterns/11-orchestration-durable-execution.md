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

## Real-world use case: a multi-day enhanced-due-diligence (EDD) process

An EDD case can span days - waiting on third-party data, on the subject to provide documents, on a
senior analyst's review (ch. 09). It must survive deploys, crashes, and long waits, and every step
must be auditable (ch. 10).

```
durable workflow: EnhancedDueDiligence(subject_id)
  activity: gather_initial_data        (retried, timed-out, idempotent)   ─▶ checkpoint
  activity: build_entity_graph (ch.04)                                    ─▶ checkpoint
  await:    third_party_data_signal    (dehydrated - could be 2 days)     ← costs nothing while waiting
  activity: agent_investigate (bounded durable agent, ch.05)             ─▶ checkpoint
            - survives a crash mid-investigation; resumes without re-paying prior LLM calls
  await:    senior_analyst_approval (ch.09)  (dehydrated - could be 1 day)
  activity: file_decision              (idempotent; the one irreversible step)
  → emit events throughout (ch.10): the audit trail
deploy during any of this → in-flight EDD cases checkpoint + resume on new code (versioned)
crash during the agent step → replay to the last checkpoint, continue (no double-charging LLM calls)
```

The durable engine owns the multi-day saga; a *bounded* agent (ch. 05) handles the one open-ended
investigation step, itself durable so a crash mid-investigation doesn't lose (or re-pay for) the work
already done. The dehydration during the multi-day human waits is what makes running thousands of
concurrent EDD cases economical - waiting processes consume nothing.

**Senior Dev tip:** make every LLM call an **idempotent activity with a stable ID** so that
replay-after-crash returns the *recorded* result instead of re-calling the model. Without it, replay
re-pays for every LLM call (expensive) and - worse - a non-deterministic re-call returns a *different*
answer, breaking the determinism replay depends on. Record-and-replay LLM results; don't re-roll them.

---

## Tiered tips

**Senior Dev tip:** keep the durable workflow definition **deterministic** - the engine replays
it to rebuild state, so non-determinism *in the workflow code* (a `random()`, a `now()`, a direct LLM
call in the orchestration path) breaks replay. Push all non-determinism - including the LLM calls -
into *activities*, whose results are recorded and replayed, never re-executed. This is the cardinal
durable-execution rule and it maps perfectly onto "the LLM is the non-deterministic part": it belongs
in an activity, never in the control flow.

**Senior DevOps tip:** plan **workflow versioning** before your first deploy with in-flight runs.
A changed workflow definition can break processes mid-flight that started on the old definition. The
durable engines have versioning primitives (patched/get-version); use them, or a routine deploy
corrupts every running EDD case. This is the durable-execution equivalent of a schema migration -
treat it with the same care.

**Architect tip:** durable execution turns "what's our agent crash-recovery strategy?" from a
hand-wavy worry into a solved, off-the-shelf capability. For a regulated, long-running process, that
recoverability *is* a reliability requirement (and often a compliance one - you can't lose a case
mid-flight). Adopt durable execution early; bolting crash-recovery onto a stateful-in-memory agent
later is a rewrite.

---

## Senior reflexes

- **First question on any multi-step LLM process:** "what happens on crash at each step?" If the
  answer is "lose it / start over," reach for durable execution. The crash story is the design.
- **Smell: an LLM call in the orchestration/control path.** Non-determinism in code the engine
  replays breaks replay. The LLM call belongs in a recorded activity, always.
- **Reflex on long human waits:** is the process *dehydrated* or holding resources? A process pinning
  a worker for two days waiting on an analyst is an idle-resource leak; durable engines dehydrate it.
- **Reflex before a deploy with running agents:** is the workflow *versioned*? An unversioned
  definition change is a mid-flight corruption waiting to happen.

---

## Anti-patterns & smells

- **Stateful-in-memory long agent.** A multi-hour agent holding its state in process memory.
  Crash or deploy = total loss. Durable execution exists for exactly this.
- **Re-rolling LLM calls on replay.** Activities that re-call the model on replay instead of
  returning recorded results. Re-pays cost *and* breaks determinism (different answer each replay).
- **Non-determinism in the workflow body.** `now()`/`random()`/direct LLM calls in the
  orchestration code the engine replays. Replay diverges; state corrupts.
- **Unversioned workflow deploys.** Changing a workflow definition with runs in flight. Mid-flight
  processes break on the new code.
- **Blocking a worker on a human.** Holding a thread/resource through a multi-day human wait
  instead of dehydrating. Idle resource leak that caps concurrency.

---

## Enterprise-pattern mapping

Durable execution *is* the **workflow engine / process orchestration** tradition (BPM, Temporal,
Camunda, Step Functions) plus **event sourcing** (ch. 10) under the hood - the state is the replayable
event history. The deterministic-workflow / non-deterministic-activity split is the engine's core
contract, and it lands perfectly on LLMs: the model is the canonical non-deterministic activity. The
versioning concern is **schema/process migration**. What's new under LLMs: the non-deterministic
activity is *expensive* (so record-and-replay is a cost optimization, not just a correctness one) and
its non-determinism is *semantic* (a re-rolled call gives a different *answer*, not just a different
timestamp), which makes recording activity results load-bearing for replay correctness in a way that
a deterministic-ish activity's results aren't. Your BPM/orchestration experience is, again, a direct
transfer - the durable engine doesn't care that the slow, flaky, non-deterministic step happens to be
a language model.

->Next: **[12 - Routing, Caching & Gateways](12-routing-caching-gateways.md)**.
