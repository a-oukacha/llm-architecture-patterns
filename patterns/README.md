# How to Read This Catalog

> The thesis, the chapter template, the forces every pattern resolves, and the map of how the
> patterns connect. Read this once; it's the lens for everything after.

## The thesis

An LLM is a **non-deterministic, stateless, expensive, partially-trusted component** with a natural-
language interface. That sentence is the whole catalog. Every pattern here is a known distributed-
systems answer to one of those four properties, adapted to the fact that the unreliable component is
now a model instead of a network call:

| LLM property | The classic problem it rhymes with | Patterns |
|---|---|---|
| **Non-deterministic** | flaky dependencies, eventual consistency | circuit breaker, retry/fallback, evaluation, idempotency (ch. 14, 15) |
| **Stateless** | session/state management, sourcing | memory, sagas, event sourcing, CQRS (ch. 08, 10) |
| **Expensive / slow** | rate-limited backends, caching | semantic cache, routing, gateways, batching (ch. 12) |
| **Partially trusted** | untrusted input, RCE/SSRF, supply chain | sandboxing, anti-corruption layer, guardrails (ch. 07, 13, 15) |

**You already know how to build reliable systems out of unreliable parts.** This catalog is that
skill, pointed at a new kind of unreliable part. That reframing - not the agent hype - is the value.

**Architect tip:** when a stakeholder asks "how do we make the agent reliable?", resist the urge
to answer with prompt engineering. The honest architect's answer is: *the same way we make any
distributed system reliable - bounded blast radius, retries with backoff, idempotency, circuit
breakers, verification, and graceful degradation.* The LLM is a dependency. Treat it like one.

---

## The chapter template (every chapter, same 8 parts)

1. **The pattern / the force** - the problem it resolves, in one frame.
2. **System design** - diagram, components, control/data flow, and a decision matrix.
3. **Architectural discussion** - the genuine debate, both sides, when each wins.
4. **Real-world use case** - worked through a regulated, decision-critical domain.
5. **Tiered tips** - Senior Dev · Senior DevOps · Architect.
6. **Senior reflexes** - the instinctive checks; "what I look at first."
7. **Anti-patterns & smells** - war-story framed.
8. **Enterprise-pattern mapping** - same vs new under non-determinism.

And every pattern must answer one question or it doesn't ship: **when do you NOT use it?**

---

## The forces (the vocabulary)

Patterns resolve *forces* - competing pressures with no free win. The recurring ones in this catalog:

| Force | The tension |
|---|---|
| **Latency <-> Quality** | more reasoning/retrieval/verification = better answers, slower responses |
| **Autonomy <-> Control** | more agent freedom = more capability, less predictability and auditability |
| **Cost <-> Capability** | bigger models / more calls / more agents = more ability, more spend |
| **Determinism <-> Flexibility** | workflows are predictable; agents handle the unspecified |
| **Recall <-> Precision** | retrieve/act more = miss less, hallucinate/over-act more |
| **Coupling <-> Cohesion** | one big agent is simple but tangled; many small ones are clean but chatty |
| **Trust <-> Power** | the more a tool can do, the more a prompt injection can do through it |

Naming the force is half the design. "Should this be an agent or a workflow?" is really
"how much of the Determinism <-> Flexibility tension does this task actually have?"

---

## The pattern map

```
                          ┌─────────────────────────────────────────────┐
   DECISION FRAME  (A) ──▶ │ 01 capability spectrum: prompt→RAG→tool→agent│
                          └───────────────┬─────────────────────────────┘
            ┌──────────────────────────────┼──────────────────────────────┐
   02 context engineering        03 structured generation        04 retrieval / GraphRAG
            └──────────────────────────────┼──────────────────────────────┘
                                            ▼
   AGENTIC  (B)   05 control loops ─▶ 06 multi-agent ─▶ 07 MCP/tools ─▶ 08 memory ─▶ 09 human-in-loop
                                            │
                                            ▼
   SYSTEMS  (C)   10 event-driven/sagas ─ 11 durable execution ─ 12 routing/gateway ─ 13 sandboxing
                                            │
                                            ▼
   PRODUCTION (D) 14 reliability ───────── 15 evaluation & guardrails ───────── 16 reference architectures
```

Read A->D in order the first time. After that it's a reference - jump by force or by pattern. Each
chapter cross-links the others it depends on, and links back to **kube-vLLM** where the architecture
meets the serving substrate (routing, cost, deployment).

---

## Version reality (what "current" means, 2026)

Patterns are evergreen; the APIs that implement them move monthly. Where a chapter shows concrete
code it targets:

| Thing | Target | Note |
|---|---|---|
| Model APIs | OpenAI-compatible + Claude Messages API | tool-use, structured outputs, MCP connector |
| MCP | spec rev 2025-11-25 | tools / resources / prompts over JSON-RPC |
| Agent frameworks | LangGraph 1.x, Claude Agent SDK, framework-agnostic | graphs, durable execution, checkpoints |
| Durable execution | Temporal / Kestra-style | replayable workflows |
| Eval | RAGAS-style metrics, OWASP LLM Top 10 (current) | faithfulness, context precision/recall |

**Senior DevOps tip:** pin the framework, not the pattern. The supervisor-worker topology
(ch. 06) is the same idea in LangGraph, the Claude multi-agent coordinator, or hand-rolled - only
the binding changes. Write your *architecture* docs in patterns; write your *code* against one pinned
framework version and upgrade it deliberately.

->Start: **[01 - The Capability Spectrum](01-capability-spectrum.md)**.
