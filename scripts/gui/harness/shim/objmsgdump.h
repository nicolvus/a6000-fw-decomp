/* Volcado ACOTADO de un `MWF::ObjMsg` (libMWF 3.21): 2 palabras del envoltorio (8 B) y, solo si el
 * puntero al cuerpo (`msg+0`, ABI de docs/gui/g22-visor-contrato.md §8.1) y sus 0x38 B están en
 * páginas legibles, el cuerpo entero. Antes `IMCMDLOG` volcaba 24 palabras (96 B) de un objeto de 8 B:
 * leía hasta 3 páginas más allá del mensaje. No escribe en `msg` ni guarda punteros.
 *
 * Se prueba en `tests/test_g22_objmsg_dump.py` con dobles de `readable` y páginas protegidas: el
 * envoltorio pegado al final de una página (la siguiente sin permisos) no revienta, tampoco con el
 * mensaje a solo 4 B del borde (se comprueba cada palabra antes de leerla), y tampoco el cuerpo.
 * Necesita `readable(const void *)` declarada antes de incluir este fichero. */
#ifndef SHIM_OBJMSGDUMP_H
#define SHIM_OBJMSGDUMP_H

#define OBJMSG_ENV_B 8      /* sizeof(MWF::ObjMsg): 2 palabras (PostAppMsg 0x28f58: sub sp,#8) */
#define OBJMSG_CUERPO_B 0x38 /* sizeof(MWF::ObjMsgBody) (GetObjMsgBody 0x2090e: operator new(0x38)) */

/* Añade `pre` + una palabra hex a `t`, sin salirse y dejando la cadena cerrada. */
static void objmsg_puja(char *t, int n, int *o, const char *pre, unsigned v) {
    int k;
    if (n <= 0 || *o < 0 || *o >= n - 1) return;
    k = snprintf(t + *o, (size_t)(n - *o), "%s%08x", pre, v);
    if (k > 0) *o += k;
    if (*o >= n - 1) { *o = n - 1; t[*o] = 0; }
}

static int objmsg_dump(void *msg, char *t, int n) {
    int o = 0;
    unsigned q;
    const unsigned *w = (const unsigned *)msg;
    void *cuerpo;
    if (n <= 0) return 0;
    t[0] = 0;
    if (!readable(msg)) {
        snprintf(t, (size_t)n, "(mensaje no mapeado)");
        return (int)strlen(t);
    }
    objmsg_puja(t, n, &o, "", w[0]);
    /* la segunda palabra es el otro extremo del envoltorio: si el mensaje acaba a 4 B del borde de
     * página, leerla sería una lectura fuera del mensaje (el firmware no lo hace, pero se cierra). */
    if (!readable((const char *)msg + 4)) {
        if (o < n - 1) snprintf(t + o, (size_t)(n - o), " (2a palabra no legible)");
        return (int)strlen(t);
    }
    objmsg_puja(t, n, &o, " ", w[1]);
    cuerpo = *(void **)msg;
    if (!cuerpo) return o;
    /* los dos extremos del cuerpo deben ser legibles: el final prueba que caben los 0x38 B */
    if (!readable(cuerpo) || !readable((const char *)cuerpo + OBJMSG_CUERPO_B - 4)) {
        objmsg_puja(t, n, &o, " | cuerpo ", (unsigned)(unsigned long)cuerpo);
        if (o < n - 1) snprintf(t + o, (size_t)(n - o), "(no legible)");
        return (int)strlen(t);
    }
    objmsg_puja(t, n, &o, " | cuerpo ", (unsigned)(unsigned long)cuerpo);
    for (q = 0; q < OBJMSG_CUERPO_B / 4; q++) objmsg_puja(t, n, &o, " ", ((const unsigned *)cuerpo)[q]);
    return o;
}

#endif
