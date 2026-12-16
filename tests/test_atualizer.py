import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

raiz = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("atualizer", raiz / "__init__.py")
sys.modules["atualizer"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sys.modules["atualizer"])
from atualizer import sincronizar as sync
from atualizer.fontes import GALLO, PULV, Registro, converter, normalizar

HOJE = date(2026, 12, 1)
R = Registro(9, 10, 1, 6.2, "Fazenda", "Cidade", 55, HOJE, HOJE, 1)
P = replace(R, etapa=0, municipio="")
S = "Situação Galloibug"


class Regras(unittest.TestCase):
    def test_planejadas_por_talhao(self):
        for n in range(1, 6):
            registros = [replace(R, etapa=i) for i in range(1, n + 1)]
            self.assertEqual(sync.atributos(GALLO, registros[::-1])[2], "Finalizado")
            registros[-1] = replace(registros[-1], aplicacao=None)
            campos, _, status = sync.atributos(GALLO, registros)
            self.assertNotEqual(status, "Finalizado")
            self.assertEqual(campos[sync.ETAPAS[n-1]], "Pendente")
            self.assertEqual(campos[sync.DATA], HOJE.isoformat() if n > 1 else None)

    def test_lacuna_nao_finaliza(self):
        self.assertNotEqual(sync.atributos(GALLO, [R, replace(R, etapa=3)])[2], "Finalizado")
        registros = [R, replace(R, etapa=2, aplicacao=None), replace(R, etapa=3)]
        self.assertEqual(sync.atributos(GALLO, registros)[2], "1ª Liberação concluída")

    def test_os_numeracao_reiniciada(self):
        anterior = replace(R, etapa=4, ordem=29000, limite=date(2026, 4, 1))
        campos, os, status = sync.atributos(GALLO, [R, anterior])
        self.assertEqual((os, status, campos["4ª Liberação"]), (55, "Finalizado", None))

    def test_conflito(self):
        with self.assertRaisesRegex(ValueError, "mesmo limite"):
            sync.atributos(GALLO, [R, replace(R, ordem=99)])
        with self.assertRaisesRegex(ValueError, "conflitantes"):
            sync.atributos(GALLO, [R, replace(R, aplicacao=None)])

    def test_operacao(self):
        self.assertEqual(normalizar("Limite 1ª Liberação"), "LIMITE 1A LIBERACAO")
        campos = {"LIMITE 1A LIBERACAO": "02/12/2026", "DATA APLICACAO": None,
                  "OPERACAO": "2730 - 5ª LIBERAÇÃO", "FAZENDA": "001", "TALHAO": "0002",
                  "AREA": "2,45", "NOME DA FAZENDA": "Teste", "OS": "123"}
        registro = converter(GALLO, 1, campos, None)
        self.assertEqual((registro.etapa, registro.fazenda, registro.talhao, registro.area), (5, 1, 2, 2.45))
        campos["OPERACAO"] = "9999"
        with self.assertRaises(ValueError):
            converter(GALLO, 1, campos, None)

    def test_pulverizacao(self):
        self.assertEqual(sync.atributos(PULV, [P])[2], "Aplicado")
        self.assertEqual(sync.atributos(PULV, [replace(P, aplicacao=None)])[2], "Pendente")


class Banco(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.banco = Path(pasta.name) / "dados.gpkg"
        self.backups = Path(pasta.name) / "backups"
        self.dados = {GALLO: (2026, [R]), PULV: (2026, [P])}
        with closing(sqlite3.connect(self.banco)) as con:
            con.execute("CREATE TABLE gpkg_contents(table_name, last_change)")
            for tabela in (GALLO, PULV):
                etapas = ",".join(f'"{e}" TEXT' for e in sync.ETAPAS)
                con.execute(f'''CREATE TABLE "{tabela}" (fid INTEGER PRIMARY KEY, geom BLOB,
                    Fazenda INTEGER, "Talhão" INTEGER, "Nome da Fazenda" TEXT, "Área (ha)" REAL,
                    "Município" TEXT, "Situação {tabela}" TEXT, "{sync.DATA}" TEXT, {etapas})''')
                con.execute(f'''INSERT INTO "{tabela}" (geom,Fazenda,"Talhão","Área (ha)")
                               VALUES (X'0203',10,1,6.2)''')
                con.execute("INSERT INTO gpkg_contents VALUES (?, NULL)", (tabela,))
            con.commit()

    def rodar(self, **kwargs):
        return sync.sincronizar(self.banco, self.dados, self.backups, **kwargs)

    def consultar(self, banco=None):
        with closing(sqlite3.connect(banco or self.banco)) as con:
            return con.execute(f'SELECT "{S}", geom FROM Galloibug ORDER BY fid').fetchall()

    def test_backup_e_repeticao(self):
        antigo = self.consultar()
        self.assertEqual(self.rodar(simular=True)[0], 2)
        self.assertEqual(self.consultar(), antigo)
        self.assertEqual(self.rodar()[0], 2)
        self.assertEqual(self.rodar()[0], 0)
        self.assertEqual(self.consultar(), [("Finalizado", b"\x02\x03")])
        copia, = self.backups.glob("*.gpkg")
        self.assertEqual(self.consultar(copia), antigo)

    def test_falha_na_segunda_camada_desfaz_primeira(self):
        antigo = self.consultar()
        with closing(sqlite3.connect(self.banco)) as con:
            con.execute('''CREATE TRIGGER falha BEFORE UPDATE ON "Pulverização"
                           BEGIN SELECT RAISE(ABORT, 'falha simulada'); END''')
        with self.assertRaisesRegex(sqlite3.IntegrityError, "falha simulada"):
            self.rodar()
        self.assertEqual(self.consultar(), antigo)

    def test_backup_obrigatorio(self):
        antigo = self.consultar()
        with patch.object(sync, "backup", side_effect=OSError("disco cheio")):
            with self.assertRaises(OSError):
                self.rodar()
        self.assertEqual(self.consultar(), antigo)

    def test_mesma_chave_areas_distintas(self):
        with closing(sqlite3.connect(self.banco)) as con:
            con.execute('INSERT INTO Galloibug (Fazenda,"Talhão","Área (ha)") VALUES (10,1,3)')
            con.commit()
        self.dados[GALLO][1].append(replace(R, area=8))
        self.dados[GALLO][1].append(replace(R, talhao=7))
        self.assertEqual(len(self.rodar()[3]), 2)
        self.assertEqual(self.consultar()[1][0], None)
