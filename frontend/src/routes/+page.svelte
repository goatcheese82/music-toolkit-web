<script>
    import { apiPost, connectJob } from '$lib/api.js';
    import LogViewer from '$lib/LogViewer.svelte';
    import LyricsEditor from '$lib/LyricsEditor.svelte';

    let urlInput = $state('');
    let urls = $state([]);
    let whisperModel = $state('base');
    let language = $state('en');
    let separatorModel = $state('model_bs_roformer_ep_317_sdr_12.9755.ckpt');
    let resolution = $state('1920x1080');
    let fontName = $state('Arial');
    let fontColor = $state('#FFFFFF');
    let highlightColor = $state('#FFD400');
    let bgColor = $state('#000000');
    let bitrate = $state('192');
    let editLyrics = $state(true);

    let jobConn = $state(null);
    let logs = $state([]);
    let progress = $state(0);
    let status = $state('idle');
    let lyricsToEdit = $state(null);

    function addUrl() {
        const u = urlInput.trim();
        if (u && u.includes('apple.com') && !urls.includes(u)) {
            urls = [...urls, u];
            urlInput = '';
        }
    }

    function removeUrl(i) {
        urls = urls.filter((_, idx) => idx !== i);
    }

    async function start() {
        if (urls.length === 0) return;
        status = 'running';
        logs = [];
        progress = 0;

        const form = new FormData();
        form.append('urls', urls.join('\n'));
        form.append('whisper_model', whisperModel);
        form.append('language', language);
        form.append('separator_model', separatorModel);
        form.append('resolution', resolution);
        form.append('font_name', fontName);
        form.append('font_color', fontColor);
        form.append('highlight_color', highlightColor);
        form.append('bg_color', bgColor);
        form.append('bitrate', bitrate);
        form.append('edit_lyrics', editLyrics);

        const res = await apiPost('/api/karaoke/start', form, true);
        if (res.error) { status = 'error'; return; }

        jobConn = connectJob(res.job_id);
        jobConn.logs.subscribe(v => logs = v);
        jobConn.progress.subscribe(v => progress = v);
        jobConn.status.subscribe(v => { if (v !== 'running') status = v; });
        jobConn.lyricsEdit.subscribe(v => { if (v) lyricsToEdit = v; });
    }

    async function handleLyricsSave(editedSongs) {
        await apiPost('/api/lyrics/save', { songs: editedSongs });
        lyricsToEdit = null;
        if (jobConn) jobConn.lyricsSaved();
    }

    function handleLyricsCancel() {
        lyricsToEdit = null;
        if (jobConn) jobConn.cancel();
        status = 'idle';
    }

    function cancel() {
        if (jobConn) jobConn.cancel();
    }
</script>

<div class="page">
    <div class="page-header">
        <h2>🎤 Karaoke Generator</h2>
        <p>Paste Apple Music URLs → download, separate, align, render karaoke videos</p>
    </div>

    {#if lyricsToEdit}
        <LyricsEditor
            songs={lyricsToEdit}
            onsave={handleLyricsSave}
            oncancel={handleLyricsCancel}
        />
    {:else}
        <section class="card">
            <h3>Apple Music URLs</h3>
            <div class="url-input-row">
                <input type="text" bind:value={urlInput} placeholder="Paste an Apple Music URL..."
                       onkeydown={(e) => e.key === 'Enter' && addUrl()} />
                <button onclick={addUrl}>Add</button>
            </div>
            {#if urls.length > 0}
                <div class="url-list">
                    {#each urls as url, i}
                        <div class="url-item">
                            <span class="url-text">{url}</span>
                            <button class="url-remove" onclick={() => removeUrl(i)}>✕</button>
                        </div>
                    {/each}
                </div>
            {/if}
        </section>

        <div class="options-grid">
            <section class="card small">
                <h3>Alignment</h3>
                <label>Whisper Model
                    <select bind:value={whisperModel}>
                        <option>tiny</option><option>base</option>
                        <option>small</option><option>medium</option>
                        <option>large-v3</option>
                    </select>
                </label>
                <label>Language
                    <input type="text" bind:value={language} />
                </label>
            </section>

            <section class="card small">
                <h3>Video Output</h3>
                <label>Resolution
                    <select bind:value={resolution}>
                        <option>1920x1080</option><option>1280x720</option>
                        <option>2560x1440</option><option>3840x2160</option>
                    </select>
                </label>
                <label>Audio Bitrate
                    <select bind:value={bitrate}>
                        <option>128</option><option>192</option>
                        <option>256</option><option>320</option>
                    </select>
                </label>
            </section>

            <section class="card small">
                <h3>Colors</h3>
                <label>Text <input type="color" bind:value={fontColor} /></label>
                <label>Highlight <input type="color" bind:value={highlightColor} /></label>
                <label>Background <input type="color" bind:value={bgColor} /></label>
            </section>

            <section class="card small">
                <h3>Separation</h3>
                <label>Model
                    <select bind:value={separatorModel}>
                        <option value="model_bs_roformer_ep_317_sdr_12.9755.ckpt">BS-RoFormer (12.97 SDR)</option>
                        <option value="model_bs_roformer_ep_368_sdr_12.9628.ckpt">BS-RoFormer (12.96 SDR)</option>
                        <option value="vocals_mel_band_roformer.ckpt">MelBand RoFormer (12.6 SDR)</option>
                        <option value="htdemucs_ft.yaml">Demucs FT (legacy)</option>
                    </select>
                </label>
                <label>Font
                    <input type="text" bind:value={fontName} placeholder="Arial" />
                </label>
            </section>
        </div>

        <div class="action-row">
            <label class="checkbox-label">
                <input type="checkbox" bind:checked={editLyrics} />
                Edit lyrics before alignment
            </label>
            <div class="action-buttons">
                {#if status === 'running'}
                    <button class="btn-stop" onclick={cancel}>Stop</button>
                {:else}
                    <button class="btn-go" onclick={start} disabled={urls.length === 0}>
                        Create Karaoke
                    </button>
                {/if}
            </div>
        </div>

        {#if logs.length > 0}
            <LogViewer {logs} {progress} />
        {/if}

        {#if status === 'done'}
            <div class="result-banner success">✓ Complete! Check the Files tab for your videos.</div>
        {:else if status === 'error'}
            <div class="result-banner error">✗ Something went wrong. Check logs above.</div>
        {/if}
    {/if}
</div>

<style>
    .page { display: flex; flex-direction: column; gap: 1rem; }
    .page-header h2 { font-size: 1.3rem; color: #e4e4e7; }
    .page-header p { color: #71717a; font-size: 0.85rem; margin-top: 0.25rem; }
    .card {
        background: #18181b; border: 1px solid #27272a; border-radius: 8px;
        padding: 1rem;
    }
    .card h3 {
        font-size: 0.85rem; color: #a1a1aa; text-transform: uppercase;
        letter-spacing: 0.05em; margin-bottom: 0.75rem;
    }
    .card.small { padding: 0.75rem; }
    .card.small h3 { font-size: 0.75rem; margin-bottom: 0.5rem; }

    .url-input-row { display: flex; gap: 0.5rem; }
    .url-input-row input {
        flex: 1; padding: 0.5rem 0.75rem; background: #09090b;
        border: 1px solid #3f3f46; border-radius: 6px; color: #e4e4e7;
        font-size: 0.9rem;
    }
    .url-input-row input:focus { outline: none; border-color: #7c3aed; }
    .url-input-row button {
        padding: 0.5rem 1rem; background: #7c3aed; color: white;
        border: none; border-radius: 6px; cursor: pointer; font-weight: 600;
    }

    .url-list { margin-top: 0.5rem; display: flex; flex-direction: column; gap: 4px; }
    .url-item {
        display: flex; align-items: center; justify-content: space-between;
        padding: 0.35rem 0.6rem; background: #09090b; border-radius: 4px;
        font-size: 0.8rem; color: #a1a1aa;
    }
    .url-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
    .url-remove {
        background: none; border: none; color: #ef4444; cursor: pointer;
        font-size: 0.9rem; padding: 0 0.25rem;
    }

    .options-grid {
        display: grid; grid-template-columns: 1fr 1fr;
        gap: 0.75rem;
    }
    label {
        display: flex; flex-direction: column; gap: 0.25rem;
        font-size: 0.8rem; color: #a1a1aa; margin-bottom: 0.5rem;
    }
    select, .card input[type="text"] {
        padding: 0.35rem 0.5rem; background: #09090b;
        border: 1px solid #3f3f46; border-radius: 4px; color: #e4e4e7;
        font-size: 0.8rem;
    }
    input[type="color"] {
        width: 40px; height: 28px; border: 1px solid #3f3f46;
        border-radius: 4px; background: #09090b; cursor: pointer;
    }

    .action-row {
        display: flex; align-items: center; justify-content: space-between;
    }
    .checkbox-label {
        flex-direction: row; align-items: center; gap: 0.4rem;
        font-size: 0.85rem; color: #d4d4d8; cursor: pointer;
    }
    .action-buttons { display: flex; gap: 0.5rem; }
    .btn-go {
        padding: 0.6rem 1.5rem; background: #7c3aed; color: white;
        border: none; border-radius: 8px; cursor: pointer;
        font-weight: 700; font-size: 0.95rem;
    }
    .btn-go:disabled { opacity: 0.5; cursor: not-allowed; }
    .btn-go:hover:not(:disabled) { background: #6d28d9; }
    .btn-stop {
        padding: 0.6rem 1.5rem; background: #dc2626; color: white;
        border: none; border-radius: 8px; cursor: pointer;
        font-weight: 700; font-size: 0.95rem;
    }

    .result-banner {
        padding: 0.75rem 1rem; border-radius: 8px; font-weight: 600;
        font-size: 0.9rem;
    }
    .result-banner.success { background: #052e16; color: #4ade80; border: 1px solid #166534; }
    .result-banner.error { background: #2c0b0e; color: #f87171; border: 1px solid #7f1d1d; }
</style>
