/**
 * Telegram API Helper
 * Sends messages via the Telegram Bot API
 * Supports multiple chat IDs (comma-separated in TELEGRAM_CHAT_ID)
 */

const BOT_TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const CHAT_IDS = (process.env.TELEGRAM_CHAT_ID || '')
    .split(',')
    .map(id => id.trim())
    .filter(Boolean);

const TELEGRAM_API = `https://api.telegram.org/bot${BOT_TOKEN}`;

/**
 * Send a message to all configured Telegram chats
 * @param {string} text - Message text (supports HTML)
 * @param {object} opts - Options (disable_notification, parse_mode)
 */
export async function sendMessage(text, opts = {}) {
    const errors = [];

    for (const chatId of CHAT_IDS) {
        const payload = {
            chat_id: chatId,
            text,
            parse_mode: opts.parse_mode || 'HTML',
            disable_notification: opts.silent || false,
        };

        try {
            const res = await fetch(`${TELEGRAM_API}/sendMessage`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!res.ok) {
                const err = await res.text();
                console.error(`[Telegram] Failed to send to ${chatId}:`, err);
                errors.push({ chatId, error: `API error: ${res.status}` });
            }
        } catch (e) {
            console.error(`[Telegram] Failed to send to ${chatId}:`, e.message);
            errors.push({ chatId, error: e.message });
        }
    }

    if (errors.length === CHAT_IDS.length && CHAT_IDS.length > 0) {
        throw new Error(`Telegram: failed to send to all chat IDs: ${JSON.stringify(errors)}`);
    }

    if (errors.length > 0) {
        console.warn(`[Telegram] Partial send failure:`, errors);
    }

    return { sent: CHAT_IDS.length - errors.length, failed: errors.length };
}

/**
 * Format a full status report for Telegram
 */
export function formatStatusReport(data) {
    const ICONS = {
        operational: '🟢',
        degraded: '🟡',
        outage: '🔴'
    };

    const overallIcon = ICONS[data.overall] || '❓';
    const overallLabel = data.overall === 'operational' ? 'All Systems Operational'
        : data.overall === 'degraded' ? 'Degraded Performance'
            : 'Major Outage';

    let msg = `${overallIcon} <b>${overallLabel}</b>\n\n`;

    for (const comp of data.components) {
        const icon = ICONS[comp.status] || '❓';
        msg += `${icon} <b>${comp.name}</b>\n`;
        msg += `    <i>${comp.description}</i>\n`;
    }

    msg += `\n🕐 ${new Date(data.timestamp).toLocaleString('en-US', { timeZone: 'UTC' })} UTC`;
    return msg;
}

/**
 * Format RPC health section for heartbeat
 */
export function formatRPCHealth(rpcHealth) {
    const CHAIN_LABELS = { gnosis: 'Gnosis', mainnet: 'Mainnet' };
    let msg = '\n<b>RPC Health</b>\n';

    for (const [chain, info] of Object.entries(rpcHealth)) {
        const label = CHAIN_LABELS[chain] || chain;
        const icon = info.status === 'ok' ? '🟢' : info.status === 'degraded' ? '🟡' : '🔴';
        msg += `${icon} <b>${label}</b>: ${info.healthy_count}/${info.total} healthy`;
        if (info.down_names.length > 0) {
            msg += ` (down: ${info.down_names.join(', ')})`;
        }
        msg += '\n';
    }

    return msg;
}

/**
 * Format an alert message for state changes
 */
export function formatAlert(changes, data) {
    let msg = '';

    for (const change of changes) {
        if (change.to === 'operational') {
            msg += `✅ <b>${change.name}</b> recovered → Operational\n`;
            msg += `    <i>${change.description}</i>\n\n`;
        } else if (change.to === 'degraded') {
            msg += `⚠️ <b>${change.name}</b> → Degraded\n`;
            msg += `    <i>${change.description}</i>\n\n`;
        } else if (change.to === 'outage') {
            msg += `🚨 <b>${change.name}</b> → OUTAGE\n`;
            msg += `    <i>${change.description}</i>\n\n`;
        }
    }

    msg += `🕐 ${new Date(data.timestamp).toLocaleString('en-US', { timeZone: 'UTC' })} UTC`;
    return msg;
}
