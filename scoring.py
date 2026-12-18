def mission_max(m):
    return sum(c["points"] for c in m["criteria"])

def evaluate(cfg, selections):
    """selections: {code: {"evaluated": bool, "selected": [criterion ids]}}.
    Missão não avaliada nunca vira erro."""
    out, total = [], 0
    for m in cfg["missions"]:
        s = selections.get(m["code"], {})
        mx = mission_max(m)
        if not s.get("evaluated"):
            out.append(dict(code=m["code"], name=m["name"], state="não avaliada", points=0, max=mx, selected=[]))
            continue
        sel = [c["id"] for c in m["criteria"] if c["id"] in s.get("selected", [])]
        pts = sum(c["points"] for c in m["criteria"] if c["id"] in sel)
        state = "concluída" if pts == mx and mx > 0 else ("parcial" if pts > 0 else "não concluída")
        total += pts
        out.append(dict(code=m["code"], name=m["name"], state=state, points=pts, max=mx, selected=sel))
    return total, out
