// Saves the resort blog to data/raw/, and OpenSnow's totals when today's trail list has not
// arrived from the Mac (inbox/official.json). Uses a temporary browser profile and types nothing.
// The resort's mountain report page blocks cloud visits, so it is only read on the Mac.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const out = path.join(__dirname, '..', 'data', 'raw');
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
const nyDay = d => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(d);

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

async function status(ctx) {
  try {
    const official = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'inbox', 'official.json')));
    if (nyDay(new Date(official.captured_at)) === nyDay(new Date()) && !process.argv.includes('--opensnow')) return true;
  } catch {}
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
  const ok = await Promise.all([status(ctx), blog(ctx)]);
  await browser.close();
  fs.writeFileSync(path.join(out, 'meta.json'), JSON.stringify({ fetched: nyDay(new Date()) }));
  process.exit(ok.every(Boolean) ? 0 : 1);
})();
