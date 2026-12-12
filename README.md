# Echo Check

Five sources saying the same thing are not five confirmations if four of them copied the first. Echo Check counts **independent origins**, not documents: it finds which sources republish, paraphrase or credit another, folds them into their origin, and only passes a set that still has enough roots.

It is the missing input check for any "several sources agree" design, such as a quorum oracle: agreement means little unless the sources could have disagreed.

## Mechanism

| Stage | Who may call | Stored consequence |
|---|---|---|
| `open_set` | anyone | subject, 3–5 sources on different domains, `min_roots` |
| `check_set` | anyone | one attempt: derivation edges, origin groups, root counts, receipt |
| `retire_set` | set owner | withdraws an unsettled set |
| `get_independence` | view | `passes`, classification, root counts, origin groups |

For every ordered pair the question is whether document B **derives from** document A. Edges come from two places:

1. **Copy detection (code).** B is linked to A when at least 30 percent of B's 5-word shingles also occur in A. Short documents are ignored, and the ratio is directional, so an excerpt points to the long text and not back.
2. **Attribution judgment (validators).** Paraphrase, rewording and credit leave no shared wording. Validators answer `DERIVES`, `INDEPENDENT` or `UNCLEAR` for each pair copy detection did not already settle.

An origin is a group of mutually derived documents that derives from nothing outside the group. A digest that cites two independent sources is not an origin; the two it cites are. Code computes two counts:

- `roots_max`: origins when only verified derivations count.
- `roots_min`: origins when every `UNCLEAR` pair is also counted as derivation.

`roots_min <= roots_max` always holds, because adding edges can never create an origin. Classification: `INDEPENDENT_ENOUGH` if `roots_min >= min_roots`, `INSUFFICIENT_ROOTS` if `roots_max < min_roots`, else `INCONCLUSIVE`. A definitive result seals the set. An inconclusive one can be retried, 3 attempts in total, then `EXHAUSTED`.

## Why GenLayer is necessary

Copying that preserves wording is a string problem and the contract solves it in code. Outlets that reword a press release, or a blog that says "according to the agency's report", share no text. Recognizing that dependence is a semantic judgment, which is what validators are for.

## Where consensus is used

- **Snapshot:** all sources are fetched under `strict_eq`, so every validator reasons over identical bytes.
- **Judgment:** one `prompt_comparative` round over only the pairs copy detection did not settle. The compared object is the pair `(roots_min, roots_max)`, not the pairwise labels, so validators may differ on a pair that does not move a root count and still agree on the outcome.
- **Result:** the agreed pairs are re-verified and the graph recomputed by code before anything is stored.

## Fail-closed rules

- A model cannot override copy detection. If the wording is shared, the edge exists whatever the model says.
- `DERIVES` needs a quote found, token-aligned, in the derived document. Anything else becomes `UNCLEAR`.
- Missing, duplicated, unrequested or malformed pairs become `UNCLEAR`, never `INDEPENDENT`. `UNCLEAR` lowers `roots_min`, so a failed extraction can block a pass but can never create one.
- If any source is unreachable the model is not called: the missing document could be a copy or an origin.
- Sources must be public HTTPS URLs on different domain families.
- Page text is passed as frozen, untrusted data; the model runs once with no tools.

## Files

```
contracts/echo_check.py   the contract
tests/                    direct-mode tests (23)
demo/                     four sources: an origin, a verbatim copy, a credited paraphrase, an independent survey
scripts/                  deploy.mjs, smoke.mjs (Studio Next)
deployment.json           filled in by the deploy and smoke scripts
```

## Reproduce locally

```bash
pip install -r requirements.txt
pytest -q
npm install
```

The tests cover validation, origin counting (DAG, chain, digest of two origins, mutual copies, cycles), a randomized check that adding edges never creates an origin, copy detection (verbatim, directional excerpt, boilerplate, short documents), the full check lifecycle, the rule that the model cannot override copy detection, unreachable sources, retries and exhaustion, and the evidence-binding rules (fabricated, wrong-document, partial-token, duplicate and malformed output, idempotent cleaning).

## Target network

GenLayer Studio Next · chain `61997` · RPC `https://studio-next.genlayer.com/api`

```bash
GENLAYER_PRIVATE_KEY=0x… npm run deploy
GENLAYER_PRIVATE_KEY=0x… DEMO_REPO=yourname/echo-check npm run smoke
```

## Limits and fixture honesty

Independence cannot be proven, only the absence of detectable dependence. Two outlets quoting the same private source without saying so, or silent plagiarism that rewrites everything, will pass. The 30 percent copy threshold is a heuristic: it can miss light reuse and can flag documents that share long boilerplate. The files in `demo/` are synthetic and owner-controlled, so their separate hosts prove retrieval plumbing, not independence. Pages must be stable between fetches, because the snapshot is compared byte for byte.
