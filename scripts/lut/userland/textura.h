/* FILM-3 — parámetros del post-proceso de textura (grano, halation, bloom, viñeta). Valores 0…100; 0 = etapa desactivada. */
#ifndef TEXTURA_H
#define TEXTURA_H

#include <stdint.h>

typedef struct {
    int grano;      /* 0…100: σ(l) del grano, pico 15 LSB en medios tonos */
    int halation;   /* 0…100: intensidad del halo cálido en las luces */
    int bloom;      /* 0…100: intensidad del halo neutro */
    int vineta;     /* 0…100: caída radial hasta las esquinas */
    uint32_t semilla;
    int rapido;     /* 1 = versión de coste mínimo (halo a 1/8, grano por tabla, viñeta separable); 0 = referencia */
    int grano_tam;  /* modelo `pelicula`: difuminados del campo fino (1 = grano de 2 px; 8 = grumos); 0 = por defecto(1) */
    int grano_modelo; /* 0 = `pelicula` (banda limitada + curva σ(l)); 1 = `plano` (ruido blanco por píxel, el anterior) */
} textura_params;

/* Aplica la textura in situ a `px` (w*h*canales, uint8; canales = 1 o 3). */
void textura_aplica(uint8_t *px, int w, int h, int canales, const textura_params *p);

#endif
