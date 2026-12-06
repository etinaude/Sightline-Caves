import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// A single-page app: map_merge.sh's Python server serves build/ and puts the run's token into
// build/index.html (see server.py).
export default defineConfig({
	plugins: [
		sveltekit({
			preprocess: vitePreprocess(),
			adapter: adapter({ fallback: 'index.html' })
		})
	],
	css: {
		preprocessorOptions: {
			scss: { loadPaths: ['src/lib/styles'] }
		}
	},
	build: {
		target: 'es2022',
		chunkSizeWarningLimit: 1000 // three.js is most of it
	}
});
