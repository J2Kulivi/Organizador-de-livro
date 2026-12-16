import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, ChevronLeft, ChevronRight, Upload, ZoomIn, ZoomOut } from 'lucide-react';
import { PdfThumbnailRenderer } from './lib/pdfRenderer';
import {
  ImpositionResult,
  PAPER_SIZES_MM,
  generateImposedPdfBytes,
  generateReportPdfBytes,
  getPaperDimensionsMm,
  getPdfPageCount,
  pageLabel,
  triggerPdfDownload,
} from './lib/pdfTools';

type Scope = 'all' | 'body_only' | 'cover_only';
type Side = 'front' | 'back';

export default function App() {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const rendererRef = useRef<PdfThumbnailRenderer | null>(null);

  const [pdfFileName, setPdfFileName] = useState<string | null>(null);
  const [pdfBytes, setPdfBytes] = useState<ArrayBuffer | null>(null);
  const [pdfPageCount, setPdfPageCount] = useState<number | null>(null);
  const [pdfVersion, setPdfVersion] = useState<number>(0);

  const [leftThumb, setLeftThumb] = useState<string | null>(null);
  const [rightThumb, setRightThumb] = useState<string | null>(null);
  const [thumbLoading, setThumbLoading] = useState<boolean>(false);
  const [zoomPct, setZoomPct] = useState<number>(100);

  const [pageCount, setPageCount] = useState<number>(22);
  const [bindingMode, setBindingMode] = useState<'saddle_stitch' | 'perfect_bound'>('saddle_stitch');
  const [signatureSize, setSignatureSize] = useState<number>(16);
  const [spineThicknessMm, setSpineThicknessMm] = useState<number>(3.0);

  const [paperName, setPaperName] = useState<string>('A3');
  const [customWidthMm, setCustomWidthMm] = useState<number>(420);
  const [customHeightMm, setCustomHeightMm] = useState<number>(297);

  const [cropMarks, setCropMarks] = useState<boolean>(true);
  const [rotateBack180, setRotateBack180] = useState<boolean>(false);
  const [manualBlanks, setManualBlanks] = useState<string>('');

  const [coverLock, setCoverLock] = useState<boolean>(true);
  const [separateCover, setSeparateCover] = useState<boolean>(false);
  const [blankInsideFront, setBlankInsideFront] = useState<boolean>(false);
  const [blankInsideBack, setBlankInsideBack] = useState<boolean>(false);

  const [scope, setScope] = useState<Scope>('all');
  const [side, setSide] = useState<Side>('front');
  const [sheetIndex, setSheetIndex] = useState<number>(0);

  const [data, setData] = useState<ImpositionResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [exporting, setExporting] = useState<boolean>(false);

  useEffect(() => {
    rendererRef.current = new PdfThumbnailRenderer(64);
    return () => {
      void rendererRef.current?.dispose();
    };
  }, []);

  const calculateImposition = useCallback(async () => {
    try {
      setErrorMsg(null);
      const response = await fetch('/api/impose', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          page_count: pageCount,
          binding_mode: bindingMode,
          signature_size: signatureSize,
          manual_blanks: manualBlanks,
          blank_inside_front_cover: blankInsideFront,
          blank_inside_back_cover: blankInsideBack,
          separate_cover: separateCover,
          spine_thickness_mm: spineThicknessMm,
          cover_lock: coverLock,
        }),
      });
      const payload = await response.json();
      if (!response.ok) {
        setErrorMsg(payload.error || 'Erro ao calcular imposição.');
        return;
      }
      setData(payload as ImpositionResult);
      setSheetIndex(0);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Erro ao comunicar com o servidor.');
    }
  }, [
    pageCount,
    bindingMode,
    signatureSize,
    manualBlanks,
    blankInsideFront,
    blankInsideBack,
    separateCover,
    spineThicknessMm,
    coverLock,
  ]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void calculateImposition();
    }, 150);
    return () => clearTimeout(timer);
  }, [calculateImposition]);

  const handleBindingChange = (nextMode: 'saddle_stitch' | 'perfect_bound') => {
    setBindingMode(nextMode);
    if (nextMode === 'perfect_bound' && !separateCover) {
      setSeparateCover(true);
    }
  };

  const handleSeparateCoverChange = (checked: boolean) => {
    setSeparateCover(checked);
    if (!checked && (scope === 'body_only' || scope === 'cover_only')) {
      setScope('all');
    }
  };

  const handleScopeSelect = (nextScope: Scope) => {
    if ((nextScope === 'body_only' || nextScope === 'cover_only') && !separateCover) {
      setSeparateCover(true);
    }
    setScope(nextScope);
    setSheetIndex(0);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const buffer = await file.arrayBuffer();
      const count = await getPdfPageCount(buffer.slice(0));
      if (count < 1) {
        setErrorMsg('O ficheiro PDF não contém páginas.');
        return;
      }
      if (rendererRef.current) {
        await rendererRef.current.load(buffer);
      }
      setPdfFileName(file.name);
      setPdfBytes(buffer);
      setPdfPageCount(count);
      setPdfVersion((v) => v + 1);
      setPageCount(count);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Falha ao ler o arquivo PDF.');
    } finally {
      e.target.value = '';
    }
  };

  const [paperW, paperH] = useMemo(
    () => getPaperDimensionsMm(paperName, customWidthMm, customHeightMm),
    [paperName, customWidthMm, customHeightMm]
  );

  const canExportImposed = Boolean(
    data && pdfBytes && pdfPageCount !== null && pdfPageCount === pageCount
  );

  const pageCountMismatch = Boolean(
    pdfBytes && pdfPageCount !== null && pdfPageCount !== pageCount
  );

  const handleExportReport = async () => {
    if (!data) return;
    setExporting(true);
    try {
      const paperDesc = `${paperName} (${Math.round(paperW)}×${Math.round(paperH)} mm)`;
      const bindingLabel =
        bindingMode === 'perfect_bound' ? 'Lombada quadrada (colada)' : 'Grampo ao meio';
      const bytes = await generateReportPdfBytes(data, paperDesc, bindingLabel);
      triggerPdfDownload(bytes, 'booklet_relatorio.pdf');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Erro ao gerar relatório PDF.');
    } finally {
      setExporting(false);
    }
  };

  const handleExportImposed = async () => {
    if (!data || !pdfBytes) return;
    setExporting(true);
    try {
      const bytes = await generateImposedPdfBytes(pdfBytes, data, {
        paperName,
        customWidthMm,
        customHeightMm,
        cropMarks,
        foldMark: cropMarks,
        rotateBack180,
        applyCreep: bindingMode !== 'perfect_bound',
        exportScope: scope,
      });
      const base = (pdfFileName ?? 'documento').replace(/\.pdf$/i, '');
      const suffix = scope === 'body_only' ? '_miolo' : scope === 'cover_only' ? '_capa' : '_imposto';
      triggerPdfDownload(bytes, `${base}${suffix}.pdf`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Erro ao gerar PDF imposto.');
    } finally {
      setExporting(false);
    }
  };

  const effectiveScope: Scope = scope === 'cover_only' && data?.cover ? 'cover_only' : scope;
  const sheets = data?.sheets ?? [];
  const activeSheet = sheets[Math.min(sheetIndex, Math.max(0, sheets.length - 1))];

  // Preview tokens
  let previewLeft: string | number = '—';
  let previewRight: string | number = '—';
  let previewCaption = 'Sem dados para pré-visualizar';

  if (data) {
    if (effectiveScope === 'cover_only' && data.cover) {
      if (side === 'front') {
        previewLeft = data.cover.back_cover;
        previewRight = data.cover.front_cover;
        previewCaption = `Capa (Exterior) · ${pageLabel(previewLeft)} | Lombada ${data.cover.spine_mm.toFixed(1)} mm | ${pageLabel(previewRight)}`;
      } else {
        previewLeft = data.cover.inside_front ?? 'SEM IMPRESSÃO';
        previewRight = data.cover.inside_back ?? 'SEM IMPRESSÃO';
        previewCaption = `Capa (${rotateBack180 ? 'Verso 180°' : 'Verso'}) · ${pageLabel(previewLeft)} | ${pageLabel(previewRight)}`;
      }
    } else if (activeSheet) {
      const pair = side === 'front' ? activeSheet.front : activeSheet.back;
      const rotated = side === 'back' && rotateBack180;
      previewLeft = rotated ? pair[1] : pair[0];
      previewRight = rotated ? pair[0] : pair[1];
      const sideLabel = side === 'front' ? 'Frente' : rotated ? 'Verso (180°)' : 'Verso';
      previewCaption = `Folha ${activeSheet.sheet} · ${sideLabel} · ${pageLabel(previewLeft)} | ${pageLabel(previewRight)}`;
    } else {
      previewCaption = 'Sem folhas de miolo para pré-visualizar';
    }
  }

  const coverShortText = data?.cover
    ? `Capa separada · lombada ${data.cover.spine_mm.toFixed(1)} mm`
    : coverLock
      ? 'Capa bloqueada na folha 1'
      : 'Capa integrada ao miolo';

  useEffect(() => {
    let cancelled = false;
    const renderer = rendererRef.current;

    if (!pdfBytes || !renderer || pdfVersion === 0) {
      setLeftThumb(null);
      setRightThumb(null);
      setThumbLoading(false);
      return;
    }

    const leftNum = typeof previewLeft === 'number' ? previewLeft : null;
    const rightNum = typeof previewRight === 'number' ? previewRight : null;

    if (leftNum === null && rightNum === null) {
      setLeftThumb(null);
      setRightThumb(null);
      setThumbLoading(false);
      return;
    }

    setThumbLoading(true);
    Promise.all([
      leftNum !== null ? renderer.renderPage(leftNum, 520) : Promise.resolve(null),
      rightNum !== null ? renderer.renderPage(rightNum, 520) : Promise.resolve(null),
    ])
      .then(([leftImg, rightImg]) => {
        if (cancelled) return;
        setLeftThumb(leftImg);
        setRightThumb(rightImg);
      })
      .finally(() => {
        if (!cancelled) setThumbLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [pdfBytes, pdfVersion, previewLeft, previewRight]);

  const renderPreviewSlot = (
    token: string | number,
    thumbUrl: string | null
  ) => {
    const isNumbered = typeof token === 'number';
    const isRotated = side === 'back' && rotateBack180 && isNumbered;

    if (!isNumbered) {
      return (
        <div className="w-full h-full rounded border border-dashed border-slate-200 bg-slate-50/70 flex items-center justify-center p-2">
          <span className="text-[11px] font-semibold text-slate-400">{pageLabel(token)}</span>
        </div>
      );
    }

    if (pdfBytes && thumbUrl) {
      return (
        <div className="w-full h-full rounded border border-slate-200 bg-slate-50 p-1.5 flex flex-col items-center justify-between gap-1 overflow-hidden">
          <div className="relative flex-1 w-full min-h-0 flex items-center justify-center overflow-hidden">
            <img
              src={thumbUrl}
              alt={`Página ${token}`}
              className={`max-w-full max-h-full object-contain shadow-xs transition-transform duration-150 ${
                isRotated ? 'rotate-180' : ''
              }`}
            />
            {isRotated && (
              <span className="absolute top-1 right-1 text-[10px] font-bold text-blue-700 bg-white/90 px-1 rounded">
                180°
              </span>
            )}
          </div>
          <span className="text-xs font-bold text-slate-900 tabular-nums leading-none pb-0.5">
            {pageLabel(token)}
          </span>
        </div>
      );
    }

    if (pdfBytes && thumbLoading) {
      return (
        <div className="w-full h-full rounded border border-slate-200 bg-slate-50 p-2 flex flex-col items-center justify-between">
          <div className="flex-1 w-full flex items-center justify-center">
            <span className="text-[11px] text-slate-400">Renderizando...</span>
          </div>
          <span className="text-xs font-bold text-slate-900 tabular-nums">{pageLabel(token)}</span>
        </div>
      );
    }

    // Modo contagem (sem PDF carregado): silhueta limpa da página + número em destaque
    return (
      <div className="w-full h-full rounded border border-slate-200/80 bg-slate-50/50 p-3 flex flex-col justify-between items-center relative">
        <div className="w-full flex items-center justify-between">
          <span className="h-1.5 w-10 rounded-full bg-slate-200/80" />
          {isRotated && <span className="text-[10px] font-bold text-blue-700">180°</span>}
        </div>
        <div className="w-full flex flex-col gap-1.5 px-2 my-auto opacity-70" aria-hidden="true">
          <span className="h-1.5 w-full rounded-full bg-slate-200" />
          <span className="h-1.5 w-5/6 rounded-full bg-slate-200" />
          <span className="h-1.5 w-4/6 rounded-full bg-slate-200" />
          <span className="h-1.5 w-full rounded-full bg-slate-200/70 mt-1" />
          <span className="h-1.5 w-3/4 rounded-full bg-slate-200/70" />
        </div>
        <span className="text-xl font-bold text-slate-900 tabular-nums leading-none">
          {pageLabel(token)}
        </span>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-[#f4f7fb] text-slate-900 flex flex-col">
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleFileChange}
        className="hidden"
      />

      {/* Barra Superior */}
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-[1340px] mx-auto px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 rounded-[10px] bg-blue-700 flex items-center justify-center text-white shrink-0">
              <BookOpen className="w-5 h-5" strokeWidth={2} />
            </div>
            <div>
              <h1 className="text-[19px] font-bold tracking-tight text-slate-900 leading-tight">
                Booklet Planner
              </h1>
              <p className="text-xs text-slate-500">
                Imposição inteligente para revistas grampeadas e coladas (lombada quadrada)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => void handleExportReport()}
              disabled={!data || exporting}
              className="px-4 py-2 text-xs font-semibold text-slate-900 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer whitespace-nowrap"
            >
              Exportar relatório PDF
            </button>
            <button
              type="button"
              onClick={() => void handleExportImposed()}
              disabled={!canExportImposed || exporting}
              title={
                !pdfBytes
                  ? 'Carregue um PDF original para gerar o PDF imposto.'
                  : pageCountMismatch
                    ? `O PDF carregado tem ${pdfPageCount} páginas, mas o cálculo está para ${pageCount}.`
                    : 'Gerar PDF imposto pronto para impressão.'
              }
              className="px-4 py-2 text-xs font-semibold text-white bg-[#0f1f3d] hover:bg-[#1a2f56] disabled:bg-slate-300 disabled:text-slate-500 rounded-lg transition-colors cursor-pointer whitespace-nowrap"
            >
              Gerar PDF imposto
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-[1340px] w-full mx-auto px-6 py-5 flex flex-col gap-4">
        {/* Cartão 01: Configuração da imposição */}
        <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-[0_2px_10px_rgba(15,23,42,0.04)] flex flex-col gap-4">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <span className="px-2 py-0.5 rounded-md bg-blue-50 text-blue-700 text-xs font-bold tabular-nums">
                01
              </span>
              <h2 className="text-sm font-bold text-slate-900">Configuração da imposição</h2>
            </div>
            <span className="text-xs text-slate-500">Arquivo, papel e acabamento</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
            {/* PDF carregado */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-700">PDF carregado</label>
              <div className="flex items-center gap-2">
                <div className="flex-1 min-w-0 px-3 py-2 text-xs text-slate-500 bg-slate-50 border border-slate-200 rounded-lg truncate">
                  {pdfFileName ? `${pdfFileName} (${pdfPageCount} págs.)` : 'Modo contagem · Sem PDF'}
                </div>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-800 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer whitespace-nowrap shrink-0"
                >
                  <Upload className="w-3.5 h-3.5" />
                  <span>Carregar PDF</span>
                </button>
              </div>
            </div>

            {/* Número de páginas */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="page-count-input" className="text-xs font-semibold text-slate-700">
                Número de páginas
              </label>
              <input
                id="page-count-input"
                type="number"
                min={1}
                max={10000}
                value={pageCount}
                onChange={(e) => {
                  const val = Math.max(1, Math.min(10000, Number(e.target.value) || 1));
                  setPageCount(val);
                }}
                className="w-full px-3 py-2 text-xs text-slate-900 bg-white border border-slate-300 rounded-lg focus:outline-none focus:border-blue-700 tabular-nums"
              />
            </div>

            {/* Tipo de encadernação */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="binding-select" className="text-xs font-semibold text-slate-700">
                Tipo de encadernação
              </label>
              <select
                id="binding-select"
                value={bindingMode}
                onChange={(e) =>
                  handleBindingChange(e.target.value as 'saddle_stitch' | 'perfect_bound')
                }
                className="w-full px-3 py-2 text-xs text-slate-900 bg-white border border-slate-300 rounded-lg focus:outline-none focus:border-blue-700"
              >
                <option value="saddle_stitch">Grampo ao meio</option>
                <option value="perfect_bound">Lombada quadrada (colada)</option>
              </select>
            </div>

            {/* Caderno / Lombada */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-700">Caderno / Lombada</label>
              <div className="grid grid-cols-2 gap-2">
                <select
                  aria-label="Tamanho do caderno"
                  disabled={bindingMode !== 'perfect_bound'}
                  value={signatureSize}
                  onChange={(e) => setSignatureSize(Number(e.target.value))}
                  className="px-2.5 py-2 text-xs text-slate-900 bg-white border border-slate-300 rounded-lg disabled:bg-slate-50 disabled:text-slate-400 focus:outline-none focus:border-blue-700"
                >
                  <option value={4}>4 págs.</option>
                  <option value={8}>8 págs.</option>
                  <option value={16}>16 págs.</option>
                  <option value={32}>32 págs.</option>
                </select>
                <div className="flex items-center px-2.5 py-2 text-xs bg-white border border-slate-300 rounded-lg has-[:disabled]:bg-slate-50 has-[:disabled]:text-slate-400">
                  <span className="text-slate-500 mr-1 whitespace-nowrap">Lomb.:</span>
                  <input
                    aria-label="Espessura da lombada em mm"
                    type="number"
                    min={0}
                    max={60}
                    step={0.5}
                    disabled={bindingMode !== 'perfect_bound' && !separateCover}
                    value={spineThicknessMm}
                    onChange={(e) => setSpineThicknessMm(Math.max(0, Number(e.target.value) || 0))}
                    className="w-full bg-transparent focus:outline-none tabular-nums"
                  />
                  <span className="text-slate-500 ml-1">mm</span>
                </div>
              </div>
            </div>

            {/* Formato de papel */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="paper-select" className="text-xs font-semibold text-slate-700">
                Formato de papel (saída)
              </label>
              <select
                id="paper-select"
                value={paperName}
                onChange={(e) => setPaperName(e.target.value)}
                className="w-full px-3 py-2 text-xs text-slate-900 bg-white border border-slate-300 rounded-lg focus:outline-none focus:border-blue-700"
              >
                {Object.keys(PAPER_SIZES_MM).map((key) => (
                  <option key={key} value={key}>
                    {key}
                  </option>
                ))}
                <option value="Personalizado">Personalizado</option>
              </select>
            </div>

            {/* Dimensões personalizadas */}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-slate-700">Dimensões personalizadas</label>
              <div className="grid grid-cols-2 gap-2">
                <div className="flex items-center px-2.5 py-2 text-xs bg-white border border-slate-300 rounded-lg has-[:disabled]:bg-slate-50 has-[:disabled]:text-slate-400">
                  <span className="text-slate-500 mr-1">L:</span>
                  <input
                    aria-label="Largura personalizada em mm"
                    type="number"
                    min={50}
                    max={2000}
                    disabled={paperName !== 'Personalizado'}
                    value={paperName === 'Personalizado' ? customWidthMm : paperW}
                    onChange={(e) => setCustomWidthMm(Math.max(50, Number(e.target.value) || 50))}
                    className="w-full bg-transparent focus:outline-none tabular-nums"
                  />
                  <span className="text-slate-500 ml-1">mm</span>
                </div>
                <div className="flex items-center px-2.5 py-2 text-xs bg-white border border-slate-300 rounded-lg has-[:disabled]:bg-slate-50 has-[:disabled]:text-slate-400">
                  <span className="text-slate-500 mr-1">A:</span>
                  <input
                    aria-label="Altura personalizada em mm"
                    type="number"
                    min={50}
                    max={2000}
                    disabled={paperName !== 'Personalizado'}
                    value={paperName === 'Personalizado' ? customHeightMm : paperH}
                    onChange={(e) => setCustomHeightMm(Math.max(50, Number(e.target.value) || 50))}
                    className="w-full bg-transparent focus:outline-none tabular-nums"
                  />
                  <span className="text-slate-500 ml-1">mm</span>
                </div>
              </div>
            </div>

            {/* Acabamento */}
            <div className="flex flex-col gap-1.5">
              <span className="text-xs font-semibold text-slate-700">Acabamento</span>
              <div className="flex items-center gap-4 h-[34px]">
                <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={cropMarks}
                    onChange={(e) => setCropMarks(e.target.checked)}
                    className="w-4 h-4 rounded accent-blue-700"
                  />
                  <span>Marcas de corte</span>
                </label>
                <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={rotateBack180}
                    onChange={(e) => setRotateBack180(e.target.checked)}
                    className="w-4 h-4 rounded accent-blue-700"
                  />
                  <span>Girar verso 180°</span>
                </label>
              </div>
            </div>

            {/* Brancas manuais */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="manual-blanks-input" className="text-xs font-semibold text-slate-700">
                Brancas manuais (opcional)
              </label>
              <input
                id="manual-blanks-input"
                type="text"
                value={manualBlanks}
                onChange={(e) => setManualBlanks(e.target.value)}
                placeholder="Ex.: 5,12 · vazio = ajuste automático"
                className="w-full px-3 py-2 text-xs text-slate-900 bg-white border border-slate-300 rounded-lg placeholder:text-slate-400 focus:outline-none focus:border-blue-700"
              />
            </div>
          </div>

          {/* Subpainel de opções de capa */}
          <div className="bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 flex flex-wrap items-center gap-x-6 gap-y-2">
            <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={coverLock}
                disabled={bindingMode === 'perfect_bound' || separateCover}
                onChange={(e) => setCoverLock(e.target.checked)}
                className="w-4 h-4 rounded accent-blue-700"
              />
              <span className={bindingMode === 'perfect_bound' || separateCover ? 'text-slate-400' : ''}>
                Capa bloqueada (1.ª e última juntas)
              </span>
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={separateCover}
                onChange={(e) => handleSeparateCoverChange(e.target.checked)}
                className="w-4 h-4 rounded accent-blue-700"
              />
              <span>Separar capa do miolo</span>
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={blankInsideFront}
                onChange={(e) => setBlankInsideFront(e.target.checked)}
                className="w-4 h-4 rounded accent-blue-700"
              />
              <span>Verso da capa em branco (pág. 2)</span>
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={blankInsideBack}
                onChange={(e) => setBlankInsideBack(e.target.checked)}
                className="w-4 h-4 rounded accent-blue-700"
              />
              <span>Verso da contracapa em branco</span>
            </label>
          </div>

          {/* Rodapé do Cartão 01: Escopo + ações */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-0.5">
            <div className="flex items-center gap-3">
              <span className="text-xs font-medium text-slate-500">Escopo</span>
              <div className="inline-flex items-center gap-1 p-1 bg-slate-100 border border-slate-200 rounded-lg">
                {(
                  [
                    ['all', 'Tudo'],
                    ['body_only', 'Só miolo'],
                    ['cover_only', 'Só capa'],
                  ] as const
                ).map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => handleScopeSelect(val)}
                    className={`px-3 py-1 text-xs font-semibold rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                      scope === val
                        ? 'bg-blue-100 text-blue-700'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setManualBlanks('')}
                className="px-3.5 py-2 text-xs font-semibold text-slate-800 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer whitespace-nowrap"
              >
                Limpar brancas manuais
              </button>
              <button
                type="button"
                onClick={() => void calculateImposition()}
                className="px-4 py-2 text-xs font-semibold text-white bg-blue-700 hover:bg-blue-800 rounded-lg transition-colors cursor-pointer whitespace-nowrap"
              >
                Calcular imposição
              </button>
            </div>
          </div>
        </section>

        {/* Faixa escura de resumo */}
        <section className="bg-[#0f1f3d] text-white rounded-xl px-6 py-3.5 grid grid-cols-2 sm:grid-cols-5 gap-4 items-center">
          <div className="sm:border-r sm:border-[#24385c] pr-3">
            <div className="text-xl font-bold tabular-nums">{data?.original_pages ?? pageCount}</div>
            <div className="text-xs text-slate-400">páginas originais</div>
          </div>
          <div className="sm:border-r sm:border-[#24385c] pr-3">
            <div className="text-xl font-bold tabular-nums">{data?.total_pages ?? '—'}</div>
            <div className="text-xs text-slate-400">páginas totais</div>
          </div>
          <div className="sm:border-r sm:border-[#24385c] pr-3">
            <div className="text-xl font-bold tabular-nums">{sheets.length}</div>
            <div className="text-xs text-slate-400">folhas de miolo</div>
          </div>
          <div className="sm:border-r sm:border-[#24385c] pr-3">
            <div className="text-xl font-bold tabular-nums">{data?.blank_count ?? 0}</div>
            <div className="text-xs text-slate-400">brancas</div>
          </div>
          <div className="col-span-2 sm:col-span-1">
            <div className="text-xs font-bold text-white">
              {bindingMode === 'perfect_bound' ? 'Lombada quadrada' : 'Grampo ao meio'} · Saída{' '}
              {paperName}
            </div>
            <div className="text-xs text-slate-400 mt-0.5">{coverShortText}</div>
          </div>
        </section>

        {(errorMsg || pageCountMismatch) && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
            {errorMsg ??
              `Aviso: o PDF carregado tem ${pdfPageCount} páginas, mas a contagem configurada é ${pageCount}. Ajuste o número de páginas ou carregue outro PDF para exportar.`}
          </div>
        )}

        {/* Área inferior em 2 colunas: 02 Mapa | 03 Pré-visualização */}
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch flex-1">
          {/* Cartão 02: Mapa de imposição */}
          <div className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl p-5 shadow-[0_2px_10px_rgba(15,23,42,0.04)] flex flex-col gap-3">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <span className="px-2 py-0.5 rounded-md bg-blue-50 text-blue-700 text-xs font-bold tabular-nums">
                  02
                </span>
                <h2 className="text-sm font-bold text-slate-900">Mapa de imposição</h2>
              </div>
              <span className="px-2.5 py-1 rounded-md bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-600 tabular-nums">
                {sheets.length} {sheets.length === 1 ? 'folha' : 'folhas'}
              </span>
            </div>

            <p className="text-xs text-slate-500">Frente e verso por folha, na ordem de impressão.</p>

            <div className="rounded-xl border border-slate-200 overflow-x-auto flex-1">
              <table className="w-full text-center text-xs border-collapse tabular-nums">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
                    <th className="py-2.5 px-2">Folha</th>
                    <th className="py-2.5 px-2">Cad.</th>
                    <th className="py-2.5 px-2">Frente (E | D)</th>
                    <th className="py-2.5 px-2">Verso (E | D)</th>
                    <th className="py-2.5 px-2">Creep</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {effectiveScope === 'cover_only' && data?.cover ? (
                    <tr className="bg-blue-50/80 text-blue-700 font-semibold">
                      <td className="py-2.5 px-2">Capa</td>
                      <td className="py-2.5 px-2">Capa</td>
                      <td className="py-2.5 px-2 font-mono">
                        {pageLabel(data.cover.back_cover)} | {pageLabel(data.cover.front_cover)}
                      </td>
                      <td className="py-2.5 px-2 font-mono">
                        {data.cover.inside_front || data.cover.inside_back
                          ? `${pageLabel(data.cover.inside_front)} | ${pageLabel(data.cover.inside_back)}`
                          : '—'}
                      </td>
                      <td className="py-2.5 px-2 font-mono">{data.cover.spine_mm.toFixed(2)} mm</td>
                    </tr>
                  ) : (
                    sheets.map((sh, idx) => {
                      const selected = idx === sheetIndex;
                      return (
                        <tr
                          key={sh.sheet}
                          onClick={() => setSheetIndex(idx)}
                          className={`cursor-pointer transition-colors ${
                            selected
                              ? 'bg-blue-50/90 text-blue-700 font-semibold'
                              : 'hover:bg-slate-50 text-slate-700'
                          }`}
                        >
                          <td className="py-2.5 px-2">{sh.sheet}</td>
                          <td className="py-2.5 px-2">C{sh.signature}</td>
                          <td className="py-2.5 px-2 font-mono">
                            {pageLabel(sh.front[0])} | {pageLabel(sh.front[1])}
                          </td>
                          <td className="py-2.5 px-2 font-mono">
                            {pageLabel(sh.back[0])} | {pageLabel(sh.back[1])}
                          </td>
                          <td className="py-2.5 px-2 font-mono">{sh.creep_mm.toFixed(2)} mm</td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <p className="text-[11px] text-slate-500">E = esquerda · D = direita</p>
          </div>

          {/* Cartão 03: Pré-visualização */}
          <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-5 shadow-[0_2px_10px_rgba(15,23,42,0.04)] flex flex-col gap-3">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <span className="px-2 py-0.5 rounded-md bg-blue-50 text-blue-700 text-xs font-bold tabular-nums">
                  03
                </span>
                <h2 className="text-sm font-bold text-slate-900">Pré-visualização</h2>
              </div>
              <div className="flex items-center gap-2">
                <div className="inline-flex items-center gap-1 bg-slate-100 border border-slate-200 rounded-md px-1.5 py-0.5">
                  <button
                    type="button"
                    aria-label="Diminuir zoom"
                    onClick={() => setZoomPct((z) => Math.max(70, z - 15))}
                    className="p-0.5 text-slate-600 hover:text-slate-900 cursor-pointer"
                  >
                    <ZoomOut className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setZoomPct(100)}
                    className="px-1 text-[11px] font-semibold text-slate-600 tabular-nums cursor-pointer"
                  >
                    {zoomPct}%
                  </button>
                  <button
                    type="button"
                    aria-label="Aumentar zoom"
                    onClick={() => setZoomPct((z) => Math.min(160, z + 15))}
                    className="p-0.5 text-slate-600 hover:text-slate-900 cursor-pointer"
                  >
                    <ZoomIn className="w-3.5 h-3.5" />
                  </button>
                </div>
                <span className="px-2.5 py-1 rounded-md bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-600 tabular-nums">
                  {paperName} · {Math.round(paperW)} × {Math.round(paperH)} mm
                </span>
              </div>
            </div>

            {/* Mesa de luz */}
            <div className="flex-1 min-h-[320px] rounded-xl border border-slate-200 bg-[#eef2f8] p-5 flex flex-col items-center justify-center gap-3 overflow-auto">
              <div
                className="relative bg-white border border-slate-300 rounded shadow-[0_6px_18px_rgba(15,23,42,0.08)] flex items-stretch p-2.5 gap-2 transition-all duration-150"
                style={{
                  width: `${Math.round(4.6 * zoomPct)}px`,
                  maxWidth: '100%',
                  aspectRatio: `${paperW} / ${paperH}`,
                }}
              >
                {/* Marcas de corte nos cantos */}
                {cropMarks && (
                  <>
                    <span className="absolute -top-2 left-0 w-px h-1.5 bg-slate-400" />
                    <span className="absolute top-0 -left-2 w-1.5 h-px bg-slate-400" />
                    <span className="absolute -top-2 right-0 w-px h-1.5 bg-slate-400" />
                    <span className="absolute top-0 -right-2 w-1.5 h-px bg-slate-400" />
                    <span className="absolute -bottom-2 left-0 w-px h-1.5 bg-slate-400" />
                    <span className="absolute bottom-0 -left-2 w-1.5 h-px bg-slate-400" />
                    <span className="absolute -bottom-2 right-0 w-px h-1.5 bg-slate-400" />
                    <span className="absolute bottom-0 -right-2 w-1.5 h-px bg-slate-400" />
                  </>
                )}

                {/* Lado esquerdo */}
                <div className="flex-1 min-w-0 h-full">
                  {renderPreviewSlot(previewLeft, leftThumb)}
                </div>

                {/* Dobra central ou lombada */}
                {effectiveScope === 'cover_only' && data?.cover && data.cover.spine_mm > 0 ? (
                  <div
                    className="border-x border-dashed border-slate-400 bg-slate-100 shrink-0"
                    style={{ width: `${Math.min(36, Math.max(10, data.cover.spine_mm * 2.5))}px` }}
                  />
                ) : (
                  <div className="w-px border-l border-dashed border-slate-300 my-1 shrink-0" />
                )}

                {/* Lado direito */}
                <div className="flex-1 min-w-0 h-full">
                  {renderPreviewSlot(previewRight, rightThumb)}
                </div>
              </div>

              <div className="flex flex-col items-center gap-0.5">
                <p className="text-xs font-medium text-slate-600 tabular-nums">{previewCaption}</p>
                {!pdfBytes && (
                  <p className="text-[11px] text-slate-400">
                    Carregue um PDF para visualizar as miniaturas reais das páginas
                  </p>
                )}
              </div>
            </div>

            {/* Barra de navegação do preview */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                disabled={effectiveScope === 'cover_only' || sheetIndex <= 0}
                onClick={() => setSheetIndex((prev) => Math.max(0, prev - 1))}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-800 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 disabled:opacity-45 cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Anterior</span>
              </button>

              <span className="text-xs font-medium text-slate-600 tabular-nums">
                {effectiveScope === 'cover_only'
                  ? 'Capa'
                  : sheets.length > 0
                    ? `Folha ${sheetIndex + 1} / ${sheets.length}`
                    : 'Folha — / —'}
              </span>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={effectiveScope === 'cover_only' || sheetIndex >= sheets.length - 1}
                  onClick={() => setSheetIndex((prev) => Math.min(sheets.length - 1, prev + 1))}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-800 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 disabled:opacity-45 cursor-pointer"
                >
                  <span>Seguinte</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>

                <div className="inline-flex items-center gap-1 p-1 bg-slate-100 border border-slate-200 rounded-lg">
                  <button
                    type="button"
                    onClick={() => setSide('front')}
                    className={`px-3 py-1 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
                      side === 'front'
                        ? 'bg-blue-100 text-blue-700'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    Frente
                  </button>
                  <button
                    type="button"
                    onClick={() => setSide('back')}
                    className={`px-3 py-1 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
                      side === 'back'
                        ? 'bg-blue-100 text-blue-700'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    Verso
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Rodapé */}
        <footer className="flex flex-wrap items-center justify-between gap-2 pt-1 pb-2 text-[11px] text-slate-500">
          <span className="font-semibold tracking-wider">BOOKLET PLANNER / IMPOSIÇÃO GRÁFICA</span>
          <span>Faça sempre uma prova física antes da produção.</span>
        </footer>
      </main>
    </div>
  );
}
