/* GT2 Pro ColorOS Port Builder — Vanilla JS Controller */
(function () {
  "use strict";

  const OPTION_DEFINITIONS = [
    {
      key: "dry_run",
      title: "وضع الفحص التجريبي",
      desc: "التحقق من المدخلات والمسارات والبوابات دون كتابة صور ضخمة",
      defaultVal: false,
    },
    {
      key: "use_donor_camera_latest",
      title: "أحدث كاميرا من الدونر + 6 مكتبات",
      desc: "أحدث كاميرا من الدونر + 6 مكتبات الخوارزميات (بدون Camera 155)",
      defaultVal: true,
    },
    {
      key: "use_camera_155",
      title: "كاميرا 155 القديمة (احتياطي)",
      desc: "استخدام كاميرا 155 القديمة (بديل احتياطي فقط)",
      defaultVal: false,
    },
    {
      key: "keep_original_systemui",
      title: "الحفاظ على شهادة SystemUI الأصلية",
      desc: "إبقاء توقيع OPPO الأصلي لمنع انهيار واجهة النظام",
      defaultVal: true,
    },
    {
      key: "use_gt2_adfr2_vrr",
      title: "تحديث الشاشة GT2 ADFR 2.0",
      desc: "استخدام ملف oplus_vrr_config.json الأصلي لمعدل التحديث المتغير",
      defaultVal: true,
    },
    {
      key: "disable_le_audio_bap",
      title: "تعطيل LE Audio BAP",
      desc: "منع مشاكل صوت البلوتوث على معالج SM8450",
      defaultVal: true,
    },
    {
      key: "unlock_call_recording",
      title: "تفعيل تسجيل المكالمات",
      desc: "فتح ميزة تسجيل المكالمات الأصلية في تطبيق الهاتف",
      defaultVal: true,
    },
    {
      key: "unlock_flag_secure",
      title: "تجاوز حماية FLAG_SECURE",
      desc: "السماح بالتقاط وتسجيل الشاشة داخل التطبيقات المحمية",
      defaultVal: true,
    },
    {
      key: "unblock_ai_apps",
      title: "فتح تطبيقات الذكاء الاصطناعي",
      desc: "إلغاء قيود المنطقة لميزات ColorOS AI",
      defaultVal: true,
    },
    {
      key: "egypt_carriers",
      title: "دعم شبكات مصر (VoLTE/VoWiFi)",
      desc: "تضمين إعدادات Vodafone / Orange / Etisalat / WE",
      defaultVal: true,
    },
    {
      key: "include_colorlab",
      title: "دمج تطبيق ColorLab",
      desc: "تثبيت أحدث نسخة ColorLab داخل system_ext/priv-app/ColorLab",
      defaultVal: true,
    },
    {
      key: "include_pui_installer",
      title: "دمج مثبّت الحزم PUI Installer",
      desc: "تثبيت PUI Installer وصلاحياته بدلاً من مثبت الحزم الافتراضي",
      defaultVal: true,
    },
    {
      key: "sf_no_unsignaled_latch",
      title: "منع تأخير فريمات SurfaceFlinger",
      desc: "إضافة oplus.debug.sf.latch_unsignaled=0 لتقليل التقطيع في الفتح والإغلاق",
      defaultVal: true,
    },
    {
      key: "disable_unsupported_idle_maint",
      title: "تعطيل صيانة التخزين غير المدعومة",
      desc: "إيقاف CompressDedup وTurboPocket غير المتوافقين مع كيرنل GT2 Pro",
      defaultVal: true,
    },
    {
      key: "bt_audio_sharing",
      title: "مشاركة صوت البلوتوث لسماعتين",
      desc: "تفعيل خيار تشغيل الصوت على سماعتين معاً عبر Bluetooth A2DP",
      defaultVal: true,
    },
    {
      key: "enable_dual_wifi",
      title: "تسريع Wi-Fi المزدوج (Dual Wi-Fi)",
      desc: "تفعيل Dual STA وإضافة Chrome وPlay Store لقوائم التسريع",
      defaultVal: true,
    },
    {
      key: "enable_never_screen_timeout",
      title: "إضافة خيار \"أبداً\" لإطفاء الشاشة",
      desc: "إتاحة مهلة Never في الإعدادات (تنبيه: تجنّب ترك AMOLED على صورة ثابتة)",
      defaultVal: true,
    },
    {
      key: "runtime_kswapd_ui_aot_privacy",
      title: "تحسينات التشغيل (kswapd + AOT UI + Privacy)",
      desc: "إبعاد kswapd عن Prime CPU وتجميع واجهة النظام AOT وتعطيل إعلانات AdServices",
      defaultVal: true,
    },
    {
      key: "enable_gallery_ai_full",
      title: "فتح كل مزايا ذكاء المعرض (Gallery AI Full)",
      desc: "تفعيل AI Unblur وReflection Remover وComposition وAI HD وAI Eraser وBest Take وRelight وOCR",
      defaultVal: true,
    },
    {
      key: "enable_app_market_sau_updates",
      title: "تحديثات تطبيقات النظام وApp Market (SAU)",
      desc: "الإبقاء على KeKeMarket وSystemAppUpdateService مع باتش تخطي dm-verity ورفع versionCode",
      defaultVal: true,
    },
    {
      key: "patch_contacts_boot_crash",
      title: "إصلاح كراش الخلفية في Contacts",
      desc: "منع StackOverflowError في NightModeUtils.preInflate داخل سجلات الإقلاع",
      defaultVal: true,
    },
    {
      key: "patch_oshare_and_wallpapers",
      title: "باتش OShare TEE + إظهار Blur في Wallpapers",
      desc: "تخطي فحص TEE في OShare وإظهار خيارات Textured blur في الخلفيات",
      defaultVal: true,
    },
    {
      key: "patch_cts_600ms_and_launcher",
      title: "تسريع Circle to Search (600ms) + اللانشر",
      desc: "ضبط مؤقت شريط الإيماءات في OplusLauncher إلى 600ms (مع إبقاء SystemUI أصلية)",
      defaultVal: true,
    },
    {
      key: "enable_themestore_region_fix",
      title: "إصلاح منطقة متجر الثيمات (No Data)",
      desc: "تخطي قيد الدولة/الشريحة في KeKeThemeSpace لفتح الكتالوج الرسمي (بدون تغيير المدفوعات)",
      defaultVal: false,
    },
    {
      key: "enable_per_app_identity_spoof",
      title: "تزييف هوية التطبيقات داخل النظام (بدون LSPosed)",
      desc: "Google Photos (Pixel XL) + الألعاب (90/120 FPS) + Netflix (L1) عبر framework.jar",
      defaultVal: true,
    },
    {
      key: "auto_fetch_github",
      title: "سحب آخر PUI Installer من GitHub عند البناء",
      desc: "تحديث PUI Installer تلقائياً من GitHub قبل التجميع (مع الرجوع للملف المحلي لو مفيش نت)",
      defaultVal: false,
    },
    {
      key: "vbmeta_disable_verity",
      title: "تعطيل AVB/Verity في vbmeta (flags=0x3)",
      desc: "موصى به للـ Clean Flash لضمان الإقلاع بدون مشاكل AVB",
      defaultVal: false,
    },
    {
      key: "reuse_extracted_donor",
      title: "إعادة استخدام الدونر المفكوك (Smart Reuse)",
      desc: "التحقق من صور الدونر المفكوكة مسبقاً واستخدامها مباشرة بدون إعادة فك وتوفير الوقت والمساحة",
      defaultVal: true,
    },
    {
      key: "cleanup_work_after_build",
      title: "تنظيف ملفات العمل تلقائياً بعد البناء",
      desc: "مسح ملفات العمل المؤقتة تلقائياً فور نجاح الـ ZIP لتوفير ~12-15 GB من القرص",
      defaultVal: false,
    },
    {
      key: "skip_zip",
      title: "تخطي إنشاء ملف ZIP",
      desc: "تجهيز صور EROFS فقط بدون ضغط ملف الفلاش النهائي",
      defaultVal: false,
    },
  ];

  const DEFAULT_PREFLIGHT_GATES = [
    { name: "VNDK v32", detail: "vndk.v32.apex" },
    { name: "SM8450 GPU", detail: "gpudrivers.sm8450" },
    { name: "No Camera APEX", detail: "camera APEX removed" },
    { name: "BAP Off", detail: "LE Audio BAP disabled" },
    { name: "SystemUI OPPO Cert", detail: "Original signature intact" },
    { name: "SELinux property_context", detail: "browser_swipeup_anim" },
    { name: "ADFR 2.0 VRR Config", detail: "oplus_vrr_config.json" },
    { name: "Nandswap ZSTD", detail: "init.oplus.nandswap.sh" },
    { name: "No OTA / CN Bloat", detail: "OTA & telemetry cleaned" },
    { name: "ChargeLimit Intact", detail: "APK + permissions" },
    { name: "Dolby Service Bridge", detail: "dolby_service_bridge.xml" },
    { name: "WiFi Service & Meta", detail: "oplus-wifi-service.jar" },
    { name: "Egypt Carriers", detail: "VoLTE / VoWiFi configs" },
    { name: "Boot Image Magic", detail: "ANDROID! header" },
    { name: "Vendor Boot & DTBO Magic", detail: "VNDRBOOT / 0xd7b7ab1e" },
    { name: "Recovery Image Magic", detail: "ANDROID! header" },
  ];

  const DEFAULT_STEPS = [
    { id: "inspect", title: "فحص المدخلات والمساحة والأدوات", status: "pending" },
    { id: "extract", title: "استخراج صور Donor OTA / الكيرنال / الريكافري", status: "pending" },
    { id: "trees", title: "تجهيز الأشجار والباتشات (SM8450 / VRR / Camera)", status: "pending" },
    { id: "dex", title: "تعديل services.jar & oplus-services.jar", status: "pending" },
    { id: "preflight", title: "فحوصات السلامة (16 Preflight Gates)", status: "pending" },
    { id: "repack", title: "إعادة بناء EROFS والتحقق من Super Headroom", status: "pending" },
    { id: "package", title: "إنشاء ملف الفلاش المضغوط (ZIP)", status: "pending" },
  ];

  const MAX_LOG_LINES = 2500;

  const state = {
    options: {},
    running: false,
    stockRequired: false,
    activeDiagTab: "tools",
    eventSource: null,
    pollTimer: null,
    toastTimer: null,
    browse: {
      targetInputId: null,
      mode: "any", // 'any' | 'dir' | 'save_zip'
      currentPath: "/",
      parentPath: null,
      entries: [],
      selectedPath: null,
      selectedIsDir: true,
    },
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatBytes(bytes) {
    if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) return "";
    if (bytes < 1024) return bytes + " B";
    const units = ["KB", "MB", "GB", "TB"];
    let val = bytes / 1024;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx++;
    }
    return val.toFixed(val >= 100 ? 0 : 1) + " " + units[idx];
  }

  function toMiB(val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return null;
    if (val > 1000000) return val / (1024 * 1024);
    return val;
  }

  function showToast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
  }

  async function apiFetch(url, options) {
    const resp = await fetch(url, options);
    const text = await resp.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : {};
    } catch (_) {
      data = { raw: text };
    }
    if (!resp.ok) {
      const errMsg = (data && (data.error || data.message || data.detail)) || ("HTTP " + resp.status);
      throw new Error(errMsg);
    }
    return data;
  }

  // Diagnostic 3-Tab Switcher
  function setActiveDiagTab(tabName) {
    state.activeDiagTab = tabName;
    const map = {
      tools: { btn: "tabBtnTools", panel: "panelTools" },
      patches: { btn: "tabBtnPatches", panel: "panelPatches" },
      partitions: { btn: "tabBtnPartitions", panel: "panelPartitions" },
    };
    Object.entries(map).forEach(([key, ids]) => {
      const active = key === tabName;
      const btn = $(ids.btn);
      const panel = $(ids.panel);
      if (btn) {
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      }
      if (panel) {
        panel.classList.toggle("hidden", !active);
      }
    });
  }

  // Render Patch Options
  function renderOptions() {
    const grid = $("optionsGrid");
    if (!grid) return;
    grid.innerHTML = OPTION_DEFINITIONS.map((opt) => {
      const checked = Boolean(state.options[opt.key]);
      return `
        <label class="option-item ${checked ? "is-checked" : ""}" data-opt-key="${escapeHtml(opt.key)}">
          <div class="option-text">
            <span class="option-title">${escapeHtml(opt.title)}</span>
            <span class="option-key" dir="ltr">${escapeHtml(opt.key)}</span>
            <span class="option-desc">${escapeHtml(opt.desc)}</span>
          </div>
          <span class="switch">
            <input type="checkbox" data-option="${escapeHtml(opt.key)}" ${checked ? "checked" : ""}>
            <span class="slider"></span>
          </span>
        </label>
      `;
    }).join("");

    grid.querySelectorAll('input[type="checkbox"][data-option]').forEach((cb) => {
      cb.addEventListener("change", () => {
        const key = cb.getAttribute("data-option");
        state.options[key] = cb.checked;
        const item = cb.closest(".option-item");
        if (item) item.classList.toggle("is-checked", cb.checked);
      });
    });
  }

  function resetDefaultOptions(backendOptions) {
    const next = {};
    OPTION_DEFINITIONS.forEach((opt) => {
      if (backendOptions && Object.prototype.hasOwnProperty.call(backendOptions, opt.key)) {
        next[opt.key] = Boolean(backendOptions[opt.key]);
      } else {
        next[opt.key] = opt.defaultVal;
      }
    });
    state.options = next;
    renderOptions();
  }

  function collectPayload(overrideDryRun) {
    const opts = Object.assign({}, state.options);
    if (typeof overrideDryRun === "boolean") {
      opts.dry_run = overrideDryRun;
    }
    return {
      stock_path: ($("stockPath").value || "").trim(),
      donor_path: ($("donorPath").value || "").trim(),
      base_port_path: ($("basePortPath").value || "").trim(),
      kernel_path: ($("kernelPath").value || "").trim(),
      recovery_path: ($("recoveryPath").value || "").trim(),
      colorlab_path: ($("colorlabPath").value || "").trim(),
      pui_installer_path: ($("puiInstallerPath").value || "").trim(),
      camera_libs_zip: ($("cameraLibsZip").value || "").trim(),
      camera_apk_path: ($("cameraApkPath").value || "").trim(),
      work_dir: ($("workDir").value || "").trim(),
      output_zip: ($("outputZip").value || "").trim(),
      options: opts,
    };
  }

  // Update Header Disk Badge
  function updateDiskBadge(freeGb) {
    const badge = $("diskBadge");
    const text = $("diskFreeText");
    if (!badge || !text) return;

    badge.classList.remove("disk-low", "disk-warn");
    if (typeof freeGb !== "number" || !Number.isFinite(freeGb)) {
      text.textContent = "-- GB";
      return;
    }
    text.textContent = freeGb.toFixed(1) + " GB";
    if (freeGb < 15) {
      badge.classList.add("disk-low");
    } else if (freeGb < 35) {
      badge.classList.add("disk-warn");
    }
  }

  function extractFreeGbFromDefaults(data) {
    if (!data || typeof data !== "object") return null;
    if (typeof data.disk_free_gb === "number") return data.disk_free_gb;
    if (Array.isArray(data.disks) && data.disks.length > 0) {
      const workDir = data.work_dir || "";
      let best = data.disks[0];
      for (const d of data.disks) {
        const mount = d.mount || d.path || "";
        if (mount && workDir.startsWith(mount)) {
          if (!best || mount.length > (best.mount || best.path || "").length) {
            best = d;
          }
        }
      }
      const val = best.free_gb ?? best.available_gb ?? best.free;
      if (typeof val === "number") return val;
    }
    return null;
  }

  // Load Defaults
  async function loadDefaults() {
    resetDefaultOptions(null);
    renderSteps(DEFAULT_STEPS);
    renderPreflight(null);

    try {
      const data = await apiFetch("/api/defaults");
      if (data.stock_path != null) $("stockPath").value = data.stock_path;
      if (data.donor_path != null) $("donorPath").value = data.donor_path;
      if (data.base_port_path != null) $("basePortPath").value = data.base_port_path;
      if (data.kernel_path != null) $("kernelPath").value = data.kernel_path;
      if (data.recovery_path != null) $("recoveryPath").value = data.recovery_path;
      if (data.colorlab_path != null) $("colorlabPath").value = data.colorlab_path;
      if (data.pui_installer_path != null) $("puiInstallerPath").value = data.pui_installer_path;
      if (data.camera_libs_zip != null) $("cameraLibsZip").value = data.camera_libs_zip;
      if (data.camera_apk_path != null) $("cameraApkPath").value = data.camera_apk_path;
      if (data.github_repos && typeof data.github_repos === "object") {
        if (data.github_repos.colorlab) $("colorlabRepo").value = data.github_repos.colorlab;
        if (data.github_repos.pui_installer) $("puiInstallerRepo").value = data.github_repos.pui_installer;
      }
      if (data.work_dir != null) $("workDir").value = data.work_dir;
      if (data.output_zip != null) $("outputZip").value = data.output_zip;
      if (data.options && typeof data.options === "object") {
        resetDefaultOptions(data.options);
      }
      const freeGb = extractFreeGbFromDefaults(data);
      if (freeGb != null) updateDiskBadge(freeGb);
    } catch (err) {
      appendLog("[UI] Warning: could not load /api/defaults (" + err.message + ")", "warn");
    }
  }

  // Inline Badge Helper for Donor / Kernel / Recovery
  function setInlineInfoBadge(elId, info, fallbackLabel) {
    const el = $(elId);
    if (!el) return;
    if (!info) {
      el.className = "inline-badge badge-neutral";
      el.textContent = fallbackLabel || "--";
      el.title = "";
      return;
    }
    if (typeof info === "string") {
      el.className = "inline-badge badge-ok";
      el.textContent = info;
      el.title = info;
      return;
    }
    const ok = info.ok !== undefined ? Boolean(info.ok) : Boolean(info.exists !== false);
    const parts = [];
    if (info.kind) parts.push(String(info.kind));
    else if (info.type) parts.push(String(info.type));
    else if (info.version) parts.push(String(info.version));
    else if (info.ota_version) parts.push(String(info.ota_version));
    if (typeof info.size_mb === "number") parts.push(info.size_mb.toFixed(1) + " MB");
    else if (typeof info.size_gb === "number") parts.push(info.size_gb.toFixed(2) + " GB");
    const label = parts.length > 0 ? parts.join(" · ") : (info.detail || (ok ? "OK" : "Invalid"));
    el.className = "inline-badge " + (ok ? "badge-ok" : "badge-fail");
    el.textContent = (ok ? "✓ " : "✕ ") + label;
    el.title = info.detail || label;
  }

  function updateStockRequirementUI(stockRequired) {
    state.stockRequired = Boolean(stockRequired);
    const banner = $("stockStatusBanner");
    const icon = $("stockBannerIcon");
    const text = $("stockBannerText");
    const box = $("stockFieldBox");
    const reqBadge = $("stockReqBadge");

    if (state.stockRequired) {
      banner.className = "stock-status-banner stock-banner-warn";
      icon.textContent = "!";
      text.textContent = "في بارتشنات معدّلة ناقصة — اختر روم الستوك عشان نجهزها";
      box.classList.add("stock-required");
      box.classList.remove("stock-optional");
      reqBadge.className = "inline-badge badge-required";
      reqBadge.textContent = "مطلوب (Required)";
    } else {
      banner.className = "stock-status-banner stock-banner-ok";
      icon.textContent = "✓";
      text.textContent = "كل البارتشنات المعدّلة جاهزة — مش محتاج روم الستوك";
      box.classList.remove("stock-required");
      box.classList.add("stock-optional");
      reqBadge.className = "inline-badge badge-optional";
      reqBadge.textContent = "اختياري (Optional)";
    }
  }

  function updateTabCount(elId, okCount, totalCount) {
    const el = $(elId);
    if (!el) return;
    el.textContent = `${okCount}/${totalCount}`;
    el.classList.remove("all-ok", "has-fail");
    if (totalCount > 0) {
      el.classList.add(okCount === totalCount ? "all-ok" : "has-fail");
    }
  }

  // Inspect Inputs (auto-runs on page load + on button click)
  function normalizeInfoPairs(prefix, info) {
    const pairs = [];
    if (info == null) return pairs;
    if (typeof info === "string") {
      pairs.push({ label: prefix, value: info });
      return pairs;
    }
    if (typeof info !== "object") return pairs;

    const labelMap = {
      version: "الإصدار",
      ota_version: "نسخة OTA",
      display_id: "رقم البناء",
      build_id: "رقم البناء",
      security_patch: "التحديث الأمني",
      android_version: "أندرويد",
      coloros_version: "ColorOS",
      device: "الجهاز",
      model: "الطراز",
      type: "النوع",
      size_gb: "الحجم (GB)",
      size_mb: "الحجم (MB)",
      summary: "الملخص",
    };

    for (const [k, v] of Object.entries(info)) {
      if (v == null || v === "" || k === "path" || k === "exists" || k === "ok") continue;
      if (typeof v === "object" && !Array.isArray(v)) continue;
      const valStr = Array.isArray(v) ? v.join(", ") : String(v);
      const prettyKey = labelMap[k] || k;
      pairs.push({ label: prefix + " · " + prettyKey, value: valStr });
    }
    return pairs;
  }

  function renderDiagnosticPills(gridId, countId, items) {
    const grid = $(gridId);
    if (!grid) return;
    let list = [];
    if (Array.isArray(items)) {
      list = items.map((t) => ({
        name: t.name || String(t),
        ok: Boolean(t.ok !== undefined ? t.ok : t.available),
        tip: [t.path, t.detail].filter(Boolean).join(" — "),
      }));
    } else if (items && typeof items === "object") {
      list = Object.entries(items).map(([name, val]) => ({
        name,
        ok: Boolean(val),
        tip: "",
      }));
    }

    const okCount = list.filter((i) => i.ok).length;
    updateTabCount(countId, okCount, list.length);

    if (list.length === 0) {
      grid.innerHTML = '<span class="diag-placeholder">لا توجد بيانات فحص متاحة</span>';
      return;
    }

    grid.innerHTML = list
      .map(
        (item) => `
          <span class="tool-pill ${item.ok ? "ok" : "fail"}" dir="ltr" title="${escapeHtml(item.tip || item.name)}">
            <span>${item.ok ? "✓" : "✕"}</span>
            <span>${escapeHtml(item.name)}</span>
          </span>
        `
      )
      .join("");
  }

  function renderReadyPartitions(partitions) {
    const grid = $("diagPartitionsGrid");
    if (!grid) return;
    const list = Array.isArray(partitions) ? partitions : [];
    const okCount = list.filter((p) => Boolean(p.ok)).length;
    updateTabCount("countPartitions", okCount, list.length);

    if (list.length === 0) {
      grid.innerHTML = '<span class="diag-placeholder">لا توجد بيانات بارتشنات</span>';
      return;
    }

    grid.innerHTML = list
      .map((p) => {
        const ok = Boolean(p.ok);
        const sizeTxt = typeof p.size_mb === "number" ? p.size_mb.toFixed(1) + " MB" : "--";
        const hdrTxt = p.header_ok === false ? "BAD HDR" : ok ? "READY" : "MISSING";
        const detail = p.detail || "";
        return `
          <div class="part-tile ${ok ? "ok" : "fail"}" title="${escapeHtml(detail)}">
            <div class="part-tile-top">
              <span class="part-name" dir="ltr">${escapeHtml(p.name || "part")}</span>
              <span class="part-state" dir="ltr">${hdrTxt}</span>
            </div>
            <span class="part-meta" dir="ltr">${escapeHtml(sizeTxt)}${detail ? " · " + escapeHtml(detail) : ""}</span>
          </div>
        `;
      })
      .join("");
  }

  async function runInspect(silent) {
    const btn = $("btnInspect");
    const badge = $("inspectStatusBadge");
    btn.disabled = true;
    const origHtml = btn.innerHTML;
    btn.textContent = "جارٍ الفحص...";
    badge.className = "inspect-badge pending";
    badge.textContent = "جارٍ الفحص...";

    try {
      const payload = collectPayload();
      const res = await apiFetch("/api/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          stock_path: payload.stock_path,
          donor_path: payload.donor_path,
          base_port_path: payload.base_port_path,
          kernel_path: payload.kernel_path,
          recovery_path: payload.recovery_path,
          colorlab_path: payload.colorlab_path,
          pui_installer_path: payload.pui_installer_path,
          camera_libs_zip: payload.camera_libs_zip,
          camera_apk_path: payload.camera_apk_path,
          work_dir: payload.work_dir,
          options: payload.options,
        }),
      });

      const ok = Boolean(res.ok !== undefined ? res.ok : !(res.warnings && res.warnings.length));
      badge.className = "inspect-badge " + (ok ? "ok" : "fail");
      badge.textContent = ok ? "جاهز · READY" : "يوجد ملاحظات · CHECK";

      if (typeof res.disk_free_gb === "number") {
        updateDiskBadge(res.disk_free_gb);
      }

      // 3-Tab Diagnostics
      renderDiagnosticPills("diagToolsGrid", "countTools", res.tools);
      renderDiagnosticPills("diagPatchesGrid", "countPatches", res.patches);
      renderReadyPartitions(res.ready_partitions);

      // Stock required dynamic state
      const stockReq =
        res.stock_required !== undefined
          ? Boolean(res.stock_required)
          : Array.isArray(res.ready_partitions) && res.ready_partitions.some((p) => !p.ok);
      updateStockRequirementUI(stockReq);

      // Inline badges for Donor / Kernel / Recovery / ColorLab / PUI Installer
      setInlineInfoBadge("donorInfoBadge", res.donor_info, "--");
      setInlineInfoBadge("kernelInfoBadge", res.kernel_info, "--");
      setInlineInfoBadge("recoveryInfoBadge", res.recovery_info, "--");
      const clInfo =
        res.colorlab_info ||
        (res.inputs && res.inputs.colorlab) ||
        (Array.isArray(res.patches) && res.patches.find((p) => /colorlab/i.test(String(p.name || ""))));
      const puiInfo =
        res.pui_installer_info ||
        (res.inputs && res.inputs.pui_installer) ||
        (Array.isArray(res.patches) && res.patches.find((p) => /pui/i.test(String(p.name || ""))));
      setInlineInfoBadge("colorlabInfoBadge", clInfo, "--");
      setInlineInfoBadge("puiInstallerInfoBadge", puiInfo, "--");
      const camLibsInfo =
        res.camera_libs_info ||
        (res.inputs && res.inputs.camera_libs_zip) ||
        (Array.isArray(res.patches) && res.patches.find((p) => /cam.*lib|GT2Pro_Cam/i.test(String(p.name || ""))));
      const camApkInfo =
        res.camera_apk_info ||
        (res.inputs && res.inputs.camera_apk_path);
      setInlineInfoBadge("cameraLibsInfoBadge", camLibsInfo, "--");
      if (camApkInfo) {
        setInlineInfoBadge("cameraApkInfoBadge", camApkInfo, "Auto (Donor)");
      } else {
        const apkBadge = $("cameraApkInfoBadge");
        if (apkBadge) {
          apkBadge.className = "inline-badge badge-optional";
          apkBadge.textContent = "Auto (Donor)";
        }
      }

      // Summary info strip (Donor + Stock metadata if present)
      const pairs = [];
      pairs.push(...normalizeInfoPairs("Donor", res.donor_info));
      if (stockReq || (res.stock_info && res.stock_info.exists)) {
        pairs.push(...normalizeInfoPairs("Stock", res.stock_info));
      }
      const summaryEl = $("inspectInfoGrid");
      if (pairs.length > 0) {
        summaryEl.classList.remove("hidden");
        summaryEl.innerHTML = pairs
          .slice(0, 6)
          .map(
            (p) => `
              <div class="info-kv">
                <span class="kv-label">${escapeHtml(p.label)}</span>
                <span class="kv-val" dir="ltr">${escapeHtml(p.value)}</span>
              </div>
            `
          )
          .join("");
      } else {
        summaryEl.classList.add("hidden");
        summaryEl.innerHTML = "";
      }

      // Warnings
      const warnings = Array.isArray(res.warnings) ? res.warnings : [];
      const warnBox = $("inspectWarnings");
      if (warnings.length > 0) {
        warnBox.classList.remove("hidden");
        warnBox.innerHTML =
          "<strong>تحذيرات وملاحظات الفحص:</strong><ul>" +
          warnings.map((w) => "<li>" + escapeHtml(w) + "</li>").join("") +
          "</ul>";
      } else {
        warnBox.classList.add("hidden");
        warnBox.innerHTML = "";
      }

      if (!silent) {
        appendLog(
          "[Inspect] " +
            (ok ? "Environment & inputs verified OK." : "Inspect completed with warnings.") +
            (stockReq ? " (Stock ROM required)" : " (All ready partitions OK — Stock optional)"),
          ok ? "ok" : "warn"
        );
      }
    } catch (err) {
      badge.className = "inspect-badge fail";
      badge.textContent = "خطأ · ERROR";
      const warnBox = $("inspectWarnings");
      warnBox.classList.remove("hidden");
      warnBox.textContent = "فشل فحص المدخلات: " + err.message;
      appendLog("[Inspect] Error: " + err.message, "err");
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
    }
  }

  // Pipeline Status Rendering
  function updateStatusPill(statusData) {
    const pill = $("statusPill");
    const text = $("statusPillText");
    if (!pill || !text) return;

    pill.classList.remove("status-idle", "status-running", "status-done", "status-error");

    const running = Boolean(statusData && statusData.running);
    const hasError = Boolean(statusData && statusData.error);
    const rawState = String((statusData && (statusData.state || statusData.status)) || "").toLowerCase();
    const percent = Number((statusData && statusData.percent) || 0);

    if (running || rawState === "running") {
      pill.classList.add("status-running");
      text.textContent = "قيد التنفيذ · Running";
    } else if (hasError || rawState === "error" || rawState === "failed") {
      pill.classList.add("status-error");
      text.textContent = "خطأ · Error";
    } else if (rawState === "done" || rawState === "completed" || rawState === "success" || (percent >= 100 && !running)) {
      pill.classList.add("status-done");
      text.textContent = "مكتمل · Done";
    } else if (rawState === "cancelled" || rawState === "canceled") {
      pill.classList.add("status-error");
      text.textContent = "تم الإيقاف · Cancelled";
    } else {
      pill.classList.add("status-idle");
      text.textContent = "خامل · Idle";
    }
  }

  function normalizeStepStatus(raw) {
    const s = String(raw || "pending").toLowerCase();
    if (s === "running" || s === "active" || s === "in_progress") return "running";
    if (s === "done" || s === "ok" || s === "completed" || s === "success" || s === "passed") return "done";
    if (s === "error" || s === "failed" || s === "fail") return "error";
    if (s === "skipped") return "skipped";
    return "pending";
  }

  function renderSteps(steps) {
    const list = $("stepsList");
    if (!list) return;
    const items = Array.isArray(steps) && steps.length > 0 ? steps : DEFAULT_STEPS;
    list.innerHTML = items
      .map((step, idx) => {
        const st = normalizeStepStatus(step.status);
        let icon = String(idx + 1);
        if (st === "done") icon = "✓";
        else if (st === "error") icon = "!";
        else if (st === "running") icon = "▶";
        else if (st === "skipped") icon = "–";

        const title = step.title || step.name || step.id || ("Step " + (idx + 1));
        return `
          <li class="step-item step-${st}">
            <div class="step-main">
              <span class="step-icon">${icon}</span>
              <span>${escapeHtml(title)}</span>
            </div>
            <span class="step-status-label">${escapeHtml(st)}</span>
          </li>
        `;
      })
      .join("");
  }

  function renderPreflight(preflight) {
    const grid = $("preflightGrid");
    const countPill = $("preflightCountPill");
    if (!grid) return;

    if (!Array.isArray(preflight) || preflight.length === 0) {
      if (countPill) {
        countPill.textContent = `0/${DEFAULT_PREFLIGHT_GATES.length}`;
        countPill.classList.remove("all-ok", "has-fail");
      }
      grid.innerHTML = DEFAULT_PREFLIGHT_GATES.map(
        (g) => `
          <div class="gate-badge gate-pending">
            <div class="gate-top">
              <span class="gate-name" dir="ltr">${escapeHtml(g.name)}</span>
              <span class="gate-state">WAIT</span>
            </div>
            <span class="gate-detail" dir="ltr">${escapeHtml(g.detail)}</span>
          </div>
        `
      ).join("");
      return;
    }

    const passed = preflight.filter((g) => Boolean(g.ok)).length;
    const failed = preflight.filter((g) => g.ok === false).length;
    if (countPill) {
      countPill.textContent = `${passed}/${preflight.length}`;
      countPill.classList.remove("all-ok", "has-fail");
      if (failed > 0) countPill.classList.add("has-fail");
      else if (passed === preflight.length && preflight.length > 0) countPill.classList.add("all-ok");
    }

    grid.innerHTML = preflight
      .map((g) => {
        const isPending = g.ok === null || g.ok === undefined;
        const ok = Boolean(g.ok);
        const cls = isPending ? "gate-pending" : ok ? "gate-ok" : "gate-fail";
        const stateLabel = isPending ? "WAIT" : ok ? "PASS" : "FAIL";
        const detail = g.detail || g.message || "";
        return `
          <div class="gate-badge ${cls}" title="${escapeHtml(detail)}">
            <div class="gate-top">
              <span class="gate-name" dir="ltr">${escapeHtml(g.name || "Gate")}</span>
              <span class="gate-state">${stateLabel}</span>
            </div>
            <span class="gate-detail" dir="ltr">${escapeHtml(detail || "—")}</span>
          </div>
        `;
      })
      .join("");
  }

  function updateSuperHeadroom(usedRaw, limitRaw) {
    const textEl = $("superHeadroomText");
    const fillEl = $("superProgressFill");
    if (!textEl || !fillEl) return;

    const used = toMiB(usedRaw);
    const limit = toMiB(limitRaw);

    fillEl.classList.remove("warn", "danger");
    if (used == null || limit == null || limit <= 0) {
      textEl.textContent = "-- / -- MiB";
      fillEl.style.width = "0%";
      return;
    }

    const pct = Math.min(100, Math.max(0, (used / limit) * 100));
    const free = Math.max(0, limit - used);
    textEl.textContent = `${used.toFixed(0)} / ${limit.toFixed(0)} MiB (${free.toFixed(0)} MiB free)`;
    fillEl.style.width = pct.toFixed(1) + "%";

    if (pct >= 96) fillEl.classList.add("danger");
    else if (pct >= 88) fillEl.classList.add("warn");
  }

  function applyStatus(data) {
    if (!data || typeof data !== "object") return;

    const running = Boolean(data.running);
    state.running = running;

    updateStatusPill(data);

    // Toggle Action Buttons
    $("btnDryRun").disabled = running;
    $("btnBuild").disabled = running;
    $("btnCancel").disabled = !running;

    // Progress
    const pct = Math.min(100, Math.max(0, Number(data.percent) || 0));
    $("percentReadout").textContent = Math.round(pct) + "%";
    $("mainProgressFill").style.width = pct + "%";
    $("mainProgressTrack").setAttribute("aria-valuenow", String(Math.round(pct)));

    const stepText = data.step || data.message || (running ? "جارٍ التنفيذ..." : pct >= 100 ? "اكتملت العملية" : "في انتظار التشغيل...");
    $("currentStepLabel").textContent = stepText;

    const jobTag = $("jobIdTag");
    if (data.job_id) {
      jobTag.textContent = "Job #" + data.job_id;
      jobTag.classList.remove("hidden");
    } else {
      jobTag.classList.add("hidden");
    }

    // Super headroom
    updateSuperHeadroom(
      data.super_used !== undefined ? data.super_used : data.super_used_mib,
      data.super_limit !== undefined ? data.super_limit : data.super_limit_mib
    );

    // Steps & Preflight
    if (Array.isArray(data.steps) && data.steps.length > 0) {
      renderSteps(data.steps);
    }
    if (Array.isArray(data.preflight) && data.preflight.length > 0) {
      renderPreflight(data.preflight);
    }

    // Error / Success banners
    const errBanner = $("buildErrorBanner");
    const okBanner = $("buildSuccessBanner");
    if (data.error) {
      errBanner.textContent = "خطأ في البناء: " + data.error;
      errBanner.classList.remove("hidden");
    } else {
      errBanner.classList.add("hidden");
    }

    if (!running && !data.error && pct >= 100 && data.output_zip) {
      okBanner.innerHTML = 'تم البناء بنجاح! الملف الناتج: <code dir="ltr">' + escapeHtml(data.output_zip) + "</code>";
      okBanner.classList.remove("hidden");
    } else {
      okBanner.classList.add("hidden");
    }
  }

  async function pollStatus() {
    try {
      const data = await apiFetch("/api/status");
      applyStatus(data);
    } catch (_) {
      // Ignore transient poll failures
    }
  }

  // Start Build / Dry Run / Cancel
  async function startJob(isDryRun) {
    state.options.dry_run = Boolean(isDryRun);
    const dryCb = document.querySelector('input[data-option="dry_run"]');
    if (dryCb) {
      dryCb.checked = state.options.dry_run;
      const item = dryCb.closest(".option-item");
      if (item) item.classList.toggle("is-checked", dryCb.checked);
    }

    const payload = collectPayload(isDryRun);
    if (!payload.donor_path) {
      showToast("يرجى تحديد مسار نسخة الدونر (Donor OTA) أولاً");
      return;
    }
    if (state.stockRequired && !payload.stock_path) {
      showToast("توجد بارتشنات معدّلة ناقصة — يرجى تحديد مسار روم الستوك أولاً");
      $("stockPath").focus();
      return;
    }

    $("buildErrorBanner").classList.add("hidden");
    $("buildSuccessBanner").classList.add("hidden");
    $("btnDryRun").disabled = true;
    $("btnBuild").disabled = true;

    try {
      appendLog(
        "=== Starting " + (isDryRun ? "DRY RUN" : "PORT BUILD") + " (" + payload.donor_path + ") ===",
        "step"
      );
      const res = await apiFetch("/api/build", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res && res.job_id) {
        appendLog("[UI] Job started: " + res.job_id, "info");
      }
      await pollStatus();
    } catch (err) {
      $("btnDryRun").disabled = false;
      $("btnBuild").disabled = false;
      $("buildErrorBanner").textContent = "تعذر بدء العملية: " + err.message;
      $("buildErrorBanner").classList.remove("hidden");
      appendLog("[UI] Failed to start build: " + err.message, "err");
    }
  }

  async function cancelJob() {
    const btn = $("btnCancel");
    btn.disabled = true;
    try {
      await apiFetch("/api/cancel", { method: "POST" });
      appendLog("[UI] Cancel requested...", "warn");
      showToast("تم إرسال طلب الإيقاف");
      await pollStatus();
    } catch (err) {
      appendLog("[UI] Cancel error: " + err.message, "err");
      showToast("فشل الإيقاف: " + err.message);
    }
  }

  // Live Console & SSE
  function classifyLogLine(line, explicitLevel) {
    if (explicitLevel) {
      const lv = String(explicitLevel).toLowerCase();
      if (lv === "error" || lv === "err") return "err";
      if (lv === "warn" || lv === "warning") return "warn";
      if (lv === "ok" || lv === "success") return "ok";
      if (lv === "step") return "step";
      if (lv === "info") return "info";
    }
    const upper = String(line).toUpperCase();
    if (upper.includes("ERROR") || upper.includes("FAIL") || upper.includes("TRACEBACK") || upper.includes("EXCEPTION")) return "err";
    if (upper.includes("WARN")) return "warn";
    if (upper.includes("[PASS]") || upper.includes("SUCCESS") || upper.includes("DONE") || upper.includes("OK")) return "ok";
    if (upper.startsWith("===") || upper.startsWith("[STEP") || upper.includes("STAGE")) return "step";
    return "";
  }

  function appendLog(line, level) {
    const consoleEl = $("consoleOutput");
    if (!consoleEl) return;

    const div = document.createElement("div");
    const cls = classifyLogLine(line, level);
    div.className = "log-line" + (cls ? " log-" + cls : "");
    div.textContent = String(line);
    consoleEl.appendChild(div);

    while (consoleEl.childNodes.length > MAX_LOG_LINES) {
      consoleEl.removeChild(consoleEl.firstChild);
    }

    if ($("autoScrollCheck") && $("autoScrollCheck").checked) {
      consoleEl.scrollTop = consoleEl.scrollHeight;
    }
  }

  function handleSsePayload(rawData) {
    if (!rawData) return;
    let parsed = null;
    try {
      parsed = JSON.parse(rawData);
    } catch (_) {
      appendLog(rawData);
      return;
    }

    if (!parsed || typeof parsed !== "object") {
      appendLog(String(parsed));
      return;
    }

    const type = String(parsed.type || "").toLowerCase();
    if (type === "status") {
      applyStatus(parsed.data && typeof parsed.data === "object" ? parsed.data : parsed);
      return;
    }

    if (type === "log" || parsed.line !== undefined || parsed.message !== undefined) {
      const text = parsed.line !== undefined ? parsed.line : parsed.message;
      const prefix = parsed.ts ? `[${parsed.ts}] ` : "";
      appendLog(prefix + text, parsed.level);
      return;
    }

    if ("running" in parsed || "percent" in parsed || "steps" in parsed) {
      applyStatus(parsed);
    } else {
      appendLog(JSON.stringify(parsed));
    }
  }

  function connectLogStream() {
    if (state.eventSource) {
      try {
        state.eventSource.close();
      } catch (_) {}
      state.eventSource = null;
    }

    const ind = $("sseIndicator");
    const txt = $("sseStatusText");

    if (typeof EventSource === "undefined") {
      if (ind) ind.className = "sse-indicator disconnected";
      if (txt) txt.textContent = "المتصفح لا يدعم SSE";
      return;
    }

    const es = new EventSource("/api/logs/stream");
    state.eventSource = es;

    es.onopen = () => {
      if (ind) ind.className = "sse-indicator connected";
      if (txt) txt.textContent = "متصل ببث السجلات المباشر";
    };

    es.onmessage = (ev) => {
      handleSsePayload(ev.data);
    };

    es.addEventListener("log", (ev) => handleSsePayload(ev.data));
    es.addEventListener("status", (ev) => {
      try {
        applyStatus(JSON.parse(ev.data));
      } catch (_) {}
    });

    es.onerror = () => {
      if (ind) ind.className = "sse-indicator disconnected";
      if (txt) txt.textContent = "انقطع الاتصال — جارٍ إعادة المحاولة...";
    };
  }

  // Browse Modal
  function openBrowseModal(targetInputId, mode) {
    state.browse.targetInputId = targetInputId;
    state.browse.mode = mode || "any";

    const currentVal = ($(targetInputId).value || "").trim();
    let startPath = currentVal || "/run/media/eslam/linux/rom";
    if (
      (mode === "save_zip" ||
        targetInputId === "kernelPath" ||
        targetInputId === "recoveryPath" ||
        targetInputId === "donorPath" ||
        targetInputId === "colorlabPath" ||
        targetInputId === "puiInstallerPath" ||
        targetInputId === "cameraLibsZip" ||
        targetInputId === "cameraApkPath") &&
      (startPath.endsWith(".zip") || startPath.endsWith(".img") || startPath.endsWith(".apk"))
    ) {
      const idx = startPath.lastIndexOf("/");
      startPath = idx > 0 ? startPath.slice(0, idx) : "/";
    }

    const hintMap = {
      dir: "اختر مجلداً ثم اضغط «اختيار هذا المسار»",
      save_zip: "اختر مجلد الحفظ أو ملف ZIP موجود",
      any: "اختر ملفاً (.img / .zip) أو مجلداً (انقر نقراً مزدوجاً لفتح المجلد)",
    };
    $("browseModalHint").textContent = hintMap[state.browse.mode] || hintMap.any;
    $("browseFilterInput").value = "";
    $("browseModal").classList.remove("hidden");

    loadBrowsePath(startPath);
  }

  function closeBrowseModal() {
    $("browseModal").classList.add("hidden");
  }

  async function loadBrowsePath(path) {
    const listEl = $("browseList");
    listEl.innerHTML = '<div class="browse-empty">جارٍ التحميل...</div>';

    try {
      const data = await apiFetch("/api/browse?path=" + encodeURIComponent(path || "/"));
      state.browse.currentPath = data.path || path || "/";
      state.browse.parentPath = data.parent !== undefined ? data.parent : null;
      state.browse.entries = Array.isArray(data.entries) ? data.entries : [];
      state.browse.selectedPath = state.browse.currentPath;
      state.browse.selectedIsDir = true;

      $("browsePathInput").value = state.browse.currentPath;
      $("browseSelectedPreview").textContent = state.browse.currentPath;
      $("btnBrowseUp").disabled = !state.browse.parentPath || state.browse.parentPath === state.browse.currentPath;

      renderBrowseEntries();
    } catch (err) {
      if (path && path !== "/" && path !== "/run/media/eslam/linux/rom") {
        loadBrowsePath("/run/media/eslam/linux/rom");
        return;
      }
      listEl.innerHTML = '<div class="browse-empty">تعذر فتح المسار: ' + escapeHtml(err.message) + "</div>";
    }
  }

  function renderBrowseEntries() {
    const listEl = $("browseList");
    const filter = ($("browseFilterInput").value || "").trim().toLowerCase();
    const mode = state.browse.mode;

    const filtered = state.browse.entries.filter((entry) => {
      if (mode === "dir" && !entry.is_dir) return false;
      if (filter && !String(entry.name || "").toLowerCase().includes(filter)) return false;
      return true;
    });

    if (filtered.length === 0) {
      listEl.innerHTML = '<div class="browse-empty">لا توجد عناصر مطابقة في هذا المجلد</div>';
      return;
    }

    filtered.sort((a, b) => {
      if (Boolean(a.is_dir) !== Boolean(b.is_dir)) return a.is_dir ? -1 : 1;
      return String(a.name || "").localeCompare(String(b.name || ""));
    });

    listEl.innerHTML = filtered
      .map((entry) => {
        const isDir = Boolean(entry.is_dir);
        const isSelected = state.browse.selectedPath === entry.path;
        const sizeStr = isDir ? "DIR" : formatBytes(entry.size);
        return `
          <div class="browse-row ${isSelected ? "selected" : ""}" data-path="${escapeHtml(entry.path)}" data-dir="${isDir ? "1" : "0"}">
            <div class="browse-row-main">
              <span class="browse-icon">${isDir ? "📁" : "📦"}</span>
              <span class="browse-name">${escapeHtml(entry.name)}</span>
            </div>
            <span class="browse-size" dir="ltr">${escapeHtml(sizeStr)}</span>
          </div>
        `;
      })
      .join("");

    listEl.querySelectorAll(".browse-row").forEach((row) => {
      row.addEventListener("click", () => {
        const p = row.getAttribute("data-path");
        const isDir = row.getAttribute("data-dir") === "1";
        state.browse.selectedPath = p;
        state.browse.selectedIsDir = isDir;
        $("browseSelectedPreview").textContent = p;
        listEl.querySelectorAll(".browse-row.selected").forEach((r) => r.classList.remove("selected"));
        row.classList.add("selected");
      });

      row.addEventListener("dblclick", () => {
        const p = row.getAttribute("data-path");
        const isDir = row.getAttribute("data-dir") === "1";
        if (isDir) {
          loadBrowsePath(p);
        } else {
          state.browse.selectedPath = p;
          state.browse.selectedIsDir = false;
          confirmBrowseSelection();
        }
      });
    });
  }

  function confirmBrowseSelection() {
    const targetId = state.browse.targetInputId;
    if (!targetId) return;
    let chosen = state.browse.selectedPath || state.browse.currentPath;
    if (state.browse.mode === "save_zip" && state.browse.selectedIsDir) {
      const existing = ($(targetId).value || "").trim();
      const baseName = existing.includes("/") ? existing.slice(existing.lastIndexOf("/") + 1) : "GT2Pro_ColorOS17_Port.zip";
      const fileName = baseName.endsWith(".zip") ? baseName : "GT2Pro_ColorOS17_Port.zip";
      chosen = chosen.replace(/\/+$/, "") + "/" + fileName;
    }
    $(targetId).value = chosen;
    closeBrowseModal();
    // Auto re-inspect when user picks a new path
    runInspect(true);
  }

  // GitHub Release Fetcher (ColorLab / PUI Installer)
  async function fetchGithubRelease(target) {
    const isColorlab = target === "colorlab";
    const btn = $(isColorlab ? "btnFetchColorlab" : "btnFetchPuiInstaller");
    const repoInput = $(isColorlab ? "colorlabRepo" : "puiInstallerRepo");
    const pathInput = $(isColorlab ? "colorlabPath" : "puiInstallerPath");
    const repo = (repoInput.value || "").trim();

    if (!repo || !repo.includes("/")) {
      showToast("يرجى إدخال اسم المستودع بصيغة owner/repo");
      repoInput.focus();
      return;
    }

    const origHtml = btn.innerHTML;
    btn.disabled = true;
    btn.textContent = "جارٍ السحب...";
    appendLog(`[GitHub] Fetching latest release for ${target} from ${repo}...`, "info");

    try {
      const res = await apiFetch("/api/github/fetch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target, repo }),
      });

      if (!res || res.ok === false || !res.path) {
        const msg = (res && res.error) || "لم يتم العثور على ملف متوافق في آخر إصدار";
        throw new Error(msg);
      }

      pathInput.value = res.path;
      const tagStr = res.tag ? ` (${res.tag})` : "";
      const sizeStr = typeof res.size_mb === "number" ? ` · ${res.size_mb.toFixed(2)} MB` : "";
      const assetStr = res.asset_name || res.path;
      appendLog(`[GitHub] Downloaded ${assetStr}${tagStr}${sizeStr} -> ${res.path}`, "ok");
      showToast(`تم سحب ${assetStr}${tagStr} بنجاح`);
      await runInspect(true);
    } catch (err) {
      appendLog(`[GitHub] Fetch failed (${repo}): ${err.message}`, "err");
      showToast("فشل السحب من GitHub: " + err.message);
    } finally {
      btn.disabled = false;
      btn.innerHTML = origHtml;
    }
  }

  // Event Wiring
  function bindEvents() {
    $("btnInspect").addEventListener("click", () => runInspect(false));
    $("btnDryRun").addEventListener("click", () => startJob(true));
    $("btnBuild").addEventListener("click", () => startJob(false));
    $("btnCancel").addEventListener("click", cancelJob);
    $("btnFetchColorlab").addEventListener("click", () => fetchGithubRelease("colorlab"));
    $("btnFetchPuiInstaller").addEventListener("click", () => fetchGithubRelease("pui_installer"));

    // Diagnostic 3-Tab clicks
    document.querySelectorAll(".diag-tab[data-tab]").forEach((tabBtn) => {
      tabBtn.addEventListener("click", () => {
        setActiveDiagTab(tabBtn.getAttribute("data-tab"));
      });
    });

    $("btnResetOptions").addEventListener("click", () => {
      resetDefaultOptions(null);
      showToast("تمت استعادة الخيارات الافتراضية");
    });

    // Console actions
    $("btnClearLogs").addEventListener("click", () => {
      $("consoleOutput").innerHTML = "";
    });

    $("btnCopyLogs").addEventListener("click", async () => {
      const text = $("consoleOutput").innerText || "";
      try {
        await navigator.clipboard.writeText(text);
        showToast("تم نسخ السجل إلى الحافظة");
      } catch (_) {
        showToast("تعذر النسخ التلقائي");
      }
    });

    // Browse buttons
    document.querySelectorAll(".btn-browse").forEach((btn) => {
      btn.addEventListener("click", () => {
        openBrowseModal(btn.getAttribute("data-target"), btn.getAttribute("data-mode"));
      });
    });

    $("btnCloseModal").addEventListener("click", closeBrowseModal);
    $("btnCancelBrowse").addEventListener("click", closeBrowseModal);
    $("btnConfirmBrowse").addEventListener("click", confirmBrowseSelection);

    $("browseModal").addEventListener("click", (ev) => {
      if (ev.target === $("browseModal")) closeBrowseModal();
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !$("browseModal").classList.contains("hidden")) {
        closeBrowseModal();
      }
    });

    $("btnBrowseUp").addEventListener("click", () => {
      if (state.browse.parentPath) loadBrowsePath(state.browse.parentPath);
    });

    $("btnBrowseGo").addEventListener("click", () => {
      loadBrowsePath(($("browsePathInput").value || "").trim() || "/");
    });

    $("browsePathInput").addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        loadBrowsePath(($("browsePathInput").value || "").trim() || "/");
      }
    });

    $("browseFilterInput").addEventListener("input", renderBrowseEntries);

    $("browseShortcuts").querySelectorAll(".chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        loadBrowsePath(chip.getAttribute("data-path"));
      });
    });

    // Primary 4-workspace navigation
    const viewMap = {
      build: "viewBuild",
      readiness: "viewReadiness",
      device: "viewDevice",
      console: "viewConsole",
    };
    function switchView(key) {
      document.querySelectorAll("[data-view]").forEach((b) => {
        b.classList.toggle("active", b.getAttribute("data-view") === key);
      });
      Object.entries(viewMap).forEach(([k, vid]) => {
        const el = $(vid);
        if (el) el.classList.toggle("hidden", k !== key);
      });
      if (key === "device") refreshDeviceStatus();
      if (key === "readiness") refreshBasePackStatus();
    }
    document.querySelectorAll("[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
    });
    if ($("btnJumpReadiness")) {
      $("btnJumpReadiness").addEventListener("click", () => switchView("readiness"));
    }

    if ($("btnSaveProfile")) $("btnSaveProfile").addEventListener("click", saveUserProfile);
    if ($("btnRefreshBasePack")) $("btnRefreshBasePack").addEventListener("click", refreshBasePackStatus);
    if ($("btnBuildBasePack")) $("btnBuildBasePack").addEventListener("click", buildBasePackNow);
    if ($("btnRunGuard")) $("btnRunGuard").addEventListener("click", runDonorGuard);
    if ($("btnDonorDiff")) $("btnDonorDiff").addEventListener("click", runDonorDiff);
    if ($("btnRefreshDevice")) $("btnRefreshDevice").addEventListener("click", refreshDeviceStatus);
    if ($("btnRunHealth")) $("btnRunHealth").addEventListener("click", runDeviceHealthCheck);
    if ($("btnRunPostFlash")) $("btnRunPostFlash").addEventListener("click", runDevicePostFlash);
    if ($("btnFlashSelected")) $("btnFlashSelected").addEventListener("click", flashSelectedPartitions);
    if ($("btnBuildMiniZip")) $("btnBuildMiniZip").addEventListener("click", buildMiniPatchZip);
    if ($("btnCleanupWork")) $("btnCleanupWork").addEventListener("click", runWorkCleanup);
  }

  async function runDonorDiff() {
    const btn = $("btnDonorDiff");
    const pre = $("donorDiffPreview");
    if (btn) btn.disabled = true;
    showToast("جارٍ مقارنة التحديث وتوليد تقرير الفروقات...");
    try {
      const res = await fetch("/api/guard/diff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await res.json();
      if (data.ok) {
        showToast(`تم توليد التقرير (+${data.added_apps_count} / -${data.removed_apps_count} apps)`);
        if (pre) {
          pre.textContent = data.markdown || "";
          pre.classList.remove("hidden");
        }
      } else {
        showToast(data.error || "تعذر توليد التقرير");
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function buildMiniPatchZip() {
    const selected = Array.from(document.querySelectorAll(".flash-part-chk:checked")).map((c) => c.value);
    if (selected.length === 0) {
      showToast("اختر بارتشن واحد على الأقل لبناء Mini Patch ZIP");
      return;
    }
    const btn = $("btnBuildMiniZip");
    if (btn) btn.disabled = true;
    showToast(`جارٍ ضغط Mini Patch ZIP لـ (${selected.join(", ")})...`);
    try {
      const res = await fetch("/api/build/mini", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ partitions: selected }),
      });
      const data = await res.json();
      if (data.ok) {
        showToast(`تم إنشاء ${data.output_zip} (${data.size_mb} MB) بنجاح!`);
      } else {
        showToast(`فشل: ${data.error || "خطأ"}`);
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function refreshWorkUsage() {
    const el = $("workUsageGb");
    if (!el) return;
    try {
      const wd = ($("workDir")?.value || "").trim();
      const q = wd ? `?work_dir=${encodeURIComponent(wd)}` : "";
      const res = await fetch(`/api/work/usage${q}`);
      const data = await res.json();
      if (data.ok) {
        el.textContent = `${data.total_gb} GB`;
      }
    } catch (_) {}
  }

  async function runWorkCleanup() {
    const wd = ($("workDir")?.value || "").trim();
    const curGb = $("workUsageGb")?.textContent || "-- GB";
    if (!window.confirm(`مسح ملفات العمل المؤقتة (${curGb}) لتوفير المساحة؟\n(لن يتم مسح ملف البورت النهائي ZIP ولا Base Pack)`)) {
      return;
    }
    const btn = $("btnCleanupWork");
    if (btn) btn.disabled = true;
    try {
      const res = await fetch("/api/work/cleanup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ work_dir: wd || undefined, keep_donor_images: false }),
      });
      const data = await res.json();
      if (data.ok) {
        showToast(`تم توفير ${data.freed_gb} GB (المساحة الحرة الآن: ${data.free_gb} GB)`);
        if ($("diskFreeText") && data.free_gb) $("diskFreeText").textContent = `${data.free_gb} GB`;
        await refreshWorkUsage();
      } else {
        showToast("تعذر تنظيف مجلد العمل");
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function syncQuickStrip() {
    const stripText = $("quickStripText");
    if (!stripText) return;
    const t = $("countTools")?.textContent || "--";
    const p = $("countPatches")?.textContent || "--";
    const r = $("countPartitions")?.textContent || "--";
    const stockBanner = $("stockBannerText")?.textContent || "";
    stripText.textContent = `الأدوات ${t} · الباتشات ${p} · البارتشنات ${r}${stockBanner ? " — " + stockBanner : ""}`;
  }

  function renderCheckCards(containerId, checks) {
    const grid = $(containerId);
    if (!grid) return;
    grid.innerHTML = "";
    const icons = { pass: "✅", warn: "⚠️", fail: "❌" };
    (checks || []).forEach((c) => {
      const card = document.createElement("div");
      card.className = `check-card status-${c.status || "warn"}`;
      const hint = c.fix_hint ? `<div style="margin-top:4px;color:#fbbf24">💡 ${escapeHtml(c.fix_hint)}</div>` : "";
      card.innerHTML = `
        <div class="check-card-head">
          <span>${escapeHtml(c.title || c.id)}</span>
          <span>${icons[c.status] || "ℹ"}</span>
        </div>
        <div class="check-card-detail" dir="auto">${escapeHtml(c.detail || "")}</div>
        ${hint}
      `;
      grid.appendChild(card);
    });
  }

  async function loadUserProfile() {
    try {
      const res = await fetch("/api/profile");
      const data = await res.json();
      if (!data.ok || !data.profile) return;
      const p = data.profile;
      const map = {
        stockPath: p.stock_path,
        donorPath: p.donor_path,
        basePortPath: p.base_port_path,
        kernelPath: p.kernel_path,
        recoveryPath: p.recovery_path,
        colorlabPath: p.colorlab_path,
        puiInstallerPath: p.pui_installer_path,
        cameraLibsZip: p.camera_libs_zip,
        cameraApkPath: p.camera_apk_path,
        workDir: p.work_dir,
        outputZip: p.output_zip,
      };
      Object.entries(map).forEach(([id, val]) => {
        const el = $(id);
        if (el && val && !el.value) el.value = val;
      });
    } catch (_) {}
  }

  async function saveUserProfile() {
    const payload = {
      stock_path: ($("stockPath")?.value || "").trim(),
      donor_path: ($("donorPath")?.value || "").trim(),
      base_port_path: ($("basePortPath")?.value || "").trim(),
      kernel_path: ($("kernelPath")?.value || "").trim(),
      recovery_path: ($("recoveryPath")?.value || "").trim(),
      colorlab_path: ($("colorlabPath")?.value || "").trim(),
      pui_installer_path: ($("puiInstallerPath")?.value || "").trim(),
      camera_libs_zip: ($("cameraLibsZip")?.value || "").trim(),
      camera_apk_path: ($("cameraApkPath")?.value || "").trim(),
      work_dir: ($("workDir")?.value || "").trim(),
      output_zip: ($("outputZip")?.value || "").trim(),
    };
    try {
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      showToast(data.ok ? "تم حفظ البروفايل الافتراضي بنجاح" : "تعذر حفظ البروفايل");
    } catch (e) {
      showToast(`خطأ في الحفظ: ${e.message}`);
    }
  }

  async function refreshBasePackStatus() {
    const el = $("basePackSummary");
    if (!el) return;
    try {
      const res = await fetch("/api/basepack/status");
      const data = await res.json();
      if (data.ok && data.manifest) {
        const gb = (data.size_bytes / 1024 ** 3).toFixed(2);
        const nImg = Object.keys(data.manifest.images || {}).length;
        const nOv = (data.manifest.os_overlay_entries || []).length;
        el.innerHTML = `✅ <strong>حزمة الأساس جاهزة!</strong> <code dir="ltr">${escapeHtml(data.path)}</code> — الحجم: <strong dir="ltr">${gb} GiB</strong> (${nImg} صورة هاردوير + ${nOv} طبقة نظام) — لن تحتاج روم الستوك.`;
      } else {
        el.innerHTML = `⚠️ حزمة الأساس غير موجودة بعد (${escapeHtml(data.error || "")}). اضغط <strong>بناء / تحديث Base Pack</strong> لتجميعها مرة واحدة.`;
      }
    } catch (e) {
      el.textContent = `تعذر فحص Base Pack: ${e.message}`;
    }
  }

  async function buildBasePackNow() {
    const btn = $("btnBuildBasePack");
    if (btn) btn.disabled = true;
    showToast("جارٍ تجميع GT2Pro Base Pack (حوالي 20 ثانية)...");
    try {
      const res = await fetch("/api/basepack/build", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ level: 6 }),
      });
      const data = await res.json();
      if (data.ok) {
        showToast("تم بناء حزمة الأساس بنجاح!");
        await refreshBasePackStatus();
      } else {
        showToast(`فشل بناء Base Pack: ${data.error || "خطأ غير معروف"}`);
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function runDonorGuard() {
    const btn = $("btnRunGuard");
    const sum = $("guardSummaryText");
    if (btn) btn.disabled = true;
    if (sum) sum.textContent = "جارٍ تشغيل فحص الأمان...";
    try {
      const res = await fetch("/api/guard/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          camera_libs_zip: ($("cameraLibsZip")?.value || "").trim() || null,
        }),
      });
      const data = await res.json();
      const s = data.summary || { pass: 0, warn: 0, fail: 0, total: 0 };
      if (sum) {
        sum.innerHTML = `${data.ok ? "✅" : "❌"} النتيجة: <strong>${s.pass}/${s.total} PASS</strong> · تحذيرات: ${s.warn} · أخطاء: ${s.fail} <span dir="ltr">(${escapeHtml(data.target_tree || "no tree")})</span>`;
      }
      renderCheckCards("guardResultsGrid", data.checks || []);
    } catch (e) {
      if (sum) sum.textContent = `خطأ في الفحص: ${e.message}`;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function refreshDeviceStatus() {
    const el = $("deviceStatusText");
    const grid = $("flashPartitionsGrid");
    if (!el) return;
    try {
      const res = await fetch("/api/device/status");
      const data = await res.json();
      if (data.mode === "adb") {
        const i = data.info || {};
        el.innerHTML = `🟢 <strong>متصل (ADB):</strong> <code dir="ltr">${escapeHtml(data.serial)}</code> · ${escapeHtml(i.ota || i.model || "")} · <code dir="ltr">${escapeHtml(i.kernel || "")}</code> (${escapeHtml(i.selinux || "")})`;
      } else if (data.mode === "fastboot" || data.mode === "fastbootd") {
        el.innerHTML = `🟠 <strong>متصل (${data.mode}):</strong> <code dir="ltr">${escapeHtml(data.serial)}</code> — جاهز للتفليش السريع`;
      } else {
        el.innerHTML = `⚪ <strong>لا يوجد جهاز متصل حالياً</strong> (وصّل الموبايل بـ USB Debugging أو Fastbootd)`;
      }
      if (grid) {
        grid.innerHTML = "";
        (data.available_images || []).forEach((img) => {
          const lbl = document.createElement("label");
          lbl.className = "flash-part-chip";
          lbl.innerHTML = `<input type="checkbox" class="flash-part-chk" value="${escapeHtml(img.partition)}"> <span dir="ltr">${escapeHtml(img.partition)} (${img.size_mb} MB)</span>`;
          grid.appendChild(lbl);
        });
        if (!data.available_images || data.available_images.length === 0) {
          grid.innerHTML = `<span class="diag-placeholder">لا توجد صور .img جاهزة في ${escapeHtml(data.images_dir || "")}</span>`;
        }
      }
    } catch (e) {
      el.textContent = `خطأ في فحص الاتصال: ${e.message}`;
    }
  }

  async function runDeviceHealthCheck() {
    const btn = $("btnRunHealth");
    if (btn) btn.disabled = true;
    showToast("جارٍ فحص صحة الروم عبر ADB...");
    try {
      const res = await fetch("/api/device/health", { method: "POST" });
      const data = await res.json();
      if (data.error) {
        showToast(data.error);
        renderCheckCards("healthResultsGrid", [{ id: "err", title: "الاتصال", status: "fail", detail: data.error }]);
      } else {
        const s = data.summary || {};
        showToast(`فحص الصحة: ${s.pass}/${s.total} PASS`);
        renderCheckCards("healthResultsGrid", data.checks || []);
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function runDevicePostFlash() {
    const btn = $("btnRunPostFlash");
    if (btn) btn.disabled = true;
    showToast("جارٍ تشغيل dex2oat speed للكاميرا وتثبيت hook ما بعد الفلاش...");
    try {
      const res = await fetch("/api/device/postflash", { method: "POST" });
      const data = await res.json();
      if (data.ok) {
        showToast("تم تظبيط ما بعد الفلاش بنجاح!");
      } else {
        showToast(data.error || "تعذر التنفيذ");
      }
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function flashSelectedPartitions() {
    const selected = Array.from(document.querySelectorAll(".flash-part-chk:checked")).map((c) => c.value);
    if (selected.length === 0) {
      showToast("اختر بارتشن واحد على الأقل للتفليش");
      return;
    }
    if (!window.confirm(`هل أنت متأكد من تفليش: ${selected.join(", ")}؟`)) return;
    const btn = $("btnFlashSelected");
    if (btn) btn.disabled = true;
    showToast(`جارٍ تفليش ${selected.join(", ")}...`);
    try {
      const res = await fetch("/api/device/flash", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          partitions: selected,
          reboot_after: Boolean($("chkFlashReboot")?.checked),
        }),
      });
      const data = await res.json();
      showToast(data.ok ? `تم تفليش ${(data.flashed || []).join(", ")} بنجاح!` : `فشل: ${data.error}`);
    } catch (e) {
      showToast(`خطأ: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // Bootstrap
  async function init() {
    bindEvents();
    await loadDefaults();
    await loadUserProfile();
    await runInspect(true);
    syncQuickStrip();
    refreshBasePackStatus();
    refreshWorkUsage();
    if ($("btnInspect")) {
      $("btnInspect").addEventListener("click", () => setTimeout(syncQuickStrip, 800));
    }
    await pollStatus();
    connectLogStream();

    // Background safety poll in case SSE misses an event
    state.pollTimer = setInterval(() => {
      if (state.running || !state.eventSource || state.eventSource.readyState !== EventSource.OPEN) {
        pollStatus();
      }
    }, 2500);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
