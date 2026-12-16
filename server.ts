import { execFile } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { promisify } from 'node:util';
import express from 'express';

const execFileAsync = promisify(execFile);

const PYTHON_BRIDGE = `
import json, sys
from core.imposition import BindingMode, impose_booklet
from core.page_manager import parse_blank_positions

payload = json.load(sys.stdin)
manual_text = str(payload.get("manual_blanks", "") or "")
manual = parse_blank_positions(manual_text)
mode = BindingMode(payload.get("binding_mode", "saddle_stitch"))
result = impose_booklet(
    page_count=int(payload["page_count"]),
    binding_mode=mode,
    signature_size=int(payload.get("signature_size", 16)),
    blank_positions=manual or None,
    blank_inside_front_cover=bool(payload.get("blank_inside_front_cover", False)),
    blank_inside_back_cover=bool(payload.get("blank_inside_back_cover", False)),
    separate_cover=bool(payload.get("separate_cover", False)),
    paper_thickness_mm=float(payload.get("paper_thickness_mm", 0.10)),
    spine_thickness_mm=float(payload.get("spine_thickness_mm", 0.0)),
    flip_mode=str(payload.get("flip_mode", "long_edge")),
    cover_lock=bool(payload.get("cover_lock", True)),
)
print(json.dumps(result, ensure_ascii=False))
`;

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.post('/api/impose', async (req, res) => {
    try {
      const body = req.body ?? {};
      const pageCount = Number(body.page_count);
      if (!Number.isInteger(pageCount) || pageCount < 1 || pageCount > 10000) {
        res.status(400).json({ error: 'O número de páginas deve ser um inteiro entre 1 e 10000.' });
        return;
      }

      const child = execFileAsync(
        'python3',
        ['-c', PYTHON_BRIDGE],
        {
          cwd: process.cwd(),
          timeout: 5000,
          maxBuffer: 4 * 1024 * 1024,
        }
      );

      // Write JSON payload to Python process stdin
      child.child.stdin?.write(JSON.stringify(body));
      child.child.stdin?.end();

      const { stdout } = await child;
      res.json(JSON.parse(stdout));
    } catch (err) {
      const message =
        err && typeof err === 'object' && 'stderr' in err && typeof err.stderr === 'string' && err.stderr.trim()
          ? err.stderr.trim().split('\n').slice(-1)[0].replace(/^ValueError:\s*/, '')
          : err instanceof Error
            ? err.message
            : 'Erro ao calcular imposição.';
      res.status(400).json({ error: message });
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(process.cwd(), 'dist');
    if (fs.existsSync(distDir)) {
      app.use(express.static(distDir));
      app.get('*', (_req, res) => {
        res.sendFile(path.join(distDir, 'index.html'));
      });
    }
  }

  const PORT = Number(process.env.PORT) || 3000;
  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Booklet Planner server running on http://localhost:${PORT}`);
  });
}

startServer();
