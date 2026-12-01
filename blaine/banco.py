"""Banco de dados local (SQLite) do PelletLab Blaine: calibrações, materiais, análises e configuração.

Fica em %LOCALAPPDATA%\\PelletLabBlaine\\pelletlab_blaine.db (ou na pasta de BLAINE_DADOS).
"""

import json
import os
import sqlite3
import sys
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import calculo, legado

FAIXAS = (1, 2, 3)  # "Range" 1 a 3 do app antigo: cada uma com seu cilindro e sua calibração

ESQUEMA = """
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS equipamentos (
  id INTEGER PRIMARY KEY, nome TEXT NOT NULL, modelo TEXT NOT NULL, porta TEXT NOT NULL DEFAULT 'SIMULADOR',
  serie TEXT NOT NULL DEFAULT '', observacao TEXT NOT NULL DEFAULT '', criado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS materiais (
  id INTEGER PRIMARY KEY, nome TEXT NOT NULL UNIQUE, densidade REAL NOT NULL);
CREATE TABLE IF NOT EXISTS calibracoes (
  id INTEGER PRIMARY KEY, equipamento_id INTEGER NOT NULL DEFAULT 1, faixa INTEGER NOT NULL, data TEXT NOT NULL, cilindro TEXT NOT NULL DEFAULT '',
  volume_cm3 REAL NOT NULL, diametro_mm REAL NOT NULL, densidade_padrao REAL NOT NULL,
  superficie_padrao REAL NOT NULL, porosidade_padrao REAL NOT NULL, massa_padrao_g REAL,
  temperatura_c REAL NOT NULL, tempos TEXT NOT NULL DEFAULT '[]', constante REAL NOT NULL,
  origem TEXT NOT NULL DEFAULT 'medida', criado_em TEXT NOT NULL,
  operador TEXT NOT NULL DEFAULT '', porta TEXT NOT NULL DEFAULT '', versao_app TEXT NOT NULL DEFAULT '',
  tempos_ms TEXT NOT NULL DEFAULT '[]', lote_padrao TEXT NOT NULL DEFAULT '', serie_torre TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS analises (
  id INTEGER PRIMARY KEY, equipamento_id INTEGER NOT NULL DEFAULT 1, equipamento TEXT NOT NULL DEFAULT '',
  faixa INTEGER NOT NULL, numero INTEGER NOT NULL, data TEXT NOT NULL,
  nome TEXT NOT NULL DEFAULT '', observacao TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL DEFAULT '',
  densidade REAL NOT NULL, massa_g REAL NOT NULL, distancia_residual_mm REAL NOT NULL DEFAULT 0,
  porosidade REAL NOT NULL, temperatura_c REAL NOT NULL, tempos TEXT NOT NULL,
  blaine INTEGER, blaine_bruto REAL, constante REAL NOT NULL, calibracao_id INTEGER,
  avisos TEXT NOT NULL DEFAULT '', origem TEXT NOT NULL DEFAULT 'medida', arquivo_origem TEXT NOT NULL DEFAULT '',
  excluida INTEGER NOT NULL DEFAULT 0, criado_em TEXT NOT NULL,
  operador TEXT NOT NULL DEFAULT '', porta TEXT NOT NULL DEFAULT '', versao_app TEXT NOT NULL DEFAULT '',
  tempos_ms TEXT NOT NULL DEFAULT '[]', fonte_temperatura TEXT NOT NULL DEFAULT 'digitada',
  serie_torre TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS series (
  id INTEGER PRIMARY KEY, nome TEXT NOT NULL, observacao TEXT NOT NULL DEFAULT '', equipamento_id INTEGER NOT NULL DEFAULT 1,
  operador TEXT NOT NULL DEFAULT '', criado_em TEXT NOT NULL, encerrada_em TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS ix_legado ON analises(equipamento_id, arquivo_origem, faixa, numero, data, nome)
  WHERE origem = 'legado';
"""

CONFIG_PADRAO = {
    "equipamento_id": "1",
    "faixa": "1",
    "operador": "",
    "medicoes": "3",
    "porosidade_alvo": "0.500",
    "temperatura_c": "22",
    "tempos_simulador": "[74631, 75065, 75092]",
    "padrao_fabrica": "0",
    "migracao_legado": "0",
    "cabecalho_1": "",
    "cabecalho_2": "",
    "logo": "",
    "usar_logo": "1",
    "pasta_ensaios": "",
    "serie_ativa": "",
}


# colunas que a tabela do histórico pode ordenar (nome da interface -> expressão SQL)
ORDENS = {
    "data": "data", "nome": "nome COLLATE NOCASE", "densidade": "densidade", "blaine": "blaine",
    "tipo": "tipo COLLATE NOCASE", "faixa": "faixa", "numero": "numero", "massa_g": "massa_g",
    "porosidade": "porosidade", "temperatura_c": "temperatura_c", "observacao": "observacao COLLATE NOCASE",
    "id": "id",
}


# Dados da tela do WinBlaine no PC do laboratório (prints de 01/12/2026, Range 3, e-Correction off).
# K 2,04740 foi conferido contra a captura serial (tempos 74631/75065/75092 ms, Time 0 descartado).
PADRAO_FABRICA = {
    "cilindro": "373", "volume_cm3": 7.95, "diametro_mm": 18.5,
    "densidade_padrao": 2.65, "superficie_padrao": 3500.0, "porosidade_padrao": 0.50, "temperatura_c": 22.0,
}
CALIBRACAO_INICIAL = dict(
    PADRAO_FABRICA, faixa=3, data="2026-12-01", constante=2.04740, tempos=[74.63, 75.06, 75.09],
    tempos_ms=[74631, 75065, 75092], massa_padrao_g=10.534, origem="tela do WinBlaine 01/12/2026",
)


def _decodificar(linha: Dict[str, Any]) -> Dict[str, Any]:
    for k in ("tempos", "tempos_ms"):
        if isinstance(linha.get(k), str):
            linha[k] = json.loads(linha[k] or "[]")
    return linha


def pasta_dados() -> str:
    if os.environ.get("BLAINE_DADOS"):
        base = os.environ["BLAINE_DADOS"]
    elif sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "PelletLabBlaine")
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share", "pelletlab-blaine")
    os.makedirs(base, exist_ok=True)
    return base


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Banco:
    def __init__(self, caminho: Optional[str] = None):
        self.caminho = caminho or os.path.join(pasta_dados(), "pelletlab_blaine.db")
        self._trava = threading.RLock()
        self._con = sqlite3.connect(self.caminho, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        with self._trava, self._con:
            self._con.executescript(ESQUEMA)
            colunas = {r[1] for r in self._con.execute("PRAGMA table_info(analises)")}
            if "serie_id" not in colunas:  # bancos da 0.4.0: análises passam a poder pertencer a uma série (multi teste)
                self._con.execute("ALTER TABLE analises ADD COLUMN serie_id INTEGER")
            self._con.execute("CREATE INDEX IF NOT EXISTS ix_analises_serie ON analises(serie_id)")
            mats = {r[1] for r in self._con.execute("PRAGMA table_info(materiais)")}
            for col, padrao in (("origem", "laboratório"), ("referencia", ""), ("faixa_densidade", ""), ("grupo", ""), ("observacao", "")):
                if col not in mats:  # materiais da literatura ficam separados dos do laboratório
                    self._con.execute("ALTER TABLE materiais ADD COLUMN %s TEXT NOT NULL DEFAULT '%s'" % (col, padrao))
            for col in ("avaliacao", "avaliacao_motivo", "avaliacao_por", "avaliacao_em"):  # avaliação do suspeito pelo operador
                if col not in colunas:
                    self._con.execute("ALTER TABLE analises ADD COLUMN %s TEXT NOT NULL DEFAULT ''" % col)
            for k, v in CONFIG_PADRAO.items():
                self._con.execute("INSERT OR IGNORE INTO config VALUES (?, ?)", (k, v))
            from . import materiais_literatura as lit
            versao = self._con.execute("SELECT valor FROM config WHERE chave = 'materiais_literatura'").fetchone()
            if not versao or versao[0] != lit.VERSAO:
                for nome, dens, faixa, grupo, ref, obs in lit.MATERIAIS:  # nunca sobrescreve material do laboratório
                    self._con.execute("INSERT OR IGNORE INTO materiais(nome, densidade, origem, referencia, faixa_densidade, grupo, observacao) "
                                      "VALUES (?, ?, 'literatura', ?, ?, ?, ?)", (nome, dens, ref, faixa, grupo, obs))
                self._con.execute("INSERT OR REPLACE INTO config VALUES ('materiais_literatura', ?)", (lit.VERSAO,))
            if not self._con.execute("SELECT 1 FROM equipamentos").fetchone():
                from .equipamentos import MODELO_PADRAO
                self._con.execute("INSERT INTO equipamentos(id, nome, modelo, criado_em) VALUES (1, ?, ?, ?)",
                                  ("Torre PC-Blaine Star", MODELO_PADRAO, agora()))

    def copia_de_seguranca(self, destino: Optional[str] = None) -> str:
        """Cópia completa do banco (análises, calibrações, equipamentos, materiais, configuração)."""
        if not destino:
            pasta = os.path.join(pasta_dados(), "copias")
            os.makedirs(pasta, exist_ok=True)
            destino = os.path.join(pasta, "pelletlab_blaine_%s.db" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        alvo = sqlite3.connect(destino)
        with self._trava:
            self._con.backup(alvo)
        alvo.close()
        return destino

    def restaurar(self, origem: str) -> Dict[str, int]:
        """Substitui o banco atual por uma cópia (antes, guarda uma cópia do atual em 'copias')."""
        if not os.path.isfile(origem):
            raise ValueError("Arquivo não encontrado: %s" % origem)
        fonte = sqlite3.connect(origem)
        try:
            tabelas = {r[0] for r in fonte.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"analises", "calibracoes", "config"} <= tabelas:
                raise ValueError("O arquivo não é uma cópia de segurança do PelletLab Blaine.")
            pasta = os.path.join(os.path.dirname(self.caminho), "copias")
            os.makedirs(pasta, exist_ok=True)
            self.copia_de_seguranca(os.path.join(pasta, "antes_de_restaurar_%s.db" % datetime.now().strftime("%Y%m%d_%H%M%S")))
            with self._trava:
                fonte.backup(self._con)
                self._con.executescript(ESQUEMA)
        finally:
            fonte.close()
        return {"analises": self._uma("SELECT COUNT(*) AS n FROM analises")["n"],
                "calibracoes": self._uma("SELECT COUNT(*) AS n FROM calibracoes")["n"]}

    def fechar(self) -> None:
        self._con.close()

    def _todas(self, sql: str, args=()) -> List[Dict[str, Any]]:
        with self._trava:
            return [dict(r) for r in self._con.execute(sql, args).fetchall()]

    def _uma(self, sql: str, args=()) -> Optional[Dict[str, Any]]:
        linhas = self._todas(sql, args)
        return linhas[0] if linhas else None

    def _gravar(self, sql: str, args=()) -> int:
        """Executa e devolve o id da linha inserida (0 se nada foi inserido, p. ex. INSERT OR IGNORE)."""
        with self._trava, self._con:
            cur = self._con.execute(sql, args)
            return cur.lastrowid if cur.rowcount > 0 else 0

    # --- configuração -------------------------------------------------------
    def config(self) -> Dict[str, str]:
        return {r["chave"]: r["valor"] for r in self._todas("SELECT * FROM config")}

    def salvar_config(self, valores: Dict[str, Any]) -> Dict[str, str]:
        with self._trava, self._con:
            for k, v in valores.items():
                if k in CONFIG_PADRAO:
                    self._con.execute("INSERT OR REPLACE INTO config VALUES (?, ?)", (k, str(v)))
        return self.config()

    # --- equipamentos -------------------------------------------------------
    def equipamentos(self) -> List[Dict[str, Any]]:
        return self._todas("SELECT * FROM equipamentos ORDER BY id")

    def equipamento(self, id_: Optional[int] = None) -> Dict[str, Any]:
        """Equipamento pedido, ou o ativo (config equipamento_id)."""
        id_ = int(id_ or self.config().get("equipamento_id") or 1)
        e = self._uma("SELECT * FROM equipamentos WHERE id = ?", (id_,))
        if not e:
            e = self._uma("SELECT * FROM equipamentos ORDER BY id LIMIT 1")
        return e

    def salvar_equipamento(self, dados: Dict[str, Any]) -> int:
        from .equipamentos import MODELOS

        nome = str(dados.get("nome") or "").strip()
        modelo = str(dados.get("modelo") or "").strip()
        if not nome:
            raise ValueError("Informe o nome do equipamento.")
        if modelo not in MODELOS:
            raise ValueError("Modelo de equipamento não suportado: %s" % modelo)
        campos = {k: str(dados.get(k) or "").strip() for k in ("porta", "serie", "observacao")}
        campos["porta"] = campos["porta"] or "SIMULADOR"
        if dados.get("id"):
            self._gravar("UPDATE equipamentos SET nome=?, modelo=?, porta=?, serie=?, observacao=? WHERE id=?",
                         (nome, modelo, campos["porta"], campos["serie"], campos["observacao"], int(dados["id"])))
            return int(dados["id"])
        return self._gravar("INSERT INTO equipamentos(nome, modelo, porta, serie, observacao, criado_em) VALUES (?,?,?,?,?,?)",
                            (nome, modelo, campos["porta"], campos["serie"], campos["observacao"], agora()))

    def definir_porta(self, equipamento_id: int, porta: str) -> None:
        self._gravar("UPDATE equipamentos SET porta = ? WHERE id = ?", (porta, equipamento_id))

    # --- materiais ----------------------------------------------------------
    def materiais(self) -> List[Dict[str, Any]]:
        return self._todas("SELECT * FROM materiais ORDER BY origem = 'literatura', CASE WHEN origem = 'literatura' THEN id END, nome COLLATE NOCASE")

    def salvar_material(self, nome: str, densidade: float) -> None:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Informe o nome do material.")
        if not 0.5 < float(densidade) < 25:
            raise ValueError("Densidade fora da faixa esperada (0,5 a 25 g/cm³).")
        self._gravar(
            "INSERT INTO materiais(nome, densidade) VALUES (?, ?) "
            "ON CONFLICT(nome) DO UPDATE SET densidade = excluded.densidade, origem = 'laboratório', referencia = '', "
            "faixa_densidade = '', grupo = '', observacao = ''", (nome, float(densidade)))

    def excluir_material(self, nome: str) -> None:
        self._gravar("DELETE FROM materiais WHERE nome = ?", (nome,))

    # --- calibrações --------------------------------------------------------
    def calibracao_ativa(self, faixa: int, equipamento_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        eq = self.equipamento(equipamento_id)["id"]
        c = self._uma("SELECT * FROM calibracoes WHERE equipamento_id = ? AND faixa = ? ORDER BY data DESC, criado_em DESC, id DESC LIMIT 1",
                      (eq, faixa))
        return _decodificar(c) if c else None

    def calibracoes(self, faixa: Optional[int] = None, equipamento_id: Optional[int] = None) -> List[Dict[str, Any]]:
        sql, args = "SELECT * FROM calibracoes WHERE equipamento_id = ?", [self.equipamento(equipamento_id)["id"]]
        if faixa:
            sql += " AND faixa = ?"
            args.append(faixa)
        linhas = self._todas(sql + " ORDER BY faixa, data DESC, id DESC", args)
        for c in linhas:
            _decodificar(c)
        return linhas

    def salvar_calibracao(self, c: Dict[str, Any]) -> int:
        campos = ["equipamento_id", "faixa", "data", "cilindro", "volume_cm3", "diametro_mm", "densidade_padrao",
                  "superficie_padrao", "porosidade_padrao", "massa_padrao_g", "temperatura_c",
                  "tempos", "constante", "origem", "operador", "porta", "versao_app", "tempos_ms",
                  "lote_padrao", "serie_torre"]
        valores = dict(c)
        valores.setdefault("equipamento_id", self.equipamento()["id"])
        valores["tempos"] = json.dumps(valores.get("tempos") or [])
        valores["tempos_ms"] = json.dumps(valores.get("tempos_ms") or [])
        for k in ("operador", "porta", "versao_app", "lote_padrao", "serie_torre"):
            valores.setdefault(k, "")
        valores.setdefault("cilindro", "")
        valores.setdefault("massa_padrao_g", None)
        valores.setdefault("origem", "medida")
        return self._gravar(
            "INSERT INTO calibracoes(%s, criado_em) VALUES (%s, ?)" % (", ".join(campos), ", ".join("?" * len(campos))),
            [valores[k] for k in campos] + [agora()])

    # --- análises -----------------------------------------------------------
    def proximo_numero(self, faixa: int, equipamento_id: int) -> int:
        # continua a numeração do WinBlaine (análises importadas) para o Nº não recomeçar em 1
        r = self._uma("SELECT MAX(numero) AS n FROM analises WHERE equipamento_id = ? AND faixa = ?",
                      (equipamento_id, faixa))
        return (r["n"] or 0) + 1

    def salvar_analise(self, a: Dict[str, Any]) -> int:
        campos = ["equipamento_id", "equipamento", "faixa", "numero", "data", "nome", "observacao", "tipo", "densidade", "massa_g",
                  "distancia_residual_mm", "porosidade", "temperatura_c", "tempos", "blaine", "blaine_bruto",
                  "constante", "calibracao_id", "avisos", "origem", "arquivo_origem",
                  "operador", "porta", "versao_app", "tempos_ms", "fonte_temperatura", "serie_torre", "serie_id"]
        v = dict(a)
        v.setdefault("serie_id", None)
        eq = self.equipamento(v.get("equipamento_id"))
        v.setdefault("equipamento_id", eq["id"])
        v.setdefault("equipamento", eq["nome"])
        v.setdefault("fonte_temperatura", "digitada" if v.get("origem", "medida") == "medida" else "app antigo")
        v["tempos"] = json.dumps(v.get("tempos") or [])
        v["tempos_ms"] = json.dumps(v.get("tempos_ms") or [])
        for k in ("operador", "porta", "versao_app", "serie_torre"):
            v.setdefault(k, "")
        v["avisos"] = " | ".join(v.get("avisos") or []) if isinstance(v.get("avisos"), list) else (v.get("avisos") or "")
        for k, padrao in (("nome", ""), ("observacao", ""), ("tipo", ""), ("distancia_residual_mm", 0.0),
                          ("blaine_bruto", None), ("calibracao_id", None), ("origem", "medida"), ("arquivo_origem", "")):
            v.setdefault(k, padrao)
        if not v.get("numero"):
            v["numero"] = self.proximo_numero(v["faixa"], v["equipamento_id"])
        return self._gravar(
            "INSERT OR IGNORE INTO analises(%s, criado_em) VALUES (%s, ?)" % (", ".join(campos), ", ".join("?" * len(campos))),
            [v[k] for k in campos] + [agora()])

    def analise(self, id_: int) -> Optional[Dict[str, Any]]:
        """Análise com a calibração usada (rastreabilidade do relatório)."""
        a = self._uma("SELECT * FROM analises WHERE id = ?", (id_,))
        if a:
            _decodificar(a)
            if a.get("calibracao_id"):
                cal = self._uma("SELECT * FROM calibracoes WHERE id = ?", (a["calibracao_id"],))
                a["calibracao"] = _decodificar(cal) if cal else None
            elif a["origem"] == "legado":
                cal = self._uma("SELECT * FROM calibracoes WHERE equipamento_id = ? AND faixa = ? AND constante = ? "
                                "AND origem = 'legado'", (a["equipamento_id"], a["faixa"], a["constante"]))
                a["calibracao"] = _decodificar(cal) if cal else None
        return a

    def analises(self, texto: str = "", faixa: Optional[int] = None, so_suspeitas: bool = False,
                 limite: int = 500, deslocamento: int = 0, ordem: str = "data", decrescente: bool = True,
                 desde: str = "", ate: str = "", material: str = "",
                 equipamento_id: Optional[int] = None, serie_id: Optional[int] = None) -> Dict[str, Any]:
        onde, args = ["excluida = 0"], []
        if serie_id:
            onde.append("serie_id = ?")
            args.append(serie_id)
        if equipamento_id:
            onde.append("equipamento_id = ?")
            args.append(equipamento_id)
        if faixa:
            onde.append("faixa = ?")
            args.append(faixa)
        if texto:
            onde.append("(nome LIKE ? OR observacao LIKE ? OR tipo LIKE ?)")
            args += ["%" + texto + "%"] * 3
        if so_suspeitas:
            onde.append("avisos <> ''")
        if desde:
            onde.append("data >= ?")
            args.append(desde)
        if ate:
            onde.append("data <= ?")
            args.append(ate)
        if material:
            onde.append("tipo = ?")
            args.append(material)
        filtro = " WHERE " + " AND ".join(onde)
        total = self._uma("SELECT COUNT(*) AS n FROM analises" + filtro, args)["n"]
        linhas = self._todas(
            "SELECT * FROM analises" + filtro + " ORDER BY %s %s, id %s LIMIT ? OFFSET ?"
            % (ORDENS.get(ordem, "data"), "DESC" if decrescente else "ASC", "DESC" if decrescente else "ASC"),
            args + [limite, deslocamento])
        for a in linhas:
            _decodificar(a)
        return {"total": total, "analises": linhas}

    def analises_por_ids(self, ids: List[int]) -> List[Dict[str, Any]]:
        """Análises na ordem pedida (relatório combinado), cada uma com a calibração usada."""
        vistos, lista = set(), []
        for i in ids:
            i = int(i)
            if i in vistos:
                continue
            vistos.add(i)
            a = self.analise(i)
            if a and not a.get("excluida"):
                lista.append(a)
        return lista

    # --- séries (multi teste) --------------------------------------------------
    def iniciar_serie(self, nome: str, observacao: str = "", operador: str = "") -> Dict[str, Any]:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome à série (ex.: lote, campanha ou data).")
        ativa = self.serie_ativa()
        if ativa:
            self.encerrar_serie(ativa["id"])
        id_ = self._gravar("INSERT INTO series(nome, observacao, equipamento_id, operador, criado_em) VALUES (?, ?, ?, ?, ?)",
                           (nome[:80], (observacao or "").strip()[:120], self.equipamento()["id"], operador or "", agora()))
        self.salvar_config({"serie_ativa": id_})
        return self.serie(id_)

    def serie(self, id_: int) -> Optional[Dict[str, Any]]:
        s = self._uma("SELECT * FROM series WHERE id = ?", (int(id_),))
        if s:
            s["analises"] = self.analises(serie_id=s["id"], ordem="id", decrescente=False, limite=10 ** 6)["analises"]
            s["ativa"] = str(s["id"]) == self.config().get("serie_ativa")
        return s

    def serie_ativa(self) -> Optional[Dict[str, Any]]:
        id_ = self.config().get("serie_ativa")
        s = self._uma("SELECT * FROM series WHERE id = ?", (int(id_),)) if id_ and id_.isdigit() else None
        return self.serie(s["id"]) if s and not s["encerrada_em"] else None

    def encerrar_serie(self, id_: int) -> Optional[Dict[str, Any]]:
        self._gravar("UPDATE series SET encerrada_em = ? WHERE id = ? AND encerrada_em = ''", (agora(), int(id_)))
        if self.config().get("serie_ativa") == str(id_):
            self.salvar_config({"serie_ativa": ""})
        return self.serie(id_)

    def series(self, limite: int = 200) -> List[Dict[str, Any]]:
        return self._todas(
            "SELECT s.*, (SELECT COUNT(*) FROM analises a WHERE a.serie_id = s.id AND a.excluida = 0) AS n "
            "FROM series s ORDER BY s.id DESC LIMIT ?", (limite,))

    def avaliar_analise(self, id_: int, decisao: str, por: str, motivo: str = "") -> None:
        """Registra a decisão do operador sobre uma medição suspeita (mantida / retirada / retirada para repetir)."""
        self._gravar("UPDATE analises SET avaliacao = ?, avaliacao_motivo = ?, avaliacao_por = ?, avaliacao_em = ? WHERE id = ?",
                     (decisao, motivo[:300], por[:60], agora(), int(id_)))

    def excluir_analise(self, id_: int) -> None:
        """Exclusão lógica: a análise some da lista, mas continua no banco."""
        self._gravar("UPDATE analises SET excluida = 1 WHERE id = ?", (id_,))

    # --- configuração do WinBlaine (registro) ---------------------------------
    def importar_config_winblaine(self, cfg: Dict[str, Any], origem: str = "registro WinBlaine") -> Dict[str, Any]:
        """Cria calibrações por faixa e materiais a partir do registro do WinBlaine (sem duplicar)."""
        eq = self.equipamento()["id"]
        resumo = {"calibracoes": 0, "materiais": 0, "avisos": []}
        cals = cfg.get("calibracoes") or {}
        diametros_bons = [c["diametro_mm"] for c in cals.values() if c.get("diametro_mm", 0) >= 5]
        for faixa, c in sorted(cals.items()):
            if int(faixa) not in FAIXAS:
                continue
            c = dict(c)
            if c.get("diametro_mm", 0) < 5 and diametros_bons:
                resumo["avisos"].append(
                    "Faixa %s: diâmetro %.2f mm no WinBlaine, trocado por %.2f mm das outras faixas "
                    "(só afeta a correção de distância residual)." % (faixa, c["diametro_mm"], diametros_bons[0]))
                c["diametro_mm"] = diametros_bons[0]
            if self._uma("SELECT id FROM calibracoes WHERE equipamento_id = ? AND faixa = ? AND data = ? "
                         "AND abs(constante - ?) < 1e-6", (eq, int(faixa), c["data"], c["constante"])):
                continue
            c.update(faixa=int(faixa), equipamento_id=eq, origem=origem)
            self.salvar_calibracao(c)
            resumo["calibracoes"] += 1
        for nome, densidade in cfg.get("materiais") or []:
            if self._uma("SELECT id FROM materiais WHERE nome = ?", (nome,)):
                continue
            try:
                self.salvar_material(nome, densidade)
                resumo["materiais"] += 1
            except ValueError:
                resumo["avisos"].append("Material ignorado: %s (densidade %s)" % (nome, densidade))
        return resumo

    def semear_primeira_vez(self) -> Optional[Dict[str, Any]]:
        """Na primeira abertura, grava os dados da tela do WinBlaine (prints de 01/12/2026) no equipamento 1.

        A configuração do registro do WinBlaine (deste PC ou de um .reg) entra só por pedido,
        pelo cartão "Trazer dados do WinBlaine": no PC do laboratório ela foi recalibrada com pellet feed.
        """
        if self.config().get("padrao_fabrica") == "1":
            return None
        eq = self._uma("SELECT * FROM equipamentos WHERE id = 1")
        c = dict(CALIBRACAO_INICIAL)
        criadas = 0
        if eq and not self._uma("SELECT id FROM calibracoes WHERE equipamento_id = 1 AND faixa = ? AND data = ? "
                                "AND abs(constante - ?) < 1e-6", (c["faixa"], c["data"], c["constante"])):
            c["equipamento_id"] = 1
            self.salvar_calibracao(c)
            criadas = 1
        self.salvar_config({"padrao_fabrica": "1", "faixa": str(c["faixa"])})
        return {"calibracoes": criadas}

    def migrar_legado(self, pastas: List[str]) -> Optional[Dict[str, Any]]:
        """Uma vez: materiais dos .reg do WinBlaine (sem as calibrações) e histórico dos .mb* encontrados."""
        if self.config().get("migracao_legado") == "1":
            return None
        pasta = next((p for p in pastas if p and os.path.isdir(p)), None)
        if not pasta:
            return None
        resumo: Dict[str, Any] = {"pasta": pasta, "materiais": 0, "historico": None}
        for nome in sorted(os.listdir(pasta)):
            if nome.lower().endswith(".reg"):
                cfg = legado.ler_registro_reg(os.path.join(pasta, nome))
                resumo["materiais"] += self.importar_config_winblaine({"materiais": cfg["materiais"]})["materiais"]
        from .importar import arquivos
        if arquivos(pasta):
            resumo["historico"] = self.importar_legado(pasta)
        self.salvar_config({"migracao_legado": "1"})
        return resumo

    # --- importação do app antigo ---------------------------------------------
    def importar_legado(self, pasta: str) -> Dict[str, Any]:
        from .importar import arquivos

        if not os.path.isdir(pasta):
            raise ValueError("Pasta não encontrada: %s" % pasta)
        resumo = {"arquivos": 0, "importadas": 0, "repetidas": 0, "suspeitas": 0, "erros": []}
        for caminho in arquivos(pasta):
            try:
                arq = legado.ler_arquivo(caminho)
            except Exception as exc:  # arquivo corrompido não interrompe a importação
                resumo["erros"].append("%s: %s" % (os.path.basename(caminho), exc))
                continue
            resumo["arquivos"] += 1
            ext = os.path.splitext(caminho)[1].lower()
            faixa = int(ext[-1]) if ext[-1:].isdigit() and int(ext[-1]) in FAIXAS else 1
            c = arq.calibracao
            eq = self.equipamento()["id"]
            if not self._uma("SELECT id FROM calibracoes WHERE equipamento_id = ? AND faixa = ? AND data = ? AND constante = ?",
                             (eq, faixa, c.data, c.constante)):
                self.salvar_calibracao(dict(
                    faixa=faixa, data=c.data, cilindro=c.cilindro, volume_cm3=c.volume_cm3,
                    diametro_mm=c.diametro_mm, densidade_padrao=c.densidade_padrao,
                    superficie_padrao=c.superficie_padrao, porosidade_padrao=c.porosidade_padrao,
                    temperatura_c=c.temperatura_c, constante=c.constante, origem="legado"))
            nome_arq = os.path.relpath(caminho, pasta)
            for r in arq.registros:
                tempos = [0.0, r.tempo1_s, r.tempo2_s] if r.tempo2_s else [r.tempo1_s]
                avisos = calculo.problemas_nos_tempos(tempos) if r.tempo1_s else ["sem tempo medido"]
                if r.tipo and r.densidade and not self._uma("SELECT id FROM materiais WHERE nome = ?", (r.tipo,)):
                    try:
                        self.salvar_material(r.tipo, r.densidade)
                    except ValueError:
                        pass
                novo = self.salvar_analise(dict(
                    faixa=faixa, numero=r.numero, data=r.data, nome=r.nome, observacao=r.observacao,
                    tipo=r.tipo, densidade=r.densidade, massa_g=r.massa_g,
                    distancia_residual_mm=r.distancia_residual_mm, porosidade=r.porosidade,
                    temperatura_c=r.temperatura_c, tempos=tempos[1:] if len(tempos) > 1 else tempos,
                    blaine=r.blaine, constante=c.constante, avisos=avisos, origem="legado",
                    arquivo_origem=nome_arq))
                if novo:
                    resumo["importadas"] += 1
                    resumo["suspeitas"] += bool(avisos)
                else:
                    resumo["repetidas"] += 1
        return resumo
