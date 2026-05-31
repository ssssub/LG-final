// ==UserScript==
// @name         LGE Refrigerator Click Tracker
// @description  Tracks refrigerator product selection behavior on lge.co.kr
// @match        https://www.lge.co.kr/category/refrigerators*
// @match        https://www.lge.co.kr/refrigerators/*
// @match        https://www.lge.co.kr/*
// @match        https://*.lge.co.kr/*
// @include      /^https:\/\/([^/]+\.)?lge\.co\.kr\/.*$/
// @grant        none
// @noframes
// @run-at       document-idle
// ==/UserScript==

(function () {
  console.log("[LGE Tracker] script loaded", location.href);

  if (!document.body) {
    window.addEventListener("DOMContentLoaded", () => location.reload(), { once: true });
    return;
  }

  if (window.__lgeClickTracker) {
    window.__lgeClickTracker.panel.remove();
  }

  const STORAGE_KEY = "lge_refrigerator_click_tracker_state";
  const DETAIL_PATH = /^\/refrigerators\/[a-z0-9-]+\/?$/i;
  const CONDITION_WORDS = [
    "필터",
    "전체",
    "STEM",
    "상냉장",
    "하냉동",
    "양문형",
    "일반형",
    "페어설치키트",
    "냉장고 세트",
    "가격",
    "용량",
    "도어",
    "색상",
    "에너지",
    "기능",
    "정렬",
    "라인업",
    "비교",
  ];

  const savedState = loadState();
  const state = savedState || {
    sessionName: `lge_refrigerator_${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`,
    variant: "LGE",
    startedAt: new Date().toISOString(),
    endedAt: "",
    criteria: [],
    events: [],
    visitedDetails: [],
    lastDetailVisit: null,
    selectedProduct: null,
  };
  state.visitedDetails = Array.isArray(state.visitedDetails) ? state.visitedDetails : [];

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_error) {
      return null;
    }
  }

  function saveState() {
    const storable = {
      ...state,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(storable));
  }

  function resetState() {
    localStorage.removeItem(STORAGE_KEY);
    location.reload();
  }

  function now() {
    return new Date().toISOString();
  }

  function cleanText(value) {
    return (value || "").replace(/\s+/g, " ").trim().slice(0, 500);
  }

  function getSelector(element) {
    if (!element || element.nodeType !== 1) return "";
    if (element.id) return `#${CSS.escape(element.id)}`;
    const parts = [];
    let current = element;
    while (current && current.nodeType === 1 && parts.length < 5) {
      let part = current.tagName.toLowerCase();
      if (current.classList && current.classList.length) {
        part += `.${Array.from(current.classList).slice(0, 2).map((name) => CSS.escape(name)).join(".")}`;
      }
      parts.unshift(part);
      current = current.parentElement;
    }
    return parts.join(" > ");
  }

  function isDetailUrl(url = location.href) {
    try {
      return DETAIL_PATH.test(new URL(url).pathname);
    } catch (_error) {
      return false;
    }
  }

  function nearestProductText(element) {
    const productLink = element.closest('a[href*="/refrigerators/"]');
    const productCard = element.closest('[class*="product"], [class*="prd"], [data-model-id], [data-product-id]');
    const source = productCard || productLink || document.querySelector("h1") || element;
    return cleanText(source.innerText || source.textContent || document.title);
  }

  function currentProductName(element) {
    const heading = document.querySelector("h1");
    if (isDetailUrl() && heading) return cleanText(heading.innerText || heading.textContent);
    return nearestProductText(element);
  }

  function conditionHit(element) {
    const haystack = cleanText([
      element.innerText,
      element.textContent,
      element.getAttribute("aria-label"),
      element.getAttribute("title"),
      element.getAttribute("href"),
      element.className,
      element.id,
      location.search,
    ].filter(Boolean).join(" "));
    return CONDITION_WORDS.some((word) => haystack.includes(word));
  }

  function matchedConditions(productText) {
    return state.criteria.filter((condition) => productText.toLowerCase().includes(condition.toLowerCase()));
  }

  function record(type, data = {}) {
    state.events.push({
      timestamp: now(),
      type,
      url: location.href,
      title: document.title,
      ...data,
    });
    saveState();
    renderPanel();
  }

  function recordDetailVisit(reason) {
    if (!isDetailUrl()) return;
    const lastVisit = state.lastDetailVisit || {};
    const lastTime = lastVisit.timestamp ? Date.parse(lastVisit.timestamp) : 0;
    if (lastVisit.url === location.href && Date.now() - lastTime < 1200) return;
    state.lastDetailVisit = { url: location.href, timestamp: now() };
    state.visitedDetails.push(state.lastDetailVisit);
    record("detail_visit", { reason });
  }

  function classifyClick(event) {
    if (panel.contains(event.target)) return;
    const element = event.target.closest("a, button, input, select, label, [role='button'], [onclick], li, div") || event.target;
    const text = cleanText(element.innerText || element.value || element.getAttribute("aria-label") || element.textContent);
    const href = element.closest("a")?.href || "";
    const isProductClick = href.includes("/refrigerators/") || isDetailUrl(href);
    const isConditionEdit = conditionHit(element);

    record("click", {
      x: event.clientX,
      y: event.clientY,
      text,
      tag: element.tagName,
      role: element.getAttribute("role") || "",
      selector: getSelector(element),
      href,
      category: isProductClick ? "product_or_detail" : isConditionEdit ? "condition" : "general",
    });

    if (isConditionEdit) {
      record("condition_edit", {
        text,
        tag: element.tagName,
        selector: getSelector(element),
      });
    }
  }

  function selectCurrentProduct() {
    const productName = currentProductName(document.body);
    const matched = matchedConditions(productName + " " + cleanText(document.body.innerText));
    const confidence = Number(panel.querySelector("#lge-confidence").value || 0);
    state.selectedProduct = {
      selectedAt: now(),
      name: productName,
      url: location.href,
      confidence,
      matchedConditions: matched,
    };
    record("final_selection", { product: state.selectedProduct });
  }

  function downloadJson() {
    state.endedAt = now();
    state.criteria = panel.querySelector("#lge-criteria").value.split(",").map((item) => item.trim()).filter(Boolean);
    state.variant = panel.querySelector("#lge-variant").value.trim() || "LGE";
    state.sessionName = panel.querySelector("#lge-session").value.trim() || state.sessionName;
    const exportState = {
      ...state,
    };
    const blob = new Blob([JSON.stringify(exportState, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${state.sessionName}.json`;
    link.click();
    URL.revokeObjectURL(url);
    saveState();
  }

  function renderPanel() {
    const clickCount = state.events.filter((event) => event.type === "click").length;
    const detailCount = state.events.filter((event) => event.type === "detail_visit").length;
    const backCount = state.events.filter((event) => event.type === "back").length;
    const conditionCount = state.events.filter((event) => event.type === "condition_edit").length;
    panel.querySelector("#lge-live").textContent = `클릭 ${clickCount} / 상세 ${detailCount} / 뒤로가기 ${backCount} / 조건수정 ${conditionCount}`;
    panel.querySelector("#lge-selected").textContent = state.selectedProduct ? `선택: ${state.selectedProduct.name}` : "선택 전";
  }

  const panel = document.createElement("section");
  panel.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647;width:320px;background:#111;color:#fff;border-radius:8px;padding:12px;font:12px/1.4 system-ui,sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.35)";
  panel.innerHTML = `
    <strong style="display:block;margin-bottom:8px">LG 냉장고 선택 추적</strong>
    <label>세션 <input id="lge-session" style="width:100%;box-sizing:border-box;margin:3px 0 6px" value="${state.sessionName}"></label>
    <label>버전 <input id="lge-variant" style="width:100%;box-sizing:border-box;margin:3px 0 6px" value="${state.variant}"></label>
    <label>필수 조건(쉼표 구분) <input id="lge-criteria" style="width:100%;box-sizing:border-box;margin:3px 0 6px" placeholder="예: 양문형, 800L, 1등급"></label>
    <label>선택 확신도 <input id="lge-confidence" type="range" min="1" max="5" value="3" style="width:100%"></label>
    <div id="lge-live" style="margin:6px 0">클릭 0 / 상세 0 / 뒤로가기 0 / 조건수정 0</div>
    <div id="lge-selected" style="margin:6px 0">선택 전</div>
    <button id="lge-select" style="width:49%;padding:6px">최종 선택</button>
    <button id="lge-export" style="width:49%;padding:6px">JSON 저장</button>
    <button id="lge-reset" style="width:100%;padding:6px;margin-top:6px">새 세션 초기화</button>
  `;
  document.body.appendChild(panel);

  panel.querySelector("#lge-select").addEventListener("click", (event) => {
    event.stopPropagation();
    state.criteria = panel.querySelector("#lge-criteria").value.split(",").map((item) => item.trim()).filter(Boolean);
    selectCurrentProduct();
  });
  panel.querySelector("#lge-export").addEventListener("click", (event) => {
    event.stopPropagation();
    downloadJson();
  });
  panel.querySelector("#lge-reset").addEventListener("click", (event) => {
    event.stopPropagation();
    resetState();
  });

  document.addEventListener("click", classifyClick, true);
  window.addEventListener("popstate", () => {
    record("back", { reason: "popstate" });
    setTimeout(() => recordDetailVisit("popstate"), 250);
  });

  const originalPushState = history.pushState;
  history.pushState = function (...args) {
    const result = originalPushState.apply(this, args);
    setTimeout(() => recordDetailVisit("pushState"), 250);
    return result;
  };

  const originalReplaceState = history.replaceState;
  history.replaceState = function (...args) {
    const result = originalReplaceState.apply(this, args);
    setTimeout(() => recordDetailVisit("replaceState"), 250);
    return result;
  };

  const navigationEntry = performance.getEntriesByType("navigation")[0];
  if (navigationEntry && navigationEntry.type === "back_forward") {
    record("back", { reason: "navigation_back_forward" });
  }

  recordDetailVisit("initial");
  saveState();
  renderPanel();
  window.__lgeClickTracker = { state, panel };
})();
