# 03 - Structured Generation

> **The force:** Flexibility <-> Integrability. A model speaks natural language; the rest of your
> system speaks types. Structured generation is the boundary where free-text becomes a typed
> value your code can trust - and it's the cheapest way to turn a "Tier 4" problem back into a
> "Tier 1" one (ch. 01).

## The pattern / the force

The model's output is, by default, a string. Your database, your tools, your business logic need a
*typed object*: a classification enum, an extracted record, a tool call with the right argument
types. **Structured generation** constrains the model's output to conform to a schema - JSON Schema,
a function signature, a Zod/Pydantic model - so the boundary is validated, not hoped.

Three mechanisms, increasingly strict:
1. **Prompt-and-parse** - ask for JSON, parse it, retry on failure. Simple, lossy, fragile.
2. **Tool / function calling** - the model emits a structured `tool_use` with typed arguments,
   validated against the tool's `input_schema`.
3. **Constrained decoding / strict structured output** - the API *guarantees* the output matches
   the schema (`strict: true`, `output_config.format`), enforced at the token level.

**Senior Dev tip:** the moment you want a *value* out of a model (not prose for a human), reach
for structured output, not string parsing. "Extract the invoice fields" with a JSON Schema and
strict mode is a single, reliable Tier-1 call. The same task done by prompting for JSON and regexing
the reply is a flaky pipeline you'll be debugging for months. The schema *is* the integration
contract.

---

## System design

```
                         ┌──────── the boundary ────────┐
   unstructured input ──▶│  [LLM]  + schema constraint   │──▶ typed object ──▶ validate ──▶ system
   (doc, text, query)    │  emits tokens conforming to    │     {records:[...]}    (Pydantic/    (DB, tool,
                         │  the JSON Schema                │                        Zod)          logic)
                         └────────────────────────────────┘
                                       │ on schema/semantic violation
                                       ▼
                              repair loop (re-ask with the error)  ─┐
                                       ▲                            │  bounded retries,
                                       └────────────────────────────┘  then escalate
```

A tool/function definition is *also* a schema - the same machinery powers both "give me structured
output" and "call this tool with typed args":

```json
{
  "name": "extract_invoice",
  "description": "Extract structured fields from an invoice. Call this when the input is an invoice.",
  "input_schema": {
    "type": "object",
    "properties": {
      "invoice_number": { "type": "string" },
      "total":          { "type": "number" },
      "currency":       { "type": "string", "enum": ["EUR", "USD", "GBP"] },
      "line_items":     { "type": "array", "items": { "type": "object", "properties": { "...": {} } } }
    },
    "required": ["invoice_number", "total", "currency"],
    "additionalProperties": false
  }
}
```

Decision matrix - which mechanism:

| Need | Mechanism | Why |
|---|---|---|
| Get a typed result back | strict structured output (`output_config.format`) | guaranteed shape, no parse failures |
| Model should *act* (call your code) | tool / function calling | typed args + your execution |
| Pick from fixed labels | enum in schema (or a one-tool choice) | impossible to return an invalid label |
| Cheap, low-stakes, lenient | prompt-and-parse + retry | least infra, accept some failures |
| Complex nested / recursive data | tool calling + app-side validation | schema engines cap recursion; validate yourself |

---

## Architectural discussion: where does validation live - and who owns the schema?

**Validate at the model boundary (strict decoding).** Push correctness into the API: the output
*cannot* violate the schema. Fewer retries, no malformed JSON, the type contract is enforced where
the data is born. But schema engines don't support everything (recursion, cross-field invariants,
"total must equal sum of line items"), and a *syntactically* valid object can be *semantically*
wrong.

**Validate in the application (anti-corruption layer).** Treat all model output as untrusted input
crossing a boundary, and validate it with your own domain logic - exactly as you'd validate a
request from an external API. Catches semantic violations strict decoding can't. But it means
round-trips/retries when validation fails, and you're re-implementing constraints the schema could
have expressed.

**The synthesis:** **both, layered.** Strict decoding for *shape* (cheap, guaranteed) plus an
application-side **anti-corruption layer** for *meaning* (business invariants, cross-field
consistency, referential integrity). The schema is the syntactic contract; your domain validator is
the semantic one. Never trust a model's output into your domain on shape alone.

**Architect tip:** the schema is a contract between three parties - the model, your code, and the
*domain*. Own it deliberately. In a regulated extraction pipeline, the JSON Schema for an extracted
record should live next to the domain model it feeds, be versioned, and be the single source both
the prompt and the validator derive from. A schema that drifts from the domain model is a silent
data-quality incident.

---

## Real-world use case: extracting entities into a knowledge graph

The due-diligence platform ingests filings and must populate a Neo4j/RDF graph: companies,
officers, ownership edges, addresses. Free-text extraction into a graph is where structured
generation earns its keep.

```
filing text ──▶ [LLM + strict schema]                       ← guaranteed shape: nodes + typed edges
                 {entities:[{type:"Company", name, reg_no}], 
                  relations:[{from, type:"OWNS", to, pct}]}
            ──▶ anti-corruption layer (app-side):            ← semantic validation strict mode can't do:
                 • reg_no matches jurisdiction format         - cross-field invariant
                 • OWNS.pct ∈ (0,100]                         - range
                 • 'from'/'to' resolve to known entities      - referential integrity
                 • SHACL shape validation (ch.04)             - ontology conformance
            ──▶ upsert into graph                            ← only validated triples land
```

The strict schema guarantees you get *nodes and edges*, not prose. The anti-corruption layer
guarantees you get *valid* nodes and edges - an ownership edge of 140% or a dangling "to" node is
caught before it corrupts the graph. In a graph that drives compliance decisions, that second layer
is the difference between a knowledge base and a liability.

**Senior Dev tip:** for graph extraction, make the *edge* a first-class part of the schema with
typed endpoints and a typed relation enum - don't extract a blob of text and parse relationships
later. And validate against your **ontology** (SHACL/OWL, ch. 04) as the semantic layer: the
ontology *is* your anti-corruption layer, formalized.

---

## Tiered tips

**Senior Dev tip:** write tool descriptions that say *when* to call the tool, not just what it
does - "Call this when the input is an invoice" measurably improves whether the model reaches for it
correctly. The `description` and the property descriptions are prompt real estate; treat them as
carefully as the system prompt.

**Senior DevOps tip:** track schema-validation failure rate as an SLI. A rising rate is an early
warning of model drift, an upstream input change, or a schema that no longer matches reality -
*before* it shows up as bad data downstream. And cap the repair loop: bounded retries, then route to
human or dead-letter, or a runaway document can spin forever trying to satisfy an impossible schema.

**Architect tip:** version your schemas like API contracts, because that's what they are. When
the extraction schema changes, both the prompt and every downstream consumer are affected. A
breaking schema change is a breaking API change - roll it with the same care (ch. 14, 15).

---

## Senior reflexes

- **First move for any "get data out of text" task:** define the schema first, then the prompt. The
  schema clarifies what you actually need and often collapses the problem to one strict call.
- **Smell: regexing model output.** If you're string-matching a model's reply to extract a value,
  you skipped structured output. Stop and add a schema - the regex will break the first time the
  model phrases it differently.
- **Reflex on "the JSON sometimes fails to parse":** you're on prompt-and-parse; move to strict
  structured output. Parse failures are a *solved problem* - don't build retry scaffolding around an
  avoidable one.
- **Reflex: syntactically valid but wrong.** When bad data lands despite a passing schema, the gap
  is your missing semantic validator. The schema checked shape; nothing checked meaning.

---

## Anti-patterns & smells

- **Trusting shape for meaning.** Accepting a schema-valid object straight into the domain. Shape
  != correctness; an ownership percentage of 200 passes JSON Schema fine.
- **Over-nesting the schema.** Deeply nested/recursive schemas confuse the model and hit engine
  limits. Flatten; extract in stages if needed.
- **Schema and prompt drifting apart.** Hand-maintaining the schema in the prompt text *and* in
  code separately. Derive both from one source (Pydantic/Zod -> JSON Schema) or they will diverge.
- **No ceiling on the repair loop.** Re-asking forever on validation failure. Bound it; escalate.

---

## Enterprise-pattern mapping

This is the **Anti-Corruption Layer** (DDD) and **schema-on-read validation**, exactly. The model is
an external bounded context speaking its own language (natural language); the structured-output
schema plus your domain validator is the ACL that translates and *guards* the boundary so the model's
representation can't corrupt your domain model. The classic rule - "never let an external system's
model leak into yours unvalidated" - applies verbatim, with the model as the external system. What's
*new*: the external system is non-deterministic, so the ACL must also handle *plausible-but-wrong*
inputs, not just *malformed* ones - semantic validation matters more here than at a typical service
boundary, where the upstream at least fails predictably.

->Next: **[04 - Retrieval & GraphRAG](04-retrieval-graphrag.md)**.
