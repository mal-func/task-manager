from app.seed_memory_demo import DEMO_LINKS, DEMO_MARKER, DEMO_NODES, DEMO_SESSIONS


def test_demo_graph_has_unique_node_keys_and_valid_parents():
    keys = [node[0] for node in DEMO_NODES]
    assert len(keys) == len(set(keys))
    known = set(keys)
    assert all(node[4] is None or node[4] in known for node in DEMO_NODES)
    assert sum(node[1] == "life_area" for node in DEMO_NODES) >= 4


def test_demo_cross_links_reference_known_nodes():
    known = {node[0] for node in DEMO_NODES}
    assert all(source in known and target in known for source, target, _kind in DEMO_LINKS)
    assert any(kind not in {"part of", "contains"} for _source, _target, kind in DEMO_LINKS)


def test_demo_dataset_is_marked_and_has_resume_context():
    assert DEMO_MARKER.startswith("perosna-")
    assert len(DEMO_SESSIONS) >= 4
    assert all(context and next_step for _key, _title, context, next_step in DEMO_SESSIONS)
