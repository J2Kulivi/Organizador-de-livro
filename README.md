# BOOKLET PLANNER

Aplicação desktop em Python (**PySide6**) para cálculo, pré-visualização em tempo real e geração de imposição gráfica para revistas, livretos e cadernos (grampo ao meio e lombada quadrada).

## Funcionalidades

* **Encadernação flexível:** suporte para **Grampo ao meio** (*saddle-stitch*) e **Lombada quadrada / colada** (*perfect bound*) com divisão em cadernos/assinaturas (`4`, `8`, `16` ou `32` páginas).
* **Importação e imposição real de PDF:** carrega o PDF original, reorganiza as páginas e gera o ficheiro final pronto para impressão/acabamento.
* **Pré-visualização em tempo real:** visualização 2-up com miniaturas reais do PDF carregado (com cache em memória via **PyMuPDF**), alternância **Frente / Verso**, sincronização com a tabela e exibição numérica limpa das páginas.
* **Controlo avançado de capa e páginas em branco:**
  * Bloqueio da 1.ª e última página na Folha 1 (*cover lock*).
  * Separação da capa em relação ao miolo, com cálculo de espessura da lombada (`mm`).
  * Opções dedicadas para deixar o verso da capa (2.ª página) e/ou o verso da contracapa em branco.
  * Cálculo automático do próximo múltiplo de 4 e inserção manual opcional de páginas em branco por posição.
* **Exportação e acabamento:**
  * **Gerar PDF Imposto:** escopos **Tudo (capa + miolo)**, **Só miolo** ou **Só capa**, marcas de corte e dobra, compensação de dobra (*creep*) e rotação de 180° no verso.
  * **Relatório PDF:** geração de relatório técnico com tabela de agrupamento e diagramas vetoriais via **ReportLab**.
* **Formatos de papel:** presets `A3`, `A4`, `SRA3`, `Carta (Letter)`, `Ofício / Legal` e opção **Personalizado** com largura e altura em milímetros.
* **Build automático (.exe):** workflow no GitHub Actions para compilar `BOOKLET_PLANNER.exe` para Windows automaticamente.

## Requisitos

* Windows 10/11
* Python 3.10 ou superior (recomendado 3.12+)

## Instalação

Abra o CMD na pasta raiz do projeto e execute:

```cmd
py -m venv .venv
.venv\Scripts\activate
py -m pip install --upgrade pip
pip install -r requirements.txt
```

## Executar

```cmd
python app.py
```

## Testes

```cmd
python -m unittest discover -s tests -v
```

## Estrutura do repositório

```text
.
├── .github/
│   └── workflows/
│       └── build-exe.yaml
├── .gitignore
├── CHANGELOG.md
├── LICENSE
├── README.md
├── requirements.txt
├── app.py
├── core/
│   ├── calculator.py
│   ├── imposition.py
│   └── page_manager.py
├── exports/
│   ├── pdf_exporter.py
│   └── sheet_renderer.py
├── interface/
│   ├── main_window.py
│   ├── preview.py
│   └── styles.py
└── tests/
    └── test_imposition.py
```

## Regras de imposição

* **Grampo ao meio:** para um total $N$ múltiplo de quatro, na folha $i$ (começando em zero):
  * **Frente:** `[N - 2i, 1 + 2i]`
  * **Verso:** `[2 + 2i, N - 1 - 2i]`
* **Lombada quadrada:** o miolo é dividido sequencialmente em cadernos (`C1`, `C2`, ...) conforme o tamanho de assinatura selecionado, aplicando a mesma lógica de dobra dentro de cada caderno e reservando a espessura da lombada na capa separada.

Os pares estão apresentados da esquerda para a direita.

## Gerar executável (.exe) no GitHub

1. Envie os ficheiros para a raiz do repositório no GitHub (caso faça upload pelo navegador e a pasta `.github/` seja ignorada, crie `.github/workflows/build-exe.yaml` diretamente pelo botão **Add file → Create new file**).
2. Aceda a **Actions → Build Windows EXE → Run workflow** para compilar e descarregar o artefacto `BOOKLET_PLANNER-windows-exe`.
3. Para publicar uma versão oficial com o executável anexado, vá a **Releases → Draft a new release** e crie uma tag no formato `v1.0.0`.

## Nota de produção

Apesar de a aplicação calcular *creep*, marcas de corte/dobra e rotação de verso, a configuração de pinça, sangria e viragem duplex varia conforme o equipamento. **Faça sempre uma prova física para validar orientação e acabamento antes da tiragem final.**

## Licença

Distribuído sob a licença **MIT**. Consulte o ficheiro `LICENSE` para mais detalhes.