# 04 - Retrieval & GraphRAG

> **The force:** Recall <-> Precision, over a corpus too big for any context window. Retrieval is how
> an LLM answers from *your* data instead of its training. This chapter is the spectrum from naïve
> RAG to **GraphRAG** and ontology-grounded retrieval - the architect's differentiator when the
> questions are about *connected entities*, not isolated passages.

## The pattern / the force

The model doesn't know your private corpus. **Retrieval-Augmented Generation (RAG)** fetches the
relevant slice of your data and puts it in context (ch. 02) so the model answers from grounded
facts. The whole game is *retrieving the right slice* - too little and you miss the answer (low
recall), too much or too noisy and you bury it (low precision, lost-in-the-middle).

The retrieval spectrum, increasingly structured:

```
Naïve RAG ──▶ Advanced RAG ──▶ GraphRAG ──▶ Ontology-grounded GraphRAG ──▶ Agentic retrieval
(top-k       (rerank, hybrid,  (retrieve   (retrieve over a typed,         (model decides
 vector       query rewrite,    over a       SHACL-validated graph;          what & how to
 similarity)  chunking craft)   knowledge    reasoning respects the          retrieve, ch.05)
                                graph)        ontology)
```

**Architect tip:** the choice of retrieval *paradigm* is an architecture decision, not a tuning
knob. Vector RAG answers "what passages are *similar* to this query." GraphRAG answers "what is
*connected* to this entity." Your domain dictates which question matters - and for entity-centric,
relationship-heavy domains (fraud rings, ownership structures, supply chains), connection beats
similarity by a wide margin. Pick the paradigm before you pick the vector DB.

---

## System design

**Naïve / advanced vector RAG:**
```
ingest:  docs ─▶ chunk ─▶ embed ─▶ vector store
query:   q ─▶ embed ─▶ top-k similarity ─▶ [rerank] ─▶ context ─▶ [LLM] ─▶ answer
                                              ▲
                         hybrid: + BM25 keyword search, fused (RRF)
```

**GraphRAG:**
```
ingest:  docs ─▶ entity+relation extraction (ch.03) ─▶ knowledge graph (Neo4j / RDF)
                                                           │  + community detection / summaries
query:   q ─▶ identify entities ─▶ graph traversal (k-hop neighborhood, paths)
                                  └─▶ + vector search on node/edge text
                                  ─▶ assemble subgraph + passages ─▶ [LLM] ─▶ answer
```

The decision matrix:

| Question shape | Retrieval | Example |
|---|---|---|
| "What does the doc say about X?" | vector RAG | policy lookup, FAQ |
| "Summarize across many docs" | advanced RAG + rerank | report synthesis |
| "How is A connected to B?" | **GraphRAG** | ownership path, fraud link |
| "Everything related to this entity" | **GraphRAG** (k-hop) | due-diligence dossier |
| "Global question over the whole corpus" | GraphRAG community summaries | "what are the main themes" |
| "Does this conform to our rules?" | **ontology + SHACL** | compliance validation |
| Open-ended, multi-step lookup | agentic retrieval (ch. 05) | investigation |

| Approach | Strength | Weakness |
|---|---|---|
| Vector RAG | simple, fast, great for "similar passage" | blind to relationships; multi-hop fails |
| Hybrid (vector+BM25) | catches exact terms vector misses | still passage-level, no structure |
| GraphRAG | multi-hop, relationship reasoning, global questions | ingestion is expensive; graph must be built/maintained |
| Ontology-grounded | semantic validity, reasoning, explainability | needs ontology engineering (OWL/SHACL) |

---

## Architectural discussion: vector RAG vs GraphRAG

The defining retrieval debate, and your home turf.

**The case for vector RAG.** It's simple and it works for most Q&A. Chunk, embed, retrieve top-k.
No extraction pipeline, no graph to build and maintain, no ontology to engineer. For "answer
questions about these documents," it's the right default and the cheaper architecture by far.

**The case for GraphRAG.** Vector RAG fundamentally cannot do **multi-hop** reasoning: "is this
applicant connected to a sanctioned entity through any chain of ownership?" is invisible to
similarity search - the connecting documents don't *resemble* the query, they *link* to it. GraphRAG
traverses the relationships explicitly. It also answers **global** questions ("what are the dominant
risk themes across 10,000 documents") that no top-k can, via community summaries. And it's
**explainable** - you can show the path, which similarity scores can't.

**The synthesis - what mature systems do:** **hybrid.** Use the graph for *structure and traversal*
(find the connected neighborhood, the paths, the communities) and vectors for *fuzzy matching within
that structure* (which passages on these nodes are relevant). GraphRAG isn't "instead of" vectors -
the best systems embed node and edge text *and* traverse the graph, fusing both. The graph narrows
to the right neighborhood; vectors rank within it.

| | Vector RAG | GraphRAG |
|---|---|---|
| Reasoning | single-hop similarity | multi-hop traversal |
| Global questions | no | yes (community summaries) |
| Explainability | similarity scores | the actual path |
| Ingestion cost | low (chunk+embed) | high (extract+build graph) |
| Maintenance | re-embed on change | re-extract, reconcile graph |
| Best default | general Q&A | entity/relationship domains |

**Architect tip:** GraphRAG's cost is *ingestion and maintenance*, not query. You're trading a
cheap pipeline for an expensive, accurate one. Justify it on the *questions*: if your users ask
relationship and "how are these connected" questions, the graph pays for itself; if they ask
isolated lookups, it's over-engineering. Don't build a knowledge graph because it's impressive -
build it because your domain is a graph.

---

## Real-world use case: GraphRAG for a due-diligence platform

This is the canonical case where GraphRAG is *correct*, not just nice. The question "does this
subject have sanctions exposure?" is a graph question:

```
subject (Person) ──DIRECTOR_OF──▶ Company A ──OWNS 60%──▶ Company B ──SUBSIDIARY──▶ Entity C
                                                                                       │
                                                                              SANCTIONED ◀── watchlist
```
Vector RAG over the filings would retrieve passages *about the subject* and miss Entity C entirely -
the sanctioned entity is four hops away and its documents don't mention the subject's name. GraphRAG
traverses `DIRECTOR_OF -> OWNS -> SUBSIDIARY` and surfaces the exposure, *with the path as evidence*.

The full stack:
```
ingest:   filings/news ─▶ entity+relation extraction (ch.03, strict schema)
                       ─▶ SHACL validation against the compliance ontology   ← only valid triples
                       ─▶ Neo4j (LPG) + RDF/OWL semantic layer
query:    "sanctions exposure?" ─▶ resolve subject node
                                ─▶ k-hop traversal + path-finding to watchlist nodes
                                ─▶ vector search for adverse-media passages on those nodes
                                ─▶ assemble subgraph + passages ─▶ [LLM] ─▶ answer WITH the path
output:   risk finding + the ownership path as auditable evidence
```

**Senior Dev tip:** the **ontology is your retrieval contract and your anti-corruption layer**
(ch. 03). SHACL shapes validate that extracted triples conform (`OWNS` requires a percentage, a
`Person` can't `SUBSIDIARY` another `Person`), and OWL reasoning can *infer* edges (`OWNS >50% =>
CONTROLS`) so the model retrieves implied relationships, not just stated ones. That inferential
retrieval - answering questions about facts no single document states - is something pure vector RAG
structurally cannot do. It's the differentiator.

**Architect tip:** in a regulated context, GraphRAG's **explainability** is a compliance feature,
not a nicety. "The model said so" fails an audit; "here is the ownership path from subject to
sanctioned entity, each edge sourced to a filing" passes. The graph makes the *reasoning* auditable,
not just the *answer*. Design retrieval to emit the evidence path as a first-class output.

---

## Tiered tips

**Senior Dev tip:** chunking is where most vector RAG quality is won or lost - chunk on
semantic boundaries (sections, not fixed token counts), keep enough overlap to preserve context, and
attach metadata (source, date, entity) for filtered retrieval. A reranker on top of retrieval is the
single highest-ROI quality add: retrieve top-50 cheaply, rerank to top-5 precisely.

**Senior DevOps tip:** treat the index as a deployable artifact with a freshness SLO. Stale
embeddings/graph = wrong answers from a "working" system - the nastiest kind of failure because
nothing errors. Track ingestion lag, re-embed/re-extract on source change, and version the index so
you can roll back a bad ingestion. (Serving-side model/index versioning mirrors kube-vLLM doc 11.)

**Architect tip:** the graph and the vector store are *two views of the same corpus* - keep them
reconciled. An entity that exists in the graph but whose passages aren't embedded (or vice versa) is
a silent retrieval hole. Make ingestion populate both atomically, or you'll get answers that traverse
to a node and then have nothing to say about it.

---

## Senior reflexes

- **First check on "the RAG gives wrong/empty answers":** did retrieval surface the right chunks at
  all? Log the retrieved set. Most "hallucination" is actually *retrieval miss* - the model made
  something up because the fact wasn't retrieved. Fix retrieval before touching the prompt.
- **Smell: multi-hop question on a vector-only RAG.** "How is X connected to Y" on pure similarity
  search will quietly return plausible-but-wrong passages. The question shape doesn't match the
  retrieval paradigm - that's an architecture mismatch, not a tuning problem.
- **Reflex on entity-centric domains:** if users ask about *relationships*, reach for the graph. The
  tell is questions with "through," "via," "connected to," "owned by," "related" - all traversal.
- **Reflex: retrieval looks right but answers are stale.** Check index freshness, not the model. A
  perfectly-retrieving RAG over a month-old index confidently serves month-old facts.

---

## Anti-patterns & smells

- **Vector RAG for a graph problem.** Forcing multi-hop, relationship questions through similarity
  search. It returns confident, wrong, passage-level answers and no one notices until an audit.
- **Graph for a lookup problem.** Building a knowledge graph for simple FAQ-style Q&A. Months of
  ingestion engineering to answer questions top-k vector would have nailed.
- **Ungrounded extraction into the graph.** Populating the graph from model output with no SHACL/
  ontology validation (ch. 03). Garbage triples corrupt every downstream traversal silently.
- **No reranking.** Dumping raw top-k into context. Retrieval recall != context precision - without
  a rerank you feed the model noise and pay for it in both quality and tokens.
- **Treating retrieval as static.** Building it once and never measuring index freshness or
  retrieval quality. A RAG system degrades silently as the corpus and the questions drift.

---

## Enterprise-pattern mapping

Vector RAG is **search/CQRS read-model** thinking - a denormalized, query-optimized projection
(embeddings) of your source data, rebuilt for fast reads. GraphRAG adds the **graph database +
inference** tradition (knowledge representation, RDF/OWL, the semantic web) - relationships as
first-class, queryable, *inferable* facts. The new-under-LLMs twist: retrieval quality now directly
determines *output correctness*, not just result relevance. A bad search ranking gives a user worse
links to choose from; bad RAG retrieval gives an LLM bad *facts* that it states *confidently as
truth*. The read model isn't feeding a human who can judge relevance - it's feeding a generator that
will fabricate around whatever you retrieve. That raises the stakes on retrieval precision from "UX"
to "correctness," which is why ontology grounding and explainable paths matter so much more here than
in classic search.

->Next: **[05 - Single-Agent Control Loops](05-agent-control-loops.md)** - Part B begins.
