import { writable } from 'svelte/store';

const BASE = typeof window !== 'undefined' ? window.location.origin : '';

export async function apiPost(path, body, isForm = false) {
    const opts = { method: 'POST' };
    if (isForm) {
        opts.body = body;
    } else {
        opts.headers = { 'Content-Type': 'application/json' };
        opts.body = JSON.stringify(body);
    }
    const res = await fetch(`${BASE}${path}`, opts);
    return res.json();
}

export async function apiGet(path) {
    const res = await fetch(`${BASE}${path}`);
    return res.json();
}

export function connectJob(jobId) {
    const logs = writable([]);
    const progress = writable(0);
    const status = writable('running');
    const result = writable(null);
    const lyricsEdit = writable(null);

    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/${jobId}`);

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'log') {
            logs.update(l => [...l, msg.msg]);
        } else if (msg.type === 'progress') {
            progress.set(msg.pct);
        } else if (msg.type === 'finished') {
            status.set(msg.ok ? 'done' : 'error');
            result.set(msg);
        } else if (msg.type === 'lyrics_ready') {
            lyricsEdit.set(msg.songs);
        }
    };

    ws.onerror = () => status.set('error');
    ws.onclose = () => {};

    function send(data) {
        if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify(data));
        }
    }

    function cancel() {
        send({ type: 'cancel' });
    }

    function lyricsSaved() {
        send({ type: 'lyrics_saved' });
        lyricsEdit.set(null);
    }

    function close() {
        ws.close();
    }

    return { logs, progress, status, result, lyricsEdit, cancel, lyricsSaved, close };
}
