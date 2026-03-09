/* eslint-env browser */
"use strict";

// ── API base (localhost server) ───────────────────────────────────────────────
const API = "http://localhost:7860";

// ── State ─────────────────────────────────────────────────────────────────────
let currentMode = "fast";
let currentAdapter = "base";
let historyCount = 0;
let isThinking = false;

// ── Helpers ───────────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

function formatResponse(text) {
    // Convert markdown-ish code blocks to <pre><code>
    text = text.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) =>
        `<pre><code class="lang-${lang}">${escapeHtml(code.trim())}</code></pre>`
    );
    // Inline code
    text = text.replace(/`([^`]+)`/g, (_, c) => `<code>${escapeHtml(c)}</code>`);
    // Paragraph breaks
    text = text.split(/\n{2,}/).map(p => `<p>${p.replace(/\n/g, "<br>")}</p>`).join("");
    return text;
}

function escapeHtml(str) {
    return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function scrollToBottom() {
    const msgs = $("messages");
    msgs.scrollTop = msgs.scrollHeight;
}

// ── Connection status ─────────────────────────────────────────────────────────
async function checkStatus() {
    try {
        const r = await fetch(`${API}/status`, { signal: AbortSignal.timeout(3000) });
        if (r.ok) {
            const data = await r.json();
            $("status-dot").className = "status-indicator connected";
            if (data.colab_connected) {
                $("colab-status-text").textContent = `Connected · ${data.colab_url}`;
            } else {
                $("colab-status-text").textContent = "Waiting for Colab URL...";
            }
        }
    } catch {
        $("status-dot").className = "status-indicator error";
        $("colab-status-text").textContent = "Local server offline.";
    }
}

// ── Message rendering ─────────────────────────────────────────────────────────
function appendMessage(role, text, toolResults = []) {
    const msgs = $("messages");
    const div = document.createElement("div");
    div.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";

    // SVG Avatars matching UI/UX Pro Max rules (no emojis)
    if (role === "user") {
        avatar.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>`;
    } else {
        avatar.innerHTML = `<svg viewBox="0 0 32 32" fill="none"><ellipse cx="16" cy="17" rx="9" ry="11" fill="#22C55E" opacity="0.2"/><ellipse cx="16" cy="17" rx="9" ry="11" stroke="#22C55E" stroke-width="1.5"/><circle cx="16" cy="11" r="2.5" fill="#22C55E"/></svg>`;
    }

    const content = document.createElement("div");
    content.className = "msg-content";

    const name = document.createElement("div");
    name.className = "msg-name";
    name.textContent = role === "user" ? "You" : "Egg";

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    bubble.innerHTML = formatResponse(text);

    if (toolResults.length > 0) {
        const tools = document.createElement("div");
        tools.style.marginTop = "8px";
        toolResults.forEach(t => {
            const pill = document.createElement("span");
            pill.className = "tool-chip";
            pill.innerHTML = `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg> ${t.tool}`;
            tools.appendChild(pill);
        });
        bubble.appendChild(tools);
    }

    content.appendChild(name);
    content.appendChild(bubble);
    div.appendChild(avatar);
    div.appendChild(content);

    msgs.appendChild(div);
    scrollToBottom();
    return div;
}

function showThinking() {
    const msgs = $("messages");
    const div = document.createElement("div");
    div.className = "message assistant";
    div.id = "thinking-msg";
    div.innerHTML = `
    <div class="msg-avatar">
      <svg viewBox="0 0 32 32" fill="none"><ellipse cx="16" cy="17" rx="9" ry="11" fill="#22C55E" opacity="0.2"/><ellipse cx="16" cy="17" rx="9" ry="11" stroke="#22C55E" stroke-width="1.5"/><circle cx="16" cy="11" r="2.5" fill="#22C55E"/></svg>
    </div>
    <div class="msg-content">
      <div class="msg-name">Egg</div>
      <div class="typing-indicator">
        <div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div>
      </div>
    </div>`;
    msgs.appendChild(div);
    scrollToBottom();
}

function removeThinking() {
    const el = $("thinking-msg");
    if (el) el.remove();
}

// ── Send message ──────────────────────────────────────────────────────────────
async function sendMessage() {
    const input = $("user-input");
    const text = input.value.trim();
    if (!text || isThinking) return;

    isThinking = true;
    $("send-btn").disabled = true;
    input.value = "";
    input.style.height = "auto";

    appendMessage("user", text);
    showThinking();

    try {
        const r = await fetch(`${API}/chat`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: text }),
            signal: AbortSignal.timeout(150000),
        });

        removeThinking();

        if (!r.ok) {
            const err = await r.json().catch(() => ({ detail: r.statusText }));
            appendMessage("assistant", `**Error ${r.status}:** ${err.detail || "Unknown error"}`);
        } else {
            const data = await r.json();
            appendMessage("assistant", data.response, data.tool_results || []);
            historyCount++;
            $("history-count").textContent = `${historyCount} turn${historyCount !== 1 ? "s" : ""}`;
        }
    } catch (e) {
        removeThinking();
        appendMessage("assistant", `**Connection error**: ${e.message}`);
    } finally {
        isThinking = false;
        $("send-btn").disabled = false;
        input.focus();
    }
}

// ── Mode switching ────────────────────────────────────────────────────────────
const MODE_DEFAULTS = {
    fast: { temperature: "0.30", max_new_tokens: "256", top_p: "0.85", repetition_penalty: "1.10" },
    thinking: { temperature: "0.70", max_new_tokens: "1024", top_p: "0.90", repetition_penalty: "1.05" },
    coding: { temperature: "0.20", max_new_tokens: "2048", top_p: "0.95", repetition_penalty: "1.00" },
};

const MODE_SVG = {
    fast: `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg> Fast Mode`,
    thinking: `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><circle cx="12" cy="12" r="10"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg> Think Mode`,
    coding: `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg> Code Mode`
};

function applyModeToSliders(mode) {
    const d = MODE_DEFAULTS[mode];
    Object.entries(d).forEach(([key, val]) => {
        const slider = $(`slider-${key}`);
        const display = $(`val-${key}`);
        if (slider) { slider.value = val; display.textContent = val; }
    });
}

document.querySelectorAll(".mode-card").forEach(btn => {
    btn.addEventListener("click", async () => {
        const mode = btn.dataset.mode;
        currentMode = mode;

        document.querySelectorAll(".mode-card").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");

        const badge = $("chat-mode-badge");
        badge.innerHTML = MODE_SVG[mode];
        badge.setAttribute("data-mode", mode);

        applyModeToSliders(mode);

        try {
            await fetch(`${API}/mode`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode }),
            });
        } catch { /* ignore offline */ }
    });
});

// ── Adapter pills ─────────────────────────────────────────────────────────────
document.querySelectorAll(".adapter-pill").forEach(pill => {
    pill.addEventListener("click", async () => {
        const val = pill.dataset.adapter;
        currentAdapter = val;

        document.querySelectorAll(".adapter-pill").forEach(p => p.classList.remove("active"));
        pill.classList.add("active");
        $("chat-adapter-badge").textContent = val;

        try {
            await fetch(`${API}/adapter`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ adapter: val }),
            });
        } catch { /* ignore offline */ }
    });
});

// ── Weight sliders ────────────────────────────────────────────────────────────
const SLIDER_KEYS = ["temperature", "max_new_tokens", "top_p", "repetition_penalty"];
SLIDER_KEYS.forEach(key => {
    const slider = $(`slider-${key}`);
    const display = $(`val-${key}`);
    if (!slider) return;
    slider.addEventListener("input", () => {
        const v = parseFloat(slider.value);
        display.textContent = Number.isInteger(v) ? v.toString() : v.toFixed(2);
    });
});

$("apply-weights-btn").addEventListener("click", async () => {
    const payload = {};
    SLIDER_KEYS.forEach(key => {
        const slider = $(`slider-${key}`);
        if (!slider) return;
        payload[key] = key === "max_new_tokens" ? parseInt(slider.value) : parseFloat(slider.value);
    });
    const btn = $("apply-weights-btn");
    const origHtml = btn.innerHTML;
    btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg> Applied`;

    try {
        await fetch(`${API}/weights`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        setTimeout(() => { btn.innerHTML = origHtml; }, 1500);
    } catch {
        setTimeout(() => { btn.innerHTML = origHtml; }, 1500);
    }
});

// ── Colab URL ─────────────────────────────────────────────────────────────────
$("connect-btn").addEventListener("click", async () => {
    const url = $("colab-url-input").value.trim();
    if (!url) return;
    try {
        const r = await fetch(`${API}/colab-url`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url }),
        });
        if (r.ok) {
            $("colab-status-text").textContent = `Connected · ${url.slice(0, 30)}...`;
            $("status-dot").className = "status-indicator connected";
        }
    } catch {
        $("colab-status-text").textContent = "Error connecting.";
    }
});

// ── Memory modal ──────────────────────────────────────────────────────────────
$("view-memory-btn").addEventListener("click", async () => {
    $("memory-modal").classList.remove("hidden");
    try {
        const r = await fetch(`${API}/memory`);
        const data = await r.json();
        $("memory-content").textContent = data.memory || "(empty)";
    } catch {
        $("memory-content").textContent = "Server offline.";
    }
});

$("close-memory-modal").addEventListener("click", () => {
    $("memory-modal").classList.add("hidden");
});

$("memory-modal").addEventListener("click", e => {
    if (e.target === $("memory-modal")) $("memory-modal").classList.add("hidden");
});

$("clear-memory-btn").addEventListener("click", async () => {
    if (!confirm("Clear Egg's memory? This cannot be undone.")) return;
    try {
        await fetch(`${API}/memory`, { method: "DELETE" });
        historyCount = 0;
        $("history-count").textContent = "0 turns";
        appendMessage("assistant", "Memory cleared. Starting fresh.");
    } catch { /* offline */ }
});

$("clear-history-btn").addEventListener("click", async () => {
    try {
        await fetch(`${API}/history`, { method: "DELETE" });
    } catch { /* offline */ }
    $("messages").innerHTML = `
    <div class="message assistant">
      <div class="msg-avatar">
        <svg viewBox="0 0 32 32" fill="none"><ellipse cx="16" cy="17" rx="9" ry="11" fill="#22C55E" opacity="0.2"/><ellipse cx="16" cy="17" rx="9" ry="11" stroke="#22C55E" stroke-width="1.5"/><circle cx="16" cy="11" r="2.5" fill="#22C55E"/></svg>
      </div>
      <div class="msg-content">
        <div class="msg-name">Egg</div>
        <div class="msg-bubble"><p>Chat cleared. What's next?</p></div>
      </div>
    </div>`;
    historyCount = 0;
    $("history-count").textContent = "0 turns";
});

// ── Input auto-resize + keyboard ──────────────────────────────────────────────
const inputEl = $("user-input");
inputEl.addEventListener("input", () => {
    inputEl.style.height = "auto";
    inputEl.style.height = Math.min(inputEl.scrollHeight, 140) + "px";
});
inputEl.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});
$("send-btn").addEventListener("click", sendMessage);

// ── Init ──────────────────────────────────────────────────────────────────────
checkStatus();
setInterval(checkStatus, 15000);
