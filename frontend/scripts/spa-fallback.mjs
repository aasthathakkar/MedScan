// MedScan is a single-page app: every page is dist/index.html and the app
// picks the page from the address. Hosts only know about real files, so a
// direct visit to /auth/callback (where sign-in returns) or a refresh on
// /symptoms would get "Not Found". Give each route its own copy, plus a
// 404.html fallback for hosts that use one.
import { copyFileSync, mkdirSync } from 'node:fs'

const routes = ['auth', 'auth/callback', 'symptoms', 'scan', 'check', 'medicines', 'history']
for (const r of routes) {
  mkdirSync(`dist/${r}`, { recursive: true })
  copyFileSync('dist/index.html', `dist/${r}/index.html`)
}
copyFileSync('dist/index.html', 'dist/404.html')
console.log(`spa-fallback: index.html copied to ${routes.length} routes and 404.html`)
