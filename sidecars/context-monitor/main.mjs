// Sidecar backend for the Antigravity Context Monitor panel.
//
// Serves the auxiliary panel UI and /api/report, invoking context_parser.py
// on the open conversation's SQLite database (read-only) only when the file
// or WAL has changed. Fetches native model context windows live from the
// Antigravity language server (GetAvailableModels).

import { execFile } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import https from 'node:https';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Response, SidecarApp } from 'sidecar_sdk';

const HERE = dirname(fileURLToPath(import.meta.url));
const PARSER_SCRIPT = join(HERE, 'context_parser.py');
const GEMINI_DIR = process.env.ANTIGRAVITY_GEMINI_DIR || join(homedir(), '.gemini');
const CONVERSATIONS_DIR = join(GEMINI_DIR, 'antigravity', 'conversations');
const DATA_DIR = process.env.ANTIGRAVITY_EXECUTABLE_DATA_DIR || join(HERE, '.data');
const CATALOG_PATH = join(DATA_DIR, 'model-catalog.json');
const CATALOG_TTL_MS = 10 * 60 * 1000;
const MAX_CACHE_ENTRIES = 32;
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const app = new SidecarApp();

// --- Python 3 discovery ------------------------------------------------------

const PYTHON_CANDIDATES = process.platform === 'win32'
  ? [['python', []], ['py', ['-3']], ['python3', []]]
  : [['python3', []], ['python', []]];

let resolvedPython = null;

function execAsync(cmd, args, timeout = 20000) {
  return new Promise((resolve, reject) => {
    execFile(
      cmd,
      args,
      {
        timeout,
        maxBuffer: 16 * 1024 * 1024,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
        windowsHide: true,
      },
      (err, stdout, stderr) => {
        if (err) {
          reject(new Error((stderr || err.message || 'Command failed').trim()));
        } else {
          resolve(stdout);
        }
      },
    );
  });
}

async function findPython() {
  if (resolvedPython) return resolvedPython;
  for (const [cmd, pre] of PYTHON_CANDIDATES) {
    try {
      const out = await execAsync(cmd, [...pre, '--version'], 5000);
      if (/^Python 3\./.test(out.trim())) {
        resolvedPython = { cmd, pre };
        return resolvedPython;
      }
    } catch {
      // Try next candidate
    }
  }
  throw new Error('Python 3 not found on PATH. Install Python 3 and restart Antigravity.');
}

// --- Live model catalog (Language Server) ------------------------------------

let catalogFetchedAt = 0;

function lsRequest(method, body) {
  const addr = (process.env.ANTIGRAVITY_LS_ADDRESS || '').trim();
  const csrf = (process.env.ANTIGRAVITY_CSRF_TOKEN || '').trim();
  if (!addr || !csrf) {
    return Promise.reject(new Error('Language server environment not set'));
  }
  const base = new URL(addr.startsWith('http') ? addr : `http://${addr}`);
  const payload = JSON.stringify(body);
  const transport = base.protocol === 'https:' ? https : http;

  return new Promise((resolve, reject) => {
    const req = transport.request(
      {
        hostname: base.hostname,
        port: base.port,
        path: `/exa.language_server_pb.LanguageServerService/${method}`,
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Connect-Protocol-Version': '1',
          'x-codeium-csrf-token': csrf,
          'Content-Length': Buffer.byteLength(payload),
        },
        timeout: 5000,
        rejectUnauthorized: false,
      },
      (res) => {
        let text = '';
        res.on('data', (chunk) => { text += chunk; });
        res.on('end', () => {
          if (res.statusCode < 200 || res.statusCode >= 300) {
            reject(new Error(`${method}: HTTP ${res.statusCode}`));
            return;
          }
          try {
            resolve(JSON.parse(text));
          } catch (err) {
            reject(err);
          }
        });
      },
    );
    req.on('timeout', () => req.destroy(new Error(`${method}: timeout`)));
    req.on('error', reject);
    req.end(payload);
  });
}

async function refreshCatalog(force = false) {
  if (!force && Date.now() - catalogFetchedAt < CATALOG_TTL_MS && existsSync(CATALOG_PATH)) {
    return;
  }
  catalogFetchedAt = Date.now();
  try {
    const resp = await lsRequest('GetAvailableModels', {
      metadata: { ideName: 'antigravity', extensionName: 'antigravity' },
    });
    const models = resp?.response?.models || resp?.models || {};
    const catalog = {};
    for (const [id, m] of Object.entries(models)) {
      const maxTokens = Number(m?.maxTokens) || 0;
      if (maxTokens > 0) {
        catalog[id] = { maxTokens, displayName: m.displayName || '' };
      }
    }
    if (Object.keys(catalog).length > 0) {
      mkdirSync(DATA_DIR, { recursive: true });
      writeFileSync(CATALOG_PATH, JSON.stringify(catalog));
    }
  } catch (err) {
    console.error('[context-monitor] Model catalog unavailable, using built-in limits:', err.message);
  }
}

// --- Cached report generation ------------------------------------------------

const reportCache = new Map(); // conversationId -> { key, report }

function parseWorkspaceUri(uri) {
  if (!uri || !uri.startsWith('file:')) return '';
  let p = decodeURIComponent(uri.replace(/^file:\/\//, ''));
  if (/^\/[A-Za-z]:/.test(p)) p = p.slice(1);
  return p;
}

function fileStamp(filePath) {
  try {
    const st = statSync(filePath);
    return `${st.mtimeMs}:${st.size}`;
  } catch {
    return '-';
  }
}

function putCache(conversationId, entry) {
  if (reportCache.size >= MAX_CACHE_ENTRIES && !reportCache.has(conversationId)) {
    const oldestKey = reportCache.keys().next().value;
    if (oldestKey) reportCache.delete(oldestKey);
  }
  reportCache.set(conversationId, entry);
}

async function getReport(conversationId, workspaceUri, force = false) {
  if (!UUID_RE.test(conversationId || '')) {
    return { error: 'no-conversation' };
  }
  const dbPath = join(CONVERSATIONS_DIR, `${conversationId}.db`);
  if (!existsSync(dbPath)) {
    return { error: 'no-database' };
  }

  await refreshCatalog(force);
  const workspace = parseWorkspaceUri(workspaceUri);
  const key = [
    fileStamp(dbPath),
    fileStamp(`${dbPath}-wal`),
    workspace,
    fileStamp(CATALOG_PATH),
  ].join('|');

  if (!force) {
    const cached = reportCache.get(conversationId);
    if (cached && cached.key === key) {
      return cached.report;
    }
  }

  const { cmd, pre } = await findPython();
  const args = [...pre, PARSER_SCRIPT, '--db', dbPath, '--json'];
  if (existsSync(CATALOG_PATH)) {
    args.push('--model-catalog', CATALOG_PATH);
  }
  if (workspace) {
    args.push('--workspace', workspace);
  }

  const stdout = await execAsync(cmd, args);
  const result = {
    ...JSON.parse(stdout),
    updatedAt: new Date().toISOString(),
  };
  putCache(conversationId, { key, report: result });
  return result;
}

// --- Routes ------------------------------------------------------------------

app.page('/', () => new Response(readFileSync(join(HERE, 'index.html'), 'utf8'), {
  contentType: 'text/html; charset=utf-8',
}));

app.api('/api/report', async (data) => {
  try {
    const force = data.force === '1' || data.force === 'true';
    return await getReport(data.conversationId, data.workspace, force);
  } catch (err) {
    return { error: 'failed', message: err.message };
  }
}, 'GET');

app.api('/api/health', async () => ({
  ok: true,
  hasCatalog: existsSync(CATALOG_PATH),
  conversationsDir: CONVERSATIONS_DIR,
  cachedConversations: reportCache.size,
}), 'GET');

app.run();
refreshCatalog();
