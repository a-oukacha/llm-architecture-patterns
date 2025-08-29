# 06 - Multi-Agent Topologies

> **The force:** Coupling <-> Cohesion. When one agent's context, toolset, or responsibilities get
> too tangled, you split into multiple agents - and inherit every hard problem of distributed
> systems (coordination, partial failure, communication overhead) on top of non-determinism. This
> chapter is the topology catalog and the sober case for *not* going multi-agent.

## The pattern / the force

A single agent with 30 tools and five jobs picks wrong tools, blows its context, and is impossible
to debug. **Multi-agent** decomposes the work across specialized agents - each with a focused
toolset, a narrow prompt, and a clear responsibility. The cost: they now have to *coordinate*, which
is the distributed-systems problem you know, with a non-deterministic twist.

The core topologies:

```
SUPERVISOR-WORKER          BLACKBOARD               DEBATE / ENSEMBLE        ROUTER
(orchestration)            (shared state)           (independent attempts)   (dispatch)

   supervisor               ┌─ shared board ─┐         agent A ─┐            router
   ┌──┼──┐                  │  agents read/  │         agent B ─┼─▶ judge      │
   ▼  ▼  ▼                  │  write a common│         agent C ─┘  picks      ├─▶ specialist 1
  w1  w2  w3                │  workspace     │                    /merges     ├─▶ specialist 2
   (workers report up)      └────────────────┘                                └─▶ specialist 3
```

**Architect tip:** multi-agent is **microservices for cognition** - and it inherits microservices'
cardinal rule: *don't, until a monolith genuinely can't.* Every agent boundary adds a
non-deterministic network hop (one agent interpreting another's output), coordination overhead, and
a new failure mode. The teams happiest in production run *one* well-context-engineered agent far
more often than a swarm. Reach for multi-agent when a single agent's *context or responsibility*
genuinely won't fit - not because swarms are exciting.

---

## System design

**Supervisor-worker** (the most common and most defensible):
```
       supervisor agent  (plans, delegates, integrates results - owns the goal)
        │ "review this contract"
        ├──▶ legal-clause worker   (tools: clause DB)         ─┐
        ├──▶ risk worker           (tools: risk model)         ├─▶ supervisor synthesizes
        └──▶ compliance worker     (tools: reg lookup, ch.04)  ─┘
       Workers are isolated: own context, own tools. They report structured results up.
```

Decision matrix - which topology:

| Need | Topology | Coordination model |
|---|---|---|
| Decompose a task into specialist sub-tasks | **supervisor-worker** | orchestration (central) |
| Agents collaborate on evolving shared artifact | **blackboard** | shared state |
| Higher quality via independent attempts | **debate / ensemble** | vote / judge |
| Route request to the right specialist | **router** | dispatch (one hop) |
| Pipeline of transformations | **sequential / chain** | choreography |
| Truly independent parallel work | **parallel fan-out** | barrier + merge |

The hard parts (all from distributed systems, all now non-deterministic):
- **Communication** - agents talk via structured messages (not free text - see anti-patterns).
- **Shared vs isolated context** - do workers see the whole conversation or just their task?
- **Partial failure** - one worker fails or returns garbage; the supervisor must cope.
- **Cost** - N agents = N× the model calls, at least.

---

## Architectural discussion: orchestration vs choreography (for agents)

The classic distributed-systems debate, now with non-deterministic participants.

**Orchestration (supervisor drives).** A central supervisor agent plans, delegates to workers, and
integrates results. Clear control, one place to reason about the flow, easy to add a worker. But the
supervisor is a bottleneck and a single point of failure, and *it's a non-deterministic component
coordinating other non-deterministic components* - errors compound.

**Choreography (agents react to each other / shared state).** Agents are peers reacting to events or
a blackboard, no central driver. Decentralized, no bottleneck, emergent flexibility. But the flow is
*emergent* - hard to predict, hard to debug, and "why did the system do that?" can be genuinely
unanswerable when three non-deterministic agents interacted through shared state.

**The synthesis:** **orchestration is the right default for agents**, more strongly than for
microservices - because the participants are non-deterministic, the auditability and central control
of orchestration matter more, and the "emergent flexibility" of choreography is mostly *emergent
unpredictability* you don't want in a system making decisions. Use a supervisor. Reserve choreography
(blackboard, event-driven agents) for genuinely collaborative, exploratory tasks where the
flexibility is worth the loss of control - and even then, bound it hard.

| | Orchestration (supervisor) | Choreography (peers/blackboard) |
|---|---|---|
| Control | central, clear | emergent |
| Debuggability | one trace to follow | distributed, hard |
| Failure handling | supervisor decides | must be designed in |
| Predictability | higher | lower |
| Default for agents | **yes** | only when collaboration is the point |

**Architect tip:** "why did the system produce this output?" must be answerable, especially in a
decision-critical domain. Orchestration gives you one trajectory to read; choreography gives you a
non-deterministic interaction you may not be able to reconstruct. In regulated work, that auditability
gap alone settles the debate - supervisor-worker, with every delegation and result logged.

---

## Real-world use case: a due-diligence review board

Reviewing a subject is genuinely multi-faceted - corporate structure, adverse media, sanctions,
financials. A single agent juggling all four loses context and conflates concerns. Supervisor-worker
fits:

```
supervisor: "produce a due-diligence risk assessment for subject S"
   ├──▶ structure worker   → GraphRAG ownership/control map (ch.04)        ─┐
   ├──▶ adverse-media worker → retrieval over news, summarize findings      ├─▶ supervisor
   ├──▶ sanctions worker    → graph traversal to watchlists, path evidence   │   synthesizes a
   └──▶ financials worker   → extract + check filings (ch.03)               ─┘   structured report
each worker: isolated context, focused tools, returns {findings, risk, evidence, confidence}
supervisor: integrates, flags conflicts, routes to human reviewer (ch.09) with the full evidence
```

Each worker is independently testable and auditable. The supervisor's job is *integration and
conflict resolution*, not doing the work. And critically - the supervisor produces a *report for a
human*, not a final risk decision (ch. 01, 09).

**Architect tip:** map agent boundaries to your **domain boundaries** (DDD bounded contexts), not
to arbitrary task splits. "Sanctions," "adverse media," "ownership structure" are real domains with
their own data, ontology slice, and experts - that's a natural, stable decomposition. Splitting by
"agent that reads" / "agent that writes" / "agent that thinks" is splitting by mechanism, and those
boundaries thrash. Decompose by *what the work is about*, like any good service boundary.

---

## Tiered tips

**Senior Dev tip:** agents must communicate via **structured messages** (typed results, ch. 03),
not free-form natural language. "Agent A writes a paragraph, Agent B interprets it" inserts a
non-deterministic translation at every boundary, and errors compound multiplicatively across hops.
A structured handoff (`{findings: [...], confidence: 0.8, evidence: [...]}`) is the inter-service
contract - make the boundary typed.

**Senior DevOps tip:** trace the whole multi-agent run as one distributed trace with a shared
correlation ID across every agent and tool call (ch. 13's tracing, kube-vLLM doc 13). Without it,
debugging "the board produced a wrong assessment" means reconstructing a non-deterministic
multi-party interaction from disconnected logs - effectively impossible. The correlation ID is the
thread through the maze.

**Architect tip:** cost scales with agent count *and* with chattiness. A supervisor that
re-delegates and re-integrates in many rounds can 10× your token bill. Bound the rounds, keep
worker outputs tight, and measure cost-per-task - multi-agent's failure mode is a quiet cost
explosion, not a crash.

---

## Senior reflexes

- **First question before going multi-agent:** "can one agent with better context engineering
  (ch. 02) do this?" Most multi-agent designs are single-agent context failures in disguise. Try
  the monolith first.
- **Smell: agents passing prose to each other.** Free-text handoffs compound errors and are
  un-debuggable. If the boundary isn't a typed contract, the architecture is leaking.
- **Reflex on a wrong multi-agent output:** find the *handoff* where it went wrong, via the shared
  trace. The bug is almost always at a boundary - one agent misread another's output - not inside an
  agent.
- **Reflex when the swarm is slow/expensive:** count the rounds. Chatty re-delegation is the usual
  culprit; bound it.

---

## Anti-patterns & smells

- **Premature swarm.** Five agents for a task one well-contexted agent handles. All the
  coordination cost, none of the benefit - and harder to debug than the monolith.
- **Free-text handoffs.** Agents communicating in natural language. Non-deterministic translation
  at every hop; errors multiply. Use structured messages.
- **Choreography for a decision system.** Peer agents interacting through shared state in a
  regulated flow. Unpredictable and unauditable - exactly what you can't have.
- **The supervisor that does the work.** A "supervisor" that doesn't delegate but does everything
  itself, with workers as decoration. Either commit to delegation or collapse to one agent.
- **No partial-failure handling.** Assuming every worker returns good output. One garbage worker
  result silently corrupts the supervisor's synthesis. Validate worker outputs (ch. 03) and design
  for one failing.

---

## Enterprise-pattern mapping

This is **microservices, SOA, and the actor model** applied to cognition - and the mapping is
near-exact. Supervisor-worker is **orchestration** (a saga orchestrator, ch. 10); blackboard is the
**Blackboard architectural pattern** (and shared-state choreography); debate/ensemble is **N-version
programming / voting**; router is the **API gateway / dispatcher**. The inter-agent message is the
**service contract**; the correlation ID is **distributed tracing**. What's new under LLMs: every
service boundary is now a *non-deterministic translation*, so the cardinal microservices lesson -
"distributed systems are hard; prefer a monolith until you can't" - applies *more* forcefully,
because each boundary adds not just a network hop but an interpretation step that can silently
mangle meaning. The agent swarm is a distributed system where every node *and every wire* is fuzzy.

->Next: **[07 - MCP & Tool/Skill Design](07-mcp-tool-design.md)**.
