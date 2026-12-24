// Saves the rendered text and JSON responses of the resort report and blog to data/raw/.
// Uses a temporary browser profile and types nothing. The report page gets one visit; if the site
// blocks it or shows no data, OpenSnow is used instead. A CAPTCHA is never answered or worked around.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const out = path.join(__dirname, '..', 'data', 'raw');
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
const REPORT = 'https://www.tremblant.ca/mountain-village/mountain-report';

async function grab(ctx, name, url) {
  const page = await ctx.newPage(), json = [];
  page.on('response', async r => {
    if (!(r.headers()['content-type'] || '').includes('json')) return;
    try { json.push({ url: r.url(), body: await r.json() }); } catch {}
  });
  const res = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  const reject = page.getByRole('button', { name: /reject all|required only|necessary only|tout refuser|refuser/i }).first();
  await reject.click({ timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(6000);
  fs.writeFileSync(path.join(out, name + '.txt'), await page.innerText('body'));
  fs.writeFileSync(path.join(out, name + '.html'), await page.content());
  fs.writeFileSync(path.join(out, name + '.json'), JSON.stringify(json));
  console.log(name, res.status(), page.url(), json.length, 'json responses');
  return page;
}

async function report(ctx) {
  if (!process.argv.includes('--opensnow'))
  try {
    await grab(ctx, 'report', REPORT);
    const got = JSON.parse(fs.readFileSync(path.join(out, 'report.json')));
    if (got.some(r => new URL(r.url).hostname.endsWith('mtnpowder.com'))) return true;
    console.error('report: no lift or trail data on the official page, using OpenSnow');
  } catch (e) { console.error('report:', e.message.split('\n')[0]); }
  try { await grab(ctx, 'opensnow', 'https://opensnow.com/location/catremblant/snow-report'); return true; }
  catch (e) { console.error('opensnow:', e.message.split('\n')[0]); return false; }
}

async function blog(ctx) {
  try {
    const index = await grab(ctx, 'blog-index', 'https://blogue.tremblant.ca/');
    const links = await index.$$eval('a[href]', as => as.map(a => ({ href: a.href, text: a.innerText.trim() })));
    const post = links.find(l => /snow report|weekend forecast/i.test(l.text) || /snow-report|weekend-forecast/i.test(l.href));
    if (post) { await grab(ctx, 'blog-post', post.href); return true; }
    console.error('blog: no snow report post linked from the index');
  } catch (e) { console.error('blog:', e.message.split('\n')[0]); }
  return false;
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ locale: 'en-CA', viewport: { width: 1280, height: 1600 } });
  const ok = await Promise.all([report(ctx), blog(ctx)]);
  await browser.close();
  const day = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());
  fs.writeFileSync(path.join(out, 'meta.json'), JSON.stringify({ fetched: day }));
  process.exit(ok.every(Boolean) ? 0 : 1);
})();
