class GameUI {
    constructor() {
        this.state = null;
        this.currentTab = 'shop';
        this.modalCallback = null;
        this.opsOffset = 0;
        this.opsLimit = 25;
        
        this.initElements();
        this.bindEvents();
        this.loadState();
    }
    
    initElements() {
        this.tabs = document.querySelectorAll('.tab');
        this.tabPanels = document.querySelectorAll('.tab-panel');
        this.advanceDayBtn = document.getElementById('advanceDayBtn');
        this.newGameBtn = document.getElementById('newGameBtn');
        this.resetAdaptationBtn = document.getElementById('resetAdaptationBtn');
        this.resetAdaptationPanelBtn = document.getElementById('resetAdaptationPanelBtn');
        this.orderForm = document.getElementById('orderForm');
        this.orderSupplier = document.getElementById('orderSupplier');
        this.supplierInfo = document.getElementById('supplierInfo');
        this.orderItems = document.getElementById('orderItems');
        this.orderTotal = document.getElementById('orderTotal');
        this.minOrderInfo = document.getElementById('minOrderInfo');
        this.submitOrderBtn = document.getElementById('submitOrderBtn');
        this.activeOrdersList = document.getElementById('activeOrdersList');
        this.productsGrid = document.getElementById('productsGrid');
        this.suppliersGrid = document.getElementById('suppliersGrid');
        this.recommendations = document.getElementById('recommendations');
        this.adaptationWeights = document.getElementById('adaptationWeights');
        this.adaptationLog = document.getElementById('adaptationLog');
        this.automationRules = document.getElementById('automationRules');
        this.automationLog = document.getElementById('automationLog');
        this.automationInfo = document.getElementById('automationInfo');
        this.reportsTableBody = document.querySelector('#reportsTable tbody');
        this.pnlGrid = document.getElementById('pnlGrid');
        this.toastContainer = document.getElementById('toastContainer');
        this.confirmModal = document.getElementById('confirmModal');
        this.modalTitle = document.getElementById('modalTitle');
        this.modalText = document.getElementById('modalText');
        this.modalConfirm = document.getElementById('modalConfirm');
        this.modalCancel = document.getElementById('modalCancel');
        
        this.charts = {
            cashProfit: null,
            revenue: null
        };
    }
    
    bindEvents() {
        this.tabs.forEach(tab => {
            tab.addEventListener('click', () => this.switchTab(tab.dataset.tab));
        });
        
        this.advanceDayBtn.addEventListener('click', () => this.advanceDay());
        document.getElementById('upgradeBtn').addEventListener('click', () => this.upgradeLevel());
        document.getElementById('reportClose').addEventListener('click', () => {
            document.getElementById('reportModal').classList.remove('active');
        });
        this.newGameBtn.addEventListener('click', () => this.confirmNewGame());
        this.resetAdaptationBtn.addEventListener('click', () => this.confirmResetAdaptation());
        this.resetAdaptationPanelBtn.addEventListener('click', () => this.confirmResetAdaptation());
        
        this.orderForm.addEventListener('submit', (e) => this.submitOrder(e));
        this.orderSupplier.addEventListener('change', () => this.updateOrderForm());
        
        this.modalConfirm.addEventListener('click', () => this.confirmModalAction(true));
        this.modalCancel.addEventListener('click', () => this.confirmModalAction(false));
        this.confirmModal.addEventListener('click', (e) => {
            if (e.target === this.confirmModal) this.confirmModalAction(false);
        });
        
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') this.closeModal();
        });
        document.getElementById('bulkDayBtn').addEventListener('click', () => this.advanceBulk());
        document.getElementById('withdrawBtn').addEventListener('click', () => this.openWithdraw());
        document.getElementById('withdrawCancel').addEventListener('click', () =>
            document.getElementById('withdrawModal').classList.remove('active'));
        document.getElementById('withdrawConfirm').addEventListener('click', () => this.confirmWithdraw());
        document.getElementById('productSearch').addEventListener('input', () => this.renderShop());
        document.getElementById('productCategory').addEventListener('change', () => this.renderShop());
        ['opsSearch', 'opsType', 'opsProduct', 'opsStore'].forEach(id => {
            document.getElementById(id).addEventListener('input', () => { this.opsOffset = 0; this.renderOperations(); });
            document.getElementById(id).addEventListener('change', () => { this.opsOffset = 0; this.renderOperations(); });
        });
        document.getElementById('opsPrev').addEventListener('click', () => {
            this.opsOffset = Math.max(0, this.opsOffset - this.opsLimit); this.renderOperations();
        });
        document.getElementById('opsNext').addEventListener('click', () => {
            this.opsOffset += this.opsLimit; this.renderOperations();
        });
    }
    
    async loadState() {
        try {
            const res = await fetch('/api/state');
            if (!res.ok) throw new Error('Failed to load state');
            this.state = await res.json();
            this.render();
        } catch (err) {
            this.showToast('Ошибка загрузки: ' + err.message, 'error');
        }
    }
    
    async apiCall(url, options = {}) {
        try {
            const res = await fetch(url, {
                headers: { 'Content-Type': 'application/json' },
                ...options
            });
            const data = await res.json();
            if (!res.ok) {
                throw new Error(data.detail || 'API error');
            }
            return data;
        } catch (err) {
            this.showToast(err.message, 'error');
            throw err;
        }
    }
    
    render() {
        if (!this.state) return;
        
        this.updateHeader();
        this.renderQuest();
        this.renderAchievements();
        this.renderCurrentTab();
    }
    
    updateHeader() {
        const s = this.state;
        
        document.getElementById('dayValue').textContent = s.day;
        document.getElementById('weekdayValue').textContent = s.day_name;
        document.getElementById('cashValue').textContent = this.formatMoney(Math.round(s.cash));
        document.getElementById('repValue').textContent = s.reputation;
        document.getElementById('repFill').style.width = s.reputation + '%';
        document.getElementById('profitValue').textContent = this.formatMoney(Math.round(s.total_profit));
        document.getElementById('playerValue').textContent = this.formatMoney(Math.round(s.player_money || 0));
        document.getElementById('seedValue').textContent = s.seed;
        
        const level = s.levels.find(l => l.is_current);
        if (level) {
            document.getElementById('levelBadge').textContent = `Уровень ${level.id}: ${level.name}`;
        }
        
        const nextLevel = s.levels.find(l => l.id === s.level + 1);
        if (nextLevel) {
            const revPct = Math.min(100, (s.total_revenue / nextLevel.revenue_threshold) * 100);
            const cashPct = Math.min(100, (s.cash / nextLevel.upgrade_cost) * 100);
            const pct = Math.min(revPct, cashPct);
            document.getElementById('progressFill').style.width = pct + '%';
            document.getElementById('progressText').textContent = 
                `До уровня «${nextLevel.name}»: выручка ${this.formatMoney(Math.round(s.total_revenue))} из ${this.formatMoney(nextLevel.revenue_threshold)} ₽, касса ${this.formatMoney(Math.round(s.cash))} из ${this.formatMoney(nextLevel.upgrade_cost)} ₽`;
        } else {
            document.getElementById('progressFill').style.width = '100%';
            document.getElementById('progressText').textContent = 'Максимальный уровень достигнут';
        }
        
        document.getElementById('capacityValue').textContent = `${s.capacity_used}/${s.capacity_total}`;
        const upgradeBtn = document.getElementById('upgradeBtn');
        const next = s.levels.find(l => l.id === s.level + 1);
        if (next && next.can_upgrade) {
            upgradeBtn.style.display = '';
            upgradeBtn.textContent = `Перейти: ${next.name} за ${this.formatMoney(next.upgrade_cost)} ₽`;
        } else {
            upgradeBtn.style.display = 'none';
        }
    }
    
    renderCurrentTab() {
        switch (this.currentTab) {
            case 'shop': this.renderShop(); break;
            case 'orders': this.renderOrders(); break;
            case 'analytics': this.renderAnalytics(); break;
            case 'operations': this.renderOperations(); break;
            case 'automation': this.renderAutomation(); break;
            case 'adaptation': this.renderAdaptation(); break;
            case 'assistant': this.renderAssistant(); break;
        }
    }
    
    switchTab(tabName) {
        this.currentTab = tabName;
        this.tabs.forEach(t => t.classList.toggle('active', t.dataset.tab === tabName));
        this.tabPanels.forEach(p => p.classList.toggle('active', p.id === tabName + 'Panel'));
        this.renderCurrentTab();
    }
    
    renderScene() {
        const s = this.state;
        const level = s.levels.find(l => l.is_current);
        const fillPct = Math.min(100, Math.round(s.capacity_used / s.capacity_total * 100));
        const customers = Math.max(3, Math.min(10, Math.round(level.base_traffic / 12 * (0.5 + s.reputation / 100))));
        const colors = ['#dd5f24', '#2e7d32', '#38618c', '#b03a5b', '#6a4c93', '#c98a1b'];
        const people = Array.from({length: customers}, (_, i) => {
            const x = 70 + i * 52, c = colors[i % colors.length];
            return `<g class="svg-person" style="animation-delay:${(i % 5) * 0.22}s">
                <circle cx="${x}" cy="252" r="10" fill="#f2c49b"/>
                <rect x="${x - 11}" y="263" width="22" height="34" rx="9" fill="${c}"/>
                <rect x="${x - 16}" y="282" width="10" height="14" rx="3" fill="#f4e3c2"/>
            </g>`;
        }).join('');
        const goods = ['#e4572e','#f2b134','#7fb069','#38618c','#b03a5b','#dd5f24','#2e7d32','#f2b134']
            .map((c, i) => `<rect x="${205 + (i % 4) * 34}" y="${168 + Math.floor(i / 4) * 34}" width="24" height="24" rx="5" fill="${c}"/>`).join('');
        const roof = ['#2e7d32', '#38618c', '#6a4c93', '#b03a5b'][s.level - 1];
        document.getElementById('scene').innerHTML = `
        <div class="scene-art">
        <svg viewBox="0 0 640 320" role="img" aria-label="Магазин и покупатели">
            <defs>
                <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="#bfe3f7"/><stop offset="1" stop-color="#fdf3df"/>
                </linearGradient>
                <pattern id="awn" width="44" height="20" patternUnits="userSpaceOnUse">
                    <rect width="22" height="20" fill="${roof}"/><rect x="22" width="22" height="20" fill="#ffffff"/>
                </pattern>
            </defs>
            <rect width="640" height="320" fill="url(#sky)"/>
            <circle cx="566" cy="52" r="30" fill="#ffd166"/>
            <g fill="#ffffff" opacity="0.9"><ellipse cx="105" cy="52" rx="46" ry="17"/><ellipse cx="140" cy="42" rx="34" ry="15"/>
            <ellipse cx="452" cy="40" rx="40" ry="14"/></g>
            <rect y="292" width="640" height="28" fill="#a8c686"/>
            <g><rect x="34" y="216" width="12" height="76" fill="#8a5a33"/><circle cx="40" cy="196" r="38" fill="#5d9c59"/></g>
            <g><rect x="592" y="226" width="12" height="66" fill="#8a5a33"/><circle cx="598" cy="208" r="32" fill="#6fae67"/></g>
            <rect x="170" y="92" width="300" height="202" rx="10" fill="#fff8ec" stroke="#d8c9a8" stroke-width="3"/>
            <rect x="158" y="70" width="324" height="34" rx="12" fill="${roof}"/>
            <text x="320" y="94" text-anchor="middle" font-size="24" font-weight="800" fill="#ffffff" font-family="sans-serif">${level.name.toUpperCase()}</text>
            <rect x="182" y="116" width="276" height="30" rx="8" fill="url(#awn)"/>
            <rect x="196" y="158" width="150" height="82" rx="8" fill="#dff1fb" stroke="#cbbd9c" stroke-width="3"/>
            ${goods}
            <rect x="382" y="168" width="62" height="126" rx="8" fill="#8a5a33"/>
            <rect x="392" y="180" width="42" height="52" rx="6" fill="#bfe3f7"/>
            <circle cx="434" cy="238" r="5" fill="#ffd166"/>
            ${people}
        </svg>
        </div>
        <div class="scene-side">
            <div class="scene-fact">👥 Сегодня придёт около <b>${level.base_traffic} покупателей</b>. Репутация <b>${s.reputation} из 100</b>: чем выше, тем больше спрос.</div>
            <div class="scene-fact">📦 Склад заполнен на <b>${fillPct}%</b> (${s.capacity_used} из ${s.capacity_total} шт вместе с заказами в пути).</div>
            <div class="scene-fact">🎯 Цель: ${s.levels[s.level] ? `вырасти до уровня «${s.levels[s.level].name}»` : 'вы построили торговую сеть, дальше рост прибыли и автоматизация'}.</div>
        </div>`;
        this.renderQuest();
    }

    renderAchievements() {
        const s = this.state; if (!s) return;
        const el = document.getElementById('achievements'); if (!el) return;
        const next = s.levels[s.level];
        let goal = '';
        if (next) {
            const cashPct = Math.min(100, Math.round(s.cash / next.upgrade_cost * 100));
            const revPct = Math.min(100, Math.round(s.total_revenue / next.revenue_threshold * 100));
            const pct = Math.min(cashPct, revPct);
            goal = `<div class="goal-box"><div class="goal-title">🎯 Цель: «${next.name}» — готово на ${pct}%</div>
            <div class="goal-bar"><div class="goal-fill" style="width:${pct}%"></div></div>
            <div class="goal-sub">Касса ${this.formatMoney(s.cash)} из ${this.formatMoney(next.upgrade_cost)} ₽ (${cashPct}%) · Выручка за всё время ${this.formatMoney(s.total_revenue)} из ${this.formatMoney(next.revenue_threshold)} ₽ (${revPct}%). Дальше: покупателей ${next.base_traffic} в день, склад ${next.capacity} шт${next.level===2?', автозаказ':next.level===3?', автопереоценка':', автозаказ без лимита'}.</div></div>`;
        } else {
            goal = `<div class="goal-box"><div class="goal-title">🏆 Торговая сеть построена. Дальше: рост прибыли и репутации.</div></div>`;
        }
        const auto = (s.automation_rules||[]).some(r => r.enabled);
        const items = [
            ['💰','Первая прибыль', s.total_profit > 0],
            ['🧾','Выручка 100 000 ₽', s.total_revenue >= 100000],
            ['🏪','Открыт магазин', s.level >= 2],
            ['🛒','Открыт супермаркет', s.level >= 3],
            ['🌆','Торговая сеть', s.level >= 4],
            ['⭐','Репутация 80', s.reputation >= 80],
            ['🤖','Автоматизация включена', !!auto],
            ['👛','Забрал деньги себе', s.player_money > 0],
        ];
        el.innerHTML = goal + '<div class="ach-row">' + items.map(([icon,name,ok]) =>
            `<span class="ach ${ok?'ach-on':'ach-off'}" title="${name}">${icon} ${name}</span>`).join('') + '</div>';
    }

    renderQuest() {
        const s = this.state;
        const stock = s.products.reduce((a, p) => a + p.qty, 0);
        const empty = s.products.filter(p => p.qty === 0).length;
        const incoming = s.products.reduce((a, p) => a + (p.incoming_qty || 0), 0);
        const lowStock = this.neededProducts().length > 0;
        const step1 = lowStock
            ? `Полки пустеют: на складе ${stock} шт${empty ? `, пустых товаров ${empty}` : ''}. Закажите товар.`
            : incoming > 0
                ? `Ещё ${incoming} шт уже едет от поставщика. Заказывать сейчас не нужно.`
                : `На полках ${stock} шт. Заказывать сейчас не нужно.`;
        document.getElementById('quest').innerHTML = `
            <div class="quest-title">Что делать сегодня, день ${s.day}</div>
            <div class="quest-steps">
                <button class="quest-step ${lowStock ? 'urgent' : ''}" id="questOrder">
                    <span class="quest-num">1</span>
                    <span><b>${lowStock ? 'Собрать заказ недостающего' : 'Товара хватает'}</b><small>${step1}</small></span>
                </button>
                <button class="quest-step" id="questPrices">
                    <span class="quest-num">2</span>
                    <span><b>Проверить цены</b><small>Цены на карточках товаров ниже. Дороже цена, меньше спрос, но больше наценка.</small></span>
                </button>
                <button class="quest-step quest-main" id="questAdvance">
                    <span class="quest-num">3</span>
                    <span><b>Следующий день</b><small>Ход стратегии: покупатели придут, товар продастся, увидите отчёт с прибылью.</small></span>
                </button>
            </div>`;
        document.getElementById('questOrder').addEventListener('click', () => lowStock ? this.reorderNeeded() : this.switchTab('orders'));
        document.getElementById('questPrices').addEventListener('click', () =>
            document.getElementById('productsGrid').scrollIntoView({behavior: 'smooth'}));
        document.getElementById('questAdvance').addEventListener('click', () => this.advanceDay());
    }

    neededProducts() {
        // Та же формула, что на сервере в _needed_items: шаг дня и сборщик заказа не противоречат друг другу
        const s = this.state;
        const traffic = (s.levels[s.level - 1] || {}).base_traffic || 60;
        if (s.capacity_total - s.capacity_used <= 0) return [];
        return s.products.filter(p => {
            const expected = Math.max(1, Math.round((p.base_demand || 5) * traffic / 60));
            const daily = Math.min(p.yesterday_sales || expected, Math.round(expected * 1.5));
            const effective = p.qty + (p.incoming_qty || 0);
            return effective < daily * 2;
        });
    }

    async reorderNeeded() {
        // Один клик только собирает заказ: ничего не оплачивается само.
        // Игрок правит количества, выбирает поставщика и сам отправляет заказ.
        try {
            const preview = await this.apiCall('/api/orders/reorder-preview');
            if (!preview.items.length) {
                this.showToast('Сейчас ничего дозаказывать не нужно: все товары в наличии с запасом.', 'info');
                return;
            }
            this.switchTab('orders');
            if (!this.orderSupplier.value) this.orderSupplier.value = 'distplus';
            this.renderOrderForm();
            preview.items.forEach(item => {
                const input = document.querySelector(`#orderItems input[data-product-id="${item.product_id}"]`);
                if (input) input.value = item.qty;
            });
            this.updateOrderTotal();
            this.showToast(`Собрал заказ недостающего: ${preview.items.length} позиций, количества уже посчитаны с запасом на 5 дней продаж. Добавьте или убавьте, выберите поставщика и нажмите «Оплатить и отправить заказ». Деньги спишутся только после этого.`,
                'info', 10000);
            document.getElementById('orderForm').scrollIntoView({behavior: 'smooth'});
        } catch (err) { /* тост уже показан */ }
    }

    renderShop() {
        this.renderScene();
        const needed = this.neededProducts();
        const reorderBtn = document.getElementById('reorderBtn');
        if (needed.length > 0) {
            reorderBtn.style.display = '';
            reorderBtn.innerHTML = `<span class="reorder-btn-icon">🚚</span>
                <span class="reorder-btn-text"><b>Заказать недостающее</b>
                <small>${needed.length} позиций соберутся в заказ · количества и поставщика поправите сами</small></span>
                <span class="reorder-btn-arrow">›</span>`;
            reorderBtn.onclick = () => this.reorderNeeded();
        } else {
            reorderBtn.style.display = 'none';
        }
        const catSelect = document.getElementById('productCategory');
        if (catSelect.options.length === 1) {
            this.state.categories.forEach(c => {
                const o = document.createElement('option'); o.value = c; o.textContent = c;
                catSelect.appendChild(o);
            });
        }
        const query = document.getElementById('productSearch').value.trim().toLowerCase();
        const category = catSelect.value;
        this.productsGrid.innerHTML = '';
        const visible = this.state.products.filter(p =>
            (!query || p.name.toLowerCase().includes(query)) &&
            (!category || p.category === category));
        if (visible.length === 0) {
            this.productsGrid.innerHTML = '<p class="empty-note">Товары по этому поиску и фильтру не нашлись.</p>';
        }
        visible.forEach(p => {
            const card = document.createElement('div');
            card.className = 'product-card' + (p.warnings.length > 0 ? ' warning' : '');
            
            const expiryText = p.nearest_expiry ? `${p.nearest_expiry - this.state.day} дн` : '—';
            const daysStock = p.days_of_stock !== null ? p.days_of_stock.toFixed(1) : '—';
            
            const icons = {bread:'🍞', milk:'🥛', eggs:'🥚', cheese:'🧀', sausage:'🥓',
                coffee:'☕', tea:'🍵', sugar:'🧂', pasta:'🍝', chocolate:'🍫', juice:'🧃', water:'💧'};
            const stockState = p.qty === 0 ? ['empty', 'Нет в наличии']
                : (p.days_of_stock !== null && p.days_of_stock < 1.5) ? ['low', 'Заканчивается']
                : ['ok', 'В наличии'];
            const warn = p.warnings.length
                ? `<div class="product-warning">⚠ ${p.warnings.join('. ')}</div>` : '';
            card.innerHTML = `
                <div class="product-head">
                    <div class="product-icon">${icons[p.id] || '🛒'}</div>
                    <div>
                        <div class="product-name">${p.name}</div>
                        <div class="product-category">${p.category}</div>
                    </div>
                    <span class="stock-badge ${stockState[0]}">${stockState[1]}</span>
                </div>
                <div class="product-stock">
                    <b>${p.qty} шт</b> на полке
                    <span>вчера продано ${p.yesterday_sales} шт</span>
                </div>
                <div class="stock-bar"><div style="width:${Math.min(100, p.qty * 3)}%"></div></div>
                ${warn}
                <div class="price-row">
                    <label>Цена продажи, ₽
                        <input type="number" step="1" min="1" max="${(p.base_sell_price * 10).toFixed(0)}"
                            value="${p.sell_price.toFixed(0)}" data-product-id="${p.id}" class="price-input">
                    </label>
                    <span class="margin-badge">наценка ${p.markup_pct.toFixed(0)}%</span>
                </div>
                <details class="product-details">
                    <summary>Подробнее о товаре</summary>
                    <div>Закупочная цена в среднем: ${this.formatMoney(p.avg_buy_price)} ₽</div>
                    <div>Ближайший срок годности: через ${expiryText}</div>
                    <div>Едет от поставщика: ${p.incoming_qty || 0} шт</div>
                    <div>Запаса хватит примерно на ${daysStock} дн</div>
                </details>
                <button class="btn btn-secondary quick-order-btn" data-product-id="${p.id}">🚚 Заказать ещё</button>
            `;
            
            this.productsGrid.appendChild(card);
        });
        
        document.querySelectorAll('.price-input').forEach(input => {
            input.addEventListener('change', (e) => this.updatePrice(e.target.dataset.productId, parseFloat(e.target.value)));
        });
        
        document.querySelectorAll('.quick-order-btn').forEach(btn => {
            btn.addEventListener('click', () => this.quickOrder(btn.dataset.productId));
        });
    }
    
    renderOrders() {
        this.renderSuppliers();
        this.renderOrderForm();
        this.renderActiveOrders();
    }
    
    renderSuppliers() {
        this.suppliersGrid.innerHTML = '';
        
        this.state.suppliers.forEach(s => {
            const card = document.createElement('div');
            card.className = 'supplier-card';
            
            const pricesHtml = Object.entries(s.prices).map(([pid, price]) => {
                const prod = this.state.products.find(p => p.id === pid);
                return `<div class="supplier-price-row"><span>${prod?.name || pid}</span><span>${this.formatMoney(price)} ₽</span></div>`;
            }).join('');
            
            const supIcons = {optibase:'🏭', freshprod:'🥬', distplus:'🚚'};
            const supBadges = {optibase:'💸 Самый дешёвый', freshprod:'⚡ Быстрый и свежий', distplus:'🎁 Скидка за объём'};
            card.innerHTML = `
                <div class="supplier-head">
                    <div class="supplier-icon">${supIcons[s.id] || '🚚'}</div>
                    <div>
                        <div class="supplier-name">${s.name}</div>
                        <div class="supplier-badge">${supBadges[s.id] || ''}</div>
                    </div>
                </div>
                <div class="supplier-terms">
                    <div class="supplier-term">
                        <span class="supplier-term-label">Цены к базовым</span>
                        <span class="supplier-term-value">x${s.price_mult}</span>
                    </div>
                    <div class="supplier-term">
                        <span class="supplier-term-label">Доставка</span>
                        <span class="supplier-term-value">${s.delivery_days} дн</span>
                    </div>
                    <div class="supplier-term">
                        <span class="supplier-term-label">Мин. заказ</span>
                        <span class="supplier-term-value">${this.formatMoney(s.min_order)} ₽</span>
                    </div>
                    <div class="supplier-term">
                        <span class="supplier-term-label">Скидка</span>
                        <span class="supplier-term-value">${s.discount_percent ? s.discount_percent * 100 + '% от ' + this.formatMoney(s.discount_threshold) : '—'}</span>
                    </div>
                </div>
                <details class="supplier-details"><summary>Цены на сегодня по всем товарам</summary>
                <div class="supplier-prices">${pricesHtml}</div></details>
                <button class="btn btn-primary choose-supplier-btn" data-supplier-id="${s.id}">Заказать у этого поставщика</button>
            `;
            
            this.suppliersGrid.appendChild(card);
        });
        
        document.querySelectorAll('.choose-supplier-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                this.orderSupplier.value = btn.dataset.supplierId;
                this.renderOrderForm();
                document.getElementById('orderForm').scrollIntoView({behavior: 'smooth'});
            });
        });
        const selectedSupplier = this.orderSupplier.value;
        this.orderSupplier.innerHTML = '<option value="">Выберите поставщика</option>' +
            this.state.suppliers.map(s => `<option value="${s.id}">${s.name}</option>`).join('');
        if (selectedSupplier) { this.orderSupplier.value = selectedSupplier; this.renderOrderForm(); }
    }
    
    renderOrderForm() {
        const supplierId = this.orderSupplier.value;
        const supplier = this.state.suppliers.find(s => s.id === supplierId);
        
        if (!supplier) {
            this.supplierInfo.textContent = 'Сначала выберите поставщика, появятся товары и цены на сегодня.';
            this.orderItems.innerHTML = '';
            this.orderTotal.textContent = '0';
            this.minOrderInfo.textContent = '';
            this.submitOrderBtn.disabled = true;
            return;
        }
        
        this.supplierInfo.textContent = `Доставка: ${supplier.delivery_days} дн | Мин. заказ: ${this.formatMoney(supplier.min_order)} ₽${supplier.discount_percent ? ` | Скидка ${supplier.discount_percent * 100}% от ${this.formatMoney(supplier.discount_threshold)} ₽` : ''}`;
        this.minOrderInfo.textContent = `Мин. заказ: ${this.formatMoney(supplier.min_order)} ₽`;
        
        const icons = {bread:'🍞', milk:'🥛', eggs:'🥚', cheese:'🧀', sausage:'🥓',
            coffee:'☕', tea:'🍵', sugar:'🧂', pasta:'🍝', chocolate:'🍫', juice:'🧃', water:'💧'};
        const prevQty = {};
        document.querySelectorAll('#orderItems input').forEach(inp => {
            prevQty[inp.dataset.productId] = parseInt(inp.value) || 0;
        });
        this.orderItems.innerHTML = this.state.products.map(p => `
            <div class="order-item-input">
                <div class="order-item-icon">${icons[p.id] || '🛒'}</div>
                <div class="order-item-info">
                    <b>${p.name}</b>
                    <small>на полке ${p.qty} шт · закупка ${this.formatMoney(supplier.prices[p.id] || 0)} ₽</small>
                </div>
                <div class="qty-stepper">
                    <button type="button" class="qty-btn" data-delta="-5" data-product-id="${p.id}">−</button>
                    <input type="number" min="0" step="1" value="${prevQty[p.id] || 0}" data-product-id="${p.id}" data-price="${supplier.prices[p.id] || 0}">
                    <button type="button" class="qty-btn" data-delta="5" data-product-id="${p.id}">+</button>
                </div>
            </div>
        `).join('');
        document.querySelectorAll('.qty-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const input = document.querySelector(`#orderItems input[data-product-id="${btn.dataset.productId}"]`);
                input.value = Math.max(0, (parseInt(input.value) || 0) + parseInt(btn.dataset.delta));
                this.updateOrderTotal();
            });
        });
        
        document.querySelectorAll('#orderItems input').forEach(input => {
            input.addEventListener('input', () => this.updateOrderTotal());
        });
        
        this.updateOrderTotal();
    }
    
    updateOrderForm() {
        this.renderOrderForm();
    }
    
    updateOrderTotal() {
        const supplierId = this.orderSupplier.value;
        const supplier = this.state.suppliers.find(s => s.id === supplierId);
        if (!supplier) return;
        
        let total = 0;
        document.querySelectorAll('#orderItems input').forEach(input => {
            const qty = parseInt(input.value) || 0;
            const price = parseFloat(input.dataset.price) || 0;
            total += qty * price;
        });
        
        let discount = 0;
        if (supplier.discount_threshold > 0 && total >= supplier.discount_threshold) {
            discount = total * supplier.discount_percent;
            total -= discount;
        }
        
        this.orderTotal.textContent = this.formatMoney(total);
        const orderQty = [...document.querySelectorAll('#orderItems input')]
            .reduce((a, inp) => a + (parseInt(inp.value) || 0), 0);
        const freeSpace = this.state.capacity_total - this.state.capacity_used;
        const hints = [`Приедет в день ${this.state.day + supplier.delivery_days}`,
            `Склад: свободно ${freeSpace} шт, в заказе ${orderQty} шт`];
        if (discount > 0) hints.push(`Скидка за объём: −${this.formatMoney(Math.round(discount))} ₽`);
        else if (supplier.discount_threshold > 0 && total > 0 && total < supplier.discount_threshold)
            hints.push(`Добавьте ещё на ${this.formatMoney(Math.ceil(supplier.discount_threshold - total))} ₽ и будет скидка ${supplier.discount_percent * 100}%`);
        if (total > 0 && total < supplier.min_order)
            hints.push(`⚠ Добавьте ещё на ${this.formatMoney(Math.ceil(supplier.min_order - total))} ₽ до минимальной суммы поставщика`);
        if (orderQty > freeSpace)
            hints.push(`⚠ Не влезает на склад: уберите ${orderQty - freeSpace} шт`);
        if (total > this.state.cash)
            hints.push(`⚠ Не хватает денег в кассе: нужно ${this.formatMoney(Math.round(total))} ₽, есть ${this.formatMoney(Math.round(this.state.cash))} ₽`);
        this.minOrderInfo.textContent = hints.join(' · ');
        this.submitOrderBtn.disabled = total < supplier.min_order || total > this.state.cash || orderQty > freeSpace || orderQty === 0;
    }
    
    async submitOrder(e) {
        e.preventDefault();
        
        const supplierId = this.orderSupplier.value;
        const items = [];
        
        document.querySelectorAll('#orderItems input').forEach(input => {
            const qty = parseInt(input.value) || 0;
            if (qty > 0) {
                items.push({ product_id: input.dataset.productId, qty });
            }
        });
        
        if (items.length === 0) {
            this.showToast('Добавьте хотя бы один товар', 'warning');
            return;
        }
        
        try {
            await this.apiCall('/api/orders', {
                method: 'POST',
                body: JSON.stringify({ supplier_id: supplierId, items })
            });
            this.showToast('Заказ отправлен', 'success');
            this.orderForm.reset();
            await this.loadState();
        } catch (err) {
        }
    }
    
    renderActiveOrders() {
        this.activeOrdersList.innerHTML = '';
        
        if (this.state.orders.length === 0) {
            this.activeOrdersList.innerHTML = '<p style="color: var(--text-muted); text-align: center; padding: 20px;">Нет активных заказов</p>';
            return;
        }
        
        this.state.orders.forEach(order => {
            const card = document.createElement('div');
            card.className = 'order-card';
            
            const itemsText = order.items.map(i => {
                const prod = this.state.products.find(p => p.id === i.product_id);
                return `${prod?.name || i.product_id} × ${i.qty}`;
            }).join(', ');
            
            card.innerHTML = `
                <div class="order-info">
                    <div class="order-supplier">${(this.state.suppliers.find(x => x.id === order.supplier_id) || {}).name || order.supplier_id}</div>
                    <div class="order-items-list">${itemsText}</div>
                </div>
                <div class="order-meta">
                    <span class="order-arrive">Прибытие: день ${order.arrive_day}</span>
                    <span class="order-cost">${this.formatMoney(order.total_cost)} ₽</span>
                </div>
                <div class="order-actions">
                    <button class="btn btn-secondary btn-small edit-order-btn" data-order-id="${order.id}">✏ Изменить количества</button>
                    <button class="btn btn-danger btn-small cancel-order-btn" data-order-id="${order.id}">Отменить</button>
                </div>
            `;
            
            this.activeOrdersList.appendChild(card);
        });
        
        document.querySelectorAll('.cancel-order-btn').forEach(btn => {
            btn.addEventListener('click', () => this.cancelOrder(btn.dataset.orderId));
        });
        document.querySelectorAll('.edit-order-btn').forEach(btn => {
            btn.addEventListener('click', () => this.editOrder(btn.dataset.orderId));
        });
    }
    
    async editOrder(orderId) {
        const order = this.state.orders.find(o => String(o.id) === String(orderId));
        if (!order) return;
        if (!confirm('Изменить заказ? Деньги вернутся в кассу, а позиции откроются в форме, где можно поправить количества и оформить заново.')) return;
        try {
            await this.apiCall(`/api/orders/${orderId}/cancel`, { method: 'POST' });
            await this.loadState();
            this.orderSupplier.value = order.supplier_id;
            this.renderOrderForm();
            order.items.forEach(item => {
                const input = document.querySelector(`#orderItems input[data-product-id="${item.product_id}"]`);
                if (input) input.value = item.qty;
            });
            this.updateOrderTotal();
            this.showToast('Заказ отменён, деньги возвращены. Поправьте количества в форме и нажмите «Отправить заказ».', 'info', 8000);
            document.getElementById('orderForm').scrollIntoView({behavior: 'smooth'});
        } catch (err) { /* тост уже показан */ }
    }

    async cancelOrder(orderId) {
        if (!confirm('Отменить заказ? Деньги вернутся на кассу.')) return;
        
        try {
            await this.apiCall(`/api/orders/${orderId}/cancel`, { method: 'POST' });
            this.showToast('Заказ отменён, деньги возвращены', 'success');
            await this.loadState();
        } catch (err) {
        }
    }
    
    async updatePrice(productId, price) {
        try {
            await this.apiCall('/api/prices', {
                method: 'POST',
                body: JSON.stringify({ product_id: productId, price })
            });
            this.showToast('Цена обновлена', 'success');
            await this.loadState();
        } catch (err) {
            await this.loadState();
        }
    }
    
    async quickOrder(productId) {
        const product = this.state.products.find(p => p.id === productId);
        this.switchTab('orders');
        this.orderSupplier.value = 'distplus';
        this.renderOrderForm();
        const input = document.querySelector(`#orderItems input[data-product-id="${productId}"]`);
        if (input && product) {
            const suggested = Math.max(15, (product.yesterday_sales || 10) * 3);
            input.value = suggested;
            this.updateOrderTotal();
            input.focus();
            this.showToast(`Быстрый заказ: ${product.name} × ${suggested} у «Дистрибьютор Плюс» (доставка 1 день). Проверьте итог и минимальную сумму, при необходимости добавьте товары.`, 'info', 7000);
        }
    }

    async advanceDay() {
        this.advanceDayBtn.disabled = true;
        this.advanceDayBtn.textContent = 'Торговля идёт...';
        
        try {
            const result = await this.apiCall('/api/day/advance', { method: 'POST' });
            this.showDayReport(result);
            await this.loadState();
        } catch (err) {
        } finally {
            this.advanceDayBtn.disabled = false;
            this.advanceDayBtn.textContent = '▶ Следующий день';
        }
    }
    
    showDayReport(report) {
        const f = report.demand_factors || {};
        const factorRows = [
            ['День недели', f.weekday], ['Событие', f.event],
            ['Цены (средний множитель спроса)', f.price],
            ['Репутация', f.reputation], ['Адаптация категорий', f.adaptation],
        ].filter(([, v]) => v !== undefined)
         .map(([k, v]) => `<tr><td>${k}</td><td>×${Number(v).toFixed(2)}</td></tr>`).join('');
        const salesRows = Object.entries(report.sales || {})
            .filter(([, q]) => q > 0).sort((a, b) => b[1] - a[1])
            .map(([pid, q]) => {
                const p = (this.state?.products || []).find(x => x.id === pid);
                return `<span class="sale-chip">${p ? p.name : pid}: ${q} шт</span>`;
            }).join('') || '<span class="sale-chip">Продаж не было</span>';
        const actionRows = (report.automation_actions || []).map(a => {
            if (a.type === 'autoorder') return `<li>Автозаказ: ${a.product_name || a.product_id} × ${a.qty} у поставщика «${a.supplier_name || a.supplier_id}» за ${this.formatMoney(a.cost)} ₽, прибытие в день ${a.arrive_day}</li>`;
            if (a.type === 'autoprice') return `<li>Автопереоценка: ${a.product_name || a.product_id} ${this.formatMoney(a.old_price)} → ${this.formatMoney(a.new_price)} ₽. ${a.reason}</li>`;
            if (a.type === 'arrival') return `<li>Заказ прибыл на склад и готов к продаже</li>`;
            if (a.type === 'autoorder_skipped') return `<li>Автозаказ пропущен: ${a.reason}</li>`;
            return '';
        }).join('');
        document.getElementById('reportTitle').textContent =
            `День ${report.day} завершён: ${report.event?.name || 'Обычный день'}. Начался день ${report.day + 1}`;
        document.getElementById('reportBody').innerHTML = `
            ${report.rent_paid ? '' : '<p class="report-alert">Не хватило денег на аренду, репутация пострадала.</p>'}
            <table class="report-table">
                <tr><td>Выручка</td><td>${this.formatMoney(report.revenue)} ₽</td></tr>
                <tr><td>Себестоимость проданного</td><td>-${this.formatMoney(report.cogs)} ₽</td></tr>
                <tr><td>Аренда</td><td>-${this.formatMoney(report.rent)} ₽</td></tr>
                <tr><td>Списания просрочки</td><td>-${this.formatMoney(report.writeoffs)} ₽</td></tr>
                <tr class="report-total"><td>Чистая прибыль дня</td><td>${this.formatMoney(report.net_profit)} ₽</td></tr>
                <tr><td>Продано / упущено из-за пустых полок</td><td>${report.sold_qty} / ${report.missed_qty} шт</td></tr>
                <tr><td>Изменение репутации</td><td>${report.rep_change > 0 ? '+' : ''}${report.rep_change}</td></tr>
            </table>
            <h4>Что продалось</h4><div class="sale-chips">${salesRows}</div>
            <h4>Почему спрос был таким: множители дня</h4>
            <table class="report-table">${factorRows}</table>
            ${actionRows ? `<h4>Автоматизация и поставки</h4><ul class="report-actions">${actionRows}</ul>` : ''}
        `;
        document.getElementById('reportModal').classList.add('active');
    }

    upgradeLevel() {
        const next = this.state.levels[this.state.level];
        if (!next) return;
        this.showModal(`Перейти на уровень «${next.name}»?`,
            `С кассы спишется ${this.formatMoney(next.upgrade_cost)} ₽, в кассе останется ${this.formatMoney(Math.round(this.state.cash - next.upgrade_cost))} ₽. Взамен: поток ${next.base_traffic} покупателей в день, склад ${next.capacity} шт, аренда вырастет до ${this.formatMoney(next.rent)} ₽ в день и откроются новые возможности автоматизации.`,
            async (confirmed) => {
                if (!confirmed) return;
                try {
                    await this.apiCall('/api/level/upgrade', { method: 'POST' });
                    await this.loadState();
                    if (this.state.level === 4) {
                        this.showModal('🏆 Торговая сеть построена!',
                            `Вы прошли путь от ларька до торговой сети за ${this.state.day} игровых дней. Выручка за игру: ${this.formatMoney(Math.round(this.state.total_revenue))} ₽, чистая прибыль: ${this.formatMoney(Math.round(this.state.total_profit))} ₽, забрано себе: ${this.formatMoney(Math.round(this.state.player_money || 0))} ₽. Дальше можно развивать сеть, забирать прибыль себе или начать новую игру с другим сидом.`,
                            () => {});
                    } else {
                        this.showToast('Уровень повышен. Открылись новые возможности, проверьте вкладку «Автоматизация».', 'success', 6000);
                    }
                } catch (err) { /* ошибка уже показана тостом */ }
            });
    }

    async advanceBulk() {
        const stock = this.state.products.reduce((a, p) => a + p.qty + (p.incoming_qty || 0), 0);
        const dailySales = this.state.products.reduce((a, p) => a + (p.yesterday_sales || 0), 0);
        const daysLeft = dailySales > 0 ? Math.floor(stock / dailySales) : 99;
        const warn = daysLeft < 7 ? ` Внимание: товара с учётом едущих заказов хватит примерно на ${daysLeft} дн., полки могут опустеть, репутация упадёт. Сначала дозакажите недостающее.` : '';
        this.showModal('+7 дней',
            'Пройти 7 игровых дней подряд одним ходом? Продажи, поставки, аренда, автоматизация и адаптация отработают каждый день, все операции попадут в журнал.' + warn,
            async (confirmed) => {
                if (!confirmed) return;
                try {
                    const result = await this.apiCall('/api/day/advance-bulk', {
                        method: 'POST', body: JSON.stringify({ days: 7 })
                    });
                    const revenue = result.days.reduce((a, d) => a + d.revenue, 0);
                    const profit = result.days.reduce((a, d) => a + d.net_profit, 0);
                    this.showToast(`Прожито 7 дней. Выручка ${this.formatMoney(revenue)} ₽, чистая прибыль ${this.formatMoney(profit)} ₽. Детали во вкладках «Аналитика» и «Операции».`,
                        profit >= 0 ? 'success' : 'warning', 9000);
                    await this.loadState();
                } catch (err) { /* тост уже показан */ }
            });
    }

    openWithdraw() {
        const s = this.state;
        document.getElementById('withdrawInfo').textContent =
            `Чистая прибыль за всё время: ${this.formatMoney(s.total_profit)} ₽. Уже забрано: ${this.formatMoney(s.player_money || 0)} ₽. ` +
            `В кассе магазина: ${this.formatMoney(s.cash)} ₽. Доступно забрать сейчас: ${this.formatMoney(s.withdraw_available || 0)} ₽. ` +
            'Деньги игрока учитываются отдельно и не смешиваются с кассой магазина, но вывод уменьшает кассу и замедляет переход на следующий уровень.';
        document.getElementById('withdrawAmount').value = Math.min(5000, Math.floor(s.withdraw_available || 0));
        document.getElementById('withdrawModal').classList.add('active');
    }

    async confirmWithdraw() {
        const amount = parseFloat(document.getElementById('withdrawAmount').value);
        if (!amount || amount <= 0) { this.showToast('Введите сумму больше нуля', 'warning'); return; }
        try {
            const result = await this.apiCall('/api/withdraw', {
                method: 'POST', body: JSON.stringify({ amount })
            });
            document.getElementById('withdrawModal').classList.remove('active');
            this.showToast(`Забрано себе ${this.formatMoney(result.amount)} ₽. Операция записана в журнал.`, 'success', 6000);
            await this.loadState();
        } catch (err) { /* тост уже показан */ }
    }

    async renderOperations() {
        const productSelect = document.getElementById('opsProduct');
        if (productSelect.options.length === 1 && this.state) {
            this.state.products.forEach(p => {
                const o = document.createElement('option'); o.value = p.id; o.textContent = p.name;
                productSelect.appendChild(o);
            });
        }
        const params = new URLSearchParams({
            search: document.getElementById('opsSearch').value.trim(),
            type: document.getElementById('opsType').value,
            product_id: productSelect.value,
            store: document.getElementById('opsStore').value,
            limit: this.opsLimit, offset: this.opsOffset,
        });
        let data;
        try {
            const res = await fetch('/api/operations?' + params);
            data = await res.json();
        } catch (err) {
            this.showToast('Не удалось загрузить операции', 'error');
            return;
        }
        const labels = {opening_cash:'💵 Стартовый капитал', opening_stock:'📦 Стартовый запас',
            order_payment:'🚚 Оплата заказа', delivery:'📥 Поставка', sale:'🛒 Продажа',
            writeoff:'🗑 Списание', rent:'🏠 Аренда', withdraw:'👛 Вывод игроку',
            upgrade:'⬆ Расширение', order_refund:'↩ Возврат за заказ'};
        const prodIcons = {bread:'🍞',milk:'🥛',eggs:'🥚',cheese:'🧀',sausage:'🥓',coffee:'☕',tea:'🍵',sugar:'🧂',pasta:'🍝',chocolate:'🍫',juice:'🧃',water:'💧'};
        const tbody = document.querySelector('#opsTable tbody');
        tbody.innerHTML = data.items.length === 0
            ? '<tr><td colspan="10" class="empty-note">Операции по этим фильтрам не нашлись.</td></tr>'
            : data.items.map(op => `<tr>
                <td><span class="op-day">${op.day}</span></td>
                <td><span class="op-badge op-${op.type}">${labels[op.type] || op.type}</span></td><td>${op.store}</td>
                <td>${op.product_name ? (prodIcons[op.product_id] || '') + ' ' + op.product_name : '-'}</td><td>${op.qty || '-'}</td>
                <td>${op.unit_price ? this.formatMoney(op.unit_price) : '-'}</td>
                <td>${this.formatMoney(op.amount)}</td>
                <td class="${op.cash_delta >= 0 ? 'positive' : 'negative'}">${op.cash_delta > 0 ? '+' : ''}${this.formatMoney(op.cash_delta)}</td>
                <td>${op.stock_delta > 0 ? '+' : ''}${op.stock_delta || '-'}</td>
                <td class="ops-note">${op.note}</td></tr>`).join('');
        const from = data.total === 0 ? 0 : this.opsOffset + 1;
        const to = Math.min(data.total, this.opsOffset + this.opsLimit);
        document.getElementById('opsPageInfo').textContent =
            `Операции ${from}-${to} из ${data.total}, сумма по фильтру ${this.formatMoney(data.amount_sum)} ₽`;
        document.getElementById('opsPrev').disabled = this.opsOffset === 0;
        document.getElementById('opsNext').disabled = to >= data.total;
        const r = data.reconciliation;
        const stockOk = Object.keys(r.stock_diff).length === 0;
        document.getElementById('reconciliation').innerHTML = `
            <div class="recon-card"><span>✅ Касса по операциям</span><b>${this.formatMoney(r.cash_by_operations)} ₽</b>
                <small>фактически ${this.formatMoney(r.cash_actual)} ₽, расхождение ${this.formatMoney(r.cash_diff)} ₽</small></div>
            <div class="recon-card"><span>👛 Забрано игроком по операциям</span><b>${this.formatMoney(r.player_money_by_operations)} ₽</b>
                <small>учтено отдельно ${this.formatMoney(r.player_money_actual)} ₽, расхождение ${this.formatMoney(r.player_money_diff)} ₽</small></div>
            <div class="recon-card"><span>📦 Остатки по операциям</span><b>${stockOk ? 'Сходятся со складом' : 'Есть расхождение'}</b>
                <small>всего операций в журнале: ${r.operations_count}</small></div>`;
    }

    confirmNewGame() {
        this.showModal('Новая игра', 'Начать новую игру? Текущий прогресс будет потерян. Можно указать новый сид (оставьте пустым для случайного).', async (confirmed) => {
            if (!confirmed) return;
            const seed = prompt('Введите сид (число) или оставьте пустым:');
            try {
                await this.apiCall('/api/game/reset', {
                    method: 'POST',
                    body: JSON.stringify({ seed: seed ? parseInt(seed) : null })
                });
                this.showToast('Новая игра начата', 'success');
                await this.loadState();
            } catch (err) {}
        });
    }
    
    confirmResetAdaptation() {
        this.showModal('Сброс адаптации', 'Сбросить веса адаптации к 1.0? Это действие запишется в журнал.', async (confirmed) => {
            if (!confirmed) return;
            try {
                await this.apiCall('/api/adaptation/reset', { method: 'POST' });
                this.showToast('Веса адаптации сброшены', 'success');
                await this.loadState();
            } catch (err) {}
        });
    }
    
    showModal(title, text, callback) {
        this.modalTitle.textContent = title;
        this.modalText.textContent = text;
        this.modalCallback = callback;
        this.confirmModal.classList.add('active');
    }
    
    closeModal() {
        this.confirmModal.classList.remove('active');
        this.modalCallback = null;
        this.opsOffset = 0;
        this.opsLimit = 25;
    }
    
    confirmModalAction(confirmed) {
        if (this.modalCallback) {
            this.modalCallback(confirmed);
        }
        this.closeModal();
    }
    
    renderAnalytics() {
        this.renderCharts();
        this.renderReportsTable();
        this.renderPnL();
    }
    
    renderCharts() {
        const reports = this.state.reports;
        if (reports.length === 0) return;
        
        const labels = reports.map(r => `Д${r.day}`);
        const cashData = [];
        let runningCash = 100000;
        const profitData = [];
        const revenueData = [];
        
        reports.forEach(r => {
            runningCash += r.net_profit;
            cashData.push(r.cash_after !== null && r.cash_after !== undefined ? r.cash_after : runningCash);
            profitData.push(r.net_profit);
            revenueData.push(r.revenue);
        });
        
        this.drawChart('chartCashProfit', labels, [
            { label: 'Касса', data: cashData, color: '#2e7d32', fill: false },
            { label: 'Чистая прибыль', data: profitData, color: '#e65100', fill: false }
        ]);
        
        this.drawChart('chartRevenue', labels, [
            { label: 'Выручка', data: revenueData, color: '#2e7d32', fill: true }
        ]);
    }
    
    drawChart(canvasId, labels, datasets) {
        const canvas = document.getElementById(canvasId);
        const ctx = canvas.getContext('2d');
        const dpr = window.devicePixelRatio || 1;
        const rect = canvas.getBoundingClientRect();
        canvas.width = rect.width * dpr;
        canvas.height = rect.height * dpr;
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, canvas.width / dpr, canvas.height / dpr);
        
        const width = canvas.width / dpr;
        const height = canvas.height / dpr;
        const padding = 50;
        const chartWidth = width - padding * 2;
        const chartHeight = height - padding * 2;
        
        const allValues = datasets.flatMap(d => d.data);
        const minVal = Math.min(...allValues);
        const maxVal = Math.max(...allValues);
        const range = maxVal - minVal || 1;
        
        ctx.strokeStyle = '#e0e0e0';
        ctx.lineWidth = 1;
        
        for (let i = 0; i <= 5; i++) {
            const y = padding + (i / 5) * chartHeight;
            ctx.beginPath();
            ctx.moveTo(padding, y);
            ctx.lineTo(width - padding, y);
            ctx.stroke();
            
            const val = maxVal - (i / 5) * range;
            ctx.fillStyle = '#6b6b6b';
            ctx.font = '10px var(--font-mono)';
            ctx.textAlign = 'right';
            ctx.fillText(this.formatMoneyShort(val), padding - 8, y + 3);
        }
        
        const stepX = chartWidth / (labels.length - 1 || 1);
        
        datasets.forEach(ds => {
            ctx.beginPath();
            ctx.strokeStyle = ds.color;
            ctx.lineWidth = 2;
            
            ds.data.forEach((val, i) => {
                const x = padding + i * stepX;
                const y = padding + (1 - (val - minVal) / range) * chartHeight;
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();
            
            if (ds.fill) {
                ctx.fillStyle = ds.color + '20';
                ctx.lineTo(padding + (ds.data.length - 1) * stepX, height - padding);
                ctx.lineTo(padding, height - padding);
                ctx.closePath();
                ctx.fill();
            }
            
            ds.data.forEach((val, i) => {
                const x = padding + i * stepX;
                const y = padding + (1 - (val - minVal) / range) * chartHeight;
                ctx.fillStyle = ds.color;
                ctx.beginPath();
                ctx.arc(x, y, 3, 0, Math.PI * 2);
                ctx.fill();
            });
        });
        
        ctx.fillStyle = '#6b6b6b';
        ctx.font = '10px var(--font-sans)';
        ctx.textAlign = 'center';
        labels.forEach((label, i) => {
            const x = padding + i * stepX;
            ctx.fillText(label, x, height - padding + 20);
        });
    }
    
    renderReportsTable() {
        this.reportsTableBody.innerHTML = '';
        
        if (this.state.reports.length === 0) {
            this.reportsTableBody.innerHTML = '<tr><td colspan="11" style="text-align:center;color:var(--text-muted);padding:20px;">Нет отчётов</td></tr>';
            return;
        }
        
        [...this.state.reports].reverse().forEach(r => {
            const row = document.createElement('tr');
            const profitClass = r.net_profit >= 0 ? 'profit-positive' : 'profit-negative';
            const event = this.getEventName(r.event_id);
            
            row.innerHTML = `
                <td>${r.day}</td>
                <td style="text-align:left;">${event}</td>
                <td>${r.traffic_factor.toFixed(2)}</td>
                <td>${this.formatMoney(r.revenue)}</td>
                <td>${this.formatMoney(r.cogs)}</td>
                <td>${this.formatMoney(r.rent)}</td>
                <td>${this.formatMoney(r.writeoffs)}</td>
                <td class="${profitClass}">${this.formatMoney(r.net_profit)}</td>
                <td>${r.sold_qty}</td>
                <td>${r.missed_qty}</td>
                <td>${r.rep_change > 0 ? '+' : ''}${r.rep_change}</td>
            `;
            this.reportsTableBody.appendChild(row);
        });
    }
    
    renderPnL() {
        const reports = this.state.reports;
        const totalRevenue = reports.reduce((s, r) => s + r.revenue, 0);
        const totalCogs = reports.reduce((s, r) => s + r.cogs, 0);
        const totalRent = reports.reduce((s, r) => s + r.rent, 0);
        const totalWriteoffs = reports.reduce((s, r) => s + r.writeoffs, 0);
        const totalNet = reports.reduce((s, r) => s + r.net_profit, 0);
        const totalSold = reports.reduce((s, r) => s + r.sold_qty, 0);
        const totalMissed = reports.reduce((s, r) => s + r.missed_qty, 0);
        
        this.pnlGrid.innerHTML = `
            <div class="pnl-item"><div class="pnl-label">Выручка</div><div class="pnl-value positive">${this.formatMoney(totalRevenue)}</div></div>
            <div class="pnl-item"><div class="pnl-label">Себестоимость</div><div class="pnl-value negative">${this.formatMoney(totalCogs)}</div></div>
            <div class="pnl-item"><div class="pnl-label">Аренда</div><div class="pnl-value negative">${this.formatMoney(totalRent)}</div></div>
            <div class="pnl-item"><div class="pnl-label">Списания</div><div class="pnl-value negative">${this.formatMoney(totalWriteoffs)}</div></div>
            <div class="pnl-item"><div class="pnl-label">Чистая прибыль</div><div class="pnl-value ${totalNet >= 0 ? 'positive' : 'negative'}">${this.formatMoney(totalNet)}</div></div>
            <div class="pnl-item"><div class="pnl-label">Продано шт</div><div class="pnl-value">${totalSold}</div></div>
            <div class="pnl-item"><div class="pnl-label">Упущено шт</div><div class="pnl-value">${totalMissed}</div></div>
            <div class="pnl-item"><div class="pnl-label">Дней сыграно</div><div class="pnl-value">${reports.length}</div></div>
        `;
    }
    
    getEventName(eventId) {
        const events = {
            'normal': 'Обычный день',
            'rain': 'Дождь',
            'holiday': 'Праздник',
            'fair': 'Ярмарка рядом',
            'repair': 'Ремонт дороги',
            'hot': 'Жаркий день'
        };
        return events[eventId] || eventId;
    }
    
    renderAutomation() {
        const s = this.state;
        
        if (s.level < 2) {
            this.automationInfo.innerHTML = `
                <h3>🔒 Пока закрыто: вырастите до «Магазина»</h3>
                <p>Автозаказ откроется на уровне 2 (Магазин). Автопереоценка — на уровне 3 (Супермаркет). На уровне 4 (Торговая сеть) ограничения по количеству товаров снимутся.</p>
            `;
        } else if (s.level === 2) {
            this.automationInfo.innerHTML = `
                <h3>Доступно: Автозаказ</h3>
                <p>Автопереоценка откроется на уровне 3. Ограничение: максимум 6 товаров с автозаказом.</p>
            `;
        } else if (s.level === 3) {
            this.automationInfo.innerHTML = `
                <h3>Доступно: Автозаказ + Автопереоценка</h3>
                <p>Ограничение: максимум 6 товаров с автозаказом. На уровне 4 ограничения снимутся.</p>
            `;
        } else {
            this.automationInfo.innerHTML = `
                <h3>Все автоматизации доступны без ограничений</h3>
            `;
        }
        
        this.automationRules.innerHTML = '';
        
        this.state.products.forEach(p => {
            const autoOrderRule = this.state.automation_rules.find(r => r.product_id === p.id && r.rule_type === 'autoorder');
            const autoPriceRule = this.state.automation_rules.find(r => r.product_id === p.id && r.rule_type === 'autoprice');
            
            const card = document.createElement('div');
            card.className = 'automation-rule-card';
            
            card.innerHTML = `
                <div class="automation-rule-header">
                    <span class="automation-icon">${{bread:'🍞',milk:'🥛',eggs:'🥚',cheese:'🧀',sausage:'🥓',coffee:'☕',tea:'🍵',sugar:'🧂',pasta:'🍝',chocolate:'🍫',juice:'🧃',water:'💧'}[p.id] || '🛒'}</span>
                    <span class="automation-rule-title">${p.name}</span>
                    <span class="automation-rule-type">${p.category} · на полке ${p.qty} шт</span>
                </div>
                
                <fieldset class="automation-rule-config">
                    <legend style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">🚚 Автозаказ товара ${s.level < 2 ? '🔒 с уровня «Магазин»' : ''}</legend>
                    <div class="automation-config-item">
                        <label>Включить</label>
                        <input type="checkbox" class="autoorder-enabled" data-product-id="${p.id}" ${autoOrderRule?.enabled ? 'checked' : ''} ${s.level < 2 ? 'disabled' : ''}>
                    </div>
                    <div class="automation-config-item">
                        <label>Мин. остаток</label>
                        <input type="number" min="0" class="autoorder-min" data-product-id="${p.id}" value="${autoOrderRule?.config?.min_stock || Math.max(10, (p.yesterday_sales || 8) * 2)}" ${s.level < 2 ? 'disabled' : ''}>
                    </div>
                    <div class="automation-config-item">
                        <label>Целевой остаток</label>
                        <input type="number" min="0" class="autoorder-target" data-product-id="${p.id}" value="${autoOrderRule?.config?.target_stock || Math.max(30, (p.yesterday_sales || 8) * 5)}" ${s.level < 2 ? 'disabled' : ''}>
                    </div>
                    <div class="automation-config-item">
                        <label>Поставщик</label>
                        <select class="autoorder-supplier" data-product-id="${p.id}" ${s.level < 2 ? 'disabled' : ''}>
                            ${this.state.suppliers.map(supp => `<option value="${supp.id}" ${autoOrderRule?.config?.supplier_id === supp.id ? 'selected' : ''}>${supp.name}</option>`).join('')}
                        </select>
                    </div>
                </fieldset>
                
                <fieldset class="automation-rule-config">
                    <legend style="font-size:12px;color:var(--text-muted);margin-bottom:8px;">🏷 Автопереоценка ${s.level < 3 ? '🔒 с уровня «Супермаркет»' : ''}</legend>
                    <div class="automation-config-item">
                        <label>Включить</label>
                        <input type="checkbox" class="autoprice-enabled" data-product-id="${p.id}" ${autoPriceRule?.enabled ? 'checked' : ''} ${s.level < 3 ? 'disabled' : ''}>
                    </div>
                    <div class="automation-config-item">
                        <label>Мин. цена (×закупка)</label>
                        <input type="number" step="0.01" min="1" max="2" class="autoprice-min" data-product-id="${p.id}" value="${autoPriceRule?.config?.min_price_mult || 1.05}" ${s.level < 3 ? 'disabled' : ''}>
                    </div>
                    <div class="automation-config-item">
                        <label>Макс. цена (×база)</label>
                        <input type="number" step="0.01" min="1" max="3" class="autoprice-max" data-product-id="${p.id}" value="${autoPriceRule?.config?.max_price_mult || 2.0}" ${s.level < 3 ? 'disabled' : ''}>
                    </div>
                </fieldset>
            `;
            
            this.automationRules.appendChild(card);
        });
        
        document.querySelectorAll('.autoorder-enabled').forEach(cb => {
            cb.addEventListener('change', (e) => this.saveAutoOrderRule(e.target.dataset.productId));
        });
        document.querySelectorAll('.autoorder-min, .autoorder-target, .autoorder-supplier').forEach(el => {
            el.addEventListener('change', (e) => this.saveAutoOrderRule(e.target.dataset.productId));
        });
        
        document.querySelectorAll('.autoprice-enabled').forEach(cb => {
            cb.addEventListener('change', (e) => this.saveAutoPriceRule(e.target.dataset.productId));
        });
        document.querySelectorAll('.autoprice-markup, .autoprice-min, .autoprice-max').forEach(el => {
            el.addEventListener('change', (e) => this.saveAutoPriceRule(e.target.dataset.productId));
        });
        
        this.renderAutomationLog();
    }
    
    async saveAutoOrderRule(productId) {
        const enabled = document.querySelector(`.autoorder-enabled[data-product-id="${productId}"]`)?.checked;
        const min_stock = parseInt(document.querySelector(`.autoorder-min[data-product-id="${productId}"]`)?.value) || 0;
        const target_stock = parseInt(document.querySelector(`.autoorder-target[data-product-id="${productId}"]`)?.value) || 0;
        const supplier_id = document.querySelector(`.autoorder-supplier[data-product-id="${productId}"]`)?.value || 'distplus';
        
        try {
            await this.apiCall('/api/automation', {
                method: 'POST',
                body: JSON.stringify({
                    product_id: productId,
                    rule_type: 'autoorder',
                    enabled: !!enabled,
                    config: { min_stock, target_stock, supplier_id }
                })
            });
        } catch (err) {
            await this.loadState();
        }
    }
    
    async saveAutoPriceRule(productId) {
        const enabled = document.querySelector(`.autoprice-enabled[data-product-id="${productId}"]`)?.checked;
        const target_markup_pct = parseInt(document.querySelector(`.autoprice-markup[data-product-id="${productId}"]`)?.value) || 35;
        const min_price_mult = parseFloat(document.querySelector(`.autoprice-min[data-product-id="${productId}"]`)?.value) || 1.05;
        const max_price_mult = parseFloat(document.querySelector(`.autoprice-max[data-product-id="${productId}"]`)?.value) || 2.0;
        
        const product = this.state.products.find(p => p.id === productId);
        const inv = this.state.products.find(p => p.id === productId);
        const avg_buy = inv?.avg_buy_price || product.base_buy_price;
        const current_price = inv?.sell_price || product.base_sell_price;
        
        try {
            await this.apiCall('/api/automation', {
                method: 'POST',
                body: JSON.stringify({
                    product_id: productId,
                    rule_type: 'autoprice',
                    enabled: !!enabled,
                    config: { target_markup_pct, min_price_mult, max_price_mult, avg_buy_price: avg_buy, current_price }
                })
            });
        } catch (err) {
            await this.loadState();
        }
    }
    
    renderAutomationLog() {
        const logs = [];
        this.state.reports.forEach(r => {
            if (r.automation_actions) {
                r.automation_actions.forEach(a => {
                    let msg = '';
                    if (a.type === 'autoorder') {
                        msg = `Автозаказ: ${a.product_name || a.product_id} × ${a.qty} за ${this.formatMoney(a.cost)} ₽ (прибытие д.${a.arrive_day})`;
                    } else if (a.type === 'autoprice') {
                        msg = `Автопереоценка ${a.product_name || a.product_id}: ${this.formatMoney(a.old_price)} → ${this.formatMoney(a.new_price)} ₽ (${a.reason})`;
                    } else if (a.type === 'arrival') {
                        msg = `Поступление заказа от ${a.supplier_id}`;
                    }
                    if (msg) logs.push({ day: r.day, type: a.type, message: msg });
                });
            }
        });
        
        logs.sort((a, b) => b.day - a.day);
        
        this.automationLog.innerHTML = logs.length === 0 
            ? '<p style="color:var(--text-muted);">Нет записей</p>'
            : logs.slice(0, 50).map(l => `
                <div class="log-entry">
                    <span class="log-day">День ${l.day}</span>
                    <span class="log-type">${l.type}</span>
                    <span class="log-message">${l.message}</span>
                </div>
            `).join('');
    }
    
    renderAdaptation() {
        this.adaptationWeights.innerHTML = '';
        
        this.state.categories.forEach(cat => {
            const weight = this.state.adaptation_weights[cat] || 1.0;
            const pct = ((weight - 0.6) / 1.0) * 100;
            
            const card = document.createElement('div');
            card.className = 'adaptation-weight-card';
            card.innerHTML = `
                <div class="weight-header">
                    <span class="weight-category">${cat}</span>
                    <span class="weight-value">${weight.toFixed(2)}</span>
                </div>
                <div class="weight-bar">
                    <div class="weight-fill" style="width: ${pct}%"></div>
                </div>
            `;
            this.adaptationWeights.appendChild(card);
        });
        
        this.adaptationLog.innerHTML = this.state.adaptation_log.length === 0
            ? '<p style="color:var(--text-muted);">Нет записей</p>'
            : this.state.adaptation_log.map(l => `
                <div class="log-entry">
                    <span class="log-day">День ${l.day}</span>
                    <span class="log-type">${l.category}</span>
                    <span class="log-message">${l.old_weight.toFixed(2)} → ${l.new_weight.toFixed(2)} (${l.reason})</span>
                </div>
            `).join('');
    }
    
    renderAssistant() {
        this.recommendations.innerHTML = '';
        
        if (this.state.recommendations.length === 0) {
            this.recommendations.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:20px;">Рекомендаций пока нет</p>';
            return;
        }
        
        this.state.recommendations.forEach(rec => {
            const card = document.createElement('div');
            card.className = `recommendation-card priority-${rec.priority}`;
            
            let actionBtn = '';
            if (rec.action) {
                if (rec.action.type === 'order') {
                    actionBtn = `<button class="btn btn-primary btn-small rec-action" data-action="order" data-product="${rec.action.product_id}">Открыть закупку</button>`;
                } else if (rec.action.type === 'price') {
                    actionBtn = `<button class="btn btn-primary btn-small rec-action" data-action="price" data-product="${rec.action.product_id}" data-suggest="${rec.action.suggest}">Поднять цену до ${this.formatMoney(rec.action.suggest)}</button>`;
                } else if (rec.action.type === 'upgrade') {
                    actionBtn = `<button class="btn btn-primary btn-small rec-action" data-action="upgrade">Перейти на след. уровень</button>`;
                } else if (rec.action.type === 'orders_page') {
                    actionBtn = `<button class="btn btn-primary btn-small rec-action" data-action="orders_page">Перейти к закупкам</button>`;
                }
            }
            
            card.innerHTML = `
                <div class="recommendation-title">${rec.title}</div>
                <div class="recommendation-text">${rec.text}</div>
                <div class="recommendation-action">${actionBtn}</div>
            `;
            
            this.recommendations.appendChild(card);
        });
        
        document.querySelectorAll('.rec-action').forEach(btn => {
            btn.addEventListener('click', () => this.handleRecAction(btn.dataset));
        });
    }
    
    handleRecAction(data) {
        if (data.action === 'order') {
            this.switchTab('orders');
            setTimeout(() => {
                const product = this.state.products.find(p => p.id === data.product);
                if (product) this.showToast(`Выберите поставщика и количество для ${product.name}`, 'info');
            }, 100);
        } else if (data.action === 'price') {
            const product = this.state.products.find(p => p.id === data.product);
            if (product) {
                const input = document.querySelector(`.price-input[data-product-id="${data.product}"]`);
                if (input) {
                    input.value = data.suggest;
                    this.updatePrice(data.product, parseFloat(data.suggest));
                }
            }
        } else if (data.action === 'upgrade') {
            this.upgradeLevel();
        } else if (data.action === 'orders_page') {
            this.switchTab('orders');
        }
    }
    
    
    formatMoney(val) {
        return val.toLocaleString('ru-RU', { minimumFractionDigits: 0, maximumFractionDigits: 2 });
    }
    
    formatMoneyShort(val) {
        if (val >= 1e6) return (val/1e6).toFixed(1) + 'M';
        if (val >= 1e3) return (val/1e3).toFixed(1) + 'K';
        return val.toFixed(0);
    }
    
    showToast(message, type = 'info', duration = 4000) {
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.innerHTML = `
            <span class="toast-message" style="white-space: pre-line;">${message}</span>
            <button class="toast-close">&times;</button>
        `;
        
        toast.querySelector('.toast-close').addEventListener('click', () => toast.remove());
        
        while (this.toastContainer.children.length >= 2) this.toastContainer.firstChild.remove();
        this.toastContainer.appendChild(toast);
        
        setTimeout(() => {
            if (toast.parentNode) toast.remove();
        }, duration);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.gameUI = new GameUI();
});