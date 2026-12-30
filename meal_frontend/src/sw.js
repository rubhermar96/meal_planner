/**
 * Guarda la aplicación en el móvil para que se abra sin cobertura.
 *
 * Solo guarda el programa (HTML, código, estilos y letra), nunca datos: la lista
 * de la compra la guarda la propia aplicación (features/shopping_list/copias.js).
 *
 * vite.config.js sustituye __FICHEROS__ y __VERSION__ al compilar. En desarrollo
 * no se usa.
 */
const FICHEROS = __FICHEROS__;
const CACHE = 'mealplanner-__VERSION__';
// Con cobertura mala la petición no falla, se queda esperando. Pasado esto se
// abre lo guardado.
const PACIENCIA = 3000;

self.addEventListener('install', (evento) => {
    evento.waitUntil((async () => {
        const cache = await caches.open(CACHE);
        // `reload`: que no salga de la caché normal del navegador algo antiguo.
        await cache.addAll(FICHEROS.map(f => new Request(f, { cache: 'reload' })));
        await self.skipWaiting();
    })());
});

self.addEventListener('activate', (evento) => {
    evento.waitUntil((async () => {
        for (const nombre of await caches.keys()) {
            if (nombre.startsWith('mealplanner-') && nombre !== CACHE) await caches.delete(nombre);
        }
        await self.clients.claim();
    })());
});

// Sin `ignoreVary`, un servidor que responda "Vary: Origin" haría que no se
// encontrase lo guardado: se pidió sin esa cabecera y la página sí la manda.
const guardado = (peticion) => caches.match(peticion, { cacheName: CACHE, ignoreVary: true });

const abrirAplicacion = async (peticion) => {
    const guardada = await guardado('/index.html');
    const deLaRed = fetch(peticion);
    if (!guardada) return deLaRed;
    const espera = new Promise(r => setTimeout(r, PACIENCIA, guardada));
    // Un error del servidor (502 al reiniciarlo) también se salva con lo guardado.
    return Promise.race([deLaRed.then(r => (r.status >= 500 ? guardada : r), () => guardada), espera]);
};

self.addEventListener('fetch', (evento) => {
    const { request } = evento;
    const url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;
    // Por si la API acaba en el mismo dominio que la aplicación.
    if (/^\/(api|admin|media|static)\//.test(url.pathname)) return;

    if (request.mode === 'navigate') {
        evento.respondWith(abrirAplicacion(request));
    } else if (FICHEROS.includes(url.pathname)) {
        evento.respondWith((async () => await guardado(request) ?? fetch(request))());
    }
});
