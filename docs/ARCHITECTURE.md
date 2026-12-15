# Documentação Técnica — BOOKLET PLANNER

Este documento descreve a arquitetura interna, os módulos, os contratos de dados e as regras de negócio do **BOOKLET PLANNER**.

---

## 1. Visão Geral da Arquitetura

A aplicação segue uma separação em três camadas independentes:

1. **Núcleo de cálculo (`core/`)**: funções puras em Python para cálculo de páginas em branco, distribuição em cadernos e pares frente/verso. Não depende de Qt, PyMuPDF nem ReportLab.
2. **Camada de exportação (`exports/`)**: consome o dicionário gerado por `core.imposition.impose_booklet` para produzir o PDF imposto final (PyMuPDF) ou o relatório técnico (ReportLab).
3. **Interface gráfica (`interface/`)**: janela desktop PySide6 responsável por recolher parâmetros, disparar cálculos com *debounce* (180 ms), renderizar a pré-visualização 2-up em memória e executar exportações em `QThreadPool`.

### Fluxo de dados principal

```text
app.py (QApplication)
  └── interface/main_window.py (MainWindow)
        ├── core/page_manager.py::parse_blank_positions()
        ├── core/imposition.py::impose_booklet()  ──► dict de imposição
        │     ├── interface/preview.py::ImpositionPreview (renderização 2-up + cache LRU)
        │     ├── exports/pdf_exporter.py::export_imposition_pdf() (ReportLab, em thread)
        │     └── exports/sheet_renderer.py::build_imposed_pdf() (PyMuPDF, em thread)
```

---

## 2. Módulos e Responsabilidades

### `app.py`
Ponto de entrada da aplicação desktop (`main()`). Inicializa `QApplication` com o estilo `"Fusion"`, instancia `MainWindow` e inicia o loop de eventos Qt.

### `core/calculator.py`
* `calculate_adjustment(page_count: int) -> dict`: calcula o menor múltiplo de 4 maior ou igual a `page_count`, devolvendo `original_pages`, `blank_pages`, `total_pages`, `sheets` e `blank_page_numbers`. Rejeita booleanos, não inteiros e valores `< 1`.

### `core/page_manager.py`
* `parse_blank_positions(text: str) -> list[int]`: converte uma string separada por vírgulas (ex.: `"5, 12"`) numa lista ordenada de inteiros únicos. Lança `ValueError` em entradas inválidas.

### `core/imposition.py`
* `BindingMode(str, Enum)`: modos suportados — `SADDLE_STITCH` (`"saddle_stitch"`) e `PERFECT_BOUND` (`"perfect_bound"`).
* `impose_booklet(...) -> dict`: função central de imposição.
  * **Parâmetros principais:**
    * `page_count`: total de páginas originais (`int >= 1`).
    * `binding_mode`: grampo ao meio ou lombada quadrada.
    * `signature_size`: tamanho do caderno na lombada quadrada (`4`, `8`, `16` ou `32`).
    * `blank_positions`: posições manuais (1-based) de inserção de páginas em branco no miolo.
    * `blank_inside_front_cover` / `blank_inside_back_cover`: quando `separate_cover=False`, inserem páginas em branco após a pág. 1 e antes da última; quando `separate_cover=True`, registam `inside_front` / `inside_back` em `cover` sem deslocar as páginas do miolo.
    * `separate_cover`: separa a 1.ª página (`front_cover`) e a última (`back_cover`) para uma folha dedicada com reserva de lombada (`spine_thickness_mm`).
    * `paper_thickness_mm`: espessura por folha usada no cálculo de *creep* no grampo ao meio (`layers_from_center * paper_thickness_mm`).
    * `flip_mode`: `"long_edge"` (padrão) ou `"short_edge"` (inverte a ordem esquerda/direita do verso).
    * `cover_lock`: no grampo ao meio sem capa separada e sem posições manuais, insere as brancas de preenchimento antes da contracapa para manter a 1.ª e a última página juntas na Folha 1.
  * **Estrutura de retorno (`dict`):**
    * `original_pages`, `total_pages`, `blank_count`, `blank_positions`
    * `binding_mode`, `signature_size`, `separate_cover`, `flip_mode`, `paper_thickness_mm`, `spine_thickness_mm`, `cover_lock`
    * `cover`: `None` ou `{"front_cover", "back_cover", "inside_front", "inside_back", "spine_mm"}`
    * `sheets`: lista de dicionários `{"sheet", "signature", "front": [esq, dir], "back": [esq, dir], "creep_mm", "role"}`
* `page_label(page) -> str`: normaliza tokens numéricos e tokens `"BRANCA N"` para exibição limpa (`"BRANCA"`).

### `exports/sheet_renderer.py`
* `PAPER_SIZES_MM`: dimensões em paisagem (largura × altura em mm) para `A4`, `A3`, `SRA3`, `Carta (Letter)` e `Ofício / Legal`.
* `ImposedPdfOptions`: dataclass imutável com opções de folha (`paper_name`, dimensões personalizadas, `margin_mm`, `gutter_mm`, `crop_marks`, `fold_mark`, `rotate_back_180`, `apply_creep`, `export_scope` em `{"all", "body_only", "cover_only"}`).
* `build_imposed_pdf(...) -> Path`:
  * Valida que o PDF de entrada tem exatamente `original_pages` páginas.
  * Para capa separada (`cover`), usa `effective_gutter = max(gutter, spine_pt)` e desenha duas marcas de vinco paralelas quando `spine_pt > 0`. Se o verso da capa estiver marcado como branco, gera também a página de verso da capa.
  * Para cada folha do miolo, posiciona os dois *slots* (escala proporcional com `show_pdf_page`), aplica deslocamento horizontal de *creep* (`-creep_pt` à esquerda, `+creep_pt` à direita), desenha marcas de corte/dobra e aplica `set_rotation(180)` no verso quando `rotate_back_180=True`.

### `exports/pdf_exporter.py`
* `export_imposition_pdf(...)`: gera relatório técnico em A4 usando ReportLab com metadados do trabalho (escapados contra XML inválido), tabela com capa/lombada e folhas do miolo, além de diagramas vetoriais frente/verso (até 40 entradas).

### `interface/main_window.py`, `interface/preview.py` e `interface/styles.py`
* `MainWindow`: coordena os controlos do formulário, sincroniza o escopo (`Tudo`, `Só miolo`, `Só capa`), bloqueia a exportação do PDF imposto se o utilizador alterar o número de páginas para um valor diferente do PDF carregado e delega exportações para `QThreadPool`.
* `ImpositionPreview`: renderiza as páginas reais do PDF via PyMuPDF com cache LRU (`OrderedDict` indexado por caminho, índice e dimensões em *buckets* de 40 px) e suporta visualização da capa separada (exterior/verso) e rotação de 180° no verso.

---

## 3. Testes e Build

* **Testes unitários (`tests/test_imposition.py`):** cobrem ajuste múltiplo de 4, grampo ao meio com *cover lock*, capa separada com verso em branco e caso limite de 2 páginas, cadernos em lombada quadrada, viragem `short_edge`, validação de entradas inválidas (incluindo booleanos e espessuras negativas) e parser manual.
* **CI/CD (`.github/workflows/build-exe.yaml`):** executa em `windows-latest` com Python 3.12, instala dependências de `requirements.txt`, corre `pytest`, gera `dist/BOOKLET_PLANNER.exe` via PyInstaller e publica artefacto (ou *Release* em tags `v*`).
