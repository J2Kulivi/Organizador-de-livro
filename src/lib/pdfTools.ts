import { PDFDocument, PDFPage, StandardFonts, degrees, rgb } from 'pdf-lib';

export type PageToken = number | string;

export interface SheetRow {
  sheet: number;
  signature: number;
  front: [PageToken, PageToken];
  back: [PageToken, PageToken];
  creep_mm: number;
  role: string;
}

export interface CoverInfo {
  front_cover: PageToken;
  back_cover: PageToken;
  inside_front: PageToken | null;
  inside_back: PageToken | null;
  spine_mm: number;
}

export interface ImpositionResult {
  original_pages: number;
  total_pages: number;
  blank_count: number;
  blank_positions: number[];
  binding_mode: 'saddle_stitch' | 'perfect_bound';
  signature_size: number;
  separate_cover: boolean;
  cover: CoverInfo | null;
  flip_mode: 'long_edge' | 'short_edge';
  paper_thickness_mm: number;
  spine_thickness_mm: number;
  cover_lock: boolean;
  sheets: SheetRow[];
}

export interface ImposedExportOptions {
  paperName: string;
  customWidthMm: number;
  customHeightMm: number;
  marginMm?: number;
  gutterMm?: number;
  cropMarks: boolean;
  foldMark: boolean;
  rotateBack180: boolean;
  applyCreep: boolean;
  exportScope: 'all' | 'body_only' | 'cover_only';
}

export const MM_TO_PT = 72.0 / 25.4;

export const PAPER_SIZES_MM: Record<string, [number, number]> = {
  A4: [297.0, 210.0],
  A3: [420.0, 297.0],
  SRA3: [450.0, 320.0],
  'Carta (Letter)': [279.4, 215.9],
  'Ofício / Legal': [355.6, 215.9],
};

export function pageLabel(token: PageToken | null | undefined): string {
  if (token === null || token === undefined) return '—';
  if (typeof token === 'number') return String(token);
  const text = String(token).trim();
  if (text.toUpperCase().startsWith('BRANCA')) return 'BRANCA';
  return text;
}

export function getPaperDimensionsMm(
  paperName: string,
  customW: number,
  customH: number
): [number, number] {
  if (paperName === 'Personalizado') {
    return [Math.max(50, customW), Math.max(50, customH)];
  }
  return PAPER_SIZES_MM[paperName] ?? [420.0, 297.0];
}

export async function getPdfPageCount(bytes: ArrayBuffer): Promise<number> {
  const doc = await PDFDocument.load(bytes, { ignoreEncryption: true });
  return doc.getPageCount();
}

function drawMarks(
  page: PDFPage,
  x0: number,
  y0: number,
  w: number,
  h: number,
  cropMarks: boolean,
  foldMark: boolean,
  spinePt = 0
) {
  const markLen = 5.0 * MM_TO_PT;
  const offset = 1.5 * MM_TO_PT;

  if (cropMarks) {
    const corners: Array<[number, number, number, number]> = [
      [x0, y0, -1, -1],
      [x0 + w, y0, 1, -1],
      [x0, y0 + h, -1, 1],
      [x0 + w, y0 + h, 1, 1],
    ];
    for (const [cx, cy, dx, dy] of corners) {
      page.drawLine({
        start: { x: cx + dx * offset, y: cy },
        end: { x: cx + dx * (offset + markLen), y: cy },
        thickness: 0.5,
        color: rgb(0, 0, 0),
      });
      page.drawLine({
        start: { x: cx, y: cy + dy * offset },
        end: { x: cx, y: cy + dy * (offset + markLen) },
        thickness: 0.5,
        color: rgb(0, 0, 0),
      });
    }
  }

  if (foldMark) {
    const midX = x0 + w / 2;
    const xs = spinePt > 0 ? [midX - spinePt / 2, midX + spinePt / 2] : [midX];
    for (const fx of xs) {
      page.drawLine({
        start: { x: fx, y: y0 - offset - markLen },
        end: { x: fx, y: y0 - offset },
        thickness: 0.4,
        color: rgb(0.35, 0.35, 0.35),
      });
      page.drawLine({
        start: { x: fx, y: y0 + h + offset },
        end: { x: fx, y: y0 + h + offset + markLen },
        thickness: 0.4,
        color: rgb(0.35, 0.35, 0.35),
      });
    }
  }
}

export async function generateImposedPdfBytes(
  srcBytes: ArrayBuffer,
  data: ImpositionResult,
  options: ImposedExportOptions
): Promise<Uint8Array> {
  const [wMm, hMm] = getPaperDimensionsMm(
    options.paperName,
    options.customWidthMm,
    options.customHeightMm
  );
  const sheetW = wMm * MM_TO_PT;
  const sheetH = hMm * MM_TO_PT;
  const margin = (options.marginMm ?? 8.0) * MM_TO_PT;
  const gutter = (options.gutterMm ?? 0.0) * MM_TO_PT;
  const usableW = sheetW - 2 * margin;
  const usableH = sheetH - 2 * margin;

  if (usableW <= gutter || usableH <= 0) {
    throw new Error('Margens ou calha excessivas para o tamanho de papel escolhido.');
  }

  const scope = options.exportScope;
  if (scope === 'cover_only' && !data.cover) {
    throw new Error("Ative 'Separar capa do miolo' antes de exportar apenas a capa.");
  }
  if (scope === 'body_only' && data.sheets.length === 0) {
    throw new Error('Nenhuma folha de miolo encontrada na imposição.');
  }
  if (scope === 'all' && data.sheets.length === 0 && !data.cover) {
    throw new Error('Nenhuma folha encontrada na imposição.');
  }

  const srcDoc = await PDFDocument.load(srcBytes);
  if (srcDoc.getPageCount() !== data.original_pages) {
    throw new Error(
      `O PDF tem ${srcDoc.getPageCount()} páginas, mas a imposição foi calculada para ${data.original_pages} páginas.`
    );
  }

  const outDoc = await PDFDocument.create();
  const embeddedCache = new Map<number, Awaited<ReturnType<typeof outDoc.embedPage>>>();

  const placeSlot = async (
    targetPage: PDFPage,
    token: PageToken,
    slotX: number,
    slotY: number,
    slotW: number,
    slotH: number,
    shiftXPt = 0
  ) => {
    if (typeof token !== 'number') return;
    const idx = token - 1;
    if (idx < 0 || idx >= srcDoc.getPageCount()) {
      throw new Error(`Página ${token} inexistente no PDF carregado.`);
    }
    let embedded = embeddedCache.get(idx);
    if (!embedded) {
      embedded = await outDoc.embedPage(srcDoc.getPage(idx));
      embeddedCache.set(idx, embedded);
    }
    const scale = Math.min(slotW / embedded.width, slotH / embedded.height);
    const drawW = embedded.width * scale;
    const drawH = embedded.height * scale;
    const x = slotX + (slotW - drawW) / 2 + shiftXPt;
    const y = slotY + (slotH - drawH) / 2;
    targetPage.drawPage(embedded, { x, y, width: drawW, height: drawH });
  };

  if ((scope === 'all' || scope === 'cover_only') && data.cover) {
    const spinePt = Math.max(0, data.cover.spine_mm) * MM_TO_PT;
    const effectiveGutter = Math.max(gutter, spinePt);
    if (usableW <= effectiveGutter) {
      throw new Error('A lombada excede a área útil da folha selecionada.');
    }
    const cSlotW = (usableW - effectiveGutter) / 2;
    const coverPage = outDoc.addPage([sheetW, sheetH]);
    await placeSlot(coverPage, data.cover.back_cover, margin, margin, cSlotW, usableH);
    await placeSlot(
      coverPage,
      data.cover.front_cover,
      margin + cSlotW + effectiveGutter,
      margin,
      cSlotW,
      usableH
    );
    drawMarks(
      coverPage,
      margin,
      margin,
      usableW,
      usableH,
      options.cropMarks,
      options.foldMark,
      spinePt > 0 ? effectiveGutter : 0
    );

    if (data.cover.inside_front !== null || data.cover.inside_back !== null) {
      const coverBack = outDoc.addPage([sheetW, sheetH]);
      drawMarks(
        coverBack,
        margin,
        margin,
        usableW,
        usableH,
        options.cropMarks,
        options.foldMark,
        spinePt > 0 ? effectiveGutter : 0
      );
      if (options.rotateBack180) {
        coverBack.setRotation(degrees(180));
      }
    }
  }

  if (scope !== 'cover_only') {
    const slotW = (usableW - gutter) / 2;
    for (const sh of data.sheets) {
      const creepPt = options.applyCreep ? (sh.creep_mm || 0) * MM_TO_PT : 0;

      const frontPage = outDoc.addPage([sheetW, sheetH]);
      await placeSlot(frontPage, sh.front[0], margin, margin, slotW, usableH, -creepPt);
      await placeSlot(
        frontPage,
        sh.front[1],
        margin + slotW + gutter,
        margin,
        slotW,
        usableH,
        creepPt
      );
      drawMarks(frontPage, margin, margin, usableW, usableH, options.cropMarks, options.foldMark);

      const backPage = outDoc.addPage([sheetW, sheetH]);
      await placeSlot(backPage, sh.back[0], margin, margin, slotW, usableH, -creepPt);
      await placeSlot(
        backPage,
        sh.back[1],
        margin + slotW + gutter,
        margin,
        slotW,
        usableH,
        creepPt
      );
      drawMarks(backPage, margin, margin, usableW, usableH, options.cropMarks, options.foldMark);

      if (options.rotateBack180) {
        backPage.setRotation(degrees(180));
      }
    }
  }

  return outDoc.save();
}

export async function generateReportPdfBytes(
  data: ImpositionResult,
  paperLabel: string,
  bindingLabel: string
): Promise<Uint8Array> {
  const doc = await PDFDocument.create();
  const fontRegular = await doc.embedFont(StandardFonts.Helvetica);
  const fontBold = await doc.embedFont(StandardFonts.HelveticaBold);

  const pageW = 595.28; // A4
  const pageH = 841.89;
  const margin = 42;
  let page = doc.addPage([pageW, pageH]);
  let y = pageH - margin;

  const ensureSpace = (needed: number) => {
    if (y - needed < margin) {
      page = doc.addPage([pageW, pageH]);
      y = pageH - margin;
    }
  };

  page.drawText('BOOKLET PLANNER', {
    x: margin,
    y,
    size: 18,
    font: fontBold,
    color: rgb(0.06, 0.12, 0.24),
  });
  y -= 20;

  page.drawText('Relatório técnico de imposição gráfica', {
    x: margin,
    y,
    size: 11,
    font: fontBold,
    color: rgb(0.11, 0.31, 0.85),
  });
  y -= 24;

  const summary1 = `Páginas originais: ${data.original_pages}   |   Total imposto: ${data.total_pages}   |   Folhas de miolo: ${data.sheets.length}   |   Brancas: ${data.blank_count}`;
  const flipText = data.flip_mode === 'short_edge' ? 'Borda curta' : 'Borda longa (padrão)';
  const summary2 = `Encadernação: ${bindingLabel}   |   Saída: ${paperLabel}   |   Viragem: ${flipText}`;

  page.drawText(summary1, { x: margin, y, size: 9.5, font: fontRegular, color: rgb(0.12, 0.16, 0.23) });
  y -= 15;
  page.drawText(summary2, { x: margin, y, size: 9.5, font: fontRegular, color: rgb(0.12, 0.16, 0.23) });
  y -= 24;

  const colX = [margin, margin + 55, margin + 105, margin + 265, margin + 425];
  const drawHeader = () => {
    page.drawRectangle({
      x: margin,
      y: y - 4,
      width: pageW - margin * 2,
      height: 20,
      color: rgb(0.09, 0.23, 0.38),
    });
    const headers = ['Folha', 'Cad.', 'Frente (E | D)', 'Verso (E | D)', 'Creep / Lomb.'];
    headers.forEach((h, i) => {
      page.drawText(h, { x: colX[i] + 4, y: y + 2, size: 9, font: fontBold, color: rgb(1, 1, 1) });
    });
    y -= 22;
  };

  drawHeader();

  const tableRows: Array<[string, string, string, string, string]> = [];
  if (data.cover) {
    const cFront = `${pageLabel(data.cover.back_cover)} | ${pageLabel(data.cover.front_cover)}`;
    const cBack =
      data.cover.inside_front || data.cover.inside_back
        ? `${pageLabel(data.cover.inside_front)} | ${pageLabel(data.cover.inside_back)}`
        : '—';
    tableRows.push(['Capa', 'Capa', cFront, cBack, `${data.cover.spine_mm.toFixed(2)} mm`]);
  }
  for (const sh of data.sheets) {
    tableRows.push([
      String(sh.sheet),
      `C${sh.signature}`,
      `${pageLabel(sh.front[0])} | ${pageLabel(sh.front[1])}`,
      `${pageLabel(sh.back[0])} | ${pageLabel(sh.back[1])}`,
      `${sh.creep_mm.toFixed(2)} mm`,
    ]);
  }

  tableRows.forEach((row, idx) => {
    ensureSpace(20);
    if (y === pageH - margin) {
      drawHeader();
    }
    if (idx % 2 === 1) {
      page.drawRectangle({
        x: margin,
        y: y - 4,
        width: pageW - margin * 2,
        height: 18,
        color: rgb(0.95, 0.97, 0.99),
      });
    }
    row.forEach((cell, i) => {
      page.drawText(cell, {
        x: colX[i] + 4,
        y: y + 1,
        size: 9,
        font: fontRegular,
        color: rgb(0.06, 0.09, 0.16),
      });
    });
    y -= 18;
  });

  ensureSpace(28);
  y -= 12;
  page.drawText(
    'Nota: confirme sangria, marcas de corte e viragem frente/verso numa prova física antes da tiragem.',
    { x: margin, y, size: 8, font: fontRegular, color: rgb(0.39, 0.45, 0.55) }
  );

  return doc.save();
}

export function triggerPdfDownload(bytes: Uint8Array, filename: string) {
  const blob = new Blob([new Uint8Array(bytes)], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
