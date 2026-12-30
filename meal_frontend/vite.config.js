import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const PUBLICOS = ['/icono.svg', '/manifest.webmanifest']

/**
 * Compila src/sw.js con la lista de ficheros que hacen falta para abrir la
 * aplicación sin red. Los PDF se quedan fuera: pesan más que todo lo demás junto
 * y solo se piden al pulsar su botón. Las letras de otros alfabetos, también.
 */
const sinCobertura = () => ({
  name: 'sin-cobertura',
  apply: 'build',
  enforce: 'post',
  generateBundle(_, ficheros) {
    const imprescindibles = Object.values(ficheros).filter(f =>
      f.type === 'chunk' ? f.isEntry || entradaDe(ficheros).imports.includes(f.fileName)
        : f.fileName.endsWith('.css') || /geist-latin(-ext)?-.*\.woff2$/.test(f.fileName))
    const rutas = ['/index.html', ...PUBLICOS, ...imprescindibles.map(f => `/${f.fileName}`)]
    const plantilla = readFileSync(new URL('./src/sw.js', import.meta.url), 'utf8')
    // Los ficheros llevan su huella en el nombre, menos el HTML y los públicos.
    const version = createHash('sha256').update(plantilla).update(rutas.join())
      .update(readFileSync(new URL('./index.html', import.meta.url)))
      .update(PUBLICOS.map(f => readFileSync(new URL(`./public${f}`, import.meta.url), 'utf8')).join())
      .digest('hex').slice(0, 10)
    this.emitFile({
      type: 'asset',
      fileName: 'sw.js',
      source: plantilla.replace('= __FICHEROS__', `= ${JSON.stringify(rutas)}`).replace("-__VERSION__'", `-${version}'`),
    })
  },
})

const entradaDe = (ficheros) => Object.values(ficheros).find(f => f.type === 'chunk' && f.isEntry)

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), sinCobertura()],
})
