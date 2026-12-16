"""Ações do Atualizer para QGIS 3 (Qt 5) e 4 (Qt 6)."""
from datetime import datetime
from pathlib import Path
import traceback

from qgis.core import QgsApplication, QgsProject, QgsProviderRegistry, QgsTask
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction

from .fontes import CONFIG, ROTULOS, TABELAS, carregar, fontes, salvar
from .sincronizar import BASE, sincronizar

RAIZ = Path(__file__).resolve().parent
TITULO = "Configurações do plugin"


def registrar(texto, erro=True):
    nome = "erros" if erro else "logs"
    agora = datetime.now()
    for pasta in (RAIZ / nome, BASE / nome):
        try:
            pasta.mkdir(exist_ok=True, parents=True)
            arq = pasta / f"{nome}_{agora:%Y%m%d_%H%M%S_%f}.txt"
            arq.write_text(f"Atualizer • {agora:%d/%m/%Y %H:%M:%S}\n{texto}", encoding="utf-8-sig")
            return str(arq)
        except OSError:
            continue
    return "Não foi possível salvar o arquivo. Confira as permissões das pastas."


def destino(projeto):
    camadas = {}
    bancos = set()
    for camada in projeto.mapLayers().values():
        if camada.providerType() != "ogr":
            continue
        uri = QgsProviderRegistry.instance().decodeUri("ogr", camada.source())
        tabela = uri.get("layerName")
        if tabela not in TABELAS:
            continue
        if tabela in camadas:
            raise ValueError(f"Há mais de uma camada {tabela}. Mantenha um único destino no projeto.")
        if not camada.isValid() or camada.subsetString():
            raise ValueError(f"Confira a fonte de {tabela} e remova filtros de subconjunto.")
        if camada.isEditable():
            raise ValueError(f"Encerre a edição de {tabela} antes de atualizar.")
        bancos.add(Path(uri["path"]).resolve(strict=True))
        camadas[tabela] = camada
    if set(camadas) != set(TABELAS) or len(bancos) != 1:
        raise ValueError("Abra o projeto com as tabelas Galloibug e Pulverização do mesmo GeoPackage.")
    return bancos.pop(), camadas


def identificar():
    projeto = QgsProject.instance()
    banco, camadas = destino(projeto)
    return (projeto.fileName(), banco, tuple(camadas[t].id() for t in TABELAS)), camadas


def ler_planilhas(task, dados):
    # A thread de leitura não acessa objetos do projeto nem da interface.
    return fontes(dados)


class Atualizer:
    def __init__(self, iface):
        self.iface = iface
        self.ativo = False
        self.tarefa = None
        self.janela = None
        self.progresso = None

    def initGui(self):
        self.ativo = True
        self.barra = self.iface.addToolBar("Atualizer")
        self.barra.setObjectName("AtualizerToolbar")
        self.acoes = []
        for icone, nome, funcao in (("mapa", "Atualizar mapa", self.run),
                                     ("engrenagem", TITULO, self.configurar)):
            acao = QAction(QIcon(str(RAIZ / f"{icone}.svg")), nome, self.barra)
            acao.setObjectName("Atualizer_" + icone)
            acao.triggered.connect(funcao)
            self.barra.addAction(acao)
            self.iface.addPluginToMenu("Atualizer", acao)
            self.acoes.append(acao)
        self.barra.show()

    def unload(self):
        self.ativo = False
        if self.tarefa is not None:
            self.tarefa.cancel()
        self.limpar()
        if self.janela:
            self.janela.close()
        for acao in self.acoes:
            self.iface.removePluginMenu("Atualizer", acao)
        self.iface.mainWindow().removeToolBar(self.barra)
        self.barra.deleteLater()

    def configurar(self):
        caixa = QDialog(self.iface.mainWindow())
        caixa.setWindowTitle(TITULO)
        caixa.setWindowIcon(self.acoes[1].icon())
        caixa.setMinimumWidth(640)
        layout = QVBoxLayout(caixa)
        layout.setSpacing(12)
        layout.addWidget(QLabel("<h2>Planilhas de origem</h2>"))
        try:
            dados = carregar()
        except Exception as exc:
            registrar(traceback.format_exc())
            QMessageBox.warning(caixa, TITULO, str(exc))
            dados = {}
        campos = {}

        def escolher(campo):
            caminho, _ = QFileDialog.getOpenFileName(caixa, "Selecionar planilha", campo.text(),
                                                      "Planilhas Excel (*.xlsx *.xlsm)")
            if caminho:
                campo.setText(caminho)

        for tabela in TABELAS:
            layout.addWidget(QLabel(ROTULOS[tabela]))
            linha = QHBoxLayout()
            campos[tabela] = QLineEdit(dados.get(tabela, ""))
            linha.addWidget(campos[tabela])
            botao = QPushButton("Procurar…")
            botao.clicked.connect(lambda checked=False, c=campos[tabela]: escolher(c))
            linha.addWidget(botao)
            layout.addLayout(linha)
        texto = QLabel("A aba BD define as liberações de cada talhão. O Galloibug fica finalizado "
                       "quando todas as etapas da OS mais recente têm data de aplicação.")
        texto.setWordWrap(True)
        layout.addWidget(texto)
        acoes = QHBoxLayout()
        acoes.addStretch()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(caixa.reject)
        acoes.addWidget(cancelar)
        confirmar = QPushButton("Validar e salvar")
        confirmar.setDefault(True)

        def salvar_opcoes():
            try:
                salvar({t: campos[t].text() for t in TABELAS})
                caixa.accept()
                self.iface.messageBar().pushSuccess("Atualizer", "Planilhas validadas e salvas.")
            except Exception as exc:
                local = registrar(traceback.format_exc())
                QMessageBox.warning(caixa, TITULO, f"{exc}\n\n{local}")

        confirmar.clicked.connect(salvar_opcoes)
        acoes.addWidget(confirmar)
        layout.addLayout(acoes)
        caixa.exec()
        caixa.deleteLater()

    def limpar(self):
        if self.progresso is not None:
            try:
                self.iface.messageBar().popWidget(self.progresso)
            except RuntimeError:
                pass  # A mensagem já foi fechada pelo usuário.
            self.progresso = None
        self.tarefa = None
        if self.ativo:
            for acao in self.acoes:
                acao.setEnabled(True)

    def mostrar(self, titulo, resumo, detalhes, local):
        if self.janela:
            self.janela.close()
            self.janela.deleteLater()
        self.janela = dlg = QDialog(self.iface.mainWindow())
        dlg.setWindowTitle("Atualizar mapa")
        dlg.setWindowIcon(self.acoes[0].icon())
        dlg.setMinimumWidth(690)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        layout.addWidget(QLabel(f"<h2>{titulo}</h2>"))
        texto = QLabel(resumo)
        texto.setWordWrap(True)
        layout.addWidget(texto)
        extra = QPlainTextEdit()
        extra.setReadOnly(True)
        extra.setPlainText(detalhes + "\n\n" + local)
        extra.hide()
        layout.addWidget(extra)
        linha = QHBoxLayout()
        ver = QPushButton("Ver detalhes")
        ver.setCheckable(True)
        ver.toggled.connect(extra.setVisible)
        linha.addWidget(ver)
        abrir = QPushButton("Abrir relatório")
        abrir.setEnabled(Path(local).is_file())
        abrir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(local)))
        linha.addWidget(abrir)
        linha.addStretch()
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(dlg.close)
        linha.addWidget(fechar)
        layout.addLayout(linha)
        dlg.show()

    def falha(self, exc, gravado=False):
        detalhes = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        local = registrar(detalhes)
        titulo = "Dados gravados • confira a visualização" if gravado else "Atualização interrompida"
        self.mostrar(titulo, f"{exc}\n\n{local}", detalhes, local)

    def run(self):
        if self.tarefa is not None or not self.ativo:
            return
        try:
            if not CONFIG.exists():
                self.configurar()
                if not CONFIG.exists():
                    return
            self.dados = carregar()
            self.alvo, _ = identificar()
            for acao in self.acoes:
                acao.setEnabled(False)
            barra = self.iface.messageBar()
            self.progresso = barra.createMessage("Atualizer", "Lendo as planilhas e conferindo as ordens…")
            barra.pushWidget(self.progresso)
            self.tarefa = QgsTask.fromFunction("Atualizar mapa", ler_planilhas, dados=self.dados,
                                               on_finished=self.concluir)
            QgsApplication.taskManager().addTask(self.tarefa)
        except Exception as exc:
            self.limpar()
            self.falha(exc)

    def concluir(self, erro, resultado=None):
        if not self.ativo:
            return
        gravado = False
        try:
            if erro:
                raise erro
            if resultado is None or self.tarefa.isCanceled():
                return
            alvo, camadas = identificar()
            if alvo != self.alvo or self.dados != carregar():
                raise RuntimeError("O projeto ou as configurações mudaram. Clique novamente para atualizar.")
            total, resumo, detalhes, avisos = sincronizar(alvo[1], resultado)
            gravado = bool(total)
            titulo = f"{total} polígonos atualizados" if total else "Nenhuma mudança nos polígonos encontrados"
            texto = "\n".join(avisos + detalhes)
            if avisos:
                resumo += "\n" + "\n".join(avisos[:3])
            local = registrar(f"{alvo[1]}\n{titulo}\n{resumo}\n\n{texto}", erro=bool(avisos))
            if total:
                for camada in camadas.values():
                    camada.reload()
                    camada.triggerRepaint()
                self.iface.mapCanvas().refresh()
            self.mostrar(titulo, resumo, texto or "Nenhuma alteração necessária.", local)
        except Exception as exc:
            self.falha(exc, gravado)
        finally:
            self.limpar()
