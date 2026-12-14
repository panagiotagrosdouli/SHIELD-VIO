"""Offline RTAB-Map SQLite integrity and actual persisted closure-constraint audit."""
import argparse
import json
from pathlib import Path
import sqlite3


def audit(path):
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        nodes = db.execute("SELECT COUNT(*) FROM Node").fetchone()[0]
        # RTAB-Map Link::Type: 0 neighbor, 1 global, 2 local spatial, 3 local temporal.
        pairs = db.execute("SELECT DISTINCT min(from_id,to_id),max(from_id,to_id),type "
                           "FROM Link WHERE from_id<>to_id AND from_id>0 AND to_id>0").fetchall()
        ids = {x[0] for x in db.execute("SELECT id FROM Node")}
        counts = {k:sum(t==v and a in ids and b in ids for a,b,t in pairs)
                  for k,v in (("neighbor",0),("global",1),("local_spatial",2),("local_temporal",3))}
    return {"database_integrity_ok":integrity==[("ok",)],"stored_nodes":nodes,
            "unique_constraints":counts,
            "global_loop_observed":counts["global"]>0,
            "accuracy_validated":False,"confirmatory":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--require-global-loop",action="store_true")
    a=p.parse_args()
    result=audit(a.database)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    if not result["database_integrity_ok"] or (a.require_global_loop and not result["global_loop_observed"]):
        raise SystemExit(1)


if __name__=="__main__":
    main()
