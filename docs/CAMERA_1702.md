# ColorOS 17.0.2 Camera Integration (`stage129_camera_1702.py`)

This document records the native integration of **OplusCamera `7.012.379` (`vc60000`)** from ColorOS `17.0.2` (`PYB110`) into the Realme GT 2 Pro (`RMX3301`) port, replacing the temporary `GT2Pro_Cam1702_Libs_KSU.zip` module and the superseded `stage129_camera_155.py`.

---

## 1. Root Cause of Black Filters (Solved)

Filters appeared completely black in **both** `OplusCamera 7.006.123 (155)` and `OplusCamera 7.012.379 (17.0.2)`, even after restoring GT 2 Pro's stock `libmsnativefilter.so`.

Root cause analysis via `androguard` on `com.oplus.camera.unit.sdk.jar` (`MeisheFilterSdk` → `MsEffectSdkContextUtils`) revealed **two version mismatches**:

1. **`libMsEffectSdk.so` (the main cause):**
   - `com.oplus.camera.unit.sdk.jar` calls **17 new JNI methods** in `libMsEffectSdk.so`, including `nativeInitWithOptions`, `nativeMsIsRenderCapabilitySupported`, `nativeRenderEffectWithHdrTexture`, `nativeMsSetEffectIntValue/StringValue`, `nativeSetFaceBoxes`, and `nativeMsSetStarFilterAngles`.
   - The copy present in `/product/lib64/` and `/my_product/lib64/` (carried over from GT 2 Pro stock, `219,192 B`, MD5 `332f6a79c2bccef4fe5e5477e869f140`) only exported **11 legacy JNI methods**.
   - The real `17.0.2` library (`382,232 B`, MD5 `427faacacd447632b703709054da4e80`) lives inside `my_product.img:/apex/com.oplus.camera.app.apex!/lib64/libMsEffectSdk.so`.
2. **`libmsnativefilter.so` (secondary fix):**
   - Using GT 2 Pro's stock `6.2 MB` `libmsnativefilter.so` caused:
     - `OCamFilterMeishe.cpp: dlsym MsSetEffectIntValue failed.`
     - `OCamFilterMeishe.cpp: dlsym MsSetEffectStringValue failed.`
   - Replacing it with `17.0.2`'s `11.2 MB` copy (`d15379addfdfb2c33a4cd761ad3210f8`) eliminated both `dlsym` errors and provided `MsIsRenderCapabilitySupported`.

---

## 2. All Required Libraries (Installed Natively)

All 6 libraries are **100% pure Bionic / NDK / EGL / GLES** with **zero VNDK 37 / Android 17 dependencies**, making them completely safe on GT 2 Pro's Android 12 (`VNDK 32`) `odm/vendor`.

| Library | Target Path in ROM | Size | MD5 | SELinux Context | Donor Source |
|---|---|---:|---|---|---|
| `libMsEffectSdk.so` | `my_product/lib64/` | `382,232 B` | `427faacacd447632b703709054da4e80` | `u:object_r:system_file:s0` | `my_product.img:/apex/com.oplus.camera.app.apex!/lib64/` |
| `libmsnativefilter.so` | `odm/lib64/` | `11,264,144 B` | `d15379addfdfb2c33a4cd761ad3210f8` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` |
| `libImplicitWatermark.so` | `odm/lib64/` | `3,008,240 B` | — | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` |
| `libai_perception_scene_detect.so` | `odm/lib64/` | `313,464 B` | — | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` |
| `libaisd.so` | `odm/lib64/` | `1,859,072 B` | — | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` |
| `libaisd_fullfov.so` | `odm/lib64/` | `1,849,496 B` | — | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` |
| `libODNN.so` | `odm/lib64/` | `1,640,872 B` | `d01af34fee35a8bcab40d928095fee98` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` (`DT_NEEDED` patched `libzlib.so` → `libz.so`) |

### APK & Framework
- **`my_product/app/OplusCamera/OplusCamera.apk`:** `7.012.379` (`vc60000`, `176,732,758 B`, MD5 `b383101077ea7813fc70161b9f09b1c3`), extracted from `my_product.img:/apex/com.oplus.camera.app.apex!/app/OplusCamera/OplusCamera.apk`.
- Stale `my_product/app/OplusCamera/oat/arm64/*` and `OplusCamera.apk.prof` from older camera versions are removed (backed up to `v2/50_patches/pre129_cam1702/`).
- `com.oplus.camera.unit.sdk.jar` and `com.oplus.camera.unit.sdk.adapter.jar` are kept **in sync** between `product/framework/` and `my_product/product_overlay/framework/` (ColorOS overlays `/product` at runtime).

---

## 3. Libraries Preserved (Do NOT Replace)

| Library | Why It Must Stay As-Is |
|---|---|
| `odm/lib64/libAncFilter.so` (`1,190,208 B`) | **Critical:** `17.0.2`'s copy inside `com.oplus.camera.aps.algo.library.apex` is a **5.9 KB empty stub** (`dda1eb331dd8836c5d8cf07342d79c75`) with no `libEGL`/`libGLESv3`. Keep GT 2 Pro's real `1.2 MB` implementation. `stage129_camera_1702.py --check` enforces this. |
| `my_product/lib64/libAncFilter_jni.so` (`817,352 B`) | Already byte-identical (`38d38dc92c7811f4b455ba8619a8f962`) across GT 2 Pro stock, `155`, and `17.0.2`. |
| `my_product/lib64/libCombineLut.so` (`223,312 B`) | Already byte-identical (`6e1d33c92ac29972afbc43193d401223`) across GT 2 Pro stock, `155`, and `17.0.2`. |
| `my_product/lib64/libCombineLutJni.so` (`9,928 B`) | Already byte-identical (`6a1d3134fe3d697bd9981b501f58c369`) across `155` and `17.0.2` (adds `initV2/V3` & `processV2/V3` over GT 2 Pro stock `6,112 B`). |
| `odm/lib64/libPolarrRender.so` (`9,466,904 B`) | Identical (`704136faa5be9c1a707a4739dd4d8756`) to GT 2 Pro stock. |
| `odm/etc/camera/meishe_lut/*` | Identical to GT 2 Pro stock (0 new LUTs in `17.0.2`). |

---

## 4. Safety Note: VNDK 32 vs Android 17

Never place Android 17 (`VNDK 37`) libraries directly into `odm/lib64/`, as they shadow GT 2 Pro's Android 12 (`VNDK 32`) libraries and break composer/USB/boot. Every library installed by `stage129_camera_1702.py` was verified with `readelf -d` to link only against pure Bionic/NDK/EGL/GLES libs:

- **`libMsEffectSdk.so`:** `libvndksupport`, `libandroid`, `libjnigraphics`, `liblog`, `libm`, `libdl`, `libc`.
- **`libmsnativefilter.so`:** `libEGL`, `libGLESv2`, `libz`, `liblog`, `libm`, `libdl`, `libc`.

---

## 5. Usage

```bash
# Apply using local saved APK + KSU module zip (fast)
python3 v2/scripts/stage129_camera_1702.py

# Or extract everything straight from op16 17.0.2 donor images
python3 v2/scripts/stage129_camera_1702.py --from-donor

# Verify tree integrity, sizes, MD5s, SELinux contexts, fs_config, and libAncFilter guard
python3 v2/scripts/stage129_camera_1702.py --check
```

After rebuilding `my_product.img` and `odm.img` and flashing, you can remove the temporary `gt2pro_cam1702_libs` KernelSU module.

---

## 6. Additional Camera Optimizations Applied

1. **Removed verbose camera log spam (`my_product/build.prop`):**
   - Deleted `persist.sys.camera.enable.all.log.in.pre=app,unit,aps` (not present in GT 2 Pro stock).
   - Eliminates ~9,000+ `IPU_BaseProcessUnitSDK` log lines per session, reducing CPU/IO overhead while opening the camera and switching filters.
2. **Patched `Starry Mode` crash & RAW size (`com.oplus.camera.unit.sdk.jar`):**
   - Fixed `com.oplus.ocs.camera.producer.mode.StarryMode.getSurfaceSize` (`classes.dex`, code base `0x2f95e0`) which threw `IndexOutOfBoundsException` when `config.getPictureSurfaces()` was empty.
   - Zero-shift in-place two-part bytecode trampoline (`v2`, MD5 `a60c726c8a600cb6f49c529089d8001b`): guards `null` and `isEmpty()`, checks `surfaceType.charAt(0) == 'r'` (`raw_output`, `raw16_output`, `reprocess_input`) to route to `+0x178` (`getSizeByFormat(cameraId, 4/3, 32)` → real RAW size), and routes `preview`/`capture` to `+0x0f2` (`Pair(mPreviewSize, mPreviewSize)`).
   - **Live-verified working on GT 2 Pro (`2ddcd81c`)**; applied to **both** `product/framework/` and `my_product/product_overlay/framework/` in `v2.2` and `v2.3` trees, with stale `com.oplus.camera.unit.sdk.{odex,vdex}` moved to `v2/50_patches/pre129_cam1702/`.
3. **One-time native AOT `speed` compilation (`gt2pro_runtime.sh`):**
   - Added a version-stamped background `cmd package compile -m speed com.oplus.camera` in `v2/50_patches/bake_src/gt2pro_runtime.sh` (synced to `v2/30_tree/system_ext/bin/gt2pro_runtime.sh`), replacing the KSU module's `service.sh`.
4. **`libODNN.so` added (`odm/lib64/`):**
   - Found inside `17.0.2` `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/libODNN.so` (`1,640,872 B`, original MD5 `088d84d96faa435458fa0775d0af9100`).
   - Only imported 3 standard zlib symbols (`compress`, `uncompress`, `zlibVersion`) via `libzlib.so` (which does not exist on GT 2 Pro).
   - Zero-shift patched `DT_NEEDED` from `libzlib.so\0` → `libz.so\0\0\0\0` (patched MD5 `d01af34fee35a8bcab40d928095fee98`), installed into `v2/30_tree/odm/lib64/libODNN.so` with `u:object_r:same_process_hal_file:s0`.

## 7. Note on `Starry Mode` Live Verification

Rebuild and flash `product.img`, `my_product.img`, `odm.img`, and `system_ext.img` (or live-test the patched `com.oplus.camera.unit.sdk.jar` via `mount --bind`) to verify `Starry Mode` on-device without the temporary KSU module.
