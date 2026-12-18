import statistics as st

MIN_DATA = 3

def score_stats(scores):
    if not scores:
        return None
    n = len(scores); mean = sum(scores) / n
    sd = st.stdev(scores) if n > 1 else 0.0
    return dict(n=n, mean=mean, best=max(scores), worst=min(scores), range=max(scores) - min(scores),
                stdev=sd, cv=(sd / mean * 100 if mean else None), enough=n >= MIN_DATA,
                last_vs_prev=(scores[-1] - scores[-2]) if n > 1 else None)

def mission_stats(rows):
    """rows: dicts com code,name,state,points. Taxa = concluídas / (concluídas+parciais+não concluídas)."""
    by = {}
    for r in rows:
        by.setdefault(r["code"], []).append(r)
    out = []
    for code, rs in by.items():
        c = lambda s: sum(1 for r in rs if r["state"] == s)
        ok, part, fail, na = c("concluída"), c("parcial"), c("não concluída"), c("não avaliada")
        valid = ok + part + fail
        pts = [r["points"] for r in rs if r["state"] != "não avaliada"]
        out.append(dict(code=code, name=rs[0]["name"], tentativas=len(rs), acertos=ok, parciais=part, erros=fail,
                        nao_avaliadas=na, taxa=(ok / valid * 100 if valid else None),
                        media=(sum(pts) / len(pts) if pts else None), melhor=max(pts) if pts else None,
                        pior=min(pts) if pts else None, enough=valid >= MIN_DATA))
    return sorted(out, key=lambda m: (m["taxa"] is None, m["taxa"] or 0))

def notes(scores, missions):
    """Observações baseadas apenas nos dados; sem inventar causas."""
    n = []
    if len(scores) < MIN_DATA:
        n.append(f"Poucas rodadas ({len(scores)}) para conclusões confiáveis.")
    for m in missions:
        if not m["enough"]:
            n.append(f"{m['code']}: dados insuficientes ({m['acertos']+m['parciais']+m['erros']} avaliações).")
        elif m["taxa"] is not None and m["taxa"] < 50:
            n.append(f"{m['code']}: baixa taxa de sucesso ({m['taxa']:.0f}%).")
    s = score_stats(scores)
    if s and s["enough"] and s["cv"] and s["cv"] > 20:
        n.append(f"Pontuação com variação alta (CV {s['cv']:.0f}%).")
    return n

def outliers(scores, k=2.0):
    if len(scores) < 5: return []
    m, sd = st.mean(scores), st.stdev(scores)
    return [i for i, x in enumerate(scores) if sd and abs(x - m) > k * sd]

def loss_analysis(best_round, cur_round):
    """Diferença por missão entre rodada de referência e rodada atual (dicts code->points)."""
    return {c: best_round.get(c, 0) - cur_round.get(c, 0) for c in set(best_round) | set(cur_round)}
