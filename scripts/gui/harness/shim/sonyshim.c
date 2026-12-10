/* Capa LD_PRELOAD del arnés de la UI (G22-B): sustituye los dispositivos del kernel 3.0.27 de Sony que el userland de la cámara
 * espera (/dev/uipc, ...) y registra el resto de accesos a /dev. Compilar con build.sh (clang --target=arm, glibc 2.11 de la cámara). */
#define _GNU_SOURCE
#include "shimlogic.h"
#include <dlfcn.h>
#include <ucontext.h>
#include <signal.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* nextsym: los envoltorios resuelven la función real con dlsym(RTLD_NEXT) en su primera llamada, y dlsym toma el cerrojo del cargador (dl_load_lock). Si el hilo principal lo tiene
 * (dlopen ejecutando el constructor de una biblioteca que espera a un hilo recién creado) y ese hilo es el primero en llamar a un envoltorio, ambos se bloquean (arranque colgado con
 * avcam.jsonl en 4478 B, §5.41). Por eso las funciones de libc/libpthread se resuelven una vez en el constructor del shim y la búsqueda posterior no toca el cargador. */
static const char *const nx_names[] = {"abort", "close", "dlopen", "fopen", "ioctl", "lseek64", "mmap", "munmap", "nanosleep", "open", "open64", "poll", "pread64", "pthread_attr_setschedparam", "pthread_cond_timedwait", "pthread_cond_wait", "pthread_create", "pthread_join", "pthread_mutex_lock", "pthread_mutex_timedlock", "pthread_mutex_unlock", "pthread_setschedparam", "pwrite64", "read", "sched_get_priority_max", "sched_setscheduler", "select", "sigaction", "signal", "sleep", "syscall", "system", "usleep"};
static void *nx_ptr[sizeof nx_names / sizeof *nx_names];
static void *nextsym(const char *n) {
    for (unsigned i = 0; i < sizeof nx_names / sizeof *nx_names; i++) if (!strcmp(nx_names[i], n)) return nx_ptr[i] ? nx_ptr[i] : (nx_ptr[i] = dlsym(RTLD_NEXT, n));
    return dlsym(RTLD_NEXT, n);
}
#include <sys/mman.h>
#include <sys/stat.h>
#include <pthread.h>
#include <time.h>
#include <unistd.h>
#include <poll.h>
#include <sys/select.h>
#include <dirent.h>

/* getenv con tabla de cambios en caliente («E NOMBRE=valor» del anfitrión; valor vacío = quitar). setenv() desde otro hilo mientras el resto llama a getenv
 * corrompía environ (glibc 2.11, SIGSEGV en ULOGIOD_MAIN): aquí la tabla solo se rellena y nunca se reasigna. shortcut: 24 cambios, nombre ≤ 23 y valor ≤ 79. */
extern char **environ;
static struct { char n[24]; char v[80]; volatile int on; } hotenv[24];
static volatile int wl_v = -1, wla_v = -1;  /* cachés de WAITLOG/WLALL; el cambio en caliente los invalida */
static void hotenv_set(const char *n, const char *v) {
    int k, free_k = -1; if (strlen(n) > 23 || strlen(v) > 79) return;
    for (k = 0; k < 24; k++) { if (hotenv[k].on && !strcmp(hotenv[k].n, n)) break; if (!hotenv[k].on && free_k < 0) free_k = k; }
    if (k == 24) { if (free_k < 0) return; k = free_k; hotenv[k].on = 0; strcpy(hotenv[k].n, n); }
    strcpy(hotenv[k].v, v); hotenv[k].on = *v ? 1 : 2; /* 2 = ocultar */
    wl_v = wla_v = -1;
}
char *getenv(const char *n) {
    for (int k = 0; k < 24; k++) if (hotenv[k].on && !strcmp(hotenv[k].n, n)) return hotenv[k].on == 1 ? hotenv[k].v : 0;
    size_t l = strlen(n); for (char **e = environ; e && *e; e++) if (!strncmp(*e, n, l) && (*e)[l] == '=') return *e + l + 1;
    return 0;
}

#define MAXFD 1024
enum { D_NONE = 0, D_UIPC, D_GENERIC };
static unsigned char kind[MAXFD];
static char devname[MAXFD][32];

#define LOG(...) do { fprintf(stderr, getenv("TIDLOG") ? "[shim %ld] " : "[shim] ", (long)syscall(224)); fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); if (wl_all()) wl_logfwd(__VA_ARGS__); } while (0)

#define E_TMOUT (-1022)
static void live_msg(const char *, const char *, int);
static void hdr_start(void); static void *avhdr; static void avq_flush(unsigned q); static void avq_rec(void *p, unsigned sz); static int avq_q(unsigned q); static void avq_forward(unsigned q, const unsigned char *m);
static void menu_track(const char *); static void logmark(const char *); static int wl_all(void); static void wl_logfwd(const char *, ...); static void wl_live(const char *, int); static void wl_key(unsigned); static int wl_on(void); static double wl_ts(void); static const char *tname(int, char *, size_t);
static int wl_begin(const char *k, unsigned a, int tmo, void *ra); static void wl_end(int slot);  /* WAITLOG=ms: registro de esperas largas (ver abajo) */
static volatile double log_ultimo;  /* hora (CLOCK_MONOTONIC) de la última línea del registro de etapas: ver espera_calma */
static pthread_mutex_t semlock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t semcond = PTHREAD_COND_INITIALIZER;
static struct { unsigned id; int cnt; } sems[16384];
static int sem_slot(unsigned id) {
    int i, f = -1;
    for (i = 0; i < 16384; i++) { if (sems[i].id == id) return i; if (!sems[i].id && f < 0) f = i; }
    if (f < 0) { LOG("tabla de semáforos llena"); abort(); }
    sems[f].id = id; sems[f].cnt = (id == 0x83037a) ? 0 : 1; return f;  /* shortcut: cuenta inicial 1 (cerrojos); 0x83037a es la señal de salida de im.elf. Mejorar si algún semáforo de señal debe empezar en 0 */
}
static int uipc_sem_wait(unsigned id, int tmo_ms) {  /* tmo: 0 = sondeo, -1 = infinito */
    struct timespec ts; int r = 0;
    pthread_mutex_lock(&semlock);
    int i = sem_slot(id);
    if (tmo_ms > 0) { clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += tmo_ms / 1000; ts.tv_nsec += (tmo_ms % 1000) * 1000000L;
        if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; } }
    while (sems[i].cnt <= 0) {
        if (tmo_ms == 0) { r = E_TMOUT; break; }
        if (tmo_ms < 0) {  /* tras 8 s sin señal, vuelca la pila una vez por semáforo */
            struct timespec t8; clock_gettime(CLOCK_REALTIME, &t8); t8.tv_sec += 8;
            if (pthread_cond_timedwait(&semcond, &semlock, &t8)) {
                static unsigned vistos[32]; static int nv; int k, ya = 0;
                for (k = 0; k < nv; k++) if (vistos[k] == id) ya = 1;
                if (!ya && nv < 32) { vistos[nv++] = id; fprintf(stderr, "[shim] BLOQUEO sem %#x >8s\n", id); raise(SIGUSR1); }
            }
        }
        else if (pthread_cond_timedwait(&semcond, &semlock, &ts)) { r = E_TMOUT; break; }
    }
    if (!r) sems[i].cnt--;
    pthread_mutex_unlock(&semlock);
    return r;
}
static void sem_sig(unsigned id) { pthread_mutex_lock(&semlock); sems[sem_slot(id)].cnt++; pthread_cond_broadcast(&semcond); pthread_mutex_unlock(&semlock); }
static int kernel_sleep(int tmo_ms) {  /* espera de una cola de kernel que nunca recibe nada */
    if (tmo_ms == 0) return E_TMOUT;
    if (tmo_ms < 0) for (;;) sleep(3600);
    usleep((unsigned)tmo_ms * 1000u);
    return E_TMOUT;
}

static int real_open_call(const char *p, int fl, mode_t m, int is64) {
    static int (*o)(const char *, int, ...), (*o64)(const char *, int, ...);
    if (!o) { o = nextsym("open"); o64 = nextsym("open64"); }
    return (is64 ? o64 : o)(p, fl, m);
}

static unsigned sd_sectors(void) { const char *e = getenv("SDSECT"); unsigned v = 0; while (e && *e >= '0' && *e <= '9') v = v * 10 + *e++ - '0'; return v ? v : 8388608; }
/* NFLASH4 (§5.43, opt-in): /dev/nflasha4 (y su variante char /dev/cnflasha4) = copia escribible de /usr/share/nflasha4.img (volcado real de la partición MPR); fd real, no inerte. */
static int nf_name(const char *p) { return getenv("NFLASH4") && (!strcmp(p, "/dev/nflasha4") || !strcmp(p, "/dev/cnflasha4")); }
static int nf_fd(int fd) { return fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC && nf_name(devname[fd]); }
static void stack_all_start(void);
static int fake_open(const char *p, int fl, mode_t m, int is64) {
    if (getenv("NFLASH4") && !strcmp(p, "/sys/block/nflasha0/nflasha0p4/start")) {  /* inicio de la partición en sectores (DFA::GetDeviceInfo) */
        char t[16]; nflash_start_text(t, sizeof t); int w = real_open_call("/tmp/nf4start", O_RDWR | O_CREAT | O_TRUNC, 0666, is64);
        if (w >= 0) { if (write(w, t, strlen(t)) < 0) { /* sin sitio: se devuelve el fichero vacío */ } close(w); }
        int r = real_open_call("/tmp/nf4start", O_RDONLY, 0, is64); LOG("NFLASH4 open(%s) -> %d (%s)", p, r, t); stack_all_start(); return r;
    }
    if (!strcmp(p, "/sys/power/state")) {  /* WBI: el kernel Debian no es el de Sony; lo que im.elf pide al kernel (warm/mem) se captura en /tmp/power_state sin suspender el invitado */
        int r = real_open_call("/tmp/power_state", O_WRONLY | O_CREAT | O_TRUNC, 0666, is64); LOG("POWERSTATE open(%s, %#x) -> %d", p, fl, r); return r;
    }
    if (strncmp(p, "/dev/", 5) != 0 && strncmp(p, "/proc/self", 10) != 0 && strncmp(p, "/tmp/", 5) != 0) {
        int r = real_open_call(p, fl, m, is64); LOG("open(%s) -> %d", p, r); return r;
    }
    if (strncmp(p, "/dev/", 5) != 0 || !strcmp(p, "/dev/null") || !strcmp(p, "/dev/zero") || !strcmp(p, "/dev/urandom") ||
        !strcmp(p, "/dev/random") || !strncmp(p, "/dev/pts", 8) || !strcmp(p, "/dev/tty") || !strcmp(p, "/dev/console"))
        return real_open_call(p, fl, m, is64);
    int fd;
    if (!strcmp(p, "/dev/uipc")) {
        fd = real_open_call("/tmp/uipc.shm", O_RDWR | O_CREAT, 0666, is64);
        unsigned v = 8;
        if (fd >= 0) { ftruncate(fd, 0x80000); pwrite(fd, &v, 4, 0x10); }  /* [base+0x10] = nº de hilos proxy que arranca u_osal_reg_msg_queue_cb */
    } else if (!strcmp(p, "/dev/mmca") && getenv("SDIMG")) {  /* SD emulada legible: /sd.img = disco de SDSECT sectores (hueco disperso) con la cabeza FAT32 de sd_image.py (/usr/share/sd.head) encima */
        static int listo; if (!listo) { listo = 1; int h = real_open_call("/usr/share/sd.head", O_RDONLY, 0, is64), d = real_open_call("/sd.img", O_RDWR | O_CREAT | O_TRUNC, 0666, is64);
            if (h >= 0 && d >= 0) { ftruncate(d, (off_t)sd_sectors() * 512); char *b = malloc(65536); ssize_t n; off_t o = 0; while (b && (n = read(h, b, 65536)) > 0) { pwrite(d, b, n, o); o += n; } free(b);  /* en el montón: un búfer local de 64 KiB reservaba esa pila en cada open() (THREAD_INFRA de libObj tiene 256 KiB, §5.42) */ LOG("SDIMG: /sd.img %u sectores, cabeza %ld B", sd_sectors(), (long)o); }
            if (h >= 0) close(h); if (d >= 0) close(d); }
        fd = real_open_call("/sd.img", fl & ~0x10000 /* sin O_DIRECT: tmpfs no lo admite */, 0, is64);
    } else if (nf_name(p)) {
        static int listo; if (!listo) { listo = 1; int h = real_open_call("/usr/share/nflasha4.img", O_RDONLY, 0, is64), d = real_open_call("/nflasha4.img", O_RDWR | O_CREAT | O_TRUNC, 0666, is64);
            if (h >= 0 && d >= 0) { char *b = malloc(65536); ssize_t n; off_t o = 0; while (b && (n = read(h, b, 65536)) > 0) { pwrite(d, b, n, o); o += n; } free(b); LOG("NFLASH4: %lld B de /usr/share/nflasha4.img", (long long)o); }
            else LOG("NFLASH4: falta /usr/share/nflasha4.img (h=%d d=%d)", h, d);
            if (h >= 0) close(h); if (d >= 0) close(d); }
        fd = real_open_call("/nflasha4.img", fl & ~0x10000, 0, is64);
    } else
        fd = real_open_call("/dev/null", O_RDWR, 0, is64);  /* dispositivo no modelado: fd inerte, queda registrado */
    if (fd >= MAXFD) { LOG("open(%s): fd %d >= MAXFD, sin modelar", p, fd); return fd; }
    if (fd >= 0) { kind[fd] = strcmp(p, "/dev/uipc") ? D_GENERIC : D_UIPC; strncpy(devname[fd], p, 31); }
    LOG("open(%s, %#x) -> %d (%s)", p, fl, fd, fd >= 0 && kind[fd] == D_UIPC ? "uipc" : "generico");
    return fd;
}

int open(const char *p, int fl, ...) { va_list a; va_start(a, fl); mode_t m = va_arg(a, mode_t); va_end(a); return fake_open(p, fl, m, 0); }
int open64(const char *p, int fl, ...) { va_list a; va_start(a, fl); mode_t m = va_arg(a, mode_t); va_end(a); return fake_open(p, fl, m, 1); }

int close(int fd) {
    static int (*c)(int);
    if (!c) c = nextsym("close");
    if (fd >= 0 && fd < MAXFD) kind[fd] = D_NONE;
    return c(fd);
}

/* Servicio de backup (backup.ko): mensaje de 64 B {op, resultado, nº, qid, -, -, ids...}.
 * Almacén: /usr/share/bk.tbl = registros {id, len, datos rellenados a 4} generados del volcado NVRAM (gen_bk.py). */
#include <sys/syscall.h>
static unsigned char *bk; static long bklen;
static void bk_load(void) {
    static int done; if (done) return; done = 1;
    int fd = syscall(SYS_open, "/usr/share/bk.tbl", 0);
    if (fd < 0) { LOG("bk.tbl ausente"); return; }
    long sz = syscall(SYS_lseek, fd, 0, 2); syscall(SYS_lseek, fd, 0, 0);
    if (sz <= 0) { LOG("bk.tbl vacío"); syscall(SYS_close, fd); return; }
    bk = malloc(sz);
    for (long o = 0; o < sz;) { long r = syscall(SYS_read, fd, bk + o, sz - o); if (r <= 0) break; o += r; }
    bklen = sz; syscall(SYS_close, fd); LOG("bk.tbl %ld B", bklen);
}
static unsigned long hexv(const char *s, const char **end);
/* USBPC=<0..4>, por omisión apagado (0 = apagado): lo lee usbpc_init() y lo consulta bk_find() para sintetizar el Backup
 * 0x107001f; el resto del estado (lista, acción, marca pendiente e hilo dueño) vive en el bloque del control, más abajo. */
static volatile int usbpc_m;
/* T93: BOOTINFO=real usa el g_bf de upm.ko (palabras 1–5 = 0,8,2,0x170001,1; VERIFICADO en 46 volcados RAM de la cámara ya arrancada/reanudada,
 * NO_VERIFICADO para el arranque en frío). Opt-in: contestarlo por omisión recorta el arranque (libObj→av-cam 0x30001: 44→0–14 órdenes, E2E-3 T93). */
static const char *bootinfo_env(void) { const char *e = getenv("BOOTINFO"); return e && !strcmp(e, "real") ? "0,8,2,170001,1" : e; }
static unsigned *bk_find(unsigned id, unsigned *len) {
    bk_load();
    /* USBPC=<1..4> (bloque del hilo, más abajo): ajuste «conexión USB» sintetizado; 0 = apagado y no se toca nada */
    if (usbpc_m && id == 0x0107001f) { static unsigned v; v = (unsigned)usbpc_m; *len = 1; return &v; }
    { const char *e = getenv("BKSET");  /* BKSET=id_hex=valor_hex[,…]: fuerza un registro de 1–4 bytes (p. ej. 1070140=1: reloj «asentado» para ModelRoot) */
      static unsigned ov[8][2]; static int nov = -1;
      if (nov < 0) { nov = 0; while (e && *e && nov < 8) { const char *q; ov[nov][0] = hexv(e, &q); if (*q != '=') break; ov[nov][1] = hexv(q + 1, &q); nov++; e = *q == ',' ? q + 1 : q; } }
      for (int k = 0; k < nov; k++) if (ov[k][0] == id) { *len = 1; return &ov[k][1]; } }
    for (long o = 0; o + 8 <= bklen; o += 8 + ((((unsigned *)(bk + o))[1] + 3) & ~3u))
        if (((unsigned *)(bk + o))[0] == id) { *len = ((unsigned *)(bk + o))[1]; return (unsigned *)(bk + o + 8); }
    return 0;
}
static int readable(const void *p);
static void backup_service(unsigned *m) {
    unsigned op = m[0], n = m[2], *id = m + 6, len = 0, *d = bk_find(id[0], &len);
    m[1] = 0;
    switch (op) {
    case 0: m[1] = d ? len : 0; break;                                          /* get_datasize */
    case 1: {  /* get_datasize_multi: suma de len de los ids en m[6..] hasta el primer ausente */
        unsigned total = 0, k;
        for (k = 0; k < n && id[k]; k++) { unsigned l = 0, *dd = bk_find(id[k], &l); if (!dd) break; total += l; }
        m[1] = total; break; }
    case 3: if (d && n >= 2 && id[1]) memcpy((void *)id[1], d, len); m[1] = d ? len : 0; break;     /* read(id, buf) */
    case 30: {  /* nread(id, buf, tamaño): copia min(len, tamaño) a buf y devuelve los bytes copiados (SystemImpl::initialize_setting exige == sizeof(setting)) */
        unsigned c = d ? (len < id[2] ? len : id[2]) : 0;
        if (c && n >= 3 && id[1]) memcpy((void *)id[1], d, c);
        m[1] = c; break; }
    case 4: m[1] = d ? *d : 0; break;                                           /* read_4Byte */
    case 8: {  /* Backup_write(grupo = id>>16, id, buf) medido en la UI (los argumentos van en m[6..8]; el tamaño es el del registro): se aplica a la tabla en RAM y se avisa al anfitrión («NV id hex»), que lo guarda en nvram.json del perfil y lo carga sobre bk.tbl en el siguiente arranque en frío */
        unsigned wid = id[1], wl = 0, *wd = n >= 3 ? bk_find(wid, &wl) : 0; m[1] = 0;
        if (wd && wl && wl <= 4096 && readable((void *)id[2])) {
            static char ln[8300]; static pthread_mutex_t lm = PTHREAD_MUTEX_INITIALIZER; pthread_mutex_lock(&lm);
            int o = snprintf(ln, sizeof ln, "%x ", wid); for (unsigned i = 0; i < wl; i++) o += sprintf(ln + o, "%02x", ((unsigned char *)id[2])[i]);
            memcpy(wd, (void *)id[2], wl); live_msg("NV", ln, o); if (getenv("SETLOG")) LOG("NV %s", ln); pthread_mutex_unlock(&lm); m[1] = wl;
        } else LOG("backup write id=%#x sin registro o buffer ilegible", wid);
        return;  /* sin la línea de registro genérica: id[0] no es el id */
    }
    case 5: {  /* read_multi(tabla, nº): diagnóstico (BKMULTI=1 vuelca la tabla) */
        if (getenv("BKMULTI") && readable((void *)id[0])) { char h[400]; int o = 0; for (int k = 0; k < 24; k++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)id[0])[k]); LOG("backup read_multi tabla=%#x arg1=%#x: %s", id[0], id[1], h); }
        /* read_multi(ids, buf): los datos de cada id, en orden y sin relleno, a buf (INFERENCIA: el recuento no viaja; la lista acaba en el primer id que no está en la tabla). NOBKMULTI=1 lo desactiva */
        if (readable((void *)id[0]) && readable((void *)id[1])) {
            const unsigned *ids = (const unsigned *)id[0]; unsigned char *out = (unsigned char *)id[1]; unsigned o = 0, k, l2, *dd;
            const unsigned *pp = (const unsigned *)out; int porptr = pp[0] > 0x10000 && readable((void *)pp[0]);  /* tabla de punteros de destino vs búfer contiguo */
            for (k = 0; k < 0x110 && (dd = bk_find(ids[k], &l2)); k++) { if (porptr) memcpy((void *)pp[k], dd, l2); else memcpy(out + o, dd, l2); o += l2; }
            m[1] = k; LOG("backup read_multi: %u ids, %u B", k, o); return; }  /* retorno = nº de ids leídos */
        m[1] = 0; return;  /* sin ids legibles: devuelve 0 sin error */
    }
    default: LOG("backup op=%u n=%u id0=%#x (sin modelar)", op, n, id[0]);
    }
    if (getenv("BKV") || !d) LOG("backup op=%u n=%u id=%#x len=%u r=%#x %s", op, n, id[0], len, m[1], d ? "" : "ausente");
}

/* Servicios de kernel por snd_sync_direct (mm 0x910042, ...). shortcut: sin modelar, responde 0 */
/* 0x90013d cmd 2 = osal_get_date (ModelRoot::getDateInfo, libObj+0x63c2bc): +0x12 estado, +0x1c tipo (0 sin hora, 1/3 asentada; DATETYPE, 1 por defecto). */
static unsigned long hexv(const char *s, const char **end);
/* el arg de ioctl a veces es un entero (p. ej. un qid de libInfraKikiLogGenerator): solo se lee si la página está mapeada */
static int readable(const void *p) { return (unsigned long)p > 0x10000 && msync((void *)((unsigned long)p & ~4095UL), 4, MS_ASYNC) == 0; }
static volatile long long date_base, date_mono0; static volatile int date_have, date_type = -1;  /* date_type: «Y n» del anfitrión (diagnóstico) pisa DATETYPE */
static long long mono_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec; }
static long long date_local(void) { return date_have ? date_base + mono_s() - date_mono0 : (long long)time(0); }  /* sin «T» del anfitrión: reloj del invitado (UTC) */
static int direct_service(unsigned qid, unsigned *m) {
    /* Reloj del núcleo (libObj+0x804610, I-InputRepeat, CIFInfraIndctr): 0x910042 devuelve la hora en µs (64 bit, m[6..7]) y 0x910041 duerme hasta el plazo absoluto m[6..7]; sin esto la hora era 0, el plazo
     * (+20 ms) siempre vencido y el hilo giraba al 100 % de CPU. shortcut: unidades (µs) y época (arranque) inferidas del +0x4e20 que suma el llamador, no medidas en la cámara. */
    if (qid == 0x910042 && m[0] == 0x20 || qid == 0x910041 && m[0] == 0x28) {
        struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
        if (qid == 0x910042) { unsigned long long us = t.tv_sec * 1000000ull + t.tv_nsec / 1000; m[6] = (unsigned)us; m[7] = (unsigned)(us >> 32); }
        else { unsigned long long us = m[6] | (unsigned long long)m[7] << 32; t.tv_sec = us / 1000000; t.tv_nsec = us % 1000000 * 1000; clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, 0); }
        return 0;
    }
    /* 0x900141 orden 3 = osal_get_init_date (libObj+0x4f5b94, desde ActionModelSuspend): fecha inicial de ModelClock (+0x84/+0x8e, INFO_INITIAL_DATE_TIME).
     * Como el callback real libObj+0xb58be8 (0xb58c60…0xb58dbe): lee la NVRAM; año = 0x90000e + 0x90000f; +0x1c y +0x22 a 0; sin registro → estado ≠ 0. */
    if (m[0] == 0x28 && qid == 0x900141 && ((unsigned short *)m)[8] == 3) {
        static const unsigned ids[] = { 0x90000e, 0x90000f, 0x900008, 0x900004, 0x900006, 0x900007, 0x900009, 0x90000a, 0x900005 };
        static const unsigned char off[] = { 0x14, 0, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x1e, 0x20 };
        unsigned char *b = (unsigned char *)m; unsigned short *h = (unsigned short *)m; memset(b + 0x14, 0, 0x10);
        for (int k = 0; k < 9; k++) { unsigned l = 0, *d = bk_find(ids[k], &l);
            if (!d) { h[9] = 0xfc04; LOG("direct 0x900141 fecha inicial: falta Backup %#x", ids[k]); return 0; }
            if (k == 1) h[10] += *(unsigned char *)d; else memcpy(b + off[k], d, l > 2 ? 2 : l); }
        h[9] = 0; LOG("direct 0x900141 fecha inicial (NVRAM) -> %u-%u-%u %u:%02u:%02u área %d verano %d", h[10], b[0x16], b[0x17], b[0x18], b[0x19], b[0x1a], (short)h[15], (short)h[16]);
        return 0;
    }
    if (m[0] == 0x28 && ((unsigned short *)m)[8] == 2 && !getenv("NODATE")) {
        unsigned short *h = (unsigned short *)m; const char *e = getenv("DATETYPE");
        h[9] = 0; h[14] = date_type >= 0 ? (unsigned short)date_type : e ? (unsigned short)hexv(e, 0) : 1;
        { time_t tt = (time_t)date_local(); struct tm g; gmtime_r(&tt, &g); unsigned char *b = (unsigned char *)m;  /* formato de libObj+0x4f10dc (osal_get_date): +0x14 año u16; +0x16 mes, día, hora, min, seg (u8); +0x1c tipo */
          h[10] = g.tm_year + 1900; b[0x16] = g.tm_mon + 1; b[0x17] = g.tm_mday; b[0x18] = g.tm_hour; b[0x19] = g.tm_min; b[0x1a] = g.tm_sec; }
        static int n; if (n++ < 40) LOG("direct %#x get_date -> %u-%u-%u %u:%02u:%02u tipo %u (base %d)", qid, h[10], ((unsigned char *)m)[0x16], ((unsigned char *)m)[0x17], ((unsigned char *)m)[0x18], ((unsigned char *)m)[0x19], ((unsigned char *)m)[0x1a], h[14], date_have);
    }
    else if (m[0] == 0x28 && qid == 0x90013d) {  /* otras órdenes del servicio de fecha (¿ajuste de hora?): se registran para modelarlas */
        char b[100]; int o = 0; for (int i = 4; i < 10; i++) o += sprintf(b + o, "%08x ", m[i]);
        LOG("direct %#x fecha cmd=%u datos=%s", qid, ((unsigned short *)m)[8], b);
    }
    else if (m[0] == 0x28 && qid == 0x90013e) {  /* osal_reg_datechg_notify_cb: aviso de cambio de fecha (cola 0x90013e) */
        unsigned short *h = (unsigned short *)m;
        h[9] = 0;  /* resultado 0 en +0x12 */
        LOG("direct 0x90013e datechg_notify orden=%u", h[8]);
    }
    return 0;
}

/* Buzones de colas dinámicas de kernel (dynamic_id tipo 0x2a): el servicio 0xd9016e (registro de puerto de vídeo/OSD) se responde copiando la petición. */
static struct { unsigned q; void *msg; unsigned long long order; } mbx[16];
static unsigned long long mbx_next;
static unsigned long tron_base; static void trace_fns(unsigned long base);
static unsigned dynq[256]; static int ndynq;  /* colas creadas por dynamic_id tipo 0x2a (solo ellas tienen buzón) */
static pthread_mutex_t mbx_m = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t mbx_c = PTHREAD_COND_INITIALIZER;
static void dynq_add(unsigned q) { pthread_mutex_lock(&mbx_m); if (ndynq < 256) dynq[ndynq++] = q; else LOG("dynq lleno: %#x sin buzón", q); pthread_mutex_unlock(&mbx_m); }
static volatile int ev_inact, ev_susi, ev_susu, cec_stop, hdmi_stop, own_cnt, join_pending, sus_phase; static volatile time_t dev_evt;  /* DEVREADWAKE: hilos en osal_wait_thread_exit; el driver real despierta las lecturas bloqueadas al cerrarse */  /* contadores de mensajes de parada propios */
static unsigned rcvseen[512]; static int nrcvseen;
static void rcv_seen_add(unsigned q) { for (int i = 0; i < nrcvseen; i++) if (rcvseen[i] == q) return; if (nrcvseen < 512) rcvseen[nrcvseen++] = q; }
static int rcv_seen(unsigned q) { for (int i = 0; i < nrcvseen; i++) if (rcvseen[i] == q) return 1; return 0; }
static unsigned dynmade[256]; static int ndynmade;  /* colas creadas por osal_dynamic_id (tipo 0x2a): un snd_msg a ellas es de proceso a proceso y va a su buzón */
static int dynmade_q(unsigned q) { for (int k = 0; k < ndynmade; k++) if (dynmade[k] == q) return 1; return 0; }
static int is_dynq(unsigned q) { for (int k = 0; k < ndynq; k++) if (dynq[k] == q) return 1; return 0; }
static void mbx_post(unsigned q, const unsigned *req, int req_id0) {  /* req_id0: dmpNative::InternalCmd (0x61003c) espera req_id 0 en +6 (medido con TRACEFN en 0x6a2612: r2=0xe copiado, r3=0 esperado) */
    unsigned char *b = calloc(1, 0x300); unsigned *body = (unsigned *)(b + 0x20); int k;
    memcpy(body, req, 28); body[-1] = 0x61003c; ((unsigned short *)body)[1] = 0;  /* cabecera esperada por 0x6a25e0 y estado 0 */
    if (req_id0) {  /* dmpNative::InternalCmd alloc (0x61003c): petición {1, tamaño, 0, -1, cola, ?:req_id}; respuesta: req_id en +6, phys en +0x10 y
         * tamaño en +0x14 (leídos por 0x6a2626 → MMapBase::Map, que exige phys alineado). shortcut: 'tamaño' = req[1] (0xe1700 en las dos peticiones vistas) */
        static unsigned next_phys = 0xa0000000u; unsigned sz = (req[1] + 0xfffu) & ~0xfffu;
        if (getenv("VERB")) LOG("InternalCmd req [-4..8] %08x | %08x %08x %08x %08x %08x %08x %08x %08x", req[-1], req[0], req[1], req[2], req[3], req[4], req[5], req[6], req[7]);
        ((unsigned short *)body)[3] = (unsigned short)req[5]; body[4] = next_phys; body[5] = req[1]; LOG("InternalCmd alloc size %#x id %u -> phys %#x", req[1], req[5] & 0xffff, next_phys); next_phys += sz;
    }
    pthread_mutex_lock(&mbx_m);
    for (k = 0; k < 16 && mbx[k].msg; k++);
    if (k < 16) { mbx[k].q = q; mbx[k].msg = body; mbx[k].order = ++mbx_next; } else { LOG("mbx lleno: respuesta a %#x perdida", q); free(b); }
    pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m);
}
/* SYNCMBX=qid_hex[,…]: colas con callback síncrono (reg_sync_msg_queue_cb) a las que el propio proceso envía con snd_msg: en la cámara esos envíos
 * los lee un hilo con rcv_msg (im.elf reenvía a 0x94016a lo que recibe de upm.ko); aquí se entregaban otra vez al callback (bucle). Van a un buzón sin tocar el cuerpo. */
/* Colas de servicio de kernel que el shim atiende con acuse genérico (ACKQ, por defecto d9016e,7a0029,61003c): el receptor existe. */
static int ackq_q(unsigned q) { const char *e = getenv("ACKQ"); if (!e) e = "d9016e,7a0029,61003c,7a0020,5700f9,5a0048,16f4010"; while (*e) { const char *n; unsigned v = hexv(e, &n); if (n == e) break; if (v == q) return 1; e = *n == ',' ? n + 1 : n; } return 0; }
static int syncmbx_q(unsigned q) { const char *e = getenv("SYNCMBX"); while (e && *e) { const char *n; unsigned v = hexv(e, &n); if (n == e) break; if (v == q) return 1; e = *n == ',' ? n + 1 : n; } return 0; }
static void mbx_post_raw_queued(unsigned q, const unsigned *req, int wait) {
    unsigned char *b = calloc(1, 0x300); unsigned *body = (unsigned *)(b + 0x20); int k;
    memcpy(body, req, 0x30);
    pthread_mutex_lock(&mbx_m);
    for (;;) {
        for (k = 0; k < 16 && mbx[k].msg; k++) {}
        if (k < 16 || !wait) break;
        pthread_cond_wait(&mbx_c, &mbx_m);
    }
    if (k < 16) { mbx[k].q = q; mbx[k].msg = body; mbx[k].order = ++mbx_next; } else { LOG("mbx lleno: mensaje a %#x perdido", q); free(b); }
    pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m);
}
static void mbx_post_raw(unsigned q, const unsigned *req) { mbx_post_raw_queued(q, req, 0); }
/* Solo live_keys espera espacio: los callbacks internos pueden necesitar consumir este mismo buzón. */
static void mbx_post_input(const unsigned *req) { mbx_post_raw_queued(0x7a0020, req, 1); }
/* Mensajes dataflow de libBizFw2 (DataFlowInfraCh::AddDataflowHeader): {cola_resp, 0xa0a0a0a0, u16 1, u16 total, desp=0x14, total} + carga
 * {u16 cate, u16 msg, u16 len, u16 ver, …}. El receptor (URendezvous::ReceiveInfraAckCompMsg) casa remitente (cabecera −1 = cola destino),
 * cate y msg^0x8000 con lo registrado en el envío (AdfCh::SendMsgWithSeqId: 0x58003f); err en carga+8 = 0, resto a cero (p. ej. ADF GetFunc). */
static void dataflow_reply(unsigned src, unsigned q, const unsigned char *req, int echo) {  /* echo: copia carga+8..+0x13 de la petición (pin de 0x50004) */
    unsigned char *b = calloc(1, 0x300), *p; unsigned *body = (unsigned *)(b + 0x20); unsigned off = ((const unsigned *)req)[3], k;
    const unsigned short *rp = (const unsigned short *)(req + (off < 0x100 ? off : 0x14));
    body[-1] = src; ((unsigned char *)body)[-8] = 2;  /* osal_msg_size (libosal_uipc+0x4a0c): bloques de 32 B en cabecera−8 → 2*32−12 = 0x34 */
    body[0] = src; body[1] = 0xa0a0a0a0; body[2] = 1 | (0x34u << 16); body[3] = 0x14; body[4] = 0x34;
    p = (unsigned char *)body + 0x14; ((unsigned short *)p)[0] = rp[0]; ((unsigned short *)p)[1] = rp[1] ^ 0x8000; ((unsigned short *)p)[2] = 0x20; ((unsigned short *)p)[3] = rp[3]; if (echo) memcpy(p + 8, rp + 4, 12);
    pthread_mutex_lock(&mbx_m);
    for (k = 0; k < 16 && mbx[k].msg; k++);
    if (k < 16) { mbx[k].q = q; mbx[k].msg = body; mbx[k].order = ++mbx_next; } else { LOG("mbx lleno: dataflow a %#x perdido", q); free(b); }
    pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m);
    LOG("snd_msg %#x dataflow cate=%#x msg=%#x -> comp a %#x", src, rp[0], rp[1], q);
}
/* Servicio VDF 0x59000e (g22-respuestas-59000e-900141.md §1): VdfCh::sndRcvAsyncDataflowMsg espera UNA respuesta por petición en la cola
 * de origen (primera palabra del cuerpo). Tipo 2 de ReceiveASync: MSGID 0x8200 (≠ 0xc2019f/0xc20219/0x61003c/0x1590438) y cuerpo de 0x40 B
 * a cero (resultado 0 en rsp+0xc/+0x14) con cuerpo+4 ≠ 0xa0a0a0a0; se copia la cabecera VDF de 8 B (nadie la comprueba). */
static void vdf_reply(unsigned q, const unsigned char *req) {
    unsigned char *b = calloc(1, 0x300); unsigned *body = (unsigned *)(b + 0x20), k; unsigned off = ((const unsigned *)req)[3];
    body[-1] = 0x8200; ((unsigned char *)body)[-8] = 3;  /* 3 bloques de 32 B → 3*32−12 = 0x54 ≥ 0x40 */
    memcpy(body, req + (off < 0x100 ? off : 0x14), 8);
    pthread_mutex_lock(&mbx_m);
    for (k = 0; k < 16 && mbx[k].msg; k++);
    if (k < 16) { mbx[k].q = q; mbx[k].msg = body; mbx[k].order = ++mbx_next; } else { LOG("mbx lleno: VDF a %#x perdido", q); free(b); }
    pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m);
    LOG("snd_msg 0x59000e VDF orden %#x -> respuesta tipo 2 a %#x", ((const unsigned short *)body)[1], q);
    { char hx[100]; const unsigned char *r = req + (off < 0x100 ? off : 0x14); int i; for (i = 0; i < 32; i++) sprintf(hx + 3 * i, "%02x ", r[i]); LOG("  cuerpo VDF: %s", hx); }
}
/* KEYINIT=key:estado:índice,… (hex): estados iniciales que el driver de entrada informa (mensaje de 0x7a0020, receptor libObj+0x806f88: w0 clave,
 * w2 valor, w4 índice físico = palabra 9 de la entrada de evento) para la lista de InfraInput (entradas de 0x44 B: +0 clave, +4 evento, +0x14 estado,
 * 0x7fffffff = desconocido → InputService::getInputEventStatus falla); p. ej. 7000001:1:177 = jack USB (evento 0x15040010).
 * Se envían una vez a 0x7a0020 al ver KEYINITON=texto en el registro de libObj (por defecto, con el toActive de InputService). */
/* KEYINITON vacío = como si no estuviera (SHIMEXTRA no puede quitar una variable del entorno por defecto): el envío ocurre con el toActive de InputService */
static const char *keyiniton(void) { const char *t = getenv("KEYINITON"); return t && *t ? t : 0; }
/* G22-E: batería y jack USB del arnés. «U <0|1>» y «B <0..100>» llegan por el puerto LIVE (live_keys). */
#define CLAVE_JACK_USB 0x7000001u  /* clave del driver de entrada para el jack USB; evento 0x15040010, índice físico 0x177 (§5.18w) */
#define IDX_JACK_USB   0x177u
/* Mensaje del driver de entrada ({clave, 0, estado, 0, índice físico}) a la cola 0x7a0020: la MISMA construcción que KEYINIT, reutilizada
 * para el estado inicial (keyinit_send) y para el cambio en caliente del jack. */
static void entrada_estado(unsigned clave, unsigned estado, unsigned idx) {
    if (!is_dynq(0x7a0020)) return;
    unsigned km[12] = { 0 }; km[0] = clave; km[2] = estado; km[4] = idx;
    mbx_post_raw(0x7a0020, km);
}
/* Nivel de batería de la respuesta emulada de CamMgr (CAMGREMU, 0x30001): por omisión 100 %. Es el modelo del ANFITRIÓN; con el puente
 * AVQ activo responde el av-cam real y este valor no se usa (límite documentado en docs/gui/g22-estado-camara.md). */
static volatile int cam_bateria = -1;
static unsigned bateria_pct(void) { int v = cam_bateria; return v < 0 ? 100u : (unsigned)v; }
static void keyinit_send(void) {
    static int done; if (done || !is_dynq(0x7a0020)) return; done = 1;
    for (const char *e = getenv("KEYINIT"); e && *e; ) { unsigned km[12] = { 0 }; km[0] = hexv(e, &e); if (*e == ':') km[2] = hexv(e + 1, &e); if (*e == ':') km[4] = hexv(e + 1, &e);
        entrada_estado(km[0], km[2], km[4]); LOG("KEYINIT key=%#x status=%#x idx=%#x", km[0], km[2], km[4]); while (*e == ',') e++; }
}
static int mbx_take(unsigned q, int tmo, void **out) {  /* 0 = recibido, 1 = cola sin buzón (no dinámica), E_TMOUT = nada en tmo ms */
    int k, r = 1; struct timespec ts;
    if (!is_dynq(q)) return 1;
    if (tmo > 0) { clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += tmo / 1000; ts.tv_nsec += (tmo % 1000) * 1000000L;
        if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; } }
    pthread_mutex_lock(&mbx_m);
    for (;;) {
        int first = -1;
        for (k = 0; k < 16; k++) if (mbx[k].msg && mbx[k].q == q &&
            (first < 0 || mbx[k].order < mbx[first].order)) first = k;
        if (first >= 0) {
            *out = mbx[first].msg; mbx[first].msg = 0; r = 0;
            pthread_cond_broadcast(&mbx_c); goto fin;
        }
        if (tmo == 0 || (tmo > 0 && pthread_cond_timedwait(&mbx_c, &mbx_m, &ts))) { r = E_TMOUT; break; }
        if (tmo < 0) pthread_cond_wait(&mbx_c, &mbx_m);
    }
fin:
    pthread_mutex_unlock(&mbx_m); return r;
}

static volatile int gpu_live;  /* GPUEMU: la UI ya envía actualizaciones de pantalla (dlopen de viewUnified*.so): a partir de ahí los trabajos terminan con aviso */
static int num(const char *t) { int v = 0; while (*t >= '0' && *t <= '9') v = v * 10 + *t++ - '0'; return v; }  /* sin atoi: el sysroot nuevo enlaza __isoc23_strtol, que la glibc 2.11 no tiene */
/* Colas de kernel con callback de usuario (reg_msg_queue_cb, idx 8). En libosal_uipc.so: los hilos proxy bloqueados en wait_cb (idx 13)
 * reciben {cb, arg, msg, 0} y llaman cb(msg, arg); un envío síncrono (idx 5) a una cola con callback devuelve {cb, arg} al emisor en su
 * propio struct, el emisor llama cb(msg, arg) y repite el ioctl(5) para terminar. */
static struct { unsigned q; void *cb, *arg; } cbs[128]; static int ncbs;
static struct { void *cb, *arg, *msg; } dlv[256]; static unsigned dlv_r, dlv_w;
static pthread_mutex_t cb_m = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cb_c = PTHREAD_COND_INITIALIZER;
static unsigned long hexv(const char *s, const char **end);
/* §5.37: contexto del callback de osal_reg_msg_queue_cb (reg_ctx_is_t2, shimlogic.h); REGARG0=1 restaura el criterio anterior (siempre t[0]). */
static int reg_ctx(const unsigned *t) { return !getenv("REGARG0") && reg_ctx_is_t2(t); }
static int cb_find(unsigned q) { for (int k = 0; k < ncbs; k++) if (cbs[k].q == q) return k; return -1; }
static int cb_deliver(unsigned q, void *msg) {  /* 1 = encolado para un hilo proxy */
    pthread_mutex_lock(&cb_m); int k = cb_find(q);
    if (k >= 0) {
        if (dlv_w - dlv_r < 256) { dlv[dlv_w % 256].cb = cbs[k].cb; dlv[dlv_w % 256].arg = cbs[k].arg; dlv[dlv_w % 256].msg = msg; dlv_w++; pthread_cond_signal(&cb_c); }
        else LOG("dlv lleno: mensaje a %#x perdido", q);
    }
    pthread_mutex_unlock(&cb_m); return k >= 0;
}
static void cb_call(void *cb, void *arg, void *msg) {  /* entrega cb(msg, arg) a un hilo proxy (sin cola): para avisos que en la cámara hace un módulo de kernel */
    pthread_mutex_lock(&cb_m);
    if (dlv_w - dlv_r < 256) { dlv[dlv_w % 256].cb = cb; dlv[dlv_w % 256].arg = arg; dlv[dlv_w % 256].msg = msg; dlv_w++; pthread_cond_signal(&cb_c); }
    pthread_mutex_unlock(&cb_m);
}
static void *vdfcb[16];  /* vdf (cola de kernel 0x80003b): comandos pares 2,4,6,8,9 = registro de callbacks de usuario (m[1]); 5 = actualización de pantalla */
/* FRONTRM=estado_hex: el «Front» (módulo de kernel del front-end, no av-cam: ninguna cadena de av-cam trata soportes) informa a libInfraMediaDetect del slot de tarjeta extraíble por la cola de
 * CallbackPointFromFront (libInfraMediaDetect.so+0xd638): cuerpo {2, ?, ?, EnFlag (bit0 = RM1), rm1 (bit0 hold, bits1–2 port_state, bits4–7 RemoveCnt), rm2, rm3} (p_frRMDATAGetMsg, ParseInternalMessage 0x1e2fc).
 * FRONTRM=2 → RM1 habilitado, port_state 1 (INFERENCIA: 1 = tarjeta presente). Se envía 3 s tras registrar la cola, dentro de los 10 s que ThreadRM espera su primer evento. */
static void *frontrm_th(void *a) {
    unsigned q = (unsigned)(unsigned long)a; const char *e = getenv("FRONTRM"); unsigned st = e ? (unsigned)hexv(e, 0) : 0;
    { const char *d = getenv("FRONTRMDELAY"); sleep(d ? num(d) : 40); }  /* tras ObjMedia::onStarting (≈ 28 s después del registro) */
    unsigned char *b = calloc(1, 0x300); unsigned char *m = b + 0x20; m[-8] = 1;  /* cabecera de osal_msg_size: 1 bloque = 20 B */
    ((unsigned *)m)[-1] = 0x28017c;  /* emisor: m_osalidForFrontMediaNotify (valor por defecto de la biblioteca) */
    m[0] = 2; m[3] = 1; m[4] = (unsigned char)st;
    int ok = cb_deliver(q, m); LOG("FRONTRM: RMDATA {en=1, rm1=%#x} a %#x: %s", st, q, ok ? "callback" : "SIN CALLBACK");
    return 0;
}
static void *vdf_ack(void *a) {  /* petición c (1 exec, 3 break, 5 update, 7 mute) → callback registrado con el comando c+1 (2 exec_cb, 4 break_cb, 6 update_cb, 8 mute_cb); VDFUPD=99: diagnóstico */
    unsigned c = (unsigned)(unsigned long)a; usleep(3000);
    if (getenv("VDFUPD") && num(getenv("VDFUPD")) == 99) { static int once; if (once++) return 0; for (int k = 0; k < 16; k++) if (vdfcb[k]) { cb_call(vdfcb[k], 0, calloc(1, 256)); LOG("vdf: prueba callback del cmd %d (%p)", k, vdfcb[k]); usleep(500000); } return 0; }
    if (c + 1 < 16 && vdfcb[c + 1]) { cb_call(vdfcb[c + 1], 0, calloc(1, 256)); LOG("vdf: petición %u terminada → callback del cmd %u (%p)", c, c + 1, vdfcb[c + 1]); }
    return 0;
}

/* Servicio de memoria grm_ma.ko (cola 0x14c0424, mensaje de 44 B). Código = u16 de m[0]; tabla de grm_ma.ko:ma_user_sync_cb (medida):
 *  1 dmm_open  in=m+4  out=m+28 {estado, phys, tamaño, handle}   2 dmm_close  out=m+8    3 create_msp in={base,tamaño,flag,nombre@m+9} out=m+32 {estado, handle}
 *  4 inválido  5/6 cache flush/invalidate in=m+8 out=m+4          7 findbyname in=nombre@m+4 out=m+20 {estado, phys, tamaño, handle}  8 findbyphys out=m+8
 *  9 malloc in={handle,tamaño,alineación} out=m+16 {estado, ptr}  10 free in={handle,ptr} out=m+16   11-13 compact out=m+8/m+16/m+8.
 * shortcut: cada área son 64 MiB anónimos con asignador de rampa; los tamaños reales vienen de DmmConfig.bin (no está en el firmware extraído). */
static struct { unsigned h, phys, size, off; char name[17]; } msps[64]; static int nmsps; static pthread_mutex_t ma_m = PTHREAD_MUTEX_INITIALIZER;
static unsigned ma_named = 0x80000000u, ma_dmm = 0xb0000000u;
static int msp_new(const char *name, unsigned phys, unsigned size) {  /* con el cerrojo tomado; devuelve el índice */
    if (nmsps >= 64) return -1;
    msps[nmsps].h = 0xca0000u + nmsps + 1; msps[nmsps].phys = phys; msps[nmsps].size = size; msps[nmsps].off = 0;
    strncpy(msps[nmsps].name, name, 16); msps[nmsps].name[16] = 0; return nmsps++;
}
static int msp_by_h(unsigned h) { for (int k = 0; k < nmsps; k++) if (msps[k].h == h) return k; return -1; }
static void ma_service(unsigned *m) {
    unsigned code = m[0] & 0xffff; int k; pthread_mutex_lock(&ma_m);
    switch (code) {
    case 1: { char nm[17]; strncpy(nm, (char *)m + 9, 16); nm[16] = 0;
        for (k = 0; k < nmsps; k++) if (!strcmp(msps[k].name, nm) && msps[k].phys >= 0xb0000000u) break;
        if (k == nmsps) { k = msp_new(nm, ma_dmm, 0x4000000); ma_dmm += 0x4000000; }
        m[7] = k < 0 ? (unsigned)-12 : 0; if (k >= 0) { m[8] = msps[k].phys; m[9] = msps[k].size; m[10] = msps[k].h; }
        LOG("MA open '%s' -> phys %#x handle %#x", nm, k >= 0 ? msps[k].phys : 0, k >= 0 ? msps[k].h : 0); break; }
    case 2: k = msp_by_h(m[1]); if (k >= 0) msps[k].off = 0; m[2] = 0; LOG("MA close %#x (libera todas sus reservas)", m[1]); break;  /* open → malloc(todo) → close → open → malloc… (hal_create) */
    case 3: { char nm[17]; strncpy(nm, (char *)m + 9, 16); nm[16] = 0; k = msp_new(nm, m[1], m[2]);
        m[8] = k < 0 ? (unsigned)-1 : 0; m[9] = k < 0 ? 0 : msps[k].h; LOG("MA create_msp '%s' base %#x size %#x -> handle %#x", nm, m[1], m[2], m[9]); break; }
    case 5: case 6: m[1] = 0; break;
    case 7: { char nm[17]; strncpy(nm, (char *)m + 4, 16); nm[16] = 0;
        for (k = 0; k < nmsps; k++) if (!strcmp(msps[k].name, nm) && msps[k].phys < 0xb0000000u) break;
        if (k == nmsps) { k = msp_new(nm, ma_named, 0x4000000); ma_named += 0x4000000; }
        m[5] = 0; m[6] = msps[k].phys; m[7] = msps[k].size; m[8] = msps[k].h; LOG("MA findbyname '%s' -> phys %#x handle %#x", nm, m[6], m[8]); break; }
    case 8: m[2] = (unsigned)-9; break;
    case 9: { unsigned al = m[3] > 16 ? m[3] : 16; k = msp_by_h(m[1]);
        if (k < 0) { m[4] = (unsigned)-9; m[5] = 0; LOG("MA malloc handle %#x desconocido", m[1]); break; }
        unsigned off = (msps[k].off + al - 1) & ~(al - 1);
        if (off + m[2] > msps[k].size) { m[4] = (unsigned)-12; m[5] = 0; LOG("MA malloc m=%#x %#x %#x en '%s' (off %#x tam %#x): sin espacio", m[1], m[2], m[3], msps[k].name, msps[k].off, msps[k].size); break; }
        m[4] = 0; m[5] = msps[k].phys + off; msps[k].off = off + m[2]; LOG("MA malloc %#x/%#x en '%s' -> %#x", m[2], al, msps[k].name, m[5]); break; }
    case 10: m[4] = 0; break;
    case 11: case 13: m[2] = 0; break;
    case 12: m[4] = 0; break;
    default: LOG("MA código %u sin modelar", code);
    }
    pthread_mutex_unlock(&ma_m);
}

/* /dev/ldec (ldec.ko, descompresor por hardware): ioctl 1 {origen virtual, longitud, destino físico, capacidad, registros, canal, 0, 0xa0}.
 * Formato LZPT de Sony (fwtool lz77, scripts/e25_27/tpzl.py): registros 0xF0 = LZ77 con banderas LSB primero (bit 1 = copia de 2 B:
 * longitud tabla[b0>>4], distancia 12 bits; distancia 0 = fin del registro) o 0x0F = almacenado (tamaño u16 en +2). */
static unsigned char *phys2pn(unsigned a, unsigned n);
/* LIVE: tiempo acumulado (µs) de dibujo de listas, relleno/copias, LDEC y nº de listas; viajan en la cabecera de cada fotograma (live.py los muestra) */
static volatile unsigned st_rast, st_gpu, st_ldec, st_lists;
static unsigned now_us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (unsigned)(t.tv_sec * 1000000u + t.tv_nsec / 1000); }
static unsigned ldec_inflate(const unsigned char *s, unsigned n, unsigned char *d, unsigned cap) {
    static const unsigned char lt[16] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 32, 64};
    unsigned i = 0, o = 0;
    while (i < n && o < cap) {
        unsigned k = s[i++];
        if (k == 0x0f) { if (i + 3 > n) break; unsigned sz = s[i + 1] | s[i + 2] << 8; i += 3; while (sz-- && i < n && o < cap) d[o++] = s[i++]; continue; }
        if (k != 0xf0) break;  /* relleno a cero tras el último registro */
        for (int end = 0; !end && i < n; ) {
            unsigned f = s[i++];
            for (int b = 0; b < 8 && !end && i < n; b++) {
                if (!(f >> b & 1)) { if (o < cap) d[o++] = s[i]; i++; continue; }
                if (i + 2 > n) { end = 1; break; }
                unsigned len = lt[s[i] >> 4], dist = (s[i] & 15) << 8 | s[i + 1]; i += 2;
                if (!dist) end = 1;
                else if (dist > o) return o;  /* flujo corrupto */
                else for (unsigned t = 0; t < len && o < cap; t++, o++) d[o] = d[o - dist];
            }
        }
    }
    return o;
}
static void efp(const char *f, ...);
/* GPUEMU: timbres de la GPU y su finalización se señalan por futex (async-signal-safe: el timbre llega desde el manejador SIGSEGV de REGTRAP) en vez de sondear con usleep */
static volatile unsigned gpu_kicks, gpu_irq_seq, gpu_last_us;
static void fut_wake(volatile unsigned *a) { syscall(SYS_futex, a, 129 /* WAKE_PRIVATE */, 0x7fffffff, 0, 0, 0); }
static volatile unsigned *gw0, *gw1;
static volatile unsigned kick_list[64];
static volatile unsigned gpu_done;  /* listas ya dibujadas por gpu_thread */
/* La GPU real ejecuta en orden las listas y las transferencias; aquí las listas las dibuja gpu_thread (asíncrono) y las copias/rellenos se ejecutan en el hilo de la UI al escribir
 * el registro de inicio. Sin esperar, la copia a pantalla (0xc18) podía ir antes del dibujo de la lista ya timbrada → fotograma viejo y el cambio real no se enviaba hasta la
 * siguiente copia (una tecla «sin efecto» durante 12 s). gpu_sync espera (máx. 2 s) a que se dibujen los timbres dados hasta ahora. */

static void fut_wait(volatile unsigned *a, unsigned v, unsigned ms) { struct timespec t = { ms / 1000, ms % 1000 * 1000000L }; syscall(SYS_futex, a, 128 /* WAIT_PRIVATE */, v, ms ? &t : 0, 0, 0); }
static void gpu_kick(unsigned list) { kick_list[gpu_kicks % 64] = list; gpu_kicks++; fut_wake(&gpu_kicks); }
static void gpu_sync(void) {
    unsigned t = gpu_kicks;
    for (int i = 0; i < 200; i++) { unsigned d = gpu_done; if ((int)(t - d) <= 0) return; fut_wait(&gpu_done, d, 10); }
    efp("[shim] GPUEMU gpu_sync: %u listas sin dibujar tras 2 s\n", t - gpu_done);
}
/* SYSTAT=1: contadores de ioctl emulados por (hilo, dispositivo, orden, 1.ª palabra de uipc); cada 5 s imprime los >2000 llamadas/intervalo con el nombre del hilo → busca sondeos que giran sin bloquear */
static struct { long tid; char dev[24]; unsigned long req, w0; volatile unsigned n, last; } sst[512];
static void systat_key(const char *dv, unsigned long req, unsigned long w0) {
    long tid = syscall(224);
    for (int i = 0; i < 512; i++) {
        if (sst[i].tid == tid && sst[i].req == req && sst[i].w0 == w0 && !strcmp(sst[i].dev, dv)) { sst[i].n++; return; }
        if (!sst[i].tid && __sync_bool_compare_and_swap(&sst[i].tid, 0, tid)) { strncpy(sst[i].dev, dv, 23); sst[i].req = req; sst[i].w0 = w0; sst[i].n = 1; return; }
    }
}
static void systat_add(int fd, unsigned long req, void *arg) {
    int u = kind[fd] == D_UIPC; systat_key(u ? "uipc" : devname[fd], u ? req & 0x7fffffff : req, u && readable(arg) ? *(unsigned *)arg : 0);
}
/* libObj (grm_*, libObj+0x6170fc) calcula el plazo con clock_gettime(CLOCK_MONOTONIC) pero la condición es CLOCK_REALTIME (glibc 2.11 sin condattr_setclock efectivo): el plazo (con «infinito» = 0x7fffffff ms) cae en 1970,
 * pthread_cond_timedwait da ETIMEDOUT al instante y grm_gpe/grm_result giran al 100 %. Un plazo absoluto cercano al reloj monotónico y muy anterior al real se traslada al reloj real. */
static int cond_timedwait_in(pthread_cond_t *c, pthread_mutex_t *m, const struct timespec *t, void *ra);
int pthread_cond_timedwait(pthread_cond_t *c, pthread_mutex_t *m, const struct timespec *t) { return cond_timedwait_in(c, m, t, __builtin_return_address(0)); }
static int cond_timedwait_in(pthread_cond_t *c, pthread_mutex_t *m, const struct timespec *t, void *ra) {
    static int (*real)(pthread_cond_t *, pthread_mutex_t *, const struct timespec *); if (!real) real = nextsym("pthread_cond_timedwait");
    struct timespec rt = {0}, mt = {0}, fix;
    if (t && clock_gettime(CLOCK_REALTIME, &rt) == 0 && clock_gettime(CLOCK_MONOTONIC, &mt) == 0 && rt.tv_sec > mt.tv_sec + 86400 && t->tv_sec >= mt.tv_sec - 86400 && t->tv_sec < mt.tv_sec + 2200000) {
        long long rel = (long long)(t->tv_sec - mt.tv_sec) * 1000000000LL + (t->tv_nsec - mt.tv_nsec);
        /* shortcut: tope de 20 ms; con la espera larga (10 s) un aviso perdido retrasaba la tecla 12 s (grm_* esperaba sin sondear). Sondeo barato; quitar si se halla el emisor que no avisa */
        if (rel > 20000000LL) rel = 20000000LL; if (rel < 0) rel = 0;
        rel += rt.tv_nsec; fix.tv_sec = rt.tv_sec + rel / 1000000000LL; fix.tv_nsec = rel % 1000000000LL;
        t = &fix;
    }
    { int ws = wl_begin("cond_timedwait", (unsigned)(unsigned long)c, -2, ra); int rr = real(c, m, t); wl_end(ws); return rr; }
}
static void *systat_thread(void *a) {
    (void)a; for (;;) { sleep(5);
        for (int i = 0; i < 512; i++) if (sst[i].tid && sst[i].n - sst[i].last > 2000) { char nm[32] = "?", p[64]; snprintf(p, sizeof p, "/proc/self/task/%ld/comm", sst[i].tid); FILE *f = fopen(p, "r"); if (f) { if (fgets(nm, sizeof nm, f)) nm[strcspn(nm, "\n")] = 0; fclose(f); }
            Dl_info di; int lib = sst[i].dev[0] != '/' && strcmp(sst[i].dev, "uipc") && dladdr((void *)sst[i].req, &di) && di.dli_fname;
            efp("[shim] SYSTAT %ld %s %s req=%#lx w0=%#lx %u/5s %s\n", sst[i].tid, nm, sst[i].dev, lib ? sst[i].req - (unsigned long)di.dli_fbase : sst[i].req, sst[i].w0, sst[i].n - sst[i].last, lib ? di.dli_fname : ""); }
        for (int i = 0; i < 512; i++) sst[i].last = sst[i].n; }
    return 0;
}
/* read/poll/select sobre dispositivos «genéricos» (= /dev/null): sin esto devuelven al instante (EOF/listo) y el hilo del driver (UsbControl, I-InputRepeat…) gira al 100 % */
static int sd_fd(int fd); static void sd_log(const char *op, int fd, long a, long b, long r);
static void nf_log(const char *op, int fd, long a, long b, long r);
ssize_t read(int fd, void *b, size_t n) {
    static ssize_t (*real)(int, void *, size_t); if (!real) real = nextsym("read");
    if (fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC && !nf_fd(fd) && !(getenv("SDIMG") && !strcmp(devname[fd], "/dev/mmca"))) {
        if (getenv("SYSTAT")) systat_add(fd, 0x100000, 0);
        if (!getenv("NOBLOCKDEV")) {
            LOG("read(fd=%d %s) sobre dispositivo no modelado: el hilo se duerme", fd, devname[fd]);
            if (getenv("DEVREADWAKE") && strcmp(devname[fd], "/dev/usb/event"))  /* libusb se cae (SIGSEGV) con EINTR en este nodo */
                for (;;) {  /* shortcut: sin datos de CEC/HDMI; el driver real deja de bloquear al suspender y el hilo comprueba su bandera de salida; mejorar con el ioctl real de cada driver */
                    if (sus_phase) { usleep(200000); errno = EINTR; return -1; }
                    usleep(100000); if (kind[fd] != D_GENERIC) { errno = EBADF; return -1; }
                }
            for (;;) sleep(3600);
        }
    }
    { ssize_t r = real(fd, b, n); if (sd_fd(fd)) sd_log("read", fd, 0, (long)n, (long)r); if (nf_fd(fd)) nf_log("read", fd, 0, (long)n, (long)r); return r; }
}
/* SDIMG: traza de E/S sobre la imagen (primeras 80 llamadas) para ver qué lee libInfraFsys */
static int sd_fd(int fd) { return fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC && !strcmp(devname[fd], "/dev/mmca") && getenv("SDIMG"); }
static void sd_log(const char *op, int fd, long a, long b, long r) { static int n; if (n++ < 80) LOG("SDIO %s fd=%d a=%ld b=%ld -> %ld", op, fd, a, b, r); }
/* SDIO=1: TODAS las lecturas de sectores de la SD emulada (sector, nº de sectores), para poder mapear qué bytes
   de qué fichero lee el invitado (G22-PBMEDIA): el sector absoluto de un fichero se conoce del propio generador
   (firma de 16 B buscada en la cabeza de la imagen), así que la traza da el offset y el paso de lectura. */
static void sd_io(int fd, unsigned long sec, unsigned long n) { static int m; const char *e = getenv("SDIO"); if (!e) return; int lim = (int)num(e); if (lim && m++ >= lim) return; LOG("SDIO rd sec=%lu n=%lu", sec, n); }
/* NFTRACE=1: primeras 60 operaciones de E/S sobre /dev/nflasha4 (diagnóstico de FlashLib/DFA) */
static void nf_log(const char *op, int fd, long a, long b, long r) { static int n; if (getenv("NFTRACE") && n++ < 60) LOG("NFIO %s fd=%d a=%ld b=%ld -> %ld", op, fd, a, b, r); }
off64_t lseek64(int fd, off64_t o, int w) { static off64_t (*real)(int, off64_t, int); if (!real) real = nextsym("lseek64"); off64_t r = real(fd, o, w); if (nf_fd(fd)) nf_log("lseek64", fd, (long)o, w, (long)r); if (sd_fd(fd)) sd_log("lseek64", fd, (long)(o / 512), w, (long)(r / 512)); return r; }
ssize_t pread64(int fd, void *b, size_t n, off64_t o) { static ssize_t (*real)(int, void *, size_t, off64_t); if (!real) real = nextsym("pread64"); ssize_t r = real(fd, b, n, o); if (nf_fd(fd)) nf_log("pread64", fd, (long)o, (long)n, (long)r); if (sd_fd(fd)) sd_log("pread64", fd, (long)(o / 512), (long)n, (long)r); return r; }
ssize_t pwrite64(int fd, const void *b, size_t n, off64_t o) { static ssize_t (*real)(int, const void *, size_t, off64_t); if (!real) real = nextsym("pwrite64"); ssize_t r = real(fd, b, n, o); if (sd_fd(fd)) sd_log("pwrite64", fd, (long)(o / 512), (long)n, (long)r); return r; }
long syscall(long n, ...) {  /* SDIMG: libInfraMediaCommon importa syscall(); se registra lo que haga sobre la imagen (fd en el primer argumento) */
    static long (*real)(long, long, long, long, long, long, long); if (!real) real = nextsym("syscall");
    va_list ap; va_start(ap, n); long a0 = va_arg(ap, long), a1 = va_arg(ap, long), a2 = va_arg(ap, long), a3 = va_arg(ap, long), a4 = va_arg(ap, long), a5 = va_arg(ap, long); va_end(ap);
    long r = real(n, a0, a1, a2, a3, a4, a5);
    { static __thread int en; if (!en && n != 224 && getenv("SDIMG") && sd_fd((int)a0)) { en = 1; sd_log("syscall", (int)a0, n, a2, r); en = 0; } }
    return r;
}
/* WAITLOG: esperas del sistema (no UIPC) que también pueden frenar una tecla */
#define WL_CALL(kind, id, tmo, call) ({ int ws_ = wl_begin(kind, id, tmo, __builtin_return_address(0)); __typeof__(call) r_ = (call); wl_end(ws_); r_; })
int usleep(useconds_t us) { static int (*real)(useconds_t); if (!real) real = nextsym("usleep"); return WL_CALL("usleep", 0, (int)(us / 1000), real(us)); }
unsigned int sleep(unsigned int s) { static unsigned (*real)(unsigned); if (!real) real = nextsym("sleep"); return WL_CALL("sleep", 0, (int)(s * 1000), real(s)); }
int nanosleep(const struct timespec *t, struct timespec *r) { static int (*real)(const struct timespec *, struct timespec *); if (!real) real = nextsym("nanosleep"); return WL_CALL("nanosleep", 0, t ? (int)(t->tv_sec * 1000 + t->tv_nsec / 1000000) : 0, real(t, r)); }
int select(int n, fd_set *r, fd_set *w, fd_set *e, struct timeval *t) { static int (*real)(int, fd_set *, fd_set *, fd_set *, struct timeval *); if (!real) real = nextsym("select"); return WL_CALL("select", 0, t ? (int)(t->tv_sec * 1000 + t->tv_usec / 1000) : -1, real(n, r, w, e, t)); }
int poll(struct pollfd *f, nfds_t n, int tmo) {
    static int (*real)(struct pollfd *, nfds_t, int); if (!real) real = nextsym("poll");
    for (nfds_t i = 0; i < n; i++) if (f[i].fd >= 0 && f[i].fd < MAXFD && kind[f[i].fd] == D_GENERIC) { if (getenv("SYSTAT")) systat_add(f[i].fd, 0x100001, 0); break; }
    return WL_CALL("poll", n ? (unsigned)f[0].fd : 0, tmo, real(f, n, tmo));
}
static __thread void *uipc_ra;  /* llamador del ioctl UIPC en curso (diagnóstico: lector/emisor de cada cola) */
static void wl_desc(void *ra, char *o, int n);
static int ioctl_in(int fd, unsigned long req, ...) {
    static int (*r)(int, unsigned long, ...);
    va_list a; va_start(a, req); void *arg = va_arg(a, void *); va_end(a);
    if (fd >= 0 && fd < MAXFD && kind[fd] && getenv("SYSTAT")) { static int th; if (!th++) { pthread_t t; pthread_create(&t, 0, systat_thread, 0); } systat_add(fd, req, arg); }
    if (fd >= 0 && fd < MAXFD && kind[fd] == D_UIPC) {
        unsigned idx = req & 0x7fffffff;  /* índices según u_osal_* de libosal_uipc.so: 0 stat_sem 1 wai_sem 2 sig_sem 3 stat_msgq 4 snd_msg
            5 snd_sync_msg 6 snd_sync_direct 7 rcv_msg 8 reg_msg_queue_cb 9 unreg 0xa valloc 0xb free 0xc dynamic_id 0xd wait_cb 0xe/0xf modos de cola 0x10 connect */
        if (idx == 0x10) {  /* connect: {tamaño memoria compartida, montón, reservado, ?} (valores de __k_4u_connect) */
            unsigned *o = *(unsigned **)((char *)arg + 4);
            o[0] = 0x80000; o[1] = 0x20000; o[2] = 0x8000; o[3] = 0;
            return 0;
        }
        unsigned *w = (unsigned *)arg;
        switch (idx) {
        case 10: {  /* valloc_msg_wait {qid, &{out, size, tmo}}: mensaje para una cola de kernel (se descarta al enviarlo) */
            unsigned *t = (unsigned *)w[1];
            unsigned char *b = calloc(1, t[1] + 0x240);
            *(void **)t[0] = b + 0x20; avq_rec(b + 0x20, t[1]);
            b[0x20 - 8] = (t[1] + 12 + 31) / 32 > 255 ? 255 : (t[1] + 12 + 31) / 32;  /* cabecera de osal_msg_size (bloques de 32 B − 12), como la fija el kernel al reservar; sin ella IMCfg rechazaba 0x1004 («Illegal Size») */
            if (getenv("VERB")) LOG("uipc valloc qid=%#x size=%u -> %p", w[0], t[1], b + 0x20);
            return 0; }
        case 0: LOG("uipc stat_sem %#x", w[0]); return 0;
        case 1: { LOG("uipc wai_sem? %#x tmo=%d", w[0], (int)w[1]); int r = uipc_sem_wait(w[0], (int)w[1]); LOG("uipc wai_sem %#x tmo=%d -> %d", w[0], (int)w[1], r); return r; }
        case 2: sem_sig(w[0]); LOG("uipc sig_sem %#x", w[0]); return 0;
        case 7: { unsigned *t = (unsigned *)w[1]; rcv_seen_add(w[0]); { char rd[96]; wl_desc(uipc_ra, rd, sizeof rd); LOG("uipc rcv_msg qid=%#x tmo=%d ra=%s", w[0], (int)t[1], rd); } avq_flush(w[0]);
            if ((int)t[1] < 0 && getenv("RCVSTACK")) { static unsigned vq[64]; static int nq; int k, ya = 0; for (k = 0; k < nq; k++) if (vq[k] == w[0]) ya = 1; if (!ya && nq < 64) { vq[nq++] = w[0]; raise(SIGUSR1); } }
            { void *mm; int rr = mbx_take(w[0], (int)t[1], &mm); if (rr == 0) { *(void **)t[0] = mm; LOG("rcv_msg qid=%#x <- respuesta", w[0]); return 0; } if (rr != 1) return rr; }
            if ((int)t[1] < 0) {  /* espera indefinida en una cola estática: se le da buzón para que una respuesta posterior (ACKQ0) la despierte */
                void *mm; dynq_add(w[0]); avq_flush(w[0]); if (mbx_take(w[0], -1, &mm) == 0) { *(void **)t[0] = mm; LOG("rcv_msg qid=%#x <- respuesta (cola estática)", w[0]); return 0; } }
            return kernel_sleep((int)t[1]); }
        case 13: {  /* wait_cb {0, &out[4]}: el proxy espera una entrega y llama out[0](out[2], out[1]) */
            unsigned *out = (unsigned *)w[1];
            pthread_mutex_lock(&cb_m);
            while (dlv_r == dlv_w) pthread_cond_wait(&cb_c, &cb_m);
            out[0] = (unsigned)dlv[dlv_r % 256].cb; out[1] = (unsigned)dlv[dlv_r % 256].arg; out[2] = (unsigned)dlv[dlv_r % 256].msg; out[3] = 0; dlv_r++;
            pthread_mutex_unlock(&cb_m);
            if (getenv("VERB") || getenv("CBLOG")) LOG("wait_cb -> cb %#x msg %#x w0=%#x", out[0], out[2], out[2] ? *(unsigned *)out[2] : 0);  /* CBLOG=1: solo las entregas a callbacks (sin el ruido de VERB) */
            return 0; }
        case 8: {  /* reg_msg_queue_cb(qid, arg, cb, prio) → {qid, &{arg, cb, prio, 0}}: t[0] es un puntero a objeto (par), t[1] código Thumb (impar) */
            unsigned *t = (unsigned *)w[1];
            pthread_mutex_lock(&cb_m);
            int k = cb_find(w[0]); if (k < 0 && ncbs < 128) k = ncbs++;
            if (k >= 0) { cbs[k].q = w[0]; cbs[k].cb = (void *)t[1]; cbs[k].arg = (void *)(t[3] == 1 || reg_ctx(t) ? t[2] : t[0]); }  /* t[3]==1: registro síncrono, el argumento va en t[2] (EventWrapper de libMWF) */
            pthread_mutex_unlock(&cb_m); avq_flush(w[0]);
            if (getenv("SYNCTRACE")) { static int nrg; if (nrg++ < 600) efp("[shim] SYNCTRACE %.2f reg_%smsg_queue_cb qid=%#x cb=%#x arg=%#x\n", wl_ts(), t[3] == 1 ? "sync_" : "", w[0], t[1], t[3] == 1 ? t[2] : t[0]); }  /* §5.45 */
            if (getenv("FRONTRM") && ((t[1] & ~1u) & 0xfff) == 0x638 && w[0] >= 0xaf0000 && w[0] < 0xb00000) { pthread_t th; pthread_mutex_lock(&cb_m); int kk = cb_find(w[0]); if (kk >= 0 && getenv("FRONTARG2")) cbs[kk].arg = (void *)t[2]; pthread_mutex_unlock(&cb_m); LOG("FRONTRM: cola %#x t0=%#x [t0]=%#x t2=%#x", w[0], t[0], readable((void *)t[0]) ? *(unsigned *)t[0] : 0, t[2]); pthread_create(&th, 0, frontrm_th, (void *)(unsigned long)w[0]); pthread_detach(th); }  /* +0xd638 */
            { Dl_info di; const char *fn = "?"; unsigned long off = 0; if (dladdr((void *)(t[1] & ~1u), &di) && di.dli_fname) { fn = strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname; off = (t[1] & ~1u) - (unsigned long)di.dli_fbase; }
              LOG("uipc reg_%smsg_queue_cb qid=%#x arg=%#x cb=%#x (%s+%#lx) t2=%#x%s", t[3] == 1 ? "sync_" : "", w[0], t[0], t[1], fn, off, t[2], k < 0 ? " (tabla llena)" : ""); } return 0; }
        case 9: { pthread_mutex_lock(&cb_m); int k = cb_find(w[0]); if (k >= 0) cbs[k].q = 0; pthread_mutex_unlock(&cb_m); LOG("uipc unreg_msg_queue_cb qid=%#x", w[0]); return 0; }
        case 3: {  /* stat_msgq: 16 B, palabra 0 = mensajes pendientes. libBizFw DataflowInfraCh::freeOsalId (0x34dc8) vacía la cola con rcv
                      bloqueante mientras sea > 0: sin rellenarla quedaba basura y ObjRenderer se colgaba tras cada orden VDF (§5.18z⁸). shortcut: resto de campos a 0 (formato NO_VERIFICADO) */
            unsigned n = 0, *o = (unsigned *)w[1];
            pthread_mutex_lock(&mbx_m); for (int k = 0; k < 16; k++) if (mbx[k].msg && mbx[k].q == w[0]) n++; pthread_mutex_unlock(&mbx_m);
            if (readable(o)) { o[0] = n; o[1] = ackq_q(w[0]); o[2] = o[3] = 0; }  /* palabra 1 ≠ 0 = hay receptor (InfraMediaDetectThreadRM::RegistInfraInput lo exige para 0x7a0029, input.ko); INFERENCIA del uso */
            if (getenv("VERB") || ackq_q(w[0])) LOG("uipc stat_msgq %#x -> %u pendientes, receptor %d", w[0], n, ackq_q(w[0])); return 0; }
        case 5: {  /* snd_sync_msg {qid, &{msg, cb, arg}}: 0x8f013a es el registro de trazas (u16 + texto "%4X %s %s") */
            unsigned *t5 = (unsigned *)w[1];
            if (getenv("VERB5") && w[0] != 0x8f013a && w[0] != 0x720018) LOG("sync5 qid=%#x t5[1]=%#x", w[0], ((unsigned *)w[1])[1]);
            unsigned char *m = (unsigned char *)t5[0];
            static __thread sync_nest sn;  /* §5.42: colas cuyo callback corre en este hilo */
            if (t5[1]) { sync_nest_leave(&sn, w[0]); if (getenv("MSGBODY") && w[0] == 0xcf016d && readable(m)) { char h[400]; int o = 0; for (int q = 0; q < 24; q++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)m)[q]); LOG("REPLY sync %#x %s", w[0], h); } return 0; }  /* segunda llamada del emisor: fin del callback síncrono (REPLY = respuesta ya escrita por el receptor) */
            { static int ns5; const char *e = getenv("STACKQ"); if (e && hexv(e, 0) == w[0] && ++ns5 == 3) raise(SIGUSR1); }  /* STACKQ=qid: pila del emisor en el 3.er envío */
            { pthread_mutex_lock(&cb_m); int k = cb_find(w[0]); int dentro = k >= 0 && !getenv("SYNCREENTRY") && !sync_nest_enter(&sn, w[0]);  /* shortcut: un envío a la cola cuyo callback ya corre en este hilo no se entrega otra vez (SYNCREENTRY=1 lo restaura; ver sync_nest) */
              if (dentro) { static int nre; if (nre++ < 4) LOG("snd_sync_msg %#x reentrante: sin entrega (§5.42)", w[0]); k = -1; }
              if (k >= 0) { t5[1] = (unsigned)cbs[k].cb; t5[2] = (unsigned)cbs[k].arg; } pthread_mutex_unlock(&cb_m);
              { static int nst; static const char *st; if (!st) st = getenv("SYNCTRACE") ? "1" : "0"; if (st[0] == '1' && w[0] != 0x8f013a && w[0] != 0x3e014d && nst++ < 600) { char a[32]; efp("[shim] SYNCTRACE %.2f tid %ld %s qid=%#x %s\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), w[0], k >= 0 ? "callback" : dentro ? "reentrante" : "sin callback"); } }  /* SYNCTRACE=1: destino de cada envio sincrono (diagnostico, §5.45) */
              if (k >= 0) { if (getenv("VERB")) LOG("snd_sync_msg %#x -> callback directo", w[0]);
                  if (getenv("MSGBODY") && readable(m)) { char h[400]; int o = 0; for (int q = 0; q < 24; q++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)m)[q]); LOG("MSGBODY sync %#x cab=%08x %08x %08x %s", w[0], ((unsigned *)m)[-3], ((unsigned *)m)[-2], ((unsigned *)m)[-1], h); }
                  return 0; } }
            if (w[0] == 0x8f013a) { if (m[2] && keyiniton() && strstr((char *)m + 2, keyiniton())) keyinit_send();
              if (m[2] && tron_base && strstr((char *)m + 2, getenv("TRACEON"))) { unsigned long b = tron_base; tron_base = 0; trace_fns(b); LOG("TRACEON: trazas armadas"); } if (m[2]) { log_ultimo = wl_ts(); menu_track((char *)m + 2); LOG("LOG %s", (char *)m + 2); logmark((char *)m + 2); } else if (getenv("VERB")) { char t[200]; int k, o = 0; for (k = 0; k < 40; k++) o += snprintf(t + o, sizeof t - o, "%02x", m[k]); LOG("LOGRAW %s", t); } }
            else if (w[0] == 0x3e014d) backup_service((unsigned *)m);
            else if (w[0] == 0x924127 && ((unsigned *)m)[0] == 0x920111 && bootinfo_env()) {  /* BOOTINFO=a,b,c,d,e (hex): respuesta de arranque (ObjHandover, libObj+0x41b158) → palabras 1–5 */
                const char *e = bootinfo_env(); for (int k = 1; k <= 5 && *e; k++) { ((unsigned *)m)[k] = hexv(e, &e); if (*e == ',') e++; }
                static int nb; if (nb++ < 2) LOG("BOOTINFO responde %s", bootinfo_env()); }
            else if (w[0] == 0x14c0424) { ma_service((unsigned *)m); return 0; }
            else { char h[200]; int k, o = 0; for (k = 0; k < 16; k++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)m)[k]);
                LOG("uipc snd_sync_msg qid=%#x datos=%s", w[0], h); }
            return 0; }
        case 12: {  /* dynamic_id {0, &{tipo, grupo, &id}}: tipo 0x32 = semáforo nuevo */
            static unsigned next = 0x4000;
            unsigned *t = (unsigned *)w[1];
            if (t[0] == 0x2a && t[2]) { unsigned id = (t[1] << 16) | next++; *(unsigned *)t[2] = id; dynq_add(id); if (ndynmade < 256) dynmade[ndynmade++] = id; LOG("uipc dynamic_id cola -> %#x", id); }
            else if (t[0] == 0x32 && t[2]) { unsigned id = (t[1] << 16) | next++; *(unsigned *)t[2] = id; LOG("uipc dynamic_id sem -> %#x", id); }
            else LOG("uipc dynamic_id tipo=%#x grupo=%#x (sin salida)", t[0], t[1]);
            return 0; }
        case 11: if (getenv("VERB")) LOG("uipc free qid=%#x msg=%#x", w[0], w[1]); return 0;
        case 4: { unsigned char *m = (unsigned char *)w[1];
            if (w[0] == 0x8f0139 || w[0] == 0x8f013a) {  /* registro de trazas asíncrono: texto ASCII dentro del mensaje */
                char t[420]; int k; for (k = 0; k < 410; k++) t[k] = (m[k] >= 32 && m[k] < 127) ? m[k] : '.'; t[410] = 0;
                { char c[420]; int o = 0, pd = 1; for (k = 0; t[k]; k++) { if (t[k] == '.') { if (!pd) c[o++] = ' '; pd = 1; } else { c[o++] = t[k]; pd = 0; } } c[o] = 0; if (o > 6) { LOG("TRAZA %s", c); logmark(c); } }
                { const char *ka = getenv("KEYONACTIVE"), *kp = strstr(t, "toActive:3515 insert key_code=0x");  /* KEYONACTIVE=estado_hex: el driver de entrada de la cámara informa el estado inicial de cada tecla cuando InputService la activa (aquí, la tecla de encendido) */
                  if (ka && kp && is_dynq(0x7a0020)) { unsigned kc = hexv(kp + 32, 0), kmsg[6] = { kc, 0, hexv(ka, 0), 0, 0, 0 }; mbx_post(0x7a0020, kmsg, 0); LOG("KEYONACTIVE key=%#x status=%#x", kc, kmsg[2]); }
                  /* KEYINITAFTER=texto: envía el KEYINIT cuando una traza lo contiene (p. ej. callback_convert_not_user_operation, tras el bucle de toActive: con el envío en la primera inserción la entrada del dial aún no está registrada y el estado se pierde o llega tarde: carrera medida en §5.26) */
                  const char *kaf = getenv("KEYINITAFTER");
                  if (kaf && *kaf) { if (strstr(t, kaf)) keyinit_send(); } else if (kp && !keyiniton()) keyinit_send(); }
                if (getenv("STACKTXT") && strstr(t, getenv("STACKTXT"))) { static int ns; if (ns++ < 2) raise(SIGUSR1); }  /* STACKTXT=texto: pila del hilo que emite esa traza */
                if (strstr(t, "MMapBase")) { char h[500]; int o = 0; for (k = 0; k < 200; k++) o += snprintf(h + o, sizeof h - o, "%02x", m[k]); LOG("TRAZAHEX %s", h); }
                return 0; }
            if (w[0] == 0x80003b && !getenv("NOVDF")) {  /* display vdf del kernel */
                unsigned cmd = ((unsigned *)m)[0], p1 = ((unsigned *)m)[1];
                if (cmd < 16 && p1 > 0x10000 && ((cmd & 1) == 0 || cmd == 9)) { vdfcb[cmd] = (void *)p1; return 0; }
                if ((cmd & 1) && cmd < 8) { pthread_t t; pthread_create(&t, 0, vdf_ack, (void *)(unsigned long)cmd); pthread_detach(t); return 0; }
            }
            /* UPMON=1: respuesta de upm.ko a ON_CMP (0x92015b en 0x920021; upm.ko 0xf638→0xf6fc): envía APP_ON = {0x92015a, estado, 0x1d, 0x1e} a la cola 0x920168 */
            if (getenv("UPMON") && w[0] == 0x920021 && ((unsigned *)m)[0] == 0x92015b) {
                unsigned *a = calloc(64, 4); a[0] = 0x92015a; a[2] = 0x1d; a[3] = 0x1e; int ok = cb_deliver(0x920168, a), mb = 0;
                if (!ok && getenv("UPMON")[0] == '2') { if (!is_dynq(0x920168)) dynq_add(0x920168); mbx_post_raw(0x920168, a); mb = 1; }
                LOG("UPMON: ON_CMP -> APP_ON a 0x920168: %s", ok ? "callback" : mb ? "buzón" : "SIN CALLBACK"); return 0; }
            /* CAMGR 0x30001: CamMgr de av-cam. ObjCamera envía peticiones y espera respuesta para salir del modo LRM 0x60 y para
             * leer el estado de cámara (modo, batería, fotos restantes, exposición). Tabla de despacho VERIFICADA en av-cam.bin
             * 0x43ffe09c (13 entradas: 0x3001, 0x3006, 0x3007, 0x300a, 0x300c, 0x300e, 0x3010, 0x3012, 0x3016, 0x301e, 0x3020,
             * 0x3027, 0x302d → handlers en 0x437fce85/5d/51/c1/8fd/15d/0d5/9b5/549/5f1/5fd/609/3f9).
             * Formato (INFERENCIA por la tabla y el handler actual): m[0]=msg_id(u16), m[-1]=cola de respuesta.
             * Respuesta: m[0]=msg_id|0x8000, m[1]=resultado, m[2..]=datos de estado (INFERENCIA de campos/valores). */
            if (w[0] == 0x30001 && getenv("CAMGREMU")) {  /* opt-in: valores inventados; por omisión 0x30001 va a av-cam real por AVQ */
                unsigned msg_id = ((unsigned *)m)[0] & 0xffff;
                unsigned rq = ((unsigned *)m)[-1];  /* m-4: cola de respuesta del emisor */
                ((unsigned *)m)[0] = msg_id | 0x8000;  /* respuesta: bit 15 puesto */
                ((unsigned *)m)[1] = 0;                /* resultado = 0 (éxito) */
                /* Datos de estado de cámara (valores de ejemplo verificables: baterías, modo P, fotos restantes, exposición).
                 * NO_VERIFICADO: el layout real de cada respuesta y los valores dependen de av-cam.bin (pendiente de REA/ejecución). */
                if (msg_id == 0x3001) {           /* probablemente estado general / modo */
                    ((unsigned *)m)[2] = 0x0003;   /* modo P (ver DIAL_INICIAL=3 en live.py) */
                    ((unsigned *)m)[3] = bateria_pct();   /* batería: 100 % por omisión, «B <0..100>» del puerto LIVE (G22-E) */
                } else if (msg_id == 0x3006) {     /* posiblemente fotos restantes */
                    ((unsigned *)m)[2] = 0x03e7;   /* 999 fotos restantes */
                } else if (msg_id == 0x3007) {     /* posiblemente exposición / velocidad */
                    ((unsigned *)m)[2] = 0x00fa;   /* 250 -> 1/250 s */
                    ((unsigned *)m)[3] = 0x0000;
                }
                if (rq > 0x10000 && rq < 0x2000000) { if (!is_dynq(rq)) dynq_add(rq); mbx_post_raw(rq, (unsigned *)m); }
                LOG("CamMgr MSGID 0x%04x -> OK datos estado (emulado, INFERENCIA) a %#x", msg_id, rq); return 0; }
            if (syncmbx_q(w[0])) { if (!is_dynq(w[0])) dynq_add(w[0]); mbx_post_raw(w[0], (unsigned *)m); LOG("snd_msg %#x -> buzón (SYNCMBX) w0=%#x", w[0], ((unsigned *)m)[0]); return 0; }
            if (getenv("MSGBODY") && readable(m)) { char h[400]; int o = 0; for (int q = -4; q < 20; q++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)m)[q]); LOG("MSGBODY snd %#x %s", w[0], h); }
            if (cb_deliver(w[0], m)) { if (getenv("VERB")) LOG("snd_msg %#x -> callback", w[0]); return 0; }
            /* Servicios de kernel con acuse genérico (ACKQ=d9016e,7a0029,…; 0xd9016e registro de puerto de vídeo, 0x7a0029 input.ko): se
             * responde a la cola dinámica que viaja en el cuerpo copiando la petición con estado 0 (lo que comprueba el emisor síncrono
             * 0x6a2550 de libObj). shortcut: a 0x61003c la misma respuesta hace saltar la aserción de 0x6a25d2; modelarla cuando se conozca su formato. */
            if (w[0] == 0x4015e && !getenv("NO4015E") && is_dynq(((unsigned *)m)[-1])) {  /* libObj+0x8138b8 (ObjStillRecorder…): petición {0, orden, …} con la cola de respuesta en la cabecera (m[-1]); exige {1, orden, 0, …} y, para 0x1000, +0xc = phys de un área de 0xc40 B que mapea de /dev/mem (aquí anónima a cero) */
                unsigned *rq = (unsigned *)m; unsigned char *rb = calloc(1, 0x100); unsigned *rp = (unsigned *)(rb + 0x20);  /* en el montón: el lector la consume después de volver este snd_msg (antes era un array de pila → basura, y ObjCntMgr nunca reservaba su tabla de 0xc40 B) */
                rp[0] = 1; rp[1] = rq[1]; rp[2] = 0; rp[3] = rq[1] == 0x1000 ? 0x8f000000u : 0; rb[0x20 - 8] = 2;
                mbx_post_raw(rq[-1], rp); LOG("snd_msg 0x4015e orden %#x -> respuesta a %#x", rq[1], rq[-1]); return 0; }
            /* 0x50004: InfraPin de CAMUSER (libObj 0xa14f88): dataflow {cate 0x1000, msg 0/1, …, pinType, pinDir, pinNo}; la respuesta tipo 1 (0x20 B)
               debe repetir pinType/pinDir/pinNo (0x97ecd4 los compara; con ceros «PinGet REQ … CMP[[0][0][0]]»); state, osalId y Err = 0 (NO_VERIFICADO) */
            if (w[0] == 0x50004 && !getenv("NO50004") && ((unsigned *)m)[1] == 0xa0a0a0a0) { unsigned rq = ((unsigned *)m)[0];
                if (rq > 0x10000 && rq < 0x2000000) { if (!is_dynq(rq)) dynq_add(rq); dataflow_reply(w[0], rq, (unsigned char *)m, 1); return 0; } }
            if (w[0] == 0x59000e && !getenv("NOVDF59") && ((unsigned *)m)[0] > 0x10000 && ((unsigned *)m)[0] < 0x2000000) {
                unsigned rq = ((unsigned *)m)[0]; if (!is_dynq(rq)) dynq_add(rq); vdf_reply(rq, (unsigned char *)m); return 0; }
            { const char *e = getenv("ACKQ0"); int ack = 0;  /* ACKQ0=qid,…: la cola de respuesta va en la palabra 0 y es estática (p. ej. ObjMic → 0x58003f {0x2d0117, 0xa0a0a0a0}); se crea su buzón y se responde con eco y estado 0 */
              while (e && *e) { if (hexv(e, &e) == w[0]) ack = 1; while (*e == ',') e++; }
              unsigned rq = ((unsigned *)m)[0];
              if (ack && rq > 0x10000 && rq < 0x2000000) { if (!is_dynq(rq)) dynq_add(rq);
                  if (((unsigned *)m)[1] == 0xa0a0a0a0) { dataflow_reply(w[0], rq, (unsigned char *)m, 0); return 0; }
                  mbx_post(rq, (unsigned *)m, 0); LOG("snd_msg %#x -> acuse ACKQ0 a %#x", w[0], rq); return 0; } }
            if (w[0] == 0xd9016e && ((unsigned *)m)[0] == 2 && (((unsigned *)m)[1] & 0xffff) == 1 && getenv("FRONTRM")) {  /* MCMND (InfraMediaDetectThreadRM::CheckInsertedMedia): {2, 1, 8, id de respuesta @+8, …, id de slot @+0x18} → tipo de soporte insertado @+0x1c (1 = MS?, 2 = MS, 3 = SD, 4 = SSD según CheckInsertedMedia): slot 0x101 = SD (INFERENCIA), el resto vacío */
                unsigned *q = (unsigned *)m, rq = q[2]; unsigned char *rb = calloc(1, 0x300); unsigned *r = (unsigned *)(rb + 0x20);
                memcpy(r, q, 0x20); r[7] = q[6] == 0x101 ? 3 : 0; rb[0x20 - 8] = 2;  /* respuesta propia (el acuse genérico solo copia 28 B y perdía el tipo @+0x1c); 2 bloques = 52 B ≥ 0x18 */
                if (rq > 0x10000 && rq < 0x2000000) { if (!is_dynq(rq)) dynq_add(rq); mbx_post_raw(rq, r); }
                LOG("MCMND: slot %#x -> tipo %u (respuesta a %#x)", q[6], r[7], rq); return 0; }
            { const char *e = getenv("ACKQ"); if (!e) e = "d9016e,7a0029,61003c"; int ack = 0;
              while (*e) { if (hexv(e, &e) == w[0]) ack = 1; while (*e == ',') e++; }
              if (getenv("MSGHEXQ") && hexv(getenv("MSGHEXQ"), 0) == w[0]) {  /* MSGHEXQ=qid: vuelca 4+16 palabras del mensaje y la pila del emisor (2 primeras veces) */
                  static int nh; char h[300]; int o = 0; for (int k = -4; k < 16; k++) o += snprintf(h + o, sizeof h - o, "%08x ", ((unsigned *)m)[k]);
                  LOG("MSGHEXQ %#x %s", w[0], h); if (nh++ < 2) raise(SIGUSR1); }
              if (ack) for (int k = 0; k < 6; k++) if (is_dynq(((unsigned *)m)[k])) { mbx_post(((unsigned *)m)[k], (unsigned *)m, w[0] == 0x61003c); LOG("snd_msg %#x -> acuse genérico a %#x (palabra %d)", w[0], ((unsigned *)m)[k], k); return 0; } }
            if (w[0] == 0x9a015a || w[0] == 0x9c015b) { static int n; if (n++ < 4) raise(SIGUSR1); if (n > 5) { usleep(20000); return 0; } }  /* bucle HDMI: pila y silencio */
            if (getenv("VERB")) { char h[200]; int k, o = 0; for (k = -32; k < 32; k++) o += snprintf(h + o, sizeof h - o, "%02x", m[k]); LOG("MSGHEX %#x %s", w[0], h); }
            if (avq_q(w[0])) { avq_forward(w[0], m); return 0; }
            if (dynmade_q(w[0])) { mbx_post_raw(w[0], (unsigned *)m); LOG("snd_msg %#x -> buzón de cola dinámica w0=%#x", w[0], ((unsigned *)m)[0]); return 0; }
            if (w[0] == 0x7a0020 && getenv("FRONTRM") && ((unsigned *)m)[0] == 0x0c000003 && is_dynq(0x7a0020)) {  /* shortcut: en la cámara la cola del driver de entrada devuelve al lector de libObj lo que Detect publica con NotifyToInfraInput (clave 0x0c000003 = soporte 0x1000, estado @+8, ex_info @+0xc); aquí solo se reenvía esa clave (filtro explícito: el resto de envíos a 0x7a0020 se siguen descartando) y el índice físico queda en 0 como lo manda Detect. Mejorar cuando se conozca el mapeo clave→índice de InfraInput. */
                unsigned char *rb = calloc(1, 0x300); memcpy(rb + 0x20, m, 0x20); rb[0x20 - 8] = 2;
                if (getenv("INSHORT")) { unsigned *r = (unsigned *)(rb + 0x20); r[2] = 1; r[3] = 0xd1000000u | (r[3] & 0xffff); }  /* shortcut: Detect.StartInOut publica estado 0 (su CheckInsertedMedia no deja el índice ≥ 0, causa sin aclarar); se fuerza el mensaje que enviaría con SD insertada (estado 1, ex_info = deviceID 0xd100 << 16 | recuento, como arma StartInOut); mejorar al aclarar por qué media+200 < 0 */
                mbx_post_raw(0x7a0020, (unsigned *)(rb + 0x20));
                LOG("INLOOP: 0x0c000003 estado=%u ex=%#x -> lector de entrada", ((unsigned *)m)[2], ((unsigned *)m)[3]); return 0; }
            { const char *e = getenv("SELFQ"); if (!e) e = "630130,102021f"; int own = 0;  /* SELFQ=qid,…: colas estáticas que el propio im.elf lee con rcv_msg (InfraSelectorThread lee 0x630130 y CallSelector le envía; CAMUSER_CAM_CAP lee 0x102021f y ObjCamera le envía {0x10, serie} en EE_START): el kernel entrega el mensaje al lector, aquí se descartaba y EE_START esperaba para siempre la concesión del recurso */
              while (*e) { const char *n; unsigned v = hexv(e, &n); if (n == e) break; if (v == w[0]) own = 1; e = *n == ',' ? n + 1 : n; }
              if (!strcmp(getenv("SELFQ") ? getenv("SELFQ") : "", "*") && rcv_seen(w[0])) own = 1;  /* SELFQ=*: cualquier cola que un hilo de im.elf ya lee con rcv_msg (WBI: los *_sus mandan «parar» a su propio hilo y esperan su salida) */
              if (own) { own_cnt++; dev_evt = time(0); }
              if (own && w[0] == 0x9c015b) cec_stop++;
              if (own && w[0] == 0x9a015a) hdmi_stop++;  /* shortcut: el driver /dev/cec despierta su lectura al suspender; aquí lo hace el mensaje de parada a 0x9c015b */
              if (own) { unsigned char *ob = calloc(1, 0x300); unsigned *ol = (unsigned *)(ob + 0x20); int ok;  /* la cabecera del emisor se conserva (ObjCamera pone en −1 la cola de respuesta de su espera síncrona); si viene a 0, el kernel pone la cola de destino: OsalIf::OsalRcvMsg la lee como OSAL_ID y con 0 rechaza el mensaje */
                  memcpy(ol - 3, (unsigned *)m - 3, 12); memcpy(ol, m, 0x30); if (!ol[-1]) ol[-1] = w[0]; pthread_mutex_lock(&mbx_m); for (ok = 0; ok < 16 && mbx[ok].msg; ok++); if (ok < 16) { mbx[ok].q = w[0]; mbx[ok].msg = ol; mbx[ok].order = ++mbx_next; } else free(ob); pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m);
                  LOG("snd_msg %#x -> buzón del lector propio w0=%#x w1=%#x", w[0], ((unsigned *)m)[0], ((unsigned *)m)[1]); return 0; } }
            { char rd[96]; wl_desc(uipc_ra, rd, sizeof rd); LOG("uipc snd_msg a la cola de kernel %#x (descartado) cab=%02x%02x%02x%02x datos=%08x %08x ra=%s", w[0], m[-12], m[-11], m[-10], m[-9],
                ((unsigned *)m)[0], ((unsigned *)m)[1], rd); } return 0; }
        case 6: { unsigned char *m = (unsigned char *)w[1]; char h[200]; int k, o = 0;
            for (k = 0; k < 64; k++) o += snprintf(h + o, sizeof h - o, "%02x", m[k]);
            if (getenv("VERB") || (getenv("MSGBODY") && w[0] != 0x910041 && w[0] != 0x910042)) LOG("uipc snd_sync_direct qid=%#x msg=%s", w[0], h); return direct_service(w[0], (unsigned *)m); }
        default: LOG("uipc ioctl idx=%u args %#x %#x (ignorada)", idx, w[0], w[1]); return 0;
        }
    }
    if (nf_fd(fd) && req == 0x6e07 && arg) {  /* lblkinfo de DFA::GetDeviceInfo (libmpr+0x2a40c0); tamaño real del fichero */
        off_t n = lseek(fd, 0, SEEK_END); lseek(fd, 0, SEEK_SET); nflash_lblkinfo_fill((unsigned *)arg, n > 0 ? (unsigned)n : 0); LOG("NFLASH4 ioctl 0x6e07 -> lblk 0x20000 x %u", ((unsigned *)arg)[2]); return 0; }
    if (fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC && getenv("SDIMG") && arg) {  /* SD emulada (INFERENCIA de los campos, medida en libInfraMediaCommon: mmc_mount/mmc_open/FUN_0001eac0) */
        unsigned *a = (unsigned *)arg, tot = sd_sectors();
        if (!strcmp(devname[fd], "/dev/mmca-char") && req == 5) { sd_cardinfo_fill(a, tot); LOG("SDIMG: ioctl 5 -> SD, %u sectores", tot); return 0; }
        if (!strcmp(devname[fd], "/dev/mmca") && (req == 0x10f || req == 0x110)) {  /* E/S de sectores del driver mmc (libInfraMediaCommon+0xec28 leer / +0xeb4c escribir): {estado, búfer, sector, nº de sectores}; INFERENCIA del orden de campos por la llamada de libInfraFsys (búfer, sector, cuenta) */
            unsigned long n = (unsigned long)a[3] * 512; off_t o = (off_t)a[2] * 512; if (req == 0x10f) sd_io(fd, (unsigned long)a[2], (unsigned long)a[3]); ssize_t r = req == 0x10f ? pread(fd, (void *)a[1], n, o) : pwrite(fd, (void *)a[1], n, o);
            a[0] = r == (ssize_t)n ? 0 : 0x80000001u; sd_log(req == 0x10f ? "leer" : "escribir", fd, (long)a[2], (long)a[3], (long)r); return 0; }
        if (!strcmp(devname[fd], "/dev/mmca") && req == 0x104) { sd_partinfo_fill(a, tot); LOG("SDIMG: ioctl 0x104 -> último LBA %u (%u sectores)", tot - 1, tot); return 0; }
    }
    if (fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC) {  /* dispositivo no modelado: éxito, registrado las 5 primeras veces por (dispositivo, orden) y luego cada 4096 */
        static struct { char d[32]; unsigned long r; unsigned n; } seen[64]; static int ns; int k;
        if (!strcmp(devname[fd], "/dev/dmpgles2") && req == 0x80048206 && arg) *(unsigned *)arg = 0x20000;  /* tamaño de la ventana de registros de la GPU (rm_reg_init lo pasa a mmap de /dev/mem; con 0 se mapeaba 1 página y el código escribe en +0x1804) */
        if (getenv("GPUTRACE") && gpu_live && !strcmp(devname[fd], "/dev/dmpgles2")) { static int gn; if (gn++ < 600) LOG("GPU ioctl %#lx arg=%p val=%#x", req, arg, readable(arg) ? *(unsigned *)arg : 0u); }  /* GPUTRACE=1: cada ioctl de la GPU tras cargar las vistas (primeros 600), sin deduplicar */
        if (!strcmp(devname[fd], "/dev/dmpgles2") && req == 0xc004820d) {  /* espera de interrupción de la GPU (libObj+0x6c5320 repite hasta salida != 0) */
            const char *e = getenv("GPUIRQ_MS"); unsigned ms = e ? (unsigned)num(e) : 20;  /* GPUIRQ_MS=n: IRQ simulada cada n ms (20 por defecto, necesaria para que termine la init GL); 0 = GPU ociosa, duerme */
            if (ms && arg) {  /* la IRQ llega al acabar un trabajo (gpu_thread despierta el futex); sin trabajo, cada ms (init GL) y, con la GPU ociosa >2 s, cada 200 ms */
                unsigned seq = gpu_irq_seq, idle = gpu_kicks && now_us() - gpu_last_us > 2000000u;
                fut_wait(&gpu_irq_seq, seq, idle ? 200 : ms); *(unsigned *)arg = 1; return 0; }
            for (;;) sleep(3600);
        }
        if (!strcmp(devname[fd], "/dev/dmpgles2") && (req == 0xc0048211 || req == 0xc0048212) && arg) {  /* cerrojos del núcleo de la GPU (libObj 0x6c53e0 toma: repite
            mientras la salida ≠ 0; 0x6c5450 suelta), id 1 = cola de trabajos, 2 = …; antes la toma siempre «acertaba» y productor (0x6c58c0) y planificador (0x6c6680)
            corrían a la vez: callbacks basura y SIGSEGV en libObj+0x6c51a0 (§5.18z) */
            static volatile int held[8]; unsigned id = *(unsigned *)arg & 7;
            if (req == 0xc0048212) { __sync_lock_release(&held[id]); return 0; }
            if (__sync_lock_test_and_set(&held[id], 1)) { usleep(200); *(unsigned *)arg = 1; } else *(unsigned *)arg = 0;
            return 0;
        }
        if (!strcmp(devname[fd], "/dev/ldec") && req == 1 && readable(arg)) {  /* descompresión LZPT de las imágenes de la UI (§5.18z′) */
            unsigned *q = (unsigned *)arg; unsigned char *d = phys2pn(q[2], q[3]); const unsigned char *src = (const unsigned char *)(unsigned long)q[0];
            unsigned t0 = now_us(), o = d && readable(src) ? ldec_inflate(src, q[1], d, q[3]) : 0; static int nl; st_ldec += now_us() - t0;
            if (!o || (getenv("LDECLOG") && nl++ < 400)) LOG("LDEC %#x B → %#x (cap %#x) r=%#x c=%#x %#x %#x: %#x B", q[1], q[2], q[3], q[4], q[5], q[6], q[7], o);
            return 0;
        }
        pthread_mutex_lock(&semlock);
        for (k = 0; k < ns && (seen[k].r != req || strcmp(seen[k].d, devname[fd])); k++);
        if (k == ns && ns < 64) { strncpy(seen[ns].d, devname[fd], 31); seen[ns].r = req; seen[ns++].n = 0; }
        unsigned n = k < 64 ? seen[k].n++ : 0;
        pthread_mutex_unlock(&semlock);
        if (sus_phase && (!strcmp(devname[fd], "/dev/cec") || !strcmp(devname[fd], "/dev/hdmi"))) dev_evt = time(0);  /* el *_sus configura el driver (ioctl) y este despierta la lectura bloqueada */
        if (n == 3 && getenv("DEVSTACK")) raise(SIGUSR1);  /* pila del llamador de la 4.ª repetición */
        if (n < 5 || !(n & 4095)) { Dl_info di; void *ra = __builtin_return_address(0); int ok = dladdr(ra, &di) && di.dli_fname;
            LOG("ioctl(%s, %#lx, %p) arg0=%#x [n=%u] desde %s+%#lx", devname[fd], req, arg, readable(arg) ? *(unsigned *)arg : (unsigned)(unsigned long)arg, n, ok ? di.dli_fname : "?", ok ? (unsigned long)ra - (unsigned long)di.dli_fbase : 0UL); }
        return 0;
    }
    if (!r) r = nextsym("ioctl");
    return r(fd, req, arg);
}
int ioctl(int fd, unsigned long req, ...) {  /* envoltorio: con WAITLOG registra las esperas UIPC largas (sem 1: w[0]=id,w[1]=tmo; rcv_msg 7: w[0]=qid,t[1]=tmo) */
    va_list a; va_start(a, req); void *arg = va_arg(a, void *); va_end(a);
    unsigned idx = req & 0x7fffffff; uipc_ra = __builtin_return_address(0);
    if (!wl_on() || fd < 0 || fd >= MAXFD || kind[fd] != D_UIPC || (idx != 1 && idx != 7 && idx != 5 && idx != 6)) return ioctl_in(fd, req, arg);
    unsigned *w = arg; char k[16]; snprintf(k, sizeof k, "uipc%u", idx);
    int ws = wl_begin(k, w[0], idx == 1 ? (int)w[1] : idx == 7 ? (int)((unsigned *)w[1])[1] : -2, __builtin_return_address(0));
    int rr = ioctl_in(fd, req, arg); wl_end(ws); return rr;
}

static unsigned hex(const char *p, char **end) {
    unsigned v = 0;
    for (;; p++) { int c = *p; if (c >= '0' && c <= '9') v = v * 16 + c - '0'; else if (c >= 'a' && c <= 'f') v = v * 16 + c - 'a' + 10; else break; }
    *end = (char *)p; return v;
}
static void efp(const char *f, ...) {  /* escritura sin cerrojo de stderr: usable desde el manejador de señal */
    char b[300]; va_list v; va_start(v, f); int n = vsnprintf(b, sizeof b, f, v); va_end(v);
    if (n > 0) { if (n > (int)sizeof b - 1) n = sizeof b - 1; write(2, b, n); if (wl_on()) wl_live(b, n); }  /* WAITLOG: también al anfitrión por el canal live (shim.log; la consola del invitado frenaba el proceso) */
}
static struct { unsigned lo, hi, off; char name[96]; } maps[512];
static int nmaps;
static void load_maps(void) {
    FILE *f = fopen("/proc/self/maps", "r"); char line[256]; nmaps = 0;
    while (f && fgets(line, sizeof line, f) && nmaps < 512) {
        char *e; unsigned lo = hex(line, &e), hi = hex(e + 1, &e);
        char *perm = e + 1, *p = perm + 5; unsigned off = hex(p, &e);
        if (perm[2] == 'x') {
            char *nm = strrchr(line, ' '); if (nm) { nm++; nm[strcspn(nm, "\n")] = 0; }
            maps[nmaps].lo = lo; maps[nmaps].hi = hi; maps[nmaps].off = off; strncpy(maps[nmaps].name, nm ? nm : "", 95); nmaps++;
        }
    }
    if (f) fclose(f);
}
static unsigned long stk_top;  /* tope de la pila del hilo caído (STKSCAN) */
static int sym_at = -1;  /* ≥ 0: desplazamiento en palabras desde sp (STKSCAN) */
static void sym(unsigned v) {
    for (int i = 0; i < nmaps; i++)
        if (v >= maps[i].lo && v < maps[i].hi) { if (sym_at >= 0) efp("[shim]   @%#x %08x %s+%#x\n", sym_at * 4, v, maps[i].name, v - maps[i].lo + maps[i].off); else efp("[shim]   %08x %s+%#x\n", v, maps[i].name, v - maps[i].lo + maps[i].off); return; }
}
/* SIGLOG=1 (diagnóstico, §5.42): registra quién cambia la acción de SIGSEGV (im.elf o sus librerías pueden sustituir el manejador del shim: el SEGV del arranque moría sin pila) con su librería+offset. */
static void siglog(int sig, const void *h, unsigned fl, void *ra) {
    if (sig != SIGSEGV || !getenv("SIGLOG")) return;
    efp("[shim] SIGLOG SIGSEGV h=%p flags=%#x tid %ld por:\n", h, fl, (long)syscall(SYS_gettid)); load_maps(); sym((unsigned)(unsigned long)ra);
}
int sigaction(int sig, const struct sigaction *a, struct sigaction *o) {
    static int (*real)(int, const struct sigaction *, struct sigaction *); if (!real) real = nextsym("sigaction");
    if (a) siglog(sig, (void *)a->sa_sigaction, a->sa_flags, __builtin_return_address(0));
    return real(sig, a, o);
}
void (*signal(int sig, void (*h)(int)))(int) {
    static void (*(*real)(int, void (*)(int)))(int); if (!real) real = nextsym("signal");
    siglog(sig, (void *)h, 0, __builtin_return_address(0));
    return real(sig, h);
}
static void *lobj_h;
static void on_usr1(int sig, siginfo_t *si, void *ctx) {  /* diagnóstico: PC, LR y direcciones de código halladas en la pila */
    ucontext_t *uc = ctx; unsigned *sp = (unsigned *)uc->uc_mcontext.arm_sp;
    if (sig == SIGSEGV && getenv("TABLE0") && lobj_h) {  /* shortcut: la instancia de ObjCntMgr que ve EEStart no reserva su tabla de 0xc40 B (this+0x117c: solo la crea el constructor 0x82a038, que corrió en otra instancia; ver §5.15); en el fallo de libObj+0x84b042 (ldr r3,[r3,#4] con r3 = NULL) se le da una tabla a ceros y se reintenta. Mejorar al localizar qué Create/constructor debe invocar 0x825850 para esta instancia. */
        static unsigned long lb; if (!lb) { void *sy = dlsym(lobj_h, "pViewManager"); Dl_info di; if (sy && dladdr(sy, &di)) lb = (unsigned long)di.dli_fbase; }
        if (lb && uc->uc_mcontext.arm_pc == lb + 0x84b042 && uc->uc_mcontext.arm_r3 == 0) { unsigned char *tb = calloc(1, 0xc40); *(unsigned char **)(uc->uc_mcontext.arm_r4 + 0x117c) = tb; uc->uc_mcontext.arm_r3 = (unsigned long)tb;
            static volatile int nt; if (nt++ < 4) efp("[shim] TABLE0: tabla de 0xc40 B a ceros en this=%#lx\n", uc->uc_mcontext.arm_r4); return; }
    }
    if (sig == SIGSEGV && getenv("NULLMWF") && uc->uc_mcontext.arm_r0 == 0) {  /* shortcut: ver mwf_nullsafe; las funciones de MonCtrl (libMWF+0x2f400..0x2f700) con this NULL «devuelven 0» al llamador; mejorar creando el MonCtrl que falta */
        static unsigned long mb; if (!mb) { void *sy = dlsym(RTLD_DEFAULT, "_ZN3MWF6ObjMsgC1Ev"); Dl_info di; if (sy && dladdr(sy, &di)) mb = (unsigned long)di.dli_fbase; }
        unsigned long pc = uc->uc_mcontext.arm_pc;
        if (mb && pc >= mb + 0x2f400 && pc < mb + 0x2f700) { unsigned long lr = uc->uc_mcontext.arm_lr; { static volatile int nr; if (nr++ < 12 || (nr & 0xffff) == 0) efp("[shim] NULLMWF recupera #%d pc=libMWF+%#lx lr=%#lx tid %ld\n", nr, pc - mb, lr - mb, (long)syscall(SYS_gettid)); } uc->uc_mcontext.arm_pc = lr & ~1UL; if (lr & 1) uc->uc_mcontext.arm_cpsr |= 0x20; else uc->uc_mcontext.arm_cpsr &= ~0x20UL; return; }
    }
    if (sig == SIGSEGV && (getenv("NULLMWF") || getenv("TABLE0"))) signal(SIGSEGV, SIG_DFL);  /* fallo no recuperable: se imprime la pila y el reintento mata el proceso como antes */
    if (!nmaps) load_maps();
    char nm[24] = {0}; syscall(SYS_prctl, 16, nm); efp("[shim] --- pila (sig %d tid %ld %s) pc/lr:\n", sig, (long)syscall(SYS_gettid), nm); efp("[shim]   raw pc=%08lx lr=%08lx addr=%08lx r0=%08lx r1=%08lx r2=%08lx\n", uc->uc_mcontext.arm_pc, uc->uc_mcontext.arm_lr, (unsigned long)si->si_addr, uc->uc_mcontext.arm_r0, uc->uc_mcontext.arm_r1, uc->uc_mcontext.arm_r2); sym(uc->uc_mcontext.arm_pc); sym(uc->uc_mcontext.arm_lr);
    if (getenv("STKSCAN")) { pthread_attr_t pa; void *sa_; size_t ssz; if (!pthread_getattr_np(pthread_self(), &pa)) { pthread_attr_getstack(&pa, &sa_, &ssz); efp("[shim] STACKINFO self=%lx pila=%p+%zu sp=%#lx\n", (unsigned long)pthread_self(), sa_, ssz, (unsigned long)sp); stk_top = (unsigned long)sa_ + ssz; } }
    if (getenv("STKSCAN")) { FILE *mf = fopen("/proc/self/maps", "r"); char ln[256], pv[256] = ""; int show = 0; while (mf && fgets(ln, sizeof ln, mf)) {  /* regiones vecinas a sp */
            char *e; unsigned lo = hex(ln, &e), hi = hex(e + 1, &e); if (show) { efp("[shim] MAPS+ %s", ln); show = 0; } if ((unsigned long)sp >= lo && (unsigned long)sp < hi) { efp("[shim] MAPS- %s", pv); efp("[shim] MAPS= %s", ln); show = 1; } strcpy(pv, ln); } if (mf) fclose(mf); }
    int nsc = getenv("STKSCAN") ? (int)num(getenv("STKSCAN")) : 300;  /* STKSCAN=palabras (diagnóstico §5.42): profundidad de pila a escanear; con ello cada acierto lleva su desplazamiento desde sp */
    for (int i = 0; i < nsc && (!stk_top || (unsigned long)(sp + i) < stk_top); i++) { if (((unsigned long)(sp + i) & 0xfff) == 0 || i == 0) { if (msync((void *)((unsigned long)(sp + i) & ~0xfffUL), 1, MS_ASYNC)) break; } sym_at = getenv("STKSCAN") ? i : -1; sym(sp[i]); }  sym_at = -1;  /* no cruzar el final de la pila */
    (void)sig;
}

/* WAITLOG=ms (diagnóstico, apagado por defecto; con live.py: SHIMEXTRA="WAITLOG=1500"): registra toda espera que supere ms en UIPC (sem, rcv_msg, envíos síncronos),
 * condiciones, poll/select/sleep/usleep/nanosleep: hilo, primitiva, id/qid, plazo y dirección de retorno (módulo+offset). Las esperas infinitas solo salen al terminar
 * (despertar tardío). Las líneas van a stderr y, por el canal live, a DIR/live/<vm>/shim.log del anfitrión (con su hora delante), junto con «tecla», «copia a pantalla»
 * y «fotograma enviado» (hora del invitado = CLOCK_MONOTONIC). WLALL=1 reenvía además cada LOG del shim; WAITSTACK=1 manda SIGUSR1 al hilo que espera (pila; puede
 * dar EINTR a la aplicación). */
static struct { long tid; const char *k; unsigned a; int tmo; void *ra; struct timespec t0; int dumped, used; } wls[128];
static pthread_mutex_t wl_m = PTHREAD_MUTEX_INITIALIZER;
static int wl_ms(void) { if (wl_v < 0) wl_v = getenv("WAITLOG") ? num(getenv("WAITLOG")) : 0; return wl_v; }
static int wl_on(void) { return wl_ms() > 0; }
static long wl_el(struct timespec *t0) { struct timespec n; clock_gettime(CLOCK_MONOTONIC, &n); return (n.tv_sec - t0->tv_sec) * 1000 + (n.tv_nsec - t0->tv_nsec) / 1000000; }
static double wl_ts(void) { struct timespec n; clock_gettime(CLOCK_MONOTONIC, &n); return n.tv_sec + n.tv_nsec / 1e9; }
static void wl_desc(void *ra, char *o, int n) { Dl_info di; if (dladdr(ra, &di) && di.dli_fname) snprintf(o, n, "%s+%#lx", strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname, (unsigned long)ra - (unsigned long)di.dli_fbase); else snprintf(o, n, "%p", ra); }
/* CPUWATCH=1: cada 4 s mira stat de cada hilo en /proc/self/task; el hilo que gasta > 60 % de CPU recibe SIGUSR1 (pila con módulo+offset) una vez cada 16 s (diagnóstico de bucles de espera activa) */
static void *cpu_watch(void *x) {
    (void)x; static long prev[4096]; static int last[4096]; struct timespec ts4 = { 4, 0 };
    for (int round = 0;; round++) { syscall(SYS_nanosleep, &ts4, 0);
        DIR *d = opendir("/proc/self/task"); if (!d) continue; struct dirent *e;
        while ((e = readdir(d))) { long tid = num(e->d_name); if (tid <= 0) continue; char fn[64], b[512]; snprintf(fn, sizeof fn, "/proc/self/task/%ld/stat", tid);
            int f = open(fn, O_RDONLY); if (f < 0) continue; ssize_t n = read(f, b, sizeof b - 1); close(f); if (n <= 0) continue; b[n] = 0;
            char *q = strrchr(b, ')'); if (!q) continue; long ut = 0, st = 0; { char *t = q + 2; int ti = 0; while (*t && ti < 13) { if (*t == ' ') { ti++; t++; if (ti == 11) ut = num(t); if (ti == 12) st = num(t); } else t++; } }  /* sin sscanf/strtol: no sirven en el hilo del shim con la glibc 2.11 */
            int k = tid % 4096; long cur = ut + st; long dl = cur - prev[k]; prev[k] = cur;
            if (round > 0 && dl > 60 && round - last[k] > 3) { last[k] = round; efp("[shim] CPUWATCH tid %ld gasta %ld ticks/4 s\n", tid, dl); syscall(SYS_tgkill, getpid(), (int)tid, SIGUSR1); } }
        closedir(d); }
    return 0;
}
/* STACKALL=N: N s después de abrir el inicio de nflasha4 manda SIGUSR1 a todos los hilos (pila de cada uno; diagnóstico de bloqueos, T103) */
static void *stack_all(void *x) {
    (void)x; struct timespec t = { (time_t)num(getenv("STACKALL")), 0 }; syscall(SYS_nanosleep, &t, 0);
    DIR *d = opendir("/proc/self/task"); if (!d) return 0; struct dirent *e;
    while ((e = readdir(d))) { long tid = num(e->d_name); if (tid > 0) { syscall(SYS_tgkill, getpid(), (int)tid, SIGUSR1); struct timespec w = { 0, 300000000 }; syscall(SYS_nanosleep, &w, 0); } }
    closedir(d); { struct timespec w = { 3, 0 }; syscall(SYS_nanosleep, &w, 0); } if (getenv("STACKEXIT")) syscall(SYS_exit_group, 77);  /* STACKEXIT=1: al terminar mata im.elf para que im.sh vuelque las pilas a consola.log (el canal de log puede estar bloqueado) */
    return 0;
}
static void stack_all_start(void) { static int ya; if (getenv("STACKALL") && !ya) { ya = 1; pthread_t th; pthread_create(&th, 0, stack_all, 0); } }
static void *wl_watch(void *x) {
    (void)x; for (;;) { usleep(250000);
        for (int i = 0; i < 128; i++) {
            pthread_mutex_lock(&wl_m); typeof(wls[0]) e = wls[i]; int hit = e.used && !e.dumped && wl_el(&e.t0) >= wl_ms(); if (hit) wls[i].dumped = 1; pthread_mutex_unlock(&wl_m);
            if (!hit) continue;  /* dladdr/fopen fuera del cerrojo: dladdr toma el cerrojo del cargador y se cruzaría con un dlopen */
            char d[96], nm[32]; wl_desc(e.ra, d, sizeof d); tname((int)e.tid, nm, sizeof nm);
            if (e.tmo != -1 || getenv("WAITINF")) efp("[shim] WAITLOG %.2f espera>%dms tid %ld %s %s id=%#x tmo=%d ra=%s\n", wl_ts(), wl_ms(), e.tid, nm, e.k, e.a, e.tmo, d);
            if (getenv("WAITSTACK")) syscall(SYS_tgkill, getpid(), (int)e.tid, SIGUSR1); } }
    return 0;
}
static int wl_begin(const char *k, unsigned a, int tmo, void *ra) {
    if (!wl_on()) return -1;
    if ((unsigned long)ra - (unsigned long)&wl_on < 0x30000UL || (unsigned long)&wl_on - (unsigned long)ra < 0x30000UL) return -1;  /* esperas internas del shim: ya las cubre el ioctl */
    static int th; if (!th++) { pthread_t t; pthread_create(&t, 0, wl_watch, 0); }
    int s = -1; pthread_mutex_lock(&wl_m);
    for (int i = 0; i < 128 && s < 0; i++) if (!wls[i].used) s = i;
    if (s >= 0) { wls[s].used = 1; wls[s].dumped = 0; wls[s].tid = syscall(224); wls[s].k = k; wls[s].a = a; wls[s].tmo = tmo; wls[s].ra = ra; clock_gettime(CLOCK_MONOTONIC, &wls[s].t0); }
    pthread_mutex_unlock(&wl_m); return s;
}
static void wl_end(int s) {
    if (s < 0) return;
    pthread_mutex_lock(&wl_m); typeof(wls[0]) e = wls[s]; long ms = wl_el(&e.t0); wls[s].used = 0; pthread_mutex_unlock(&wl_m);
    if (!e.dumped) return;
    char d[96], nm[32]; wl_desc(e.ra, d, sizeof d); tname((int)e.tid, nm, sizeof nm);
    efp("[shim] WAITLOG %.2f fin tid %ld %s %s id=%#x tmo=%d tras %ld ms ra=%s\n", wl_ts(), e.tid, nm, e.k, e.a, e.tmo, ms, d);
}
/* LOGMARK="texto1,texto2" (sin espacios: SHIMENV se exporta por /cam/harness.env) (diagnóstico, §5.37): reenvía al anfitrión (con WAITLOG>0) solo las líneas del registro de la cámara que contienen alguno de esos textos, con la hora de wl_ts();
 * mide el orden de hitos sin el coste de WLALL (que reenvía todas y frena el arranque). */
static void logmark(const char *txt) {
    if (strstr(txt, "E  In 094_inact_all")) ev_inact = 1; else if (strstr(txt, "E  In 094_sus_all_i")) ev_susi = 1; else if (strstr(txt, "E  In 094_sus_all_u")) ev_susu = 1;  /* WBICHAIN */
    const char *e = getenv("LOGMARK"); if (!e || !wl_on()) return;
    char c[256], *sv = 0; snprintf(c, sizeof c, "%s", e);
    for (char *it = strtok_r(c, ",", &sv); it; it = strtok_r(0, ",", &sv)) if (strstr(txt, it)) { efp("[shim] LOGMARK %.2f %s\n", wl_ts(), txt); break; }
}
static void wl_key(unsigned k) { efp("[shim] WAITLOG %.2f tecla %#x\n", wl_ts(), k); }
/* DUMPAT=n: a los n s manda SIGUSR1 a cada hilo (uno por segundo) para ver dónde está parado cada uno */
static struct { void *p; size_t len; long off; char dev[32]; } amaps[64]; static int nam;
static void memscan(void);
static void *dumper(void *a) {
    sleep(num(getenv("DUMPAT"))); (void)a; load_maps();
    if (getenv("MEMSCAN")) memscan();
    if (getenv("GLOBDUMP")) {  /* GLOBDUMP="off_hex,…": valor de variables globales de libObj (+off) y su posición respecto a las ventanas de la GPU */
        unsigned long base = 0; { FILE *m = fopen("/proc/self/maps", "r"); char ln[300]; while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; } if (m) fclose(m); }
        /* la base del mapa con offset 0 */
        char *spec = strdup(getenv("GLOBDUMP")), *sv = 0;
        for (char *it = strtok_r(spec, ",", &sv); it; it = strtok_r(0, ",", &sv)) {
            unsigned long off = hexv(it, 0); unsigned v = *(unsigned *)(base + off); char r[120] = "";
            for (int k = 0; k < nam; k++) if ((unsigned long)v >= (unsigned long)amaps[k].p && (unsigned long)v < (unsigned long)amaps[k].p + amaps[k].len) snprintf(r, sizeof r, " = ventana %s off=%#lx +%#lx", amaps[k].dev, amaps[k].off, (unsigned long)v - (unsigned long)amaps[k].p);
            efp("[shim] GLOBDUMP libObj+%#lx = %#x%s\n", off, v, r);
        }
    }
    if (getenv("AREADUMP")) {  /* AREADUMP="dev@off_hex[,dev@off_hex…]" (p. ej. stream@b4000000,dmpgles2@0,mem@80000000): vuelca cada área (máx. 8 MiB) a /tmp/area_<dev>_<off>.bin */
        char *spec = strdup(getenv("AREADUMP")), *sv = 0;
        for (char *it = strtok_r(spec, ",", &sv); it; it = strtok_r(0, ",", &sv)) {
            char *at = strchr(it, '@'); if (!at) continue; *at = 0; long off = (long)hexv(at + 1, 0);
            for (int k = 0; k < nam; k++) if (strstr(amaps[k].dev, it) && amaps[k].off == off) {
                size_t n = amaps[k].len < 0x800000 ? amaps[k].len : 0x800000; char fn[96]; snprintf(fn, sizeof fn, "/tmp/area_%s_%lx.bin", it, off);
                int fd = open(fn, O_WRONLY | O_CREAT | O_TRUNC, 0644);
                if (fd >= 0) { write(fd, amaps[k].p, n); close(fd); efp("[shim] AREADUMP %s %zu B\n", fn, n); }
                break;
            }
        }
    }
    DIR *d = opendir("/proc/self/task"); struct dirent *e; int tids[512], n = 0;
    while (d && (e = readdir(d)) && n < 512) if (e->d_name[0] != '.') tids[n++] = num(e->d_name);
    if (d) closedir(d); efp("[shim] dumper hilos=%d\n", n);
    const char *only = getenv("DUMPTHR");  /* DUMPTHR=subcadena: solo los hilos cuyo nombre la contiene (p. ej. Appframework,UX) */
    for (int i = 0; i < n; i++) { char fn[64], nm[32] = ""; snprintf(fn, sizeof fn, "/proc/self/task/%d/comm", tids[i]); FILE *f = fopen(fn, "r"); if (f) { if (!fgets(nm, sizeof nm, f)) nm[0] = 0; fclose(f); } nm[strcspn(nm, "\n")] = 0; efp("[shim] HILO %d %s\n", tids[i], nm); }
    for (int i = 0; i < n; i++) {
        if (only) { char fn[64], nm[32] = ""; snprintf(fn, sizeof fn, "/proc/self/task/%d/comm", tids[i]); FILE *f = fopen(fn, "r"); if (f) { if (!fgets(nm, sizeof nm, f)) nm[0] = 0; fclose(f); } { char *l = strdup(only), *sv2 = 0; int ok = 0; for (char *t = strtok_r(l, ",", &sv2); t; t = strtok_r(0, ",", &sv2)) if (strstr(nm, t)) ok = 1; free(l); if (!ok) continue; } }
        syscall(SYS_tgkill, getpid(), tids[i], SIGUSR1); sleep(1);
    }
    return 0;
}

/* IMDB_TRACE=1: registra las consultas de im.elf a libIMDB (tabla de etapas) para ver qué entradas/destino elige */
typedef unsigned (*imdb_fn)(unsigned, unsigned, unsigned, unsigned);
static unsigned imdb_call(const char *nm, unsigned a, unsigned b, unsigned c, unsigned d) {
    imdb_fn f = (imdb_fn)dlsym(RTLD_NEXT, nm); unsigned r = f ? f(a, b, c, d) : 0;
    if (getenv("IMDB_TRACE")) {
        char sa[48] = ""; if (a > 0x10000 && a < 0xbf000000u) snprintf(sa, sizeof sa, " \"%.40s\"", (const char *)a);
        efp("[shim] %s(%#x%s, %#x) -> %#x\n", nm, a, sa, b, r);
    }
    return r;
}
unsigned IMDB_find_target_bit(unsigned a, unsigned b, unsigned c, unsigned d) { return imdb_call("IMDB_find_target_bit", a, b, c, d); }
unsigned IMDB_find_entry(unsigned a, unsigned b, unsigned c, unsigned d) { return imdb_call("IMDB_find_entry", a, b, c, d); }
unsigned IMDB_get_entries(unsigned a, unsigned b, unsigned c, unsigned d) { return imdb_call("IMDB_get_entries", a, b, c, d); }
/* INJECT="seg:qid:w0,w1,..;seg:qid:.." (todo en hex; sin strtoul: la glibc 2.11 no tiene __isoc23_*): a los seg s entrega un mensaje a la cola síncrona con callback, como haría av-cam */
/* OPENVIEWARG=n (hex): segundo argumento de openView para view/STLREC en el ARRANQUE (la cámara pasa el modo de grabación de getRecViewFromDial; con 0 setInitForRec recibe int=0, §5.31). En el arranque el dial aún no tiene estado (OPENVIEWAT=40 s, el toActive lo informa ≈ 118 s), así que aquí sigue siendo un valor medido.
 * OPENVIEWDIAL=1: en caliente («O view/STLREC» sin argumento, tras girar el dial) ese modo lo da el firmware,
 *   CmnViewBigModelUtil::getRecViewFromDial() (viewUnified2+0x19f004), que lo obtiene del estado del dial (0x15070050) con
 *   InputService::getInputEventStatus (libObj+0x114104) — la misma consulta que hace la vista al abrirse en la cámara (G22-DIAL-FN).
 * OPENVIEW="Vista[,Vista…]" OPENVIEWAT=s: llama a viewManagerIf::openView(nombre, 0) de libObj desde un hilo propio (abrir la vista raíz sin el evento de arranque de av-cam) */
static void *lobj_h;
/* base de la biblioteca `nombre` según /proc/self/maps (0 si no está mapeada) */
static unsigned long lib_base(const char *nombre) {
    char ln[400]; unsigned long b = 0; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, nombre)) { b = hexv(ln, 0); break; }
    if (m) fclose(m); return b;
}
/* modo de grabación que da el firmware para la posición actual del dial (lo consulta la vista al abrirse en la cámara).
 * CmnViewBigModelUtil vive en viewUnified2.so (el handle de lobj_h es libObj), así que se resuelve por símbolo global y, si no,
 * por dirección: getInstance +0x19ba28 y getRecViewFromDial +0x19f004 (fw 3.21, VA == desplazamiento en el fichero). */
static int modo_del_dial(void) {
    void *(*inst)(void) = dlsym(RTLD_DEFAULT, "_ZN19CmnViewBigModelUtil11getInstanceEv");
    int (*grv)(void *) = dlsym(RTLD_DEFAULT, "_ZN19CmnViewBigModelUtil18getRecViewFromDialEv");
    if (!inst || !grv) {
        unsigned long b = lib_base("viewUnified2.so");
        if (!b) { LOG("OPENVIEWDIAL: viewUnified2.so no está mapeada"); return -1; }
        inst = (void *(*)(void))(b + 0x19ba28 + 1); grv = (int (*)(void *))(b + 0x19f004 + 1);
    }
    int m = grv(inst()); LOG("OPENVIEWDIAL getRecViewFromDial() = %d", m); return m;
}
/* OPENVIEWNATIVE=1: el callback de ViewRootPowerSw elige la pareja vista/argumento, sin duplicar su tabla en el anfitrión. */
static int vista_nativa_del_dial(const char **vista, int *modo) {
    unsigned long b = lib_base("viewUnified2.so");
    if (!b) { LOG("OPENVIEWNATIVE: viewUnified2.so no está mapeada"); return 0; }
    if (memcmp((void *)(b + 0x1732ec), "\xf0\xb5\x85\xb0\x00\xaf\x06\x46", 8) ||
        memcmp((void *)(b + 0x173338), "\x70\x68\x79\x68\x4d\xf0\x6c\xfe", 8) ||
        memcmp((void *)(b + 0x1c1018), "\x80\xb5\x00\xaf\x80\xbd", 6)) {
        LOG("OPENVIEWNATIVE: ABI del selector 3.21 distinta; se conserva la apertura anterior"); return 0;
    }
    struct { void *vtable, *vista; } contexto = {0, 0};
    struct { const char *vista; int modo; } elegido = {0, 0};
    /* El único uso de contexto.vista es la llamada al no-op 0x1c1018, verificado arriba y ejecutado en el test del firmware. */
    int (*selecciona)(void *, void *) = (int (*)(void *, void *))(b + 0x1732ec + 1);
    if (!selecciona(&contexto, &elegido) || !elegido.vista) return 0;
    *vista = elegido.vista; *modo = elegido.modo;
    LOG("OPENVIEWNATIVE selector ViewRootPowerSw -> %s %#x", *vista, *modo); return 1;
}
/* modo para la apertura EN CALIENTE de la vista de grabación: del firmware si OPENVIEWDIAL está puesto («O view/STLREC» sin argumento) */
static int modo_caliente(const char *vista) {
    if (strcmp(vista, "view/STLREC") || !getenv("OPENVIEWDIAL")) return 0;
    return modo_del_dial();
}
/* MENU: con la vista de disparo ausente nadie abre el menú al pulsar MENU (en la cámara DefRootView::ActionOpenSettingMenu pide «@V00E» = BASE_MENU 0x0E → SETTINGMENUX 0x7C).
 * Se sigue por las trazas de la UI si hay menú abierto (Vn/Vd de 07C o 039); con el menú cerrado la pulsación de MENU abre «@V00E» en vez de ir a la cola de teclas. */
static volatile int menu_open;
static void menu_track(const char *t) {
    const char *p = strstr(t, " Vn "); if (!p) p = strstr(t, " Vd "); if (!p) return;
    if (strncmp(p + 4, "07C_", 4) && strncmp(p + 4, "039_", 4)) return;
    menu_open = p[2] == 'n';
}

/* CALMA=s (CALMA0=s para la primera espera, OPENVIEWAT): las esperas fijas del arranque terminan cuando el registro de etapas (LOG de 0x8f013a) lleva s segundos
 * callado, con el plazo fijo como tope; sin la variable, el plazo fijo (anterior). Medido: cada evento de arranque deja de registrar en ≤ 1 s salvo el primero, que
 * conserva su plazo fijo: ObjCamera envía 0x40ec a av-cam ≈ 10 s después con silencios de > 4 s en el registro, y adelantar los siguientes eventos quitaba el 2.º 0x40ec. */
static void espera_calma(unsigned max_s, const char *var) {  /* var = NULL: siempre el plazo fijo */
    const char *e = var ? getenv(var) : 0; int q = e ? num(e) : 0;
    if (q <= 0) { sleep(max_s); return; }
    double t0 = wl_ts(); while (!calma_lista(wl_ts(), t0, log_ultimo, q, max_s)) usleep(100000);
    efp("[shim] CALMA %.1f s de %u\n", wl_ts() - t0, max_s);
}
/* USBPC=<0..4> (por omisión apagado; 0 = apagado): «conectarse a un PC». Sintetiza el ajuste de Backup 0x107001f (el byte
 * que elige la vista USB) y ejecuta la acción del árbol raíz que lo lee, por la MISMA ruta medida en el firmware 3.21:
 *   registro:  el Initialize del árbol raíz (viewUnified2+0x176ed6) llama addAction(3, new ActionOpenUSB): `movs r2,#3`
 *              en +0x176efc → fábrica +0x176aee (new(8) + ctor +0x176794, que instala la vtable +0x4510e8 de
 *              N11DefRootView13ActionOpenUSBE, y `b.w` al addAction@plt +0xe5f44);
 *   ejecución: FirstViewExec::Exec (+0x176589) hace execAction(3) en +0x1765b4; el trámite de libObj+0xeabd0 llama a la
 *              ranura +0x8 de la acción (vtable[+8] = +0x172cad), que lee el Backup (literal en +0x172ca8) y abre la vista
 *              correspondiente: tbb en +0x172cc0 → 1=view/USBAUTO 2=view/USBMASSSTORAGE 3=view/USBMTP 4=view/USBREMOTEPC.
 * NO se usa DispatchEvent: su argumento es ViewBase::GetEventId() (+0x17e02e: valor de ejecución, no un id fijo) y la
 * implementación del árbol (+0x176550) solo distingue los ids 2 y 4; el 3 cae en el camino por omisión (+0x17657c) y no
 * ejecuta la acción.
 *
 * Política de concurrencia (C2): el ejecutor de acciones recorre el mapa del árbol, que es del hilo de la UI, así que NO
 * se llama desde el hilo del shim. El hilo sólo arma `usbpc_pend`; `issue_cmd()` lo consume y llama a `usbpc_hazlo()`, y
 * éste exige además estar en el MISMO hilo que registró el árbol (`usbpc_tid`, el dueño del mapa): si no, la marca se
 * queda pendiente para la siguiente orden de ese hilo. `espera_calma` es sólo una espera, no exclusión.
 * Vida de los punteros (C1): se revalidan en `usbpc_vivo()` (lectura legible + vptr 0x4515c8 del árbol y 0x4510e8 de la
 * acción) justo antes de resolver y llamar; una captura posterior reemplaza a la anterior (el árbol se puede reconstruir).
 * Orden (C0): el símbolo `execAction` se resuelve al ejecutar (en `usbpc_hazlo`, con libObj ya cargada, `RTLD_DEFAULT`),
 * nunca al crear el hilo: en el constructor el handle de libObj todavía no existe.
 * Fail-closed y desarme (C8): sin `viewUnified2` mapeada, sin el registro del id 3, sin `execAction` o con los punteros
 * ya inválidos se llama a `usbpc_desarma()`: apaga `usbpc_m` (así `bk_find` deja de sintetizar el Backup y el invitado no
 * ve un ajuste que nadie ejecuta) y lo registra. C3: el envoltorio de `addAction` no se puede desinstalar en caliente
 * (es una definición del .so), pero con `USBPC` apagado sólo reenvía a la implementación real, y si `nextsym` falla lo
 * dice en vez de tragarse el registro del firmware.
 * USBPCW=s (plazo para ver el registro, 120) y USBPCAT=s (espera antes de armar, 5). */
static void *volatile usbpc_lista, *volatile usbpc_accion;
static volatile int usbpc_pend;
static volatile long usbpc_tid;   /* hilo que registró el árbol: el mapa de acciones es suyo */
static pthread_mutex_t usbpc_pm = PTHREAD_MUTEX_INITIALIZER;
/* los punteros capturados siguen siendo los del registro: legibles y con las vtable medidas (C1) */
static int usbpc_vivo(void) {
    unsigned long base = lib_base("viewUnified2.so");
    void *lista = usbpc_lista, *accion = usbpc_accion;
    if (!base || !lista || !accion) return 0;
    if (!readable(lista) || *(unsigned long *)lista != base + 0x4515c8) return 0;    /* vtable de 13FirstViewExec */
    if (!readable(accion) || *(unsigned long *)accion != base + 0x4510e8) return 0;  /* vtable de ActionOpenUSB */
    return 1;
}
/* se apaga solo: deja de sintetizar el Backup (bk_find) y no vuelve a intentar ejecutar nada */
static void usbpc_desarma(const char *por) {
    usbpc_m = 0; usbpc_pend = 0; usbpc_lista = usbpc_accion = 0;
    efp("[shim] USBPC: desarmado (%s): el Backup 0x107001f vuelve al de la tabla y no se emite nada\n", por);
}
static void usbpc_captura(void *lista, void *accion) {
    unsigned long base = lib_base("viewUnified2.so"), vptr = 0;
    if (!base) { usbpc_desarma("viewUnified2.so no está mapeada"); return; }
    if (accion && readable(accion)) vptr = *(unsigned long *)accion;
    if (vptr != base + 0x4510e8) { usbpc_desarma("addAction(id=3) con otra vtable: ABI no verificada"); return; }
    usbpc_lista = lista; usbpc_accion = accion; usbpc_tid = syscall(224);   /* la última captura manda: el árbol se puede reconstruir */
    LOG("USBPC %d: capturada ActionOpenUSB (vptr %#lx, %p) en la lista %p, id 3", usbpc_m, vptr, accion, lista);
}
/* el registro del árbol pasa por aquí: se reenvía tal cual y, si es el id 3 de ActionOpenUSB, se guardan lista y acción */
void _ZN11DefRootView21ActionCheckerListBase9addActionEiPNS_10ActionBaseE(void *lista, int id, void *accion) {
    static void (*real)(void *, int, void *);
    if (!real) real = nextsym("_ZN11DefRootView21ActionCheckerListBase9addActionEiPNS_10ActionBaseE");
    if (!real) { static int una; if (!una++) efp("[shim] addAction: nextsym no encuentra la implementación real: se pierde el registro de acciones del firmware\n"); return; }
    real(lista, id, accion);
    if (usbpc_m && id == 3 && accion) usbpc_captura(lista, accion);
}
/* arma la marca cuando el árbol ya está registrado; la ejecución la hace el hilo de la UI (ver usbpc_hazlo) */
static void *usbpc_hilo(void *a) {
    (void)a;
    unsigned w = getenv("USBPCW") ? (unsigned)num(getenv("USBPCW")) : 120;
    for (unsigned k = 0; !usbpc_lista && k < w * 10; k++) usleep(100000);
    if (!usbpc_lista) { usbpc_desarma("no se vio el registro de ActionOpenUSB (addAction id 3)"); return 0; }
    espera_calma(getenv("USBPCAT") ? (unsigned)num(getenv("USBPCAT")) : 5, "CALMA");
    if (!usbpc_vivo()) { usbpc_desarma("la lista o la acción ya no son las del registro"); return 0; }
    pthread_mutex_lock(&usbpc_pm); usbpc_pend = 1; pthread_mutex_unlock(&usbpc_pm);
    LOG("USBPC %d: pendiente: execAction(3) sale con la próxima orden de la UI (hilo de la UI, como «Z»)", usbpc_m);
    return 0;
}
/* lo llama issue_cmd() en el hilo de la UI: aquí se resuelve el símbolo (C0), se revalida (C1) y se ejecuta (C2) */
static void usbpc_hazlo(void) {
    if (!usbpc_m) return;
    void *lista = usbpc_lista;
    if (usbpc_tid && syscall(224) != usbpc_tid) {   /* no es el hilo dueño del mapa: se queda pendiente, sin llamar */
        static int avisado; pthread_mutex_lock(&usbpc_pm); usbpc_pend = 1; pthread_mutex_unlock(&usbpc_pm);
        if (!avisado++) efp("[shim] USBPC: esta orden viene de otro hilo (%ld, el árbol es del %ld): sigue pendiente\n", (long)syscall(224), usbpc_tid);
        return;
    }
    int (*ex)(void *, int) = (int (*)(void *, int))dlsym(RTLD_DEFAULT, "_ZN11DefRootView21ActionCheckerListBase10execActionEi");
    if (!ex && lobj_h) ex = (int (*)(void *, int))dlsym(lobj_h, "_ZN11DefRootView21ActionCheckerListBase10execActionEi");
    if (!ex) { usbpc_desarma("sin ActionCheckerListBase::execAction"); return; }
    if (!usbpc_vivo()) { usbpc_desarma("la lista o la acción ya no son las del registro"); return; }
    int r = ex(lista, 3);
    LOG("USBPC %d: execAction(3) en %p -> %d (la acción lee el Backup 0x107001f = %d)", usbpc_m, lista, r, usbpc_m);
}
static void usbpc_init(void) {
    const char *e = getenv("USBPC");
    usbpc_m = e ? (int)hexv(e, 0) : 0;
    if (usbpc_m < 1 || usbpc_m > 4) { if (usbpc_m) LOG("USBPC=%s fuera de 1..4: apagado", e ? e : ""); usbpc_m = 0; return; }
    pthread_t th; pthread_create(&th, 0, usbpc_hilo, 0); pthread_detach(th);
    LOG("USBPC %d: Backup 0x107001f sintetizado; esperando el registro de la acción (id 3)", usbpc_m);
}
/* PREACQST=i,j,… o «A i» en caliente: ModelManager::acquireStatus(i) (índice de estado; libObj+0x7eb0a2) */
/* PRECREATE=modelo o «M modelo» en caliente: publica el evento «solicitar modelo» (libObj+0x7eb9e8: mm, {?,?,id}) para que Appframework cree el modelo (p. ej. @M00F = ModelStillRec, el que atiende los ajustes de disparo) */
static void acquire_status(int i) {
    void **pvm = dlsym(lobj_h, "pViewManager"); unsigned char *base = (unsigned char *)dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci") - 0x1251fd;
    if (pvm && *pvm) { void *mm = *(void **)((char *)*pvm + 0x18); int (*aq)(void *, int) = (int (*)(void *, int))(base + 0x7eb0a2 + 1); int rr = aq(mm, i); efp("[shim] PREACQST acquireStatus(%d) -> %d\n", i, rr); }
}
static void model_create(const char *nm) {
    int (*ov)(const char *, int) = dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci"); unsigned char *base = (unsigned char *)ov - 0x1251fd; void **pvm = dlsym(lobj_h, "pViewManager");
    unsigned (*idget)(const char *) = dlsym(lobj_h, "_ZN11IdGenerator3GetEPKc");
    if (pvm && *pvm && idget) {
        void *mm = *(void **)((char *)*pvm + 0x18); unsigned fake[4] = { 0, 0, idget(nm), 0 };
        int (*rq)(void *, void *) = (int (*)(void *, void *))(base + 0x7eb9e8 + 1);
        efp("[shim] PRECREATE mm=%p id=%#x\n", mm, fake[2]); int rr = rq(mm, fake); efp("[shim] PRECREATE -> %d\n", rr); sleep(3);
    } else efp("[shim] PRECREATE: sin pViewManager/IdGenerator\n");
}
/* STARTEV=id,id,… (o «S id[:modelo[:clave]],…» en caliente): construye Event(id,2,0) como en libObj+0x7f25f0 y lo publica con ModelManager::pushEvent (p. ej. 11004002=Tc, 11004012=Ts, 11004013=→estado 7) */
static void startev(const char *spec) {
        void **pvm = dlsym(lobj_h, "pViewManager");
        void (*ector)(void *, unsigned long, unsigned char, unsigned char) = dlsym(RTLD_DEFAULT, "_ZN5EventC1Emhh");
        int (*push)(void *, void *) = dlsym(RTLD_DEFAULT, "_ZN12ModelManager9pushEventEP5Event");
        for (int k = 0; pvm && !*pvm && k < 600; k++) usleep(100000);
        if (pvm && *pvm && ector && push) {
            void *mm = *(void **)((char *)*pvm + 0x18); unsigned char *base = (unsigned char *)dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci") - 0x1251fd;
            for (const char *e = spec; e && *e; ) { unsigned long id = hexv(e, &e); void *ev = calloc(1, 0x10);  /* Event ocupa 0x10 (operator new(0x10) en el original); lo posee el ModelManager */
                ector(ev, id, 2, 0);
                while (*e == ':' || *e == ';') { int mid = (int)hexv(e + 1, &e); unsigned long pk = 0x18; if (*e == ':') pk = hexv(e + 1, &e);  /* id:valor[:clave][;valor:clave…] */ void *pr = calloc(1, 0x10); ((void (*)(void *, int))(base + 0xf0fb0 + 1))(pr, mid);  /* STARTEV=id:modelo → parámetro 0x18 = Param<int>(modelo), como 0x7f2618 */
                    void (*addp)(void *, unsigned long, void *) = dlsym(RTLD_DEFAULT, "_ZN5Event12addParameterEmP9ParamBase"); if (addp) addp(ev, pk, pr); }
                int rr = push(mm, ev); efp("[shim] STARTEV %#lx -> %d\n", id, rr); { static int nev; espera_calma(getenv("STARTGAP") ? (unsigned)hexv(getenv("STARTGAP"), 0) : 2, nev++ ? "CALMA" : 0); } while (*e && *e != ',') e++; while (*e == ',') e++; }  /* avanza siempre: hexv no acepta mayúsculas */
        } else efp("[shim] STARTEV: faltan pViewManager/Event::Event/ModelManager::pushEvent\n");
}
static void *openviewer(void *a) {
    (void)a; espera_calma((unsigned)num(getenv("OPENVIEWAT") ? getenv("OPENVIEWAT") : "40"), "CALMA0");
    int (*ov)(const char *, int) = 0; void **pv = 0;
    for (int k = 0; k < 3000; k++) {
        void *h = __atomic_load_n(&lobj_h, __ATOMIC_ACQUIRE);
        if (h) {
            ov = dlsym(h, "_ZN13viewManagerIf8openViewEPKci"); pv = dlsym(h, "pViewManager");
            if (ov && pv && *pv && *(void **)((char *)*pv + 0x18) &&
                (!(getenv("STARTEV") || getenv("POSTROOTEV")) || (dlsym(RTLD_DEFAULT, "_ZN5EventC1Emhh") &&
                 dlsym(RTLD_DEFAULT, "_ZN12ModelManager9pushEventEP5Event")))) break;
        }
        ov = 0; usleep(100000);
    }
    if (!ov) { efp("[shim] OPENVIEW: gestor o eventos no disponibles\n"); return 0; }
    if (getenv("PREACQ") && lobj_h) {  /* PREACQ=modelo: pide un «execute» al modelo antes de abrir vistas (¿fuerza su creación?) */
        int (*rq)(const char *, unsigned long, void *) = dlsym(lobj_h, "_ZN13viewManagerIf19requestModelExecuteEPKcmP9ParamList");
        void (*ctor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListC1Ev"); static char lb[512];
        if (rq && ctor) { ctor(lb); int rr = rq(getenv("PREACQ"), 0, lb); efp("[shim] PREACQ %s -> %d\n", getenv("PREACQ"), rr); sleep(3); }
    }
    if (getenv("PREACQST") && lobj_h) {  /* PREACQST=i,j,…: llama a ModelManager::acquireStatus(i) (índice de estado) antes de abrir vistas */
        for (const char *e = getenv("PREACQST"); e && *e; ) { int i = (int)hexv(e, &e); acquire_status(i); sleep(2); while (*e == ',') e++; }
    }
    if (getenv("PRECREATE") && lobj_h) model_create(getenv("PRECREATE"));
    if (getenv("STARTEV") && lobj_h) startev(getenv("STARTEV"));
    char *spec = strdup(getenv("OPENVIEW")), *sv = 0;
    for (char *it = strtok_r(spec, ",", &sv); it; it = strtok_r(0, ",", &sv)) { efp("[shim] OPENVIEW %s ...\n", it); int r = ov(it, !strcmp(it, "view/STLREC") && getenv("OPENVIEWARG") ? (int)hexv(getenv("OPENVIEWARG"), 0) : 0); efp("[shim] OPENVIEW %s -> %d\n", it, r); if (getenv("POSTROOTEV") && !strcmp(it, "view/ROOT")) { espera_calma(8, "CALMA"); startev(getenv("POSTROOTEV")); }  /* POSTROOTEV: tras abrir view/ROOT (su @T100 termina antes) la vista raíz pide @T0E3 (viewUnified2+0x16c58c) */ espera_calma(getenv("OPENVIEWGAP") ? (unsigned)hexv(getenv("OPENVIEWGAP"), 0) : 2, "CALMA"); }
    return 0;
}
/* SKIPSUS=lib@off,… (WBI): antes de sus_all_i convierte esas funciones Thumb en «movs r0,#0; bx lr».
 * shortcut: CEC_sus/HDMI_sus (hilos de dispositivos no modelados) no afectan al WBI ni al umount; mejorar modelando /dev/cec y /dev/hdmi. */
static void skip_sus(void) {
    for (const char *e = getenv("SKIPSUS"); e && *e; ) {
        char lib[64]; int n = 0; while (*e && *e != '@' && n < 63) lib[n++] = *e++; lib[n] = 0; if (*e == '@') e++;
        unsigned long off = hexv(e, &e); while (*e == ',') e++;
        char ln[256]; unsigned long base = 0; FILE *m = fopen("/proc/self/maps", "r");
        while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, lib)) { base = hexv(ln, 0); break; }
        if (m) fclose(m);
        if (!base) { LOG("SKIPSUS: %s no hallada", lib); continue; }
        unsigned char *p = (unsigned char *)(base + off); mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
        p[0] = 0; p[1] = 0x20; p[2] = 0x70; p[3] = 0x47; __builtin___clear_cache((char *)p, (char *)p + 4); LOG("SKIPSUS %s+%#lx parcheada", lib, off);
    }
}
/* WBICHAIN=factor_hex (WBI): hace de upm.ko; cada fase espera al final de la anterior en el registro de im.elf, sin tiempos fijos.
 * Orden de la cámara: 0x920143 (OFF, w1=factor) → inact_all → 0x92014B → sus_all_i → 0x92014D → sus_all_u → 0x92014F (im.elf escribe warm|mem). 0x92014E lo consume upm, no im.elf. */
static void *wbichain(void *a) {
    (void)a; unsigned f = (unsigned)hexv(getenv("WBICHAIN"), 0); unsigned sq = 0x94016a;
    sleep(num(getenv("WBIAT") ? getenv("WBIAT") : "60"));
    struct { unsigned c, w1; volatile int *wait; } st[] = { {0x920143, f, &ev_inact}, {0x92014b, 0, &ev_susi}, {0x92014d, 0, &ev_susu}, {0x92014f, 0, 0} };
    for (int i = 0; i < 4; i++) {
        unsigned *m = calloc(64, 4); m[0] = st[i].c; m[1] = st[i].w1;
        if (st[i].c == 0x92014b) { sus_phase = 1; skip_sus(); }
        int ok = cb_deliver(sq, m); LOG("WBICHAIN %#x w1=%#x -> %s", st[i].c, st[i].w1, ok ? "callback" : "SIN CALLBACK");
        if (st[i].wait) { for (int k = 0; k < 6000 && !*st[i].wait; k++) usleep(100000); if (!*st[i].wait) { LOG("WBICHAIN: la fase %#x no terminó en 600 s", st[i].c); return 0; } }
    }
    return 0;
}
static void *injector(void *a) {
    char *spec = strdup(getenv("INJECT")), *sp1 = 0; (void)a; unsigned long t0 = 0;
    for (char *it = strtok_r(spec, ";/", &sp1); it; it = strtok_r(0, ";/", &sp1)) {
        const char *e; unsigned long at = hexv(it, &e); unsigned q = hexv(e + 1, &e);
        unsigned *m = calloc(64, 4); int n = 0;
        while (*e == ':' || *e == ',') { m[n++] = hexv(e + 1, &e); if (n >= 60) break; }
        if (at > t0) { sleep(at - t0); t0 = at; }
        if (m[0] == 0x92014b) { sus_phase = 1; skip_sus(); }  /* a partir de aquí los *_sus esperan la salida de sus hilos */
        int ok = cb_deliver(q, m); const char *how = "callback";
        if (!ok && is_dynq(q)) { if (q == 0x7a0020) mbx_post_raw(q, m); else mbx_post(q, m, 0); ok = 1; how = "buzón"; }  /* cola que un hilo lee con rcv_msg; 0x7a0020 (driver de entrada: {clave, 0, valor, 0, índice físico}) sin tocar w0 (§5.18w) */
        efp("[shim] INJECT q=%#x w0=%#x -> %s\n", q, m[0], ok ? how : "SIN CALLBACK NI BUZÓN");
    }
    return 0;
}
/* SEMSIG: semáforos que en la cámara señala otro procesador (av-cam) y aquí nadie; se dejan señalados al arrancar.
   0x83037a: el main de im.elf (antes de crear el hilo de aplicación appFw.so → UI) y luego el hilo Appframework esperan en él; se señala 4 veces. Lista hex separada por comas; vacío = ninguno. */
static void live_init(void);
static void *playviewer(void *a);   /* PLAYVIEW */
static void keyq_init(void) {  /* KEYQ=qid_hex[,…]: colas del kernel que un hilo de usuario lee con rcv_msg: se les da buzón (para INJECT) */
    for (const char *s = getenv("SYNCMBX"); s && *s; ) { const char *n; unsigned v = hexv(s, &n); if (n == s) break; dynq_add(v); s = *n == ',' ? n + 1 : n; }  /* el hilo lector ya espera en rcv_msg al arrancar: el buzón debe existir desde el principio */
    const char *p = getenv("KEYQ"); while (p && *p) { const char *q; unsigned id = hexv(p, &q); if (q == p) break; dynq_add(id); p = *q == ',' ? q + 1 : q; }
}
static void presignal(void) {
    const char *e = getenv("SEMSIG"), *p = e ? e : "83037a,83037a,83037a,83037a";
    while (*p) { const char *q; unsigned id = hexv(p, &q); if (q == p) break; sem_sig(id); p = *q == ',' ? q + 1 : q; }
}
__attribute__((constructor)) static void shim_init(void) { for (unsigned i = 0; i < sizeof nx_names / sizeof *nx_names; i++) nx_ptr[i] = dlsym(RTLD_NEXT, nx_names[i]); if (getenv("CPUWATCH")) { pthread_t tw; pthread_create(&tw, 0, cpu_watch, 0); } presignal(); keyq_init(); live_init(); if (getenv("INJECT")) { pthread_t th; pthread_create(&th, 0, injector, 0); } if (getenv("WBICHAIN")) { pthread_t th; pthread_create(&th, 0, wbichain, 0); } if (getenv("OPENVIEW")) { pthread_t th; pthread_create(&th, 0, openviewer, 0); } if (getenv("PLAYVIEW")) { pthread_t th; pthread_create(&th, 0, playviewer, 0); } if (getenv("USBPC")) usbpc_init(); if (getenv("DUMPAT")) { pthread_t th; pthread_create(&th, 0, dumper, 0); } struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_usr1; sa.sa_flags = SA_SIGINFO; sigaction(SIGUSR1, &sa, 0);
    if (getenv("ALTSTK")) { stack_t ss; ss.ss_size = 65536; ss.ss_sp = malloc(ss.ss_size); ss.ss_flags = 0; if (ss.ss_sp) sigaltstack(&ss, 0); }
    sa.sa_flags = SA_SIGINFO | (getenv("ALTSTK") ? SA_ONSTACK : 0) | ((getenv("NULLMWF") || getenv("TABLE0")) ? 0 : SA_RESETHAND); sigaction(SIGSEGV, &sa, 0);  /* con NULLMWF el manejador sobrevive a las recuperaciones (antes SA_RESETHAND lo quitaba y el siguiente SEGV mataba im.elf: EXIT=139); on_usr1 lo restablece solo si el fallo no es recuperable */ sigaction(SIGBUS, &sa, 0); sigaction(SIGILL, &sa, 0); sigaction(SIGABRT, &sa, 0); }  /* un fallo imprime la pila y se reintenta por defecto (core) */

/* Experimento (SKIPFN=717830,...): sustituye esas funciones Thumb de libObj por «movs r0,#0; bx lr» (devuelven éxito sin hacer nada). */
static unsigned long hexv(const char *s, const char **end) { unsigned long v = 0; for (;; s++) { int c = *s; if (c >= '0' && c <= '9') c -= '0'; else if (c >= 'a' && c <= 'f') c -= 'a' - 10; else break; v = v * 16 + c; } if (end) *end = s; return v; }
/* EFCS (docs/gui/g22-respuesta-efcs-objcamera.md): la orden 0x75fa no llega a ObjCamera en el arnés (ni su caso 0xad76f2 ni la secuencia 0x95a308
   se ejecutan), así que no hay CMP 0x75fb / EVT 0x85a6. efcs_pc: UDF de un disparo en ModelStillRec tras crear el envoltorio +0x534 (r4 = modelo);
   carga las ranuras SET/ACT (+0x20/+0x24 de la propiedad FRONT_E_SHUTTER_MODE, [modelo+0x428]) desde Backup 0x107086e. efcs_ra: llamante de la orden. */
static unsigned long efcs_ra, efcs_pc; static unsigned short efcs_orig;
static int lrm_arranque_hecho = 0;
static void lrm_arranque(void);  /* desbloquea ExcMgr del modo LRM 0x60 al arranque */
static unsigned long gpu_pc;  /* libObj+0x6c4c46: «str r1,[r3,r0]» de rm_reg_write (off=r0, valor=r1, base=r3); se sustituye por UDF para ver cada escritura */
/* GPUEMU: timbres (0x1804) y lista de cada uno */
/* Experimento (TRACEFN=716800,6cd1e0,...): traza de una sola vez (UDF + restauración) de la entrada de esas funciones de libObj: r0-r3 y lr. */
static struct { unsigned long pc, step; unsigned short orig, orig2; unsigned hits; } trc[32]; static int ntrc; static unsigned long trc_base; static volatile unsigned long app_sys;  /* app_sys: r0 de AppSystem::dispatch (libObj+0x7eed0c) en su primera traza */
static void gpu_exec(unsigned off, unsigned val);
/* OYD (G22-OYENTE): identifica a los oyentes del reparto multicast. La trampa vive en libObj+0x10e914 (`ldr r3,[r0]`,
 * la primera de las tres instrucciones que hacen `(*oyente)->vtable[8](oyente, Event*)`), y se EMULA en el manejador
 * para que la trampa sea repetible sin tocar la instrucción siguiente (TRACEREP parchea 0x10e916, que también ejecutan
 * otros hilos). Ver oyd_arm()/oyd_hit() más abajo. */
static unsigned long oyd_base; static unsigned oyd_n;
static unsigned long pv_base; static volatile unsigned pv_req, pv_seen, pv_n; static void *pv_sd;  /* PLAYVIEW */
static void oyd_hit(mcontext_t *c);
static void playview_hit(mcontext_t *c);   /* PLAYVIEW: createEvent de la tecla reproducido con sus funciones */
static void on_trace(int sig, siginfo_t *si, void *u) {
    mcontext_t *c = &((ucontext_t *)u)->uc_mcontext; unsigned long pc = c->arm_pc & ~1UL; int i;
    if (pv_base && pc == pv_base + 0x1106b8) { playview_hit(c); return; }   /* PLAYVIEW: se emula el `push` de createEvent */
    if (oyd_base && pc == oyd_base + 0x10e914) { oyd_hit(c); return; }  /* OYD: el oyente va en r0 y el evento en r1; se emula `ldr r3,[r0]` */
    if (efcs_pc && pc == efcs_pc) {  /* se restaura la instrucción y se reejecuta; solo valores 1/2 del registro (av-cam 0x2d9e7c acepta esos) */
        unsigned len = 0, *d = bk_find(0x107086e, &len), v = d && len ? *(unsigned char *)d : 0; unsigned *prop = *(unsigned **)(c->arm_r4 + 0x428);
        if ((v == 1 || v == 2) && prop) for (int k = 0; k < 2; k++) ((void (*)(void *, unsigned, unsigned))((void **)*(void **)prop)[5])(prop, k, v);  /* set (vtable+0x14, 0x41589e): ranura + palabra de estado */
        *(unsigned short *)pc = efcs_orig; __builtin___clear_cache((char *)pc, (char *)pc + 2); efcs_pc = 0;
        efp("[shim] EFCS: ModelStillRec %#lx, ranuras SET/ACT = %u (Backup 0x107086e)\n", c->arm_r4, v); return;
    }
    if (gpu_pc && pc == gpu_pc) {  /* rm_reg_write: se hace el almacenamiento y se salta la instrucción; 0x1804 = timbre de la GPU (GPUEMU) */
        if (c->arm_r0 >= 0x20000) {  /* fuera de la ventana mapeada (0x20000, ioctl 0x80048206): al grabar vídeo rm_reg_write llega a +0x95b00 y el almacenamiento caía aquí (SIGSEGV, G75 T32).
                                        shortcut: se descarta la escritura (registros sin emular, tamaño real de la ventana sin verificar); con 1 MiB el arranque fallaba */
            static unsigned nfuera; if (nfuera++ < 64) efp("[shim] GPUEMU: escritura fuera de la ventana off=%#lx val=%#lx (descartada)\n", c->arm_r0, c->arm_r1);
            c->arm_pc += 2; return;
        }
        *(volatile unsigned *)(c->arm_r3 + c->arm_r0) = c->arm_r1;
        if (c->arm_r0 == 0x1804) gpu_kick(c->arm_r1);
        gpu_exec(c->arm_r0, c->arm_r1);
        { static int nw; if (getenv("GPUTRACE") && gpu_live && nw++ < 3000) efp("[shim] REGW off=%#lx val=%#lx kicks=%u\n", c->arm_r0, c->arm_r1, gpu_kicks); }
        c->arm_pc += 2; return;
    }
    for (i = 0; i < ntrc; i++) if (trc[i].step && trc[i].step == pc) {  /* TRACEREP: paso hecho; se restaura la instrucción siguiente y se rearma la entrada */
        *(unsigned short *)pc = trc[i].orig2; trc[i].step = 0; *(unsigned short *)trc[i].pc = 0xde00;
        __builtin___clear_cache((char *)pc, (char *)pc + 2); __builtin___clear_cache((char *)trc[i].pc, (char *)trc[i].pc + 2); return;
    }
    for (i = 0; i < ntrc; i++) if (trc[i].pc == pc) {  /* efp, no LOG: fprintf en un manejador de señal puede bloquearse con el cerrojo de stderr de otro hilo */
        if (pc == trc_base + 0x7eed0c) app_sys = c->arm_r0;
        if (pc == trc_base + 0x81b0ec) { static unsigned rs[32]; unsigned t = c->arm_r1 & 31; rs[t]++;  /* T95: ReqRsrc (libObj+0x81b0ec) contada por tipo; solo se imprimen los tipos 20–23 (pin de captura) y la 1.ª de cada tipo */
            if (t >= 20 && t <= 23 || rs[t] == 1) efp("[shim] RSRC tipo=%u n=%u dueno=%lx lr=%lx\n", t, rs[t], c->arm_r2, c->arm_lr); }
        unsigned h = ++trc[i].hits, mx = getenv("TRACEMAX") ? (unsigned)hexv(getenv("TRACEMAX"), 0) : 4;
        int show = h <= mx || !(h & (h - 1));  /* TRACEREP: las mx primeras y luego en potencias de 2 */
        if (show) { Dl_info li = {0}; dladdr((void *)(c->arm_lr & ~1UL), &li);  /* llamante como biblioteca+desplazamiento: identifica la vista que llama */
            efp("[shim] TRACE %lx n=%u r0=%lx r1=%lx r2=%lx r3=%lx lr=%lx (%s+%#lx)\n", pc - trc_base, h, c->arm_r0, c->arm_r1, c->arm_r2, c->arm_r3, c->arm_lr, li.dli_fname ? strrchr(li.dli_fname, '/') ? strrchr(li.dli_fname, '/') + 1 : li.dli_fname : "?", li.dli_fname ? (unsigned long)(c->arm_lr & ~1UL) - (unsigned long)li.dli_fbase : 0); }
        if (show) {
        for (const char *e = getenv("TRACEPEEK"); e && *e; ) { unsigned long a = hexv(e, &e); efp("[shim]   PEEK %lx = %08x\n", a, *(unsigned *)(trc_base + a)); while (*e == ',') e++; }
        { const char *e = getenv("TRACEDEREF");  /* «reg:off:palabras» (hex): vuelca palabras en *(reg+off), p. ej. 4:24:90 = tabla de teclas de InfraInput; con «d» delante («d0:a0:20») vuelca desde reg+off sin desreferenciar */
          if (e && *e) { int dr = *e == 'd'; e += dr; unsigned long rg = hexv(e, &e), off = hexv(e + 1, &e), n = hexv(e + 1, 0), *rv = &c->arm_r0; unsigned *q = dr ? (unsigned *)(rv[rg] + off) : (unsigned *)*(unsigned long *)(rv[rg] + off);
            for (unsigned long k = 0; k < n && q; k += 9) efp("[shim]   DEREF %p+%lx: %08x %08x %08x %08x %08x %08x %08x %08x %08x\n", q, k * 4, q[k], q[k+1], q[k+2], q[k+3], q[k+4], q[k+5], q[k+6], q[k+7], q[k+8]); } } }
        *(unsigned short *)pc = trc[i].orig; __builtin___clear_cache((char *)pc, (char *)pc + 2);
        if (getenv("TRACEREP")) {  /* TRACEREP=1: trampa repetible; UDF temporal en la instrucción siguiente (solo válido si la trazada no salta: entradas de función).
                                      shortcut: otro hilo que pase por la entrada mientras está desarmada no se cuenta; si hace falta exactitud, usar un contador en el código */
            unsigned long nx = pc + (((trc[i].orig >> 11) >= 0x1d) ? 4 : 2); trc[i].step = nx; trc[i].orig2 = *(unsigned short *)nx; *(unsigned short *)nx = 0xde00; __builtin___clear_cache((char *)nx, (char *)nx + 2); }
        return;
    }
    signal(SIGILL, SIG_DFL);
}
static int trc_lib_done; static const char *trc_env = "TRACEFN";  /* TRACELIB=lib: TRACEFN2 = entradas relativas a esa biblioteca (p. ej. cmn_view_processDataMgr.so; cubre llamadas virtuales que SETHOOK no ve) */
static void trace_fns(unsigned long base) {
    trc_base = base;
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_trace; sa.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGILL, &sa, 0);
    for (const char *e = getenv(trc_env); e && *e && ntrc < 32; ) {
        unsigned long a = hexv(e, &e), pc = base + a; unsigned short *p = (unsigned short *)pc;
        mprotect((void *)(pc & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
        if (*p == 0xde00) { while (*e == ',') e++; continue; }  /* ya armada (rearmado en caliente): no guardar el UDF como original */
        trc[ntrc].pc = pc; trc[ntrc++].orig = *p; *p = 0xde00; __builtin___clear_cache((char *)p, (char *)p + 2);
        while (*e == ',') e++;
    }
}
/* Experimento (WATCH=dir): hilo que sondea cada ms la palabra libObj+dir y registra sus cambios. */
static unsigned long watch_addr;
static void *watcher(void *a) { volatile unsigned *p = (unsigned *)watch_addr; unsigned old = *p; LOG("WATCH inicio %p = %08x", (void *)p, old); for (;;) { unsigned v = *p; if (v != old) { LOG("WATCH %p %08x -> %08x", (void *)p, old, v); old = v; } usleep(1000); } return 0; }
/* NULLMWF=1: libMWF+0x2f694 (MonCtrl: lee [this+4]) cae con this = NULL cuando un objeto de ObjCntMgr/ObjMedia no tiene MonCtrl (libObj+0x81b124 pasa [this+0x104] = NULL); en la cámara el objeto lo tiene.
 * shortcut: la función devuelve 0 (traza desactivada) con this NULL; mejorar al crear el MonCtrl que falta. Se reescriben sus 8 primeros bytes con un salto a un trampolín que primero comprueba r0. */
static void mwf_nullsafe(void) {
    if (!getenv("NULLMWF")) return;
    void *sym = dlsym(RTLD_DEFAULT, "_ZN3MWF6ObjMsgC1Ev"); Dl_info di; if (!sym || !dladdr(sym, &di)) { LOG("NULLMWF: libMWF no encontrada"); return; }
    unsigned char *base = di.dli_fbase, *fn = base + 0x2f694;
    unsigned char *tr = mmap(0, 4096, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); if (tr == MAP_FAILED) return;
    static const unsigned char code[] = { 0x28, 0xb1, 0x43, 0x68, 0xb0, 0xb5, 0x04, 0x46, 0x00, 0xaf, 0xdf, 0xf8, 0x08, 0xf0, 0x00, 0x20, 0x70, 0x47, 0x00, 0xbf };
    memcpy(tr, code, sizeof code); unsigned long ret = (unsigned long)(fn + 8) | 1; memcpy(tr + 0x14, &ret, 4);
    unsigned long pg = (unsigned long)fn & ~4095UL; mprotect((void *)pg, 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    unsigned long dst = (unsigned long)tr | 1; unsigned char sw[8] = { 0xdf, 0xf8, 0x00, 0xf0 }; memcpy(sw + 4, &dst, 4); memcpy(fn, sw, 8);
    __builtin___clear_cache((char *)fn, (char *)fn + 8); __builtin___clear_cache((char *)tr, (char *)tr + 32);
    LOG("NULLMWF: libMWF %p, parcheada +0x2f694 (MonCtrl con this NULL devuelve 0)", base);
    /* ConPrintfMessage (+0x2f81a) y ConPrintf (+0x2f850): this NULL → regreso inmediato (void). Se copian los 12 primeros bytes (instrucciones completas, sin PC) a un trampolín con cbz r0. */
    static int hecho;
    if (!hecho) { hecho = 1;
        static const unsigned off[2] = { 0x2f81a, 0x2f850 };
        for (int i = 0; i < 2; i++) {
            unsigned char *f = base + off[i], *t2 = mmap(0, 4096, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); if (t2 == MAP_FAILED) continue;
            static const unsigned char head[] = { 0x38, 0xb1 };  /* cbz r0, +0x12 */
            memcpy(t2, head, 2); memcpy(t2 + 2, f, 12);
            static const unsigned char tail[] = { 0xdf, 0xf8, 0x04, 0xf0, 0x70, 0x47 };  /* ldr.w pc,[pc,#4] ; L: bx lr ; (dato en +0x14) */
            memcpy(t2 + 0x0e, tail, 6); unsigned long back = (unsigned long)(f + 12) | 1; memcpy(t2 + 0x14, &back, 4);
            unsigned long dst = (unsigned long)t2 | 1, doff = ((((unsigned long)f + 4) & ~3UL) + 4) - (unsigned long)f; unsigned char sw[12] = { 0xdf, 0xf8, 0x04, 0xf0, 0x00, 0xbf, 0x00, 0xbf, 0x00, 0xbf, 0x00, 0xbf };
            if (doff > 8) continue; memcpy(sw + doff, &dst, 4);
            unsigned long pg = (unsigned long)f & ~4095UL; mprotect((void *)pg, 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
            memcpy(f, sw, 12); __builtin___clear_cache((char *)f, (char *)f + 12); __builtin___clear_cache((char *)t2, (char *)t2 + 32);
            LOG("NULLMWF: +%#x protegida (this NULL = regreso inmediato)", off[i]); } }
}
/* MEDIADELAY=n (G22-PBMEDIA): retrasa n s el arranque del objeto de medio (`ObjMedia_Create`, libObj VA 0x93d2cc —
   dynsym `ObjMedia_Create` = 0x93d2cd, bit Thumb) para que el montaje de la SD (`FsysMount`, ≈ 66 s en los perfiles
   pbmedia*) ocurra ANTES de `DefObjMedia::onStarting` (≈ 65 s): medido, si onStarting llega primero el medio queda
   `INH_INVALID_INFO_FS` → `RejectMedia()` y `getModelInfo(model/MEDIA, 0)` se queda en 0. Trampolín: copia los 12 B
   del prólogo, duerme y vuelve a +0x0c. */
static void media_delay_hit(void) {  /* una sola vez: si no, las 11+ llamadas a ObjMedia_Create suman el retardo */
    static int hecho; if (hecho) return;
    hecho = 1;
    const char *e = getenv("MEDIADELAY"); int s = e ? num(e) : 0;
    if (s > 0) { LOG("MEDIADELAY: primera llamada a ObjMedia_Create, %d s", s); sleep(s); }
}
static void media_delay(unsigned long base) {
    const char *e = getenv("MEDIADELAY"); if (!e || num(e) <= 0) return;
    if (*(unsigned short *)(base + 0x93d2cc) == 0xf8df) return;   /* ya parcheada */
    unsigned char *fn = (unsigned char *)(base + 0x93d2cc);
    unsigned char *tr = mmap(0, 4096, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (tr == MAP_FAILED) { LOG("MEDIADELAY: mmap falló"); return; }
    /* 12 B del prólogo original (0x93d2cc..0x93d2d7): push {r3-r7,lr}; mov r6,r0; add r7,sp,#0;
       mov.w r0,#0x3c0; mov r5,r1. Copiados tal cual: sin `mov r5,r1` la función escribe por r5 basura (SEGV medido). */
    static const unsigned char pro[12] = { 0xb5, 0xf8, 0x06, 0x46, 0x00, 0xaf, 0x4f, 0xf4, 0x70, 0x70, 0x0d, 0x46 };
    unsigned char code[12] = { 0x0f, 0xb4, 0x04, 0x4b, 0x98, 0x47, 0x0f, 0xbc, 0xdf, 0xf8, 0x04, 0xf0 };
    memcpy(tr, pro, sizeof pro); memcpy(tr + 0x0c, code, sizeof code); memset(tr + 0x18, 0xbf, 4);
    unsigned long cont = (unsigned long)(fn + 0x0c) | 1, hit = (unsigned long)media_delay_hit;
    memcpy(tr + 0x1c, &cont, 4); memcpy(tr + 0x20, &hit, 4);
    unsigned long pg = (unsigned long)fn & ~4095UL;
    if (mprotect((void *)pg, 8192, PROT_READ | PROT_WRITE | PROT_EXEC)) { LOG("MEDIADELAY: mprotect falló"); return; }
    unsigned long dst = (unsigned long)tr | 1;
    unsigned char sw[12] = { 0xdf, 0xf8, 0x00, 0xf0 };            /* ldr.w pc,[pc,#0] ; .word trampolín */
    memcpy(sw + 4, &dst, 4); sw[8] = sw[10] = 0x00; sw[9] = sw[11] = 0xbf;
    memcpy(fn, sw, 12); __builtin___clear_cache((char *)fn, (char *)fn + 12); __builtin___clear_cache((char *)tr, (char *)tr + 0x28);
    LOG("MEDIADELAY: ObjMedia_Create en %p parcheada (una sola espera)", (void *)fn);
}
static void skip_fns(void) {
    char ln[256]; unsigned long base = 0; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    if (!base) { LOG("SKIPFN: libObj no hallada"); return; }
    media_delay(base);
    if (getenv("POKE")) {  /* POKE=dir=malloc: escribe la dirección de malloc en libObj+dir (asignador del GPU de DMP, experimento) */
        const char *e = getenv("POKE"); unsigned long a = hexv(e, &e); *(void **)(base + a) = (void *)malloc; LOG("POKE libObj+%#lx = malloc (%p)", a, (void *)malloc);
    }
    if (getenv("TRACEFN")) { if (getenv("TRACEON")) tron_base = base; else trace_fns(base); }  /* TRACEON=texto: arma las trazas cuando el registro de libObj emite ese texto (las trazas son de un solo disparo) */
    if (getenv("WATCH") && !watch_addr) { pthread_t th; watch_addr = base + hexv(getenv("WATCH"), 0); pthread_create(&th, 0, watcher, 0); }
    for (const char *e = getenv("SKIPFN"); e && *e; ) {
        unsigned long a = hexv(e, &e); unsigned char *p = (unsigned char *)(base + a);
        unsigned long pg = (unsigned long)p & ~4095UL;
        mprotect((void *)pg, 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
        unsigned v = 0; if (*e == '=') v = hexv(e + 1, &e) & 0xff;  /* dir=v: devuelve v (0..255) */
        p[0] = v; p[1] = 0x20; p[2] = 0x70; p[3] = 0x47; __builtin___clear_cache((char *)p, (char *)p + 4);
        LOG("SKIPFN %#lx parcheada (base %#lx, ret %u)", a, base, v);
        while (*e == ',') e++;
    }
}
static void on_trace(int sig, siginfo_t *si, void *u);
static void gpu_patch(void) {  /* GPUEMU: ver arriba (gpu_thread); libObj 3.21: rm_reg_write en 0x6c4c20, instrucción en 0x6c4c46 */
    static int done; const char *g = getenv("GPUEMU"); if (done || (g && g[0] == '0')) return;
    unsigned long base = 0; char ln[256]; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    if (!base) return;
    unsigned short *p = (unsigned short *)(base + 0x6c4c46);
    if (*p != 0x5019) { LOG("GPUEMU: libObj+0x6c4c46 no es «str r1,[r3,r0]» (%#x): sin timbre", *p); done = 1; return; }
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    gpu_pc = (unsigned long)p; *p = 0xde00; __builtin___clear_cache((char *)p, (char *)p + 2); done = 1;
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_trace; sa.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGILL, &sa, 0);
    LOG("GPUEMU: timbre de la GPU en libObj+0x6c4c46 (%p)", (void *)p);
}
static void efcs_patch(void) {  /* la carga de ranuras al crear ModelStillRec (efcs_pc) sigue por omisión; la emulación de la orden 0x75fa (efcs_ra) es opt-in con EFCSEMU=1: por omisión ObjCamera la atiende y av-cam recibe 0x4099 (E2E-17, G75 T56); exige los bytes de 3.21 («movs r0,#0xc» en 0x681eb2) */
    static int hecho; if (hecho || getenv("NOEFCS")) return;
    hecho = 1;
    unsigned long base = 0; char ln[256]; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    unsigned short *p = (unsigned short *)(base + 0x681eb2);
    if (!base || *p != 0x200c) { LOG("EFCS: libObj distinta (%#x): sin emulación", base ? *p : 0); return; }
    efcs_ra = getenv("EFCSEMU") ? base + 0x689745 : 0; efcs_pc = base + 0x681eb2; efcs_orig = *p; LOG("EFCS: emulación armada (libObj %#lx)", base);
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC); *p = 0xde00; __builtin___clear_cache((char *)p, (char *)p + 2);
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_trace; sa.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGILL, &sa, 0);
}
/* EVQNOTIFY=1 (G22-COLA; APAGADO por omisión): avisa al consumidor al encolar un evento de entrada.
 * `InputService::pushFilterEvent` vacía su lista filtrada llamando a libObj+0x7f0adc → PLT 0xdf270 =
 * EventManager::push(evento, notify=**0**), así que la tecla entra en la cola 1 (clase 1) SIN despertar al hilo
 * Appframework: solo la recoge en su siguiente vuelta (medido 26-11-2026: 43 eventos de clase 1 y 32 trasvases
 * en 290 s → hasta minutos de retardo y la cola creciendo, «[FMWK] EventQueue pile. count: %d» cada 100).
 * El mismo fichero tiene la variante con aviso en 0x7f0acc (`AbstractUtilityManager::pushEvent`, notify=1), que es
 * la que usa ModelManager: aquí se cambia el `movs r2,#0` de 0x7f0ade por `movs r2,#1` (2 bytes, mismo molde
 * mprotect+clear_cache que efcs_patch/NULLMWF). shortcut: no se sabe si la cámara avisa en este punto concreto
 * (INFERENCIA: sí, o tendría el mismo retardo); el resto del camino (trasvase 0x7ef910, pop 0x7ef940,
 * AppSystem::dispatch 0x7eed0c) es el del firmware, sin tocar.
 * Medido el 26-11-2026 con el mismo `.so`: con el parche puesto, 3 de 3 arranques en frío no compusieron la OSD (0,002 de
 * píxeles opacos) y con `NOEVQNOTIFY=1` el primero pintó (0,074, 90 fotogramas). Como además NO consigue que la tecla llegue a
 * `DispatchEvent` (sigue en 0), se apaga hasta que haya una razón medida para encenderlo.
 * Ver docs/gui/g22-cola-eventos.md. */
/* DESTKEY=1 (G22-DISPATCH; APAGADO por omisión): la tecla de reproducción se publica con destino 4 y la vista solo recibe
 * `dest & 8` (`AppSystem::dispatch` `libObj+0x7eed0c`: bit1 → +8, bit2 → +4, bit4 → *this —donde el conmutador no conoce
 * 0x1501xxxx— y bit8 → [AppSystem+0x1c]->vtable[+8] = ActionEventMapBase::DispatchEvent). El destino se fija con un `movs`
 * de 2 bytes en `InputService` (`libObj+0x111972`, `04 22` = movs r2,#4) y los 21 llamantes usan 0, 1 o 4: aquí se le suma el
 * bit 8 (`0c 22`) para que la pulsación llegue también a la vista. Es una HIPÓTESIS estática (docs/gui/g22-reproduccion-dispatch.md
 * §7): la medida que la cierra es `TRACEFN=f59f0,11817e` con una pulsación de Reproducción. */
static void destkey(void) {
    const char *e = getenv("DESTKEY"); if (!e || *e == '0') return;
    static int hecho; if (hecho) return; hecho = 1;
    unsigned long base = 0; char ln[256]; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    if (!base) { LOG("DESTKEY: libObj no hallada"); return; }
    unsigned short *p = (unsigned short *)(base + 0x111972);
    if (*p != 0x2204) { LOG("DESTKEY: libObj distinta (%#x en +0x111972): sin parche", *p); return; }
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    *p = 0x220c; __builtin___clear_cache((char *)p, (char *)p + 2);
    LOG("DESTKEY: libObj+0x111972 movs r2,#4 -> #0xc (la tecla también va a la vista)");
}
/* DESTKEYV=1 (G22-DISPATCH-2; APAGADO por omisión): el destino de los TRES eventos de una pulsación de Reproducción no
 * lo fija el `movs` de DESTKEY. Medido (sesión G22-TECLA, 26-11-2026) con `EQTRACE=1` y `DESTKEY=1` aplicado:
 * `code=15070010 dest=4`, `code=150701a0 dest=4` y `code=150100f2 dest=4`, los tres con `lr=libObj+0x111841` (el `push`
 * del bucle de `InputService::pushFilterEvent`, `0x11183c`), o sea que `libObj+0x111972` (DESTKEY) no es el que fija el
 * destino de esta ruta. Con `TRACEFN=1106b8` armado en caliente y la misma pulsación el llamante real de
 * `InputService::createEvent` sale en la traza: `TRACE 1106b8 n=1 r1=150100f2 r2=4 lr=libObj.so+0x113080`, es decir el
 * `blx` de `libObj+0x11307c` y su `movs r2,#4` de `libObj+0x113076` (`04 22`) — la gemela viva de la función sin
 * referencias `libObj+0x11191c`. Los sitios que fijan el destino de los tres eventos quedan así:
 *  - libObj+0x113076: la pulsación (`0x150100f0+2` → `0x150100f2`) y la suelta (`+1` → `0x150100f1`) de cualquier tecla;
 *  - viewUnified2+0x18201c y viewUnified2+0x182042: los dos literales del filtro de la vista (viewUnified2+0x181fb8) que
 *    fabrican `Event(0x15070010,4,1)` y `Event(0x150701a0,4,1)`. El original entra en la lista con el destino que le puso
 *    `createEvent` (el filtro no lo toca: no hay ningún `strb` sobre `[evento+8]` en 0x181fb8-0x182068).
 * Con los tres a 0x0c (`0c 22`) el evento cae además en el bit 8 de `AppSystem::dispatch` (`libObj+0x7eed0c`) y llega a
 * `(*[AppSystem+0x1c])->vtable[+8]` (`libObj+0xf59f0`, el thunk que reenvía a la ranura virtual). Es diagnóstico del
 * arnés, no de la cámara; comprueba los bytes antes de escribir y es idempotente (viewUnified2 entra por dlopen DESPUÉS
 * de libObj, así que se llama en los dos ganchos). Ver docs/gui/g22-reproduccion-dispatch.md §7.3. */
static unsigned long libbase_de(const char *nombre) {
    unsigned long base = 0; char ln[256]; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, nombre)) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    return base;
}
/* OYD=1 (G22-OYENTE; APAGADO por omisión): QUIÉN recibe el evento en el reparto multicast y qué hace con él.
 * Medido (docs/gui/g22-reproduccion-dispatch.md §7.4 y §8): `AppSystem::dispatch` manda el bit 8 del destino a
 * `(*[AppSystem+0x1c])->vtable[+8]`; ese objeto es un `UtilityManager` (vtable `libObj+0xfea630`, RTTI
 * «14UtilityManager», `offset-to-top` 0, y su ranura +8 = `libObj+0x10e8ec` = el reparto), NO un
 * `DefRootView::ActionEventMapBase` (0xf59f0 es el thunk `this->[this]->vtable[8]` de esa otra clase). El reparto
 * recorre el `std::map<int, UtilityBase*>` de `this+0x14` (VERIFICADO con capstone y con `UtilityManager::regist`
 * `libObj+0x10ee08`): header en `this+0x18` (color +0, parent +4, left +8, right +0xc y cuenta +0x10 → `this+0x28`),
 * begin() = left más a la izquierda (`[this+0x20]`), nodo = {+0 color, +4 parent, +8 left, +0xc right,
 * +0x10 clave(int), +0x14 puntero al oyente} y el incremento es la función importada del veneer `0xe0b00`. Con
 * `0x10e914` (`68 03` = `ldr r3,[r0]`) se tiene r0 = oyente y r1 = `Event*`; aquí se emula esa carga (r3 = vtable) y se
 * imprime por oyente su clave, su puntero, su vtable, la ranura +8 y el nombre RTTI, cada uno como
 * «biblioteca+desplazamiento» (dladdr), más el tamaño del mapa. Diagnóstico del arnés, no de la cámara. */
static const char *oy_de(unsigned long p, char *b, int n) {
    Dl_info di;
    if (!p) { snprintf(b, n, "NULL"); return b; }
    if (dladdr((void *)p, &di) && di.dli_fname) { const char *s = strrchr(di.dli_fname, '/'); snprintf(b, n, "%s+%#lx", s ? s + 1 : di.dli_fname, p - (unsigned long)di.dli_fbase); }
    else snprintf(b, n, "fuera-de-biblioteca(%#lx)", p);
    return b;
}
static void oyd_hit(mcontext_t *c) {
    unsigned long oy = c->arm_r0, ev = c->arm_r1, vt = oy ? *(unsigned long *)oy : 0, pc = c->arm_pc & ~1UL;
    unsigned n = ++oyd_n;
    if (!(n <= 16 || !(n & (n - 1)))) { c->arm_r3 = vt; c->arm_pc = pc + 2; return; }  /* primeras 16 y potencias de 2 */
    char b1[64], b2[64], b3[64], rt[96] = "?";
    unsigned long tgt = vt ? *(unsigned long *)(vt + 8) : 0;
    Dl_info di;
    if (vt && dladdr((void *)vt, &di)) {  /* el nombre RTTI cuelga de vtable-4 (typeinfo) y de typeinfo+4 (cadena _ZTS…) */
        unsigned ti = *(unsigned *)(vt - 4);
        if (ti) { const char *nm = *(const char **)(ti + 4); if (nm) { strncpy(rt, nm, sizeof rt - 1); rt[sizeof rt - 1] = 0; } }
    }
    /* clave del mapa: el nodo empieza 0x14 B antes del valor (`pair<const int, UtilityBase*>`); cuenta en this+0x28 */
    efp("[shim] OYENTE n=%u clave=%ld oyente=%#lx (%s) vtable=%#lx (%s) slot8=%#lx (%s) rtti=%s evento=%#lx codigo=%#lx dest=%#x clase=%#x oyentes=%u\n",
        n, (long)*(int *)(oy - 4), oy, oy_de(oy, b1, sizeof b1), vt, oy_de(vt, b2, sizeof b2), tgt, oy_de(tgt, b3, sizeof b3), rt,
        ev, ev ? *(unsigned long *)(ev + 4) : 0, ev ? *(unsigned char *)(ev + 8) : 0, ev ? *(unsigned char *)(ev + 9) : 0,
        c->arm_r5 ? *(unsigned *)(c->arm_r5 + 0x14) : 0);
    c->arm_r3 = vt; c->arm_pc = pc + 2;  /* se emula `ldr r3,[r0]` y se sigue en pc+2 */
}
static void oyd_arm(void) {
    const char *e = getenv("OYD"); if (!e || *e == '0') return;
    if (oyd_base) return;
    unsigned long base = libbase_de("libObj.so");
    if (!base) { LOG("OYD: libObj no hallada"); return; }
    unsigned short *p = (unsigned short *)(base + 0x10e914);
    if (*p != 0x6803) { LOG("OYD: libObj distinta (%#x en +0x10e914, se esperaba 6803): sin trampa", *p); return; }
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_trace; sa.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGILL, &sa, 0);
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    *p = 0xde00; __builtin___clear_cache((char *)p, (char *)p + 2);
    oyd_base = base;
    LOG("OYD: trampa en libObj+0x10e914 (oyente en r0, evento en r1); ldr r3,[r0] se emula en el manejador");
}
static void dest4_a_c(unsigned long base, unsigned long off, const char *lib) {
    if (!base) return;                                       /* la biblioteca aún no está mapeada: se reintenta en el siguiente dlopen */
    unsigned short *p = (unsigned short *)(base + off);
    if (*p == 0x220c) return;                                /* ya parcheado */
    if (*p != 0x2204) { LOG("DESTKEYV: %s+%#lx distinta (%#x, se esperaba 2204): sin parche", lib, off, *p); return; }
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    *p = 0x220c; __builtin___clear_cache((char *)p, (char *)p + 2);
    LOG("DESTKEYV: %s+%#lx 04 22 -> 0c 22 (destino 4 -> 0xc)", lib, off);
}
static void destkeyv(void) {
    const char *e = getenv("DESTKEYV"); if (!e || *e == '0') return;
    dest4_a_c(libbase_de("libObj.so"), 0x113076, "libObj");        /* la pulsación/suelta de la tecla */
    unsigned long vu = libbase_de("viewUnified2.so");
    dest4_a_c(vu, 0x18201c, "viewUnified2");                        /* Event(0x15070010, 4, 1) del filtro */
    dest4_a_c(vu, 0x182042, "viewUnified2");                        /* Event(0x150701a0, 4, 1) del filtro */
}
/* PLAYVIEW=1 (G22-ACCION4; APAGADO por omisión): el eslabón «código de entrada → acción de vista» que el firmware SÍ
 * tiene, ejecutado con sus propias funciones cuando se pulsa Reproducción en el arnés.
 * Medido/verificado en bytes (docs/gui/g22-reproduccion-dispatch.md §10):
 *  - el traductor VIVO es `convertViewEventToAB(unsigned int code, unsigned int &accion)` en
 *    `libScalarDaemon.so+0x13a704` (símbolo `_Z21convertViewEventToABTjRj`, 48 B, exportado): recorre la tabla de 19
 *    pares de `libScalarDaemon.so+0x19db0c` comparando contra `code & ~0xf` (`13a70c  bic r5,r0,#0xf`), así que
 *    `0x150100f2` (pulsación) y `0x150100f1` (suelta) caen en la fila `{0x150100f0 → 4}`;
 *  - la copia de esa misma tabla en `viewUnified2.so+0x3a03d4` y su lector `viewUnified2+0x1906a8` son código muerto
 *    (0 ramas y 0 punteros en los ocho `viewUnified*` y en `libObj`);
 *  - quien abre la vista de reproducción es `viewManagerIf::openView("view/INDEX_PLAYBACK", modo)` (`libObj+0x1251fd`,
 *    thunk de `libObj+0xdc3a4`), la misma función que usa la orden de consola `O view/INDEX_PLAYBACK 0`.
 * Lo que el firmware 3.21 NO tiene es el llamante que une las dos cosas: `ScalarView::TriggerTableEvent`
 * (`libObj+0x1170e8`, el único llamante de `convertViewEventToAB`) y `ViewBase::transformByTriggerTable`
 * (`libObj+0x1208ec`) tienen 0 llamantes en las ocho bibliotecas de vista y en `libObj`. Este interruptor pone ese
 * llamante fuera del firmware (en el arnés) y NO toca ni una instrucción del traductor ni del abridor.
 * Enganche: `InputService::createEvent(código, destino)` (`libObj+0x1106b8`, `f8 b5` = `push {r3,r4,r5,r6,r7,lr}`) por
 * UDF repetible — la instrucción se emula en el manejador, como OYD — y solo actúa si el código es `0x150100f2`
 * (la pulsación). El trabajo (dlsym + dos llamadas al firmware) lo hace un hilo, no el manejador de señal. */
static void playview_hit(mcontext_t *c) {
    unsigned long pc = c->arm_pc & ~1UL;
    unsigned long sp = c->arm_sp - 24; unsigned long *w = (unsigned long *)sp;   /* se emula `push {r3,r4,r5,r6,r7,lr}` */
    w[0] = c->arm_r3; w[1] = c->arm_r4; w[2] = c->arm_r5; w[3] = c->arm_r6; w[4] = c->arm_r7; w[5] = c->arm_lr;
    c->arm_sp = sp; c->arm_pc = pc + 2;
    pv_seen++;
    if (c->arm_r1 == 0x150100f2) pv_req++;                                       /* solo la pulsación de Reproducción */
}
static void playview_arm(void) {
    const char *e = getenv("PLAYVIEW"); if (!e || *e == '0' || pv_base) return;
    unsigned long base = libbase_de("libObj.so");
    if (!base) { LOG("PLAYVIEW: libObj no hallada"); return; }
    unsigned short *p = (unsigned short *)(base + 0x1106b8);
    if (*p != 0xb5f8) { LOG("PLAYVIEW: libObj distinta (%#x en +0x1106b8, se esperaba b5f8): sin trampa", *p); return; }
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = on_trace; sa.sa_flags = SA_SIGINFO | SA_NODEFER; sigaction(SIGILL, &sa, 0);
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    *p = 0xde00; __builtin___clear_cache((char *)p, (char *)p + 2);
    pv_base = base;
    LOG("PLAYVIEW: trampa en libObj+0x1106b8 (InputService::createEvent; el codigo va en r1)");
}
static void *playviewer(void *a) {
    (void)a;
#ifndef RTLD_NOLOAD
#define RTLD_NOLOAD 4
#endif
    for (;;) {
        if (!pv_req) { usleep(20000); continue; }
        pv_req = 0;
        { void **pv2 = lobj_h ? dlsym(lobj_h, "pViewManager") : 0; for (int k = 0; pv2 && !*pv2 && k < 600; k++) usleep(100000); }  /* openView con ViewManager NULL = SIGSEGV */
        unsigned acc = 0, nr = ++pv_n;
        if (!pv_sd) pv_sd = dlopen("libScalarDaemon.so", RTLD_LAZY | RTLD_NOLOAD);
        int (*cv)(unsigned, unsigned *) = pv_sd ? dlsym(pv_sd, "_Z21convertViewEventToABTjRj") : 0;
        int r = cv ? cv(0x150100f2, &acc) : -1;
        efp("[shim] PLAYVIEW n=%u convertViewEventToAB(0x150100f2) -> %d accion=%u (tabla libScalarDaemon+0x19db0c)\n", nr, r, acc);
        int (*ov)(const char *, int) = lobj_h ? dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci") : 0;
        int rr = ov ? ov("view/INDEX_PLAYBACK", 0) : -99;
        efp("[shim] PLAYVIEW n=%u openView(view/INDEX_PLAYBACK,0) -> %d\n", nr, rr);
    }
    return 0;
}
static void evqnotify(void) {
    static int hecho; const char *e = getenv("EVQNOTIFY"); if (hecho || !e || *e == '0') return;
    hecho = 1;
    unsigned long base = 0; char ln[256]; FILE *m = fopen("/proc/self/maps", "r");
    while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, "libObj.so")) { base = hexv(ln, 0); break; }
    if (m) fclose(m);
    if (!base) { LOG("EVQNOTIFY: libObj no hallada"); return; }
    unsigned short *p = (unsigned short *)(base + 0x7f0ade);
    if (*p != 0x2200) { LOG("EVQNOTIFY: libObj distinta (%#x en +0x7f0ade): sin parche", *p); return; }
    mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
    *p = 0x2201; __builtin___clear_cache((char *)p, (char *)p + 2);
    LOG("EVQNOTIFY: libObj+0x7f0ade movs r2,#0 -> #1 (la entrada avisa al consumidor de la cola del framework)");
}
/* Fuerza a ExcMgr fuera del modo LRM 0x60 al arranque. En modo 0x60, SendEvent (libObj 0x995c58) encaja las órdenes de ObjCamera en
 * pendientes sin enviarlas a CamMgr (0x30001), así que ObjCamera nunca recibe estado de cámara y los iconos (modo, batería, fotos
 * restantes, exposición) se quedan en 0. docs/gui/g22-respuesta-efcs-objcamera.md §11 (VERIFICADO): 0x7504 con modo 0x60 → 0x61;
 * 0x7500 EE_START con PARAMID_EE_TYPE 0x9503=3 → 0x61→0x62. La entrega a 0x2015d (CAMUSER_OBJCAME → ExcMgr) ya se usa para EFCS
 * (issue_cmd, VERIFICADO); aquí se ejecuta una vez en la primera IssueCommandAsync, cuando CAMUSER_OBJCAME ya espera. */
static unsigned msg_lrm_arranque[2][6] = {
    {0x3100, 0x7504, 0, 0, 0, 0},   /* ExcMgr 0x60 -> 0x61 (MSGID 0x7504, sin parámetro, ver docs §11) */
    {0x3100, 0x7500, 0x9503, 3, 0, 0}, /* ExcMgr 0x61 -> 0x62 (EE_START 0x7500, PARAMID_EE_TYPE 0x9503 = 3; INFERENCIA de posición del parámetro) */
};
static void lrm_arranque(void) {  /* fuerza a ExcMgr fuera del modo LRM 0x60 al cargar libObj: entrega 0x7504 y EE_START al buzón de 0x2015d; CAMUSER_OBJCAME lo lee con rcv_msg y avanza el modo, desbloqueando las órdenes de ObjCamera hacia CamMgr (0x30001) */
    if (lrm_arranque_hecho || getenv("NOLRM")) return;
    lrm_arranque_hecho = 1;
    mbx_post_raw(0x2015d, msg_lrm_arranque[0]);   /* 0x60 -> 0x61 */
    mbx_post_raw(0x2015d, msg_lrm_arranque[1]);   /* 0x61 -> 0x62 */
    LOG("LRM arranque: 0x7504 (0x60->0x61), EE_START 0x7500 p=3 (0x61->0x62) a 0x2015d (buzón)");
}
void *dlopen(const char *f, int fl) {
    static void *(*d)(const char *, int);
    if (!d) d = nextsym("dlopen");
    if (f && strstr(f, "viewUnified")) gpu_live = 1;
    LOG("dlopen(%s) ...", f ? f : "(null)");
    void *h = d(f, fl); LOG("dlopen(%s) -> %p%s%s", f ? f : "(null)", h, h ? "" : " ERR=", h ? "" : dlerror());
    if (h && f && strstr(f, "libObj.so")) { gpu_patch(); efcs_patch(); lrm_arranque(); __atomic_store_n(&lobj_h, h, __ATOMIC_RELEASE); mwf_nullsafe(); evqnotify(); destkey(); destkeyv(); oyd_arm(); playview_arm(); }
    if (h && f && strstr(f, "viewUnified")) destkeyv();  /* DESTKEYV: viewUnified2 entra por dlopen DESPUÉS de libObj; el parche de sus dos literales se hace aquí (idempotente) */
    if (h && f && getenv("TRACELIB") && (strstr(f, getenv("TRACELIB")) || strstr(f, "viewUnified")) && !trc_lib_done) {  /* la biblioteca puede entrar como dependencia de viewUnified*: se busca en /proc/self/maps tras cada dlopen hasta hallarla */
        char ln[256]; unsigned long base = 0; FILE *m = fopen("/proc/self/maps", "r");
        while (m && fgets(ln, sizeof ln, m)) if (strstr(ln, getenv("TRACELIB"))) { base = hexv(ln, 0); break; }
        if (m) fclose(m);
        if (base) { trc_lib_done = 1; trc_env = "TRACEFN2"; trace_fns(base); LOG("TRACELIB %s base %#lx", getenv("TRACELIB"), base); }
    }
    if (h && f && strstr(f, "libObj.so") && (getenv("SKIPFN") || getenv("TRACEFN") || getenv("WATCH") || getenv("POKE"))) skip_fns();
    if (h && f && getenv("PATCHFN")) {  /* PATCHFN="lib.so:off_hex=val_hex[,…]": sustituye la función Thumb en lib+off por «movs r0,#val; bx lr» (p. ej. viewUnified2.so:17094c=3) */
        char *spec = strdup(getenv("PATCHFN")), *sv = 0; unsigned long base = *(unsigned long *)h;  /* link_map.l_addr */
        for (char *it = strtok_r(spec, ",", &sv); it; it = strtok_r(0, ",", &sv)) {
            char *c = strchr(it, ':'); if (!c) continue; *c = 0; if (!strstr(f, it)) continue;
            const char *q; unsigned long off = hexv(c + 1, &q), val = *q == '=' ? hexv(q + 1, 0) : 0;
            unsigned short *p = (unsigned short *)((base + off) & ~1UL);
            mprotect((void *)((unsigned long)p & ~4095UL), 8192, PROT_READ | PROT_WRITE | PROT_EXEC);
            if (*q == '=' && q[1] == '#') {  /* «=#2302.600b.2001.4770»: halfwords Thumb literales (p. ej. «model/ROOT: tiempo asentado = 2») */
                int n = 0; const char *r = q + 2;
                for (;;) { p[n++] = (unsigned short)hexv(r, &r); if (*r != '.') break; r++; }
                __builtin___clear_cache((char *)p, (char *)(p + n)); LOG("PATCHFN %s+%#lx -> %d halfwords", it, off, n); continue;
            }
            p[0] = 0x2000 | (val & 0xff); p[1] = 0x4770; __builtin___clear_cache((char *)p, (char *)(p + 2));
            LOG("PATCHFN %s+%#lx -> movs r0,#%lu; bx lr", it, off, val);
        }
    }
    return h;
}
/* testmode_debugPrint(nivel, cat, ?, fmt, ...) de libObj (+0x7f0cb8; fmt en r3, varargs detrás): DBGPRINT=1 registra cada llamada
   (errores de las envolturas WRPPR/ObjHandover que en la cámara van a un registro de pruebas). Sin DBGPRINT reenvía 8 palabras al original. */
int testmode_debugPrint(int lvl, int cat, int x, const char *fmt, ...) {
    va_list ap; va_start(ap, fmt);
    if (getenv("DBGPRINT")) { static int n; char b[300]; vsnprintf(b, sizeof b, fmt ? fmt : "(null)", ap); va_end(ap);
        if (n++ < 3000) { void *lr = __builtin_return_address(0); Dl_info di; int ok = dladdr(lr, &di);
            LOG("DBG %d/%#x %s+%#lx: %s", lvl, cat, ok ? strrchr(di.dli_fname, '/') + 1 : "?", ok ? (unsigned long)((char *)lr - (char *)di.dli_fbase) : 0UL, b); }
        return 0; }
    static int (*real)(int, int, int, const char *, ...); if (!real) real = nextsym("testmode_debugPrint");
    unsigned w[8]; for (int k = 0; k < 8; k++) w[k] = va_arg(ap, unsigned); va_end(ap);
    return real ? real(lvl, cat, x, fmt, w[0], w[1], w[2], w[3], w[4], w[5], w[6], w[7]) : 0;
}
/* SALVAGE=n (hex): la petición 0x1003 de información de salvamento (libObj+0x41e098 → cola 0xae8114, servida por otro proceso en la cámara)
   recibe su respuesta 0x1004 {+0x14 = n entradas}: se entrega al callback real libObj+0x41e420 desde otro hilo (el emisor tiene tomado
   el cerrojo 0x41db30), que fija el estado global libObj+0x10aa698 (n=0 → 2, n>0 → 1) y publica el Event 0x16050001 a ModelManager. */
static void *salvage_reply(void *a) {
    static unsigned buf[0x80]; usleep(200000);
    Dl_info di; void *sym = dlsym(RTLD_DEFAULT, "ModelSalvageToInstance"); unsigned long base = sym && dladdr(sym, &di) ? (unsigned long)di.dli_fbase : 0;
    if (!base) { LOG("SALVAGE: libObj no hallada"); return 0; }
    buf[0] = 0x1004; buf[5] = (unsigned)(unsigned long)a;
    LOG("SALVAGE respuesta 0x1004 n=%u -> libObj+0x41e420", buf[5]);
    ((void (*)(void *))(base + 0x41e421))(buf);
    LOG("SALVAGE estado libObj+0x10aa698 = %u", *(unsigned *)(base + 0x10aa698));
    return 0;
}
/* MWF::ObjIf::IssueCommandAsync(objeto, ObjMsg*): la UI emite así los cambios de ajustes (p. ej. EFCS = ObjMsg(0x3100, 0x75fa) + param 0x9776); IMCMDLOG=1 registra destino, cabecera del mensaje y retorno */
/* El envoltorio desnudo pasa r4/r5 del llamante (callee-saved): en pvt_SetFrontEShutterMode (libObj 0x6896ac) r4 = ModelStillRec, r5 = valor 1/2 */
static char *msg_pend; static pthread_mutex_t msg_pm = PTHREAD_MUTEX_INITIALIZER; static void msg_send(char *);  /* «Z», ver msghot */
#include "objmsgdump.h"  /* IMCMDLOG: volcado acotado al tamaño real del ObjMsg (8 B + 0x38 B) */
#include "evfdiag.h"  /* G22 fila 14: diagnóstico de la orden panel/visor, sin emitir (ver el fichero) */
__attribute__((used, noinline)) static int issue_cmd(void *h, void *msg, unsigned long r4, unsigned long r5) {
    static int (*real)(void *, void *); if (!real) real = nextsym("_ZN3MWF5ObjIf17IssueCommandAsyncEPvPNS_6ObjMsgE");
    evf_observa(msg);  /* antes de la llamada real: aquí el llamante del firmware aún es dueño del mensaje */
    void *ra = __builtin_return_address(0); int r = real(h, msg), r_raw = r;  /* r_raw: retorno de ObjCamera antes del efecto emulado de EFCS (E2E-17) */
    unsigned cat = 0, mid = 0;
    if (getenv("IMCMDLOG") && readable(msg)) {  /* categoría/id del ObjMsg (libMWF GetCategoryId/GetMessageId): identifica la orden en el registro */
        static unsigned (*gc)(void *), (*gm)(void *); if (!gc) { gc = nextsym("_ZNK3MWF6ObjMsg13GetCategoryIdEv"); gm = nextsym("_ZNK3MWF6ObjMsg12GetMessageIdEv"); }
        if (gc && gm) { cat = gc(msg); mid = gm(msg); } }
    { static __thread int dentro; char *p = 0; if (!dentro && msg_pend) { pthread_mutex_lock(&msg_pm); p = msg_pend; msg_pend = 0; pthread_mutex_unlock(&msg_pm); }
      if (p) { dentro = 1; msg_send(p); dentro = 0; } }  /* «Z» pendiente: en el hilo de la UI */
    /* USBPC: la marca pendiente se consume AQUÍ, en el hilo de la UI, que es el dueño del mapa de acciones del árbol
     * (misma política que «Z»: el shim no llama al ejecutor desde su propio hilo). */
    { static __thread int dentro2; pthread_mutex_lock(&usbpc_pm); int pen = usbpc_pend; usbpc_pend = 0; pthread_mutex_unlock(&usbpc_pm);
      if (pen && !dentro2) { dentro2 = 1; usbpc_hazlo(); dentro2 = 0; } }
    /* ZOOM — «Ajuste de zoom» (model/CAMERA). Especificación: docs/gui/g22-ajuste-zoom.md.
     * ModelCamera envía ObjMsg(0x3100, 0x7614) DIRECT_PRECISION_EZOOM_MODE con PARAMID 0x979b (valores 0x2dc/0x2dd)
     * desde libObj+0x4bf108, y ObjMsg(0x3100, 0x7612) DIRECT_SMART_EZOOM_MODE con 0x9798 (0x2d9/0x2da/0x2db) desde
     * libObj+0x4bf230; el envío pasa por libObj+0x4bcc54 (mov r5,r0 → aquí r5 = ModelCamera) y IssueCommandAsync
     * entrega la orden al objeto 8 (ObjCamera). ObjCamera contesta dentro de libObj (despachador 0xad4ce4, casos
     * 0xad7826/0xad7852) con CMP 0x7613/0x7615 (cat 0x3130, 0x9502=0xf000) y EVT 0x85b1/0x85b2; el modelo aplica
     * los parámetros SET (0x9799/0x979d) y ACT (0x979a/0x979f) en las ranuras 0 y 1 de su propiedad
     * [ModelCamera+0x1480+0x34|0x38] con 0x4a5836 (que además avisa a la vista con el id 0x61). Aquí se aplica ese
     * mismo efecto cuando la respuesta no llega; el emisor ya dejó el valor del modelo en la ranura 2.
     * NOZOOM=1 lo desactiva. */
    { Dl_info di = {0}; unsigned long off = (dladdr(ra, &di) && di.dli_fbase) ? (unsigned long)ra - (unsigned long)di.dli_fbase : 0;
      static int zoom_ok = -1;  /* 1 = los bytes son los de 3.21: 0x4bf136 movw r2,#0x7614 y 0x4bcc5a mov r5,r0 */
      if (zoom_ok < 0 && off) {
        unsigned short *a = (unsigned short *)((char *)di.dli_fbase + 0x4bf136), *b = (unsigned short *)((char *)di.dli_fbase + 0x4bcc5a);
        zoom_ok = (*a == 0xf247 && *(a + 1) == 0x6214 && *b == 0x4605) ? 1 : 0;
        if (!zoom_ok) LOG("ZOOM: libObj distinta (%#x %#x %#x): sin emulación", *a, *(a + 1), *b);
        else LOG("ZOOM: emulación armada (libObj %p)", di.dli_fbase);
      }
      if (zoom_ok > 0 && !getenv("NOZOOM") && off && (off & ~1UL) == 0x4bcc68 && readable(msg)) {
        static unsigned (*zc)(void *), (*zm)(void *); if (!zc) { zc = nextsym("_ZNK3MWF6ObjMsg13GetCategoryIdEv"); zm = nextsym("_ZNK3MWF6ObjMsg12GetMessageIdEv"); }
        unsigned cat2 = zc ? zc(msg) : 0, mid2 = zm ? zm(msg) : 0;
        if (cat2 == 0x3100 && (mid2 == 0x7612 || mid2 == 0x7614)) {
            void *prop = *(void **)((char *)r5 + 0x1480 + (mid2 == 0x7612 ? 0x34 : 0x38));
            if (readable(prop)) {
                unsigned (*zget)(void *, unsigned) = (void *)((char *)di.dli_fbase + 0x4a58b2 + 1);
                void (*zset)(void *, unsigned, unsigned) = (void *)((char *)di.dli_fbase + 0x4a5836 + 1);
                void (*zsync)(void *, unsigned) = (void *)((char *)di.dli_fbase + 0x4a5914 + 1);
                unsigned v = zget(prop, 2);  /* ranura 2: lo que el emisor acaba de pedir (0/1/2) */
                zset(prop, 0, v); zsync(prop, 0);   /* SET, lo que aplica el CMP */
                zset(prop, 1, v); zsync(prop, 1);   /* ACT, lo que aplica el EVT */
                LOG("ZOOM: %#x -> ModelCamera %p ranuras SET/ACT = %u (aviso 0x61)", mid2, (void *)r5, v);
            }
        }
      } }
    if (efcs_ra && (unsigned long)ra == efcs_ra && (!r || r == 65535) && (r5 == 1 || r5 == 2)) {  /* cadena LRM→SetInit→EE_START (docs/gui/g22-respuesta-efcs-objcamera.md): ObjCamera::IssueCommandAsync (libObj+0x98dad8) acepta (0) la primera orden y rechaza con 0xffff las siguientes (causa NO_VERIFICADA); la cámara real las acepta, así que se devuelve 0 */
        r = 0;
        unsigned long base = efcs_ra - 0x689745;
        /* 1. Cambiar LRM 0x60 → 0x61: mensaje 0x7504 (cat 0x3100) a ExcMgr (desbloquea la cola de ejecución) */
        void (*send_event)(void *, unsigned, unsigned) = (void *)(base + 0x995c58 + 1);  /* SendEvent gestor=ExcMgr, cat=0x3100, msg=0x7504 */
        /* ExcMgr: buscar el objeto gestor. En libObj el gestor de cámara está en [obj+0x50] de ObjCamera; simplificamos enviando a la cola del kernel 0x2015d (CAMUSER_OBJCAME) con el mensaje 0x7504. */
        unsigned msg_lrm[6] = {0x3100, 0x7504, 0, 0, 0, 0};
        cb_deliver(0x2015d, msg_lrm);   /* CAMUSER_OBJCAME lee esta cola con rcv_msg */
        /* 2. SetInit de ModelStillRec (0x68b4bc): guarda slots SET/ACT, avisa a la vista (info 0x4f) */
        void (*setinit)(void *) = (void *)(base + 0x68b4bc + 1);
        setinit((void *)r4);
        /* 3. Emitir EE_START: pvt_ExeEEStartForSetInit (0x67ccd0) → pvt_ExeEEStartCmd (0x67c568) → ObjMsg(0x3100,0x7500) param 0x9503=3 → LRM 0x61→0x62 */
        void (*eestart)(void *, void *) = (void *)(base + 0x67ccd0 + 1);
        eestart((void *)r4, (void *)3);  /* r1 = 3 → [gestor+0] = 0x62 */
        /* 4. Emitir CMP 0x75fb y EVT 0x85a6 al emisor (0x9777=v, 0x9502=0xf000; 0x9778=v) */
        /* CMP: ObjMsg(0x3100, 0x75fb) */
        unsigned cmp_msg[24] = {0x3100, 0x75fb, 0, 0, 0x9777, r5, 0x9502, 0xf000};
        cb_deliver(0x2015d, cmp_msg);
        /* EVT: ObjMsg(0x3100, 0x85a6) */
        unsigned evt_msg[24] = {0x3100, 0x85a6, 0, 0, 0x9777, r5, 0x9778, r5};
        cb_deliver(0x2015d, evt_msg);
        /* 5. Escribir Backup 0x107086e = r5 (1 byte: 01=Activar, 02=Desactivar) */
        void (*set)(void *, unsigned, unsigned) = (void *)(base + 0x68e0ce + 1);
        void *w = *(void **)(r4 + 0x534);
        set(w, 0, r5);
        set(w, 1, r5);
        unsigned char bb = r5; unsigned bm[16] = {8, 0, 3, 0, 0, 0, 0x107, 0x107086e, (unsigned)&bb}; backup_service(bm);
        LOG("EFCS nativo: LRM 0x60→0x61 (0x7504), SetInit (0x68b4bc), EE_START 0x7500 (0x61→0x62), CMP/EVT 0x75fb/0x85a6, Backup 0x107086e=%lu", r5);
    }
    if (getenv("IMCMDLOG")) { char t[400]; objmsg_dump(msg, t, sizeof t);  /* acotado al objeto: 8 B de envoltorio + 0x38 B de cuerpo (§8.1) */
        Dl_info di = {0}; dladdr(ra, &di);  /* llamante como biblioteca+desplazamiento: identifica la rutina emisora (p. ej. libObj+0x6896ac = EFCS 0x75fa) */
        LOG("IssueCommandAsync cat=%#x id=%#x raw=%d obj=%p msg=%p -> %d r4=%#lx r5=%#lx ra=%s+%#lx : %s", cat, mid, r_raw, h, msg, r, r4, r5, di.dli_fname ? strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname : "?", (unsigned long)ra - (unsigned long)di.dli_fbase, t); }
    return r;
}
__attribute__((naked)) int _ZN3MWF5ObjIf17IssueCommandAsyncEPvPNS_6ObjMsgE(void *h, void *msg) {
    __asm__ volatile("mov r2, r4\n\tmov r3, r5\n\tb issue_cmd\n");  /* lr intacto: issue_cmd ve el llamante real */
}
/* GMIDUMP=@M018,model/CAMERA: parámetros de la lista que devuelve getModelInfo (lista → {inicio, fin} de punteros a ParamBase; tipo/clave/valor en +4/+8/+0xc) */
static void gmi_dump(const char *name, int info, void *list) {
    const char *g = getenv("GMIDUMP"); if (!g || !list || !strstr(g, name) || !readable(list)) return;
    unsigned *vec = *(unsigned **)list, *a = 0, *e = 0; char b[600]; int o = 0; b[0] = 0;
    if (readable(vec)) { a = (unsigned *)(unsigned long)vec[0]; e = (unsigned *)(unsigned long)vec[1]; }
    for (int k = 0; k < 16 && a && a < e && readable(a); k++, a++) { unsigned *q = (unsigned *)(unsigned long)*a; if (readable(q)) o += snprintf(b + o, sizeof b - o, "%x/%x/%x ", q[1], q[2], q[3]); }
    LOG("GMIDUMP %s %d: %s", name, info, b);
}
/* SETLOG=1: registra (con retorno) los eslabones de un cambio de ajuste del menú en cmn_view_processDataMgr / wrapperSettingUtil (≤ 4 argumentos de registro); reenvía a la implementación real */
#define SETHOOK(sym) int sym(unsigned a, unsigned b, unsigned c, unsigned d) { static int (*r)(unsigned, unsigned, unsigned, unsigned); if (!r) r = dlsym(RTLD_NEXT, #sym); \
    if (getenv("SETLOG")) LOG("SET> " #sym " %x %x %x %x", a, b, c, d); int x = r(a, b, c, d); if (getenv("SETLOG")) LOG("SET< " #sym " -> %#x", x); return x; }
/* SETLOG=1 también registra las peticiones de modelo de las vistas (primer argumento = nombre «@Mxxx»/«model/…»): el ajuste EFCS pasa por @M00F (process-bindings-a6000.json) */
#define MODHOOK(sym) int sym(const char *a, unsigned b, unsigned c, unsigned d) { static int (*r)(const char *, unsigned, unsigned, unsigned); if (!r) r = dlsym(RTLD_NEXT, #sym); \
    int x = r(a, b, c, d); if (getenv("SETLOG")) LOG("SETMOD " #sym " %s %x %x %x -> %#x", readable(a) ? a : "?", b, c, d, x); \
    if (x && readable(a)) gmi_dump(a, (int)b, (void *)(unsigned long)c); return x; }
int _ZN13viewManagerIf12getModelInfoEPKciP9ParamListPKS2_(const char *a, unsigned b, unsigned c, unsigned d) {
    static int (*r)(const char *, unsigned, unsigned, unsigned); if (!r) r = nextsym("_ZN13viewManagerIf12getModelInfoEPKciP9ParamListPKS2_");
    int x = r ? r(a, b, c, d) : 0;
    if (getenv("SETLOG")) LOG("SETMOD viewManagerIf::getModelInfo %s %x %x %x -> %#x", readable(a) ? a : "?", b, c, d, x);
    /* GMIPROBE3=1: la fila «Ajuste de zoom» pide model/CAMERA y recibe 0; @M00B ES ModelCamera, así que se prueba el
     * MISMO modelo por su nombre corto con la lista y el filtro de la vista. Medido: también devuelve 0, luego el
     * problema no es el nombre sino el dato (docs/gui/g22-ajuste-zoom.md §8.2). */
    if (!x && r && getenv("GMIPROBE3") && readable(a) && !strcmp(a, "model/CAMERA")) {
        static unsigned n3; int x3 = r("@M00B", b, c, d);
        if (n3++ < 20) LOG("GMIPROBE3 %s info %#x -> %d; @M00B -> %d", a, b, x, x3);
    }
    if (x && readable(a)) gmi_dump(a, (int)b, (void *)(unsigned long)c);
    return x;
}
MODHOOK(_ZN13viewManagerIf19requestModelExecuteEPKcmP9ParamList)
SETHOOK(_ZN21CmnViewProcessDataMgr8setValueEii)
SETHOOK(_ZN21CmnViewProcessDataMgr8execProcEi)
SETHOOK(_ZN31CmnViewProcessDataElementNormal8setValueEi)
SETHOOK(_ZN31CmnViewProcessDataElementNormal8execProcEv)
SETHOOK(_ZN31CmnViewProcessDataElementNormal15setValueToModelEh)
SETHOOK(_ZN31CmnViewProcessDataElementNormal16setValueToBackupEh)
SETHOOK(_ZN31CmnViewProcessDataElementNormal22getDataModelSetEventIdEhRm)
SETHOOK(_ZN31CmnViewProcessDataElementNormal22getDataModelSetParamIdEhhRm)
SETHOOK(_ZN18WrapperSettingUtil11writeBackupEP15ViewBaseProductja)
SETHOOK(_ZN18WrapperSettingUtil11writeBackupEP15ViewBaseProductjaa)
/* osal_snd_sync_msg(qid, msg, cb, arg): SYNCLOG=1 registra los envíos síncronos que fallan (p. ej. 0xFFFFFC04 = cola local sin manejador registrado) */
int osal_snd_sync_msg(int qid, void *msg, void *cb, void *arg) {
    static int (*real)(int, void *, void *, void *);
    if (!real) real = nextsym("osal_snd_sync_msg");
    int r = real ? real(qid, msg, cb, arg) : -1;
    { static int nss; if (getenv("SYNCTRACE") && qid != 0x8f013a && qid != 0x3e014d && qid != 0x14c0424 && qid != 0x720018 && nss++ < 1500) { char a[32]; efp("[shim] SYNCTRACE %.2f tid %ld %s osal_snd_sync_msg qid=%#x ret=%#x\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), qid, r); } }
    /* SYNCWAIT=qid:segundos (§5.37): una cola local sin receptor aún (0xFFFFFC04) se reintenta cada 250 ms hasta ese plazo. En la cámara InfraDatabase (cola 0x37807c) ya atiende cuando
     * ObjCntMgr::onStarting llama a SendDbCommand; aquí Ii 0c7 libmprctrl (MprCtrl::Init) tarda ≈ 60 s más que el arranque de ObjCntMgr.
     * shortcut: espera acotada en el emisor en lugar de acelerar MprCtrl::Init; mejorar si se encuentra qué frena a Ii 0c7. */
    { const char *e = getenv("SYNCWAIT"); if (real && e && (int)hexv(e, &e) == qid && *e == ':') { int n = num(e + 1) * 4, i;
        for (i = 0; r == (int)0xfffffc04 && i < n; i++) { if (!i) efp("[shim] SYNCWAIT %.2f qid=%#x espera receptor\n", wl_ts(), qid); usleep(250000); r = real(qid, msg, cb, arg); }
        if (i) efp("[shim] SYNCWAIT %.2f qid=%#x r=%#x tras %d ms\n", wl_ts(), qid, r, i * 250); } }
    if (r && qid == 0xae8114 && getenv("SALVAGE") && ((unsigned *)msg)[0] == 0x1003) {
        pthread_t t; pthread_create(&t, 0, salvage_reply, (void *)hexv(getenv("SALVAGE"), 0)); pthread_detach(t); r = 0; }
    { const char *e = getenv("SYNCOK"); while (r && e && *e) { unsigned q = hexv(e, &e); if (*e == ',') e++; if (q == (unsigned)qid) { LOG("SYNCOK qid=%#x -> 0", qid); r = 0; } } }  /* SYNCOK=qid,…: colas locales sin manejador (servicio de otro proceso) que responden «bien» */
    if (r && getenv("SYNCLOG")) { static int n; if (n++ < 200) { void *lr = __builtin_return_address(0); Dl_info di; int ok = dladdr(lr, &di); efp("[shim] SYNCLOG %.2f tid %ld osal_snd_sync_msg qid=%#x ret=%#x lr=%p %s+%#lx msg=%08x %08x %08x\n", wl_ts(), (long)syscall(224), qid, r, lr, ok ? di.dli_fname : "?", ok ? (unsigned long)((char *)lr - (char *)di.dli_fbase) : 0, ((unsigned *)msg)[0], ((unsigned *)msg)[1], ((unsigned *)msg)[2]); } }
    return r;
}
/* §5.45 (SYNCTRACE=1): resultado de MWF::EventBase::Send / EventWrapper::Send, el envio del evento de modelo (ObjCntMgr -> ModelRecRemainInfo). Solo registra; no cambia el resultado. */
static int mwf_quiet(void) { return !getenv("SYNCTRACE"); }
static struct { void *rcv, *lst; unsigned qid; } mwf_rc[600]; static int mwf_nrc;
static unsigned mwf_qid_de_lista(const void *l, void **rcv) { for (int i = 0; i < mwf_nrc; i++) if (mwf_rc[i].lst == l) { if (rcv) *rcv = mwf_rc[i].rcv; return mwf_rc[i].qid; } return 0; }
static void mwf_lr(void *lr, char *b, size_t n) { Dl_info d; if (dladdr(lr, &d) && d.dli_fname) snprintf(b, n, "%s+%#lx", strrchr(d.dli_fname, '/') + 1, (unsigned long)((char *)lr - (char *)d.dli_fbase)); else snprintf(b, n, "%p", lr); }
static void mwf_vt(void *o, char *b, size_t n) { Dl_info d; void *v = o ? ((void **)o)[0] : 0; if (v && dladdr(v, &d) && d.dli_fname) snprintf(b, n, "%s+%#lx", strrchr(d.dli_fname, '/') + 1, (unsigned long)((char *)v - (char *)d.dli_fbase)); else snprintf(b, n, "%p", v); }
static void mwf_ev_log(const char *w, int r) { static int n; if (!mwf_quiet() && n++ < 4000) { char a[32]; efp("[shim] SYNCTRACE %.2f tid %ld %s %s ret=%#x\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), w, r); } }
int _ZN3MWF12EventWrapper4SendEPKviPvi(void *th, const void *a, int b, void *c, int d) {
    static int (*real)(void *, const void *, int, void *, int); if (!real) real = nextsym("_ZN3MWF12EventWrapper4SendEPKviPvi");
    int r = real ? real(th, a, b, c, d) : -1; mwf_ev_log("EventWrapper::Send", r); return r; }
int _ZN3MWF9EventBase4SendEtPKviPi(void *th, unsigned short t, const void *p, int n, int *o) {
    static int (*real)(void *, unsigned short, const void *, int, int *); if (!real) real = nextsym("_ZN3MWF9EventBase4SendEtPKviPi");
    int r = real ? real(th, t, p, n, o) : -1; mwf_ev_log("EventBase::Send", r); return r; }
int _ZN3MWF17MessageSerializer16GetSerializeSizeEPKNS_6ObjMsgEPi(void *th, const unsigned *m, int *o) {
    static int (*real)(void *, const void *, int *); if (!real) real = nextsym("_ZN3MWF17MessageSerializer16GetSerializeSizeEPKNS_6ObjMsgEPi");
    int r = real ? real(th, m, o) : -1; static int n; if (!mwf_quiet() && n++ < 4000) efp("[shim] SYNCTRACE %.2f GetSerializeSize ret=%#x size=%d msg=%08x %08x %08x %08x %08x %08x\n", wl_ts(), r, o ? *o : -1, m[0], m[1], m[2], m[3], m[4], m[5]); return r; }
unsigned _ZNK3MWF11EventSender10GetEventIdEv(void *th) {
    static unsigned (*real)(void *); if (!real) real = nextsym("_ZNK3MWF11EventSender10GetEventIdEv");
    unsigned r = real ? real(th) : 0; static int n; if (!mwf_quiet() && n++ < 4000) efp("[shim] SYNCTRACE %.2f EventSender::GetEventId=%#x\n", wl_ts(), r); return r; }
int _ZN3MWF12EventWrapper16RegisterCallBackEjPFvPviS1_jES1_(void *th, unsigned qid, void *cb, void *arg) {
    static int (*real)(void *, unsigned, void *, void *); if (!real) real = nextsym("_ZN3MWF12EventWrapper16RegisterCallBackEjPFvPviS1_jES1_");
    int r = real ? real(th, qid, cb, arg) : -1;
    if (!mwf_quiet()) { static int n; Dl_info di; int ok = dladdr(cb, &di); void *lr = __builtin_return_address(0); Dl_info dl; int ok2 = dladdr(lr, &dl);
        if (n++ < 800) efp("[shim] SYNCTRACE %.2f RegisterCallBack qid=%#x cb=%s+%#lx arg=%p ret=%d por %s+%#lx\n", wl_ts(), qid, ok && di.dli_fname ? strrchr(di.dli_fname, '/') + 1 : "?", ok ? (unsigned long)((char *)cb - (char *)di.dli_fbase) : 0, arg, r, ok2 && dl.dli_fname ? strrchr(dl.dli_fname, '/') + 1 : "?", ok2 ? (unsigned long)((char *)lr - (char *)dl.dli_fbase) : 0); }
    return r; }
int _ZN3MWF17MessageSerializer11DeserializeEPhiPNS_6ObjMsgEPi(void *th, unsigned char *b, int n, void *m, int *o) {
    static int (*real)(void *, unsigned char *, int, void *, int *); if (!real) real = nextsym("_ZN3MWF17MessageSerializer11DeserializeEPhiPNS_6ObjMsgEPi");
    int r = real ? real(th, b, n, m, o) : -1; static int nok, nbad;
    if (!mwf_quiet()) { if (r) { if (nbad++ < 300) { char a[32]; unsigned *u = (unsigned *)b; efp("[shim] SYNCTRACE %.2f tid %ld %s Deserialize ERR=%#x len=%d datos=%08x %08x %08x %08x %08x %08x\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), r, n, u[0], u[1], u[2], u[3], u[4], u[5]); } } else if (++nok <= 5 || !(nok & (nok - 1))) efp("[shim] SYNCTRACE %.2f Deserialize ok n=%d\n", wl_ts(), nok); }
    return r; }
int _ZN3MWF10ObjMsgList7EnqueueEPKNS_6ObjMsgE(void *th, const unsigned *m) {
    static int (*real)(void *, const void *); if (!real) real = nextsym("_ZN3MWF10ObjMsgList7EnqueueEPKNS_6ObjMsgE");
    int r = real ? real(th, m) : -1;
    if (!mwf_quiet()) { void *rc; unsigned q = mwf_qid_de_lista(th, &rc); static int nq; if (q && nq++ < 800) { char a[32]; efp("[shim] SYNCTRACE %.2f tid %ld %s ENQ lista=%p rcv=%p qid=%#x ret=%d\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), th, rc, q, r); } }
    if (!mwf_quiet()) { char a[32]; static int n; if (n < 400 && !strcmp(tname((int)syscall(224), a, sizeof a), "ObjCntMgr")) { n++; efp("[shim] SYNCTRACE %.2f ObjMsgList::Enqueue lista=%p ret=%d msg=%08x %08x %08x %08x\n", wl_ts(), th, r, m[0], m[1], m[2], m[3]); } }
    return r; }
/* §5.46 (SYNCTRACE=1): lado consumidor del evento de modelo. Quien despierta (ObjSignal::SetSignal), quien espera/consume (GetSignal, ObjMsgList::Dequeue) y como se
 * cablea cada EventReceiver (manejador, id, nombre, filtro). Solo registra; pasan por la PLT de libMWF (los llamadores internos las resuelven por simbolo). */
static void mwf_t(const char *w, const void *a, unsigned long b, unsigned long c) { char n[32]; static volatile int cnt; int k = cnt; if (k >= 6000) return; cnt = k + 1;
    efp("[shim] SYNCTRACE %.2f tid %ld %s %s %p %#lx %#lx\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), n, sizeof n), w, a, b, c); }
static int mwf_nth(int *n) { int k = (*n)++; return k < 6 || !(k & (k - 1)); }  /* las 6 primeras y luego potencias de 2 */
int _ZN3MWF9ObjSignal9SetSignalEv(void *th) {
    static int (*real)(void *); if (!real) real = nextsym("_ZN3MWF9ObjSignal9SetSignalEv");
    static int n; if (!mwf_quiet() && mwf_nth(&n)) mwf_t("SetSignal", th, (unsigned long)__builtin_return_address(0), 0);
    return real ? real(th) : -1; }
int _ZN3MWF9ObjSignal9GetSignalEj(void *th, unsigned t) {
    static int (*real)(void *, unsigned); if (!real) real = nextsym("_ZN3MWF9ObjSignal9GetSignalEj");
    int r = real ? real(th, t) : -1; static int n; if (!mwf_quiet() && mwf_nth(&n)) mwf_t("GetSignal", th, t, (unsigned long)r);
    return r; }
int _ZN3MWF10ObjMsgList7DequeueEPNS_6ObjMsgE(void *th, unsigned *m) {
    static int (*real)(void *, void *); if (!real) real = nextsym("_ZN3MWF10ObjMsgList7DequeueEPNS_6ObjMsgE");
    int r = real ? real(th, m) : -1; static int n; if (!mwf_quiet() && r == 0 && mwf_nth(&n)) { void *rc; unsigned q = mwf_qid_de_lista(th, &rc); char a[32]; efp("[shim] SYNCTRACE %.2f tid %ld %s DEQ lista=%p rcv=%p qid=%#x msg=%08x %08x\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), th, rc, q, m[0], m[1]); }
    return r; }
int _ZN3MWF13EventReceiver15SetEventHandlerEPNS_12EventHandlerE(void *th, void *h) {
    static int (*real)(void *, void *); if (!real) real = nextsym("_ZN3MWF13EventReceiver15SetEventHandlerEPNS_12EventHandlerE");
    static int n; if (!mwf_quiet() && n++ < 400) { char v[64], c[64]; mwf_vt(h, v, sizeof v); mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld SetEventHandler rcv=%p lista=%p h=%p vt=%s h[1]=%p por %s\n", wl_ts(), (long)syscall(224), th, ((void **)th)[3], h, v, h ? ((void **)h)[1] : 0, c); }
    return real ? real(th, h) : -1; }
int _ZN3MWF13EventReceiver10SetEventIdEj(void *th, unsigned id) {
    static int (*real)(void *, unsigned); if (!real) real = nextsym("_ZN3MWF13EventReceiver10SetEventIdEj");
    if (!mwf_quiet() && mwf_nrc < 600) { mwf_rc[mwf_nrc].rcv = th; mwf_rc[mwf_nrc].lst = ((void **)th)[3]; mwf_rc[mwf_nrc++].qid = id; }
    static int n; if (!mwf_quiet() && n++ < 400) { char c[64]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld SetEventId rcv=%p lista=%p qid=%#x por %s\n", wl_ts(), (long)syscall(224), th, ((void **)th)[3], id, c); }
    return real ? real(th, id) : -1; }
int _ZN3MWF13EventReceiver15SetReceiverNameEPKc(void *th, const char *nm) {
    static int (*real)(void *, const char *); if (!real) real = nextsym("_ZN3MWF13EventReceiver15SetReceiverNameEPKc");
    static int n; if (!mwf_quiet() && n++ < 400) { char b[48]; snprintf(b, sizeof b, "%s", nm ? nm : "?"); efp("[shim] SYNCTRACE %.2f SetReceiverName rcv=%p lista=%p '%s'\n", wl_ts(), th, ((void **)th)[3], b); }
    return real ? real(th, nm) : -1; }
int _ZN3MWF13EventReceiver13SetFilterFlgENS0_8EventFlgEb(void *th, int f, int on) {
    static int (*real)(void *, int, int); if (!real) real = nextsym("_ZN3MWF13EventReceiver13SetFilterFlgENS0_8EventFlgEb");
    static int n; if (!mwf_quiet() && n++ < 400) mwf_t("SetFilterFlg", th, f, on);
    return real ? real(th, f, on) : -1; }
void _ZN3MWF11EventSender16SetEventReceiverEPKNS_13EventReceiverE(void *th, void *r) {
    static void (*real)(void *, void *); if (!real) real = nextsym("_ZN3MWF11EventSender16SetEventReceiverEPKNS_13EventReceiverE");
    static int n; if (!mwf_quiet() && n++ < 600) { char c[64]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld SetEventReceiver snd=%p rcv=%p por %s\n", wl_ts(), (long)syscall(224), th, r, c); }
    if (real) real(th, r); }
void _ZN3MWF11EventSender10SetEventIdEj(void *th, unsigned id) {
    static void (*real)(void *, unsigned); if (!real) real = nextsym("_ZN3MWF11EventSender10SetEventIdEj");
    static int n; if (!mwf_quiet() && n++ < 600) { char c[64]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld Sender::SetEventId snd=%p qid=%#x por %s\n", wl_ts(), (long)syscall(224), th, id, c); }
    if (real) real(th, id); }
int _ZN3MWF11EventSender9SendEventEPKNS_6ObjMsgE(void *th, const unsigned *m) {
    static int (*real)(void *, const void *); if (!real) real = nextsym("_ZN3MWF11EventSender9SendEventEPKNS_6ObjMsgE");
    static int n; static int (*gc)(const void *), (*gm)(const void *); if (!gc) { gc = nextsym("_ZNK3MWF6ObjMsg13GetCategoryIdEv"); gm = nextsym("_ZNK3MWF6ObjMsg12GetMessageIdEv"); }
    if (!mwf_quiet() && gc && (gc(m) == 0x3700 || (getenv("SYNCCAT3100") && gc(m) == 0x3100)) && n++ < 1500) { char c[64], a[32]; mwf_lr(__builtin_return_address(0), c, sizeof c);  /* solo la categoria 0x3700 (ObjCntMgr -> modelos) */
        efp("[shim] SYNCTRACE %.2f tid %ld %s SendEvent snd=%p cat=%#x id=%#x por %s\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), a, sizeof a), th, gc(m), gm ? gm(m) : -1, c); }
    return real ? real(th, m) : -1; }
/* §5.46: lado modelo (libObj): creacion y envio de Event (EventManager::push -> ModelTree -> acciones de ModelXxx). */
static int mwf_ev_id(void *e) { static unsigned (*gi)(const void *); if (!gi) gi = nextsym("_ZNK5Event5getIdEv"); return gi && e ? (int)gi(e) : -1; }
void *_ZN5EventC1Emhh(void *th, unsigned long id, unsigned char a, unsigned char b) {
    static void *(*real)(void *, unsigned long, unsigned char, unsigned char); if (!real) real = nextsym("_ZN5EventC1Emhh");
    static int n; if (!mwf_quiet() && n++ < 3000) { char c[64], t[32]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld %s Event id=%#lx a=%u b=%u por %s\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), t, sizeof t), id, a, b, c); }
    return real ? real(th, id, a, b) : th; }
/* EQTRACE=1 (G22-COLA): cada publicación en la cola del framework con el CÓDIGO del evento (Event+4, el que
 * compara la vista), su DESTINO (Event+8) y la CLASE (Event+9: 1 = cola 1 —la que solo pasa a la 0 por el
 * trasvase libObj+0x7ef910—, 0 = cola 0, la que vacía el hilo Appframework) más el aviso (f). Contesta «¿el
 * evento llega a la cola del framework, y a cuál?» sin deducirlo del registro del invitado. EQMAX=n líneas
 * (200 por omisión, 0 = sin límite). Ver docs/gui/g22-cola-eventos.md. */
int _ZN12EventManager4pushEP5Eventb(void *th, void *e, int f) {
    static int (*real)(void *, void *, int); if (!real) real = nextsym("_ZN12EventManager4pushEP5Eventb");
    if (getenv("EQTRACE") && e) { static unsigned ne; unsigned mx = getenv("EQMAX") ? (unsigned)hexv(getenv("EQMAX"), 0) : 200;
        if (!mx || ne < mx) { unsigned long lr = (unsigned long)__builtin_return_address(0); Dl_info di; int ok = dladdr((void *)lr, &di);
            unsigned char *q = e; ne++; efp("[shim] EQTRACE %u code=%08x dest=%u clase=%u notify=%d lr=%s+%#lx\n", ne, *(unsigned *)(q + 4), q[8], q[9], f,
                ok && di.dli_fname ? (strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname) : "?", ok ? lr - (unsigned long)di.dli_fbase : 0); } }
    static int n; if (!mwf_quiet() && n++ < 3000) { char c[64], t[32]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld %s push id=%#x dest=%u por %s\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), t, sizeof t), mwf_ev_id(e), e ? ((unsigned char *)e)[8] : 0, c); }
    { static int nc; if (!mwf_quiet() && nc++ < 3) { char c[64], d[64]; mwf_lr(((void **)th)[1], c, sizeof c); mwf_lr(((void **)th)[2], d, sizeof d); efp("[shim] SYNCTRACE %.2f EventManager=%p cb1=%s cb2=%s\n", wl_ts(), th, c, d); } }
    return real ? real(th, e, f) : -1; }
int _ZN12ModelManager11checkStatusEi(void *th, int st) {
    static int (*real)(void *, int); if (!real) real = nextsym("_ZN12ModelManager11checkStatusEi");
    int r = real ? real(th, st) : -1; static int n; if (!mwf_quiet() && n < 60 && (n++ < 20 || r)) { char c[64], t[32]; mwf_lr(__builtin_return_address(0), c, sizeof c); efp("[shim] SYNCTRACE %.2f tid %ld %s ModelManager::checkStatus(%#x)=%d por %s\n", wl_ts(), (long)syscall(224), tname((int)syscall(224), t, sizeof t), st, r, c); }
    return r; }
/* Prioridades RT (§5.37): la cámara usa CONFIG_MAX_USER_RT_PRIO=160 (prioridades 1..159, sin traducción en libosal_utm); el kernel del invitado solo 1..99. rtprio.h las mapea de forma
 * monótona (RTMAP=0 la desactiva y deja pasar el valor tal cual, §5.36: los hilos de libmpr con 117/120/123 fallarían con EINVAL). sched_get_priority_max informa 159 como la cámara. */
static int rt_pol(int policy) { return policy == SCHED_FIFO || policy == SCHED_RR; }
static int rt_on(void) { return !getenv("RTMAP") || num(getenv("RTMAP")); }  /* num() y no atoi(): el sysroot nuevo enlaza __isoc23_strtol (atoi pasa por ahí) y la glibc 2.11 del invitado no lo tiene → im.elf moría con EXIT=127 al primer uso (medido, G22-E) */
static int rt_host_max(int policy) { static int (*real)(int); if (!real) real = nextsym("sched_get_priority_max"); return real(policy); }
static int rt_conv(int policy, int p) { if (!rt_on() || !rt_pol(policy)) return p; int m = rtprio_map(p, rt_host_max(policy)); if (m != p) LOG("RTMAP prioridad %d -> %d (policy %d)", p, m, policy); return m; }
int sched_get_priority_max(int policy) { return rt_on() && rt_pol(policy) ? CAM_RT_PRIO_MAX : rt_host_max(policy); }
int sched_setscheduler(pid_t pid, int policy, const struct sched_param *p) {
    static int (*real)(pid_t, int, const struct sched_param *); if (!real) real = nextsym("sched_setscheduler");
    if (readable(p)) { struct sched_param c = { rt_conv(policy, p->sched_priority) }; return real(pid, policy, &c); }
    return real(pid, policy, p);
}
int pthread_setschedparam(pthread_t t, int policy, const struct sched_param *p) {
    static int (*real)(pthread_t, int, const struct sched_param *); if (!real) real = nextsym("pthread_setschedparam");
    if (readable(p)) { struct sched_param c = { rt_conv(policy, p->sched_priority) }; return real(t, policy, &c); }
    return real(t, policy, p);
}
int pthread_attr_setschedparam(pthread_attr_t *a, const struct sched_param *p) {
    static int (*real)(pthread_attr_t *, const struct sched_param *); if (!real) real = nextsym("pthread_attr_setschedparam");
    int pol = SCHED_OTHER; pthread_attr_getschedpolicy(a, &pol);  /* shortcut: la política del atributo puede fijarse después de la prioridad; entonces no se mapea, mejorar si algún hilo lo hace */
    if (readable(p)) { struct sched_param c = { rt_conv(pol, p->sched_priority) }; return real(a, &c); }
    return real(a, p);
}
/* THREADLOG=1 (diagnóstico, §5.36): registra osal_create_waitable_thread (entrada = libmpr/libXXX+off, retorno) y osal_exit_thread (quién sale); no cambia el comportamiento. */
static void thr_fn(const char *tag, void *a, int r, void *lr, unsigned m1, unsigned m5) { Dl_info di; const char *f = "?"; unsigned long o = 0;
    if (dladdr(a, &di) && di.dli_fname) { f = strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname; o = (unsigned long)a - (unsigned long)di.dli_fbase; }
    Dl_info dl; const char *lf = "?"; unsigned long lo = 0;
    if (dladdr(lr, &dl) && dl.dli_fname) { lf = strrchr(dl.dli_fname, '/') ? strrchr(dl.dli_fname, '/') + 1 : dl.dli_fname; lo = (unsigned long)lr - (unsigned long)dl.dli_fbase; }
    LOG("THREADLOG %s entrada=%s+%#lx ret=%d desde %s+%#lx modo=%u mascara=%#x", tag, f, o, r, lf, lo, m1, m5); }
int osal_create_waitable_thread(void *p, void *h) {
    static int (*real)(void *, void *); if (!real) real = nextsym("osal_create_waitable_thread");
    int r = real ? real(p, h) : -1;
    if (getenv("THREADLOG") && readable(p)) thr_fn("create", ((void **)p)[2], r, __builtin_return_address(0), ((unsigned *)p)[1], ((unsigned *)p)[5]);
    return r;
}
void osal_exit_thread(int c) {
    static void (*real)(int); if (!real) real = nextsym("osal_exit_thread");
    if (getenv("THREADLOG")) thr_fn("exit", 0, c, __builtin_return_address(0), 0, 0);
    if (real) real(c);
    for (;;) pause();
}
/* ModelManager::pushEvent(Event*): PUSHLOG=1 registra quién publica eventos de modelo (lr y primeras palabras del Event) */
int _ZN12ModelManager9pushEventEP5Event(void *mm, unsigned *ev) {
    static int (*real)(void *, void *);
    if (!real) real = nextsym("_ZN12ModelManager9pushEventEP5Event");
    if (getenv("PUSHLOG")) { static int n; if (n++ < 600) { unsigned long lr = (unsigned long)__builtin_return_address(0); Dl_info di; const char *lib = dladdr((void *)lr, &di) ? di.dli_fname : "?"; LOG("pushEvent lr=%lx (%s+%lx) ev=%08x %08x %08x %08x %08x", lr, lib, dladdr((void *)lr, &di) ? lr - (unsigned long)di.dli_fbase : 0, ev[0], ev[1], ev[2], ev[3], ev[4]); } }
    return real ? real(mm, ev) : 0;
}
/* ModelManager::acquireStatus/releaseStatus(int): PUSHLOG=1 registra quién fija el «estado» del sistema (0x4/0x5/0x7 0000…) */
int _ZN12ModelManager13acquireStatusEi(void *mm, int st) {
    static int (*real)(void *, int); if (!real) real = nextsym("_ZN12ModelManager13acquireStatusEi");
    if (getenv("PUSHLOG")) { unsigned long lr = (unsigned long)__builtin_return_address(0); Dl_info di; int ok = dladdr((void *)lr, &di); LOG("acquireStatus(%#x) lr=%lx (+%lx)", st, lr, ok ? lr - (unsigned long)di.dli_fbase : 0); }
    return real ? real(mm, st) : 0;
}
int _ZN12ModelManager13releaseStatusEi(void *mm, int st) {
    static int (*real)(void *, int); if (!real) real = nextsym("_ZN12ModelManager13releaseStatusEi");
    if (getenv("PUSHLOG")) { unsigned long lr = (unsigned long)__builtin_return_address(0); Dl_info di; int ok = dladdr((void *)lr, &di); LOG("releaseStatus(%#x) lr=%lx (+%lx)", st, lr, ok ? lr - (unsigned long)di.dli_fbase : 0); }
    return real ? real(mm, st) : 0;
}
/* G22-FECHA: reloj del anfitrión para las vistas cuando ModelClock no existe (docs/gui/g22-fecha-hora.md).
 * En el arnés el modelo `model/CLOCK` (`@M018`, id 0x18) NUNCA se instancia: la cadena de arranque de modelos se para
 * dentro de `Mi 00A` (ModelSalvage, espera la notificación «información de salvamento estable», §5.18s) y el bucle
 * `Ts`→`Md/Ms` que en la cámara real define y arranca todos los modelos (incluido `Md 018`/`Ms 018` del registro real
 * de mem-20261020) no llega a correr. La página «Ajuste fecha/hora → Fecha/Hora» pide la fecha por
 * ViewBase::getModelInfo("@M018", 0/1) y, al devolver 0, el widget PAS_BtnDateTime se queda en 0-0-0 0:00.
 * Cuando la llamada real FALLA, se rellena la misma lista que rellena ModelClock::onGetInfo (libObj+0x4f1250,
 * VERIFICADO sobre bytes: ParamList::add con las claves 0x100=válida y 0x101..0x106 = año, mes, día, hora, min, seg)
 * con la hora local del anfitrión — la MISMA fuente que la orden 2 de 0x90013d (date_local()). Si el modelo existe,
 * esto no se ejecuta. RELOJEMU=0 lo desactiva; RELOJINIT=1 da la fecha inicial de la NVRAM (como la orden 3 de
 * 0x900141) para la info 1. */
static int reloj_params(void *list, int info) {
    static int (*add)(void *, unsigned long, void *);
    if (!add) add = dlsym(RTLD_DEFAULT, "_ZN9ParamList3addEmP9ParamBase");
    Dl_info di; void *sym = lobj_h ? dlsym(lobj_h, "_ZN12ModelManager9pushEventEP5Event") : 0;
    if (!add || !sym || !dladdr(sym, &di) || !readable(list)) return 0;
    unsigned char *lb = (unsigned char *)di.dli_fbase;
    void (*ctor)(void *, int) = (void *)(lb + 0xf0fb0 + 1);   /* Param<int>(int):    el modelo lo usa para 0x101…0x106 (libObj+0x4f1388) */
    void (*ctbool)(void *, int) = (void *)(lb + 0xe50e8 + 1); /* PrmBool(bool) tipo 5: lo que la vista pide para 0x100 (viewUnified6+0x28ca8) */
    int v[6];  /* año, mes, día, hora, min, seg */
    /* info 1 = INITIAL_DATE_TIME, la fecha con la que la vista RECORTA `0x101…0x106` (`ViewDateSet`, viewUnified6+0x29558).
     * El recorte es CAMPO A CAMPO y satura al extremo contrario: `if (v > NVRAM) v = inicial; else if (v < inicial) v = NVRAM`
     * (0x29582…0x29594; NVRAM = 0x107004d = 2037-12-31 23:59:59 en `bk.tbl`, VERIFICADO). Basta que UN campo del reloj
     * actual quede por debajo del mismo campo de la fecha inicial para que ese campo salte al máximo de la NVRAM: medido,
     * con la inicial = primera «T» (01:50:17) y la actual 02:07, el minuto 7 < 50 salía como 59. Por eso la inicial es la
     * MEDIANOCHE del día del anfitrión: año/mes/día iguales y hora/min/seg a 0, nunca por encima de la fecha actual. */
    time_t tt = (time_t)date_local(); struct tm g; gmtime_r(&tt, &g);
    v[0] = g.tm_year + 1900; v[1] = g.tm_mon + 1; v[2] = g.tm_mday;
    v[3] = info == 1 ? 0 : g.tm_hour; v[4] = info == 1 ? 0 : g.tm_min; v[5] = info == 1 ? 0 : g.tm_sec;
    if (info == 1 && getenv("RELOJINIT")) {  /* fecha inicial de la NVRAM, igual que la orden 3 de 0x900141 (direct_service) */
        static const unsigned ids[] = { 0x90000e, 0x90000f, 0x900008, 0x900004, 0x900006, 0x900007, 0x900009 };
        unsigned l = 0, *d; int y = 0;
        for (int i = 0; i < 7; i++) { if (!(d = bk_find(ids[i], &l))) return 0;  /* año = 0x90000e + 0x90000f (libObj+0xb58cba) */
            int x = l > 2 ? *(unsigned short *)d : *(unsigned char *)d;
            if (i == 0) y = x; else if (i == 1) y += x; else v[i - 1] = x; }
        v[0] = y;
    }
    void *p; if (!(p = calloc(1, 0x10))) return 0;
    ctbool(p, getenv("RELOJ100") ? (int)hexv(getenv("RELOJ100"), 0) : 1); add(list, 0x100, p);  /* 0x100 = PrmBool (tipo 5, el que pide la vista) y valor 1: la vista exige que no sea 0 (0x28cb0…0x28cba) para rellenar la fecha. RELOJ100=n lo cambia para medir */
    for (int i = 0; i < 6; i++) { if (!(p = calloc(1, 0x10))) return 0; ctor(p, v[i]); add(list, (unsigned long)(0x101 + i), p); }
    efp("[shim] G22-FECHA reloj del anfitrión para la vista (info %d): %04d-%02d-%02d %02d:%02d:%02d\n", info, v[0], v[1], v[2], v[3], v[4], v[5]);
    return 1;
}
/* G22-ESTADO-CAMARA (batería): el icono `ACT_IconBattery` (viewUnified2+0x2758b8 → +0x275530) pide `getModelInfo("model/POWER", 0)`
 * y `(…, 1, filtro 0x107)`, y en el arnés nadie alimenta ese modelo, así que no se pinta. Rellenarlo desde el anfitrión se probó y NO
 * sirve: el icono no llega a instanciarse y el modelo no se pide nunca (0 de 37 222 `getModelInfo` en un arranque) — claves, umbrales y
 * medidas en docs/gui/g22-estado-camara.md §9. Para pintarlo hace falta que el layout cree el widget (o `M model/POWER` antes de abrir la
 * vista), no un relleno del shim. Lo que SÍ queda es el repintado del invitado tras `B`/`U` (abajo). */
/* ViewBase::getModelInfo(nombre, info, lista, filtro): las vistas piden datos de modelo por aquí (PLT → este símbolo antes que libObj). GMILOG=1 registra cada petición y su resultado. */
int _ZN8ViewBase12getModelInfoEPKciP9ParamListPKS2_(void *self, const char *name, int info, void *list, const void *flt) {
    static int (*real)(void *, const char *, int, void *, const void *);
    if (!real) real = nextsym("_ZN8ViewBase12getModelInfoEPKciP9ParamListPKS2_");
    int r = real ? real(self, name, info, list, flt) : 0;
    const char *re = getenv("RELOJEMU");  /* RELOJEMU=0 lo apaga (para medir el «antes» en la misma sesión) */
    if (!r && real && readable(name) && (!strcmp(name, "@M018") || !strcmp(name, "model/CLOCK")) && (info == 0 || info == 1) && !(re && re[0] == '0')) {  /* G22-FECHA: ModelClock no existe en el arnés; se responde con el reloj del anfitrión (ver reloj_params) */
        static unsigned n; if (reloj_params(list, info)) { r = 1; if (n++ < 20) LOG("getModelInfo(%s, %d) -> 1 (reloj del anfitrión, G22-FECHA)", name, info); } }
    if (real && r && getenv("GMIPROBE2") && !strcmp(name, "model/ROOT") && info == 6) {  /* misma lista que la vista: info 1 y 7, y se restaura la 6 */
        static int n2; if (n2++ < 3) { int a = real(self, name, 1, list, flt), b = real(self, name, 7, list, flt), c = real(self, name, 6, list, flt); LOG("GMIPROBE2 misma lista: info1=%d info7=%d info6=%d", a, b, c); }
    }
    if (real && getenv("GMIPROBE") && !strcmp(name, "model/ROOT") && info == 6) {  /* una vez: prueba info 0..10 de model/ROOT con una lista propia */
        static int done; if (!done++) { void (*ctor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListC1Ev"), (*dtor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListD1Ev");
            if (ctor && dtor) for (int i = 0; i <= 10; i++) { char buf[256] = {0}; ctor(buf); int rr = real(self, name, i, buf, 0); LOG("GMIPROBE model/ROOT info %d -> %d", i, rr); dtor(buf); } }
    }
    if (!r && real && getenv("GMIDRAIN") && !strcmp(name, "model/ROOT")) {  /* GMIDRAIN=1: la vista pide un modelo que aún no existe → se vacía reentrantemente la cola de Appframework (hasPending 0x7eec8c / pop 0x7ef940 / dispatch 0x7eed0c) y se reintenta */
        static unsigned char *app; static int tries; void **pvm = lobj_h ? dlsym(lobj_h, "pViewManager") : 0;
        unsigned char *base = lobj_h ? (unsigned char *)dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci") - 0x1251fd : 0;
        if (base && pvm && *pvm && tries++ < 3) {
            void *vm = *pvm, *mm = *(void **)((char *)vm + 0x18);
            if (!app) { app = (unsigned char *)app_sys; LOG("GMIDRAIN AppSystem=%p (hace falta TRACEFN=7eed0c)", app); }
            if (app) { int (*pend)(void *) = (int (*)(void *))(base + 0x7eec8c + 1); void *(*pop)(void *) = (void *(*)(void *))(base + 0x7ef940 + 1); void (*disp)(void *, void *) = (void (*)(void *, void *))(base + 0x7eed0c + 1);
                unsigned (*gdest)(void *) = dlsym(lobj_h, "_ZN5Event7getDestEv"); void *stash[256]; int ns = 0, n = 0, nd = 0;
                while (n < 400 && pend(app)) { void *ev = pop(*(void **)(app + 0x10)); n++; unsigned d = gdest ? gdest(ev) : 0xff;
                    if (d == 2) { disp(app, ev); nd++; } else if (ns < 256) stash[ns++] = ev; }  /* solo eventos puros de ModelManager (dest 2): los de ViewManager reentrantes derriban el proceso */
                { int (*pe)(void *, void *) = nextsym("_ZN12ModelManager9pushEventEP5Event"); for (int k = 0; k < ns; k++) pe(mm, stash[k]); }
                LOG("GMIDRAIN despachados=%d reencolados=%d", nd, ns);
                r = real(self, name, info, list, flt); LOG("GMIDRAIN %d eventos; getModelInfo(%s,%d) -> %d", n, name, info, r); }
        }
    }
    if (!r && real && getenv("GMIRETRY")) for (int k = 0; k < 20 && !r; k++) { usleep(50000); r = real(self, name, info, list, flt); if (r) LOG("getModelInfo(%s, %d) acierta en el reintento %d", name, info, k + 1); }  /* ¿carrera con la inicialización del modelo? */
    /* G22-ZOOM (diagnóstico): la fila «Ajuste de zoom» pide «model/CAMERA» y recibe 0 (docs/gui/g22-ajuste-zoom.md §8.2).
     * `@M00B` ES `ModelCamera` (medido por los AttachInfoEvent de la vista de disparo, docs/gui/g22-avcam-puente.md), así que
     * aquí se prueba el MISMO modelo por su nombre corto, con la lista y el filtro de la vista. GMIPROBE3=1 solo registra. */
    if (!r && real && getenv("GMIPROBE3") && readable(name) && !strcmp(name, "model/CAMERA")) {
        static unsigned n3; int r3 = real(self, "@M00B", info, list, flt);
        if (n3++ < 20) LOG("GMIPROBE3 %s info %#x -> %d; @M00B -> %d", name, info, r, r3);
        if (r3 && getenv("ZOOMALIAS")) { r = r3; if (n3 < 40) LOG("ZOOMALIAS: %s info %#x servida como @M00B", name, info); }
    }
    if (r && info == 64 && list && getenv("GMIFORCE64") && readable(name) && !strcmp(name, "@M00A") && readable(list)) {  /* EXPERIMENTO G22-PBMEDIA: fuerza a 1 el parametro 0x40 del medio (la vista de reproduccion lo lee como booleano en viewUnified3+0x3c1a0); NO es un dato medido de la camara */
        unsigned *vec = *(unsigned **)list; if (readable(vec)) { unsigned *a = (unsigned *)(unsigned long)vec[0], *e = (unsigned *)(unsigned long)vec[1];
            for (; a && a < e && readable(a); a++) { unsigned *q = (unsigned *)(unsigned long)*a; if (readable(q) && q[2] == 0x40) { LOG("GMIFORCE64 @M00A,64 param 0x40: %u -> 1", q[3]); q[3] = 1; } } } }
    if (getenv("GMILOG")) { static int n; if (n++ < 400) LOG("getModelInfo(%s, %d) -> %d", name, info, r);
        if (getenv("GMICALLER") && strcmp(name, "model/ROOT") && strcmp(name, "model/INH_WRAPPER")) { static int nc; char d[96]; wl_desc(__builtin_return_address(0), d, sizeof d); if (nc++ < 200) LOG("getModelInfo(%s, %d) llamado desde %s", name, info, d); } }  /* GMICALLER=1: quién pide cada dato (excluye las peticiones de raíz, que son ruido) */
    if (r) gmi_dump(name, info, list);
    return r;
}
void *dlsym(void *h, const char *n) {  /* DLSYMLOG=1: símbolos que pide la UI (p. ej. «<Vista>ToInstance», initializeViewConfig) */
    static void *(*d)(void *, const char *); static int lg = -1;
    if (!d) d = dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.4");
    if (lg < 0) lg = getenv("DLSYMLOG") != 0;
    void *r = d(h, n);
    if (lg && n && h != RTLD_NEXT) LOG("dlsym(%s) -> %p", n, r);
    /* VISOR (G22 fila 14): la fábrica de ModelDisplay solo asigna otro objeto (0x51d834: operator new(0x20c) + ctor),
     * así que el mango del modelo vivo solo puede venir de quien la llame. Esta línea dice si el firmware la pide
     * por dlsym (como hace con <Vista>ToInstance); si aparece, el siguiente paso es capturar el puntero que devuelve. */
    { const char *vq = n; if (vq && strstr(vq, "ModelDisplayToInstance")) LOG("VISOR: el firmware pide ModelDisplayToInstance por dlsym -> %p", r); }
    { const char *e = getenv("DLSYMSTACK"); if (e && n && strstr(n, e)) raise(SIGUSR1); }  /* pila del que pide ese símbolo */
    return r;
}
/* ANDROIDFS=1 (T98, opt-in): en la cámara /android/data/{data,system} están montados y libSyncAndroid los desmonta en su fase inact («In 155_SyncAndroid_inact»); el arnés no tiene el almacén de Android,
 * el umount falla («error umount data/data») y sus_android aborta im.elf. Dato verificado que cambia: ahí el umount funciona.
 * shortcut: no hay montaje real; solo se da por buen el umount de /android/*, mejorar si algún día se emula el almacén de Android. */
/* ANDROIDFS=real (WBI): sin falsear; im.sh monta /android/data (tmpfs) y mount() convierte /dev/ramN en tmpfs anidado, así umount devuelve lo que daría la cámara (EBUSY con montajes anidados). Otro valor no vacío = el modo falso histórico. */
static int androidfs_real(void) { const char *e = getenv("ANDROIDFS"); return e && !strcmp(e, "real"); }
static int androidfs_fake(void) { const char *e = getenv("ANDROIDFS"); return e && *e && strcmp(e, "real"); }
int osal_wait_thread_exit(unsigned id) {
    static int (*real)(unsigned); if (!real) real = nextsym("osal_wait_thread_exit");
    int r; __sync_fetch_and_add(&join_pending, 1); dev_evt = time(0); LOG("osal_wait_thread_exit(%#x) espera", id); r = real ? real(id) : 0; __sync_fetch_and_sub(&join_pending, 1); LOG("osal_wait_thread_exit(%#x) -> %d", id, r); return r;
}
int umount(const char *t) {
    static int (*um)(const char *);
    if (!um) um = nextsym("umount");
    int r = -1;
    if (getenv("ANDROIDBUSY") && t && !strcmp(t, "/android/data")) { r = -1; errno = EBUSY; }  /* dato medido en cámara (boottime-cuelgue-syncandroid-sus.txt:259-270): errno 16 en los 11 intentos; el proceso que retiene el vfat no se conoce */
    else if (androidfs_fake() && t && (strstr(t, "/android") || strstr(t, "data/data") || strstr(t, "data/system"))) r = 0;  /* ruta relativa o absoluta */
    else r = um(t);
    LOG("umount(%s) -> %d errno=%d", t ? t : "(null)", r, r ? errno : 0); return r;
}
int umount2(const char *t, int f) { (void)f; return umount(t); }
/* ANDROIDFS=1: res_load_backup de libSyncAndroid monta /dev/ram8 y /dev/ram9 en data/data y data/system; si mount falla (-1) la biblioteca llama a abort() (T101, MEDIDO: «mount_fs: ERROR: Mount data/data(-1)» y ABORT).
 * shortcut: mount «bueno» sin montar nada; mejorar si se emula el almacén de Android. */
int mount(const char *src, const char *t, const char *fs, unsigned long fl, const void *d) {
    static int (*mt)(const char *, const char *, const char *, unsigned long, const void *);
    if (!mt) mt = nextsym("mount");
    int r;
    if (androidfs_fake() && t && (strstr(t, "/android") || strstr(t, "data/data") || strstr(t, "data/system"))) r = 0;
    else if (androidfs_real() && src && !strncmp(src, "/dev/ram", 8)) r = mt("tmpfs", t, "tmpfs", 0, "");  /* shortcut: /dev/ramN ext2 → tmpfs (importa el montaje anidado, no el contenido); mejorar con ext2 real vía loop */
    else r = mt(src, t, fs, fl, d);
    LOG("mount(%s, %s, %s) -> %d errno=%d", src ? src : "(null)", t ? t : "(null)", fs ? fs : "(null)", r, r ? errno : 0); return r;
}
int system(const char *c) {
    static int (*sy)(const char *);
    if (!sy) sy = nextsym("system");
    int r = sy(c); LOG("system(%s) -> %d", c ? c : "(null)", r); return r;
}

/* Mapeos anónimos de dispositivos no modelados (para MEMSCAN: qué áreas ha escrito la UI) */
static void memscan(void) {
    for (int k = 0; k < nam; k++) {
        unsigned char *b = amaps[k].p; size_t nz = 0, first = (size_t)-1, last = 0;
        for (size_t o = 0; o < amaps[k].len; o += 4096) {
            size_t n = amaps[k].len - o < 4096 ? amaps[k].len - o : 4096, j = 0;
            while (j < n && !b[o + j]) j++;
            if (j < n) { nz++; if (first == (size_t)-1) first = o; last = o; }
        }
        efp("[shim] MEMSCAN %s off=%#lx len=%#zx base=%p págs no nulas=%zu [%#zx..%#zx]\n", amaps[k].dev, amaps[k].off, amaps[k].len, amaps[k].p, nz, first == (size_t)-1 ? 0 : first, last);
    }
}
/* REGTRAP=1: las ventanas de registros de la GPU (/dev/dmpgles2 y /dev/mem off=1, 0x20000 B) se mantienen en PROT_NONE; cada acceso falla, se registra
 * (tid, PC, dirección, lectura/escritura) y se abre la ventana 1,5 ms; el hilo de trampa registra además los cambios de contenido (escrituras con su valor).
 * Sirve para saber qué registros consulta el controlador de libObj (p. ej. para decidir que un trabajo terminó). */

static unsigned libobj_off(void *ra);
static struct { unsigned char *p; size_t len; unsigned snap[0x8000]; } rtw[2]; static int nrtw; static struct sigaction rt_old;
static void rt_segv(int sig, siginfo_t *si, void *ctx) {
    ucontext_t *uc = ctx; unsigned char *a = si->si_addr; static int n;
    for (int k = 0; k < nrtw; k++) if (a >= rtw[k].p && a < rtw[k].p + rtw[k].len) {
        static unsigned long seenk[512]; static int nseen; unsigned long key = ((unsigned long)k << 28) ^ ((unsigned long)(a - rtw[k].p) << 12) ^ (uc->uc_mcontext.arm_pc & 0xfff) ^ (((uc->uc_mcontext.error_code >> 11) & 1) << 27); int dup = 0;
        for (int q = 0; q < nseen; q++) if (seenk[q] == key) dup = 1;
        if (!dup && nseen < 512) { seenk[nseen++] = key; n = 0; } else n = 2000;
        if (n++ < 1500) efp("[shim] REGTRAP tid %ld %s w%d+%#lx pc=libObj+%#x lr=libObj+%#x\n", (long)syscall(224), (uc->uc_mcontext.error_code & (1 << 11)) ? "ESC" : "LEC", k, (unsigned long)(a - rtw[k].p), libobj_off((void *)uc->uc_mcontext.arm_pc), libobj_off((void *)uc->uc_mcontext.arm_lr));
        if (k == 0 && a >= rtw[0].p + 0x1000 && a < rtw[0].p + 0x2000) gpu_kick(gw0 ? gw0[0x1804 / 4] : 0);  /* timbre de la GPU (GPUEMU) visto desde REGTRAP */
        mprotect(rtw[k].p, rtw[k].len, PROT_READ | PROT_WRITE); return;
    }
    sigaction(SIGSEGV, &rt_old, 0);  /* no es nuestra: el manejador previo (pila) al reintentar */
}
static void *rt_thread(void *a) {
    (void)a; for (;;) {
        usleep(60);
        for (int k = 0; k < nrtw; k++) {
            unsigned *w = (unsigned *)rtw[k].p; size_t nw = rtw[k].len / 4;
            for (size_t i = 0; i < nw; i++) if (w[i] != rtw[k].snap[i]) { static int m; if (m++ < 800) efp("[shim] REGTRAP w%d+%#zx: %#x -> %#x\n", k, i * 4, rtw[k].snap[i], w[i]); rtw[k].snap[i] = w[i]; }
            mprotect(rtw[k].p, rtw[k].len, PROT_NONE);
        }
    }
    return 0;
}
/* GPUEMU (activo por defecto; GPUEMU=0 lo desactiva): GPU de DMP mínima. Ventanas: gw0 = registros del motor (/dev/mem off=1, mapa externo de la PICA:
 * 0x10–0x1c relleno de memoria, 0xc00–0xc28 display transfer/TextureCopy, 0x1800/0x1804 lista de órdenes), gw1 = página compartida de /dev/dmpgles2
 * (+4 cabeza y +0x10 cuenta de la cola de ejecución que vacía el planificador de libObj, 0x6c60e0; +0xc trabajo en curso; +0x14 estado, 2 = inactiva;
 * +0xe8 tabla de 0x320 trabajos de 0x8c B). Relleno y transferencias se ejecutan al escribir el registro de inicio (gpu_exec); por cada lista
 * (+0x1804) el estado pasa a «ocupada» (1) GPUEMU_MS ms y vuelve a 2. Hasta §5.18y se «avisaba del fin» escribiendo +4/+0x10: eso reencolaba el
 * trabajo 0 (un relleno) y atascaba o rompía la cola (§5.18z). Las listas se dibujan aquí solo con GPURAST/LIVE (gpu_draw); si no, GPUDUMP + gpu_raster.py. */
static unsigned char *phys2p(unsigned phys) {  /* fase → dirección en nuestras áreas anónimas de /dev/stream y /dev/mem */
    for (int k = 0; k < nam; k++) { unsigned long o = (unsigned long)amaps[k].off; if ((!strstr(amaps[k].dev, "stream") && !strstr(amaps[k].dev, "mem")) || o < 0x80000000ul) continue; if (phys >= o && phys < o + amaps[k].len) return (unsigned char *)amaps[k].p + (phys - o); }
    return 0;
}
static unsigned char *phys2pn(unsigned a, unsigned n) { unsigned char *p = phys2p(a), *q = n ? phys2p(a + n - 1) : p; return p && q == p + n - 1 ? p : 0; }  /* área contigua de n B */
static long long fdiv_ll(long long a, long long b) {  /* ⌊a/b⌋ con b > 0 sin libgcc (no hay __aeabi_ldivmod): estimación en double y ajuste exacto */
    long long q = (long long)((double)a / (double)b); while (q * b > a) q--; while ((q + 1) * b <= a) q++; return q;
}
static const unsigned char tile_mx[8] = {0, 1, 4, 5, 16, 17, 20, 21}, tile_my[8] = {0, 2, 8, 10, 32, 34, 40, 42};  /* bits de x en 0,2,4 y de y en 1,3,5 del orden de Morton */
static unsigned tile_off(unsigned x, unsigned y, unsigned w) {  /* mosaico 8×8 en orden de Morton (PICA), en píxeles */
    return ((y >> 3) * (w >> 3) + (x >> 3)) * 64 + tile_mx[x & 7] + tile_my[y & 7];
}
/* Relleno: 0x10 inicio>>3, 0x14 fin>>3, 0x18 valor, 0x1c control (bit 0 inicio; bits 8-9 ancho 0=16, 1=24, 2=32 bits).
 * Transferencia: 0xc00 origen>>2, 0xc04 destino>>2, 0xc08/0xc0c tamaño de salida/entrada (w | h<<16), 0xc10 indicadores (bit 0 volteo vertical,
 * bit 1 entrada lineal → salida en mosaico, si no mosaico → lineal; bit 3 TextureCopy; bits 8-10/12-14 formato de entrada/salida, 0 RGBA8,
 * 1 RGB8, resto 16 bits), 0xc18 bit 0 inicio; TextureCopy: 0xc20 bytes, 0xc24/0xc28 línea de entrada/salida = ancho | hueco<<16 en unidades de 16 B. */
static volatile unsigned live_da, live_w, live_h, live_seq;
static void gpu_exec1(unsigned off, unsigned val);
static void gpu_exec(unsigned off, unsigned val) { if (gw0 && (val & 1) && !getenv("NOGPUSYNC")) gpu_sync(); unsigned t0 = now_us(); gpu_exec1(off, val); st_gpu += now_us() - t0; }
/* 1 si las páginas de [p, p+n) están mapeadas: las áreas anónimas de /dev/stream no son contiguas en el anfitrión y un relleno o copia que las cruce caía con SIGSEGV (G75 T61) */
static int mapeado(const void *p, unsigned n) {
    unsigned char v; unsigned long a = (unsigned long)p & ~0xfffUL, e = (unsigned long)p + n;
    for (; a < e; a += 0x1000) if (mincore((void *)a, 1, &v)) return 0;
    return 1;
}
static void gpu_exec1(unsigned off, unsigned val) {
    volatile unsigned *r = gw0; if (!r || !(val & 1)) return;
    if (off == 0x1c) {
        unsigned a = r[0x10 / 4] << 3, n = (r[0x14 / 4] << 3) - a, v = r[0x18 / 4], wd = (val >> 8) & 3; unsigned char *p = phys2pn(a, n);
        if (!p || n > 0x4000000 || !mapeado(p, n)) { efp("[shim] GPUEMU relleno %#x+%#x fuera de área\n", a, n); return; }
        if (wd == 0 && !((unsigned long)p & 1)) for (unsigned i = 0; i < n / 2; i++) ((unsigned short *)p)[i] = v;  /* 16 y 32 bits por palabras (TCG) */
        else if (wd == 2 && !((unsigned long)p & 3)) for (unsigned i = 0; i < n / 4; i++) ((unsigned *)p)[i] = v;
        else for (unsigned i = 0; i < n; i += wd + 2) for (unsigned b = 0; b < wd + 2 && i + b < n; b++) p[i + b] = v >> (8 * b);
    } else if (off == 0xc18) {
        unsigned fl = r[0xc10 / 4], sa = r[0xc00 / 4] << 2, da = r[0xc04 / 4] << 2;
        if (fl & 8) {
            unsigned n = r[0xc20 / 4], iw = (r[0xc24 / 4] & 0xffff) * 16, ig = (r[0xc24 / 4] >> 16) * 16, ow = (r[0xc28 / 4] & 0xffff) * 16, og = (r[0xc28 / 4] >> 16) * 16;
            if (!iw) iw = n; if (!ow) ow = n;
            unsigned char *s = phys2pn(sa, n / iw * (iw + ig)), *d = phys2pn(da, n / ow * (ow + og));
            if (s && d && n / iw * (iw + ig) && !(mapeado(s, n / iw * (iw + ig)) && mapeado(d, n / ow * (ow + og)))) { efp("[shim] GPUEMU TextureCopy %#x→%#x fuera de lo mapeado\n", sa, da); return; }
            if (!s || !d) { efp("[shim] GPUEMU TextureCopy %#x→%#x (%#x B) fuera de área\n", sa, da, n); return; }
            if (getenv("GPUTRACE")) { unsigned nz = 0; for (unsigned i = 0; i < n; i++) nz += s[i] != 0; efp("[shim] GPUEMU TextureCopy %#x→%#x %#x B (origen no nulo %u B)\n", sa, da, n, nz); }
            if (iw == ow) { for (unsigned k = 0; k < n; k += iw, s += iw + ig, d += ow + og) memcpy(d, s, n - k < iw ? n - k : iw); }  /* mismo ancho de línea: una copia por línea */
            else for (unsigned k = 0, si = 0, di = 0; k < n; k++) { d[di++] = s[si++]; if ((k + 1) % iw == 0) si += ig; if ((k + 1) % ow == 0) di += og; }
            return;
        }
        static const unsigned char bpp[8] = {4, 3, 2, 2, 2, 2, 2, 2};
        unsigned iw = r[0xc0c / 4] & 0xffff, ih = r[0xc0c / 4] >> 16, ow = r[0xc08 / 4] & 0xffff, oh = r[0xc08 / 4] >> 16, b = bpp[(fl >> 8) & 7];
        /* el lado en mosaico ocupa tiles de 8x8 completos: con medidas no múltiplo de 8 el bucle escribía hasta el relleno y caía (G75 T61, MOVIE en frío) */
        unsigned isz = (fl & 2 ? iw * ih : ((iw + 7) & ~7u) * ((ih + 7) & ~7u)) * b, osz = (fl & 2 ? ((ow + 7) & ~7u) * ((oh + 7) & ~7u) : ow * oh) * b;
        unsigned char *s = phys2pn(sa, isz), *d = phys2pn(da, osz);
        if (s && d && !(mapeado(s, isz) && mapeado(d, osz))) { efp("[shim] GPUEMU transferencia %#x→%#x fuera de lo mapeado: fl=%#x %ux%u→%ux%u (descartada)\n", sa, da, fl, iw, ih, ow, oh); return; }
        if (!s || !d || b != bpp[(fl >> 12) & 7]) { efp("[shim] GPUEMU transferencia %#x→%#x fl=%#x sin modelar\n", sa, da, fl); return; }  /* shortcut: sin conversión de formato ni escalado */
        if (getenv("GPUTRACE")) { unsigned nz = 0; for (unsigned i = 0; i < iw * ih * b; i++) nz += s[i] != 0; efp("[shim] GPUEMU DT %#x→%#x %ux%u→%ux%u fl=%#x origen no nulo=%u B\n", sa, da, iw, ih, ow, oh, fl, nz); }
        unsigned w = iw < ow ? iw : ow, h = ih < oh ? ih : oh;
        for (unsigned y = 0; y < h; y++) {  /* una fila: lado en mosaico por (y>>3) y tablas de Morton, lado lineal por filas; 16 y 32 bits por palabras */
            unsigned ly = fl & 1 ? h - 1 - y : y, tb = (y >> 3) * ((fl & 2 ? ow : iw) >> 3) * 64 + tile_my[y & 7];
            unsigned short *d2 = (unsigned short *)d, *s2 = (unsigned short *)s; unsigned *d4 = (unsigned *)d, *s4 = (unsigned *)s;
            for (unsigned x = 0; x < w; x++) {
                unsigned t = tb + (x >> 3) * 64 + tile_mx[x & 7], di = fl & 2 ? t : ly * ow + x, si = fl & 2 ? ly * iw + x : t;
                if (b == 2) d2[di] = s2[si]; else if (b == 4) d4[di] = s4[si]; else memcpy(d + di * b, s + si * b, b);
            }
        }
        if (da >> 24 == 0xb4 && !(fl & 2)) { live_da = da; live_w = w; live_h = h; live_seq++; fut_wake(&live_seq); if (wl_on()) efp("[shim] WAITLOG %.2f copia a pantalla seq=%u\n", wl_ts(), live_seq); }  /* LIVE: copia a la pantalla (0xb4000000/0xb4096000) = fotograma presentado */
    }
}
/* GPURAST=1 (o LIVE): dibuja cada lista en el búfer de color como gpu_raster.py (§5.18z): estado hasta el primer 0x202, tira de N vértices de 0x40 B
 * (pos f0-f1, color f3-f6, UV f7-f8, afín f9-f14), textura 0x589/0x586/0x58f (4 RGBA4444, 8 A8; Morton 8×8), scissor 0x47/0x48, mezcla «sobre».
 * Búfer de color: 0x112 = dirección>>4, 0x113 = alto<<16 | ancho, RGBA4444 en mosaico con la y invertida (la copia 0x4401 voltea al presentar).
 * Bucle interno solo con enteros (en TCG la coma flotante de ARM se emula con softfloat); regla arriba-izquierda: sin doble mezcla en aristas compartidas.
 * shortcut: sin shaders ni combinadores (el marco de foco naranja sale aproximado), muestreo al más cercano; ampliar si una pantalla sale mal. */
#define DIV255(x) (((x) + 128 + (((x) + 128) >> 8)) >> 8)  /* x/255 redondeado, exacto en 0..65535, sin división (TCG) */
static void gpu_draw(unsigned list) {
    unsigned *w = (unsigned *)phys2p(list); if (!w) return;
    static unsigned r[0x800], cba, cbw = 640, cbh = 480; unsigned char set[0x800]; memset(set, 0, sizeof set);
    for (int i = 0; i < 20000; ) {
        unsigned h = w[i], v = w[i + 1], reg = h >> 16, ne = ((h >> 12) & 0xf) && (h & 0xfff) == 0x026 ? 5 : 1;
        if (((h >> 12) & 0xf) && reg < 0x800) { r[reg] = v; set[reg] = 1; if (reg == 0x202) break; }
        i += 1 + ne;
        if ((reg == 0x10 && v == 0x12345678) || (!h && !v)) return;
    }
    if (set[0x112]) cba = r[0x112] << 4;
    if (set[0x113]) { cbw = r[0x113] & 0xffff; cbh = r[0x113] >> 16; }
    unsigned n = r[0x202] & 0xfff;
    if (getenv("GPUDRAWLOG")) LOG("gpu_draw lista %#x: 202=%#x(set %d) n=%u 203=%d 216=%d 586=%#x(%d) 58f=%#x(%d) 589=%#x scissor %#x %#x", list, r[0x202], set[0x202], n, set[0x203], set[0x216], r[0x586], set[0x586], r[0x58f], set[0x58f], r[0x589], r[0x47], r[0x48]);
    if (!set[0x202] || r[0x202] >> 24 != 0x90 || n < 3 || n > 4095 || !set[0x203] || !set[0x216] || !cba || cbw > 2048 || cbh > 2048) return;
    unsigned short *cb = (unsigned short *)phys2pn(cba, cbw * cbh * 2), *ix = (unsigned short *)phys2p(r[0x203]); unsigned char *vx = phys2p(r[0x216]);
    if (!cb || !ix || !vx) return;
    unsigned tw = set[0x586] ? r[0x586] >> 16 : 0, th = set[0x586] ? r[0x586] & 0xffff : 0, fmt = set[0x58f] ? r[0x58f] : 0;
    unsigned tbpp = fmt == 4 ? 2 : fmt == 8 ? 1 : 0;
    unsigned char *tex = tw && th && tbpp ? phys2pn((r[0x589] << 3), tw * th * tbpp) : 0;
    int cx0 = 0, cy0 = 0, cx1 = (int)cbw, cy1 = (int)cbh;
    if (set[0x47] && set[0x48]) {
        short a = (short)(r[0x47] & 0xffff), b = (short)(r[0x47] >> 16), c = (short)(r[0x48] & 0xffff), d = (short)(r[0x48] >> 16);
        cx0 = 320 + a / 2; cy0 = 240 - d / 2; cx1 = 320 + c / 2; cy1 = 240 - b / 2;
        if (cx0 < 0) cx0 = 0; if (cy0 < 0) cy0 = 0; if (cx1 > (int)cbw) cx1 = cbw; if (cy1 > (int)cbh) cy1 = cbh;
    }
    static float sx[4096], sy[4096], at[4096][6];  /* u y v en texeles, r g b a en 0..255; solo gpu_thread dibuja. Las listas de marcos/9-slice llevan hasta ~450 vértices (con >64 se omitían: sin marco de foco) */
    for (unsigned k = 0; k < n; k++) {
        float *q = (float *)(vx + ix[k] * 0x40u);
        sx[k] = q[9] * q[0] + q[10] * q[1] + q[11]; sy[k] = q[12] * q[0] + q[13] * q[1] + q[14];
        at[k][0] = q[7] * tw; at[k][1] = q[8] * th; for (int c = 0; c < 4; c++) at[k][2 + c] = q[3 + c] * 255.f;
    }
    for (unsigned t = 0; t + 2 < n; t++) {
        int A = t, B = t + 1, C = t + 2;
        long long ax = (long long)(sx[A] * 16), ay = (long long)(sy[A] * 16), bx = (long long)(sx[B] * 16), by = (long long)(sy[B] * 16), qx = (long long)(sx[C] * 16), qy = (long long)(sy[C] * 16);
        long long area = (bx - ax) * (qy - ay) - (by - ay) * (qx - ax);
        if (!area) continue;
        if (area < 0) { long long tx = bx, ty = by; bx = qx; by = qy; qx = tx; qy = ty; int ti = B; B = C; C = ti; area = -area; }
        float fx0 = sx[A], fx1 = sx[A], fy0 = sy[A], fy1 = sy[A];
        if (sx[B] < fx0) fx0 = sx[B]; if (sx[C] < fx0) fx0 = sx[C]; if (sx[B] > fx1) fx1 = sx[B]; if (sx[C] > fx1) fx1 = sx[C];
        if (sy[B] < fy0) fy0 = sy[B]; if (sy[C] < fy0) fy0 = sy[C]; if (sy[B] > fy1) fy1 = sy[B]; if (sy[C] > fy1) fy1 = sy[C];
        int x0 = (int)fx0 - 1, x1 = (int)fx1 + 2, y0 = (int)fy0 - 1, y1 = (int)fy1 + 2;
        if (x0 < cx0) x0 = cx0; if (y0 < cy0) y0 = cy0; if (x1 > cx1) x1 = cx1; if (y1 > cy1) y1 = cy1;
        if (x0 >= x1 || y0 >= y1) continue;
        /* aristas BC, CA, AB: E(P) = (q−p)×(P−p); dentro si las tres ≥ 0 (> 0 en aristas que no son arriba-izquierda) */
        long long ex[3] = {qx - bx, ax - qx, bx - ax}, ey[3] = {qy - by, ay - qy, by - ay}, ox[3] = {bx, qx, ax}, oy[3] = {by, qy, ay}, e0[3]; int bias[3];
        long long px0 = x0 * 16 + 8, py0 = y0 * 16 + 8;
        for (int e = 0; e < 3; e++) { e0[e] = ex[e] * (py0 - oy[e]) - ey[e] * (px0 - ox[e]); bias[e] = (ey[e] < 0 || (ey[e] == 0 && ex[e] > 0)) ? 0 : -1; }
        /* atributos: plano a + gx·x + gy·y en 16.16 desde el centro del píxel (x0, y0) */
        int base[6], gx[6], gy[6]; float fa = (float)area;
        for (int c = 0; c < 6; c++) {
            float va = at[A][c], vb = at[B][c], vc = at[C][c];
            float dx = (-(float)ey[0] * va - (float)ey[1] * vb - (float)ey[2] * vc) * 16 / fa, dy = ((float)ex[0] * va + (float)ex[1] * vb + (float)ex[2] * vc) * 16 / fa;
            float v0 = ((float)e0[0] * va + (float)e0[1] * vb + (float)e0[2] * vc) / fa;
            base[c] = (int)(v0 * 65536); gx[c] = (int)(dx * 65536); gy[c] = (int)(dy * 65536);
        }
        for (int y = y0; y < y1; y++) {
            /* tramo [i0, i1] de píxeles dentro de la fila: cada arista es lineal (e + bias − ey·16·i ≥ 0), se resuelve en vez de probar los píxeles del rectángulo envolvente */
            long long i0 = 0, i1 = x1 - x0 - 1;
            for (int k = 0; k < 3 && i0 <= i1; k++) {
                long long st = -ey[k] * 16, c0 = e0[k] + bias[k];
                if (st == 0) { if (c0 < 0) i1 = -1; }
                else if (st > 0) { if (c0 < 0) { long long l = fdiv_ll(-c0 + st - 1, st); if (l > i0) i0 = l; } }
                else if (c0 < 0) i1 = -1; else { long long h = fdiv_ll(c0, -st); if (h < i1) i1 = h; }
            }
            if (i0 <= i1) {
                unsigned a[6]; for (int c = 0; c < 6; c++) a[c] = (unsigned)base[c] + (unsigned)gx[c] * (unsigned)i0;
                unsigned short *row = cb; unsigned ty = cbh - 1 - y, rbase = (ty >> 3) * (cbw >> 3) * 64 + tile_my[ty & 7];
                /* textura RGBA4444 con color de vértice constante 255: modular por 255 es la identidad (DIV255(255·17·n) = 17·n) y un texel opaco se copia tal cual (DIV255(17·n·15) = n) */
                int wh = fmt == 4 && tex && !gx[2] && !gx[3] && !gx[4] && !gx[5] && (int)a[2] >> 16 == 255 && (int)a[3] >> 16 == 255 && (int)a[4] >> 16 == 255 && (int)a[5] >> 16 == 255;
                for (int x = x0 + (int)i0; x <= x0 + (int)i1; x++) {
                    unsigned tv = 0;
                    int sr = (int)a[2] >> 16, sg = (int)a[3] >> 16, sb = (int)a[4] >> 16, sa = (int)a[5] >> 16;
                    if (tex) {
                        int u = (int)a[0] >> 16, v = (int)a[1] >> 16; if (u < 0) u = 0; if (u >= (int)tw) u = tw - 1; if (v < 0) v = 0; if (v >= (int)th) v = th - 1;
                        unsigned o = tile_off(u, v, tw);
                        if (fmt == 8) sa = DIV255(sa * tex[o]);
                        else if (wh) { tv = ((unsigned short *)tex)[o]; sr = (tv >> 12) * 17; sg = ((tv >> 8) & 15) * 17; sb = ((tv >> 4) & 15) * 17; sa = (tv & 15) * 17; }
                        else { tv = ((unsigned short *)tex)[o]; sr = DIV255(sr * (int)(tv >> 12) * 17); sg = DIV255(sg * (int)((tv >> 8) & 15) * 17); sb = DIV255(sb * (int)((tv >> 4) & 15) * 17); sa = DIV255(sa * (int)(tv & 15) * 17); }
                    }
                    if (sa > 0) {
                        unsigned short *d = row + rbase + (x >> 3) * 64 + tile_mx[x & 7]; unsigned dv = *d;
                        if (wh && sa == 255) { *d = (unsigned short)tv; for (int c = 0; c < 6; c++) a[c] += gx[c]; continue; }
                        if (sa > 255) sa = 255;
                        if (sr > 255) sr = 255; if (sg > 255) sg = 255; if (sb > 255) sb = 255; if (sr < 0) sr = 0; if (sg < 0) sg = 0; if (sb < 0) sb = 0;
                        int orr = sr, og = sg, ob = sb, oa = 255;
                        if (sa < 255) {
                            int ia = 255 - sa, dr = (dv >> 12) * 17, dg = ((dv >> 8) & 15) * 17, db = ((dv >> 4) & 15) * 17, dA = (dv & 15) * 17;
                            orr = DIV255(sr * sa + dr * ia); og = DIV255(sg * sa + dg * ia); ob = DIV255(sb * sa + db * ia); oa = sa + DIV255(dA * ia);
                        }
                        *d = (unsigned short)(DIV255(orr * 15) << 12 | DIV255(og * 15) << 8 | DIV255(ob * 15) << 4 | DIV255(oa * 15));
                    }
                    for (int c = tex ? 0 : 2; c < 6; c++) a[c] += gx[c];
                }
            }
            for (int k = 0; k < 3; k++) e0[k] += ex[k] * 16;
            for (int c = 0; c < 6; c++) base[c] += gy[c];
        }
    }
}
/* LIVE=/dev/vportNp1 (G22-D, live.py): puerto virtio-serial con el anfitrión. Salida: cada fotograma presentado que cambia, cabecera
 * {«A6KF», ancho | alto << 16, listas, µs de dibujo, µs de relleno/copias, µs de LDEC (acumulados)} + RGBA4444 lineal. Entrada: «R» reenvía el fotograma; líneas «K clave valor índice» (hex) → mensaje {clave, 0, valor, 0, índice} a la cola del driver de entrada 0x7a0020 (§5.18z′). */
static int live_fd = -1; static volatile int live_force;
static pthread_mutex_t live_wm = PTHREAD_MUTEX_INITIALIZER;  /* los fotogramas y las líneas de WAITLOG comparten el puerto: no se mezclan */
static int wl_all(void) { if (wla_v < 0) wla_v = getenv("WAITLOG") && getenv("WLALL") ? 1 : 0; return wla_v; }  /* WLALL=1 (con WAITLOG): cada LOG del shim también va a shim.log, con hora */
static void wl_logfwd(const char *f, ...) {
    char b[400]; int o = snprintf(b, sizeof b, "%.2f ", wl_ts()); va_list v;
    if (getenv("TIDLOG")) o += snprintf(b + o, sizeof b - o, "[%ld] ", (long)syscall(224));  /* TIDLOG: el tid también en las líneas reenviadas (con WLALL no se sabía qué hilo hizo cada una: G22-CUELGUE) */
    va_start(v, f); o += vsnprintf(b + o, sizeof b - o - 2, f, v); va_end(v);
    if (o > (int)sizeof b - 2) o = sizeof b - 2; b[o++] = '\n';
    if (live_fd < 0) return; pthread_mutex_lock(&live_wm); write(live_fd, "\x01WL ", 4); write(live_fd, b, o); pthread_mutex_unlock(&live_wm);
}
static void wl_live(const char *b, int n) {  /* «\x01WL texto\n» ; trylock: efp se usa también en manejadores de señal */
    if (live_fd < 0) return;
    { int k = 0; while (pthread_mutex_trylock(&live_wm)) if (++k > 50) return; else usleep(1000); }  /* hasta 50 ms: un fotograma en curso retiene el puerto; así no se pierden líneas ni se bloquea un manejador de señal */
    write(live_fd, "\x01WL ", 4); write(live_fd, b, n); pthread_mutex_unlock(&live_wm);
}
static void live_msg(const char *tag, const char *txt, int n) {  /* «\x01TAG texto\n» al anfitrión; bloquea hasta tener el puerto (no se pierden cambios) */
    if (live_fd < 0) return;
    pthread_mutex_lock(&live_wm); write(live_fd, "\x01", 1); write(live_fd, tag, strlen(tag)); write(live_fd, " ", 1); write(live_fd, txt, n); write(live_fd, "\n", 1); pthread_mutex_unlock(&live_wm);
}
/* AVQ=qid_hex[,…] (puente con la LIRO VM del anfitrión, scripts/gui/avcam/puente.py): los mensajes que im.elf envía a esas colas de kernel (av-cam: CamMgr 0x30001)
 * viajan por el puerto LIVE como «\x01AVQ qid tam cabecera cuerpo» (hex); las respuestas llegan como línea «Q qid src cuerpo_hex» y se entregan como si las enviara el kernel. */
static struct { void *p; unsigned sz; } avq_ring[256]; static unsigned avq_n;
static void avq_rec(void *p, unsigned sz) { avq_ring[avq_n++ % 256].p = p; avq_ring[(avq_n - 1) % 256].sz = sz; }
static int avq_q(unsigned q) { const char *e = getenv("AVQ"); while (e && *e) { const char *n; unsigned v = hexv(e, &n); if (n == e) break; if (v == q) return 1; e = *n == ',' ? n + 1 : n; } return 0; }
static void avq_forward(unsigned q, const unsigned char *m) {
    unsigned sz = 0x40, k; for (k = 0; k < 256; k++) if (avq_ring[k].p == m) { sz = avq_ring[k].sz; }
    if (sz > 0x400) sz = 0x400;
    char *t = malloc(40 + 2 * (12 + sz)); int o = sprintf(t, "%x %x ", q, sz);
    for (k = 0; k < 12; k++) o += sprintf(t + o, "%02x", m[k - 12]);
    t[o++] = ' '; for (k = 0; k < sz; k++) o += sprintf(t + o, "%02x", m[k]);
    LOG("AVQ → anfitrión cola %#x tam %u", q, sz); live_msg("AVQ", t, o); free(t);
}
static unsigned avq_hex2(const char *p) { unsigned v = 0; for (int i = 0; i < 2; i++) { char c = p[i]; v = v * 16 + (c >= 97 ? c - 87 : c >= 65 ? c - 55 : c - 48); } return v; }
static struct { unsigned q; char *txt; } avq_pend[128]; static int avq_np; static pthread_mutex_t avq_pm = PTHREAD_MUTEX_INITIALIZER;
static int avq_deliver(unsigned q, const char *hd, const char *h, unsigned n) {  /* 1 = entregado */
    unsigned k; int df = n >= 8 && !memcmp(h + 8, "a0a0a0a0", 8);  /* respuesta dataflow: su emisor llama a rcv_msg después del envío, así que el buzón se crea ya */
    if (cb_find(q) < 0 && !is_dynq(q) && df) dynq_add(q);
    if (cb_find(q) < 0 && !is_dynq(q)) return 0;
    unsigned char *b = calloc(1, n + 0x240), *body = b + 0x20; for (k = 0; k < 12; k++) body[k - 12] = avq_hex2(hd + 2 * k);
    for (k = 0; k < n; k++) body[k] = avq_hex2(h + 2 * k);
    if (!body[-8]) body[-8] = (n + 12 + 31) / 32;
    if (cb_deliver(q, body)) { LOG("AVQ ← respuesta a %#x (callback) %u B", q, n); return 1; }
    pthread_mutex_lock(&mbx_m); for (k = 0; k < 16 && mbx[k].msg; k++); if (k < 16) { mbx[k].q = q; mbx[k].msg = body; mbx[k].order = ++mbx_next; } else { LOG("mbx lleno: AVQ a %#x perdida", q); free(b); }
    pthread_cond_broadcast(&mbx_c); pthread_mutex_unlock(&mbx_m); LOG("AVQ ← respuesta a %#x (buzón) %u B", q, n); return 1;
}
static void avq_inject(const char *ln) {  /* «Q qid cabecera_hex(12 B) cuerpo_hex»; sin receptor aún (cola que im.elf registrará después) queda pendiente, como en la cola del kernel */
    const char *e; unsigned q = hexv(ln, &e); const char *hd = e + 1; const char *h = strchr(hd, ' '); if (!h) return; h++;
    unsigned n = strlen(h) / 2; char *c = strdup(ln);
    if (avq_deliver(q, hd, h, n)) { free(c); return; }
    pthread_mutex_lock(&avq_pm);
    if (avq_np < 128) { avq_pend[avq_np].q = q; avq_pend[avq_np++].txt = c; LOG("AVQ ← %#x sin receptor todavía (pendiente, %u B)", q, n); } else { LOG("AVQ pendientes llenos: %#x perdido", q); free(c); }
    pthread_mutex_unlock(&avq_pm);
}
/* T85 (E2E-3): encabezado de 0x40 B del anillo de av-cam (phys 0x82d90000), que libObj mapea de /dev/mem; en la cámara es RAM compartida con av-cam. Aquí cada lado
 * tiene su copia: libObj escribe [4],[8],[c],[0x3c] (índices) → «AVH» al anfitrión (LIRO VM); av-cam escribe el resto ([0]=0x100…) → línea «H» → aquí.
 * shortcut: sondeo cada 20 ms (no hay trampa de escritura) y solo el encabezado, no las entradas del anillo; subir a trampa/compartición si av-cam lee entradas. */
static const int hdr_lo[4] = {1, 2, 3, 15};
static unsigned *hdr_p(void) { return (unsigned *)avhdr; }  /* no phys2p: el área de /dev/stream 0x80000000 cubre esa dirección y se encuentra antes */
static void *hdr_sync(void *a) {
    unsigned last[4] = {0, 0, 0, 0}; int first = 1; (void)a;
    for (;;) {
        usleep(20000); unsigned *h = hdr_p(); if (!h) continue;
        static unsigned prev[16]; if (memcmp(prev, h, sizeof prev)) { char d[200]; int q = 0; for (int w = 0; w < 16; w++) q += snprintf(d + q, sizeof d - q, "%x ", h[w]); memcpy(prev, h, sizeof prev); LOG("AVH encabezado %s", d); }  /* diagnóstico: todo el encabezado al cambiar */
        unsigned cur[4]; int i, ch = first; for (i = 0; i < 4; i++) { cur[i] = h[hdr_lo[i]]; if (cur[i] != last[i]) ch = 1; }
        if (ch) { char t[80]; int o = snprintf(t, sizeof t, "%x %x %x %x", cur[0], cur[1], cur[2], cur[3]); memcpy(last, cur, sizeof last); first = 0; live_msg("AVH", t, o); LOG("AVH → anfitrión %s", t); }
    }
}
static void hdr_start(void) { static int ya; if (ya++) return; pthread_t th; pthread_create(&th, 0, hdr_sync, 0); pthread_detach(th); }
static void hdr_inject(const char *hx) {  /* «H hex(0x40 B)»: los campos de av-cam; los de libObj se conservan */
    unsigned *h = hdr_p(); if (!h || strlen(hx) < 128) return;
    for (int i = 0; i < 16; i++) { if (i == 1 || i == 2 || i == 3 || i == 15) continue; unsigned v = 0; for (int k = 3; k >= 0; k--) v = v << 8 | avq_hex2(hx + 8 * i + 2 * k); h[i] = v; }
}
static void avq_flush(unsigned q) {  /* im.elf acaba de registrar/esperar en q: entrega lo que av-cam envió antes */
    if (!avq_np) return;
    pthread_mutex_lock(&avq_pm);
    for (int i = 0; i < avq_np; i++) if (avq_pend[i].q == q) {
        const char *e; hexv(avq_pend[i].txt, &e); const char *hd = e + 1; const char *h = strchr(hd, ' ') + 1;
        if (avq_deliver(q, hd, h, strlen(h) / 2)) { free(avq_pend[i].txt); avq_pend[i] = avq_pend[--avq_np]; i--; }
    }
    pthread_mutex_unlock(&avq_pm);
}
/* «F desp_hex a0 a1 a2 a3» (live.py /linea): llama en caliente a libObj+desp(a0..a3) en un hilo propio (diagnóstico: p. ej. el despachador de acciones de ModelStillRec, 69c608(this, id)) */
/* «Z msgid pid=val[,pid=val…]» (/linea): mensaje a ObjCamera con parámetros int, con las mismas funciones de libObj que el emisor 0x67b4b0
   y las cuevas g61/g68 (ObjMsg(0x3100, msgid) + ParamStd<int> + AddParam → objeto 8 → issue). Desde un hilo propio del shim ObjCamera no lo
   despacha (MEDIDO, G75 T22): queda pendiente y se envía dentro de la siguiente IssueCommandAsync de la UI, en su hilo, como una cueva. */
static void *msghot(void *a) { pthread_mutex_lock(&msg_pm); free(msg_pend); msg_pend = a; pthread_mutex_unlock(&msg_pm); LOG("Z pendiente: %s (sale con la próxima orden de la UI)", (char *)a); return 0; }
static void msg_send(char *a) {
    const char *e; char *ln = a; unsigned long msgid = hexv(ln, &e), ob = 8, cls = 0x3100;
    if (*e == ':') { ob = msgid; cls = hexv(e + 1, &e); msgid = *e == ':' ? hexv(e + 1, &e) : 0; }  /* «Z obj:clase:msgid …» (p. ej. 9:3900:301a = Effect); sin prefijo, ObjCamera 8:3100 */
    Dl_info di; void *sym = lobj_h ? dlsym(lobj_h, "_ZN12ModelManager9pushEventEP5Event") : 0;
    if (!sym || !dladdr(sym, &di)) { LOG("Z: sin base de libObj"); free(a); return; }
    unsigned long b = (unsigned long)di.dli_fbase; static unsigned char msg[64] __attribute__((aligned(8))), par[64] __attribute__((aligned(8)));
    void (*mk)(void *, unsigned long, unsigned long) = (void *)(b + 0xDE540), (*pint)(void *, long) = (void *)(b + 0xDF00C);
    void (*add)(void *, unsigned long, void *) = (void *)(b + 0xE01A8), (*dp)(void *) = (void *)(b + 0xDD7A8), (*dm)(void *) = (void *)(b + 0xDDD94);
    void *(*obj)(int) = (void *)(b + 0x42067C + 1); void (*issue)(void *, void *) = (void *)(b + 0xDC144);  /* PLT en ARM; OBJ_DE en Thumb */
    memset(msg, 0, sizeof msg); mk(msg, cls, msgid); int np = 0;
    while (*e == ' ' || *e == ',') { unsigned long pid = hexv(e + 1, &e); long v = *e == '=' ? (long)hexv(e + 1, &e) : 0; memset(par, 0, sizeof par); pint(par, v); add(msg, pid, par); dp(par); np++; LOG("Z   %#lx = %#lx", pid, v); }
    void *o = obj((int)ob); LOG("Z msgid %#lx (clase %#lx) con %d parámetros → objeto %lu %p", msgid, cls, np, ob, o); if (o) issue(o, msg); dm(msg); free(a);
}
static void *fnhot(void *a) {
    const char *e; char *ln = a; unsigned long off = hexv(ln, &e), v[4]; for (int k = 0; k < 4; k++) { v[k] = *e == ' ' ? hexv(e + 1, &e) : 0; }
    Dl_info di; void *sym = lobj_h ? dlsym(lobj_h, "_ZN12ModelManager9pushEventEP5Event") : 0;
    if (!sym || !dladdr(sym, &di)) { LOG("F: sin base de libObj"); free(a); return 0; }
    unsigned long (*f)(unsigned long, unsigned long, unsigned long, unsigned long) = (void *)((unsigned long)di.dli_fbase + off + 1);
    LOG("F libObj+%#lx(%#lx,%#lx,%#lx,%#lx) ...", off, v[0], v[1], v[2], v[3]); unsigned long r = f(v[0], v[1], v[2], v[3]); LOG("F -> %#lx", r); free(a); return 0;
}
/* «X modelo codigo_hex» (/linea): viewManagerIf::requestModelExecute(modelo, codigo, ParamList vacía) en caliente (diagnóstico: p. ej. «X model/STILL_REC 0») */
static void *rqhot(void *a) {
    char *ln = a, *sp = strchr(ln, ' '); unsigned long code = 0; if (sp) { *sp = 0; code = hexv(sp + 1, 0); }
    int (*rq)(const char *, unsigned long, void *) = lobj_h ? dlsym(lobj_h, "_ZN13viewManagerIf19requestModelExecuteEPKcmP9ParamList") : 0;
    void (*ctor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListC1Ev"); char *lb = calloc(1, 512);  /* en el montón: el receptor lo libera */
    if (rq && ctor) { ctor(lb); int rr = rq(ln, code, lb); LOG("X requestModelExecute(%s, %#lx) -> %d", ln, code, rr); } else LOG("X: sin requestModelExecute");
    free(a); return 0;
}
/* «P desp_hex n_hex» (/linea): vuelca n bytes de libObj+desp en el registro (diagnóstico de globales) */
static void *peekhot(void *a) {
    const char *e; char *ln = a; unsigned long off = hexv(ln, &e), n = *e == ' ' ? hexv(e + 1, &e) : 16; if (n > 64) n = 64;
    Dl_info di; void *sym = lobj_h ? dlsym(lobj_h, "_ZN12ModelManager9pushEventEP5Event") : 0;
    if (sym && dladdr(sym, &di)) { unsigned char *q = (unsigned char *)di.dli_fbase + off; char h[200]; int o = 0; for (unsigned long k = 0; k < n; k++) o += snprintf(h + o, sizeof h - o, "%02x", q[k]); LOG("P libObj+%#lx: %s", off, h); }
    free(a); return 0;
}
/* «G modelo [max]» (/linea): sondea viewManagerIf::getModelInfo(modelo, código 0…max) con una lista propia y
 * registra qué códigos responde y cuántos parámetros trae cada uno. Diagnóstico de G22-PBMODEL: separa «el modelo
 * no existe» de «existe pero no tiene el dato para ese código». No cambia nada del firmware (solo lee). */
static void lista_resumen(const char *name, unsigned code, void *list) {
    unsigned *vec = readable(list) ? *(unsigned **)list : 0, *b = 0, *e = 0;
    if (readable(vec)) { b = (unsigned *)(unsigned long)vec[0]; e = (unsigned *)(unsigned long)vec[1]; }
    int n = (b && e && e >= b && ((char *)e - (char *)b) < 4096) ? (int)(e - b) : 0;
    char s[500]; int o = 0; s[0] = 0;
    for (int k = 0; k < n && k < 12; k++) { unsigned *q = (unsigned *)(unsigned long)b[k];
        if (readable(q)) o += snprintf(s + o, sizeof s - o, "[%x/%x/%x] ", q[1], q[2], q[3]); }
    LOG("G   %s %#x: %d parametros %s", name, code, n, s);
}
static void *gmihot(void *a) {
    char *ln = a, *sp = strchr(ln, ' '); unsigned long max = 0x17; if (sp) { *sp = 0; max = hexv(sp + 1, 0); }
    int (*gmi)(const char *, unsigned, void *, const void *) = lobj_h ? dlsym(lobj_h, "_ZN13viewManagerIf12getModelInfoEPKciP9ParamListPKS2_") : 0;
    void (*ctor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListC1Ev"), (*dtor)(void *) = dlsym(RTLD_DEFAULT, "_ZN9ParamListD1Ev");
    if (!gmi || !ctor) { LOG("G: sin viewManagerIf::getModelInfo"); free(a); return 0; }
    LOG("G %s codigos 0…%#lx", ln, max);
    for (unsigned long c = 0; c <= max; c++) {
        char *lb = calloc(1, 512); ctor(lb);
        int rr = gmi(ln, (unsigned)c, lb, 0);
        LOG("G %s codigo %#lx -> %d", ln, c, rr);
        if (rr) lista_resumen(ln, (unsigned)c, lb);
        if (dtor) dtor(lb);
        free(lb);
    }
    free(a); return 0;
}
static void *startevhot(void *a) { startev(a); free(a); return 0; }
static void *acqhot(void *a) { acquire_status((int)hexv(a, 0)); free(a); return 0; }
static void *modelhot(void *a) { model_create(a); free(a); return 0; }
static void *openhot(void *a) {
    int (*ov)(const char *, int) = lobj_h ? dlsym(lobj_h, "_ZN13viewManagerIf8openViewEPKci") : 0;
    char *nm = a, *sp = strchr(nm, ' '); int arg = 0; const char *vista = nm, *nativo = getenv("OPENVIEWNATIVE");
    if (sp) { *sp = 0; arg = (int)hexv(sp + 1, 0); }
    else if (!strcmp(nm, "view/STLREC") && nativo && *nativo != '0' && vista_nativa_del_dial(&vista, &arg)) { }
    else arg = modo_caliente(nm);
    int r = ov ? ov(vista, arg) : -99; LOG("OPENHOT %s %#x -> %d", vista, arg, r); free(a); return 0;
}
/* MENU con un solo interruptor (G22-MENU): abrir el menú lo hace el shim (openView «@V00E»), porque con la vista de disparo activa el
 * driver entrega la tecla y la UI no lo abre. Cerrar lo hacía la UI al recibir la tecla, pero eso dependía de a quién llegase la pulsación
 * (medido 26-11-2026: la pulsación posterior a la apertura se perdía y hacía falta una tercera), así que también lo hace el shim: vuelve a
 * la vista de disparo con el modo del firmware (misma ruta que REDIAL). Una pulsación = un cambio, sin estado escondido en la UI. */
static void *menuhot(void *a) {
    if (a) { openhot(strdup("@V00E")); return 0; }  /* abre el menú (BASE_MENU 0x0E → SETTINGMENUX 0x7C) */
    return openhot(strdup("view/STLREC"));          /* lo cierra volviendo a la vista de disparo, igual que REDIAL */
}
/* REDIAL (G22-OSD-REFRESCO): al llegar la tecla del dial de modo (KEY_POS_MODE_DIAL 0x7025) el propio INVITADO vuelve a activar la vista de
 * disparo con el modo que da el firmware (OPENVIEWDIAL → CmnViewBigModelUtil::getRecViewFromDial, viewUnified2+0x19f004). Medido/estático: en
 * la cámara el icono de modo es el parámetro de apertura de la vista (viewUnified2+0x14068c → CmnViewBigModelUtil::setInitForRec, §5.31 del
 * informe del puente) y el id 0x15070050 NO tiene manejador en viewUnified*: los 12 sitios que lo citan son consultas de ParamList (el estado
 * del dial) y la conversión de id→constante. Antes la reapertura la hacía el anfitrión (Vm.gira → «O view/ROOT» + «O view/STLREC»); ahora la
 * pide el invitado al recibir la tecla, así que el anfitrión ya no reabre nada. REDIAL=0 lo apaga; REDIALROOT=1 añade el «O view/ROOT» previo. */
static int redial_on(void) { const char *r = getenv("REDIAL"); return r ? (*r != '0') : 1; }
static void *redialhot(void *a) {
    usleep(300000);  /* el driver de entrada actualiza el estado del dial en su hilo (libObj+0x806f88): consultarlo antes daría el modo anterior */
    if (getenv("REDIALROOT")) { char *r = strdup("view/ROOT"); openhot(r); usleep(200000); }
    return openhot(a);  /* openhot libera el nombre */
}
static void *sddump(void *a);
/* REPINT (G22-ESTADO-CAMARA): la batería y el jack USB se consultan al ACTIVAR la vista, no al llegar el mensaje —el nivel por
 * ACT_IconBattery::WidgetUpdateSync («model/POWER») y el jack por el execCheck de ViewRootPowerSw (`CheckerUSBAndClockReady` lee
 * `getInputEventStatus(0x15040010)`, literales en viewUnified2+0x17083c/0x1708cc/0x171a7c)—, así que cambiar `B`/`U` con la vista abierta no
 * repinta nada (medido: 0 px). Después de cambiar el estado, el propio INVITADO vuelve a activar la vista de disparo por la misma ruta que
 * REDIAL (`openView(view/STLREC)`, sin argumento: el modo lo da el firmware). Lo pide el shim, no el anfitrión: `live.py` sigue mandando solo
 * `B`/`U`. REPINT=0 lo apaga (es el control de la medida: mismo cambio de estado, sin reapertura); REPINTROOT=1 añade el `O view/ROOT` previo. */
static int repint_on(void) { const char *r = getenv("REPINT"); return r ? (*r != '0') : 1; }
static void *repinthot(void *a) {
    usleep(300000);  /* el hilo del driver de entrada (libObj+0x806f88) escribe el estado del jack después de recibir el mensaje */
    if (getenv("REPINTROOT")) { char *r = strdup("view/ROOT"); openhot(r); usleep(200000); }
    return openhot(a);  /* openhot libera el nombre */
}
static void repinta(const char *motivo) {
    if (!repint_on()) { LOG("REPINT %s: sin reapertura (REPINT=0)", motivo); return; }
    pthread_t th; char *nm = strdup("view/STLREC");
    if (pthread_create(&th, 0, repinthot, nm)) { free(nm); return; }
    pthread_detach(th); LOG("REPINT %s: el invitado vuelve a activar %s", motivo, nm);
}
static void *live_keys(void *a) {
    (void)a; static char buf[8192]; int n = 0;
    for (;;) {
        int k = read(live_fd, buf + n, sizeof buf - 1 - n); if (k <= 0) { usleep(20000); continue; }
        n += k; buf[n] = 0; char *ln = buf, *nl;
        while ((nl = strchr(ln, '\n'))) {
            *nl = 0; const char *e;
            if (ln[0] == 'T') { LOG("hora del anfitrión %s", ln + 2); date_base = (long long)hexv(ln + 2, &e); date_mono0 = mono_s(); date_have = 1; }  /* «T epoch_local_hex»: hora local del anfitrión (+ desfase del usuario); se avanza con el reloj monotónico */
            if (ln[0] == 'E') { char *eq = strchr(ln + 2, '='); if (eq) { *eq = 0; hotenv_set(ln + 2, eq + 1); LOG("env %s=%s", ln + 2, eq + 1);
                if (!strcmp(ln + 2, "TRACEFN")) { unsigned long b = trc_base ? trc_base : libbase_de("libObj.so"); if (b) { trace_fns(b); LOG("TRACEFN armadas en caliente (%d)", ntrc); } else LOG("TRACEFN: libObj no hallada"); }  /* sin TRACEFN en el arranque la base se busca ahora (G22-OYENTE) */
                if (!strcmp(ln + 2, "OYD")) oyd_arm();  /* «E OYD=1»: arma la trampa de los oyentes en caliente (G22-OYENTE) */
                if (!strcmp(ln + 2, "TRACEFN2") && getenv("TRACELIB")) {  /* «E TRACEFN2=…» con TRACELIB: arma las trampas en la biblioteca ya mapeada (la carga por dlopen puede no pasar por el gancho) */
                    char ml[300]; unsigned long base = 0; FILE *m = fopen("/proc/self/maps", "r");
                    while (m && fgets(ml, sizeof ml, m)) if (strstr(ml, getenv("TRACELIB"))) { base = hexv(ml, 0); break; }
                    if (m) fclose(m);
                    if (base) { trc_env = "TRACEFN2"; trc_lib_done = 1; trace_fns(base); LOG("TRACELIB %s base %#lx: TRACEFN2 armadas en caliente (%d)", getenv("TRACELIB"), base, ntrc); }
                    else LOG("TRACELIB %s no está mapeada", getenv("TRACELIB")); } } }  /* «E NOMBRE=valor»: diagnóstico en caliente (VERB, GPUDRAWLOG…) sin arranque en frío; «E TRACEFN=…» arma trampas de un disparo (exige TRACEFN en el arranque, que fija la base de libObj) */
            if (ln[0] == 'S' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, startevhot, nm); pthread_detach(th); }  /* «S id[:modelo]»: publica un evento del ModelManager en caliente */
            if (ln[0] == 'A' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, acqhot, nm); pthread_detach(th); }  /* «A i»: acquireStatus(i) en caliente */
            if (ln[0] == 'M' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, modelhot, nm); pthread_detach(th); }  /* «M @Mxxx»: crea el modelo en caliente */
            if (ln[0] == 'G' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, gmihot, nm); pthread_detach(th); }  /* «G modelo [max]»: sondea getModelInfo por códigos (G22-PBMODEL) */
            if (ln[0] == 'O') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, openhot, nm); pthread_detach(th); }  /* «O vista [modo]»: viewManagerIf::openView(vista, modo) en caliente */
            if (ln[0] == 'Y') date_type = (int)hexv(ln + 2, &e);
            if (ln[0] == 'Q' && ln[1] == ' ') avq_inject(ln + 2);
            if (ln[0] == 'H' && ln[1] == ' ') hdr_inject(ln + 2);
            if (ln[0] == 'X' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, rqhot, nm); pthread_detach(th); }
            if (ln[0] == 'P' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, peekhot, nm); pthread_detach(th); }
            if (ln[0] == 'F' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, fnhot, nm); pthread_detach(th); }
            if (ln[0] == 'Z' && ln[1] == ' ') { pthread_t th; char *nm = strdup(ln + 2); pthread_create(&th, 0, msghot, nm); pthread_detach(th); }
            if (ln[0] == 'D' && !ln[1]) { pthread_t th; pthread_create(&th, 0, sddump, 0); pthread_detach(th); }
            if (ln[0] == 'V' && (ln[1] == ' ' || !ln[1])) evf_informa();  /* «V [0|1]»: informa del diagnóstico del visor y NO conmuta (G22 fila 14: la orden no se emite) */
            if (ln[0] == 'R') live_force = 1;  /* el anfitrión se acaba de conectar (p. ej. tras restaurar el estado): reenviar el fotograma actual */
            if (ln[0] == 'N') menu_open = 0;  /* «N»: el menú no está abierto (el anfitrión lo manda al conectar o al restaurar) */
            if (ln[0] == 'K') { unsigned m[12] = {0}; static int swallow; m[0] = hexv(ln + 2, &e); m[2] = hexv(e + 1, &e); m[4] = hexv(e + 1, &e);
                if (m[0] == 0x1ab && m[2] == 1) { swallow = 1; menu_open = !menu_open; pthread_t th; pthread_create(&th, 0, menuhot, menu_open ? (void *)1 : 0); pthread_detach(th); LOG("MENU: %s", menu_open ? "openView @V00E" : "cierra a la vista de disparo"); }
                else if (m[0] == 0x1ab && swallow) { if (m[2] == 0) swallow = 0; }  /* la suelta de la pulsación del MENU no llega a la UI */
                else { mbx_post_input(m); if (wl_on()) wl_key(m[0]);
                    /* REDIAL: la tecla del dial de modo hace que el invitado repinte la vista de disparo con el modo del firmware (arriba) */
                    if (m[0] == 0x7025 && redial_on()) { pthread_t th; char *nm = strdup("view/STLREC"); pthread_create(&th, 0, redialhot, nm); pthread_detach(th); } } }
            /* «U <0|1>» (G22-E): estado del jack USB, como el driver de entrada de la cámara: mensaje {clave 0x7000001, 0, estado, 0, índice 0x177}
             * a 0x7a0020 (la misma vía que KEYINIT=7000001:1:177, §5.18w) para poder cambiarlo en caliente. */
            if (ln[0] == 'U') { unsigned st = (ln[1] == ' ') ? (unsigned)hexv(ln + 2, &e) : 0;
                entrada_estado(CLAVE_JACK_USB, st ? 1u : 0u, IDX_JACK_USB); LOG("JACK USB estado=%u (LIVE, driver de entrada 0x7a0020)", st ? 1u : 0u);
                repinta("JACK USB"); }
            /* «B <0..100>» (G22-E): nivel de batería de la respuesta emulada de CamMgr (CAMGREMU) y, además, el que se pinta en el icono
             * (model/POWER, power_params); DECIMAL, no hex, porque «100» tiene que valer cien */
            if (ln[0] == 'B' && ln[1] == ' ') { unsigned bv = 0; for (const char *p = ln + 2; *p >= '0' && *p <= '9' && bv <= 1000; p++) bv = bv * 10 + (unsigned)(*p - '0');
                if (bv > 100) bv = 100; cam_bateria = (int)bv; LOG("BATERIA %u %% (LIVE, respuesta emulada de CamMgr y model/POWER)", bv);
                repinta("BATERIA"); }
            ln = nl + 1;
        }
        n = strlen(ln); memmove(buf, ln, n);
    }
    return 0;
}
static void *live_frames(void *a) {
    (void)a; unsigned seen = 0; unsigned char *last = 0, *cur = 0; size_t cap = 0;
    for (;;) {
        if (live_seq == seen && !live_force) { fut_wait(&live_seq, seen, 100); if (live_seq == seen && !live_force) continue; }  /* despierta con cada copia a pantalla; 100 ms por si llega «R» (live_force) */
        int force = live_force; live_force = 0; seen = live_seq; unsigned wd = live_w, ht = live_h; size_t len = (size_t)wd * ht * 2;
        unsigned char *p = phys2pn(live_da, len); if (!p || !len) continue;
        if (len > cap) { free(last); free(cur); last = calloc(1, len + 24); cur = malloc(len + 24); cap = len; }
        memcpy(cur + 24, p, len);
        if (!force && !memcmp(cur + 24, last + 24, len)) continue;
        unsigned hd[6] = {0x464b3641, wd | ht << 16, st_lists, st_rast, st_gpu, st_ldec};  /* «A6KF», ancho | alto << 16, contadores */
        memcpy(cur, hd, 24);
        pthread_mutex_lock(&live_wm);
        for (size_t o = 0; o < len + 24; ) { ssize_t k = write(live_fd, cur + o, len + 24 - o); if (k <= 0) { usleep(10000); continue; } o += k; }
        pthread_mutex_unlock(&live_wm);
        if (wl_on()) efp("[shim] WAITLOG %.2f fotograma enviado seq=%u\n", wl_ts(), seen);
        unsigned char *t = last; last = cur; cur = t;
    }
    return 0;
}
static void live_init(void) {
    const char *dev = getenv("LIVE"); if (!dev) return;
    static int (*op)(const char *, int, ...); if (!op) op = nextsym("open");
    live_fd = op(dev, O_RDWR); if (live_fd < 0) { efp("[shim] LIVE %s no se abre\n", dev); return; }
    pthread_t t; pthread_create(&t, 0, live_keys, 0); pthread_create(&t, 0, live_frames, 0); efp("[shim] LIVE %s listo\n", dev);
}
/* GPUDUMP=fichero: cada lista de órdenes (pares {reg<<16|0xf000, valor} hasta la marca 0x12345678) se anexa en texto: «JOB n lista=… » + «reg valor» */
static void gpu_dumplist(unsigned list, int n) {
    const char *fn = getenv("GPUDUMP"); if (!fn || !list) return;
    unsigned *w = (unsigned *)phys2p(list); if (!w) { efp("[shim] GPUDUMP lista %#x sin área\n", list); return; }
    FILE *f = fopen(fn, "a"); if (!f) return; fprintf(f, "JOB %d lista=%#x\n", n, list);
    if (gw1) { fprintf(f, "TABLA"); for (int i = 0xe8 / 4; i < (0xe8 + 0x100) / 4; i++) fprintf(f, " %x:%08x", i * 4, gw1[i]); fprintf(f, "\n"); }
    unsigned ib = 0, vb = 0, drawn = 0;  /* 0x203 = índices (u16), 0x216 = vértices (0x40 B: pos 3f, color 4f, uv 2f…), §5.18z */
    for (int i = 0; i < 20000; ) {
        unsigned h = w[i], v = w[i + 1], ne = ((h >> 12) & 0xf) && (h & 0xfff) == 0x026 ? 5 : 1;  /* 0x026: valor + 4 palabras (uniformes 0x450) */
        fprintf(f, "%04x %08x", h >> 16, h & 0xffff); for (unsigned k = 1; k <= ne; k++) fprintf(f, " %08x", w[i + k]); fprintf(f, "\n");
        if ((h >> 12) & 0xf && !drawn) { if ((h >> 16) == 0x203) ib = v; if ((h >> 16) == 0x216) vb = v; if ((h >> 16) == 0x202) drawn = v & 0xfff; }  /* estado del primer disparo: después la lista redefine 0x216 (sublistas 0x281) */
        i += 1 + ne;
        if ((h >> 16) == 0x10 && v == 0x12345678) break;
        if (!h && !v) { fprintf(f, "FIN-NULO\n"); break; }
    }
    /* shortcut: copia hecha en el hilo de GPUEMU unos ms después del timbre, no en el timbre; vale mientras la UI no reescriba el búfer antes */
    unsigned short *ix = ib ? (unsigned short *)phys2p(ib) : 0; unsigned char *vx = vb ? phys2p(vb) : 0;
    if (ix && vx) for (unsigned k = 0; k < (drawn && drawn <= 64 ? drawn : 4); k++) {  /* nº de vértices = 0x202 & 0xfff (4 cuadrilátero, 16 marco de 9 trozos) */ float *q = (float *)(vx + ix[k] * 0x40u); fprintf(f, "VTX %u", ix[k]); for (int c = 0; c < 16; c++) fprintf(f, " %g", q[c]); fprintf(f, "\n"); }
    fclose(f);
}
static void *gpu_thread(void *a) {
    (void)a; unsigned done = 0; const char *e = getenv("GPUEMU_MS"); unsigned ms = e ? (unsigned)num(e) : 3; int n = 0, rast = getenv("GPURAST") || getenv("LIVE");
    for (;;) {
        if (getenv("RINGWATCH")) usleep(100); else if (gpu_kicks == done) fut_wait(&gpu_kicks, done, 0);  /* RINGWATCH necesita el pulso de 100 µs; si no, duerme hasta el timbre */
        if (getenv("RINGWATCH") && gw1) {  /* RINGWATCH=1: cada ~2 s, entradas de la tabla de trabajos (ventana +0xe8, 0x8c B) con algún dato; byte 0 = en curso */
            static unsigned tick; if (++tick % 20000 == 0) {
                char b[800]; int o = 0, c = 0; for (unsigned q = 0; q < 0x320 && c < 6 && 0xe8 + (q + 1) * 0x8c <= 0x20000; q++) { volatile unsigned *e = gw1 + (0xe8 + q * 0x8c) / 4; int nz = 0; for (int i = 0; i < 35; i++) if (e[i]) nz = 1; if (nz) { c++; o += snprintf(b + o, sizeof b - o, " [%u: b0=%u w1=%#x w2=%#x w3=%#x w4=%#x w5=%#x w6=%#x]", q, (unsigned)(e[0] & 0xff), e[1], e[2], e[3], e[4], e[5], e[6]); } }
                efp("[shim] RING kicks=%u +4=%#x +c=%#x +10=%#x +14=%#x:%s\n", gpu_kicks, gw1[1], gw1[3], gw1[4], gw1[5], b);
            }
        }
        if (gpu_kicks == done) continue;
        unsigned k = done++, v = kick_list[k % 64];  /* una vuelta por timbre, en orden */
        gw1[5] = 1;  /* ocupada → inactiva: el hilo GL espera el 2 (libObj+0x6c35a0/0x6c66c4) */
        if (rast) { unsigned t0 = now_us(); gpu_draw(v); st_rast += now_us() - t0; st_lists++; } else usleep(ms * 1000u);
        gpu_done = done; fut_wake(&gpu_done);
        gw1[5] = 2; gpu_last_us = now_us(); gpu_irq_seq++; fut_wake(&gpu_irq_seq);
        if (!gpu_live) continue;
        if (n++ < 40) efp("[shim] GPUEMU lista %d: %#x\n", n, v);
        gpu_dumplist(v, n);
    }
    return 0;
}
static void gpuemu_add(const char *dev, off_t off, void *p, size_t len) {
    const char *g = getenv("GPUEMU"); if (g && g[0] == '0') return;
    if (len != 0x20000) return;
    if (!strcmp(dev, "/dev/mem") && off == 1) gw0 = p; else if (!strcmp(dev, "/dev/dmpgles2")) gw1 = p; else return;
    static int th; if (gw0 && gw1 && !th++) {
        pthread_t t; pthread_create(&t, 0, gpu_thread, 0);
    }
}
static void regtrap_add(void *p, size_t len) {
    if (nrtw >= 2 || len > 0x20000) return;
    rtw[nrtw].p = p; rtw[nrtw].len = len; efp("[shim] REGTRAP ventana w%d = %p\n", nrtw, p); nrtw++;
    if (nrtw == 1) { struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = rt_segv; sa.sa_flags = SA_SIGINFO | SA_NODEFER | (getenv("ALTSTK") ? SA_ONSTACK : 0); sigaction(SIGSEGV, &sa, &rt_old); }
    if (nrtw == 2 || 1) { static int th; if (!th++) { pthread_t t; pthread_create(&t, 0, rt_thread, 0); } }
}
/* mmap de dispositivos no modelados (/dev/mem, fb, ...): memoria anónima a cero */
void *mmap(void *a, size_t l, int pr, int fl, int fd, off_t o) {
    static void *(*m)(void *, size_t, int, int, int, off_t);
    if (!m) m = nextsym("mmap");
    if (fd >= 0 && fd < MAXFD && kind[fd] == D_GENERIC) {
        if (!l) l = 0x1000;  /* shortcut: len 0 no es válido; el monitor de MWF lo pide sin argumentos */
        void *r;
        if (o == 0x82d90000 && l == 0xc40 && !strcmp(devname[fd], "/dev/mem") && getenv("AVQ")) {  /* encabezado del anillo de av-cam (T85): libObj lo mapea varias veces y en la cámara todas las vistas son la misma RAM → un solo respaldo compartido y vistas alias (mremap con tamaño 0 duplica la página) */
            if (!avhdr) { avhdr = m(0, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0); r = avhdr; hdr_start(); }
            else r = (void *)syscall(163, avhdr, 0, 0x1000, 1);  /* SYS_mremap, MREMAP_MAYMOVE */
        } else r = m(a, l, pr, (fl & ~MAP_SHARED) | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (r != MAP_FAILED && nam < 64) { amaps[nam].p = r; amaps[nam].len = l; amaps[nam].off = o; strncpy(amaps[nam].dev, devname[fd], 31); nam++; }
        if (r != MAP_FAILED && !strcmp(devname[fd], "/dev/dmpgles2") && l == 0x20000) { ((unsigned *)r)[1] = 0xffffffffu; ((unsigned *)r)[5] = 2; }  /* reg +4 = cabeza de la cola de ejecución (libObj+0x6c60e0/0x6c61b0); 0xffffffff = vacía; reg +0x14 = estado de la GPU (el bucle del hilo GL, libObj+0x6c35a0/0x6c66c4, gira hasta que vale 2 = inactiva). A 0 el planificador sacaría una y otra vez el trabajo 0 de la cola */
        if (r != MAP_FAILED) gpuemu_add(devname[fd], o, r, l);
        if (getenv("REGTRAP") && r != MAP_FAILED && ((!strcmp(devname[fd], "/dev/dmpgles2") && l == 0x20000) || (!strcmp(devname[fd], "/dev/mem") && l == 0x20000 && o == 1))) regtrap_add(r, l);
        LOG("mmap(%s, len=%#zx off=%#lx) -> %p (anónima)", devname[fd], l, (long)o, r); return r;
    }
    return m(a, l, pr, fl, fd, o);
}
void *mmap64(void *a, size_t l, int pr, int fl, int fd, off64_t o) { return mmap(a, l, pr, fl, fd, (off_t)o); }

FILE *fopen(const char *p, const char *m) {
    static FILE *(*f)(const char *, const char *);
    if (!f) f = nextsym("fopen");
    if (!strcmp(p, "/proc/modules")) {  /* libObj (MemoryAllocator.cpp:45) exige «grm_ma » en /proc/modules: módulos de kernel de Sony simulados */
        FILE *w = f("/tmp/modules", "w");
        if (w) { fputs("grm_ma 1 0 - Live 0x0\ngrm_gles 1 0 - Live 0x0\n", w); fclose(w); p = "/tmp/modules"; }
    }
    FILE *r = f(p, m);
    if (strncmp(p, "/proc/self", 10)) LOG("fopen(%s, %s) -> %p", p, m, (void *)r);
    return r;
}
FILE *fopen64(const char *p, const char *m) { return fopen(p, m); }

/* abort(): vuelca r4-r8/lr de quien llama (los callee-saved siguen intactos al entrar) y sigue con el abort real */
__attribute__((naked)) void abort(void) {
    __asm__ volatile("push {r0-r12,lr}\n mov r0, sp\n bl abort_regs\n pop {r0-r12,lr}\n b abort_real\n");
}
void abort_regs(unsigned *r) {
    fprintf(stderr, "[shim] ABORT r4=%08x r5=%08x r6=%08x r7=%08x r8=%08x lr=%08x\n", r[4], r[5], r[6], r[7], r[8], r[13]);
    sym(r[13]);
}
void abort_real(void) { static void (*a)(void); if (!a) a = nextsym("abort"); a(); for (;;); }

static int mw_secs(void); static const char *tname(int, char *, size_t); static unsigned libobj_off(void *);
/* Experimento (CVWAIT=s): el solicitante de libObj+0x719ed8 (patrón «trabajador», fw 3.21) espera el fin del trabajo sin sostener su
 * cerrojo y puede perder la señal; solo ese punto de llamada espera con tope de s segundos (despertar espurio).
 * El resto de esperas (p. ej. el bucle del trabajador, que no tolera despertares espurios) queda intacto. */
int pthread_cond_wait(pthread_cond_t *c, pthread_mutex_t *m) {
    static int tmo = -1; static int (*real)(pthread_cond_t *, pthread_mutex_t *);
    if (!real) real = nextsym("pthread_cond_wait");
    if (tmo < 0) { const char *e = getenv("CVWAIT"); tmo = 0; while (e && *e >= '0' && *e <= '9') tmo = tmo * 10 + *e++ - '0'; }
    if (tmo) {
        Dl_info di; void *ra = __builtin_return_address(0);
        if (dladdr(ra, &di) && di.dli_fname && strstr(di.dli_fname, "libObj.so") && (unsigned long)ra - (unsigned long)di.dli_fbase == 0x719ee1) {
            LOG("cond_wait de grm_init: tope %d s", tmo);
            struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += tmo;
            pthread_cond_timedwait(c, m, &ts); return 0;
        }
    }
    if (mw_secs()) {  /* espera con tope para poder registrar quién se queda esperando una condición */
        static void *seen[64]; static int ns; void *ra = __builtin_return_address(0); struct timespec ts; int k, ya = 0;
        clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += mw_secs();
        int r = pthread_cond_timedwait(c, m, &ts);
        if (r == 110) {
            for (k = 0; k < ns; k++) if (seen[k] == ra) ya = 1;
            if (!ya && ns < 64) { char a[32]; seen[ns++] = ra; efp("[shim] MUTEXWATCH %s (tid %ld) espera condición %p (cerrojo %p) > %d s; llamador libObj+%#x\n", tname((int)syscall(224), a, sizeof a), (long)syscall(224), (void *)c, (void *)m, mw_secs(), libobj_off(ra)); }
            return real(c, m);
        }
        return r;
    }
    { int ws = wl_begin("cond_wait", (unsigned)(unsigned long)c, -1, __builtin_return_address(0)); int rr = real(c, m); wl_end(ws); return rr; }
}
/* MUTEXWATCH=s: un pthread_mutex_lock que espera más de s segundos registra quién lo retiene (glibc 2.11 ARM: __owner en +8) y manda
 * SIGUSR1 al dueño y al solicitante (pila). pthread_cond_wait con MUTEXWATCH registra una vez por llamador las esperas > s con dirección
 * de la condición y del cerrojo. Solo se activa con la variable (coste cero sin ella). */
static int mw_secs(void) { static int v = -1; if (v < 0) { const char *e = getenv("MUTEXWATCH"); v = 0; while (e && *e >= '0' && *e <= '9') v = v * 10 + *e++ - '0'; } return v; }
static const char *tname(int tid, char *b, size_t n) { char fn[64]; snprintf(fn, sizeof fn, "/proc/self/task/%d/comm", tid); FILE *f = fopen(fn, "r"); b[0] = 0; if (f) { if (!fgets(b, n, f)) b[0] = 0; fclose(f); } for (char *c = b; *c; c++) if (*c == '\n') *c = 0; return b; }
static unsigned libobj_off(void *ra) { Dl_info di; return (dladdr(ra, &di) && di.dli_fname && strstr(di.dli_fname, "libObj.so")) ? (unsigned)((unsigned long)ra - (unsigned long)di.dli_fbase) : 0; }
static int mt_suffix(void) { static int v = -2; if (v == -2) { const char *e = getenv("MUTEXTRACE"); v = e ? (int)hexv(e, 0) : -1; } return v; }
static void mt_log(const char *what, pthread_mutex_t *m, void *ra) { static int n; if (mt_suffix() >= 0 && (((unsigned long)m & 0xfff) == (unsigned long)mt_suffix()) && n < 6000) { n++; char a[32]; efp("[shim] MUTEXTRACE %s %p tid %ld %s libObj+%#x\n", what, (void *)m, (long)syscall(224), tname((int)syscall(224), a, sizeof a), libobj_off(ra)); if (getenv("MUTEXSTACK") && what[0] == 'l' && strstr(a, getenv("MUTEXSTACK"))) raise(SIGUSR1); } }
int pthread_mutex_lock(pthread_mutex_t *m) {
    static int (*real)(pthread_mutex_t *), (*tl)(pthread_mutex_t *, const struct timespec *);
    if (!real) { real = nextsym("pthread_mutex_lock"); tl = nextsym("pthread_mutex_timedlock"); }
    mt_log("lock", m, __builtin_return_address(0));
    int w = mw_secs(); if (!w || !tl) return real(m);
    struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); ts.tv_sec += w;
    int r = tl(m, &ts);
    if (r != 110 /* ETIMEDOUT */) return r;
    int owner = ((int *)m)[2]; char a[32], b[32]; unsigned off = libobj_off(__builtin_return_address(0));
    efp("[shim] MUTEXWATCH %s (tid %ld) espera cerrojo %p > %d s; dueño tid %d (%s); llamador libObj+%#x\n", tname((int)syscall(224), a, sizeof a), (long)syscall(224), (void *)m, w, owner, tname(owner, b, sizeof b), off);
    if (owner > 0 && !getenv("LOCKSTEAL")) syscall(SYS_tgkill, getpid(), owner, SIGUSR1);
    if (getenv("LOCKSTEAL")) { efp("[shim] LOCKSTEAL: se libera a la fuerza el cerrojo %p (dueño %d)\n", (void *)m, owner); ((int *)m)[2] = 0; ((int *)m)[0] = 0; __sync_synchronize(); }  /* LOCKSTEAL=1: experimento, carrera de datos asumida */
    return real(m);
}
/* FAIRMUTEX=us: tras soltar un cerrojo con esperadores (glibc 2.11: __lock == 2) el hilo duerme us µs para que un esperador lo tome; los mutex de glibc no son
 * justos y el hilo trabajador de la GPU (que lo vuelve a tomar enseguida) deja sin cerrojo al hilo de la aplicación. */
int pthread_mutex_unlock(pthread_mutex_t *m) {
    static int (*real)(pthread_mutex_t *); static int us = -1;
    if (!real) real = nextsym("pthread_mutex_unlock");
    if (us < 0) { const char *e = getenv("FAIRMUTEX"); us = 0; while (e && *e >= '0' && *e <= '9') us = us * 10 + *e++ - '0'; }
    mt_log("unlock", m, __builtin_return_address(0));
    int w = us ? ((int *)m)[0] : 0, r = real(m);
    if (w == 2) usleep(us);
    return r;
}
/* Registro de munmap grandes (MMapBase de libObj aborta si desmapea algo no mapeado). */
int munmap(void *a, size_t l) {
    static int (*m)(void *, size_t);
    if (!m) m = nextsym("munmap");
    int r = m(a, l);
    if (l >= 0x100000 || r) LOG("munmap(%p, %#zx) -> %d", a, l, r);
    return r;
}

/* THRLOG=1: registra pthread_create (hilo, rutina inicial) y pthread_join (objetivo) para saber a qué hilo espera el hilo principal de im.elf. */
static void thr_desc(void *f, char *o, int n) { Dl_info di; if (dladdr(f, &di) && di.dli_fname) snprintf(o, n, "%s+%#lx", strrchr(di.dli_fname, '/') ? strrchr(di.dli_fname, '/') + 1 : di.dli_fname, (unsigned long)f - (unsigned long)di.dli_fbase); else snprintf(o, n, "%p", f); }
/* ALTSTK=1 (diagnóstico): cada hilo estrena una pila alterna para SIGSEGV (con SA_ONSTACK en los manejadores): un desbordamiento de pila deja de matar el proceso sin rastro (el núcleo no puede
 * montar el marco de la señal) y el manejador imprime pc/dirección. STACKPAD=n: suma n bytes al tamaño de pila de cada hilo con atributos explícitos. shortcut: solo para depurar. */
struct thr_arg { void *(*f)(void *); void *arg; };
static void *thr_tramp(void *p) {
    struct thr_arg ta = *(struct thr_arg *)p; free(p);
    stack_t ss; ss.ss_size = 65536; ss.ss_sp = malloc(ss.ss_size); ss.ss_flags = 0; if (ss.ss_sp) sigaltstack(&ss, 0);
    return ta.f(ta.arg);
}
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*f)(void *), void *arg) {
    static int (*r)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
    if (!r) r = nextsym("pthread_create");
    pthread_attr_t pa; size_t ssz; void *sa_;
    if (a && getenv("STACKPAD") && !pthread_attr_getstack(a, &sa_, &ssz) && !sa_) { pa = *a; pthread_attr_getstacksize(&pa, &ssz); pthread_attr_setstacksize(&pa, ssz + num(getenv("STACKPAD"))); a = &pa; }
    if (getenv("ALTSTK")) { struct thr_arg *ta = malloc(sizeof *ta); if (ta) { ta->f = f; ta->arg = arg; f = thr_tramp; arg = ta; } }
    int rc = r(t, a, f, arg);
    if (getenv("THRLOG")) { char d[96]; thr_desc((void *)f, d, sizeof d); size_t sz = 0; if (a) pthread_attr_getstacksize(a, &sz); LOG("pthread_create %lx fn=%s (desde tid %ld) pila=%zu", (unsigned long)*t, d, (long)syscall(224), sz); }
    return rc;
}
int pthread_join(pthread_t t, void **v) {
    static int (*r)(pthread_t, void **); static int nmj;
    if (!r) r = nextsym("pthread_join");
    if (getenv("THRLOG")) LOG("pthread_join %lx (tid %ld)", (unsigned long)t, (long)syscall(224));
    /* NOJOIN=N: desde el N-ésimo join del hilo principal (1 = todos) no espera; el hilo principal de im.elf no espera a los hilos de infra (en la cámara los procesos im.elf van por letras y el último solo atiende mensajes; aquí un único proceso
     * ejecuta las fases y THREAD_INFRA1 queda en el bucle de MWF para siempre): así llega a su bucle de recepción (0x9e94). shortcut: afecta a todo join del hilo principal. */
    if (getenv("NOJOIN") && syscall(224) == getpid() && ++nmj >= (int)num(getenv("NOJOIN"))) { LOG("pthread_join %lx omitido (NOJOIN)", (unsigned long)t); return 0; }
    return r(t, v);
}

/* «D»: vuelca al anfitrión los trozos de /sd.img con datos (primeros 256 MiB, bloques de 4 KiB no nulos) como «\x01SDI desplazamiento_hex hex\n» y cierra con «\x01SDE\n»: permite ver
 * lo que la UI de la cámara escribió en la SD (Formatear, base de datos de imágenes). shortcut: solo 256 MiB, suficiente para FAT/directorios de una SD vacía; ampliar si hace falta. */
static void *sddump(void *a) {
    (void)a; int f = real_open_call("/sd.img", O_RDONLY, 0, 0); if (f < 0) { live_msg("SDE", "sin /sd.img", 11); return 0; }
    static unsigned char b[4096]; static char hx[8192 + 40]; const off_t lim = 256 << 20; off_t pos = 0;
    while (pos < lim) {
        off_t ini = syscall(SYS_lseek, f, pos, 3 /* SEEK_DATA */); if (ini < 0 || ini >= lim) break;
        off_t fin = syscall(SYS_lseek, f, ini, 4 /* SEEK_HOLE */); if (fin > lim) fin = lim;
        for (off_t o = ini & ~(off_t)4095; o < fin; o += 4096) {
            ssize_t n = pread(f, b, 4096, o); int nz = 0; for (ssize_t i = 0; i < n; i++) if (b[i]) { nz = 1; break; }
            if (!nz) continue;
            int h = snprintf(hx, 40, "%llx ", (unsigned long long)o); for (ssize_t i = 0; i < n; i++) { hx[h++] = "0123456789abcdef"[b[i] >> 4]; hx[h++] = "0123456789abcdef"[b[i] & 15]; }
            live_msg("SDI", hx, h);
        }
        pos = fin;
    }
    close(f); live_msg("SDE", "ok", 2); return 0;
}
