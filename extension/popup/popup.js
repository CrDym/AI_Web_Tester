// extension/popup/popup.js
document.addEventListener('DOMContentLoaded', () => {
    const CONSOLE_URL = 'http://127.0.0.1:5173/';
    const API_BASE = 'http://127.0.0.1:8000';
    const THEME_STORAGE_KEY = 'solo_recorder_theme';
    const TOKEN_STORAGE_KEY = 'solo_recorder_token';
    const THEME_OPTIONS = ['auto', 'light', 'dark'];
    const THEME_LABELS = {
        auto: '跟随系统',
        light: '浅色',
        dark: '深色'
    };

    const themePill = document.getElementById('theme-pill');
    const tokenInput = document.getElementById('recorder-token-input');
    let themeMode = 'auto';
    let systemDarkQuery = null;

    function getSystemDark() {
        try {
            return !!(systemDarkQuery && systemDarkQuery.matches);
        } catch (e) {}
        return false;
    }

    function applyTheme() {
        const isDark = themeMode === 'dark' || (themeMode === 'auto' && getSystemDark());
        document.body.classList.toggle('dark', isDark);
        if (themePill) {
            themePill.textContent = THEME_LABELS[themeMode] || THEME_LABELS.auto;
            themePill.setAttribute('aria-label', `颜色模式：${themePill.textContent}`);
            themePill.setAttribute('aria-pressed', themeMode !== 'auto' ? 'true' : 'false');
        }
    }

    function persistTheme(nextTheme) {
        try {
            if (chrome && chrome.storage && chrome.storage.local) {
                chrome.storage.local.set({ [THEME_STORAGE_KEY]: nextTheme });
                return;
            }
        } catch (e) {}

        try {
            window.localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
        } catch (e) {}
    }

    function setThemeMode(nextTheme, shouldPersist) {
        themeMode = THEME_OPTIONS.includes(nextTheme) ? nextTheme : 'auto';
        applyTheme();
        if (shouldPersist) persistTheme(themeMode);
    }

    function loadThemePreference() {
        try {
            if (chrome && chrome.storage && chrome.storage.local) {
                chrome.storage.local.get(THEME_STORAGE_KEY, (result) => {
                    setThemeMode(result && result[THEME_STORAGE_KEY], false);
                });
                return;
            }
        } catch (e) {}

        try {
            setThemeMode(window.localStorage.getItem(THEME_STORAGE_KEY), false);
        } catch (e) {
            setThemeMode('auto', false);
        }
    }

    function persistToken(token) {
        try {
            if (chrome && chrome.storage && chrome.storage.local) {
                chrome.storage.local.set({ [TOKEN_STORAGE_KEY]: token });
                return;
            }
        } catch (e) {}

        try {
            window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
        } catch (e) {}
    }

    function loadTokenPreference() {
        if (!tokenInput) return;

        try {
            if (chrome && chrome.storage && chrome.storage.local) {
                chrome.storage.local.get(TOKEN_STORAGE_KEY, (result) => {
                    const saved = result && result[TOKEN_STORAGE_KEY];
                    tokenInput.value = typeof saved === 'string' ? saved : '';
                });
                return;
            }
        } catch (e) {}

        try {
            const saved = window.localStorage.getItem(TOKEN_STORAGE_KEY);
            tokenInput.value = saved || '';
        } catch (e) {
            tokenInput.value = '';
        }
    }

    try {
        if (window.matchMedia) {
            systemDarkQuery = window.matchMedia('(prefers-color-scheme: dark)');
            if (systemDarkQuery && systemDarkQuery.addEventListener) systemDarkQuery.addEventListener('change', applyTheme);
            else if (systemDarkQuery && systemDarkQuery.addListener) systemDarkQuery.addListener(applyTheme);
        }
    } catch (e) {}
    loadThemePreference();
    loadTokenPreference();

    if (tokenInput) {
        tokenInput.addEventListener('change', () => {
            persistToken(tokenInput.value.trim());
        });
    }

    if (themePill) {
        themePill.addEventListener('click', () => {
            const currentIndex = THEME_OPTIONS.indexOf(themeMode);
            const nextTheme = THEME_OPTIONS[(currentIndex + 1) % THEME_OPTIONS.length];
            setThemeMode(nextTheme, true);
        });
    }

    const startBtn = document.getElementById('start-btn');
    const stopBtn = document.getElementById('stop-btn');
    const clearBtn = document.getElementById('clear-btn');
    const statusText = document.getElementById('status-text');
    const statusDot = document.getElementById('status-dot');
    const actionCount = document.getElementById('action-count');
    const syncStatus = document.getElementById('sync-status');
    const openConsoleBtn = document.getElementById('open-console-btn');

    let isSyncing = false;
    let lastSyncedCaseId = null;

    function setSyncStatus(message, type) {
        if (!syncStatus) return;
        syncStatus.textContent = message || '';
        syncStatus.className = type ? `sync-status ${type}` : 'sync-status';
    }

    function setControlsDisabled(disabled) {
        startBtn.disabled = disabled;
        stopBtn.disabled = disabled;
        clearBtn.disabled = disabled;
    }

    function updateUI() {
        chrome.runtime.sendMessage({ type: 'GET_STATUS' }, (res) => {
            if (isSyncing) {
                statusText.textContent = '正在同步...';
                statusText.className = 'syncing';
                statusDot.className = 'dot syncing';
                setControlsDisabled(true);
                return;
            }

            if (res && res.isRecording) {
                statusText.textContent = '录制中...';
                statusText.className = 'recording';
                statusDot.className = 'dot recording';
                startBtn.disabled = true;
                stopBtn.disabled = false;
                clearBtn.disabled = true;
            } else {
                // 已停止录制但后台仍留有录制动作：允许再次「停止并同步」，
                // 否则同步失败（如密码填错、后端未启动）后用户无法重试
                const canResync = !!(res && res.actionCount > 0);
                statusText.textContent = canResync ? '待同步' : '系统就绪';
                statusText.className = '';
                statusDot.className = 'dot';
                startBtn.disabled = false;
                stopBtn.disabled = !canResync;
                clearBtn.disabled = false;
            }
            actionCount.textContent = res ? res.actionCount : 0;
        });
    }

    function downloadRecordedCase(payload) {
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${payload.name}.json`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }

    async function getServerErrorMessage(response) {
        try {
            const data = await response.json();
            if (typeof data?.detail === 'string') return data.detail;
            if (data?.detail?.error) return data.detail.error;
            if (data?.error) return data.error;
            return JSON.stringify(data);
        } catch (e) {
            return `HTTP ${response.status}`;
        }
    }

    async function syncRecordedCase(actions) {
        if (!actions || actions.length === 0) {
            setSyncStatus('没有录制到任何动作。', 'error');
            alert('没有录制到任何动作。');
            return;
        }

        const defaultFileName = `case_${new Date().getTime()}`;
        const payload = {
            name: defaultFileName,
            start_url: actions[0] && actions[0].url ? actions[0].url : null,
            steps: actions,
            variables: {},
            dataset: [],
            type: 'json'
        };

        isSyncing = true;
        setSyncStatus('正在同步到本地控制台...', 'syncing');
        updateUI();

        try {
            const headers = {
                'Content-Type': 'application/json'
            };
            const recorderToken = tokenInput ? tokenInput.value.trim() : '';
            if (recorderToken) headers['X-Recorder-Token'] = recorderToken;

            const response = await fetch(`${API_BASE}/api/recorder/cases`, {
                method: 'POST',
                headers,
                body: JSON.stringify(payload)
            });

            if (response.status === 401) {
                throw new Error('同步被拒绝：同步密码缺失或不正确，请在弹窗中填写正确的同步密码后重试。');
            }

            if (!response.ok) {
                const serverMessage = await getServerErrorMessage(response);
                throw new Error(serverMessage || `HTTP ${response.status}`);
            }

            const data = await response.json().catch(() => ({}));
            lastSyncedCaseId = data.id || null;
            const normalized = data.normalized;
            const normalizedText = normalized && typeof normalized.removed_count === 'number'
                ? ` 已自动整理：${normalized.original_count} 步 → ${normalized.normalized_count} 步。`
                : '';
            setSyncStatus(`同步成功：${lastSyncedCaseId || defaultFileName}。${normalizedText}控制台页面刷新后可见。`, 'success');
            chrome.tabs.create({ url: CONSOLE_URL });
        } catch (e) {
            console.error('同步失败，降级为下载文件', e);
            downloadRecordedCase(payload);
            const message = e instanceof Error ? e.message : String(e);
            setSyncStatus(`同步失败，已下载 JSON。原因：${message}`, 'error');
            alert(`同步失败，已自动下载 JSON 文件。\n\n常见原因：本地后端未启动、端口不是 8000、后端启用了同步密码但弹窗里未填写或填错、或用例字段校验失败。\n\n错误：${message}`);
        } finally {
            isSyncing = false;
            updateUI();
        }
    }

    startBtn.addEventListener('click', () => {
        setSyncStatus('', '');
        lastSyncedCaseId = null;
        chrome.runtime.sendMessage({ type: 'START_RECORDING' }, () => updateUI());
    });

    stopBtn.addEventListener('click', () => {
        chrome.runtime.sendMessage({ type: 'STOP_RECORDING' }, async (res) => {
            if (res && res.actions) {
                await syncRecordedCase(res.actions);
            } else {
                setSyncStatus('获取录制数据失败。', 'error');
                alert('获取录制数据失败。');
            }
        });
    });

    clearBtn.addEventListener('click', () => {
        setSyncStatus('', '');
        lastSyncedCaseId = null;
        chrome.runtime.sendMessage({ type: 'CLEAR_ACTIONS' }, () => updateUI());
    });

    if (openConsoleBtn) {
        openConsoleBtn.addEventListener('click', () => {
            chrome.tabs.create({ url: CONSOLE_URL });
        });
    }

    updateUI();
});
