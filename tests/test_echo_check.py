import random

import pytest

CONTRACT = "contracts/echo_check.py"
URLS = [
    "https://alpha.example.dev/report",
    "https://beta.example.net/story",
    "https://gamma.example.org/blog",
    "https://delta.example.io/lab",
]
SUBJECT = "Did the Marlow bridge close for structural repairs in March?"


def words(tag, n=60):
    return " ".join(f"{tag}{i}" for i in range(n))


def doc(tag):
    return f"Report {tag}. " + words(tag)


def open_s(contract, sid="marlow-bridge", urls=None, k=3, subject=SUBJECT):
    return contract.open_set(sid, subject, URLS if urls is None else urls, k)


def fetched(contents, available=None):
    available = available or [True] * len(contents)
    return [
        {"source_index": i, "url": URLS[i], "host": URLS[i].split("/")[2], "available": ok,
         "content": c if ok else "", "sha256": ("%064x" % (i + 1)) if ok else ""}
        for i, (c, ok) in enumerate(zip(contents, available))
    ]


INDEPENDENT = [doc("a"), doc("b"), doc("c"), doc("d")]


def entry(d, o, relation, quote=""):
    return {"derived": d, "origin": o, "relation": relation, "quote": quote}


def script(contract, monkeypatch, contents, *judgements, available=None, record=None):
    """judgements: dicts {(derived, origin): relation}; unlisted pairs are INDEPENDENT."""
    queue = list(judgements)
    monkeypatch.setattr(contract, "_snapshot", lambda s: fetched(contents, available))

    def judge(s, f, pairs, copy_edges):
        if record is not None:
            record.append(list(pairs))
        spec = queue.pop(0)
        out = []
        for d, o in pairs:
            rel = spec.get((d, o), "INDEPENDENT")
            out.append(entry(d, o, rel, "quote that is long enough" if rel == "DERIVES" else ""))
        return out

    monkeypatch.setattr(contract, "_judge", judge)


# ----------------------------------------------------------------- opening


def test_open_and_duplicate_rejected(direct_deploy):
    contract = direct_deploy(CONTRACT)
    assert open_s(contract) == "marlow-bridge"
    assert contract.list_sets() == ["marlow-bridge"]
    with pytest.raises(Exception):
        open_s(contract)


def test_validation(direct_deploy):
    contract = direct_deploy(CONTRACT)
    with pytest.raises(Exception):
        open_s(contract, "two-sources", URLS[:2], 2)
    with pytest.raises(Exception):
        open_s(contract, "six-sources", [f"https://s{i}.site{i}.io/x" for i in range(6)], 3)
    for k in (1, 5, True):
        with pytest.raises(Exception):
            open_s(contract, "bad-k", URLS, k)
    with pytest.raises(Exception):
        open_s(contract, "plain-http", ["http://alpha.example.dev/x"] + URLS[1:], 2)
    with pytest.raises(Exception):
        open_s(contract, "same-family", ["https://a.example.com/x", "https://b.example.com/y", URLS[2]], 2)
    with pytest.raises(Exception):
        open_s(contract, "short-subject", URLS, 2, "too short")


# ------------------------------------------------------------ origins graph


def origins(contract, count, edges):
    return contract._origins(count, set(edges))


def test_origins_dag_digest_and_chain(direct_deploy):
    contract = direct_deploy(CONTRACT)
    assert origins(contract, 4, []) == [[0], [1], [2], [3]]
    assert origins(contract, 3, [(1, 0), (2, 0)]) == [[0]]  # two outlets, one origin
    assert origins(contract, 3, [(2, 1), (1, 0)]) == [[0]]  # chain
    # A digest of two independent origins is not an origin; the two it cites are.
    assert origins(contract, 3, [(1, 0), (1, 2)]) == [[0], [2]]
    assert origins(contract, 5, [(1, 0), (2, 0), (4, 3)]) == [[0], [3]]


def test_origins_mutual_copies_form_one_origin_group(direct_deploy):
    contract = direct_deploy(CONTRACT)
    assert origins(contract, 3, [(0, 1), (1, 0)]) == [[0, 1], [2]]
    assert origins(contract, 3, [(0, 1), (1, 0), (2, 0)]) == [[0, 1]]
    # A cycle that also derives from a third document is not an origin group.
    assert origins(contract, 3, [(0, 1), (1, 0), (1, 2)]) == [[2]]


def test_adding_edges_never_creates_origins(direct_deploy):
    """Why roots_min <= roots_max: the pessimistic graph only adds edges."""
    contract = direct_deploy(CONTRACT)
    rng = random.Random(7)
    pairs = [(i, j) for i in range(5) for j in range(5) if i != j]
    for _ in range(400):
        base = {p for p in pairs if rng.random() < 0.2}
        extra = base | {p for p in pairs if rng.random() < 0.2}
        assert len(origins(contract, 5, extra)) <= len(origins(contract, 5, base))
        assert len(origins(contract, 5, base)) >= 1  # a finite graph always has an origin


def test_graph_counts_and_classification(direct_deploy):
    contract = direct_deploy(CONTRACT)
    copy = [{"derived": 1, "origin": 0, "basis": "COPY", "percent": 90, "quote": ""}]
    entries = [entry(2, 0, "DERIVES", "q"), entry(3, 0, "UNCLEAR")]
    g = contract._graph(4, copy, entries)
    assert g["roots_max"] == 2 and g["roots_min"] == 1  # {0} and {3}; unclear folds 3 into 0
    assert contract._classify(2, 1, 2) == "INCONCLUSIVE"
    assert contract._classify(3, 1, 2) == "INSUFFICIENT_ROOTS"
    assert contract._classify(2, 2, 2) == "INDEPENDENT_ENOUGH"


# --------------------------------------------------------- copy detection


def test_verbatim_copy_is_detected_and_directional(direct_deploy):
    contract = direct_deploy(CONTRACT)
    base = doc("a")
    edges = contract._copy_edges(fetched([base, base, doc("c")]))
    assert {(e["derived"], e["origin"]) for e in edges} == {(0, 1), (1, 0)}  # identical -> mutual
    excerpt = " ".join(base.split()[:45])  # 45 words fully inside the long document
    edges = contract._copy_edges(fetched([base + " " + words("x", 80), excerpt, doc("c")]))
    assert {(e["derived"], e["origin"]) for e in edges} == {(1, 0)}  # the excerpt copies, not the reverse
    assert edges[0]["percent"] == 100


def test_boilerplate_and_short_documents_do_not_trigger(direct_deploy):
    contract = direct_deploy(CONTRACT)
    boiler = "terms and conditions apply to all readers of this site"
    a = doc("a") + " " + boiler
    b = doc("b") + " " + boiler
    assert contract._copy_edges(fetched([a, b, doc("c")])) == []
    short = "x1 x2 x3 x4 x5 x6 x7 x8 x9 x10 " * 2  # under the minimum shingle count
    assert contract._copy_edges(fetched([short, short, doc("c")])) == []
    partial = doc("a") + " " + words("p", 15)
    mostly_new = words("q", 50) + " " + " ".join(doc("a").split()[:14])
    assert contract._copy_edges(fetched([partial, mostly_new, doc("c")])) == []


# ------------------------------------------------------------------- checks


def test_independent_sources_seal_a_pass(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract)
    script(contract, monkeypatch, INDEPENDENT, {})
    result = contract.check_set("marlow-bridge")
    assert result["state"] == "SEALED" and result["attempt"]["classification"] == "INDEPENDENT_ENOUGH"
    view = contract.get_independence("marlow-bridge")
    assert view["passes"] and view["sealed"] and view["roots_min"] == view["roots_max"] == 4 and len(view["receipt"]) == 64
    with pytest.raises(Exception):
        contract.check_set("marlow-bridge")


def test_echo_chamber_fails_on_roots_not_on_source_count(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract)
    contents = [doc("a"), doc("a"), doc("c"), doc("d")]  # source 1 is a verbatim copy of source 0
    record = []
    script(contract, monkeypatch, contents, {(2, 0): "DERIVES"}, record=record)
    result = contract.check_set("marlow-bridge")
    attempt = result["attempt"]
    assert attempt["classification"] == "INSUFFICIENT_ROOTS" and result["state"] == "SEALED"
    assert attempt["roots_max"] == 2 and attempt["roots_min"] == 2
    assert {(e["derived"], e["origin"], e["basis"]) for e in attempt["edges"] if e["basis"] != "UNCLEAR"} >= {(0, 1, "COPY"), (1, 0, "COPY"), (2, 0, "MODEL")}
    # Pairs already settled by copy detection are not put to the model.
    assert (0, 1) not in record[0] and (1, 0) not in record[0] and (2, 0) in record[0]
    assert contract.get_independence("marlow-bridge")["passes"] is False


def test_model_cannot_override_copy_detection(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract, k=3)
    script(contract, monkeypatch, [doc("a"), doc("a"), doc("c"), doc("d")], {})  # model says all INDEPENDENT
    attempt = contract.check_set("marlow-bridge")["attempt"]
    assert attempt["roots_max"] == 3 and attempt["classification"] == "INDEPENDENT_ENOUGH"
    open_s(contract, "strict-bridge", k=4)
    script(contract, monkeypatch, [doc("a"), doc("a"), doc("c"), doc("d")], {})
    assert contract.check_set("strict-bridge")["attempt"]["classification"] == "INSUFFICIENT_ROOTS"


def test_unclear_pairs_block_a_pass_and_retry_can_settle(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract, k=4)
    script(contract, monkeypatch, INDEPENDENT, {(1, 0): "UNCLEAR"}, {})
    first = contract.check_set("marlow-bridge")
    assert first["state"] == "OPEN" and first["attempt"]["classification"] == "INCONCLUSIVE"
    assert first["attempt"]["roots_min"] == 3 and first["attempt"]["roots_max"] == 4
    assert contract.get_independence("marlow-bridge")["passes"] is False
    second = contract.check_set("marlow-bridge")
    assert second["state"] == "SEALED" and second["attempt"]["classification"] == "INDEPENDENT_ENOUGH"


def test_exhausted_after_three_inconclusive_attempts(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract, k=4)
    unclear = {(1, 0): "UNCLEAR"}
    script(contract, monkeypatch, INDEPENDENT, unclear, unclear, unclear)
    for _ in range(3):
        contract.check_set("marlow-bridge")
    assert contract.get_set("marlow-bridge")["state"] == "EXHAUSTED"
    with pytest.raises(Exception):
        contract.check_set("marlow-bridge")


def test_unavailable_source_skips_model_and_allows_retry(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract)
    monkeypatch.setattr(contract, "_snapshot", lambda s: fetched(INDEPENDENT, [True, True, False, True]))
    monkeypatch.setattr(contract, "_judge", lambda *a: (_ for _ in ()).throw(AssertionError("model must not run")))
    first = contract.check_set("marlow-bridge")
    assert first["attempt"]["classification"] == "SOURCE_UNAVAILABLE" and first["state"] == "OPEN"
    script(contract, monkeypatch, INDEPENDENT, {})
    assert contract.check_set("marlow-bridge")["state"] == "SEALED"


def test_all_pairs_covered_by_copy_detection_needs_no_model(direct_deploy, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract, urls=URLS[:3], k=2)
    same = doc("a")
    monkeypatch.setattr(contract, "_snapshot", lambda s: fetched([same, same, same]))
    monkeypatch.setattr(contract, "_judge", lambda *a: (_ for _ in ()).throw(AssertionError("model must not run")))
    attempt = contract.check_set("marlow-bridge")["attempt"]
    assert attempt["roots_max"] == 1 and attempt["classification"] == "INSUFFICIENT_ROOTS"


def test_retire_rules(direct_vm, direct_deploy, direct_alice, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract)
    owner = direct_vm.sender
    direct_vm.sender = direct_alice
    with pytest.raises(Exception):
        contract.retire_set("marlow-bridge")
    direct_vm.sender = owner
    assert contract.retire_set("marlow-bridge") == "RETIRED"
    script(contract, monkeypatch, INDEPENDENT, {})
    with pytest.raises(Exception):
        contract.check_set("marlow-bridge")


def test_anyone_can_check_and_unchecked_view(direct_vm, direct_deploy, direct_alice, monkeypatch):
    contract = direct_deploy(CONTRACT)
    open_s(contract)
    view = contract.get_independence("marlow-bridge")
    assert view["classification"] == "UNCHECKED" and view["passes"] is False
    direct_vm.sender = direct_alice
    script(contract, monkeypatch, INDEPENDENT, {})
    assert contract.check_set("marlow-bridge")["state"] == "SEALED"
    with pytest.raises(Exception):
        contract.get_independence("missing-one")


# ---------------------------------------------- evidence binding (_clean)

PAIRS = [(1, 0), (2, 0)]


def clean(contract, raw, available=(True, True, True)):
    contents = [doc("a"), "Outlet one wrote that according to Report a the bridge was closed. " + words("b", 40), doc("c")]
    return contract._clean(raw, fetched(contents, list(available)), PAIRS)


def test_derives_needs_a_quote_from_the_derived_document(direct_deploy):
    contract = direct_deploy(CONTRACT)
    raw = '```json\n{"pairs":[{"derived":1,"origin":0,"relation":"derives","quote":"according to REPORT a the bridge was closed"},{"derived":2,"origin":0,"relation":"INDEPENDENT"}]}\n```'
    got = clean(contract, raw)
    assert got[0]["relation"] == "DERIVES" and got[1]["relation"] == "INDEPENDENT"


def test_bad_claims_degrade_to_unclear_not_independent(direct_deploy):
    contract = direct_deploy(CONTRACT)
    cases = [
        entry(1, 0, "DERIVES", "a quote nobody wrote anywhere"),  # fabricated
        entry(1, 0, "DERIVES", "Report a0 a1 a2 a3 a4 a5 a6 a7"),  # exists only in the origin
        entry(1, 0, "DERIVES", "ccording to Report a the bridge"),  # partial token
        entry(1, 0, "DERIVES", "short"),
        entry(1, 0, "DERIVES", ""),
        entry(1, 0, "SOMETIMES", "according to Report a the bridge was closed"),
    ]
    for bad in cases:
        assert clean(contract, {"pairs": [bad]})[0]["relation"] == "UNCLEAR"


def test_duplicates_unrequested_pairs_and_bool_indexes(direct_deploy):
    contract = direct_deploy(CONTRACT)
    good = entry(1, 0, "INDEPENDENT")
    got = clean(contract, {"pairs": [good, dict(good), entry(0, 1, "INDEPENDENT"), entry(True, 0, "INDEPENDENT")]})
    assert [e["relation"] for e in got] == ["UNCLEAR", "UNCLEAR"] and len(got) == 2


def test_malformed_output_never_produces_a_pass(direct_deploy):
    contract = direct_deploy(CONTRACT)
    for raw in ("no json", "{broken", "", None, [1], {"pairs": "x"}, {"pairs": [1, None, "a"]}):
        got = clean(contract, raw)
        assert {e["relation"] for e in got} == {"UNCLEAR"}
        g = contract._graph(3, [], got)
        assert g["roots_min"] < 3 and contract._classify(3, g["roots_min"], g["roots_max"]) != "INDEPENDENT_ENOUGH"


def test_unavailable_derived_document_cannot_support_a_claim(direct_deploy):
    contract = direct_deploy(CONTRACT)
    raw = {"pairs": [entry(1, 0, "DERIVES", "according to Report a the bridge was closed")]}
    assert clean(contract, raw, (True, False, True))[0]["relation"] == "UNCLEAR"


def test_clean_is_idempotent(direct_deploy):
    contract = direct_deploy(CONTRACT)
    raw = {"pairs": [entry(1, 0, "DERIVES", "according to Report a the bridge was closed"), entry(2, 0, "INDEPENDENT")]}
    once = clean(contract, raw)
    assert clean(contract, {"pairs": once}) == once
