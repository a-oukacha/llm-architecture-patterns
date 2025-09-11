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

## Senior reflexes

- **First question on any new tool:** "is this action reversible?" Reversible -> can be coarse/broad.
  Irreversible -> dedicated, typed, gated, audited. This one question designs most of the surface.
- **Smell: a powerful action reachable through bash.** `transfer`, `delete`, `send`, `post`,
  `deploy` through an opaque shell string is an ungoverned irreversible action - the classic
  injection blast-radius bug.
- **Reflex on "the agent calls the wrong tool":** read the *descriptions* it's choosing from. Wrong
  tool selection is almost always vague/overlapping descriptions or too many tools, not model
  stupidity.
- **Reflex on adding a third-party MCP server:** treat it like adding an unaudited dependency with
  network access - because it is. Where do its credentials live? What can it reach? What if its
  results are poisoned?

---

## Anti-patterns & smells

- **Irreversible action via coarse tool.** A money-moving or data-deleting action reachable
  through bash/code-exec. When injection hits, the blast radius is "anything." Promote to a gated
  dedicated tool.
- **Tool soup.** 40 tools with overlapping, vague descriptions. The model thrashes on selection.
  Curate, consolidate, or use dynamic discovery.
- **Credentials in the prompt or the tool args.** Passing a secret to the model so it can call an
  API. The secret now lives in the conversation history forever (ch. 13). Credentials belong in a
  vault, injected at egress.
- **Trusting MCP server output blindly.** Treating tool results and tool descriptions from a
  third-party server as safe. Poisoned results/descriptions are a real attack vector (ch. 13).
- **Mutable tool set mid-conversation.** Swapping tools per turn, blowing the cache and confusing
  the agent. Keep the set stable; discover, don't swap.

---

## Enterprise-pattern mapping

Tool design is **API design** and the **Anti-Corruption Layer** (ch. 03) at the agent's edge - the
tool schema is the contract, the harness is the adapter that guards the port (Ports-and-Adapters,
ch. 05). MCP is a **service mesh / plugin standard** for capabilities - discovery, typed contracts,
credential injection at the boundary (the **sidecar/egress-proxy** pattern, ch. 13). The
reversibility-based promotion rule is **the principle of least privilege** plus **command-query
separation** (reads safe, commands guarded). What's new under LLMs: the *caller* is non-deterministic
and reads your tool *descriptions* to decide what to call - so the description is part of the
security surface, not just documentation, and a malicious tool description (from a compromised MCP
server) is an injection vector with no equivalent in classic API design. The contract text itself
became attackable.

->Next: **[08 - Memory & State](08-memory-and-state.md)**.
