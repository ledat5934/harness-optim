from scripts import prior_art_audit as AU
from scripts import prior_art_corpus as P

TASK = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron"


def _tsh(n=8):
    return {s: {"task-one"} for s in P.shingles(TASK, n)}


def test_audit_counts_ids_terms_shingles_and_provenance():
    chunks = [
        {"repo": "o/r", "sha": "s", "licence": "mit", "path": "a.py", "name": "f", "text": "x = 'task-one'"},
        {"repo": "o/r", "sha": "s", "licence": "mit", "path": "b.py", "name": "g", "text": "# tbench helper"},
        {"repo": "o/r", "sha": "s", "licence": "mit", "path": "c.py", "name": "h", "text": TASK},
        {"repo": "o/r", "sha": "", "licence": "mit", "path": "d.py", "name": "k", "text": "y = 2"},
    ]
    got = AU.audit(chunks, {"task-one"}, _tsh(), set(), 8)
    assert got["task_id"] == 1 and got["bench_term"] == 1 and got["no_provenance"] == 1
    assert got["shared>=1"] == 1 and got["shared>=3"] == 1
    assert got["max_shared_with_one_task"] == {8: 1}


def test_common_and_boilerplate_shingles_are_ignored():
    chunks = [{"repo": "o/r", "sha": "s", "licence": "mit", "path": "c.py", "name": "h", "text": TASK}]
    common = set(P.shingles(TASK, 8))
    assert AU.audit(chunks, set(), _tsh(), common, 8)["shared>=1"] == 0
    boiler = {s: {f"t{i}" for i in range(5)} for s in P.shingles(TASK, 8)}  # in 5 tasks: boilerplate
    assert AU.audit(chunks, set(), boiler, set(), 8)["shared>=1"] == 0


def test_secret_pattern():
    assert AU.SECRET.search("key = 'AKIA" + "A" * 16 + "'")
    assert not AU.SECRET.search("-----BEGIN RSA PRIVATE KEY-----\n# parse the header only")
