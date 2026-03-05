/**
 * State Persistence — stores last known status per component
 * Uses Lambda /tmp filesystem which persists across warm invocations.
 * Falls back gracefully on cold starts (treats as fresh).
 */

import fs from 'fs';
import path from 'path';

const STATE_FILE = '/tmp/telegram-bot-state.json';

/**
 * Load the last known state
 * @returns {object} { components: { id: status }, lastHeartbeat: timestamp }
 */
export async function loadState() {
    try {
        if (fs.existsSync(STATE_FILE)) {
            const data = fs.readFileSync(STATE_FILE, 'utf8');
            return JSON.parse(data);
        }
    } catch (e) {
        console.log('[State] Failed to load:', e.message);
    }
    console.log('[State] No previous state found, starting fresh');
    return { components: {}, lastHeartbeat: 0 };
}

/**
 * Save the current state
 */
export async function saveState(state) {
    try {
        fs.writeFileSync(STATE_FILE, JSON.stringify(state));
    } catch (e) {
        console.log('[State] Failed to save:', e.message);
    }
}
