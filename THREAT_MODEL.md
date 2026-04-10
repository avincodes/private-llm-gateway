# Threat Model — Private LLM Gateway

This document describes what the Private LLM Gateway is and is not
designed to defend against. Read this before deploying it in any setting
where the answer actually matters.

## System overview

The gateway is a local HTTP server exposing an OpenAI-compatible
`/v1/chat/completions` endpoint. It accepts chat messages from a trusted
client, detects sensitive spans, rewrites them with stable placeholders,
forwards the cleaned request to a configured upstream LLM provider, and
reverses the substitution on the model's response before returning it.

Trust zones:

- **Trusted:** the client application, the gateway process, the host
  machine, the operator.
- **Untrusted:** the upstream LLM provider, the network between the
  gateway and the provider, any third party with access to provider-side
  logs.

Assets we want to protect:

1. PII and quasi-identifiers embedded in prompts.
2. Organisation-internal identifiers (project codenames, hostnames,
   customer IDs).
3. The linkage between a user and the questions they ask.

## Adversaries

- **A1. Honest-but-curious provider.** Reads prompts at rest, uses them
  for abuse review, training, eval set construction, or analytics.
- **A2. Compromised provider account.** An attacker exfiltrates your
  historical prompts through stolen credentials or a misconfigured
  dashboard.
- **A3. Network observer.** Passive tap between gateway and provider.
  TLS mostly handles this but the threat is listed for completeness.
- **A4. Careless logging.** The provider's request logs end up in an
  intern's laptop, a grep over an S3 bucket, or a support ticket.

## What the gateway protects against

**T1. Direct PII exposure to the upstream provider.** Detected entities
are replaced before bytes leave the machine. Under adversaries A1, A2,
A3, A4, a raw email / SSN / name / card number from the user's prompt
never crosses the trust boundary, provided the detector caught it.

**T2. Training-data contamination.** If the provider trains on logged
prompts, the training data only contains placeholder tokens, not real
identifiers. This is the single most important guarantee for teams that
cannot legally allow their data to influence a third-party model.

**T3. Cross-tenant linkage.** Because placeholders are local to a
request and never reused across requests, two prompts about the same
real person look unrelated at the provider. An attacker with access to
provider logs cannot cluster traffic by subject.

**T4. Accidental log leakage.** Standard "oops, we logged the request
body" incidents leak placeholders, not PII.

## What the gateway does NOT protect against

**N1. Detector recall gaps.** Anything the detector misses goes
upstream in the clear. Presidio-class NER plus regex is strong but not
perfect. For high-stakes domains, add detectors and run the eval suite.

**N2. Semantic leakage.** Substitution protects *identifiers*, not
*content*. A prompt of the form "summarise the following medical note"
still ships the medical note upstream. If the content itself is
sensitive, the correct control is redaction or refusal, not
substitution.

**N3. Quasi-identifier re-identification.** DOB + ZIP + gender
uniquely identifies most of the US population (Sweeney, 2000).
Placeholders for names do not help if the surrounding tokens are
themselves a fingerprint. Apply k-anonymity / generalisation upstream
of this gateway for that class of risk.

**N4. Malicious gateway operator.** The gateway sees plaintext by
design. A compromised operator, a compromised host, or a malicious
sysadmin can read everything. If this is in scope, you need a TEE or
FHE, not this tool. The `fhe_demo/` directory points at what the
stronger answer looks like.

**N5. Side channels.** Prompt length, message count, token count,
timing, and the *shape* of placeholders all leak information. An
adversary who sees "four `<PERSON_*>` tokens and a `<SSN_1>`" learns
that the prompt is about four people and one SSN. This is usually
acceptable; sometimes it is not.

**N6. Prompt injection against the reverse pass.** A model that has
been tricked into outputting placeholder-looking strings in unexpected
positions may cause the reverse pass to insert real PII into
attacker-controlled locations. Mitigation: strict placeholder format
plus a policy check on the reversed output.

**N7. Determinism attacks.** If the same entity always maps to
`<PERSON_1>` within a request, an adversary who can submit chosen
prompts can learn the mapping function. Within a single request this
is fine; across requests the mapping is rotated.

## Operational guidance

- Run the gateway on the same host as the client, or inside the same
  trust boundary (VPC, namespace, pod).
- Never persist the substitution mapping. The reference implementation
  keeps it in memory for the lifetime of a single request and drops it
  on return.
- Treat the gateway's own logs as sensitive. Anything the gateway logs
  before substitution is as dangerous as the original prompt.
- Run `evals/run.py` as part of CI. The leakage test is the canary: if
  it ever reports a non-zero incident count, stop shipping.
- For regulated workloads, combine this with provider-side zero-retention
  agreements. Defence in depth.

## Known gaps, tracked

- No streaming support in the reverse pass yet (the current version
  buffers the full response).
- Detectors are language-sensitive; non-English prompts get lower recall.
- The plugin interface does not yet support async detectors.

## References

- L. Sweeney, "Simple Demographics Often Identify People Uniquely,"
  Carnegie Mellon University, 2000.
- Microsoft Presidio documentation.
- "Extracting Training Data from Large Language Models," Carlini et
  al., USENIX Security 2021.
