// Конфигурация
const API_BASE = '/api';

// DOM элементы
const tabs = document.querySelectorAll('.tab-btn');
const tabContents = document.querySelectorAll('.tab-content');
const registerBtn = document.getElementById('register-btn');
const loginBtn = document.getElementById('login-btn');
const sendBtn = document.getElementById('send-btn');
const refreshHistoryBtn = document.getElementById('refresh-history');
const modelSelect = document.getElementById('model-select');
const historyModelFilter = document.getElementById('history-model-filter');
const authMessageDiv = document.getElementById('auth-message');
const chatResponseDiv = document.getElementById('chat-response');
const historyListDiv = document.getElementById('history-list');
const promptTextarea = document.getElementById('prompt');

// Хранилище истории диалога для текущей сессии
let conversationHistory = [];

// Переключение вкладок
tabs.forEach(btn => {
    btn.addEventListener('click', () => {
        const tabId = btn.dataset.tab;
        tabs.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        tabContents.forEach(tc => tc.classList.remove('active'));
        document.getElementById(`${tabId}-tab`).classList.add('active');
        if (tabId === 'history' && getToken()) {
            loadHistory();
        }
    });
});

// Вспомогательные функции
function getToken() {
    return localStorage.getItem('access_token');
}

function setToken(token) {
    if (token) localStorage.setItem('access_token', token);
    else localStorage.removeItem('access_token');
}

function showAuthMessage(msg, isError = true) {
    authMessageDiv.textContent = msg;
    authMessageDiv.style.color = isError ? '#ef4444' : '#22c55e';
    setTimeout(() => { authMessageDiv.textContent = ''; }, 3000);
}

// Регистрация
registerBtn.addEventListener('click', async () => {
    const username = document.getElementById('reg-username').value.trim();
    const password = document.getElementById('reg-password').value.trim();
    if (!username || !password) {
        showAuthMessage('Заполните все поля');
        return;
    }
    try {
        const res = await fetch(`${API_BASE}/auth/register/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        const data = await res.json();
        if (res.ok) {
            showAuthMessage('Регистрация успешна! Теперь войдите.', false);
            document.getElementById('reg-username').value = '';
            document.getElementById('reg-password').value = '';
        } else {
            showAuthMessage(data.detail || 'Ошибка регистрации');
        }
    } catch (err) {
        showAuthMessage('Ошибка сети');
    }
});

// Логин
loginBtn.addEventListener('click', async () => {
    const username = document.getElementById('login-username').value.trim();
    const password = document.getElementById('login-password').value.trim();
    if (!username || !password) {
        showAuthMessage('Заполните все поля');
        return;
    }
    const formData = new URLSearchParams();
    formData.append('username', username);
    formData.append('password', password);
    try {
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: formData
        });
        const data = await res.json();
        if (res.ok) {
            setToken(data.access_token);
            showAuthMessage('Вход выполнен!', false);
            document.getElementById('login-username').value = '';
            document.getElementById('login-password').value = '';
            // Сбросить историю диалога и очистить ответ при смене пользователя
            conversationHistory = [];
            chatResponseDiv.innerHTML = '';   // <-- очистка ответа
            // Переключиться на вкладку чата
            document.querySelector('.tab-btn[data-tab="chat"]').click();
        } else {
            showAuthMessage(data.detail || 'Ошибка входа');
        }
    } catch (err) {
        showAuthMessage('Ошибка сети');
    }
});

// Отправка запроса в чат (контекстный)
sendBtn.addEventListener('click', async () => {
    const token = getToken();
    if (!token) {
        chatResponseDiv.innerHTML = '<span style="color:red;">Сначала войдите в систему</span>';
        return;
    }
    const prompt = promptTextarea.value.trim();
    if (!prompt) return;
    const model = modelSelect.value;

    // Добавляем вопрос пользователя в историю
    conversationHistory.push({ role: 'user', content: prompt });

    // Отображаем сообщение об отправке
    chatResponseDiv.innerHTML = '⏳ Отправка...';

    try {
        const res = await fetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({
                model: model,
                messages: conversationHistory   // отправляем всю историю
            })
        });
        const data = await res.json();
        if (res.ok) {
            // Получаем ответ ассистента
            const assistantReply = data.response;
            // Добавляем ответ в историю
            conversationHistory.push({ role: 'assistant', content: assistantReply });
            // Отображаем ответ
            chatResponseDiv.innerHTML = `<strong>Ответ:</strong><br>${escapeHtml(assistantReply)}`;
            promptTextarea.value = '';
            // Обновить историю, если открыта
            if (document.querySelector('.tab-btn[data-tab="history"]').classList.contains('active')) {
                loadHistory();
            }
        } else if (res.status === 401) {
            chatResponseDiv.innerHTML = '<span style="color:red;">Сессия истекла, войдите заново</span>';
            setToken(null);
            conversationHistory = [];
        } else {
            chatResponseDiv.innerHTML = `<span style="color:red;">Ошибка: ${data.detail || 'Неизвестная ошибка'}</span>`;
            // Если ошибка, убираем последнее сообщение пользователя из истории (чтобы не было разрыва)
            conversationHistory.pop();
        }
    } catch (err) {
        chatResponseDiv.innerHTML = '<span style="color:red;">Ошибка сети</span>';
        conversationHistory.pop(); // убираем последнее сообщение пользователя
    }
});

// Загрузка истории (прежняя логика)
async function loadHistory() {
    const token = getToken();
    if (!token) {
        historyListDiv.innerHTML = '<p style="color:gray;">Войдите, чтобы видеть историю</p>';
        return;
    }
    const modelFilter = historyModelFilter.value;
    let url = `${API_BASE}/history`;
    if (modelFilter) url += `?model=${encodeURIComponent(modelFilter)}`;
    try {
        const res = await fetch(url, {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (res.ok) {
            const items = await res.json();
            renderHistory(items);
        } else if (res.status === 401) {
            historyListDiv.innerHTML = '<p style="color:red;">Авторизуйтесь заново</p>';
            setToken(null);
        } else {
            historyListDiv.innerHTML = '<p style="color:red;">Ошибка загрузки истории</p>';
        }
    } catch (err) {
        historyListDiv.innerHTML = '<p style="color:red;">Ошибка сети</p>';
    }
}

function renderHistory(items) {
    if (!items.length) {
        historyListDiv.innerHTML = '<p>Нет запросов</p>';
        return;
    }
    const html = items.map(item => `
        <div class="history-item" data-id="${item.id}">
            <div class="date">${new Date(item.created_at).toLocaleString()}</div>
            <div class="model">${escapeHtml(item.model)}</div>
            <div class="prompt"><strong>Запрос:</strong> ${escapeHtml(item.request_text)}</div>
            <div class="response"><strong>Ответ:</strong> ${escapeHtml(item.response_text)}</div>
            <button class="delete-btn" data-id="${item.id}">Удалить</button>
        </div>
    `).join('');
    historyListDiv.innerHTML = html;
    document.querySelectorAll('.delete-btn').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.stopPropagation();
            const id = btn.dataset.id;
            await deleteHistoryItem(id);
        });
    });
}

function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/[&<>]/g, function(m) {
        if (m === '&') return '&amp;';
        if (m === '<') return '&lt;';
        if (m === '>') return '&gt;';
        return m;
    });
}

async function deleteHistoryItem(id) {
    const token = getToken();
    if (!token) return;
    try {
        const res = await fetch(`${API_BASE}/history/${id}`, {
            method: 'DELETE',
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (res.ok) {
            loadHistory();
        } else {
            alert('Не удалось удалить запись');
        }
    } catch (err) {
        alert('Ошибка сети');
    }
}

refreshHistoryBtn.addEventListener('click', () => loadHistory());