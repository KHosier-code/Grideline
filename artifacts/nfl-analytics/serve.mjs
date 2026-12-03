import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { resolve, sep } from 'node:path';
import { promisify } from 'node:util';
import { brotliCompress, constants as zlib, gzip } from 'node:zlib';
import { documentForPath, gameSitemapPaths, injectMetadata, playerSitemapPaths, sitemapPages } from './metadata.mjs';

const root = resolve(import.meta.dirname, 'dist/public');
const port = Number(process.env.PORT);
if (!Number.isInteger(port) || port <= 0) throw new Error('PORT is required');
const mime = { '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.txt': 'text/plain', '.xml': 'application/xml', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json', '.json': 'application/json' };
const compressible = new Set(['.js', '.css', '.svg', '.txt', '.xml', '.webmanifest', '.json']);

// Text is sent compressed (Brotli, else gzip). Static files are compressed once
// and kept; pages are compressed per response. The gateway in deploy/start.mjs
// passes Content-Encoding through untouched.
const brotli = promisify(brotliCompress);
const gzipAsync = promisify(gzip);
const compressedFiles = new Map();
function encodingFor(req) {
  const accepted = String(req.headers['accept-encoding'] || '');
  return /\bbr\b/.test(accepted) ? 'br' : /\bgzip\b/.test(accepted) ? 'gzip' : null;
}
const compress = (encoding, body, quality) => encoding === 'br'
  ? brotli(body, { params: { [zlib.BROTLI_PARAM_QUALITY]: quality, [zlib.BROTLI_PARAM_SIZE_HINT]: body.length } })
  : gzipAsync(body, { level: 9 });
async function compressedFile(filename, encoding, body, mtimeMs) {
  const key = `${encoding}:${filename}`;
  const cached = compressedFiles.get(key);
  if (cached && cached.mtimeMs === mtimeMs) return cached.body;
  const entry = { mtimeMs, body: compress(encoding, body, 11) };
  compressedFiles.set(key, entry);
  entry.body.catch(() => compressedFiles.delete(key));
  return entry.body;
}
// Vite's hashed bundles never change under a name, so browsers may keep them for
// a year. Fonts carry a version in their names. Everything else (icons, the
// share image, robots.txt) is rechecked hourly.
const cacheControlFor = relative => relative.startsWith('assets/') || relative.startsWith('fonts/')
  ? 'public, max-age=31536000, immutable' : 'public, max-age=3600';
const base = `/${(process.env.BASE_PATH || '/').split('/').filter(Boolean).join('/')}`;
const prefix = base === '/' ? '' : base;

// Once PUBLIC_SITE_URL names the live domain (https://probablesports.com), visits
// to the old domain and to www forward to it permanently. /api never reaches
// this server, so scheduled jobs posting to the old domain keep working.
const canonical = process.env.PUBLIC_SITE_URL ? new URL(process.env.PUBLIC_SITE_URL) : null;
const forwardedHosts = new Set(['gridelineanalytics.com', 'www.gridelineanalytics.com',
  ...(canonical && !canonical.hostname.startsWith('www.') ? [`www.${canonical.hostname}`] : [])]);

createServer(async (req, res) => {
  const host = String(req.headers['x-forwarded-host'] || req.headers.host || '').split(',')[0].trim().toLowerCase().replace(/:\d+$/, '');
  if (canonical && host !== canonical.hostname && forwardedHosts.has(host)) {
    res.writeHead(301, { Location: `${canonical.origin}${req.url || '/'}`, 'Cache-Control': 'public, max-age=86400' }).end();
    return;
  }
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405).end(); return; }
  let pathname;
  try { pathname = decodeURIComponent(new URL(req.url || '/', 'http://localhost').pathname); }
  catch { res.writeHead(400).end(); return; }
  if (!pathname.startsWith(`${prefix}/`) && pathname !== prefix) { res.writeHead(404).end(); return; }
  const relative = pathname.slice(prefix.length).replace(/^\/+/, '');
  if (relative.includes('\\') || relative.split('/').includes('..')) { res.writeHead(404).end(); return; }
  const filename = resolve(root, relative);
  if (filename !== root && !filename.startsWith(root + sep)) { res.writeHead(404).end(); return; }
  try {
    if (relative === 'sitemap.xml') {
      const origin = new URL(process.env.PUBLIC_SITE_URL || 'https://probablesports.com').origin;
      // NFL pages always; the /cbb pages join on the college launch date.
      // This week's player and game pages come from the live API and are left out if it can't answer.
      const [players, games] = await Promise.all([playerSitemapPaths(), gameSitemapPaths()]);
      const urls = [...sitemapPages(), ...players, ...games]
        .map(path => `<url><loc>${origin}${prefix}${path}</loc></url>`).join('');
      res.writeHead(200, { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=3600' });
      res.end(req.method === 'HEAD' ? undefined : `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${urls}</urlset>`);
      return;
    }
    if (relative && /\.[a-z0-9]+$/i.test(relative)) {
      const file = await stat(filename);
      if (!file.isFile()) throw new Error('Not a file');
      const ext = relative.slice(relative.lastIndexOf('.'));
      const headers = { 'Content-Type': mime[ext] || 'application/octet-stream', 'Cache-Control': cacheControlFor(relative) };
      const encoding = compressible.has(ext) && file.size > 1024 ? encodingFor(req) : null;
      if (compressible.has(ext)) headers.Vary = 'Accept-Encoding';
      if (req.method === 'HEAD') { res.writeHead(200, headers).end(); return; }
      const body = await readFile(filename);
      if (encoding) {
        const packed = await compressedFile(filename, encoding, body, file.mtimeMs);
        res.writeHead(200, { ...headers, 'Content-Encoding': encoding }).end(packed);
        return;
      }
      res.writeHead(200, headers).end(body);
      return;
    }
    const metadata = await documentForPath(pathname);
    const html = injectMetadata(await readFile(resolve(root, 'index.html'), 'utf8'), metadata);
    // no-cache (revalidate every time) rather than no-store, so the back button can use the back/forward cache.
    const headers = { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-cache', Vary: 'Accept-Encoding' };
    const encoding = encodingFor(req);
    if (req.method === 'HEAD') { res.writeHead(metadata.status, headers).end(); return; }
    if (encoding) {
      res.writeHead(metadata.status, { ...headers, 'Content-Encoding': encoding }).end(await compress(encoding, Buffer.from(html), 5));
      return;
    }
    res.writeHead(metadata.status, headers).end(html);
  } catch {
    res.writeHead(404).end();
  }
}).listen(port, '0.0.0.0');