/* desqueeze — aspecto 1620×1080 (3:2) para los clips OpenGate 1920×1080 de la A6000,
 * sin recodificar: inserta `pasp` (hSpacing:vSpacing = 27:32, SAR 0,84375 → DAR 3:2)
 * dentro del VisualSampleEntry del track de vídeo.
 *
 * Por qué así: el escalador de la cámara no puede pillar ni anamorfizar (informes §7,
 * §7-bis y §7-ter de `reports/cfw-428-entrega-20261204.md`), pero el MP4 ya grabado sí
 * puede declarar el píxel no cuadrado. Solo se mueven bytes del `moov`; los samples
 * (vídeo y audio) quedan bit a bit donde estaban.
 *
 * Compilación: scripts/video/desqueeze.py (zig cc, arm-linux-musleabihf, estático).
 * Uso: desqueeze [-r] ARCHIVO...
 *   (sin -r) pone/corrige el pasp;  -r lo quita y deja el fichero como estaba.
 * Códigos: 0 todo bien, 1 algún fichero falló, 2 uso.
 */
#define _POSIX_C_SOURCE 200809L

#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define HS 27u              /* hSpacing: el píxel es 27/32 de ancho → 1920·27/32 = 1620 */
#define VS 32u
#define PASP 16u            /* size + tipo + dos enteros de 32 bits */
#define VISUAL 78u          /* SampleEntry (8) + VisualSampleEntry (70) antes de las cajas hijas */
#define BLOQUE (1u << 20)

static uint8_t bloque[BLOQUE];

static uint32_t r32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static uint64_t r64(const uint8_t *p) { return (uint64_t)r32(p) << 32 | r32(p + 4); }
static void w32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }
static void w64(uint8_t *p, uint64_t v) { w32(p, (uint32_t)(v >> 32)); w32(p + 4, (uint32_t)v); }

/* Caja en `pos` dentro de [0, len): tamaño total (cabecera incluida), cabecera (8 o 16) y tipo. */
static int caja(const uint8_t *b, size_t len, size_t pos, size_t *total, size_t *cab, const uint8_t **tipo)
{
    if (pos > len || len - pos < 8) return 0;
    uint64_t t = r32(b + pos);
    size_t c = 8;
    if (t == 1) {
        if (len - pos < 16) return 0;
        t = r64(b + pos + 8);
        c = 16;
    } else if (t == 0) {
        t = len - pos;
    }
    if (t < c || t > len - pos) return 0;
    *total = (size_t)t;
    *cab = c;
    *tipo = b + pos + 4;
    return 1;
}

/* Primera caja hija de tipo `tipo` en [ini, fin). Los punteros de salida pueden ser NULL. */
static int hijo(const uint8_t *b, size_t ini, size_t fin, const char *tipo,
                size_t *off, size_t *total, size_t *cab)
{
    for (size_t p = ini; p < fin; ) {
        size_t t, c;
        const uint8_t *ti;
        if (!caja(b, fin, p, &t, &c, &ti)) return 0;
        if (!memcmp(ti, tipo, 4)) {
            if (off) *off = p;
            if (total) *total = t;
            if (cab) *cab = c;
            return 1;
        }
        p += t;
    }
    return 0;
}

/* Baja un nivel: [*off, *off + *tam) pasa a ser su hija `tipo`. */
static int paso(const uint8_t *b, size_t *off, size_t *tam, size_t *cab, const char *tipo)
{
    size_t o, t, c;
    if (!hijo(b, *off + *cab, *off + *tam, tipo, &o, &t, &c)) return 0;
    *off = o;
    *tam = t;
    *cab = c;
    return 1;
}

static int visual(const uint8_t *tipo)
{
    static const char *const codigos[] = { "avc1", "avc3", "hvc1", "hev1", "mp4v" };
    for (size_t k = 0; k < sizeof codigos / sizeof *codigos; k++)
        if (!memcmp(tipo, codigos[k], 4)) return 1;
    return 0;
}

/* Ruta moov → trak → mdia → minf → stbl → stsd y la entrada de vídeo. */
struct ruta {
    size_t anc[6], anccab[6];
    int n;
    size_t ent, ent_tam, ent_cab;
};

static int trak_video(const uint8_t *b, size_t trak, size_t tam, size_t cab, struct ruta *r)
{
    size_t off = trak, t = tam, c = cab;
    r->anc[1] = trak;
    r->anccab[1] = cab;
    const char *const nivel[] = { "mdia", "minf", "stbl", "stsd" };
    for (int k = 0; k < 4; k++) {
        if (!paso(b, &off, &t, &c, nivel[k])) return 0;
        r->anc[2 + k] = off;
        r->anccab[2 + k] = c;
    }
    /* stsd es full box: 4 de versión/flags + 4 de entry_count, y luego las entradas */
    size_t ent = off + c + 8;
    size_t et, ec;
    const uint8_t *ti;
    if (ent > off + t || !caja(b, off + t, ent, &et, &ec, &ti) || !visual(ti)) return 0;
    r->ent = ent;
    r->ent_tam = et;
    r->ent_cab = ec;
    r->n = 6;
    return 1;
}

static int busca_visual(const uint8_t *b, size_t len, struct ruta *r)
{
    size_t tam, cab;
    const uint8_t *ti;
    if (!caja(b, len, 0, &tam, &cab, &ti) || memcmp(ti, "moov", 4)) return 0;
    r->anc[0] = 0;
    r->anccab[0] = cab;
    for (size_t p = cab; p < tam; ) {
        size_t t, c;
        if (!caja(b, tam, p, &t, &c, &ti)) return 0;
        if (!memcmp(ti, "trak", 4) && trak_video(b, p, t, c, r)) return 1;
        p += t;
    }
    return 0;
}

/* Suma `delta` al tamaño de una caja (32 o 64 bits). */
static void crece(uint8_t *b, size_t off, size_t cab, int64_t delta)
{
    if (cab == 8) w32(b + off, (uint32_t)((int64_t)r32(b + off) + delta));
    else w64(b + off + 8, (uint64_t)((int64_t)r64(b + off + 8) + delta));
}

/* Nuevo `moov`: mete (delta > 0) o quita (delta < 0) el pasp en `ins` y ajusta los contenedores. */
static uint8_t *cirugia(const uint8_t *b, size_t len, size_t ins, int64_t delta, const struct ruta *r)
{
    static const uint8_t p16[PASP] = { 0, 0, 0, PASP, 'p', 'a', 's', 'p', 0, 0, 0, HS, 0, 0, 0, VS };
    size_t nlen = (size_t)((int64_t)len + delta);
    uint8_t *o = malloc(nlen);
    if (!o) return NULL;
    if (delta > 0) {
        memcpy(o, b, ins);
        memcpy(o + ins, p16, PASP);
        memcpy(o + ins + PASP, b + ins, len - ins);
    } else {
        memcpy(o, b, ins);
        memcpy(o + ins, b + ins + PASP, len - ins - PASP);
    }
    for (int k = 0; k < r->n; k++) crece(o, r->anc[k], r->anccab[k], delta);
    crece(o, r->ent, r->ent_cab, delta);
    return o;
}

static void trak_offsets(uint8_t *b, size_t trak, size_t tam, size_t cab, uint64_t punto, int64_t delta)
{
    size_t off = trak, t = tam, c = cab;
    if (!paso(b, &off, &t, &c, "mdia") || !paso(b, &off, &t, &c, "minf") || !paso(b, &off, &t, &c, "stbl"))
        return;
    for (size_t p = off + c; p < off + t; ) {
        size_t ct, cc;
        const uint8_t *ti;
        if (!caja(b, off + t, p, &ct, &cc, &ti)) return;
        if (!memcmp(ti, "stco", 4) || !memcmp(ti, "co64", 4)) {
            int grande = ti[3] == '4';
            size_t ancho = grande ? 8 : 4;
            if (cc + 12 > ct) continue;
            size_t q = p + cc + 8;
            uint32_t n = r32(b + p + cc + 4);
            if ((size_t)n > (p + ct - q) / ancho) n = (uint32_t)((p + ct - q) / ancho);
            for (uint32_t i = 0; i < n; i++, q += ancho) {
                uint64_t v = grande ? r64(b + q) : r32(b + q);
                if (v < punto) continue;
                if (grande) w64(b + q, (uint64_t)((int64_t)v + delta));
                else w32(b + q, (uint32_t)((int64_t)v + delta));
            }
        }
        p += ct;
    }
}

/* Los chunk offsets son absolutos: los que caen detrás del punto insertado se desplazan. */
static void offsets(uint8_t *b, size_t len, uint64_t punto, int64_t delta)
{
    size_t tam, cab;
    const uint8_t *ti;
    if (!caja(b, len, 0, &tam, &cab, &ti) || memcmp(ti, "moov", 4)) return;
    for (size_t p = cab; p < tam; ) {
        size_t t, c;
        if (!caja(b, tam, p, &t, &c, &ti)) return;
        if (!memcmp(ti, "trak", 4)) trak_offsets(b, p, t, c, punto, delta);
        p += t;
    }
}

/* Mueve [desde, hasta) `delta` bytes dentro del fichero, sin búfer del tamaño del clip. */
static int mueve(int fd, uint64_t desde, uint64_t hasta, int64_t delta)
{
    if (desde >= hasta) return 1;
    if (delta > 0) {                       /* de atrás adelante: no se pisa lo que falta */
        uint64_t p = hasta;
        while (p > desde) {
            size_t n = (size_t)(p - desde < BLOQUE ? p - desde : BLOQUE);
            p -= n;
            if (pread(fd, bloque, n, (off_t)p) != (ssize_t)n) return 0;
            if (pwrite(fd, bloque, n, (off_t)((int64_t)p + delta)) != (ssize_t)n) return 0;
        }
    } else {                               /* de delante atrás */
        int64_t d = -delta;
        for (uint64_t p = desde; p < hasta; p += BLOQUE) {
            size_t n = (size_t)(hasta - p < BLOQUE ? hasta - p : BLOQUE);
            if (pread(fd, bloque, n, (off_t)p) != (ssize_t)n) return 0;
            if (pwrite(fd, bloque, n, (off_t)((int64_t)p - d)) != (ssize_t)n) return 0;
        }
    }
    return 1;
}

static int procesa(const char *ruta, int restaurar)
{
    int fd = open(ruta, O_RDWR);
    if (fd < 0) {
        perror(ruta);
        return 1;
    }
    off_t tam = lseek(fd, 0, SEEK_END);
    if (tam <= 0) {
        fprintf(stderr, "%s: fichero vacío o no buscable\n", ruta);
        close(fd);
        return 1;
    }
    uint64_t moov = 0, moov_tam = 0;
    int hay_moov = 0;
    for (off_t p = 0; p < tam; ) {
        uint8_t h[16];
        ssize_t leido = pread(fd, h, sizeof h, p);
        if (leido < 8) {
            fprintf(stderr, "%s: caja truncada en %lld\n", ruta, (long long)p);
            close(fd);
            return 1;
        }
        uint64_t t = r32(h);
        size_t c = 8;
        if (t == 1) {
            if (leido < 16) {
                fprintf(stderr, "%s: cabecera de 64 bits truncada en %lld\n", ruta, (long long)p);
                close(fd);
                return 1;
            }
            t = r64(h + 8);
            c = 16;
        } else if (t == 0) {
            t = (uint64_t)(tam - p);
        }
        if (t < c || t > (uint64_t)(tam - p)) {
            fprintf(stderr, "%s: caja de %llu B no cabe en %lld\n", ruta, (unsigned long long)t, (long long)p);
            close(fd);
            return 1;
        }
        if (!memcmp(h + 4, "moov", 4)) {
            moov = (uint64_t)p;
            moov_tam = t;
            hay_moov = 1;
        }
        if (!memcmp(h + 4, "moof", 4)) {
            fprintf(stderr, "%s: MP4 fragmentado (moof); no se toca\n", ruta);
            close(fd);
            return 1;
        }
        p += (off_t)t;
    }
    if (!hay_moov) {
        fprintf(stderr, "%s: sin caja moov\n", ruta);
        close(fd);
        return 1;
    }
    uint8_t *b = malloc((size_t)moov_tam);
    if (!b || pread(fd, b, (size_t)moov_tam, (off_t)moov) != (ssize_t)moov_tam) {
        fprintf(stderr, "%s: no se pudo leer el moov (%llu B)\n", ruta, (unsigned long long)moov_tam);
        free(b);
        close(fd);
        return 1;
    }
    struct ruta r;
    if (!busca_visual(b, (size_t)moov_tam, &r)) {
        fprintf(stderr, "%s: sin track de vídeo avc1/hvc1/mp4v en el moov\n", ruta);
        free(b);
        close(fd);
        return 1;
    }
    size_t ini = r.ent + r.ent_cab + VISUAL;
    size_t pasp = 0, pasp_tam = 0;
    int hay_pasp = ini <= r.ent + r.ent_tam && hijo(b, ini, r.ent + r.ent_tam, "pasp", &pasp, &pasp_tam, NULL);
    if (hay_pasp && (pasp_tam != PASP || r32(b + pasp) != PASP)) {
        fprintf(stderr, "%s: pasp de %zu B, no los 16 de la norma\n", ruta, pasp_tam);
        free(b);
        close(fd);
        return 1;
    }
    if (!restaurar && hay_pasp) {
        if (r32(b + pasp + 8) == HS && r32(b + pasp + 12) == VS) {
            printf("%s: ya 27:32\n", ruta);
            free(b);
            close(fd);
            return 0;
        }
        w32(b + pasp + 8, HS);
        w32(b + pasp + 12, VS);
        if (pwrite(fd, b + pasp, PASP, (off_t)(moov + pasp)) != (ssize_t)PASP || fsync(fd)) {
            fprintf(stderr, "%s: no se pudo corregir el pasp\n", ruta);
            free(b);
            close(fd);
            return 1;
        }
        printf("%s: pasp corregido a 27:32\n", ruta);
        free(b);
        close(fd);
        return 0;
    }
    if (restaurar && !hay_pasp) {
        printf("%s: sin pasp, nada que quitar\n", ruta);
        free(b);
        close(fd);
        return 0;
    }
    int64_t delta = restaurar ? -(int64_t)PASP : (int64_t)PASP;
    size_t ins = restaurar ? pasp : r.ent + r.ent_tam;
    uint8_t *nuevo = cirugia(b, (size_t)moov_tam, ins, delta, &r);
    if (!nuevo) {
        fprintf(stderr, "%s: sin memoria para el moov nuevo\n", ruta);
        free(b);
        close(fd);
        return 1;
    }
    size_t nlen = (size_t)((int64_t)moov_tam + delta);
    offsets(nuevo, nlen, moov + ins, delta);
    int mal = !mueve(fd, moov + moov_tam, (uint64_t)tam, delta) ||
              pwrite(fd, nuevo, nlen, (off_t)moov) != (ssize_t)nlen ||
              ftruncate(fd, (off_t)((int64_t)tam + delta)) || fsync(fd);
    if (mal) {
        fprintf(stderr, "%s: fallo escribiendo (¿tarjeta llena o de solo lectura?)\n", ruta);
        free(nuevo);
        free(b);
        close(fd);
        return 1;
    }
    printf("%s: %s pasp 27:32 (moov %llu -> %zu B)\n", ruta, restaurar ? "quitado" : "puesto",
           (unsigned long long)moov_tam, nlen);
    free(nuevo);
    free(b);
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    int restaurar = 0, fallos = 0, ficheros = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-r") && !restaurar) {
            restaurar = 1;
            continue;
        }
        if (argv[i][0] == '-' && argv[i][1]) {
            fprintf(stderr, "uso: desqueeze [-r] ARCHIVO...\n");
            return 2;
        }
        ficheros++;
        fallos += procesa(argv[i], restaurar);
    }
    if (!ficheros) {
        fprintf(stderr, "uso: desqueeze [-r] ARCHIVO...\n");
        return 2;
    }
    return fallos ? 1 : 0;
}
