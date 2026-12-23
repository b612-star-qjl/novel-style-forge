/* StyleForge Studio — Interactive Client Logic (Zero-Dependency ES6) */

const state = {
  bootstrap: null,
  currentChapterNum: 1,
  currentChapter: null,
  leftTab: "outline",
  rightTab: "wiki",
  wikiFilter: "recalled", // recalled | characters | items | factions | locations
  selectedBranchOption: "",
  selectedScene: null,
  selectionRange: null, // { start, end, text }
  lastCheckResult: null,
  checkPlatform: "fanqie",
  namingResults: [],
  titleResults: [],
  showWikiAddForm: false,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2600);
}

async function apiGet(path) {
  const res = await fetch(path);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function apiPost(path, payload = {}) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function copyText(text, label = "已复制到剪贴板") {
  try {
    await navigator.clipboard.writeText(text);
    showToast(label);
  } catch {
    showToast("请手动全选复制上方文本框内容");
  }
}

/* --- Modal Helpers --- */
function openModal(title, htmlContent, onMount) {
  $("modal-title").textContent = title;
  $("modal-body").innerHTML = htmlContent;
  $("studio-modal").classList.remove("hidden");
  if (onMount) onMount($("modal-body"));
}

function closeModal() {
  $("studio-modal").classList.add("hidden");
}

function openPromptModal({ title, description, promptText, allowReplaceSelection = false, onImport = null, importLabel = "导入 Gemini 回复" }) {
  const replaceBlock = allowReplaceSelection
    ? `
      <div style="border-top:1px solid var(--border-hairline);padding-top:12px;">
        <label style="font-weight:600;font-size:12.5px;display:block;margin-bottom:6px;">将 Gemini 改写后的结果粘贴到此处，一键原地替换选中段落：</label>
        <textarea class="prompt-box" id="modal-paste-back" style="min-height:130px;font-family:var(--font-serif);font-size:14px;" placeholder="把 Gemini 网页版生成的改写段落粘到这里…"></textarea>
        <div style="display:flex;justify-content:flex-end;margin-top:8px;">
          <button class="btn btn-primary" id="btn-apply-replace" type="button">✓ 原地替换选中文本</button>
        </div>
      </div>`
    : "";

  const importBlock = onImport
    ? `
      <div style="border-top:1px solid var(--border-hairline);padding-top:12px;">
        <label style="font-weight:600;font-size:12.5px;display:block;margin-bottom:6px;">将 Gemini 网页版返回的 JSON / Markdown 粘贴到此处导入：</label>
        <textarea class="prompt-box" id="modal-import-input" style="min-height:150px;" placeholder="粘贴 Gemini 完整回复…"></textarea>
        <div style="display:flex;justify-content:flex-end;margin-top:8px;">
          <button class="btn btn-primary" id="btn-modal-import" type="button">${escapeHtml(importLabel)}</button>
        </div>
      </div>`
    : "";

  openModal(
    title,
    `
      <p style="margin:0;font-size:12.5px;color:var(--ink-secondary);">${escapeHtml(description)}</p>
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <strong style="font-size:12.5px;">可直接发送给 Gemini 网页版 / 专属 Gem 的提示词</strong>
        <button class="btn btn-sm btn-primary" id="btn-copy-prompt" type="button">一键复制 Prompt</button>
      </div>
      <textarea class="prompt-box" id="modal-prompt-text" readonly>${escapeHtml(promptText)}</textarea>
      ${replaceBlock}
      ${importBlock}
    `,
    () => {
      $("btn-copy-prompt").onclick = () => copyText(promptText, "✅ Prompt 已复制，直接粘贴进 Gemini 网页版即可");
      if (allowReplaceSelection) {
        $("btn-apply-replace").onclick = () => {
          const replacement = $("modal-paste-back").value;
          if (!replacement.trim()) {
            showToast("请先粘贴改写后的文本");
            return;
          }
          replaceSelectedManuscriptText(replacement.trim());
          closeModal();
        };
      }
      if (onImport) {
        $("btn-modal-import").onclick = async () => {
          const raw = $("modal-import-input").value;
          if (!raw.trim()) {
            showToast("请先粘贴 Gemini 回复");
            return;
          }
          try {
            await onImport(raw);
            closeModal();
          } catch (err) {
            showToast(`导入失败：${err.message}`);
          }
        };
      }
    }
  );
}

/* --- Bootstrap & Chapter Loading --- */
async function refreshBootstrap(keepChapter = true) {
  state.bootstrap = await apiGet("/api/bootstrap");
  renderTopbar();
  renderLeftPane();
  renderRightPane();

  if (!keepChapter) {
    const first = state.bootstrap.chapters[0]?.chapter_num || 1;
    await loadChapter(first);
  }
}

async function loadChapter(chNum) {
  state.currentChapterNum = chNum;
  state.selectedScene = null;
  $("scene-expander").classList.add("hidden");
  state.currentChapter = await apiGet(`/api/chapters/${chNum}`);

  $("chapter-title").value = state.currentChapter.title || `第${chNum}章`;
  $("manuscript-editor").value = state.currentChapter.text || "";
  state.selectedBranchOption = state.currentChapter.branch_set?.selected_option || "";

  updateLiveEditorStats();
  renderBranchArea();
  renderCastStrip();
  renderLeftPane();
  renderRightPane();
}

/* --- Topbar --- */
function renderTopbar() {
  const b = state.bootstrap;
  if (!b) return;
  $("book-title").textContent = b.status?.title || "StyleForge Studio";
  $("active-style-pill").textContent = b.style_pack
    ? `文风：${b.style_pack.style_name}`
    : "未加载文风资产包";

  const alerts = b.status?.alerts || [];
  const alertBtn = $("btn-top-alert");
  if (alerts.length > 0) {
    alertBtn.textContent = `🔔 ${alerts.length} 条防吃书待办（每4章审校/换对话）`;
    alertBtn.classList.remove("hidden");
  } else {
    alertBtn.classList.add("hidden");
  }

  const pendCount = (b.pending_updates || []).length;
  const badge = $("pending-badge");
  if (pendCount > 0) {
    badge.textContent = String(pendCount);
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
}

/* --- Left Pane: 3-Tier Outline Tree / Hooks / Timeline / Naming Toolbox --- */
function renderLeftPane() {
  const b = state.bootstrap;
  if (!b) return;
  const host = $("left-pane-body");

  document.querySelectorAll("[data-left-tab]").forEach((el) => {
    el.classList.toggle("active", el.dataset.leftTab === state.leftTab);
  });

  if (state.leftTab === "outline") {
    const tree = b.outline_tree || {};
    const plansByCh = {};
    (tree.chapter_plans || []).forEach((cp) => (plansByCh[cp.chapter_num] = cp));

    const volsHtml = (tree.volumes || [])
      .map(
        (v) => `
        <div class="vol-header">
          <span>第${v.volume_num}卷 · ${escapeHtml(v.title)}</span>
          <span style="font-size:11px;color:var(--ink-muted);">第${v.chapter_start}-${v.chapter_end}章</span>
        </div>
        <div class="vol-arc">${escapeHtml(v.arc_structure)}</div>`
      )
      .join("");

    const chHtml = (b.chapters || [])
      .map((ch) => {
        const isActive = ch.chapter_num === state.currentChapterNum;
        const plan = plansByCh[ch.chapter_num];
        let tag = "";
        if (ch.branch_status === "pending") {
          tag = `<span class="dot-tag dot-pending">待选分支</span>`;
        } else if (ch.branch_status === "locked") {
          tag = `<span class="dot-tag dot-locked">分支${escapeHtml(ch.selected_branch)}</span>`;
        }
        const scenesHtml =
          plan && plan.scenes?.length
            ? `<div class="scene-list">
                ${plan.scenes
                  .map(
                    (s) => `
                    <button class="scene-btn ${state.selectedScene?.scene_id === s.scene_id && isActive ? "selected" : ""}"
                      data-open-scene="${ch.chapter_num}:${escapeHtml(s.scene_id)}" type="button">
                      <span>${escapeHtml(s.scene_id)} ${escapeHtml(s.title)}</span>
                      <span style="font-size:10.5px;opacity:0.75;">${s.target_words}字</span>
                    </button>`
                  )
                  .join("")}
              </div>`
            : "";

        return `
          <div class="chapter-item">
            <button class="chapter-row ${isActive ? "active" : ""}" data-select-ch="${ch.chapter_num}" type="button">
              <span>第${ch.chapter_num}章 ${escapeHtml(ch.title.replace(/^第\d+章\s*/, ""))}</span>
              <span class="chapter-meta">${tag}<span>${ch.word_count}字</span></span>
            </button>
            ${scenesHtml}
          </div>`;
      })
      .join("");

    host.innerHTML = `
      <div class="tree-section">
        <div class="tree-label"><span>第一层 · 总纲与核心卖点</span></div>
        <div class="master-card">
          <div class="master-row"><strong>金手指：</strong>${escapeHtml(tree.golden_finger || "待设定")}</div>
          <div class="master-row"><strong>爽点循环：</strong>${escapeHtml(tree.dopamine_loop || "待设定")}</div>
          <div class="master-row"><strong>主线目标：</strong>${escapeHtml(tree.main_goal || "待设定")}</div>
        </div>
      </div>

      <div class="tree-section">
        <div class="tree-label"><span>第二层 · 分卷规划</span></div>
        ${volsHtml || '<div style="font-size:12px;color:var(--ink-muted);padding:4px;">暂无分卷规划</div>'}
      </div>

      <div class="tree-section">
        <div class="tree-label">
          <span>第三层 · 章节与场景细纲</span>
          <button class="btn btn-sm btn-ghost" id="btn-add-chapter" type="button">+ 新章</button>
        </div>
        ${chHtml}
        <button class="btn btn-sm" id="btn-gen-scenes" style="width:100%;justify-content:center;margin-top:8px;" type="button">
          拆解第 ${state.currentChapterNum} 章为 3~5 个 Scene
        </button>
      </div>
    `;

    host.querySelectorAll("[data-select-ch]").forEach((btn) => {
      btn.onclick = () => loadChapter(Number(btn.dataset.selectCh));
    });
    host.querySelectorAll("[data-open-scene]").forEach((btn) => {
      btn.onclick = async () => {
        const [chStr, sid] = btn.dataset.openScene.split(":");
        const chN = Number(chStr);
        if (chN !== state.currentChapterNum) await loadChapter(chN);
        const scene = plansByCh[chN]?.scenes?.find((s) => s.scene_id === sid);
        if (scene) openSceneExpander(scene);
      };
    });
    $("btn-add-chapter").onclick = async () => {
      const nextNum = Math.max(0, ...b.chapters.map((c) => c.chapter_num)) + 1;
      await apiPost(`/api/chapters/${nextNum}`, { title: `第${nextNum}章`, text: "" });
      await refreshBootstrap(true);
      await loadChapter(nextNum);
      showToast(`已新建第 ${nextNum} 章`);
    };
    $("btn-gen-scenes").onclick = () => {
      openModal(
        `拆解第 ${state.currentChapterNum} 章 Scene 细纲`,
        `
          <div class="mini-form">
            <label style="font-size:12px;font-weight:600;">本章要达成的核心目标</label>
            <textarea id="scene-goal-input" rows="3" placeholder="例如：主角在档案室发现暗账缺口，与副城主展开冷峻对质，并察觉门外有人盯梢"></textarea>
            <button class="btn btn-primary" id="btn-build-scene-prompt" type="button">生成拆解 Prompt</button>
          </div>
          <div id="scene-prompt-area"></div>
        `,
        () => {
          $("btn-build-scene-prompt").onclick = async () => {
            const goal = $("scene-goal-input").value.trim();
            if (!goal) return showToast("请输入本章目标");
            const res = await apiPost("/api/outline/scenes/prepare", { chapter_num: state.currentChapterNum, goal, scenes: 4 });
            openPromptModal({
              title: `第 ${state.currentChapterNum} 章场景拆解 Prompt`,
              description: "发给 Gemini 网页版获取 3~5 个 Scene JSON 后，粘贴到下方直接导入左侧大纲树：",
              promptText: res.prompt,
              importLabel: "导入场景细纲到大纲树",
              onImport: async (reply) => {
                await apiPost("/api/outline/scenes/import", { chapter_num: state.currentChapterNum, reply_text: reply });
                await refreshBootstrap(true);
                await loadChapter(state.currentChapterNum);
                showToast("✅ 场景细纲已导入左侧大纲树");
              },
            });
          };
        }
      );
    };
    return;
  }

  if (state.leftTab === "hooks") {
    const hooks = b.outline_tree?.hooks || [];
    const overdueSet = new Set(b.overdue_hook_ids || []);
    host.innerHTML = `
      <form class="mini-form" id="form-add-hook">
        <strong style="font-size:12.5px;">埋下新伏笔</strong>
        <input id="hook-summary" placeholder="伏笔内容摘要（如：暗红色印泥残痕）" required />
        <div style="display:flex;gap:6px;">
          <input id="hook-planted" type="number" min="1" value="${state.currentChapterNum}" placeholder="埋坑章" />
          <input id="hook-payoff" type="number" min="1" placeholder="计划回收章" />
        </div>
        <button class="btn btn-sm btn-primary" type="submit">+ 添加到伏笔板</button>
      </form>
      ${hooks
        .map((h) => {
          const isOver = overdueSet.has(h.hook_id);
          const badge =
            h.status === "paid_off"
              ? `<span class="tag tag-jade">第${h.paid_off_chapter}章已回收</span>`
              : isOver
              ? `<span class="tag tag-danger">逾期未填坑</span>`
              : `<span class="tag tag-amber">计划第${h.planned_payoff_chapter || "?"}章回收</span>`;
          return `
            <div class="wiki-card">
              <div class="wiki-card-head">
                <span style="font-weight:600;font-size:12px;">${escapeHtml(h.hook_id)} · 第${h.planted_chapter}章</span>
                ${badge}
              </div>
              <div class="wiki-kv">${escapeHtml(h.summary)}</div>
              ${
                h.status === "open"
                  ? `<button class="btn btn-sm" data-resolve-hook="${escapeHtml(h.hook_id)}" style="margin-top:6px;" type="button">✓ 标记在本章回收</button>`
                  : ""
              }
            </div>`;
        })
        .join("") || '<div style="font-size:12px;color:var(--ink-muted);">暂无伏笔记录</div>'}
    `;

    $("form-add-hook").onsubmit = async (e) => {
      e.preventDefault();
      await apiPost("/api/outline/hook/add", {
        planted_chapter: Number($("hook-planted").value || state.currentChapterNum),
        summary: $("hook-summary").value.trim(),
        planned_payoff_chapter: $("hook-payoff").value ? Number($("hook-payoff").value) : null,
      });
      await refreshBootstrap(true);
      showToast("✅ 已记录新伏笔");
    };
    host.querySelectorAll("[data-resolve-hook]").forEach((btn) => {
      btn.onclick = async () => {
        await apiPost("/api/outline/hook/resolve", {
          hook_id: btn.dataset.resolveHook,
          paid_off_chapter: state.currentChapterNum,
        });
        await refreshBootstrap(true);
        showToast("✅ 已标记伏笔回收");
      };
    });
    return;
  }

  if (state.leftTab === "timeline") {
    const timeline = b.outline_tree?.timeline || [];
    host.innerHTML = `
      <form class="mini-form" id="form-add-timeline">
        <strong style="font-size:12.5px;">双线时间轴登记</strong>
        <input id="tl-time" placeholder="剧情内时间（如：开篇第3天·子时）" required />
        <input id="tl-loc" placeholder="地点（如：第七工业区）" required />
        <input id="tl-event" placeholder="核心事件" required />
        <button class="btn btn-sm btn-primary" type="submit">+ 绑定至第 ${state.currentChapterNum} 章</button>
      </form>
      ${timeline
        .map(
          (t) => `
          <div class="wiki-card">
            <div class="wiki-card-head">
              <span class="tag tag-jade">第${t.chapter_num}章</span>
              <span style="font-size:11.5px;color:var(--ink-muted);">${escapeHtml(t.in_story_time)}</span>
            </div>
            <div class="wiki-kv"><strong>地点：</strong>${escapeHtml(t.location)}</div>
            <div class="wiki-kv">${escapeHtml(t.key_event)}</div>
          </div>`
        )
        .join("") || '<div style="font-size:12px;color:var(--ink-muted);">暂无时间轴节点</div>'}
    `;
    $("form-add-timeline").onsubmit = async (e) => {
      e.preventDefault();
      await apiPost("/api/outline/timeline/add", {
        chapter_num: state.currentChapterNum,
        in_story_time: $("tl-time").value.trim(),
        location: $("tl-loc").value.trim(),
        key_event: $("tl-event").value.trim(),
      });
      await refreshBootstrap(true);
      showToast("✅ 已更新双线时间轴");
    };
    return;
  }

  if (state.leftTab === "toolbox") {
    host.innerHTML = `
      <div class="mini-form">
        <strong style="font-size:12.5px;">灵感起名器（离线秒出，点击即复制）</strong>
        <div style="display:flex;gap:6px;">
          <select id="tb-cat">
            <option value="person">人名</option>
            <option value="faction">宗门/势力</option>
            <option value="skill">功法/招式</option>
            <option value="tiers">境界体系</option>
          </select>
          <select id="tb-style">
            <option value="xianxia">古风仙侠</option>
            <option value="historical">古代权谋</option>
            <option value="urban">现代都市</option>
            <option value="scifi">科幻末世</option>
          </select>
        </div>
        <button class="btn btn-sm btn-primary" id="btn-gen-names" type="button">🎲 批量生成 10 个</button>
        <div class="name-chips" id="name-results">
          ${state.namingResults.map((n) => `<button class="name-chip" data-copy-chip="${escapeHtml(n)}" type="button">${escapeHtml(n)}</button>`).join("")}
        </div>
      </div>

      <div class="mini-form">
        <strong style="font-size:12.5px;">吸睛章节标题党生成器</strong>
        <input id="tb-kw" placeholder="本章核心关键词（如：供暖暗账）" value="供暖暗账" />
        <input id="tb-cf" placeholder="核心冲突对象（如：能源局）" value="能源局" />
        <button class="btn btn-sm btn-primary" id="btn-gen-titles" type="button">🎯 生成 6 版标题备选</button>
        <div style="display:flex;flex-direction:column;gap:5px;margin-top:6px;">
          ${state.titleResults
            .map(
              (t) => `<button class="scene-btn" data-use-title="${escapeHtml(t)}" type="button">${escapeHtml(t)}</button>`
            )
            .join("")}
        </div>
      </div>
    `;

    $("btn-gen-names").onclick = async () => {
      const res = await apiPost("/api/toolbox/names", {
        category: $("tb-cat").value,
        style: $("tb-style").value,
        count: 10,
      });
      state.namingResults = res.items || [];
      renderLeftPane();
    };
    $("btn-gen-titles").onclick = async () => {
      const res = await apiPost("/api/toolbox/titles", {
        chapter_num: state.currentChapterNum,
        keyword: $("tb-kw").value.trim(),
        conflict: $("tb-cf").value.trim(),
      });
      state.titleResults = res.titles || [];
      renderLeftPane();
    };
    host.querySelectorAll("[data-copy-chip]").forEach((btn) => {
      btn.onclick = () => copyText(btn.dataset.copyChip, `已复制「${btn.dataset.copyChip}」`);
    });
    host.querySelectorAll("[data-use-title]").forEach((btn) => {
      btn.onclick = () => {
        $("chapter-title").value = btn.dataset.useTitle;
        showToast("已填入本章标题栏");
      };
    });
  }
}

/* --- Center Pane: Interactive Branch Picker + Scene Expander + Editor --- */
function renderBranchArea() {
  const bset = state.currentChapter?.branch_set;
  const ribbonText = $("branch-ribbon-text");
  const drawer = $("branch-drawer");
  const grid = $("branch-grid");
  const toggleBtn = $("btn-toggle-branches");

  if (!bset || !bset.branches?.length) {
    ribbonText.innerHTML = `<span class="tag">第 ${state.currentChapterNum} 章</span> <span>尚未生成写前候选分支（可点击右侧「生成3分支Prompt」推演 A/B/C 走向）</span>`;
    toggleBtn.textContent = "导入分支";
    grid.innerHTML = `<div style="grid-column:1/-1;font-size:12.5px;color:var(--ink-secondary);padding:8px 0;">暂无候选分支。点击右上角「生成3分支Prompt」发给 Gemini 后，再点击「导入 Gemini 分支 JSON」即可在此并排挑选！</div>`;
    return;
  }

  if (bset.selected_option) {
    const chosen = bset.branches.find((x) => x.option_id === bset.selected_option);
    ribbonText.innerHTML = `
      <span class="dot-tag dot-locked">已锁定分支 ${escapeHtml(bset.selected_option)}</span>
      <strong>${escapeHtml(chosen?.title || "自定义走向")}</strong>
    `;
    toggleBtn.textContent = drawer.classList.contains("hidden") ? "查看/切换分支" : "收起分支";
  } else {
    ribbonText.innerHTML = `
      <span class="dot-tag dot-pending">⏳ 写前待拍板</span>
      <span>第 ${state.currentChapterNum} 章有 <strong>${bset.branches.length} 条剧情分支</strong> 待你挑选走向</span>
    `;
    drawer.classList.remove("hidden");
    toggleBtn.textContent = "收起分支";
  }

  $("branch-drawer-title").textContent = `第 ${state.currentChapterNum} 章 · 写前故事分支挑选（选定后再动笔）`;
  $("branch-custom-input").value = bset.custom_adjustment || "";

  grid.innerHTML = bset.branches
    .map((br) => {
      const sel = (state.selectedBranchOption || bset.selected_option) === br.option_id;
      return `
        <article class="branch-card ${sel ? "selected" : ""}" data-pick-opt="${escapeHtml(br.option_id)}">
          <div class="branch-card-head">
            <span class="branch-letter">${escapeHtml(br.option_id)}</span>
            <div class="branch-title">${escapeHtml(br.title)}</div>
          </div>
          <div class="branch-detail"><strong>核心冲突：</strong>${escapeHtml(br.core_conflict)}</div>
          <div class="branch-detail"><strong>立场交锋：</strong>${escapeHtml(br.stance_collision)}</div>
          <ol class="branch-beats">
            ${(br.chapter_beats || []).map((bt) => `<li>${escapeHtml(bt)}</li>`).join("")}
          </ol>
          <div class="branch-foot">
            <div><strong>短期代价：</strong>${escapeHtml(br.short_term_cost)}</div>
            <div><strong>长线影响：</strong>${escapeHtml(br.long_term_ripple)}</div>
          </div>
        </article>`;
    })
    .join("");

  grid.querySelectorAll("[data-pick-opt]").forEach((card) => {
    card.onclick = () => {
      state.selectedBranchOption = card.dataset.pickOpt;
      grid.querySelectorAll(".branch-card").forEach((c) => c.classList.toggle("selected", c === card));
    };
  });
}

function openSceneExpander(scene) {
  state.selectedScene = scene;
  $("selected-scene-label").textContent = `[${scene.scene_id}] ${scene.title}（约 ${scene.target_words} 字）`;
  $("selected-scene-meta").textContent = `地点：${scene.location} | 出场：${scene.characters.join("、")} | 冲突：${scene.core_conflict}`;
  $("scene-expander").classList.remove("hidden");
  renderLeftPane();
}

function renderCastStrip() {
  const host = $("cast-strip");
  const db = state.bootstrap?.wiki_db;
  const recalledNames = state.currentChapter?.recalled?.matched_characters || [];
  const lockedCast = state.currentChapter?.branch_set?.locked_cast || [];
  const names = [...new Set([...lockedCast, ...recalledNames])];

  if (!names.length) {
    host.innerHTML = `<span>本章立场出场角色：</span><span style="color:var(--ink-muted);">在正文中提及 Wiki 角色名或锁定分支后自动激活立场卡</span>`;
    return;
  }

  const charMap = {};
  (db?.characters || []).forEach((c) => (charMap[c.name] = c));

  host.innerHTML =
    `<span>本章已激活立场卡：</span>` +
    names
      .map((nm) => {
        const c = charMap[nm];
        const injured = c && c.injuries?.length;
        const tip = c ? `立场：${c.current_stance} | 腔调：${c.speech_style}` : "";
        return `<span class="cast-chip ${injured ? "injured" : ""}" title="${escapeHtml(tip)}">${escapeHtml(nm)}${
          injured ? ` (${escapeHtml(c.injuries[0])})` : ""
        }</span>`;
      })
      .join("");
}

function updateLiveEditorStats() {
  const text = $("manuscript-editor").value;
  const cjk = (text.match(/[\u4e00-\u9fff]/g) || []).length;
  const paras = text
    .split("\n")
    .map((p) => p.trim())
    .filter(Boolean);
  const avgPara = paras.length ? Math.round(cjk / paras.length) : 0;
  const dialMatches = text.match(/“[^”\n]*”|「[^」\n]*」|"[^"\n]*"/g) || [];
  const dialCjk = dialMatches.reduce((acc, s) => acc + (s.match(/[\u4e00-\u9fff]/g) || []).length, 0);
  const dialPct = cjk ? Math.round((dialCjk / cjk) * 100) : 0;

  $("stat-words").textContent = `纯汉字：${cjk.toLocaleString()}`;
  $("stat-para").textContent = `段均：${avgPara} 字${avgPara > 120 ? " (偏长)" : ""}`;
  $("stat-dialogue").textContent = `对话占比：${dialPct}%`;
}

/* --- Floating Selection Shortcut Toolbar (划词浮动栏) --- */
function hideSelectionPopover() {
  $("selection-popover").classList.add("hidden");
}

function handleManuscriptSelection(ev) {
  const ta = $("manuscript-editor");
  const start = ta.selectionStart;
  const end = ta.selectionEnd;
  const selected = ta.value.slice(start, end).trim();

  if (selected.length < 4) {
    state.selectionRange = null;
    hideSelectionPopover();
    return;
  }

  state.selectionRange = { start, end, text: selected };
  const pop = $("selection-popover");
  pop.classList.remove("hidden");

  const rect = ta.getBoundingClientRect();
  const x = ev && ev.clientX ? ev.clientX : rect.left + rect.width / 2;
  const y = ev && ev.clientY ? ev.clientY - 48 : rect.top + 40;
  const clampedLeft = Math.max(12, Math.min(window.innerWidth - 390, x - 170));
  const clampedTop = Math.max(60, Math.min(window.innerHeight - 60, y));
  pop.style.left = `${clampedLeft}px`;
  pop.style.top = `${clampedTop}px`;
}

function replaceSelectedManuscriptText(newText) {
  const ta = $("manuscript-editor");
  if (!state.selectionRange) return;
  const { start, end } = state.selectionRange;
  ta.value = ta.value.slice(0, start) + newText + ta.value.slice(end);
  state.selectionRange = null;
  hideSelectionPopover();
  updateLiveEditorStats();
  showToast("✅ 已原地替换为改写后的段落");
}

async function triggerSelectionShortcut(action) {
  if (!state.selectionRange) return;
  const emotion = $("pop-emotion").value;
  const styleHint = state.bootstrap?.style_pack ? `保持「${state.bootstrap.style_pack.style_name}」的句法与节奏` : "";
  const res = await apiPost("/api/edit/shortcut", {
    action,
    text: state.selectionRange.text,
    words: 500,
    emotion,
    style_hint: styleHint,
  });
  const titleMap = {
    expand: "划词扩写 / 注水（500字高画面感）",
    "de-ai": "划词去 AI 味 / 网文口语润色",
    amplify: `划词情绪放大（${$("pop-emotion").selectedOptions[0].text}）`,
  };
  openPromptModal({
    title: titleMap[action] || "划词快捷指令",
    description: "复制下方 Prompt 发给 Gemini 网页版，再把改写结果粘贴回下方即可原地替换选区！",
    promptText: res.prompt,
    allowReplaceSelection: true,
  });
}

/* --- Right Pane: Wiki Cards / Pending State Confirmations / Live Quality Gate --- */
function renderRightPane() {
  const b = state.bootstrap;
  if (!b) return;
  const host = $("right-pane-body");

  document.querySelectorAll("[data-right-tab]").forEach((el) => {
    el.classList.toggle("active", el.dataset.rightTab === state.rightTab);
  });

  if (state.rightTab === "wiki") {
    const db = b.wiki_db || {};
    const recalled = state.currentChapter?.recalled || {};
    const f = state.wikiFilter;

    const pills = [
      ["recalled", `按需召回 (${(recalled.matched_characters || []).length + (recalled.matched_items || []).length + (recalled.matched_locations || []).length})`],
      ["characters", `角色 (${(db.characters || []).length})`],
      ["items", `道具 (${(db.items || []).length})`],
      ["factions", `势力 (${(db.factions || []).length})`],
      ["locations", `地理耗时 (${(db.locations || []).length})`],
    ];

    let cardsHtml = "";
    const renderCharCard = (c) => `
      <div class="wiki-card">
        <div class="wiki-card-head">
          <span class="wiki-card-name">${escapeHtml(c.name)}${c.aliases?.length ? ` <small style="font-weight:400;color:var(--ink-muted);">(${escapeHtml(c.aliases.join("/"))})</small>` : ""}</span>
          <span class="tag ${c.life_status === "死亡" || c.injuries?.length ? "tag-danger" : "tag-jade"}">${escapeHtml(c.life_status)}${c.power_tier ? ` · ${escapeHtml(c.power_tier)}` : ""}</span>
        </div>
        ${c.injuries?.length ? `<div class="wiki-kv"><span class="tag tag-danger">伤势：${escapeHtml(c.injuries.join("、"))}</span></div>` : ""}
        <div class="wiki-kv"><strong>立场：</strong>${escapeHtml(c.current_stance || "未设定")}</div>
        <div class="wiki-kv"><strong>腔调/口头禅：</strong>${escapeHtml(c.speech_style || "")} ${c.catchphrases?.length ? `「${escapeHtml(c.catchphrases.join(" / "))}」` : ""}</div>
        <div class="wiki-kv"><strong>位置：</strong>${escapeHtml(c.current_location || "未知")} | <strong>动机：</strong>${escapeHtml(c.core_desire || "")}</div>
        ${c.blindspots?.length ? `<div class="blindspot-box"><strong>⚠ 认知盲区（对话严禁说漏嘴）：</strong>${escapeHtml(c.blindspots.join("；"))}</div>` : ""}
      </div>`;

    const renderItemCard = (it) => `
      <div class="wiki-card">
        <div class="wiki-card-head">
          <span class="wiki-card-name">${escapeHtml(it.name)}</span>
          <span class="tag ${it.quantity <= 0 || it.durability_status === "已消耗" ? "tag-danger" : "tag-jade"}">${escapeHtml(it.durability_status)} ×${it.quantity}</span>
        </div>
        <div class="wiki-kv"><strong>归属：</strong>${escapeHtml(it.owner || "无主")} | <strong>效果：</strong>${escapeHtml(it.effect)}</div>
        <div class="wiki-kv"><strong>代价：</strong>${escapeHtml(it.cost || "无")}</div>
      </div>`;

    const renderLocationCard = (loc) => {
      const tr = Object.entries(loc.travel_times_hours || {})
        .map(([k, v]) => `→ ${k} 约 ${v} 小时`)
        .join("；");
      return `
        <div class="wiki-card">
          <div class="wiki-card-head">
            <span class="wiki-card-name">${escapeHtml(loc.name)}</span>
            <span class="tag">${escapeHtml(loc.region || "区域")}</span>
          </div>
          <div class="wiki-kv">${escapeHtml(loc.description || "")}</div>
          <div class="wiki-kv"><strong>移动耗时（防闪现）：</strong>${escapeHtml(tr || "未标注")}</div>
        </div>`;
    };

    if (f === "recalled") {
      const mc = new Set(recalled.matched_characters || []);
      const mi = new Set(recalled.matched_items || []);
      const ml = new Set(recalled.matched_locations || []);
      cardsHtml += (db.characters || []).filter((c) => mc.has(c.name)).map(renderCharCard).join("");
      cardsHtml += (db.items || []).filter((i) => mi.has(i.name)).map(renderItemCard).join("");
      cardsHtml += (db.locations || []).filter((l) => ml.has(l.name)).map(renderLocationCard).join("");
      if (!cardsHtml) {
        cardsHtml = `<div class="wiki-card" style="color:var(--ink-secondary);">当前正文尚未提及任何 Wiki 词条。点击上方「角色 / 道具 / 地理耗时」查看全部设定库，或在正文输入角色/地名后保存自动召回。</div>`;
      }
    } else if (f === "characters") {
      cardsHtml = (db.characters || []).map(renderCharCard).join("");
    } else if (f === "items") {
      cardsHtml = (db.items || []).map(renderItemCard).join("");
    } else if (f === "factions") {
      cardsHtml = (db.factions || [])
        .map(
          (fa) => `
          <div class="wiki-card">
            <div class="wiki-card-head">
              <span class="wiki-card-name">${escapeHtml(fa.name)}</span>
              <span class="tag">${escapeHtml(fa.alignment)}</span>
            </div>
            <div class="wiki-kv"><strong>首领：</strong>${escapeHtml(fa.leader)} | <strong>驻地：</strong>${escapeHtml(fa.headquarters)}</div>
            <div class="wiki-kv"><strong>资源：</strong>${escapeHtml(fa.resources)}</div>
          </div>`
        )
        .join("");
    } else if (f === "locations") {
      cardsHtml = (db.locations || []).map(renderLocationCard).join("");
    }

    const addFormHtml = state.showWikiAddForm
      ? `
        <form class="mini-form" id="form-add-wiki-char">
          <strong style="font-size:12.5px;">新增 / 更新角色 Wiki 卡</strong>
          <input id="wc-name" placeholder="角色姓名（必填）" required />
          <input id="wc-tier" placeholder="当前境界 / 职级" />
          <input id="wc-stance" placeholder="核心立场（驱动对话）" />
          <input id="wc-speech" placeholder="说话腔调 / 口头禅" />
          <input id="wc-injuries" placeholder="当前伤势（逗号分隔，如：右手骨折）" />
          <input id="wc-blind" placeholder="认知盲区（逗号分隔，对话防说漏嘴）" />
          <div style="display:flex;gap:6px;">
            <button class="btn btn-sm btn-primary" type="submit">保存角色卡</button>
            <button class="btn btn-sm btn-ghost" id="btn-cancel-wiki-form" type="button">取消</button>
          </div>
        </form>`
      : "";

    host.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <span style="font-size:11.5px;color:var(--ink-muted);">防吃书结构化设定底座</span>
        <button class="btn btn-sm" id="btn-toggle-wiki-add" type="button">+ 新增角色卡</button>
      </div>
      ${addFormHtml}
      <div class="filter-pills">
        ${pills.map(([k, lbl]) => `<button class="filter-pill ${f === k ? "active" : ""}" data-wiki-filter="${k}" type="button">${lbl}</button>`).join("")}
      </div>
      ${cardsHtml}
    `;

    host.querySelectorAll("[data-wiki-filter]").forEach((btn) => {
      btn.onclick = () => {
        state.wikiFilter = btn.dataset.wikiFilter;
        renderRightPane();
      };
    });
    $("btn-toggle-wiki-add").onclick = () => {
      state.showWikiAddForm = !state.showWikiAddForm;
      renderRightPane();
    };
    if (state.showWikiAddForm) {
      $("btn-cancel-wiki-form").onclick = () => {
        state.showWikiAddForm = false;
        renderRightPane();
      };
      $("form-add-wiki-char").onsubmit = async (e) => {
        e.preventDefault();
        await apiPost("/api/wiki/character", {
          name: $("wc-name").value.trim(),
          power_tier: $("wc-tier").value.trim(),
          current_stance: $("wc-stance").value.trim(),
          speech_style: $("wc-speech").value.trim(),
          injuries: $("wc-injuries").value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
          blindspots: $("wc-blind").value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
        });
        state.showWikiAddForm = false;
        await refreshBootstrap(true);
        showToast("✅ 已写入 Wiki 设定库");
      };
    }
    return;
  }

  if (state.rightTab === "pending") {
    const list = b.pending_updates || [];
    host.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:6px;">
        <span style="font-size:12px;color:var(--ink-secondary);">每章动态状态变更待确认</span>
        ${list.length ? `<button class="btn btn-sm btn-primary" id="btn-confirm-all" type="button">一键全部确认</button>` : ""}
      </div>
      <button class="btn btn-sm" id="btn-import-state-diff" style="width:100%;justify-content:center;margin-bottom:10px;" type="button">
        导入 Gemini 状态变更 JSON
      </button>
      ${
        list.length
          ? list
              .map(
                (item) => `
              <div class="wiki-card">
                <div class="wiki-card-head">
                  <span style="font-weight:600;">${escapeHtml(item.target)}</span>
                  <span class="tag tag-amber">第${item.chapter_num}章 · ${escapeHtml(item.change_type)}</span>
                </div>
                <div class="wiki-kv">${escapeHtml(item.summary)}</div>
                <div style="display:flex;gap:6px;margin-top:8px;">
                  <button class="btn btn-sm btn-jade" data-accept-id="${escapeHtml(item.change_id)}" type="button">✓ 确认写入设定库</button>
                  <button class="btn btn-sm btn-ghost" data-reject-id="${escapeHtml(item.change_id)}" type="button">✕ 忽略</button>
                </div>
              </div>`
              )
              .join("")
          : `<div class="wiki-card" style="color:var(--ink-secondary);">✅ 当前没有待确认的动态状态变更。写完章节点击「保存并提取状态变更」即可生成待确认卡片。</div>`
      }
    `;

    const confirmAllBtn = $("btn-confirm-all");
    if (confirmAllBtn) {
      confirmAllBtn.onclick = async () => {
        await apiPost("/api/wiki/confirm", {});
        await refreshBootstrap(true);
        await loadChapter(state.currentChapterNum);
        showToast("✅ 已全部确认并同步至 Wiki 设定库");
      };
    }
    host.querySelectorAll("[data-accept-id]").forEach((btn) => {
      btn.onclick = async () => {
        await apiPost("/api/wiki/confirm", { accept_ids: [btn.dataset.acceptId] });
        await refreshBootstrap(true);
        await loadChapter(state.currentChapterNum);
        showToast("✅ 已写入设定库");
      };
    });
    host.querySelectorAll("[data-reject-id]").forEach((btn) => {
      btn.onclick = async () => {
        await apiPost("/api/wiki/confirm", { reject_ids: [btn.dataset.rejectId] });
        await refreshBootstrap(true);
        showToast("已忽略该变更");
      };
    });
    $("btn-import-state-diff").onclick = () => {
      openPromptModal({
        title: `导入第 ${state.currentChapterNum} 章动态状态变更`,
        description: "粘贴 Gemini 返回的 `proposed_changes` JSON，入队后可在此逐条一键确认：",
        promptText: "（如尚未提取，请先点击编辑器顶部的「保存并提取状态变更」获取提取 Prompt）",
        importLabel: "解析并加入待确认队列",
        onImport: async (reply) => {
          await apiPost("/api/wiki/stage-diff", { chapter_num: state.currentChapterNum, reply_text: reply });
          await refreshBootstrap(true);
          showToast("✅ 状态变更已加入待确认队列");
        },
      });
    };
    return;
  }

  if (state.rightTab === "check") {
    const r = state.lastCheckResult;
    let bodyHtml = `<div class="wiki-card" style="color:var(--ink-secondary);">点击上方「运行交稿前全项体检」，零 API 秒级完成：伤势/死亡/道具/闪现穿帮检测 + 手机端长段与闷水体检 + 平台敏感词合规 + 文风还原打分！</div>`;

    if (r) {
      const ev = r.style_eval;
      const pac = r.pacing;
      const sparkHtml = (pac.emotion_curve || [])
        .map(([, v]) => `<div class="spark-bar ${v < 15 ? "dry" : ""}" style="height:${Math.max(12, v)}%;" title="张力 ${v}"></div>`)
        .join("");

      const consHtml = (r.consistency || [])
        .map(
          (c) => `
          <div class="issue-card ${c.severity === "warn" ? "warn" : ""}">
            <strong>[${escapeHtml(c.category)}] ${escapeHtml(c.summary)}</strong>
            <div style="margin-top:3px;color:var(--ink-secondary);">原句：${escapeHtml(c.snippet)}</div>
            <div style="margin-top:3px;">建议：${escapeHtml(c.suggestion)}</div>
          </div>`
        )
        .join("");

      const compHtml = (r.compliance || [])
        .map(
          (h) => `
          <div class="issue-card warn">
            <strong>[合规 · ${escapeHtml(h.category)}] 命中「${escapeHtml(h.matched_text)}」</strong>
            <div style="margin-top:3px;">替换建议：${escapeHtml(h.suggestion)}</div>
          </div>`
        )
        .join("");

      const pacingWarnHtml = (pac.warnings || [])
        .map((w) => `<div class="issue-card warn">${escapeHtml(w)}</div>`)
        .join("");

      const leaksHtml = (ev?.entity_leaks || [])
        .map((lk) => `<div class="issue-card"><strong>[原著串戏] 命中禁词「${escapeHtml(lk.term)}」(${lk.count}次)</strong></div>`)
        .join("");

      const aiHtml = (ev?.ai_cliches || [])
        .map((cl) => `<div class="issue-card warn"><strong>[AI套话] ${escapeHtml(cl.pattern_name)} (${cl.count}次)</strong></div>`)
        .join("");

      bodyHtml = `
        ${
          ev
            ? `<div class="score-banner">
                <div class="score-row">
                  <span style="font-size:12px;color:var(--ink-secondary);">文风还原综合分</span>
                  <span class="score-big ${ev.passed ? "" : "fail"}">${ev.overall_score.toFixed(1)}<small style="font-size:13px;font-weight:400;"> / 100</small></span>
                </div>
                <div style="font-size:11.5px;color:var(--ink-secondary);margin-top:4px;">
                  节奏 ${ev.rhythm_score}/50 · 防串戏 ${ev.anti_bleed_score}/25 · 去AI味 ${ev.anti_ai_score}/25
                </div>
                ${sparkHtml ? `<div style="font-size:11px;color:var(--ink-muted);margin-top:8px;">情绪张力起伏曲线（灰条为低冲突区）：</div><div class="sparkline">${sparkHtml}</div>` : ""}
                ${r.revision_prompt ? `<button class="btn btn-sm btn-primary" id="btn-open-rev-prompt" style="width:100%;justify-content:center;margin-top:8px;" type="button">查看 / 复制精准修稿 Prompt</button>` : ""}
              </div>`
            : ""
        }
        ${consHtml || '<div class="wiki-card" style="color:var(--jade);">✅ 一致性穿帮扫描通过（无伤势冲突/诈尸/道具耗尽/闪现）</div>'}
        ${leaksHtml}
        ${aiHtml}
        ${pacingWarnHtml}
        ${compHtml || '<div class="wiki-card" style="color:var(--jade);">✅ 平台敏感词合规自查通过</div>'}
      `;
    }

    host.innerHTML = `
      <div style="display:flex;gap:6px;margin-bottom:10px;">
        <select id="check-platform" style="height:30px;border-radius:6px;border:1px solid var(--border-hairline);background:var(--bg-sheet);padding:0 8px;font-size:12px;">
          <option value="fanqie" ${state.checkPlatform === "fanqie" ? "selected" : ""}>番茄小说合规</option>
          <option value="qidian" ${state.checkPlatform === "qidian" ? "selected" : ""}>起点中文网合规</option>
          <option value="jjwxc" ${state.checkPlatform === "jjwxc" ? "selected" : ""}>晋江文学城合规</option>
          <option value="general" ${state.checkPlatform === "general" ? "selected" : ""}>通用合规</option>
        </select>
        <button class="btn btn-sm btn-primary" id="btn-run-check" style="flex:1;justify-content:center;" type="button">运行交稿前全项体检</button>
      </div>
      ${bodyHtml}
    `;

    $("check-platform").onchange = (e) => {
      state.checkPlatform = e.target.value;
    };
    $("btn-run-check").onclick = runPreflightCheck;
    const revBtn = $("btn-open-rev-prompt");
    if (revBtn && r?.revision_prompt) {
      revBtn.onclick = () =>
        openPromptModal({
          title: "精准修稿 Prompt（可直接回喂 Gemini）",
          description: "已自动汇总本次检出的节奏偏差、串戏词与 AI 套话，复制回 Gemini 即可执行局部外科手术式精修：",
          promptText: r.revision_prompt,
        });
    }
  }
}

async function runPreflightCheck() {
  const text = $("manuscript-editor").value;
  if (!text.trim()) return showToast("当前正文为空，请先输入正文");
  state.rightTab = "check";
  state.lastCheckResult = await apiPost("/api/check", {
    text,
    platform: state.checkPlatform,
  });
  renderRightPane();
  showToast("✅ 交稿前综合体检已完成");
}

/* --- Wire Global Events --- */
function bindEvents() {
  // Left & Right tab switches
  document.querySelectorAll("[data-left-tab]").forEach((btn) => {
    btn.onclick = () => {
      state.leftTab = btn.dataset.leftTab;
      renderLeftPane();
    };
  });
  document.querySelectorAll("[data-right-tab]").forEach((btn) => {
    btn.onclick = () => {
      state.rightTab = btn.dataset.rightTab;
      renderRightPane();
    };
  });

  // Theme toggle
  $("btn-theme-toggle").onclick = () => {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    document.documentElement.setAttribute("data-theme", dark ? "light" : "dark");
    $("btn-theme-toggle").textContent = dark ? "夜色" : "宣纸";
  };

  // Modal close
  $("btn-close-modal").onclick = closeModal;
  $("studio-modal").onclick = (e) => {
    if (e.target === $("studio-modal")) closeModal();
  };

  // Branch Picker actions
  $("btn-toggle-branches").onclick = () => {
    $("branch-drawer").classList.toggle("hidden");
    renderBranchArea();
  };
  $("btn-close-branches").onclick = () => {
    $("branch-drawer").classList.add("hidden");
    renderBranchArea();
  };
  $("btn-prepare-branches").onclick = async () => {
    try {
      const res = await apiPost("/api/branches/prepare", { chapter_num: state.currentChapterNum });
      openPromptModal({
        title: `第 ${state.currentChapterNum} 章 · 写前 3 分支推演 Prompt`,
        description: "发送给 Gemini 网页版获取 A/B/C 分支 JSON，然后粘贴到下方导入即可并排点选：",
        promptText: res.prompt,
        importLabel: "导入 3 条候选分支",
        onImport: async (reply) => {
          await apiPost("/api/branches/import", { chapter_num: state.currentChapterNum, reply_text: reply });
          await refreshBootstrap(true);
          await loadChapter(state.currentChapterNum);
          $("branch-drawer").classList.remove("hidden");
          showToast("✅ 已导入 3 条候选分支，请拍板挑选！");
        },
      });
    } catch (err) {
      showToast(err.message);
    }
  };
  $("btn-import-branches").onclick = () => {
    openPromptModal({
      title: `导入第 ${state.currentChapterNum} 章 Gemini 分支 JSON`,
      description: "粘贴 Gemini 返回的 A/B/C 分支 JSON 代码块：",
      promptText: "（请直接在下方粘贴 Gemini 回复）",
      importLabel: "导入分支并展示对比卡片",
      onImport: async (reply) => {
        await apiPost("/api/branches/import", { chapter_num: state.currentChapterNum, reply_text: reply });
        await refreshBootstrap(true);
        await loadChapter(state.currentChapterNum);
        showToast("✅ 分支卡片已刷新");
      },
    });
  };
  $("btn-lock-branch").onclick = async () => {
    const choice = state.selectedBranchOption || "A";
    const custom = $("branch-custom-input").value.trim();
    try {
      await apiPost("/api/branches/pick", {
        chapter_num: state.currentChapterNum,
        choice,
        custom_adjustment: custom,
      });
      await refreshBootstrap(true);
      await loadChapter(state.currentChapterNum);
      $("branch-drawer").classList.add("hidden");
      renderBranchArea();
      showToast(`✅ 已锁定第 ${state.currentChapterNum} 章分支 ${choice}`);
    } catch (err) {
      showToast(err.message);
    }
  };

  // Scene Expander Sliders
  ["visual", "dialogue", "action"].forEach((k) => {
    $(`slider-${k}`).oninput = (e) => {
      $(`val-${k}`).textContent = e.target.value;
    };
  });
  $("btn-close-scene-expander").onclick = () => {
    state.selectedScene = null;
    $("scene-expander").classList.add("hidden");
    renderLeftPane();
  };
  $("btn-run-scene-expand").onclick = async () => {
    if (!state.selectedScene) return;
    const res = await apiPost("/api/edit/scene-expand", {
      chapter_num: state.currentChapterNum,
      scene_id: state.selectedScene.scene_id,
      visual: Number($("slider-visual").value),
      dialogue: Number($("slider-dialogue").value),
      action: Number($("slider-action").value),
      prev_tail: $("manuscript-editor").value.slice(-400),
    });
    openPromptModal({
      title: `分场景精控扩写 · ${state.selectedScene.scene_id} ${state.selectedScene.title}`,
      description: "已自动按需召回本场涉及的 Wiki 卡片、伤势、立场与最近 3 章滑动摘要：",
      promptText: res.prompt,
    });
  };

  // Editor toolbar buttons
  $("btn-compose-prompt").onclick = async () => {
    try {
      const draft = $("manuscript-editor").value.trim();
      const res = await apiPost("/api/compose", {
        chapter_num: state.currentChapterNum,
        mode: "two-pass",
        stage: draft ? "stage2" : "stage1",
        draft,
      });
      openPromptModal({
        title: `第 ${state.currentChapterNum} 章写作 Prompt（${res.stage === "stage1" ? "两阶段 · 阶段一剧情骨架" : "两阶段 · 阶段二文风精修"}）`,
        description: `已注入立场出场人物：${(res.active_cast || []).join("、") || "全部"} | 离线 RAG 召回范文：${(res.retrieved_exemplars || []).map((e) => e.id).join(", ")}`,
        promptText: res.prompt,
      });
    } catch (err) {
      showToast(err.message);
    }
  };

  $("btn-golden-three").onclick = async () => {
    const res = await apiPost("/api/edit/golden-three", {
      chapter_num: Math.min(3, Math.max(1, state.currentChapterNum)),
      genre: "mystery",
    });
    openPromptModal({
      title: `黄金三章开篇引导（第 ${Math.min(3, state.currentChapterNum)} 章）`,
      description: "快速立人设 + 抛困境 + 亮卖点：",
      promptText: res.prompt,
    });
  };

  $("btn-cliffhangers").onclick = async () => {
    const text = $("manuscript-editor").value;
    if (!text.trim()) return showToast("请先输入本章正文再生成断章钩子");
    const res = await apiPost("/api/edit/hooks", { text });
    openPromptModal({
      title: "章末卡点 · 3 版断章钩子备选",
      description: "发送给 Gemini 即可获得危机爆发 / 信息反转 / 爽点蓄满三版结尾钩子：",
      promptText: res.prompt,
    });
  };

  $("btn-save-snap").onclick = async () => {
    await apiPost(`/api/chapters/${state.currentChapterNum}`, {
      title: $("chapter-title").value,
      text: $("manuscript-editor").value,
      snapshot: true,
    });
    await loadChapter(state.currentChapterNum);
    showToast("✅ 已保存防误删章节快照");
  };

  $("btn-save-chapter").onclick = async () => {
    const res = await apiPost(`/api/chapters/${state.currentChapterNum}`, {
      title: $("chapter-title").value,
      text: $("manuscript-editor").value,
      snapshot: false,
    });
    $("stat-save").textContent = "已保存";
    await refreshBootstrap(true);
    await loadChapter(state.currentChapterNum);
    openPromptModal({
      title: `第 ${state.currentChapterNum} 章已保存 · 提取动态状态变更（防吃书）`,
      description: "复制下方 Prompt 发给 Gemini，将返回的 JSON 粘到下方即可自动入队，在右侧「待确认」栏一键写入 Wiki 设定库：",
      promptText: res.state_diff_prompt,
      importLabel: "解析并加入待确认变更队列",
      onImport: async (reply) => {
        await apiPost("/api/wiki/stage-diff", { chapter_num: state.currentChapterNum, reply_text: reply });
        state.rightTab = "pending";
        await refreshBootstrap(true);
        showToast("✅ 已提取状态变更，请在右侧一键确认");
      },
    });
  };

  // Manuscript live stats & selection floating bar
  const editor = $("manuscript-editor");
  editor.addEventListener("input", () => {
    $("stat-save").textContent = "未保存…";
    updateLiveEditorStats();
  });
  editor.addEventListener("mouseup", handleManuscriptSelection);
  editor.addEventListener("keyup", (e) => {
    if (e.shiftKey || e.key === "ArrowLeft" || e.key === "ArrowRight") handleManuscriptSelection();
  });
  document.addEventListener("mousedown", (e) => {
    if (!$("selection-popover").contains(e.target) && e.target !== editor) {
      hideSelectionPopover();
    }
  });

  $("pop-expand").onclick = () => triggerSelectionShortcut("expand");
  $("pop-deai").onclick = () => triggerSelectionShortcut("de-ai");
  $("pop-amplify").onclick = () => triggerSelectionShortcut("amplify");
  $("pop-variants").onclick = () => {
    if (!state.selectionRange) return;
    const orig = state.selectionRange.text;
    openModal(
      "段落级 3 版对比挑 1 版",
      `
        <p style="margin:0;font-size:12.5px;color:var(--ink-secondary);">把当前选中段落作为 V1，填入另外两个改写版本（V2/V3），并排对比后点击一键采用并原地替换：</p>
        <label style="font-size:12px;font-weight:600;">版本 V1（当前选区）</label>
        <textarea class="prompt-box" id="var-v1" style="min-height:85px;font-family:var(--font-serif);">${escapeHtml(orig)}</textarea>
        <label style="font-size:12px;font-weight:600;">版本 V2</label>
        <textarea class="prompt-box" id="var-v2" style="min-height:85px;font-family:var(--font-serif);" placeholder="粘贴第 2 版写法…"></textarea>
        <label style="font-size:12px;font-weight:600;">版本 V3</label>
        <textarea class="prompt-box" id="var-v3" style="min-height:85px;font-family:var(--font-serif);" placeholder="粘贴第 3 版写法…"></textarea>
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button class="btn btn-sm" id="btn-pick-v1" type="button">采用 V1</button>
          <button class="btn btn-sm btn-primary" id="btn-pick-v2" type="button">采用 V2</button>
          <button class="btn btn-sm btn-primary" id="btn-pick-v3" type="button">采用 V3</button>
        </div>
      `,
      () => {
        const pick = async (ver) => {
          const variants = [$("var-v1").value, $("var-v2").value, $("var-v3").value].filter((s) => s.trim());
          await apiPost("/api/toolbox/variants/save", {
            chapter_num: state.currentChapterNum,
            slot: `p_${Date.now()}`,
            variants,
          });
          const val = $(`var-${ver.toLowerCase()}`).value.trim();
          if (val) replaceSelectedManuscriptText(val);
          closeModal();
        };
        $("btn-pick-v1").onclick = () => pick("V1");
        $("btn-pick-v2").onclick = () => pick("V2");
        $("btn-pick-v3").onclick = () => pick("V3");
      }
    );
  };

  $("btn-quick-check").onclick = runPreflightCheck;

  // Topbar Studio Modals
  $("btn-style-gems").onclick = () => {
    const sp = state.bootstrap?.style_pack;
    if (!sp) return showToast("当前工作区尚未导入文风资产包");
    const m = sp.target_metrics;
    openModal(
      `文风资产包 · ${sp.style_name}`,
      `
        <div class="wiki-card">
          <div class="wiki-kv"><strong>量化锚点：</strong>句均 ${m.avg_sentence_len} 字 · 分句 ${m.avg_clause_len} 字 · 短句 ${(m.short_sentence_ratio * 100).toFixed(0)}% · 对话 ${(m.dialogue_ratio * 100).toFixed(0)}% · 段均 ${m.avg_paragraph_len} 字</div>
          <div class="wiki-kv"><strong>资产统计：</strong>逆向对照范文 ${sp.exemplar_count} 组 · 原著防串戏禁词 ${sp.blocked_count} 个</div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong style="font-size:12.5px;">Gemini Gems 系统指令（00_GEM_INSTRUCTIONS.md）</strong>
          <button class="btn btn-sm btn-primary" id="btn-copy-gem-inst" type="button">复制 Gem 指令</button>
        </div>
        <textarea class="prompt-box" style="min-height:180px;" readonly>${escapeHtml(sp.gem_instructions)}</textarea>
        <strong style="font-size:12.5px;">文风圣经预览</strong>
        <textarea class="prompt-box" style="min-height:180px;" readonly>${escapeHtml(sp.style_bible_markdown)}</textarea>
      `,
      () => {
        $("btn-copy-gem-inst").onclick = () => copyText(sp.gem_instructions, "✅ Gem 指令已复制");
      }
    );
  };

  const openHandoffAuditModal = () => {
    openModal(
      "防吃书中心：定期换对话交接 & 每 4 章资深编辑审校",
      `
        <div class="wiki-card">
          <strong style="font-size:13px;">🔄 1. 生成「新对话防吃书交接包」</strong>
          <p style="margin:6px 0;font-size:12px;color:var(--ink-secondary);">每写满 4 章建议在 Gemini 新开一个干净对话，把下方生成的交接包作为首条消息上传，彻底杜绝上下文过长导致吃书和文风漂移。</p>
          <button class="btn btn-sm btn-primary" id="btn-gen-handoff" type="button">生成交接包（从第 ${state.currentChapterNum + 1} 章起航）</button>
        </div>
        <div class="wiki-card">
          <strong style="font-size:13px;">🔍 2. 每 4 章资深主编严苛审校</strong>
          <p style="margin:6px 0;font-size:12px;color:var(--ink-secondary);">把连续章节 + 世界观 + 人物立场盲区 + 事实账本一起交给全新对话的“资深主编”，挑出逻辑矛盾、信息差穿帮与 OOC 并生成逐章返修 Prompt。</p>
          <div style="display:flex;gap:6px;align-items:center;">
            <input id="aud-start" type="number" min="1" value="1" style="width:76px;padding:4px 7px;border:1px solid var(--border-hairline);border-radius:6px;background:var(--bg-canvas);" />
            <span>至</span>
            <input id="aud-end" type="number" min="1" value="${state.currentChapterNum}" style="width:76px;padding:4px 7px;border:1px solid var(--border-hairline);border-radius:6px;background:var(--bg-canvas);" />
            <button class="btn btn-sm btn-primary" id="btn-gen-audit" type="button">打包主编审校 Prompt</button>
          </div>
        </div>
      `,
      () => {
        $("btn-gen-handoff").onclick = async () => {
          const res = await apiPost("/api/story/handoff", { from_chapter: state.currentChapterNum + 1 });
          await refreshBootstrap(true);
          openPromptModal({
            title: "新对话防吃书交接包（已就绪）",
            description: "新开一个干净的 Gemini / Gem 对话，将以下内容作为第 1 条消息发送即可无缝衔接：",
            promptText: res.handoff_markdown,
          });
        };
        $("btn-gen-audit").onclick = async () => {
          try {
            const res = await apiPost("/api/story/audit/prepare", {
              start: Number($("aud-start").value),
              end: Number($("aud-end").value),
            });
            openPromptModal({
              title: `资深主编审校 Prompt（第 ${res.start}~${res.end} 章）`,
              description: "新开干净对话上传给 Gemini 审校后，把返回的 JSON 粘贴到下方即可自动生成逐章返修 Prompt：",
              promptText: res.prompt,
              importLabel: "导入审校报告并生成返修 Prompt",
              onImport: async (reply) => {
                const imp = await apiPost("/api/story/audit/import", { reply_text: reply });
                await refreshBootstrap(true);
                showToast(`✅ 审校报告已导入，检出 ${imp.report.issues.length} 处问题`);
              },
            });
          } catch (err) {
            showToast(err.message);
          }
        };
      }
    );
  };
  $("btn-handoff-audit").onclick = openHandoffAuditModal;
  $("btn-top-alert").onclick = openHandoffAuditModal;

  $("btn-snapshots").onclick = () => {
    const snaps = state.currentChapter?.snapshots || [];
    openModal(
      `第 ${state.currentChapterNum} 章快照回滚（防误删）`,
      snaps.length
        ? snaps
            .slice()
            .reverse()
            .map(
              (s) => `
              <div class="wiki-card">
                <div class="wiki-card-head">
                  <strong>${escapeHtml(s.snap_id)} · ${escapeHtml(s.note)}</strong>
                  <span class="tag">${s.cjk_chars} 字</span>
                </div>
                <div class="wiki-kv" style="font-size:11.5px;">时间：${escapeHtml(s.timestamp)}</div>
                <button class="btn btn-sm" data-rollback-id="${escapeHtml(s.snap_id)}" style="margin-top:6px;" type="button">↺ 回滚到此版本</button>
              </div>`
            )
            .join("")
        : `<div class="wiki-card">本章暂无历史快照，点击工具栏「存快照」可随时留档。</div>`,
      (body) => {
        body.querySelectorAll("[data-rollback-id]").forEach((btn) => {
          btn.onclick = async () => {
            const res = await apiPost("/api/toolbox/snapshot/rollback", {
              chapter_num: state.currentChapterNum,
              snap_id: btn.dataset.rollbackId,
            });
            $("manuscript-editor").value = res.text;
            updateLiveEditorStats();
            await loadChapter(state.currentChapterNum);
            closeModal();
            showToast(`✅ 已回滚至 ${btn.dataset.rollbackId}（原稿已自动备份）`);
          };
        });
      }
    );
  };

  $("btn-publish-export").onclick = async () => {
    const raw = $("manuscript-editor").value;
    if (!raw.trim()) return showToast("当前章节正文为空");
    const res = await apiPost("/api/toolbox/publish", { text: raw, indent: true, blank_line: true });
    openModal(
      "网文平台发布友好导出（已去 Markdown + 全角双空格首行缩进）",
      `
        <div class="wiki-card">
          <strong>精准计字统计：</strong>段落 ${res.stats.paragraph_count} 段 · 纯汉字 ${res.stats.cjk_chars.toLocaleString()} 字 · 含标点非空 ${res.stats.non_whitespace_chars.toLocaleString()} 字
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button class="btn btn-sm btn-primary" id="btn-copy-pub" type="button">一键复制发布正文</button>
          <button class="btn btn-sm" id="btn-download-pub" type="button">下载 .txt 文件</button>
        </div>
        <textarea class="prompt-box" style="min-height:320px;font-family:var(--font-serif);font-size:14px;" readonly>${escapeHtml(res.formatted_text)}</textarea>
      `,
      () => {
        $("btn-copy-pub").onclick = () => copyText(res.formatted_text, "✅ 发布正文已复制，可直接粘贴到起点/番茄/晋江后台");
        $("btn-download-pub").onclick = () => {
          const blob = new Blob([res.formatted_text], { type: "text/plain;charset=utf-8" });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = `ch_${String(state.currentChapterNum).padStart(3, "0")}_publish.txt`;
          a.click();
        };
      }
    );
  };
}

/* --- Initialize Studio --- */
window.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  try {
    await refreshBootstrap(false);
  } catch (err) {
    showToast(`初始化失败：${err.message}`);
  }
});
