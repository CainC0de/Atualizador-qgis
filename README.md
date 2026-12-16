# Atualizer 2.1

**[Baixar Atualizer.zip para instalar no QGIS](https://github.com/CainC0de/Atualizador-qgis/releases/latest/download/Atualizer.zip)**

O Atualizer lê as planilhas de Trichogramma e Pulverização aérea diretamente no QGIS. A configuração e a atualização ficam na barra **Atualizer**.

## Instalação e primeiro uso

1. Baixe o arquivo **Atualizer.zip** da seção de arquivos do release. Mantenha o ZIP compactado.
2. No QGIS, acesse **Complementos → Gerenciar e instalar complementos → Instalar a partir do ZIP**. Selecione o arquivo e ative o Atualizer.
3. Abra o projeto com as camadas Galloibug e Pulverização. Se a barra estiver oculta, ative **Exibir → Barras de ferramentas → Atualizer**.
4. ![Engrenagem](engrenagem.svg) Em **Configurações do plugin**, selecione os dois arquivos Excel e clique em **Validar e salvar**. O plugin verifica os cabeçalhos das abas BD e guarda os caminhos para as próximas sessões.
5. ![Mapa](mapa.svg) Salve as alterações no Excel, encerre a edição das camadas e clique em **Atualizar mapa**. Em **Ver detalhes**, confira os talhões, as ordens de serviço e os valores alterados.

**Quem já usa a versão 2.0** pode instalar a nova versão por cima da anterior. Os caminhos salvos para o mesmo usuário do Windows continuam válidos. A partir da versão 2.1, use a engrenagem para trocar as planilhas. Cada pessoa da equipe precisa ter acesso de leitura aos arquivos e de gravação ao GeoPackage.

Consulte o [guia de instalação e restauração](LEIA-ME.txt). O QGIS precisa ter a biblioteca Python `openpyxl` disponível.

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

Cada computador deve usar um perfil com acesso aos arquivos. Para bancos em unidades compartilhadas, coordene as edições e use um único responsável pela atualização por vez. O backup contém todas as tabelas e os relatórios podem conter dados operacionais. Distribua apenas o arquivo `Atualizer.zip`.

## Desenvolvimento

A integração foi validada no QGIS 4.2.3 para Windows com Python 3.12 e openpyxl 3.1.5. O código também contempla Qt 5, sem validação nessa versão.

Para testar e empacotar, execute na raiz do repositório.

```powershell
python -m pip install openpyxl==3.1.5
python -m unittest discover -s tests -v
python empacotar.py
```

O empacotamento usa a biblioteca padrão do Python e gera `distribuicao/Atualizer.zip`, pronto para instalação no QGIS. O arquivo contém os módulos do plugin, os ícones, os metadados, o guia e a pasta de erros vazia.
