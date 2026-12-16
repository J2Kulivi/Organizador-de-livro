import * as pdfjsLib from 'pdfjs-dist';
import type { PDFDocumentLoadingTask, PDFDocumentProxy } from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export class PdfThumbnailRenderer {
  private loadingTask: PDFDocumentLoadingTask | null = null;
  private doc: PDFDocumentProxy | null = null;
  private cache = new Map<number, string>();
  private inFlight = new Map<number, Promise<string | null>>();
  private readonly maxCache: number;

  constructor(maxCache = 64) {
    this.maxCache = maxCache;
  }

  async load(bytes: ArrayBuffer): Promise<number> {
    await this.dispose();
    // Copy buffer so pdf.js worker transfer never detaches the caller's ArrayBuffer
    const copy = new Uint8Array(bytes.slice(0));
    const task = pdfjsLib.getDocument({ data: copy });
    this.loadingTask = task;
    this.doc = await task.promise;
    return this.doc.numPages;
  }

  async renderPage(pageNum: number, maxWidth = 520): Promise<string | null> {
    if (!this.doc) return null;
    if (pageNum < 1 || pageNum > this.doc.numPages) return null;

    const cached = this.cache.get(pageNum);
    if (cached) {
      this.cache.delete(pageNum);
      this.cache.set(pageNum, cached);
      return cached;
    }

    const pending = this.inFlight.get(pageNum);
    if (pending) return pending;

    const promise = (async () => {
      try {
        if (!this.doc) return null;
        const page = await this.doc.getPage(pageNum);
        const baseViewport = page.getViewport({ scale: 1 });
        const scale = Math.max(0.25, Math.min(2.5, maxWidth / Math.max(baseViewport.width, 1)));
        const viewport = page.getViewport({ scale });

        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(viewport.width));
        canvas.height = Math.max(1, Math.round(viewport.height));
        const ctx = canvas.getContext('2d');
        if (!ctx) return null;

        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        await page.render({ canvasContext: ctx, viewport, canvas }).promise;
        const dataUrl = canvas.toDataURL('image/png');

        this.cache.set(pageNum, dataUrl);
        if (this.cache.size > this.maxCache) {
          const oldestKey = this.cache.keys().next().value;
          if (oldestKey !== undefined) {
            this.cache.delete(oldestKey);
          }
        }
        return dataUrl;
      } catch {
        return null;
      } finally {
        this.inFlight.delete(pageNum);
      }
    })();

    this.inFlight.set(pageNum, promise);
    return promise;
  }

  async dispose(): Promise<void> {
    this.cache.clear();
    this.inFlight.clear();
    if (this.loadingTask) {
      try {
        await this.loadingTask.destroy();
      } catch {
        // Ignore cleanup errors
      }
      this.loadingTask = null;
    }
    this.doc = null;
  }
}
