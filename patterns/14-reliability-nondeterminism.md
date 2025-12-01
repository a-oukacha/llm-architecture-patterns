# 14 - Reliability for Non-Deterministic Systems

> **The force:** all of them, converging on "does it keep working?" An LLM is a flaky, rate-limited,
> occasionally-wrong, sometimes-unavailable dependency. Building reliable systems out of unreliable
> parts is the oldest distributed-systems discipline - and it transfers almost intact. This chapter
> is the resilience toolkit, pointed at the model.

## The pattern / the force

The model fails in more ways than a normal dependency:
- **Unavailable** - provider outage, rate limit, overload (a normal dependency failure).
- **Slow** - latency spikes, long generations (a normal dependency failure).
- **Wrong** - confidently incorrect output that *looks* fine (the new one - it "succeeds" wrongly).
- **Refusing** - declines the request (semi-new).
- **Drifting** - a model/provider update silently changes behavior (semi-new).

The first two you already handle with classic resilience patterns. The "wrong" failure is the
LLM-specific one, and it's the dangerous one because nothing errors:

```
NORMAL dependency failure          LLM "wrong" failure
   call ─▶ error / timeout            call ─▶ 200 OK, plausible output, subtly incorrect
   • visible, retryable               • invisible - looks like success
   • circuit breaker, retry           • needs VERIFICATION (ch.15), not retry
```

**Architect tip:** split your reliability thinking in two. **Availability failures** (down, slow,
rate-limited, refusing) are *solved problems* - retries, backoff, timeouts, circuit breakers,
fallbacks, queues. Apply your existing playbook unchanged. **Correctness failures** (confidently
wrong) are the genuinely new problem, and retrying doesn't fix them - a retry of a wrong-but-confident
call just gives you a *different* confident answer. Correctness needs *verification* (ch. 15), not
*resilience*. Most teams over-invest in the first (which is easy) and under-invest in the second
(which is the actual LLM risk).

---

## System design

The resilience stack for availability failures (classic, transfers intact):

```
   request ─▶ [timeout] ─▶ [retry w/ backoff + idempotency, ch.10] ─▶ [circuit breaker] ─▶ model
                                                  │ on open / exhausted
                                                  ▼
                              [fallback]  → cheaper model / cached answer / degraded response / queue
```

Decision matrix - failure type -> pattern:

| Failure | Pattern | Note |
|---|---|---|
| Transient (rate limit, 5xx, timeout) | **retry + exponential backoff** | needs idempotency (ch. 10) |
| Persistent provider down | **circuit breaker -> fallback** | stop hammering; switch model/path |
| Slow / hanging | **timeout** (per call + overall) | a wedged call must not hang the process (ch. 11) |
| Provider outage | **fallback model / provider** (ch. 12) | mind format/quality differences |
| Overload spike | **queue + backpressure** (ch. 10) | absorb instead of cascade |
| **Confidently wrong** | **verification** (ch. 15) | retry won't help - verify or gate |
| Model/provider drift | **regression eval gate** (ch. 15) | catch behavior change before users do |
| Refusal | **detect + fallback/handle** | check the stop reason, don't crash |

Graceful degradation - the fallback chain by stakes:
```
primary model fails ─▶ fallback model ─▶ cached/approximate answer ─▶ degraded UX ("try later")
                                                                    ─▶ for a DECISION: fail to human (ch.9)
```

---

## Architectural discussion: fail-open vs fail-closed (and how hard to retry)

**Fail-open vs fail-closed** when the model is unavailable or unverifiable.

*Fail-open (proceed without the model):* the system keeps working in degraded mode - serve a default,
skip the AI enhancement, let the user continue. Good for *augmentation* (the LLM makes things better
but isn't load-bearing): a down model shouldn't take down the product. *Fail-closed (block the
action):* when the model is down or its output unverifiable, *don't act* - hold the request, route to
a human, refuse. Mandatory for *decisions* (the LLM gates something consequential): better to halt
than to act blind.

**The synthesis:** **fail-open for augmentation, fail-closed for decisions** - and know which each
LLM call is. A down model on a "suggest a reply" feature should fail open (no suggestion, product
fine). A down or unverifiable model on "approve this transaction" must fail closed (don't approve;
human or hold). The dangerous default is *fail-open on a decision* - the system "keeps working" by
making consequential calls without the safeguard it was supposed to have.

**How hard to retry.** Retries help availability failures and *hurt* correctness failures (you just
re-roll a wrong answer) and *cost* (each retry is a full-price call). Retry transient errors with
backoff and a cap; do **not** retry a *successful-but-wrong* response - that's a verification problem.
And every retried call needs idempotency (ch. 10) or you double side effects.

| Situation | Fail direction | Retry? |
|---|---|---|
| Augmentation, model down | **open** (degrade) | a few, then degrade |
| Decision, model down | **closed** (human/hold) | limited, then human |
| Output unverifiable | **closed** (don't trust) | no - verify or gate |
| Transient error | n/a | yes, backoff + cap |
| Confidently wrong | n/a | no - verification (ch. 15) |

**Architect tip:** the fail-direction is a per-call architectural decision tied to "is this LLM
augmenting or deciding?" Write it down per feature. The worst incidents come from a *decision* path
that was quietly built fail-open - when the model misbehaved, the system kept making consequential
calls instead of halting. In a regulated domain, decision paths fail closed, always; the cost of
halting is bounded, the cost of acting-blind is not.

---

## Real-world use case: reliability for the risk-scoring path

Risk scoring gates onboarding decisions - a correctness-critical, decision path. Its reliability
design differs sharply from an augmentation feature's:

```
RISK SCORING (decision → fail CLOSED):
   model call ─▶ timeout 8s ─▶ retry transient x2 (backoff, idempotent ch.10)
              ─▶ circuit breaker (provider down) ─▶ FALLBACK to deterministic rule-based score
              ─▶ VERIFICATION (ch.15): does the score agree with deterministic checks?
                    agree + calibrated-high → proceed (ch.9 gating)
                    disagree / unverifiable / model down → FAIL CLOSED → human review, never auto-approve
   drift guard: every model/prompt change runs the regression eval (ch.15) before it reaches prod

CHAT ASSISTANT (augmentation → fail OPEN):
   model call ─▶ timeout ─▶ retry ─▶ fallback to cheaper model ─▶ cached FAQ ─▶ "try again shortly"
   a down model degrades the assistant; it never blocks the user or the business
```

Same platform, opposite fail-directions, because one *decides* and one *augments*. The risk path also
shows the LLM-specific addition: a *verification* step (does the model's score agree with
deterministic signals?) that no amount of retry/circuit-breaking provides - and a *drift gate* so a
model update can't silently change risk behavior in production.

**Senior Dev tip:** a deterministic fallback for a decision path is gold - when the model is
down *or* its output fails verification, fall back to rules. Rules are dumber but *predictable and
auditable*, which on a decision path beats "smart but unavailable/unverifiable." Design the
deterministic floor first; the model is the enhancement on top, not the load-bearing wall.

---

## Tiered tips

**Senior Dev tip:** handle the **refusal** stop reason explicitly - modern models can return a
successful response that is a *refusal*, not content. Code that blindly reads the first content block
crashes or mis-behaves on refusals. Check the stop reason before consuming output, and route refusals
to a fallback or a handled path (ch. 12's gateway can do this centrally).

**Senior DevOps tip:** monitor **drift** as a first-class reliability signal. A provider's silent
model update can change behavior, output format, latency, or refusal rate overnight - your "working"
system degrades with no error and no deploy on your side. Run a small **canary eval** (ch. 15)
continuously against a golden set; alert when scores move. This is the LLM equivalent of synthetic
monitoring, and it's the only way to catch drift before users do.

**Architect tip:** budget enforcement is a reliability concern, not just a cost one - a runaway
agent loop (ch. 05) or a retry storm can exhaust your rate limits or your spend, taking down the
*whole* platform for everyone. Per-tenant and global budgets at the gateway (ch. 12) are circuit
breakers for cost: when a tenant or the system blows its budget, throttle or shed *that* load before
it starves everyone. Cost overrun is an availability incident in disguise.

---

## Senior reflexes

- **First question per LLM call:** "augmenting or deciding?" That answer sets the fail-direction
  (open vs closed) and how much you trust the output. Get it wrong and you've built either a fragile
  product or a blind decision-maker.
- **Smell: retrying a wrong answer.** If your "reliability" for correctness is "call it again," you've
  confused availability with correctness. Re-rolling gives a *different* wrong answer. Verify (ch. 15).
- **Reflex on a decision path:** is there a deterministic fallback and a fail-closed default? A
  decision path with no floor and a fail-open default is an incident waiting for a provider blip.
- **Reflex on "it suddenly got worse with no deploy":** suspect drift. Run the canary eval; the
  provider may have shipped a model change under you.

---

## Anti-patterns & smells

- **Fail-open decisions.** A consequential gate built to "keep working" when the model is down - so
  it makes the consequential call without the safeguard. The worst LLM reliability failure.
- **Retry as correctness.** Treating retries as a fix for wrong answers. They fix availability, not
  correctness. Verify wrong-but-confident output; don't re-roll it.
- **No deterministic floor on a decision.** Betting the whole decision path on a non-deterministic,
  externally-hosted, occasionally-down model with no rule-based fallback.
- **Ignoring refusals / stop reasons.** Reading output without checking why generation stopped.
  Crashes or mis-handles on refusals and truncations.
- **No drift detection.** Assuming the model behaves today like it did at launch. Silent provider
  updates degrade you with no error. Canary-eval continuously.
- **Unbounded retries / no budget.** Retry storms and runaway loops that exhaust rate limits or
  spend, taking down the platform.

---

## Enterprise-pattern mapping

The availability half is **the resilience canon, unchanged** - **circuit breaker, retry-with-backoff,
timeout, bulkhead, fallback, graceful degradation, backpressure** (Hystrix/resilience4j territory),
plus **fail-open/fail-closed** safety design from control systems. Your distributed-systems experience
transfers verbatim. What's genuinely new under LLMs is the **correctness failure**: a dependency that
returns `200 OK` with a *wrong* answer has no classic analog - a normal service that's "up" gives you
*valid* responses. So the resilience toolkit, which assumes "responded successfully" => "responded
correctly," has a gap exactly where LLMs are weakest. Verification (ch. 15) is the new pattern that
fills it - it's the reliability control for the failure mode that retries and circuit breakers
structurally cannot see. Reliability for LLMs = your existing resilience playbook *plus* a verification
layer for the "confidently wrong" failure that playbook never had to handle.

->Next: **[15 - Evaluation & Guardrails as Architecture](15-evaluation-guardrails.md)**.
