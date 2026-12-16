"""Gera a distribuição para Windows sem levar configurações, backups ou dados locais."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import subprocess
import sys

PASTA = Path(__file__).resolve().parent
SAIDA = PASTA / "dist"
PLUGIN = "atualizer_plugin"
NOME = "Configurações do plugin"
ARQUIVOS = ["__init__.py", "metadata.txt", "atualizer_plugin.py", "fontes.py",
            "sincronizar.py", "mapa.svg", "engrenagem.svg"]


def pacote():
    SAIDA.mkdir(exist_ok=True)
    with ZipFile(SAIDA / "Atualizer.zip", "w", ZIP_DEFLATED) as zipado:
        for arquivo in ARQUIVOS:
            zipado.write(PASTA / arquivo, f"{PLUGIN}/{arquivo}")
        zipado.writestr(f"{PLUGIN}/erros/", "")


def executavel():
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onefile",
                    "--name", NOME, "--icon", "atualizer.ico", "--add-data", "atualizer.ico:.",
                    "--specpath", ".", "configurador.py"], cwd=PASTA, check=True)


def equipe():
    with ZipFile(SAIDA / "Atualizer-equipe.zip", "w", ZIP_DEFLATED) as z:
        for arq in (SAIDA / "Atualizer.zip", SAIDA / f"{NOME}.exe", PASTA / "LEIA-ME.txt"):
            z.write(arq, arq.name)


if __name__ == "__main__":
    pacote()
    if "--somente-plugin" not in sys.argv:
        executavel()
        equipe()
