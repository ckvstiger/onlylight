/* ==========================================================================
   一盞照明公司 OneLight Lighting — Dual-Mode Frontend Engine
   Supports:
   1. GitHub Pages (*.github.io) / Static Hosting (100% client-side localStorage)
   2. Local Python Server (./api/* SQLite backend) — auto-detected cleanly
   ========================================================================== */

const OneLight = (() => {
  const ADMIN_USERNAME = "kmtiger";
  const ADMIN_DISPLAY_NAME = "翁戰虎（業務負責人）";
  const ADMIN_HASH = "a49d3160908a6fcbc656c7890d684945810d0693c01a2526e4fd0a797b61465a";

  const VALID_STATUSES = ["待處理", "已派工", "處理中", "已完工", "已結案"];
  const PRODUCT_MODELS = [
    "艾迪森 2尺×2尺 輕鋼架節能平板燈 36W（標準款）",
    "艾迪森 2尺×2尺 輕鋼架護眼平板燈 40W（低眩光 UGR<19）",
    "艾迪森 1尺×4尺 輕鋼架節能平板燈 36W（長型款）",
    "艾迪森 節能平板燈專用驅動電源（變壓器）",
    "其他照明燈具 / 不確定型號",
  ];
  const ISSUE_TYPES = [
    "燈具不亮 / 無法啟動",
    "燈光閃爍 / 頻閃異常",
    "亮度明顯衰退 / 局部暗區",
    "驅動電源異常 / 異音",
    "輕鋼架固定 / 安裝結構調整",
    "其他異常問題",
  ];

  const LS_KEYS = {
    REPAIRS: "onelight_repairs_v2",
    ADMIN_SESSION: "onelight_admin_session_v2",
    CLIENT_SESSION: "onelight_client_session_v2",
  };

  let modePromise = null;
  let resolvedMode = null; // "backend" | "static"

  /* ---------------- Pure-JS SHA-256 (works on HTTPS, HTTP, and file://) ---------------- */
  function sha256Hex(asciiStr) {
    const bytes = new TextEncoder().encode(asciiStr);
    const k = [
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];
    const h = [
      0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
      0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];

    const bitLen = bytes.length * 8;
    const totalLen = Math.ceil((bytes.length + 9) / 64) * 64;
    const buf = new Uint8Array(totalLen);
    buf.set(bytes);
    buf[bytes.length] = 0x80;
    const view = new DataView(buf.buffer);
    view.setUint32(totalLen - 8, Math.floor(bitLen / 0x100000000), false);
    view.setUint32(totalLen - 4, bitLen >>> 0, false);

    const w = new Uint32Array(64);
    const rrot = (x, n) => (x >>> n) | (x << (32 - n));

    for (let i = 0; i < totalLen; i += 64) {
      for (let j = 0; j < 16; j++) w[j] = view.getUint32(i + j * 4, false);
      for (let j = 16; j < 64; j++) {
        const s0 = rrot(w[j - 15], 7) ^ rrot(w[j - 15], 18) ^ (w[j - 15] >>> 3);
        const s1 = rrot(w[j - 2], 17) ^ rrot(w[j - 2], 19) ^ (w[j - 2] >>> 10);
        w[j] = (w[j - 16] + s0 + w[j - 7] + s1) >>> 0;
      }

      let [a, b, c, d, e, f, g, hh] = h;
      for (let j = 0; j < 64; j++) {
        const S1 = rrot(e, 6) ^ rrot(e, 11) ^ rrot(e, 25);
        const ch = (e & f) ^ (~e & g);
        const t1 = (hh + S1 + ch + k[j] + w[j]) >>> 0;
        const S0 = rrot(a, 2) ^ rrot(a, 13) ^ rrot(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) >>> 0;
        hh = g;
        g = f;
        f = e;
        e = (d + t1) >>> 0;
        d = c;
        c = b;
        b = a;
        a = (t1 + t2) >>> 0;
      }
      h[0] = (h[0] + a) >>> 0;
      h[1] = (h[1] + b) >>> 0;
      h[2] = (h[2] + c) >>> 0;
      h[3] = (h[3] + d) >>> 0;
      h[4] = (h[4] + e) >>> 0;
      h[5] = (h[5] + f) >>> 0;
      h[6] = (h[6] + g) >>> 0;
      h[7] = (h[7] + hh) >>> 0;
    }
    return h.map((v) => v.toString(16).padStart(8, "0")).join("");
  }

  /* ---------------- Date & Format Helpers ---------------- */
  function pad2(n) {
    return String(n).padStart(2, "0");
  }
  function formatLocalTs(dt = new Date()) {
    return (
      `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())} ` +
      `${pad2(dt.getHours())}:${pad2(dt.getMinutes())}:${pad2(dt.getSeconds())}`
    );
  }
  function getClientsList() {
    return Array.isArray(window.ONELIGHT_CLIENTS) ? window.ONELIGHT_CLIENTS : [];
  }

  /* ---------------- Static Mode Store (GitHub Pages Compatible) ---------------- */
  function seedStaticRepairs() {
    const clients = getClientsList();
    const samples = [
      {
        client_code: "C1381",
        install_location: "門市一樓調劑區上方",
        product_model: PRODUCT_MODELS[0],
        quantity: 2,
        issue_type: ISSUE_TYPES[1],
        description: "櫃檯旁兩盞平板燈開機約 10 分鐘後會微幅閃爍，希望安排平日下午檢修。",
        preferred_time: "平日下午 14:00 - 17:00",
        status: "已派工",
        scheduled_date: "2027-01-04 14:30",
        admin_note: "已備妥艾迪森原廠驅動電源與平板燈組，翁戰虎將於 1/4 下午 14:30 到場檢測更換。",
        days_ago: 1,
      },
      {
        client_code: "C0032",
        install_location: "8樓總部辦公區會議室 B",
        product_model: PRODUCT_MODELS[1],
        quantity: 1,
        issue_type: ISSUE_TYPES[0],
        description: "會議室靠窗側一盞燈具完全無反應，已確認開關迴路正常。",
        preferred_time: "平日上午 10:00 - 12:00",
        status: "待處理",
        scheduled_date: "",
        admin_note: "",
        days_ago: 0,
      },
      {
        client_code: "C1438",
        install_location: "2樓數學教室中央排",
        product_model: PRODUCT_MODELS[1],
        quantity: 3,
        issue_type: ISSUE_TYPES[3],
        description: "上課安靜時可聽到天花板驅動器有些微高頻聲，請於白天空堂時間協助檢查。",
        preferred_time: "平日上午 09:30 - 13:00（學生到班前）",
        status: "處理中",
        scheduled_date: "2026-12-31 10:00",
        admin_note: "現場確認為 2 顆舊批次電源共振，已完成更換並持續測試穩定度。",
        days_ago: 2,
      },
      {
        client_code: "C383",
        install_location: "一樓大班教室遊戲區",
        product_model: PRODUCT_MODELS[0],
        quantity: 2,
        issue_type: ISSUE_TYPES[2],
        description: "靠近走廊的兩盞平板燈明顯偏暗，色溫也與其他燈具略有差異。",
        preferred_time: "週六上午 09:00 - 11:30",
        status: "已完工",
        scheduled_date: "2026-12-26 09:30",
        admin_note: "已更換 2 組全新 4000K 自然光節能平板燈並完成照度檢測，全區亮度均勻正常。",
        days_ago: 5,
      },
      {
        client_code: "C784",
        install_location: "B1 梯廳及管理室入口",
        product_model: PRODUCT_MODELS[2],
        quantity: 4,
        issue_type: ISSUE_TYPES[0],
        description: "B1 梯廳長時間點亮之 4 盞平板燈故障，請協助保固內換新並提供完工單。",
        preferred_time: "平日 09:00 - 17:00 皆可聯繫管理室",
        status: "已結案",
        scheduled_date: "2026-12-20 15:00",
        admin_note: "已於 12/20 完工並由管委會張幹事簽收確認，列入年度保固追蹤。",
        days_ago: 10,
      },
    ];

    const now = Date.now();
    const list = [];
    samples.forEach((item, idx) => {
      const client = clients.find((c) => c.client_code.toUpperCase() === item.client_code.toUpperCase());
      if (!client) return;
      const createdDt = new Date(now - (item.days_ago * 86400 + (idx + 1) * 3600) * 1000);
      const updatedDt = new Date(createdDt.getTime() + 3 * 3600 * 1000);
      const ymd = `${createdDt.getFullYear()}${pad2(createdDt.getMonth() + 1)}${pad2(createdDt.getDate())}`;
      const id = idx + 1;
      const createdStr = formatLocalTs(createdDt);
      const updatedStr = formatLocalTs(updatedDt);
      const logs = [
        {
          id: id * 10 + 1,
          repair_id: id,
          actor_role: "client",
          actor_name: `${client.name}（${client.contact_name || "客戶端"}）`,
          status_from: "",
          status_to: "待處理",
          note: "客戶線上送出報修申請。",
          created_at: createdStr,
        },
      ];
      if (item.status !== "待處理") {
        logs.unshift({
          id: id * 10 + 2,
          repair_id: id,
          actor_role: "admin",
          actor_name: ADMIN_DISPLAY_NAME,
          status_from: "待處理",
          status_to: item.status,
          note: item.admin_note || `狀態更新為「${item.status}」。`,
          created_at: updatedStr,
        });
      }
      list.push({
        id,
        ticket_no: `OL-${ymd}-${String(idx + 1).padStart(3, "0")}`,
        client_id: client.id,
        client_code: client.client_code,
        contact_name: client.contact_name || "現場聯絡人",
        contact_phone: client.phone || "未填寫",
        install_location: item.install_location,
        product_model: item.product_model,
        quantity: item.quantity,
        issue_type: item.issue_type,
        description: item.description,
        preferred_time: item.preferred_time,
        status: item.status,
        scheduled_date: item.scheduled_date,
        admin_note: item.admin_note,
        created_at: createdStr,
        updated_at: updatedStr,
        logs,
      });
    });
    return list;
  }

  function loadStaticRepairs() {
    try {
      const raw = localStorage.getItem(LS_KEYS.REPAIRS);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) return parsed;
      }
    } catch {
      // fallback to seed
    }
    const seeded = seedStaticRepairs();
    saveStaticRepairs(seeded);
    return seeded;
  }

  function saveStaticRepairs(repairs) {
    localStorage.setItem(LS_KEYS.REPAIRS, JSON.stringify(repairs));
  }

  function hydrateRepair(r) {
    const client = getClientsList().find((c) => c.id === r.client_id);
    return {
      ...r,
      client_name: client ? client.name : r.client_code,
      client_district: client ? client.district : "",
      client_address: client ? client.address : "",
      client_tax_id: client ? client.tax_id : "",
    };
  }

  function getStaticSession(key) {
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return null;
      const obj = JSON.parse(raw);
      if (obj && obj.expires_at && Date.now() < obj.expires_at) return obj;
      localStorage.removeItem(key);
      return null;
    } catch {
      return null;
    }
  }

  function setStaticSession(key, data) {
    const payload = { ...data, expires_at: Date.now() + 7 * 86400 * 1000 };
    localStorage.setItem(key, JSON.stringify(payload));
  }

  function makeApiError(message, status = 400, data = {}) {
    const err = new Error(message);
    err.status = status;
    err.data = data;
    return err;
  }

  function nextTicketNo(repairs) {
    const dt = new Date();
    const prefix = `OL-${dt.getFullYear()}${pad2(dt.getMonth() + 1)}${pad2(dt.getDate())}-`;
    let maxSeq = 0;
    repairs.forEach((r) => {
      if (String(r.ticket_no || "").startsWith(prefix)) {
        const n = parseInt(r.ticket_no.split("-").pop(), 10);
        if (!Number.isNaN(n) && n > maxSeq) maxSeq = n;
      }
    });
    return `${prefix}${String(maxSeq + 1).padStart(3, "0")}`;
  }

  function createStaticRepair(clientId, payload, actorRole) {
    const clients = getClientsList();
    const client = clients.find((c) => c.id === Number(clientId));
    if (!client) throw makeApiError("找不到指定客戶資料", 400);

    const contact_name = String(payload.contact_name || "").trim() || client.contact_name || "現場聯絡人";
    const contact_phone = String(payload.contact_phone || "").trim() || client.phone || "";
    const install_location = String(payload.install_location || "").trim();
    const product_model = String(payload.product_model || "").trim() || PRODUCT_MODELS[0];
    const issue_type = String(payload.issue_type || "").trim() || ISSUE_TYPES[0];
    const description = String(payload.description || "").trim();
    const preferred_time = String(payload.preferred_time || "").trim();
    const qtyNum = parseInt(payload.quantity, 10);
    const quantity = Number.isNaN(qtyNum) ? 1 : Math.max(1, Math.min(999, qtyNum));

    if (!contact_phone) throw makeApiError("請填寫聯絡電話", 400);
    if (!install_location) throw makeApiError("請填寫燈具安裝位置（例如：二樓辦公區、門口櫃檯上方）", 400);
    if (!description) throw makeApiError("請簡述燈具異常狀況", 400);

    const repairs = loadStaticRepairs();
    const nextId = repairs.reduce((m, r) => Math.max(m, r.id || 0), 0) + 1;
    const ts = formatLocalTs();
    const logActor = actorRole === "admin" ? ADMIN_DISPLAY_NAME : `${client.name}（${contact_name}）`;
    const logNote = actorRole === "admin" ? "管理員代客建立報修單。" : "客戶線上送出報修申請。";

    const record = {
      id: nextId,
      ticket_no: nextTicketNo(repairs),
      client_id: client.id,
      client_code: client.client_code,
      contact_name,
      contact_phone,
      install_location,
      product_model,
      quantity,
      issue_type,
      description,
      preferred_time,
      status: "待處理",
      scheduled_date: "",
      admin_note: "",
      created_at: ts,
      updated_at: ts,
      logs: [
        {
          id: Date.now(),
          repair_id: nextId,
          actor_role: actorRole,
          actor_name: logActor,
          status_from: "",
          status_to: "待處理",
          note: logNote,
          created_at: ts,
        },
      ],
    };

    repairs.unshift(record);
    saveStaticRepairs(repairs);
    return hydrateRepair(record);
  }

  async function handleStaticApi(rawUrl, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const body = typeof options.body === "string" ? JSON.parse(options.body || "{}") : options.body || {};
    const parsed = new URL(rawUrl, "https://onelight.local");
    const path = parsed.pathname.replace(/^.*\/api\//, "/api/");
    const qs = parsed.searchParams;
    const clients = getClientsList();

    // Public Summary
    if (method === "GET" && path === "/api/public/summary") {
      const counts = {};
      clients.forEach((c) => {
        counts[c.district] = (counts[c.district] || 0) + 1;
      });
      const districts = Object.entries(counts)
        .map(([district, count]) => ({ district, count }))
        .sort((a, b) => b.count - a.count);
      return {
        total_clients: clients.length,
        district_count: districts.length,
        districts,
        product_models: PRODUCT_MODELS,
        issue_types: ISSUE_TYPES,
      };
    }

    // Admin Auth
    if (method === "GET" && path === "/api/auth/admin/me") {
      const sess = getStaticSession(LS_KEYS.ADMIN_SESSION);
      if (!sess) return { authenticated: false };
      return { authenticated: true, username: sess.username, display_name: sess.display_name };
    }
    if (method === "POST" && path === "/api/auth/admin/login") {
      const u = String(body.username || "").trim();
      const p = String(body.password || "");
      const digest = sha256Hex(`onelight-v1:${u}:${p}`);
      if (u !== ADMIN_USERNAME || digest !== ADMIN_HASH) {
        throw makeApiError("管理帳號或密碼錯誤", 401);
      }
      setStaticSession(LS_KEYS.ADMIN_SESSION, {
        username: ADMIN_USERNAME,
        display_name: ADMIN_DISPLAY_NAME,
      });
      return { ok: true, username: ADMIN_USERNAME, display_name: ADMIN_DISPLAY_NAME };
    }
    if (method === "POST" && path === "/api/auth/admin/logout") {
      localStorage.removeItem(LS_KEYS.ADMIN_SESSION);
      return { ok: true };
    }

    // Client Auth
    if (method === "GET" && path === "/api/auth/client/me") {
      const sess = getStaticSession(LS_KEYS.CLIENT_SESSION);
      if (!sess) return { authenticated: false };
      const client = clients.find((c) => c.id === sess.client_id);
      if (!client) return { authenticated: false };
      return { authenticated: true, client };
    }
    if (method === "POST" && path === "/api/auth/client/login") {
      const u = String(body.username || "").trim();
      const p = String(body.password || "").trim();
      if (!u || !p || u.toUpperCase() !== p.toUpperCase()) {
        throw makeApiError("帳號或密碼錯誤。客戶帳號與密碼皆為您的「客戶編號」（例如 C1381）。", 401);
      }
      const matches = clients.filter((c) => c.client_code.toUpperCase() === u.toUpperCase());
      if (!matches.length) {
        throw makeApiError("查無此客戶編號，請確認後再試或聯繫業務窗口翁戰虎。", 401);
      }
      let target = matches[0];
      if (matches.length > 1) {
        if (body.client_id === undefined || body.client_id === null) {
          return {
            ok: false,
            needs_selection: true,
            companies: matches.map((m) => ({
              id: m.id,
              client_code: m.client_code,
              name: m.name,
              district: m.district,
              address: m.address,
            })),
          };
        }
        target = matches.find((m) => m.id === Number(body.client_id));
        if (!target) throw makeApiError("請選擇正確的公司名稱。", 401);
      }
      setStaticSession(LS_KEYS.CLIENT_SESSION, {
        client_id: target.id,
        client_code: target.client_code,
      });
      return { ok: true, client: target };
    }
    if (method === "POST" && path === "/api/auth/client/logout") {
      localStorage.removeItem(LS_KEYS.CLIENT_SESSION);
      return { ok: true };
    }

    // Client Repairs (STRICTLY ISOLATED by authenticated client_id)
    if (path === "/api/client/repairs") {
      const sess = getStaticSession(LS_KEYS.CLIENT_SESSION);
      if (!sess) throw makeApiError("請先登入客戶報修系統", 401);

      if (method === "GET") {
        const repairs = loadStaticRepairs()
          .filter((r) => r.client_id === sess.client_id)
          .sort((a, b) => (b.created_at || "").localeCompare(a.created_at || "") || b.id - a.id)
          .map(hydrateRepair);
        const byStatus = Object.fromEntries(VALID_STATUSES.map((s) => [s, 0]));
        repairs.forEach((r) => {
          byStatus[r.status] = (byStatus[r.status] || 0) + 1;
        });
        return {
          repairs,
          stats: {
            total: repairs.length,
            open: byStatus["待處理"] + byStatus["已派工"] + byStatus["處理中"],
            completed: byStatus["已完工"] + byStatus["已結案"],
            by_status: byStatus,
          },
        };
      }
      if (method === "POST") {
        const repair = createStaticRepair(sess.client_id, body, "client");
        return { ok: true, repair };
      }
    }

    // Admin Endpoints
    const adminSess = getStaticSession(LS_KEYS.ADMIN_SESSION);
    if (!adminSess) throw makeApiError("請先登入管理系統", 401);

    if (method === "GET" && path === "/api/admin/overview") {
      const repairs = loadStaticRepairs();
      const byStatus = Object.fromEntries(VALID_STATUSES.map((s) => [s, 0]));
      repairs.forEach((r) => {
        byStatus[r.status] = (byStatus[r.status] || 0) + 1;
      });
      const distMap = {};
      clients.forEach((c) => {
        if (!distMap[c.district]) distMap[c.district] = { district: c.district, client_count: 0, repair_count: 0 };
        distMap[c.district].client_count += 1;
      });
      repairs.forEach((r) => {
        const c = clients.find((item) => item.id === r.client_id);
        if (c && distMap[c.district]) distMap[c.district].repair_count += 1;
      });
      const districts = Object.values(distMap).sort((a, b) => b.client_count - a.client_count);
      return {
        total_clients: clients.length,
        total_repairs: repairs.length,
        pending: byStatus["待處理"],
        active: byStatus["已派工"] + byStatus["處理中"],
        completed: byStatus["已完工"] + byStatus["已結案"],
        by_status: byStatus,
        districts,
        valid_statuses: VALID_STATUSES,
        product_models: PRODUCT_MODELS,
        issue_types: ISSUE_TYPES,
      };
    }

    if (method === "GET" && path === "/api/admin/repairs") {
      const status = qs.get("status") || "";
      const district = qs.get("district") || "";
      const q = (qs.get("q") || "").trim().toLowerCase();
      const cidRaw = qs.get("client_id") || "";
      const cid = cidRaw && /^\d+$/.test(cidRaw) ? Number(cidRaw) : null;

      const orderMap = { 待處理: 1, 已派工: 2, 處理中: 3, 已完工: 4, 已結案: 5 };
      const list = loadStaticRepairs()
        .map(hydrateRepair)
        .filter((r) => {
          if (status && r.status !== status) return false;
          if (district && r.client_district !== district) return false;
          if (cid !== null && r.client_id !== cid) return false;
          if (q) {
            const hay = [
              r.ticket_no,
              r.client_code,
              r.client_name,
              r.contact_name,
              r.contact_phone,
              r.install_location,
              r.description,
            ]
              .join(" ")
              .toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        })
        .sort(
          (a, b) =>
            (orderMap[a.status] || 9) - (orderMap[b.status] || 9) ||
            (b.updated_at || "").localeCompare(a.updated_at || "") ||
            b.id - a.id
        );
      return { repairs: list };
    }

    if (method === "POST" && path === "/api/admin/repairs") {
      if (!body.client_id) throw makeApiError("請選擇報修客戶", 400);
      const repair = createStaticRepair(body.client_id, body, "admin");
      return { ok: true, repair };
    }

    const patchMatch = path.match(/^\/api\/admin\/repairs\/(\d+)$/);
    if (method === "PATCH" && patchMatch) {
      const rid = Number(patchMatch[1]);
      const repairs = loadStaticRepairs();
      const idx = repairs.findIndex((r) => r.id === rid);
      if (idx === -1) throw makeApiError("找不到該報修工單", 404);

      const existing = repairs[idx];
      const newStatus = String(body.status || existing.status).trim();
      if (!VALID_STATUSES.includes(newStatus)) throw makeApiError(`無效的報修狀態：${newStatus}`, 400);
      const scheduled_date = String(body.scheduled_date ?? existing.scheduled_date ?? "").trim();
      const admin_note = String(body.admin_note ?? existing.admin_note ?? "").trim();
      const ts = formatLocalTs();

      const statusChanged = newStatus !== existing.status;
      const noteChanged = admin_note !== (existing.admin_note || "");
      const schedChanged = scheduled_date !== (existing.scheduled_date || "");

      const logs = Array.isArray(existing.logs) ? [...existing.logs] : [];
      if (statusChanged || noteChanged || schedChanged) {
        const parts = [];
        if (statusChanged) parts.push(`狀態更新：${existing.status} → ${newStatus}`);
        if (schedChanged && scheduled_date) parts.push(`預約檢修時間：${scheduled_date}`);
        if (admin_note) parts.push(admin_note);
        logs.unshift({
          id: Date.now(),
          repair_id: rid,
          actor_role: "admin",
          actor_name: ADMIN_DISPLAY_NAME,
          status_from: existing.status,
          status_to: newStatus,
          note: parts.join("｜") || `更新工單狀態為「${newStatus}」`,
          created_at: ts,
        });
      }

      repairs[idx] = {
        ...existing,
        status: newStatus,
        scheduled_date,
        admin_note,
        updated_at: ts,
        logs,
      };
      saveStaticRepairs(repairs);
      return { ok: true, repair: hydrateRepair(repairs[idx]) };
    }

    if (method === "GET" && path === "/api/admin/clients") {
      const district = qs.get("district") || "";
      const q = (qs.get("q") || "").trim().toLowerCase();
      const repairs = loadStaticRepairs();
      const statsMap = {};
      repairs.forEach((r) => {
        if (!statsMap[r.client_id]) statsMap[r.client_id] = { total: 0, open: 0 };
        statsMap[r.client_id].total += 1;
        if (["待處理", "已派工", "處理中"].includes(r.status)) statsMap[r.client_id].open += 1;
      });
      const list = clients
        .filter((c) => {
          if (district && c.district !== district) return false;
          if (q) {
            const hay = [c.client_code, c.name, c.contact_name, c.phone, c.address, c.tax_id].join(" ").toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        })
        .map((c) => ({
          ...c,
          repair_count: (statsMap[c.id] && statsMap[c.id].total) || 0,
          open_repair_count: (statsMap[c.id] && statsMap[c.id].open) || 0,
        }))
        .sort(
          (a, b) =>
            b.open_repair_count - a.open_repair_count ||
            b.repair_count - a.repair_count ||
            a.district.localeCompare(b.district, "zh-Hant") ||
            a.client_code.localeCompare(b.client_code)
        );
      return { clients: list };
    }

    if (method === "POST" && path === "/api/admin/sync-excel") {
      throw makeApiError(
        "目前為 GitHub Pages 靜態模式，請於本機執行 python scripts/import_excel.py 後推送至 GitHub 即可更新名冊。",
        409
      );
    }

    throw makeApiError("API 路徑不存在", 404);
  }

  /* ---------------- Runtime Detection ---------------- */
  async function detectMode() {
    if (resolvedMode) return resolvedMode;
    if (modePromise) return modePromise;

    modePromise = (async () => {
      const host = window.location.hostname || "";
      const proto = window.location.protocol || "";
      if (proto === "file:" || host.endsWith(".github.io")) {
        resolvedMode = "static";
        return resolvedMode;
      }
      try {
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 900);
        const res = await fetch("./api/public/summary", {
          method: "GET",
          credentials: "same-origin",
          signal: ctrl.signal,
        });
        clearTimeout(timer);
        if (res.ok) {
          const data = await res.json();
          if (data && typeof data.total_clients === "number") {
            resolvedMode = "backend";
            return resolvedMode;
          }
        }
      } catch {
        // fallback to static mode
      }
      resolvedMode = "static";
      return resolvedMode;
    })();
    return modePromise;
  }

  async function api(url, options = {}) {
    const mode = await detectMode();
    const relUrl = url.startsWith("/") ? `.${url}` : url;
    if (mode === "static") {
      return handleStaticApi(relUrl, options);
    }
    const opts = {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    if (opts.body && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(relUrl, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw makeApiError(data.error || `請求失敗 (${res.status})`, res.status, data);
    }
    return data;
  }

  async function getMode() {
    return detectMode();
  }

  /* ---------------- Static Mode Backup / Restore for Admin ---------------- */
  function exportLocalBackup() {
    const repairs = loadStaticRepairs();
    const payload = {
      exported_at: formatLocalTs(),
      version: 2,
      repairs,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `onelight-repairs-backup-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(`已匯出 ${repairs.length} 筆報修工單備份`);
  }

  function importLocalBackup(jsonText) {
    const parsed = JSON.parse(jsonText);
    const list = Array.isArray(parsed) ? parsed : parsed.repairs;
    if (!Array.isArray(list)) throw new Error("備份檔格式不正確，需包含 repairs 陣列");
    saveStaticRepairs(list);
    return list.length;
  }

  /* ---------------- Shared UI Helpers ---------------- */
  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function statusBadge(status) {
    const safe = escapeHtml(status);
    return `<span class="badge badge-${safe}">${safe}</span>`;
  }

  function formatDateTime(ts) {
    if (!ts) return "—";
    return escapeHtml(String(ts).slice(0, 16));
  }

  let toastTimer = null;
  function showToast(message) {
    let el = document.getElementById("global-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "global-toast";
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
  }

  async function copyText(text, label = "內容") {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`已複製${label}：${text}`);
    } catch {
      const input = document.createElement("input");
      input.value = text;
      document.body.appendChild(input);
      input.select();
      document.execCommand("copy");
      input.remove();
      showToast(`已複製${label}：${text}`);
    }
  }

  return {
    api,
    getMode,
    exportLocalBackup,
    importLocalBackup,
    escapeHtml,
    statusBadge,
    formatDateTime,
    showToast,
    copyText,
  };
})();
