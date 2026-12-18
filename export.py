import os, csv

def unique_path(folder, name):
    os.makedirs(folder, exist_ok=True)
    base, ext = os.path.splitext(name); p = os.path.join(folder, name); i = 2
    while os.path.exists(p):  # nunca sobrescreve silenciosamente
        p = os.path.join(folder, f"{base}_v{i}{ext}"); i += 1
    return p

def _safe(s): return "".join(ch if ch.isalnum() else "_" for ch in s)

def rows_for(db, team):
    rounds = db.rounds(team["id"])
    return [[team["name"], team["number"], r["number"], r["started"], r["score"], r["official_time"],
             r["launch_time"], r["status"], r["notes"] or ""] for r in rounds]

HEAD = ["Equipe", "Número", "Rodada", "Data/Hora", "Pontuação", "Tempo oficial (s)",
        "Conclusão lançamentos (s)", "Situação", "Observações"]

def export_csv(db, team, folder):
    p = unique_path(folder, f"{_safe(team['name'])}_Relatorio_SONAR.csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(HEAD); w.writerows(rows_for(db, team))
    db.log("Exportação CSV", team["id"], p); return p

def export_xlsx(db, team, folder):
    from openpyxl import Workbook
    import analytics
    wb = Workbook(); ws = wb.active; ws.title = "Testes"
    ws.append(HEAD)
    for r in rows_for(db, team): ws.append(r)
    wm = wb.create_sheet("Missões")
    wm.append(["Rodada", "Data/Hora", "Código", "Missão", "Estado", "Pontos", "Máx.", "Critérios"])
    mrows = db.mission_rows(team["id"])
    for m in mrows: wm.append([m["number"], m["started"], m["code"], m["name"], m["state"], m["points"], m["max_points"], m["criteria"]])
    we = wb.create_sheet("Estatísticas")
    we.append(["Código", "Missão", "Tentativas", "Acertos", "Parciais", "Erros", "Não avaliadas", "Taxa (%)", "Média", "Melhor", "Pior"])
    for s in analytics.mission_stats([dict(m) for m in mrows]):
        we.append([s["code"], s["name"], s["tentativas"], s["acertos"], s["parciais"], s["erros"], s["nao_avaliadas"], s["taxa"], s["media"], s["melhor"], s["pior"]])
    wv = wb.create_sheet("Evolução"); wv.append(["Rodada", "Data/Hora", "Pontuação"])
    for r in db.rounds(team["id"]): wv.append([r["number"], r["started"], r["score"]])
    wt = wb.create_sheet("Equipes"); wt.append(["Nome", "Número", "Cadastro"]); wt.append([team["name"], team["number"], team["created"]])
    p = unique_path(folder, f"{_safe(team['name'])}_Relatorio_SONAR.xlsx"); wb.save(p)
    db.log("Exportação XLSX", team["id"], p); return p

def import_xlsx(path):
    """Lê XLSX externo: abas, cabeçalhos e linhas (conteúdo preservado em dict)."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}

def merge_xlsx(paths, out_folder, colmap=None):
    """Mescla planilhas em novo arquivo; originais intactos; coluna 'Origem'; duplicatas apenas sinalizadas."""
    from openpyxl import Workbook
    colmap = colmap or {}
    wb = Workbook(); ws = wb.active; ws.title = "Consolidado"
    header, seen, dups = None, set(), 0
    for p in paths:
        for sheet, rows in import_xlsx(p).items():
            if not rows: continue
            h = [colmap.get(str(c), c) for c in rows[0]]
            if header is None:
                header = h; ws.append(h + ["Origem", "Possível duplicata"])
            for r in rows[1:]:
                key = tuple(r); dup = key in seen; dups += dup; seen.add(key)
                ws.append(list(r) + [f"{os.path.basename(p)}:{sheet}", "sim" if dup else ""])
    out = unique_path(out_folder, "SONAR_Consolidado.xlsx"); wb.save(out); return out, dups
