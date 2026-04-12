# Private LLM Gateway

A local proxy that sits between your application and a frontier LLM provider
(Anthropic, OpenAI, ...) and makes sure the provider never sees your sensitive
data. It detects PII and organisation-specific entities in outgoing prompts,
rewrites them with stable placeholders, forwards the obfuscated prompt
upstream, and then reverses the substitution on the response before handing
it back to the caller.

The gateway exposes an **OpenAI-compatible `/v1/chat/completions` endpoint**,
so existing clients can point at it with a one-line config change.

> Status: research prototype. The substitution layer is production-shaped; the
> FHE demo in `fhe_demo/` is intentionally a toy to illustrate where a
> stronger cryptographic path could plug in.

---

## Why this exists

When you call a hosted LLM, the provider sees your raw prompt. For many
teams that is a hard blocker:

- Regulated data (HIPAA, GDPR, PCI) cannot leave the trust boundary in clear.
- Prompts may be logged, cached, or used for abuse monitoring by the provider.
- Internal codenames, customer identifiers, and infra hostnames leak freely
  through "just ask the chatbot" workflows.

The usual answers are: "run a local model" (quality gap, ops cost), "use a
TEE / confidential VM" (vendor-specific, limited availability), or "use FHE"
(currently impractical for frontier-scale models). This project takes a
pragmatic middle path: **keep using the frontier model, but strip the
sensitive tokens before they leave your machine, and re-insert them on the
way back**.

---

## Architecture

```
     +-----------+        +-------------------+        +------------+
     |  Client   | -----> |  Private Gateway  | -----> |  Upstream  |
     | (OpenAI   |        |                   |        |  LLM       |
     |  SDK /    | <----- |  detect ->        | <----- |  (Anthropic|
     |  curl)    |        |  substitute ->    |        |   / OpenAI |
     +-----------+        |  forward ->       |        |   / mock)  |
                          |  reverse          |        +------------+
                          +-------------------+
                                   |
                                   v
                          per-request in-memory
                          reversible mapping
                          (never persisted)
```

Request flow:

1. Client sends an OpenAI-style chat completion to the gateway.
2. `gateway.detect` runs a cascade of detectors (Presidio-style NER + regex +
   user plugins) over every message.
3. `gateway.substitute` rewrites spans to stable placeholders
   (`<PERSON_1>`, `<EMAIL_1>`, `<ORG_2>`, ...) and records a per-request
   mapping. Identical entities collapse to the same placeholder so the model
   can still reason about identity.
4. The cleaned messages are forwarded to the configured upstream.
5. The response body is scanned and any surviving placeholders are swapped
   back to their original values before the client sees them.
6. The mapping is dropped at the end of the request. Nothing is persisted.

---

## Threat model (summary)

Full version in [`THREAT_MODEL.md`](./THREAT_MODEL.md).

**In scope — this gateway protects against:**

- Upstream provider seeing raw PII in prompts or responses.
- Prompts being retained / used for training / used for abuse review with
  identifiable data attached.
- Accidental logging of PII on the provider side (HTTP logs, request
  replays, eval dumps).
- A compromised provider account leaking historical prompts.

**Out of scope — this gateway does NOT protect against:**

- *Semantic* leakage. If you ask "summarise my medical record" with the
  record inlined, placeholders hide identities but the clinical content
  still goes upstream. Pair with redaction policy.
- A malicious or compromised gateway operator. The gateway sees plaintext
  by design.
- Side channels (prompt length, latency, token counts).
- Prompt injection that tricks the model into leaking placeholders
  verbatim. The reverse pass handles the benign case; adversarial outputs
  need stricter policy.
- Re-identification from quasi-identifiers (DOB + ZIP + gender, etc.).

---

## Comparison with other privacy approaches

| Approach                   | Protects prompt content from provider? | Works with frontier models today? | Performance cost     | Operational cost    |
|----------------------------|:---------------------------------------:|:----------------------------------:|----------------------|---------------------|
| Naive (just call the API)  | No                                      | Yes                                | None                 | None                |
| **This gateway (tokenise)**| Yes, for detected entities              | **Yes**                            | ~ms per request      | Low                 |
| Local open-weights LLM     | Yes                                     | No (quality gap)                   | High (GPU)           | High                |
| TEE / confidential compute | Yes, if provider supports it            | Partial (Azure CC, Bedrock)        | Low                  | Medium, vendor lock |
| MPC (multi-party compute)  | Yes                                     | No, not at frontier scale          | Very high            | Very high           |
| FHE (fully homomorphic)    | Yes                                     | No, toy models only                | Enormous             | High                |

The honest framing: **tokenisation is the only approach on that table that
works *today* against *frontier* models.** FHE / MPC / TEEs are the right
answer eventually. The `fhe_demo/` module shows what a future FHE path
looks like on a classifier so the reader can see the shape of the stronger
solution.

---

## Repository layout

```
private-llm-gateway/
  gateway/
    server.py         FastAPI app, /v1/chat/completions
    detect.py         Detector interface, Presidio + regex + plugin layers
    substitute.py     Reversible substitution engine
    upstream.py       Pluggable upstream (Anthropic / OpenAI / mock)
    config.py         Settings, env parsing
  evals/
    cases.py          ~20 test cases (PII leakage + quality preservation)
    run.py            Eval harness entrypoint
  fhe_demo/
    sentiment.py      Toy encrypted sentiment classifier (concrete-ml shape)
  tests/
    test_detect.py
    test_substitute.py
    test_server.py
  examples/
    curl_example.sh
    python_client.py
  THREAT_MODEL.md
  README.md
  pyproject.toml
```

---

## Running it

The gateway runs with **zero API keys** thanks to `--mock-upstream`, which
echoes prompts back so you can see the substitution + reverse round-trip.

```bash
# install
pip install -e .

# run with mock upstream (no keys needed)
python -m gateway.server --mock-upstream

# or point at a real provider
export ANTHROPIC_API_KEY=sk-...
python -m gateway.server --upstream anthropic --model claude-3-5-sonnet-latest
```

Then hit it like any OpenAI endpoint:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [
      {"role": "user",
       "content": "Hi, I am Alice Chen (alice@acme.io). Summarise project BLUEJAY."}
    ]
  }'
```

What the upstream actually receives:

```
Hi, I am <PERSON_1> (<EMAIL_1>). Summarise project <ORG_1>.
```

What the client gets back: the model's answer, re-hydrated with the real
names.

---

## Evals

The `evals/` harness runs ~20 cases covering:

- **Leakage tests** — assert that no raw PII from the original prompt ever
  appears in the bytes sent upstream (we inspect the upstream client's
  outbox).
- **Round-trip tests** — assert that the *client-visible* response is
  semantically equivalent to what a naive call would have produced, using
  either string-match or a judge model.
- **Consistency tests** — the same entity must get the same placeholder
  within a conversation, across multi-turn messages.

Run them:

```bash
python -m evals.run
```

Sample output on the mock upstream:

```
[ok]  01_simple_name_email         leakage=0  roundtrip=ok
[ok]  02_multi_turn_consistency    leakage=0  roundtrip=ok
...
20 / 20 passed   leakage incidents: 0
```

---

## FHE demo

`fhe_demo/sentiment.py` trains a tiny logistic-regression sentiment classifier
and shows the `concrete-ml`-style pattern: compile to FHE, encrypt input,
run inference on ciphertext, decrypt output. It runs with a stub if
`concrete-ml` is not installed, so the shape is visible without a 2 GB
dependency. This is **not** how the main gateway works — it is a pointer to
the direction the privacy frontier is moving in.

---

## Roadmap

- Streaming responses (SSE) with incremental placeholder reversal.
- Policy DSL: "PII of type X must be dropped entirely, not substituted".
- Integration with `presidio-anonymizer` for differential-privacy noise.
- Confidential-compute upstream plugin (Azure Confidential GPU, Bedrock).
- Benchmarks: detection latency vs prompt length, substitution quality
  across domains (medical, legal, finance).
- Proper FHE classifier head you can actually call from the gateway.

---

## License

MIT. Use it, fork it, ship it.
