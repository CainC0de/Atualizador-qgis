"""Gera o ZIP instalável do Atualizer usando apenas a biblioteca padrão."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

PASTA = Path(__file__).resolve().parent
SAIDA = PASTA / "distribuicao" / "Atualizer.zip"
PLUGIN = "atualizer_plugin"
ARQUIVOS = (
    "__init__.py", "metadata.txt", "atualizer_plugin.py", "fontes.py",
    "sincronizar.py", "mapa.svg", "engrenagem.svg", "LEIA-ME.txt",
)


def pacote(destino=SAIDA):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destino, "w") as zipado:
        for nome in ARQUIVOS:
            # Normalizar quebras de linha e datas mantém o ZIP estável entre clones.
            item = ZipInfo(f"{PLUGIN}/{nome}")
            item.external_attr = 0o100644 << 16
            texto = (PASTA / nome).read_text(encoding="utf-8")
            zipado.writestr(item, texto.encode("utf-8"), compress_type=ZIP_DEFLATED)
        pasta = ZipInfo(f"{PLUGIN}/erros/")
        pasta.external_attr = (0o40755 << 16) | 0x10
        zipado.writestr(pasta, b"")
    return destino


if __name__ == "__main__":
    print(pacote())
