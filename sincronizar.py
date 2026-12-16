"""Sincronização atômica das tabelas do GeoPackage. Não depende da interface Qt."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path
import os
import sqlite3

from .fontes import GALLO, PULV, TABELAS

DATA = "Data da última aplicação"
AREA = "Área (ha)"
ETAPAS = [f"{n}ª Liberação" for n in range(1, 6)]
BASE = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "Atualizer"


def atributos(tabela, registros):
    # O número da ordem reinicia. A data-limite identifica o ciclo mais recente.
    limite = max(r.limite for r in registros)
    ordens = {r.ordem for r in registros if r.limite == limite}
    if len(ordens) != 1:
        raise ValueError(f"mais de uma OS com o mesmo limite em {limite:%d/%m/%Y}")
    atuais = [r for r in registros if r.ordem in ordens]
    etapas = {}
    for r in atuais:
        if r.etapa in etapas and etapas[r.etapa].aplicacao != r.aplicacao:
            raise ValueError(f"datas conflitantes na OS {r.ordem}, linhas {etapas[r.etapa].linha} e {r.linha}")
        etapas[r.etapa] = r
    ultimo = max(atuais, key=lambda r: (r.aplicacao or r.limite, r.linha))
    novos = {AREA: ultimo.area}
    if ultimo.nome:
        novos["Nome da Fazenda"] = ultimo.nome
    if ultimo.municipio:
        novos["Município"] = ultimo.municipio
    if tabela == PULV:
        status = "Aplicado" if ultimo.aplicacao else "Pendente"
    else:
        concluidas = {i for i, r in etapas.items() if r.aplicacao}
        for i, campo in enumerate(ETAPAS, 1):
            novos[campo] = "Aplicado" if i in concluidas else "Pendente" if i in etapas else None
        datas = [r.aplicacao for r in atuais if r.aplicacao]
        novos[DATA] = max(datas).isoformat() if datas else None
        completas = 0
        while completas + 1 in concluidas:
            completas += 1
        if completas == max(etapas):
            status = "Finalizado"
        elif completas:
            status = f"{completas}ª Liberação concluída"
        else:
            status = "1ª Liberação pendente"
    novos[f"Situação {tabela}"] = status
    return novos, ultimo.ordem, status


def planejar(con, tabela, registros):
    campos = ["fid", "Fazenda", "Talhão", AREA, "Nome da Fazenda", "Município", f"Situação {tabela}"]
    if tabela == GALLO:
        campos += [DATA] + ETAPAS
    existentes = {r[1] for r in con.execute(f'PRAGMA table_info("{tabela}")')}
    ausentes = set(campos) - existentes
    if ausentes:
        raise ValueError(f"{tabela} – faltam campos no mapa: {', '.join(sorted(ausentes))}")
    colunas = ", ".join(f'"{c}"' for c in campos)
    mapa = defaultdict(list)
    for poligono in con.execute(f'SELECT {colunas} FROM "{tabela}"'):
        mapa[poligono["Fazenda"], poligono["Talhão"]].append(poligono)
    grupos, sem_par, por_id = defaultdict(list), defaultdict(list), {}
    for r in registros:
        chave = (r.fazenda, r.talhao)
        candidatos = mapa.get(chave, [])
        if len(candidatos) > 1:
            candidatos = [p for p in candidatos if p[AREA] is not None and
                          abs(p[AREA] - r.area) < 0.005]
            if len(candidatos) != 1:
                sem_par[chave, f"área ambígua ({r.area:g} ha)"].append(r.linha)
                continue
        if not candidatos:
            sem_par[chave, "sem polígono"].append(r.linha)
            continue
        p = candidatos[0]
        grupos[p["fid"]].append(r)
        por_id[p["fid"]] = p
    avisos = [f"{tabela} • Fazenda {f}, talhão {t} – {motivo} • BD, linhas {', '.join(map(str, linhas))}"
              for ((f, t), motivo), linhas in sem_par.items()]
    if not grupos:
        raise ValueError(f"{tabela} – nenhum talhão da safra encontrado no mapa.\n" + "\n".join(avisos))
    mudancas, detalhes, situacoes, contagens = [], [], Counter(), Counter()
    pendentes = 0
    hectares = 0.0
    for fid, linhas in grupos.items():
        anterior = por_id[fid]
        quem = f"{tabela} • Fazenda {anterior['Fazenda']}, talhão {anterior['Talhão']} • fid {fid}"
        try:
            novos, os_num, status = atributos(tabela, linhas)
        except ValueError as exc:
            raise ValueError(f"{quem} – {exc}") from exc
        situacoes[status] += 1
        if tabela == GALLO:
            if any(novos[k] == "Pendente" for k in ETAPAS):
                pendentes += 1
            previstas = [i for i, k in enumerate(ETAPAS, 1) if novos[k] is not None]
            if max(previstas) != len(previstas):
                avisos.append(f"{quem} • OS {os_num} – sequência incompleta de liberações {previstas}. "
                              "Confira a coluna OPERAÇÃO.")
        alterados = {c: v for c, v in novos.items() if anterior[c] != v}
        if alterados:
            mudancas.append((fid, alterados))
            hectares += novos[AREA]
            contagens.update(alterados.keys())
            campos = " | ".join(f"{c}: {anterior[c] if anterior[c] is not None else '—'} → {v if v is not None else '—'}"
                                 for c, v in alterados.items())
            detalhes.append(f"{quem} • OS {os_num} • {campos}")
    resumo = (f"{tabela}   •   {len(mudancas)} de {len(grupos)} polígonos atualizados"
              f"   •   {hectares:.2f} ha nos polígonos alterados\n".replace(".", ",")
              + "   ·   ".join(f"{k}: {v}" for k, v in sorted(situacoes.items())))
    if tabela == GALLO:
        resumo += f"\nCom liberação pendente na OS: {pendentes}"
    if contagens:
        detalhes.insert(0, f"{tabela} • Campos modificados – " +
                         ", ".join(f"{k} ({v})" for k, v in contagens.items()))
    return mudancas, resumo, detalhes, avisos


def backup(banco, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{banco.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}.gpkg"
    with closing(sqlite3.connect(banco.as_uri() + "?mode=ro", uri=True)) as origem, \
            closing(sqlite3.connect(str(destino))) as copia:
        origem.backup(copia)
        if copia.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError(f"Falha na verificação do backup {destino}")
    return destino


def bloquear_geometria(*args):
    # Os gatilhos RTree exigem esses nomes ao compilar UPDATE, mesmo sem tocar
    # em fid/geom. Se o banco tentar executar uma função espacial, abortar.
    raise RuntimeError("Alteração de geometria não permitida.")


def gravar(con, tabela, mudancas):
    for fid, campos in mudancas:
        atribuicoes = ", ".join(f'"{c}"=?' for c in campos)
        cur = con.execute(f'UPDATE "{tabela}" SET {atribuicoes} WHERE fid=?', (*campos.values(), fid))
        if cur.rowcount != 1:
            raise RuntimeError(f"{tabela} – falha ao atualizar fid {fid}.")
    if mudancas:
        con.execute("UPDATE gpkg_contents SET last_change=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                    "WHERE table_name=?", (tabela,))


def sincronizar(banco, fontes, pasta=None, simular=False):
    banco = Path(banco).resolve(strict=True)
    if not banco.is_file() or banco.suffix.lower() != ".gpkg":
        raise ValueError("Confira o GeoPackage de destino.")
    pasta = pasta or BASE / "backups"
    modo = "ro" if simular else "rw"
    with closing(sqlite3.connect(banco.as_uri() + "?mode=" + modo, uri=True, timeout=2)) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        for nome in ("ST_IsEmpty", "ST_MinX", "ST_MaxX", "ST_MinY", "ST_MaxY"):
            con.create_function(nome, 1, bloquear_geometria)
        con.execute("BEGIN" if simular else "BEGIN IMMEDIATE")
        try:
            planos = {t: planejar(con, t, fontes[t][1]) for t in TABELAS}
            total = sum(len(p[0]) for p in planos.values())
            copia = None
            if total and not simular:
                copia = backup(banco, pasta)
                for t in TABELAS:
                    gravar(con, t, planos[t][0])
            con.commit()
        except Exception:
            con.rollback()
            raise
    ano = fontes[GALLO][0]
    avisos = [msg for p in planos.values() for msg in p[3]]
    detalhes = [msg for p in planos.values() for msg in p[2]]
    resumo = f"Safra {ano}–{ano + 1}  •  Finalização por OS e talhão\n\n"
    resumo += "\n\n".join(p[1] for p in planos.values())
    if avisos:
        resumo += f"\n\n{len(avisos)} aviso(s). Veja os detalhes."
    if copia:
        resumo += f"\n\nBackup salvo em {copia}"
    return total, resumo, detalhes, avisos
