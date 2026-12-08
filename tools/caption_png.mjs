// Render Instagram-style caption overlays as transparent 1080x1920 PNGs.
// Usage: node caption_png.mjs jobs.json   (jobs = [{out, text, style, size, y, anchor, width, weight}])
// style: classic (IG "Classic": white, soft shadow) | outline (TikTok: white with black stroke)
//        | box (black text on white rounded plates) | box-dark (white text on dark plates)
import { readFileSync } from 'fs';
import { createRequire } from 'module';

// the repo's node_modules (reelsmith setup) or a global install found through NODE_PATH
const { chromium } = await import('playwright').catch(() => createRequire(import.meta.url)('playwright'));

const jobs = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const W = 1080, H = 1920;
const FONT = `-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", Inter, "Noto Sans", Arial, sans-serif, "Apple Color Emoji", "Noto Color Emoji"`;

const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

function page(j) {
  const size = j.size || 46, width = Math.round((j.width || 0.84) * W);
  const top = j.anchor === 'bottom' ? `bottom:${Math.round((1 - j.y) * H)}px` : j.anchor === 'center'
    ? `top:${Math.round(j.y * H)}px;transform:translate(-50%,-50%)` : `top:${Math.round(j.y * H)}px`;
  const lines = String(j.text).split('\n').map(esc);
  const st = j.style || 'classic';
  let css = '', body;
  if (st === 'box' || st === 'box-dark') {
    const [bg, fg] = st === 'box' ? ['#fff', '#000'] : ['rgba(0,0,0,.72)', '#fff'];
    css = `.l{display:inline;background:${bg};color:${fg};padding:.12em .38em;border-radius:.28em;
      -webkit-box-decoration-break:clone;box-decoration-break:clone;line-height:1.62}`;
    body = lines.map(l => `<span class="l">${l}</span>`).join('<br>');
  } else {
    css = st === 'outline'
      ? `.c{color:#fff;-webkit-text-stroke:${Math.max(2, size / 14).toFixed(1)}px #000;paint-order:stroke fill;font-weight:${j.weight || 800}}`
      : `.c{color:#fff;text-shadow:0 1px 2px rgba(0,0,0,.35),0 0 10px rgba(0,0,0,.28)}`;
    body = lines.join('<br>');
  }
  return `<!doctype html><meta charset="utf-8"><style>
    html,body{margin:0;width:${W}px;height:${H}px;background:transparent;overflow:hidden}
    .c{position:absolute;left:50%;transform:translateX(-50%);${top};width:${width}px;text-align:center;
       font:${j.weight || 600} ${size}px/1.22 ${FONT};letter-spacing:-.01em;-webkit-font-smoothing:antialiased}
    ${css}</style><div class="c">${body}</div>`;
}

const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const p = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
for (const j of jobs) {
  await p.setContent(page(j));
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: j.out, omitBackground: true });
}
await browser.close();
