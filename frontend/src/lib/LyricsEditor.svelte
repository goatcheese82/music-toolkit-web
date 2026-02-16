<script>
    let { songs = [], onsave, oncancel } = $props();
    let activeTab = $state(0);
    let findText = $state('');
    let replaceText = $state('');
    let matchCase = $state(false);

    // Local copies of lyrics for editing
    let editedLyrics = $state(songs.map(s => s.lyrics));

    function findAndReplace() {
        if (!findText) return;
        let content = editedLyrics[activeTab];
        if (matchCase) {
            editedLyrics[activeTab] = content.replaceAll(findText, replaceText);
        } else {
            const regex = new RegExp(findText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
            editedLyrics[activeTab] = content.replace(regex, replaceText);
        }
    }

    function handleSave() {
        const result = songs.map((s, i) => ({
            ...s,
            lyrics: editedLyrics[i]
        }));
        onsave(result);
    }
</script>

<div class="lyrics-editor">
    <div class="editor-header">
        <h3>✏️ Edit Lyrics</h3>
        <p class="hint">Fix incorrect words, remove unwanted lines, adjust timestamps. Click Continue when ready.</p>
    </div>

    <div class="find-replace">
        <input type="text" placeholder="Find..." bind:value={findText}
               onkeydown={(e) => e.key === 'Enter' && findAndReplace()} />
        <input type="text" placeholder="Replace..." bind:value={replaceText} />
        <button onclick={findAndReplace}>Replace All</button>
        <label class="case-toggle">
            <input type="checkbox" bind:checked={matchCase} />
            Aa
        </label>
    </div>

    {#if songs.length > 1}
        <div class="tabs">
            {#each songs as song, i}
                <button class="tab" class:active={activeTab === i}
                        onclick={() => activeTab = i}>
                    {song.audio.substring(0, 30)}
                </button>
            {/each}
        </div>
    {/if}

    <div class="editor-body">
        {#if songs[activeTab]}
            <div class="song-label">🎵 {songs[activeTab].audio}</div>
            <textarea
                bind:value={editedLyrics[activeTab]}
                spellcheck="false"
            ></textarea>
        {/if}
    </div>

    <div class="editor-actions">
        <button class="btn-cancel" onclick={oncancel}>Cancel</button>
        <button class="btn-continue" onclick={handleSave}>Continue →</button>
    </div>
</div>

<style>
    .lyrics-editor {
        display: flex; flex-direction: column; gap: 0.75rem;
        background: #18181b; border: 1px solid #27272a; border-radius: 8px;
        padding: 1.25rem;
    }
    .editor-header h3 { margin: 0; font-size: 1.1rem; color: #e4e4e7; }
    .hint { color: #71717a; font-size: 0.8rem; margin: 0.25rem 0 0; }
    .find-replace {
        display: flex; gap: 0.5rem; align-items: center;
    }
    .find-replace input[type="text"] {
        flex: 1; padding: 0.4rem 0.6rem; background: #09090b;
        border: 1px solid #3f3f46; border-radius: 4px; color: #e4e4e7;
        font-size: 0.85rem;
    }
    .find-replace button {
        padding: 0.4rem 0.75rem; background: #3f3f46; color: #e4e4e7;
        border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;
        white-space: nowrap;
    }
    .find-replace button:hover { background: #52525b; }
    .case-toggle {
        display: flex; align-items: center; gap: 0.25rem;
        color: #a1a1aa; font-size: 0.8rem; cursor: pointer;
    }
    .tabs { display: flex; gap: 2px; overflow-x: auto; }
    .tab {
        padding: 0.4rem 0.75rem; background: #27272a; color: #a1a1aa;
        border: none; border-radius: 4px 4px 0 0; cursor: pointer;
        font-size: 0.8rem; white-space: nowrap;
    }
    .tab.active { background: #09090b; color: #e4e4e7; }
    .song-label {
        font-weight: 600; font-size: 0.9rem; color: #c4b5fd;
        margin-bottom: 0.25rem;
    }
    .editor-body { flex: 1; display: flex; flex-direction: column; }
    textarea {
        flex: 1; min-height: 350px; background: #09090b;
        border: 1px solid #27272a; border-radius: 6px; padding: 0.75rem;
        font-family: 'JetBrains Mono', 'Fira Code', monospace;
        font-size: 0.85rem; line-height: 1.6; color: #d4d4d8;
        resize: vertical;
    }
    textarea:focus { outline: none; border-color: #7c3aed; }
    .editor-actions { display: flex; justify-content: flex-end; gap: 0.75rem; }
    .btn-cancel {
        padding: 0.5rem 1.25rem; background: #27272a; color: #a1a1aa;
        border: none; border-radius: 6px; cursor: pointer;
    }
    .btn-continue {
        padding: 0.5rem 1.5rem; background: #7c3aed; color: white;
        border: none; border-radius: 6px; cursor: pointer; font-weight: 600;
    }
    .btn-continue:hover { background: #6d28d9; }
</style>
