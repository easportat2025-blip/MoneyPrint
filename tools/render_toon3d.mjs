import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import puppeteer from 'puppeteer-core';

const [jobPath, outPath, widthArg, heightArg, fpsArg] = process.argv.slice(2);
if (!jobPath || !outPath) {
  console.error('usage: render_toon3d.mjs job.json out.mp4 width height fps');
  process.exit(2);
}

const width = Number(widthArg || 1080);
const height = Number(heightArg || 1920);
const fps = Number(fpsArg || 30);
const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
const root = process.cwd();
const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2',
};

function serveFile(req, res) {
  if (req.url === '/job.json') {
    res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(job));
    return;
  }
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  const target = path.resolve(root, `.${urlPath}`);
  if (!target.startsWith(root + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.writeHead(404);
    res.end('not found');
    return;
  }
  res.writeHead(200, { 'content-type': mime[path.extname(target)] || 'application/octet-stream' });
  fs.createReadStream(target).pipe(res);
}

const server = http.createServer(serveFile);
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;

const ffmpeg = spawn('ffmpeg', [
  '-y',
  '-loglevel', 'error',
  '-f', 'image2pipe',
  '-vcodec', 'png',
  '-framerate', String(fps),
  '-i', '-',
  '-c:v', 'libx264',
  '-preset', 'veryfast',
  '-crf', '20',
  '-pix_fmt', 'yuv420p',
  '-movflags', '+faststart',
  outPath,
]);
let ffmpegError = '';
ffmpeg.stderr.on('data', (chunk) => {
  ffmpegError += chunk.toString();
  if (ffmpegError.length > 4000) ffmpegError = ffmpegError.slice(-4000);
});
const ffmpegClosed = new Promise((resolve, reject) => {
  ffmpeg.on('close', resolve);
  ffmpeg.on('error', reject);
});

let browser;
try {
  browser = await puppeteer.launch({
    executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium',
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--disable-gpu-sandbox',
      '--use-gl=swiftshader',
      '--enable-unsafe-swiftshader',
      '--hide-scrollbars',
      '--mute-audio',
      '--force-device-scale-factor=1',
    ],
  });
  const page = await browser.newPage();
  page.setDefaultTimeout(120000);
  await page.setViewport({ width, height, deviceScaleFactor: 1 });
  page.on('pageerror', (err) => console.error('[pageerror]', err.message));
  page.on('console', (msg) => {
    if (msg.type() === 'error') console.error('[page]', msg.text());
  });
  await page.goto(`http://127.0.0.1:${port}/assets/toon3d/index.html`, {
    waitUntil: 'networkidle0',
    timeout: 60000,
  });
  await page.waitForFunction('window.__ready === true', { timeout: 60000 });

  const totalFrames = Math.max(1, Math.round(Number(job.totalSec || 1) * fps));
  for (let i = 0; i < totalFrames; i += 1) {
    const t = i / fps;
    await page.evaluate((time) => window.renderAt(time), t);
    const shot = await page.screenshot({ type: 'png', optimizeForSpeed: true });
    if (!ffmpeg.stdin.write(shot)) await once(ffmpeg.stdin, 'drain');
    if (i % 150 === 0) console.error(`[toon3d] frame ${i}/${totalFrames}`);
  }
  ffmpeg.stdin.end();
  const code = await ffmpegClosed;
  if (code !== 0) throw new Error(`ffmpeg exited ${code}: ${ffmpegError}`);
  if (!fs.existsSync(outPath) || fs.statSync(outPath).size < 2000) {
    throw new Error(`output missing or too small: ${outPath}`);
  }
  console.error(`[toon3d] done ${totalFrames} frames -> ${outPath}`);
} catch (err) {
  try { ffmpeg.kill('SIGKILL'); } catch {}
  console.error(err?.stack || String(err));
  process.exitCode = 1;
} finally {
  if (browser) await browser.close().catch(() => {});
  server.close();
}
