# 02 - Context Engineering

> **The force:** Quality <-> Cost/Latency, mediated by a fixed budget. The context window is a
> **managed resource**, not an infinite bucket. How you fill it determines answer quality, cost,
> latency, and cache hit rate simultaneously. This is the highest-leverage, least-glamorous skill
> in the catalog.

## The pattern / the force

"Context engineering" is the discipline of deciding **what goes into the model's context window,
in what order, and what gets evicted** as a conversation or agent run grows. A context window is
finite (even at 1M tokens) and every token costs money and latency and competes for the model's
attention. The naïve approach - stuff everything in - degrades quality (the model loses the signal
in the noise, the "lost in the middle" effect), explodes cost, and destroys prompt caching.

Think of it as **memory hierarchy management**, the way an OS manages RAM: hot data in context,
warm data one retrieval away, cold data in storage, and an eviction policy for when you're full.

**Senior Dev tip:** more context is not more better. Past a point, adding documents *lowers*
accuracy - the model attends worse to a 200K-token prompt than a tight 8K-token one with exactly
the right 5 facts. The skill is *curation*, not accumulation. "Retrieve more" and "give it the
whole document" are usually the wrong instinct.

---

## System design

The context window as a layered budget:

```
┌─ CONTEXT WINDOW (the resource) ───────────────────────────────────────┐
│ [system prompt]      stable, cached, frozen          ← never varies     │
│ [tools / schemas]    stable, cached                  ← deterministic     │
│ ───────────────────────────────────────────────────  cache breakpoint   │
│ [retrieved context]  per-request, curated            ← RAG, top-k (ch.04)│
│ [memory / summary]   compacted history               ← see eviction      │
│ [recent turns]       verbatim, volatile              ← last N exchanges   │
│ [current input]      the actual question             ← always last        │
└────────────────────────────────────────────────────────────────────────┘

Eviction policy when full:  summarize/compact oldest turns  ▶  drop stale tool results
                            ▶  offload to external memory (ch.08)  ▶  hard-trim
```

The memory tiers (OS analogy made literal):

| Tier | Lives in | Access cost | Holds |
|---|---|---|---|
| **Working** | context window | free (already there) | system prompt, recent turns, current task |
| **Retrievable** | vector/graph store | one retrieval | knowledge base, past docs (ch. 04) |
| **Episodic** | memory store / files | one read | what happened in prior sessions (ch. 08) |
| **Cold** | object storage / DB | a tool call | the full corpus, audit logs |

Decision matrix - how to handle a growing conversation:

| Situation | Technique | Trade-off |
|---|---|---|
| History fits comfortably | keep verbatim | none - best fidelity |
| History approaching limit | **compaction** (summarize old turns) | loses detail, keeps gist |
| Old tool results now irrelevant | **context editing** (prune them) | loses the raw data |
| Need facts across sessions | **external memory** (ch. 08) | retrieval cost, staleness |
| Repeated large prefix | **prompt caching** | none - pure win if stable |

---

## Architectural discussion: long context vs retrieval

A live 2026 debate now that 1M-token windows are common.

**"Just use long context."** Windows are huge and cheap-ish; skip the retrieval infrastructure,
drop the whole corpus in, let the model find what it needs. No vector DB, no chunking, no retrieval
bugs. Simpler architecture, fewer moving parts.

**"Retrieve, always."** Long context is slow (latency scales with input), expensive (you pay for
every token every call), attention-degrading (lost-in-the-middle), and cache-hostile (a different
giant prompt each time). Retrieval keeps the working set tiny, fast, and cheap, and the vector/graph
store scales to corpora no window could hold.

**The synthesis:** they compose. **Retrieve to *narrow* to the right neighborhood, then use a
generous window to reason over it.** Use long context for *coherence over a curated set* (the 30
documents this case touches), not as a *substitute for retrieval* over the whole corpus (the 30
million documents you have). The architecture is "retrieve a lot less than everything, fit a lot
more than the minimum."

| | Long context | Retrieval |
|---|---|---|
| Corpus size | bounded by window | unbounded |
| Latency | scales with input | flat (small working set) |
| Cost/call | high (pay per token) | low |
| Cache-friendly | only if prefix stable | yes |
| Best for | reasoning over a known set | finding the right set |

**Architect tip:** treat the window as the *L1 cache* and your store as *main memory*. You'd
never design a CPU that loads all of RAM into registers; don't design an LLM system that loads the
whole corpus into context. Retrieval is the cache-fill. Long context is how big your cache line is.

---

## Real-world use case: long KYC due-diligence dossiers

A single subject's due-diligence dossier - corporate filings, news, sanctions hits, prior reviews -
can be hundreds of pages. Stuffing it all into context per question is slow, expensive, and the
model misses the one adverse-media hit buried on page 140.

The context-engineered design:
```
[system]   stable analyst instructions + the rubric          ← cached, frozen
[memory]   running summary of findings so far (compacted)    ← grows slowly, gist not detail
[retrieved] for THIS question: top-k passages from the       ← GraphRAG over the dossier (ch.04),
            dossier + graph neighborhood (related entities)    narrows 140 pages to the relevant 6
[recent]   last few analyst Q&A turns verbatim               ← coherence
[input]    "Any sanctions exposure via subsidiaries?"        ← the actual question
```
The graph retrieval (ch. 04) is what makes "via subsidiaries" tractable - it pulls the *connected*
entities, not just keyword matches. The window holds the relevant 6 passages, not all 140 pages.

**Senior Dev tip:** for entity-centric domains like due diligence, *what to retrieve* is a
graph-traversal question ("this company and everything one hop away"), not a similarity question.
Pure vector RAG retrieves passages that *sound* relevant; graph retrieval retrieves passages that
*are connected*. The context you assemble is only as good as the retrieval that fed it.

---

## Tiered tips

**Senior Dev tip:** order matters. Put the **stable** content first (system prompt, tools) and
the **volatile** content last (the current question). This isn't just tidiness - it's what makes
prompt caching work (the prefix must be byte-stable) and it puts the most relevant content where the
model attends best (the end). A timestamp in the system prompt silently destroys both.

**Senior DevOps tip:** monitor **cache hit rate** as a first-class metric. If your repeated-
prefix requests aren't hitting cache, a silent invalidator is at work - a `now()`, a per-request
UUID, unsorted JSON keys, or a tool list that varies per user. A near-zero cache-read rate on a
chatbot is a cost bug, not a model bug. (See kube-vLLM doc 09 for the serving-side mirror of this.)

**Architect tip:** design the eviction policy *before* you hit the limit, not during the
incident. Decide up front: what gets summarized, what gets dropped, what gets offloaded to memory,
and what must *never* be evicted (the system prompt, the task definition, safety constraints). An
agent that compacts away its own guardrails mid-run is a security failure, not a capacity one.

---

## Senior reflexes

- **First check on bad answers:** is the right information even *in* the context? Half of
  "the model is dumb" is "the model never saw the relevant fact." Log the assembled context and read
  what the model actually got before blaming the model.
- **Smell: context that grows unboundedly per turn.** An agent that appends every tool result
  verbatim forever will hit the wall and then either error or silently compact away something
  load-bearing. If there's no eviction policy, there's a latent outage.
- **Reflex on rising latency in a chat product:** check input token growth. Latency scales with
  context; a conversation that started snappy and got sluggish is usually a context-management gap,
  not a model regression.
- **Reflex: "lost in the middle."** If the model ignores a fact you provided, check *where* in the
  context it sat. Mid-context facts get attended worst - move the critical ones to the end.

---

## Anti-patterns & smells

- **The kitchen sink.** Retrieving top-50 "to be safe." More irrelevant context = worse answers
  and higher cost. Tune k down until quality drops, then back off one.
- **Cache-hostile prompts.** `now()`, request IDs, or per-user data baked into the stable prefix.
  Every request is a cache miss and you're paying full price on content that never changed.
- **Summarize-the-summary drift.** Naïve compaction that re-summarizes its own summaries loses
  the thread over long runs - facts mutate, details vanish. Compact *original* turns against a
  schema, not summaries of summaries.
- **Evicting the guardrails.** Compaction that treats the safety/constraint section as
  evictable history. Pin non-negotiable context outside the eviction policy.

---

## Enterprise-pattern mapping

Context engineering is **caching + memory-hierarchy management** from systems design, applied to a
prompt. The window is L1, the vector/graph store is main memory, object storage is disk; retrieval
is the cache-fill, compaction is LRU eviction with lossy compression, prompt caching is, literally,
a cache. What's *new* under LLMs: the "cache" has a *quality* effect, not just a *speed* effect -
loading the wrong lines doesn't merely slow you down, it makes the output *wrong* (lost-in-the-
middle, distraction). A CPU with a bad cache is slow; an LLM with a bad context is confidently
incorrect. That raises curation from a performance concern to a correctness concern.

->Next: **[03 - Structured Generation](03-structured-generation.md)**.
