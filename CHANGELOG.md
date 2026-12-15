# Changelog

Todas as alterações relevantes deste projeto serão registadas aqui.

## [1.0.0] - 2026-12-15

### Adicionado
* Imposição para **grampo ao meio** e **lombada quadrada (colada)** com divisão em cadernos/assinaturas (`4`, `8`, `16` e `32` páginas).
* Controlo de capa com bloqueio da 1.ª e última página na Folha 1, separação de capa, cálculo de lombada (`mm`) e opções para verso da capa/contracapa em branco.
* Pré-visualização 2-up em tempo real com cache via **PyMuPDF (`fitz`)**, alternância Frente/Verso, sincronização com a tabela e exibição numérica limpa das páginas.
* Exportação de **PDF Imposto** (escopos **Tudo**, **Só miolo** e **Só capa**, formatos padrão e personalizado, marcas de corte/dobra e rotação de 180° no verso) em `QThreadPool`.
* Exportação de **relatório técnico em PDF** via **ReportLab** com diagramas e estimativa de `creep`.
* Workflow do GitHub Actions para compilar `BOOKLET_PLANNER.exe` em `windows-latest`.