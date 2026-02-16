<script>
    import { apiPost, connectJob } from '$lib/api.js';
    import LogViewer from '$lib/LogViewer.svelte';

    let file = $state(null);
    let model = $state('model_bs_roformer_ep_317_sdr_12.9755.ckpt');
    let dragOver = $state(false);

    let jobConn = $state(null);
    let logs = $state([]);
    let progress = $state(0);
    let status = $state('idle');
    let resultFiles = $state([]);

    function handleDrop(e) {
        e.preventDefault();
        dragOver = false;
        if (e.dataTransfer.files.length > 0) {
            file = e.dataTransfer.files[0];
        }
    }

    function handleFileInput(e) {
        if (e.target.files.length > 0) {
            file = e.target.files[0];
        }
    }

    async function start() {
        if (!file) return;
        status = 'running'; logs = []; progress = 0; resultFiles = [];

        const form = new FormData();
        form.append('file', file);
        form.append('model', model);

        const res = await apiPost('/api/separate/start', form, true);
        if (res.error) { status = 'error'; return; }

        jobConn = connectJob(res.job_id);
        jobConn.logs.subscribe(v => logs = v);
        jobConn.progress.subscribe(v => progress = v);
        jobConn.status.subscribe(v => { if (v !== 'running') status = v; });
        jobConn.result.subscribe(v => {
            if (v && v.result && v.result.files) resultFiles = v.result.files;
        });
    }

    function cancel() { if (jobConn) jobConn.cancel(); }
</script>

<div class="page">
    <div class="page-header">
        <h2>🎛️ Stem Separation</h2>
        <p>Upload audio to separate vocals and instrumentals using AI</p>
    </div>

    <section class="card">
        <h3>Audio File</h3>
        <div class="drop-zone" class:dragover={dragOver}
             ondragover={(e) => { e.preventDefault(); dragOver = true; }}
             ondragleave={() => dragOver = false}
             ondrop={handleDrop}
             onclick={() => document.getElementById('file-input').click()}>
            {#if file}
                <div class="file-name">🎵 {file.name} <span class="file-size">({(file.size / 1024 / 1024).toFixed(1)} MB)</span></div>
            {:else}
                <div class="drop-text">Drop an audio file here or click to browse</div>
                <div class="drop-hint">Supports WAV, MP3, FLAC, M4A, OGG</div>
            {/if}
        </div>
        <input id="file-input" type="file" accept="audio/*" style="display:none" onchange={handleFileInput} />
    </section>

    <section class="card small">
        <h3>Separation Model</h3>
        <select bind:value={model}>
            <option value="model_bs_roformer_ep_317_sdr_12.9755.ckpt">BS-RoFormer (12.97 SDR) — Best quality</option>
            <option value="model_bs_roformer_ep_368_sdr_12.9628.ckpt">BS-RoFormer (12.96 SDR)</option>
            <option value="vocals_mel_band_roformer.ckpt">MelBand RoFormer (12.6 SDR)</option>
            <option value="htdemucs_ft.yaml">Demucs Fine-tuned (legacy)</option>
            <option value="htdemucs.yaml">Demucs Standard (legacy)</option>
        </select>
    </section>

    <div class="action-row">
        {#if status === 'running'}
            <button class="btn-stop" onclick={cancel}>Stop</button>
        {:else}
            <button class="btn-go" onclick={start} disabled={!file}>Separate</button>
        {/if}
    </div>

    {#if logs.length > 0}
        <LogViewer {logs} {progress} />
    {/if}

    {#if status === 'done' && resultFiles.length > 0}
        <section class="card">
            <h3>Results</h3>
            <div class="file-list">
                {#each resultFiles as f}
                    <a class="file-link" href="/api/outputs/{f}" download>
                        📁 {f.split('/').pop()}
                    </a>
                {/each}
            </div>
        </section>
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

    .drop-zone {
        border: 2px dashed #3f3f46; border-radius: 8px; padding: 2rem;
        text-align: center; cursor: pointer; transition: all 0.2s;
    }
    .drop-zone:hover, .drop-zone.dragover {
        border-color: #7c3aed; background: rgba(124, 58, 237, 0.05);
    }
    .drop-text { color: #a1a1aa; font-size: 0.95rem; }
    .drop-hint { color: #52525b; font-size: 0.8rem; margin-top: 0.25rem; }
    .file-name { color: #c4b5fd; font-weight: 600; }
    .file-size { color: #71717a; font-weight: 400; }

    select { width: 100%; padding: 0.4rem 0.5rem; background: #09090b; border: 1px solid #3f3f46; border-radius: 4px; color: #e4e4e7; font-size: 0.85rem; }
    .action-row { display: flex; justify-content: flex-end; gap: 0.5rem; }
    .btn-go { padding: 0.6rem 1.5rem; background: #7c3aed; color: white; border: none; border-radius: 8px; cursor: pointer; font-weight: 700; }
    .btn-go:disabled { opacity: 0.5; cursor: not-allowed; }
    .btn-stop { padding: 0.6rem 1.5rem; background: #dc2626; color: white; border: none; border-radius: 8px; cursor: pointer; font-weight: 700; }

    .file-list { display: flex; flex-direction: column; gap: 0.5rem; }
    .file-link {
        display: block; padding: 0.5rem 0.75rem; background: #09090b;
        border-radius: 6px; color: #c4b5fd; text-decoration: none;
        font-size: 0.85rem;
    }
    .file-link:hover { background: #1e1e2e; }
</style>
