# 12 - Routing, Caching & Gateways

> **The force:** Cost/Latency <-> Capability. Not every request needs your most expensive model, and
> many requests have been answered before. The **LLM gateway** is the architectural seam where you
> route to the right model, cache what you can, and enforce policy once for everything. This is the
> application-layer mirror of kube-vLLM's serving gateway (doc 09) - and a build-vs-buy decision.

## The pattern / the force

If every request goes straight to one big model, you overpay (a sentiment check doesn't need a
frontier model), you re-answer identical questions, and your auth/limits/observability logic is
scattered across every caller. The fix is an architectural seam in front of the models:

```
   apps / agents
        │  OpenAI-compatible request
        ▼
   ┌─ LLM GATEWAY (one seam, all policy) ─────────────────────────────┐
   │  auth · rate limit · budget · routing · caching · fallback · logs │
   └──┬───────────────┬───────────────┬────────────────┬──────────────┘
      ▼               ▼               ▼                ▼
   cheap model    big model      self-hosted vLLM   external API
   (cluster ch.kube-vLLM)        (your GPUs)        (provider)
```

The three jobs the gateway does:
1. **Routing** - send each request to the cheapest model that can handle it (by task, by difficulty,
   by tenant, by cost/quality policy).
2. **Caching** - return a stored answer for a repeated or *semantically similar* request.
3. **Policy enforcement** - auth, rate limits, budgets, logging, fallback - once, centrally (ch. 14).

**Architect tip:** the gateway is your **single front door** for all LLM traffic, the same way an
API gateway is for services. Apps should never call a model (or a vLLM service) directly - that
scatters auth, cost control, routing, and observability into every client and turns "switch models"
or "add a budget" into a fleet-wide redeploy. One seam = one place to change models, enforce policy,
shift traffic, and meter cost per tenant. This boundary is the platform's.

---

## System design

Routing strategies (the core value):

```
   request ─▶ classify (cheap/fast) ─▶ route by:
                                         • task type   (embedding→small, reasoning→big)
                                         • difficulty  (easy→cheap model, hard→frontier)
                                         • tenant tier (free→small, enterprise→big)
                                         • cost budget (over budget→downgrade or queue)
                                         • availability(primary down→fallback, ch.14)
```

Caching layers (cheapest hit wins):

| Cache | Hits when | Mechanism | Caveat |
|---|---|---|---|
| **Exact** | identical request | hash -> stored response | misses near-duplicates |
| **Prompt prefix** | shared stable prefix | provider/KV cache (ch. 02, kube-vLLM 09) | needs byte-stable prefix |
| **Semantic** | *similar* request | embed query -> vector match -> reuse | risk: "similar" != "same answer" |

Decision matrix - routing/caching by need:

| Need | Mechanism | Trade-off |
|---|---|---|
| Cut cost on easy requests | difficulty routing | misroute -> quality drop |
| Cut cost on repeats | exact / semantic cache | staleness, wrong-hit risk |
| Cut latency on shared context | prompt-prefix caching | requires stable prefix |
| Survive provider outage | fallback routing (ch. 14) | quality/format differences |
| Multi-tenant fairness | per-tenant routing + limits | complexity |
| KV/prefix-aware serving | route to warm replica | serving-layer concern (kube-vLLM 09) |

---

## Architectural discussion: build the gateway vs adopt one (and how aggressive to cache)

**Two debates in one chapter.**

**Build vs adopt the gateway.** *Build:* full control, exactly your routing/caching/policy logic,
no dependency. But you're building and operating undifferentiated infrastructure (auth, rate
limiting, fallback, observability) that exists off-the-shelf. *Adopt* (LiteLLM-style proxy, a managed
gateway, or kube-vLLM's inference gateway, doc 09): instant routing/caching/fallback/observability,
provider-agnostic. But it's a dependency in your critical path, and bespoke routing logic may not
fit. **Synthesis:** adopt for the commodity (auth, limits, fallback, provider abstraction, basic
routing); build only the routing logic that's *specific to your domain* (e.g. "route fraud-
investigation requests to the fine-tuned model"). Don't reimplement rate limiting; do own your
domain routing policy.

**How aggressive to cache.** *Aggressive (semantic cache):* huge cost/latency wins - most questions
rhyme. But "semantically similar" is not "same correct answer": two questions can embed close and
need different answers, and a wrong cache hit serves a confidently-wrong response. *Conservative
(exact only):* safe, but low hit rate. **Synthesis:** cache by *stakes*. Exact + prefix caching
everywhere (safe, pure win). Semantic caching only where a near-miss is *tolerable* - FAQ, suggestions,
non-decision content - and **never** on a request whose answer depends on specifics a similar query
would gloss (a fraud decision, a personalized result, anything where "close enough" is wrong). Set
the similarity threshold by the cost of a wrong hit.

| | Build gateway | Adopt gateway |
|---|---|---|
| Control | total | constrained |
| Time-to-value | slow | fast |
| Undifferentiated work | you do it | done for you |
| Best | domain-specific routing | commodity policy/routing |

| | Aggressive (semantic) | Conservative (exact/prefix) |
|---|---|---|
| Hit rate | high | low |
| Wrong-answer risk | real | none |
| Right for | FAQ, suggestions | decisions, personalized |

**Architect tip:** a semantic cache hit on a **decision-critical** request is a correctness bug
wearing a cost-optimization costume. "What's this customer's risk?" for customer A must never return
customer B's cached answer because the queries embedded close. Scope semantic caching to content
where wrong-but-close is acceptable, and treat the similarity threshold as a *safety* parameter, not
a hit-rate dial. When in doubt, exact-cache only.

---

## Real-world use case: a gateway for the GenAI platform

The platform serves many LLM features - chat, extraction, risk reasoning, embeddings - across tenants,
mixing self-hosted vLLM (kube-vLLM) and external APIs. One gateway fronts them all:

```
gateway policy:
  ROUTING:
    • embeddings / classification  → small self-hosted model (cheap, kube-vLLM cluster)
    • extraction (ch.03)           → mid model, strict-output capable
    • fraud/EDD reasoning (ch.05)  → frontier / fine-tuned model (quality-critical)
    • over-tenant-budget           → downgrade tier or queue (ch.14)
  CACHING:
    • exact + prompt-prefix        → everywhere (safe)
    • semantic                     → ONLY on the help/FAQ assistant - NEVER on risk decisions
  POLICY (once, here):
    • auth + per-tenant rate/token limits (ch.13)   • budget enforcement
    • full request/response logging (audit, ch.10)  • provider fallback (ch.14)
    • prefix/KV-aware routing to warm vLLM replicas (kube-vLLM doc 09)
```

Apps speak one OpenAI-compatible endpoint and never know which model answered. Switching the fraud
model, adding a tenant budget, or failing over a provider is a gateway change, not a fleet redeploy.
And the *one* place semantic caching is dangerous - risk decisions - is explicitly excluded.

**Senior Dev tip:** classify-then-route with a *tiny, fast* classifier (or cheap heuristics),
not your big model - the routing decision must be far cheaper than the call it routes, or you've
added cost instead of saving it. A 50ms small-model/embedding classification that routes 70% of
traffic to a 10×-cheaper model is a massive win; a frontier-model "which model should I use?" call in
front of every request is self-defeating.

---

## Tiered tips

**Senior Dev tip:** make the gateway **OpenAI-API-compatible** so apps and agent frameworks plug
in unchanged and you can swap providers/models behind it freely. The compatibility layer is what
makes the gateway a *seam* rather than a *coupling* - clients depend on the interface, not the model.
Body-based routing (dispatch on the `model` field, kube-vLLM doc 09) gives multi-model behind one
endpoint for free.

**Senior DevOps tip:** the gateway is on the **critical path** - its availability caps your whole
LLM platform's availability. It needs the same reliability engineering as any tier-0 service:
redundancy, health checks, low-latency caching, and a *bypass/degraded* mode so a gateway hiccup
doesn't take down every feature. And cache invalidation is a real concern - a cached answer to a
question whose underlying data changed is stale-but-confident; tie cache TTLs to data freshness
(ch. 04).

**Architect tip:** route by **cost/quality policy expressed as config**, not hardcoded model IDs.
"Reasoning tasks -> tier-A model, extraction -> tier-B" as policy lets you re-balance cost vs quality,
adopt a new model, or respond to a price change with a config edit and a canary (ch. 15), not a code
change across callers. The routing *policy* is a first-class, versioned platform artifact.

---

## Senior reflexes

- **First question on cost blowup:** are easy requests hitting the expensive model? Difficulty/task
  routing is usually the biggest, safest cost lever - check the routing distribution before
  optimizing prompts.
- **Smell: apps calling models directly.** Bypassing the gateway scatters policy and blinds your
  observability and cost metering. Every direct call is a governance hole.
- **Reflex before enabling semantic caching anywhere:** "what's the cost of a wrong-but-close hit
  here?" If it's a decision or personalized, don't. If it's FAQ, set the threshold conservatively
  and monitor wrong-hit complaints.
- **Reflex on gateway design:** what's the degraded mode if the gateway itself is unhealthy? A
  single point of failure in front of all LLM traffic needs a bypass story.

---

## Anti-patterns & smells

- **One model for everything.** Routing all traffic to the frontier model. You're paying 10× on the
  70% of requests a small model handles fine. Route by difficulty/task.
- **Semantic cache on decisions.** Serving a "close enough" cached answer for a risk, price, or
  personalized query. Confidently-wrong output; a correctness bug.
- **Direct model calls from apps.** No central seam -> scattered auth, no cost metering, no
  fallback, blind observability. Funnel through the gateway.
- **Routing decision costlier than the call.** Using a big model to decide which model to use.
  Net cost increase. Route with a tiny classifier or heuristics.
- **Stale cache, fresh data.** Caching with TTLs decoupled from the underlying data's freshness.
  Confidently-stale answers from a "working" system.

---

## Enterprise-pattern mapping

The LLM gateway is the **API gateway / reverse proxy / service mesh** pattern, unchanged - central
policy enforcement (auth, rate limiting, observability), routing/load-balancing, and a stable façade
over swappable backends (the **Facade** and **Strategy** patterns). Caching is **caching**, with the
classic invalidation problem. Difficulty routing is **content-based routing / tiered service**. What's
new under LLMs: routing is now a *cost/quality* decision (the backends differ in price *and*
intelligence, not just load), and caching has a *correctness* dimension - a semantic cache can return
a *wrong answer*, not merely a stale-but-valid one, because "similar request" doesn't guarantee "same
correct response." So the gateway gains a routing-policy and cache-safety responsibility that a
classic API gateway, fronting deterministic equivalent backends, never had. Your API-gateway and
service-mesh experience transfers directly; the new muscle is treating model choice and cache scope as
*correctness* levers, not just performance ones.

->Next: **[13 - Secure Tool Execution](13-secure-tool-execution.md)**.
