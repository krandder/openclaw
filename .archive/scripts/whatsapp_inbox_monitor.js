#!/usr/bin/env node
/**
 * WhatsApp inbox monitor (prototype) using Baileys.
 *
 * Goal (T9): prove we can authenticate and read incoming messages so Hermes can
 * summarize/recommend replies.
 *
 * Usage:
 *   node scripts/whatsapp_inbox_monitor.js --session .wa_session --out .taskmaster/tasks/wa-messages.jsonl
 *
 * First run will print a QR in the terminal. Scan it with WhatsApp on your phone:
 *   WhatsApp -> Linked devices -> Link a device
 */

const fs = require('fs');
const path = require('path');
const minimist = require('minimist');
const Pino = require('pino');
const {
  makeWASocket,
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
} = require('@whiskeysockets/baileys');

function ensureDir(p) {
  fs.mkdirSync(p, { recursive: true });
}

function appendJsonl(filePath, obj) {
  fs.appendFileSync(filePath, JSON.stringify(obj) + '\n');
}

(async () => {
  const argv = minimist(process.argv.slice(2), {
    string: ['session', 'out'],
    default: {
      session: path.join(process.cwd(), '.wa_session'),
      out: path.join(process.cwd(), '.taskmaster', 'tasks', 'wa-messages.jsonl'),
    },
  });

  ensureDir(argv.session);
  ensureDir(path.dirname(argv.out));

  const logger = Pino({ level: process.env.WA_LOG_LEVEL || 'info' });
  const { state, saveCreds } = await useMultiFileAuthState(argv.session);
  const { version } = await fetchLatestBaileysVersion();

  const sock = makeWASocket({
    auth: state,
    logger,
    version,
    printQRInTerminal: true,
    browser: ['OpenClaw', 'Hermes', '1.0.0'],
  });

  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', (update) => {
    const { connection, lastDisconnect } = update;
    if (connection === 'close') {
      const code = lastDisconnect?.error?.output?.statusCode;
      const reason = code ? `statusCode=${code}` : 'unknown';
      const shouldReconnect = code !== DisconnectReason.loggedOut;
      console.log(`[wa] connection closed (${reason}) reconnect=${shouldReconnect}`);
      if (code === DisconnectReason.loggedOut) {
        console.log('[wa] logged out; delete session folder to re-link:', argv.session);
      }
    } else if (connection === 'open') {
      console.log('[wa] connected. Waiting for incoming messages...');
    }
  });

  sock.ev.on('messages.upsert', (m) => {
    const msgs = m.messages || [];
    for (const msg of msgs) {
      try {
        const key = msg.key || {};
        const pushName = msg.pushName;
        const remoteJid = key.remoteJid;

        const text =
          msg.message?.conversation ||
          msg.message?.extendedTextMessage?.text ||
          msg.message?.imageMessage?.caption ||
          msg.message?.videoMessage?.caption ||
          null;

        const record = {
          ts: new Date().toISOString(),
          remoteJid,
          fromMe: Boolean(key.fromMe),
          pushName,
          messageTimestamp: msg.messageTimestamp?.toString?.() ?? null,
          text,
          messageType: msg.message ? Object.keys(msg.message)[0] : null,
        };

        appendJsonl(argv.out, record);

        // Print only non-self messages to keep noise down.
        if (!record.fromMe) {
          console.log(`[wa] ${record.pushName || remoteJid}: ${record.text || '[non-text message]'}`);
        }
      } catch (err) {
        console.error('[wa] error handling message:', err);
      }
    }
  });

  // Keep process alive.
  process.stdin.resume();
})();
