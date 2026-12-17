#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * Native Android SoundFX bridge wrapping /odm/lib64/soundfx/libswdap_v3_6.so
 * (Dolby DAX 3.6) under AudioX's UUID (41f6c0f4-5d8f-11ec-bf63-0242ac130002)
 * so ColorOS AudioEffectCenter works natively without LSPosed hooks.
 */

/* External bionic / libdl / liblog symbols (avoiding host glibc headers). */
extern void *calloc(size_t nmemb, size_t size);
extern void free(void *ptr);
extern int memcmp(const void *s1, const void *s2, size_t n);
extern void *memcpy(void *dst, const void *src, size_t n);
extern void *memset(void *s, int c, size_t n);
extern char *strncpy(char *dst, const char *src, size_t n);
extern int pthread_mutex_lock(void *mutex);
extern int pthread_mutex_unlock(void *mutex);
extern void *dlopen(const char *filename, int flag);
extern void *dlsym(void *handle, const char *symbol);
extern const char *dlerror(void);
extern int __android_log_print(int prio, const char *tag, const char *fmt, ...);

#define LOG_TAG "AudioxDolbyBridge"
#define LOGI(...) __android_log_print(4, LOG_TAG, __VA_ARGS__)
#define LOGW(...) __android_log_print(5, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(6, LOG_TAG, __VA_ARGS__)

#define BIONIC_RTLD_LOCAL 0
#define BIONIC_RTLD_NOW   2

#define ERR_ENOENT  (-2)
#define ERR_ENOMEM  (-12)
#define ERR_EINVAL  (-22)
#define ERR_ENOSYS  (-38)

/* AOSP hardware/audio_effect.h ABI (verified on 64-bit Android & libswdap_v3_6.so). */
#define EFFECT_LIBRARY_TAG          0x41454c54u /* 'AELT' */
#define EFFECT_LIBRARY_API_VERSION  0x00030000u
#define EFFECT_STRING_LEN_MAX       64

enum {
    EFFECT_CMD_INIT               = 0,
    EFFECT_CMD_SET_CONFIG         = 1,
    EFFECT_CMD_RESET              = 2,
    EFFECT_CMD_ENABLE             = 3,
    EFFECT_CMD_DISABLE            = 4,
    EFFECT_CMD_SET_PARAM          = 5,
    EFFECT_CMD_SET_PARAM_DEFERRED = 6,
    EFFECT_CMD_SET_PARAM_COMMIT   = 7,
    EFFECT_CMD_GET_PARAM          = 8,
};

typedef struct {
    uint32_t timeLow;
    uint16_t timeMid;
    uint16_t timeHiAndVersion;
    uint16_t clockSeq;
    uint8_t  node[6];
} audio_uuid_t;

typedef struct {
    audio_uuid_t type;
    audio_uuid_t uuid;
    uint32_t     apiVersion;
    uint32_t     flags;
    uint16_t     cpuLoad;
    uint16_t     memoryUsage;
    char         name[EFFECT_STRING_LEN_MAX];
    char         implementor[EFFECT_STRING_LEN_MAX];
} effect_descriptor_t;

typedef struct {
    size_t frameCount;
    union {
        void    *raw;
        float   *f32;
        int32_t *s32;
        int16_t *s16;
        uint8_t *u8;
    };
} audio_buffer_t;

typedef struct {
    int32_t  status;
    uint32_t psize;
    uint32_t vsize;
    char     data[];
} effect_param_t;

struct effect_interface_s;
typedef struct effect_interface_s **effect_handle_t;

struct effect_interface_s {
    int32_t (*process)(effect_handle_t self, audio_buffer_t *inBuffer, audio_buffer_t *outBuffer);
    int32_t (*command)(effect_handle_t self, uint32_t cmdCode, uint32_t cmdSize,
                       void *pCmdData, uint32_t *replySize, void *pReplyData);
    int32_t (*get_descriptor)(effect_handle_t self, effect_descriptor_t *pDescriptor);
    int32_t (*process_reverse)(effect_handle_t self, audio_buffer_t *inBuffer, audio_buffer_t *outBuffer);
};

typedef struct {
    uint32_t    tag;
    uint32_t    version;
    const char *name;
    const char *implementor;
    int32_t (*create_effect)(const audio_uuid_t *uuid, int32_t sessionId, int32_t ioId,
                             effect_handle_t *pHandle);
    int32_t (*release_effect)(effect_handle_t handle);
    int32_t (*get_descriptor)(const audio_uuid_t *uuid, effect_descriptor_t *pDescriptor);
    void *reserved;
} audio_effect_library_t;

_Static_assert(sizeof(audio_uuid_t) == 16, "audio_uuid_t size mismatch");
_Static_assert(sizeof(effect_descriptor_t) == 172, "effect_descriptor_t size mismatch");
_Static_assert(sizeof(audio_buffer_t) == 16, "audio_buffer_t size mismatch");
_Static_assert(sizeof(effect_param_t) == 12, "effect_param_t size mismatch");
_Static_assert(sizeof(struct effect_interface_s) == 32, "effect_interface_s size mismatch");
_Static_assert(sizeof(audio_effect_library_t) == 56, "audio_effect_library_t size mismatch");

/* AudioX & Dolby DAX 3.6 parameter constants. */
#define EFFECT_PARAM_EFF_ENAB      0
#define EFFECT_PARAM_SET_VALUES    5
#define EFFECT_PARAM_CPDP_VALUES   0x01000000
#define EFFECT_PARAM_PROFILE       0x0A000000
#define EFFECT_PARAM_SET_PREGAIN   16

#define DS_PARAM_GEQ_ENABLE        106
#define DS_PARAM_GEQ_BAND_GAINS    110

#define AUDIOX_KEY_MASK            0xFFFF0000u
#define AUDIOX_KEY_PREFIX          0x10010000u
#define AUDIOX_KEY_SET_PROFILE     0x100100bbu
#define AUDIOX_KEY_SET_EQ_GAINS    0x100100bcu
#define AUDIOX_KEY_SET_VOLUME_DB   0x100100c2u
#define AUDIOX_KEY_SET_EQ_ENABLE   0x100100c9u

static const char *const kBridgeName = "Audiox Dolby Bridge";
static const char *const kBridgeImpl = "GT2Pro";
static const char *const kDapLibPath = "/odm/lib64/soundfx/libswdap_v3_6.so";

/* 41f6c0f4-5d8f-11ec-bf63-0242ac130002 */
static const audio_uuid_t kUuidAudiox = {
    0x41f6c0f4u, 0x5d8fu, 0x11ecu, 0xbf63u, { 0x02, 0x42, 0xac, 0x13, 0x00, 0x02 }
};

/* 9d4921da-8225-4f29-aefa-39537a04bcaa */
static const audio_uuid_t kUuidDolbyDap = {
    0x9d4921dau, 0x8225u, 0x4f29u, 0xaefau, { 0x39, 0x53, 0x7a, 0x04, 0xbc, 0xaa }
};

typedef struct {
    const struct effect_interface_s *itfe;
    effect_handle_t inner;
    int32_t current_profile;
    int32_t geq_enabled;
} bridge_ctx_t;

/* 64-byte zero-initialized storage safely covers bionic's 40-byte pthread_mutex_t. */
static struct {
    uint64_t words[8];
} g_lib_mutex = { { 0 } };
static void *g_dap_dl = NULL;
static const audio_effect_library_t *g_dap_lib = NULL;

static bool uuid_equal(const audio_uuid_t *a, const audio_uuid_t *b) {
    return a && b && memcmp(a, b, sizeof(audio_uuid_t)) == 0;
}

static void stamp_bridge_descriptor(effect_descriptor_t *desc) {
    desc->type = kUuidAudiox;
    desc->uuid = kUuidAudiox;
    memset(desc->name, 0, sizeof(desc->name));
    strncpy(desc->name, kBridgeName, sizeof(desc->name) - 1);
    memset(desc->implementor, 0, sizeof(desc->implementor));
    strncpy(desc->implementor, kBridgeImpl, sizeof(desc->implementor) - 1);
}

static bool ensure_dap_lib(void) {
    const audio_effect_library_t *cached = __atomic_load_n(&g_dap_lib, __ATOMIC_ACQUIRE);
    if (cached != NULL) {
        return true;
    }

    pthread_mutex_lock(&g_lib_mutex);
    cached = g_dap_lib;
    if (cached != NULL) {
        pthread_mutex_unlock(&g_lib_mutex);
        return true;
    }

    void *dl = dlopen(kDapLibPath, BIONIC_RTLD_NOW | BIONIC_RTLD_LOCAL);
    if (!dl) {
        const char *err = dlerror();
        LOGE("dlopen(%s) failed: %s", kDapLibPath, err ? err : "unknown");
        pthread_mutex_unlock(&g_lib_mutex);
        return false;
    }

    const audio_effect_library_t *lib =
        (const audio_effect_library_t *)dlsym(dl, "AELI");
    if (!lib || lib->tag != EFFECT_LIBRARY_TAG ||
        !lib->create_effect || !lib->release_effect || !lib->get_descriptor) {
        LOGE("Invalid AELI symbol in %s (ptr=%p tag=0x%x)",
             kDapLibPath, (const void *)lib, lib ? lib->tag : 0u);
        pthread_mutex_unlock(&g_lib_mutex);
        return false;
    }

    g_dap_dl = dl;
    __atomic_store_n(&g_dap_lib, lib, __ATOMIC_RELEASE);
    LOGI("Loaded backend %s (%s)", kDapLibPath, lib->name ? lib->name : "dap");
    pthread_mutex_unlock(&g_lib_mutex);
    return true;
}

static void write_reply_status(uint32_t *replySize, void *pReplyData, int32_t status) {
    if (replySize && pReplyData && *replySize >= (uint32_t)sizeof(int32_t)) {
        *(int32_t *)pReplyData = status;
        *replySize = (uint32_t)sizeof(int32_t);
    }
}

static int32_t send_dolby_int(effect_handle_t inner, int32_t param_id, int32_t val) {
    if (!inner || !*inner || !(*inner)->command) {
        return ERR_EINVAL;
    }
    /* header (3 int32) + psize (1 int32) + vsize (3 int32) = 7 int32 = 28 bytes */
    int32_t buf[7];
    effect_param_t *ep = (effect_param_t *)buf;
    ep->status = 0;
    ep->psize = 4;
    ep->vsize = 12;
    buf[3] = EFFECT_PARAM_SET_VALUES;
    buf[4] = param_id;
    buf[5] = 1;
    buf[6] = val;

    int32_t reply = 0;
    uint32_t rsz = (uint32_t)sizeof(reply);
    int32_t rc = (*inner)->command(inner, EFFECT_CMD_SET_PARAM, (uint32_t)sizeof(buf), ep, &rsz, &reply);
    return (rc != 0) ? rc : reply;
}

static int32_t send_dolby_dap_param(effect_handle_t inner, int32_t profile,
                                    int32_t ds_param_id, const int32_t *vals, int32_t count) {
    if (!inner || !*inner || !(*inner)->command || count < 0 || count > 20) {
        return ERR_EINVAL;
    }
    /* header(3) + psize(1) + cpdp_header(4) + count(<=20) <= 28 int32s */
    int32_t buf[28];
    effect_param_t *ep = (effect_param_t *)buf;
    ep->status = 0;
    ep->psize = 4;
    ep->vsize = (uint32_t)((count + 4) * 4);
    buf[3] = EFFECT_PARAM_SET_VALUES;
    buf[4] = EFFECT_PARAM_CPDP_VALUES;
    buf[5] = count + 1;
    buf[6] = profile;
    buf[7] = ds_param_id;
    for (int32_t i = 0; i < count; i++) {
        buf[8 + i] = vals[i];
    }

    uint32_t cmd_sz = (uint32_t)((8 + count) * 4);
    int32_t reply = 0;
    uint32_t rsz = (uint32_t)sizeof(reply);
    int32_t rc = (*inner)->command(inner, EFFECT_CMD_SET_PARAM, cmd_sz, ep, &rsz, &reply);
    return (rc != 0) ? rc : reply;
}

static int32_t map_audiox_to_dolby_profile(int32_t ax_prof) {
    switch (ax_prof) {
        case 6:
        case 7:
            return 0; /* Smart / Dynamic */
        case 2:
        case 8:
            return 1; /* Movie */
        case 1:
        case 9:
            return 2; /* Music */
        case 3:
        case 10:
            return 3; /* Game / Custom */
        default:
            return 0;
    }
}

static void convert_10band_q22_to_20band_dolby(const int32_t *gains10, int32_t *geq20) {
    int32_t scaled10[10];
    for (int i = 0; i < 10; i++) {
        int32_t raw = gains10[i];
        int32_t abs_raw = (raw < 0) ? -raw : raw;
        int32_t db;
        if (abs_raw >= 100000) {
            float f = (float)raw / 4194304.0f;
            float r = f + 0.5f;
            db = (int32_t)r;
            if (r < 0.0f && (float)db > r) {
                db -= 1; /* floor(f + 0.5) matching Java Math.round */
            }
        } else {
            db = raw;
        }
        if (db < -12) {
            db = -12;
        } else if (db > 12) {
            db = 12;
        }
        scaled10[i] = db * 16; /* 1/16 dB units */
    }

    geq20[0] = scaled10[0];
    geq20[1] = (scaled10[0] + scaled10[1]) / 2;
    for (int i = 1; i < 9; i++) {
        int idx = i * 2;
        geq20[idx - 1] = (scaled10[i - 1] + scaled10[i]) / 2;
        geq20[idx] = scaled10[i];
        geq20[idx + 1] = (scaled10[i] + scaled10[i + 1]) / 2;
    }
    geq20[17] = (scaled10[8] + scaled10[9]) / 2;
    geq20[18] = scaled10[9];
    geq20[19] = scaled10[9];
}

static int32_t bridge_process(effect_handle_t self, audio_buffer_t *inBuffer,
                              audio_buffer_t *outBuffer) {
    bridge_ctx_t *ctx = (bridge_ctx_t *)self;
    if (!ctx || !inBuffer || !outBuffer) {
        return ERR_EINVAL;
    }
    /*
     * Pass audio straight through without running a second libswdap_v3_6.so
     * process() pass on top of Effect ID 11 (DAP, driven by DolbyBridgeService).
     * Double-processing stacked Movie-mode leveler/EQ/boost on every stream.
     */
    if (inBuffer->raw && outBuffer->raw && inBuffer->raw != outBuffer->raw &&
        inBuffer->frameCount > 0) {
        memcpy(outBuffer->raw, inBuffer->raw, inBuffer->frameCount * 8u);
    }
    return 0;
}

static int32_t bridge_process_reverse(effect_handle_t self, audio_buffer_t *inBuffer,
                                      audio_buffer_t *outBuffer) {
    bridge_ctx_t *ctx = (bridge_ctx_t *)self;
    if (!ctx || !ctx->inner || !*ctx->inner) {
        return ERR_EINVAL;
    }
    if (!(*ctx->inner)->process_reverse) {
        return ERR_ENOSYS;
    }
    return (*ctx->inner)->process_reverse(ctx->inner, inBuffer, outBuffer);
}

static int32_t bridge_get_descriptor(effect_handle_t self, effect_descriptor_t *pDescriptor) {
    bridge_ctx_t *ctx = (bridge_ctx_t *)self;
    if (!ctx || !pDescriptor || !ctx->inner || !*ctx->inner || !(*ctx->inner)->get_descriptor) {
        return ERR_EINVAL;
    }
    int32_t rc = (*ctx->inner)->get_descriptor(ctx->inner, pDescriptor);
    if (rc == 0) {
        stamp_bridge_descriptor(pDescriptor);
    }
    return rc;
}

static int32_t handle_audiox_set_param(bridge_ctx_t *ctx, uint32_t cmdSize, const void *pCmdData,
                                       uint32_t *replySize, void *pReplyData) {
    if (!pCmdData || cmdSize < sizeof(effect_param_t)) {
        write_reply_status(replySize, pReplyData, ERR_EINVAL);
        return ERR_EINVAL;
    }
    const effect_param_t *p = (const effect_param_t *)pCmdData;
    uint32_t voff = (p->psize + 3u) & ~3u;
    if (cmdSize < sizeof(effect_param_t) + voff + p->vsize) {
        write_reply_status(replySize, pReplyData, ERR_EINVAL);
        return ERR_EINVAL;
    }
    if (p->psize != 4) {
        return (*ctx->inner)->command(ctx->inner, EFFECT_CMD_SET_PARAM, cmdSize,
                                      (void *)pCmdData, replySize, pReplyData);
    }

    uint32_t key = 0;
    memcpy(&key, p->data, sizeof(key));
    const char *val_ptr = p->data + voff;

    if (key == AUDIOX_KEY_SET_PROFILE) {
        int32_t ax_prof = 0;
        if (p->vsize >= 4) {
            memcpy(&ax_prof, val_ptr, sizeof(ax_prof));
        }
        int32_t dolby_prof = map_audiox_to_dolby_profile(ax_prof);
        ctx->current_profile = dolby_prof;
        int32_t rc = send_dolby_int(ctx->inner, EFFECT_PARAM_PROFILE, dolby_prof);
        LOGI("setProfile ax=%d -> dolby=%d rc=%d", ax_prof, dolby_prof, rc);
        write_reply_status(replySize, pReplyData, 0);
        return 0;
    }

    if (key == AUDIOX_KEY_SET_EQ_ENABLE) {
        int32_t raw_en = 0;
        if (p->vsize >= 4) {
            memcpy(&raw_en, val_ptr, sizeof(raw_en));
        }
        int32_t en = (raw_en != 0) ? 1 : 0;
        ctx->geq_enabled = en;
        int32_t rc = send_dolby_dap_param(ctx->inner, 2, DS_PARAM_GEQ_ENABLE, &en, 1);
        if (ctx->current_profile != 2) {
            send_dolby_dap_param(ctx->inner, ctx->current_profile, DS_PARAM_GEQ_ENABLE, &en, 1);
        }
        LOGI("setEQEnable en=%d profile=%d rc=%d", en, ctx->current_profile, rc);
        write_reply_status(replySize, pReplyData, 0);
        return 0;
    }

    if (key == AUDIOX_KEY_SET_EQ_GAINS) {
        if (p->vsize >= 48) {
            int32_t payload[12];
            memcpy(payload, val_ptr, sizeof(payload));
            int32_t geq20[20];
            convert_10band_q22_to_20band_dolby(&payload[2], geq20);
            int32_t rc = send_dolby_dap_param(ctx->inner, 2, DS_PARAM_GEQ_BAND_GAINS, geq20, 20);
            if (ctx->current_profile != 2) {
                send_dolby_dap_param(ctx->inner, ctx->current_profile, DS_PARAM_GEQ_BAND_GAINS, geq20, 20);
            }
            if (!ctx->geq_enabled) {
                int32_t one = 1;
                send_dolby_dap_param(ctx->inner, 2, DS_PARAM_GEQ_ENABLE, &one, 1);
                ctx->geq_enabled = 1;
            }
            LOGI("setEQGains mode=%d count=%d rc=%d", payload[0], payload[1], rc);
        }
        write_reply_status(replySize, pReplyData, 0);
        return 0;
    }

    if (key == AUDIOX_KEY_SET_VOLUME_DB) {
        write_reply_status(replySize, pReplyData, 0);
        return 0;
    }

    if ((key & AUDIOX_KEY_MASK) == AUDIOX_KEY_PREFIX) {
        /* Swallow AudioX-proprietary parameters so unknown IDs never error on libswdap_v3_6. */
        write_reply_status(replySize, pReplyData, 0);
        return 0;
    }

    return (*ctx->inner)->command(ctx->inner, EFFECT_CMD_SET_PARAM, cmdSize,
                                  (void *)pCmdData, replySize, pReplyData);
}

static int32_t handle_audiox_get_param(bridge_ctx_t *ctx, uint32_t cmdSize, const void *pCmdData,
                                       uint32_t *replySize, void *pReplyData) {
    if (pCmdData && cmdSize >= sizeof(effect_param_t) + 4) {
        const effect_param_t *p = (const effect_param_t *)pCmdData;
        if (p->psize == 4) {
            uint32_t key = 0;
            memcpy(&key, p->data, sizeof(key));
            if ((key & AUDIOX_KEY_MASK) == AUDIOX_KEY_PREFIX) {
                if (replySize && pReplyData && *replySize >= (uint32_t)(sizeof(effect_param_t) + 8)) {
                    effect_param_t *rp = (effect_param_t *)pReplyData;
                    rp->status = 0;
                    rp->psize = 4;
                    rp->vsize = 4;
                    memcpy(rp->data, &key, sizeof(key));
                    memset(rp->data + 4, 0, 4);
                    *replySize = (uint32_t)(sizeof(effect_param_t) + 8);
                } else {
                    write_reply_status(replySize, pReplyData, 0);
                }
                return 0;
            }
        }
    }
    return (*ctx->inner)->command(ctx->inner, EFFECT_CMD_GET_PARAM, cmdSize,
                                  (void *)pCmdData, replySize, pReplyData);
}

static int32_t bridge_command(effect_handle_t self, uint32_t cmdCode, uint32_t cmdSize,
                              void *pCmdData, uint32_t *replySize, void *pReplyData) {
    bridge_ctx_t *ctx = (bridge_ctx_t *)self;
    if (!ctx || !ctx->inner || !*ctx->inner || !(*ctx->inner)->command) {
        return ERR_EINVAL;
    }

    if (cmdCode == EFFECT_CMD_ENABLE) {
        int32_t pre = send_dolby_int(ctx->inner, EFFECT_PARAM_EFF_ENAB, 1);
        int32_t rc = (*ctx->inner)->command(ctx->inner, cmdCode, cmdSize, pCmdData, replySize, pReplyData);
        LOGI("EFFECT_CMD_ENABLE eff_enab=%d rc=%d", pre, rc);
        return rc;
    }

    if (cmdCode == EFFECT_CMD_DISABLE) {
        int32_t pre = send_dolby_int(ctx->inner, EFFECT_PARAM_EFF_ENAB, 0);
        int32_t rc = (*ctx->inner)->command(ctx->inner, cmdCode, cmdSize, pCmdData, replySize, pReplyData);
        LOGI("EFFECT_CMD_DISABLE eff_enab=%d rc=%d", pre, rc);
        return rc;
    }

    if (cmdCode == EFFECT_CMD_SET_PARAM) {
        return handle_audiox_set_param(ctx, cmdSize, pCmdData, replySize, pReplyData);
    }

    if (cmdCode == EFFECT_CMD_GET_PARAM) {
        return handle_audiox_get_param(ctx, cmdSize, pCmdData, replySize, pReplyData);
    }

    return (*ctx->inner)->command(ctx->inner, cmdCode, cmdSize, pCmdData, replySize, pReplyData);
}

static const struct effect_interface_s g_bridge_itfe = {
    bridge_process,
    bridge_command,
    bridge_get_descriptor,
    bridge_process_reverse,
};

static int32_t bridge_lib_create(const audio_uuid_t *uuid, int32_t sessionId,
                                 int32_t ioId, effect_handle_t *pHandle) {
    if (!uuid || !pHandle || !uuid_equal(uuid, &kUuidAudiox)) {
        return ERR_EINVAL;
    }
    if (!ensure_dap_lib()) {
        return ERR_ENOENT;
    }

    effect_handle_t inner = NULL;
    int32_t rc = g_dap_lib->create_effect(&kUuidDolbyDap, sessionId, ioId, &inner);
    if (rc != 0 || !inner) {
        LOGE("inner create_effect failed rc=%d session=%d ioId=%d", rc, sessionId, ioId);
        return (rc != 0) ? rc : ERR_EINVAL;
    }

    bridge_ctx_t *ctx = (bridge_ctx_t *)calloc(1, sizeof(bridge_ctx_t));
    if (!ctx) {
        g_dap_lib->release_effect(inner);
        return ERR_ENOMEM;
    }
    ctx->itfe = &g_bridge_itfe;
    ctx->inner = inner;
    ctx->current_profile = 0;
    ctx->geq_enabled = 0;
    *pHandle = (effect_handle_t)ctx;
    LOGI("Created AudioX->Dolby DAX 3.6 instance (session=%d ioId=%d)", sessionId, ioId);
    return 0;
}

static int32_t bridge_lib_release(effect_handle_t handle) {
    if (!handle) {
        return ERR_EINVAL;
    }
    bridge_ctx_t *ctx = (bridge_ctx_t *)handle;
    int32_t rc = 0;
    if (ctx->inner && ensure_dap_lib()) {
        rc = g_dap_lib->release_effect(ctx->inner);
    }
    free(ctx);
    return rc;
}

static int32_t bridge_lib_get_descriptor(const audio_uuid_t *uuid,
                                         effect_descriptor_t *pDescriptor) {
    if (!uuid || !pDescriptor || !uuid_equal(uuid, &kUuidAudiox)) {
        return ERR_EINVAL;
    }
    if (!ensure_dap_lib()) {
        return ERR_ENOENT;
    }

    int32_t rc = g_dap_lib->get_descriptor(&kUuidDolbyDap, pDescriptor);
    if (rc != 0) {
        LOGE("inner get_descriptor failed rc=%d", rc);
        return rc;
    }
    stamp_bridge_descriptor(pDescriptor);
    return 0;
}

__attribute__((visibility("default")))
audio_effect_library_t AUDIO_EFFECT_LIBRARY_INFO_SYM __asm__("AELI") = {
    .tag = EFFECT_LIBRARY_TAG,
    .version = EFFECT_LIBRARY_API_VERSION,
    .name = kBridgeName,
    .implementor = kBridgeImpl,
    .create_effect = bridge_lib_create,
    .release_effect = bridge_lib_release,
    .get_descriptor = bridge_lib_get_descriptor,
    .reserved = NULL,
};
