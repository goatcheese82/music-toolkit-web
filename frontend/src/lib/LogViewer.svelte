<script>
    let { logs = [], progress = 0 } = $props();
    let logEl;

    $effect(() => {
        if (logEl && logs.length) {
            logEl.scrollTop = logEl.scrollHeight;
        }
    });
</script>

<div class="log-viewer">
    <div class="progress-bar">
        <div class="progress-fill" style="width: {progress}%"></div>
        <span class="progress-text">{Math.round(progress)}%</span>
    </div>
    <div class="log-output" bind:this={logEl}>
        {#each logs as line}
            <div class="log-line">{line}</div>
        {/each}
    </div>
</div>

<style>
    .log-viewer { display: flex; flex-direction: column; gap: 0.5rem; }
    .progress-bar {
        height: 24px; background: #1e1e2e; border-radius: 6px;
        overflow: hidden; position: relative;
    }
    .progress-fill {
        height: 100%; background: linear-gradient(90deg, #7c3aed, #a855f7);
        transition: width 0.3s ease;
    }
    .progress-text {
        position: absolute; inset: 0; display: flex;
        align-items: center; justify-content: center;
        font-size: 0.75rem; font-weight: 600; color: #e4e4e7;
    }
    .log-output {
        background: #09090b; border: 1px solid #27272a; border-radius: 6px;
        padding: 0.75rem; font-family: 'JetBrains Mono', 'Fira Code', monospace;
        font-size: 0.75rem; line-height: 1.5; max-height: 300px;
        overflow-y: auto; color: #a1a1aa;
    }
    .log-line { white-space: pre-wrap; word-break: break-all; }
</style>
