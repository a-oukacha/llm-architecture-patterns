# 07 - MCP & Tool/Skill Design

> **The force:** Trust <-> Power, and Coupling <-> Cohesion at the tool boundary. Tools are how an
> agent touches the world; **MCP (Model Context Protocol)** is the standard wire for exposing them.
> The design of your tool surface determines what the agent can do, what it can do *wrong*, and how
> hard it is to govern. This is an interface-design chapter wearing an LLM hat.

## The pattern / the force

An agent's power comes entirely from its **tools** - functions it can call to read or change the
world (ch. 03 gave them typed schemas). Two design problems:

1. **What's the right tool surface?** Granularity, naming, descriptions, how many - a classic API
   design problem, now with a non-deterministic caller that reads your descriptions to decide.
2. **How do you expose tools as a reusable, governable capability?** **MCP** standardizes this: a
   server exposes **tools** (callable functions), **resources** (readable data), and **prompts**
   (reusable templates) over JSON-RPC, so any MCP-aware client/agent can discover and use them.

```
        ┌─ Agent / LLM client ─┐         MCP (JSON-RPC over stdio / HTTP)
        │  discovers + calls    │◀────────────────────────────────────────┐
        └───────────────────────┘                                          │
                                                            ┌─ MCP server ─┴────────────┐
   capabilities a server exposes:                           │  tools:     create_ticket │
     • tools     - functions the agent can call             │  resources: customer_data │
     • resources - data the agent can read                  │  prompts:   triage_template│
     • prompts   - reusable prompt templates                └───────────────────────────┘
```

**Architect tip:** MCP is **the USB-C of agent capabilities** - a standard plug so a tool you
build once is usable by any agent, and a tool someone else builds is usable by yours. That's
genuinely valuable (no more N×M bespoke integrations), but the standardization makes *governance*
the architecture problem: a uniform way to plug in capabilities is a uniform way to plug in *risk*.
The interesting design work moves from "how do I wire this tool" to "which tools, with what
authority, behind what boundary" (ch. 13).

---

## System design

Tool granularity is the central design axis:

```
COARSE (bash / "do anything")          FINE (one dedicated tool per action)
   agent ─▶ run("...arbitrary...")        agent ─▶ send_email(to, subject, body)
   • max flexibility                      • max governability
   • harness sees opaque strings          • harness sees typed, gateable args
   • can't gate, audit, or render         • can gate (ch.09), audit, rate-limit, render
   • one prompt-injection = anything       • blast radius = that one tool
```

Decision matrix - coarse vs dedicated tool:

| Factor | Use bash/coarse | Use a dedicated tool |
|---|---|---|
| Action is hard to reverse | - | **yes** (gate it, ch. 09) |
| Needs approval / audit | - | **yes** |
| Needs custom UI rendering | - | **yes** (e.g. ask-the-user) |
| Read-only, exploratory, low-stakes | yes (breadth) | optional |
| Security boundary matters | - | **yes** (typed, scopable) |

MCP capability types and when to use which:

| MCP capability | Use for | Note |
|---|---|---|
| **Tool** | actions the agent *takes* | typed input schema (ch. 03); the gateable unit |
| **Resource** | data the agent *reads* | pulled into context (ch. 02); no side effects |
| **Prompt** | reusable templates the user/agent invokes | parameterized, server-owned |

MCP auth pattern (security-critical): the **server URL is declared on the agent; the credentials
live in a separate vault**, injected at the egress boundary - the agent's sandbox never sees the
secret (ch. 13). This split is the whole point: capability declaration is reusable and shareable;
credentials are scoped, rotatable, and never in a prompt.

---

## Architectural discussion: broad bash tool vs curated dedicated tools

A sharp, consequential debate.

**One broad tool (bash, code execution, "do anything").** Maximum capability with minimum tool
design - the agent can accomplish almost anything by composing shell/code. Fewer tools to maintain,
handles cases you didn't foresee. This is how the most capable coding agents work. But the harness
sees only opaque command strings: it can't gate a `curl -X POST` differently from an `ls`, can't
render an action for approval, can't cleanly audit, and *one prompt injection can do anything the
shell can do* (ch. 13).

**Many dedicated tools (curated surface).** Each action is a typed tool the harness can intercept,
validate, gate, rate-limit, render, and audit. Hard-to-reverse actions sit behind approval (ch. 09);
the security boundary is explicit per tool. But it's more design and maintenance work, and it caps
the agent at the actions you anticipated - it can't improvise.

**The synthesis:** **breadth for reading, dedicated tools for the security boundary.** Start with a
broad/coarse tool for low-stakes, read-only, exploratory breadth - then *promote to a dedicated tool*
every action that crosses a security boundary, needs approval, needs audit, or needs special
rendering. The promotion criterion is **reversibility**: a hard-to-reverse action (send money,
delete data, post externally) must be a dedicated, gateable tool - never reachable through an opaque
bash string. Read broadly; act narrowly and explicitly.

| | Broad bash | Dedicated tools |
|---|---|---|
| Capability | maximal | bounded to designed actions |
| Governability | poor (opaque) | strong (typed, gateable) |
| Injection blast radius | huge | per-tool |
| Maintenance | low | higher |
| Right for | read-only breadth, dev agents | irreversible/regulated actions |

**Architect tip:** the promotion rule - "reversibility decides whether an action gets its own
tool" - is the single most useful tool-design heuristic. `read_file` through bash? Fine.
`transfer_funds` through bash? Never - that's a dedicated, schema-validated, human-gated,
audited tool, because when (not if) a prompt injection hits, the blast radius is exactly the set of
dedicated dangerous tools, and you want that set small, explicit, and individually guarded.

---

## Real-world use case: an MCP toolset for case management

The anti-fraud investigator (ch. 05) needs to touch case-management and data systems. Designed by
the reversibility rule:

```
MCP server: case-tools
  RESOURCES (read-only - safe, pulled into context):
    • transaction_history(account)      ← read
    • entity_graph(id)                  ← GraphRAG neighborhood (ch.04)
    • watchlist_status(entity)          ← read
  TOOLS - read (low-stakes, auto-allowed):
    • search_cases(query)
  TOOLS - write (HARD-TO-REVERSE → dedicated, schema-validated, HUMAN-GATED ch.09, audited):
    • flag_account(account, reason)     ← gated: emits approval request, waits
    • close_case(case_id, disposition)  ← gated
    • file_sar(...)                     ← gated + irreversible regulatory filing → always_ask

credentials: case-system OAuth lives in a vault, injected at egress; the agent never sees the token
networking: egress locked to the case-system host only (ch.13)
```

Reads are resources/coarse (breadth, safe). Every *mutating, hard-to-reverse* action is a dedicated
tool behind a human gate with full audit. A prompt injection in a document the agent reads can, at
worst, make it *propose* a `flag_account` - which a human then rejects. It cannot silently file a
SAR. The tool design *is* the security boundary.

**Senior Dev tip:** make read operations **resources** (or read-only tools) and write operations
**dedicated, gated tools** - the read/write split maps cleanly onto the safe/dangerous split. And
write tool descriptions prescriptively ("Call `flag_account` only when you have concrete evidence of
fraud; this notifies the customer") - the description is both a usage hint *and* a behavioral
guardrail the model actually follows.

---

## Tiered tips

**Senior Dev tip:** keep the tool *count* small and the descriptions sharp. Too many tools and
the model picks wrong; vague descriptions and it calls at the wrong time. If you have a large tool
library, use **tool search / dynamic discovery** (load only relevant schemas per request) so the
agent isn't drowning in 50 schemas it doesn't need - this also preserves the prompt cache (ch. 02).

**Senior DevOps tip:** version MCP servers and tool schemas like the APIs they are - a changed
tool schema mid-conversation invalidates the prompt cache and can break in-flight agents (ch. 02,
14). And treat third-party MCP servers as **untrusted dependencies**: a malicious or compromised MCP
server can return poisoned tool results or descriptions that manipulate the agent (a supply-chain
attack, ch. 13). Pin them, review them, sandbox their reach.

**Architect tip:** MCP turns your internal capabilities into a *plug-in marketplace* - which is
powerful and a governance surface. Decide deliberately which MCP servers an agent may connect to,
with what credentials, behind what network policy. "Any agent can plug in any tool" is the same
mistake as "any service can call any service" - establish the allow-list and the credential-scoping
model up front (ch. 12, 13).

---
