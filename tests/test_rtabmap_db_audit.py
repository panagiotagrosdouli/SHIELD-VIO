import sqlite3

from scripts.audit_rtabmap_db import audit


def test_global_closure_counts_unique_constraints(tmp_path):
    p=tmp_path/"map.db"
    with sqlite3.connect(p) as c:
        c.executescript("CREATE TABLE Node(id INTEGER); INSERT INTO Node VALUES(1),(2),(3);"
                        "CREATE TABLE Link(from_id INTEGER,to_id INTEGER,type INTEGER);"
                        "INSERT INTO Link VALUES(1,2,0),(1,3,1),(3,1,1),(2,3,2),(4,1,1);")
    result=audit(p)
    assert result["stored_nodes"]==3
    assert result["unique_constraints"]["global"]==1
    assert result["global_loop_observed"]
    assert result["database_integrity_ok"]
