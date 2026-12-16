# Atualizer 2.0

**[Baixar o pacote da equipe para Windows](https://github.com/CainC0de/Atualizador-qgis/raw/refs/heads/main/distribuicao/Atualizer-equipe.zip)**

Extraia o pacote e instale o arquivo interno `Atualizer.zip` pelo gerenciador de complementos do QGIS. O pacote também inclui o configurador e o guia de instalação.

Plugin para QGIS com uma ação **Atualizar mapa** e uma engrenagem **Configurações do plugin**. O configurador para Windows usa o mesmo arquivo de preferências. Consulte [as instruções de instalação e restauração](LEIA-ME.txt).

![Ícone de atualização](mapa.svg) **Atualizar mapa** lê as planilhas salvas, verifica os destinos e mostra um resumo da sincronização. O comando **Ver detalhes** identifica cada alteração por fazenda, talhão, fid, OS e valores anteriores e novos.

## Dados de entrada

Selecione os arquivos Excel com a aba `BD` e os cabeçalhos na primeira linha. Não é preciso carregar as planilhas como camadas. Salve e recalcule os arquivos no Excel antes de atualizar. A leitura usa os valores salvos de fórmulas.

| Origem | Campos necessários |
| --- | --- |
| Ambas | SAFRA, OS, FAZENDA, NOME DA FAZENDA, TALHÃO, ÁREA, DATA APLICAÇÃO |
| Trichogramma | OPERAÇÃO, LIMITE 1ª LIBERAÇÃO, MUNICÍPIO |
| Pulverização aérea | LIMITE DE APLICAÇÃO, SITUAÇÃO |

Os arquivos precisam ter a mesma safra mais recente, no formato AAAA-AAAA ou AAAA/AAAA. Os campos de fazenda, talhão e OS devem conter códigos inteiros positivos. As datas podem ser datas do Excel, DD/MM/AAAA ou AAAA-MM-DD.

## Regras de atualização

1. O projeto deve ter exatamente uma camada de cada tabela `Galloibug` e `Pulverização` no mesmo GeoPackage, sem edição ou filtro de subconjunto. Os nomes de exibição das camadas podem mudar.
2. A busca usa fazenda e talhão. Para chaves repetidas no mapa, a área deve coincidir com um único polígono com diferença inferior a 0,005 ha. O relatório registra chaves ambíguas ou ausentes, com as linhas da planilha. Geometrias e polígonos sem registros ficam preservados.
3. A maior data-limite do talhão identifica a OS atual porque a numeração reinicia. Se duas ordens empatarem ou uma etapa trouxer datas conflitantes, a atualização é interrompida.
4. As duas camadas recebem nome da fazenda e área. Galloibug também recebe o município, as liberações, a última data aplicada e a situação. A planilha prevalece mesmo se a data no mapa for mais recente.
5. A quantidade de liberações vem de OPERAÇÃO na OS de cada talhão. Os códigos 1880, 1885, 1890, 2725 e 2730 representam a 1ª até a 5ª etapa. Uma data de aplicação significa Aplicado. Uma etapa cadastrada sem data fica Pendente. Etapas fora da OS ficam vazias. Uma sequência incompleta gera aviso e impede a finalização daquele talhão.
6. A situação mostra a última etapa consecutiva concluída. Com todas as etapas previstas aplicadas, passa a Finalizado. Se a OS só tiver a 1ª cadastrada e aplicada, também ficará Finalizado. **Cadastre todas as etapas previstas antes de sincronizar.**
7. Na pulverização, a data de aplicação define Aplicado ou Pendente. A coluna SITUAÇÃO é conferida quando preenchida. A planilha de pulverização não fornece município, então esse atributo é preservado.

| Etapas da mesma OS | Com data | Situação Galloibug |
| --- | --- | --- |
| 1 a 3 | 1 a 3 | Finalizado |
| 1 a 4 | 1 a 3 | 3ª Liberação concluída |
| 1 a 5 | 1 a 4 | 4ª Liberação concluída |
| 1 a 5 | 1 a 5 | Finalizado |

## Gravação e diagnóstico

A leitura do Excel roda em uma tarefa do QGIS. O plugin verifica novamente o projeto e a configuração antes de gravar. As alterações de atributos usam uma única transação SQLite no GeoPackage. O backup integral passa por `quick_check` antes da gravação. Uma falha na segunda camada desfaz as alterações da primeira. Sem diferenças, o plugin não grava atributos nem cria backup. Não há exclusão automática dos backups. Monitore o espaço disponível.

| Conteúdo | Local no Windows |
| --- | --- |
| Preferências do usuário | `%APPDATA%\Atualizer\config.json` |
| Cópias de segurança | `%LOCALAPPDATA%\Atualizer\backups` |
| Relatórios e avisos | `logs` e `erros` na pasta do plugin |
| Alternativa se a pasta do plugin estiver bloqueada | `%LOCALAPPDATA%\Atualizer\logs` ou `erros` |

Cada computador deve usar um perfil com acesso aos arquivos. Para bancos em unidades compartilhadas, coordene as edições e use um único responsável pela atualização por vez. O backup contém todas as tabelas e os relatórios podem conter dados operacionais. Distribua apenas o pacote da equipe.

## Desenvolvimento

A integração foi validada no QGIS 4.2.3 para Windows com Python 3.12 e openpyxl 3.1.5. O código também contempla Qt 5, sem validação nessa versão. Para testar e empacotar no Windows, execute na raiz do repositório com um ambiente Python que inclua Tk.

```powershell
python -m pip install openpyxl==3.1.5 pyinstaller==6.22.3
python -m unittest discover -s tests -v
python empacotar.py
```

O script gera `dist/Atualizer.zip`, `dist/Configurações do plugin.exe` e `dist/Atualizer-equipe.zip`. Para gerar somente o plugin use `python empacotar.py --somente-plugin`. O ZIP do plugin contém uma lista explícita de módulos e ícones. O instalador do QGIS recebe o ZIP interno. O executável funciona sem um Python separado e não instala dependências no QGIS.
