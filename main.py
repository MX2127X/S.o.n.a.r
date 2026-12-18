import os, json
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.checkbox import CheckBox
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.metrics import dp

from sonar_db import DB
import scoring, analytics
from timer import RoundTimer, fmt
import export

THEMES = {"escuro": ((0.07, 0.09, 0.13, 1), (1, 1, 1, 1)), "claro": ((0.96, 0.96, 0.98, 1), (0, 0, 0, 1))}
ACCENT = (0.1, 0.55, 0.85, 1)

def btn(text, cb, h=48):
    b = Button(text=text, size_hint_y=None, height=dp(h), background_normal="", background_color=ACCENT)
    b.bind(on_release=lambda *_: cb()); return b

def lab(text, h=None, **kw):
    l = Label(text=text, **kw)
    if h: l.size_hint_y = None; l.height = dp(h)
    l.bind(size=lambda i, s: setattr(i, "text_size", (s[0], None)))
    return l

def scroll(content):
    sv = ScrollView(); content.size_hint_y = None
    content.bind(minimum_height=content.setter("height")); sv.add_widget(content); return sv

def msg(title, text):
    Popup(title=title, content=lab(text), size_hint=(.9, .5)).open()

def confirm(text, yes):
    box = BoxLayout(orientation="vertical", spacing=8, padding=8)
    box.add_widget(lab(text))
    row = BoxLayout(size_hint_y=None, height=dp(48), spacing=8)
    p = Popup(title="Confirmação", content=box, size_hint=(.9, .4))
    row.add_widget(btn("Cancelar", p.dismiss)); row.add_widget(btn("Confirmar", lambda: (p.dismiss(), yes())))
    box.add_widget(row); p.open()

class Base(Screen):
    def on_pre_enter(self, *a):
        self.clear_widgets(); self.root_box = BoxLayout(orientation="vertical", padding=8, spacing=6)
        self.add_widget(self.root_box); self.build(self.root_box)
    def build(self, box): pass

class TeamsScreen(Base):
    def build(self, box):
        app = App.get_running_app(); db = app.db
        box.add_widget(lab("EQUIPES", 30, bold=True))
        self.name = TextInput(hint_text="Nome da equipe", multiline=False, size_hint_y=None, height=dp(44))
        self.num = TextInput(hint_text="Número de identificação", multiline=False, size_hint_y=None, height=dp(44))
        box.add_widget(self.name); box.add_widget(self.num)
        box.add_widget(btn("Cadastrar equipe", self.add))
        g = GridLayout(cols=1, spacing=6, size_hint_y=None)
        for t in db.teams():
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=4)
            sel = "✔ " if t["id"] == app.team_id else ""
            row.add_widget(btn(f"{sel}{t['name']} (#{t['number']})", lambda t=t: self.select(t["id"])))
            row.add_widget(btn("Excluir", lambda t=t: confirm(f"Excluir {t['name']} e todo o histórico?", lambda: self.delete(t["id"]))))
            g.add_widget(row)
        box.add_widget(scroll(g))
    def add(self):
        if not self.name.text.strip(): return msg("Aviso", "Informe o nome.")
        tid = App.get_running_app().db.add_team(self.name.text.strip(), self.num.text.strip())
        App.get_running_app().select_team(tid); self.on_pre_enter()
    def select(self, tid): App.get_running_app().select_team(tid); self.on_pre_enter()
    def delete(self, tid):
        app = App.get_running_app(); app.db.delete_team(tid)
        if app.team_id == tid: app.team_id = None
        self.on_pre_enter()

class RoundScreen(Base):
    timer = None; round_id = None; ev = None
    def build(self, box):
        app = App.get_running_app()
        if not app.team_id: return box.add_widget(lab("Cadastre/selecione uma equipe primeiro."))
        team = app.db.q("SELECT * FROM teams WHERE id=?", (app.team_id,))[0]
        box.add_widget(lab(f"{team['name']} — #{team['number']}", 30, bold=True))
        self.clock = Label(text=fmt(app.duration), font_size=dp(64), size_hint_y=None, height=dp(120)); box.add_widget(self.clock)
        self.info = lab("Pronto.", 30); box.add_widget(self.info)
        self.b_start = btn("INICIAR RODADA", self.start, 64); box.add_widget(self.b_start)
        self.b_fin = btn("FINALIZAR LANÇAMENTOS", self.finish_launches, 64); self.b_fin.disabled = True; box.add_widget(self.b_fin)
        pend = app.db.pending_round(app.team_id)
        if pend and not self.timer:
            box.add_widget(btn("Recuperar rodada interrompida (avaliar)", lambda: self.recover(pend)))
    def start(self):
        app = App.get_running_app()
        if self.timer and self.timer.running: return  # sem reinício acidental
        rules = app.db.rules()
        self.round_id = app.db.start_round(app.team_id, rules["id"])
        self.timer = RoundTimer(app.duration); self.timer.start()
        self.b_start.disabled = True; self.b_fin.disabled = False; self.info.text = "Rodada em andamento..."
        self.ev = Clock.schedule_interval(self.tick, 0.1)
    def tick(self, dt):
        self.clock.text = fmt(self.timer.remaining())
        if self.timer.check_end(): self.end()
    def finish_launches(self):
        if self.timer.finish_launches():
            App.get_running_app().db.save_round_state(self.round_id, launch_time=round(self.timer.launch_time, 2))
            self.info.text = f"Lançamentos finalizados em {fmt(self.timer.launch_time)}"; self.b_fin.disabled = True
    def end(self):
        if self.ev: self.ev.cancel()
        db = App.get_running_app().db
        if self.timer.launch_time is None: self.info.text = "Tempo esgotado: lançamentos NÃO concluídos"
        db.save_round_state(self.round_id, official_time=self.timer.duration)
        self.open_eval(self.round_id)
    def recover(self, pend):
        self.round_id = pend["id"]; self.open_eval(pend["id"])
    def open_eval(self, rid):
        app = App.get_running_app(); db = app.db
        cfg = json.loads(db.rules(db.q("SELECT rules_id FROM rounds WHERE id=?", (rid,))[0][0])["config"])
        sel = {}; total = Label(text="Total: 0", size_hint_y=None, height=dp(40), font_size=dp(22))
        def recalc(*_):
            t, _r = scoring.evaluate(cfg, sel); total.text = f"Total: {t}"
        g = GridLayout(cols=1, spacing=4, size_hint_y=None)
        for m in cfg["missions"]:
            s = sel.setdefault(m["code"], {"evaluated": False, "selected": []})
            g.add_widget(lab(f"[b]{m['code']} — {m['name']}[/b] (máx {scoring.mission_max(m)})", 30, markup=True))
            r = BoxLayout(size_hint_y=None, height=dp(36)); cb = CheckBox(size_hint_x=None, width=dp(40))
            cb.bind(active=lambda i, v, s=s: (s.__setitem__("evaluated", v), recalc())); r.add_widget(cb); r.add_widget(lab("Missão avaliada")); g.add_widget(r)
            for c in m["criteria"]:
                r = BoxLayout(size_hint_y=None, height=dp(36)); cb = CheckBox(size_hint_x=None, width=dp(40))
                def f(i, v, s=s, c=c):
                    (s["selected"].append(c["id"]) if v and c["id"] not in s["selected"] else None)
                    if not v and c["id"] in s["selected"]: s["selected"].remove(c["id"])
                    if v: s["evaluated"] = True
                    recalc()
                cb.bind(active=f); r.add_widget(cb); r.add_widget(lab(f"{c['label']} (+{c['points']})")); g.add_widget(r)
        box = BoxLayout(orientation="vertical", spacing=4); box.add_widget(total); box.add_widget(scroll(g))
        notes = TextInput(hint_text="Observações", size_hint_y=None, height=dp(44)); box.add_widget(notes)
        p = Popup(title="Avaliação das missões", content=box, size_hint=(1, 1), auto_dismiss=False)
        def done():
            score, res = scoring.evaluate(cfg, sel)
            if db.finish_round(rid, score, res, notes.text):
                p.dismiss(); msg("Salvo", f"Rodada salva. Pontuação: {score}")
            self.timer = None; self.b_start.disabled = False; self.b_fin.disabled = True; self.clock.text = fmt(app.duration)
        box.add_widget(btn("CONCLUIR AVALIAÇÃO", done, 56)); p.open()

class StatsScreen(Base):
    def build(self, box):
        app = App.get_running_app(); db = app.db
        box.add_widget(lab("ESTATÍSTICAS", 30, bold=True))
        if not app.team_id: return box.add_widget(lab("Selecione uma equipe."))
        scores = [r["score"] for r in db.rounds(app.team_id)]
        s = analytics.score_stats(scores)
        if not s: return box.add_widget(lab("Sem dados suficientes."))
        txt = [f"Rodadas: {s['n']}  Média: {s['mean']:.1f}  Melhor: {s['best']}  Pior: {s['worst']}",
               f"Amplitude: {s['range']}  Desvio: {s['stdev']:.1f}  CV: " + (f"{s['cv']:.0f}%" if s['cv'] is not None else "—"), ""]
        ms = analytics.mission_stats([dict(r) for r in db.mission_rows(app.team_id)])
        for m in ms:
            txt.append(f"{m['code']} {m['name']}: acertos {m['acertos']}, parciais {m['parciais']}, erros {m['erros']}, não aval. {m['nao_avaliadas']}, taxa " +
                       (f"{m['taxa']:.0f}%" if m['taxa'] is not None else "—") + ("" if m["enough"] else " [dados insuficientes]"))
        txt += [""] + analytics.notes(scores, ms)
        box.add_widget(scroll(lab("\n".join(txt), 600, valign="top")))
        for f, n in ((export.export_xlsx, "XLSX"), (export.export_csv, "CSV")):
            box.add_widget(btn(f"Exportar {n}", lambda f=f: self.exp(f)))
    def exp(self, f):
        app = App.get_running_app(); team = app.db.q("SELECT * FROM teams WHERE id=?", (app.team_id,))[0]
        try: msg("Exportado", f(app.db, team, app.export_dir))
        except Exception as e: msg("Erro", str(e))

class ToolsScreen(Base):
    def build(self, box):
        app = App.get_running_app()
        box.add_widget(lab("ANÁLISES / MESCLAGEM", 30, bold=True))
        self.path = TextInput(hint_text="Caminho(s) XLSX separados por ;", multiline=False, size_hint_y=None, height=dp(44)); box.add_widget(self.path)
        box.add_widget(btn("Analisar XLSX (Central de Análises)", self.analyze))
        box.add_widget(btn("Mesclar planilhas (gera novo arquivo)", self.merge))
        box.add_widget(btn("Backup do banco de dados", lambda: msg("Backup", app.db.backup(app.export_dir))))
        box.add_widget(lab("Análises salvas:", 30)); g = GridLayout(cols=1, size_hint_y=None, spacing=4)
        for a in app.db.q("SELECT * FROM analyses ORDER BY analyzed DESC"):
            g.add_widget(btn(f"{a['filename']} — {a['analyzed'][:16]}", lambda a=a: msg(a["filename"], a["indicators"] or ""), 40))
        box.add_widget(scroll(g))
    def analyze(self):
        app = App.get_running_app()
        try:
            p = self.path.text.split(";")[0].strip(); data = export.import_xlsx(p)
            scores = []
            for rows in data.values():
                if not rows: continue
                h = [str(c).lower() if c else "" for c in rows[0]]
                idx = next((i for i, c in enumerate(h) if "pontua" in c or "total" in c or "score" in c), None)
                if idx is not None: scores += [r[idx] for r in rows[1:] if isinstance(r[idx], (int, float))]
            s = analytics.score_stats(scores)
            ind = "Sem coluna de pontuação reconhecida." if not s else \
                f"Rodadas: {s['n']}\nMédia: {s['mean']:.1f}\nMelhor: {s['best']}\nPior: {s['worst']}\nDesvio: {s['stdev']:.1f}" + ("" if s["enough"] else "\n(dados insuficientes)")
            import uuid; from sonar_db import now
            app.db.x("INSERT INTO analyses VALUES(?,?,?,?,?,?,?,?,?)", (uuid.uuid4().hex, os.path.basename(p), "", now(), now(), json.dumps(data, default=str), ind, "{}", None))
            app.db.log("Importação/Análise", file=p); msg("Análise salva", ind); self.on_pre_enter()
        except Exception as e: msg("Erro", str(e))
    def merge(self):
        app = App.get_running_app()
        try:
            out, d = export.merge_xlsx([x.strip() for x in self.path.text.split(";") if x.strip()], app.export_dir)
            app.db.log("Mesclagem", file=out); msg("Mesclagem", f"{out}\nPossíveis duplicatas sinalizadas: {d}")
        except Exception as e: msg("Erro", str(e))

class HistoryScreen(Base):
    def build(self, box):
        box.add_widget(lab("HISTÓRICO", 30, bold=True)); g = GridLayout(cols=1, size_hint_y=None, spacing=2)
        for h in App.get_running_app().db.q("SELECT * FROM history ORDER BY id DESC LIMIT 200"):
            g.add_widget(lab(f"{h['ts'][:19]}  {h['op']}  {h['result']}", 28))
        box.add_widget(scroll(g))

class SettingsScreen(Base):
    def build(self, box):
        app = App.get_running_app(); box.add_widget(lab("CONFIGURAÇÕES", 30, bold=True))
        box.add_widget(btn("Tema: alternar claro/escuro", app.toggle_theme))
        self.dur = TextInput(text=str(app.duration), multiline=False, input_filter="int", size_hint_y=None, height=dp(44))
        box.add_widget(lab("Duração da rodada (s):", 30)); box.add_widget(self.dur)
        box.add_widget(btn("Salvar duração", lambda: app.set_duration(int(self.dur.text or 150))))
        box.add_widget(btn("Restaurar padrões", lambda: confirm("Restaurar configurações?", app.reset_settings)))

class SonarApp(App):
    title = "S.O.N.A.R."
    def build(self):
        d = self.user_data_dir; os.makedirs(d, exist_ok=True)
        self.export_dir = os.path.join(d, "exports")
        self.db = DB(os.path.join(d, "sonar.db"))
        self.team_id = self.db.get("team_id"); self.duration = int(self.db.get("duration", 150)); self.theme = self.db.get("theme", "escuro")
        if self.team_id and not self.db.q("SELECT 1 FROM teams WHERE id=?", (self.team_id,)): self.team_id = None
        self.apply_theme()
        root = BoxLayout(orientation="vertical"); self.sm = ScreenManager()
        for n, c in (("equipes", TeamsScreen), ("rodada", RoundScreen), ("stats", StatsScreen), ("analises", ToolsScreen), ("historico", HistoryScreen), ("config", SettingsScreen)):
            self.sm.add_widget(c(name=n))
        self.sm.current = "equipes" if not self.team_id else "rodada"
        root.add_widget(self.sm); nav = BoxLayout(size_hint_y=None, height=dp(52))
        for t, n in (("Equipes", "equipes"), ("Rodada", "rodada"), ("Stats", "stats"), ("Análises", "analises"), ("Histórico", "historico"), ("Config", "config")):
            b = Button(text=t, font_size=dp(12), background_normal="", background_color=ACCENT); b.bind(on_release=lambda i, n=n: setattr(self.sm, "current", n)); nav.add_widget(b)
        root.add_widget(nav); return root
    def apply_theme(self): Window.clearcolor = THEMES[self.theme][0]
    def toggle_theme(self):
        self.theme = "claro" if self.theme == "escuro" else "escuro"; self.db.set("theme", self.theme); self.apply_theme()
        for l in self.root.walk(restrict=True):
            if isinstance(l, Label) and not isinstance(l, Button): l.color = THEMES[self.theme][1]
    def select_team(self, tid): self.team_id = tid; self.db.set("team_id", tid)
    def set_duration(self, s): self.duration = max(10, s); self.db.set("duration", self.duration); msg("OK", "Duração salva.")
    def reset_settings(self): self.db.set("duration", 150); self.db.set("theme", "escuro"); self.duration = 150; self.theme = "escuro"; self.apply_theme()

if __name__ == "__main__":
    SonarApp().run()
