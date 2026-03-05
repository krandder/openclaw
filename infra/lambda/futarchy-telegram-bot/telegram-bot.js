/**
 * Telegram Status Bot — Lambda Handler
 * 
 * Triggered by CloudWatch Events every 15 minutes.
 * Fetches status from status.futarchy.fi, compares with last known state,
 * and sends Telegram alerts only when something changes.
 * 
 * Heartbeat message every 6 hours (configurable).
 * 
 * Environment Variables:
 *   TELEGRAM_BOT_TOKEN  — from BotFather
 *   TELEGRAM_CHAT_ID    — your chat/group ID
 *   STATE_BUCKET        — S3 bucket for state persistence
 *   HEARTBEAT_HOURS     — hours between heartbeat messages (default: 6)
 *   STATUS_URL          — override status API URL (default: https://status.futarchy.fi/api/status)
 */

import { sendMessage, formatStatusReport, formatAlert, formatRPCHealth } from './lib/telegram.js';
import { loadState, saveState } from './lib/state.js';
import { checkRPCHealth } from './lib/checker.js';

const STATUS_URL = process.env.STATUS_URL || 'https://status.futarchy.fi/api/status';
const HEARTBEAT_HOURS = parseInt(process.env.HEARTBEAT_HOURS || '6');
const HEARTBEAT_MS = HEARTBEAT_HOURS * 60 * 60 * 1000;

async function fetchStatus() {
    const res = await fetch(STATUS_URL);
    if (!res.ok) throw new Error(`Status API returned ${res.status}`);
    return res.json();
}

export const handler = async (event) => {
    console.log('[Bot] Invoked at', new Date().toISOString());

    // Handle Telegram webhook commands (if wired up)
    if (event.body) {
        try {
            const body = typeof event.body === 'string' ? JSON.parse(event.body) : event.body;
            if (body.message && body.message.text) {
                const command = body.message.text.trim().toLowerCase();
                if (command === '/status') {
                    const data = await fetchStatus();
                    const msg = formatStatusReport(data);
                    await sendMessage(msg);
                    return { statusCode: 200, body: 'ok' };
                }
                if (command === '/help') {
                    await sendMessage(
                        '🤖 <b>Futarchy Status Bot</b>\n\n' +
                        '/status — Check current API status\n' +
                        '/help — Show this message\n\n' +
                        '<i>I also check automatically every 15 min and alert on changes.</i>'
                    );
                    return { statusCode: 200, body: 'ok' };
                }
            }
        } catch (e) {
            console.error('[Bot] Webhook error:', e.message);
        }
        return { statusCode: 200, body: 'ok' };
    }

    // Scheduled invocation (CloudWatch Events)
    try {
        const [data, state] = await Promise.all([
            fetchStatus(),
            loadState()
        ]);

        console.log('[Bot] Status:', data.overall, '| Components:', data.components.length);

        // Detect state changes
        const changes = [];
        for (const comp of data.components) {
            const prevStatus = state.components[comp.id];
            if (prevStatus && prevStatus !== comp.status) {
                changes.push({
                    id: comp.id,
                    name: comp.name,
                    from: prevStatus,
                    to: comp.status,
                    description: comp.description
                });
            }
        }

        // RPC health check (every invocation, not just heartbeat)
        try {
            const rpcHealth = await checkRPCHealth();
            for (const [chain, info] of Object.entries(rpcHealth)) {
                const prev = state.rpcStatus?.[chain];
                if (info.status !== 'ok' && prev !== info.status) {
                    changes.push({
                        id: `rpc_${chain}`,
                        name: `RPC Pool (${chain})`,
                        from: prev || 'ok',
                        to: info.status === 'critical' ? 'outage' : 'degraded',
                        description: info.status === 'critical'
                            ? `All ${info.total} RPCs down`
                            : `${info.healthy_count}/${info.total} healthy (down: ${info.down_names.join(', ')})`
                    });
                } else if (info.status === 'ok' && prev && prev !== 'ok') {
                    changes.push({
                        id: `rpc_${chain}`,
                        name: `RPC Pool (${chain})`,
                        from: prev,
                        to: 'operational',
                        description: `All ${info.total} RPCs healthy`
                    });
                }
            }
            state.rpcStatus = {};
            for (const [chain, info] of Object.entries(rpcHealth)) {
                state.rpcStatus[chain] = info.status;
            }
        } catch (e) {
            console.error('[Bot] RPC health check failed:', e.message);
        }

        // Send alert if anything changed
        if (changes.length > 0) {
            console.log('[Bot] State changes detected:', changes.map(c => `${c.name}: ${c.from} → ${c.to}`));
            const alertMsg = formatAlert(changes, data);
            await sendMessage(alertMsg, { silent: false }); // NOT silent — ring the bell
        }

        // Heartbeat check
        const now = Date.now();
        const timeSinceHeartbeat = now - (state.lastHeartbeat || 0);
        if (timeSinceHeartbeat >= HEARTBEAT_MS) {
            console.log('[Bot] Sending heartbeat');
            const hbMsg = formatStatusReport(data);

            // Include RPC health in heartbeat (already checked above, use cached state)
            let rpcSection = '';
            if (state.rpcStatus) {
                try {
                    const rpcHealth = await checkRPCHealth();
                    rpcSection = '\n' + formatRPCHealth(rpcHealth);
                } catch (e) {
                    rpcSection = '\n\n<b>RPC Health</b>\n<i>Check failed</i>';
                }
            }

            await sendMessage(`<b>Heartbeat</b>\n\n${hbMsg}${rpcSection}`, { silent: true });
            state.lastHeartbeat = now;
        }

        // Save updated state
        state.components = {};
        for (const comp of data.components) {
            state.components[comp.id] = comp.status;
        }
        await saveState(state);

        console.log('[Bot] Done. Changes:', changes.length, '| Next heartbeat in:',
            Math.round((HEARTBEAT_MS - (now - state.lastHeartbeat)) / 60000), 'min');

        return { statusCode: 200, body: JSON.stringify({ changes: changes.length, overall: data.overall }) };

    } catch (e) {
        console.error('[Bot] Error:', e.message);

        // Try to alert about the monitoring failure itself
        try {
            await sendMessage(`🚨 <b>Monitoring Error</b>\n\nThe status bot failed to check:\n<i>${e.message}</i>`);
        } catch (e2) {
            console.error('[Bot] Failed to send error alert:', e2.message);
        }

        return { statusCode: 500, body: e.message };
    }
};
