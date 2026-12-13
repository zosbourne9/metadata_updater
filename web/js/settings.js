/**
 * Settings and Help modals
 */

import { callAPI } from './api.js';
import { showModal, hideModal, showError, showSuccess } from './modals.js';

/**
 * Initialize settings modal
 */
export async function initSettingsModal() {
    const settingsBtn = document.getElementById('settingsBtn');
    const closeSettingsBtn = document.getElementById('closeSettingsModal');
    const saveSettingsBtn = document.getElementById('saveSettingsBtn');
    const resetSettingsBtn = document.getElementById('resetSettingsBtn');
    const browseSeratoBtn = document.getElementById('browseSeratoBtn');
    const clearSeratoBtn = document.getElementById('clearSeratoBtn');
    const seratoPathStatus = document.getElementById('seratoPathStatus');

    // Load current settings
    const settings = await callAPI('get_settings');
    if (settings.success) {
        if (settings.serato_library_path) {
            document.getElementById('seratoLibraryInput').value = settings.serato_library_path;
            seratoPathStatus.textContent = '✓ Path set';
            seratoPathStatus.style.color = '#27ae60';
        }
    }

    settingsBtn.addEventListener('click', () => showModal('settingsModal'));
    closeSettingsBtn.addEventListener('click', () => hideModal('settingsModal'));

    // Serato library path handling
    browseSeratoBtn.addEventListener('click', async () => {
        try {
            // Use the new choose_folder API to get a directory path
            const result = await window.pywebview.api.choose_folder();
            if (result) {
                document.getElementById('seratoLibraryInput').value = result;
                seratoPathStatus.textContent = '✓ Path selected';
                seratoPathStatus.style.color = '#27ae60';
            }
        } catch (error) {
            console.error('Error browsing for Serato path:', error);
            showError('Error selecting folder: ' + error.message);
        }
    });

    clearSeratoBtn.addEventListener('click', async () => {
        document.getElementById('seratoLibraryInput').value = '';
        await callAPI('set_serato_library_path', '');
        seratoPathStatus.textContent = 'Path cleared';
        seratoPathStatus.style.color = '#999';
        showSuccess('Serato library path cleared');
    });

    saveSettingsBtn.addEventListener('click', async () => {
        const seratoPath = document.getElementById('seratoLibraryInput').value.trim();
        const result = await callAPI('set_serato_library_path', seratoPath);
        if (!result.success) {
            showError('Invalid Serato path: ' + result.message);
            return;
        }
        seratoPathStatus.textContent = seratoPath ? ('✓ ' + result.message) : 'Path cleared';
        seratoPathStatus.style.color = seratoPath ? '#27ae60' : '#94a3b8';

        showSuccess('Settings saved successfully');
        hideModal('settingsModal');
    });

    resetSettingsBtn.addEventListener('click', () => {
        document.getElementById('seratoLibraryInput').value = '';
        seratoPathStatus.textContent = 'Click Save to clear path';
        seratoPathStatus.style.color = '#94a3b8';
    });
}

/**
 * Initialize help modal
 */
export function initHelpModal() {
    const helpBtn = document.getElementById('helpBtn');
    const closeHelpBtn = document.getElementById('closeHelpModal');

    helpBtn.addEventListener('click', () => showModal('helpModal'));
    closeHelpBtn.addEventListener('click', () => hideModal('helpModal'));
}
