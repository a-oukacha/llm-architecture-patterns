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
