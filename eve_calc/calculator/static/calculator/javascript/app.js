(function() {
    const iconsBase = "/static/calculator/icons/";
    const factionsBase = "/static/calculator/factions/";

    // Иконка для пункта фильтра «Фракция» (раса корабля).
    // У большинства рас нет отдельного логотипа, поэтому используем
    // логотип соответствующей фракции/империи из static/calculator/factions.
    const RACE_ICON_ID = {
        "Amarr": 500003,
        "Caldari": 500001,
        "Gallente": 500004,
        "Minmatar": 500002,
        "Jove": 500017,
        "ORE": 500014,
        "Pirate": 500010,
        "Triglavian": 500026,
        "Upwell": 500027
    };

    const dropdown = document.getElementById("ship-dropdown");
    const btn = document.getElementById("ship-select-btn");
    const list = document.getElementById("ship-dropdown-list");
    const search = document.getElementById("ship-search");
    const searchBtn = document.getElementById("ship-search-btn");
    const optionsBox = document.getElementById("ship-options");
    const hiddenInput = document.getElementById("type-id-input");
    const selectedIcon = document.getElementById("selected-ship-icon");
    const selectedLabel = document.getElementById("selected-ship-label");

    const raceDropdown = document.getElementById("race-dropdown");
    const raceBtn = document.getElementById("race-select-btn");
    const raceLabel = document.getElementById("race-select-label");
    const raceList = document.getElementById("race-dropdown-list");

    const groupDropdown = document.getElementById("group-dropdown");
    const groupBtn = document.getElementById("group-select-btn");
    const groupLabel = document.getElementById("group-select-label");
    const groupList = document.getElementById("group-dropdown-list");

    const metaDropdown = document.getElementById("meta-dropdown");
    const metaBtn = document.getElementById("meta-select-btn");
    const metaLabel = document.getElementById("meta-select-label");
    const metaList = document.getElementById("meta-dropdown-list");

    const hubSelect = document.getElementById("hub-select");
    const hubFactionIcon = document.getElementById("hub-faction-icon");
    const structureSelect = document.getElementById("structure-select");
    const meInput = document.getElementById("me-input");
    const teInput = document.getElementById("te-input");
    const taxInput = document.getElementById("tax-input");
    const runsInput = document.getElementById("runs-input");
    const rigMeKeyInput = document.getElementById("rig-me-key-input");
    const rigTeKeyInput = document.getElementById("rig-te-key-input");
    const industrySkillInput = document.getElementById("industry-skill-input");
    const advIndustrySkillInput = document.getElementById("adv-industry-skill-input");
    const reactionSkillInput = document.getElementById("reaction-skill-input");
    const implantTeInput = document.getElementById("implant-te-input");
    const systemIdInput = document.getElementById("system-id-input");
    const sysMfgIdxInput = document.getElementById("sys-mfg-idx-input");
    const skillTeOutput = document.getElementById("skill-te-output");
    const esiLoadSkillsBtn = document.getElementById("esi-load-skills-btn");
    const esiLoadBpBtn = document.getElementById("esi-load-bp-btn");
    const esiSkillStatus = document.getElementById("esi-skill-status");
    const esiCharCard = document.getElementById("esi-char-card");
    const esiCharAvatar = document.getElementById("esi-char-avatar");
    const esiCharName = document.getElementById("esi-char-name");
    const esiCharCorp = document.getElementById("esi-char-corp");
    const esiCharAlliance = document.getElementById("esi-char-alliance");
    const esiCorpLogo = document.getElementById("esi-corp-logo");
    const esiAllianceLogo = document.getElementById("esi-alliance-logo");
    const esiCharShip = document.getElementById("esi-char-ship");
    const esiCharLocation = document.getElementById("esi-char-location");
    const esiCharWallet = document.getElementById("esi-char-wallet");
    const esiCharScopeHint = document.getElementById("esi-char-scope-hint");
    const esiCharSkills = document.getElementById("esi-char-skills");
    const productionTimeOutput = document.getElementById("production-time");

    const shipHeader = document.getElementById("ship-header");
    const shipHeaderIcon = document.getElementById("ship-header-icon");
    const shipHeaderName = document.getElementById("ship-header-name");
    const shipMarketValue = document.getElementById("ship-market-value");
    const shipProductionTime = document.getElementById("ship-production-time");
    const resultBlock = document.getElementById("result-block");

    const priceFilter = document.getElementById("price-filter");
    const bestFilterEnabled = document.getElementById("best-filter-enabled");
    const bestFilterOp = document.getElementById("best-filter-op");
    const bestFilterPct = document.getElementById("best-filter-pct");
    const bestFilterCount = document.getElementById("best-filter-count");

    let ships = [];
    let currentId = hiddenInput.value;
    let currentRace = "";
    let currentGroup = "";
    let currentMeta = "";
    let lastData = null;

    function raceIconIdOf(ship) {
        return RACE_ICON_ID[ship.race] || 0;
    }

    function shipIcons(ship) {
        // У каждого корабля ровно один значок фракции — из его faction_id.
        // Для империй это совпадает с логотипом расы, для пиратов/КОНКОРДа
        // показывает конкретную фракцию, без дублирования иконок.
        const fid = Number(ship.faction_id) || 0;
        if (!fid) return "";
        return '<img class="faction-icon" src="' + factionsBase + fid + '.png" alt="" onerror="this.style.display=\'none\'">';
    }

    function updateHeader(ship) {
        if (!ship) {
            shipHeader.style.display = "none";
            resetProductionStats();
            return;
        }
        shipHeader.style.display = "flex";
        shipHeaderIcon.src = iconsBase + ship.id + ".png";
        shipHeaderName.innerHTML = shipIcons(ship) + "<span>" + ship.name + "</span>";
        resetProductionStats();
    }

    function formatIsk(v) {
        return Number(v).toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }

    function formatDuration(seconds) {
        if (seconds == null || seconds === "" || !Number.isFinite(Number(seconds))) return "—";
        let total = Math.round(Number(seconds));
        if (total < 0) return "—";
        if (total === 0) return "0 с";
        const days = Math.floor(total / 86400);
        total %= 86400;
        const hours = Math.floor(total / 3600);
        total %= 3600;
        const minutes = Math.floor(total / 60);
        const secs = total % 60;
        const parts = [];
        if (days) parts.push(days + " д");
        if (hours) parts.push(hours + " ч");
        if (minutes) parts.push(minutes + " мин");
        if (!days && secs) parts.push(secs + " с");
        return parts.join(" ");
    }

    function esc(value) {
        return String(value == null ? "" : value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function formatInt(v) {
        if (v == null || v === "" || !Number.isFinite(Number(v))) return "—";
        return Math.round(Number(v)).toLocaleString("en-US");
    }

    function formatPercent(v, digits) {
        if (v == null || v === "" || !Number.isFinite(Number(v))) return "—";
        const d = digits == null ? 1 : digits;
        return Number(v).toLocaleString("en-US", { maximumFractionDigits: d }) + "%";
    }

    function iskCell(v) {
        if (v == null || !Number.isFinite(Number(v))) {
            return '<span class="no-price">—</span>';
        }
        return `<span class="isk-value">${formatIsk(v)}</span><span class="isk-unit">ISK</span>`;
    }

    function diffCell(m) {
        if (m.unit_price == null || m.jita_price == null || m.jita_price <= 0) {
            return '<span class="diff-badge diff-none">—</span>';
        }
        const diff = ((m.unit_price - m.jita_price) / m.jita_price) * 100;
        if (diff > 0.05) {
            return `<span class="diff-badge diff-up" title="Дороже Jita на ${diff.toFixed(1)}%"><span class="diff-arrow">▲</span><span class="diff-pct">${diff.toFixed(1)}%</span></span>`;
        }
        if (diff < -0.05) {
            const abs = Math.abs(diff);
            return `<span class="diff-badge diff-down" title="Дешевле Jita на ${abs.toFixed(1)}%"><span class="diff-arrow">▼</span><span class="diff-pct">${abs.toFixed(1)}%</span></span>`;
        }
        return '<span class="diff-badge diff-zero">0.0%</span>';
    }

    function resetProductionStats() {
        if (productionTimeOutput) productionTimeOutput.textContent = "—";
        if (shipMarketValue) {
            shipMarketValue.textContent = "—";
            shipMarketValue.removeAttribute("title");
        }
        if (shipProductionTime) shipProductionTime.textContent = "—";
    }

    function updateSkillTeOutput() {
        if (!skillTeOutput) return;
        const ind = Number(industrySkillInput ? industrySkillInput.value : 0) || 0;
        const adv = Number(advIndustrySkillInput ? advIndustrySkillInput.value : 0) || 0;
        const react = Number(reactionSkillInput ? reactionSkillInput.value : 0) || 0;
        const mfg = ind * 4 + adv * 3;
        const r = react * 4;
        skillTeOutput.textContent = r > 0 ? (mfg + "% / реакц. " + r + "%") : (mfg + "%");
    }


    async function loadBlueprintFromEsi(manual = true) {
        if (!esiLoadBpBtn) return;
        const typeId = params.get("type_id") || "4306";
        esiLoadBpBtn.disabled = true;
        if (esiSkillStatus) esiSkillStatus.textContent = "Загрузка чертежа...";
        try {
            const resp = await fetch(`/esi/blueprint/?type_id=${encodeURIComponent(typeId)}`, { credentials: "same-origin" });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || !data.ok) {
                if (data && data.login_url) { if (manual) { window.location.href = data.login_url; return; } }
                if (esiSkillStatus) esiSkillStatus.textContent = manual ? ("Чертёж: " + (data.error || "ошибка")) : (esiSkillStatus.textContent || "Не загружено");
                return;
            }
            if (!data.found) {
                if (esiSkillStatus) esiSkillStatus.textContent = "Чертёж не найден у персонажа";
                return;
            }
            if (meInput) meInput.value = String(data.me ?? 0);
            if (teInput) teInput.value = String(data.te ?? 0);
            if (esiSkillStatus) esiSkillStatus.textContent = `Чертёж: ME ${data.me} / TE ${data.te}${data.is_bpo ? " (BPO)" : " (BPC)"}`;
            scheduleReload(0);
        } catch (e) {
            if (esiSkillStatus) esiSkillStatus.textContent = "Ошибка загрузки чертежа";
            console.error(e);
        } finally {
            esiLoadBpBtn.disabled = false;
        }
    }
    async function loadSkillsFromEsi(manual = true) {
        if (!esiLoadSkillsBtn) return;
        esiLoadSkillsBtn.disabled = true;
        if (esiSkillStatus) esiSkillStatus.textContent = "Загрузка...";
        try {
            const resp = await fetch("/esi/skills/", { credentials: "same-origin" });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || !data.ok) {
                if (data && data.login_url) {
                    if (manual) { window.location.href = data.login_url; return; }
                    if (esiSkillStatus) esiSkillStatus.textContent = "Не загружено";
                    return;
                }
                if (esiSkillStatus) esiSkillStatus.textContent = manual ? ("Ошибка: " + (data.error || resp.status)) : "Не загружено";
                return;
            }
            if (industrySkillInput) industrySkillInput.value = String(data.industry_skill ?? 0);
            if (advIndustrySkillInput) advIndustrySkillInput.value = String(data.adv_industry_skill ?? 0);
            if (reactionSkillInput && data.reaction_skill != null) reactionSkillInput.value = String(data.reaction_skill ?? 0);
            updateSkillTeOutput();
            const missing = Array.isArray(data.missing_scopes) ? data.missing_scopes : [];
            if (manual && missing.length && data.login_url) {
                if (esiSkillStatus) esiSkillStatus.textContent = "Нужны доп. права ESI — переходим к авторизации...";
                window.location.href = data.login_url;
                return;
            }
            if (esiSkillStatus) {
                const name = data.character_name ? (data.character_name + ": ") : "";
                esiSkillStatus.textContent = missing.length
                    ? (name + "загружено частично — нажмите кнопку ещё раз для перелогина (локация/корабль/кошелёк)")
                    : (name + "данные загружены");
            }
            if (esiCharCard) {
                esiCharCard.style.display = "flex";
                if (esiCharAvatar && data.portrait_url) { esiCharAvatar.src = data.portrait_url; esiCharAvatar.alt = data.character_name || ""; esiCharAvatar.style.display = "block"; }
                if (esiCharName) { esiCharName.textContent = data.character_name || "Персонаж"; esiCharName.classList.remove("muted"); }
                if (esiCharCorp) {
                    const c = data.corporation;
                    esiCharCorp.textContent = c ? ((c.name || "") + (c.ticker ? " [" + c.ticker + "]" : "")) : "—";
                    esiCharCorp.classList.toggle("muted", !c);
                    if (esiCorpLogo) {
                        if (c && c.logo_url) { esiCorpLogo.src = c.logo_url; esiCorpLogo.style.display = "block"; }
                        else { esiCorpLogo.style.display = "none"; esiCorpLogo.removeAttribute("src"); }
                    }
                }
                if (esiCharAlliance) {
                    const a = data.alliance;
                    esiCharAlliance.textContent = a ? ((a.name || "") + (a.ticker ? " [" + a.ticker + "]" : "")) : "Нет";
                    esiCharAlliance.classList.toggle("muted", !a);
                    if (esiAllianceLogo) {
                        if (a && a.logo_url) { esiAllianceLogo.src = a.logo_url; esiAllianceLogo.style.display = "block"; }
                        else { esiAllianceLogo.style.display = "none"; esiAllianceLogo.removeAttribute("src"); }
                    }
                }
                if (esiCharShip) {
                    const sh = data.ship;
                    const shipText = sh ? ((sh.type_name || "Корабль") + (sh.name ? ` «${sh.name}»` : "")) : "—";
                    esiCharShip.textContent = shipText;
                    esiCharShip.classList.toggle("muted", !sh);
                }
                if (esiCharLocation) {
                    const loc = data.location;
                    let locText = "—";
                    if (loc) {
                        const parts = [];
                        if (loc.solar_system_name) parts.push(loc.solar_system_name);
                        if (loc.place_name) parts.push(loc.place_name);
                        locText = parts.length ? parts.join(" — ") : (loc.solar_system_name || "—");
                    }
                    esiCharLocation.textContent = locText;
                    esiCharLocation.classList.toggle("muted", !loc || locText === "—");
                }
                if (esiCharWallet) {
                    if (typeof data.wallet_isk === "number") {
                        esiCharWallet.textContent = formatIsk(data.wallet_isk) + " ISK";
                        esiCharWallet.classList.remove("muted");
                    } else {
                        esiCharWallet.textContent = "—";
                        esiCharWallet.classList.add("muted");
                    }
                }
                // Автоподстановка system_id из локации персонажа (для индекса стоимости)
                if (systemIdInput && data.location && data.location.solar_system_id) {
                    const newSys = String(data.location.solar_system_id);
                    if (systemIdInput.value !== newSys) {
                        systemIdInput.value = newSys;
                    }
                }
                if (esiCharScopeHint) {
                    const missing = Array.isArray(data.missing_scopes) ? data.missing_scopes : [];
                    if (missing.length) {
                        esiCharScopeHint.style.display = "block";
                        esiCharScopeHint.textContent = "Для корабля/локации/кошелька нужно перелогиниться через ESI (кнопка выше).";
                    } else {
                        esiCharScopeHint.style.display = "none";
                        esiCharScopeHint.textContent = "";
                    }
                }
                if (esiCharSkills) {
                    const skills = Array.isArray(data.skills) ? data.skills : [];
                    esiCharSkills.innerHTML = skills.map(s => {
                        const lvl = Number(s.level || 0);
                        const dots = Array.from({length:5}, (_,i) => `<span class="skill-dot ${i < lvl ? 'on' : ''}"></span>`).join('');
                        const icon = s.icon_url ? `<img class="esi-skill-icon" src="${esc(s.icon_url)}" alt="" width="24" height="24" loading="lazy">` : '';
                        return `<div class="esi-skill-row-item">${icon}<span class="esi-skill-name">${esc(s.name)}</span><span class="skill-dots" title="Уровень ${lvl}">${dots}</span><span class="esi-skill-lvl">${lvl}/5</span></div>`;
                    }).join('');
                }
            }
            scheduleReload(0);
        } catch (e) {
            if (esiSkillStatus) esiSkillStatus.textContent = "Ошибка загрузки";
            console.error(e);
        } finally {
            esiLoadSkillsBtn.disabled = false;
        }
    }

    function updateProductionStats(data) {
        updateSkillTeOutput();
        const timeTxt = formatDuration(data.production_time);
        if (productionTimeOutput) productionTimeOutput.textContent = timeTxt;
        if (shipProductionTime) shipProductionTime.textContent = timeTxt;
        if (shipMarketValue) {
            if (data.product_price != null && Number.isFinite(Number(data.product_price))) {
                const hubName = (data.hub || hubSelect.value || "");
                const hubLabel = hubName ? hubName.charAt(0).toUpperCase() + hubName.slice(1) : "";
                shipMarketValue.textContent = formatIsk(data.product_price) + " ISK";
                shipMarketValue.title = hubLabel ? "Рыночная цена в хабе " + hubLabel : "";
            } else {
                shipMarketValue.textContent = "нет цены";
                shipMarketValue.title = "В выбранном хабе нет цены на этот корабль";
            }
        }
    }

    function updateHubIcon() {
        if (!hubFactionIcon) return;
        const opt = hubSelect.options[hubSelect.selectedIndex];
        const fid = opt ? opt.dataset.faction : "";
        if (fid) {
            hubFactionIcon.src = factionsBase + fid + ".png";
            hubFactionIcon.style.display = "inline-block";
        } else {
            hubFactionIcon.style.display = "none";
        }
    }

    let reloadTimer = null;

    function scheduleReload(delay) {
        if (!hiddenInput.value) return;
        if (reloadTimer) clearTimeout(reloadTimer);
        reloadTimer = setTimeout(() => {
            reloadTimer = null;
            loadRecipe(hiddenInput.value, hubSelect.value);
        }, delay);
    }

    hubSelect.addEventListener("change", () => {
        updateHubIcon();
        updateSkillTeOutput();
        scheduleReload(0);
    });

    if (structureSelect) {
        structureSelect.addEventListener("change", () => scheduleReload(0));
    }

    // У number-счётчиков каждый шаг стрелки — это отдельное событие input.
    // Небольшая задержка объединяет серию кликов в один запрос.
    [meInput, teInput, taxInput, runsInput, implantTeInput, systemIdInput, sysMfgIdxInput].forEach(el => {
        if (!el) return;
        el.addEventListener("input", () => scheduleReload(150));
        el.addEventListener("change", () => scheduleReload(0));
    });
    [rigMeKeyInput, rigTeKeyInput, industrySkillInput, advIndustrySkillInput, reactionSkillInput].forEach(el => {
        if (!el) return;
        el.addEventListener("change", () => { updateSkillTeOutput(); scheduleReload(0); });
    });
    if (esiLoadSkillsBtn) {
        esiLoadSkillsBtn.addEventListener("click", () => loadSkillsFromEsi(true));
    }
    if (esiLoadBpBtn) {
        esiLoadBpBtn.addEventListener("click", () => loadBlueprintFromEsi(true));
    }
    // Автоподтяжка при наличии сохранённого токена
    loadSkillsFromEsi(false);

    function fillRaceFilter() {
        const map = new Map();
        ships.forEach(s => {
            if (s.race && !map.has(s.race)) map.set(s.race, raceIconIdOf(s));
        });

        raceList.innerHTML = "";

        const allOpt = document.createElement("div");
        allOpt.className = "filter-option" + (currentRace === "" ? " selected" : "");
        allOpt.innerHTML = '<span class="name">Все расы</span>';
        allOpt.addEventListener("click", () => {
            currentRace = "";
            raceLabel.textContent = "Фракция";
            closeAll();
            if (list.classList.contains("open")) renderOptions(getFiltered());
        });
        raceList.appendChild(allOpt);

        [...map.entries()].sort((a, b) => a[0].localeCompare(b[0])).forEach(([race, factionId]) => {
            const opt = document.createElement("div");
            opt.className = "filter-option" + (currentRace === race ? " selected" : "");
            opt.innerHTML =
                (factionId
                    ? '<img src="' + factionsBase + factionId + '.png" alt="" onerror="this.style.display=\'none\'">'
                    : '') +
                '<span class="name"></span>';
            opt.querySelector(".name").textContent = race;

            opt.addEventListener("click", () => {
                currentRace = race;
                raceLabel.textContent = race;
                closeAll();
                if (list.classList.contains("open")) renderOptions(getFiltered());
            });

            raceList.appendChild(opt);
        });
    }

    function fillGroupFilter() {
        const values = [...new Set(ships.map(s => s.group))].filter(Boolean).sort();
        groupList.innerHTML = "";

        const allOpt = document.createElement("div");
        allOpt.className = "filter-option" + (currentGroup === "" ? " selected" : "");
        allOpt.innerHTML = '<span class="name">Все типы</span>';
        allOpt.addEventListener("click", () => {
            currentGroup = "";
            groupLabel.textContent = "Все типы";
            closeAll();
            if (list.classList.contains("open")) renderOptions(getFiltered());
        });
        groupList.appendChild(allOpt);

        values.forEach(v => {
            const opt = document.createElement("div");
            opt.className = "filter-option" + (currentGroup === v ? " selected" : "");
            opt.innerHTML = '<span class="name"></span>';
            opt.querySelector(".name").textContent = v;
            opt.addEventListener("click", () => {
                currentGroup = v;
                groupLabel.textContent = v;
                closeAll();
                if (list.classList.contains("open")) renderOptions(getFiltered());
            });
            groupList.appendChild(opt);
        });
    }

    function fillMetaFilter() {
        const values = [...new Set(ships.map(s => s.meta))].filter(Boolean).sort();
        metaList.innerHTML = "";

        const allOpt = document.createElement("div");
        allOpt.className = "filter-option" + (currentMeta === "" ? " selected" : "");
        allOpt.innerHTML = '<span class="name">Все тиры</span>';
        allOpt.addEventListener("click", () => {
            currentMeta = "";
            metaLabel.textContent = "Все тиры";
            closeAll();
            if (list.classList.contains("open")) renderOptions(getFiltered());
        });
        metaList.appendChild(allOpt);

        values.forEach(v => {
            const opt = document.createElement("div");
            opt.className = "filter-option" + (currentMeta === v ? " selected" : "");
            opt.innerHTML = '<span class="name"></span>';
            opt.querySelector(".name").textContent = v;
            opt.addEventListener("click", () => {
                currentMeta = v;
                metaLabel.textContent = v;
                closeAll();
                if (list.classList.contains("open")) renderOptions(getFiltered());
            });
            metaList.appendChild(opt);
        });
    }

    function closeAll() {
        raceList.classList.remove("open");
        groupList.classList.remove("open");
        metaList.classList.remove("open");
        list.classList.remove("open");
    }

    function setSelected(ship) {
        if (!ship) return;
        currentId = ship.id;
        hiddenInput.value = ship.id;
        selectedIcon.src = iconsBase + ship.id + ".png";
        selectedLabel.textContent = ship.name + " (" + ship.group + ")";

        currentRace = "";
        currentGroup = "";
        currentMeta = "";
        raceLabel.textContent = "Фракция";
        groupLabel.textContent = "Все типы";
        metaLabel.textContent = "Все тиры";

        updateHeader(ship);
        loadRecipe(ship.id);
    }

    function getFiltered() {
        const q = search.value.toLowerCase().trim();

        return ships.filter(s => {
            if (currentRace && s.race !== currentRace) return false;
            if (currentGroup && s.group !== currentGroup) return false;
            if (currentMeta && s.meta !== currentMeta) return false;
            if (q && !(s.name.toLowerCase().includes(q) || s.group.toLowerCase().includes(q))) return false;
            return true;
        });
    }

    function renderOptions(filtered) {
        optionsBox.innerHTML = "";

        if (!filtered.length) {
            const empty = document.createElement("div");
            empty.className = "ship-option";
            empty.innerHTML = '<span class="muted">Ничего не найдено</span>';
            optionsBox.appendChild(empty);
            return;
        }

        filtered.forEach(s => {
            const row = document.createElement("div");
            row.className = "ship-option" + (String(s.id) === String(currentId) ? " selected" : "");
            row.innerHTML =
                '<img class="ship-img" src="' + iconsBase + s.id + '.png" alt="">' +
                shipIcons(s) +
                '<span class="name"></span>' +
                '<span class="meta"></span>';
            row.querySelector(".name").textContent = s.name;
            row.querySelector(".meta").textContent = s.meta + " • " + s.group;

            row.addEventListener("click", () => {
                setSelected(s);
                closeAll();
            });

            optionsBox.appendChild(row);
        });
    }

    function openList() {
        list.classList.add("open");
        renderOptions(getFiltered());
    }

    function findAndSelect() {
        const filtered = getFiltered();
        if (filtered.length === 1) {
            setSelected(filtered[0]);
            closeAll();
            return;
        }
        list.classList.add("open");
        renderOptions(filtered);
    }

    let currentRequest = null;
    let requestCounter = 0;
    let loadingTimer = null;

    function setLoading(loading) {
        if (loading) {
            if (!loadingTimer) {
                loadingTimer = setTimeout(() => {
                    loadingTimer = null;
                    resultBlock.classList.add("is-loading");
                    resultBlock.setAttribute("aria-busy", "true");
                }, 150);
            }
            return;
        }
        if (loadingTimer) {
            clearTimeout(loadingTimer);
            loadingTimer = null;
        }
        resultBlock.classList.remove("is-loading");
        resultBlock.removeAttribute("aria-busy");
    }

    function getBestFilterState() {
        const enabled = !!(bestFilterEnabled && bestFilterEnabled.checked);
        const op = bestFilterOp && bestFilterOp.value === "above" ? "above" : "below";
        let pct = parseFloat(bestFilterPct ? bestFilterPct.value : "0");
        if (!Number.isFinite(pct) || pct < 0) pct = 0;
        return { enabled, op, pct };
    }

    function bestOtherDiffPct(m) {
        if (m.unit_price == null || m.best_other_price == null || m.best_other_price <= 0) return null;
        return ((m.unit_price - m.best_other_price) / m.best_other_price) * 100;
    }

    function matchesBestFilter(m, filter) {
        if (!filter.enabled) return true;
        const diff = bestOtherDiffPct(m);
        if (diff == null) return false;
        const eps = 1e-9;
        return filter.op === "above"
            ? diff >= filter.pct - eps
            : diff <= -filter.pct + eps;
    }

    function renderIngredients(materials) {
        if (!materials || !materials.length) return '<span class="no-price">—</span>';
        return '<ul class="ingredients">' + materials.map(m => {
            const totalTitle = m.total_quantity != null ? `Всего: ${formatInt(m.total_quantity)}` : "";
            const tag = m.is_pi === false ? '<span class="ingredient-tag">сырьё</span>' : "";
            const icon = m.type_id
                ? `<img class="item-icon" src="${iconsBase}${m.type_id}.png" alt="" onerror="this.style.display='none'">`
                : "";
            return `<li title="${esc(totalTitle)}">${icon}<span class="ingredient-main"><span class="ingredient-name">${esc(m.name)}</span>${tag}</span></li>`;
        }).join("") + '</ul>';
    }

    function renderIngredientQty(materials) {
        if (!materials || !materials.length) return '<span class="no-price">—</span>';
        return '<ul class="ingredients ingredients-qty">' + materials.map(m => {
            const totalTitle = m.total_quantity != null ? `Всего: ${formatInt(m.total_quantity)}` : "";
            return `<li title="${esc(totalTitle)}"><span class="ingredient-qty">${formatInt(m.quantity)}</span></li>`;
        }).join("") + '</ul>';
    }

    function renderChainTable(rows, kind) {
        const isPi = kind === "pi";
        let html = '<div class="table-wrap"><table class="sub-table chain-table"><colgroup>' +
            '<col style="width:20%"><col style="width:9%"><col style="width:9%"><col style="width:9%"><col style="width:11%"><col style="width:30%"><col style="width:12%">' +
            '</colgroup><thead><tr><th>Продукт</th><th>Нужно</th><th>Кол-во за цикл</th><th>Циклы</th>' +
            '<th>Время</th><th>Компоненты на цикл</th><th>Кол-во</th></tr></thead><tbody>';
        rows.forEach(r => {
            const cycles = isPi ? r.cycles : r.runs;
            const perCycle = isPi ? r.cycle_time : r.time_per_run;
            const sub = isPi
                ? (r.tier ? `<span class="tier-badge">P${r.tier}</span>` : "")
                : `<div class="chain-sub">${esc(r.blueprint_name)}</div>`;
            const productIcon = r.type_id
                ? `<img class="item-icon" src="${iconsBase}${r.type_id}.png" alt="" onerror="this.style.display='none'">`
                : "";
            const product = `<div class="chain-product">${productIcon}<div class="chain-product-text"><span class="chain-name">${esc(r.name)}</span>${sub}</div></div>`;
            html += `<tr>
                <td>${product}</td>
                <td class="num">${formatInt(r.quantity)}</td>
                <td class="num">${formatInt(r.output_quantity)}</td>
                <td class="num">${formatInt(cycles)}</td>
                <td class="num">${formatDuration(r.total_time)}<div class="chain-sub">${formatDuration(perCycle)} / цикл</div></td>
                <td>${renderIngredients(r.materials)}</td>
                <td class="num">${renderIngredientQty(r.materials)}</td>
            </tr>`;
        });
        html += '</tbody></table></div>';
        return html;
    }

    function renderChainSection(data) {
        const reactions = data.reactions || [];
        const planetary = data.planetary_products || [];
        let html = '<section class="calc-section chain-section">';
        html += '<div class="section-head"><h2 class="section-title">Реакции и планетарная продукция</h2>' +
            '<p class="section-note">Если производить все материалы самостоятельно. ME применяется к каждому этапу производства; реакции и PI считаются циклами.</p></div>';
        if (!reactions.length && !planetary.length) {
            html += '<p class="section-empty muted">Для этого чертежа реакции и планетарная продукция не требуются.</p>';
            return html + '</section>';
        }
        if (reactions.length) {
            html += `<details class="chain-details"><summary><span class="details-arrow">▸</span>` +
                `<span>Реакции</span><span class="chain-count">${reactions.length}</span></summary>` +
                renderChainTable(reactions, "reaction") + '</details>';
        }
        if (planetary.length) {
            html += `<details class="chain-details"><summary><span class="details-arrow">▸</span>` +
                `<span>Планетарная продукция</span><span class="chain-count">${planetary.length}</span></summary>` +
                renderChainTable(planetary, "pi") + '</details>';
        }
        return html + '</section>';
    }

    function renderMeTeSection(data) {
        const mr = data.material_reduction || {};
        const tc = data.time_calc || {};
        const s = data.settings || {};
        if (sysMfgIdxInput && s.sys_mfg_idx != null && document.activeElement !== sysMfgIdxInput) {
            sysMfgIdxInput.value = String(s.sys_mfg_idx);
        }
        const totalPct = mr.total_pct != null ? Number(mr.total_pct) : 0;
        const parts = [];
        if (mr.me) parts.push(`ME ${formatPercent(mr.me, 1)}`);
        if (mr.structure_rig) parts.push(`структура/риги ${formatPercent(mr.structure_rig, 1)}`);
        const breakdown = parts.length ? parts.join(" + ") : "без снижения";
        const capNote = "";

        let html = '<section class="calc-section me-te-section">';
        html += '<div class="section-head"><h2 class="section-title">Расчёт ME и TE</h2>' +
            '<p class="section-note">ME снижает расход материалов, TE — время производства. Таблица ME показывает все материалы рецепта.</p></div>';

        html += '<div class="subtable-block"><h3 class="subtable-title">Материалы (ME)</h3>' +
            `<p class="subtable-note">Снижение расхода: <strong>${formatPercent(totalPct, 1)}</strong> — ${esc(breakdown)}${capNote}.</p>` +
            '<div class="table-wrap"><table class="sub-table me-table"><colgroup>' +
            '<col style="width:36%"><col style="width:16%"><col style="width:12%"><col style="width:18%"><col style="width:18%">' +
            '</colgroup><thead><tr><th>Материал</th><th class="num">Базовое кол-во</th>' +
            '<th class="num">Снижение</th><th class="num">После ME</th><th class="num">Экономия</th></tr></thead><tbody>';
        (data.materials || []).forEach(m => {
            const saved = m.saved_quantity != null ? m.saved_quantity : (m.quantity - m.adjusted_quantity);
            const reductionPct = m.reduction_pct != null ? m.reduction_pct : totalPct;
            const icon = m.type_id
                ? `<img class="item-icon" src="${iconsBase}${m.type_id}.png" alt="" onerror="this.style.display='none'">`
                : "";
            html += `<tr>
                <td><div class="item-cell">${icon}<span>${esc(m.name)}</span></div></td>
                <td class="num">${formatInt(m.quantity)}</td>
                <td class="num">${formatPercent(reductionPct, 1)}</td>
                <td class="num">${formatInt(m.adjusted_quantity)}</td>
                <td class="num">${saved > 0 ? formatInt(saved) : '<span class="muted">0</span>'}</td>
            </tr>`;
        });
        html += '</tbody></table></div></div>';

        const baseTime = tc.base_time != null ? tc.base_time : null;
        const prodTime = tc.production_time != null ? tc.production_time : data.production_time;
        const savedTime = tc.saved_time != null
            ? tc.saved_time
            : (baseTime != null && prodTime != null ? baseTime - prodTime : null);
        const teValue = tc.te != null ? tc.te : s.te;
        const rigTe = tc.rig_te != null ? tc.rig_te : (s.rig_te || 0);
        const skillTe = tc.skill_te != null ? tc.skill_te : (s.skill_te || 0);
        const implantTe = tc.implant_te != null ? tc.implant_te : (s.implant_te || 0);
        const structureTime = tc.structure_time_bonus != null ? tc.structure_time_bonus : (s.structure_time_bonus || 0);
        const timeParts = [`TE ${formatPercent(teValue != null ? teValue : 0, 1)}`];
        if (structureTime) timeParts.push(`структура ${formatPercent(structureTime, 1)}`);
        if (rigTe) timeParts.push(`риг ${formatPercent(rigTe, 1)}`);
        if (skillTe) timeParts.push(`навыки ${formatPercent(skillTe, 1)}`);
        if (implantTe) timeParts.push(`имплант ${formatPercent(implantTe, 1)}`);
        const runsInfo = data.runs && data.runs > 1 ? ` Прогоны: <strong>${formatInt(data.runs)}</strong>.` : "";
        html += '<div class="subtable-block"><h3 class="subtable-title">Время (TE)</h3>' +
            `<p class="subtable-note">Снижение времени: <strong>${esc(timeParts.join(" + "))}</strong>.${runsInfo}</p>` +
            '<div class="table-wrap"><table class="sub-table te-table"><colgroup>' +
            '<col style="width:32%"><col style="width:17%"><col style="width:10%"><col style="width:21%"><col style="width:20%">' +
            '</colgroup><thead><tr><th>Показатель</th><th class="num">Базовое время</th><th class="num">TE</th>' +
            '<th class="num">С учётом TE</th><th class="num">Экономия времени</th></tr></thead><tbody>' +
            `<tr><td><div class="item-cell">${data.type_id ? `<img class="item-icon" src="${iconsBase}${data.type_id}.png" alt="" onerror="this.style.display='none'">` : ""}<span>Производство</span></div></td>` +
            `<td class="num">${formatDuration(baseTime)}</td>` +
            `<td class="num">${formatPercent(teValue != null ? teValue : 0, 1)}</td>` +
            `<td class="num">${formatDuration(prodTime)}</td>` +
            `<td class="num">${savedTime != null && savedTime > 0 ? formatDuration(savedTime) : '<span class="muted">—</span>'}</td></tr>`;
        html += '</tbody></table></div></div></section>';
        return html;
    }

    function renderResult(data) {
        if (!data || !data.recipe_found) return;
        lastData = data;

        const fmt = formatIsk;

        const filter = getBestFilterState();
        const visibleMaterials = data.materials.filter(m => matchesBestFilter(m, filter));

        if (priceFilter) {
            priceFilter.hidden = false;
            priceFilter.classList.toggle("active", filter.enabled);
        }
        if (bestFilterCount) {
            bestFilterCount.textContent = filter.enabled
                ? `Показано ${visibleMaterials.length} из ${data.materials.length}`
                : `Материалов: ${data.materials.length}`;
        }

        const hubValue = data.hub || hubSelect.value;
        const hubLabel = hubValue.charAt(0).toUpperCase() + hubValue.slice(1);
        let html = '<div class="table-wrap"><table class="price-table"><colgroup>' +
            '<col style="width:12%"><col style="width:7.5%"><col style="width:7.5%"><col style="width:7.5%">' +
            '<col style="width:13%"><col style="width:8%"><col style="width:13%"><col style="width:10.5%">' +
            '<col style="width:7.5%"><col style="width:13.5%">' +
            '</colgroup><thead><tr><th>Материал</th><th class="num" title="С учётом ME, структуры и ригов">Кол-во</th>' +
            '<th class="num">Склад</th><th class="num">Купить</th><th class="num">Цена в ' + esc(hubLabel) + '</th>' +
            '<th class="num">±% к Jita</th><th class="num">Лучшая цена вне хаба</th><th>Станция</th><th>Регион</th>' +
            '<th class="num">Сумма</th></tr></thead><tbody>';

        if (!visibleMaterials.length) {
            html += '<tr class="empty-row"><td colspan="10">Нет материалов, подходящих под фильтр по лучшей цене вне хаба.</td></tr>';
        } else {
            visibleMaterials.forEach(m => {
                const hasPrice = m.unit_price != null;
                const diffTxt = diffCell(m);
                const priceTxt = hasPrice
                    ? iskCell(m.unit_price)
                    : '<span class="no-price">отсутствует</span>';
                const totalTxt = hasPrice
                    ? iskCell(m.total)
                    : '<span class="no-price">—</span>';

                const bestPriceTxt = (m.best_other_price != null && m.best_other_price > 0)
                    ? iskCell(m.best_other_price)
                    : '<span class="no-price">—</span>';
                const stationTxt = m.best_other_station ? esc(m.best_other_station) : '<span class="no-price">—</span>';
                const regionTxt = m.best_other_region ? esc(m.best_other_region) : '<span class="no-price">—</span>';

                const qtyTxt = formatInt(m.adjusted_quantity);
                const stockTxt = m.in_stock > 0 ? formatInt(m.in_stock) : '<span class="no-price">—</span>';
                const buyTxt = m.to_buy > 0 ? formatInt(m.to_buy) : '<span class="zero-buy">0</span>';

                html += `<tr>
                    <td>
                        <div class="item-cell">
                            <img class="item-icon" src="${iconsBase}${m.type_id}.png" alt="" onerror="this.style.display='none'">
                            <span>${esc(m.name)}</span>
                        </div>
                    </td>
                    <td class="num">${qtyTxt}</td>
                    <td class="num">${stockTxt}</td>
                    <td class="num">${buyTxt}</td>
                    <td class="num">${priceTxt}</td>
                    <td class="num">${diffTxt}</td>
                    <td class="num">${bestPriceTxt}</td>
                    <td>${stationTxt}</td>
                    <td>${regionTxt}</td>
                    <td class="num">${totalTxt}</td>
                </tr>`;
            });
        }

        html += '</tbody></table></div>';
        if (data.price_complete) {
            const s = data.settings || {};
            const materialsLabel = filter.enabled ? "Материалы (весь рецепт):" : "Материалы:";
            html += '<div class="costs">';
            html += `<div class="cost-row muted"><span>Прогоны / выход:</span><span>${formatInt(data.runs || 1)} × ${formatInt(data.output_quantity || 1)} шт.</span></div>`;
            html += `<div class="cost-row"><span>${materialsLabel}</span><span>${fmt(data.material_cost)} ISK</span></div>`;
            if (data.job_cost) {
                html += `<div class="cost-row"><span>Работа (индекс ${s.sys_mfg_idx}%):</span><span>${fmt(data.job_cost)} ISK</span></div>`;
            }
            if (data.facility_tax) {
                html += `<div class="cost-row"><span>Налог структуры:</span><span>${fmt(data.facility_tax)} ISK</span></div>`;
            }

            if (data.scc_surcharge) {
                html += `<div class="cost-row"><span>SCC surcharge (4%):</span><span>${fmt(data.scc_surcharge)} ISK</span></div>`;
            }
            html += `<div class="cost-row total"><span>Итого${s.structure && s.structure !== "npc" ? " (" + s.structure_label + ")" : ""}:</span><span>${fmt(data.total_cost)} ISK</span></div>`;
            if (data.output_quantity > 1) {
                html += `<div class="cost-row muted"><span>На единицу (×${data.output_quantity}):</span><span>${fmt(data.per_unit_cost)} ISK</span></div>`;
            }
            if (data.product_price != null && data.revenue != null) {
                html += `<div class="cost-row"><span>Цена продажи:</span><span>${fmt(data.product_price)} ISK</span></div>`;
                html += `<div class="cost-row"><span>Выручка (после налога ${s.tax_rate}%):</span><span>${fmt(data.revenue)} ISK</span></div>`;
                const profitCls = data.profit >= 0 ? "profit-plus" : "profit-minus";
                const marginTxt = data.margin_pct != null ? " (" + data.margin_pct.toFixed(1) + "%)" : "";
                const perUnitTxt = data.output_quantity > 1 && data.profit_per_unit != null
                    ? `<div class="cost-row muted"><span>Прибыль на единицу:</span><span>${fmt(data.profit_per_unit)} ISK</span></div>`
                    : "";
                html += `<div class="cost-row ${profitCls}"><span>Прибыль:</span><span>${fmt(data.profit)} ISK${marginTxt}</span></div>${perUnitTxt}`;
            } else {
                html += '<div class="cost-row muted"><span>Прибыль:</span><span>нет цены продажи в хабе</span></div>';
            }
            html += '</div>';
        } else {
            const missingCount = (data.missing_prices || []).length;
            html += `<p class="total total-incomplete">Итог неполный: нет цены в выбранном хабе на ${missingCount} поз. Известная часть: ${fmt(data.known_total)} ISK</p>`;
        }

        html += renderMeTeSection(data);
        html += renderChainSection(data);

        resultBlock.innerHTML = html;
    }

    function loadRecipe(typeId, hub) {
        hub = hub || hubSelect.value;
        // Заглушку показываем только до первого результата. Уже открытую
        // таблицу не очищаем, иначе при изменении ME/налога/структуры
        // страница схлопывается по высоте и экран «дёргается».
        if (!resultBlock.firstElementChild) {
            resultBlock.innerHTML = '<p class="muted">Загрузка...</p>';
        }
        setLoading(true);

        if (currentRequest) currentRequest.abort();
        const controller = new AbortController();
        currentRequest = controller;
        const requestId = ++requestCounter;

        const url = new URL(window.location.href);
        url.searchParams.set("type_id", typeId);
        url.searchParams.set("hub", hub);
        url.searchParams.set("format", "json");
        if (structureSelect) url.searchParams.set("structure", structureSelect.value);
        url.searchParams.set("me", meInput ? (meInput.value || "0") : "0");
        url.searchParams.set("te", teInput ? (teInput.value || "0") : "0");
        url.searchParams.set("runs", runsInput ? (runsInput.value || "1") : "1");
        url.searchParams.set("rig_me_key", rigMeKeyInput ? (rigMeKeyInput.value || "none") : "none");
        url.searchParams.set("rig_te_key", rigTeKeyInput ? (rigTeKeyInput.value || "none") : "none");
        url.searchParams.set("industry_skill", industrySkillInput ? (industrySkillInput.value || "0") : "0");
        url.searchParams.set("adv_industry_skill", advIndustrySkillInput ? (advIndustrySkillInput.value || "0") : "0");
        url.searchParams.set("reaction_skill", reactionSkillInput ? (reactionSkillInput.value || "0") : "0");
        url.searchParams.set("implant_te", implantTeInput ? (implantTeInput.value || "0") : "0");
        if (systemIdInput && systemIdInput.value) url.searchParams.set("system_id", systemIdInput.value);
        else url.searchParams.delete("system_id");
        if (sysMfgIdxInput && sysMfgIdxInput.value) url.searchParams.set("sys_mfg_idx", sysMfgIdxInput.value);
        else url.searchParams.delete("sys_mfg_idx");
        url.searchParams.set("tax_rate", taxInput ? (taxInput.value || "0") : "0");

        fetch(url.toString(), { signal: controller.signal })
            .then(r => {
                if (!r.ok) throw new Error("HTTP " + r.status);
                return r.json();
            })
            .then(data => {
                if (requestId !== requestCounter) return;
                currentRequest = null;
                setLoading(false);
                if (!data.recipe_found) {
                    lastData = null;
                    if (priceFilter) priceFilter.hidden = true;
                    resetProductionStats();
                    resultBlock.innerHTML = '<p class="muted">Чертёж не найден.</p>';
                    return;
                }

                const currentShip = ships.find(s => String(s.id) === String(data.type_id));
                shipHeader.style.display = "flex";
                shipHeaderIcon.src = iconsBase + data.type_id + ".png";
                if (currentShip) {
                    shipHeaderName.innerHTML = shipIcons(currentShip) + "<span>" + data.name + "</span>";
                } else {
                    shipHeaderName.textContent = data.name;
                }
                updateProductionStats(data);

                renderResult(data);
            })
            .catch(err => {
                if (err.name === "AbortError") return;
                if (requestId !== requestCounter) return;
                currentRequest = null;
                setLoading(false);
                lastData = null;
                if (priceFilter) priceFilter.hidden = true;
                resetProductionStats();
                resultBlock.innerHTML = `<p class="muted">Ошибка загрузки: ${err.message}</p>`;
                console.error("fetch error:", err);
            });
    }

    function bindDropdown(dropdownEl, btnEl, listEl) {
        btnEl.addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            const isOpen = listEl.classList.contains("open");
            closeAll();
            if (!isOpen) listEl.classList.add("open");
        });
    }

    function init() {
        fillRaceFilter();
        fillGroupFilter();
        fillMetaFilter();

        bindDropdown(raceDropdown, raceBtn, raceList);
        bindDropdown(groupDropdown, groupBtn, groupList);
        bindDropdown(metaDropdown, metaBtn, metaList);

        btn.addEventListener("click", (e) => {
            e.preventDefault();
            const isOpen = list.classList.contains("open");
            closeAll();
            if (!isOpen) openList();
        });

        searchBtn.addEventListener("click", (e) => {
            e.preventDefault();
            findAndSelect();
        });

        search.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                findAndSelect();
            }
        });

        const onPriceFilterChange = () => {
            if (lastData) renderResult(lastData);
        };
        if (bestFilterEnabled) bestFilterEnabled.addEventListener("change", onPriceFilterChange);
        if (bestFilterOp) bestFilterOp.addEventListener("change", onPriceFilterChange);
        if (bestFilterPct) bestFilterPct.addEventListener("input", onPriceFilterChange);

        document.addEventListener("click", (e) => {
            const inShip = dropdown.contains(e.target);
            const inRace = raceDropdown.contains(e.target);
            const inGroup = groupDropdown.contains(e.target);
            const inMeta = metaDropdown.contains(e.target);
            if (!inShip && !inRace && !inGroup && !inMeta) closeAll();
        });

        updateHubIcon();

        const current = ships.find(s => String(s.id) === String(currentId));
        if (current) {
            setSelected(current);
        } else if (currentId) {
            loadRecipe(currentId, hubSelect.value);
        }
    }

    fetch(new URL("ships/", window.location.href).toString())
        .then(r => r.json())
        .then(data => {
            ships = data;
            init();
        })
        .catch(err => {
            console.error("ships fetch error:", err);
        });
})();
