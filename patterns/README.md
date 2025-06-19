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
