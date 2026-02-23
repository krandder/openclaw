#!/usr/bin/env node
/*
Personal WhatsApp inbox listener using Baileys (unofficial).
- Pairs a personal WhatsApp account using pairing code (preferred) or QR.
- Logs inbound messages to data/whatsapp/inbox.jsonl for downstream processing.

Security notes:
- This is an unofficial integration; use at your own risk.
- Auth state is stored under data/whatsapp/auth (treat as secrets).
*/

import fs from 'node:fs'
import path from 'node:path'
import process from 'node:process'

import makeWASocket, {
  Browsers,
  DisconnectReason,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys'
import pino from 'pino'
import qrcode from 'qrcode-terminal'

const ROOT = path.resolve(process.cwd())
const AUTH_DIR = path.join(ROOT, 'data/whatsapp/auth')
const INBOX_PATH = path.join(ROOT, 'data/whatsapp/inbox.jsonl')

let OWN_JID = null
const INCLUDE_FROM_ME = process.env.WA_INCLUDE_FROM_ME === '1'

function usage(exitCode = 1) {
  console.error(`Usage:
  node scripts/wa_personal.mjs pair --phone <E164>
  node scripts/wa_personal.mjs listen
  node scripts/wa_personal.mjs tail [--n <N>]

Env:
  WA_PHONE=<E164>  (optional for pair)
`)
  process.exit(exitCode)
}

function parseArgs(argv) {
  const [cmd, ...rest] = argv
  const out = { cmd, phone: null, n: 20 }
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i]
    if (a === '--phone') out.phone = rest[++i] || null
    else if (a === '--n') out.n = Number(rest[++i] || 20)
    else if (a === '-h' || a === '--help') usage(0)
  }
  return out
}

function ensureDir(p) {
  fs.mkdirSync(p, { recursive: true })
}

function appendJsonl(filePath, obj) {
  fs.appendFileSync(filePath, JSON.stringify(obj) + '\n', 'utf8')
}

function safeStr(x) {
  if (x === null || x === undefined) return null
  if (typeof x === 'string') return x
  return String(x)
}

function extractText(msg) {
  const m = msg?.message
  if (!m) return null
  if (m.conversation) return m.conversation
  if (m.extendedTextMessage?.text) return m.extendedTextMessage.text
  if (m.imageMessage?.caption) return m.imageMessage.caption
  if (m.videoMessage?.caption) return m.videoMessage.caption
  if (m.documentMessage?.caption) return m.documentMessage.caption
  if (m.buttonsResponseMessage?.selectedDisplayText) return m.buttonsResponseMessage.selectedDisplayText
  if (m.listResponseMessage?.title) return m.listResponseMessage.title
  return null
}

async function connect() {
  ensureDir(AUTH_DIR)
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR)

  const sock = makeWASocket({
    auth: state,
    // WhatsApp displays this as the linked device identity.
    browser: Browsers.ubuntu('OpenClaw'),
    logger: pino({ level: 'silent' }),
  })

  sock.ev.on('creds.update', saveCreds)

  sock.ev.on('connection.update', (u) => {
    const { connection, lastDisconnect, qr } = u

    if (qr) {
      // Print QR in terminal as fallback when pairing code is not available.
      qrcode.generate(qr, { small: true })
      console.error('Scan the QR shown above to link the device (WhatsApp -> Linked devices).')
    }

    if (connection === 'close') {
      const code = lastDisconnect?.error?.output?.statusCode
      const reason = code ? DisconnectReason[code] : 'unknown'
      console.error(`connection closed: code=${code} reason=${reason}`)
      if (reason === 'loggedOut') {
        console.error('Not linked/logged out. Run: node scripts/wa_personal.mjs pair --phone <E164>')
      }
    }
    if (connection === 'open') {
      OWN_JID = sock.user?.id || OWN_JID
      console.error('connection open' + (OWN_JID ? ` (own_jid=${OWN_JID})` : ''))
    }
  })

  return sock
}


async function cmdPair(phone) {
  if (!phone) {
    console.error('Missing --phone <E164> (or WA_PHONE env)')
    usage(2)
  }

  // Pairing code path (no QR) if supported by account/device.
  const sock = await connect()

  // Give the socket a moment to initialize.
  await new Promise((r) => setTimeout(r, 1200))

  try {
    const code = await sock.requestPairingCode(phone.replace(/\D/g, ''))
    console.log(code)
    console.error('Enter this pairing code in WhatsApp: Linked devices -> Link with phone number')
  } catch (e) {
    console.error('Pairing-code request failed; falling back to QR in terminal.')
    console.error(String(e?.message || e))
    // Reconnect with QR printing enabled.
    await sock.logout().catch(() => {})
    const sock2 = await connect()
    console.error('Scan the QR shown in the terminal to link the device.')
    // Keep process alive.
    await new Promise(() => {})
  }

  // Keep alive so the user can complete the link.
  await new Promise(() => {})
}

async function cmdListen() {
  const sock = await connect()
  console.error(`logging inbound messages to ${INBOX_PATH}`)

  sock.ev.on('messages.upsert', (m) => {
    if (m.type !== 'notify') return
    for (const msg of m.messages || []) {
      const fromMe = Boolean(msg.key?.fromMe)
      // Default: ignore our outgoing messages. For self-chat testing, allow logging.
      if (fromMe && !INCLUDE_FROM_ME) {
        const rjid = msg.key?.remoteJid
        // If we know our own JID, allow self-chat messages through (remoteJid == ownJid).
        if (!OWN_JID || rjid !== OWN_JID) continue
      }

      const entry = {
        ts: new Date().toISOString(),
        chatId: safeStr(msg.key?.remoteJid),
        from: safeStr(msg.key?.participant || msg.key?.remoteJid),
        pushName: safeStr(msg.pushName),
        messageId: safeStr(msg.key?.id),
        isGroup: Boolean(msg.key?.remoteJid && msg.key.remoteJid.endsWith('@g.us')),
        direction: (Boolean(msg.key?.fromMe) ? 'outgoing' : 'incoming'),
        text: extractText(msg),
        rawType: Object.keys(msg.message || {})[0] || null,
      }

      appendJsonl(INBOX_PATH, entry)
      const preview = entry.text ? entry.text.slice(0, 160) : `[${entry.rawType}]`
      console.log(`${entry.ts} | ${entry.chatId} | ${entry.from} | ${preview}`)
    }
  })

  await new Promise(() => {})
}

function cmdTail(n) {
  if (!fs.existsSync(INBOX_PATH)) {
    console.error(`no inbox yet: ${INBOX_PATH}`)
    process.exit(1)
  }
  const lines = fs.readFileSync(INBOX_PATH, 'utf8').trimEnd().split('\n')
  const tail = lines.slice(Math.max(0, lines.length - n))
  for (const ln of tail) console.log(ln)
}

async function main() {
  const args = parseArgs(process.argv.slice(2))
  if (!args.cmd) usage(2)

  if (args.cmd === 'pair') {
    await cmdPair(args.phone || process.env.WA_PHONE)
  } else if (args.cmd === 'listen') {
    await cmdListen()
  } else if (args.cmd === 'tail') {
    cmdTail(args.n)
  } else {
    usage(2)
  }
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
