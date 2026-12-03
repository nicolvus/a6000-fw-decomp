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
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                const int i = y * w + x;
                const int l = lum[i];
                const int amp = p->grano * GRANO_MAX * l * (255 - l) / 1625600;
                if (amp <= 0) continue;
                const int r = (int)(hash((uint32_t)x, (uint32_t)y, p->semilla) % (uint32_t)(2 * amp + 1)) - amp;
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
