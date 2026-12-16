"""Confere a distribuição publicada e a montagem do ZIP do QGIS."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import empacotar


class Distribuicao(unittest.TestCase):
    def test_pacote_instalavel_e_atualizado(self):
        raiz = "atualizer_plugin/"
        nomes = {"__init__.py", "metadata.txt", "atualizer_plugin.py", "fontes.py",
                 "sincronizar.py", "mapa.svg", "engrenagem.svg", "LEIA-ME.txt"}
        with TemporaryDirectory() as pasta:
            novo = empacotar.pacote(Path(pasta) / "Atualizer.zip")
            for arquivo in (novo, empacotar.SAIDA):
                with self.subTest(arquivo=arquivo), ZipFile(arquivo) as pacote:
                    self.assertIsNone(pacote.testzip())
                    self.assertCountEqual(pacote.namelist(),
                                          [raiz + nome for nome in nomes | {"erros/"}])
                    for nome in nomes:
                        esperado = (empacotar.PASTA / nome).read_text(encoding="utf-8")
                        self.assertEqual(pacote.read(raiz + nome).decode("utf-8"), esperado)
