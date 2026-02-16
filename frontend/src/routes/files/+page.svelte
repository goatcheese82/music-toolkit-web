<script>
    import { apiGet } from '$lib/api.js';
    import { onMount } from 'svelte';

    let files = $state([]);
    let loading = $state(true);

    onMount(async () => {
        await refresh();
    });

    async function refresh() {
        loading = true;
        const res = await apiGet('/api/outputs');
        files = res.files || [];
        loading = false;
    }

    function formatSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / 1024 / 1024).toFixed(1) + ' MB';
    }

    function icon(f) {
        if (f.is_video) return '🎬';
        if (f.is_audio) return '🎵';
        if (f.is_lrc) return '📝';
        return '📄';
    }
</script>

<div class="page">
    <div class="page-header">
        <h2>📁 Output Files</h2>
        <div class="header-actions">
            <button class="btn-refresh" onclick={refresh}>↻ Refresh</button>
        </div>
    </div>

    {#if loading}
        <div class="loading">Loading...</div>
    {:else if files.length === 0}
        <div class="empty">No output files yet. Generate some karaoke videos or separate some stems!</div>
    {:else}
        <div class="file-grid">
            {#each files as f}
                <a class="file-card" href="/api/outputs/{f.path}" download>
                    <span class="file-icon">{icon(f)}</span>
                    <div class="file-info">
                        <div class="file-name">{f.name}</div>
                        <div class="file-meta">
                            {formatSize(f.size)}
                            {#if f.path.includes('/')}
                                · {f.path.split('/').slice(0, -1).join('/')}
                            {/if}
                        </div>
                    </div>
                </a>
            {/each}
        </div>
    {/if}
</div>

<style>
    .page { display: flex; flex-direction: column; gap: 1rem; }
    .page-header {
        display: flex; justify-content: space-between; align-items: center;
    }
    .page-header h2 { font-size: 1.3rem; color: #e4e4e7; }
    .btn-refresh {
        padding: 0.4rem 0.8rem; background: #27272a; color: #a1a1aa;
        border: none; border-radius: 6px; cursor: pointer; font-size: 0.85rem;
    }
    .btn-refresh:hover { background: #3f3f46; color: #e4e4e7; }
    .loading, .empty { color: #71717a; text-align: center; padding: 3rem; }

    .file-grid { display: flex; flex-direction: column; gap: 0.5rem; }
    .file-card {
        display: flex; align-items: center; gap: 0.75rem;
        padding: 0.75rem 1rem; background: #18181b;
        border: 1px solid #27272a; border-radius: 8px;
        text-decoration: none; color: inherit; transition: all 0.15s;
    }
    .file-card:hover { border-color: #7c3aed; background: #1e1e2e; }
    .file-icon { font-size: 1.5rem; }
    .file-info { flex: 1; }
    .file-name { color: #e4e4e7; font-weight: 500; font-size: 0.9rem; }
    .file-meta { color: #71717a; font-size: 0.75rem; margin-top: 0.15rem; }
</style>
