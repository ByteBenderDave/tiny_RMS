function tinyRMSMobile() {
  return {
    user: null,
    token: localStorage.getItem("tiny_rms_token") || "",
    activeTab: "inventory",
    siteTheme: "classic_workbench",
    showMobileThemeModal: false,
    showMobileGuestModal: false,
    guestAccess: {
      enabled: false,
      guest_token: "",
      qr_url: "",
    },
    availableThemes: [
      {
        id: "classic_workbench",
        name: "Classic ERP Workbench",
        tagline: "Dense Corporate Tree & Bottom Master-Detail Split",
        description: "Steel-blue gradients, bevelled buttons, docked left tree, and bottom detail inspector.",
      },
      {
        id: "modern_ribbon",
        name: "Modern Web ERP (Ribbon & Side Drawer)",
        tagline: "Top Quick-Shelf Pill Ribbon & Slide-Over Inspector",
        description: "Flat slate-and-teal surface with top shelf filter pills and side-drawer inspector.",
      },
      {
        id: "enterprise_horizon",
        name: "Enterprise Launchpad & Object Page",
        tagline: "Interactive KPI Header Tiles & Full Object Drilldown",
        description: "Quartz enterprise shell with interactive KPI launchpad tiles and full object view.",
      },
      {
        id: "spatial_2026",
        name: "2026 Spatial Glass Studio",
        tagline: "Translucent Floating Islands & Visual Bento Cards",
        description: "Frosted glass panels, floating bottom dock, and visual photo card workspace.",
      },
      {
        id: "industrial_terminal",
        name: "Industrial Dark Lab Terminal",
        tagline: "High-Contrast Dark OLED & Hardware Function Keys",
        description: "Low-glare obsidian terminal with cyan accents and monospace precision.",
      },
    ],
    isSecureContext: Boolean(window.isSecureContext),

    loginForm: { username: "admin", password: "" },
    loginError: "",
    toast: { visible: false, message: "", type: "success" },

    dashboard: {},
    items: [],
    locations: [],
    categories: [],
    projects: [],
    restockList: [],

    filters: {
      q: "",
      location_id: "",
      category_id: "",
      master_filter: "",
      sort_by: "item_no",
      sort_dir: "asc",
      low_stock_only: false,
    },

    mobileBulkMode: false,
    bulkSelectedIds: [],
    bulkAssignForm: {
      location_id: "",
      bin_detail: "",
      category_id: "",
    },

    detailItem: null,
    showItemModal: false,
    binDropdownOpen: false,
    pendingImageBlob: null,
    photoPreviewUrl: null,
    photoSizeKB: 0,
    removeExistingImage: false,
    pendingPdfFiles: [],
    itemForm: {
      id: null,
      name: "",
      sku_mpn: "",
      description: "",
      category_id: "",
      location_id: "",
      bin_detail: "",
      track_stock: true,
      quantity_total: 1,
      min_stock: 0,
      unit: "pcs",
    },

    showLocationModal: false,
    locationForm: { name: "", parent_id: "" },

    showProjectModal: false,
    projectForm: { name: "", description: "", deduct_stock: false },
    expandedProjectId: null,

    showCompleteProjectModal: false,
    movementTypes: [
      { value: "SCRAP", label: "Scrap / Damaged", dir: "out" },
      { value: "CONSUME", label: "Consumption", dir: "out" },
      { value: "RECEIPT", label: "Goods Receipt", dir: "in" },
      { value: "RETURN", label: "Return to Stock", dir: "in" },
      { value: "CORRECTION", label: "Count Correction", dir: "set" },
      { value: "TRANSFER", label: "Transfer Location", dir: "move" },
    ],
    scrapReasonPresets: [
      "Damaged during testing",
      "ESD damage",
      "Soldering damage",
      "Defective on arrival",
      "Lost / missing",
    ],
    showMovementModal: false,
    showPurgeModal: false,
    purgeSearch: "",
    purgeDuplicatesOnly: false,
    purgeSelectedIds: [],
    purgeSafetyUnlocked: false,

    showAiModal: false,
    showMobileLabelModal: false,
    mobileLabelTarget: { type: "item", id: null, title: "", size: "40x30" },
    mobileBtProtocol: "auto",
    serverBtScanning: false,
    serverBtDevices: [],
    serverBtConfig: {
      transport: "ble",
      address: "",
      name: "",
    },
    blePrinting: false,
    bleDevice: null,
    bleWriteChar: null,
    bleFlowPaused: false,
    aiPromptInfo: { system_prompt: "" },
    aiBridgeJson: "",
    aiBridgeImageBase64: "",
    aiBridgeImagePreview: "",
    aiBridgeImageKB: 0,
    aiBridgeLocationId: "",
    aiBridgeBinDetail: "",
    movementForm: {
      item: null,
      movement_type: "SCRAP",
      quantity: 1,
      reason: "",
      location_id: "",
      bin_detail: "",
    },
    completeForm: {
      project_id: null,
      project_name: "",
      already_completed: false,
      deduct_stock: true,
      create_finished_item: true,
      name: "",
      sku_mpn: "",
      location_id: "",
      bin_detail: "",
      track_stock: true,
      quantity_total: 1,
      unit: "pcs",
    },

    // Camera QR & Barcode Scanner State
    returnToItemModal: false,
    html5QrCode: null,
    cameraRunning: false,
    cameras: [],
    selectedCameraId: "",
    torchSupported: false,
    torchOn: false,
    scanTarget: "lookup", // "lookup" | "sku_field" | "location_field" | "project_bom"
    scanProjectId: null,
    scanResult: null,
    scanError: "",
    manualCode: "",
    lastScannedText: "",
    lastScannedAt: 0,

    notify(message, type = "success") {
      this.toast = { visible: true, message, type };
      setTimeout(() => {
        this.toast.visible = false;
      }, 2800);
    },

    async api(path, options = {}) {
      const headers = options.headers || {};
      if (this.token) {
        headers["Authorization"] = `Bearer ${this.token}`;
      }
      if (options.body && !(options.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
      }
      const resp = await fetch(path, { ...options, headers });
      if (resp.status === 401) {
        this.user = null;
        this.token = "";
        localStorage.removeItem("tiny_rms_token");
        throw new Error("Unauthorized");
      }
      if (!resp.ok) {
        let detail = "Request failed";
        try {
          const err = await resp.json();
          detail = err.detail || detail;
        } catch (_) {}
        throw new Error(detail);
      }
      return resp.json();
    },

    async init() {
      await this.loadSiteTheme();

      // Check for passwordless Guest QR Pass token in URL (?guest_token=...)
      const params = new URLSearchParams(window.location.search);
      const guestTok = params.get("guest_token");
      if (guestTok) {
        try {
          const res = await fetch("/api/auth/guest-qr", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ guest_token: guestTok }),
          });
          if (res.ok) {
            const data = await res.json();
            this.token = data.access_token;
            localStorage.setItem("tiny_rms_token", this.token);
            this.user = data.user;
            const cleanUrl = new URL(window.location.href);
            cleanUrl.searchParams.delete("guest_token");
            window.history.replaceState({}, "", cleanUrl.pathname + cleanUrl.search);
            this.notify("Guest Pass Active — View & Check-Out Mode");
          } else {
            const err = await res.json().catch(() => ({}));
            this.notify(err.detail || "Guest QR Pass is disabled or expired", "error");
          }
        } catch (_) {}
      }

      if (this.token) {
        try {
          this.user = await this.api("/api/auth/me");
          await this.refreshAll();
          await this.handleDeepLinks();
        } catch (_) {
          this.user = null;
        }
      }
    },

    async loadMobileGuestAccess() {
      if (this.user?.role !== "ADMIN") return;
      try {
        this.guestAccess = await this.api("/api/admin/guest-access");
      } catch (_) {}
    },

    async openMobileGuestPassModal() {
      await this.loadMobileGuestAccess();
      this.showMobileGuestModal = true;
    },

    async toggleMobileGuestAccess(enable) {
      try {
        this.guestAccess = await this.api("/api/admin/guest-access", {
          method: "PUT",
          body: JSON.stringify({ enabled: Boolean(enable) }),
        });
        this.notify(this.guestAccess.enabled ? "Guest QR Pass Activated" : "Guest QR Pass Disabled");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async regenerateMobileGuestPassToken() {
      if (!confirm("Regenerate Guest QR Pass token? Previously printed Guest QR codes will stop working.")) {
        return;
      }
      try {
        this.guestAccess = await this.api("/api/admin/guest-access", {
          method: "PUT",
          body: JSON.stringify({ regenerate_token: true }),
        });
        this.notify("Generated new Guest QR Pass token");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    mobileGuestPassThermalPngUrl() {
      if (!this.guestAccess?.guest_token) return "";
      return `/api/qr/guest-pass/label.png?size=40x30&base_url=${encodeURIComponent(
        window.location.origin
      )}&token=${encodeURIComponent(this.token)}&v=${encodeURIComponent(this.guestAccess.guest_token)}`;
    },

    async downloadMobileGuestPassPng() {
      const url = this.mobileGuestPassThermalPngUrl();
      if (!url) return;
      try {
        const res = await fetch(url, {
          headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
        });
        if (!res.ok) throw new Error("Failed to download Guest Pass sticker PNG");
        const blob = await res.blob();
        const objUrl = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = objUrl;
        a.download = "tiny_rms_guest_pass_40x30.png";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
        this.notify("Downloaded Guest Pass 203-DPI PNG");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async printMobileGuestPassViaBle() {
      this.mobileLabelTarget = { type: "guest", id: 1, title: "Guest Pass", size: "40x30" };
      await this.printMobileLabelViaBle();
    },

    async loadSiteTheme() {
      try {
        const res = await fetch("/api/settings/theme");
        if (res.ok) {
          const data = await res.json();
          if (data.theme) {
            this.siteTheme = data.theme;
          }
          if (Array.isArray(data.available_themes) && data.available_themes.length > 0) {
            this.availableThemes = data.available_themes;
          }
        }
      } catch (_) {}
    },

    async applySiteThemeMobile(themeId) {
      if (this.user?.role !== "ADMIN") {
        this.notify("Only Administrators can change the site-wide theme.", "error");
        return;
      }
      try {
        const res = await this.api("/api/settings/theme", {
          method: "PUT",
          body: JSON.stringify({ theme: themeId }),
        });
        this.siteTheme = res.theme || themeId;
        this.notify(`Site-wide theme switched to: ${res.theme_info?.name || themeId}`);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    activeLocationObj() {
      if (!this.filters.location_id || this.filters.location_id === "UNASSIGNED" || this.filters.location_id === "ASSIGNED") {
        return null;
      }
      return this.locations.find((l) => l.id === Number(this.filters.location_id)) || null;
    },

    async openLocationView(locId) {
      const numId = Number(locId);
      if (!numId) return;
      await this.stopLiveCamera();
      if (!this.locations.some((l) => l.id === numId)) {
        await this.loadLocations();
      }
      this.scanResult = null;
      this.detailItem = null;
      this.showItemModal = false;
      this.filters = {
        q: "",
        location_id: String(numId),
        category_id: "",
        low_stock_only: false,
      };
      this.activeTab = "inventory";
      await this.loadItems();
    },

    async clearLocationView() {
      this.filters.location_id = "";
      if (window.location.search.includes("location=")) {
        const url = new URL(window.location.href);
        url.searchParams.delete("location");
        window.history.replaceState({}, "", url.pathname + url.search);
      }
      await this.loadItems();
    },

    openNewArticleInActiveLocation() {
      const loc = this.activeLocationObj();
      this.openItemForm();
      if (!loc) return;
      const hasSubLocations = this.locations.some((l) => l.parent_id === loc.id);
      if (loc.parent_id && !hasSubLocations) {
        this.itemForm.location_id = loc.parent_id;
        this.itemForm.bin_detail = loc.name;
      } else {
        this.itemForm.location_id = loc.id;
        this.itemForm.bin_detail = "";
      }
    },

    async handleDeepLinks() {
      const params = new URLSearchParams(window.location.search);
      const itemId = params.get("item");
      const locId = params.get("location");
      if (locId) {
        await this.openLocationView(Number(locId));
      }
      if (itemId) {
        try {
          const it = await this.api(`/api/items/${Number(itemId)}`);
          this.detailItem = it;
        } catch (_) {}
      }
    },

    async login() {
      this.loginError = "";
      try {
        const res = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(this.loginForm),
        });
        if (!res.ok) {
          const err = await res.json();
          this.loginError = err.detail || "Sign-on failed";
          return;
        }
        const data = await res.json();
        this.token = data.access_token;
        localStorage.setItem("tiny_rms_token", this.token);
        this.user = data.user;
        this.loginForm.password = "";
        await this.refreshAll();
        await this.handleDeepLinks();
      } catch (e) {
        this.loginError = e.message;
      }
    },

    async logout() {
      await this.stopLiveCamera();
      await fetch("/api/auth/logout", { method: "POST" });
      this.user = null;
      this.token = "";
      localStorage.removeItem("tiny_rms_token");
    },

    async switchTab(tab) {
      if (this.activeTab === "scan" && tab !== "scan") {
        await this.stopLiveCamera();
      }
      this.activeTab = tab;
    },

    async refreshAll() {
      const tasks = [
        this.loadDashboard(),
        this.loadCategories(),
        this.loadLocations(),
        this.loadItems(),
      ];
      if (this.user?.role !== "GUEST") {
        tasks.push(this.loadProjects(), this.loadRestock());
      }
      if (this.user?.role === "ADMIN") {
        tasks.push(this.loadMobileGuestAccess());
      }
      await Promise.all(tasks);
    },

    async loadDashboard() {
      this.dashboard = await this.api("/api/dashboard");
      if (this.dashboard && this.dashboard.ui_theme) {
        this.siteTheme = this.dashboard.ui_theme;
      }
    },

    async loadCategories() {
      this.categories = await this.api("/api/categories");
    },

    async loadLocations() {
      this.locations = await this.api("/api/locations");
    },

    async loadItems() {
      const params = new URLSearchParams();
      if (this.filters.q) params.set("q", this.filters.q);
      if (this.filters.location_id === "UNASSIGNED") {
        params.set("unassigned_location", "true");
      } else if (this.filters.location_id === "ASSIGNED") {
        params.set("assigned_location", "true");
      } else if (this.filters.location_id) {
        params.set("location_id", this.filters.location_id);
      }
      if (this.filters.category_id === "UNCATEGORIZED") {
        params.set("uncategorized", "true");
      } else if (this.filters.category_id) {
        params.set("category_id", this.filters.category_id);
      }
      if (this.filters.master_filter) params.set("master_filter", this.filters.master_filter);
      if (this.filters.sort_by) params.set("sort_by", this.filters.sort_by);
      if (this.filters.sort_dir) params.set("sort_dir", this.filters.sort_dir);
      if (this.filters.low_stock_only) params.set("low_stock_only", "true");
      this.items = await this.api(`/api/items?${params.toString()}`);
    },

    onMobileSortChange() {
      const descDefaults = ["total_value", "unit_price", "available"];
      this.filters.sort_dir = descDefaults.includes(this.filters.sort_by) ? "desc" : "asc";
      this.loadItems();
    },

    resetMobileFilters() {
      this.filters = {
        q: "",
        location_id: "",
        category_id: "",
        master_filter: "",
        sort_by: "item_no",
        sort_dir: "asc",
        low_stock_only: false,
      };
      this.loadItems();
    },

    async loadProjects() {
      this.projects = await this.api("/api/projects");
      if (this.projects.length > 0 && !this.expandedProjectId) {
        this.expandedProjectId = this.projects[0].id;
      }
    },

    async loadRestock() {
      this.restockList = await this.api("/api/restock");
    },

    locationDepth(loc) {
      if (!loc || !loc.full_path) return 0;
      return loc.full_path.split(" / ").length - 1;
    },

    getMobileBinOptions() {
      const locId = this.itemForm.location_id ? Number(this.itemForm.location_id) : null;
      if (!locId) return [];
      const seen = new Set();
      const out = [];
      const locObj = this.locations.find((l) => l.id === locId);
      if (locObj && Array.isArray(locObj.bins)) {
        for (const b of locObj.bins) {
          if (b && !seen.has(b.toLowerCase())) {
            seen.add(b.toLowerCase());
            out.push(b);
          }
        }
      }
      for (const l of this.locations) {
        if (l.parent_id === locId && l.name && !seen.has(l.name.toLowerCase())) {
          seen.add(l.name.toLowerCase());
          out.push(l.name);
        }
      }
      return out.sort((a, b) => a.localeCompare(b));
    },

    onMobileLocationChange() {
      this.binDropdownOpen = false;
      if (!this.itemForm.location_id) {
        this.itemForm.bin_detail = "";
        return;
      }
      const allowed = this.getMobileBinOptions().map((s) => s.toLowerCase());
      if (this.itemForm.bin_detail && !allowed.includes(this.itemForm.bin_detail.trim().toLowerCase())) {
        this.itemForm.bin_detail = "";
      }
    },

    async quickAdjust(item, delta) {
      try {
        const updated = await this.api(`/api/items/${item.id}/adjust`, {
          method: "POST",
          body: JSON.stringify({
            mode: "delta",
            amount: delta,
            reason: delta > 0 ? "Mobile +1" : "Mobile -1",
          }),
        });
        const idx = this.items.findIndex((i) => i.id === item.id);
        if (idx !== -1) this.items[idx] = updated;
        if (this.detailItem && this.detailItem.id === item.id) this.detailItem = updated;
        if (this.scanResult && this.scanResult.item && this.scanResult.item.id === item.id) {
          this.scanResult.item = updated;
        }
        if (navigator.vibrate) navigator.vibrate(25);
        await this.loadDashboard();
        await this.loadRestock();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async quickAdjustScanned(delta) {
      if (this.scanResult && this.scanResult.item) {
        await this.quickAdjust(this.scanResult.item, delta);
      }
    },

    async openItemDetail(item) {
      await this.stopLiveCamera();
      this.detailItem = await this.api(`/api/items/${item.id}`);
    },

    cloneMobileItem(src) {
      if (!src) return;
      this.detailItem = null;
      this.itemForm = {
        id: null,
        name: `${src.name} (Copy)`,
        sku_mpn: "",
        description: src.description || "",
        category_id: src.category_id || "",
        location_id: src.location_id || "",
        bin_detail: src.bin_detail || "",
        track_stock: src.track_stock !== false,
        quantity_total: src.track_stock !== false ? Number(src.quantity_total) || 1 : 0,
        min_stock: src.min_stock || 0,
        unit: src.unit || "pcs",
        unit_price: src.unit_price || 0,
      };
      this.binDropdownOpen = false;
      this.pendingImageBlob = null;
      this.removeExistingImage = false;
      this.pendingPdfFiles = [];
      this.photoPreviewUrl = null;
      this.photoSizeKB = 0;
      this.showItemModal = true;
      this.notify(`Cloning "${src.name}"`);
    },

    toggleBulkSelectItem(itemId) {
      const idx = this.bulkSelectedIds.indexOf(itemId);
      if (idx >= 0) this.bulkSelectedIds.splice(idx, 1);
      else this.bulkSelectedIds.push(itemId);
    },

    async applyMobileBulkAssign() {
      if (this.bulkSelectedIds.length === 0) return;
      const assignLocation = Boolean(this.bulkAssignForm.location_id);
      const assignCategory = Boolean(this.bulkAssignForm.category_id);
      if (!assignLocation && !assignCategory) {
        this.notify("Choose a Location or Category first", "error");
        return;
      }
      try {
        const res = await this.api("/api/items/bulk-assign", {
          method: "POST",
          body: JSON.stringify({
            item_ids: this.bulkSelectedIds,
            assign_location: assignLocation,
            location_id:
              this.bulkAssignForm.location_id && this.bulkAssignForm.location_id !== "CLEAR"
                ? Number(this.bulkAssignForm.location_id)
                : null,
            bin_detail:
              this.bulkAssignForm.location_id && this.bulkAssignForm.location_id !== "CLEAR"
                ? this.bulkAssignForm.bin_detail
                : "",
            assign_category: assignCategory,
            category_id:
              this.bulkAssignForm.category_id && this.bulkAssignForm.category_id !== "CLEAR"
                ? Number(this.bulkAssignForm.category_id)
                : null,
          }),
        });
        this.notify(`Updated ${res.updated_count} item(s)`);
        this.bulkSelectedIds = [];
        this.mobileBulkMode = false;
        this.bulkAssignForm = { location_id: "", bin_detail: "", category_id: "" };
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openItemForm(item = null, prefillLocationId = null) {
      if (item) {
        this.itemForm = {
          id: item.id,
          name: item.name,
          sku_mpn: item.sku_mpn || "",
          description: item.description || "",
          category_id: item.category_id || "",
          location_id: item.location_id || "",
          bin_detail: item.bin_detail || "",
          track_stock: item.track_stock !== false,
          quantity_total: item.quantity_total || 0,
          min_stock: item.min_stock || 0,
          unit: item.unit || "pcs",
          unit_price: item.unit_price || 0,
        };
      } else {
        let initLoc = prefillLocationId || this.filters.location_id || "";
        let initBin = "";
        if (initLoc) {
          const locObj = this.locations.find((l) => l.id === Number(initLoc));
          const hasSub = locObj && this.locations.some((l) => l.parent_id === locObj.id);
          if (locObj && locObj.parent_id && !hasSub) {
            initLoc = String(locObj.parent_id);
            initBin = locObj.name;
          }
        }
        this.itemForm = {
          id: null,
          name: "",
          sku_mpn: "",
          description: "",
          category_id: this.filters.category_id || "",
          location_id: initLoc,
          bin_detail: initBin,
          track_stock: true,
          quantity_total: 1,
          min_stock: 0,
          unit: "pcs",
          unit_price: 0,
        };
      }
      this.binDropdownOpen = false;
      this.pendingImageBlob = null;
      this.removeExistingImage = false;
      this.pendingPdfFiles = [];
      if (item && item.has_image && item.image_url) {
        this.photoPreviewUrl = item.image_url;
        this.photoSizeKB = item.image_size ? Math.max(1, Math.round(item.image_size / 1024)) : 0;
      } else {
        this.photoPreviewUrl = null;
        this.photoSizeKB = 0;
      }
      this.showItemModal = true;
    },

    async compressImageBlobMax1MB(file) {
      const MAX_BYTES = 1000 * 1024;
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => resolve(e.target.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const im = await new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = reject;
        img.src = dataUrl;
      });
      const maxEdge = 1600;
      let w = im.width;
      let h = im.height;
      if (Math.max(w, h) > maxEdge) {
        const scale = maxEdge / Math.max(w, h);
        w = Math.round(w * scale);
        h = Math.round(h * scale);
      }
      let workCanvas = document.createElement("canvas");
      workCanvas.width = w;
      workCanvas.height = h;
      const ctx = workCanvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(im, 0, 0, w, h);

      let quality = 0.85;
      for (let step = 0; step < 6; step++) {
        const blob = await new Promise((res) => workCanvas.toBlob(res, "image/jpeg", quality));
        if (blob && blob.size <= MAX_BYTES) return blob;
        quality -= 0.14;
        if (quality < 0.4) {
          const next = document.createElement("canvas");
          next.width = Math.max(200, Math.round(workCanvas.width * 0.8));
          next.height = Math.max(200, Math.round(workCanvas.height * 0.8));
          next.getContext("2d").drawImage(workCanvas, 0, 0, next.width, next.height);
          workCanvas = next;
          quality = 0.78;
        }
      }
      return await new Promise((res) => workCanvas.toBlob(res, "image/jpeg", 0.5));
    },

    async onSelectItemImage(event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const compressed = await this.compressImageBlobMax1MB(file);
        this.pendingImageBlob = compressed;
        this.removeExistingImage = false;
        if (this.photoPreviewUrl && this.photoPreviewUrl.startsWith("blob:")) {
          URL.revokeObjectURL(this.photoPreviewUrl);
        }
        this.photoPreviewUrl = URL.createObjectURL(compressed);
        this.photoSizeKB = Math.max(1, Math.round(compressed.size / 1024));
      } catch (_) {
        this.notify("Failed to process photo", "error");
      } finally {
        event.target.value = "";
      }
    },

    clearSelectedPhoto() {
      if (this.photoPreviewUrl && this.photoPreviewUrl.startsWith("blob:")) {
        URL.revokeObjectURL(this.photoPreviewUrl);
      }
      this.photoPreviewUrl = null;
      this.pendingImageBlob = null;
      this.photoSizeKB = 0;
      if (this.itemForm.id) {
        this.removeExistingImage = true;
      }
    },

    onSelectItemPdfs(event) {
      for (const f of Array.from(event.target.files || [])) {
        this.pendingPdfFiles.push(f);
      }
      event.target.value = "";
    },

    createArticleFromBarcode(barcode) {
      const dist = this.scanResult ? this.scanResult.parsed_distributor : null;
      this.openItemForm();
      if (dist) {
        this.itemForm.sku_mpn = dist.sku_mpn || barcode;
        if (!this.itemForm.name && dist.name) this.itemForm.name = dist.name;
        if (dist.quantity_total) this.itemForm.quantity_total = dist.quantity_total;
      } else {
        this.itemForm.sku_mpn = barcode;
      }
    },

    async checkoutMobileItem(item) {
      if (!item) return;
      const defaultWho = this.user?.role === "GUEST" ? "Guest" : (this.user?.username || "In Use");
      const who = prompt("Checked out by / Where is it in use?", defaultWho);
      if (who === null) return;
      const cleanWho = (who || "").trim() || defaultWho;
      const note = prompt("Optional note:", "") || "";
      try {
        const updated = await this.api(`/api/items/${item.id}/checkout`, {
          method: "POST",
          body: JSON.stringify({ checked_out_by: cleanWho, note: note.trim() }),
        });
        if (this.detailItem && this.detailItem.id === updated.id) {
          this.detailItem = updated;
        }
        if (this.scanResult && this.scanResult.item && this.scanResult.item.id === updated.id) {
          this.scanResult.item = updated;
        }
        this.notify(`Checked out to ${updated.checked_out_by}`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async checkinMobileItem(item) {
      if (!item) return;
      try {
        const updated = await this.api(`/api/items/${item.id}/checkin`, { method: "POST" });
        if (this.detailItem && this.detailItem.id === updated.id) {
          this.detailItem = updated;
        }
        if (this.scanResult && this.scanResult.item && this.scanResult.item.id === updated.id) {
          this.scanResult.item = updated;
        }
        this.notify("Checked back in");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async cloneProject(proj) {
      if (!proj) return;
      try {
        const cloned = await this.api(`/api/projects/${proj.id}/clone`, {
          method: "POST",
          body: JSON.stringify({ name: `${proj.name} (Copy)`, deduct_stock: false }),
        });
        this.expandedProjectId = cloned.id;
        this.notify(`Cloned as "${cloned.name}"`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async saveItem() {
      const payload = {
        name: this.itemForm.name,
        sku_mpn: this.itemForm.sku_mpn,
        description: this.itemForm.description,
        category_id: this.itemForm.category_id ? Number(this.itemForm.category_id) : null,
        location_id: this.itemForm.location_id ? Number(this.itemForm.location_id) : null,
        bin_detail: this.itemForm.bin_detail,
        track_stock: Boolean(this.itemForm.track_stock),
        quantity_total: this.itemForm.track_stock ? Number(this.itemForm.quantity_total) || 0 : 0,
        min_stock: this.itemForm.track_stock ? Number(this.itemForm.min_stock) || 0 : 0,
        unit: this.itemForm.unit || "pcs",
        unit_price: Math.max(0, Number(this.itemForm.unit_price) || 0),
      };
      try {
        let saved;
        if (this.itemForm.id) {
          saved = await this.api(`/api/items/${this.itemForm.id}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          this.notify("Item updated");
        } else {
          saved = await this.api("/api/items", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          this.notify("Item created");
        }
        if (saved && saved.id) {
          if (this.pendingImageBlob) {
            const imgFd = new FormData();
            imgFd.append("file", this.pendingImageBlob, "item_photo.jpg");
            saved = await this.api(`/api/items/${saved.id}/image`, {
              method: "POST",
              body: imgFd,
            });
          } else if (this.removeExistingImage && this.itemForm.id) {
            saved = await this.api(`/api/items/${saved.id}/image`, {
              method: "DELETE",
            });
          }
          for (const pf of this.pendingPdfFiles) {
            const pdfFd = new FormData();
            pdfFd.append("file", pf);
            await this.api(`/api/items/${saved.id}/attachments`, {
              method: "POST",
              body: pdfFd,
            });
          }
          saved = await this.api(`/api/items/${saved.id}`);
        }
        this.showItemModal = false;
        await this.refreshAll();
        if (saved && saved.id) this.detailItem = saved;
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openPurgeMenu() {
      this.purgeSearch = "";
      this.purgeDuplicatesOnly = false;
      this.purgeSelectedIds = [];
      this.purgeSafetyUnlocked = false;
      this.showPurgeModal = true;
    },

    async openAiModal() {
      this.showAiModal = true;
      try {
        this.aiPromptInfo = await this.api("/api/ai/prompt");
      } catch (_) {}
    },

    async copyAiPromptMobile() {
      const txt = this.aiPromptInfo.system_prompt || "";
      if (!txt) return;
      try {
        await navigator.clipboard.writeText(txt);
        this.notify("AI Vision Prompt copied!");
      } catch (_) {
        const ta = document.createElement("textarea");
        ta.value = txt;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        this.notify("AI Vision Prompt copied!");
      }
    },

    async onSelectAiBridgeImageMobile(event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const compressed = await this.compressImageBlobMax1MB(file);
        this.aiBridgeImageKB = Math.max(1, Math.round(compressed.size / 1024));
        if (this.aiBridgeImagePreview && this.aiBridgeImagePreview.startsWith("blob:")) {
          URL.revokeObjectURL(this.aiBridgeImagePreview);
        }
        this.aiBridgeImagePreview = URL.createObjectURL(compressed);
        this.aiBridgeImageBase64 = await new Promise((resolve, reject) => {
          const r = new FileReader();
          r.onload = (e) => resolve(e.target.result);
          r.onerror = reject;
          r.readAsDataURL(compressed);
        });
      } catch (_) {
        this.notify("Could not process photo", "error");
      } finally {
        event.target.value = "";
      }
    },

    async importFromAiJsonMobile() {
      let txt = (this.aiBridgeJson || "").trim();
      if (!txt) {
        this.notify("Paste the Cloud AI JSON reply first", "error");
        return;
      }
      const fence = txt.match(/```(?:json)?\s*([\s\S]*?)```/i);
      if (fence && fence[1]) txt = fence[1].trim();
      else {
        const fb = txt.search(/[\{\[]/);
        const lb = Math.max(txt.lastIndexOf("}"), txt.lastIndexOf("]"));
        if (fb !== -1 && lb > fb) txt = txt.slice(fb, lb + 1);
      }
      let parsed;
      try {
        parsed = JSON.parse(txt);
      } catch (e) {
        this.notify("Invalid JSON: " + e.message, "error");
        return;
      }
      const itemsList = Array.isArray(parsed)
        ? parsed
        : parsed && Array.isArray(parsed.items)
        ? parsed.items
        : [parsed];
      try {
        const res = await this.api("/api/ai/ingest", {
          method: "POST",
          body: JSON.stringify({
            items: itemsList,
            image_base64: this.aiBridgeImageBase64 || null,
            default_location_id: this.aiBridgeLocationId ? Number(this.aiBridgeLocationId) : null,
            default_bin_detail: this.aiBridgeBinDetail || null,
          }),
        });
        this.aiBridgeJson = "";
        this.aiBridgeImageBase64 = "";
        this.aiBridgeImagePreview = "";
        this.aiBridgeImageKB = 0;
        this.showAiModal = false;
        this.notify(`Imported ${res.processed_count} item(s) from AI`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    getDuplicateItemIdsSet() {
      const nameCounts = {};
      const skuCounts = {};
      for (const it of this.items) {
        const nm = (it.name || "").trim().toLowerCase();
        if (nm) nameCounts[nm] = (nameCounts[nm] || 0) + 1;
        const sk = (it.sku_mpn || "").trim().toLowerCase();
        if (sk) skuCounts[sk] = (skuCounts[sk] || 0) + 1;
      }
      const dupIds = new Set();
      for (const it of this.items) {
        const nm = (it.name || "").trim().toLowerCase();
        const sk = (it.sku_mpn || "").trim().toLowerCase();
        if ((nm && nameCounts[nm] > 1) || (sk && skuCounts[sk] > 1)) dupIds.add(it.id);
      }
      return dupIds;
    },

    isPotentialDuplicate(item) {
      return this.getDuplicateItemIdsSet().has(item.id);
    },

    getPurgeCandidateItems() {
      const q = (this.purgeSearch || "").trim().toLowerCase();
      const dupSet = this.getDuplicateItemIdsSet();
      return this.items.filter((it) => {
        if (this.purgeDuplicatesOnly && !dupSet.has(it.id)) return false;
        if (!q) return true;
        const hay = `${it.name || ""} ${it.sku_mpn || ""} ${it.location_path || ""} ${it.bin_detail || ""}`.toLowerCase();
        return hay.includes(q);
      });
    },

    isPurgeSelected(itemId) {
      return this.purgeSelectedIds.includes(Number(itemId));
    },

    togglePurgeSelect(itemId) {
      const id = Number(itemId);
      const idx = this.purgeSelectedIds.indexOf(id);
      if (idx === -1) this.purgeSelectedIds.push(id);
      else this.purgeSelectedIds.splice(idx, 1);
      if (this.purgeSelectedIds.length === 0) this.purgeSafetyUnlocked = false;
    },

    async executePurgeSelectedItems() {
      if (!this.purgeSafetyUnlocked || this.purgeSelectedIds.length === 0) return;
      const idsToDelete = [...this.purgeSelectedIds];
      try {
        const res = await this.api("/api/items/purge", {
          method: "POST",
          body: JSON.stringify({ item_ids: idsToDelete }),
        });
        if (this.detailItem && idsToDelete.includes(this.detailItem.id)) this.detailItem = null;
        if (this.scanResult && this.scanResult.item && idsToDelete.includes(this.scanResult.item.id)) {
          this.scanResult = null;
        }
        this.purgeSelectedIds = [];
        this.purgeSafetyUnlocked = false;
        this.showPurgeModal = false;
        this.notify(`Permanently deleted ${res.deleted_count} item(s)`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async uploadDatasheet(event) {
      const file = event.target.files[0];
      if (!file || !this.detailItem) return;
      const fd = new FormData();
      fd.append("file", file);
      try {
        const att = await this.api(`/api/items/${this.detailItem.id}/attachments`, {
          method: "POST",
          body: fd,
        });
        this.detailItem.attachments.push(att);
        await this.loadItems();
        this.notify("File attached");
      } catch (e) {
        this.notify(e.message, "error");
      } finally {
        event.target.value = "";
      }
    },

    async deleteAttachment(attId) {
      try {
        await this.api(`/api/attachments/${attId}`, { method: "DELETE" });
        this.detailItem.attachments = this.detailItem.attachments.filter((a) => a.id !== attId);
        await this.loadItems();
        this.notify("Attachment removed");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openLocationModal(parentId = "") {
      this.locationForm = { name: "", parent_id: parentId || "" };
      this.showLocationModal = true;
    },

    async saveLocation() {
      try {
        await this.api("/api/locations", {
          method: "POST",
          body: JSON.stringify({
            name: this.locationForm.name,
            parent_id: this.locationForm.parent_id ? Number(this.locationForm.parent_id) : null,
          }),
        });
        this.showLocationModal = false;
        this.notify("Storage location added");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    movementDir(t) {
      const m = this.movementTypes.find((x) => x.value === t);
      return m ? m.dir : "out";
    },

    openMovementModal(item, type = "SCRAP") {
      if (!item) return;
      const t = item.track_stock === false ? "TRANSFER" : type;
      this.movementForm = {
        item,
        movement_type: t,
        quantity: t === "CORRECTION" ? item.quantity_total : 1,
        reason: "",
        location_id: item.location_id ? String(item.location_id) : "",
        bin_detail: item.bin_detail || "",
      };
      this.showMovementModal = true;
    },

    setMovementType(t) {
      const f = this.movementForm;
      if (!f.item) return;
      if (f.item.track_stock === false && t !== "TRANSFER") return;
      f.movement_type = t;
      if (t === "CORRECTION") f.quantity = f.item.quantity_total;
      else if (!f.quantity || f.quantity < 1) f.quantity = 1;
    },

    movementPreview() {
      const f = this.movementForm;
      if (!f.item || f.movement_type === "TRANSFER") return "";
      const cur = f.item.quantity_total;
      const q = Math.max(0, Number(f.quantity) || 0);
      const dir = this.movementDir(f.movement_type);
      const next = dir === "set" ? q : dir === "out" ? cur - q : cur + q;
      return `${cur} → ${next} ${f.item.unit}`;
    },

    async submitMovement() {
      const f = this.movementForm;
      if (!f.item) return;
      try {
        const updated = await this.api(`/api/items/${f.item.id}/movements`, {
          method: "POST",
          body: JSON.stringify({
            movement_type: f.movement_type,
            quantity: Math.max(0, Number(f.quantity) || 0),
            reason: f.reason || "",
            location_id: f.location_id ? Number(f.location_id) : null,
            bin_detail: f.bin_detail || "",
          }),
        });
        this.showMovementModal = false;
        if (navigator.vibrate) navigator.vibrate(40);
        this.notify(f.movement_type === "SCRAP" ? `Scrapped ${f.quantity} ${updated.unit}` : "Movement booked");
        if (this.detailItem && this.detailItem.id === updated.id) this.detailItem = updated;
        if (this.scanResult && this.scanResult.item && this.scanResult.item.id === updated.id) {
          this.scanResult.item = updated;
        }
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async jumpToItemById(itemId) {
      if (!itemId) return;
      try {
        await this.stopLiveCamera();
        this.detailItem = await this.api(`/api/items/${Number(itemId)}`);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    jumpToProjectById(projectId) {
      if (!projectId) return;
      this.detailItem = null;
      this.expandedProjectId = Number(projectId);
      this.activeTab = "projects";
    },

    async createProject() {
      try {
        const created = await this.api("/api/projects", {
          method: "POST",
          body: JSON.stringify({
            name: this.projectForm.name,
            description: this.projectForm.description,
            deduct_stock: Boolean(this.projectForm.deduct_stock),
            items: [],
          }),
        });
        this.showProjectModal = false;
        this.expandedProjectId = created.id;
        this.notify("Order created");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deductProjectStock(projectId) {
      try {
        await this.api(`/api/projects/${projectId}/deduct`, { method: "POST" });
        this.notify("Material deducted from stock");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openCompleteProjectModal(proj, registerOnly = false) {
      if (!proj) return;
      this.completeForm = {
        project_id: proj.id,
        project_name: proj.name,
        already_completed: Boolean(registerOnly || proj.status === "COMPLETED"),
        deduct_stock: true,
        create_finished_item: Boolean(registerOnly || !proj.produced_item),
        name: proj.name,
        sku_mpn: "",
        location_id: "",
        bin_detail: "",
        track_stock: true,
        quantity_total: 1,
        unit: "pcs",
      };
      this.showCompleteProjectModal = true;
    },

    async submitCompleteProject() {
      const f = this.completeForm;
      if (!f.project_id) return;
      const spec = {
        name: f.name || f.project_name,
        sku_mpn: f.sku_mpn || "",
        description: "",
        category_id: null,
        location_id: f.location_id ? Number(f.location_id) : null,
        bin_detail: f.bin_detail || "",
        track_stock: Boolean(f.track_stock),
        quantity_total: f.track_stock ? Math.max(0, Number(f.quantity_total) || 0) : 0,
        min_stock: 0,
        unit: f.unit || "pcs",
      };
      try {
        if (f.already_completed) {
          await this.api(`/api/projects/${f.project_id}/create-item`, {
            method: "POST",
            body: JSON.stringify(spec),
          });
          this.notify(`Added "${spec.name}" as item`);
        } else {
          await this.api(`/api/projects/${f.project_id}/status`, {
            method: "POST",
            body: JSON.stringify({
              status: "COMPLETED",
              deduct_stock: Boolean(f.deduct_stock),
              create_finished_item: Boolean(f.create_finished_item),
              finished_item: f.create_finished_item ? spec : null,
            }),
          });
          this.notify(
            f.create_finished_item
              ? `Order completed & "${spec.name}" created`
              : "Order completed"
          );
        }
        this.showCompleteProjectModal = false;
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async changeProjectStatus(projectId, status) {
      try {
        await this.api(`/api/projects/${projectId}/status`, {
          method: "POST",
          body: JSON.stringify({ status }),
        });
        this.notify(`Order status: ${status}`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    // =========================================================================
    // CAMERA QR CODE & BARCODE ENGINE (Live Stream + Snapshot Fallback)
    // =========================================================================
    scanContextLabel() {
      if (this.scanTarget === "sku_field") return "Scan Barcode into Item No. / MPN";
      if (this.scanTarget === "location_field") return "Scan Storage Bin QR Label";
      if (this.scanTarget === "project_bom") return "Scan Item to Add to Order BOM";
      return "Camera QR & Barcode Scanner";
    },

    assignScannedLocationToItemForm(lookup) {
      const hasSub = this.locations.some((l) => l.parent_id === lookup.id);
      if (lookup.parent_id && !hasSub) {
        this.itemForm.location_id = String(lookup.parent_id);
        this.itemForm.bin_detail = lookup.name;
      } else {
        this.itemForm.location_id = String(lookup.id);
        this.itemForm.bin_detail = "";
      }
    },

    async openScanner(target = "lookup", projectId = null) {
      if (this.showItemModal) {
        this.returnToItemModal = true;
        this.showItemModal = false;
      }
      this.scanTarget = target;
      this.scanProjectId = projectId;
      this.scanError = "";
      this.detailItem = null;
      this.activeTab = "scan";
      if (this.isSecureContext) {
        setTimeout(() => this.startLiveCamera(), 120);
      }
    },

    async cancelTargetedScan() {
      await this.stopLiveCamera();
      const prev = this.scanTarget;
      const shouldReturnItem = this.returnToItemModal || prev === "sku_field" || prev === "location_field";
      this.scanTarget = "lookup";
      this.returnToItemModal = false;
      if (shouldReturnItem) {
        this.showItemModal = true;
      } else if (prev === "project_bom") {
        this.activeTab = "projects";
      }
    },

    async startLiveCamera() {
      this.scanError = "";
      if (!window.Html5Qrcode) {
        this.scanError = "Scanner library failed to load.";
        return;
      }
      try {
        await this.stopLiveCamera();
        if (this.cameras.length === 0 && Html5Qrcode.getCameras) {
          try {
            const devices = await Html5Qrcode.getCameras();
            this.cameras = devices || [];
          } catch (_) {}
        }

        this.html5QrCode = new Html5Qrcode("qr-reader");
        const cameraConfig = this.selectedCameraId
          ? { deviceId: { exact: this.selectedCameraId } }
          : { facingMode: "environment" };

        await this.html5QrCode.start(
          cameraConfig,
          {
            fps: 12,
            qrbox: { width: 250, height: 170 },
            aspectRatio: 1.333,
          },
          (decodedText) => {
            const now = Date.now();
            if (decodedText === this.lastScannedText && now - this.lastScannedAt < 1800) {
              return;
            }
            this.lastScannedText = decodedText;
            this.lastScannedAt = now;
            if (navigator.vibrate) navigator.vibrate(60);
            this.processScannedCode(decodedText);
          },
          () => {}
        );
        this.cameraRunning = true;
        try {
          const caps = this.html5QrCode.getRunningTrackCameraCapabilities();
          this.torchSupported = Boolean(caps && caps.torchFeature && caps.torchFeature().isSupported());
        } catch (_) {
          this.torchSupported = false;
        }
      } catch (err) {
        this.cameraRunning = false;
        this.scanError =
          "Could not start live video stream (" +
          (err?.message || err) +
          "). Use the Photo Capture button below instead.";
      }
    },

    async restartCameraWithSelection() {
      if (this.cameraRunning) {
        await this.startLiveCamera();
      }
    },

    async toggleTorch() {
      if (!this.html5QrCode || !this.cameraRunning) return;
      try {
        const caps = this.html5QrCode.getRunningTrackCameraCapabilities();
        if (caps && caps.torchFeature) {
          this.torchOn = !this.torchOn;
          await caps.torchFeature().apply(this.torchOn);
        }
      } catch (_) {}
    },

    async stopLiveCamera() {
      if (this.html5QrCode && this.cameraRunning) {
        try {
          await this.html5QrCode.stop();
          this.html5QrCode.clear();
        } catch (_) {}
      }
      this.cameraRunning = false;
      this.torchOn = false;
    },

    async scanFromPhoto(event) {
      const file = event.target.files[0];
      if (!file) return;
      this.scanError = "";
      try {
        await this.stopLiveCamera();
        let decodedText = "";

        // 1. Try browser native BarcodeDetector API if available
        if (!decodedText && "BarcodeDetector" in window) {
          try {
            const bmp = await createImageBitmap(file);
            const detector = new window.BarcodeDetector();
            const codes = await detector.detect(bmp);
            if (codes && codes.length > 0 && codes[0].rawValue) {
              decodedText = codes[0].rawValue;
            }
          } catch (_) {}
        }

        // 2. Try client-side Html5Qrcode on a normalized <= 1 MB image
        const compressedBlob = await this.compressImageBlobMax1MB(file);
        const normFile = new File([compressedBlob], "scan.jpg", { type: "image/jpeg" });
        if (!decodedText && window.Html5Qrcode) {
          try {
            const fileScanner = new Html5Qrcode("qr-file-temp");
            const res = await fileScanner.scanFileV2(normFile, false);
            if (res && res.decodedText) {
              decodedText = res.decodedText;
            }
          } catch (_) {}
        }

        // 3. Server-side multi-scale OpenCV QR & Barcode fallback (works 100% on plain HTTP!)
        if (!decodedText) {
          const fd = new FormData();
          fd.append("file", normFile);
          const srv = await this.api("/api/scan/decode-image", {
            method: "POST",
            body: fd,
          });
          if (srv && srv.decoded_text) {
            decodedText = srv.decoded_text;
          }
        }

        if (decodedText) {
          if (navigator.vibrate) navigator.vibrate(60);
          await this.processScannedCode(decodedText);
        } else {
          this.scanError = "No readable QR code or barcode detected in photo. Try moving slightly closer with good lighting.";
        }
      } catch (e) {
        this.scanError = e.message || "No readable QR code or barcode detected in photo.";
      } finally {
        event.target.value = "";
      }
    },

    async processScannedCode(rawText) {
      const code = (rawText || "").trim();
      if (!code) return;

      try {
        const lookup = await this.api(`/api/scan/lookup?code=${encodeURIComponent(code)}`);

        // If user is in bulk-assign scan mode and scanned a shelf or crate QR, move all selected items into that location!
        if ((this.scanTarget === "bulk_location" || (this.mobileBulkMode && this.bulkSelectedIds.length > 0)) && lookup.match_type === "location") {
          await this.stopLiveCamera();
          const hasSub = this.locations.some((l) => l.parent_id === lookup.id);
          this.bulkAssignForm.location_id = String(lookup.parent_id && !hasSub ? lookup.parent_id : lookup.id);
          this.bulkAssignForm.bin_detail = lookup.parent_id && !hasSub ? lookup.name : "";
          this.scanTarget = "lookup";
          this.activeTab = "inventory";
          await this.applyMobileBulkAssign();
          this.notify(`Moved selected item(s) to ${lookup.full_path}`);
          return;
        }

        // If user was creating/editing an item when scanning a shelf or crate QR, put that item into that location!
        if (
          (this.returnToItemModal || this.showItemModal || this.scanTarget === "location_field") &&
          lookup.match_type === "location"
        ) {
          await this.stopLiveCamera();
          this.assignScannedLocationToItemForm(lookup);
          this.scanTarget = "lookup";
          this.returnToItemModal = false;
          this.showItemModal = true;
          this.notify(`Assigned location: ${lookup.full_path}`);
          return;
        }

        if (this.scanTarget === "location_field") {
          await this.stopLiveCamera();
          this.notify("Scanned QR is not a Storage Location label", "error");
          this.scanTarget = "lookup";
          this.returnToItemModal = false;
          this.showItemModal = true;
          return;
        }

        // Scanning directly into the SKU/MPN/Barcode input of Add/Edit Item
        if (this.scanTarget === "sku_field") {
          await this.stopLiveCamera();
          if (lookup.parsed_distributor) {
            const d = lookup.parsed_distributor;
            this.itemForm.sku_mpn = d.sku_mpn || code;
            if (!this.itemForm.name && d.name) this.itemForm.name = d.name;
            if (d.quantity_total) this.itemForm.quantity_total = d.quantity_total;
            this.notify(`Auto-filled ${d.distributor} part: ${this.itemForm.sku_mpn}`);
          } else {
            this.itemForm.sku_mpn = code;
            this.notify(`Scanned code: ${code}`);
          }
          this.scanTarget = "lookup";
          this.returnToItemModal = false;
          this.showItemModal = true;
          return;
        }

        if (this.scanTarget === "project_bom" && this.scanProjectId) {
          await this.stopLiveCamera();
          if (lookup.match_type === "item" && lookup.item) {
            await this.api(`/api/projects/${this.scanProjectId}/items`, {
              method: "POST",
              body: JSON.stringify({
                item_id: lookup.item.id,
                quantity_required: 1,
                notes: "Scanned via mobile",
              }),
            });
            this.notify(`Added "${lookup.item.name}" to Order BOM`);
            this.scanTarget = "lookup";
            this.activeTab = "projects";
            await this.refreshAll();
          } else {
            this.notify("No single matching item found for scanned code", "error");
          }
          return;
        }

        // Standard Lookup Mode
        if (lookup.match_type === "location") {
          await this.openLocationView(lookup.id);
          this.notify(`Opened: ${lookup.full_path} (${lookup.item_count} item(s))`);
          return;
        }

        this.scanResult = lookup;
        if (lookup.match_type === "item") {
          this.notify(`Found: ${lookup.item.name}`);
        } else if (lookup.match_type === "none") {
          this.notify("New / unmatched barcode scanned");
        }
      } catch (e) {
        this.scanError = e.message;
      }
    },

    // =========================================================================
    // PHOMEMO M110 / BLUETOOTH THERMAL LABEL PNG SHARE & WEB BLUETOOTH BLE
    // =========================================================================
    openMobileLabelModal(type, obj) {
      if (!obj || !obj.id) return;
      this.mobileLabelTarget = {
        type,
        id: obj.id,
        title: obj.name || `${type}_${obj.id}`,
        size: this.mobileLabelTarget.size || "40x30",
      };
      this.showMobileLabelModal = true;
      if (this.serverBtDevices.length === 0 && !this.serverBtConfig.address) {
        this.discoverMobileServerBt();
      }
    },

    saveMobileServerBt() {
      localStorage.setItem("tiny_rms_bt_transport", this.serverBtConfig.transport || "rfcomm");
      localStorage.setItem("tiny_rms_bt_addr", (this.serverBtConfig.address || "").trim());
      localStorage.setItem("tiny_rms_bt_name", this.serverBtConfig.name || "");
    },

    onSelectMobileServerBt(ev) {
      const idx = Number(ev.target.value);
      const dev = this.serverBtDevices[idx];
      if (dev) {
        this.serverBtConfig.transport = dev.transport;
        this.serverBtConfig.address = dev.address;
        this.serverBtConfig.name = dev.name;
        this.saveMobileServerBt();
      }
    },

    async discoverMobileServerBt() {
      this.serverBtScanning = true;
      try {
        const res = await this.api("/api/bt/discover");
        this.serverBtDevices = (res && res.devices) || [];
        if (this.serverBtDevices.length > 0 && !this.serverBtConfig.address) {
          const preferred =
            this.serverBtDevices.find((d) => /m110|phomemo|printer|label|q199|niimbot/i.test(d.name)) ||
            this.serverBtDevices[0];
          if (preferred) {
            this.serverBtConfig.transport = preferred.transport;
            this.serverBtConfig.address = preferred.address;
            this.serverBtConfig.name = preferred.name;
            this.saveMobileServerBt();
          }
        }
      } catch (_) {
      } finally {
        this.serverBtScanning = false;
      }
    },

    async printMobileLabelViaServerBt() {
      if (!this.serverBtConfig.address) {
        this.notify("Tap 'Scan Printers' or enter your printer's Bluetooth MAC / COM port first", "error");
        return;
      }
      this.blePrinting = true;
      try {
        const t = this.mobileLabelTarget;
        const res = await this.api("/api/bt/print", {
          method: "POST",
          body: JSON.stringify({
            target_type: t.type,
            target_id: t.id,
            transport: this.serverBtConfig.transport,
            address: this.serverBtConfig.address,
            size: t.size || "40x30",
            protocol: this.mobileBtProtocol,
            density: 12,
          }),
        });
        this.notify(`Printed to ${res.address} (${res.transport.toUpperCase()})`);
      } catch (e) {
        this.notify(e.message || "Server Bluetooth print failed", "error");
      } finally {
        this.blePrinting = false;
      }
    },

    mobileLabelPngUrl() {
      const t = this.mobileLabelTarget;
      if (!t || !t.id) return "";
      if (t.type === "guest") return this.mobileGuestPassThermalPngUrl();
      return `/api/qr/${t.type}/${t.id}/label.png?size=${encodeURIComponent(t.size || "40x30")}`;
    },

    async fetchMobileLabelBlob() {
      const res = await fetch(this.mobileLabelPngUrl(), {
        headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
      });
      if (!res.ok) throw new Error("Could not generate 203-DPI thermal label PNG");
      return await res.blob();
    },

    async shareMobileLabelPng() {
      try {
        const t = this.mobileLabelTarget;
        const blob = await this.fetchMobileLabelBlob();
        const safeTitle = (t.title || "label").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 32);
        const filename = `phomemo_${t.size}_${t.type}_${t.id}_${safeTitle}.png`;
        const file = new File([blob], filename, { type: "image/png" });

        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          await navigator.share({
            title: `${t.title} (${t.size} mm)`,
            text: `Phomemo M110 203-DPI Thermal Sticker (${t.size} mm)`,
            files: [file],
          });
          this.notify("Shared 203-DPI sticker to printer app");
          return;
        }
        await this.downloadMobileLabelPng();
      } catch (e) {
        if (e && e.name === "AbortError") return;
        this.notify(e.message || "Share cancelled", "error");
      }
    },

    async downloadMobileLabelPng() {
      try {
        const t = this.mobileLabelTarget;
        const blob = await this.fetchMobileLabelBlob();
        const safeTitle = (t.title || "label").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 32);
        const filename = `phomemo_${t.size}_${t.type}_${t.id}_${safeTitle}.png`;
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1500);
        this.notify(`Saved ${t.size} mm 203-DPI PNG`);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    crc8Mx06(data) {
      let crc = 0;
      for (let i = 0; i < data.length; i++) {
        crc ^= data[i];
        for (let b = 0; b < 8; b++) {
          crc = crc & 0x80 ? ((crc << 1) ^ 0x07) & 0xff : (crc << 1) & 0xff;
        }
      }
      return crc;
    },

    makeMx06Packet(cmd, payload) {
      const ln = payload.length;
      const out = new Uint8Array(6 + ln + 2);
      out[0] = 0x51;
      out[1] = 0x78;
      out[2] = cmd;
      out[3] = 0x00;
      out[4] = ln & 0xff;
      out[5] = (ln >> 8) & 0xff;
      out.set(payload, 6);
      out[6 + ln] = this.crc8Mx06(payload);
      out[7 + ln] = 0xff;
      return out;
    },

    async printMobileLabelViaBle() {
      this.blePrinting = true;
      try {
        if (!window.isSecureContext) {
          throw new Error(
            `Browser Bluetooth requires HTTPS! Tap 'Switch to Secure HTTPS (:8443)' above (https://${window.location.hostname}:8443/mobile).`
          );
        }
        if (!navigator.bluetooth) {
          throw new Error(
            "Web Bluetooth is disabled in your browser. In Brave: open brave://settings/privacy and enable 'Web Bluetooth API'. In Chrome: make sure you are on https://<ip>:8443/mobile."
          );
        }
        if (!this.bleDevice || !this.bleDevice.gatt || !this.bleDevice.gatt.connected || !this.bleWriteChar) {
          const device = await navigator.bluetooth.requestDevice({
            acceptAllDevices: true,
            optionalServices: [
              0xae30,
              0xaf30,
              0xae3a,
              0xff00,
              0xfe00,
              0x18f0,
              0xfee7,
              "0000ae30-0000-1000-8000-00805f9b34fb",
              "0000af30-0000-1000-8000-00805f9b34fb",
              "0000ae3a-0000-1000-8000-00805f9b34fb",
              "0000ff00-0000-1000-8000-00805f9b34fb",
              "0000fe00-0000-1000-8000-00805f9b34fb",
              "000018f0-0000-1000-8000-00805f9b34fb",
              "0000fee7-0000-1000-8000-00805f9b34fb",
              "49535343-fe7d-4ae5-8fa9-9fafd205e455",
            ],
          });
          const server = await device.gatt.connect();
          const services = await server.getPrimaryServices();
          let writeChar = null;
          let notifyChar = null;
          const preferredChars = ["0000ae01", "0000ff02", "0000fe02", "00002af1", "49535343-8841"];
          for (const svc of services) {
            const chars = await svc.getCharacteristics();
            for (const c of chars) {
              const uuid = (c.uuid || "").toLowerCase();
              if (uuid.includes("0000ae02") && c.properties.notify) {
                notifyChar = c;
              }
              if (c.properties.write || c.properties.writeWithoutResponse) {
                if (preferredChars.some((p) => uuid.includes(p)) || !writeChar) {
                  writeChar = c;
                  if (uuid.includes("0000ae01")) break;
                }
              }
            }
          }
          if (!writeChar) throw new Error("No writable thermal printer BLE characteristic found.");
          this.bleFlowPaused = false;
          if (notifyChar) {
            try {
              await notifyChar.startNotifications();
              notifyChar.addEventListener("characteristicvaluechanged", (ev) => {
                const val = new Uint8Array(ev.target.value.buffer);
                if (val.length >= 7 && val[0] === 0x51 && val[1] === 0x78 && val[2] === 0xae) {
                  this.bleFlowPaused = val[6] !== 0x00;
                }
              });
            } catch (_) {}
          }
          this.bleDevice = device;
          this.bleWriteChar = writeChar;
        }

        const blob = await this.fetchMobileLabelBlob();
        const bmp = await createImageBitmap(blob);
        const width = Math.ceil(bmp.width / 8) * 8;
        const height = bmp.height;
        const bytesPerRow = width / 8;

        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(bmp, 0, 0);
        const pixels = ctx.getImageData(0, 0, width, height).data;

        const charUuid = (this.bleWriteChar.uuid || "").toLowerCase();
        let effProto = this.mobileBtProtocol || "auto";
        if (effProto === "auto") {
          effProto = charUuid.includes("0000ae01") ? "mx06_cat" : "phomemo_m110";
        }

        const canNoResp = Boolean(
          this.bleWriteChar.properties &&
            this.bleWriteChar.properties.writeWithoutResponse &&
            this.bleWriteChar.writeValueWithoutResponse
        );

        if (effProto === "mx06_cat") {
          const targetW = 384;
          const padLeft = Math.max(0, Math.floor((targetW - width) / 2));
          const energy = 14000;
          const cmds = [
            this.makeMx06Packet(0xa4, new Uint8Array([0x33])),
            this.makeMx06Packet(0xa6, new Uint8Array([0xaa, 0x55, 0x17, 0x38, 0x44, 0x5f, 0x5f, 0x5f, 0x44, 0x38, 0x2c])),
            this.makeMx06Packet(0xaf, new Uint8Array([energy & 0xff, (energy >> 8) & 0xff])),
            this.makeMx06Packet(0xbe, new Uint8Array([0x00])),
            this.makeMx06Packet(0xbd, new Uint8Array([25])),
          ];
          for (let y = 0; y < height; y++) {
            const row = new Uint8Array(48);
            for (let xb = 0; xb < 48; xb++) {
              let b = 0;
              for (let bit = 0; bit < 8; bit++) {
                const tx = xb * 8 + bit;
                const sx = tx - padLeft;
                if (sx >= 0 && sx < width) {
                  const idx = (y * width + sx) * 4;
                  const lum = (pixels[idx] + pixels[idx + 1] + pixels[idx + 2]) / 3;
                  if (lum < 150) b |= 1 << bit;
                }
              }
              row[xb] = b;
            }
            cmds.push(this.makeMx06Packet(0xa2, row));
          }
          cmds.push(
            this.makeMx06Packet(0xa1, new Uint8Array([55, 0x00])),
            this.makeMx06Packet(0xa6, new Uint8Array([0xaa, 0x55, 0x17, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x17])),
            this.makeMx06Packet(0xa3, new Uint8Array([0x00]))
          );

          for (const cmd of cmds) {
            let waitLoops = 0;
            while (this.bleFlowPaused && waitLoops < 100) {
              await new Promise((r) => setTimeout(r, 20));
              waitLoops++;
            }
            if (canNoResp) {
              await this.bleWriteChar.writeValueWithoutResponse(cmd);
            } else {
              await this.bleWriteChar.writeValue(cmd);
            }
            await new Promise((r) => setTimeout(r, 15));
          }
          this.notify("Printed sticker to MX06 via Bluetooth BLE");
          return;
        }

        const raster = new Uint8Array(bytesPerRow * height);
        for (let y = 0; y < height; y++) {
          for (let xByte = 0; xByte < bytesPerRow; xByte++) {
            let b = 0;
            for (let bit = 0; bit < 8; bit++) {
              const x = xByte * 8 + bit;
              const idx = (y * width + x) * 4;
              const lum = (pixels[idx] + pixels[idx + 1] + pixels[idx + 2]) / 3;
              if (lum < 150) b |= 1 << (7 - bit);
            }
            raster[y * bytesPerRow + xByte] = b;
          }
        }

        let packet;
        if (effProto === "phomemo_m110") {
          const chunks = [
            new Uint8Array([
              0x1b, 0x4e, 0x0d, 0x05,
              0x1b, 0x4e, 0x04, 0x0c,
              0x1f, 0x11, 0x0a,
            ]),
          ];
          const maxBlockLines = 127;
          for (let y0 = 0; y0 < height; y0 += maxBlockLines) {
            const lines = Math.min(maxBlockLines, height - y0);
            chunks.push(
              new Uint8Array([
                0x1d, 0x76, 0x30, 0x00,
                bytesPerRow & 0xff,
                (bytesPerRow >> 8) & 0xff,
                lines & 0xff,
                (lines >> 8) & 0xff,
              ])
            );
            chunks.push(raster.subarray(y0 * bytesPerRow, (y0 + lines) * bytesPerRow));
          }
          chunks.push(new Uint8Array([0x1f, 0xf0, 0x05, 0x00, 0x1f, 0xf0, 0x03, 0x00]));
          const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
          packet = new Uint8Array(totalLen);
          let pos = 0;
          for (const c of chunks) {
            packet.set(c, pos);
            pos += c.length;
          }
        } else {
          const header = new Uint8Array([
            0x1b, 0x40,
            0x1b, 0x61, 0x01,
            0x1d, 0x76, 0x30, 0x00,
            bytesPerRow & 0xff,
            (bytesPerRow >> 8) & 0xff,
            height & 0xff,
            (height >> 8) & 0xff,
          ]);
          const footer = new Uint8Array([0x1b, 0x64, 0x02]);
          packet = new Uint8Array(header.length + raster.length + footer.length);
          packet.set(header, 0);
          packet.set(raster, header.length);
          packet.set(footer, header.length + raster.length);
        }

        const chunkSize = 96;
        for (let offset = 0; offset < packet.length; offset += chunkSize) {
          const slice = packet.slice(offset, offset + chunkSize);
          if (canNoResp) {
            await this.bleWriteChar.writeValueWithoutResponse(slice);
          } else {
            await this.bleWriteChar.writeValue(slice);
          }
          await new Promise((r) => setTimeout(r, 15));
        }
        this.notify("Printed sticker via Bluetooth BLE");
      } catch (e) {
        this.notify(e.message || "Bluetooth BLE print failed", "error");
      } finally {
        this.blePrinting = false;
      }
    },
  };
}
