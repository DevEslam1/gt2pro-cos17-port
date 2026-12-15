package com.gt2pro.dolbybridge;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.audiofx.AudioEffect;
import android.os.Binder;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Parcel;
import android.os.RemoteException;
import android.util.Log;

import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Self-contained IOplusEffectService implementation driving GT2 Pro's real
 * Dolby DAX 3.6 engine (libswdap_v3_6.so, 9d4921da-8225-4f29-aefa-39537a04bcaa)
 * on session 0 so ColorOS Settings Dolby Atmos / Equalizer controls work directly
 * without AudioEffectCenter's unexported AudioxService or LSPosed.
 */
public final class DolbyBridgeService extends Service {
    private static final String TAG = "DolbyServiceBridge";
    private static final String EFFECT_INTERFACE = "com.oplus.audio.effectcenter.IOplusEffectService";
    private static final String PREFS_NAME = "dolby_bridge_state";

    private static final UUID UUID_EFFECT_TYPE_NULL =
            UUID.fromString("ec7178ec-e5e1-4432-a3f4-4657e6795210");
    private static final UUID UUID_DOLBY_DAP_V3_6 =
            UUID.fromString("9d4921da-8225-4f29-aefa-39537a04bcaa");

    private static final int EFFECT_PARAM_SET_VALUES = 5;
    private static final int EFFECT_PARAM_EFF_ENAB = 0;
    private static final int EFFECT_PARAM_CPDP_VALUES = 0x01000000;
    private static final int EFFECT_PARAM_PROFILE = 0x0A000000;

    private static final int DS_PARAM_IEQ_PRESET = 104;
    private static final int DS_PARAM_GEQ_ENABLE = 106;
    private static final int DS_PARAM_GEQ_BAND_GAINS = 110;

    private final Object mLock = new Object();
    private final Map<String, String> mParams = new HashMap<>();
    private final EffectBinder mBinder = new EffectBinder();

    private SharedPreferences mPrefs;
    private AudioEffect mEffect;
    private Method mSetParamMethod;

    private boolean mEnabled = true;
    private int mCategory = 0;
    private int mIeqPreset = 0;
    private boolean mGeqEnabled = false;
    private int[] mMusicGeq = new int[10];
    private int[] mHeadsetCustomGeq = new int[10];
    private int[] mSpeakerCustomGeq = new int[10];
    private int mHeadsetCustomPreset = 0;
    private int mSpeakerCustomPreset = 0;

    @Override
    public void onCreate() {
        super.onCreate();
        try {
            Context dpCtx = createDeviceProtectedStorageContext();
            mPrefs = dpCtx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
            loadStateLocked();
        } catch (Throwable t) {
            Log.w(TAG, "SharedPreferences init warning", t);
        }
        ensureEffect();
        scheduleBootRetryIfNeeded(0);
    }

    private void scheduleBootRetryIfNeeded(final int attempt) {
        synchronized (mLock) {
            if (mEffect != null || attempt >= 8) {
                return;
            }
        }
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            ensureEffect();
            scheduleBootRetryIfNeeded(attempt + 1);
        }, 2000L);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        synchronized (mLock) {
            ensureEffect();
            applyAllStateLocked();
        }
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        ensureEffect();
        return mBinder;
    }

    @Override
    public void onDestroy() {
        synchronized (mLock) {
            if (mEffect != null) {
                try {
                    mEffect.release();
                } catch (Throwable ignored) {
                }
                mEffect = null;
            }
        }
        super.onDestroy();
    }

    private void loadStateLocked() {
        if (mPrefs == null) {
            return;
        }
        mEnabled = mPrefs.getBoolean("enabled", true);
        mCategory = mPrefs.getInt("category", 0);
        mIeqPreset = clampIeq(mPrefs.getInt("ieq", 0));
        mGeqEnabled = mPrefs.getBoolean("geq_enabled", false);
        mMusicGeq = parseGains(mPrefs.getString("music_geq", null));
        mHeadsetCustomGeq = parseGains(mPrefs.getString("headset_geq", null));
        mSpeakerCustomGeq = parseGains(mPrefs.getString("speaker_geq", null));
        mHeadsetCustomPreset = mPrefs.getInt("headset_preset", 0);
        mSpeakerCustomPreset = mPrefs.getInt("speaker_preset", 0);
    }

    private void saveBool(String k, boolean v) {
        if (mPrefs != null) {
            mPrefs.edit().putBoolean(k, v).apply();
        }
    }

    private void saveInt(String k, int v) {
        if (mPrefs != null) {
            mPrefs.edit().putInt(k, v).apply();
        }
    }

    private void saveGains(String k, int[] gains) {
        if (mPrefs != null && gains != null) {
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < gains.length; i++) {
                if (i > 0) sb.append(',');
                sb.append(gains[i]);
            }
            mPrefs.edit().putString(k, sb.toString()).apply();
        }
    }

    private static int[] parseGains(String s) {
        int[] out = new int[10];
        if (s == null || s.isEmpty()) {
            return out;
        }
        String[] parts = s.split(",");
        for (int i = 0; i < Math.min(10, parts.length); i++) {
            try {
                out[i] = Integer.parseInt(parts[i].trim());
            } catch (NumberFormatException ignored) {
            }
        }
        return out;
    }

    private void ensureEffect() {
        synchronized (mLock) {
            if (mEffect != null) {
                return;
            }
            try {
                Constructor<AudioEffect> ctor = AudioEffect.class.getConstructor(
                        UUID.class, UUID.class, int.class, int.class);
                AudioEffect fx = ctor.newInstance(
                        UUID_EFFECT_TYPE_NULL, UUID_DOLBY_DAP_V3_6, 1, 0);
                mEffect = fx;
                applyAllStateLocked();
                Log.i(TAG, "Dolby DAX 3.6 AudioEffect initialized on session 0");
            } catch (Throwable t) {
                Log.e(TAG, "Failed to init Dolby DAX 3.6 AudioEffect", t);
            }
        }
    }

    private void applyAllStateLocked() {
        if (mEffect == null) {
            return;
        }
        int prof = mapCategoryToDolbyProfile(mCategory);
        setDolbyIntParam(mEffect, EFFECT_PARAM_PROFILE, prof);
        setDolbyIntParam(mEffect, EFFECT_PARAM_EFF_ENAB, mEnabled ? 1 : 0);
        try {
            mEffect.setEnabled(mEnabled);
        } catch (Throwable t) {
            Log.w(TAG, "mEffect.setEnabled failed", t);
        }
        setDolbyDapParam(mEffect, 2, DS_PARAM_IEQ_PRESET, new int[]{mIeqPreset});
        setDolbyDapParam(mEffect, 2, DS_PARAM_GEQ_ENABLE, new int[]{mGeqEnabled ? 1 : 0});
        int[] activeGains = getActiveMusicGainsLocked();
        if (hasNonZero(activeGains)) {
            int[] geq20 = convert10BandTo20BandDolby(activeGains);
            setDolbyDapParam(mEffect, 2, DS_PARAM_GEQ_BAND_GAINS, geq20);
        }
    }

    private int[] getActiveMusicGainsLocked() {
        return hasNonZero(mMusicGeq) ? mMusicGeq : mSpeakerCustomGeq;
    }

    private static boolean hasNonZero(int[] arr) {
        if (arr == null) return false;
        for (int v : arr) {
            if (v != 0) return true;
        }
        return false;
    }

    private void handleSetEnabled(boolean enabled) {
        synchronized (mLock) {
            mEnabled = enabled;
            saveBool("enabled", enabled);
            ensureEffect();
            if (mEffect != null) {
                int pRet = setDolbyIntParam(mEffect, EFFECT_PARAM_EFF_ENAB, enabled ? 1 : 0);
                int eRet = -1;
                try {
                    eRet = mEffect.setEnabled(enabled);
                } catch (Throwable t) {
                    Log.w(TAG, "setEnabled(" + enabled + ") error", t);
                }
                Log.i(TAG, "setEnabled(" + enabled + ") paramRet=" + pRet + " ret=" + eRet);
            }
        }
    }

    private void handleSetCategory(int category) {
        synchronized (mLock) {
            mCategory = category;
            saveInt("category", category);
            ensureEffect();
            if (mEffect != null) {
                int prof = mapCategoryToDolbyProfile(category);
                int ret = setDolbyIntParam(mEffect, EFFECT_PARAM_PROFILE, prof);
                Log.i(TAG, "setEffectCategory(" + category + " -> dolby=" + prof + ") ret=" + ret);
            }
        }
    }

    private void handleSetMusicIeq(int preset) {
        synchronized (mLock) {
            int p = clampIeq(preset);
            mIeqPreset = p;
            saveInt("ieq", p);
            ensureEffect();
            if (mEffect != null) {
                int ret = setDolbyDapParam(mEffect, 2, DS_PARAM_IEQ_PRESET, new int[]{p});
                Log.i(TAG, "setMusicIeqPreset(" + p + ") ret=" + ret);
            }
        }
    }

    private void handleSetGains(int[] gains, boolean persistMusic, boolean isHeadset, int presetType) {
        int[] copy = Arrays.copyOf(gains != null ? gains : new int[10], 10);
        synchronized (mLock) {
            if (persistMusic) {
                mMusicGeq = copy;
                saveGains("music_geq", copy);
            } else if (isHeadset) {
                mHeadsetCustomGeq = copy;
                mHeadsetCustomPreset = presetType;
                saveGains("headset_geq", copy);
                saveInt("headset_preset", presetType);
            } else {
                mSpeakerCustomGeq = copy;
                mSpeakerCustomPreset = presetType;
                saveGains("speaker_geq", copy);
                saveInt("speaker_preset", presetType);
            }
            mGeqEnabled = true;
            saveBool("geq_enabled", true);
            ensureEffect();
            if (mEffect != null) {
                int[] geq20 = convert10BandTo20BandDolby(copy);
                int prof = mapCategoryToDolbyProfile(mCategory);
                int r1 = setDolbyDapParam(mEffect, 2, DS_PARAM_GEQ_BAND_GAINS, geq20);
                if (prof != 2) {
                    setDolbyDapParam(mEffect, prof, DS_PARAM_GEQ_BAND_GAINS, geq20);
                }
                setDolbyDapParam(mEffect, 2, DS_PARAM_GEQ_ENABLE, new int[]{1});
                Log.i(TAG, "setGeqBandGains music=" + persistMusic + " ret=" + r1);
            }
        }
    }

    private void handleSetParameter(String key, String value) {
        if (key == null) return;
        synchronized (mLock) {
            mParams.put(key, value != null ? value : "");
            if ("dolby_geq_on_off".equals(key)
                    || "dolby_geq_state".equals(key)
                    || "geq_enable".equals(key)
                    || "geq_enabled".equals(key)) {
                boolean en = "true".equalsIgnoreCase(value) || "1".equals(value);
                mGeqEnabled = en;
                saveBool("geq_enabled", en);
                ensureEffect();
                if (mEffect != null) {
                    int prof = mapCategoryToDolbyProfile(mCategory);
                    setDolbyDapParam(mEffect, 2, DS_PARAM_GEQ_ENABLE, new int[]{en ? 1 : 0});
                    if (prof != 2) {
                        setDolbyDapParam(mEffect, prof, DS_PARAM_GEQ_ENABLE, new int[]{en ? 1 : 0});
                    }
                }
            }
        }
        Log.i(TAG, "setParameter(" + key + ", " + value + ")");
    }

    private String handleGetParameters(String key) {
        if (key == null) {
            return "";
        }
        if ("dolby_get_device_status".equals(key)) {
            String dev = detectConnectedDevice();
            Log.i(TAG, "dolby_get_device_status -> " + dev);
            return dev;
        }
        if ("dolby_geq_on_off".equals(key)) {
            synchronized (mLock) {
                return mGeqEnabled ? "true" : "false";
            }
        }
        if ("dolby_get_dolby_state".equals(key)) {
            synchronized (mLock) {
                return mEnabled ? "1" : "0";
            }
        }
        if ("dolby_get_dolby_profile".equals(key)) {
            synchronized (mLock) {
                return String.valueOf(mCategory);
            }
        }
        if ("dolby_geq_state".equals(key) || "geq_enable".equals(key) || "geq_enabled".equals(key)) {
            synchronized (mLock) {
                return mGeqEnabled ? "1" : "0";
            }
        }
        synchronized (mLock) {
            String val = mParams.get(key);
            if (val != null) {
                return val;
            }
        }
        return "";
    }

    @SuppressWarnings("deprecation")
    private String detectConnectedDevice() {
        try {
            AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
            if (am == null) {
                return "1";
            }
            AudioDeviceInfo[] devices = am.getDevices(AudioManager.GET_DEVICES_OUTPUTS);
            boolean hasBt = false;
            for (AudioDeviceInfo dev : devices) {
                int type = dev.getType();
                if (type == AudioDeviceInfo.TYPE_WIRED_HEADSET
                        || type == AudioDeviceInfo.TYPE_WIRED_HEADPHONES
                        || type == AudioDeviceInfo.TYPE_USB_HEADSET
                        || type == AudioDeviceInfo.TYPE_USB_DEVICE) {
                    return "4";
                }
                if (type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP
                        || type == AudioDeviceInfo.TYPE_BLE_HEADSET
                        || type == AudioDeviceInfo.TYPE_BLE_SPEAKER
                        || type == AudioDeviceInfo.TYPE_BLE_BROADCAST
                        || type == AudioDeviceInfo.TYPE_HEARING_AID) {
                    hasBt = true;
                }
            }
            if (hasBt || am.isBluetoothA2dpOn()) {
                return "2";
            }
        } catch (Throwable t) {
            Log.w(TAG, "detectConnectedDevice failed", t);
        }
        return "1";
    }

    private static int mapCategoryToDolbyProfile(int rawProfile) {
        switch (rawProfile) {
            case 0: return 0; // Smart -> Dynamic
            case 1: return 2; // ColorOS Music -> Dolby Music
            case 2: return 1; // ColorOS Movie -> Dolby Movie
            case 3: return 3; // Game -> Game1
            case 6:
            case 7:
            case 8:
            case 9: return rawProfile; // Mobility/Environmental
            case 10: return 6; // China environmental default
            case 11: return 0;
            case 12: return 1;
            case 13: return 2;
            case 14: return 3;
            default: return 0;
        }
    }

    private static int clampIeq(int preset) {
        return (preset >= 0 && preset <= 3) ? preset : 0;
    }

    private static int[] convert10BandTo20BandDolby(int[] gains10) {
        int[] scaled10 = new int[10];
        for (int i = 0; i < 10; i++) {
            int raw = gains10[i];
            int db = (Math.abs(raw) >= 100000) ? Math.round(raw / 4194304.0f) : raw;
            if (db < -12) db = -12;
            else if (db > 12) db = 12;
            scaled10[i] = db * 16;
        }

        int[] geq20 = new int[20];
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
        return geq20;
    }

    private Method resolveSetParameterMethod() throws NoSuchMethodException {
        if (mSetParamMethod != null) {
            return mSetParamMethod;
        }
        Method m;
        try {
            m = AudioEffect.class.getMethod("setParameter", int.class, byte[].class);
        } catch (NoSuchMethodException ignored) {
            m = AudioEffect.class.getDeclaredMethod("setParameter", int.class, byte[].class);
        }
        m.setAccessible(true);
        mSetParamMethod = m;
        return m;
    }

    private int setDolbyIntParam(AudioEffect fx, int paramId, int val) {
        try {
            byte[] buf = new byte[12];
            writeInt32LE(paramId, buf, 0);
            writeInt32LE(1, buf, 4);
            writeInt32LE(val, buf, 8);
            Object res = resolveSetParameterMethod().invoke(fx, EFFECT_PARAM_SET_VALUES, buf);
            return res instanceof Integer ? (Integer) res : -1;
        } catch (Throwable t) {
            Log.w(TAG, "setDolbyIntParam failed", t);
            return -1;
        }
    }

    private int setDolbyDapParam(AudioEffect fx, int profile, int dsParamId, int[] values) {
        try {
            int[] safeVals = values != null ? values : new int[0];
            byte[] buf = new byte[(safeVals.length + 4) * 4];
            writeInt32LE(EFFECT_PARAM_CPDP_VALUES, buf, 0);
            writeInt32LE(safeVals.length + 1, buf, 4);
            writeInt32LE(profile, buf, 8);
            writeInt32LE(dsParamId, buf, 12);
            for (int i = 0; i < safeVals.length; i++) {
                writeInt32LE(safeVals[i], buf, 16 + i * 4);
            }
            Object res = resolveSetParameterMethod().invoke(fx, EFFECT_PARAM_SET_VALUES, buf);
            return res instanceof Integer ? (Integer) res : -1;
        } catch (Throwable t) {
            Log.w(TAG, "setDolbyDapParam failed", t);
            return -1;
        }
    }

    private static void writeInt32LE(int value, byte[] dst, int offset) {
        dst[offset] = (byte) (value & 0xff);
        dst[offset + 1] = (byte) ((value >>> 8) & 0xff);
        dst[offset + 2] = (byte) ((value >>> 16) & 0xff);
        dst[offset + 3] = (byte) ((value >>> 24) & 0xff);
    }

    private final class EffectBinder extends Binder {
        @Override
        protected boolean onTransact(int code, Parcel data, Parcel reply, int flags)
                throws RemoteException {
            if (code == INTERFACE_TRANSACTION) {
                if (reply != null) reply.writeString(EFFECT_INTERFACE);
                return true;
            }
            if (code < 1 || code > 16) {
                return super.onTransact(code, data, reply, flags);
            }
            data.enforceInterface(EFFECT_INTERFACE);
            switch (code) {
                case 1: { // setEnabled(boolean)
                    boolean on = data.readInt() != 0;
                    handleSetEnabled(on);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 2: { // getEnabled() -> boolean
                    boolean on;
                    synchronized (mLock) { on = mEnabled; }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeInt(on ? 1 : 0);
                    }
                    return true;
                }
                case 3: { // setMusicIeqPreset(int)
                    int preset = data.readInt();
                    handleSetMusicIeq(preset);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 4: { // getMusicIeqPreset() -> int
                    int p;
                    synchronized (mLock) { p = mIeqPreset; }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeInt(p);
                    }
                    return true;
                }
                case 5: { // setEffectCategory(int)
                    int cat = data.readInt();
                    handleSetCategory(cat);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 6: { // getEffectCategory() -> int
                    int c;
                    synchronized (mLock) { c = mCategory; }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeInt(c);
                    }
                    return true;
                }
                case 7: { // setMusicGeqBandGains(int[])
                    int[] gains = data.createIntArray();
                    handleSetGains(gains, true, false, 0);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 8: { // getMusicGeqBandGains() -> int[]
                    int[] copy;
                    synchronized (mLock) { copy = Arrays.copyOf(mMusicGeq, 10); }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeIntArray(copy);
                    }
                    return true;
                }
                case 9: { // isBtDeviceSupported(String) -> boolean
                    data.readString();
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeInt(1);
                    }
                    return true;
                }
                case 10: { // setParameter(String, String)
                    String k = data.readString();
                    String v = data.readString();
                    handleSetParameter(k, v);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 11: { // getParameters(String) -> String
                    String k = data.readString();
                    String res = handleGetParameters(k);
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeString(res);
                    }
                    return true;
                }
                case 12: { // registerCallback(IBinder)
                    data.readStrongBinder();
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 13: { // unRegisterCallback(IBinder)
                    data.readStrongBinder();
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 14: { // setCustomGeqBandGains(int[], boolean, int)
                    int[] gains = data.createIntArray();
                    boolean isHeadset = data.readInt() != 0;
                    int presetType = data.readInt();
                    handleSetGains(gains, false, isHeadset, presetType);
                    if (reply != null) reply.writeNoException();
                    return true;
                }
                case 15: { // getCustomGeqBandGains(boolean) -> int[]
                    boolean isHeadset = data.readInt() != 0;
                    int[] copy;
                    synchronized (mLock) {
                        copy = Arrays.copyOf(isHeadset ? mHeadsetCustomGeq : mSpeakerCustomGeq, 10);
                    }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeIntArray(copy);
                    }
                    return true;
                }
                case 16: { // getCustomPresetEQType(boolean) -> int
                    boolean isHeadset = data.readInt() != 0;
                    int p;
                    synchronized (mLock) {
                        p = isHeadset ? mHeadsetCustomPreset : mSpeakerCustomPreset;
                    }
                    if (reply != null) {
                        reply.writeNoException();
                        reply.writeInt(p);
                    }
                    return true;
                }
                default:
                    return super.onTransact(code, data, reply, flags);
            }
        }
    }
}
