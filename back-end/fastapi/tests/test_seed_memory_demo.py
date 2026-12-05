from app.seed_memory_demo import ACTIVITY_SEEDS, DEMO_LINKS, DEMO_MARKER, DEMO_NODES, SESSION_PATTERNS


def test_demo_hierarchy_has_unique_keys_and_valid_parents():
    keys = [node[0] for node in DEMO_NODES]
    assert len(keys) == len(set(keys))
    known = set(keys)
    assert all(node[4] is None or node[4] in known for node in DEMO_NODES)
    assert sum(node[1] == "life_area" for node in DEMO_NODES) >= 4
    assert sum(node[1] == "subject" for node in DEMO_NODES) >= 5


def test_activities_have_valid_subjects_and_categories():
    known = {node[0] for node in DEMO_NODES}
    assert len(ACTIVITY_SEEDS) >= 15
    assert all(item[2] in known for item in ACTIVITY_SEEDS)
    assert all(item[3] for item in ACTIVITY_SEEDS)


def test_demo_cross_links_reference_known_nodes():
    known = {node[0] for node in DEMO_NODES} | {item[0] for item in ACTIVITY_SEEDS}
    assert all(source in known and target in known for source, target, _kind in DEMO_LINKS)
    assert any(kind not in {"part of", "contains"} for _source, _target, kind in DEMO_LINKS)


def test_demo_contains_year_of_session_patterns():
    assert DEMO_MARKER.startswith("perosna-")
    assert len(SESSION_PATTERNS) >= 15
    assert sum(pattern[1] for pattern in SESSION_PATTERNS) >= 150
    assert all(pattern[2] > 0 for pattern in SESSION_PATTERNS)
