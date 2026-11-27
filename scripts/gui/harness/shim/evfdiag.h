/* VISOR/EVF (G22 fila 14) — diagnóstico de la orden nativa panel/visor. Fallo cerrado: lee, no emite.
 *
 * ABI demostrada en los bytes de 3.21 (`libMWF.so`, primer LOAD identidad, Thumb sin el bit 0):
 *   MWF::ObjMsg::GetCategoryId    0x209ac  r4 = [msg]            ; cuerpo = *(ObjMsgBody**)msg
 *                                          cbz r4 -> 0            ; sin cuerpo, categoría 0
 *                                          ObjMsgBody::lock(); GetCategoryId(); unlock()
 *   MWF::ObjMsgBody::GetCategoryId 0x1f7d2  ldr r0,[r0,#4]        ; categoría en cuerpo+4
 *   MWF::ObjMsg::GetMessageId     0x209d0  igual, con cuerpo+8    ; 0x1f7da  ldr r0,[r0,#8]
 *   MWF::ObjMsg::SetCateIdMsgId   0x2093c  cuerpo->SetCategoryId(+4); cuerpo->SetMessageId(+8)
 *   MWF::ObjMsg::GetObjMsgBody    0x2090e  si [msg]==0: operator new(0x38) + ObjMsgBody() + hold()
 *                                          ; el cuerpo mide 0x38 B y lleva el contador en +0
 *   MWF::ObjIf::IssueCommandAsync 0x24744  reenvía el MISMO puntero a la virtual [vtable+0x24]: no
 *                                          copia el mensaje
 *   MWF::ObjIf::PostAppMsg        0x28f58  sub sp,#8 + ObjMsg(0x3000,0x1007) + ... + dtor: el
 *                                          envoltorio ObjMsg mide 8 B {cuerpo*, tabla} y el
 *                                          contenido real vive en el cuerpo del montón
 * Consecuencia (por eso el intento e751e8ae estaba mal): `msg[0]` es el puntero al cuerpo y `msg[1]`
 * es la tabla de `MWF::Param`, NO la categoría ni el id; y una copia de bytes del envoltorio solo
 * copia punteros ajenos.
 *
 * Aquí NO se usan los accesores `GetCategoryId`/`GetMessageId`: toman el cerrojo del cuerpo
 * (lock/unlock de `ObjMsgBody`) y esta lectura ocurre ANTES de la llamada real, así que podrían
 * interbloquear al invitado si el emisor ya tiene ese cerrojo. Se leen las dos palabras del cuerpo
 * (+4 y +8) directamente, con cargas alineadas y comprobación de legibilidad de los dos extremos.
 * Sin cerrojo, un cambio del par entre las dos cargas daría un par mezclado: es un diagnóstico, no
 * una decisión de emisión. No se escribe en el mensaje, no se copia, no se guardan punteros y no se
 * reenvía nada. Detalle y límites: docs/gui/g22-visor-contrato.md §8.
 *
 * Necesita, declarados antes de incluirlo (los dobles de tests/test_g22_evf_replay.py los dan):
 * `getenv`, `readable(const void *)` y `LOG(...)`. */
#ifndef SHIM_EVFDIAG_H
#define SHIM_EVFDIAG_H

#define EVF_CAT 0x3400u
#define EVF_ID_SWITCH 0x200b       /* SequenceAppSetPanelEvfSwitchCmd: conmuta panel/visor */
#define EVF_ID_SWITCH_AUTO 0x201e  /* misma orden por la rama «automático» del ajuste 0x1200600b */

/* Contadores de diagnóstico: se leen desde varios hilos del firmware y no son atómicos (volatile
 * basta para verlos; no se usan para decidir nada). */
static volatile unsigned evf_lecturas;    /* cuerpos leídos con EVFNATIVE=1, sean o no la orden */
static volatile unsigned evf_ordenes;     /* veces vista la orden panel/visor */
static volatile unsigned evf_ultima_cat, evf_ultima_id;

/* 1 solo con EVFNATIVE=1 exacto: sin variable (defecto), vacía, «0» o cualquier otra cosa, no se
 * lee ni se registra nada. */
static int evf_diag_on(void) {
    const char *e = getenv("EVFNATIVE");
    return e && e[0] == '1' && e[1] == 0;
}

/* Lee categoría e id del cuerpo del mensaje sin llamar a MWF. Devuelve 1 si es la orden
 * panel/visor. Cada lectura efectiva suma `evf_lecturas`. */
static int evf_lee(void *msg, unsigned *cat, unsigned *mid) {
    void *cuerpo;
    *cat = *mid = 0;
    if (!readable(msg)) return 0;                 /* mensaje no mapeado: no se interpreta */
    cuerpo = *(void **)msg;                       /* +0 = puntero al cuerpo (0x209b0: ldr r4,[r0]) */
    if (!cuerpo) return 0;
    /* +4 y +8 son las dos palabras que interesan; comprobar el principio y cuerpo+8 cubre las
     * páginas de las tres palabras (categoría, id) aunque el cuerpo acabe en un borde de página. */
    if (!readable(cuerpo) || !readable((const char *)cuerpo + 8)) return 0;
    evf_lecturas++;
    *cat = *(const unsigned *)((const char *)cuerpo + 4);
    *mid = *(const unsigned *)((const char *)cuerpo + 8);
    return *cat == EVF_CAT && (*mid == EVF_ID_SWITCH || *mid == EVF_ID_SWITCH_AUTO);
}

/* Diagnóstico de una IssueCommandAsync en curso. Se llama ANTES de la llamada real: ahí el llamante
 * del firmware todavía es dueño del mensaje. Nunca emite ni retiene nada. */
static void evf_observa(void *msg) {
    unsigned cat, mid;
    if (!evf_diag_on() || !msg) return;
    if (!evf_lee(msg, &cat, &mid)) return;
    evf_ordenes++;
    evf_ultima_cat = cat;
    evf_ultima_id = mid;
    LOG("VISOR: orden nativa cat=%#x id=%#x (diagnóstico; no se reenvía)", cat, mid);
}

/* «V» del anfitrión: informa del estado del diagnóstico y de lo contado. No conmuta panel ni visor.
 * Dice siempre el estado de EVFNATIVE para que la ablación se pueda distinguir de «encendido sin
 * órdenes». */
static void evf_informa(void) {
    const char *e = getenv("EVFNATIVE");
    LOG("VISOR: diag=%s EVFNATIVE=%s lecturas=%u ordenes=%u ultima cat=%#x id=%#x; no se emite "
        "(IssueCommandAsync 0x24744 reenvía el puntero y la vida del mensaje en el receptor no está demostrada)",
        evf_diag_on() ? "on" : "off", e ? (e[0] ? e : "(vacia)") : "(sin variable)",
        evf_lecturas, evf_ordenes, evf_ultima_cat, evf_ultima_id);
}

#endif
