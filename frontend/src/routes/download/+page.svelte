<script>
    import { apiPost, connectJob } from '$lib/api.js';
    import LogViewer from '$lib/LogViewer.svelte';

    let urlInput = $state('');
    let urls = $state([]);
    let songCodec = $state('aac');
    let saveLyrics = $state(true);
    let lyricsFormat = $state('lrc');
    let saveCover = $state(false);

    let jobConn = $state(null);
    let logs = $state([]);
    let progress = $state(0);
    let status = $state('idle');

    function addUrl() {
        const u = urlInput.trim();
        if (u && u.includes('apple.com') && !urls.includes(u)) {
            urls = [...urls, u];
            urlInput = '';
        }
    }

    function removeUrl(i) { urls = urls.filter((_, idx) => idx !== i); }

    async function start() {
        if (urls.length === 0) return;
        status = 'running'; logs = []; progress = 0;

        const form = new FormData();
        form.append('urls', urls.join('\n'));
        form.append('song_codec', songCodec);
        form.append('save_lyrics', saveLyrics);
        form.append('lyrics_format', lyricsFormat);
        form.append('save_cover', saveCover);

        const res = await apiPost('/api/download/start', form, true);
        if (res.error) { status = 'error'; return; }

        jobConn = connectJob(res.job_id);
        jobConn.logs.subscribe(v => logs = v);
        jobConn.progress.subscribe(v => progress = v);
        jobConn.status.subscribe(v => { if (v !== 'running') status = v; });
    }

    function cancel() { if (jobConn) jobConn.cancel(); }
</script>

<div class="page">
    <div class="page-header">
        <h2>🍎 Apple Music Downloader</h2>
        <p>Download songs, albums, and playlists from Apple Music</p>
    </div>

    <section class="card">
        <h3>URLs</h3>
        <div class="url-input-row">
            <input type="text" bind:value={urlInput} placeholder="Paste an Apple Music URL..."
                   onkeydown={(e) => e.key === 'Enter' && addUrl()} />
            <button onclick={addUrl}>Add</button>
        </div>
        {#if urls.length > 0}
            <div class="url-list">
                {#each urls as url, i}
                    <div class="url-item">
                        <span>{url}</span>
                        <button class="url-remove" onclick={() => removeUrl(i)}>✕</button>
                    </div>
                {/each}
            </div>
        {/if}
    </section>

    <div class="options-row">
        <section class="card small">
            <h3>Song Codec</h3>
            <select bind:value={songCodec}>
                <option value="aac">AAC 256kbps</option>
                <option value="aac-he">AAC-HE 64kbps</option>
                <option value="aac-binaural">AAC Binaural</option>
                <option value="aac-downmix">AAC Downmix</option>
                <option value="alac">ALAC Lossless (wrapper)</option>
            </select>
        </section>

        <section class="card small">
            <h3>Synced Lyrics</h3>
            <label class="row-label">
                <input type="checkbox" bind:checked={saveLyrics} />
                Save lyrics
            </label>
            {#if saveLyrics}
                <select bind:value={lyricsFormat}>
                    <option value="lrc">LRC</option>
                    <option value="srt">SRT</option>
                    <option value="ttml">TTML</option>
                </select>
            {/if}
        </section>

        <section class="card small">
            <h3>Options</h3>
            <label class="row-label">
                <input type="checkbox" bind:checked={saveCover} />
                Save cover art
            </label>
        </section>
    </div>

    <div class="action-row">
        {#if status === 'running'}
            <button class="btn-stop" onclick={cancel}>Stop</button>
        {:else}
            <button class="btn-go" onclick={start} disabled={urls.length === 0}>Download</button>
        {/if}
    </div>

    {#if logs.length > 0}
        <LogViewer {logs} {progress} />
    {/if}

    {#if status === 'done'}
        <div class="result-banner success">✓ Downloads complete! Check the Files tab.</div>
    {/if}
</div>

<style>
    .page { display: flex; flex-direction: column; gap: 1rem; }
    .page-header h2 { font-size: 1.3rem; color: #e4e4e7; }
    .page-header p { color: #71717a; font-size: 0.85rem; margin-top: 0.25rem; }
    .card { background: #18181b; border: 1px solid #27272a; border-radius: 8px; padding: 1rem; }
    .card h3 { font-size: 0.85rem; color: #a1a1aa; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.75rem; }
    .card.small { padding: 0.75rem; }
    .card.small h3 { font-size: 0.75rem; margin-bottom: 0.5rem; }
    .url-input-row { display: flex; gap: 0.5rem; }
    .url-input-row input { flex: 1; padding: 0.5rem 0.75rem; background: #09090b; border: 1px solid #3f3f46; border-radius: 6px; color: #e4e4e7; }
    .url-input-row input:focus { outline: none; border-color: #7c3aed; }
    .url-input-row button { padding: 0.5rem 1rem; background: #7c3aed; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }
    .url-list { margin-top: 0.5rem; display: flex; flex-direction: column; gap: 4px; }
    .url-item { display: flex; align-items: center; justify-content: space-between; padding: 0.35rem 0.6rem; background: #09090b; border-radius: 4px; font-size: 0.8rem; color: #a1a1aa; }
    .url-remove { background: none; border: none; color: #ef4444; cursor: pointer; }
    .options-row { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0.75rem; }
    select { width: 100%; padding: 0.35rem 0.5rem; background: #09090b; border: 1px solid #3f3f46; border-radius: 4px; color: #e4e4e7; font-size: 0.8rem; }
    label { font-size: 0.8rem; color: #a1a1aa; }
    .row-label { display: flex; align-items: center; gap: 0.4rem; flex-direction: row; cursor: pointer; margin-bottom: 0.5rem; }
    .action-row { display: flex; justify-content: flex-end; gap: 0.5rem; }
    .btn-go { padding: 0.6rem 1.5rem; background: #7c3aed; color: white; border: none; border-radius: 8px; cursor: pointer; font-weight: 700; }
    .btn-go:disabled { opacity: 0.5; cursor: not-allowed; }
    .btn-stop { padding: 0.6rem 1.5rem; background: #dc2626; color: white; border: none; border-radius: 8px; cursor: pointer; font-weight: 700; }
    .result-banner { padding: 0.75rem 1rem; border-radius: 8px; font-weight: 600; font-size: 0.9rem; }
    .result-banner.success { background: #052e16; color: #4ade80; border: 1px solid #166534; }
</style>
