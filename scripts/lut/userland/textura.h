/* FILM-3 — parámetros del post-proceso de textura (grano, halation, bloom, viñeta). Valores 0…100; 0 = etapa desactivada. */
#ifndef TEXTURA_H
#define TEXTURA_H

#include <stdint.h>

typedef struct {
    int grano;      /* 0…100: amplitud del ruido (máx 26 LSB, en medios tonos) */
    int halation;   /* 0…100: intensidad del halo cálido en las luces */
    int bloom;      /* 0…100: intensidad del halo neutro */
    int vineta;     /* 0…100: caída radial hasta las esquinas */
    uint32_t semilla;
    int rapido;     /* 1 = versión de coste mínimo (halo a 1/8, grano por tabla, viñeta separable); 0 = referencia */
} textura_params;

/* Aplica la textura in situ a `px` (w*h*canales, uint8; canales = 1 o 3). */
void textura_aplica(uint8_t *px, int w, int h, int canales, const textura_params *p);

#endif
