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

## Real-world use case: document-processing saga in the anti-fraud platform

A submitted document kicks off a multi-step, multi-system, partially-irreversible process. Modeled
as an orchestrated saga with an event-sourced log:

```
command: ProcessSubmission(submission_id)
saga steps (orchestrated, durable ch.11; each appends to the event log):
  1. classify document            → DocumentClassified
  2. extract fields (LLM, ch.03)  → FieldsExtracted        compensate: discard extraction
  3. run forgery/tamper checks    → ChecksRun
  4. update KYC graph (ch.04)     → GraphUpdated           compensate: revert the triples (HAS effect)
  5. risk-score                   → Scored
  6a. low risk → auto-approve     → SubmissionApproved     compensate: revoke approval (HAS effect)
  6b. high risk → file SAR        → SARFiled  IRREVERSIBLE - gated by a human first (ch.09)

CQRS read models projected from the event log:
  • case-status view (analyst UI)   • audit trail (compliance - the full "why")   • ops metrics
```

The event log *is* the audit trail - every step, input, and decision is an immutable event you can
replay to answer "why was this approved?" The saga's compensation handles the partially-completed
failure (step 4 updated the graph, step 5 failed -> revert the graph). And the one truly irreversible
step (file SAR) is gated by a human (ch. 09) *and* recorded as an event with the deciding human's
identity. This is event-driven architecture and sagas, unchanged - the only LLM-specific part is that
step 2 and the risk score are non-deterministic, which makes the audit log and the compensation
*more* valuable, not less.

**Senior Dev tip:** make every agent action **idempotent** and key it with an event/request ID.
Non-deterministic steps get retried (ch. 14) - and a retry that re-executes a side effect (charges
twice, files two SARs) is a disaster. Idempotency keys turn "retry the step" from dangerous into
safe, which is what makes the whole saga recoverable.

---

## Tiered tips

**Senior Dev tip:** emit **rich, typed events** at every meaningful agent transition - not just
start/end, but tool-called, step-completed, human-gate-hit, verification-result. These events power
the UI, the audit trail, *and* your observability (ch. 13) for free. An agent that only emits "done"
is a black box; one that narrates its saga in events is observable, debuggable, and auditable by
construction.

**Senior DevOps tip:** the event bus gives you **backpressure and buffering** that a synchronous
API can't. When LLM provider rate limits hit (ch. 14) or a downstream is slow, the queue absorbs the
spike instead of cascading failures back to callers. Size the queue, set the DLQ (dead-letter) policy
for poison messages (the document that fails extraction forever), and alert on queue depth - it's
your early warning for an LLM-provider or downstream problem.

**Architect tip:** the event log as system-of-record is what makes LLM decisions *defensible*.
"Why did the system approve this?" answered by replaying an immutable event sequence - classified as
X, extracted Y, scored Z by model version V, decided by rule R - is an audit-grade answer. Build the
event-sourced log from day one; retrofitting auditability onto a system that only stored final state
is painful and sometimes impossible.

---

## Senior reflexes

- **First reflex on "expose the agent as an API":** is this work long-running or failure-prone? If
  yes, it's a command + event-driven saga, not a blocking call. Don't hold a connection hostage for
  a 15-minute non-deterministic process.
- **Smell: an agent process with no recovery story.** "What happens if it crashes at step 4?" If the
  answer is "we re-run from scratch and hope," you need durable execution (ch. 11) and idempotent,
  compensatable steps.
- **Reflex on any step with side effects:** is it idempotent, and does it have a compensating action?
  Non-deterministic steps *will* be retried; un-idempotent side effects *will* double-fire.
- **Reflex on "why did it decide that?":** can you answer it from an immutable event log? If you're
  reconstructing from mutable final state, the auditability is already lost.

---

## Anti-patterns & smells

- **The blocking agent endpoint.** A synchronous HTTP call that runs a long agentic process.
  Times out, can't recover, no progress visibility, holds connections. Make it a command + events.
- **No compensation.** A multi-step process with side effects and no rollback. A failure at step 4
  leaves the system half-updated and inconsistent. Sagas exist for exactly this.
- **Un-idempotent retried steps.** Retrying a step that charges or files or sends, with no
  idempotency key. Double effects. The nastiest, hardest-to-reproduce class of bug.
- **Storing only final state.** No event log, just "approved/rejected." When the auditor asks
  "why," you have nothing to replay. Event-source decision-critical processes.
- **Pure choreography for the process flow.** Scattering a multi-step agentic process across event
  subscribers with no orchestrator. "Where is it stuck?" becomes unanswerable.

---

## Enterprise-pattern mapping

This chapter *is* the mapping - it's event-driven architecture, **sagas**, **event sourcing**, and
**CQRS** applied essentially unchanged, with the LLM as a non-deterministic saga step. The patterns
need no reinvention; your microservices/DDD experience transfers 1:1. What's new under LLMs: the saga
steps fail *non-deterministically and sometimes wrongly-successfully*, which (a) makes compensation
matter for *semantic* failure (verification rejected a successful step), not just technical failure,
(b) makes idempotency non-negotiable because retries are frequent, and (c) makes the event-sourced
audit log a *correctness and compliance* artifact rather than just an ops convenience - because the
"why" behind a non-deterministic decision can't be reconstructed any other way. The enterprise
architect's edge here is enormous: most LLM-platform builders are rediscovering sagas the hard way;
you already own them.

->Next: **[11 - Orchestration & Durable Execution](11-orchestration-durable-execution.md)**.
