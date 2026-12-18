import sqlite3, json, os, shutil, uuid
from datetime import datetime

DEFAULT_RULES = {
    "name": "Temporada padrão (editável)", "version": "1",
    "missions": [
        {"code": "M01", "name": "Missão 01", "criteria": [
            {"id": "a", "label": "Objetivo principal", "points": 20},
            {"id": "b", "label": "Bônus", "points": 10}]},
        {"code": "M02", "name": "Missão 02", "criteria": [
            {"id": "a", "label": "Objetivo principal", "points": 30}]},
        {"code": "M03", "name": "Missão 03", "criteria": [
            {"id": "a", "label": "Parte 1", "points": 10},
            {"id": "b", "label": "Parte 2", "points": 10},
            {"id": "c", "label": "Parte 3", "points": 10}]},
    ]}

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams(id TEXT PRIMARY KEY, name TEXT, number TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS competitions(id TEXT PRIMARY KEY, name TEXT, season TEXT, date TEXT, rules_id TEXT);
CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY, name TEXT, version TEXT, config TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS robots(id TEXT PRIMARY KEY, team_id TEXT, name TEXT, code TEXT, created TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS rounds(id TEXT PRIMARY KEY, team_id TEXT, competition_id TEXT, rules_id TEXT,
  robot_id TEXT, number INTEGER, started TEXT, score INTEGER, official_time REAL, launch_time REAL,
  status TEXT, notes TEXT, strategy TEXT, conditions TEXT, saved INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS mission_results(id INTEGER PRIMARY KEY AUTOINCREMENT, round_id TEXT, code TEXT,
  name TEXT, state TEXT, points INTEGER, max_points INTEGER, criteria TEXT);
CREATE TABLE IF NOT EXISTS robot_changes(id TEXT PRIMARY KEY, team_id TEXT, date TEXT, category TEXT, description TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS analyses(id TEXT PRIMARY KEY, filename TEXT, team TEXT, imported TEXT, analyzed TEXT,
  data TEXT, indicators TEXT, params TEXT, parent_id TEXT);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, op TEXT, team_id TEXT, file TEXT, ts TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""

def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")

class DB:
    def __init__(self, path):
        self.path = path
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        if not self.q("SELECT 1 FROM rules"):
            self.add_rules(DEFAULT_RULES)

    def q(self, sql, a=()):
        return self.con.execute(sql, a).fetchall()

    def x(self, sql, a=()):
        cur = self.con.execute(sql, a); self.con.commit(); return cur

    def log(self, op, team_id=None, file=None, result="ok"):
        self.x("INSERT INTO history(op,team_id,file,ts,result) VALUES(?,?,?,?,?)", (op, team_id, file, now(), result))

    # settings
    def get(self, k, d=None):
        r = self.q("SELECT value FROM settings WHERE key=?", (k,))
        return r[0][0] if r else d

    def set(self, k, v):
        self.x("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, str(v)))

    # teams
    def add_team(self, name, number):
        i = uuid.uuid4().hex
        self.x("INSERT INTO teams VALUES(?,?,?,?)", (i, name, number, now()))
        self.log("Cadastro de equipe", i); return i

    def teams(self):
        return self.q("SELECT * FROM teams ORDER BY name")

    def edit_team(self, tid, name, number):
        self.x("UPDATE teams SET name=?, number=? WHERE id=?", (name, number, tid)); self.log("Edição de equipe", tid)

    def delete_team(self, tid):
        for r in self.q("SELECT id FROM rounds WHERE team_id=?", (tid,)):
            self.x("DELETE FROM mission_results WHERE round_id=?", (r[0],))
        self.x("DELETE FROM rounds WHERE team_id=?", (tid,))
        self.x("DELETE FROM teams WHERE id=?", (tid,)); self.log("Exclusão de equipe", tid)

    # rules
    def add_rules(self, cfg):
        i = uuid.uuid4().hex
        self.x("INSERT INTO rules VALUES(?,?,?,?,?)", (i, cfg["name"], cfg.get("version", "1"), json.dumps(cfg), now()))
        return i

    def rules(self, rid=None):
        r = self.q("SELECT * FROM rules WHERE id=?", (rid,)) if rid else self.q("SELECT * FROM rules ORDER BY created DESC")
        return r[0] if r else None

    # rounds
    def start_round(self, team_id, rules_id, robot_id=None, strategy="", conditions=""):
        i = uuid.uuid4().hex
        n = self.q("SELECT COUNT(*) FROM rounds WHERE team_id=?", (team_id,))[0][0] + 1
        self.x("INSERT INTO rounds(id,team_id,rules_id,robot_id,number,started,status,strategy,conditions,saved) VALUES(?,?,?,?,?,?,?,?,?,0)",
               (i, team_id, rules_id, robot_id, n, now(), "em andamento", strategy, conditions))
        self.log("Início de rodada", team_id); return i

    def save_round_state(self, rid, **kw):  # recuperação de rodada
        for k, v in kw.items():
            self.x(f"UPDATE rounds SET {k}=? WHERE id=?", (v, rid))

    def finish_round(self, rid, score, results, notes=""):
        r = self.q("SELECT saved FROM rounds WHERE id=?", (rid,))
        if not r or r[0][0]:
            return False  # impede duplicação
        for m in results:
            self.x("INSERT INTO mission_results(round_id,code,name,state,points,max_points,criteria) VALUES(?,?,?,?,?,?,?)",
                   (rid, m["code"], m["name"], m["state"], m["points"], m["max"], json.dumps(m["selected"])))
        self.x("UPDATE rounds SET score=?, notes=?, saved=1, status='concluída' WHERE id=?", (score, notes, rid))
        self.log("Salvamento de resultado", self.q("SELECT team_id FROM rounds WHERE id=?", (rid,))[0][0]); return True

    def pending_round(self, team_id):
        r = self.q("SELECT * FROM rounds WHERE team_id=? AND saved=0 ORDER BY started DESC", (team_id,))
        return r[0] if r else None

    def rounds(self, team_id):
        return self.q("SELECT * FROM rounds WHERE team_id=? AND saved=1 ORDER BY started", (team_id,))

    def mission_rows(self, team_id):
        return self.q("""SELECT m.*, r.number, r.started FROM mission_results m JOIN rounds r ON r.id=m.round_id
                         WHERE r.team_id=? AND r.saved=1 ORDER BY r.started""", (team_id,))

    def backup(self, dest_dir):
        os.makedirs(dest_dir, exist_ok=True)
        self.con.commit()
        p = os.path.join(dest_dir, "sonar_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".db")
        shutil.copy(self.path, p); self.log("Backup", file=p); return p
