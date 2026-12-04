/* FILM-3 — textura de película (grano, halation, bloom, viñeta) sobre el JPEG. Gemelo exacto de `textura.py`: enteros, sin coma
 * flotante ni NEON, mismo orden de operaciones. Se llama al final del procesado de `lutjpg.c` (después del `.cube`).
 *
 * Todo con enteros y aritmética envolvente en uint32 para el grano: el hash depende sólo de (x, y, semilla), así que el resultado no
 * cambia con el reparto de hilos ni con el orden de las llamadas.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "textura.h"

#define GRANO_MAX 26
#define LADO 512                /* el grano es periódico de 512×512: mismo patrón en la versión normal y en la rápida */
#define UMBRAL_HALATION 200
#define UMBRAL_BLOOM 225

static int limita(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

/* Box blur separable de un plano uint8 con ventana recortada en los bordes (idéntico al numpy de textura.py). */
static void box(uint8_t *plano, int w, int h, int r) {
    if (r <= 0) return;
    int *tmp = malloc(sizeof(int) * (size_t)w * (size_t)h);
    int *acc = malloc(sizeof(int) * (size_t)(w > h ? w : h));
    if (!tmp || !acc) { free(tmp); free(acc); return; }
    for (int y = 0; y < h; y++) {                                   /* horizontal */
        int *fila = tmp + (size_t)y * w;
        int s = 0, n = 0;
        for (int x = 0; x <= r && x < w; x++) { s += plano[y * w + x]; n++; }
        for (int x = 0; x < w; x++) {
            fila[x] = s / n;
            if (x - r >= 0) { s -= plano[y * w + x - r]; n--; }
            if (x + r + 1 < w) { s += plano[y * w + x + r + 1]; n++; }
        }
    }
    for (int x = 0; x < w; x++) {                                   /* vertical */
        int s = 0, n = 0;
        for (int y = 0; y <= r && y < h; y++) { s += tmp[y * w + x]; n++; }
        for (int y = 0; y < h; y++) {
            plano[y * w + x] = (uint8_t)(s / n);
            if (y - r >= 0) { s -= tmp[(y - r) * w + x]; n--; }
            if (y + r + 1 < h) { s += tmp[(y + r + 1) * w + x]; n++; }
        }
    }
    free(tmp);
    free(acc);
}

static uint32_t hash(uint32_t x, uint32_t y, uint32_t semilla) {     /* lowbias32 */
    uint32_t z = x * 0x9E3779B1u ^ y * 0x85EBCA6Bu ^ (semilla * 0xC2B2AE35u);
    z ^= z >> 16;
    z *= 0x7FEB352Du;
    z ^= z >> 15;
    z *= 0x846CA68Bu;
    z ^= z >> 16;
    return z;
}

/* ---------- versión de coste mínimo (`p->rapido`): lo que no depende de la imagen va en tablas ---------- */

static uint8_t grano_tile[LADO][LADO];  /* se llena una vez por proceso (también vale para la versión normal) */
static uint32_t grano_semilla = 0;
static int grano_listo = 0;

/* ---------- grano de película (`grano_modelo` 0): campo de banda limitada + curva de σ(l) ---------- */
#define GRANO_SIGMA 15          /* σ objetivo en medios tonos con grano = 100 (misma que el modelo plano: 26/√3) */
#define GRANO_ESCALAS 2         /* estructura fina + grumos, dos campos independientes */
#define CURVA_A 8               /* σ(l) = 0 hasta 8, rampa hasta 80, meseta 80…176, rampa hasta 248, 0 después */
#define CURVA_B 80
#define CURVA_C 176
#define CURVA_D 248

static int16_t grano_campo[GRANO_ESCALAS][LADO][LADO];   /* σ ≈ 256 por escala: 2 × 512 KB en BSS */
static int grano_tabla[GRANO_ESCALAS][256];             /* (σ(l)·grano·peso) en 1/256 de LSB */
static const int grano_escala_tam[GRANO_ESCALAS] = {1, 8};    /* tam de cada escala: 1 = grano de 2 px, 8 = grumos de ~4 px */
static const int grano_escala_num[GRANO_ESCALAS] = {3, 3};    /* pesos en σ: 3/4 (fina) y 3/5 (gruesa) → pico 15,02 */
static const int grano_escala_den[GRANO_ESCALAS] = {4, 5};
static uint32_t grano_semilla_p = 0xFFFFFFFFu;
static int grano_tam_p = -1, grano_fuerza_p = -1;
static int grano_listo_p = 0;

static int piso_div(int a, int b) { return a >= 0 ? a / b : -(((-a) + b - 1) / b); }  /* división hacia abajo, como `//` */
static int piso4(int s) { s += 2; return s >= 0 ? s >> 2 : -(((-s) + 3) >> 2); }     /* (s+2)>>2 con suelo, como el numpy */

static int isqrt_i(long long n) {                       /* raíz entera por Newton: idéntica a `isqrt` de textura.py */
    if (n <= 0) return 0;
    long long x = n, y;
    while ((y = (x + n / x) / 2) < x) x = y;
    return (int)x;
}

/* Rellena `grano_campo` (una vez por semilla y tamaño) y las tablas σ(l) de cada escala. */
static void grano_prepara_pelicula(uint32_t semilla, int tam, int grano) {
    if (grano_listo_p && grano_semilla_p == semilla && grano_tam_p == tam && grano_fuerza_p == grano) return;  /* ≈2 ms */
    static int a[LADO][LADO];                            /* 1 MB de trabajo, sólo al arrancar */
    static int col[LADO];
    for (int k = 0; k < GRANO_ESCALAS; k++) {
        const int dif = k == 0 ? (tam > 0 ? tam : grano_escala_tam[0]) : grano_escala_tam[k];
        for (int y = 0; y < LADO; y++)
            for (int x = 0; x < LADO; x++)
                a[y][x] = (int)(hash((uint32_t)x, (uint32_t)y, semilla + (uint32_t)k) >> 24) - 128;
        for (int p = 0; p < dif; p++) {                  /* [1,2,1] en y y luego en x, en toro: el mismo orden que el numpy */
            for (int x = 0; x < LADO; x++) {
                for (int y = 0; y < LADO; y++) col[y] = piso4(a[(y + LADO - 1) & (LADO - 1)][x] + 2 * a[y][x] + a[(y + 1) & (LADO - 1)][x]);
                for (int y = 0; y < LADO; y++) a[y][x] = col[y];
            }
            for (int y = 0; y < LADO; y++) {
                for (int x = 0; x < LADO; x++)
                    col[x] = piso4(a[y][(x + LADO - 1) & (LADO - 1)] + 2 * a[y][x] + a[y][(x + 1) & (LADO - 1)]);
                for (int x = 0; x < LADO; x++) a[y][x] = col[x];
            }
        }
        long long s = 0;
        for (int y = 0; y < LADO; y++)
            for (int x = 0; x < LADO; x++) s += (long long)a[y][x] * a[y][x];
        const int rms = isqrt_i(s / ((long long)LADO * LADO));
        const int d = rms > 0 ? rms : 1;
        for (int y = 0; y < LADO; y++)
            for (int x = 0; x < LADO; x++) grano_campo[k][y][x] = (int16_t)piso_div(a[y][x] * 256, d);
    }
    for (int l = 0; l < 256; l++) {                      /* curva de σ(l), normalizada a 0…256 */
        int v;
        if (l <= CURVA_A) v = 0;
        else if (l < CURVA_B) v = (l - CURVA_A) * 256 / (CURVA_B - CURVA_A);
        else if (l <= CURVA_C) v = 256;
        else if (l < CURVA_D) v = (CURVA_D - l) * 256 / (CURVA_D - CURVA_C);
        else v = 0;
        const int base = (GRANO_SIGMA * grano * v) / 100;      /* σ(l) en 1/256 de LSB, con el redondeo del numpy */
        for (int k = 0; k < GRANO_ESCALAS; k++)
            grano_tabla[k][l] = (base * grano_escala_num[k]) / grano_escala_den[k];
    }
    grano_semilla_p = semilla;
    grano_tam_p = tam;
    grano_fuerza_p = grano;
    grano_listo_p = 1;
}

/* Δ del grano para un píxel de luma `l` en (x, y); la misma en R, G y B (sólo luma, sin croma inventado). */
static int grano_px(int l, int x, int y, const textura_params *p) {
    if (p->grano <= 0) return 0;
    if (p->grano_modelo == 1) {                          /* modelo anterior: ruido blanco por píxel, amplitud l·(255−l) */
        const int amp = p->grano * GRANO_MAX * l * (255 - l) / 1625600;
        if (amp <= 0) return 0;
        if (p->rapido) return (int)(grano_tile[y & (LADO - 1)][x & (LADO - 1)] % (unsigned)(2 * amp + 1)) - amp;
        return (int)((hash((uint32_t)(x & (LADO - 1)), (uint32_t)(y & (LADO - 1)), p->semilla) & 0xFFu)
                     % (uint32_t)(2 * amp + 1)) - amp;
    }
    int r = 0;
    const int ty = y & (LADO - 1), tx = x & (LADO - 1);
    for (int k = 0; k < GRANO_ESCALAS; k++)
        r += (grano_campo[k][ty][tx] * grano_tabla[k][l]) >> 16;
    return r;
}

static void grano_prepara(uint32_t semilla) {
    if (grano_listo && grano_semilla == semilla) return;     /* 262 144 hashes ≈ 1 ms: solo al cambiar de semilla */
    for (int y = 0; y < LADO; y++)
        for (int x = 0; x < LADO; x++)
            grano_tile[y][x] = (uint8_t)hash((uint32_t)x, (uint32_t)y, semilla);
    grano_semilla = semilla;
    grano_listo = 1;
}

/* Halo a resolución reducida: la máscara de luces se muestrea reducida, se difumina ahí y se interpola al alza. El factor sale del radio (8 para
 * los JPEG de la cámara, 1 en imágenes pequeñas, donde reducir no ahorra y además cambiaría el tamaño del halo). */
static void halo_rapido(const uint8_t *lum, uint8_t *px, int w, int h, int canales, int fuerza, int umbral, int radio, const int *tinte) {
    const int factor = radio >= 8 ? 8 : (radio >= 4 ? 4 : 1);
    const int dw = (w + factor - 1) / factor, dh = (h + factor - 1) / factor;
    if (factor == 1) {                                  /* imagen pequeña: el algoritmo normal, que ya es barato (el halo cambia de tamaño con el ancho) */
        uint8_t *mc = malloc((size_t)w * h);
        if (!mc) return;
        for (int i = 0; i < w * h; i++) {
            const int l = lum[i];
            mc[i] = (uint8_t)(l > umbral ? limita((l - umbral) * 255 / (255 - umbral), 0, 255) : 0);
        }
        box(mc, w, h, radio);
        box(mc, w, h, radio);
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
                const int halo = mc[(size_t)y * w + x];
                uint8_t *q = px + ((size_t)y * w + x) * canales;
                for (int k = 0; k < canales; k++) q[k] = (uint8_t)limita(q[k] + halo * fuerza * tinte[k < 3 ? k : 2] / 25500, 0, 255);
            }
        free(mc);
        return;
    }
    uint8_t *m = malloc((size_t)dw * dh);
    if (!m) return;
    const int paso = factor / 2;
    for (int y = 0; y < dh; y++)
        for (int x = 0; x < dw; x++) {
            const int sx = x * factor + paso < w ? x * factor + paso : w - 1, sy = y * factor + paso < h ? y * factor + paso : h - 1;
            const int l = lum[(size_t)sy * w + sx];
            m[(size_t)y * dw + x] = (uint8_t)(l > umbral ? limita((l - umbral) * 255 / (255 - umbral), 0, 255) : 0);
        }
    box(m, dw, dh, radio / factor > 0 ? radio / factor : 1);
    box(m, dw, dh, radio / factor > 0 ? radio / factor : 1);
    for (int y = 0; y < h; y++) {                       /* interpolación bilineal al alza, sin búfer intermedio */
        const int fy = (y % factor) * (256 / factor);
        const int y0 = y / factor, y1 = y0 + 1 < dh ? y0 + 1 : y0;
        for (int x = 0; x < w; x++) {
            const int fx = (x % factor) * (256 / factor);
            const int x0 = x / factor, x1 = x0 + 1 < dw ? x0 + 1 : x0;
            const int a = m[(size_t)y0 * dw + x0], b = m[(size_t)y0 * dw + x1];
            const int c = m[(size_t)y1 * dw + x0], d = m[(size_t)y1 * dw + x1];
            const int arriba = a + ((b - a) * fx >> 8), abajo = c + ((d - c) * fx >> 8);
            const int halo = arriba + ((abajo - arriba) * fy >> 8);
            uint8_t *q = px + ((size_t)y * w + x) * canales;
            for (int k = 0; k < canales; k++) q[k] = (uint8_t)limita(q[k] + halo * fuerza * tinte[k < 3 ? k : 2] / 25500, 0, 255);
        }
    }
    free(m);
}

void textura_aplica(uint8_t *px, int w, int h, int canales, const textura_params *p) {
    if (!px || w <= 0 || h <= 0 || !p) return;
    const int n = (int)((size_t)w * (size_t)h);
    uint8_t *lum = malloc((size_t)n);
    uint8_t *masc = malloc((size_t)n);
    if (!lum || !masc) { free(lum); free(masc); return; }
    for (int i = 0; i < n; i++) {
        const uint8_t *q = px + (size_t)i * canales;
        const int l = canales >= 3 ? (77 * q[0] + 150 * q[1] + 29 * q[2]) >> 8 : q[0];
        lum[i] = (uint8_t)limita(l, 0, 255);
    }
    static const int tintes[2][3] = {{255, 170, 110}, {255, 255, 255}};
    if (p->rapido) {                                   /* coste mínimo: tablas y halo a 1/8 */
        const int fuerzas[2] = {p->halation, p->bloom};
        for (int k = 0; k < 2; k++)
            if (fuerzas[k] > 0)
                halo_rapido(lum, px, w, h, canales, fuerzas[k], k == 0 ? UMBRAL_HALATION : UMBRAL_BLOOM,
                            k == 0 ? (w / 150 > 2 ? w / 150 : 2) : (w / 400 > 1 ? w / 400 : 1), tintes[k]);
        if (p->vineta > 0 || p->grano > 0) {           /* viñeta y grano en una sola pasada: los dos son por píxel */
            const int dmax2 = (h - 1) * (h - 1) + (w - 1) * (w - 1);
            int *fy = NULL, *fx = NULL;
            if (p->vineta > 0) {                       /* máscara separable: una tabla por eje y una multiplicación por píxel */
                fy = malloc(sizeof(int) * (size_t)h); fx = malloc(sizeof(int) * (size_t)w);
                if (!fy || !fx) { free(fy); free(fx); free(lum); free(masc); return; }
                for (int y = 0; y < h; y++) { const int dy = 2 * y - (h - 1); fy[y] = p->vineta * dy * dy; }
                for (int x = 0; x < w; x++) { const int dx = 2 * x - (w - 1); fx[x] = p->vineta * dx * dx; }
            }
            if (p->grano > 0) { grano_prepara(p->semilla); grano_prepara_pelicula(p->semilla, p->grano_tam, p->grano); }
            for (int y = 0; y < h; y++) {
                for (int x = 0; x < w; x++) {
                    const int i = y * w + x;
                    const int l = lum[i];
                    int f = 256;
                    if (fy) f = 256 - ((fy[y] + fx[x]) * 256 / (dmax2 > 0 ? dmax2 : 1)) / 100;
                    const int r = grano_px(l, x, y, p);
                    uint8_t *q = px + (size_t)i * canales;
                    for (int c = 0; c < canales; c++) q[c] = (uint8_t)limita(((q[c] * f + 128) >> 8) + r, 0, 255);
                }
            }
            free(fy); free(fx);
        }
        free(lum); free(masc);
        return;
    }
    const int fuerzas[2] = {p->halation, p->bloom};
    const int umbrales[2] = {UMBRAL_HALATION, UMBRAL_BLOOM};
    for (int k = 0; k < 2; k++) {
        const int fuerza = fuerzas[k];
        if (fuerza <= 0) continue;
        const int radio = k == 0 ? (w / 150 > 2 ? w / 150 : 2) : (w / 400 > 1 ? w / 400 : 1);
        const int umbral = umbrales[k];
        for (int i = 0; i < n; i++) {
            const int l = lum[i];
            masc[i] = (uint8_t)(l > umbral ? limita((l - umbral) * 255 / (255 - umbral), 0, 255) : 0);
        }
        box(masc, w, h, radio);
        box(masc, w, h, radio);
        for (int i = 0; i < n; i++) {
            for (int c = 0; c < canales; c++) {
                uint8_t *v = px + (size_t)i * canales + c;
                const int tinte = tintes[k][c < 3 ? c : 2];
                *v = (uint8_t)limita(*v + (int)((long)masc[i] * fuerza * tinte / 25500), 0, 255);
            }
        }
    }
    if (p->vineta > 0) {
        const int dmax2 = (h - 1) * (h - 1) + (w - 1) * (w - 1);
        for (int y = 0; y < h; y++) {
            const int dy = 2 * y - (h - 1);
            for (int x = 0; x < w; x++) {
                const int dx = 2 * x - (w - 1);
                const int d2 = dy * dy + dx * dx;
                const int f = 256 - (p->vineta * 256 * d2 / (dmax2 > 0 ? dmax2 : 1)) / 100;
                for (int c = 0; c < canales; c++) {
                    uint8_t *v = px + ((size_t)y * w + x) * canales + c;
                    *v = (uint8_t)limita((*v * f + 128) >> 8, 0, 255);
                }
            }
        }
    }
    if (p->grano > 0) {
        grano_prepara_pelicula(p->semilla, p->grano_tam, p->grano);
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                const int i = y * w + x;
                const int r = grano_px(lum[i], x, y, p);
                if (r == 0) continue;
                for (int c = 0; c < canales; c++) {
                    uint8_t *v = px + (size_t)i * canales + c;
                    *v = (uint8_t)limita(*v + r, 0, 255);
                }
            }
        }
    }
    free(lum);
    free(masc);
}
