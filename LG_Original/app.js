const products = Array.isArray(window.PRODUCTS_DB) ? window.PRODUCTS_DB : [];

const state = {
  category: "전체",
  filters: {},
  quick: {},
  sort: "recommended",
};

const rankingGrid = document.querySelector("#rankingGrid");
const filterGroups = document.querySelector("#filterGroups");
const productGrid = document.querySelector("#productGrid");
const productCount = document.querySelector("#productCount");
const sortSelect = document.querySelector("#sortSelect");
const selectedFilters = document.querySelector("#selectedFilters");

const filterConfig = buildFilterConfig(products);

function uniqueValues(key) {
  return [...new Set(products.map((product) => product[key]).filter(Boolean))].sort((a, b) =>
    String(a).localeCompare(String(b), "ko-KR"),
  );
}

function uniqueTokens(key) {
  const tokens = new Set();
  products.forEach((product) => {
    String(product[key] || "")
      .split(",")
      .map((value) => value.trim())
      .filter(Boolean)
      .forEach((value) => tokens.add(value));
  });
  return [...tokens].sort((a, b) => a.localeCompare(b, "ko-KR"));
}

function buildFilterConfig(source) {
  if (!source.length) return [];

  const capacityHints = {
    "800~900L": "대용량",
    "600~800L": "중대형",
    "300L 이하": "소형",
  };

  return [
    { key: "brand", title: "브랜드", expanded: true, options: uniqueValues("brand") },
    { key: "line", title: "라인업", expanded: true, options: uniqueValues("line") },
    {
      key: "capacity",
      title: "용량",
      expanded: true,
      options: uniqueValues("capacity").map((label) => ({ label, hint: capacityHints[label] })),
    },
    { key: "energy", title: "에너지효율", expanded: true, options: uniqueValues("energy") },
    { key: "install", title: "설치타입", expanded: true, options: uniqueValues("install") },
    { key: "door", title: "도어 개수", expanded: false, options: uniqueValues("door") },
    { key: "doorMaterial", title: "도어재질", expanded: false, options: uniqueTokens("doorMaterial") },
    {
      key: "magic",
      title: "매직스페이스",
      expanded: false,
      options: ["매직스페이스", "더블매직스페이스", "노크온"].filter((value) =>
        source.some((product) => product.name.includes(value) || product.features.includes(value)),
      ),
    },
    { key: "features", title: "주요 기능", expanded: false, options: uniqueTokens("features").slice(0, 12) },
    { key: "color", title: "색상", expanded: false, options: uniqueTokens("colorText").slice(0, 14) },
  ].filter((group) => group.options.length);
}

function fridgeArt(size = "large", color = null) {
  const dims = size === "small" ? 'style="--w:94px;--h:156px"' : 'style="--w:96px;--h:182px"';
  const style = color ? `style="${fridgeStyle(color)};${dims.replace('style="', "").replace('"', "")}"` : dims;
  return `<div class="fridge-art" ${style}><div class="fridge-feet"><i></i><i></i></div></div>`;
}

function won(value) {
  return `${Number(value || 0).toLocaleString("ko-KR")}원`;
}

function renderRanking() {
  const ranked = [...products].sort((a, b) => b.popular - a.popular).slice(0, 5);
  rankingGrid.innerHTML = ranked
    .map(
      (product, index) => `
        <article class="ranking-card">
          <div class="ranking-image">
            <span class="rank-num">${index + 1}</span>
            ${fridgeArt("small")}
          </div>
          <div class="ranking-name">${product.name}</div>
          <div class="meta-line">
            <span>${product.id}</span>
            ${product.specs.map((spec) => `<span class="spec-pill">${spec}</span>`).join("")}
          </div>
          <div class="price">${won(product.price)}</div>
          <div class="benefit">최대혜택가 ${won(product.benefitPrice)}</div>
          <div class="install">설치비 발생 가능 ⓘ</div>
        </article>
      `,
    )
    .join("");
}

function renderFilters() {
  filterGroups.innerHTML = filterConfig
    .map((group) => {
      const options = group.options
        .map((option) => {
          const item = typeof option === "string" ? { label: option } : option;
          return `
            <label class="checkbox-row">
              <input type="checkbox" data-filter="${group.key}" value="${item.label}" />
              <span></span>
              <span>${item.label}${item.hint ? `<em class="choice-count">${item.hint}</em>` : ""}</span>
            </label>
          `;
        })
        .join("");

      return `
        <div class="filter-group ${group.expanded ? "expanded" : ""}">
          <button class="filter-title" type="button" aria-expanded="${group.expanded}">
            ${group.title}
            <span aria-hidden="true"></span>
          </button>
          <div class="filter-body">${options}</div>
        </div>
      `;
    })
    .join("");
}

function getFilteredProducts() {
  let result = products.filter((product) => {
    if (state.category !== "전체" && product.category !== state.category) return false;
    if (state.quick["다품목할인"] && !product.deal) return false;
    if (state.quick["내일배송"] && !product.delivery) return false;

    return Object.entries(state.filters).every(([key, selected]) => {
      if (!selected.length) return true;
      if (key === "features") return selected.some((value) => product.features.includes(value));
      if (key === "color") return selected.some((value) => product.colorText.includes(value));
      if (key === "doorMaterial") return selected.some((value) => product.doorMaterial.includes(value));
      if (key === "magic") return selected.some((value) => product.name.includes(value) || product.features.includes(value));
      return selected.includes(product[key]);
    });
  });

  result = [...result].sort((a, b) => {
    if (state.sort === "popular") return b.popular - a.popular;
    if (state.sort === "price-low") return a.price - b.price;
    if (state.sort === "price-high") return b.price - a.price;
    if (state.sort === "newest") return a.newest - b.newest;
    return b.popular + b.rating - (a.popular + a.rating);
  });

  return result;
}

function renderSelectedFilters() {
  const quickValues = Object.entries(state.quick)
    .filter(([, enabled]) => enabled)
    .map(([key]) => key);
  const filterValues = Object.values(state.filters).flat();
  const values = [...quickValues, ...filterValues];

  selectedFilters.innerHTML = values
    .map((value) => `<button class="filter-chip" type="button" data-chip="${value}">${value} ×</button>`)
    .join("");
}

function renderProducts() {
  const visibleProducts = getFilteredProducts();
  productCount.textContent = visibleProducts.length;
  renderSelectedFilters();

  if (!visibleProducts.length) {
    productGrid.innerHTML = `<div class="product-card"><p class="product-name">조건에 맞는 제품이 없습니다.</p></div>`;
    return;
  }

  productGrid.innerHTML = visibleProducts
    .map(
      (product, index) => `
        <article class="product-card">
          ${index < 2 ? '<div class="only-badge">닷컴<br />ONLY</div>' : ""}
          <div class="product-visual">${fridgeArt("large", getColorOptions(product)[0])}</div>
          <div class="swatches">
            ${getColorOptions(product)
              .map(
                (color, colorIndex) => `
                  <button
                    class="swatch ${color.topHex && color.bottomHex ? "split" : ""} ${colorIndex === 0 ? "active" : ""}"
                    type="button"
                    style="${swatchStyle(color)}"
                    title="${color.name}"
                    aria-label="${product.name} ${color.name} 색상 선택"
                    data-color-name="${color.name}"
                    data-top-hex="${color.topHex || color.hex}"
                    data-bottom-hex="${color.bottomHex || color.hex}"
                  ></button>
                `,
              )
              .join("")}
          </div>
          <h3 class="product-name">
            ${product.name}
            ${product.specs.map((spec) => `<span class="spec-pill">${spec}</span>`).join("")}
          </h3>
          <p class="product-desc">${product.desc || product.tags.join(" ㅣ ")}</p>
          <div class="product-code">${product.id}</div>
          <div class="rating"><b>★</b> ${product.rating.toFixed(1)} (${product.reviews})</div>
          <div class="price-block">
            <div class="sale-row">
              <span class="discount">${discountRate(product)}%</span>
              <span class="sale-price">${won(product.price)}</span>
              <span class="original-price">${won(product.originalPrice)}</span>
            </div>
            <div class="benefit-link">최대혜택가 ${won(product.benefitPrice)} ›</div>
          </div>
        </article>
      `,
    )
    .join("");
}

function discountRate(product) {
  if (!product.originalPrice || product.originalPrice <= product.price) return 0;
  return Math.round((1 - product.price / product.originalPrice) * 100);
}

function swatchStyle(color) {
  const top = color.topHex || color.hex;
  const bottom = color.bottomHex || color.hex;
  const background =
    color.topHex && color.bottomHex
      ? `linear-gradient(to bottom, ${top} 0 calc(50% - 0.5px), rgba(0,0,0,0.18) calc(50% - 0.5px) calc(50% + 0.5px), ${bottom} calc(50% + 0.5px) 100%)`
      : color.hex;

  return `--c:${color.hex};--c-top:${top};--c-bottom:${bottom};background:${background}`;
}

function fridgeStyle(color) {
  const top = color.topHex || color.hex;
  const bottom = color.bottomHex || color.hex;
  return `--fridge-top:${top};--fridge-bottom:${bottom}`;
}

function getColorOptions(product) {
  if (Array.isArray(product.colorOptions) && product.colorOptions.length) return product.colorOptions;
  return (product.swatches || []).map((hex, index) => ({ name: `색상 ${index + 1}`, hex }));
}

document.querySelectorAll(".category-tabs button").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelector(".category-tabs button.active").classList.remove("active");
    button.classList.add("active");
    state.category = button.dataset.category;
    renderProducts();
  });
});

document.addEventListener("change", (event) => {
  const input = event.target;
  if (!input.matches("input[type='checkbox']")) return;

  const key = input.dataset.filter;
  if (key === "deal" || key === "delivery") {
    state.quick[input.value] = input.checked;
  } else {
    state.filters[key] = Array.from(document.querySelectorAll(`input[data-filter="${key}"]:checked`)).map((item) => item.value);
  }

  renderProducts();
});

document.addEventListener("click", (event) => {
  const title = event.target.closest(".filter-title");
  if (title) {
    const group = title.closest(".filter-group");
    const expanded = group.classList.toggle("expanded");
    title.setAttribute("aria-expanded", expanded);
  }

  const chip = event.target.closest("[data-chip]");
  if (chip) {
    const value = chip.dataset.chip;
    document.querySelectorAll(`input[value="${CSS.escape(value)}"]`).forEach((input) => {
      input.checked = false;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  const swatch = event.target.closest(".swatch");
  if (swatch) {
    const swatches = swatch.closest(".swatches");
    swatches.querySelectorAll(".swatch").forEach((button) => {
      button.classList.toggle("active", button === swatch);
    });

    const card = swatch.closest(".product-card");
    const fridge = card?.querySelector(".fridge-art");
    if (fridge) {
      fridge.style.setProperty("--fridge-top", swatch.dataset.topHex);
      fridge.style.setProperty("--fridge-bottom", swatch.dataset.bottomHex);
    }
  }
});

sortSelect.addEventListener("change", () => {
  state.sort = sortSelect.value;
  renderProducts();
});

renderRanking();
renderFilters();
renderProducts();
