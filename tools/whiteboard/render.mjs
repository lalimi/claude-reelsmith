// Render a paper-whiteboard scene to MP4 (or stills).
// Usage: node render.mjs scene.json out.mp4 [--stills 0.5,2,4]
// scene.json: { dur, w, h, canvas:{w,h}, camera:[{t,x,y,z}], items:[...], subs:[{t,e,text}] } — see SKILL.md / README.
import { readFileSync, writeFileSync, mkdirSync, rmSync } from 'fs';
import { createRequire } from 'module';
import { dirname, resolve, join } from 'path';
import { fileURLToPath, pathToFileURL } from 'url';
import { spawn } from 'child_process';

const { chromium } = await import('playwright').catch(() => createRequire(import.meta.url)('playwright'));
const here = dirname(fileURLToPath(import.meta.url));
const [sceneFile, out, flag, times] = process.argv.slice(2);
const scene = JSON.parse(readFileSync(sceneFile, 'utf8'));
const base = dirname(resolve(sceneFile));
for (const it of scene.items) for (const k of ['img']) if (it[k] && !/^(https?|file|data):/.test(it[k])) it[k] = pathToFileURL(resolve(base, it[k])).href;
const W = scene.w || 1080, H = scene.h || 1920, fps = scene.fps || 30;
const fonts = pathToFileURL(join(here, '..', '..', 'engine', 'fonts')).href;
const html = readFileSync(join(here, 'board.html'), 'utf8').replaceAll('FONTS/', fonts + '/');

const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
page.on('pageerror', e => console.error('PAGEERR', e.message));
await page.addInitScript(s => { window.SCENE = s; }, scene);
const tmp = join(base, `.board_${process.pid}.html`);                 // a real file: file:// fonts and images load
writeFileSync(tmp, html);
await page.goto(pathToFileURL(tmp).href, { waitUntil: 'load' });
await page.evaluate(() => window.ready);
rmSync(tmp, { force: true });
if (flag === '--stills') {
  mkdirSync(out, { recursive: true });
  for (const t of times.split(',').map(Number)) {
    await page.evaluate(t => window.render(t), t);
    await page.screenshot({ path: `${out}/board_${t.toFixed(2)}.jpg`, type: 'jpeg', quality: 85 });
  }
} else {
  const n = Math.round(scene.dur * fps);
  const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.render(t), i / fps);
    const buf = await page.screenshot({ type: 'jpeg', quality: 93 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end(); await new Promise(r => ff.on('close', r));
}
await browser.close();
