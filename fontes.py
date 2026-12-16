"""Configuração compartilhada e leitura das duas abas BD, sem depender do QGIS."""
import json
import math
import os
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

GALLO = "Galloibug"
PULV = "Pulverização"
TABELAS = (GALLO, PULV)
ROTULOS = {GALLO: "Trichogramma • Galloibug", PULV: "Pulverização aérea"}
CONFIG = Path(os.getenv("APPDATA") or Path.home() / ".config") / "Atualizer" / "config.json"
CODIGOS = {"1880": 1, "1885": 2, "1890": 3, "2725": 4, "2730": 5}


def carregar():
    if not CONFIG.exists():
        return {GALLO: "", PULV: ""}
    dados = json.loads(CONFIG.read_text(encoding="utf-8"))
    if not isinstance(dados, dict):
        raise ValueError(f"Configuração inválida em {CONFIG}. Salve novamente.")
    return dados


def salvar(dados):
    dados = {t: dados[t].strip() for t in TABELAS}
    for tabela in TABELAS:
        ler(tabela, dados[tabela], apenas_cabecalho=True)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=CONFIG.parent) as arq:
        json.dump(dados, arq, ensure_ascii=False, indent=2)
    os.replace(arq.name, CONFIG)


def normalizar(valor):
    texto = unicodedata.normalize("NFKD", str(valor or "")).upper()
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).split())


def numero(valor):
    if isinstance(valor, bool):
        raise ValueError("valor lógico em coluna numérica")
    n = float(str(valor).strip().replace(",", "."))
    if not math.isfinite(n) or n <= 0:
        raise ValueError(f"número inválido ({valor})")
    return n


def inteiro(valor):
    n = numero(valor)
    if not n.is_integer():
        raise ValueError(f"código fracionário ({valor})")
    return int(n)


def data(valor, epoch):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float)) and 30000 < valor < 90000:
        from openpyxl.utils.datetime import from_excel
        return from_excel(valor, epoch).date()
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(valor).strip(), formato).date()
        except ValueError:
            pass
    raise ValueError(f"data inválida ({valor})")


@dataclass(frozen=True)
class Registro:
    linha: int
    fazenda: int
    talhao: int
    area: float
    nome: str
    municipio: str
    ordem: int
    limite: date
    aplicacao: object
    etapa: int


def cabecalho(aba, tabela):
    comuns = ["SAFRA", "OS", "FAZENDA", "NOME DA FAZENDA", "TALHAO", "AREA", "DATA APLICACAO"]
    especificos = (["OPERACAO", "LIMITE 1A LIBERACAO", "MUNICIPIO"] if tabela == GALLO
                   else ["LIMITE DE APLICACAO", "SITUACAO"])
    nomes = [normalizar(v) for v in next(aba.iter_rows(max_row=1, values_only=True), ())]
    faltam = [k for k in comuns + especificos if nomes.count(k) != 1]
    if faltam:
        raise ValueError("Colunas ausentes ou repetidas na aba BD – " + ", ".join(faltam))
    return {k: nomes.index(k) for k in comuns + especificos}


def converter(tabela, linha, campos, epoch):
    gallo = tabela == GALLO
    limite = data(campos["LIMITE 1A LIBERACAO" if gallo else "LIMITE DE APLICACAO"], epoch)
    valor = campos["DATA APLICACAO"]
    aplicada = None if valor is None or str(valor).strip() == "" else data(valor, epoch)
    etapa = 0
    if gallo:
        operacao = normalizar(campos["OPERACAO"])
        etapa = CODIGOS.get(operacao.split("-")[0].strip())
        if not etapa:
            raise ValueError(f"operação desconhecida ({operacao})")
        rotulo = re.search(r"(\d)\s*A?\s*LIBERACAO", operacao)
        if rotulo and int(rotulo[1]) != etapa:
            raise ValueError(f"operação contraditória ({operacao})")
    else:
        situacao = normalizar(campos["SITUACAO"])
        esperadas = ("APLICADO", "APLICADA") if aplicada else ("A APLICAR", "PENDENTE")
        if situacao and situacao not in esperadas:
            raise ValueError(f"situação {situacao} incompatível com a data. Recalcule e salve o Excel.")
    return Registro(linha, inteiro(campos["FAZENDA"]), inteiro(campos["TALHAO"]),
                    numero(campos["AREA"]), str(campos["NOME DA FAZENDA"] or "").strip(),
                    str(campos.get("MUNICIPIO") or "").strip(), inteiro(campos["OS"]),
                    limite, aplicada, etapa)


def ler(tabela, caminho, apenas_cabecalho=False):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("Instale openpyxl no Python do QGIS para ler os arquivos Excel.") from exc
    arquivo = Path(caminho)
    if not caminho or not arquivo.is_file():
        raise ValueError(f"{tabela} – selecione uma planilha válida em Configurações do plugin. {caminho}")
    try:
        antes = arquivo.stat()
        with arquivo.open("rb") as fd:
            livro = load_workbook(fd, read_only=True, data_only=True, keep_links=False)
            try:
                if "BD" not in livro.sheetnames:
                    raise ValueError("A aba BD não foi encontrada.")
                aba = livro["BD"]
                indices = cabecalho(aba, tabela)
                if apenas_cabecalho:
                    return
                safra = 0
                linhas = []
                for n, valores in enumerate(aba.iter_rows(min_row=2, max_col=max(indices.values()) + 1,
                                                         values_only=True), 2):
                    campos = {k: valores[i] for k, i in indices.items()}
                    if not any(v is not None and v != "" for k, v in campos.items() if k != "SITUACAO"):
                        continue
                    ano = re.fullmatch(r"(\d{4})\s*[-/]\s*(\d{4})", str(campos["SAFRA"]).strip())
                    if not ano or int(ano[2]) != int(ano[1]) + 1:
                        raise ValueError(f"BD, linha {n} – safra inválida ({campos['SAFRA']})")
                    if int(ano[1]) > safra:
                        safra = int(ano[1])
                        linhas.clear()
                    if int(ano[1]) == safra:
                        linhas.append((n, campos))
                if not linhas:
                    raise ValueError("A aba BD está vazia.")
                registros = []
                for n, campos in linhas:
                    try:
                        registros.append(converter(tabela, n, campos, livro.epoch))
                    except (ValueError, TypeError, OverflowError) as exc:
                        raise ValueError(f"BD, linha {n} – {exc}") from exc
            finally:
                livro.close()
        depois = arquivo.stat()
        if (antes.st_mtime_ns, antes.st_size) != (depois.st_mtime_ns, depois.st_size):
            raise ValueError("A planilha mudou durante a leitura. Salve e tente novamente.")
        return safra, registros
    except Exception as exc:
        raise ValueError(f"{tabela} • {arquivo}\n{exc}") from exc


def fontes(dados):
    resultado = {t: ler(t, dados[t]) for t in TABELAS}
    if resultado[GALLO][0] != resultado[PULV][0]:
        raise ValueError("As safras mais recentes das duas planilhas são diferentes. Confira os arquivos.")
    return resultado
