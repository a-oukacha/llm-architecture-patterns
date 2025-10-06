# 10 - Event-Driven, Sagas & CQRS

> **The force:** Continuity <-> Statelessness, at system scale. This is the chapter where your
> distributed-systems background becomes the differentiator. LLM work is often long-running,
> asynchronous, and spans multiple systems - exactly what event-driven architecture, sagas, event
> sourcing, and CQRS were built for. Most "agent platform" problems are solved patterns wearing a
> new label.

## The pattern / the force

An agentic process - investigate a case, process a document, run a multi-step workflow - is rarely a
single synchronous request. It's **long-running** (minutes, sometimes hours), **asynchronous**
(waits on tools, humans, other agents), **multi-step across systems**, and **needs to survive
crashes**. A synchronous `POST /run-agent` that blocks for 15 minutes is the wrong shape. The right
shape is the one event-driven systems already use:

```
SYNCHRONOUS (wrong for long agentic work)     EVENT-DRIVEN (right)
   client ─▶ [blocks 15 min] ─▶ response          client ─▶ command ─▶ [queued]
   • times out                                     agent process consumes, emits events:
   • no recovery on crash                            started → step → tool_called → step → completed
   • no progress visibility                        • durable, recoverable (ch.11)
   • holds a connection hostage                    • observable via the event stream
                                                    • client subscribes / polls / gets a webhook
```

**Architect tip:** the instinct to expose an agent as a blocking HTTP call is the single most
common architecture mistake in LLM systems built by people without a distributed-systems background.
Long-running, failure-prone, multi-step work is an **event-driven, durable-execution** problem
(ch. 11). You already know this pattern from order processing, payment flows, and ETL - it's the same
shape. The agent is just a non-deterministic step in a saga.

---

## System design

The agentic process as an event-driven saga:

```
   command: "process document D"
        │
        ▼
   ┌─ saga orchestrator (durable, ch.11) ───────────────────────────────────┐
   │  step 1: classify       ─▶ emit DocumentClassified                       │
   │  step 2: extract (LLM)   ─▶ emit FieldsExtracted   │ on failure:         │
   │  step 3: validate        ─▶ emit Validated         │   compensate(step)  │
   │  step 4: enrich (agent)  ─▶ emit Enriched          │   (undo prior steps │
   │  step 5: decide / route  ─▶ emit Decision           │    that had effects)│
   └──────────────────────────────────────────────────────────────────────────┘
        │ every step appends to the event log (event sourcing)
        ▼
   event store (append-only)  ─────────▶  read models (CQRS):
     DocumentClassified                     • "case status" view (for the UI)
     FieldsExtracted                        • "audit trail" view (for compliance)
     Validated ...                          • "metrics" view (for ops)
```

Decision matrix - which pattern for which problem:

| Problem | Pattern | What it buys |
|---|---|---|
| Long-running, must survive crashes | event-driven + durable execution (ch. 11) | recovery, no blocking |
| Multi-step with effects that must roll back | **saga** | consistency without distributed txns |
| Need full history of what happened & why | **event sourcing** | audit trail, replay, debugging |
| Different views of the same agent activity | **CQRS** | optimized reads, decoupled consumers |
| Decouple agent from triggers/consumers | **event bus** (Kafka) | scalability, fan-out, backpressure |

The four patterns and their LLM jobs:
- **Event-driven** - the agent emits events (started, tool-called, step-done, completed); consumers
  (UI, audit, next step, metrics) react. Decoupling + observability + backpressure.
- **Saga** - a multi-step process with **compensating actions** for rollback when a later step fails.
  LLM steps are non-deterministic, so compensation matters *more*.
- **Event sourcing** - the agent's activity is an append-only event log; current state is a
  projection. The audit trail and the replay/debug capability you can't get any other way.
- **CQRS** - separate the write side (the agent acting) from read sides (status, audit, metrics
  views), each shaped for its consumer.

---

## Architectural discussion: orchestrated saga vs choreographed events (for agentic processes)

The same orchestration<->choreography axis from ch. 06, now at the *process* level, and it's a real
decision.

**Orchestrated saga.** A central durable orchestrator (ch. 11) owns the process: it calls each step,
decides the next, and triggers compensation on failure. The flow lives in one place - readable,
debuggable, and the compensation logic is centralized. But the orchestrator is a central component
and the process definition is coupled into it.

**Choreographed events.** Each step emits an event; the next step is a consumer that reacts. No
central coordinator - fully decoupled, each step is an independent service. But the *flow* is
emergent across many subscribers, the compensation logic is scattered, and "what's the overall
process and where is it stuck?" is hard to answer.

**The synthesis - and it leans hard one way for agents:** **orchestrate the saga, emit events for
observation.** Use a central durable orchestrator to *own the flow and the compensation* (because
agentic steps fail non-deterministically and you need one place that knows how to roll back), and
emit events on the bus for everything that *observes* the process (UI, audit, metrics, downstream
fan-out). You get the readability and recoverable consistency of orchestration *and* the decoupled
observability of events. Pure choreography for a multi-step process with non-deterministic steps and
real side effects is a debugging nightmare you don't need.

| | Orchestrated saga | Choreographed events |
|---|---|---|
| Flow visibility | central, clear | emergent, scattered |
| Compensation | centralized | distributed, easy to miss |
| Coupling | flow in orchestrator | fully decoupled |
| Debugging "where is it stuck?" | easy | hard |
| Best for agentic processes | **the process flow** | **observation / fan-out** |

**Architect tip:** the compensation logic is *more* important with LLM steps, not less. A
deterministic step either succeeds or fails cleanly; a non-deterministic LLM step can *succeed
wrongly* - it produced output, had effects, and was subtly incorrect. Your saga needs compensating
actions not just for "step crashed" but for "step succeeded but verification (ch. 15) later rejected
it." Design compensation for the *semantic* failure, not only the *technical* one.

---
