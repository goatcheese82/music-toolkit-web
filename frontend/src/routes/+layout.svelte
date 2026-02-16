<script>
    let { children } = $props();
    let currentPath = $state('/');

    if (typeof window !== 'undefined') {
        currentPath = window.location.pathname;
    }
</script>

<div class="app">
    <header>
        <div class="brand">
            <span class="logo">🎤</span>
            <h1>Music Toolkit</h1>
        </div>
        <nav>
            <a href="/" class:active={currentPath === '/'}>Karaoke</a>
            <a href="/download" class:active={currentPath === '/download'}>Download</a>
            <a href="/separate" class:active={currentPath === '/separate'}>Separate</a>
            <a href="/files" class:active={currentPath === '/files'}>Files</a>
        </nav>
    </header>
    <main>
        {@render children()}
    </main>
</div>

<style>
    :global(*) { margin: 0; padding: 0; box-sizing: border-box; }
    :global(body) {
        background: #09090b; color: #d4d4d8;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    }
    .app { min-height: 100vh; display: flex; flex-direction: column; }
    header {
        display: flex; align-items: center; justify-content: space-between;
        padding: 0.75rem 1.5rem; background: #18181b;
        border-bottom: 1px solid #27272a;
    }
    .brand { display: flex; align-items: center; gap: 0.5rem; }
    .logo { font-size: 1.5rem; }
    h1 { font-size: 1.1rem; font-weight: 700; color: #e4e4e7; }
    nav { display: flex; gap: 0.25rem; }
    nav a {
        padding: 0.4rem 0.9rem; border-radius: 6px;
        color: #a1a1aa; text-decoration: none; font-size: 0.85rem;
        font-weight: 500; transition: all 0.15s;
    }
    nav a:hover { background: #27272a; color: #e4e4e7; }
    nav a.active { background: #7c3aed; color: white; }
    main {
        flex: 1; max-width: 900px; width: 100%;
        margin: 0 auto; padding: 1.5rem;
    }
</style>
