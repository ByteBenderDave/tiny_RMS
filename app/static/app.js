function tinyRMS() {
  return {
    user: null,
    token: localStorage.getItem("tiny_rms_token") || "",
    siteTheme: "classic_workbench",
    itemViewMode: "table", // "table" | "cards"
    showGuestPassModal: false,
    guestPassLabelSize: "40x30",
    guestAccess: {
      enabled: false,
      guest_token: "",
      qr_url: "",
    },
    availableThemes: [
      {
        id: "classic_workbench",
        name: "Classic ERP Workbench",
        tagline: "Dense steel-blue corporate ERP with docked left navigation tree, top function toolbar, and horizontal lower detail split pane.",
        layout_mode: "TREE + TOP/BOTTOM SPLIT",
        nav_summary: "Docked Left Folder Tree + 4-Tab Bar + Action Toolbar",
        split_summary: "Upper Item Table (55%) + Lower Docked Sub-Tabs (45%)",
      },
      {
        id: "modern_ribbon",
        name: "Modern Web ERP (Ribbon & Side Drawer)",
        tagline: "Next-generation flat slate-teal web ERP with top command ribbon, horizontal storage pill bar, and right-hand slide-over detail inspector.",
        layout_mode: "RIBBON + RIGHT DRAWER",
        nav_summary: "Top Quick-Shelf Pill Ribbon + Collapsible Tree",
        split_summary: "Full-Height Left Item Table (56%) + Right Slide-Over Inspector (44%)",
      },
      {
        id: "enterprise_horizon",
        name: "Enterprise Launchpad & Object Page",
        tagline: "Quartz-and-indigo enterprise launchpad with interactive KPI tile header bar and full-focus Object Page view on item selection.",
        layout_mode: "KPI TILES + OBJECT PAGE",
        nav_summary: "Interactive 6-Tile KPI Launchpad Header + Drilldown",
        split_summary: "Full-Screen Catalog Table -> Full-Focus Item Object Page",
      },
      {
        id: "spatial_2026",
        name: "2026 Spatial Glass Studio",
        tagline: "Translucent frosted-glass floating islands, left icon rail, visual Bento Card Grid / Table switcher, and floating glass inspector.",
        layout_mode: "ICON RAIL + BENTO CARDS",
        nav_summary: "Floating Left Glass Icon Rail + View Switcher",
        split_summary: "Visual Photo Bento Card Grid + Right Floating Glass Sheet",
      },
      {
        id: "industrial_terminal",
        name: "Industrial Dark Lab Terminal",
        tagline: "High-contrast obsidian-and-cyan bench terminal with Alt+1..7 function-key command bar and simultaneous 3-column Tree + Grid + Detail view.",
        layout_mode: "DARK 3-COLUMN TERMINAL",
        nav_summary: "Hardware Function-Key Command Bar (Alt+1..7) + Dark Tree",
        split_summary: "Simultaneous 3-Column Tree + Monospace Data Grid + Inspector",
      },
    ],
    activeTab: "inventory",
    sidebarOpen: true,
    detailMaximized: false,
    detailSubTab: "master",
    selectedLocation: null,
    selectedProjectId: null,
    treeOpen: {
      master: true,
      warehouse: true,
      locationsSubtree: true,
      orders: true,
      system: true,
    },
    loginForm: { username: "admin", password: "" },
    loginError: "",

    toast: { visible: false, message: "", type: "success" },

    dashboard: {},
    items: [],
    locations: [],
    categories: [],
    projects: [],
    restockList: [],
    labelQueue: [],

    filters: {
      q: "",
      location_id: "",
      category_id: "",
      master_filter: "",
      sort_by: "item_no",
      sort_dir: "asc",
      low_stock_only: false,
      checked_out_only: false,
    },

    bulkSelectedIds: [],
    bulkAssignForm: {
      location_id: "",
      bin_detail: "",
      category_id: "",
    },

    detailItem: null,
    previewAttachment: null,
    itemLogs: [],

    showItemModal: false,
    binDropdownOpen: false,
    binFilterByTyped: false,
    lightboxImageUrl: null,
    photoStream: null,
    photoStreamActive: false,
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
      quantity_total: 0,
      min_stock: 0,
      unit: "pcs",
      unit_price: 0,
      supplier_name: "",
      supplier_url: "",
      datasheet_url: "",
      tags: "",
      attrList: [],
    },

    showLocationModal: false,
    locationForm: { id: null, name: "", description: "", parent_id: "" },

    showProjectModal: false,
    projectForm: { name: "", description: "", deduct_stock: false, items: [] },
    projectDraftLine: { item_id: "", item_query: "", dropdownOpen: false, quantity_required: 1, notes: "" },

    showCompleteProjectModal: false,
    movementTypes: [
      { value: "SCRAP", label: "Scrap / Damaged (goods issue)", short: "Scrap", dir: "out" },
      { value: "CONSUME", label: "Consumption / Used up (goods issue)", short: "Consumption", dir: "out" },
      { value: "RECEIPT", label: "Goods Receipt / Purchase (add stock)", short: "Goods Receipt", dir: "in" },
      { value: "RETURN", label: "Return to Stock (add stock)", short: "Return", dir: "in" },
      { value: "CORRECTION", label: "Inventory Count Correction (set counted qty)", short: "Correction", dir: "set" },
      { value: "TRANSFER", label: "Transfer to Another Storage Location", short: "Transfer", dir: "move" },
    ],
    scrapReasonPresets: [
      "Damaged during testing",
      "ESD damage",
      "Overheated / soldering damage",
      "Defective on arrival",
      "Lost / missing",
    ],
    showMovementModal: false,
    purgeSearch: "",
    purgeDuplicatesOnly: false,
    purgeSelectedIds: [],
    purgeSafetyUnlocked: false,

    // Cloud AI Interface & Photo Ingestion Hub State
    aiKeys: [],
    newAiKeyName: "Cloud AI Assistant",
    newlyCreatedAiKey: "",
    aiPromptInfo: {
      base_url: window.location.origin,
      openapi_url: `${window.location.origin}/api/ai/openapi.json`,
      ingest_url: `${window.location.origin}/api/ai/ingest`,
      context_url: `${window.location.origin}/api/ai/context`,
      system_prompt: "",
    },
    aiBridgeJson: "",
    aiBridgeImageBase64: "",
    aiBridgeImagePreview: "",
    aiBridgeImageKB: 0,
    aiBridgeLocationId: "",
    aiBridgeBinDetail: "",
    aiLastIngested: [],

    // Global Stock Ledger, Thermal Label Format (Phomemo M110), Check-Out & Backup/CSV State
    globalLogs: [],
    ledgerFilter: { movement_type: "ALL", q: "" },
    labelFormat: "phomemo_40x30", // "phomemo_40x30" | "phomemo_50x30" | "phomemo_40x20" | "phomemo_30x20" | "phomemo_50x50" | "thermal_62x29" | "a4_grid"
    labelThermalPngPreview: true,
    showBtPrinterModal: false,
    blePrinting: false,
    btTransportMode: "ble", // "ble" (Browser Web Bluetooth) | "serial" (Browser Web Serial) | "server" (Server host Bluetooth)
    serverBtScanning: false,
    serverBtDevices: [],
    serverBtConfig: {
      transport: "ble",
      address: "",
      name: "",
      channel: 1,
    },
    bleDevice: null,
    bleWriteChar: null,
    bleNotifyChar: null,
    bleFlowPaused: false,
    serialPort: null,
    btStatusLog: "",
    btSettings: {
      protocol: "auto", // "auto" | "mx06_cat" | "phomemo_m110" | "escpos_raster"
      density: 12, // 1..15
      speed: 5,
      mediaType: "gaps", // "gaps" (0x0a) | "continuous" (0x0b) | "mark" (0x26)
    },
    showCheckoutModal: false,
    checkoutForm: { item_id: null, item_name: "", checked_out_by: "", note: "" },
    movementForm: {
      item: null,
      movement_type: "SCRAP",
      quantity: 1,
      reason: "",
      project_id: "",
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
      description: "",
      category_id: "",
      location_id: "",
      bin_detail: "",
      track_stock: true,
      quantity_total: 1,
      min_stock: 0,
      unit: "pcs",
    },

    showCategoryModal: false,
    categoryForm: { id: null, name: "", color: "#3b82f6" },

    showUserModal: false,
    passwordForm: { current_password: "", new_password: "" },
    newUserForm: { username: "", password: "", role: "USER" },
    usersList: [],

    // Desktop Webcam QR & Barcode Scanner State
    isSecureContext: Boolean(window.isSecureContext),
    showScannerModal: false,
    webcamInstance: null,
    webcamRunning: false,
    cameras: [],
    selectedCameraId: "",
    mirrorWebcam: true,
    webcamTarget: "lookup", // "lookup" | "sku_field" | "location_field" | "project_bom"
    webcamBomContext: { projectId: null, qty: 1, notes: "" },
    webcamResult: null,
    webcamError: "",
    manualScanInput: "",
    lastWebcamText: "",
    lastWebcamAt: 0,

    notify(message, type = "success") {
      this.toast = { visible: true, message, type };
      setTimeout(() => {
        this.toast.visible = false;
      }, 3200);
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
      localStorage.removeItem("tiny_rms_bt_addr");
      localStorage.removeItem("tiny_rms_bt_transport");
      localStorage.removeItem("tiny_rms_bt_name");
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
            this.notify("Signed in with Guest QR Pass (View & Check-Out Mode)");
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

    async loadGuestAccess() {
      if (this.user?.role !== "ADMIN") return;
      try {
        this.guestAccess = await this.api("/api/admin/guest-access");
      } catch (_) {}
    },

    async openGuestPassModal() {
      await this.loadGuestAccess();
      this.showGuestPassModal = true;
    },

    async toggleGuestAccess(enable) {
      try {
        this.guestAccess = await this.api("/api/admin/guest-access", {
          method: "PUT",
          body: JSON.stringify({ enabled: Boolean(enable) }),
        });
        this.notify(
          this.guestAccess.enabled
            ? "Guest Account & Phone QR Pass ACTIVATED"
            : "Guest Account & Phone QR Pass DISABLED"
        );
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async regenerateGuestPassToken() {
      if (!confirm("Regenerate the Guest QR Pass token? Previously printed Guest QR codes will stop working immediately.")) {
        return;
      }
      try {
        this.guestAccess = await this.api("/api/admin/guest-access", {
          method: "PUT",
          body: JSON.stringify({ regenerate_token: true }),
        });
        this.notify("Generated a new Guest QR Pass token (old QR passes revoked)");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    guestPassFullUrl() {
      if (!this.guestAccess?.guest_token) return "";
      return `${window.location.origin}/g/${this.guestAccess.guest_token}`;
    },

    guestPassQrSvgUrl() {
      if (!this.guestAccess?.guest_token) return "";
      return `/api/qr/guest-pass.svg?base_url=${encodeURIComponent(window.location.origin)}&token=${encodeURIComponent(
        this.token
      )}&v=${encodeURIComponent(this.guestAccess.guest_token)}`;
    },

    guestPassThermalPngUrl() {
      if (!this.guestAccess?.guest_token) return "";
      return `/api/qr/guest-pass/label.png?size=${encodeURIComponent(
        this.guestPassLabelSize || "40x30"
      )}&base_url=${encodeURIComponent(window.location.origin)}&token=${encodeURIComponent(
        this.token
      )}&v=${encodeURIComponent(this.guestAccess.guest_token)}`;
    },

    async copyGuestPassUrl() {
      const url = this.guestPassFullUrl();
      if (!url) return;
      try {
        await navigator.clipboard.writeText(url);
        this.notify("Copied Guest QR Pass link to clipboard");
      } catch (_) {
        this.notify(url);
      }
    },

    async downloadGuestPassPng() {
      const url = this.guestPassThermalPngUrl();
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
        a.download = `tiny_rms_guest_pass_${this.guestPassLabelSize || "40x30"}.png`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(objUrl), 1500);
        this.notify("Downloaded 203-DPI Guest Pass Sticker PNG");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    printGuestPassCardWindow() {
      const svgUrl = this.guestPassQrSvgUrl();
      const linkUrl = this.guestPassFullUrl();
      if (!svgUrl) return;
      const w = window.open("", "_blank", "width=480,height=620");
      if (!w) {
        this.notify("Allow pop-ups to print the Guest Pass sheet", "error");
        return;
      }
      w.document.write(`<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>tiny_RMS Guest QR Pass</title>
<style>
  body { font-family: "Segoe UI", Arial, sans-serif; display: flex; justify-content: center; align-items: center; min-height: 92vh; margin: 0; }
  .card { border: 3px solid #000; border-radius: 6px; padding: 24px 28px; text-align: center; max-width: 320px; }
  .badge { background: #000; color: #fff; font-weight: 900; font-size: 16px; letter-spacing: 1px; padding: 6px 14px; display: inline-block; margin-bottom: 12px; }
  h1 { font-size: 22px; margin: 0 0 6px 0; }
  p { font-size: 13px; color: #333; margin: 4px 0 14px 0; font-weight: 600; }
  img { width: 220px; height: 220px; border: 1px solid #ccc; padding: 6px; }
  .url { font-family: monospace; font-size: 10px; color: #444; word-break: break-all; margin-top: 12px; }
</style></head>
<body>
  <div class="card">
    <div class="badge">tiny_RMS GUEST PASS</div>
    <h1>SCAN WITH PHONE</h1>
    <p>View Items, Storage Locations &amp; Check Out — No Login Required</p>
    <img src="${svgUrl}" onload="setTimeout(() => { window.print(); }, 250);" />
    <div class="url">${linkUrl}</div>
  </div>
</body></html>`);
      w.document.close();
    },

    async printGuestPassViaBluetooth() {
      const pngUrl = this.guestPassThermalPngUrl();
      if (!pngUrl) return;
      this.blePrinting = true;
      try {
        const transport = await this.ensureBleThermalPrinter();
        const packet = await this.buildPhomemoRasterPacketFromUrl(pngUrl);
        await this.sendBtPacketToTransport(transport, packet);
        this.notify("Printed Guest QR Pass sticker via Bluetooth");
      } catch (e) {
        this.notify(e.message || "Bluetooth print failed", "error");
      } finally {
        this.blePrinting = false;
      }
    },

    async loadSiteTheme() {
      try {
        const res = await fetch("/api/settings/theme");
        if (res.ok) {
          const data = await res.json();
          if (data && data.theme) {
            this.applyThemeLayoutDefaults(data.theme);
          }
        }
      } catch (_) {}
    },

    applyThemeLayoutDefaults(themeId) {
      this.siteTheme = themeId;
      if (themeId === "modern_ribbon" || themeId === "enterprise_horizon") {
        this.sidebarOpen = false;
        this.itemViewMode = "table";
      } else if (themeId === "spatial_2026") {
        this.itemViewMode = "cards";
      } else {
        this.sidebarOpen = true;
        this.itemViewMode = "table";
      }
    },

    activeThemeName() {
      const found = this.availableThemes.find((t) => t.id === this.siteTheme);
      return found ? found.name : this.siteTheme;
    },

    async applySiteTheme(themeId) {
      try {
        const res = await this.api("/api/settings/theme", {
          method: "PUT",
          body: JSON.stringify({ theme: themeId }),
        });
        this.applyThemeLayoutDefaults(res.theme);
        this.notify(`Activated "${this.activeThemeName()}" site-wide for all users (Desktop & Mobile)`);
      } catch (e) {
        this.notify(e.message || "Failed to update site-wide theme", "error");
      }
    },

    handleGlobalThemeShortcuts(ev) {
      if (!ev.altKey) return;
      if (ev.key === "1") { ev.preventDefault(); this.activeTab = "inventory"; }
      else if (ev.key === "2") { ev.preventDefault(); this.activeTab = "locations"; }
      else if (ev.key === "3") { ev.preventDefault(); this.activeTab = "projects"; this.loadProjects(); }
      else if (ev.key === "4") { ev.preventDefault(); this.activeTab = "restock"; this.loadRestock(); }
      else if (ev.key === "5") { ev.preventDefault(); this.openWebcamScanner("lookup"); }
      else if (ev.key === "6") { ev.preventDefault(); this.toolbarNew(); }
      else if (ev.key === "7") { ev.preventDefault(); this.toolbarDirectBtPrint(); }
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
      if (!this.locations.some((l) => l.id === numId)) {
        await this.loadLocations();
      }
      this.filters = {
        q: "",
        location_id: String(numId),
        category_id: "",
        low_stock_only: false,
      };
      this.detailItem = null;
      this.detailMaximized = false;
      this.selectedLocation = this.locations.find((l) => l.id === numId) || null;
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
        const found = this.items.find((i) => i.id === Number(itemId));
        if (found) {
          await this.openItemDetail(found);
        } else {
          try {
            const fetched = await this.api(`/api/items/${Number(itemId)}`);
            if (fetched) await this.openItemDetail(fetched);
          } catch (_) {}
        }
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
          this.loginError = err.detail || "Login failed";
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
      await fetch("/api/auth/logout", { method: "POST" });
      this.user = null;
      this.token = "";
      localStorage.removeItem("tiny_rms_token");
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
        tasks.push(this.loadGuestAccess());
      }
      await Promise.all(tasks);
    },

    async loadDashboard() {
      this.dashboard = await this.api("/api/dashboard");
      if (this.dashboard && this.dashboard.ui_theme && this.dashboard.ui_theme !== this.siteTheme) {
        this.applyThemeLayoutDefaults(this.dashboard.ui_theme);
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
      const hasSearch = Boolean((this.filters.q || "").trim());
      if (!hasSearch) this._manualSortDuringSearch = false;
      const effectiveSortBy = hasSearch && !this._manualSortDuringSearch ? "relevance" : this.filters.sort_by;
      if (effectiveSortBy) params.set("sort_by", effectiveSortBy);
      if (this.filters.sort_dir && effectiveSortBy !== "relevance") params.set("sort_dir", this.filters.sort_dir);
      if (this.filters.low_stock_only) params.set("low_stock_only", "true");
      if (this.filters.checked_out_only) params.set("checked_out_only", "true");
      this.items = await this.api(`/api/items?${params.toString()}`);
    },

    setSortColumn(col, defaultDir = "asc") {
      if ((this.filters.q || "").trim()) this._manualSortDuringSearch = true;
      if (this.filters.sort_by === col) {
        this.filters.sort_dir = this.filters.sort_dir === "asc" ? "desc" : "asc";
      } else {
        this.filters.sort_by = col;
        this.filters.sort_dir = defaultDir;
      }
      this.loadItems();
    },

    onSortBySelectChange() {
      if ((this.filters.q || "").trim()) this._manualSortDuringSearch = true;
      const descDefaults = ["total_value", "unit_price", "available", "total", "updated_at"];
      if (descDefaults.includes(this.filters.sort_by)) {
        this.filters.sort_dir = "desc";
      } else {
        this.filters.sort_dir = "asc";
      }
      this.loadItems();
    },

    toggleSortDir() {
      if ((this.filters.q || "").trim()) this._manualSortDuringSearch = true;
      this.filters.sort_dir = this.filters.sort_dir === "asc" ? "desc" : "asc";
      this.loadItems();
    },

    resetInventoryFilters() {
      this._manualSortDuringSearch = false;
      this.filters = {
        q: "",
        location_id: "",
        category_id: "",
        master_filter: "",
        sort_by: "item_no",
        sort_dir: "asc",
        low_stock_only: false,
        checked_out_only: false,
      };
      this.loadItems();
    },

    async loadProjects() {
      this.projects = await this.api("/api/projects");
      if (this.projects.length > 0) {
        if (!this.selectedProjectId || !this.projects.some((p) => p.id === this.selectedProjectId)) {
          this.selectedProjectId = this.projects[0].id;
        }
      } else {
        this.selectedProjectId = null;
      }
    },

    get activeProject() {
      return this.projects.find((p) => p.id === this.selectedProjectId) || null;
    },

    locationDepth(loc) {
      if (!loc || !loc.full_path) return 0;
      return loc.full_path.split(" / ").length - 1;
    },

    toolbarNew() {
      if (this.activeTab === "inventory") this.openItemForm();
      else if (this.activeTab === "locations") this.openLocationForm(null, this.selectedLocation ? this.selectedLocation.id : "");
      else if (this.activeTab === "projects") this.openProjectModal();
      else if (this.activeTab === "labels") this.queueAllLocations();
    },

    toolbarEdit() {
      if (this.activeTab === "inventory" && this.detailItem) this.openItemForm(this.detailItem);
      else if (this.activeTab === "locations" && this.selectedLocation) this.openLocationForm(this.selectedLocation);
    },

    toolbarDelete() {
      if (this.activeTab === "locations" && this.selectedLocation) this.deleteLocation(this.selectedLocation.id);
      else if (this.activeTab === "projects" && this.activeProject) this.deleteProject(this.activeProject.id);
      else if (this.activeTab === "inventory") {
        this.openPurgeMenu();
      }
    },

    async toolbarRefresh() {
      await this.refreshAll();
      if (this.detailItem) {
        try {
          await this.openItemDetail(this.detailItem);
        } catch (_) {
          this.detailItem = null;
        }
      }
      this.notify("Data refreshed");
    },

    toolbarQR() {
      if (this.activeTab === "inventory" && this.detailItem) {
        this.queueLabel("item", this.detailItem);
      } else if (this.activeTab === "locations" && this.selectedLocation) {
        this.queueLabel("location", this.selectedLocation);
      }
    },

    async loadRestock() {
      this.restockList = await this.api("/api/restock");
    },

    async quickAdjust(item, delta) {
      try {
        const updated = await this.api(`/api/items/${item.id}/adjust`, {
          method: "POST",
          body: JSON.stringify({
            mode: "delta",
            amount: delta,
            reason: delta > 0 ? "Quick +1" : "Quick -1",
          }),
        });
        const idx = this.items.findIndex((i) => i.id === item.id);
        if (idx !== -1) this.items[idx] = updated;
        if (this.detailItem && this.detailItem.id === item.id) {
          this.detailItem = updated;
          await this.loadItemLogs(item.id);
        }
        await this.loadDashboard();
        await this.loadRestock();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async openItemDetail(item) {
      this.detailItem = await this.api(`/api/items/${item.id}`);
      this.previewAttachment =
        this.detailItem.attachments && this.detailItem.attachments.length > 0
          ? this.detailItem.attachments[0]
          : null;
      await this.loadItemLogs(item.id);
    },

    async loadItemLogs(itemId) {
      this.itemLogs = await this.api(`/api/items/${itemId}/logs`);
    },

    openItemForm(item = null) {
      if (item) {
        const attrList = Object.entries(item.attributes || {}).map(([key, val]) => ({
          key,
          val: String(val),
        }));
        this.itemForm = {
          id: item.id,
          name: item.name,
          sku_mpn: item.sku_mpn || "",
          description: item.description || "",
          category_id: item.category_id || "",
          location_id: item.location_id || "",
          bin_detail: item.bin_detail || "",
          track_stock: item.track_stock !== false,
          quantity_total: item.quantity_total,
          min_stock: item.min_stock || 0,
          unit: item.unit || "pcs",
          unit_price: item.unit_price || 0,
          supplier_name: item.supplier_name || "",
          supplier_url: item.supplier_url || "",
          datasheet_url: item.datasheet_url || "",
          tags: item.tags || "",
          attrList,
        };
      } else {
        let initLocId = this.filters.location_id || "";
        let initBin = "";
        if (initLocId) {
          const locObj = this.locations.find((l) => l.id === Number(initLocId));
          const hasSub = locObj && this.locations.some((l) => l.parent_id === locObj.id);
          if (locObj && locObj.parent_id && !hasSub) {
            initLocId = String(locObj.parent_id);
            initBin = locObj.name;
          }
        }
        this.itemForm = {
          id: null,
          name: "",
          sku_mpn: "",
          description: "",
          category_id: this.filters.category_id || "",
          location_id: initLocId,
          bin_detail: initBin,
          track_stock: true,
          quantity_total: 1,
          min_stock: 0,
          unit: "pcs",
          unit_price: 0,
          supplier_name: "",
          supplier_url: "",
          datasheet_url: "",
          tags: "",
          attrList: [],
        };
      }
      this.binDropdownOpen = false;
      this.binFilterByTyped = false;
      this.stopPhotoWebcam();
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

    closeItemModal() {
      this.stopPhotoWebcam();
      this.showItemModal = false;
    },

    cloneItem(src) {
      if (!src) return;
      const attrs = Object.entries(src.attributes || {}).map(([key, value]) => ({
        key,
        value: String(value ?? ""),
      }));
      this.itemForm = {
        id: null,
        name: `${src.name} (Copy)`,
        sku_mpn: "",
        description: src.description || "",
        category_id: src.category_id ? String(src.category_id) : "",
        location_id: src.location_id ? String(src.location_id) : "",
        bin_detail: src.bin_detail || "",
        track_stock: src.track_stock !== false,
        quantity_total: src.track_stock !== false ? Number(src.quantity_total) || 1 : 0,
        min_stock: src.min_stock || 0,
        unit: src.unit || "pcs",
        unit_price: src.unit_price || 0,
        supplier_name: src.supplier_name || "",
        supplier_url: src.supplier_url || "",
        datasheet_url: src.datasheet_url || "",
        tags: src.tags || "",
        attrList: attrs,
      };
      this.binDropdownOpen = false;
      this.binFilterByTyped = false;
      this.stopPhotoWebcam();
      this.pendingImageBlob = null;
      this.removeExistingImage = false;
      this.pendingPdfFiles = [];
      this.photoPreviewUrl = null;
      this.photoSizeKB = 0;
      this.showItemModal = true;
      this.notify(`Cloning "${src.name}" — adjust fields and click Save`);
    },

    toggleBulkSelectItem(itemId) {
      const idx = this.bulkSelectedIds.indexOf(itemId);
      if (idx >= 0) {
        this.bulkSelectedIds.splice(idx, 1);
      } else {
        this.bulkSelectedIds.push(itemId);
      }
    },

    toggleBulkSelectAll(ev) {
      if (ev.target.checked) {
        this.bulkSelectedIds = this.items.map((i) => i.id);
      } else {
        this.bulkSelectedIds = [];
      }
    },

    async applyBulkAssign() {
      if (this.bulkSelectedIds.length === 0) return;
      const assignLocation = Boolean(this.bulkAssignForm.location_id);
      const assignCategory = Boolean(this.bulkAssignForm.category_id);
      if (!assignLocation && !assignCategory) {
        this.notify("Select a Storage Location or Category to assign first", "error");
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
        this.bulkAssignForm = { location_id: "", bin_detail: "", category_id: "" };
        await this.refreshAll();
        if (this.detailItem) {
          this.detailItem = await this.api(`/api/items/${this.detailItem.id}`);
        }
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async printBulkSelectedLabels() {
      if (this.bulkSelectedIds.length === 0) return;
      const selectedObjs = this.items.filter((i) => this.bulkSelectedIds.includes(i.id));
      for (const it of selectedObjs) {
        await this.directBtPrintObject("item", it);
        await new Promise((r) => setTimeout(r, 450));
      }
    },

    async compressImageBlobMax1MB(sourceFileOrCanvas) {
      const MAX_BYTES = 1000 * 1024; // ~1 MB target before server-side strict <= 1,048,576 enforcement
      let imgBitmap;
      if (sourceFileOrCanvas instanceof HTMLCanvasElement) {
        let quality = 0.86;
        let workCanvas = sourceFileOrCanvas;
        for (let step = 0; step < 6; step++) {
          const blob = await new Promise((res) => workCanvas.toBlob(res, "image/jpeg", quality));
          if (blob && blob.size <= MAX_BYTES) return blob;
          quality -= 0.14;
          if (quality < 0.4) {
            const nextCanvas = document.createElement("canvas");
            nextCanvas.width = Math.max(200, Math.round(workCanvas.width * 0.8));
            nextCanvas.height = Math.max(200, Math.round(workCanvas.height * 0.8));
            nextCanvas.getContext("2d").drawImage(workCanvas, 0, 0, nextCanvas.width, nextCanvas.height);
            workCanvas = nextCanvas;
            quality = 0.78;
          }
        }
        return await new Promise((res) => workCanvas.toBlob(res, "image/jpeg", 0.5));
      }

      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => resolve(e.target.result);
        reader.onerror = reject;
        reader.readAsDataURL(sourceFileOrCanvas);
      });
      imgBitmap = await new Promise((resolve, reject) => {
        const im = new Image();
        im.onload = () => resolve(im);
        im.onerror = reject;
        im.src = dataUrl;
      });

      const maxEdge = 1600;
      let w = imgBitmap.width;
      let h = imgBitmap.height;
      if (Math.max(w, h) > maxEdge) {
        const scale = maxEdge / Math.max(w, h);
        w = Math.round(w * scale);
        h = Math.round(h * scale);
      }
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(imgBitmap, 0, 0, w, h);
      return await this.compressImageBlobMax1MB(canvas);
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
      } catch (e) {
        this.notify("Could not process selected image", "error");
      } finally {
        event.target.value = "";
      }
    },

    async startPhotoWebcam() {
      try {
        this.stopPhotoWebcam();
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 960 } },
          audio: false,
        });
        this.photoStream = stream;
        this.photoStreamActive = true;
        setTimeout(() => {
          const vid = document.getElementById("item-photo-video");
          if (vid) vid.srcObject = stream;
        }, 50);
      } catch (e) {
        this.notify("Webcam access unavailable: " + (e.message || e), "error");
      }
    },

    async captureWebcamPhoto() {
      const vid = document.getElementById("item-photo-video");
      if (!vid || !vid.videoWidth) return;
      const canvas = document.createElement("canvas");
      const maxEdge = 1600;
      let w = vid.videoWidth;
      let h = vid.videoHeight;
      if (Math.max(w, h) > maxEdge) {
        const scale = maxEdge / Math.max(w, h);
        w = Math.round(w * scale);
        h = Math.round(h * scale);
      }
      canvas.width = w;
      canvas.height = h;
      canvas.getContext("2d").drawImage(vid, 0, 0, w, h);
      this.stopPhotoWebcam();

      const compressed = await this.compressImageBlobMax1MB(canvas);
      this.pendingImageBlob = compressed;
      this.removeExistingImage = false;
      if (this.photoPreviewUrl && this.photoPreviewUrl.startsWith("blob:")) {
        URL.revokeObjectURL(this.photoPreviewUrl);
      }
      this.photoPreviewUrl = URL.createObjectURL(compressed);
      this.photoSizeKB = Math.max(1, Math.round(compressed.size / 1024));
    },

    stopPhotoWebcam() {
      if (this.photoStream) {
        for (const t of this.photoStream.getTracks()) t.stop();
        this.photoStream = null;
      }
      this.photoStreamActive = false;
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
      const files = Array.from(event.target.files || []);
      for (const f of files) {
        this.pendingPdfFiles.push(f);
      }
      event.target.value = "";
    },

    getAllowedBinsForLocation(locId) {
      if (!locId) return [];
      const numId = Number(locId);
      const seen = new Set();
      const opts = [];
      const locObj = this.locations.find((l) => l.id === numId);
      if (locObj && Array.isArray(locObj.bins)) {
        for (const b of locObj.bins) {
          if (b && !seen.has(b.toLowerCase())) {
            seen.add(b.toLowerCase());
            opts.push(b);
          }
        }
      }
      for (const l of this.locations) {
        if (l.parent_id === numId && l.name && !seen.has(l.name.toLowerCase())) {
          seen.add(l.name.toLowerCase());
          opts.push(l.name);
        }
      }
      return opts.sort((a, b) => a.localeCompare(b));
    },

    onStorageLocationChange() {
      this.binDropdownOpen = false;
      this.binFilterByTyped = false;
      if (!this.itemForm.location_id) {
        this.itemForm.bin_detail = "";
        return;
      }
      const allowed = this.getAllowedBinsForLocation(this.itemForm.location_id).map((s) => s.toLowerCase());
      if (this.itemForm.bin_detail && !allowed.includes(this.itemForm.bin_detail.trim().toLowerCase())) {
        this.itemForm.bin_detail = "";
      }
    },

    getBinDropdownGroups() {
      const selectedLocId = this.itemForm.location_id ? Number(this.itemForm.location_id) : null;
      if (!selectedLocId) return [];

      const query = this.binFilterByTyped && this.itemForm.bin_detail
        ? this.itemForm.bin_detail.trim().toLowerCase()
        : "";
      const matches = (txt) => !query || txt.toLowerCase().includes(query);

      const childBins = this.getAllowedBinsForLocation(selectedLocId).filter(matches);
      if (childBins.length === 0) return [];

      return [
        {
          header: "Bins / Compartments in Selected Location",
          options: childBins,
        },
      ];
    },

    async saveItem() {
      const attributes = {};
      for (const pair of this.itemForm.attrList) {
        if (pair.key && pair.key.trim()) {
          attributes[pair.key.trim()] = pair.val.trim();
        }
      }
      const payload = {
        name: this.itemForm.name,
        sku_mpn: this.itemForm.sku_mpn,
        description: this.itemForm.description,
        category_id: this.itemForm.category_id ? Number(this.itemForm.category_id) : null,
        location_id: this.itemForm.location_id ? Number(this.itemForm.location_id) : null,
        bin_detail: this.itemForm.bin_detail,
        track_stock: Boolean(this.itemForm.track_stock),
        quantity_total: this.itemForm.track_stock ? (Number(this.itemForm.quantity_total) || 0) : 0,
        min_stock: this.itemForm.track_stock ? (Number(this.itemForm.min_stock) || 0) : 0,
        unit: this.itemForm.unit || "pcs",
        unit_price: Math.max(0, Number(this.itemForm.unit_price) || 0),
        supplier_name: this.itemForm.supplier_name,
        supplier_url: this.itemForm.supplier_url,
        datasheet_url: this.itemForm.datasheet_url,
        tags: this.itemForm.tags,
        attributes,
      };
      try {
        let saved;
        if (this.itemForm.id) {
          saved = await this.api(`/api/items/${this.itemForm.id}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          this.notify("Item record saved");
        } else {
          saved = await this.api("/api/items", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          this.notify("Item record created");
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

          for (const pdfFile of this.pendingPdfFiles) {
            const pdfFd = new FormData();
            pdfFd.append("file", pdfFile);
            await this.api(`/api/items/${saved.id}/attachments`, {
              method: "POST",
              body: pdfFd,
            });
          }
        }
        this.closeItemModal();
        await this.refreshAll();
        if (saved && saved.id) {
          await this.openItemDetail(saved);
        }
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openPurgeMenu() {
      this.purgeSearch = "";
      this.purgeDuplicatesOnly = false;
      this.purgeSelectedIds = [];
      this.purgeSafetyUnlocked = false;
      this.activeTab = "purge";
    },

    async openAiInterface() {
      this.activeTab = "ai";
      await Promise.all([this.loadAiKeys(), this.loadAiPromptInfo()]);
    },

    async loadAiKeys() {
      try {
        this.aiKeys = await this.api("/api/ai/keys");
      } catch (_) {}
    },

    async loadAiPromptInfo() {
      try {
        this.aiPromptInfo = await this.api("/api/ai/prompt");
      } catch (_) {}
    },

    async createAiKey() {
      if (!this.newAiKeyName.trim()) return;
      try {
        const res = await this.api("/api/ai/keys", {
          method: "POST",
          body: JSON.stringify({ name: this.newAiKeyName.trim() }),
        });
        this.newlyCreatedAiKey = res.api_key;
        this.newAiKeyName = "Cloud AI Assistant";
        await this.loadAiKeys();
        this.notify("API key generated — copy it now");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async revokeAiKey(keyId) {
      try {
        await this.api(`/api/ai/keys/${keyId}`, { method: "DELETE" });
        await this.loadAiKeys();
        this.notify("API key revoked");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async copyTextToClipboard(txt, label = "Copied to clipboard") {
      if (!txt) return;
      try {
        await navigator.clipboard.writeText(txt);
        this.notify(label);
      } catch (_) {
        const ta = document.createElement("textarea");
        ta.value = txt;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        this.notify(label);
      }
    },

    async onSelectAiBridgeImage(event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const compressed = await this.compressImageBlobMax1MB(file);
        this.aiBridgeImageKB = Math.max(1, Math.round(compressed.size / 1024));
        if (this.aiBridgeImagePreview && this.aiBridgeImagePreview.startsWith("blob:")) {
          URL.revokeObjectURL(this.aiBridgeImagePreview);
        }
        this.aiBridgeImagePreview = URL.createObjectURL(compressed);
        const dataUrl = await new Promise((resolve, reject) => {
          const r = new FileReader();
          r.onload = (e) => resolve(e.target.result);
          r.onerror = reject;
          r.readAsDataURL(compressed);
        });
        this.aiBridgeImageBase64 = dataUrl;
      } catch (_) {
        this.notify("Could not process image", "error");
      } finally {
        event.target.value = "";
      }
    },

    clearAiBridgeImage() {
      if (this.aiBridgeImagePreview && this.aiBridgeImagePreview.startsWith("blob:")) {
        URL.revokeObjectURL(this.aiBridgeImagePreview);
      }
      this.aiBridgeImagePreview = "";
      this.aiBridgeImageBase64 = "";
      this.aiBridgeImageKB = 0;
    },

    extractJsonFromAiReply(rawText) {
      let txt = (rawText || "").trim();
      const fenceMatch = txt.match(/```(?:json)?\s*([\s\S]*?)```/i);
      if (fenceMatch && fenceMatch[1]) {
        txt = fenceMatch[1].trim();
      } else {
        const firstBrace = txt.search(/[\{\[]/);
        const lastObj = txt.lastIndexOf("}");
        const lastArr = txt.lastIndexOf("]");
        const lastEnd = Math.max(lastObj, lastArr);
        if (firstBrace !== -1 && lastEnd > firstBrace) {
          txt = txt.slice(firstBrace, lastEnd + 1);
        }
      }
      return JSON.parse(txt);
    },

    async importFromAiJson() {
      if (!this.aiBridgeJson.trim()) {
        this.notify("Paste the JSON output from your Cloud AI first", "error");
        return;
      }
      let parsed;
      try {
        parsed = this.extractJsonFromAiReply(this.aiBridgeJson);
      } catch (e) {
        this.notify("Could not parse JSON from AI response: " + e.message, "error");
        return;
      }
      let itemsList = [];
      if (Array.isArray(parsed)) {
        itemsList = parsed;
      } else if (parsed && Array.isArray(parsed.items)) {
        itemsList = parsed.items;
      } else if (parsed && typeof parsed === "object") {
        itemsList = [parsed];
      }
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
        this.aiLastIngested = res.items || [];
        this.aiBridgeJson = "";
        this.clearAiBridgeImage();
        this.notify(`AI Import complete: ${res.processed_count} item(s) created/updated`);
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
        if ((nm && nameCounts[nm] > 1) || (sk && skuCounts[sk] > 1)) {
          dupIds.add(it.id);
        }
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
        const hay = `${it.name || ""} ${it.sku_mpn || ""} ${it.location_path || ""} ${it.bin_detail || ""} ART-${it.id}`.toLowerCase();
        return hay.includes(q);
      });
    },

    isPurgeSelected(itemId) {
      return this.purgeSelectedIds.includes(Number(itemId));
    },

    togglePurgeSelect(itemId) {
      const id = Number(itemId);
      const idx = this.purgeSelectedIds.indexOf(id);
      if (idx === -1) {
        this.purgeSelectedIds.push(id);
      } else {
        this.purgeSelectedIds.splice(idx, 1);
      }
      if (this.purgeSelectedIds.length === 0) {
        this.purgeSafetyUnlocked = false;
      }
    },

    togglePurgeSelectAllVisible() {
      const visibleIds = this.getPurgeCandidateItems().map((i) => i.id);
      const allSelected = visibleIds.length > 0 && visibleIds.every((id) => this.purgeSelectedIds.includes(id));
      if (allSelected) {
        this.purgeSelectedIds = this.purgeSelectedIds.filter((id) => !visibleIds.includes(id));
      } else {
        for (const id of visibleIds) {
          if (!this.purgeSelectedIds.includes(id)) this.purgeSelectedIds.push(id);
        }
      }
      if (this.purgeSelectedIds.length === 0) {
        this.purgeSafetyUnlocked = false;
      }
    },

    async executePurgeSelectedItems() {
      if (!this.purgeSafetyUnlocked || this.purgeSelectedIds.length === 0) return;
      const idsToDelete = [...this.purgeSelectedIds];
      try {
        const res = await this.api("/api/items/purge", {
          method: "POST",
          body: JSON.stringify({ item_ids: idsToDelete }),
        });
        if (this.detailItem && idsToDelete.includes(this.detailItem.id)) {
          this.detailItem = null;
          this.detailMaximized = false;
        }
        this.labelQueue = this.labelQueue.filter(
          (l) => !(l.type === "item" && idsToDelete.includes(l.id))
        );
        this.purgeSelectedIds = [];
        this.purgeSafetyUnlocked = false;
        this.notify(`Permanently deleted ${res.deleted_count} item(s)`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async uploadDatasheet(event) {
      const file = event.target.files[0];
      if (!file || !this.detailItem) return;
      const formData = new FormData();
      formData.append("file", file);
      try {
        const att = await this.api(`/api/items/${this.detailItem.id}/attachments`, {
          method: "POST",
          body: formData,
        });
        this.detailItem.attachments.push(att);
        this.previewAttachment = att;
        await this.loadItems();
        this.notify("Datasheet attached");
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
        if (this.previewAttachment && this.previewAttachment.id === attId) {
          this.previewAttachment = this.detailItem.attachments[0] || null;
        }
        await this.loadItems();
        this.notify("Attachment removed");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    openLocationForm(loc = null, defaultParentId = "") {
      if (loc) {
        this.locationForm = {
          id: loc.id,
          name: loc.name,
          description: loc.description || "",
          parent_id: loc.parent_id || "",
        };
      } else {
        this.locationForm = {
          id: null,
          name: "",
          description: "",
          parent_id: defaultParentId || "",
        };
      }
      this.showLocationModal = true;
    },

    async saveLocation() {
      const payload = {
        name: this.locationForm.name,
        description: this.locationForm.description,
        parent_id: this.locationForm.parent_id ? Number(this.locationForm.parent_id) : null,
      };
      try {
        if (this.locationForm.id) {
          await this.api(`/api/locations/${this.locationForm.id}`, {
            method: "PUT",
            body: JSON.stringify({
              ...payload,
              parent_id: this.locationForm.parent_id ? Number(this.locationForm.parent_id) : 0,
            }),
          });
          this.notify("Storage location updated");
        } else {
          await this.api("/api/locations", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          this.notify("Storage location created");
        }
        this.showLocationModal = false;
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deleteLocation(locId) {
      if (!confirm("Delete this location? Any sub-locations or items will move to its parent location.")) return;
      try {
        await this.api(`/api/locations/${locId}`, { method: "DELETE" });
        this.notify("Location deleted");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async jumpToItemById(itemId) {
      if (!itemId) return;
      try {
        const fetched = await this.api(`/api/items/${Number(itemId)}`);
        this.activeTab = "inventory";
        this.detailItem = fetched;
        this.previewAttachment =
          fetched.attachments && fetched.attachments.length > 0 ? fetched.attachments[0] : null;
        await this.loadItemLogs(fetched.id);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    jumpToProjectById(projectId) {
      if (!projectId) return;
      this.selectedProjectId = Number(projectId);
      this.activeTab = "projects";
    },

    movementTypeMeta(t) {
      return this.movementTypes.find((m) => m.value === t) || this.movementTypes[0];
    },

    movementLabel(t, projectName = null) {
      if ((!t || t === "ADJUST") && projectName) return "Project";
      const m = this.movementTypes.find((x) => x.value === t);
      return m ? m.short : "Adjustment";
    },

    movementBadgeClass(t) {
      if (t === "SCRAP") return "bg-red-50 text-red-800 border-red-400";
      if (t === "CONSUME") return "bg-amber-50 text-amber-800 border-amber-400";
      if (t === "RECEIPT" || t === "RETURN") return "bg-emerald-50 text-emerald-800 border-emerald-400";
      if (t === "CORRECTION") return "bg-purple-50 text-purple-800 border-purple-300";
      if (t === "TRANSFER") return "bg-blue-50 text-[#003e70] border-[#91c2f2]";
      if (t === "CHECKOUT" || t === "CHECKIN") return "bg-indigo-50 text-indigo-800 border-indigo-300";
      return "bg-slate-100 text-slate-700 border-slate-300";
    },

    async openGlobalLedger() {
      this.activeTab = "ledger";
      await this.loadGlobalLogs();
    },

    async loadGlobalLogs() {
      const params = new URLSearchParams();
      if (this.ledgerFilter.movement_type && this.ledgerFilter.movement_type !== "ALL") {
        params.set("movement_type", this.ledgerFilter.movement_type);
      }
      if (this.ledgerFilter.q) params.set("q", this.ledgerFilter.q);
      this.globalLogs = await this.api(`/api/stock-logs?${params.toString()}`);
    },

    openCheckoutModal(item) {
      if (!item) return;
      this.checkoutForm = {
        item_id: item.id,
        item_name: item.name,
        checked_out_by: item.checked_out_by || this.user?.username || "",
        note: item.checked_out_note || "",
      };
      this.showCheckoutModal = true;
    },

    async submitCheckout() {
      const f = this.checkoutForm;
      if (!f.item_id || !f.checked_out_by.trim()) return;
      try {
        const updated = await this.api(`/api/items/${f.item_id}/checkout`, {
          method: "POST",
          body: JSON.stringify({
            checked_out_by: f.checked_out_by.trim(),
            note: f.note || "",
          }),
        });
        this.showCheckoutModal = false;
        this.notify(`Checked out "${updated.name}" to ${updated.checked_out_by}`);
        await this.refreshAll();
        if (this.detailItem && this.detailItem.id === updated.id) {
          await this.openItemDetail(updated);
        }
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async checkinItem(item) {
      if (!item) return;
      try {
        const updated = await this.api(`/api/items/${item.id}/checkin`, { method: "POST" });
        this.notify(`Checked in "${updated.name}"`);
        await this.refreshAll();
        if (this.detailItem && this.detailItem.id === updated.id) {
          await this.openItemDetail(updated);
        }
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
        this.selectedProjectId = cloned.id;
        this.notify(`Cloned project as "${cloned.name}"`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async importCsvFile(event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const fd = new FormData();
        fd.append("file", file);
        const res = await this.api("/api/import/items.csv", {
          method: "POST",
          body: fd,
        });
        this.notify(`Imported ${res.imported_count} item(s) from CSV`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      } finally {
        event.target.value = "";
      }
    },

    async restoreDatabaseFile(event) {
      const file = event.target.files[0];
      if (!file) return;
      try {
        const fd = new FormData();
        fd.append("file", file);
        await this.api("/api/admin/restore", {
          method: "POST",
          body: fd,
        });
        this.notify("Database restored from backup");
        await this.refreshAll();
        this.detailItem = null;
      } catch (e) {
        this.notify(e.message, "error");
      } finally {
        event.target.value = "";
      }
    },

    applyDistributorAutofill(dist) {
      if (!dist) return;
      if (dist.sku_mpn) this.itemForm.sku_mpn = dist.sku_mpn;
      if (!this.itemForm.name && dist.name) this.itemForm.name = dist.name;
      if (dist.quantity_total) this.itemForm.quantity_total = dist.quantity_total;
      if (dist.supplier_name) this.itemForm.supplier_name = dist.supplier_name;
      if (dist.supplier_url) this.itemForm.supplier_url = dist.supplier_url;
      if (dist.attributes && typeof dist.attributes === "object") {
        for (const [k, v] of Object.entries(dist.attributes)) {
          if (!this.itemForm.attrList.some((a) => a.key === k)) {
            this.itemForm.attrList.push({ key: k, val: String(v) });
          }
        }
      }
    },

    openMovementModal(item, type = "SCRAP") {
      if (!item) return;
      const t = item.track_stock === false ? "TRANSFER" : type;
      this.movementForm = {
        item,
        movement_type: t,
        quantity: t === "CORRECTION" ? item.quantity_total : 1,
        reason: "",
        project_id: "",
        location_id: item.location_id ? String(item.location_id) : "",
        bin_detail: item.bin_detail || "",
      };
      this.showMovementModal = true;
    },

    onMovementTypeChange() {
      const f = this.movementForm;
      if (!f.item) return;
      if (f.movement_type === "CORRECTION") f.quantity = f.item.quantity_total;
      else if (!f.quantity || f.quantity < 1) f.quantity = 1;
    },

    movementPreview() {
      const f = this.movementForm;
      if (!f.item || f.movement_type === "TRANSFER") return "";
      const cur = f.item.quantity_total;
      const q = Math.max(0, Number(f.quantity) || 0);
      const dir = this.movementTypeMeta(f.movement_type).dir;
      const next = dir === "set" ? q : dir === "out" ? cur - q : cur + q;
      return `Stock: ${cur} → ${next} ${f.item.unit}`;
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
            project_id: f.project_id ? Number(f.project_id) : null,
            location_id: f.location_id ? Number(f.location_id) : null,
            bin_detail: f.bin_detail || "",
          }),
        });
        this.showMovementModal = false;
        this.notify(`${this.movementLabel(f.movement_type)} booked for "${updated.name}"`);
        await this.refreshAll();
        if (this.detailItem && this.detailItem.id === updated.id) {
          await this.openItemDetail(updated);
        }
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    searchBomItems(query, limit = 15) {
      const raw = (query || "").trim();
      if (!raw) return this.items.slice(0, limit);
      const q = raw.toLowerCase();
      const qNoHash = q.replace(/^#/, "");
      const qDigits = qNoHash.replace(/^0+/, "");
      const words = q.split(/\s+/).filter(Boolean);

      const scored = [];
      for (const it of this.items) {
        const sku = (it.sku_mpn || "").toLowerCase();
        const skuTrimmed = sku.replace(/^0+/, "");
        const idStr = String(it.id);
        const name = (it.name || "").toLowerCase();
        const haystack = `${sku} art-${idStr} ${name} ${(it.location_path || "").toLowerCase()} ${(it.tags || "").toLowerCase()}`;

        let score = 0;
        if (sku && (sku === qNoHash || (qDigits && skuTrimmed === qDigits))) score = 100;
        else if (idStr === qDigits || `art-${idStr}` === q) score = 95;
        else if (sku && sku.startsWith(qNoHash)) score = 85;
        else if (sku && sku.includes(qNoHash)) score = 75;
        else if (name.startsWith(q)) score = 65;
        else if (name.includes(q)) score = 55;
        else if (words.every((w) => haystack.includes(w))) score = 35;

        if (score > 0) scored.push({ it, score });
      }
      scored.sort((a, b) => b.score - a.score || a.it.id - b.it.id);
      return scored.slice(0, limit).map((x) => x.it);
    },

    resolveBomItemInput(query, explicitId = "") {
      if (explicitId) return Number(explicitId);
      const raw = (query || "").trim();
      if (!raw) return null;
      const q = raw.toLowerCase();
      const qNoHash = q.replace(/^#/, "");
      const qPadded = /^\d+$/.test(qNoHash) ? qNoHash.padStart(4, "0") : qNoHash;

      const exactSku = this.items.find((it) => {
        const sku = (it.sku_mpn || "").toLowerCase();
        return sku && (sku === qNoHash || sku === qPadded);
      });
      if (exactSku) return exactSku.id;

      if (/^art-\d+$/i.test(raw)) {
        const idMatch = this.items.find((it) => it.id === Number(raw.slice(4)));
        if (idMatch) return idMatch.id;
      }

      const matches = this.searchBomItems(raw, 2);
      if (matches.length === 1) return matches[0].id;
      return null;
    },

    openProjectModal() {
      this.projectForm = { name: "", description: "", deduct_stock: false, items: [] };
      this.projectDraftLine = { item_id: "", item_query: "", dropdownOpen: false, quantity_required: 1, notes: "" };
      this.showProjectModal = true;
    },

    addDraftLineToProjectForm() {
      const id = this.resolveBomItemInput(this.projectDraftLine.item_query, this.projectDraftLine.item_id);
      if (!id) {
        if ((this.projectDraftLine.item_query || "").trim()) {
          this.notify("Select an item from the list or enter an exact Item No.", "error");
        }
        return;
      }
      const qty = Math.max(1, Number(this.projectDraftLine.quantity_required) || 1);
      const found = this.items.find((i) => i.id === id);
      const existing = this.projectForm.items.find((x) => x.item_id === id);
      if (existing) {
        existing.quantity_required += qty;
        if (this.projectDraftLine.notes) existing.notes = this.projectDraftLine.notes;
      } else {
        this.projectForm.items.push({
          item_id: id,
          item_name: found ? `${found.sku_mpn ? '#' + found.sku_mpn + ' ' : ''}${found.name}` : `Item #${id}`,
          unit: found ? found.unit : "pcs",
          quantity_required: qty,
          notes: this.projectDraftLine.notes || "",
        });
      }
      this.projectDraftLine = { item_id: "", item_query: "", dropdownOpen: false, quantity_required: 1, notes: "" };
    },

    async createProject() {
      try {
        const created = await this.api("/api/projects", {
          method: "POST",
          body: JSON.stringify({
            name: this.projectForm.name,
            description: this.projectForm.description,
            deduct_stock: Boolean(this.projectForm.deduct_stock),
            items: this.projectForm.items.map((x) => ({
              item_id: x.item_id,
              quantity_required: x.quantity_required,
              notes: x.notes || "",
            })),
          }),
        });
        this.showProjectModal = false;
        this.selectedProjectId = created.id;
        this.notify(
          created.deduct_stock
            ? "Project created and BOM material deducted from stock"
            : "Project created"
        );
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deductProjectStock(projectId) {
      try {
        await this.api(`/api/projects/${projectId}/deduct`, { method: "POST" });
        this.notify("BOM material deducted from stock");
        await this.refreshAll();
        if (this.detailItem) await this.openItemDetail(this.detailItem);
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
        description: proj.description || "",
        category_id: "",
        location_id: "",
        bin_detail: "",
        track_stock: true,
        quantity_total: 1,
        min_stock: 0,
        unit: "pcs",
      };
      this.showCompleteProjectModal = true;
    },

    async submitCompleteProject() {
      const f = this.completeForm;
      if (!f.project_id) return;
      const itemSpec = {
        name: f.name || f.project_name,
        sku_mpn: f.sku_mpn || "",
        description: f.description || "",
        category_id: f.category_id ? Number(f.category_id) : null,
        location_id: f.location_id ? Number(f.location_id) : null,
        bin_detail: f.bin_detail || "",
        track_stock: Boolean(f.track_stock),
        quantity_total: f.track_stock ? Math.max(0, Number(f.quantity_total) || 0) : 0,
        min_stock: f.track_stock ? Math.max(0, Number(f.min_stock) || 0) : 0,
        unit: f.unit || "pcs",
      };
      try {
        if (f.already_completed) {
          await this.api(`/api/projects/${f.project_id}/create-item`, {
            method: "POST",
            body: JSON.stringify(itemSpec),
          });
          this.notify(`Created finished item "${itemSpec.name}"`);
        } else {
          await this.api(`/api/projects/${f.project_id}/status`, {
            method: "POST",
            body: JSON.stringify({
              status: "COMPLETED",
              deduct_stock: Boolean(f.deduct_stock),
              create_finished_item: Boolean(f.create_finished_item),
              finished_item: f.create_finished_item ? itemSpec : null,
            }),
          });
          this.notify(
            f.create_finished_item
              ? `Project completed and item "${itemSpec.name}" added`
              : "Project completed"
          );
        }
        this.showCompleteProjectModal = false;
        await this.refreshAll();
        if (this.detailItem) await this.openItemDetail(this.detailItem);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async addProjectItem(projectId, itemId, qty, notes) {
      try {
        await this.api(`/api/projects/${projectId}/items`, {
          method: "POST",
          body: JSON.stringify({
            item_id: itemId,
            quantity_required: Number(qty) || 1,
            notes: notes || "",
          }),
        });
        this.notify("BOM updated");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async removeProjectItem(projectId, projectItemId) {
      try {
        await this.api(`/api/projects/${projectId}/items/${projectItemId}`, {
          method: "DELETE",
        });
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async changeProjectStatus(projectId, targetStatus) {
      try {
        await this.api(`/api/projects/${projectId}/status`, {
          method: "POST",
          body: JSON.stringify({ status: targetStatus }),
        });
        this.notify(`Project status updated to ${targetStatus}`);
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deleteProject(projectId) {
      if (!confirm("Delete this project? Any reserved stock will be released.")) return;
      try {
        await this.api(`/api/projects/${projectId}`, { method: "DELETE" });
        this.notify("Project deleted");
        await this.refreshAll();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    resetCategoryForm() {
      this.categoryForm.id = null;
      this.categoryForm.name = "";
      this.categoryForm.color = "#3b82f6";
    },

    focusCategoryInput() {
      setTimeout(() => {
        const el = document.getElementById("category-name-input");
        if (el) {
          el.focus();
          const len = (el.value || "").length;
          try {
            el.setSelectionRange(len, len);
          } catch (_) {}
        }
      }, 30);
    },

    openCategoryModal() {
      this.resetCategoryForm();
      this.showCategoryModal = true;
      this.focusCategoryInput();
    },

    editCategory(cat) {
      this.categoryForm.id = cat.id;
      this.categoryForm.name = cat.name || "";
      this.categoryForm.color = cat.color || "#3b82f6";
      this.focusCategoryInput();
    },

    async saveCategory() {
      try {
        if (this.categoryForm.id) {
          await this.api(`/api/categories/${this.categoryForm.id}`, {
            method: "PUT",
            body: JSON.stringify({
              name: this.categoryForm.name,
              color: this.categoryForm.color,
            }),
          });
          this.notify("Category updated");
        } else {
          await this.api("/api/categories", {
            method: "POST",
            body: JSON.stringify({
              name: this.categoryForm.name,
              color: this.categoryForm.color,
            }),
          });
          this.notify("Category created");
        }
        this.resetCategoryForm();
        await this.loadCategories();
        await this.loadItems();
        this.focusCategoryInput();
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deleteCategory(catId) {
      try {
        await this.api(`/api/categories/${catId}`, { method: "DELETE" });
        if (this.categoryForm.id === catId) {
          this.resetCategoryForm();
        }
        await this.loadCategories();
        await this.loadItems();
        this.notify("Category deleted");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    queueLabel(type, obj) {
      if (type === "location") {
        this.labelQueue.push({
          type: "location",
          id: obj.id,
          title: obj.name,
          subtitle: obj.description || `ID #${obj.id}`,
          path: obj.full_path,
          qrUrl: `/api/qr/location/${obj.id}.svg`,
        });
      } else {
        this.labelQueue.push({
          type: "item",
          id: obj.id,
          title: obj.name,
          subtitle: obj.sku_mpn || `Item #${obj.id}`,
          path: obj.location_path
            ? `${obj.location_path}${obj.bin_detail ? " (" + obj.bin_detail + ")" : ""}`
            : "Unassigned",
          qrUrl: `/api/qr/item/${obj.id}.svg`,
        });
      }
      this.notify(`Added "${obj.name}" to QR Label sheet`);
    },

    queueAllLocations() {
      for (const loc of this.locations) {
        this.queueLabel("location", loc);
      }
    },

    phomemoSizeCode() {
      const map = {
        phomemo_40x30: "40x30",
        phomemo_50x30: "50x30",
        phomemo_40x20: "40x20",
        phomemo_30x20: "30x20",
        phomemo_50x50: "50x50",
        thermal_62x29: "62x29",
        thermal_50x30: "50x30",
        thermal_25x15: "30x20",
      };
      return map[this.labelFormat] || "40x30";
    },

    phomemoPixelSpec() {
      const specs = {
        "40x30": "320 x 240 px @ 203 DPI",
        "50x30": "400 x 240 px @ 203 DPI",
        "40x20": "320 x 160 px @ 203 DPI",
        "30x20": "240 x 160 px @ 203 DPI",
        "50x50": "400 x 400 px @ 203 DPI",
        "62x29": "496 x 232 px @ 203 DPI",
      };
      return specs[this.phomemoSizeCode()] || "320 x 240 px @ 203 DPI";
    },

    labelPngUrl(lbl) {
      if (!lbl) return "";
      const size = this.phomemoSizeCode();
      return `/api/qr/${lbl.type}/${lbl.id}/label.png?size=${encodeURIComponent(size)}`;
    },

    printLabelSheet() {
      const styleEl = document.getElementById("dynamic-print-page-style");
      if (styleEl) {
        if (this.labelFormat === "a4_grid") {
          styleEl.textContent = "@media print { @page { size: A4; margin: 8mm; } }";
        } else {
          const size = this.phomemoSizeCode();
          const [w, h] = size.split("x");
          styleEl.textContent = `@media print { @page { size: ${w}mm ${h}mm; margin: 0mm; } body { margin: 0 !important; } }`;
        }
      }
      window.print();
    },

    async downloadSingleLabelPng(lbl) {
      if (!lbl) return;
      try {
        const size = this.phomemoSizeCode();
        const res = await fetch(this.labelPngUrl(lbl), {
          headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
        });
        if (!res.ok) throw new Error("Failed to render 203-DPI thermal label PNG");
        const blob = await res.blob();
        const safeTitle = (lbl.title || "label").replace(/[^a-zA-Z0-9_-]+/g, "_").slice(0, 32);
        const filename = `phomemo_${size}_${lbl.type}_${lbl.id}_${safeTitle}.png`;
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1500);
        this.notify(`Downloaded 203-DPI sticker (${size} mm)`);
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async downloadAllLabelPngs() {
      for (const lbl of this.labelQueue) {
        await this.downloadSingleLabelPng(lbl);
        await new Promise((r) => setTimeout(r, 180));
      }
    },

    async ensureBleThermalPrinter() {
      if (this.btTransportMode === "ble" && this.bleDevice && this.bleDevice.gatt && this.bleDevice.gatt.connected && this.bleWriteChar) {
        return { mode: "ble", char: this.bleWriteChar };
      }
      if (this.btTransportMode === "serial" && this.serialPort && this.serialPort.writable) {
        return { mode: "serial", port: this.serialPort };
      }
      if (this.btTransportMode === "server" && this.serverBtConfig.address && this.serverBtConfig.address !== "AUTO") {
        return { mode: "server", config: this.serverBtConfig };
      }
      if (!window.isSecureContext) {
        this.showBtPrinterModal = true;
        const httpsUrl = `https://${window.location.hostname}:8443/`;
        this.btStatusLog = `Web Bluetooth requires HTTPS! You are currently on HTTP (${window.location.origin}). Click "Switch to Secure HTTPS (:8443)" above to enable direct Browser Bluetooth.`;
        throw new Error(`Open ${httpsUrl} (HTTPS port 8443) to use Browser Bluetooth!`);
      }
      if (navigator.bluetooth) {
        try {
          await this.connectBtBlePrinter();
          return { mode: "ble", char: this.bleWriteChar };
        } catch (bleErr) {
          const msg = String(bleErr?.message || bleErr || "");
          if (msg.toLowerCase().includes("disabled") || msg.toLowerCase().includes("not available")) {
            this.showBtPrinterModal = true;
            this.btStatusLog =
              "Web Bluetooth is disabled in your browser settings. In Brave: open brave://settings/privacy and enable 'Web Bluetooth API'. In Chrome: open chrome://flags/#enable-web-bluetooth.";
            throw new Error(this.btStatusLog);
          }
          throw bleErr;
        }
      }
      this.showBtPrinterModal = true;
      throw new Error(
        "Web Bluetooth is not enabled in this browser. Open https://" +
          window.location.hostname +
          ":8443 in Chrome/Edge (or enable Web Bluetooth in Brave)."
      );
    },

    btConnectedName() {
      if (this.bleDevice && this.bleDevice.gatt && this.bleDevice.gatt.connected && this.bleWriteChar) {
        return `${this.bleDevice.name || "BLE Thermal Printer"} (Browser BLE)`;
      }
      if (this.serialPort && this.serialPort.writable) {
        return "Bluetooth Serial / USB";
      }
      if (this.btTransportMode === "server" && this.serverBtConfig.address && this.serverBtConfig.address !== "AUTO") {
        return `Server: ${this.serverBtConfig.name || this.serverBtConfig.address}`;
      }
      return "";
    },

    saveServerBtConfig() {
      localStorage.setItem("tiny_rms_bt_transport", this.serverBtConfig.transport || "rfcomm");
      localStorage.setItem("tiny_rms_bt_addr", (this.serverBtConfig.address || "").trim());
      localStorage.setItem("tiny_rms_bt_name", this.serverBtConfig.name || "");
    },

    selectServerBtDevice(dev) {
      this.serverBtConfig.transport = dev.transport;
      this.serverBtConfig.address = dev.address;
      this.serverBtConfig.name = dev.name;
      this.btTransportMode = "server";
      this.saveServerBtConfig();
      this.btStatusLog = `Selected Server-Side Bluetooth Printer: ${dev.name} via ${dev.transport.toUpperCase()}`;
      this.notify(`Selected ${dev.name}`);
    },

    useServerBtAsActive() {
      if (!this.serverBtConfig.address) {
        this.notify("Enter or scan a Bluetooth MAC address or COM port first", "error");
        return;
      }
      this.btTransportMode = "server";
      this.saveServerBtConfig();
      this.btStatusLog = `Active Server Bluetooth target: ${this.serverBtConfig.address} (${this.serverBtConfig.transport.toUpperCase()})`;
      this.notify(`Active BT printer set to ${this.serverBtConfig.address}`);
    },

    async discoverServerBtPrinters() {
      this.serverBtScanning = true;
      this.btStatusLog = "Scanning server Bluetooth adapters (BLE, Paired RFCOMM, and Serial COM ports)...";
      try {
        const res = await this.api("/api/bt/discover");
        this.serverBtDevices = (res && res.devices) || [];
        if (this.serverBtDevices.length > 0) {
          this.btStatusLog = `Found ${this.serverBtDevices.length} Bluetooth / Serial endpoint(s). Click your printer below to select it.`;
          const mx06 = this.serverBtDevices.find((d) => /mx06/i.test(d.name) && d.transport === "ble");
          if (mx06) {
            this.selectServerBtDevice(mx06);
          } else if (!this.serverBtConfig.address) {
            const preferred =
              this.serverBtDevices.find((d) => /mx0|m110|phomemo|printer|label|q199|niimbot/i.test(d.name)) ||
              this.serverBtDevices[0];
            if (preferred) {
              this.selectServerBtDevice(preferred);
            }
          }
        } else {
          this.btStatusLog =
            "No Bluetooth devices found automatically. Turn on your MX06 / Phomemo printer or enter its MAC address above.";
        }
      } catch (e) {
        this.btStatusLog = e.message || "Server Bluetooth scan failed";
      } finally {
        this.serverBtScanning = false;
      }
    },

    async connectBtBlePrinter() {
      if (!window.isSecureContext) {
        this.btStatusLog = `Web Bluetooth requires HTTPS. Open https://${window.location.hostname}:8443/ instead of port 8000.`;
        throw new Error(this.btStatusLog);
      }
      if (!navigator.bluetooth) {
        this.btStatusLog =
          "Web Bluetooth is disabled in this browser. In Brave: enable 'Web Bluetooth API' in brave://settings/privacy. In Chrome: enable chrome://flags/#enable-web-bluetooth.";
        throw new Error(this.btStatusLog);
      }
      this.btStatusLog = "Opening browser Bluetooth picker (make sure MX06 is turned ON and NOT actively connected to another phone app)...";
      const optionalServices = [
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
      ];
      const device = await navigator.bluetooth.requestDevice({
        acceptAllDevices: true,
        optionalServices,
      });
      this.btStatusLog = `Connecting GATT to ${device.name || "Bluetooth device"}...`;
      const server = await device.gatt.connect();
      const services = await server.getPrimaryServices();
      let writeChar = null;
      let notifyChar = null;
      // MX06 uses 0xAE01 (write) and 0xAE02 (notify) inside service 0xAE30; Phomemo M110 uses 0xFF02 inside 0xFF00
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
      if (!writeChar) {
        this.btStatusLog = "Connected, but no writable GATT characteristic found on this device.";
        throw new Error(this.btStatusLog);
      }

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
          this.bleNotifyChar = notifyChar;
        } catch (_) {}
      }

      this.bleDevice = device;
      this.bleWriteChar = writeChar;
      this.btTransportMode = "ble";
      this.btStatusLog = `Connected via Browser BLE to "${device.name || "Printer"}" (Char: ${writeChar.uuid})`;
      this.notify(`Connected to ${device.name || "Bluetooth Printer"}`);
      return writeChar;
    },

    async connectBtSerialPrinter() {
      if (!navigator.serial) {
        this.btStatusLog = "Web Serial API is not supported in this browser. Use Chrome or Edge on Desktop.";
        throw new Error(this.btStatusLog);
      }
      this.btStatusLog = "Select your paired Phomemo M110 Bluetooth Serial COM port or USB port...";
      const port = await navigator.serial.requestPort();
      if (!port.writable) {
        await port.open({ baudRate: 115200 });
      }
      this.serialPort = port;
      this.btTransportMode = "serial";
      this.btStatusLog = "Connected via Web Serial (115200 baud RFCOMM / USB). Ready to print.";
      this.notify("Connected to Bluetooth Serial / USB Thermal Printer");
      return port;
    },

    async disconnectBtPrinter() {
      try {
        if (this.bleDevice && this.bleDevice.gatt && this.bleDevice.gatt.connected) {
          this.bleDevice.gatt.disconnect();
        }
      } catch (_) {}
      try {
        if (this.serialPort) {
          await this.serialPort.close();
        }
      } catch (_) {}
      this.bleDevice = null;
      this.bleWriteChar = null;
      this.serialPort = null;
      this.btStatusLog = "Disconnected from printer.";
      this.notify("Bluetooth printer disconnected");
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

    encodeThermalRasterBytes(pixels, width, height) {
      const bytesPerRow = width / 8;
      let protocol = (this.btSettings && this.btSettings.protocol) || "auto";
      if (protocol === "auto") {
        const charUuid = (this.bleWriteChar && this.bleWriteChar.uuid ? this.bleWriteChar.uuid : "").toLowerCase();
        protocol = charUuid.includes("0000ae01") ? "mx06_cat" : "phomemo_m110";
      }
      const density = Math.min(15, Math.max(1, Number(this.btSettings?.density) || 12));
      const speed = Math.min(5, Math.max(1, Number(this.btSettings?.speed) || 5));
      const mediaMap = { gaps: 0x0a, continuous: 0x0b, mark: 0x26 };
      const mediaByte = mediaMap[this.btSettings?.mediaType] || 0x0a;

      if (protocol === "mx06_cat") {
        // 384-dot (48 bytes/line) MX06 Cat Printer 51 78 protocol (LSB-first per byte)
        // IMPORTANT: Return an array of discrete 51 78 ... FF command packets so each BLE write is one valid command!
        const targetW = 384;
        const padLeft = Math.max(0, Math.floor((targetW - width) / 2));
        const energy = Math.round(6000 + (density / 15.0) * 11000);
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
        return { isDiscreteCommands: true, commands: cmds };
      }

      // Convert RGBA canvas pixels into 1-bit monochrome raster rows (1 = black dot, 0 = white)
      const raster = new Uint8Array(bytesPerRow * height);
      for (let y = 0; y < height; y++) {
        for (let xByte = 0; xByte < bytesPerRow; xByte++) {
          let b = 0;
          for (let bit = 0; bit < 8; bit++) {
            const x = xByte * 8 + bit;
            const idx = (y * width + x) * 4;
            const lum = (pixels[idx] + pixels[idx + 1] + pixels[idx + 2]) / 3;
            if (lum < 150) {
              b |= 1 << (7 - bit);
            }
          }
          raster[y * bytesPerRow + xByte] = b;
        }
      }

      if (protocol === "phomemo_m110") {
        // Authentic Phomemo M110 / M120 / M200 command stream:
        // 1) Set Speed:   1B 4E 0D <speed>
        // 2) Set Density: 1B 4E 04 <density 1..15>
        // 3) Media Type:  1F 11 <0x0A=gaps | 0x0B=continuous | 0x26=mark>
        // 4) Stripe blocks of up to 127 lines each: 1D 76 30 00 <xL> <xH> <yL> <yH> <stripe_bytes>
        // 5) M110 End Job & Gap Feed Footer: 1F F0 05 00 1F F0 03 00
        const chunks = [];
        chunks.push(
          new Uint8Array([
            0x1b, 0x4e, 0x0d, speed,
            0x1b, 0x4e, 0x04, density,
            0x1f, 0x11, mediaByte,
          ])
        );
        const maxBlockLines = 127;
        for (let y0 = 0; y0 < height; y0 += maxBlockLines) {
          const lines = Math.min(maxBlockLines, height - y0);
          const blockHeader = new Uint8Array([
            0x1d, 0x76, 0x30, 0x00,
            bytesPerRow & 0xff,
            (bytesPerRow >> 8) & 0xff,
            lines & 0xff,
            (lines >> 8) & 0xff,
          ]);
          const stripe = raster.subarray(y0 * bytesPerRow, (y0 + lines) * bytesPerRow);
          chunks.push(blockHeader);
          chunks.push(stripe);
        }
        chunks.push(new Uint8Array([0x1f, 0xf0, 0x05, 0x00, 0x1f, 0xf0, 0x03, 0x00]));

        const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
        const out = new Uint8Array(totalLen);
        let pos = 0;
        for (const c of chunks) {
          out.set(c, pos);
          pos += c.length;
        }
        return out;
      }

      // Generic ESC/POS / Phomemo D30 GS v 0 raster packet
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
      const packet = new Uint8Array(header.length + raster.length + footer.length);
      packet.set(header, 0);
      packet.set(raster, header.length);
      packet.set(footer, header.length + raster.length);
      return packet;
    },

    async buildPhomemoRasterPacketFromUrl(pngUrl) {
      const res = await fetch(pngUrl, {
        headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
      });
      if (!res.ok) throw new Error("Could not load 203-DPI label bitmap");
      const blob = await res.blob();
      const bmp = await createImageBitmap(blob);
      const width = Math.ceil(bmp.width / 8) * 8;
      const height = bmp.height;

      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, width, height);
      ctx.drawImage(bmp, 0, 0);
      const pixels = ctx.getImageData(0, 0, width, height).data;

      return this.encodeThermalRasterBytes(pixels, width, height);
    },

    async sendBtPacketToTransport(transport, packetOrCmds) {
      if (transport.mode === "serial" && transport.port && transport.port.writable) {
        const writer = transport.port.writable.getWriter();
        try {
          if (packetOrCmds.isDiscreteCommands) {
            for (const cmd of packetOrCmds.commands) {
              await writer.write(cmd);
              await new Promise((r) => setTimeout(r, 12));
            }
          } else {
            const chunkSize = 256;
            for (let offset = 0; offset < packetOrCmds.length; offset += chunkSize) {
              await writer.write(packetOrCmds.slice(offset, offset + chunkSize));
              await new Promise((r) => setTimeout(r, 10));
            }
          }
        } finally {
          writer.releaseLock();
        }
        return;
      }

      const writeChar = transport.char || transport;
      const canNoResp = Boolean(
        writeChar.properties && writeChar.properties.writeWithoutResponse && writeChar.writeValueWithoutResponse
      );

      // Discrete command mode (MX06 51 78 protocol: each command packet MUST be sent as 1 GATT write without splitting!)
      if (packetOrCmds && packetOrCmds.isDiscreteCommands) {
        for (const cmd of packetOrCmds.commands) {
          let waitLoops = 0;
          while (this.bleFlowPaused && waitLoops < 100) {
            await new Promise((r) => setTimeout(r, 20));
            waitLoops++;
          }
          if (canNoResp) {
            await writeChar.writeValueWithoutResponse(cmd);
          } else {
            await writeChar.writeValue(cmd);
          }
          await new Promise((r) => setTimeout(r, 15));
        }
        return;
      }

      const chunkSize = 96; // Safe BLE MTU payload size for Phomemo M110 0xFF02 buffer
      for (let offset = 0; offset < packetOrCmds.length; offset += chunkSize) {
        const slice = packetOrCmds.slice(offset, offset + chunkSize);
        if (canNoResp) {
          await writeChar.writeValueWithoutResponse(slice);
        } else {
          await writeChar.writeValue(slice);
        }
        await new Promise((r) => setTimeout(r, 15));
      }
    },

    async printSingleBleLabel(lbl) {
      if (!lbl) return;
      this.blePrinting = true;
      try {
        const transport = await this.ensureBleThermalPrinter();
        if (transport.mode === "server") {
          const res = await this.api("/api/bt/print", {
            method: "POST",
            body: JSON.stringify({
              target_type: lbl.type,
              target_id: lbl.id,
              transport: transport.config.transport,
              address: transport.config.address,
              channel: transport.config.channel || 1,
              size: this.phomemoSizeCode(),
              protocol: this.btSettings.protocol,
              density: this.btSettings.density,
              speed: this.btSettings.speed,
              media_type: this.btSettings.mediaType,
            }),
          });
          this.btStatusLog = `Server printed "${lbl.title}" to ${res.address} via ${res.transport.toUpperCase()} (${res.bytes_sent} bytes)`;
          this.notify(`Printed "${lbl.title}" via Server Bluetooth`);
          return;
        }
        const packet = await this.buildPhomemoRasterPacketFromUrl(this.labelPngUrl(lbl));
        await this.sendBtPacketToTransport(transport, packet);
        this.btStatusLog = `Printed "${lbl.title}" (${packet.length} bytes streamed)`;
        this.notify(`Printed "${lbl.title}" via Bluetooth`);
      } catch (e) {
        this.btStatusLog = e.message || "Bluetooth print failed";
        this.notify(this.btStatusLog, "error");
      } finally {
        this.blePrinting = false;
      }
    },

    async directBtPrintObject(type, obj) {
      if (!obj || !obj.id) return;
      await this.printSingleBleLabel({
        type,
        id: obj.id,
        title: obj.name || `${type} #${obj.id}`,
      });
    },

    async toolbarDirectBtPrint() {
      if (this.activeTab === "inventory" && this.detailItem) {
        await this.directBtPrintObject("item", this.detailItem);
      } else if (this.activeTab === "locations" && this.selectedLocation) {
        await this.directBtPrintObject("location", this.selectedLocation);
      }
    },

    async printBtTestLabel() {
      const targetItem = this.detailItem || (this.items && this.items[0]);
      if (targetItem) {
        await this.directBtPrintObject("item", targetItem);
        return;
      }
      const targetLoc = this.selectedLocation || (this.locations && this.locations[0]);
      if (targetLoc) {
        await this.directBtPrintObject("location", targetLoc);
        return;
      }
      this.notify("Create at least one item or location to print a test sticker", "error");
    },

    async printQueueViaWebBluetooth() {
      if (this.labelQueue.length === 0) return;
      for (const lbl of this.labelQueue) {
        await this.printSingleBleLabel(lbl);
        await new Promise((r) => setTimeout(r, 400));
      }
    },

    async openUserModal() {
      this.passwordForm = { current_password: "", new_password: "" };
      this.newUserForm = { username: "", password: "", role: "USER" };
      this.showUserModal = true;
      if (this.user && this.user.role === "ADMIN") {
        this.usersList = await this.api("/api/users");
      }
    },

    async changePassword() {
      try {
        await this.api("/api/auth/password", {
          method: "PUT",
          body: JSON.stringify(this.passwordForm),
        });
        this.passwordForm = { current_password: "", new_password: "" };
        this.notify("Password updated");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async createUser() {
      try {
        await this.api("/api/users", {
          method: "POST",
          body: JSON.stringify(this.newUserForm),
        });
        this.newUserForm = { username: "", password: "", role: "USER" };
        this.usersList = await this.api("/api/users");
        this.notify("User created");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    async deleteUser(userId) {
      try {
        await this.api(`/api/users/${userId}`, { method: "DELETE" });
        this.usersList = await this.api("/api/users");
        this.notify("User removed");
      } catch (e) {
        this.notify(e.message, "error");
      }
    },

    // =========================================================================
    // DESKTOP WEBCAM QR & BARCODE SCANNER
    // =========================================================================
    webcamContextTitle() {
      if (this.webcamTarget === "sku_field") return "Webcam Scanner — Scan Barcode into Item No. / MPN";
      if (this.webcamTarget === "location_field") return "Webcam Scanner — Scan Storage Bin QR Label";
      if (this.webcamTarget === "project_bom") return "Webcam Scanner — Scan Item into Order BOM";
      return "Webcam QR Code & Barcode Scanner";
    },

    async openWebcamScanner(target = "lookup", projectId = null, qty = 1, notes = "") {
      this.webcamTarget = target;
      this.webcamBomContext = { projectId, qty: Number(qty) || 1, notes: notes || "" };
      this.webcamError = "";
      if (target !== "lookup") {
        this.webcamResult = null;
      }
      this.showScannerModal = true;
      if (this.isSecureContext) {
        setTimeout(() => this.startWebcam(), 120);
      }
    },

    async closeWebcamScanner() {
      await this.stopWebcam();
      this.showScannerModal = false;
      this.webcamTarget = "lookup";
    },

    async startWebcam() {
      this.webcamError = "";
      if (!window.Html5Qrcode) {
        this.webcamError = "Scanner library could not be loaded.";
        return;
      }
      try {
        await this.stopWebcam();
        if (this.cameras.length === 0 && Html5Qrcode.getCameras) {
          try {
            const devices = await Html5Qrcode.getCameras();
            this.cameras = devices || [];
          } catch (_) {}
        }

        this.webcamInstance = new Html5Qrcode("desktop-qr-reader");
        const camConfig = this.selectedCameraId
          ? { deviceId: { exact: this.selectedCameraId } }
          : { facingMode: "environment" };

        await this.webcamInstance.start(
          camConfig,
          {
            fps: 12,
            qrbox: { width: 280, height: 180 },
          },
          (decodedText) => {
            const now = Date.now();
            if (decodedText === this.lastWebcamText && now - this.lastWebcamAt < 1800) {
              return;
            }
            this.lastWebcamText = decodedText;
            this.lastWebcamAt = now;
            this.handleDesktopScannedCode(decodedText);
          },
          () => {}
        );
        this.webcamRunning = true;
      } catch (err) {
        this.webcamRunning = false;
        this.webcamError =
          "Could not access webcam (" +
          (err?.message || err) +
          "). Check browser camera permissions or use Scan Image File / Lookup below.";
      }
    },

    async restartWebcam() {
      if (this.webcamRunning) {
        await this.startWebcam();
      }
    },

    async stopWebcam() {
      if (this.webcamInstance && this.webcamRunning) {
        try {
          await this.webcamInstance.stop();
          this.webcamInstance.clear();
        } catch (_) {}
      }
      this.webcamRunning = false;
    },

    async scanImageFile(event) {
      const file = event.target.files[0];
      if (!file) return;
      this.webcamError = "";
      try {
        await this.stopWebcam();
        let decodedText = "";
        const compressedBlob = await this.compressImageBlobMax1MB(file);
        const normFile = new File([compressedBlob], "scan.jpg", { type: "image/jpeg" });

        if (window.Html5Qrcode) {
          try {
            const fileScanner = new Html5Qrcode("desktop-qr-file-temp");
            const res = await fileScanner.scanFileV2(normFile, false);
            if (res && res.decodedText) decodedText = res.decodedText;
          } catch (_) {}
        }

        if (!decodedText) {
          const fd = new FormData();
          fd.append("file", normFile);
          const srv = await this.api("/api/scan/decode-image", {
            method: "POST",
            body: fd,
          });
          if (srv && srv.decoded_text) decodedText = srv.decoded_text;
        }

        if (decodedText) {
          await this.handleDesktopScannedCode(decodedText);
        } else {
          this.webcamError = "No readable QR code or barcode detected in the selected image.";
        }
      } catch (e) {
        this.webcamError = e.message || "No readable QR code or barcode detected in the selected image.";
      } finally {
        event.target.value = "";
      }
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

    async handleDesktopScannedCode(rawText) {
      const code = (rawText || "").trim();
      if (!code) return;

      try {
        const lookup = await this.api(`/api/scan/lookup?code=${encodeURIComponent(code)}`);

        // 1. Bulk Assign Location via Scanned Shelf / Crate QR
        if ((this.webcamTarget === "bulk_location" || (!this.showItemModal && this.bulkSelectedIds.length > 0)) && lookup.match_type === "location") {
          const hasSub = this.locations.some((l) => l.parent_id === lookup.id);
          const locId = lookup.parent_id && !hasSub ? lookup.parent_id : lookup.id;
          const binName = lookup.parent_id && !hasSub ? lookup.name : "";
          await this.closeWebcamScanner();
          this.bulkAssignForm.location_id = String(locId);
          this.bulkAssignForm.bin_detail = binName;
          await this.applyBulkAssign();
          this.notify(`Moved selected item(s) to ${lookup.full_path}`);
          return;
        }

        // 1b. If Create/Edit Item dialog is currently open and a shelf/crate QR is scanned,
        //    automatically assign the item to that location!
        if ((this.showItemModal || this.webcamTarget === "location_field") && lookup.match_type === "location") {
          this.assignScannedLocationToItemForm(lookup);
          this.notify(`Assigned item to location: ${lookup.full_path}`);
          await this.closeWebcamScanner();
          return;
        }

        // 2. Scan Storage Bin QR target (non-location code error)
        if (this.webcamTarget === "location_field") {
          this.webcamError = "Scanned code is not a Storage Location QR label.";
          return;
        }

        // 3. Scan directly into Item No. / MPN field in open Add/Edit dialog
        if (this.webcamTarget === "sku_field") {
          if (lookup.parsed_distributor) {
            this.applyDistributorAutofill(lookup.parsed_distributor);
            this.notify(`Auto-filled ${lookup.parsed_distributor.distributor} part: ${lookup.parsed_distributor.sku_mpn}`);
          } else {
            this.itemForm.sku_mpn = code;
            this.notify(`Scanned code into MPN: ${code}`);
          }
          await this.closeWebcamScanner();
          return;
        }

        // 3. Scan Part directly into active Project / Order BOM
        if (this.webcamTarget === "project_bom" && this.webcamBomContext.projectId) {
          if (lookup.match_type === "item" && lookup.item) {
            await this.addProjectItem(
              this.webcamBomContext.projectId,
              lookup.item.id,
              this.webcamBomContext.qty,
              this.webcamBomContext.notes || "Scanned via webcam"
            );
            await this.closeWebcamScanner();
          } else {
            this.webcamError = `No single matching item found for "${code}".`;
          }
          return;
        }

        // 4. General Lookup Mode
        if (lookup.match_type === "location") {
          this.webcamResult = null;
          await this.closeWebcamScanner();
          await this.openLocationView(lookup.id);
          this.notify(`Opened location: ${lookup.full_path} (${lookup.item_count} item(s))`);
          return;
        }

        this.webcamResult = lookup;
        if (lookup.match_type === "item" && lookup.item) {
          this.notify(`Matched: ${lookup.item.name}`);
          await this.openItemDetail(lookup.item);
        } else if (lookup.match_type === "none") {
          this.notify("Unmatched barcode — ready to create new item");
        }
      } catch (e) {
        this.webcamError = e.message;
      }
    },

    async quickAdjustWebcamItem(delta) {
      if (!this.webcamResult || !this.webcamResult.item) return;
      await this.quickAdjust(this.webcamResult.item, delta);
      const refreshed = await this.api(`/api/items/${this.webcamResult.item.id}`);
      this.webcamResult.item = refreshed;
    },

    async openScannedItemInMaster(item) {
      this.activeTab = "inventory";
      await this.openItemDetail(item);
      await this.closeWebcamScanner();
    },

    async createArticleWithWebcamCode(code) {
      const dist = this.webcamResult ? this.webcamResult.parsed_distributor : null;
      await this.closeWebcamScanner();
      this.openItemForm();
      if (dist) {
        this.applyDistributorAutofill(dist);
      } else {
        this.itemForm.sku_mpn = code;
      }
    },
  };
}
