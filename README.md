<h1 align="center">LLM-Backed Architectures &amp; Agentic Patterns</h1>

<p align="center">
  <b>A distributed-systems architect's view of building on LLMs.</b><br>
  A deep, current (2026) pattern catalog: from the capability spectrum to agentic loops,
  systems integration, and the production patterns for reliability, evaluation, and security.
</p>

<p align="center">
  <a href="https://github.com/Open-The-Gates/llm-architecture-patterns/actions/workflows/ci.yml"><img src="https://github.com/Open-The-Gates/llm-architecture-patterns/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs welcome"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

---

## Motivation

**Most agentic content is written by people who only know LLMs.** This catalog is written through
an enterprise / distributed-systems lens - DDD, CQRS, sagas, circuit breakers, the anti-corruption
layer, sandboxing - *mapped onto* LLM systems. That mapping is the rare, senior, architect-altitude
view, and it is the spine of every chapter.

The thesis fits in one sentence: an LLM is a **non-deterministic, stateless, expensive,
partially-trusted component with a natural-language interface.** Every pattern here is a known
distributed-systems answer to one of those four properties, adapted to the fact that the unreliable
part is now a model instead of a network call. You already know how to build reliable systems out of
unreliable parts; this is that skill, pointed at a new kind of unreliable part.

This is the **architecture layer** that sits on top of the serving infrastructure in the companion
[vLLM on Kubernetes](https://github.com/Open-The-Gates/vllm-on-kubernetes) series. That one teaches
you to *run* models at scale; this one is what you *build* on them.

## The map

Read A -> D in order the first time. After that it is a reference - jump by force or by pattern.

```mermaid
flowchart TD
    A["<b>Part A - Foundations &amp; the decision frame</b><br/>01 capability spectrum · 02 context engineering<br/>03 structured generation · 04 retrieval &amp; GraphRAG"]
    B["<b>Part B - Agentic patterns</b><br/>05 control loops · 06 multi-agent topologies<br/>07 MCP &amp; tool design · 08 memory &amp; state · 09 human-in-the-loop"]
    C["<b>Part C - Systems &amp; integration</b><br/>10 event-driven &amp; sagas · 11 durable execution<br/>12 routing &amp; gateways · 13 secure tool execution"]
    D["<b>Part D - Production patterns</b><br/>14 reliability for non-determinism<br/>15 evaluation &amp; guardrails · 16 reference architectures"]

    A --> B --> C --> D

    classDef a fill:#e0eafc,stroke:#3b5bdb,stroke-width:1px,color:#1e2a78;
    classDef b fill:#e6fcf5,stroke:#0ca678,stroke-width:1px,color:#0b4f3f;
    classDef c fill:#fff3bf,stroke:#e8a317,stroke-width:1px,color:#664d03;
    classDef d fill:#ffe3e3,stroke:#e03131,stroke-width:1px,color:#7a1f1f;
    class A a;
    class B b;
    class C c;
    class D d;
```

If you read nothing else, take this: **the way you make an agent reliable is the same way you make
any distributed system reliable** - bounded blast radius, retries with backoff, idempotency, circuit
breakers, verification, and graceful degradation. The LLM is a dependency. Treat it like one.

## Where to start

You don't have to read every chapter to get value. Pick the entry point that matches you:

- **New to this?** Read [How to read this catalog](patterns/README.md) first - it is the lens for everything after.
- **Deciding agent vs workflow?** Start at [chapter 01](patterns/01-capability-spectrum.md), the capability spectrum.
- **Building an agent right now?** Jump to [chapter 05](patterns/05-agent-control-loops.md) on control loops.
- **Wiring an agent into a real backend?** Go to [chapter 10](patterns/10-event-driven-sagas.md) on event-driven systems and sagas.
- **Just want the blueprint?** Read [chapter 16](patterns/16-reference-architectures.md) and work backwards.

## The catalog

**[How to read this catalog](patterns/README.md)** - the thesis, the chapter template, the forces, and the pattern map.

**Part A - Foundations &amp; the decision frame**

| # | Chapter | What it covers |
|---|---------|----------------|
| 01 | [The Capability Spectrum](patterns/01-capability-spectrum.md) | prompt -> RAG -> tool-use -> agent; when to climb a tier and when not to |
| 02 | [Context Engineering](patterns/02-context-engineering.md) | the context window as a managed resource; retrieval, compaction, budget |
| 03 | [Structured Generation](patterns/03-structured-generation.md) | schemas, constrained decoding, validation as an architectural boundary |
| 04 | [Retrieval &amp; GraphRAG](patterns/04-retrieval-graphrag.md) | naive RAG -> GraphRAG -> ontology-grounded -> agentic retrieval |

**Part B - Agentic patterns**

| # | Chapter | What it covers |
|---|---------|----------------|
| 05 | [Single-Agent Control Loops](patterns/05-agent-control-loops.md) | ReAct, plan-and-execute, reflection, tree-of-thought; bound, don't script |
| 06 | [Multi-Agent Topologies](patterns/06-multi-agent-topologies.md) | supervisor-worker, choreography; when more agents help and when they hurt |
| 07 | [MCP &amp; Tool/Skill Design](patterns/07-mcp-tool-design.md) | tools/resources/prompts, the trust-vs-power force, gateable tool surfaces |
| 08 | [Memory &amp; State](patterns/08-memory-and-state.md) | typed memory, event sourcing, why one memory blob rots |
| 09 | [Human-in-the-Loop](patterns/09-human-in-the-loop.md) | approval gates, interrupts, the cost of a human in the path |

**Part C - Systems &amp; integration**

| # | Chapter | What it covers |
|---|---------|----------------|
| 10 | [Event-Driven, Sagas &amp; CQRS](patterns/10-event-driven-sagas.md) | agents as long-running processes, compensation, read/write split |
| 11 | [Orchestration &amp; Durable Execution](patterns/11-orchestration-durable-execution.md) | replayable workflows, checkpoints, Temporal/Kestra-style execution |
| 12 | [Routing, Caching &amp; Gateways](patterns/12-routing-caching-gateways.md) | model routing, semantic cache, the LLM gateway as a control point |
| 13 | [Secure Tool Execution](patterns/13-secure-tool-execution.md) | sandboxing tiers, egress policy, prompt injection blast radius |

**Part D - Production patterns**

| # | Chapter | What it covers |
|---|---------|----------------|
| 14 | [Reliability for Non-Determinism](patterns/14-reliability-nondeterminism.md) | silent failure, verification, idempotency, circuit breakers for models |
| 15 | [Evaluation &amp; Guardrails as Architecture](patterns/15-evaluation-guardrails.md) | eval gold sets, faithfulness, OWASP LLM Top 10, drift canaries |
| 16 | [Reference Architectures](patterns/16-reference-architectures.md) | the full blueprint, end to end, every pattern in its place |

## How each chapter is written

Every chapter follows a fixed 8-part template and carries three tiers of field notes, so you can
read for your own role and skim the rest:

| Tier | Written for | Focus |
|------|-------------|-------|
| **Senior Dev tip** | Application / model engineers | model behavior, prompts, schemas, structured output |
| **Senior DevOps tip** | Platform / SRE | scheduling, rollout, failure modes, observability, cost |
| **Architect tip** | Staff / principal | trade-offs, topology, org boundaries, build-vs-buy |

Each chapter also carries **senior reflexes** ("what I check first"), **anti-patterns** (war-story
framed), and an **enterprise-pattern mapping** (what is the same and what is new under
non-determinism). And every pattern must answer one question or it doesn't ship: **when do you NOT
use it?**

A note on scope: this is a written catalog, not a runnable framework. The code in each chapter is
illustrative and framework-agnostic - read it, adapt it, don't apply it blind. Patterns are
evergreen; the APIs that implement them move monthly, so where a chapter shows concrete code it
targets the current (2026) generation of model APIs, MCP, and agent frameworks and says so.

## Read it as a site

The catalog is a [Docsify](https://docsify.js.org) site - search, sidebar, and cross-links work in
the browser.

```bash
git clone https://github.com/Open-The-Gates/llm-architecture-patterns.git
cd llm-architecture-patterns
make serve        # docsify on localhost:3005
```

Or just open the Markdown files in [`patterns/`](patterns/) - they read fine on their own.

## Contributing

Corrections, sharper trade-offs, and war stories are all welcome - this field moves fast and some of
this will drift. Found something out of date or plain wrong? Open an issue or a PR. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the (short) ground rules.

A few things on the roadmap:

- [ ] Refresh framework and API notes as new model/agent releases land.
- [ ] A worked durable-execution example for the orchestration chapter.
- [ ] Expand the evaluation chapter with a runnable faithfulness-scoring sketch.

## License

MIT - see [LICENSE](LICENSE). Use it, fork it, teach from it.
